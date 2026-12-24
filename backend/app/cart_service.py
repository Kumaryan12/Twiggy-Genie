"""One transaction per cart command, including bounded retry receipts."""

import json
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import delete, func, select, tuple_
from sqlalchemy.orm import Session

from .cart import (
    MAX_LINES,
    MAX_UNITS,
    CartError,
    Entry,
    load_catalogue,
    tighten,
    validate_cart,
)
from .cart_schemas import Add, CartView, Constraints, Mutation, SetQuantity, Swap
from .delivery import now
from .models import (
    Approval,
    Cart,
    CartAllergen,
    CartConstraints,
    CartItem,
    CartRetry,
    Dish,
    GroupOrder,
    OrderItem,
    Profile,
    User,
    UserAllergen,
)
from .preferences import HISTORY_LIMIT, delivered


def digest(value):
    return sha256(value.encode()).hexdigest()


def propose(entries, op, data, item_id):
    """Construct the final state without transiently charging both swap lines."""
    candidate = entries.copy()
    if op == "clear":
        return {}, None
    if op in ("view", "constraints"):
        return candidate, None
    if op == "add":
        dish_id = data.dish_id
        quantity = data.quantity
    else:
        key = next((k for k, v in entries.items() if v.item_id == item_id), None)
        if key is None:
            raise CartError("cart_item_not_found", 404)
        old = candidate.pop(key)
        if op == "remove":
            return candidate, None
        if op == "set" or data.replacement_dish_id == key:
            candidate[key] = Entry(item_id, data.quantity)
            return candidate, key if data.quantity > old.quantity else None
        dish_id = data.replacement_dish_id
        quantity = data.quantity
    previous = candidate.get(dish_id, Entry(uuid4(), 0))
    quantity += previous.quantity
    if quantity > 20:
        raise CartError("invalid_quantity", 422)
    candidate[dish_id] = Entry(previous.item_id, quantity)
    return candidate, dish_id


def save_items(db, cart, existing, proposed):
    for key, row in existing.items():
        if key not in proposed:
            db.delete(row)
    for key, line in proposed.items():
        if key in existing:
            existing[key].quantity = line.quantity
        else:
            db.add(
                CartItem(
                    id=line.item_id,
                    cart_id=cart.id,
                    dish_id=key,
                    quantity=line.quantity,
                )
            )


