# Delivery and pricing simulation

The v1 README specifies preparation plus travel from the restaurant coordinates to the user's address. It supplies no delivery speed, route factor, city centres, address geocoder or charges. Every estimate, even with exact input coordinates, has approximate=true. Addresses are never geocoded.

## Origin and destination

Use a validated pair of explicit request coordinates first. Otherwise use saved coordinates only when the selected city equals the saved city. Changing the saved city clears old coordinates unless new ones accompany the update. A different search city ignores saved coordinates without mutating the profile. An explicit pair is interpreted as the requested destination. There are no official city polygons to verify its municipal boundary. Resolve the actual delivery location before any later checkout.

With no applicable coordinates, average the latitude and longitude columns independently across **all** restaurants in the selected city, including closed restaurants, before applying any filters. These catalogue centroids are reproducible simulation inputs and are never persisted on a profile. For Bengaluru the rounded point is 12.96801, 77.58709. Live computation uses unrounded values. No usable point yields location_unavailable. Only paired finite coordinates in [-90,90] latitude and [-180,180] longitude are accepted.

The location_source enum is explicit_coordinates, profile_coordinates or city_reference. No endpoint returns the user's precise point. GET parameters may be retained by browser history or upstream proxies. Redact query strings in deployment logs.

## Calculation

Convert latitude and longitude to radians. The Haversine calculation and subsequent estimates are

```text
h = sin²(Δlat / 2) + cos(lat1) × cos(lat2) × sin²(Δlng / 2)
distance_km = 2 × radius × asin(sqrt(min(1, h)))
road_distance_km = distance_km × multiplier
travel_minutes = ceil(road_distance_km / speed × 60)
eta_minutes = prep_minutes + travel_minutes
```

Use the candidate dish's own prep_minutes. Distances in responses are rounded to four decimals after travel time is computed. A zero-distance trip adds zero travel. The inclusive max_eta constraint applies to eta_minutes. The estimator ignores traffic, road closures, courier waiting, batching and weather.

Environment key | Default | Valid range
---|---:|---
EARTH_RADIUS_KM | 6371 | greater than 0 through 10000
DELIVERY_SPEED_KMH | 20 | 0.1 through 300
ROAD_DISTANCE_MULTIPLIER | 1.3 | 1 through 10

These are configurable simulation assumptions. Invalid or nonfinite settings are rejected. In the live Bengaluru example D2114 took 12 minutes of preparation plus 9 simulated travel minutes over 2.6956 estimated road kilometres.

## Money

The catalogue returns unit_paise, quantity fixed at 1, subtotal_paise (unit × quantity), delivery_paise and fees_paise (both zero), and total_paise (subtotal plus both charges). There is no evidence of mandatory delivery fees or taxes in v1. Zero is the explicit simulation assumption. No floating-point money or multi-item quantities are used.

max_price caps unit price. max_total caps the single-unit simulation total. Both take whole rupees. The effective total ceiling is the smaller of the saved budget and supplied maximum, or the saved budget alone. A higher search maximum leaves the saved ceiling in place. This is a conservative choice pending clarification of intent 5. A user can explicitly change the saved budget through PATCH /api/profile. A single qualifying item does not establish that a future basket fits the budget.

## Phase 4 basket

One restaurant prepares all dishes in parallel. The simulated basket prep time is the maximum current prep_minutes. Add one restaurant-to-destination travel component. Quantities change the subtotal but do not change prep time in this simulation. Identify each line whose own prep plus shared travel exceeds the cart max_eta. Removing the slowest dish triggers a new estimate.

Set explicit coordinates through PATCH /api/cart/constraints. They are bound to the profile city at the time supplied. An earlier search point is not silently copied. Without explicit coordinates, resolve the latest same-city profile pair or the catalogue centroid. A mismatch between the profile, restaurant or stored explicit point's city invalidates delivery and returns no estimate. Correct the point for the current city and remove or swap mismatched items. Clearing items retains explicit context. No inferred point is stored. The cart response omits precise coordinates.
