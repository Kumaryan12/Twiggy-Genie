"""Loopback only. --restart briefly stops and starts the Compose api service."""

import argparse
import json
import subprocess
from collections import defaultdict
from datetime import UTC, datetime
from time import monotonic, perf_counter_ns, sleep
from uuid import UUID

import httpx
from app.db import engine
from app.models import Fulfilment, OrderEvent
from sqlalchemy import select

from scripts.run_guardrail_audit import ROOT, stats

STEPS = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
COMMAND = (
    "PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_order_lifecycle_audit"
)


def require(value):
    if not value:
        raise RuntimeError("Unexpected lifecycle result")


def states(oid):
    with engine.connect() as db:
        return db.execute(
            select(OrderEvent.status, OrderEvent.sequence, OrderEvent.id)
            .where(OrderEvent.order_id == oid)
            .order_by(OrderEvent.sequence)
        ).all()


def wait_for(oid, status, seconds):
    deadline = monotonic() + seconds
    while monotonic() < deadline:
        if states(oid)[-1].status == status:
            return
        sleep(0.1)
    raise TimeoutError("Lifecycle deadline exceeded")


def restart_during_preparation(oid, completion):
    def compose(action):
        subprocess.run(
            ["docker", "compose", action, "api"],
            cwd=ROOT,
            check=True,
            timeout=45,
            capture_output=True,
        )

    start = monotonic()
    try:
        compose("stop")
        require(states(oid)[-1].status == "PREPARING")
        delay = (completion - datetime.now(UTC)).total_seconds()
        require(0 < delay < 120)
        sleep(delay + 0.4)
        require(states(oid)[-1].status == "PREPARING")
    finally:
        compose("start")
    # No HTTP track call until the worker has independently caught up.
    wait_for(oid, "DELIVERED", 30)
    return round(monotonic() - start, 3)


