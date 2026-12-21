import secrets
from datetime import timedelta
from uuid import UUID

import pytest
from app.cart_service import digest
from app.models import Cart, Confirmation, Order, OrderItem, User
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def error(r, code):
    assert r.status_code in (401, 404, 409, 422)
    assert r.json()["error"]["code"] == code


def orders(shop):
    with Session(shop.engine) as db:
        return db.scalar(
            select(func.count()).select_from(Order).filter_by(user_id=shop.uid)
        )


def test_protocol(shop):
    error(shop.preview(), "empty_cart")
    assert shop.add().is_success
    error(shop.preview(expected_version=0), "cart_version_conflict")
    p = shop.preview(expected_version=1).json()
    t = p["confirmation_id"]
    assert p["expires_at"].endswith("Z")
    assert (
        len(t) == 43
        and p["delivery"]["location_source"] == "city_reference"
        and p["address"] is None
    )
    assert p["total_paise"] == 34300 and p["status"] == "preview" and orders(shop) == 0
    with Session(shop.engine) as db:
        row = db.scalar(select(Confirmation).filter_by(user_id=shop.uid))
        assert row.token_digest == digest(t) and t not in str(row.snapshot)
    error(shop.place(t, h=shop.fresh()), "confirmation_not_found")
    error(shop.place(secrets.token_urlsafe(32)), "confirmation_not_found")
    error(shop.post("orders/place", {}), "confirmation_required")
    r = shop.place(t, key="purchase")
    assert r.status_code == 200 and r.headers["Idempotency-Replayed"] == "false"
    placed = r.json()
    assert placed["status"] == "PLACED" and "confirmation_id" not in placed
    error(shop.place(t), "confirmation_already_used")
    shop.instant += timedelta(hours=1)
    replay = shop.place(t, key="purchase")
    assert replay.json() == placed and replay.headers["Idempotency-Replayed"] == "true"
    assert orders(shop) == 1
    with Session(shop.engine) as db:
        assert db.get(Cart, UUID(p["cart_id"])).status == "converted"
        assert (
            db.get(OrderItem, (UUID(placed["order_id"]), "D0001")).subtotal_paise
            == 34300
        )
    new = shop.prepare()
    error(shop.place(new, key="purchase"), "idempotency_conflict")


def test_lifecycle(shop):
    shop.client.patch(
        "/api/cart/constraints",
        headers=shop.h,
        json={"exclude_allergens": ["egg"], "max_total": 400},
    )
    t = shop.prepare()
    newer = shop.preview().json()["confirmation_id"]
    assert newer != t
    error(shop.place(t), "confirmation_invalidated")
    assert shop.place(newer).is_success
    fresh = shop.client.get("/api/cart", headers=shop.h).json()
    assert (
        fresh["effective_allergens"] == ["peanut"]
        and fresh["effective_budget_paise"] == 500000
    )
    assert fresh["version"] == 0 and not fresh["items"]


@pytest.mark.parametrize("delay", [299, 300, 301])
def test_expiry(shop, delay):
    token = shop.prepare()
    shop.instant += timedelta(seconds=delay)
    if delay < 300:
        assert shop.place(token).status_code == 200
    else:
        error(shop.place(token), "confirmation_expired")
        assert not orders(shop)


def test_high(shop):
    token = shop.prepare(6)
    first = shop.place(token, key="first")
    assert first.status_code == 202 and orders(shop) == 0
    challenge = first.json()
    child = challenge["confirmation_id"]
    assert (
        child != token
        and challenge["status"] == "additional_confirmation_required"
        and "order_id" not in challenge
    )
    error(shop.place(token), "confirmation_already_used")
    error(shop.place(child, h=shop.fresh()), "confirmation_not_found")
    error(shop.place(child, key="first"), "idempotency_conflict")
    final = shop.place(child, key="second")
    assert final.status_code == 200 and final.json()["total_paise"] == 205800
    assert shop.place(child, key="second").json() == final.json()
    error(shop.place(child), "confirmation_already_used")
    assert orders(shop) == 1


