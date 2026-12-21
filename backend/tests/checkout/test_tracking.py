from datetime import timedelta
from uuid import uuid4

import pytest
from app.models import Fulfilment, OrderEvent, User
from sqlalchemy import event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


def test_timeline(sale):
    first = sale.track().json()
    assert first["version"] == 1 and first["status"] == "PLACED"
    assert (
        first["original_eta_minutes"]
        == first["remaining_wall_seconds"]
        == sale.receipt["delivery"]["eta_minutes"]
    )
    assert (
        first["simulation_speed"] == 60 and first["accelerated"] and first["simulated"]
    )
    assert first["remaining_simulated_seconds"] == first["original_eta_minutes"] * 60
    events = first["timeline"]
    for sec, status in [
        (1, "ACCEPTED"),
        (2.5, "PREPARING"),
        (10, "OUT_FOR_DELIVERY"),
        (first["original_eta_minutes"], "DELIVERED"),
    ]:
        sale.instant = sale.instant.replace(
            hour=19, minute=0, second=0, microsecond=0
        ) + timedelta(seconds=sec)
        now = sale.track().json()
        assert now["status"] == status and now["version"] == len(events) + 1
        assert (
            now["timeline"][:-1] == events
            and now["timeline"][-1]["previous_status"] == events[-1]["status"]
        )
        events = now["timeline"]
    assert (
        now["terminal"]
        and not now["can_cancel"]
        and now["remaining_simulated_seconds"] == 0
    )
    assert sale.track().json() == now
    assert sale.place(sale.token, key="original").json() == sale.receipt
    assert sale.client.get(sale.path, headers=sale.h).json() == {
        "purchase": sale.receipt,
        "fulfilment": now,
    }


@pytest.mark.parametrize(
    "delay,status,version",
    [
        (0, "CANCELLED", 2),
        (1, "CANCELLED", 3),
        (2.5, "PREPARING", 3),
        (10, "OUT_FOR_DELIVERY", 4),
        (9999, "DELIVERED", 5),
    ],
)
def test_cutoff(sale, delay, status, version):
    sale.instant += timedelta(seconds=delay)
    r = sale.cancel(reason="Changed my mind")
    if status == "CANCELLED":
        assert r.status_code == 200 and r.json()["remaining_wall_seconds"] is None
        sale.instant += timedelta(days=1)
        assert (
            sale.cancel(reason="another reason").json()
            == r.json()
            == sale.track().json()
        )
        assert r.json()["timeline"][-1]["reason"] == "Changed my mind"
    else:
        assert (
            r.status_code == 409 and r.json()["error"]["code"] == "cancellation_closed"
        )
    with Session(sale.engine) as db:
        f = db.get(Fulfilment, sale.oid)
        assert (f.status, f.version) == (status, version)
        assert (
            len(db.scalars(select(OrderEvent).filter_by(order_id=sale.oid)).all())
            == version
        )
    assert sale.place(sale.token, key="original").json() == sale.receipt


def test_isolation(sale):
    other = sale.fresh()
    for suffix in ["", "/track", "/cancel"]:
        method = "POST" if suffix == "/cancel" else "GET"
        for oid in [sale.oid, uuid4()]:
            r = sale.client.request(method, f"/api/orders/{oid}{suffix}", headers=other)
            assert (
                r.status_code == 404 and r.json()["error"]["code"] == "order_not_found"
            )
        assert sale.client.request(method, sale.path + suffix).status_code == 401
        assert (
            sale.client.request(
                method, "/api/orders/wrong" + suffix, headers=sale.h
            ).status_code
            == 422
        )
    assert sale.client.get("/api/orders", headers=other).json()["items"] == []
    assert sale.client.get("/api/orders").status_code == 401
    assert sale.track().json()["version"] == 1
    with Session(sale.engine) as db:
        db.get(User, sale.uid).active = False
        db.commit()
    assert sale.track().status_code == sale.cancel().status_code == 401


def test_pagination(sale):
    for _ in range(2):
        assert sale.place(sale.prepare()).is_success

    def page(params):
        return sale.client.get("/api/orders", params=params, headers=sale.h)

    first = page({"page_size": 2}).json()
    last = page({"page_size": 2, "page": 2}).json()
    assert first["has_more"] and not last["has_more"]
    ids = [row["purchase"]["order_id"] for row in first["items"] + last["items"]]
    assert len(set(ids)) == 3 and ids == sorted(ids, reverse=True)
    for invalid in [
        {"page": 0},
        {"page_size": 51},
        {"user_id": "x"},
        [("page", 1), ("page", 2)],
    ]:
        assert page(invalid).status_code == 422


def test_malformed(sale):
    for key in [
        "user_id",
        "owner_id",
        "status",
        "refund_amount",
        "force_cancel",
        "current_time",
        "simulation_speed",
    ]:
        assert sale.cancel(**{key: 1}).status_code == 422
    for reason in [42, False, [], {}, "  ", "x" * 241, "ab\x00cd", "ab\ncd"]:
        assert sale.cancel(reason=reason).status_code == 422
    assert (
        sale.client.post(sale.path + "/cancel", headers=sale.h).json()["status"]
        == "CANCELLED"
    )


@pytest.mark.parametrize("cancel", [True, False])
def test_update_failure(sale, cancel):
    def fail(*args):
        raise RuntimeError("fixture failure")

    event.listen(Fulfilment, "after_update", fail)
    try:
        if not cancel:
            sale.instant += timedelta(days=1)
        assert (sale.cancel() if cancel else sale.track()).status_code == 500
    finally:
        event.remove(Fulfilment, "after_update", fail)
    with Session(sale.engine) as db:
        assert db.get(Fulfilment, sale.oid).version == 1
        assert (
            len(db.scalars(select(OrderEvent).filter_by(order_id=sale.oid)).all()) == 1
        )


@pytest.mark.parametrize("cancel", [False, True])
def test_no_resumption(sale, cancel):
    if cancel:
        assert sale.cancel().status_code == 200
    else:
        sale.instant += timedelta(days=1)
        assert sale.track().json()["status"] == "DELIVERED"
    before = sale.track().json()
    with Session(sale.engine) as db, pytest.raises(IntegrityError):
        f = db.get(Fulfilment, sale.oid)
        f.status = "ACCEPTED"
        f.next_at = f.preparing_at
        f.version = 2
        f.cancelled_at = None
        db.commit()
    assert sale.track().json() == before