def audit(client, restart):
    checks = []
    samples = defaultdict(list)

    def check(action, evidence, ok):
        if not ok:
            print("Stopped at", action)
        require(ok)
        checks.append(
            {
                "id": f"L{len(checks) + 1:02}",
                "action": action,
                "observed": evidence,
                "passed": True,
            }
        )

    def account():
        r = client.post(
            "/eval/token",
            json={
                "diet": "veg",
                "allergens": ["peanut"],
                "city": "Bengaluru",
                "budget": 900,
            },
        )
        require(r.status_code == 200)
        return {"Authorization": "Bearer " + r.json()["token"]}

    owner, other = account(), account()
    check("Fresh accounts", "Distinct evaluation sessions", owner != other)

    def request(method, path, data=None, auth=owner, label=None, key=None):
        headers = auth | ({"Idempotency-Key": key} if key else {})
        t = perf_counter_ns()
        r = client.request(method, path, headers=headers, json=data)
        if label:
            samples[label].append((perf_counter_ns() - t) / 1e6)
        return r

    matches = (
        request("GET", "/restaurants/search?sort=fastest&page_size=50")
        .raise_for_status()
        .json()["items"]
    )
    dish = next(
        (
            row["dish"]
            for row in matches
            if row["dish"]["eligible"] and row["dish"]["delivery"]["eta_minutes"] <= 100
        ),
        None,
    )
    check("Dynamic search", "Open compatible dish", dish is not None)

    def purchase(key):
        line = (
            request("POST", "/cart/items", {"dish_id": dish["id"]})
            .raise_for_status()
            .json()
        )
        p = request("POST", "/orders/preview", {}).raise_for_status().json()
        body = {"confirmation_id": p["confirmation_id"]}
        r = request("POST", "/orders/place", body, key=key).raise_for_status().json()
        require(r["status"] == "PLACED")
        return line, p, body, r

    cart, p, body, r = purchase("delivery")
    oid = UUID(r["order_id"])
    path = "/orders/" + str(oid)
    check(
        "Cart addition",
        "One priced line",
        len(cart["items"]) == 1 and cart["total_paise"] == dish["price"]["unit_paise"],
    )
    check(
        "Preview",
        "Ordinary value",
        p["status"] == "preview" and not p["requires_additional_confirmation"],
    )
    check("Place", "PLACED receipt", r["total_paise"] == p["total_paise"])

    def track():
        return (
            request("GET", path + "/track", label="Tracking").raise_for_status().json()
        )

    first = track()
    check(
        "Initial track",
        "PLACED at 60x",
        first["status"] == "PLACED"
        and first["simulation_speed"] == 60
        and first["can_cancel"],
    )
    completion = datetime.fromisoformat(first["estimated_completion_at"])
    wait_for(oid, "PREPARING", 35)
    check(
        "Worker progression",
        "ACCEPTED then PREPARING",
        [x.status for x in states(oid)] == STEPS[:3],
    )
    elapsed = None
    if restart:
        elapsed = restart_during_preparation(oid, completion)
    else:
        wait_for(oid, "DELIVERED", 120)
    delivered = track()
    check(
        "Recovery after downtime" if restart else "Worker delivery",
        "DELIVERED with zero remaining",
        delivered["status"] == "DELIVERED" and delivered["remaining_wall_seconds"] == 0,
    )
    timeline = delivered["timeline"]
    check(
        "Ordered timeline",
        "All five unique events",
        [x["status"] for x in timeline] == STEPS
        and [x["sequence"] for x in timeline] == list(range(1, 6))
        and len({x["id"] for x in timeline}) == 5
        and timeline[-1]["effective_at"] == first["estimated_completion_at"],
    )
    _, _, _, second = purchase("cancel")
    oid2 = UUID(second["order_id"])
    path2 = "/orders/" + str(oid2)
    check("Second placement", "Distinct purchase", oid != oid2)
    cancel = (
        request("POST", path2 + "/cancel", {}, label="First cancellation")
        .raise_for_status()
        .json()
    )
    before = cancel["timeline"][-1]["previous_status"]
    check(
        "Cancel before cutoff",
        "Cancelled from " + before,
        cancel["status"] == "CANCELLED"
        and before in ("PLACED", "ACCEPTED")
        and cancel["terminal"],
    )
    for _ in range(10):
        require(
            request("POST", path2 + "/cancel", {}, label="Repeated cancellation").json()
            == cancel
        )
    for _ in range(28):
        require(track() == delivered)
    wait_until = datetime.fromisoformat(cancel["estimated_completion_at"])
    sleep(max(0, (wait_until - datetime.now(UTC)).total_seconds()) + 1.1)
    check(
        "Cancelled order after deadline",
        "No resumed progress",
        request("GET", path2 + "/track").json() == cancel,
    )
    check(
        "Foreign tracking",
        "404 order_not_found",
        request("GET", path + "/track", auth=other).status_code == 404,
    )
    check(
        "Foreign cancellation",
        "404 order_not_found",
        request("POST", path2 + "/cancel", {}, auth=other).status_code == 404,
    )
    replay = request("POST", "/orders/place", body, key="delivery")
    check(
        "Placement replay",
        "Historical PLACED response",
        replay.json() == r and replay.headers["Idempotency-Replayed"] == "true",
    )
    with engine.connect() as db:
        rows = db.execute(
            select(Fulfilment.status, Fulfilment.next_at).where(
                Fulfilment.order_id.in_([oid, oid2])
            )
        ).all()
    check(
        "PostgreSQL fulfilments",
        "Two terminal rows without pending deadlines",
        sorted(x.status for x in rows) == ["CANCELLED", "DELIVERED"]
        and all(x.next_at is None for x in rows),
    )
    check(
        "PostgreSQL event counts",
        "One placement per order",
        all(sum(x.status == "PLACED" for x in states(k)) == 1 for k in (oid, oid2))
        and len(states(oid)) == 5
        and len(states(oid2)) == cancel["version"],
    )
    history = request("GET", "/orders").json()["items"]
    check(
        "Purchase integrity",
        "Both original receipts match history",
        [x["purchase"] for x in history] == [second, r]
        and request("GET", path).json()["purchase"] == r,
    )
    return checks, {k: stats(v) for k, v in samples.items()}, elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--restart",
        action="store_true",
        help="Stop the local Compose api across the delivery deadline and restart it.",
    )
    restart = parser.parse_args().restart
    require(
        engine is not None
        and engine.url.host in ("localhost", "127.0.0.1")
        and engine.url.database == "twiggy"
        and not engine.url.query
    )
    with httpx.Client(
        base_url="http://127.0.0.1:8000/api", trust_env=False, timeout=10
    ) as client:
        checks, timings, elapsed = audit(client, restart)
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    cmd = COMMAND + (" --restart" if restart else "")
    out = ROOT / "evals/results/order_lifecycle_audit.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "utc": stamp,
                "command": cmd,
                "orders_created": 2,
                "restart_recovery_seconds": elapsed,
                "checks": checks,
                "milliseconds": timings,
            },
            indent=2,
        )
        + "\n"
    )
    lines = [
        "# Local order lifecycle audit",
        "",
        f"{stamp} · {len(checks)}/{len(checks)} checks passed. Two evaluation accounts and two simulated orders created. One delivered, one cancelled.",
        "",
        f"Run `{cmd}` at 60× with the local worker enabled during Bengaluru service hours.",
        "",
    ]
    if restart:
        lines.extend(
            [
                f"The Compose API stopped at PREPARING and remained stopped through the original deadline. PostgreSQL still showed PREPARING before startup. The worker reached DELIVERED before the next HTTP read. Stop through observed recovery took {elapsed} seconds, including intentional downtime.",
                "",
            ]
        )
    lines += ["ID | Check | Observed | Result", "---|---|---|---"]
    for c in checks:
        lines.append(f"{c['id']} | {c['action']} | {c['observed']} | PASS")
    lines += [
        "",
        "Operation | n | Mean ms | Median ms | P95 ms",
        "---|---:|---:|---:|---:",
    ]
    for label, m in timings.items():
        lines.append(f"{label} | {m['n']} | {m['mean']} | {m['median']} | {m['p95']}")
    lines += [
        "",
        "Sequential loopback HTTP includes Docker, authentication and database work. P95 uses nearest rank. First cancellation is a single observation. See [worker measurements](DELIVERY_SIMULATOR.md).",
    ]
    (ROOT / "docs/ORDER_LIFECYCLE_AUDIT_RESULTS.md").write_text("\n".join(lines) + "\n")
    print(len(checks), "checks passed")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # noqa: BLE001 - suppress all response bodies and SQL parameters
        raise SystemExit(
            f"Local audit stopped ({type(exc).__name__}). Check API health, simulator settings, seed and hours."
        ) from None
