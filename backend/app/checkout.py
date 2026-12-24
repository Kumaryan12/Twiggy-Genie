"""Request-scoped checkout. Call only with an authenticated principal."""

import json
import secrets
from datetime import UTC, datetime, timedelta
from time import perf_counter
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .cart import MAX_LINES, MAX_UNITS, CartError, load_catalogue, validate_cart
from .cart_schemas import Line, Rules
from .cart_service import digest, locked_contents
from .db import settings
from .delivery import Estimate, available, now
from .fulfilment import initialize
from .models import (
    Cart,
    CartConstraints,
    Confirmation,
    GroupOrder,
    Order,
    OrderItem,
    Profile,
    User,
)


class Summary(BaseModel):
    cart_id: UUID
    cart_version: int
    restaurant_id: str
    restaurant_name: str
    items: list[Line]
    subtotal_paise: int
    delivery_paise: int
    fees_paise: int
    total_paise: int
    effective_budget_paise: int
    effective_diet: str
    effective_allergens: list[str]
    constraints: Rules
    city: str
    address: str | None
    delivery: Estimate
    requires_additional_confirmation: bool


class Preview(Summary):
    confirmation_id: str = Field(repr=False)
    expires_at: datetime
    status: Literal["preview", "additional_confirmation_required"]


class Placed(Summary):
    order_id: UUID
    reference: str
    created_at: datetime
    status: Literal["PLACED"] = "PLACED"


def fingerprint(snapshot):
    return digest(
        json.dumps(snapshot, sort_keys=True, separators=(",", ":"), allow_nan=False)
    )


def snapshot_for(cart, profile, rules, saved, view, catalogue):
    venues, dishes, tags = catalogue
    r = venues[view.restaurant_id]
    summary = Summary(
        **view.model_dump(),
        cart_version=cart.version,
        city=profile.city,
        address=profile.address,
    )
    return {
        "user": str(profile.user_id),
        "summary": summary.model_dump(mode="json"),
        "total_paise": view.total_paise,
        "saved": {
            "diet": profile.diet,
            "budget": profile.budget_paise,
            "allergens": sorted(saved),
        },
        "profile_point": [profile.latitude, profile.longitude],
        "order_point": [rules.latitude, rules.longitude, rules.location_city],
        "venue": [
            r.is_open,
            r.opening_time.isoformat(),
            r.closing_time.isoformat(),
            r.lat,
            r.lng,
        ],
        "metadata": {
            k: {
                "diet": d.veg_type,
                "jain": d.jain_friendly,
                "known": d.allergens_known,
                "allergens": sorted(tags[k]) if d.allergens_known else None,
                "prep_minutes": d.prep_minutes,
                "spice": d.spice_level,
            }
            for k, d in dishes.items()
        },
    }


def historical(order):
    return Placed(
        **order.snapshot["summary"],
        order_id=order.id,
        reference=f"TG-{order.id.hex.upper()}",
        created_at=order.created_at.astimezone(UTC),
    )


