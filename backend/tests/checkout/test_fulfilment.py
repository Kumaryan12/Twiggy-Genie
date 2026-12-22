from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from app.db import Settings, settings
from app.fulfilment import reconcile_order, schedule
from app.models import Fulfilment, Order, OrderEvent
from hypothesis import given
from hypothesis import settings as examples
from hypothesis import strategies as st
from pydantic import ValidationError
from sqlalchemy import event, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


@examples(max_examples=100, derandomize=True, database=None)
@given(st.integers(1, 180), st.integers(0, 1440), st.integers(1, 3600))
def test_ordered_schedule(prep, travel, speed):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    a, b, c, d = schedule(start, prep, travel, speed)
    assert start <= a <= b <= c <= d
    assert abs((d - start).total_seconds() - (prep + travel) * 60 / speed) < 0.000002
    assert (d == c) == (travel == 0)


@pytest.mark.parametrize(
    "field,value",
    [
        ("order_simulation_speed", 0),
        ("order_simulation_speed", 3601),
        ("order_simulator_enabled", "nope"),
        ("order_simulator_poll_seconds", float("inf")),
        ("order_simulator_batch_size", 501),
    ],
)
def test_settings(field, value):
    with pytest.raises(ValidationError):
        Settings(**{field: value})


def placed(shop):
    return UUID(shop.place(shop.prepare()).json()["order_id"])


def test_backfill(shop):
    oid = placed(shop)
    with shop.engine.connect() as conn:
        outer = conn.begin()
        cfg = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
        cfg.attributes["connection"] = conn

        def original():
            return conn.execute(
                text(
                    "select to_jsonb(o),to_jsonb(i),to_jsonb(c),to_jsonb(t) from orders o join order_items i on i.order_id=o.id join order_confirmations c on c.order_id=o.id join carts t on t.id=o.cart_id where o.id=:id"
                ),
                {"id": oid},
            ).one()

        before = original()
        command.downgrade(cfg, "c61f9182a040")
        assert original() == before
        command.upgrade(cfg, "head")
        revision = ScriptDirectory.from_config(cfg).get_revision("d74e1f9027b1").module
        from alembic.migration import MigrationContext
        from alembic.operations import Operations

        with Operations.context(MigrationContext.configure(conn)):
            revision.backfill()
        assert original() == before
        rows = conn.execute(
            text(
                "select status,effective_at,recorded_at,source from order_events where order_id=:id order by sequence"
            ),
            {"id": oid},
        ).all()
        assert [x.status for x in rows] == [
            "PLACED",
            "ACCEPTED",
            "PREPARING",
            "OUT_FOR_DELIVERY",
            "DELIVERED",
        ]
        assert all(
            x.source == "migration" and x.recorded_at >= x.effective_at for x in rows
        )
        assert rows[0].effective_at == shop.clock()
        assert rows[-1].effective_at == shop.clock() + timedelta(
            seconds=before[0]["snapshot"]["summary"]["delivery"]["eta_minutes"]
        )
        outer.rollback()


def test_coincident_and_restart(shop, monkeypatch):
    monkeypatch.setattr(settings, "order_simulation_speed", 1)
    assert shop.client.patch(
        "/api/cart/constraints",
        headers=shop.h,
        json={"latitude": 13.04221, "longitude": 77.61355},
    ).is_success
    oid = placed(shop)
    monkeypatch.setattr(settings, "order_simulation_speed", 60)
    with Session(shop.engine) as db, db.begin():
        f = db.get(Fulfilment, oid, with_for_update=True)
        assert (
            f.speed == 1
            and f.completion_at == f.dispatch_at == shop.clock() + timedelta(minutes=10)
        )
        assert reconcile_order(db, f, f.preparing_at) == 2
    with Session(shop.engine) as db, db.begin():
        f = db.get(Fulfilment, oid, with_for_update=True)
        assert f.status == "PREPARING" and reconcile_order(db, f, f.completion_at) == 2
        assert reconcile_order(db, f, f.completion_at) == 0
        assert f.status == "DELIVERED" and f.version == 5 and f.next_at is None
        rows = db.scalars(
            select(OrderEvent).filter_by(order_id=oid).order_by(OrderEvent.sequence)
        ).all()
        assert len(rows) == 5 and rows[-1].effective_at == rows[-2].effective_at


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE order_events SET status='DELIVERED' WHERE order_id=:oid",
        "DELETE FROM order_events WHERE order_id=:oid",
        "UPDATE order_fulfilments SET speed=speed+1 WHERE order_id=:oid",
        "UPDATE order_fulfilments SET version=2,status='DELIVERED',changed_at=next_at,next_at=NULL WHERE order_id=:oid",
        "DELETE FROM order_fulfilments WHERE order_id=:oid",
        "INSERT INTO order_events SELECT gen_random_uuid(),order_id,2,status,'ACCEPTED',event_type,source,effective_at,recorded_at,reason FROM order_events WHERE order_id=:oid",
    ],
)
def test_db_guards(shop, sql):
    oid = placed(shop)
    with Session(shop.engine) as db, pytest.raises(IntegrityError):
        db.execute(text(sql), {"oid": oid})


@pytest.mark.parametrize("stage", ["before_insert", "before_commit", "event"])
def test_initialize_failure(shop, stage):
    token = shop.prepare()

    def fail(*args):
        raise RuntimeError("rollback test")

    target = Fulfilment if stage == "before_insert" else Session
    if stage == "event":
        # Install only in the unique disposable schema, then remove.
        with shop.engine.begin() as conn:
            conn.execute(
                text(
                    "CREATE TRIGGER test_failure BEFORE INSERT ON order_events FOR EACH ROW EXECUTE FUNCTION protect_checkout_history()"
                )
            )
    else:
        event.listen(target, stage, fail)
    try:
        assert shop.place(token, key="placement").status_code == 500
    finally:
        if stage == "event":
            with shop.engine.begin() as conn:
                conn.execute(text("DROP TRIGGER test_failure ON order_events"))
        else:
            event.remove(target, stage, fail)
    with Session(shop.engine) as db:
        assert db.scalar(select(Order).filter_by(user_id=shop.uid)) is None
    assert shop.place(token, key="placement").status_code == 200