def locked_contents(db, cart):
    """Caller holds profile and active cart locks."""
    rows = {
        i.dish_id: i
        for i in db.scalars(
            select(CartItem)
            .where(CartItem.cart_id == cart.id)
            .order_by(CartItem.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    }
    entries = {k: Entry(row.id, row.quantity) for k, row in rows.items()}
    extra = set(
        db.scalars(select(CartAllergen.allergen).where(CartAllergen.cart_id == cart.id))
    )
    saved = set(
        db.scalars(
            select(UserAllergen.allergen).where(UserAllergen.user_id == cart.user_id)
        )
    )
    return rows, entries, extra, saved


class CartService:
    def __init__(self, db: Session, user: User, clock=now):
        self.db = db
        self.uid = user.id
        self.clock = clock
        self.replayed = False

    def reorder_last(self, data: Mutation, key=None):
        return self._execute("reorder", data, key)

    def view_cart(self):
        return self._execute("view", Mutation())

    def add_to_cart(self, data: Add, key=None):
        return self._execute("add", data, key)

    def update_cart_item(self, item_id: UUID, data: SetQuantity, key=None):
        return self._execute("set", data, key, item_id)

    def remove_cart_item(self, item_id: UUID, data: Mutation, key=None):
        return self._execute("remove", data, key, item_id)

    def swap_cart_item(self, data: Swap, key=None):
        return self._execute("swap", data, key, data.item_id)

    def update_cart_constraints(self, data: Constraints, key=None):
        return self._execute("constraints", data, key)

    def clear_cart(self, data: Mutation, key=None):
        return self._execute("clear", data, key)

    def _active(self):
        cart = self.db.scalar(
            select(Cart)
            .where(Cart.user_id == self.uid, Cart.status == "active")
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if cart is None:
            cart = Cart(user_id=self.uid)
            self.db.add(cart)
            self.db.flush()
            rules = CartConstraints(cart_id=cart.id)
            self.db.add(rules)
            self.db.flush()
        else:
            rules = self.db.get(CartConstraints, cart.id, populate_existing=True)
        return cart, rules

    def _execute(self, op, data, key=None, item_id=None):
        self.replayed = False
        # Authentication has already autobegun this request's SQLAlchemy transaction.
        try:
            profile = self.db.get(
                Profile, self.uid, with_for_update=True, populate_existing=True
            )
            if profile is None:
                raise CartError("invalid_token", 401)
            result = self._command(profile, op, data, key, item_id)
            self.db.commit()
            self.decision = (op, result.valid, result.reasons)
            return result
        except Exception:
            self.db.rollback()
            raise

    def _authorized_change(self, key, cart, rules, profile, data, op):
        # Only the controller knows this random execution key. A key alone never
        # grants authority. Require a live claimed row and its exact command.
        if (
            not key
            or not key.startswith("genie.decision.")
            or op not in {"clear", "constraints"}
        ):
            return
        try:
            execution_key = UUID(key.removeprefix("genie.decision."))
        except ValueError:
            raise CartError("invalid_decision") from None
        kind = "clear" if op == "clear" else "preference"
        grant = self.db.scalar(
            select(Approval)
            .filter_by(
                execution_key=execution_key,
                owner=self.uid,
                status="executing",
                kind=kind,
            )
            .where(Approval.expires > func.clock_timestamp())
            .with_for_update()
        )
        if (
            not grant
            or grant.summary["cart_id"] != str(cart.id)
            or grant.summary["version"] != cart.version
        ):
            raise CartError("invalid_decision")
        if kind == "clear":
            return
        field = grant.summary["field"]
        if field not in (
            "max_total",
            "max_eta",
            "min_spice",
            "max_spice",
        ) or data.model_dump(exclude_unset=True, exclude={"expected_version"}) != {
            field: grant.summary["proposed"]
        }:
            raise CartError("invalid_decision")
        if field == "max_total" and data.max_total * 100 > profile.budget_paise:
            raise CartError("budget_exceeded")
        attr = "max_total_paise" if field == "max_total" else field
        if getattr(rules, attr) != grant.summary["previous"] * (
            100 if field == "max_total" else 1
        ):
            raise CartError("invalid_decision")
        # Remove only the approved temporary cap, then use normal tightening,
        # full revalidation, versioning and receipt persistence in this transaction.
        setattr(rules, attr, None)

    def _reorder_contents(self, profile, data):
        if data.dish_name is None:
            order = self.db.scalar(delivered(self.uid).limit(1))
            if not order:
                raise CartError("no_delivered_order", 404)
            if order.snapshot["summary"]["city"] != profile.city:
                raise CartError("reorder_city_changed")
            lines = self.db.scalars(
                select(OrderItem).where(OrderItem.order_id == order.id)
            )
            return {line.dish_id: Entry(uuid4(), line.quantity) for line in lines}

        if not profile.personalization_enabled:
            raise CartError("personalization_disabled")
        # Only a uniquely supported dish qualifies as an inferred usual.
        recent = delivered(self.uid).limit(HISTORY_LIMIT).subquery()
        lines = self.db.execute(
            select(
                OrderItem.dish_id,
                OrderItem.quantity,
                recent.c.snapshot["summary"]["city"].as_string(),
            )
            .join(recent, recent.c.id == OrderItem.order_id)
            .join(Dish, Dish.id == OrderItem.dish_id)
            .where(Dish.name.icontains(data.dish_name, autoescape=True))
            .order_by(recent.c.created_at.desc(), recent.c.id.desc(), OrderItem.dish_id)
        )
        matches = {}
        for dish, quantity, city in lines:
            if city == profile.city:
                matches.setdefault(dish, []).append(quantity)
        frequent = {
            dish: quantities
            for dish, quantities in matches.items()
            if len(quantities) >= 2
        }
        if len(frequent) != 1:
            raise CartError("ambiguous_usual")
        dish, quantities = next(iter(frequent.items()))
        return {dish: Entry(uuid4(), quantities[0])}

    def _command(self, profile, op, data, key, item_id):
        db = self.db
        if key:
            identity = (self.uid, op, digest(key))
            payload = digest(
                json.dumps([str(item_id), data.model_dump(mode="json")], sort_keys=True)
            )
            receipt = db.get(CartRetry, identity)
            if receipt:
                if receipt.payload_digest != payload:
                    raise CartError("idempotency_conflict")
                self.replayed = True
                return CartView.model_validate(receipt.response)
        cart, c = self._active()
        if op != "view":
            bound = db.scalar(
                select(GroupOrder.id).where(
                    GroupOrder.finalized_cart_id == cart.id,
                    GroupOrder.status == "locked",
                )
            )
            if bound is not None:
                raise CartError("group_cart_locked")
        if data.expected_version is not None and data.expected_version != cart.version:
            raise CartError("cart_version_conflict", current_version=cart.version)
        self._authorized_change(key, cart, c, profile, data, op)
        rows, entries, extra, saved = locked_contents(db, cart)
        if op == "reorder":
            if data.expected_cart_id != cart.id:
                raise CartError("cart_version_conflict", current_version=cart.version)
            if entries:
                raise CartError("reorder_cart_not_empty")
            proposed = self._reorder_contents(profile, data)
            if not proposed:
                raise CartError("no_delivered_order", 404)
            increased = True
        else:
            proposed, increased = propose(entries, op, data, item_id)
        if (
            len(proposed) > MAX_LINES
            or sum(i.quantity for i in proposed.values()) > MAX_UNITS
        ):
            raise CartError("cart_size_limit", 422)
        changed = proposed != entries
        if op == "constraints":
            tighten(c, data, profile.city)
            additions = set(data.exclude_allergens or []) - extra
            changed = bool(additions) or db.is_modified(c)
            extra.update(additions)
            db.add_all(CartAllergen(cart_id=cart.id, allergen=a) for a in additions)

        catalogue = load_catalogue(
            db, set(proposed) | (set(entries) if op == "swap" else set())
        )
        instant = self.clock()
        result = validate_cart(
            db, cart, profile, c, extra, saved, proposed, catalogue, instant
        )
        if increased and not result.valid:
            # A replacement can repair one line even while another line needs repair.
            # Never worsen a cart-wide breach or admit an unsafe replacement.
            if op == "swap" and proposed[increased].item_id != item_id:
                replacement = next(i for i in result.items if i.dish_id == increased)
                if replacement.reasons:
                    raise CartError(replacement.reasons[0])
                if result.remaining_budget_paise < 0:
                    raise CartError("budget_exceeded")
                before = validate_cart(
                    db, cart, profile, c, extra, saved, entries, catalogue, instant
                )
                if not any(
                    i.item_id == item_id and not i.eligible for i in before.items
                ):
                    raise CartError("repair_required")
            else:
                raise CartError(result.reasons[0])
        if changed:
            save_items(db, cart, rows, proposed)
            cart.restaurant_id = result.restaurant_id
            cart.version += 1
            cart.updated_at = func.clock_timestamp()
            result.version = cart.version
        if key:
            # The profile lock serializes pruning and insertions for this owner.
            stale = (
                select(CartRetry.user_id, CartRetry.operation, CartRetry.key_digest)
                .where(CartRetry.user_id == self.uid)
                .order_by(CartRetry.created_at.desc(), CartRetry.key_digest)
                .offset(63)
            )

            db.execute(
                delete(CartRetry)
                .where(
                    tuple_(
                        CartRetry.user_id, CartRetry.operation, CartRetry.key_digest
                    ).in_(stale)
                )
                .execution_options(synchronize_session=False)
            )
            db.add(
                CartRetry(
                    user_id=self.uid,
                    operation=op,
                    key_digest=identity[2],
                    payload_digest=payload,
                    response=result.model_dump(mode="json"),
                )
            )
        return result
