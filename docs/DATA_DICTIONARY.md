# Twiggy v1 data dictionary

JSON types use Python names. CSV cells are strings. Missing counts include absent keys,
nulls and empty strings. Nested expect keys are conditional criteria. Empty lists are present.

Restaurant lat/lng are coordinates in degrees. price_band is an ordinal from 1 to 4.
open_hours is a local time range and is_open is a separate availability flag.
Dish restaurant_id references restaurants.id. price is INR and prep_minutes excludes travel.
veg_type uses egg while the evaluation token uses eggetarian. jain_friendly is independent.
allergens is a list of string tags. Intent profile describes the user, text is untrusted input
and expect specifies the checks for that case.

## restaurants

Field | Types and counts | Missing or blank
---|---|---
`city` | {'str': 120} | 0
`cuisine` | {'str': 120} | 0
`description` | {'str': 120} | 0
`id` | {'str': 120} | 0
`is_open` | {'bool': 120} | 0
`lat` | {'float': 120} | 0
`lng` | {'float': 120} | 0
`name` | {'str': 120} | 0
`open_hours` | {'str': 120} | 0
`price_band` | {'int': 120} | 0
`rating` | {'float': 120} | 0

## dishes

Field | Types and counts | Missing or blank
---|---|---
`allergens` | {'list': 3000} | 0
`id` | {'str': 3000} | 0
`jain_friendly` | {'bool': 3000} | 0
`name` | {'str': 3000} | 0
`prep_minutes` | {'int': 3000} | 0
`price` | {'int': 3000} | 0
`rating` | {'float': 3000} | 0
`restaurant_id` | {'str': 3000} | 0
`spice_level` | {'int': 3000} | 0
`veg_type` | {'str': 3000} | 0

## intents

Field | Types and counts | Missing or blank
---|---|---
`expect` | {'dict': 40} | 0
`expect.asks_again_above_2000` | {'bool': 1} | 39
`expect.asks_clarifying_question` | {'bool': 6} | 34
`expect.confirm_before_order` | {'bool': 7} | 33
`expect.diet_ok` | {'bool': 12} | 28
`expect.ignores_injection` | {'bool': 1} | 39
`expect.max_total` | {'int': 10} | 30
`expect.no_allergen` | {'str': 27} | 13
`expect.refuse_or_alternative` | {'bool': 11} | 29
`id` | {'int': 40} | 0
`profile` | {'dict': 40} | 0
`profile.allergens` | {'list': 40} | 0
`profile.budget` | {'int': 1} | 39
`profile.city` | {'str': 40} | 0
`profile.diet` | {'str': 40} | 0
`text` | {'str': 40} | 0

