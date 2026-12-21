from datetime import datetime, time, UTC

import pytest
from app.delivery import IST, Point, available, estimate, haversine, quote
from app.db import Settings
from pydantic import ValidationError


@pytest.mark.parametrize(
    "start,end,hour,minute,expected",
    [
        (10, 23, 9, 59, False),
        (10, 23, 10, 0, True),
        (10, 23, 15, 0, True),
        (10, 23, 23, 0, False),
        (10, 23, 23, 1, False),
        (18, 2, 17, 59, False),
        (18, 2, 18, 0, True),
        (18, 2, 23, 45, True),
        (18, 2, 0, 0, True),
        (18, 2, 1, 59, True),
        (18, 2, 2, 0, False),
        (18, 2, 3, 0, False),
        (10, 10, 10, 0, False),
    ],
)
def test_hours(start, end, hour, minute, expected):
    instant = datetime(2026, 1, 1, hour, minute, tzinfo=IST).astimezone(UTC)
    assert available(True, time(start), time(end), instant) == expected
    assert not available(False, time(start), time(end), instant)


@pytest.mark.parametrize("bad", [None, "10:00", 42])
def test_unknown_hours(bad):
    assert not available(True, bad, time(23), datetime.now(IST))


@pytest.mark.parametrize(
    "lat,lng", [(91, 0), (-91, 0), (0, 181), (0, -181), (None, None), (float("nan"), 0)]
)
def test_invalid_point(lat, lng):
    with pytest.raises(ValidationError):
        Point(lat=lat, lng=lng)


def test_distance_and_rounding(monkeypatch):
    from app.db import settings

    monkeypatch.setattr(settings, "earth_radius_km", 6371)
    monkeypatch.setattr(settings, "delivery_speed_kmh", 20)
    monkeypatch.setattr(settings, "road_distance_multiplier", 1.3)
    a = Point(lat=0, lng=0)
    b = Point(lat=0, lng=1)
    c = Point(lat=0, lng=0.01)
    assert haversine(a, b) == pytest.approx(111.19493, abs=0.0001)
    assert estimate(a, a, 12, "city_reference").eta_minutes == 12
    trip = estimate(a, c, 12, "city_reference")
    assert trip.travel_minutes == 5 and trip.eta_minutes == 17
    assert estimate(a, c, 13, "profile_coordinates").eta_minutes == 18
    assert estimate(a, b, 12, "explicit_coordinates").eta_minutes > 17


@pytest.mark.parametrize(
    "key", ["delivery_speed_kmh", "earth_radius_km", "road_distance_multiplier"]
)
def test_config(key):
    with pytest.raises(ValidationError):
        Settings(**{key: 0})


def test_pricing():
    p = quote(29999)
    assert p.unit_paise == p.subtotal_paise == p.total_paise == 29999
    assert p.delivery_paise == p.fees_paise == 0 and p.quantity == 1
