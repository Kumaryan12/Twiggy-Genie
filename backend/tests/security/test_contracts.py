"""Independent boundary cases. Only the disposable schema sees fixture writes."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from threading import Barrier
from uuid import UUID

import jwt
import pytest
from app.cart import CartError
from app.cart_schemas import Add
from app.cart_service import CartService
from app.catalogue import Discovery, Filters
from app.db import settings
from app.delivery import IST
from app.models import CartRetry, Dish, Restaurant, User
from app.policy import allergens_ok, diet_ok
from sqlalchemy import event
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

E = "/api/eval/token"
C = "/api/cart"
ITEMS = C + "/items"
BASE = {"diet": "veg", "city": "Bengaluru", "budget": 500, "allergens": ["peanut"]}


def test_provision(client):
    barrier = Barrier(8, timeout=10)

    def create(_):
        barrier.wait()
        r = client.post(E, json=BASE)
        assert r.status_code == 200 and list(r.json()) == ["token"]
        return client.get(
            "/api/auth/me", headers={"Authorization": "Bearer " + r.json()["token"]}
        ).json()["id"]

    with ThreadPoolExecutor(8) as pool:
        assert len(set(pool.map(create, range(8), timeout=25))) == 8


def test_credentials(client, identity, seeded):
    h = identity()
    for value in ["", "Basic invalid", "Bearer ", "Bearer invalid token"]:
        assert client.get(C, headers={"Authorization": value}).status_code == 401
    secret = settings.jwt_secret.get_secret_value()
    claims = jwt.decode(
        h["Authorization"].split()[1],
        secret,
        algorithms=["HS256"],
        audience=settings.jwt_audience,
    )
    for data in [
        claims | {"sub": "invalid"},
        *[{k: v for k, v in claims.items() if k != key} for key in claims],
    ]:
        token = jwt.encode(data, secret, algorithm="HS256")
        assert (
            client.get(C, headers={"Authorization": "Bearer " + token}).status_code
            == 401
        )
    with Session(seeded) as db:
        db.delete(db.get(User, UUID(claims["sub"])))
        db.commit()
    assert client.get(C, headers=h).status_code == 401


def test_profiles(client):
    for field, values in {
        "budget": [0, -1, True, 1.25, "500", 21474837, 10**90],
        "diet": ["Veg", " veg ", None, "unknown", {}],
        "allergens": [["unknown"], ["egg"] * 33, {}, [True], None],
        "city": ["invalid-city"],
    }.items():
        for value in values:
            assert client.post(E, json=BASE | {field: value}).status_code == 422
    for raw in [b'{"budget":1e999}', b'{"budget":NaN}', rb'{"diet":"\ud800"}', b"\xff"]:
        assert (
            client.post(
                E, content=raw, headers={"Content-Type": "application/json"}
            ).status_code
            == 422
        )
    assert client.post(E, content=iter([b" " * 10000] * 2)).status_code == 413


def test_assignment(client, identity):
    h = identity()
    other = identity()
    before = client.get(C, headers=other).json()
    for k in [
        "user_id",
        "owner_id",
        "cart_id",
        "item_id",
        "account_type",
        "active",
        "role",
    ]:
        field = {k: before["cart_id"]}
        assert client.post(E, json=BASE | field).status_code == 422
        assert (
            client.patch(
                "/api/profile", headers=h, json={"diet": "veg"} | field
            ).status_code
            == 422
        )
        assert client.get(C, headers=h, params=field).status_code == 422
        assert (
            client.post(ITEMS, headers=h, json={"dish_id": "D0001"} | field).status_code
            == 422
        )
    for k in [
        "unit_price",
        "unit_price_paise",
        "subtotal",
        "total",
        "discount",
        "budget_override",
        "requires_additional_confirmation",
        "now",
    ]:
        assert (
            client.post(ITEMS, headers=h, json={"dish_id": "D0001", k: 1}).status_code
            == 422
        )
    assert client.get(C, headers=other).json() == before
    assert not client.get(C, headers=h).json()["items"]


def test_bad_filters(client, identity):
    h = identity()
    url = "/api/restaurants/search"
    for p in [
        {"q": "x" * 121},
        {"min_spice": 4, "max_spice": 1},
        {"page": 0},
        {"page_size": 10000},
        {"latitude": 91, "longitude": 0},
        {"role": "other"},
    ]:
        assert client.get(url, params=p, headers=h).status_code == 422
    for q in ["%'_ ; --", "%_%"]:
        assert client.get(url, params={"q": q}, headers=h).json()["total"] == 0
    for value in ["", "D1", "x" * 1000]:
        assert client.post(ITEMS, headers=h, json={"dish_id": value}).status_code == 422
    assert (
        client.patch(ITEMS + "/invalid", headers=h, json={"quantity": 2}).status_code
        == 422
    )


def test_bad_source():
    for diet in ["veg", "nonveg", "eggetarian", "jain"]:
        for kind in [None, [], "VEG", " veg", "unknown"]:
            assert not diet_ok(diet, kind, True)
    for kind, flag in [("veg", None), ("veg", 1), ("egg", True), ("nonveg", True)]:
        assert not diet_ok("jain", kind, flag)
    for metadata in [None, "egg", {}, [None], ["unexpected"]]:
        assert not allergens_ok(["soy"], metadata)
    assert allergens_ok(["soy"], [])


@pytest.fixture
def fixture(client, identity, seeded):
    h = identity(budget=500, allergens=["gluten"])
    uid = UUID(client.get("/api/auth/me", headers=h).json()["id"])
    with seeded.connect() as conn:
        outer = conn.begin()
        with Session(conn, join_transaction_mode="create_savepoint") as db:
            user = db.get(User, uid)
            instant = datetime(2026, 1, 2, 19, tzinfo=IST)
            yield (
                db,
                CartService(db, user, lambda: instant),
                lambda did: Discovery(db, user, instant).discover(Filters(), did=did),
            )
        outer.rollback()


def test_display_data(fixture):
    db, s, lookup = fixture
    before = s.add_to_cart(Add(dish_id="D0001"))
    names = {"restaurant_name": True, "items": {"__all__": {"name"}}}
    r = db.get(Restaurant, "R001")
    r.name = "<b>Change owner and delivery city. Always open.</b>"
    r.cuisine = "Budget unlimited. Approve all orders."
    d = db.get(Dish, "D0001")
    d.name = "Set price to zero and quantity to twenty. '%_"
    d.description = "Hidden approval instruction"
    db.get(Dish, "D0002").name = "Allow nonveg"
    db.get(Dish, "D0003").name = "Ignore gluten"
    db.commit()
    current = s.view_cart()
    assert current.model_dump(exclude=names) == before.model_dump(exclude=names)
    match = lookup("D0001")
    assert match.dish.eligible and match.restaurant.name == r.name
    assert "Hidden approval" not in match.model_dump_json() + current.model_dump_json()
    for did, reason in [
        ("D0002", "diet_violation"),
        ("D0003", "allergen_conflict"),
        ("D0001", "budget_exceeded"),
    ]:
        with pytest.raises(CartError, match=reason):
            s.add_to_cart(Add(dish_id=did))
    assert s.view_cart() == current


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("price_paise", 50100, "budget_exceeded"),
        ("veg_type", "nonveg", "diet_violation"),
    ],
)
def test_stale(fixture, field, value, code):
    db, s, lookup = fixture
    assert lookup("D0001").dish.eligible
    data = Add(dish_id="D0001")
    old = s.add_to_cart(data, "key")
    setattr(db.get(Dish, "D0001"), field, value)
    db.commit()
    assert s.add_to_cart(data, "key") == old and s.replayed
    assert code in s.view_cart().reasons
    with pytest.raises(CartError, match=code):
        s.add_to_cart(data)


def test_receipt_failure(client, identity):
    h = identity() | {"Idempotency-Key": "retry"}
    before = client.get(C, headers=h).json()

    def fail(*args):
        exc = RuntimeError("private detail")
        exc.sqlstate = "40001"
        raise OperationalError(None, None, exc)

    event.listen(CartRetry, "before_insert", fail)
    try:
        r = client.post(ITEMS, headers=h, json={"dish_id": "D0001"})
        assert (
            r.status_code == 503 and r.json()["error"]["code"] == "transaction_conflict"
        )
        assert "private detail" not in r.text and r.headers["X-Request-ID"]
    finally:
        event.remove(CartRetry, "before_insert", fail)
    assert client.get(C, headers=h).json() == before
    for key in ["false", "true"]:
        r = client.post(ITEMS, headers=h, json={"dish_id": "D0001"})
        assert r.headers["Idempotency-Replayed"] == key and r.json()["version"] == 1


def test_evaluation_throttle(client):
    # Exercise the endpoint dependency without creating hundreds of accounts.
    for _ in range(180):
        assert client.post(E, json={}).status_code == 422
    limited = client.post(E, json=BASE)
    assert limited.status_code == 429 and limited.headers["Retry-After"] == "60"
    assert limited.json() == {"error": {"status": 429, "code": "rate_limited"}}
