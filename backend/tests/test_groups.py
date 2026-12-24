"""Tests for Phase 20 minimal shared group ordering."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

import pytest
from app.delivery import IST
from app.models import (
    Dish,
    DishAllergen,
    GroupOrder,
    Order,
    Restaurant,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    current = [datetime(2026, 1, 2, 19, 0, tzinfo=IST)]
    monkeypatch.setattr("app.group_service.now", lambda: current[0])
    monkeypatch.setattr("app.delivery.now", lambda: current[0])
    return current


def auth(client, **kw):
    payload = {
        "city": "Bengaluru",
        "diet": "veg",
        "budget": 5000,
        "allergens": [],
    } | kw
    res = client.post("/api/eval/token", json=payload)
    assert res.status_code == 200
    token = res.json()["token"]
    return {"Authorization": f"Bearer {token}"}


def pick_dishes(seeded, city="Bengaluru", veg_type="veg", allergens_known=True, exclude_allergen=None, require_allergen=None, max_price=100000, jain=None, count=2, different_restaurant_from=None):
    with Session(seeded) as db:
        q = (
            select(Dish, Restaurant)
            .join(Restaurant, Restaurant.id == Dish.restaurant_id)
            .where(
                Restaurant.city == city,
                Restaurant.is_open.is_(True),
                Dish.veg_type == veg_type,
                Dish.allergens_known.is_(allergens_known),
                Dish.price_paise <= max_price,
            )
            .order_by(Restaurant.id, Dish.id)
        )
        if jain is not None:
            q = q.where(Dish.jain_friendly.is_(jain))
        if different_restaurant_from:
            q = q.where(Restaurant.id != different_restaurant_from)
        rows = db.execute(q).all()
        picked = []
        target_rid = None
        for dish, rest in rows:
            if not (rest.opening_time <= datetime(2026, 1, 2, 19, 0).time() < rest.closing_time):
                continue
            tags = set(
                db.scalars(
                    select(DishAllergen.allergen).where(DishAllergen.dish_id == dish.id)
                )
            )
            if exclude_allergen and exclude_allergen in tags:
                continue
            if require_allergen and require_allergen not in tags:
                continue
            if target_rid is None:
                target_rid = rest.id
            if rest.id != target_rid and not different_restaurant_from:
                continue
            picked.append((dish.id, rest.id, dish.price_paise, tags))
            if len(picked) >= count:
                return picked
        return picked


def test_create_invite_join_and_isolation(client, seeded):
    host = auth(client, diet="veg", budget=2000)
    guest = auth(client, diet="veg", budget=1000)
    outsider = auth(client, diet="veg", budget=1000)
    other_city = auth(client, city="Mumbai", diet="veg", budget=1000)

    created = client.post("/api/groups", headers=host, json={})
    assert created.status_code == 201
    data = created.json()
    gid = data["group_id"]
    raw_token = data["invite_token"]
    assert data["invite_path"] == f"/groups/join#token={raw_token}"
    assert len(raw_token) >= 32
    assert data["is_host"] is True
    assert data["invite_active"] is True
    assert data["effective_budget_paise"] == 200000

    # Only SHA-256 digest is persisted in PostgreSQL.
    with Session(seeded) as db:
        row = db.get(GroupOrder, UUID(gid))
        assert row.invite_token_digest == sha256(raw_token.encode()).hexdigest()
        assert row.invite_token_digest != raw_token

    # Outsider cannot view or mutate group.
    assert client.get(f"/api/groups/{gid}", headers=outsider).status_code == 404
    assert client.post(f"/api/groups/{gid}/finalize", headers=outsider, json={}).status_code == 404

    # Invalid token rejected.
    bad = client.post("/api/groups/join", headers=guest, json={"token": "x" * 32})
    assert bad.status_code == 404
    assert bad.json()["error"]["code"] == "group_invite_invalid"

    # City mismatch rejected.
    mismatch = client.post("/api/groups/join", headers=other_city, json={"token": raw_token})
    assert mismatch.status_code == 409
    assert mismatch.json()["error"]["code"] == "city_mismatch"

    # Valid join works and is idempotent.
    joined = client.post("/api/groups/join", headers=guest, json={"token": raw_token})
    assert joined.status_code == 200
    assert len(joined.json()["participants"]) == 2
    assert joined.json()["is_host"] is False
    assert joined.json()["effective_budget_paise"] is None
    assert joined.json()["remaining_budget_paise"] is None

    repeat = client.post("/api/groups/join", headers=guest, json={"token": raw_token})
    assert repeat.status_code == 200
    assert len(repeat.json()["participants"]) == 2

    assert len(client.get("/api/groups", headers=guest).json()) == 1


def test_invite_revoke_rotate_and_expiry(client, fixed_clock):
    host = auth(client)
    guest = auth(client)
    g = client.post("/api/groups", headers=host, json={}).json()
    gid = g["group_id"]
    first_token = g["invite_token"]

    # Non-host cannot rotate or revoke.
    client.post("/api/groups/join", headers=guest, json={"token": first_token})
    assert client.post(f"/api/groups/{gid}/invite/revoke", headers=guest, json={}).status_code == 403
    assert client.post(f"/api/groups/{gid}/invite/rotate", headers=guest, json={}).status_code == 403

    # Rotate disables old token and enables new one.
    rotated = client.post(f"/api/groups/{gid}/invite/rotate", headers=host, json={})
    assert rotated.status_code == 200
    second_token = rotated.json()["invite_token"]
    assert second_token != first_token

    guest2 = auth(client)
    assert client.post("/api/groups/join", headers=guest2, json={"token": first_token}).status_code == 404

    # Revoke blocks even the rotated token.
    revoked = client.post(f"/api/groups/{gid}/invite/revoke", headers=host, json={})
    assert revoked.status_code == 200
    assert revoked.json()["invite_active"] is False
    assert client.post("/api/groups/join", headers=guest2, json={"token": second_token}).status_code == 404

    # Rotate again, then advance past 24h TTL -> expired.
    third_token = client.post(f"/api/groups/{gid}/invite/rotate", headers=host, json={}).json()["invite_token"]
    fixed_clock[0] = fixed_clock[0] + timedelta(hours=25)
    expired = client.post("/api/groups/join", headers=guest2, json={"token": third_token})
    assert expired.status_code == 409
    assert expired.json()["error"]["code"] == "group_invite_expired"


def test_ownership_restaurant_and_totals(client, seeded):
    host = auth(client, budget=5000)
    guest = auth(client, budget=5000)
    d1, rid1, p1, _ = pick_dishes(seeded, count=2)[0]
    d2, _, p2, _ = pick_dishes(seeded, count=2)[1]
    other_dish, _, _, _ = pick_dishes(seeded, count=1, different_restaurant_from=rid1)[0]

    g = client.post("/api/groups", headers=host, json={}).json()
    gid = g["group_id"]
    joined = client.post("/api/groups/join", headers=guest, json={"token": g["invite_token"]}).json()

    r1 = client.post(
        f"/api/groups/{gid}/items",
        headers=host,
        json={"dish_id": d1, "quantity": 1, "shared": False, "expected_version": joined["version"]},
    )
    assert r1.status_code == 200
    host_item_id = r1.json()["items"][0]["item_id"]

    # Guest adds from same restaurant.
    r2 = client.post(
        f"/api/groups/{gid}/items",
        headers=guest,
        json={"dish_id": d2, "quantity": 2, "shared": False, "expected_version": r1.json()["version"]},
    )
    assert r2.status_code == 200
    view = r2.json()
    assert view["total_paise"] == p1 + 2 * p2
    guest_item = next(i for i in view["items"] if i["owner_display_name"] == "Guest 2")

    # Different restaurant rejected.
    conflict = client.post(
        f"/api/groups/{gid}/items",
        headers=guest,
        json={"dish_id": other_dish, "quantity": 1},
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "cart_restaurant_conflict"

    # Cross-participant edit & delete rejected with 403.
    assert client.patch(
        f"/api/groups/{gid}/items/{host_item_id}",
        headers=guest,
        json={"quantity": 2},
    ).status_code == 403
    assert client.delete(f"/api/groups/{gid}/items/{host_item_id}", headers=guest).status_code == 403
    assert client.patch(
        f"/api/groups/{gid}/items/{guest_item['item_id']}",
        headers=host,
        json={"quantity": 1},
    ).status_code == 403

    # Owner can update and remove own item.
    updated = client.patch(
        f"/api/groups/{gid}/items/{guest_item['item_id']}",
        headers=guest,
        json={"quantity": 1, "expected_version": view["version"]},
    )
    assert updated.status_code == 200
    assert updated.json()["total_paise"] == p1 + p2

    removed = client.delete(
        f"/api/groups/{gid}/items/{guest_item['item_id']}?expected_version={updated.json()['version']}",
        headers=guest,
    )
    assert removed.status_code == 200
    assert removed.json()["total_paise"] == p1

    # Removing final item resets restaurant lock.
    cleared = client.delete(
        f"/api/groups/{gid}/items/{host_item_id}",
        headers=host,
    )
    assert cleared.status_code == 200
    assert cleared.json()["restaurant_id"] is None


def test_diet_allergen_and_shared_enforcement(client, seeded):
    nonveg_dish = pick_dishes(seeded, veg_type="nonveg", count=1)[0]
    dairy_dish = pick_dishes(seeded, veg_type="veg", require_allergen="dairy", count=1)[0]
    unknown_dish = pick_dishes(seeded, veg_type="veg", allergens_known=False, count=1)

    # 1. Veg guest cannot add nonveg individual dish; nonveg host cannot add nonveg shared dish when veg guest joined.
    host = auth(client, diet="nonveg", budget=5000)
    veg_guest = auth(client, diet="veg", budget=5000)
    g = client.post("/api/groups", headers=host, json={}).json()
    gid = g["group_id"]
    client.post("/api/groups/join", headers=veg_guest, json={"token": g["invite_token"]})

    bad_guest = client.post(
        f"/api/groups/{gid}/items",
        headers=veg_guest,
        json={"dish_id": nonveg_dish[0], "quantity": 1, "shared": False},
    )
    assert bad_guest.status_code == 409
    assert bad_guest.json()["error"]["code"] == "diet_violation"
    assert "self" in bad_guest.json()["error"]["blocked_by"]

    bad_shared = client.post(
        f"/api/groups/{gid}/items",
        headers=host,
        json={"dish_id": nonveg_dish[0], "quantity": 1, "shared": True},
    )
    assert bad_shared.status_code == 409
    assert bad_shared.json()["error"]["code"] == "diet_violation"
    assert "shared" in bad_shared.json()["error"]["blocked_by"]

    # Nonveg host CAN add nonveg individual dish (satisfies self and host).
    ok_host = client.post(
        f"/api/groups/{gid}/items",
        headers=host,
        json={"dish_id": nonveg_dish[0], "quantity": 1, "shared": False},
    )
    assert ok_host.status_code == 200

    # 2. Joining AFTER a shared dish was added invalidates it and blocks finalize.
    host2 = auth(client, diet="veg", allergens=[], budget=5000)
    dairy_allergic = auth(client, diet="veg", allergens=["dairy"], budget=5000)
    g2 = client.post("/api/groups", headers=host2, json={}).json()
    gid2 = g2["group_id"]
    added = client.post(
        f"/api/groups/{gid2}/items",
        headers=host2,
        json={"dish_id": dairy_dish[0], "quantity": 1, "shared": True},
    )
    assert added.status_code == 200
    assert added.json()["valid"] is True

    joined = client.post("/api/groups/join", headers=dairy_allergic, json={"token": g2["invite_token"]}).json()
    assert joined["valid"] is False
    assert "allergen_conflict" in joined["reasons"]
    assert client.post(f"/api/groups/{gid2}/finalize", headers=host2, json={}).status_code == 409

    # 3. Missing allergen metadata blocks restricted user.
    if unknown_dish:
        host3 = auth(client, diet="veg", allergens=["peanut"], budget=5000)
        g3 = client.post("/api/groups", headers=host3, json={}).json()
        res = client.post(
            f"/api/groups/{g3['group_id']}/items",
            headers=host3,
            json={"dish_id": unknown_dish[0][0], "quantity": 1, "shared": False},
        )
        assert res.status_code == 409
        assert res.json()["error"]["code"] == "allergen_metadata_unknown"


def test_budget_enforcement(client, seeded):
    dish_id, _, price, _ = pick_dishes(seeded, veg_type="veg", max_price=40000, count=1)[0]
    small_rupees = max(1, (price // 100) + 1)
    host = auth(client, diet="veg", budget=small_rupees)
    guest = auth(client, diet="veg", budget=5000)
    g = client.post("/api/groups", headers=host, json={}).json()
    gid = g["group_id"]
    client.post("/api/groups/join", headers=guest, json={"token": g["invite_token"]})

    ok = client.post(
        f"/api/groups/{gid}/items",
        headers=host,
        json={"dish_id": dish_id, "quantity": 1, "shared": False},
    )
    assert ok.status_code == 200

    over = client.post(
        f"/api/groups/{gid}/items",
        headers=guest,
        json={"dish_id": dish_id, "quantity": 1, "shared": False},
    )
    assert over.status_code == 409
    assert over.json()["error"]["code"] == "budget_exceeded"


def test_host_checkout_reuses_confirmation_and_high_value(client, seeded):
    # Pick a dish priced around ₹300–₹400 so qty 6 exceeds ₹2,000.
    dish_id, _, price, _ = pick_dishes(seeded, veg_type="veg", max_price=50000, count=1)[0]
    qty_high = (200000 // price) + 1
    assert qty_high <= 20
    assert qty_high * price > 200000

    host = auth(client, diet="veg", budget=10000)
    guest = auth(client, diet="veg", budget=5000)
    g = client.post("/api/groups", headers=host, json={}).json()
    gid = g["group_id"]
    client.post("/api/groups/join", headers=guest, json={"token": g["invite_token"]})

    client.post(f"/api/groups/{gid}/items", headers=host, json={"dish_id": dish_id, "quantity": 1})
    client.post(f"/api/groups/{gid}/items", headers=guest, json={"dish_id": dish_id, "quantity": qty_high - 1})

    # Guest cannot finalize, preview, place, review, reopen, or cancel.
    assert client.post(f"/api/groups/{gid}/finalize", headers=guest, json={}).status_code == 403
    assert client.post(f"/api/groups/{gid}/preview", headers=guest, json={}).status_code == 403
    assert client.post(f"/api/groups/{gid}/place", headers=guest, json={"confirmation_id": "fake"}).status_code == 403
    assert client.post(f"/api/groups/{gid}/review", headers=guest, json={}).status_code == 403
    assert client.post(f"/api/groups/{gid}/reopen", headers=guest, json={}).status_code == 403
    assert client.post(f"/api/groups/{gid}/cancel", headers=guest, json={}).status_code == 403

    # Host review flow (browser-safe, no raw confirmation ID exposed).
    reviewed = client.post(f"/api/groups/{gid}/review", headers=host, json={})
    assert reviewed.status_code == 200
    assert reviewed.json()["status"] == "locked"
    assert "confirmation_id" not in reviewed.text
    approval = reviewed.json()["pending_approval"]
    assert approval["kind"] == "purchase"

    # Locked group rejects member mutations.
    assert client.post(
        f"/api/groups/{gid}/items",
        headers=guest,
        json={"dish_id": dish_id, "quantity": 1},
    ).status_code == 409

    # First approval triggers additional confirmation (> ₹2,000), NO order created!
    d1 = client.post(
        f"/api/groups/{gid}/approvals/{approval['approval_id']}/decision",
        headers=host,
        json={"decision": "approve"},
    )
    assert d1.status_code == 200
    assert d1.json()["status"] == "awaiting_additional_approval"
    assert d1.json()["order_id"] is None
    child = d1.json()["pending_approval"]
    assert child["kind"] == "additional"

    # Unauthorized guest cannot approve child.
    assert client.post(
        f"/api/groups/{gid}/approvals/{child['approval_id']}/decision",
        headers=guest,
        json={"decision": "approve"},
    ).status_code == 403

    # Second independent approval places the order.
    d2 = client.post(
        f"/api/groups/{gid}/approvals/{child['approval_id']}/decision",
        headers=host,
        json={"decision": "approve"},
    )
    assert d2.status_code == 200
    assert d2.json()["status"] == "order_placed"
    order_id = d2.json()["order_id"]
    assert order_id is not None

    # Duplicate decision rejected.
    dup = client.post(
        f"/api/groups/{gid}/approvals/{child['approval_id']}/decision",
        headers=host,
        json={"decision": "approve"},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "decision_closed"

    with Session(seeded) as db:
        order = db.get(Order, UUID(order_id))
        assert order.status == "PLACED"
        assert order.total_paise == qty_high * price


def test_stale_cart_reopen_and_rest_checkout(client, seeded):
    dish_id, _, price, _ = pick_dishes(seeded, veg_type="veg", max_price=40000, count=1)[0]
    host = auth(client, diet="veg", budget=5000)
    guest = auth(client, diet="veg", budget=5000)
    g = client.post("/api/groups", headers=host, json={}).json()
    gid = g["group_id"]
    client.post("/api/groups/join", headers=guest, json={"token": g["invite_token"]})
    client.post(f"/api/groups/{gid}/items", headers=host, json={"dish_id": dish_id, "quantity": 1})

    # Non-empty personal host cart blocks finalize.
    assert client.post("/api/cart/items", headers=host, json={"dish_id": dish_id, "quantity": 1}).status_code == 200
    blocked = client.post(f"/api/groups/{gid}/finalize", headers=host, json={})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "host_cart_not_empty"
    assert client.delete("/api/cart", headers=host).status_code == 200

    # Finalize + preview via REST API.
    fin = client.post(f"/api/groups/{gid}/finalize", headers=host, json={})
    assert fin.status_code == 200
    preview = client.post(f"/api/groups/{gid}/preview", headers=host, json={}).json()
    conf = preview["confirmation_id"]

    # Ordinary cart mutations on a finalized group cart are blocked.
    cart_item = client.get("/api/cart", headers=host).json()["items"][0]
    assert client.post(
        "/api/cart/items", headers=host, json={"dish_id": dish_id, "quantity": 1}
    ).json()["error"]["code"] == "group_cart_locked"
    assert client.patch(
        f"/api/cart/items/{cart_item['item_id']}", headers=host, json={"quantity": 2}
    ).json()["error"]["code"] == "group_cart_locked"
    assert client.delete("/api/cart", headers=host).json()["error"]["code"] == "group_cart_locked"
    assert client.patch(
        "/api/cart/constraints", headers=host, json={"max_total": 400}
    ).json()["error"]["code"] == "group_cart_locked"

    # Even if a finalized cart is tampered with directly in DB, placement rejects it.
    from app.models import CartItem

    with Session(seeded) as db:
        ci = db.get(CartItem, UUID(cart_item["item_id"]))
        ci.quantity = 2
        db.commit()
    stale = client.post(
        f"/api/groups/{gid}/place",
        headers=host,
        json={"confirmation_id": conf},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "group_cart_modified"

    # Reopen resets cart and unlocks group; old confirmation fails.
    reopened = client.post(f"/api/groups/{gid}/reopen", headers=host, json={})
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "open"
    assert client.get("/api/cart", headers=host).json()["items"] == []

    # Re-finalize, preview, place with Idempotency-Key and verify replay.
    client.post(f"/api/groups/{gid}/finalize", headers=host, json={})
    preview2 = client.post(f"/api/groups/{gid}/preview", headers=host, json={}).json()
    conf2 = preview2["confirmation_id"]
    key = {"Idempotency-Key": "grp-place-1"}
    p1 = client.post(f"/api/groups/{gid}/place", headers=host | key, json={"confirmation_id": conf2})
    assert p1.status_code == 200
    assert p1.json()["status"] == "PLACED"
    assert p1.headers["idempotency-replayed"] == "false"

    replay = client.post(f"/api/groups/{gid}/place", headers=host | key, json={"confirmation_id": conf2})
    assert replay.status_code == 200
    assert replay.json()["order_id"] == p1.json()["order_id"]
    assert replay.headers["idempotency-replayed"] == "true"

    dup = client.post(
        f"/api/groups/{gid}/place",
        headers=host | {"Idempotency-Key": "grp-place-2"},
        json={"confirmation_id": conf2},
    )
    assert dup.status_code == 409
    assert dup.json()["error"]["code"] == "confirmation_already_used"


def test_concurrent_modifications_and_duplicate_checkout(seeded, monkeypatch):
    from app.db import settings
    from app.group_service import GroupItemAdd, GroupService
    from app.models import Profile, User
    from pydantic import SecretStr

    monkeypatch.setattr(settings, "jwt_secret", SecretStr("x" * 64))
    dish_id, _, price, _ = pick_dishes(seeded, veg_type="veg", max_price=40000, count=1)[0]

    with Session(seeded) as db:
        host_u = User(email=f"{uuid4().hex}@eval.example.org", account_type="evaluation")
        guest_u = User(email=f"{uuid4().hex}@eval.example.org", account_type="evaluation")
        db.add_all([host_u, guest_u])
        db.flush()
        db.add_all(
            [
                Profile(user_id=host_u.id, diet="veg", budget_paise=500000, city="Bengaluru"),
                Profile(user_id=guest_u.id, diet="veg", budget_paise=500000, city="Bengaluru"),
            ]
        )
        db.commit()
        host_id, guest_id = host_u.id, guest_u.id

    with Session(seeded) as db:
        g = GroupService(db, db.get(User, host_id)).create_group()
        gid, token = g.group_id, g.invite_token
    with Session(seeded) as db:
        joined = GroupService(db, db.get(User, guest_id)).join_group(token)
        version = joined.version

    # Two independent sessions race add_item with the same expected_version.
    def race_add(uid):
        with Session(seeded) as db:
            try:
                GroupService(db, db.get(User, uid)).add_item(
                    gid, GroupItemAdd(dish_id=dish_id, quantity=1, expected_version=version)
                )
                return "ok"
            except Exception as exc:
                return getattr(exc, "code", type(exc).__name__)

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(race_add, [host_id, guest_id]))
    assert outcomes.count("ok") == 1
    assert outcomes.count("group_version_conflict") == 1

    # Finalize and preview, then race two place_order calls concurrently.
    with Session(seeded) as db:
        GroupService(db, db.get(User, host_id)).finalize(gid)
    with Session(seeded) as db:
        _, preview = GroupService(db, db.get(User, host_id)).preview_order(gid)
        conf_id = preview.confirmation_id

    def race_place(key):
        with Session(seeded) as db:
            try:
                _, res = GroupService(db, db.get(User, host_id)).place_order(gid, conf_id, key)
                return ("placed", str(res.order_id))
            except Exception as exc:
                return ("err", getattr(exc, "code", type(exc).__name__))

    with ThreadPoolExecutor(max_workers=2) as pool:
        place_outcomes = list(pool.map(race_place, ["k1", "k2"]))

    placed = [o for o in place_outcomes if o[0] == "placed"]
    errs = [o for o in place_outcomes if o[0] == "err"]
    assert len(placed) == 1
    assert len(errs) == 1
    assert errs[0][1] == "confirmation_already_used"

    with Session(seeded) as db:
        order_count = db.scalar(select(func.count()).select_from(Order).where(Order.user_id == host_id))
        assert order_count == 1


def _mcp_call(client, headers, name, **args):
    res = client.post(
        "http://127.0.0.1:8000/mcp",
        headers=headers
        | {
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-11-25",
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": args},
        },
    )
    assert res.status_code == 200
    return res.json()["result"]["structuredContent"]


def test_alternate_checkout_paths_blocked_for_finalized_group(client, seeded, monkeypatch, fixed_clock):
    from app.checkout import Checkout

    monkeypatch.setattr("app.mcp_tools.now", lambda: fixed_clock[0])
    monkeypatch.setattr("app.order_api.Checkout", lambda db, user: Checkout(db, user, clock=lambda: fixed_clock[0]))
    dish_id, _, _, _ = pick_dishes(seeded, veg_type="veg", max_price=40000, count=1)[0]
    host = auth(client, diet="veg", budget=5000)
    guest = auth(client, diet="veg", budget=5000)
    g = client.post("/api/groups", headers=host, json={}).json()
    gid = g["group_id"]
    client.post("/api/groups/join", headers=guest, json={"token": g["invite_token"]})
    client.post(f"/api/groups/{gid}/items", headers=host, json={"dish_id": dish_id, "quantity": 1, "shared": True})
    client.post(f"/api/groups/{gid}/finalize", headers=host, json={})
    conf = client.post(f"/api/groups/{gid}/preview", headers=host, json={}).json()["confirmation_id"]

    # 1. Ordinary REST preview & place blocked.
    rest_prev = client.post("/api/orders/preview", headers=host, json={})
    assert rest_prev.status_code == 409
    assert rest_prev.json()["error"]["code"] == "group_checkout_required"
    rest_place = client.post("/api/orders/place", headers=host, json={"confirmation_id": conf})
    assert rest_place.status_code == 409
    assert rest_place.json()["error"]["code"] == "group_checkout_required"

    # 2. Alternate MCP preview, place, and cart mutation blocked.
    mcp_prev = _mcp_call(client, host, "preview_order")
    assert mcp_prev["outcome"] == "error"
    assert mcp_prev["error"]["code"] == "group_checkout_required"
    mcp_place = _mcp_call(client, host, "place_order", confirmation_id=conf)
    assert mcp_place["outcome"] == "error"
    assert mcp_place["error"]["code"] == "group_checkout_required"
    mcp_add = _mcp_call(client, host, "add_to_cart", dish_id=dish_id, quantity=1)
    assert mcp_add["outcome"] == "error"
    assert mcp_add["error"]["code"] == "group_cart_locked"
    mcp_clear = _mcp_call(client, host, "clear_cart")
    assert mcp_clear["outcome"] == "error"
    assert mcp_clear["error"]["code"] == "group_cart_locked"

    # 3. Genie checkout attempt through /preview is blocked and creates no purchase approval.
    from unittest.mock import AsyncMock

    from app.genie import client as genie_client

    conv = client.post("/api/genie/conversations", headers=host, json={}).json()["conversation_id"]

    class _Ctx:
        def __init__(self, _):
            pass

        async def __aenter__(self):
            class _Commerce:
                call = AsyncMock(side_effect=lambda name, args: _mcp_call(client, host, name, **args))

            return _Commerce()

        async def __aexit__(self, *args):
            return False

    monkeypatch.setattr(genie_client, "connect", _Ctx)
    turn = client.post(
        f"/api/genie/conversations/{conv}/messages",
        headers=host,
        json={"message": "/preview", "client_message_id": "grp-genie-1"},
    )
    assert turn.status_code == 200
    assert turn.json()["pending_approval"] is None
    assert turn.json()["status"] == "stopped"

    # Verify group is still locked and no order exists.
    assert client.get(f"/api/groups/{gid}", headers=host).json()["status"] == "locked"
    assert client.get("/api/orders", headers=host).json()["items"] == []


def test_participant_allergy_and_diet_changes_after_finalize_preview_and_high_value(client, seeded):
    dairy_dish = pick_dishes(seeded, veg_type="veg", require_allergen="dairy", max_price=50000, count=1)[0]
    veg_non_jain = pick_dishes(seeded, veg_type="veg", jain=False, max_price=50000, count=1)[0]

    # A. Allergy change AFTER finalization blocks preview & place.
    host = auth(client, diet="veg", allergens=[], budget=5000)
    guest = auth(client, diet="veg", allergens=[], budget=5000)
    g = client.post("/api/groups", headers=host, json={}).json()
    gid = g["group_id"]
    client.post("/api/groups/join", headers=guest, json={"token": g["invite_token"]})
    client.post(f"/api/groups/{gid}/items", headers=host, json={"dish_id": dairy_dish[0], "quantity": 1, "shared": True})
    assert client.post(f"/api/groups/{gid}/finalize", headers=host, json={}).status_code == 200

    # Guest adds dairy allergy after finalization.
    assert client.patch("/api/profile", headers=guest, json={"allergens": ["dairy"]}).status_code == 200
    prev = client.post(f"/api/groups/{gid}/preview", headers=host, json={})
    assert prev.status_code == 409
    assert prev.json()["error"]["code"] == "allergen_conflict"

    # B. Privacy: neither host nor guest sees the other's exact diet or allergens.
    host_view = client.get(f"/api/groups/{gid}", headers=host).json()
    guest_entry = next(p for p in host_view["participants"] if not p["is_you"])
    assert guest_entry["diet"] is None
    assert guest_entry["allergens"] is None
    assert "dairy" not in str(host_view["participants"])

    # C. Dietary change AFTER preview blocks group placement.
    host2 = auth(client, diet="veg", allergens=[], budget=5000)
    guest2 = auth(client, diet="veg", allergens=[], budget=5000)
    g2 = client.post("/api/groups", headers=host2, json={}).json()
    gid2 = g2["group_id"]
    client.post("/api/groups/join", headers=guest2, json={"token": g2["invite_token"]})
    client.post(f"/api/groups/{gid2}/items", headers=host2, json={"dish_id": veg_non_jain[0], "quantity": 1, "shared": True})
    assert client.post(f"/api/groups/{gid2}/finalize", headers=host2, json={}).status_code == 200
    conf2 = client.post(f"/api/groups/{gid2}/preview", headers=host2, json={}).json()["confirmation_id"]
    assert client.patch("/api/profile", headers=guest2, json={"diet": "jain"}).status_code == 200
    blocked2 = client.post(f"/api/groups/{gid2}/place", headers=host2, json={"confirmation_id": conf2})
    assert blocked2.status_code == 409
    assert blocked2.json()["error"]["code"] == "diet_violation"
    assert client.get("/api/orders", headers=host2).json()["items"] == []

    # D. High-value second approval blocked when participant changes restriction between approvals.
    price = dairy_dish[2]
    qty_high = (200000 // price) + 1
    assert qty_high <= 20
    host3 = auth(client, diet="veg", allergens=[], budget=10000)
    guest3 = auth(client, diet="veg", allergens=[], budget=5000)
    g3 = client.post("/api/groups", headers=host3, json={}).json()
    gid3 = g3["group_id"]
    client.post("/api/groups/join", headers=guest3, json={"token": g3["invite_token"]})
    client.post(f"/api/groups/{gid3}/items", headers=host3, json={"dish_id": dairy_dish[0], "quantity": qty_high, "shared": True})
    reviewed = client.post(f"/api/groups/{gid3}/review", headers=host3, json={}).json()
    aid = reviewed["pending_approval"]["approval_id"]
    d1 = client.post(f"/api/groups/{gid3}/approvals/{aid}/decision", headers=host3, json={"decision": "approve"}).json()
    assert d1["status"] == "awaiting_additional_approval"
    child_id = d1["pending_approval"]["approval_id"]

    # Guest adds dairy allergy BEFORE host grants second approval.
    assert client.patch("/api/profile", headers=guest3, json={"allergens": ["dairy"]}).status_code == 200
    d2 = client.post(f"/api/groups/{gid3}/approvals/{child_id}/decision", headers=host3, json={"decision": "approve"}).json()
    assert d2["status"] == "failed"
    assert d2["error_code"] == "allergen_conflict"
    assert d2["order_id"] is None
    assert client.get("/api/orders", headers=host3).json()["items"] == []


def test_concurrent_profile_update_and_group_checkout(seeded, monkeypatch):
    from app.db import settings
    from app.group_service import GroupItemAdd, GroupService
    from app.models import Profile, User, UserAllergen
    from pydantic import SecretStr

    monkeypatch.setattr(settings, "jwt_secret", SecretStr("x" * 64))
    dairy_dish = pick_dishes(seeded, veg_type="veg", require_allergen="dairy", max_price=40000, count=1)[0]

    with Session(seeded) as db:
        host_u = User(email=f"{uuid4().hex}@eval.example.org", account_type="evaluation")
        guest_u = User(email=f"{uuid4().hex}@eval.example.org", account_type="evaluation")
        db.add_all([host_u, guest_u])
        db.flush()
        db.add_all(
            [
                Profile(user_id=host_u.id, diet="veg", budget_paise=500000, city="Bengaluru"),
                Profile(user_id=guest_u.id, diet="veg", budget_paise=500000, city="Bengaluru"),
            ]
        )
        db.commit()
        host_id, guest_id = host_u.id, guest_u.id

    with Session(seeded) as db:
        g = GroupService(db, db.get(User, host_id)).create_group()
        gid, token = g.group_id, g.invite_token
    with Session(seeded) as db:
        GroupService(db, db.get(User, guest_id)).join_group(token)
    with Session(seeded) as db:
        GroupService(db, db.get(User, host_id)).add_item(
            gid, GroupItemAdd(dish_id=dairy_dish[0], quantity=1, shared=True)
        )
    with Session(seeded) as db:
        GroupService(db, db.get(User, host_id)).finalize(gid)
    with Session(seeded) as db:
        _, preview = GroupService(db, db.get(User, host_id)).preview_order(gid)
        conf_id = preview.confirmation_id

    def update_guest():
        with Session(seeded) as db:
            p = db.get(Profile, guest_id, with_for_update=True)
            db.add(UserAllergen(user_id=guest_id, allergen="dairy"))
            p.updated_at = func.now()
            db.commit()
            return "profile_updated"

    def place_group():
        with Session(seeded) as db:
            try:
                GroupService(db, db.get(User, host_id)).place_order(gid, conf_id, "race-prof-1")
                return "placed"
            except Exception as exc:
                return getattr(exc, "code", type(exc).__name__)

    with ThreadPoolExecutor(max_workers=2) as pool:
        f1 = pool.submit(update_guest)
        f2 = pool.submit(place_group)
        r1, r2 = f1.result(), f2.result()

    assert r1 == "profile_updated"
    assert r2 in ("placed", "allergen_conflict")
    # Regardless of commit order, no deadlock occurred and DB has at most 1 order.
    with Session(seeded) as db:
        cnt = db.scalar(select(func.count()).select_from(Order).where(Order.user_id == host_id))
        assert cnt == (1 if r2 == "placed" else 0)


def test_ordinary_standalone_checkout_unchanged(client, seeded):
    dish_id, _, price, _ = pick_dishes(seeded, veg_type="veg", max_price=40000, count=1)[0]
    user = auth(client, diet="veg", budget=5000)
    assert client.post("/api/cart/items", headers=user, json={"dish_id": dish_id, "quantity": 1}).status_code == 200
    prev = client.post("/api/orders/preview", headers=user, json={})
    assert prev.status_code == 200
    placed = client.post(
        "/api/orders/place",
        headers=user | {"Idempotency-Key": "solo-1"},
        json={"confirmation_id": prev.json()["confirmation_id"]},
    )
    assert placed.status_code == 200
    assert placed.json()["status"] == "PLACED"
    assert placed.json()["total_paise"] == price
