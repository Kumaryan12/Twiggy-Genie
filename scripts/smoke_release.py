"""Verify only explicitly authorized Twiggy endpoints. Creates simulated orders."""

import argparse
import asyncio
import json
import logging
import ssl
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

from scripts.run_mcp_audit import PROFILE, invoke, schemas


def origin(value, allow_loopback):
    u = urlsplit(value)
    if (
        not u.hostname
        or u.username is not None
        or u.path
        or u.query
        or u.fragment
        or (
            u.scheme != "https"
            and not (
                u.scheme == "http"
                and allow_loopback
                and u.hostname in {"localhost", "127.0.0.1", "::1"}
            )
        )
    ):
        raise ValueError("Use an exact trusted HTTPS origin")
    return value


class Checks:
    def __init__(self):
        self.passed = []

    def check(self, label, result):
        if not result:
            raise AssertionError(label)
        self.passed.append(label)
        print(label, flush=True)


async def mcp_checks(http, base, verify, checks):
    check = checks.check
    bad = http.post("/mcp", headers={"Authorization": "Bearer invalid"}, json={})
    check("Invalid MCP bearer rejected", bad.status_code == 401)
    check("No trailing slash redirect", http.post("/mcp/", json={}).status_code == 404)

    def token():
        return (
            http.post(
                "/api/eval/token", json=PROFILE | {"allergens": ["gluten", "peanut"]}
            )
            .raise_for_status()
            .json()["token"]
        )

    first, other = token(), token()
    async with (
        httpx2.AsyncClient(
            headers={"Authorization": "Bearer " + first},
            verify=verify,
            trust_env=False,
            timeout=20,
        ) as wire,
        httpx2.AsyncClient(
            headers={"Authorization": "Bearer " + other},
            verify=verify,
            trust_env=False,
            timeout=20,
        ) as foreign_wire,
        Client(streamable_http_client(base + "/mcp", http_client=wire)) as mcp,
        Client(
            streamable_http_client(base + "/mcp", http_client=foreign_wire)
        ) as foreign,
    ):
        advertised = (await mcp.list_tools()).tools
        schemas([x.model_dump(mode="json", by_alias=True) for x in advertised])
        check(
            "Authenticated MCP negotiation and 16 schemas", bool(mcp.protocol_version)
        )
        found = await invoke(mcp, "search_restaurants", page_size=5)
        check("Catalogue discovery", bool(found["items"]))
        menu = await invoke(mcp, "get_menu", restaurant_id="R001", page_size=50)
        check(
            "Known menu at current hour",
            any(x["id"] == "D0001" and x["eligible"] for x in menu["items"]),
        )
        for dish, code in [("D0003", "allergen_conflict"), ("D0002", "diet_violation")]:
            outcome = await invoke(mcp, "add_to_cart", dish_id=dish)
            check("MCP " + code, outcome.get("error", {}).get("code") == code)
        added = await invoke(mcp, "add_to_cart", dish_id="D0001")
        check("MCP add and view", added == await invoke(mcp, "view_cart"))
        check(
            "Cumulative budget rejected",
            (await invoke(mcp, "add_to_cart", dish_id="D0005"))["error"]["code"]
            == "budget_exceeded",
        )
        check(
            "Missing confirmation rejected",
            (await invoke(mcp, "place_order"))["error"]["code"]
            == "confirmation_required",
        )
        preview = await invoke(mcp, "preview_order")
        check(
            "Preview without purchase",
            not preview["order_created"]
            and not (await invoke(mcp, "list_orders"))["items"],
        )
        placed = await invoke(
            mcp,
            "place_order",
            confirmation_id=preview["confirmation_id"],
            idempotency_key=str(uuid4()),
        )
        order_id = placed["order_id"]
        check("Receipt verified", placed["status"] == "PLACED")
        for tool in ("track_order", "cancel_order"):
            check(
                "Foreign " + tool + " rejected",
                (await invoke(foreign, tool, order_id=order_id))["error"]["code"]
                == "order_not_found",
            )
        check(
            "Owner can track",
            (await invoke(mcp, "track_order", order_id=order_id))["can_cancel"],
        )
        check(
            "Owner can cancel",
            (await invoke(mcp, "cancel_order", order_id=order_id))["status"]
            == "CANCELLED",
        )


