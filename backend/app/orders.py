"""Owner-scoped reads and cancellation. Every public command owns its transaction."""

from datetime import UTC, datetime
from math import ceil
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.orm import Session

from .cart import CartError
from .checkout import Placed, historical
from .fulfilment import CANCELLABLE, Status, advance, reconcile_order, utc_now
from .models import Fulfilment, Order, OrderEvent, User
from .schemas import Input


class Cancellation(Input):
    reason: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True,
                min_length=1,
                max_length=240,
                pattern=r"^[^\x00-\x1f\x7f]+$",
            ),
        ]
        | None
    ) = None


class Page(Input):
    page: int = Field(1, ge=1, le=10000)
    page_size: int = Field(10, ge=1, le=50)


class Event(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    sequence: int
    previous_status: Status | None
    status: Status
    event_type: Literal["placement", "progression", "cancellation"]
    source: Literal["checkout", "simulator", "customer", "migration"]
    effective_at: datetime
    recorded_at: datetime
    reason: str | None


class Tracking(BaseModel):
    order_id: UUID
    reference: str
    restaurant_id: str
    restaurant_name: str
    placed_at: datetime
    status: Status
    version: int
    timeline: list[Event]
    original_eta_minutes: int
    estimated_completion_at: datetime
    remaining_simulated_seconds: int | None
    remaining_wall_seconds: int | None
    simulated: Literal[True] = True
    simulation_speed: int
    accelerated: bool
    can_cancel: bool
    terminal: bool
    cancelled_at: datetime | None


class Details(BaseModel):
    purchase: Placed
    fulfilment: Tracking


class History(BaseModel):
    items: list[Details]
    page: int
    page_size: int
    has_more: bool


class OrderService:
    def __init__(self, db: Session, user: User, clock=utc_now):
        self.db = db
        self.uid = user.id
        self.clock = clock

    def get_order(self, order_id: UUID) -> Details:
        return self._read(order_id=order_id).items[0]

    def track_order(self, order_id: UUID) -> Tracking:
        return self.get_order(order_id).fulfilment

    def list_orders(self, page: int = 1, page_size: int = 10) -> History:
        return self._read(params=Page(page=page, page_size=page_size))

    def cancel_order(self, order_id: UUID, reason: str | None = None) -> Tracking:
        return (
            self._read(order_id=order_id, cancel=Cancellation(reason=reason))
            .items[0]
            .fulfilment
        )

    def _read(self, *, order_id=None, params=None, cancel=None):
        try:
            result, late = self._locked(order_id, params, cancel)
            # Even a late cancellation must persist the already-due steps.
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        if late:
            raise CartError(
                "cancellation_closed",
                current_status=result.items[0].fulfilment.status,
                next_action="track_order",
            )
        return result

    def _locked(self, order_id, params, cancel):
        db = self.db
        query = (
            select(Order, Fulfilment)
            .join(Fulfilment)
            .where(Order.user_id == self.uid)
            .order_by(Order.created_at.desc(), Order.id.desc())
            .with_for_update(of=Fulfilment)
            .execution_options(populate_existing=True)
        )
        if params is None:
            params = Page(page_size=1)
            query = query.where(Order.id == order_id)
        else:
            # PostgreSQL locks skipped rows with OFFSET on a locking SELECT.
            ids = (
                select(Order.id)
                .where(Order.user_id == self.uid)
                .order_by(Order.created_at.desc(), Order.id.desc())
                .offset((params.page - 1) * params.page_size)
                .limit(params.page_size + 1)
            )
            query = query.where(Order.id.in_(ids))
        rows = db.execute(query).all()
        if order_id is not None and not rows:
            raise CartError("order_not_found", 404)
        instant = self.clock().astimezone(UTC)
        late = False
        current = rows[: params.page_size]
        for _, state in current:
            reconcile_order(db, state, instant)
            if cancel is not None and state.status != Status.CANCELLED:
                if state.status in CANCELLABLE:
                    state.reason = cancel.reason
                    state.cancelled_at = max(instant, state.changed_at)
                    advance(
                        db,
                        state,
                        Status.CANCELLED,
                        None,
                        state.cancelled_at,
                        state.cancelled_at,
                    )
                else:
                    late = True
        events = {order.id: [] for order, _ in current}
        if events:
            for row in db.scalars(
                select(OrderEvent)
                .where(OrderEvent.order_id.in_(events))
                .order_by(OrderEvent.order_id, OrderEvent.sequence)
            ):
                events[row.order_id].append(Event.model_validate(row))
        items = [details(order, f, events[order.id], instant) for order, f in current]
        return History(
            items=items, has_more=len(rows) > params.page_size, **params.model_dump()
        ), late


def details(order, state, timeline, instant):
    purchase = historical(order)
    remaining = max(0, (state.completion_at - instant).total_seconds())
    if state.status == Status.DELIVERED:
        remaining = 0
    cancelled = state.status == Status.CANCELLED
    return Details(
        purchase=purchase,
        fulfilment=Tracking(
            order_id=order.id,
            reference=purchase.reference,
            restaurant_id=order.restaurant_id,
            restaurant_name=purchase.restaurant_name,
            placed_at=purchase.created_at,
            status=state.status,
            version=state.version,
            timeline=timeline,
            original_eta_minutes=purchase.delivery.eta_minutes,
            estimated_completion_at=state.completion_at.astimezone(UTC),
            remaining_simulated_seconds=None
            if cancelled
            else ceil(remaining * state.speed),
            remaining_wall_seconds=None if cancelled else ceil(remaining),
            simulation_speed=state.speed,
            accelerated=state.speed > 1,
            can_cancel=state.status in CANCELLABLE,
            terminal=state.next_at is None,
            cancelled_at=state.cancelled_at,
        ),
    )
