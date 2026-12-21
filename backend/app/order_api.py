from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from pydantic import Field

from .cart import CartError
from .cart_api import Key
from .cart_schemas import Mutation
from .checkout import Checkout, Placed, Preview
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
