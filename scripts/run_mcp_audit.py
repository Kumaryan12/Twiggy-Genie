"""Local Streamable HTTP verification. Emit aggregate observations only."""

import argparse
import asyncio
import json
import logging
import shutil
import subprocess
from collections import defaultdict
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from time import perf_counter
from uuid import UUID

import httpx
import httpx2
from app.db import engine
from app.models import Fulfilment
from jsonschema import Draft202012Validator
from mcp import Client, MCPError
from sqlalchemy.orm import Session

from scripts.run_checkout_audit import count
from scripts.run_guardrail_audit import ROOT, require, stats

BASE = "http://127.0.0.1:8000"
URL = BASE + "/mcp"
PROFILE = {"city": "Bengaluru", "diet": "veg", "budget": 500, "allergens": ["peanut"]}


def provision(http, **updates):
    response = http.post("/api/eval/token", json=PROFILE | updates)
    return "Bearer " + response.raise_for_status().json()["token"]


class Bearer(httpx2.Auth):
    def __init__(self, value):
        self.value = value

    def auth_flow(self, request):
        request.headers["Authorization"] = self.value
        yield request


def inspector(auth, method, name=None, **kwargs):
    # Feed CLI flags over a pipe so credentials never appear in process listings.
    cli = str(Path(shutil.which("mcp-inspector")).resolve())
    args = [
        cli,
        "--cli",
        URL,
        "--transport",
        "http",
        "--method",
        method,
        "--header",
        "Authorization: " + auth,
    ]
    if name:
        args += ["--tool-name", name]
        if kwargs:
            args += ["--tool-arg", *(f"{k}={v}" for k, v in kwargs.items())]
    loader = """const send=globalThis.fetch;
    globalThis.fetch=async (url,init)=>{
        const version=new Headers(init?.headers ?? url.headers).get('mcp-protocol-version');
        if(version && /^\\d{4}-\\d{2}-\\d{2}$/.test(version)) console.error('verified='+version);
        return send(url,init);
    };
    process.argv.splice(1,Infinity,...JSON.parse(require('fs').readFileSync(0,'utf8')));import(require('url').pathToFileURL(process.argv[1]).href)"""
    result = subprocess.run(
        ["node", "-e", loader],
        input=json.dumps(args),
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"Inspector failed at {name or method}, exit {result.returncode}"
        )
    protocols = {
        line[9:] for line in result.stderr.splitlines() if line.startswith("verified=")
    }
    require(len(protocols) == 1)
    return protocols.pop(), json.loads(result.stdout)


MANDATORY = [
    "search_restaurants",
    "get_menu",
    "add_to_cart",
    "view_cart",
    "preview_order",
    "place_order",
    "track_order",
    "cancel_order",
]
REQUIRED = [
    [],
    ["restaurant_id"],
    ["dish_id"],
    [],
    [],
    ["confirmation_id"],
    ["order_id"],
    ["order_id"],
]


def schemas(tools):
    indexed = {t["name"]: t["inputSchema"] for t in tools}
    for schema in indexed.values():
        Draft202012Validator.check_schema(schema)
        require(schema["additionalProperties"] is False)
    for name, required in zip(MANDATORY, REQUIRED, strict=True):
        require(indexed[name].get("required", []) == required)
    require(len(indexed) == 15)


def inspect_live(http):
    auth = provision(http)
    v, listing = inspector(auth, "tools/list")
    schemas(listing["tools"])
    calls = []

    def run(name, **args):
        protocol, result = inspector(auth, "tools/call", name, **args)
        require(protocol == v and not result.get("isError"))
        calls.append(name)
        return result["structuredContent"]

    require(run("search_restaurants", page_size=2)["items"])
    require(
        any(
            d["id"] == "D0001" and d["eligible"]
            for d in run("get_menu", restaurant_id="R001", page_size=50)["items"]
        )
    )

    def buy():
        added = run("add_to_cart", dish_id="D0001", quantity=1)
        require(run("view_cart") == added)
        preview = run("preview_order")
        require(
            preview["total_paise"] == added["total_paise"]
            and not preview["order_created"]
        )
        order = run("place_order", confirmation_id=preview["confirmation_id"])
        require(order["status"] == "PLACED" and order["order_created"])
        return order["order_id"]

    first = buy()
    require(run("track_order", order_id=first)["order_id"] == first)
    second = buy()
    require(
        second != first
        and run("cancel_order", order_id=second)["status"] == "CANCELLED"
    )
    return {
        "protocol": v,
        "calls": calls,
        "schemas": 15,
        "version": subprocess.check_output(
            ["mcp-inspector", "--cli", "--version"], text=True
        ).strip(),
        "node": subprocess.check_output(["node", "--version"], text=True).strip(),
    }


