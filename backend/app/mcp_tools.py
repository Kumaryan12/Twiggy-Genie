"""Allowlisted MCP surface. Only domain services decide commerce outcomes."""

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from time import perf_counter
from uuid import UUID

from anyio import to_thread
from mcp import MCPError, types
from pydantic import Field, ValidationError, create_model
from sqlalchemy.orm import Session

from .cart import CartError
from .cart_schemas import Add, Constraints, DishID, Mutation, Reorder, SetQuantity, Swap
from .cart_service import CartService
from .catalogue import Discovery, DiscoveryError, Filters
from .checkout import Checkout, Placed
from .delivery import now
from .models import User
from .orders import Cancellation, OrderService, Page
from .schemas import Input, Name


class SearchQuery(Filters):
    venue_name: Name | None = None
    dish_name: Name | None = None


class MenuQuery(Filters):
    restaurant_id: str = Field(pattern=r"^R[0-9]{3}$")


class DishQuery(Filters):
    dish_id: DishID


class Key(Input):
    idempotency_key: str | None = Field(
        None,
        pattern=r"^[A-Za-z0-9._:-]{1,128}$",
        description="Reuse only for retries of this exact operation.",
    )


class Placement(Key):
    confirmation_id: str = Field(min_length=1, max_length=128, repr=False)


class Item(Mutation):
    item_id: UUID


class Quantity(Item, SetQuantity):
    pass


class Track(Input):
    order_id: UUID


class Cancel(Track, Cancellation):
    pass


@dataclass(frozen=True)
class Tool:
    model: type[Input]
    description: str
    category: str
    destructive: bool = False
    idempotent: bool = False

    def definition(self, name):
        model = self.model
        if self.category == "mutation":
            model = create_model(name, __base__=(model, Key))
        return types.Tool(
            name=name,
            description=self.description,
            input_schema=model.model_json_schema(),
            annotations=types.ToolAnnotations(
                read_only_hint=self.category == "discovery",
                destructive_hint=self.destructive,
                idempotent_hint=self.idempotent,
                open_world_hint=False,
            ),
        )


TEMP = " Filters are temporary. Persist order allergies and limits with update_cart_constraints before adding."
TOOLS = {
    "search_restaurants": Tool(
        SearchQuery,
        "Find restaurants and qualifying dishes. Whole INR limits, minutes for ETA, ratings and spice 0–5."
        + TEMP,
        "discovery",
        idempotent=True,
    ),
    "get_menu": Tool(
        MenuQuery,
        "Browse compatible dishes by restaurant ID. Closed entries in availability=all cannot be ordered."
        + TEMP,
        "discovery",
        idempotent=True,
    ),
    "get_dish": Tool(
        DishQuery,
        "Check a single official dish ID against current eligibility." + TEMP,
        "discovery",
        idempotent=True,
    ),
    "add_to_cart": Tool(
        Add,
        "Increment dish quantity by 1–20 after persisting order restrictions. Use a retry key. On conflict view_cart.",
        "mutation",
    ),
    "reorder_last": Tool(
        Reorder,
        "Copy the latest delivered basket or a uniquely repeated dish into an empty cart using current prices and restrictions. No order is created.",
        "mutation",
    ),
    "view_cart": Tool(
        Input,
        "Read current prices in paise, limits and violations. Initializes an empty cart if absent.",
        "cart",
        idempotent=True,
    ),
    "preview_order": Tool(
        Mutation,
        "Revalidate cart, return total in paise and expiring confirmation. Supersedes previous previews. Show summary and wait for user decision.",
        "checkout",
        True,
    ),
    "place_order": Tool(
        Placement,
        "Submit only after approval of preview. Above INR 2000 await a separate second decision before submitting continuation with a new key. Re-preview stale carts.",
        "checkout",
        True,
    ),
    "track_order": Tool(
        Track,
        "Reconcile and read current simulated status and cancellation eligibility by order UUID.",
        "fulfilment",
    ),
    "cancel_order": Tool(
        Cancel,
        "Cancel an owned order before PREPARING. Repeat safely. If cancellation_closed, track instead. No real refunds.",
        "fulfilment",
        True,
        True,
    ),
    "update_cart_item": Tool(
        Quantity,
        "Set absolute item quantity 1–20. Use remove_cart_item for deletion.",
        "mutation",
        True,
        True,
    ),
    "remove_cart_item": Tool(
        Item,
        "Delete one cart line by item UUID. Refresh cart if missing.",
        "mutation",
        True,
        True,
    ),
    "swap_cart_item": Tool(
        Swap,
        "Atomically replace a cart item with another dish and specified quantity. Policy failures preserve original.",
        "mutation",
        True,
    ),
    "clear_cart": Tool(
        Mutation,
        "Remove all items. Check remaining cart constraints before adding.",
        "mutation",
        True,
        True,
    ),
    "update_cart_constraints": Tool(
        Constraints,
        "Persist order restrictions before adding. Whole INR, ETA minutes, spice 0–5, paired coordinates. Cannot relax saved restrictions. Review invalid items.",
        "mutation",
        True,
    ),
    "list_orders": Tool(
        Page,
        "Find owned order UUIDs with reconciled fulfilment, newest first.",
        "fulfilment",
    ),
}
DEFINITIONS = {name: t.definition(name) for name, t in TOOLS.items()}


