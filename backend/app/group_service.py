"""Minimal shared group ordering domain service. Reuses existing cart and checkout rules."""

import secrets
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from cryptography.fernet import InvalidToken
from pydantic import BaseModel, Field, StrictBool
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from .cart import (
    MAX_LINES,
    MAX_UNITS,
    CartError,
    Entry,
    cart_eta,
    load_catalogue,
    totals,
)
from .cart_schemas import DishID, Quantity, Version
from .cart_service import digest, locked_contents, save_items
from .checkout import Checkout, Placed, Preview
from .delivery import Estimate, available, now
from .genie.store import vault
from .models import (
    Cart,
    CartConstraints,
    Confirmation,
    GroupApproval,
    GroupItem,
    GroupOrder,
    GroupParticipant,
    Order,
    Profile,
    User,
    UserAllergen,
)
from .policy import allergens_ok, ceiling, diet_ok, intersection
from .schemas import Input

MAX_PARTICIPANTS = 12
INVITE_TTL_HOURS = 24


class GroupMutation(Input):
    expected_version: Version | None = None


class GroupJoin(Input):
    token: str = Field(min_length=16, max_length=256, repr=False)


class GroupItemAdd(GroupMutation):
    dish_id: DishID
    quantity: Quantity = 1
    shared: StrictBool = False


class GroupItemUpdate(GroupMutation):
    quantity: Quantity | None = None
    shared: StrictBool | None = None


class GroupApprovalDecision(Input):
    decision: Literal["approve", "reject"]


class ParticipantView(BaseModel):
    display_name: str
    role: Literal["host", "member"]
    is_you: bool
    diet: str | None = None
    allergens: list[str] | None = None


class GroupLineView(BaseModel):
    item_id: UUID
    dish_id: str
    name: str
    quantity: int
    shared: bool
    unit_price_paise: int
    subtotal_paise: int
    owner_display_name: str
    is_owner: bool
    eligible: bool
    reasons: list[str]
    blocked_by: list[str]


class ParticipantTotal(BaseModel):
    display_name: str
    role: Literal["host", "member"]
    is_you: bool
    item_count: int
    subtotal_paise: int


class GroupApprovalView(BaseModel):
    approval_id: UUID
    kind: Literal["purchase", "additional"]
    state: str
    expires_at: datetime
    summary: dict


class GroupSummaryView(BaseModel):
    group_id: UUID
    status: Literal["open", "locked", "ordered", "cancelled"]
    version: int
    city: str
    restaurant_id: str | None
    restaurant_name: str | None
    is_host: bool
    participant_count: int
    item_count: int
    total_paise: int
    order_id: UUID | None
    order_reference: str | None
    created_at: datetime
    updated_at: datetime


class GroupView(BaseModel):
    group_id: UUID
    status: Literal["open", "locked", "ordered", "cancelled"]
    version: int
    city: str
    restaurant_id: str | None
    restaurant_name: str | None
    is_host: bool
    invite_active: bool
    invite_expires_at: datetime
    participants: list[ParticipantView]
    items: list[GroupLineView]
    participant_totals: list[ParticipantTotal]
    has_shared_restrictions: bool
    subtotal_paise: int
    delivery_paise: int
    fees_paise: int
    total_paise: int
    effective_budget_paise: int | None
    remaining_budget_paise: int | None
    requires_additional_confirmation: bool
    delivery: Estimate | None
    valid: bool
    reasons: list[str]
    finalized_cart_id: UUID | None
    finalized_cart_version: int | None
    order_id: UUID | None
    order_reference: str | None
    pending_approval: GroupApprovalView | None


class GroupCreated(GroupView):
    invite_token: str = Field(repr=False)
    invite_path: str = Field(repr=False)


class GroupInvite(BaseModel):
    group_id: UUID
    version: int
    invite_active: bool
    invite_expires_at: datetime
    invite_token: str | None = Field(default=None, repr=False)
    invite_path: str | None = Field(default=None, repr=False)


class GroupDecisionResult(BaseModel):
    status: Literal[
        "order_placed",
        "awaiting_additional_approval",
        "rejected",
        "expired",
        "failed",
    ]
    message: str
    error_code: str | None = None
    order_id: UUID | None = None
    order_reference: str | None = None
    total_paise: int | None = None
    pending_approval: GroupApprovalView | None = None


def _display_name(profile: Profile | None, role: str, index: int) -> str:
    raw = (profile.full_name or "").strip() if profile else ""
    if raw:
        return raw[:40]
    return "Host" if role == "host" else f"Guest {index}"


def _invite_path(token: str) -> str:
    # Keep invite secret in the URL fragment so it is omitted from HTTP logs and Referer.
    return f"/groups/join#token={token}"


def _aggregate_items(items: list[GroupItem]) -> dict[str, int]:
    merged: dict[str, int] = defaultdict(int)
    for item in items:
        merged[item.dish_id] += item.quantity
    return dict(merged)