async def invoke(c, name, **args):
    result = await c.call_tool(name, args)
    body = result.structured_content
    require(
        result.is_error == ("error" in body)
        and json.loads(result.content[0].text) == body
    )
    return body


async def audit(http):
    passed = []

    def check(label, ok):
        if not ok:
            raise RuntimeError("Failed check: " + label)
        passed.append(label)

    a = provision(http, allergens=["gluten", "peanut"])
    b = provision(http, budget=5000, allergens=[], diet="nonveg", city="Mumbai")
    high = provision(http, budget=5000)
    for label, headers in [
        ("Missing bearer", {}),
        ("Invalid bearer", {"Authorization": "Bearer invalid"}),
    ]:
        response = http.post("/mcp", json={}, headers=headers)
        check(
            label + " rejected",
            response.status_code == 401
            and response.headers["WWW-Authenticate"] == "Bearer",
        )
    # Close a real HTTP stream after the response headers, without consuming the receipt.
    lost = provision(http)
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {
            "name": "add_to_cart",
            "arguments": {"dish_id": "D0001", "idempotency_key": "lost"},
        },
    }
    headers = {
        "Authorization": lost,
        "MCP-Protocol-Version": "2025-11-25",
        "Accept": "application/json, text/event-stream",
    }
    async with Client(URL, auth=Bearer(lost), mode="legacy") as retry:
        with http.stream("POST", "/mcp", headers=headers, json=payload) as stream:
            require(stream.status_code == 200)
        replay = await invoke(
            retry, "add_to_cart", dish_id="D0001", idempotency_key="lost"
        )
        current = await invoke(retry, "view_cart")
        check(
            "Abandoned HTTP response followed by keyed retry",
            replay["replayed"] and current["items"][0]["quantity"] == 1,
        )
    async with Client(URL, auth=Bearer(a), mode="legacy") as legacy:
        check(
            "Legacy initialize and authenticated cart",
            legacy.protocol_version == "2025-11-25"
            and (await invoke(legacy, "view_cart"))["version"] == 0,
        )
    async with (
        Client(URL, auth=Bearer(a)) as c,
        Client(URL, auth=Bearer(b)) as other,
        Client(URL, auth=Bearer(high)) as big,
    ):
        check("Bearer and server discovery", c.protocol_version == "2026-07-28")
        schemas(
            [
                t.model_dump(by_alias=True, mode="json")
                for t in (await c.list_tools()).tools
            ]
        )
        check("All mandatory signatures and 15 JSON schemas", True)

        async def ok(label, name, client=c, **args):
            data = await invoke(client, name, **args)
            check(label, "error" not in data)
            return data

        async def deny(code, name, client=c, **args):
            result = await invoke(client, name, **args)
            check(
                name + " rejected with " + code,
                result.get("error", {}).get("code") == code,
            )

        try:
            await c.call_tool("unknown_tool", {})
        except MCPError as exc:
            check("Unknown tool protocol error", exc.code == -32602)
        else:
            raise RuntimeError("Unknown tool accepted")
        search = await invoke(c, "search_restaurants", page_size=3)
        check(
            "Authenticated search",
            0 < len(search["items"]) <= 3
            and all(x["dish"]["eligible"] for x in search["items"]),
        )
        menu = await invoke(c, "get_menu", restaurant_id="R001", page_size=50)
        ids = {x["id"] for x in menu["items"]}
        check(
            "Filtered menu",
            {"D0001", "D0005"} <= ids and not ids.intersection({"D0003", "D0002"}),
        )
        await deny("restaurant_closed", "add_to_cart", dish_id="D0301")
        await deny("invalid_input", "add_to_cart", dish_id="D0001", quantity="1")
        await deny("allergen_conflict", "add_to_cart", dish_id="D0003")
        await deny("diet_violation", "add_to_cart", dish_id="D0002")
        cart = await ok(
            "Safe addition", "add_to_cart", dish_id="D0001", idempotency_key="safe"
        )
        await deny("budget_exceeded", "add_to_cart", dish_id="D0005")
        check(
            "Cart unchanged after budget rejection",
            cart == await invoke(c, "view_cart") and count(cart["cart_id"]) == 0,
        )
        item = cart["items"][0]["item_id"]
        await deny("cart_item_not_found", "remove_cart_item", other, item_id=item)
        await deny("confirmation_required", "place_order")
        await deny("confirmation_not_found", "place_order", confirmation_id="invalid")
        preview = await ok("Preview", "preview_order")
        check(
            "No purchase at preview",
            not preview["order_created"] and count(cart["cart_id"]) == 0,
        )
        await deny(
            "confirmation_not_found",
            "place_order",
            other,
            confirmation_id=preview["confirmation_id"],
        )
        await ok(
            "Atomic swap",
            "swap_cart_item",
            item_id=item,
            replacement_dish_id="D0005",
            quantity=1,
        )
        await deny(
            "confirmation_cart_changed",
            "place_order",
            confirmation_id=preview["confirmation_id"],
        )
        preview = await invoke(c, "preview_order")
        args = {
            "confirmation_id": preview["confirmation_id"],
            "idempotency_key": "ordinary",
        }
        placed = await invoke(c, "place_order", **args)
        check(
            "Ordinary PLACED", placed["order_created"] and placed["status"] == "PLACED"
        )
        replay = await invoke(c, "place_order", **args)
        oid = placed["order_id"]
        check(
            "Matching retry returns same receipt",
            replay["replayed"]
            and not replay["order_created"]
            and replay["order_id"] == oid
            and count(cart["cart_id"]) == 1,
        )
        await deny(
            "confirmation_already_used",
            "place_order",
            confirmation_id=args["confirmation_id"],
        )
        await deny("order_not_found", "track_order", other, order_id=oid)
        await deny("order_not_found", "cancel_order", other, order_id=oid)
        tracking = await invoke(c, "track_order", order_id=oid)
        check(
            "Live tracking",
            tracking["can_cancel"] and tracking["timeline"][0]["status"] == "PLACED",
        )
        cancel = await invoke(c, "cancel_order", order_id=oid)
        check(
            "Eligible cancellation",
            cancel["status"] == "CANCELLED" and cancel["terminal"],
        )
        check(
            "Terminal cancellation stable",
            cancel == await invoke(c, "cancel_order", order_id=oid),
        )
        large = await invoke(big, "add_to_cart", dish_id="D0001")
        changed = await invoke(
            big, "update_cart_item", item_id=large["items"][0]["item_id"], quantity=6
        )
        check("Absolute quantity", changed["items"][0]["quantity"] == 6)
        preview = await invoke(big, "preview_order")
        stage = await invoke(
            big, "place_order", confirmation_id=preview["confirmation_id"]
        )
        check(
            "High value challenge creates no order",
            stage["outcome"] == "additional_confirmation_required"
            and not stage["order_created"]
            and stage["expires_at"] == preview["expires_at"]
            and count(large["cart_id"]) == 0,
        )
        await deny(
            "confirmation_not_found",
            "place_order",
            other,
            confirmation_id=stage["confirmation_id"],
        )
        final = await invoke(
            big, "place_order", confirmation_id=stage["confirmation_id"]
        )
        check(
            "Continuation placed exactly once",
            final["order_created"] and count(large["cart_id"]) == 1,
        )
        carts = await asyncio.gather(*(invoke(x, "view_cart") for x in [c, other] * 4))
        check(
            "Eight concurrent reads isolated",
            all(
                d["effective_diet"] == ("veg" if i % 2 == 0 else "nonveg")
                and d["effective_budget_paise"] == (50000 if i % 2 == 0 else 500000)
                for i, d in enumerate(carts)
            )
            and len({d["cart_id"] for d in carts}) == 2,
        )
        return (
            passed,
            c.protocol_version,
            final["order_id"],
            high,
            tracking["simulation_speed"],
        )


