from concurrent.futures import ThreadPoolExecutor
from math import ceil
from statistics import mean, median
from threading import Barrier
from time import perf_counter, sleep

import pytest
from app.cart import CartError
from app.cart_schemas import Add
from app.cart_service import CartService
from app.checkout import Checkout, Placed, Preview
from app.models import (
    Confirmation,
    Dish,
    Order,
    Profile,
    Restaurant,
    User,
    UserAllergen,
)
from sqlalchemy import select, text
from sqlalchemy.orm import Session


def call(shop, fn):
    with Session(shop.engine) as db:
        service = Checkout(db, db.get(User, shop.uid), shop.clock)
        try:
            return fn(service)
        except CartError as exc:
            return exc.code


def race(shop, n, fn):
    gate = Barrier(n, timeout=18)

    def worker(i):
        def work(s):
            gate.wait()
            start = perf_counter()
            try:
                value = fn(s, i)
            except CartError as exc:
                value = exc.code
            return value, 1000 * (perf_counter() - start)

        return call(shop, work)

    with ThreadPoolExecutor(n) as pool:
        pairs = list(pool.map(worker, range(n), timeout=35))
    times = sorted(ms for _, ms in pairs)
    print(
        "checkout workers,mean,median,p95(ms)",
        n,
        *(round(v, 3) for v in (mean(times), median(times), times[ceil(n * 0.95) - 1])),
    )
    return [r for r, _ in pairs]


def count(shop):
    with Session(shop.engine) as db:
        return len(db.scalars(select(Order).filter_by(user_id=shop.uid)).all())


@pytest.mark.parametrize("n", [8, 16, 32])
def test_single_winner(shop, n):
    token = shop.prepare()
    results = race(shop, n, lambda s, i: s.place_order(token))
    assert sum(isinstance(x, Placed) for x in results) == count(shop) == 1
    assert results.count("confirmation_already_used") == n - 1


def test_lost_response(shop):
    token = shop.prepare()
    results = race(shop, 16, lambda s, i: s.place_order(token, "lost-response"))
    assert len({r.order_id for r in results}) == count(shop) == 1


def test_competing_previews(shop):
    shop.add()
    results = race(shop, 8, lambda s, i: s.preview_order())
    assert len({p.confirmation_id for p in results}) == 8
    attempts = race(shop, 8, lambda s, i: s.place_order(results[i].confirmation_id))
    assert attempts.count("confirmation_invalidated") == 7 and count(shop) == 1


def test_challenge_race(shop):
    token = shop.prepare(6)
    initial = race(shop, 8, lambda s, i: s.place_order(token))
    assert initial.count("confirmation_already_used") == 7 and count(shop) == 0
    challenge = next(x for x in initial if isinstance(x, Preview))
    final = race(shop, 16, lambda s, i: s.place_order(challenge.confirmation_id))
    assert final.count("confirmation_already_used") == 15 and count(shop) == 1


def test_retry_challenge(shop):
    token = shop.prepare(6)
    results = race(shop, 8, lambda s, i: s.place_order(token, "retry"))
    assert results.count("confirmation_already_used") == 7 and count(shop) == 0
    with Session(shop.engine) as db:
        rows = db.scalars(select(Confirmation).filter_by(user_id=shop.uid)).all()
        assert len(rows) == 2 and all(r.invalidated_at or r.consumed_at for r in rows)


@pytest.mark.parametrize(
    "change,code",
    [
        ("cart", "confirmation_cart_changed"),
        ("allergy", "allergen_conflict"),
        ("budget", "budget_exceeded"),
        ("price", "confirmation_snapshot_changed"),
        ("closure", "restaurant_closed"),
    ],
)
def test_writer_first(shop, change, code):
    assert shop.post("cart/items", {"dish_id": "D0003"}).is_success
    token = shop.preview().json()["confirmation_id"]
    with Session(shop.engine) as writer, ThreadPoolExecutor(1) as pool:
        pid = writer.scalar(text("select pg_backend_pid()"))
        restore = None
        if change == "cart":
            with Session(
                writer.connection(), join_transaction_mode="create_savepoint"
            ) as inner:
                CartService(inner, inner.get(User, shop.uid), shop.clock).add_to_cart(
                    Add(dish_id="D0003")
                )
        elif change in ("budget", "allergy"):
            profile = writer.get(Profile, shop.uid, with_for_update=True)
            if change == "budget":
                profile.budget_paise = 10000
            else:
                writer.add(UserAllergen(user_id=shop.uid, allergen="gluten"))
        elif change == "price":
            d = writer.get(Dish, "D0003", with_for_update=True)
            restore = (d, "price_paise", d.price_paise)
            d.price_paise += 100
        else:
            r = writer.get(Restaurant, "R001", with_for_update=True)
            restore = (r, "is_open", r.is_open)
            r.is_open = False
        writer.flush()
        future = pool.submit(call, shop, lambda s: s.place_order(token))
        try:
            deadline = perf_counter() + 5
            while not writer.scalar(
                text(
                    "SELECT EXISTS(SELECT FROM pg_stat_activity WHERE :pid=ANY(pg_blocking_pids(pid)))"
                ),
                {"pid": pid},
            ):
                assert perf_counter() < deadline
                sleep(0.01)
            assert not future.done()
            writer.commit()
            assert future.result(timeout=10) == code and count(shop) == 0
        finally:
            writer.rollback()
            if restore:
                setattr(*restore)
                writer.commit()
