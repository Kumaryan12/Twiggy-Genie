from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Query, Request, Response
from pydantic import Field

from . import streams
from .cart import CartError
from .cart_api import Key
from .cart_schemas import Mutation
from .checkout import Checkout, Placed, Preview
from .genie_api import Owner
from .orders import Cancellation, Details, History, OrderService, Page, Tracking
from .schemas import Input
from .security import DB, Current

router = APIRouter(prefix="/api/orders", tags=["Checkout"])


class Placement(Input):
    confirmation_id: str = Field(min_length=1, max_length=128, repr=False)


def checkout(db: DB, user: Current):
    return Checkout(db, user)


def track(request: Request, service: Annotated[Checkout, Depends(checkout)]):
    if len(request.headers.getlist("Idempotency-Key")) > 1:
        raise CartError("invalid_input", 422)
    request.state.checkout = service
    return service


Service = Annotated[Checkout, Depends(track)]


@router.post("/preview")
def preview(data: Mutation, service: Service) -> Preview:
    return service.preview_order(data.expected_version)


@router.post("/place", responses={202: {"model": Preview}})
def place(
    data: Placement, service: Service, response: Response, key: Key = None
) -> Placed | Preview:
    result = service.place_order(data.confirmation_id, key)
    if isinstance(result, Preview):
        response.status_code = 202
    response.headers["Idempotency-Replayed"] = str(service.replayed).lower()
    if service.validation_ms is not None:
        response.headers["Server-Timing"] = f"validation;dur={service.validation_ms}"
    return result


def orders(db: DB, user: Current):
    return OrderService(db, user)


Orders = Annotated[OrderService, Depends(orders)]


@router.get("")
def history(params: Annotated[Page, Query()], service: Orders) -> History:
    return service.list_orders(params.page, params.page_size)


@router.get("/{order_id}")
def details(order_id: UUID, service: Orders) -> Details:
    return service.get_order(order_id)


@router.get("/{order_id}/events")
async def events(request: Request, order_id: UUID, user: Owner):
    return await streams.subscribe(request, user, None, order_id)


@router.get("/{order_id}/track")
def tracking(order_id: UUID, service: Orders) -> Tracking:
    return service.track_order(order_id)


optional_cancellation = Body(default_factory=Cancellation)


@router.post("/{order_id}/cancel")
def cancel(
    order_id: UUID,
    service: Orders,
    data: Cancellation = optional_cancellation,
) -> Tracking:
    return service.cancel_order(order_id, data.reason)