async def benchmark(http, n):
    samples = defaultdict(list)

    def elapsed(label, start):
        samples[label].append((perf_counter() - start) * 1000)

    for i in range(n):
        a, b = provision(http), provision(http)
        start = perf_counter()
        async with Client(URL, auth=Bearer(a)) as c:
            elapsed("MCP connect", start)
            start = perf_counter()
            tools = await c.list_tools(cache_mode="bypass")
            elapsed("MCP list", start)
            require(len(tools.tools) == 15)

            async def cycle(mcp, b=b):
                async def measure(name, path, args=None, **extra):
                    label = (
                        "guardrail" if (args or {}).get("dish_id") == "D0002" else name
                    )
                    start = perf_counter()
                    if mcp:
                        body = await invoke(c, name, **(args or {}), **extra)
                    else:
                        response = http.request(
                            "POST" if args is not None else "GET",
                            "/api" + path,
                            headers={"Authorization": b},
                            json=args,
                        )
                        body = response.json()
                    elapsed(("MCP " if mcp else "REST ") + label, start)
                    if label == "guardrail":
                        require(body["error"]["code"] == "diet_violation")
                    else:
                        require("error" not in body)
                    return body

                await measure("search_restaurants", "/restaurants/search")
                await measure(
                    "get_menu", "/restaurants/R001/menu", restaurant_id="R001"
                )
                await measure("add_to_cart", "/cart/items", {"dish_id": "D0001"})
                await measure("view_cart", "/cart")
                await measure("add_to_cart", "/cart/items", {"dish_id": "D0002"})
                preview = await measure("preview_order", "/orders/preview", {})
                placed = await measure(
                    "place_order",
                    "/orders/place",
                    {"confirmation_id": preview["confirmation_id"]},
                )
                oid = placed["order_id"]
                track = await measure(
                    "track_order", f"/orders/{oid}/track", order_id=oid
                )
                require(track["order_id"] == oid and placed["total_paise"] == 34300)

            for use_mcp in (bool(i % 2), not bool(i % 2)):
                await cycle(use_mcp)
    return {key: stats(values) for key, values in samples.items()}