def _approval_view(row: GroupApproval) -> GroupApprovalView:
    return GroupApprovalView(
        approval_id=row.id,
        kind=row.kind,
        state=row.status,
        expires_at=row.expires_at.astimezone(UTC),
        summary=row.summary,
    )


def _host_budget(db: Session, host_profile: Profile) -> tuple[int, Cart | None, CartConstraints | None]:
    cart = db.scalar(
        select(Cart).where(Cart.user_id == host_profile.user_id, Cart.status == "active")
    )
    rules = db.get(CartConstraints, cart.id) if cart else None
    budget = ceiling(host_profile.budget_paise, rules.max_total_paise if rules else None)
    return budget, cart, rules


def _active_participants(db: Session, group_id: UUID, lock_profiles: bool = False):
    participants = list(
        db.scalars(
            select(GroupParticipant)
            .where(GroupParticipant.group_id == group_id)
            .order_by(GroupParticipant.joined_at, GroupParticipant.user_id)
        )
    )
    uids = sorted(p.user_id for p in participants)
    stmt = select(Profile).where(Profile.user_id.in_(uids)).order_by(Profile.user_id)
    if lock_profiles:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    profiles = {p.user_id: p for p in db.scalars(stmt)}
    allergens: dict[UUID, set[str]] = {uid: set() for uid in uids}
    for uid, tag in db.execute(
        select(UserAllergen.user_id, UserAllergen.allergen).where(
            UserAllergen.user_id.in_(uids)
        )
    ):
        allergens[uid].add(tag)
    return participants, profiles, allergens


