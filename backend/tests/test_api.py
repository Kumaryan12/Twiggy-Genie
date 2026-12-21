import secrets
from uuid import UUID, uuid4

import jwt
import pytest
from app.db import session, settings
from app.main import app
from app.models import Profile, User
from app.security import hasher
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

BASE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}


@pytest.fixture
def client(seeded, monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret", SecretStr(secrets.token_hex(40)))

    def override():
        with Session(seeded, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[session] = override
    try:
        with TestClient(app) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def fresh(client, **updates):
    result = client.post("/api/eval/token", json=BASE | updates)
    assert result.status_code == 200
    assert list(result.json()) == ["token"]
    return bearer(result.json()["token"])


def identity(client, headers):
    result = client.get("/api/auth/me", headers=headers)
    assert result.status_code == 200
    assert set(result.json()) == {"id", "email", "account_type"}
    return result.json()


def credentials():
    return {
        "email": f"A{uuid4().hex}@Example.org",
        "password": secrets.token_urlsafe(20),
    }


def test_signup_login(client, seeded):
    data = credentials()
    created = client.post("/api/auth/signup", json=BASE | data)
    assert created.status_code == 201
    user = identity(client, bearer(created.json()["token"]))
    data["email"] = data["email"].lower()
    assert user["email"] == data["email"]
    assert client.post("/api/auth/signup", json=BASE | data).status_code == 409
    with Session(seeded) as db:
        stored = db.get(User, UUID(user["id"])).password_hash
        assert stored.startswith("$argon2id$") and hasher.verify(
            stored, data["password"]
        )
    login = client.post("/api/auth/login", json=data)
    assert identity(client, bearer(login.json()["token"])) == user
    wrong = client.post("/api/auth/login", json=data | {"password": "wrong"})
    assert wrong.status_code == 401
    assert client.post("/api/auth/login", json=credentials()).json() == wrong.json()
    with Session(seeded) as db:
        db.get(User, UUID(user["id"])).active = False
        db.commit()
    assert client.post("/api/auth/login", json=data).status_code == 401
    assert (
        client.get("/api/profile", headers=bearer(login.json()["token"])).status_code
        == 401
    )


@pytest.mark.parametrize(
    "bad",
    [
        {"email": "invalid"},
        {"password": "short"},
        {"password": " " * 16},
        {"account_type": "evaluation"},
    ],
)
def test_bad_signup(client, bad):
    payload = BASE | credentials() | bad
    response = client.post("/api/auth/signup", json=payload)
    assert response.status_code == 422
    assert payload["password"] not in response.text


@pytest.mark.parametrize("diet", ["veg", "jain", "eggetarian", "nonveg"])
def test_eval_contract(client, seeded, diet):
    first = fresh(client, diet=diet)
    second = fresh(client, diet=diet)
    user = identity(client, first)
    assert user["id"] != identity(client, second)["id"]
    assert user["account_type"] == "evaluation" and user["email"] is None
    original = client.get("/api/profile", headers=first).json()
    assert original == dict(
        BASE, diet=diet, full_name=None, latitude=None, longitude=None, address=None
    )
    with Session(seeded) as db:
        row = db.get(User, UUID(user["id"]))
        assert row.password_hash is None
        assert db.get(Profile, row.id).budget_paise == 50000
        assert (
            client.post(
                "/api/auth/login", json=credentials() | {"email": row.email}
            ).status_code
            == 401
        )
    patch = {
        "full_name": "Name",
        "address": "Test street",
        "latitude": 13.0,
        "longitude": 77.5,
        "city": "pune",
        "diet": "jain",
        "budget": 200,
        "allergens": ["peanuts", "Peanut", "tree nuts"],
    }
    result = client.patch("/api/profile", json=patch, headers=first)
    assert result.json() == dict(patch, city="Pune", allergens=["peanut", "tree_nut"])
    assert client.get("/api/profile", headers=first).json() == result.json()
    assert client.get("/api/profile", headers=second).json() == original


@pytest.mark.parametrize(
    "bad",
    [
        {"city": "Unknown"},
        {"allergens": ["unknown"]},
        {"diet": "egg"},
        {"budget": 0},
        {"budget": -10},
        {"budget": True},
        {"budget": 1.5},
        {"budget": None},
        {"id": "1"},
        {"account_type": "regular"},
        {"user_id": str(uuid4())},
        {"active": True},
        {"latitude": 91, "longitude": 77},
        {"longitude": 181, "latitude": 0},
        {"latitude": 13},
    ],
)
def test_invalid_profiles(client, seeded, bad):
    auth = fresh(client)
    with Session(seeded) as db:
        count = select(func.count()).select_from(User)
        before = db.scalar(count)
        assert client.post("/api/eval/token", json=BASE | bad).status_code == 422
        assert db.scalar(count) == before
    old = client.get("/api/profile", headers=auth).json()
    assert client.patch("/api/profile", json=bad, headers=auth).status_code == 422
    assert client.get("/api/profile", headers=auth).json() == old


@pytest.mark.parametrize(
    "case",
    [
        "missing",
        "malformed",
        "expired",
        "wrong_key",
        "tampered",
        "algorithm",
        "issuer",
        "audience",
        "missing_claim",
        "unknown_subject",
    ],
)
def test_bearer(client, case):
    token = fresh(client)["Authorization"].split()[1]
    key = settings.jwt_secret.get_secret_value()
    claims = jwt.decode(
        token,
        key,
        algorithms=["HS256"],
        audience=settings.jwt_audience,
        issuer=settings.jwt_issuer,
    )
    assert claims["exp"] - claims["iat"] == settings.jwt_ttl_minutes * 60
    if case == "expired":
        claims["exp"] = 1
    if case == "issuer":
        claims["iss"] = "other"
    if case == "audience":
        claims["aud"] = "other"
    if case == "wrong_key":
        key = secrets.token_hex(48)
    if case == "missing_claim":
        del claims["jti"]
    if case == "unknown_subject":
        claims["sub"] = str(uuid4())
    bad = jwt.encode(claims, key, algorithm="HS384" if case == "algorithm" else "HS256")
    if case == "tampered":
        bad = bad.rsplit(".", 1)[0] + "." + ("a" * 43)
    if case == "malformed":
        bad = "broken"
    response = client.get(
        "/api/profile", headers={} if case == "missing" else bearer(bad)
    )
    assert (
        response.status_code == 401
        and response.json()["error"]["code"] == "invalid_token"
    )


def test_no_signing_secret_rolls_back(client, seeded, monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret", SecretStr(""))
    with Session(seeded) as db:
        query = select(func.count()).select_from(User)
        before = db.scalar(query)
        assert client.post("/api/eval/token", json=BASE).status_code == 503
        assert db.scalar(query) == before


def test_regular_isolation_and_reseed(client, seeded):
    from scripts.seed_database import seed

    first, second = [
        bearer(
            client.post("/api/auth/signup", json=BASE | credentials()).json()["token"]
        )
        for _ in range(2)
    ]
    assert (
        client.patch(
            "/api/profile", headers=first, json={"budget": 100, "allergens": []}
        ).status_code
        == 200
    )
    seed(seeded)
    assert client.get("/api/profile", headers=second).json()["budget"] == 500
    assert client.get("/api/profile", headers=first).json()["allergens"] == []


def test_eval_requires_all_fields(client):
    for missing in BASE:
        result = client.post(
            "/api/eval/token", json={k: v for k, v in BASE.items() if k != missing}
        )
        assert result.status_code == 422


def test_rate_limit():
    from app.security import limit
    from fastapi import HTTPException, Request

    check = limit(2)
    request = Request({"type": "http", "client": ("127.0.0.1", 1234)})
    check(request)
    check(request)
    with pytest.raises(HTTPException) as caught:
        check(request)
    assert caught.value.status_code == 429