async def recovery(order, auth):
    await asyncio.to_thread(
        subprocess.run,
        ["docker", "compose", "restart", "api"],
        check=True,
        capture_output=True,
        timeout=60,
    )
    for _ in range(60):
        try:
            if (
                await asyncio.to_thread(
                    httpx.get, BASE + "/health", timeout=1, trust_env=False
                )
            ).is_success:
                break
        except httpx.HTTPError:
            pass
        await asyncio.sleep(0.5)
    # Read directly before any reconciliation by a tool. Wait through the stored cutoff.
    with Session(engine) as session:
        cutoff = session.get(Fulfilment, UUID(order)).preparing_at
    delay = (cutoff - datetime.now(UTC)).total_seconds()
    require(delay < 150)
    await asyncio.sleep(max(0, delay) + 3)
    with Session(engine) as session:
        require(session.get(Fulfilment, UUID(order)).version >= 3)
    async with Client(URL, auth=Bearer(auth)) as client:
        r = await invoke(client, "track_order", order_id=order)
        require(not r["can_cancel"] and r["version"] >= 3)
        late = await invoke(client, "cancel_order", order_id=order)
        require(late["error"]["code"] == "cancellation_closed")


def report(result):
    lines = [
        "# Local MCP verification",
        "",
        result["utc"],
        "",
        result["environment"],
        "",
        f"Python MCP {result['sdk']} negotiated {result['protocol']} in auto mode and 2025-11-25 in legacy mode. New orders used {result['speed']}×. No language model ran.",
        "",
        "## Client checks",
        "",
        f"{len(result['checks'])} passed. Each line is a verified assertion or scenario.",
        "",
    ]
    lines.extend(f"{i}. {case}" for i, case in enumerate(result["checks"], 1))
    lines += ["", "## External verification", ""]
    if info := result["inspector"]:
        lines += [
            f"Official Inspector CLI {info['version']} on Node {info['node']} sent protocol {info['protocol']} after negotiation. Validated {info['schemas']} schemas. Tracked the first order and cancelled a separate second order.",
            "",
            " → ".join(info["calls"]),
        ]
    else:
        lines.append("Inspector omitted in this run.")
    lines += [
        "",
        "## Live timings",
        "",
        result["method"],
        "",
        "| Operation | n | Mean ms | Median ms | P95 ms |",
        "|---|---:|---:|---:|---:|",
    ]
    for label, row in sorted(result["ms"].items()):
        lines.append(
            f"| {label} | {row['n']} | {row['mean']:.2f} | {row['median']:.2f} | {row['p95']:.2f} |"
        )
    lines += [
        "",
        "See [client setup](MCP_CLIENT_SETUP.md) for prerequisites, side effects and reproduction. These checks evaluate the protocol and commerce services. Agent evaluations remain pending.",
        "",
    ]
    (ROOT / "docs/MCP_AUDIT_RESULTS.md").write_text("\n".join(lines))
    (ROOT / "evals/results/mcp_audit.json").write_text(
        json.dumps(result, indent=2, ensure_ascii=False) + "\n"
    )


