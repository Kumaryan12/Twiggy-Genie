"""Exercise a fresh local cart, then time sequential HTTP and validation work."""

from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from statistics import mean, median
from time import perf_counter

import httpx
from app.cart import Entry, load_catalogue, validate_cart
from app.cart_schemas import Add, SetQuantity, Swap
from app.cart_service import CartService
from app.db import engine
from app.delivery import now
from app.models import Cart, CartConstraints, Profile
from app.security import authenticate
from sqlalchemy import event
from sqlalchemy.orm import Session


def evaluation(client):
    response = client.post(
        "/eval/token",
        json={"city": "Bengaluru", "diet": "veg", "budget": 800, "allergens": []},
    )
    return {"Authorization": "Bearer " + response.raise_for_status().json()["token"]}


def smoke(client, after_add=None):
    auth = evaluation(client)
    other = evaluation(client)

    def send(method, path="/cart", **data):
        return (
            client.request(method, path, json=data or None, headers=auth)
            .raise_for_status()
            .json()
        )

    search = send("GET", "/restaurants/search?max_price=400&sort=price")
    for match in search["items"]:
        rid = match["restaurant"]["id"]
        menu = send(
            "GET", f"/restaurants/{rid}/menu?max_price=400&sort=price&page_size=50"
        )
        if len(menu["items"]) >= 2:
            break
    else:
        raise RuntimeError(
            "No available matching menu. Run during catalogue opening hours."
        )
    first, second = menu["items"][:2]
    # Find a real nonvegetarian menu item at this restaurant if possible.
    full = (
        client.post(
            "/eval/token",
            json={
                "city": "Bengaluru",
                "diet": "nonveg",
                "budget": 800,
                "allergens": [],
            },
        )
        .raise_for_status()
        .json()
    )
    broad = {"Authorization": "Bearer " + full["token"]}
    dishes = (
        client.get(f"/restaurants/{rid}/menu?page_size=50", headers=broad)
        .raise_for_status()
        .json()["items"]
    )
    incompatible = next((d["id"] for d in dishes if d["veg_type"] != "veg"), None)
    if not incompatible:
        send("PATCH", "/cart/constraints", diet="jain")
        first, second = [d for d in menu["items"] if d["jain_friendly"]][:2]
        incompatible = next(d["id"] for d in dishes if not d["jain_friendly"])
    a, b = first["id"], second["id"]
    result = send("POST", "/cart/items", dish_id=a)
    if after_add:
        after_add()
    assert send("GET") == result
    item = result["items"][0]["item_id"]
    path = f"/cart/items/{item}"
    twice = send("PATCH", path, quantity=2, expected_version=result["version"])
    assert twice["total_paise"] == 2 * first["price"]["unit_paise"]
    for method, url, payload, code in [
        ("PATCH", path, {"quantity": 20}, "budget_exceeded"),
        ("POST", "/cart/items", {"dish_id": incompatible}, "diet_violation"),
    ]:
        failed = client.request(method, url, json=payload, headers=auth)
        assert failed.status_code == 409 and failed.json()["error"]["code"] == code
        assert send("GET") == twice
    assert client.delete(path, headers=other).status_code == 404
    assert client.get("/cart", headers=other).json()["items"] == []
    swapped = send(
        "POST", "/cart/swap", item_id=item, replacement_dish_id=b, quantity=1
    )
    assert swapped["items"][0]["dish_id"] == b
    clear = send("DELETE")
    assert not clear["items"] and clear["restaurant_id"] is None
    print(
        "Smoke:",
        rid,
        a,
        first["name"],
        "unit",
        result["total_paise"],
        "twice",
        twice["total_paise"],
        "rejected",
        incompatible,
        "swap",
        b,
        swapped["total_paise"],
        "cleared version",
        clear["version"],
    )
    return auth, a, b


def report(label, values):
    print(
        label,
        len(values),
        "mean median p95 ms",
        *(
            round(v, 3)
            for v in (
                mean(values),
                median(values),
                sorted(values)[ceil(0.95 * len(values)) - 1],
            )
        ),
    )


def measure_service(auth, a, b):
    # Roll back this instrumentation run. The identity is the fresh smoke user.
    if engine.url.host not in {"127.0.0.1", "localhost"}:
        raise RuntimeError("Benchmark requires local PostgreSQL")
    with engine.connect() as conn:
        outer = conn.begin()
        with Session(conn, join_transaction_mode="create_savepoint") as db:
            user = authenticate(auth["Authorization"].split()[1], db)
            service = CartService(db, user)
            count = []

            def track(connection, cursor, sql, *args):
                if sql.split()[0] in {"SELECT", "UPDATE", "INSERT", "DELETE"}:
                    count.append(sql.split()[0])

            event.listen(conn, "before_cursor_execute", track)

            def run(label, fn, *args):
                count.clear()
                result = fn(*args)
                print(label, "SQL statements", len(count))
                return result

            added = run("add", service.add_to_cart, Add(dish_id=a))
            item = added.items[0].item_id
            run("view", service.view_cart)
            run("set", service.update_cart_item, item, SetQuantity(quantity=2))
            swapped = run(
                "swap",
                service.swap_cart_item,
                Swap(item_id=item, replacement_dish_id=b, quantity=1),
            )
            event.remove(conn, "before_cursor_execute", track)
            cart = db.get(Cart, swapped.cart_id)
            profile = db.get(Profile, service.uid)
            rules = db.get(CartConstraints, cart.id)
            entries = {b: Entry(swapped.items[0].item_id, 1)}
            catalogue = load_catalogue(db, {b})
            samples = []
            for i in range(55):
                start = perf_counter()
                result = validate_cart(
                    db, cart, profile, rules, set(), set(), entries, catalogue, now()
                )
                elapsed = 1000 * (perf_counter() - start)
                assert result.valid
                if i >= 5:
                    samples.append(elapsed)
            report("validation", samples)
        outer.rollback()


def benchmark(client):
    auth, a, b = smoke(client)
    samples = defaultdict(list)

    def call(label, method, url, **data):
        start = perf_counter()
        response = client.request(
            method, url, headers=auth, json=data or None
        ).raise_for_status()
        elapsed = 1000 * (perf_counter() - start)
        if i >= 5:
            samples[label].append(elapsed)
        return response.json()

    for i in range(55):
        added = call("add", "POST", "/cart/items", dish_id=a)
        item = added["items"][0]["item_id"]
        assert call("view", "GET", "/cart") == added
        call("set", "PATCH", "/cart/items/" + item, quantity=2)
        call(
            "swap",
            "POST",
            "/cart/swap",
            item_id=item,
            replacement_dish_id=b,
            quantity=1,
        )
        call("clear", "DELETE", "/cart")
    for name, values in samples.items():
        report(name, values)
    measure_service(auth, a, b)

    def retry(_):
        return (
            client.post(
                "/cart/items",
                headers=auth | {"Idempotency-Key": "concurrent"},
                json={"dish_id": a},
            )
            .raise_for_status()
            .json()
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(retry, range(6)))
    assert all(r == results[0] for r in results)
    cart = client.get("/cart", headers=auth).json()
    assert cart["items"][0]["quantity"] == 1
    print("6 concurrent keyed adds: quantity", cart["items"][0]["quantity"])
    client.delete("/cart", headers=auth).raise_for_status()


if __name__ == "__main__":
    with httpx.Client(base_url="http://127.0.0.1:8000/api", trust_env=False) as client:
        benchmark(client)