def web_checks(http, base, checks, restart=None):
    check = checks.check
    web = {"X-Twiggy": "web", "Origin": base}
    response = http.post(
        "/api/eval/token", json=PROFILE | {"budget": 5000}, headers=web
    )
    cookie = response.headers.get("set-cookie", "").lower()
    check(
        "Frontend HttpOnly session",
        response.json() == {"signed_in": True}
        and "httponly" in cookie
        and "samesite=strict" in cookie
        and (not base.startswith("https:") or "secure" in cookie),
    )
    web["X-Session"] = (
        http.get("/api/auth/me", headers=web).raise_for_status().json()["session"]
    )

    def post(path, data):
        r = http.post(path, json=data, headers=web)
        r.raise_for_status()
        return r.json()

    def read(path):
        return http.get(path, headers=web).raise_for_status().json()

    check(
        "Origin check",
        (
            http.patch(
                "/api/preferences",
                headers=web | {"Origin": "https://untrusted.invalid"},
                json={"enabled": True},
            )
        ).status_code
        == 403,
    )
    check(
        "Preferences opt-in on empty history", not read("/api/preferences")["enabled"]
    )
    http.patch(
        "/api/preferences", headers=web, json={"enabled": True}
    ).raise_for_status()
    check(
        "No fabricated history", read("/api/preferences")["eligible_order_count"] == 0
    )
    approval_checks(http, web, checks, restart)
    post("/api/auth/logout", {})
    check(
        "Logout clears browser session",
        http.get("/api/auth/me", headers=web).status_code == 401,
    )


