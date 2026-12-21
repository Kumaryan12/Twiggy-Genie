import asyncio
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from statistics import mean, median
from threading import Barrier
from time import perf_counter
from uuid import UUID

import pytest
from app import simulator
from app.cart import CartError
from app.checkout import Checkout
from app.fulfilment import reconcile_due_orders
from app.models import Fulfilment, OrderEvent, User
from app.orders import OrderService
from sqlalchemy import select
from sqlalchemy.orm import Session


def parallel(shop, actions, oid, token):
    gate = Barrier(len(actions), timeout=10)

    def run(action):
        with Session(shop.engine) as db:
            user = db.get(User, shop.uid)
            service = OrderService(db, user, shop.clock)
            gate.wait()
            if action == "worker":
                count = reconcile_due_orders(db, shop.instant, 5)
                db.commit()
                return count
            if action == "track":
                return service.track_order(oid).status
            if action == "retry":
                return (
                    Checkout(db, user, shop.clock).place_order(token, "original").status
                )
            try:
                return service.cancel_order(oid).status
            except CartError as exc:
                return exc.code

    with ThreadPoolExecutor(len(actions)) as pool:
        return list(pool.map(run, actions, timeout=25))


@pytest.mark.parametrize(
    "actions,delay,expected,version",
    [
        (["worker"] * 2, 5000, "DELIVERED", 5),
        (["track"] * 16, 5000, "DELIVERED", 5),
        (["cancel"] * 8, 0, "CANCELLED", 2),
        (["cancel", "worker", "track"] * 4, 1, "CANCELLED", 3),
        (["cancel", "worker", "track"] * 4, 2.5, "PREPARING", 3),
        (["retry", "worker", "track"] * 4, 5000, "DELIVERED", 5),
    ],
)
def test_race(shop, actions, delay, expected, version):
    # Keep the due window before unrelated fixed-clock sales in this schema.
    shop.instant = shop.instant.replace(year=2020)
    token = shop.prepare()
    oid = UUID(shop.place(token, key="original").json()["order_id"])
    shop.instant += timedelta(seconds=delay)
    results = parallel(shop, actions, oid, token)
    if actions == ["worker"] * 2:
        assert sum(results) == 4
    for action, value in zip(actions, results, strict=True):
        if action == "cancel":
            assert value == (
                "cancellation_closed" if expected == "PREPARING" else "CANCELLED"
            )
        if action == "retry":
            assert value == "PLACED"
    with Session(shop.engine) as db:
        f = db.get(Fulfilment, oid)
        assert (f.status, f.version) == (expected, version)
        events = db.scalars(
            select(OrderEvent).filter_by(order_id=oid).order_by(OrderEvent.sequence)
        ).all()
        assert [x.sequence for x in events] == list(range(1, version + 1))
        assert len({x.status for x in events}) == version
        assert events[-1].status == expected
        if expected == "PREPARING":
            reconcile_due_orders(db, shop.instant + timedelta(days=1), 5)
            db.commit()


def test_bounded_batches(shop):
    shop.instant = shop.instant.replace(year=2019)
    ids = [UUID(shop.place(shop.prepare()).json()["order_id"]) for _ in range(20)]
    shop.instant += timedelta(days=1)
    with Session(shop.engine) as holder:
        holder.get(Fulfilment, ids[0], with_for_update=True)
        transitions = []
        timings = []
        for _ in range(4):
            start = perf_counter()
            with Session(shop.engine) as db, db.begin():
                transitions.append(reconcile_due_orders(db, shop.instant, 5))
            timings.append((perf_counter() - start) * 1000)
        assert transitions == [20, 20, 20, 16]
    with Session(shop.engine) as db, db.begin():
        assert reconcile_due_orders(db, shop.instant, 5) == 4
        assert reconcile_due_orders(db, shop.instant, 5) == 0
        assert (
            len(
                db.scalars(select(OrderEvent).where(OrderEvent.order_id.in_(ids))).all()
            )
            == 100
        )
    print(
        "batches n mean median p95 ms",
        len(timings),
        mean(timings),
        median(timings),
        max(timings),
    )


def test_worker_recovery(monkeypatch):
    calls = []

    def failing_once():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("temporary")
        return 1

    monkeypatch.setattr(simulator, "batch", failing_once)
    monkeypatch.setattr(simulator.settings, "order_simulator_poll_seconds", 0.1)
    monkeypatch.setattr(simulator.settings, "order_simulator_enabled", True)
    monkeypatch.setattr(simulator, "engine", object())

    async def run():
        async with simulator.lifespan(None):
            async with asyncio.timeout(3):
                while len(calls) < 2:
                    await asyncio.sleep(0.01)
        before = len(calls)
        await asyncio.sleep(0.15)
        assert len(calls) == before

    asyncio.run(run())
