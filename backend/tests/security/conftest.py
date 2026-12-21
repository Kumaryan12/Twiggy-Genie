from datetime import datetime

import pytest
from app.cart_api import cart_service
from app.cart_service import CartService
from app.delivery import IST, now
from app.main import app
from app.security import DB, Current


@pytest.fixture
def identity(client):
    def fixed():
        return datetime(2026, 1, 2, 19, tzinfo=IST)

    def service(db: DB, user: Current):
        return CartService(db, user, fixed)

    app.dependency_overrides[now] = fixed
    app.dependency_overrides[cart_service] = service

    def create(**values):
        body = {
            "diet": "veg",
            "budget": 1000,
            "city": "Bengaluru",
            "allergens": [],
        } | values
        r = client.post("/api/eval/token", json=body)
        assert r.status_code == 200
        return {"Authorization": "Bearer " + r.json()["token"]}

    return create
