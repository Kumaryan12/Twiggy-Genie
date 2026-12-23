"""Soft city-level context for eligible recommendations."""

import math
import re
from datetime import UTC, datetime
from threading import Lock
from time import monotonic

import httpx

from .delivery import IST

WEATHER_URL = "https://api.open-meteo.com/v1/forecast"
# Fixed city centres. No user or restaurant coordinates leave the backend.
CITY_POINTS = {
    "bengaluru": (12.97, 77.59),
    "chennai": (13.08, 80.27),
    "delhi": (28.61, 77.21),
    "hyderabad": (17.38, 78.49),
    "mumbai": (19.08, 72.88),
    "pune": (18.52, 73.86),
}
RAIN_CODES = {51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82, 95, 96, 99}
WEATHER_CODES = RAIN_CODES | {0, 1, 2, 3, 45, 48, 71, 73, 75, 77, 85, 86}
MEAL_WORDS = {
    "breakfast": r"idli|dosa|upma|poha|paratha|uttapam|sandwich|breakfast",
    "lunch": r"thali|rice|biryani|bowl|curry|dal|meal|khichdi",
    "evening snacks": r"samosa|pakora|pakoda|chaat|sandwich|momos?|tea|chai|snack",
    "dinner": r"thali|biryani|curry|dal|paneer|roti|naan|noodles?|khichdi",
    "late-night": r"khichdi|soup|sandwich|idli|roll|wrap|noodles?",
}
WARM = r"soup|chai|tea|rasam|khichdi|stew"
REFRESHING = r"lassi|chaas|buttermilk|lemonade|juice|salad|raita|smoothie|ice cream"


def meal_period(instant: datetime):
    hour = instant.astimezone(IST).hour
    if 6 <= hour < 11:
        return "breakfast"
    if 11 <= hour < 16:
        return "lunch"
    if 16 <= hour < 19:
        return "evening snacks"
    if 19 <= hour < 23:
        return "dinner"
    return "late-night"


def context_score(name: str, period: str, condition: str | None):
    food = name.casefold()
    weather_words = (
        REFRESHING
        if condition == "hot"
        else WARM
        if condition in {"rain", "cold"}
        else None
    )
    weather = bool(weather_words and re.search(rf"\b(?:{weather_words})\b", food))
    meal = bool(re.search(rf"\b(?:{MEAL_WORDS[period]})\b", food))
    return (weather, meal)


class CityWeather:
    def __init__(self):
        self.entries = {}
        self.lock = Lock()

    def condition(self, city: str):
        key = city.casefold()
        if key not in CITY_POINTS:
            return None
        with self.lock:
            if (cached := self.entries.get(key)) and cached[0] > monotonic():
                return cached[1]
            # Other callers fall back immediately while one caller refreshes.
            self.entries[key] = (monotonic() + 60, None)
        condition = self.fetch(CITY_POINTS[key])
        with self.lock:
            # Cache a valid neutral condition as well as hot/cold/rain.
            self.entries[key] = (monotonic() + (900 if condition else 60), condition)
        return condition

    @staticmethod
    def fetch(point):
        try:
            response = httpx.get(
                WEATHER_URL,
                params={
                    "latitude": point[0],
                    "longitude": point[1],
                    "current": "temperature_2m,weather_code",
                    "temperature_unit": "celsius",
                    "timezone": "UTC",
                },
                timeout=httpx.Timeout(0.8),
                follow_redirects=False,
                trust_env=False,
            )
            response.raise_for_status()
            data = response.json()["current"]
            updated = datetime.fromisoformat(data["time"])
            if updated.tzinfo is None:
                updated = updated.replace(tzinfo=UTC)
            age = (datetime.now(UTC) - updated).total_seconds()
            code, temp = data["weather_code"], data["temperature_2m"]
            if (
                not -300 <= age <= 2700
                or type(code) is not int
                or code not in WEATHER_CODES
                or type(temp) not in (int, float)
                or not math.isfinite(temp)
                or not -80 <= temp <= 70
            ):
                return None
            if code in RAIN_CODES:
                return "rain"
            if temp >= 34:
                return "hot"
            if temp <= 18:
                return "cold"
            return "neutral"
        except (httpx.HTTPError, ValueError, KeyError, TypeError, OverflowError):
            return None


city_weather = CityWeather()
