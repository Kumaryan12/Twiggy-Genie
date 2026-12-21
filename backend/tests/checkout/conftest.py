from datetime import datetime
from types import SimpleNamespace
from uuid import UUID

import pytest
from app.cart_api import cart_service
from app.cart_service import CartService
from app.checkout import Checkout
from app.delivery import IST
from app.main import app
from app.order_api import checkout
from app.security import DB, Current


@pytest.fixture
def shop(client, seeded):
    ctx = SimpleNamespace(
        client=client, engine=seeded, instant=datetime(2026, 1, 2, 19, tzinfo=IST)
    )
    ctx.clock = lambda: ctx.instant

    def cart(db: DB, user: Current):
        return CartService(db, user, ctx.clock)

    def service(db: DB, user: Current):
        return Checkout(db, user, ctx.clock)

    app.dependency_overrides[cart_service] = cart
    app.dependency_overrides[checkout] = service

    def fresh(**changes):
        r = client.post(
            "/api/eval/token",
            json={
                "city": "Bengaluru",
                "diet": "veg",
                "budget": 5000,
                "allergens": ["peanut"],
            }
            | changes,
        )
        assert r.status_code == 200
        return {"Authorization": "Bearer " + r.json()["token"]}

    ctx.fresh = fresh
    ctx.h = fresh()
    ctx.uid = UUID(client.get("/api/auth/me", headers=ctx.h).json()["id"])

    def post(path, data, h=None, key=None):
        headers = (ctx.h if h is None else h) | (
            {"Idempotency-Key": key} if key else {}
        )
        return client.post("/api/" + path, json=data, headers=headers)

    ctx.post = post
    ctx.add = lambda n=1: post("cart/items", {"dish_id": "D0001", "quantity": n})
    ctx.preview = lambda **data: post("orders/preview", data)
    ctx.place = lambda token, **kwargs: post(
        "orders/place", {"confirmation_id": token}, **kwargs
    )

    def prepare(n=1):
        assert ctx.add(n).status_code == 200
        r = ctx.preview()
        assert r.status_code == 200
        return r.json()["confirmation_id"]

    ctx.prepare = prepare
    return ctx


@pytest.fixture
def sale(shop):
    from app.order_api import orders
    from app.orders import OrderService

    def service(db: DB, user: Current):
        return OrderService(db, user, shop.clock)

    app.dependency_overrides[orders] = service
    shop.token = shop.prepare()
    shop.receipt = shop.place(shop.token, key="original").json()
    shop.oid = UUID(shop.receipt["order_id"])
    shop.path = "/api/orders/" + str(shop.oid)
    shop.track = lambda: shop.client.get(shop.path + "/track", headers=shop.h)
    shop.cancel = lambda **data: shop.client.post(
        shop.path + "/cancel", headers=shop.h, json=data
    )
    return shop
