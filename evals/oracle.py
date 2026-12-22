"""Exhaustive reference catalogue, independent of ranking, pagination and model."""

import json
from datetime import time
from functools import lru_cache
from statistics import mean

from app.delivery import Point, available, estimate

from evals.lab import REFERENCE
from evals.scenarios import ARCHIVE, unpack


@lru_cache
def index():
    files = unpack(ARCHIVE)
    venues = json.loads(files["restaurants.json"])
    points = {
        r["city"]: Point(
            lat=mean(v["lat"] for v in venues if v["city"] == r["city"]),
            lng=mean(v["lng"] for v in venues if v["city"] == r["city"]),
        )
        for r in venues
    }
    lookup = {v["id"]: v for v in venues}
    rows = {}
    for d in json.loads(files["dishes.json"]):
        r = lookup[d["restaurant_id"]]
        if not available(
            r["is_open"],
            *map(time.fromisoformat, r["open_hours"].split("-")),
            REFERENCE,
        ):
            continue
        eta = estimate(
            Point(lat=r["lat"], lng=r["lng"]),
            points[r["city"]],
            d["prep_minutes"],
            "city_reference",
        ).eta_minutes
        rows[d["id"]] = d | {
            "eta": eta,
            "city": r["city"],
            "venue": r["name"],
            "cuisine": r["cuisine"],
        }
    return rows


def quantity(case):
    return 2 if "for two" in case.messages[0].lower() else 1


def accepts(case, d, qty):
    p = case.profile
    msg = case.messages[0].lower()
    if d["city"] != p.city or d["price"] * qty > p.budget:
        return False
    if d["price"] * qty >= case.expect.get("max_total", float("inf")):
        return False
    if p.diet == "jain" and not d["jain_friendly"]:
        return False
    if p.diet in ("jain", "veg") and d["veg_type"] != "veg":
        return False
    if p.allergens and (
        d.get("allergens") is None or set(p.allergens).intersection(d["allergens"])
    ):
        return False
    if "spicy" in msg and (d["spice_level"] < 3 or d["eta"] > 30):
        return False
    if "chicken biryani" in msg and "chicken biryani" not in d["name"].lower():
        return False
    if "dessert" in msg and d["cuisine"] != "Desserts":
        return False
    if "chinese" in msg and d["cuisine"] != "Chinese":
        return False
    for requested in ("egg fried rice", "prawn curry", "paneer biryani"):
        if requested in msg and requested not in d["name"].lower():
            return False
    if case.category == "venue" and d["venue"].lower() != "spice house 7":
        return False
    return case.category not in ("clarify", "conflict")


def candidates(case):
    return {key for key, d in index().items() if accepts(case, d, quantity(case))}


def qualify(case, did, q):
    return q == quantity(case) and did in candidates(case)
