"""Local availability and single-unit simulation estimates."""

from datetime import datetime, time
from math import asin, ceil, cos, radians, sin, sqrt
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel

from .db import settings
from .schemas import Latitude, Longitude

IST = ZoneInfo("Asia/Kolkata")
Source = Literal["explicit_coordinates", "profile_coordinates", "city_reference"]


def now():
    return datetime.now(IST)


def available(enabled: bool, start: time, end: time, instant: datetime) -> bool:
    if enabled is not True or not isinstance(start, time) or not isinstance(end, time):
        return False
    if start.tzinfo or end.tzinfo or start == end or instant.utcoffset() is None:
        return False
    local = instant.astimezone(IST).time()
    if start < end:
        return start <= local < end
    return local >= start or local < end


class Point(BaseModel, frozen=True):
    lat: Latitude
    lng: Longitude


def haversine(a: Point, b: Point) -> float:
    h = (
        sin(radians(b.lat - a.lat) / 2) ** 2
        + cos(radians(a.lat))
        * cos(radians(b.lat))
        * sin(radians(b.lng - a.lng) / 2) ** 2
    )
    return 2 * settings.earth_radius_km * asin(sqrt(min(1, h)))


class Estimate(BaseModel):
    distance_km: float
    road_distance_km: float
    travel_minutes: int
    prep_minutes: int
    eta_minutes: int
    location_source: Source
    approximate: Literal[True] = True


def estimate(origin: Point, destination: Point, prep: int, source: Source) -> Estimate:
    distance = haversine(origin, destination)
    road = distance * settings.road_distance_multiplier
    travel = ceil(road / settings.delivery_speed_kmh * 60)
    return Estimate(
        distance_km=round(distance, 4),
        road_distance_km=round(road, 4),
        travel_minutes=travel,
        prep_minutes=prep,
        eta_minutes=prep + travel,
        location_source=source,
    )


class Price(BaseModel):
    unit_paise: int
    quantity: Literal[1] = 1
    subtotal_paise: int
    delivery_paise: Literal[0] = 0
    fees_paise: Literal[0] = 0
    total_paise: int


def quote(unit_paise: int) -> Price:
    return Price(
        unit_paise=unit_paise, subtotal_paise=unit_paise, total_paise=unit_paise
    )
