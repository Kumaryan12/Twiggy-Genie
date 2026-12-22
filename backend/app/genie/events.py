"""Only deterministic controller fields can cross the journal boundary."""

from typing import Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field

from .client import ALL

LABELS = {
    "reorder_last": "Checking your last delivered meal",
    "view_cart": "Checking your cart",
    "search_restaurants": "Searching available restaurants",
    "get_menu": "Checking the menu",
    "get_dish": "Checking a dish",
    "update_cart_constraints": "Applying your restrictions",
    "preview_order": "Reviewing the order",
    "track_order": "Tracking your order",
    "list_orders": "Finding recent orders",
    "cancel_order": "Requesting cancellation",
    "clear_cart": "Clearing your cart",
    "add_to_cart": "Adding to your basket",
    "update_cart_item": "Updating quantity",
    "remove_cart_item": "Removing a dish",
    "swap_cart_item": "Replacing a dish",
}


class Event(TypedDict):
    type: str
    sequence: int
    timestamp: str
    payload: dict


class Empty(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class Timing(Empty):
    duration_ms: float = Field(ge=0)


class Retry(Empty):
    delay_ms: int = Field(ge=0, le=15000)


class Revision(Empty):
    version: int = Field(ge=0)


class Pending(Empty):
    kind: Literal["purchase", "preference", "clear", "cancel"]


class Complete(Empty):
    status: Literal["completed", "clarification", "awaiting_approval"]


class Failure(Empty):
    status: Literal["stopped"]


SHAPES = {
    "turn.started": Empty,
    "model.started": Empty,
    "model.finished": Timing,
    "model.retry": Retry,
    "tool.started": Empty,
    "tool.completed": Timing,
    "tool.failed": Timing,
    "approval.required": Pending,
    "cart.updated": Revision,
    "turn.completed": Complete,
    "turn.failed": Failure,
}


def checked(kind, payload):
    fields = payload.copy()
    if kind.startswith("tool."):
        name = fields.pop("tool")
        label = fields.pop("label")
        legacy = (
            name
            in {"add_to_cart", "update_cart_item", "remove_cart_item", "swap_cart_item"}
            and label == "Updating your cart"
        )
        if (
            name not in ALL
            or name == "place_order"
            or (not legacy and label != LABELS[name])
        ):
            raise ValueError("invalid tool event")
    SHAPES[kind].model_validate(fields)
    return payload