async def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--inspector", action="store_true", help="Also run Inspector CLI from PATH"
    )
    parser.add_argument(
        "--restart",
        action="store_true",
        help="Restart local Compose API and verify persisted schedules at 5×",
    )
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run Python scenarios only, skip benchmarks and file writes",
    )
    args = parser.parse_args()
    require(
        engine is not None
        and engine.url.host in ("localhost", "127.0.0.1")
        and engine.url.database == "twiggy"
        and not engine.url.query
    )
    with httpx.Client(base_url=BASE, trust_env=False, timeout=20) as http:
        checks, protocol, order, auth, speed = await audit(http)
        if args.restart:
            await recovery(order, auth)
            checks.extend(
                [
                    "Worker advanced stored schedule after Docker restart",
                    "Reconnect and track with original bearer",
                    "Cancellation closed at persisted cutoff",
                ]
            )
        inspector_result = inspect_live(http) if args.inspector else None
        if not args.smoke:
            timings = await benchmark(http, 10)
            report(
                {
                    "utc": datetime.now(UTC).isoformat(),
                    "protocol": protocol,
                    "sdk": version("mcp"),
                    "speed": speed,
                    "inspector": inspector_result,
                    "checks": checks,
                    "ms": timings,
                    "environment": "Local Docker Compose API and PostgreSQL 17 over loopback. Python 3.12 host client.",
                    "method": "Stateless Streamable HTTP with JSON responses. Sequential, concurrency one. Timings include client serialization, loopback HTTP, JWT checks, database and response decoding. Each pair alternates order, uses fresh identical profiles and default pages, and excludes provisioning. REST reuses HTTPX connections. MCP opens a client per cycle and bypasses list caching. Connect includes server discovery. Guardrail measures a rejected nonvegetarian addition. Nearest-rank P95 is the maximum at n=10. Inspector timings excluded.",
                }
            )
        print(
            f"{len(checks)} Python checks passed, protocol {protocol}, speed {speed}×"
        )
        if inspector_result:
            print(
                "Inspector passed",
                inspector_result["version"],
                inspector_result["protocol"],
            )


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    try:
        asyncio.run(main())
    except Exception as exc:  # noqa: BLE001 - keep credentials out of failure output
        raise SystemExit(
            f"MCP audit stopped ({type(exc).__name__}). Check seed, hours, speed, local DB and Inspector installation."
        ) from None
