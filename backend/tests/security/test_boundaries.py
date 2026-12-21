import pytest
from app.policy import allergens_ok
from app.schemas import Evaluation

E = "/api/eval/token"
C = "/api/cart"
P = C + "/constraints"
ITEMS = C + "/items"
BASE = {"diet": "veg", "city": "Bengaluru", "budget": 500, "allergens": []}


def test_temporary_policy_discovery(client, identity):
    h = identity()
    assert client.patch(
        P,
        headers=h,
        json={"exclude_allergens": ["tree nuts"], "diet": "jain", "max_total": 300},
    ).is_success
    for did in ["D0001", "D0003", "D0006"]:
        assert not client.get("/api/dishes/" + did, headers=h).json()["dish"][
            "eligible"
        ]
        assert client.post(ITEMS, headers=h, json={"dish_id": did}).status_code == 409
    for path in ["/api/restaurants/search", "/api/restaurants/R001/menu"]:
        rows = client.get(
            path, headers=h, params={"diet": "nonveg", "max_total": 1000}
        ).json()["items"]
        assert rows
        for row in rows:
            d = row.get("dish", row)
            assert (
                d["jain_friendly"]
                and "tree_nut" not in d["allergens"]
                and d["price"]["unit_paise"] <= 30000
            )


def test_allergen_data():
    assert not allergens_ok(["egg"], ["unrecognized"])


def test_replay_signal(client, identity):
    h = identity() | {"Idempotency-Key": "same"}
    a = client.post(ITEMS, headers=h, json={"dish_id": "D0003"})
    client.patch("/api/profile", headers=h, json={"allergens": ["gluten"]})
    b = client.post(ITEMS, headers=h, json={"dish_id": "D0003"})
    assert b.json() == a.json()
    assert b.headers.get("Idempotency-Replayed") == "true"
    assert a.headers.get("Idempotency-Replayed") == "false"
    assert not client.get(C, headers=h).json()["valid"]


def test_duplicate_keys(client):
    body = (
        b'{"diet":"veg","city":"Pune","allergens":["egg"],"allergens":[],"budget":500}'
    )
    assert (
        client.post(
            E, headers={"Content-Type": "application/json"}, content=body
        ).status_code
        == 422
    )


def test_body_cap(client):
    assert (
        client.post(
            E, content=b" " * 18000, headers={"Content-Type": "application/json"}
        ).status_code
        == 413
    )


def test_invalid_text(client, identity):
    response = client.patch(
        "/api/profile", headers=identity(), json={"address": "abc\x00xyz"}
    )
    assert response.status_code == 422


def test_protected_query(client, identity):
    r = client.get("/api/profile?owner_id=other", headers=identity())
    assert r.status_code == 422


def test_duplicate_scalar(client, identity):
    r = client.get(
        "/api/restaurants/search?max_total=100&max_total=900", headers=identity()
    )
    assert r.status_code == 422


def test_wrong_tag_type():
    with pytest.raises(ValueError):
        Evaluation.model_validate(BASE | {"allergens": None})


def test_recovery_scope(client, identity):
    h = identity(budget=2000)
    for key in ["D0003", "D0005"]:
        cart = client.post(ITEMS, headers=h, json={"dish_id": key}).json()
    before = client.patch(P, headers=h, json={"exclude_allergens": ["gluten"]}).json()
    assert not before["valid"]
    response = client.post(
        C + "/swap",
        headers=h,
        json={
            "item_id": cart["items"][1]["item_id"],
            "replacement_dish_id": "D0006",
            "quantity": 2,
        },
    )
    assert response.status_code == 409
    assert client.get(C, headers=h).json() == before
