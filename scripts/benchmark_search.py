"""Live local smoke test and sequential HTTP benchmark. Creates four evaluation users."""

from math import ceil
from statistics import mean, median
from time import perf_counter

import httpx

SEARCH = "/restaurants/search"


def run(client):
    for diet in ("jain", "eggetarian", "nonveg", "veg"):
        token = (
            client.post(
                "/eval/token",
                json={
                    "diet": diet,
                    "city": "Bengaluru",
                    "budget": 500,
                    "allergens": ["peanut"],
                },
            )
            .raise_for_status()
            .json()["token"]
        )
        client.headers["Authorization"] = "Bearer " + token
        results = client.get(SEARCH).raise_for_status().json()
        # An empty open set is legitimate overnight. Browse explicitly in that case.
        matches = (
            results["items"]
            or client.get(SEARCH, params={"availability": "all"})
            .raise_for_status()
            .json()["items"]
        )
        match = matches[0]
        rid = match["restaurant"]["id"]
        dish = match["dish"]
        path = f"/restaurants/{rid}"
        restaurant = client.get(path).raise_for_status().json()
        menu = (
            client.get(path + "/menu", params={"availability": "all"})
            .raise_for_status()
            .json()
        )
        direct = client.get("/dishes/" + dish["id"]).raise_for_status().json()
        assert (
            direct == match
            and restaurant == match["restaurant"]
            and dish in menu["items"]
        )
        assert dish["eligible"] == restaurant["available"]
        assert all(
            d["allergens_known"] and "peanut" not in d["allergens"]
            for d in menu["items"]
        )
        print(
            diet,
            results["total"],
            rid,
            dish["id"],
            dish["name"],
            dish["price"]["total_paise"],
            dish["delivery"]["eta_minutes"],
            dish["eligible"],
        )

    example = (
        client.get(
            SEARCH,
            params={
                "max_total": 300,
                "min_spice": 4,
                "max_eta": 30,
                "diet": "veg",
                "exclude_allergens": "peanuts",
            },
        )
        .raise_for_status()
        .json()
    )
    print("combined", example["total"], example["items"][:1])
    cities = client.get("/catalogue/filters").raise_for_status().json()["cities"]
    for available in ("open", "all"):
        samples = []
        for i in range(21 * len(cities)):
            params = {"city": cities[i % len(cities)], "availability": available}
            start = perf_counter()
            response = client.get(SEARCH, params=params).raise_for_status()
            elapsed = 1000 * (perf_counter() - start)
            assert response.json()["location_source"] == "city_reference"
            if i >= len(cities):
                samples.append(elapsed)
        print(
            available,
            len(samples),
            "mean median p95 ms",
            *(
                round(v, 2)
                for v in (
                    mean(samples),
                    median(samples),
                    sorted(samples)[ceil(0.95 * len(samples)) - 1],
                )
            ),
        )


if __name__ == "__main__":
    with httpx.Client(base_url="http://127.0.0.1:8000/api", trust_env=False) as client:
        run(client)
