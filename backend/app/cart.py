"""Cart policy and validation. No commit, HTTP or tool calls in this module."""

from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer

from .cart_schemas import CartView, Constraints, Line, Rules
from .catalogue import Criteria, destination
from .delivery import Point, available, estimate, quote
from .models import CartConstraints, Dish, DishAllergen, Profile, Restaurant
from .policy import allergens_ok, diet_ok

MAX_LINES = 20
MAX_UNITS = 100
# The four existing permission sets are nested from narrowest to broadest.
DIETS = ("jain", "veg", "eggetarian", "nonveg")


class CartError(Exception):
    def __init__(self, code, status=409, **details):
        super().__init__(code)
        self.code = code
        self.status = status
        self.details = details


@dataclass(frozen=True)
class Entry:
    item_id: UUID
    quantity: int


def intersection(*diets):
    return min((d for d in diets if d is not None), key=DIETS.index, default=None)


def tighten(c: CartConstraints, patch: Constraints, city: str):
    """Merge only narrower restrictions. Coordinates are a replaceable pair."""
    c.diet = intersection(c.diet, patch.diet, "jain" if patch.jain_friendly else None)
    for key, value in (
        ("max_total_paise", patch.max_total * 100 if patch.max_total else None),
        ("max_eta", patch.max_eta),
        ("min_spice", patch.min_spice),
        ("max_spice", patch.max_spice),
    ):
        if value is not None:
            old = getattr(c, key)
            combine = max if key == "min_spice" else min
            setattr(c, key, value if old is None else combine(old, value))
    if (
        c.min_spice is not None
        and c.max_spice is not None
        and c.min_spice > c.max_spice
    ):
        raise CartError("invalid_cart_constraint", 422)
    if patch.latitude is not None:
        c.latitude, c.longitude, c.location_city = patch.latitude, patch.longitude, city


def totals(subtotal: int, budget: int):
    charges = quote(subtotal)
    return {
        "subtotal_paise": subtotal,
        "delivery_paise": charges.delivery_paise,
        "fees_paise": charges.fees_paise,
        "total_paise": charges.total_paise,
        "remaining_budget_paise": budget - charges.total_paise,
        "requires_additional_confirmation": charges.total_paise > 200000,
    }


def load_catalogue(db: Session, ids: set[str]):
    if not ids:
        return {}, {}, {}
    # Lock in seed order. The seed updates parent records before replacing links.
    venues = db.scalars(
        select(Restaurant)
        .options(defer(Restaurant.description, raiseload=True))
        .where(Restaurant.id.in_(select(Dish.restaurant_id).where(Dish.id.in_(ids))))
        .order_by(Restaurant.id)
        .with_for_update(read=True)
        .execution_options(populate_existing=True)
    )
    restaurants = {r.id: r for r in venues}
    dishes = {
        d.id: d
        for d in db.scalars(
            select(Dish)
            .options(defer(Dish.description, raiseload=True))
            .where(Dish.id.in_(ids))
            .order_by(Dish.id)
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
    }
    if dishes.keys() != ids:
        raise CartError("dish_not_found", 404)
    if any(d.restaurant_id not in restaurants for d in dishes.values()):
        raise CartError("catalogue_changed")
    tags = {key: [] for key in ids}
    for dish_id, tag in db.execute(
        select(DishAllergen.dish_id, DishAllergen.allergen)
        .where(DishAllergen.dish_id.in_(ids))
        .with_for_update(read=True)
    ):
        tags[dish_id].append(tag)
    return restaurants, dishes, tags


def cart_eta(db, profile, c, r, prep):
    if profile.city != r.city or (c.location_city and c.location_city != profile.city):
        return None
    reference = None
    if c.latitude is None and profile.latitude is None:
        reference = db.execute(
            select(func.avg(Restaurant.lat), func.avg(Restaurant.lng)).where(
                Restaurant.city == r.city
            )
        ).one()
    point, source = destination(
        Criteria(latitude=c.latitude, longitude=c.longitude), profile, r.city, reference
    )
    return estimate(Point(lat=r.lat, lng=r.lng), point, prep, source)


def validate_cart(
    db: Session,
    cart,
    profile: Profile,
    c: CartConstraints,
    extra: set[str],
    saved: set[str],
    entries: dict[str, Entry],
    catalogue,
    instant: datetime,
) -> CartView:
    restaurants, dishes, tags = catalogue
    ids = {dishes[k].restaurant_id for k in entries}
    if len(ids) > 1:
        raise CartError("cart_restaurant_conflict")
    r = restaurants[next(iter(ids))] if ids else None
    diet = intersection(profile.diet, c.diet)
    excluded = sorted(extra | saved)
    budget = min(profile.budget_paise, c.max_total_paise or profile.budget_paise)
    delivery = None
    common = []
    if r:
        if not available(r.is_open, r.opening_time, r.closing_time, instant):
            common.append("restaurant_closed")
        delivery = cart_eta(
            db, profile, c, r, max(dishes[k].prep_minutes for k in entries)
        )
        if delivery is None:
            common.append("city_mismatch")
    lines = []
    for key, item in sorted(entries.items()):
        d = dishes[key]
        reasons = common.copy()
        listed = tags[key] if d.allergens_known else None
        if not diet_ok(diet, d.veg_type, d.jain_friendly):
            reasons.append("diet_violation")
        if not allergens_ok(excluded, listed):
            reasons.append(
                "allergen_metadata_unknown" if listed is None else "allergen_conflict"
            )
        if (c.min_spice is not None and d.spice_level < c.min_spice) or (
            c.max_spice is not None and d.spice_level > c.max_spice
        ):
            reasons.append("spice_violation")
        if (
            delivery
            and c.max_eta
            and d.prep_minutes + delivery.travel_minutes > c.max_eta
        ):
            reasons.append("eta_limit_exceeded")
        lines.append(
            Line(
                item_id=item.item_id,
                dish_id=key,
                name=d.name,
                quantity=item.quantity,
                unit_price_paise=d.price_paise,
                subtotal_paise=item.quantity * d.price_paise,
                eligible=not reasons,
                reasons=reasons,
            )
        )
    money = totals(sum(line.subtotal_paise for line in lines), budget)
    reasons = list(dict.fromkeys(reason for line in lines for reason in line.reasons))
    if money["remaining_budget_paise"] < 0:
        reasons.append("budget_exceeded")
    rules = Rules(
        diet=c.diet,
        exclude_allergens=sorted(extra),
        max_total_paise=c.max_total_paise,
        max_eta=c.max_eta,
        min_spice=c.min_spice,
        max_spice=c.max_spice,
        explicit_location=c.latitude is not None,
    )
    return CartView(
        cart_id=cart.id,
        version=cart.version,
        status=cart.status,
        restaurant_id=r.id if r else None,
        restaurant_name=r.name if r else None,
        items=lines,
        constraints=rules,
        effective_diet=diet,
        effective_allergens=excluded,
        effective_budget_paise=budget,
        delivery=delivery,
        valid=not reasons,
        reasons=reasons,
        **money,
    )
