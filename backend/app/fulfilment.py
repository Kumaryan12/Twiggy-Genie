"""Persistent delivery schedule and state transitions. Caller owns the transaction."""

from datetime import UTC, datetime, timedelta
from enum import StrEnum

from sqlalchemy import select

from .db import settings
from .models import Fulfilment


class Status(StrEnum):
    PLACED = "PLACED"
    ACCEPTED = "ACCEPTED"
    PREPARING = "PREPARING"
    OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
    DELIVERED = "DELIVERED"
    CANCELLED = "CANCELLED"


CANCELLABLE = {Status.PLACED, Status.ACCEPTED}
STEPS = {
    Status.PLACED: (Status.ACCEPTED, "preparing_at"),
    Status.ACCEPTED: (Status.PREPARING, "dispatch_at"),
    Status.PREPARING: (Status.OUT_FOR_DELIVERY, "completion_at"),
    Status.OUT_FOR_DELIVERY: (Status.DELIVERED, None),
}


def utc_now():
    return datetime.now(UTC)


def schedule(start, prep_minutes, travel_minutes, speed):
    if prep_minutes <= 0 or travel_minutes < 0 or not 1 <= speed <= 3600:
        raise ValueError("Invalid schedule")
    prep = timedelta(minutes=prep_minutes) / speed
    travel = timedelta(minutes=travel_minutes) / speed
    return start + prep / 10, start + prep / 4, start + prep, start + prep + travel


def initialize(db, order):
    eta = order.snapshot["summary"]["delivery"]
    speed = settings.order_simulation_speed
    start = order.created_at.astimezone(UTC)
    accept, prepare, dispatch, end = schedule(
        start, eta["prep_minutes"], eta["travel_minutes"], speed
    )
    state = Fulfilment(
        order_id=order.id,
        status=Status.PLACED,
        version=1,
        speed=speed,
        accepted_at=accept,
        preparing_at=prepare,
        dispatch_at=dispatch,
        completion_at=end,
        next_at=accept,
        created_at=start,
        updated_at=start,
        changed_at=start,
    )
    db.add(state)
    db.flush()


def advance(db, state, status, due, effective, instant):
    state.status = status
    state.next_at = due
    state.version += 1
    state.changed_at = effective
    state.updated_at = instant
    # One SQL update per boundary. The database appends the corresponding event.
    db.flush()


def reconcile_order(db, state, instant):
    before = state.version
    while state.next_at is not None and state.next_at <= instant:
        status, field = STEPS[state.status]
        advance(
            db,
            state,
            status,
            getattr(state, field) if field else None,
            state.next_at,
            instant,
        )
    return state.version - before


def reconcile_due_orders(db, instant, batch_size):
    if not 1 <= batch_size <= 500:
        raise ValueError("Invalid batch size")
    due = db.scalars(
        select(Fulfilment)
        .where(Fulfilment.next_at <= instant)
        .order_by(Fulfilment.next_at, Fulfilment.order_id)
        .limit(batch_size)
        .with_for_update(skip_locked=True)
        .execution_options(populate_existing=True)
    ).all()
    return sum(reconcile_order(db, row, instant) for row in due)
