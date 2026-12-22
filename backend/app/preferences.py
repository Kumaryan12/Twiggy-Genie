"""Owner-scoped, bounded aggregation of delivered purchases."""

from collections import Counter
from dataclasses import dataclass, field
from statistics import median

from pydantic import BaseModel
from sqlalchemy import select

from .models import Fulfilment, Order, OrderItem, Restaurant

HISTORY_LIMIT = 100
MIN_PURCHASES = 2
WEIGHTS = (45, 25, 20, 10)


def delivered(owner):
    return (
        select(Order)
        .join(Fulfilment, Fulfilment.order_id == Order.id)
        .where(Order.user_id == owner, Fulfilment.status == "DELIVERED")
        .order_by(Order.created_at.desc(), Order.id.desc())
    )


class PreferencesView(BaseModel):
    enabled: bool
    eligible_order_count: int
    frequent_dishes: list[str]
    frequent_restaurants: list[str]
    favourite_cuisines: list[str]
    typical_order_total_paise: int | None
    typical_quantity: int | None
    historical_unit_price_range_paise: tuple[int, int] | None
    historical_spice_range: tuple[int, int] | None


@dataclass
class History:
    enabled: bool
    orders: int = 0
    dishes: Counter = field(default_factory=Counter)
    restaurants: Counter = field(default_factory=Counter)
    cuisines: Counter = field(default_factory=Counter)
    dish_counts: Counter = field(default_factory=Counter)
    cuisine_counts: Counter = field(default_factory=Counter)
    totals: list[int] = field(default_factory=list)
    prices: list[int] = field(default_factory=list)
    spices: list[int] = field(default_factory=list)
    quantities: list[int] = field(default_factory=list)

    def top(self, counts):
        return sorted(counts, key=lambda k: (-counts[k], k))[:5]

    def public(self):
        enough = self.orders >= MIN_PURCHASES
        return PreferencesView(
            enabled=self.enabled,
            eligible_order_count=self.orders,
            frequent_dishes=self.top(self.dishes) if enough else [],
            frequent_restaurants=self.top(self.restaurants) if enough else [],
            favourite_cuisines=self.top(self.cuisines) if enough else [],
            typical_order_total_paise=int(median(self.totals)) if enough else None,
            typical_quantity=int(median(self.quantities))
            if enough and self.quantities
            else None,
            historical_unit_price_range_paise=(min(self.prices), max(self.prices))
            if enough and self.prices
            else None,
            historical_spice_range=(min(self.spices), max(self.spices))
            if enough and self.spices
            else None,
        )

    def score(self, match):
        if not match.dish.eligible or self.orders < MIN_PURCHASES:
            return 0
        affinity = (
            self.dishes[match.dish.id],
            self.restaurants[match.restaurant.id],
            self.cuisines[match.restaurant.cuisine],
        )
        if self.prices:
            typical = median(self.prices)
            price = match.dish.price.unit_paise
            price_affinity = 100 * min(typical, price) // max(typical, price)
        else:
            price_affinity = 0
        return sum(
            w * v for w, v in zip(WEIGHTS, (*affinity, price_affinity), strict=True)
        )

    def reason(self, match):
        if self.orders < MIN_PURCHASES:
            return None
        if self.dish_counts[match.dish.id] >= 2:
            return "ordered_before"
        if self.cuisine_counts[match.restaurant.cuisine] >= 2:
            return "similar_cuisine"
        return None


def history(db, profile):
    result = History(profile.personalization_enabled)
    if not result.enabled:
        return result
    recent = delivered(profile.user_id).limit(HISTORY_LIMIT).subquery()
    rows = db.execute(
        select(
            recent.c.id,
            recent.c.total_paise,
            recent.c.restaurant_id,
            Restaurant.cuisine,
            OrderItem.dish_id,
            OrderItem.quantity,
            OrderItem.unit_price_paise,
            OrderItem.metadata_snapshot,
        )
        .join(Restaurant, Restaurant.id == recent.c.restaurant_id)
        .join(OrderItem, OrderItem.order_id == recent.c.id)
        .order_by(recent.c.created_at.desc(), recent.c.id.desc(), OrderItem.dish_id)
    )
    seen = {}
    for oid, total, restaurant, cuisine, dish, quantity, price, metadata in rows:
        if oid not in seen:
            weight = max(1, HISTORY_LIMIT - len(seen))
            seen[oid] = weight
            result.restaurants[restaurant] += weight
            result.cuisines[cuisine] += weight
            result.cuisine_counts[cuisine] += 1
            result.totals.append(total)
        result.dishes[dish] += seen[oid]
        result.dish_counts[dish] += 1
        result.quantities.append(quantity)
        result.prices.append(price)
        spice = metadata.get("spice")
        if type(spice) is int and 0 <= spice <= 5:
            result.spices.append(spice)
    result.orders = len(seen)
    for counts in (result.dishes, result.restaurants, result.cuisines):
        for key in counts:
            counts[key] = 100 * counts[key] // sum(seen.values())
    return result