def _evaluate_group(
    db: Session,
    group: GroupOrder,
    caller_id: UUID,
    participants: list[GroupParticipant],
    profiles: dict[UUID, Profile],
    allergens: dict[UUID, set[str]],
    items: list[GroupItem],
    catalogue,
    instant: datetime,
) -> GroupView:
    restaurants, dishes, tags = catalogue
    host_profile = profiles[group.host_id]
    host_diet = host_profile.diet
    host_allergens = allergens[group.host_id]
    budget, _host_cart, host_rules = _host_budget(db, host_profile)
    # Only expose finalized cart info if it actually belongs to this group.
    finalized_cart = None
    if group.finalized_cart_id:
        finalized_cart = db.get(Cart, group.finalized_cart_id)
    by_user = {p.user_id: p for p in participants}

    all_diets = [profiles[p.user_id].diet for p in participants if p.user_id in profiles]
    shared_diet = intersection(*all_diets) or host_diet
    shared_allergens = sorted(
        set().union(*(allergens.get(p.user_id, set()) for p in participants))
    )

    rids = {dishes[i.dish_id].restaurant_id for i in items}
    if len(rids) > 1:
        raise CartError("cart_restaurant_conflict")
    r = restaurants[next(iter(rids))] if rids else None

    common_reasons: list[str] = []
    delivery = None
    if host_profile.city != group.city:
        common_reasons.append("city_mismatch")
    if r:
        if not available(r.is_open, r.opening_time, r.closing_time, instant):
            common_reasons.append("restaurant_closed")
        if r.city != group.city:
            if "city_mismatch" not in common_reasons:
                common_reasons.append("city_mismatch")
        else:
            rules = host_rules or CartConstraints(cart_id=group.id)
            delivery = cart_eta(
                db, host_profile, rules, r, max(dishes[i.dish_id].prep_minutes for i in items)
            )
            if delivery is None and "city_mismatch" not in common_reasons:
                common_reasons.append("city_mismatch")

    lines: list[GroupLineView] = []
    per_user_sub: dict[UUID, int] = defaultdict(int)
    per_user_cnt: dict[UUID, int] = defaultdict(int)
    merged_qty: dict[str, int] = defaultdict(int)
    for item in items:
        merged_qty[item.dish_id] += item.quantity

    for item in items:
        d = dishes[item.dish_id]
        listed = tags[item.dish_id] if d.allergens_known else None
        owner_p = profiles[item.owner_id]
        owner_alg = allergens[item.owner_id]
        reasons = common_reasons.copy()
        blocked_by: list[str] = []

        if item.shared:
            if not diet_ok(shared_diet, d.veg_type, d.jain_friendly):
                reasons.append("diet_violation")
                blocked_by.append("shared")
            if not allergens_ok(shared_allergens, listed):
                reasons.append(
                    "allergen_metadata_unknown" if listed is None else "allergen_conflict"
                )
                if "shared" not in blocked_by:
                    blocked_by.append("shared")
        else:
            if not diet_ok(owner_p.diet, d.veg_type, d.jain_friendly):
                reasons.append("diet_violation")
                blocked_by.append("self")
            elif not diet_ok(host_diet, d.veg_type, d.jain_friendly):
                reasons.append("diet_violation")
                blocked_by.append("host")
            if not allergens_ok(owner_alg, listed):
                reasons.append(
                    "allergen_metadata_unknown" if listed is None else "allergen_conflict"
                )
                if "self" not in blocked_by:
                    blocked_by.append("self")
            elif not allergens_ok(host_allergens, listed):
                reasons.append(
                    "allergen_metadata_unknown" if listed is None else "allergen_conflict"
                )
                if "host" not in blocked_by:
                    blocked_by.append("host")

        if merged_qty[item.dish_id] > 20:
            reasons.append("invalid_quantity")

        subtotal = item.quantity * d.price_paise
        per_user_sub[item.owner_id] += subtotal
        per_user_cnt[item.owner_id] += item.quantity
        lines.append(
            GroupLineView(
                item_id=item.id,
                dish_id=item.dish_id,
                name=d.name,
                quantity=item.quantity,
                shared=item.shared,
                unit_price_paise=d.price_paise,
                subtotal_paise=subtotal,
                owner_display_name=by_user[item.owner_id].display_name,
                is_owner=item.owner_id == caller_id,
                eligible=not reasons,
                reasons=list(dict.fromkeys(reasons)),
                blocked_by=blocked_by,
            )
        )

    money = totals(sum(line.subtotal_paise for line in lines), budget)
    all_reasons = list(dict.fromkeys(reason for line in lines for reason in line.reasons))
    if money["remaining_budget_paise"] < 0:
        all_reasons.append("budget_exceeded")
    if len(merged_qty) > MAX_LINES or sum(merged_qty.values()) > MAX_UNITS:
        all_reasons.append("cart_size_limit")

    is_host = caller_id == group.host_id
    pending = None
    if is_host and group.status == "locked":
        row = db.scalar(
            select(GroupApproval)
            .where(GroupApproval.group_id == group.id, GroupApproval.status == "pending")
            .limit(1)
        )
        if row and row.expires_at > instant:
            pending = _approval_view(row)

    invite_active = (
        group.status == "open"
        and group.invite_token_digest is not None
        and group.invite_revoked_at is None
        and group.invite_expires_at > instant
    )
    order_ref = f"TG-{group.order_id.hex.upper()}" if group.order_id else None

    return GroupView(
        group_id=group.id,
        status=group.status,
        version=group.version,
        city=group.city,
        restaurant_id=r.id if r else None,
        restaurant_name=r.name if r else None,
        is_host=is_host,
        invite_active=invite_active,
        invite_expires_at=group.invite_expires_at.astimezone(UTC),
        participants=[
            ParticipantView(
                display_name=p.display_name,
                role=p.role,
                is_you=p.user_id == caller_id,
                diet=profiles[p.user_id].diet if p.user_id == caller_id else None,
                allergens=sorted(allergens[p.user_id])
                if p.user_id == caller_id
                else None,
            )
            for p in participants
        ],
        items=lines,
        participant_totals=[
            ParticipantTotal(
                display_name=p.display_name,
                role=p.role,
                is_you=p.user_id == caller_id,
                item_count=per_user_cnt[p.user_id],
                subtotal_paise=per_user_sub[p.user_id],
            )
            for p in participants
        ],
        has_shared_restrictions=bool(shared_allergens) or shared_diet != "nonveg",
        subtotal_paise=money["subtotal_paise"],
        delivery_paise=money["delivery_paise"],
        fees_paise=money["fees_paise"],
        total_paise=money["total_paise"],
        effective_budget_paise=budget if is_host else None,
        remaining_budget_paise=money["remaining_budget_paise"] if is_host else None,
        requires_additional_confirmation=money["requires_additional_confirmation"],
        delivery=delivery,
        valid=not all_reasons,
        reasons=all_reasons,
        finalized_cart_id=group.finalized_cart_id,
        finalized_cart_version=finalized_cart.version if finalized_cart else None,
        order_id=group.order_id,
        order_reference=order_ref,
        pending_approval=pending,
    )


