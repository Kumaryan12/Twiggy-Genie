"""Shared discovery service. Catalogue text is data, never policy."""

import json
import logging
import re
from datetime import datetime, time
from time import perf_counter
from typing import Literal, get_args

from pydantic import BaseModel, Field, model_validator
from pydantic_core import PydanticCustomError
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, defer

from .db import settings
from .delivery import Estimate, Point, Price, Source, available, estimate, quote
from .models import (
    Allergen,
    Cart,
    CartAllergen,
    CartConstraints,
    Dish,
    DishAllergen,
    Profile,
    Restaurant,
    User,
    UserAllergen,
)
from .policy import ceiling, compatible, diet_ok, intersection
from .preferences import history
from .recommendations import city_weather, context_score, meal_period
from .schemas import Diet, Input, Name, Tags

Sort = Literal["rating", "price", "fastest"]


class Criteria(Input):
    city: Name | None = Field(
        None,
        description="Defaults to the profile city for search and the restaurant city for ID lookups.",
    )
    q: Name | None = Field(
        None, description="Literal substring of restaurant or dish name, ignoring case."
    )
    cuisine: Name | None = Field(
        None, description="Exact catalogue cuisine, ignoring case."
    )
    max_price: int | None = Field(
        None, gt=0, le=21474836, description="Inclusive unit price in whole INR."
    )
    max_total: int | None = Field(
        None,
        gt=0,
        le=21474836,
        description="Inclusive single-unit total in whole INR. Cannot raise saved budget.",
    )
    min_restaurant_rating: float = Field(0, ge=0, le=5)
    min_dish_rating: float = Field(0, ge=0, le=5)
    min_spice: int = Field(0, ge=0, le=5)
    max_spice: int = Field(5, ge=0, le=5)
    max_eta: int | None = Field(
        None, gt=0, description="Inclusive estimated minutes including preparation."
    )
    diet: Diet | None = Field(None, description="Intersection with saved diet.")
    exclude_allergens: Tags = Field(
        default_factory=list,
        description="Repeat to add excluded tags to saved restrictions.",
    )
    jain_friendly: bool = Field(
        False, description="Require Jain-compatible vegetarian dishes."
    )
    latitude: float | None = Field(
        None,
        ge=-90,
        le=90,
        description="Temporary delivery latitude in degrees, requires longitude.",
    )
    longitude: float | None = Field(
        None,
        ge=-180,
        le=180,
        description="Temporary delivery longitude in degrees, requires latitude.",
    )

    @model_validator(mode="after")
    def validate_filters(self):
        if self.min_spice > self.max_spice or any(
            "\x00" in v for v in (self.city, self.q, self.cuisine) if v
        ):
            raise ValueError("Invalid filters")
        if (self.latitude is None) != (self.longitude is None):
            raise PydanticCustomError(
                "invalid_coordinates", "Coordinates must be paired"
            )
        return self


class Filters(Criteria):
    personalized: bool = False

    sort: Sort = Field(
        "rating",
        description="Restaurant rating then dish rating, cheapest dish, or shortest dish ETA.",
    )
    page: int = Field(1, ge=1, le=1000)
    page_size: int = Field(20, ge=1, le=50)
    availability: Literal["open", "all"] = Field(
        "open", description="all includes closed catalogue entries marked ineligible."
    )