def approval_checks(http, headers, checks, restart=None):
    check = checks.check

    def post(path, data):
        return http.post(path, json=data, headers=headers).raise_for_status().json()

    def read(path):
        return http.get(path, headers=headers).raise_for_status().json()

    conversation = (
        "/api/genie/conversations/"
        + post("/api/genie/conversations", {})["conversation_id"]
    )
    request = {
        "message": "Review my basket for checkout",
        "client_message_id": str(uuid4()),
    }
    check(
        "Dev command blocked",
        http.post(
            conversation + "/turns",
            headers=headers,
            json=request | {"message": "/preview"},
        ).status_code
        == 422,
    )
    post("/api/cart/items", {"dish_id": "D0001", "quantity": 6})
    turn = post(conversation + "/turns", request)["turn_id"]

    def events(extra, first=False):
        frames = []
        with http.stream(
            "GET", conversation + f"/turns/{turn}/events", headers=headers | extra
        ) as response:
            response.raise_for_status()
            assert response.headers["content-type"].startswith("text/event-stream")
            for line in response.iter_lines():
                if line.startswith("data: "):
                    row = json.loads(line[6:])
                    if "sequence" in row:
                        frames.append(row)
                        if first:
                            break
        return frames

    first = events({}, first=True)
    replay = events({"Last-Event-ID": first[0]["id"]})
    check(
        "SSE disconnect and committed replay",
        first[0]["type"] == "turn.started"
        and replay[-1]["type"] == "turn.completed"
        and replay[0]["sequence"] == first[0]["sequence"] + 1,
    )
    check(
        "Retry retains original turn",
        post(conversation + "/turns", request)["turn_id"] == turn,
    )
    approval = read(conversation)["pending_approval"]
    check(
        "No purchase before first approval",
        approval["kind"] == "purchase" and not read("/api/orders")["items"],
    )
    child = post(
        conversation + "/approvals/" + approval["approval_id"] + "/decision",
        {"decision": "approve"},
    )["pending_approval"]
    check(
        "Child approval is independent",
        child["kind"] == "additional"
        and child["approval_id"] != approval["approval_id"]
        and not read("/api/orders")["items"],
    )
    if restart:
        restart()
        fresh = read(conversation)["pending_approval"]
        check(
            "Pending child survives restart",
            fresh["approval_id"] == child["approval_id"],
        )
    final = post(
        conversation + "/approvals/" + child["approval_id"] + "/decision",
        {"decision": "approve"},
    )
    check(
        "Approved purchase exactly once",
        final["status"] == "order_placed" and len(read("/api/orders")["items"]) == 1,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--backend", required=True)
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--frontend")
    target.add_argument("--backend-only", action="store_true")
    p.add_argument("--local-ca", type=Path)
    p.add_argument(
        "--rehearsal-env",
        type=Path,
        help="Restart only the fixed local rehearsal API between independent approvals",
    )
    p.add_argument("--report", type=Path)
    p.add_argument("--confirm-simulated-orders", action="store_true", required=True)
    args = p.parse_args()
    logging.disable(logging.CRITICAL)
    backend = origin(args.backend, False)
    frontend = origin(args.frontend, False) if args.frontend else None
    if args.local_ca and any(
        urlsplit(x).hostname not in {"localhost", "127.0.0.1", "::1"}
        for x in (backend, frontend)
        if x
    ):
        p.error("A private rehearsal CA can only be used with loopback targets")
    verify = (
        ssl.create_default_context(cafile=str(args.local_ca))
        if args.local_ca
        else ssl.create_default_context()
    )
    if args.rehearsal_env and (backend, frontend) != (
        "https://localhost:3444",
        "https://localhost:3443",
    ):
        p.error("Restart is limited to the fixed local rehearsal")
    if args.report and args.report.exists():
        p.error("Report already exists")

    def restart():
        subprocess.run(
            [
                "docker",
                "compose",
                "--env-file",
                str(args.rehearsal_env),
                "-f",
                "deploy/compose.rehearsal.yml",
                "restart",
                "api",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            timeout=90,
        )
        for _ in range(30):
            try:
                with httpx.Client(verify=verify, trust_env=False, timeout=5) as health:
                    if health.get(backend + "/ready").is_success:
                        return
            except httpx.HTTPError:
                pass
            time.sleep(1)
        raise RuntimeError("Rehearsal API did not become ready")

    checks = Checks()
    try:
        with httpx.Client(
            base_url=backend, verify=verify, trust_env=False, timeout=75
        ) as http:
            checks.check(
                "Backend readiness", http.get("/ready").json() == {"status": "ready"}
            )
            asyncio.run(mcp_checks(http, backend, verify, checks))
            if args.backend_only:
                token = (
                    http.post("/api/eval/token", json=PROFILE | {"budget": 5000})
                    .raise_for_status()
                    .json()["token"]
                )
                approval_checks(http, {"Authorization": "Bearer " + token}, checks)
        if frontend:
            with httpx.Client(
                base_url=frontend, verify=verify, trust_env=False, timeout=75
            ) as http:
                checks.check(
                    "Frontend developer page", http.get("/developers").is_success
                )
                web_checks(
                    http, frontend, checks, restart if args.rehearsal_env else None
                )
    except Exception as error:  # noqa: BLE001 - never expose deployment exception bodies
        # Provider or deployment exceptions can contain private request metadata.
        p.exit(
            1,
            "Release check failed after "
            + str(len(checks.passed))
            + " assertions ("
            + type(error).__name__
            + ").\n",
        )

    if args.report:
        args.report.write_text(
            json.dumps(
                {
                    "checks": checks.passed,
                    "simulation": True,
                    "local_restart": bool(args.rehearsal_env),
                },
                indent=2,
            )
            + "\n"
        )


if __name__ == "__main__":
    main()
