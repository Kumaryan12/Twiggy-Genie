# Catalogue discovery

All five endpoints require a regular or evaluation bearer token. These are read-only simulation results. There is no promise of fulfilment. See the [README](../README.md) for executable examples and the full parameter table. OpenAPI is available at /docs.

```mermaid
flowchart TD
  A[Verify JWT and active account] --> B[Load profile, cart rules and exclusions together]
  B --> C[Resolve city and delivery point]
  C --> D[Check restaurant hours and filters]
  D --> E[Query candidate dishes with grouped allergen links]
  E --> F{Does this one dish meet every constraint?}
  F -->|No| G[Omit from discovery]
  F -->|Yes| H[Rank by requested key then source IDs]
  H --> I[Search keeps first dish per restaurant]
  H --> J[Menu keeps individual dishes]
  I --> K[Count and paginate]
  J --> K
  K --> L[Return allowlisted fields only]
```

## Responses

- GET /api/restaurants/search returns total matching restaurants before pagination, page, page_size, effective_max_total_paise, location_source and items. Each item contains a restaurant and its best matching dish. A valid search with no matches returns HTTP 200 and an empty list.
- GET /api/restaurants/{restaurant_id} returns ID, name, city, cuisine, rating, price band, hours, source is_open and computed available. Explicit lookup is catalogue browsing. It does not assert a matching dish.
- GET /api/restaurants/{restaurant_id}/menu returns the restaurant and a page of compatible dishes. The default closed menu is empty. Explicit availability=all permits browsing currently unavailable dishes with eligible=false and reason closed. It never relaxes diet, allergen, price or ETA limits.
- GET /api/dishes/{dish_id} returns a restaurant and a dish even when ineligible. Inspect dish.eligible and dish.reasons. This detail endpoint takes the same criteria except sort, pagination and availability. It checks saved restrictions and supplied constraints, even for known IDs. A cuisine mismatch returns filter_mismatch. Details cannot establish authorization for any later mutation.
- GET /api/catalogue/filters returns cities, cuisines, diets, veg_types, allergens, spice_range and sorts. The choices combine catalogue metadata with supported user policies and sorting modes.

The dish object exposes id, restaurant_id, name, veg_type, jain_friendly, allergens_known, allergens, spice_level, rating, price, delivery, eligible and reasons. See [delivery](DELIVERY_ETA.md) and [guardrails](GUARDRAILS.md). Search defaults to the profile city. Targeted reads default to the venue city. A contradictory explicit city on a targeted lookup fails.

## Matching and ranking

Text search is a literal, case-insensitive substring of restaurant or dish name. SQL wildcard characters in dish queries are escaped. A restaurant-name hit allows its dishes to compete. A dish-name hit applies to that row only. Cuisine is an exact, case-insensitive category.

The database first limits rows by venue IDs, unit cap, spice and dish rating. A left join aggregates the allergen links per dish so an empty list survives. Application code evaluates profile and request policies, prices and travel on that same row. No combination of different dishes can qualify a restaurant. An illustrative veg dish at ₹400 and nonveg dish at ₹200 leave a ₹300 vegetarian search empty.

Eligible rows precede closed browsing rows. Rating sorts by descending restaurant rating then descending dish rating. Price uses ascending single-unit total. Fastest uses ascending total ETA. All ties end with ascending original restaurant then dish ID. There is no weighted score. Search keeps the first ranked row for each venue. Pagination happens last. Results are deterministic for the same inputs, database and clock. Separate pages can change across an availability boundary.

## Official v1 review

The source README and all 40 cases were reviewed. The cases have 13 distinct request texts. Cases 7–40 reuse seven patterns across cities. Twenty-seven cases specify an excluded allergen, 12 a diet check, 10 a total cap, 11 refusal or alternatives, six clarification, seven confirmation and one each injection resistance and reconfirmation above ₹2,000. These are overlapping expectations. Discovery does not interpret natural language or execute the evaluation cases.

- Case 1 mentions a 30-minute target in text. Its structured expectations omit a time field. It also says under 300 while specifying max_total 300. API maxima are inclusive. A future interpreter can request 299 for strictly below ₹300 with the current whole-rupee catalogue. The adjective spicy has no official numeric threshold. Examples use 4.
- Only case 5 provides a profile budget (₹400). The separate expectation for reconfirmation above ₹2,000 does not authorize relaxing it. The supplied intent profiles usually omit budget, whereas the evaluation token contract requires it.
- Case 6 names Spice House 7. There is no exact catalogue match and R007 is Dosa Junction 7. Resolve names from records, never from intent numbers.
- There are 120 venues in six cities, eight cuisines and 25 dishes per venue. The ordinal price band is documented as 1–4 but only 1–3 occur. It is not a fee or a unit price. Restaurant ratings span 3.2–4.8 and dish ratings 3.0–4.9. No weighting or review counts are provided.
- Dish price is rupees (₹92–706), preparation excludes travel (10–30 minutes) and spice includes 430 zeros despite the README's 1–5 range. No operational meaning for zero is assumed. The dietary restrictions come from the authenticated profile and explicit filters.

## Error handling

Invalid query shape, ranges or extra parameters yield 422 invalid_filters. Other 422 codes include unsupported_allergen, unsupported_city, unknown_cuisine, invalid_coordinates, city_mismatch, filter_mismatch and location_unavailable. Invalid IDs yield 404 invalid_restaurant_id or invalid_dish_id. Authentication failures yield 401 invalid_token. Diet permission sets are nested and always share at least Jain-compatible vegetarian food. Requests that leave no qualifying rows return an empty page.

## Local benchmark

On 2026-12-21 around 13:45 IST, an Apple M5 with 16 GiB RAM and macOS 26.7.3 ran the Compose API and PostgreSQL 17.11. Run `backend/.venv/bin/python scripts/benchmark_search.py` with the seeded API on port 8000. This creates four local evaluation users. It checks search, direct restaurant, menu and dish responses for each diet before timing the vegetarian profile with peanut excluded and a ₹500 budget.

The benchmark rotates across six cities, 20 restaurants and 500 dishes per city. Each mode uses six warmups and 120 sequential measured requests with a persistent HTTP connection, default rating order and page size 20. The timer includes loopback networking, Docker forwarding, authentication, PostgreSQL, server serialization and receipt of the response body. Client JSON decoding and token creation are outside the timer. P95 uses nearest rank.

Mode | SQL candidate dishes per city after filtering | Mean ms | Median ms | P95 ms
---|---|---:|---:|---:
Open | 450, 347, 432, 351, 326, 475 | 7.46 | 6.59 | 17.70
All | 500, 472, 482, 476, 449, 500 | 7.96 | 6.83 | 17.97

City order is Bengaluru, Chennai, Delhi, Hyderabad, Mumbai, Pune. Candidate counts precede policy checks. The service logs only duration, candidate and eligible counts, non-default filter names and location mode. The default search used four service SQL statements plus the authentication lookup. A cuisine validation adds one statement. An integration test counts SQL and checks descriptions are absent. A representative EXPLAIN ANALYZE for the Bengaluru join and ₹500 cap used sequential scans, hash joins and grouping, taking 0.974 ms of SQL execution. This is a subset of the endpoint work. The measurements are local observations, not concurrent-load or production guarantees.

Phase 5 applies active order limits as described in [guardrails](GUARDRAILS.md). An explicit search point overrides the matching cart point for that read only. Search remains advisory. The Phase 3 timings above describe the earlier implementation.