def dispatch(db, user, name, data, key):
    category = TOOLS[name].category
    if category == "discovery":
        return Discovery(db, user, now()).discover(
            data,
            rid=getattr(data, "restaurant_id", None),
            did=getattr(data, "dish_id", None),
            venue_name=getattr(data, "venue_name", None),
            dish_name=getattr(data, "dish_name", None),
        ), False
    if category == "fulfilment":
        return getattr(OrderService(db, user, clock=now), name)(
            **data.model_dump()
        ), False
    if category == "checkout":
        checkout = Checkout(db, user, clock=now)
        if name == "preview_order":
            return checkout.preview_order(data.expected_version), False
        return checkout.place_order(
            data.confirmation_id, data.idempotency_key
        ), checkout.replayed
    cart = CartService(db, user, clock=now)
    if name == "view_cart":
        return cart.view_cart(), False
    method = getattr(cart, name)
    if isinstance(data, Item):
        model = SetQuantity if isinstance(data, Quantity) else Mutation
        result = method(
            data.item_id, model(**data.model_dump(exclude={"item_id"})), key
        )
    else:
        result = method(data, key)
    return result, cart.replayed


def execute(engine, uid, name, args):
    tool = TOOLS[name]
    key = None
    try:
        if tool.category == "mutation" and "idempotency_key" in args:
            key = Key(idempotency_key=args.pop("idempotency_key")).idempotency_key
        data = tool.model.model_validate_json(json.dumps(args), strict=True)
    except ValidationError:
        code = (
            "confirmation_required"
            if name == "place_order" and "confirmation_id" not in args
            else "invalid_input"
        )
        return {"outcome": "error", "error": {"code": code}}
    try:
        with Session(engine, expire_on_commit=False) as db:
            user = db.get(User, uid)
            if not user or not user.active:
                raise CartError("invalid_token", 401)
            result, replayed = dispatch(db, user, name, data, key)
            body = result.model_dump(mode="json")
            body.update(outcome="success", replayed=replayed)
            if tool.category == "checkout":
                body.update(
                    outcome=result.status,
                    order_created=isinstance(result, Placed) and not replayed,
                )
            return body
    except (CartError, DiscoveryError) as exc:
        return {
            "outcome": "error",
            "error": {"code": exc.code, **getattr(exc, "details", {})},
        }


async def list_tools(ctx, params):
    return types.ListToolsResult(tools=list(DEFINITIONS.values()))


async def call_tool(ctx, params):
    state = ctx.request.state
    name = params.name
    start = perf_counter()
    tool = TOOLS.get(name)
    trace = {
        "event": "mcp_tool",
        "request_id": state.correlation,
        "protocol": ctx.protocol_version,
        "tool": name if tool else "unknown",
        "category": tool.category if tool else "protocol",
        "actor": hashlib.sha256(state.uid.bytes).hexdigest()[:16],
        "started": datetime.now(UTC).isoformat(),
    }
    try:
        body = (
            await to_thread.run_sync(
                execute, state.engine, state.uid, name, dict(params.arguments or {})
            )
            if tool
            else {"outcome": "error", "error": {"code": "unknown_tool"}}
        )
    except Exception:  # noqa: BLE001 - suppress exception text and SQL parameters
        body = {"outcome": "error", "error": {"code": "internal_error"}}
    code = body.get("error", {}).get("code")
    trace.update(
        duration_ms=round((perf_counter() - start) * 1000, 2),
        outcome=body["outcome"],
        code=code,
        replayed=body.get("replayed", False),
    )
    logging.getLogger("twiggy").info(json.dumps(trace))
    if not tool:
        raise MCPError(code=-32602, message="Unknown tool")
    return types.CallToolResult(
        content=[
            types.TextContent(type="text", text=json.dumps(body, ensure_ascii=False))
        ],
        structured_content=body,
        is_error=code is not None,
    )