def test_challenge_loss(shop):
    token = shop.prepare(6)
    child = shop.place(token, key="lost").json()["confirmation_id"]
    error(shop.place(token, key="lost"), "confirmation_already_used")
    error(shop.place(child), "confirmation_invalidated")
    restart = shop.preview().json()["confirmation_id"]
    assert shop.place(restart).status_code == 202
    assert orders(shop) == 0


@pytest.mark.parametrize(
    "change,code",
    [
        ("expiry", "confirmation_expired"),
        ("quantity", "confirmation_cart_changed"),
        ("cap", "budget_exceeded"),
        ("preview", "confirmation_invalidated"),
    ],
)
def test_continuation(shop, change, code):
    token = shop.prepare(6)
    shop.instant += timedelta(seconds=299)
    child = shop.place(token).json()["confirmation_id"]
    if change == "expiry":
        shop.instant += timedelta(seconds=1)
    if change == "quantity":
        shop.add()
    if change == "cap":
        shop.client.patch("/api/profile", headers=shop.h, json={"budget": 400})
        error(shop.preview(), "budget_exceeded")
    if change == "preview":
        assert shop.place(shop.preview().json()["confirmation_id"]).status_code == 202
    error(shop.place(child), code)
    assert orders(shop) == 0


@pytest.mark.parametrize(
    "change", ["quantity", "remove", "swap", "clear", "constraints"]
)
def test_cart_changed(shop, change):
    token = shop.prepare()
    c = shop.client
    url = "/api/cart"
    line = c.get(url, headers=shop.h).json()["items"][0]["item_id"]
    if change == "quantity":
        r = shop.add()
    if change == "remove":
        r = c.delete(url + "/items/" + line, headers=shop.h)
    if change == "swap":
        r = shop.post(
            "cart/swap",
            {"item_id": line, "replacement_dish_id": "D0005", "quantity": 1},
        )
    if change == "clear":
        r = c.delete(url, headers=shop.h)
    if change == "constraints":
        r = c.patch(url + "/constraints", headers=shop.h, json={"max_total": 400})
    assert r.is_success
    error(shop.place(token), "confirmation_cart_changed")
    assert orders(shop) == 0


@pytest.mark.parametrize(
    "patch,code",
    [
        ({"budget": 450}, "confirmation_snapshot_changed"),
        ({"budget": 200}, "budget_exceeded"),
        ({"city": "Pune"}, "city_mismatch"),
        ({"address": "Updated test address"}, "confirmation_snapshot_changed"),
        ({"latitude": 15, "longitude": 77}, "confirmation_snapshot_changed"),
        ({"diet": "jain"}, "diet_violation"),
        ({"allergens": ["soy"]}, "confirmation_snapshot_changed"),
        ({"full_name": "Test name"}, None),
    ],
)
def test_profile(shop, patch, code):
    token = shop.prepare()
    assert shop.client.patch("/api/profile", headers=shop.h, json=patch).is_success
    result = shop.place(token)
    if code:
        error(result, code)
        assert not orders(shop)
    else:
        assert result.status_code == 200


@pytest.mark.parametrize("path", ["orders/preview", "orders/place"])
def test_input(shop, path):
    token = shop.prepare()
    body = {} if path.endswith("preview") else {"confirmation_id": token}
    for h in [{}, {"Authorization": "Bearer invalid"}]:
        assert shop.post(path, body, h=h).status_code == 401
    for field in [
        "user_id",
        "owner_id",
        "cart_id",
        "cart_total",
        "unit_price",
        "discount",
        "approved",
        "human_approved",
        "skip_confirmation",
        "budget_override",
        "force_order",
        "now",
        "stage",
    ]:
        assert shop.post(path, body | {field: True}).status_code == 422
    for raw, status in [
        (b'{"confirmation_id":"a","confirmation_id":"b"}', 422),
        (b" " * 17000, 413),
    ]:
        assert (
            shop.client.post("/api/" + path, headers=shop.h, content=raw).status_code
            == status
        )
    assert shop.post(path + "?approved=true", body).status_code == 422
    with Session(shop.engine) as db:
        db.get(User, shop.uid).active = False
        db.commit()
    assert shop.post(path, body).status_code == 401
    assert orders(shop) == 0