class GroupService:
    def __init__(self, db: Session, user: User, clock=None):
        self.db = db
        self.user = user
        self.uid = user.id
        self.clock = clock or now

    def _sync_order(self, group: GroupOrder):
        if group.status == "locked" and group.finalized_cart_id and not group.order_id:
            order = self.db.scalar(
                select(Order).where(Order.cart_id == group.finalized_cart_id)
            )
            if order:
                group.status = "ordered"
                group.order_id = order.id
                group.version += 1
                self.db.execute(
                    update(GroupApproval)
                    .where(
                        GroupApproval.group_id == group.id,
                        GroupApproval.status == "pending",
                    )
                    .values(status="invalidated", protected=None)
                )

    def _require_group(self, gid: UUID, lock: bool = False) -> GroupOrder:
        stmt = select(GroupOrder).where(GroupOrder.id == gid)
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        group = self.db.scalar(stmt)
        if not group:
            raise CartError("group_not_found", 404)
        member = self.db.get(GroupParticipant, (group.id, self.uid))
        if not member:
            raise CartError("group_not_found", 404)
        return group

    def _require_host(self, group: GroupOrder):
        if group.host_id != self.uid:
            raise CartError("group_host_only", 403)

    def _check_version(self, group: GroupOrder, expected: int | None):
        if expected is not None and expected != group.version:
            raise CartError("group_version_conflict", current_version=group.version)

    def _items(self, gid: UUID, lock: bool = False) -> list[GroupItem]:
        stmt = (
            select(GroupItem)
            .where(GroupItem.group_id == gid)
            .order_by(GroupItem.created_at, GroupItem.id)
        )
        if lock:
            stmt = stmt.with_for_update().execution_options(populate_existing=True)
        return list(self.db.scalars(stmt))

    def _retire_approvals(self, gid: UUID, status: str = "invalidated"):
        self.db.execute(
            update(GroupApproval)
            .where(GroupApproval.group_id == gid, GroupApproval.status == "pending")
            .values(status=status, protected=None)
        )

    def _retire_confirmations(self, cart_id: UUID, instant: datetime):
        self.db.execute(
            update(Confirmation)
            .where(
                Confirmation.cart_id == cart_id,
                Confirmation.consumed_at.is_(None),
                Confirmation.invalidated_at.is_(None),
            )
            .values(invalidated_at=instant)
        )

    def _verify_cart_matches_group(
        self, group: GroupOrder, cart: Cart | None, items: list[GroupItem]
    ):
        if not cart or cart.status != "active" or cart.id != group.finalized_cart_id:
            raise CartError("group_cart_modified")
        _, entries, _, _ = locked_contents(self.db, cart)
        cart_qty = {dish_id: entry.quantity for dish_id, entry in entries.items()}
        group_qty = _aggregate_items(items)
        if cart_qty != group_qty:
            raise CartError("group_cart_modified")

    def _view(self, group: GroupOrder, instant: datetime) -> GroupView:
        participants, profiles, allergens = _active_participants(self.db, group.id)
        items = self._items(group.id)
        catalogue = load_catalogue(self.db, {i.dish_id for i in items})
        return _evaluate_group(
            self.db, group, self.uid, participants, profiles, allergens, items, catalogue, instant
        )

    def list_groups(self) -> list[GroupSummaryView]:
        db = self.db
        try:
            groups = list(
                db.scalars(
                    select(GroupOrder)
                    .join(GroupParticipant, GroupParticipant.group_id == GroupOrder.id)
                    .where(GroupParticipant.user_id == self.uid)
                    .order_by(GroupOrder.updated_at.desc())
                    .limit(50)
                )
            )
            summaries = []
            for g in groups:
                self._sync_order(g)
                view = self._view(g, self.clock())
                summaries.append(
                    GroupSummaryView(
                        group_id=g.id,
                        status=g.status,
                        version=g.version,
                        city=g.city,
                        restaurant_id=view.restaurant_id,
                        restaurant_name=view.restaurant_name,
                        is_host=view.is_host,
                        participant_count=len(view.participants),
                        item_count=sum(i.quantity for i in view.items),
                        total_paise=view.total_paise,
                        order_id=g.order_id,
                        order_reference=view.order_reference,
                        created_at=g.created_at.astimezone(UTC),
                        updated_at=g.updated_at.astimezone(UTC),
                    )
                )
            db.commit()
            return summaries
        except Exception:
            db.rollback()
            raise

    def create_group(self) -> GroupCreated:
        db = self.db
        try:
            profile = db.get(Profile, self.uid, with_for_update=True, populate_existing=True)
            if not profile:
                raise CartError("invalid_token", 401)
            instant = self.clock()
            raw = secrets.token_urlsafe(32)
            group = GroupOrder(
                host_id=self.uid,
                city=profile.city,
                status="open",
                version=0,
                invite_token_digest=digest(raw),
                invite_expires_at=instant + timedelta(hours=INVITE_TTL_HOURS),
            )
            db.add(group)
            db.flush()
            db.add(
                GroupParticipant(
                    group_id=group.id,
                    user_id=self.uid,
                    role="host",
                    display_name=_display_name(profile, "host", 1),
                    joined_at=instant,
                )
            )
            db.flush()
            view = self._view(group, instant)
            db.commit()
            return GroupCreated(
                **view.model_dump(),
                invite_token=raw,
                invite_path=_invite_path(raw),
            )
        except Exception:
            db.rollback()
            raise

    def get_group(self, gid: UUID) -> GroupView:
        db = self.db
        try:
            group = self._require_group(gid, lock=False)
            self._sync_order(group)
            view = self._view(group, self.clock())
            db.commit()
            return view
        except Exception:
            db.rollback()
            raise

    def join_group(self, token: str) -> GroupView:
        db = self.db
        try:
            token_hash = digest(token.strip())
            group = db.scalar(
                select(GroupOrder)
                .where(GroupOrder.invite_token_digest == token_hash)
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if not group:
                raise CartError("group_invite_invalid", 404)
            instant = self.clock()
            if group.invite_revoked_at is not None:
                raise CartError("group_invite_revoked")
            if instant >= group.invite_expires_at:
                raise CartError("group_invite_expired")
            if group.status != "open":
                raise CartError("group_closed")
            existing = db.get(GroupParticipant, (group.id, self.uid))
            if existing:
                view = self._view(group, instant)
                db.commit()
                return view
            profile = db.get(Profile, self.uid, with_for_update=True, populate_existing=True)
            if not profile:
                raise CartError("invalid_token", 401)
            if profile.city != group.city:
                raise CartError("city_mismatch")
            count = db.scalar(
                select(func.count()).select_from(GroupParticipant).where(
                    GroupParticipant.group_id == group.id
                )
            )
            if count >= MAX_PARTICIPANTS:
                raise CartError("group_full")
            db.add(
                GroupParticipant(
                    group_id=group.id,
                    user_id=self.uid,
                    role="member",
                    display_name=_display_name(profile, "member", count + 1),
                    joined_at=instant,
                )
            )
            group.version += 1
            group.updated_at = func.clock_timestamp()
            db.flush()
            view = self._view(group, instant)
            db.commit()
            return view
        except Exception:
            db.rollback()
            raise

    def rotate_invite(self, gid: UUID) -> GroupInvite:
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            self._require_host(group)
            if group.status != "open":
                raise CartError("group_closed")
            instant = self.clock()
            raw = secrets.token_urlsafe(32)
            group.invite_token_digest = digest(raw)
            group.invite_revoked_at = None
            group.invite_expires_at = instant + timedelta(hours=INVITE_TTL_HOURS)
            group.version += 1
            group.updated_at = func.clock_timestamp()
            db.commit()
            return GroupInvite(
                group_id=group.id,
                version=group.version,
                invite_active=True,
                invite_expires_at=group.invite_expires_at.astimezone(UTC),
                invite_token=raw,
                invite_path=_invite_path(raw),
            )
        except Exception:
            db.rollback()
            raise

    def revoke_invite(self, gid: UUID) -> GroupInvite:
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            self._require_host(group)
            if group.status in ("ordered", "cancelled"):
                raise CartError("group_closed")
            instant = self.clock()
            group.invite_token_digest = None
            group.invite_revoked_at = instant
            if group.status == "open":
                group.version += 1
            group.updated_at = func.clock_timestamp()
            db.commit()
            return GroupInvite(
                group_id=group.id,
                version=group.version,
                invite_active=False,
                invite_expires_at=group.invite_expires_at.astimezone(UTC),
            )
        except Exception:
            db.rollback()
            raise

    def add_item(self, gid: UUID, data: GroupItemAdd) -> GroupView:
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            if group.status != "open":
                raise CartError("group_locked" if group.status == "locked" else "group_closed")
            self._check_version(group, data.expected_version)
            participants, profiles, allergens = _active_participants(
                db, group.id, lock_profiles=True
            )
            items = self._items(group.id, lock=True)
            match = next(
                (
                    i
                    for i in items
                    if i.owner_id == self.uid
                    and i.dish_id == data.dish_id
                    and i.shared == data.shared
                ),
                None,
            )
            target_qty = (match.quantity if match else 0) + data.quantity
            if target_qty > 20:
                raise CartError("invalid_quantity", 422)
            dish_ids = {i.dish_id for i in items} | {data.dish_id}
            catalogue = load_catalogue(db, dish_ids)
            if match:
                match.quantity = target_qty
                match.updated_at = func.clock_timestamp()
                candidate_items = items
            else:
                new_item = GroupItem(
                    group_id=group.id,
                    owner_id=self.uid,
                    dish_id=data.dish_id,
                    quantity=data.quantity,
                    shared=data.shared,
                )
                db.add(new_item)
                db.flush()
                candidate_items = [*items, new_item]
            instant = self.clock()
            view = _evaluate_group(
                db,
                group,
                self.uid,
                participants,
                profiles,
                allergens,
                candidate_items,
                catalogue,
                instant,
            )
            target_line = next(
                l
                for l in view.items
                if l.is_owner and l.dish_id == data.dish_id and l.shared == data.shared
            )
            if not target_line.eligible:
                raise CartError(
                    target_line.reasons[0],
                    blocked_by=target_line.blocked_by,
                )
            if "budget_exceeded" in view.reasons:
                raise CartError("budget_exceeded")
            if "cart_size_limit" in view.reasons:
                raise CartError("cart_size_limit", 422)
            group.restaurant_id = view.restaurant_id
            group.version += 1
            group.updated_at = func.clock_timestamp()
            view.version = group.version
            db.commit()
            return view
        except Exception:
            db.rollback()
            raise

    def update_item(self, gid: UUID, item_id: UUID, data: GroupItemUpdate) -> GroupView:
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            if group.status != "open":
                raise CartError("group_locked" if group.status == "locked" else "group_closed")
            self._check_version(group, data.expected_version)
            if data.quantity is None and data.shared is None:
                raise CartError("invalid_input", 422)
            participants, profiles, allergens = _active_participants(
                db, group.id, lock_profiles=True
            )
            items = self._items(group.id, lock=True)
            target = next((i for i in items if i.id == item_id), None)
            if not target:
                raise CartError("group_item_not_found", 404)
            if target.owner_id != self.uid:
                raise CartError("group_item_not_owned", 403)
            new_qty = data.quantity if data.quantity is not None else target.quantity
            new_shared = data.shared if data.shared is not None else target.shared
            increased = new_qty > target.quantity or (new_shared and not target.shared)
            duplicate = next(
                (
                    i
                    for i in items
                    if i.id != target.id
                    and i.owner_id == self.uid
                    and i.dish_id == target.dish_id
                    and i.shared == new_shared
                ),
                None,
            )
            if duplicate:
                if duplicate.quantity + new_qty > 20:
                    raise CartError("invalid_quantity", 422)
                duplicate.quantity += new_qty
                duplicate.updated_at = func.clock_timestamp()
                db.delete(target)
                candidate = [i for i in items if i.id != target.id]
                check_id = duplicate.id
            else:
                target.quantity = new_qty
                target.shared = new_shared
                target.updated_at = func.clock_timestamp()
                candidate = items
                check_id = target.id
            catalogue = load_catalogue(db, {i.dish_id for i in candidate})
            instant = self.clock()
            view = _evaluate_group(
                db, group, self.uid, participants, profiles, allergens, candidate, catalogue, instant
            )
            line = next(l for l in view.items if l.item_id == check_id)
            if increased and not line.eligible:
                raise CartError(line.reasons[0], blocked_by=line.blocked_by)
            if increased and "budget_exceeded" in view.reasons:
                raise CartError("budget_exceeded")
            if "cart_size_limit" in view.reasons:
                raise CartError("cart_size_limit", 422)
            db.flush()
            group.version += 1
            group.updated_at = func.clock_timestamp()
            view.version = group.version
            db.commit()
            return view
        except Exception:
            db.rollback()
            raise

    def remove_item(
        self, gid: UUID, item_id: UUID, expected_version: int | None = None
    ) -> GroupView:
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            if group.status != "open":
                raise CartError("group_locked" if group.status == "locked" else "group_closed")
            self._check_version(group, expected_version)
            participants, profiles, allergens = _active_participants(
                db, group.id, lock_profiles=True
            )
            items = self._items(group.id, lock=True)
            target = next((i for i in items if i.id == item_id), None)
            if not target:
                raise CartError("group_item_not_found", 404)
            if target.owner_id != self.uid:
                raise CartError("group_item_not_owned", 403)
            db.delete(target)
            db.flush()
            remaining = [i for i in items if i.id != target.id]
            catalogue = load_catalogue(db, {i.dish_id for i in remaining})
            view = _evaluate_group(
                db,
                group,
                self.uid,
                participants,
                profiles,
                allergens,
                remaining,
                catalogue,
                self.clock(),
            )
            group.restaurant_id = view.restaurant_id
            group.version += 1
            group.updated_at = func.clock_timestamp()
            view.version = group.version
            db.commit()
            return view
        except Exception:
            db.rollback()
            raise

    def _finalize_locked(self, group: GroupOrder, expected_version: int | None) -> GroupView:
        db = self.db
        self._require_host(group)
        if group.status == "ordered":
            raise CartError("group_already_ordered")
        if group.status == "cancelled":
            raise CartError("group_closed")
        if group.status == "locked":
            raise CartError("group_already_finalized")
        self._check_version(group, expected_version)
        participants, profiles, allergens = _active_participants(
            db, group.id, lock_profiles=True
        )
        items = self._items(group.id, lock=True)
        if not items:
            raise CartError("empty_cart")
        catalogue = load_catalogue(db, {i.dish_id for i in items})
        instant = self.clock()
        view = _evaluate_group(
            db, group, self.uid, participants, profiles, allergens, items, catalogue, instant
        )
        if not view.valid:
            raise CartError(view.reasons[0])
        merged = _aggregate_items(items)
        if any(qty > 20 for qty in merged.values()):
            raise CartError("invalid_quantity", 422)
        if len(merged) > MAX_LINES or sum(merged.values()) > MAX_UNITS:
            raise CartError("cart_size_limit", 422)

        cart = db.scalar(
            select(Cart)
            .where(Cart.user_id == self.uid, Cart.status == "active")
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        if cart is None:
            cart = Cart(user_id=self.uid)
            db.add(cart)
            db.flush()
            db.add(CartConstraints(cart_id=cart.id))
            db.flush()
        rows, entries, _, _ = locked_contents(db, cart)
        if entries:
            raise CartError("host_cart_not_empty")

        from uuid import uuid4

        proposed = {dish_id: Entry(uuid4(), qty) for dish_id, qty in merged.items()}
        save_items(db, cart, rows, proposed)
        cart.restaurant_id = view.restaurant_id
        cart.version += 1
        cart.updated_at = func.clock_timestamp()
        db.flush()

        group.status = "locked"
        group.finalized_cart_id = cart.id
        group.version += 1
        group.updated_at = func.clock_timestamp()
        db.flush()
        return self._view(group, instant)

    def finalize(self, gid: UUID, expected_version: int | None = None) -> GroupView:
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            view = self._finalize_locked(group, expected_version)
            db.commit()
            return view
        except Exception:
            db.rollback()
            raise

    def reopen(self, gid: UUID, expected_version: int | None = None) -> GroupView:
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            self._require_host(group)
            self._sync_order(group)
            if group.status == "ordered":
                raise CartError("group_already_ordered")
            if group.status == "cancelled":
                raise CartError("group_closed")
            if group.status != "locked":
                raise CartError("group_not_finalized")
            self._check_version(group, expected_version)
            instant = self.clock()
            self._retire_approvals(group.id)
            if group.finalized_cart_id:
                db.get(
                    Profile, self.uid, with_for_update=True, populate_existing=True
                )
                self._retire_confirmations(group.finalized_cart_id, instant)
                cart = db.scalar(
                    select(Cart)
                    .where(
                        Cart.id == group.finalized_cart_id,
                        Cart.user_id == self.uid,
                        Cart.status == "active",
                    )
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                if cart:
                    rows, _, _, _ = locked_contents(db, cart)
                    save_items(db, cart, rows, {})
                    cart.restaurant_id = None
                    cart.version += 1
                    cart.updated_at = func.clock_timestamp()
            group.status = "open"
            group.finalized_cart_id = None
            group.version += 1
            group.updated_at = func.clock_timestamp()
            db.flush()
            view = self._view(group, instant)
            db.commit()
            return view
        except Exception:
            db.rollback()
            raise

    def cancel(self, gid: UUID, expected_version: int | None = None) -> GroupView:
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            self._require_host(group)
            self._sync_order(group)
            if group.status == "ordered":
                raise CartError("group_already_ordered")
            if group.status == "cancelled":
                view = self._view(group, self.clock())
                db.commit()
                return view
            self._check_version(group, expected_version)
            instant = self.clock()
            self._retire_approvals(group.id)
            if group.finalized_cart_id:
                db.get(
                    Profile, self.uid, with_for_update=True, populate_existing=True
                )
                self._retire_confirmations(group.finalized_cart_id, instant)
                cart = db.scalar(
                    select(Cart)
                    .where(
                        Cart.id == group.finalized_cart_id,
                        Cart.user_id == self.uid,
                        Cart.status == "active",
                    )
                    .with_for_update()
                    .execution_options(populate_existing=True)
                )
                if cart:
                    rows, _, _, _ = locked_contents(db, cart)
                    save_items(db, cart, rows, {})
                    cart.restaurant_id = None
                    cart.version += 1
                    cart.updated_at = func.clock_timestamp()
            group.status = "cancelled"
            group.invite_token_digest = None
            group.invite_revoked_at = instant
            group.finalized_cart_id = None
            group.version += 1
            group.updated_at = func.clock_timestamp()
            db.flush()
            view = self._view(group, instant)
            db.commit()
            return view
        except Exception:
            db.rollback()
            raise

    def _run_checkout(self, group: GroupOrder, token: str | None, key: str | None):
        db = self.db
        self._require_host(group)
        if group.status == "cancelled":
            raise CartError("group_closed")
        if group.status == "open":
            raise CartError("group_not_finalized")
        user_row = db.get(
            User, self.uid, with_for_update={"read": True}, populate_existing=True
        )
        if not user_row or not user_row.active:
            raise CartError("invalid_token", 401)
        participants, profiles, allergens = _active_participants(
            db, group.id, lock_profiles=True
        )
        host_profile = profiles[self.uid]
        if group.status == "locked":
            items = self._items(group.id, lock=True)
            catalogue = load_catalogue(db, {i.dish_id for i in items})
            view = _evaluate_group(
                db,
                group,
                self.uid,
                participants,
                profiles,
                allergens,
                items,
                catalogue,
                self.clock(),
            )
            if not view.valid:
                raise CartError(view.reasons[0])
            host_cart = db.scalar(
                select(Cart)
                .where(Cart.user_id == self.uid, Cart.status == "active")
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            self._verify_cart_matches_group(group, host_cart, items)
        checkout = Checkout(db, self.user, clock=self.clock)
        checkout.replayed = False
        checkout.validation_ms = None
        checkout.superseded = False
        result = checkout._resolve(host_profile, token, key, None, allow_group=True)
        return checkout, result

    def preview_order(self, gid: UUID, expected_version: int | None = None) -> tuple[Checkout, Preview]:
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            self._sync_order(group)
            if group.status == "ordered":
                raise CartError("group_already_ordered")
            self._check_version(group, expected_version)
            checkout, result = self._run_checkout(group, None, None)
            if isinstance(result, CartError):
                db.commit()
                raise result
            db.commit()
            return checkout, result
        except Exception:
            db.rollback()
            raise

    def place_order(
        self, gid: UUID, confirmation_id: str, key: str | None = None
    ) -> tuple[Checkout, Placed | Preview]:
        if not confirmation_id:
            raise CartError("confirmation_required", 422)
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            self._sync_order(group)
            checkout, result = self._run_checkout(
                group, digest(confirmation_id), digest(key) if key else None
            )
            if isinstance(result, CartError):
                db.commit()
                raise result
            if isinstance(result, Placed) and group.status == "locked":
                group.status = "ordered"
                group.order_id = result.order_id
                group.version += 1
                group.updated_at = func.clock_timestamp()
                self._retire_approvals(group.id)
            db.commit()
            return checkout, result
        except Exception:
            db.rollback()
            raise

    def _store_approval(self, group: GroupOrder, kind: str, preview: Preview) -> GroupApprovalView:
        self._retire_approvals(group.id)
        summary = preview.model_dump(mode="json", exclude={"confirmation_id"})
        summary["group_version"] = group.version
        row = GroupApproval(
            group_id=group.id,
            host_id=self.uid,
            kind=kind,
            status="pending",
            summary=summary,
            protected=vault.encrypt(preview.confirmation_id.encode()),
            expires_at=preview.expires_at,
        )
        self.db.add(row)
        self.db.flush()
        return _approval_view(row)

    def review(self, gid: UUID, expected_version: int | None = None) -> GroupView:
        """Browser-safe finalize + preview. Never returns the raw confirmation ID."""
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            self._sync_order(group)
            self._require_host(group)
            if group.status == "open":
                self._finalize_locked(group, expected_version)
            elif group.status == "locked":
                self._check_version(group, expected_version)
            elif group.status == "ordered":
                raise CartError("group_already_ordered")
            else:
                raise CartError("group_closed")
            _, preview = self._run_checkout(group, None, None)
            if isinstance(preview, CartError):
                db.commit()
                raise preview
            self._store_approval(group, "purchase", preview)
            view = self._view(group, self.clock())
            db.commit()
            return view
        except Exception:
            db.rollback()
            raise

    def decide(
        self, gid: UUID, approval_id: UUID, decision: str
    ) -> GroupDecisionResult:
        """Browser-safe explicit host decision. Decrypts confirmation server-side only."""
        db = self.db
        try:
            group = self._require_group(gid, lock=True)
            self._sync_order(group)
            self._require_host(group)
            row = db.scalar(
                select(GroupApproval)
                .where(
                    GroupApproval.id == approval_id,
                    GroupApproval.group_id == group.id,
                    GroupApproval.host_id == self.uid,
                )
                .with_for_update()
            )
            if not row:
                raise CartError("approval_not_found", 404)
            if row.status != "pending":
                raise CartError("decision_closed")
            instant = self.clock()
            if decision == "reject":
                row.status = "rejected"
                row.protected = None
                db.commit()
                return GroupDecisionResult(
                    status="rejected",
                    message="Group checkout rejected. Reopen the group to make changes or review again.",
                )
            if instant >= row.expires_at:
                row.status = "expired"
                row.protected = None
                db.commit()
                return GroupDecisionResult(
                    status="expired",
                    message="Confirmation expired. Request a fresh review.",
                )
            expected_group_version = row.summary.get("group_version")
            if (
                expected_group_version is not None
                and expected_group_version != group.version
            ):
                row.status = "invalidated"
                row.protected = None
                db.commit()
                return GroupDecisionResult(
                    status="failed",
                    error_code="group_version_conflict",
                    message="Group changed since preview. Request a fresh review.",
                )
            try:
                raw_token = vault.decrypt(row.protected).decode()
            except InvalidToken:
                row.status = "invalidated"
                row.protected = None
                db.commit()
                return GroupDecisionResult(
                    status="failed",
                    error_code="confirmation_invalidated",
                    message="Approval could not be verified. Request a fresh review.",
                )
            key = f"group.decision.{row.execution_key}"
            try:
                _, result = self._run_checkout(group, digest(raw_token), digest(key))
            except CartError as exc:
                row.status = "failed"
                row.protected = None
                db.commit()
                return GroupDecisionResult(
                    status="failed",
                    error_code=exc.code,
                    message="Order could not be placed. Review the group and try again.",
                )
            if isinstance(result, CartError):
                row.status = "failed"
                row.protected = None
                db.commit()
                return GroupDecisionResult(
                    status="failed",
                    error_code=result.code,
                    message="Order could not be placed. Request a fresh review.",
                )
            if isinstance(result, Preview):
                row.status = "completed"
                row.protected = None
                row.result = {"status": "challenge"}
                db.flush()
                child = self._store_approval(group, "additional", result)
                db.commit()
                return GroupDecisionResult(
                    status="awaiting_additional_approval",
                    message="Above ₹2,000. No order created yet. Review the total again and approve separately.",
                    pending_approval=child,
                )
            row.status = "completed"
            row.protected = None
            row.result = {
                "order_id": str(result.order_id),
                "reference": result.reference,
                "total_paise": result.total_paise,
            }
            group.status = "ordered"
            group.order_id = result.order_id
            group.version += 1
            group.updated_at = func.clock_timestamp()
            db.commit()
            return GroupDecisionResult(
                status="order_placed",
                message=f"Group order {result.reference} was placed.",
                order_id=result.order_id,
                order_reference=result.reference,
                total_paise=result.total_paise,
            )
        except Exception:
            db.rollback()
            raise
