"""Independent PostgreSQL sessions, test schema only."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from math import ceil
from statistics import mean, median
from threading import Barrier
from time import perf_counter, sleep
from uuid import UUID

import pytest
from app.cart import CartError
from app.cart_schemas import Add, Constraints, Mutation, SetQuantity, Swap
from app.cart_service import CartService
from app.delivery import IST
from app.models import Dish, Profile, User
from sqlalchemy import text
from sqlalchemy.orm import Session


def clock():
    return datetime(2026, 1, 1, 19, tzinfo=IST)


def owner(client, identity, budget=50000):
    h = identity(diet="nonveg", budget=budget)
    return UUID(client.get("/api/auth/me", headers=h).json()["id"])


def invoke(engine, uid, fn):
    with Session(engine) as db:
        service = CartService(db, db.get(User, uid), clock)
        try:
            return fn(service)
        except CartError as exc:
            return exc.code


def parallel(engine, uid, count, fn):
    barrier = Barrier(count, timeout=20)

    def task(n):
        def execute(service):
            barrier.wait()
            return fn(service, n)

        start = perf_counter()
        result = invoke(engine, uid, execute)
        return result, (perf_counter() - start) * 1000

    with ThreadPoolExecutor(max_workers=count) as pool:
        futures = [pool.submit(task, n) for n in range(count)]
        results = [f.result(timeout=40) for f in futures]
    timings = sorted(t for _, t in results)
    print(
        "workers,mean,median,p95(ms)",
        count,
        round(mean(timings), 3),
        round(median(timings), 3),
        round(timings[ceil(0.95 * count) - 1], 3),
    )
    return [r for r, _ in results]


@pytest.mark.parametrize("count", [8, 16, 32])
def test_budget_race(client, identity, seeded, count):
    uid = owner(client, identity, 1000)
    results = parallel(
        seeded, uid, count, lambda s, n: s.add_to_cart(Add(dish_id="D0001"))
    )
    assert results.count("budget_exceeded") == count - 2
    final = invoke(seeded, uid, lambda s: s.view_cart())
    assert (
        final.version == 2
        and final.items[0].quantity == 2
        and final.total_paise == 68600
    )


def test_first_retry(client, identity, seeded):
    uid = owner(client, identity)
    results = parallel(
        seeded, uid, 16, lambda s, n: s.add_to_cart(Add(dish_id="D0001"), "retry")
    )
    assert all(r == results[0] for r in results)
    assert invoke(seeded, uid, lambda s: s.view_cart()).items[0].quantity == 1


def test_limit(client, identity, seeded):
    uid = owner(client, identity)

    def fill(s):
        for i in range(1, 21):
            last = s.add_to_cart(Add(dish_id=f"D{i:04d}", quantity=5 if i != 20 else 4))
        return last

    initial = invoke(seeded, uid, fill)
    assert len(initial.items) == 20
    results = parallel(
        seeded, uid, 8, lambda s, n: s.add_to_cart(Add(dish_id=f"D{n + 1:04d}"))
    )
    assert results.count("cart_size_limit") == 7
    assert (
        sum(i.quantity for i in invoke(seeded, uid, lambda s: s.view_cart()).items)
        == 100
    )


def test_versioned_race(client, identity, seeded):
    uid = owner(client, identity)
    line = (
        invoke(seeded, uid, lambda s: s.add_to_cart(Add(dish_id="D0001")))
        .items[0]
        .item_id
    )

    def mutate(s, n):
        ops = [
            lambda: s.update_cart_item(
                line, SetQuantity(quantity=2, expected_version=1)
            ),
            lambda: s.swap_cart_item(
                Swap(
                    item_id=line,
                    replacement_dish_id="D0005",
                    quantity=1,
                    expected_version=1,
                )
            ),
            lambda: s.clear_cart(Mutation(expected_version=1)),
            lambda: s.update_cart_constraints(
                Constraints(exclude_allergens=["gluten"], expected_version=1)
            ),
        ]
        return ops[n % 4]()

    assert parallel(seeded, uid, 16, mutate).count("cart_version_conflict") == 15
    assert invoke(seeded, uid, lambda s: s.view_cart()).version == 2


@pytest.mark.parametrize("model", [Profile, Dish])
def test_wait_and_refresh(client, identity, seeded, model):
    uid = owner(client, identity, 500)
    with Session(seeded) as writer, ThreadPoolExecutor(max_workers=1) as pool:
        pid = writer.scalar(text("select pg_backend_pid()"))
        if model is Profile:
            writer.get(Profile, uid, with_for_update=True).budget_paise = 10000
        else:
            writer.get(Dish, "D0001", with_for_update=True).price_paise = 50100
        writer.flush()
        future = pool.submit(
            invoke, seeded, uid, lambda s: s.add_to_cart(Add(dish_id="D0001"))
        )
        try:
            deadline = perf_counter() + 4
            while not writer.scalar(
                text(
                    "SELECT EXISTS(SELECT FROM pg_stat_activity WHERE :pid=ANY(pg_blocking_pids(pid)))"
                ),
                {"pid": pid},
            ):
                assert perf_counter() < deadline
                sleep(0.01)
            start = perf_counter()
            sleep(0.1)
            assert not future.done()
            writer.commit()
            assert future.result(timeout=10) == "budget_exceeded"
            print(
                model.__name__,
                "observed blocking through completion ms",
                round((perf_counter() - start) * 1000, 3),
            )
        finally:
            writer.rollback()
            if model is Dish:
                writer.get(Dish, "D0001").price_paise = 34300
                writer.commit()