class RestaurantView(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    opening_time: time
    closing_time: time
    is_open: bool
    available: bool


class DishView(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    allergens_known: bool
    allergens: list[str] | None
    spice_level: int
    rating: float
    price: Price
    delivery: Estimate
    eligible: bool
    reasons: list[str]


class Match(BaseModel):
    recommendation_reason: Literal["ordered_before", "similar_cuisine"] | None = None
    restaurant: RestaurantView
    dish: DishView


class Page(BaseModel):
    total: int
    page: int
    page_size: int
    effective_max_total_paise: int
    location_source: Source


class Results(Page):
    items: list[Match]
    venue_resolution: Literal["exact", "missing", "ambiguous", "closed"] | None = None
    dish_conflict: list[str] = Field(default_factory=list)
    dish_metadata_unknown: bool = False
    dish_missing_in_city: bool = False


class Menu(Page):
    restaurant: RestaurantView
    items: list[DishView]


class Options(BaseModel):
    cities: list[str]
    cuisines: list[str]
    diets: list[Diet]
    veg_types: list[str]
    allergens: list[str]
    spice_range: tuple[int, int]
    sorts: list[Sort]


class DiscoveryError(Exception):
    def __init__(self, code, status=422, **details):
        self.details = details
        self.code = code
        self.status = status
        super().__init__(code)


def options(db: Session) -> Options:
    def values(field):
        return db.scalars(select(field).distinct().order_by(field)).all()

    return Options(
        cities=values(Restaurant.city),
        cuisines=values(Restaurant.cuisine),
        diets=get_args(Diet),
        veg_types=values(Dish.veg_type),
        allergens=values(Allergen.name),
        spice_range=db.execute(
            select(func.min(Dish.spice_level), func.max(Dish.spice_level))
        ).one(),
        sorts=get_args(Sort),
    )


def describe(r: Restaurant, instant: datetime) -> RestaurantView:
    return RestaurantView(
        id=r.id,
        name=r.name,
        city=r.city,
        cuisine=r.cuisine,
        rating=r.rating,
        price_band=r.price_band,
        is_open=r.is_open,
        opening_time=r.opening_time,
        closing_time=r.closing_time,
        available=available(r.is_open, r.opening_time, r.closing_time, instant),
    )


def restaurant(db: Session, rid: str) -> Restaurant:
    if not re.fullmatch(r"R[0-9]{3}", rid):
        raise DiscoveryError("invalid_restaurant_id", 404)
    r = db.scalar(
        select(Restaurant)
        .options(defer(Restaurant.description, raiseload=True))
        .where(Restaurant.id == rid)
    )
    if not r:
        raise DiscoveryError("invalid_restaurant_id", 404)
    return r


def destination(
    filters: Criteria, profile: Profile, city: str, reference
) -> tuple[Point, Source]:
    if filters.latitude is not None:
        return Point(
            lat=filters.latitude, lng=filters.longitude
        ), "explicit_coordinates"
    if (
        profile.city == city
        and profile.latitude is not None
        and profile.longitude is not None
    ):
        return Point(lat=profile.latitude, lng=profile.longitude), "profile_coordinates"
    if reference is None or None in reference:
        raise DiscoveryError("location_unavailable")
    return Point(lat=reference[0], lng=reference[1]), "city_reference"


def rank(match: Match, sort: Sort):
    r, d = match.restaurant, match.dish
    key = {
        "rating": (-r.rating, -d.rating),
        "price": (d.price.total_paise,),
        "fastest": (d.delivery.eta_minutes,),
    }[sort]
    return (not d.eligible, *key, r.id, d.id)


class Discovery:
    def __init__(self, db: Session, user: User, instant: datetime):
        self.db = db
        self.instant = instant
        saved = (
            select(func.array_agg(UserAllergen.allergen))
            .where(UserAllergen.user_id == Profile.user_id)
            .correlate(Profile)
            .scalar_subquery()
        )
        temporary = (
            select(func.array_agg(CartAllergen.allergen))
            .where(CartAllergen.cart_id == Cart.id)
            .correlate(Cart)
            .scalar_subquery()
        )
        self.profile, self.rules, profile_tags, order_tags = db.execute(
            select(Profile, CartConstraints, saved, temporary)
            .select_from(Profile)
            .outerjoin(
                Cart, (Cart.user_id == Profile.user_id) & (Cart.status == "active")
            )
            .outerjoin(CartConstraints, CartConstraints.cart_id == Cart.id)
            .where(Profile.user_id == user.id)
            .execution_options(populate_existing=True)
        ).one()
        self.exclusions = set(profile_tags or []) | set(order_tags or [])
        self.diet = intersection(
            self.profile.diet, self.rules.diet if self.rules else None
        )

    def _apply_order(self, f: Filters, city: str):
        c = self.rules
        if not c:
            return f
        changes = {
            "max_eta": ceiling(f.max_eta, c.max_eta),
            "min_spice": max(f.min_spice, c.min_spice or 0),
            "max_spice": ceiling(f.max_spice, c.max_spice),
        }
        if f.latitude is None and c.location_city == city:
            changes.update(latitude=c.latitude, longitude=c.longitude)
        return f.model_copy(update=changes)

    def context(self, f: Criteria, target: Restaurant | None):
        requested = f.city or (target.city if target else self.profile.city)
        row = self.db.execute(
            select(Restaurant.city, func.avg(Restaurant.lat), func.avg(Restaurant.lng))
            .where(func.lower(Restaurant.city) == requested.lower())
            .group_by(Restaurant.city)
        ).one_or_none()
        if not row:
            raise DiscoveryError("unsupported_city")
        if target and target.city != row.city:
            raise DiscoveryError("city_mismatch")
        f = self._apply_order(f, row.city)
        point, source = destination(f, self.profile, row.city, row[1:])
        return row.city, point, source, f

    def venues(self, f: Criteria, city: str, target: Restaurant | None):
        stmt = (
            select(Restaurant)
            .options(defer(Restaurant.description, raiseload=True))
            .where(Restaurant.city == city)
        )
        if target and not f.cuisine:
            return {
                target.id: (
                    describe(target, self.instant),
                    Point(lat=target.lat, lng=target.lng),
                )
            }
        if target:
            stmt = stmt.where(Restaurant.id == target.id)
        if f.cuisine:
            condition = func.lower(Restaurant.cuisine) == f.cuisine.lower()
            if not self.db.scalar(
                select(select(Restaurant.id).where(condition).exists())
            ):
                raise DiscoveryError(
                    "unknown_cuisine",
                    supported_cuisines=list(
                        self.db.scalars(
                            select(Restaurant.cuisine)
                            .distinct()
                            .order_by(Restaurant.cuisine)
                            .limit(32)
                        )
                    ),
                )
            stmt = stmt.where(condition)
        return {
            r.id: (describe(r, self.instant), Point(lat=r.lat, lng=r.lng))
            for r in self.db.scalars(stmt)
        }

    def candidates(self, f: Criteria, venues: dict, cap: int, did: str | None):
        tags = func.array_agg(DishAllergen.allergen).filter(
            DishAllergen.allergen.is_not(None)
        )
        stmt = (
            select(Dish, tags)
            .options(defer(Dish.description, raiseload=True))
            .outerjoin(DishAllergen, Dish.id == DishAllergen.dish_id)
            .where(Dish.restaurant_id.in_(venues))
            .group_by(Dish.id)
        )
        if did:
            stmt = stmt.where(Dish.id == did)
        else:
            stmt = stmt.where(
                Dish.price_paise <= cap,
                Dish.rating >= f.min_dish_rating,
                Dish.spice_level.between(f.min_spice, f.max_spice),
            )
            if f.q:
                matching = [
                    k
                    for k, (r, _) in venues.items()
                    if f.q.casefold() in r.name.casefold()
                ]
                stmt = stmt.where(
                    or_(
                        Dish.restaurant_id.in_(matching),
                        Dish.name.icontains(f.q, autoescape=True),
                    )
                )
        return self.db.execute(stmt)

    def dish_evidence(self, name, venues, excluded):
        if not name or not excluded:
            return [], False, False
        matches_name = or_(
            func.lower(Dish.name) == name.lower(),
            Dish.name.istartswith(name + " (", autoescape=True),
        )
        selected = self.db.execute(
            select(
                Dish.allergens_known,
                func.array_agg(DishAllergen.allergen).filter(
                    DishAllergen.allergen.is_not(None)
                ),
            )
            .outerjoin(DishAllergen, Dish.id == DishAllergen.dish_id)
            .where(
                Dish.restaurant_id.in_(venues),
                matches_name,
            )
            .group_by(Dish.id)
        ).all()
        if not selected:
            known_elsewhere = self.db.scalar(
                select(Dish.id).where(matches_name).limit(1)
            )
            return [], False, known_elsewhere is not None
        conflicts = [
            excluded.intersection(tags or []) if known else set()
            for known, tags in selected
        ]
        # Only describe a conflict when every matching variant has verified excluded ingredients.
        if all(conflicts):
            return sorted(set.union(*conflicts)), False, False
        unknown = any(not known for known, _ in selected) and all(
            conflict or not known
            for conflict, (known, _) in zip(conflicts, selected, strict=True)
        )
        return [], unknown, False

    def discover(
        self,
        f: Filters,
        *,
        rid: str | None = None,
        did: str | None = None,
        venue_name: str | None = None,
        dish_name: str | None = None,
        explicit_sort: bool | None = None,
    ) -> Results | Menu | Match:
        start = perf_counter()
        if explicit_sort is None:
            explicit_sort = "sort" in f.model_fields_set
        if did is not None:
            if not re.fullmatch(r"D[0-9]{4}", did):
                raise DiscoveryError("invalid_dish_id", 404)
            rid = self.db.scalar(select(Dish.restaurant_id).where(Dish.id == did))
            if not rid:
                raise DiscoveryError("invalid_dish_id", 404)
        target = restaurant(self.db, rid) if rid else None
        city, point, source, f = self.context(f, target)
        venues = self.venues(f, city, target)
        venue_resolution = None
        if venue_name:
            exact = {
                key: value
                for key, value in venues.items()
                if value[0].name.casefold() == venue_name.casefold()
            }
            if len(exact) == 1:
                venues = exact
                venue_resolution = (
                    "exact" if next(iter(exact.values()))[0].available else "closed"
                )
            else:
                similar = [
                    value
                    for value in venues.values()
                    if venue_name.casefold() in value[0].name.casefold()
                ]
                venue_resolution = "ambiguous" if similar or exact else "missing"
                venues = {}
        evidence_venues = set(venues)
        if did and rid not in venues:
            raise DiscoveryError("filter_mismatch")
        if not did:
            venues = {
                k: v
                for k, v in venues.items()
                if v[0].rating >= f.min_restaurant_rating
                and (v[0].available or f.availability == "all")
            }
        total_cap = ceiling(
            self.profile.budget_paise,
            self.rules.max_total_paise if self.rules else None,
            f.max_total * 100 if f.max_total else self.profile.budget_paise,
        )
        cap = min(total_cap, f.max_price * 100 if f.max_price else total_cap)
        excluded = set(self.exclusions or []) | set(f.exclude_allergens)
        matches = []
        count = 0
        for d, tags in self.candidates(f, venues, cap, did):
            count += 1
            r, origin = venues[d.restaurant_id]
            listed = sorted(tags or []) if d.allergens_known else None
            reasons = []
            if did and (
                r.rating < f.min_restaurant_rating
                or d.rating < f.min_dish_rating
                or not f.min_spice <= d.spice_level <= f.max_spice
                or (
                    f.q
                    and f.q.casefold() not in r.name.casefold()
                    and f.q.casefold() not in d.name.casefold()
                )
            ):
                reasons.append("filter_mismatch")
            if not compatible(self.diet, d.veg_type, d.jain_friendly, excluded, listed):
                reasons.append("profile_restriction")
            if (f.diet and not diet_ok(f.diet, d.veg_type, d.jain_friendly)) or (
                f.jain_friendly and not diet_ok("jain", d.veg_type, d.jain_friendly)
            ):
                reasons.append("diet_restriction")
            if reasons and not did:
                continue
            price = quote(d.price_paise)
            if price.total_paise > total_cap or price.unit_paise > cap:
                reasons.append("over_budget")
            eta = estimate(origin, point, d.prep_minutes, source)
            if f.max_eta and eta.eta_minutes > f.max_eta:
                reasons.append("eta_exceeded")
            if reasons and not did:
                continue
            if not r.available:
                reasons.append("closed")
            item = DishView(
                id=d.id,
                name=d.name,
                restaurant_id=d.restaurant_id,
                veg_type=d.veg_type,
                jain_friendly=d.jain_friendly,
                allergens_known=d.allergens_known,
                allergens=listed,
                spice_level=d.spice_level,
                rating=d.rating,
                price=price,
                delivery=eta,
                eligible=not reasons,
                reasons=reasons,
            )
            matches.append(Match(restaurant=r, dish=item))
        if did:
            if not matches:
                raise DiscoveryError("invalid_dish_id", 404)
            return matches[0]
        learned = (
            history(self.db, self.profile)
            if f.personalized
            and f.sort == "rating"
            and not explicit_sort
            and not f.q
            and not rid
            and not venue_name
            else None
        )
        contextual = (
            f.personalized
            and f.sort == "rating"
            and not explicit_sort
            and not any((f.q, f.cuisine, rid, venue_name, dish_name))
            and any(m.dish.eligible for m in matches)
        )
        period = meal_period(self.instant) if contextual else None
        weather = (
            city_weather.condition(city)
            if contextual and settings.weather_recommendations_enabled
            else None
        )

        def recommendation_rank(m):
            weather_match, meal_match = (
                context_score(m.dish.name, period, weather)
                if period and m.dish.eligible
                else (False, False)
            )
            return (
                not m.dish.eligible,
                -learned.score(m) if learned else 0,
                -weather_match,
                -meal_match,
                *rank(m, f.sort),
            )

        matches.sort(key=recommendation_rank)
        if learned:
            for match in matches:
                if match.dish.eligible:
                    match.recommendation_reason = learned.reason(match)
        if not rid:
            best = {}
            for m in matches:
                best.setdefault(m.restaurant.id, m)
            matches = list(best.values())
        offset = (f.page - 1) * f.page_size
        page = matches[offset : offset + f.page_size]
        logging.getLogger("twiggy").info(
            json.dumps(
                {
                    "event": "menu" if rid else "search",
                    "candidates": count,
                    "eligible": sum(m.dish.eligible for m in matches),
                    "filters": sorted(f.model_dump(exclude_defaults=True)),
                    "eta_mode": source,
                    "duration_ms": round((perf_counter() - start) * 1000, 2),
                }
            )
        )
        meta = {
            "total": len(matches),
            "page": f.page,
            "page_size": f.page_size,
            "effective_max_total_paise": total_cap,
            "location_source": source,
        }
        if target:
            return Menu(
                **meta,
                restaurant=describe(target, self.instant),
                items=[m.dish for m in page],
            )
        conflict, unknown, missing = self.dish_evidence(
            dish_name, evidence_venues, excluded
        )
        return Results(
            **meta,
            items=page,
            venue_resolution=venue_resolution,
            dish_conflict=conflict,
            dish_metadata_unknown=unknown,
            dish_missing_in_city=missing,
        )