class Checkout:
    def __init__(self, db: Session, user: User, clock=now):
        self.db = db
        self.uid = user.id
        self.clock = clock

    def preview_order(self, expected_version=None):
        return self._run(None, None, expected_version)

    def place_order(self, confirmation_id, key=None):
        if not confirmation_id:
            raise CartError("confirmation_required", 422)
        return self._run(digest(confirmation_id), digest(key) if key else None, None)

    def _run(self, token, key, version):
        self.replayed = False
        self.validation_ms = None
        self.superseded = False
        try:
            user = self.db.get(
                User, self.uid, with_for_update={"read": True}, populate_existing=True
            )
            if not user or not user.active:
                raise CartError("invalid_token", 401)
            profile = self.db.get(
                Profile, self.uid, with_for_update=True, populate_existing=True
            )
            if not profile:
                raise CartError("invalid_token", 401)
            result = self._resolve(profile, token, key, version)
            self.db.commit()
        except Exception:
            self.db.rollback()
            raise
        if isinstance(result, CartError):
            # A matching lost-challenge retry deliberately retires the child.
            raise result
        return result

    def _resolve(self, profile, token, key, version, allow_group=False):
        db = self.db
        start = perf_counter()
        receipt = None
        if token:
            # Profile serializes every writer for this owner. Resolve retries
            # before looking for an active cart, which may already be converted.
            if key:
                used = db.scalar(
                    select(Confirmation).filter_by(user_id=self.uid, key_digest=key)
                )
                if used and used.token_digest != token:
                    raise CartError("idempotency_conflict")
            receipt = db.scalar(
                select(Confirmation)
                .filter_by(user_id=self.uid, token_digest=token)
                .execution_options(populate_existing=True)
            )
            if not receipt:
                raise CartError("confirmation_not_found", 404)
            if receipt.consumed_at:
                if key and key == receipt.key_digest:
                    if receipt.order_id:
                        self.replayed = True
                        return historical(db.get(Order, receipt.order_id))
                    self._retire(Confirmation.parent_id == receipt.id)
                    return CartError(
                        "confirmation_already_used", next_action="preview_order"
                    )
                raise CartError(
                    "confirmation_already_used", next_action="preview_order"
                )
            self._check_time(receipt, self.clock())
        cart = db.scalar(
            select(Cart)
            .filter_by(user_id=self.uid, status="active")
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if receipt and (
            not cart
            or (cart.id, cart.version) != (receipt.cart_id, receipt.cart_version)
        ):
            raise CartError("confirmation_cart_changed", next_action="preview_order")
        if not cart:
            raise CartError("empty_cart")
        if not allow_group:
            bound = db.scalar(
                select(GroupOrder.id).where(
                    GroupOrder.finalized_cart_id == cart.id,
                    GroupOrder.status == "locked",
                )
            )
            if bound is not None:
                raise CartError("group_checkout_required")
        if version is not None and version != cart.version:
            raise CartError("cart_version_conflict", current_version=cart.version)
        rules = db.get(CartConstraints, cart.id, populate_existing=True)
        _, entries, extra, saved = locked_contents(db, cart)
        if not entries:
            raise CartError("empty_cart")
        if (
            not rules
            or len(entries) > MAX_LINES
            or sum(x.quantity for x in entries.values()) > MAX_UNITS
            or any(not 1 <= x.quantity <= 20 for x in entries.values())
        ):
            raise CartError("invalid_cart")
        catalogue = load_catalogue(db, set(entries))
        if receipt:
            receipt = db.get(
                Confirmation, receipt.id, with_for_update=True, populate_existing=True
            )
        instant = self.clock()
        if receipt:
            self._check_time(receipt, instant)
        view = validate_cart(
            db, cart, profile, rules, extra, saved, entries, catalogue, instant
        )
        if not view.valid:
            raise CartError(view.reasons[0], next_action="view_cart")
        if cart.restaurant_id != view.restaurant_id:
            raise CartError("invalid_cart")
        snapshot = snapshot_for(cart, profile, rules, saved, view, catalogue)
        if not receipt:
            self._retire(Confirmation.user_id == self.uid)
            return self._issue(cart, snapshot, self.clock())
        if (
            fingerprint(snapshot) != receipt.snapshot_digest
            or snapshot != receipt.snapshot
        ):
            raise CartError(
                "confirmation_snapshot_changed", next_action="preview_order"
            )
        instant = self.clock()
        self._check_time(receipt, instant)
        self.validation_ms = round((perf_counter() - start) * 1000, 4)
        if view.requires_additional_confirmation and not receipt.parent_id:
            receipt.consumed_at = instant
            receipt.key_digest = key
            db.flush()
            return self._issue(cart, snapshot, instant, receipt)
        result = self._place(cart, receipt, snapshot, view, key, instant)
        venue = catalogue[0][view.restaurant_id]
        end = self.clock()
        self._check_time(receipt, end)
        if not available(venue.is_open, venue.opening_time, venue.closing_time, end):
            raise CartError("restaurant_closed")
        return result

    def _retire(self, condition):
        result = self.db.execute(
            update(Confirmation)
            .where(
                condition,
                Confirmation.user_id == self.uid,
                Confirmation.invalidated_at.is_(None),
                Confirmation.consumed_at.is_(None),
            )
            .values(invalidated_at=self.clock())
        )
        self.superseded = bool(result.rowcount)

    @staticmethod
    def _check_time(receipt, instant):
        if receipt.invalidated_at:
            raise CartError("confirmation_invalidated", next_action="preview_order")
        if instant >= receipt.expires_at or instant < receipt.created_at:
            raise CartError("confirmation_expired", next_action="preview_order")

    def _issue(self, cart, snapshot, instant, parent=None):
        raw = secrets.token_urlsafe(32)
        expires = (
            parent.expires_at
            if parent
            else instant + timedelta(seconds=settings.confirmation_ttl_seconds)
        )
        self.db.add(
            Confirmation(
                token_digest=digest(raw),
                user_id=self.uid,
                cart_id=cart.id,
                cart_version=cart.version,
                snapshot=snapshot,
                snapshot_digest=fingerprint(snapshot),
                parent_id=parent.id if parent else None,
                created_at=instant,
                expires_at=expires,
            )
        )
        return Preview(
            **snapshot["summary"],
            confirmation_id=raw,
            expires_at=expires.astimezone(UTC),
            status="additional_confirmation_required" if parent else "preview",
        )

    def _place(self, cart, receipt, snapshot, view, key, instant):
        db = self.db
        order = Order(
            user_id=self.uid,
            cart_id=cart.id,
            restaurant_id=view.restaurant_id,
            subtotal_paise=view.subtotal_paise,
            delivery_paise=view.delivery_paise,
            fees_paise=view.fees_paise,
            total_paise=view.total_paise,
            snapshot=snapshot,
            created_at=instant,
        )
        db.add(order)
        db.flush()
        db.add_all(
            OrderItem(
                order_id=order.id,
                dish_id=i.dish_id,
                name=i.name,
                quantity=i.quantity,
                unit_price_paise=i.unit_price_paise,
                subtotal_paise=i.subtotal_paise,
                metadata_snapshot=snapshot["metadata"][i.dish_id],
            )
            for i in view.items
        )
        db.flush()
        receipt.consumed_at = instant
        receipt.order_id = order.id
        receipt.key_digest = key
        cart.status = "converted"
        db.flush()
        initialize(db, order)
        return historical(order)
