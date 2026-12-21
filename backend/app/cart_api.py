from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import Field

from .cart import CartError
from .cart_schemas import Add, CartView, Constraints, Mutation, SetQuantity, Swap
from .cart_service import CartService
from .security import DB, Current


async def check_input(request: Request):
    if request.method != "DELETE" and request.query_params:
        raise CartError("invalid_input", 422)
    if request.method in {"GET", "DELETE"} and await request.body():
        raise CartError("invalid_input", 422)
    if (
        len(request.headers.getlist("Idempotency-Key")) > 1
        or len(request.query_params.getlist("expected_version")) > 1
    ):
        raise CartError("invalid_input", 422)


router = APIRouter(
    prefix="/api/cart", tags=["Cart"], dependencies=[Depends(check_input)]
)
Key = Annotated[
    str | None, Header(alias="Idempotency-Key", pattern=r"^[A-Za-z0-9._:-]{1,128}$")
]


class DeleteParams(Mutation):
    expected_version: int | None = Field(None, ge=0, le=2**63 - 1)


def cart_service(db: DB, user: Current):
    return CartService(db, user)


def tracked_service(
    request: Request, service: Annotated[CartService, Depends(cart_service)]
):
    request.state.service = service
    return service


Service = Annotated[CartService, Depends(tracked_service)]


@router.get("")
def view(service: Service) -> CartView:
    return service.view_cart()


@router.post("/items")
def add(service: Service, data: Add, key: Key = None) -> CartView:
    """Increment a dish quantity or create the line."""
    return service.add_to_cart(data, key)


@router.patch("/items/{item_id}")
def update(
    item_id: UUID, service: Service, data: SetQuantity, key: Key = None
) -> CartView:
    """Set absolute quantity."""
    return service.update_cart_item(item_id, data, key)


@router.delete("/items/{item_id}")
def remove(
    item_id: UUID,
    service: Service,
    data: Annotated[DeleteParams, Query()],
    key: Key = None,
) -> CartView:
    return service.remove_cart_item(item_id, data, key)


@router.post("/swap")
def swap(service: Service, data: Swap, key: Key = None) -> CartView:
    """Replace the whole selected line atomically. Merge with an existing target."""
    return service.swap_cart_item(data, key)


@router.patch("/constraints")
def constrain(service: Service, data: Constraints, key: Key = None) -> CartView:
    """Tighten order restrictions or set a paired delivery point."""
    return service.update_cart_constraints(data, key)


@router.delete("")
def clear(
    service: Service, data: Annotated[DeleteParams, Query()], key: Key = None
) -> CartView:
    """Remove all items and release the restaurant. Preserve temporary policy."""
    return service.clear_cart(data, key)
