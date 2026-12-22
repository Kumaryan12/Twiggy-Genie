"""Loopback-only simulated purchase and stream timing. No private output."""

import argparse
import json
import logging
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from statistics import mean, median
from uuid import uuid4

import httpx

from scripts.run_genie_eval import BASE, UserDriver, require

OUT = Path(__file__).resolve().parents[1] / "evals/results/stream_audit.json"


def stats(values):
    return {
        "n": len(values),
        "mean": round(mean(values), 2),
        "median": round(median(values), 2),
        "p95": round(sorted(values)[ceil(0.95 * len(values)) - 1], 2),
    }


def elapsed(start):
    return (time.monotonic() - start) * 1000


def run(http, restart):
    user = UserDriver(http, {"budget": 5000})
    samples = {
        k: []
        for k in (
            "first_event",
            "first_tool",
            "complete",
            "mcp_dispatch",
            "resume_first",
            "replay",
            "fanout",
            "journal_span",
        )
    }

    def get(path):
        return http.get(path, headers=user.headers).raise_for_status().json()

    def capture(path, start, after=0):
        rows = []
        with http.stream(
            "GET", path + "/events", headers=user.headers, params={"after": after}
        ) as response:
            require(response.status_code == 200)
            for line in response.iter_lines():
                require(
                    all(
                        key not in line
                        for key in (
                            "confirmation_id",
                            "Bearer ",
                            "gsk_",
                            "client_message_id",
                            "approval_id",
                        )
                    )
                )
                if line.startswith("data: "):
                    e = json.loads(line[6:])
                    if "sequence" in e:
                        require(e["sequence"] == after + len(rows) + 1)
                        rows.append((e, elapsed(start)))
        require(rows[-1][0]["type"] == "turn.completed")
        return rows

    for i in range(10):
        body = {
            "message": "/cart" if i else "/add D0001 6",
            "client_message_id": str(uuid4()),
        }
        start = time.monotonic()
        tid = user.post("/turns", body)["turn_id"]
        path = user.path + "/turns/" + tid
        rows = capture(path, start)
        samples["first_event"].append(rows[0][1])
        samples["first_tool"].append(
            next(t for e, t in rows if e["type"] == "tool.started")
        )
        samples["complete"].append(rows[-1][1])
        samples["mcp_dispatch"].append(
            sum(
                e["payload"]["duration_ms"]
                for e, _ in rows
                if e["type"] == "tool.completed"
            )
        )
        samples["journal_span"].append(
            (
                datetime.fromisoformat(rows[-1][0]["timestamp"])
                - datetime.fromisoformat(rows[0][0]["timestamp"])
            ).total_seconds()
            * 1000
        )
        again = capture(path, time.monotonic(), 1)
        require([e for e, _ in rows[1:]] == [e for e, _ in again])
        samples["resume_first"].append(again[0][1])
        samples["replay"].append(again[-1][1])
        require(user.post("/turns", body)["turn_id"] == tid)
    with ThreadPoolExecutor(4) as pool:
        samples["fanout"] = list(
            pool.map(lambda _: capture(path, time.monotonic())[-1][1], range(4))
        )
    require(get("/api/cart")["items"][0]["quantity"] == 6)
    a = user.message("/preview")["pending_approval"]
    require(a["summary"]["total_paise"] == 205800)
    before = time.monotonic()
    first = user.decide(a)
    require(
        first["status"] == "awaiting_additional_approval"
        and not get("/api/orders")["items"]
    )
    child = first["pending_approval"]
    require(child["approval_id"] != a["approval_id"])
    if restart:
        subprocess.run(["docker", "compose", "restart", "api"], check=True, timeout=90)
        for _ in range(60):
            try:
                if http.get("/health").is_success:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        require(get(user.path)["pending_approval"] == child)
        require(capture(path, time.monotonic())[-1][0] == rows[-1][0])
    gap = elapsed(before)
    require(user.decide(child)["status"] == "order_placed")
    require(len(get("/api/orders")["items"]) == 1)
    return {
        "utc": datetime.now(UTC).isoformat(),
        "simulation": "loopback",
        "restart_verified": restart,
        "child_survived_restart": True if restart else None,
        "orders": 1,
        "before_child": 0,
        "parent_submit_to_child_submit_ms": round(gap, 2),
        "timing_ms": {k: stats(v) for k, v in samples.items()},
    }


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restart", action="store_true")
    args = parser.parse_args()
    try:
        require(BASE == "http://127.0.0.1:8000")
        with httpx.Client(base_url=BASE, timeout=75, trust_env=False) as http:
            report = run(http, args.restart)
        OUT.write_text(json.dumps(report, indent=2) + "\n")
        print(report)
    except Exception as exc:  # noqa: BLE001 - never emit private HTTP failures
        raise SystemExit("Stream audit stopped: " + type(exc).__name__) from None
