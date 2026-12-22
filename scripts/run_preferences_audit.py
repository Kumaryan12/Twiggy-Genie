"""Local synthetic delivered histories through authenticated MCP and PostgreSQL."""

import argparse
import asyncio
import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from uuid import uuid4

from app import db
from app.models import Profile
from app.preferences import history
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from evals.lab import REFERENCE, lab, mcp

SAMPLES = 15
K = 5


async def purchase(client, clock, dish, *, cancel=False, replay=False):
    added = await mcp.invoke(client, "add_to_cart", dish_id=dish)
    assert added["valid"]
    preview = await mcp.invoke(client, "preview_order")
    args = {
        "confirmation_id": preview["confirmation_id"],
        "idempotency_key": str(uuid4()),
    }
    receipt = await mcp.invoke(client, "place_order", **args)
    assert receipt["status"] == "PLACED"
    if replay:
        retry = await mcp.invoke(client, "place_order", **args)
        assert retry["replayed"] and retry["order_id"] == receipt["order_id"]
    if cancel:
        cancelled = await mcp.invoke(
            client, "cancel_order", order_id=receipt["order_id"]
        )
        assert cancelled["status"] == "CANCELLED"
    clock[0] += timedelta(days=1)
    status = await mcp.invoke(client, "track_order", order_id=receipt["order_id"])
    assert status["status"] == ("CANCELLED" if cancel else "DELIVERED")


def timing(owner):
    times, counts = [], []
    queries = 0

    def count(*_):
        nonlocal queries
        queries += 1

    event.listen(db.engine, "before_cursor_execute", count)
    try:
        for _ in range(SAMPLES):
            with Session(db.engine) as session:
                profile = session.scalar(
                    select(Profile).where(Profile.user_id == owner)
                )
                queries = 0
                started = perf_counter()
                signal = history(session, profile)
                times.append((perf_counter() - started) * 1000)
                counts.append(queries)
    finally:
        event.remove(db.engine, "before_cursor_execute", count)
    return {
        "eligible_orders": signal.orders,
        "samples": len(times),
        "queries_excluding_profile_lookup": max(counts),
        "mean_ms": round(mean(times), 3),
        "median_ms": round(median(times), 3),
        "p95_ms": round(max(times), 3),
    }


def score(expected, result):
    ids = [match["dish"]["id"] for match in result["items"]]
    position = ids.index(expected) + 1 if expected in ids else None
    return {
        "rank": position,
        "hit_at_5": bool(position),
        "items": len(ids),
        "eligible": sum(match["dish"]["eligible"] for match in result["items"]),
    }


async def run(http, clock):
    performance, quality = [], []
    auth = mcp.provision(http, budget=5000)
    headers = {"Authorization": auth}
    assert http.patch(
        "/api/preferences", headers=headers, json={"enabled": True}
    ).is_success
    owner = http.get("/api/auth/me", headers=headers).raise_for_status().json()["id"]
    from uuid import UUID

    async with mcp.Client(mcp.URL, auth=mcp.Bearer(auth)) as client:
        performance.append(timing(UUID(owner)))
        for n in range(1, 101):
            await purchase(client, clock, "D0001", replay=n == 1)
            if n in {1, 10, 50, 100}:
                performance.append(timing(UUID(owner)))
        await purchase(client, clock, "D0005", cancel=True)
        assert http.get("/api/preferences", headers=headers).json()[
            "frequent_dishes"
        ] == ["D0001"]
    for dish in ("D0001", "D0005", "D0006"):
        clock[0] = REFERENCE
        auth = mcp.provision(http, budget=5000)
        headers = {"Authorization": auth}
        assert http.patch(
            "/api/preferences", headers=headers, json={"enabled": True}
        ).is_success
        async with mcp.Client(mcp.URL, auth=mcp.Bearer(auth)) as client:
            for historical in ("D0007", dish, dish):
                await purchase(client, clock, historical)
            ordinary = await mcp.invoke(client, "search_restaurants", page_size=K)
            suggested = await mcp.invoke(
                client, "search_restaurants", page_size=K, personalized=True
            )
            # The synthetic held-out purchase happens only after evaluating both rankings.
            await purchase(client, clock, dish)
            quality.append(
                {
                    "held_out_dish": dish,
                    "ordinary": score(dish, ordinary),
                    "personalized": score(dish, suggested),
                }
            )
    return {"history_timing": performance, "chronological_holdout": quality, "k": K}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new result path")
    logging.disable(logging.CRITICAL)
    with lab() as (http, clock):
        report = asyncio.run(run(http, clock))
    report["time_utc"] = datetime.now(UTC).isoformat()
    report["evidence"] = (
        "synthetic purchases on authenticated MCP with test-clock fulfilment"
    )
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
