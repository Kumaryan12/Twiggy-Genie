"""Generated examples use production policies and isolated PostgreSQL writes."""

from datetime import datetime
from uuid import uuid4

import pytest
from app.cart import CartError, tighten, totals
from app.cart_schemas import Add, Constraints, SetQuantity, Swap
from app.cart_service import CartService
from app.delivery import IST, Point, estimate
from app.models import CartConstraints, Profile, User
from app.policy import ALLERGENS, allergens_ok, diet_ok, intersection
from hypothesis import Phase, given, settings
from hypothesis import strategies as st
from sqlalchemy.orm import Session

pure = settings(
    max_examples=100,
    derandomize=True,
    database=None,
    deadline=None,
    phases=(Phase.generate, Phase.shrink),
)
diets = st.sampled_from(["veg", "nonveg", "eggetarian", "jain"])
tags = st.sets(st.sampled_from(sorted(ALLERGENS)))
money = st.integers(1, 2147483647)
classes = [("veg", True), ("veg", False), ("egg", False), ("nonveg", False)]
permissions = {
    "jain": {0},
    "veg": {0, 1},
    "eggetarian": {0, 1, 2},
    "nonveg": {0, 1, 2, 3},
}


@pure
@given(st.lists(diets, min_size=1, max_size=8))
def test_intersection(values):
    expected = set.intersection(*(permissions[d] for d in values))
    assert {
        i for i, row in enumerate(classes) if diet_ok(intersection(*values), *row)
    } == expected


@pure
@given(tags, tags, st.one_of(tags, st.none()))
def test_exclusion_growth(saved, extra, listed):
    allowed = allergens_ok(saved | extra, listed)
    if allowed:
        assert allergens_ok(saved, listed)
        assert not (saved | extra) or (
            listed is not None and not (listed & (saved | extra))
        )


@pure
@given(st.lists(st.tuples(money, st.integers(1, 20)), min_size=1, max_size=20), money)
def test_money(lines, budget):
    exact = sum(sum([p] * qty) for p, qty in lines)
    result = totals(sum(p * qty for p, qty in lines), budget)
    assert result["total_paise"] == exact == result["subtotal_paise"]
    assert result["delivery_paise"] == result["fees_paise"] == 0
    assert exact + result["remaining_budget_paise"] == budget
    assert result["requires_additional_confirmation"] == (exact > 200000)


@pure
@given(
    st.lists(
        st.tuples(diets, st.integers(1, 20000), st.integers(1, 180), st.integers(0, 5)),
        min_size=1,
        max_size=10,
    )
)
def test_tighten(history):
    rules = CartConstraints()
    for diet, budget, eta, spice in history:
        tighten(
            rules,
            Constraints(diet=diet, max_total=budget, max_eta=eta, min_spice=spice),
            "Pune",
        )
    for diet, budget, eta, spice in history:
        assert permissions[rules.diet] <= permissions[diet]
        assert (
            rules.max_total_paise <= 100 * budget
            and rules.max_eta <= eta
            and rules.min_spice >= spice
        )


@pure
@given(
    st.floats(-90, 90), st.floats(-180, 180), st.integers(1, 200), st.integers(1, 200)
)
def test_travel(lat, lng, prep, delay):
    a, b = Point(lat=lat, lng=lng), Point(lat=13, lng=77)
    start = estimate(a, b, prep, "city_reference")
    slower = estimate(a, b, prep + delay, "city_reference")
    assert slower.eta_minutes - start.eta_minutes == delay and start.travel_minutes >= 0


@settings(max_examples=24, database=None, derandomize=True, deadline=None)
@given(st.integers(700, 9000), st.integers(1, 20), st.integers(1, 20))
def test_persisted_sequence(seeded, budget, qty, increment):
    with seeded.connect() as conn:
        transaction = conn.begin()
        with Session(
            conn, join_transaction_mode="create_savepoint", expire_on_commit=False
        ) as db:
            user = User(email=f"{uuid4().hex}@example.org", account_type="evaluation")
            db.add(user)
            db.flush()
            db.add(
                Profile(
                    user_id=user.id,
                    diet="veg",
                    budget_paise=budget * 100,
                    city="Bengaluru",
                )
            )
            db.commit()
            service = CartService(
                db, user, lambda: datetime(2026, 1, 1, 19, tzinfo=IST)
            )
            initial = service.add_to_cart(Add(dish_id="D0003"), "once")
            assert service.add_to_cart(Add(dish_id="D0003"), "once") == initial
            slow = service.add_to_cart(Add(dish_id="D0005"))
            assert slow.delivery.eta_minutes >= initial.delivery.eta_minutes
            expected = 1
            for n in [qty, increment]:
                before = service.view_cart()
                if expected + n > 20 or 343 * (expected + n) + 286 > budget:
                    with pytest.raises(CartError):
                        service.add_to_cart(Add(dish_id="D0003", quantity=n))
                    assert service.view_cart() == before
                else:
                    result = service.add_to_cart(Add(dish_id="D0003", quantity=n))
                    expected += n
                    assert result.version == before.version + 1
                    assert (
                        result.total_paise
                        == (343 * expected + 286) * 100
                        <= result.effective_budget_paise
                    )
                assert service.view_cart().items[0].quantity == expected
            invalid = service.update_cart_constraints(
                Constraints(exclude_allergens=["gluten"])
            )
            assert not invalid.valid
            line_id = invalid.items[0].item_id
            with pytest.raises(CartError):
                service.swap_cart_item(
                    Swap(item_id=line_id, replacement_dish_id="D0004", quantity=1)
                )
            assert service.view_cart() == invalid
            reduced = service.update_cart_item(line_id, SetQuantity(quantity=1))
            assert (
                reduced.total_paise <= invalid.total_paise
                and reduced.reasons == invalid.reasons
            )
            fixed = service.swap_cart_item(
                Swap(item_id=line_id, replacement_dish_id="D0001", quantity=1)
            )
            assert fixed.valid and fixed.total_paise <= budget * 100
            assert {i.dish_id for i in fixed.items} == {"D0001", "D0005"}
        transaction.rollback()


@settings(max_examples=32, database=None, derandomize=True, deadline=None)
@given(diets, diets, st.sampled_from(["D0001", "D0002", "D0005"]))
def test_diet_admission(seeded, saved, requested, dish):
    # Independent fixture labels: ordinary veg, nonveg, Jain veg.
    index = {"D0001": 1, "D0002": 3, "D0005": 0}[dish]
    with seeded.connect() as conn:
        outer = conn.begin()
        with Session(conn, join_transaction_mode="create_savepoint") as db:
            user = User(email=f"{uuid4().hex}@example.org", account_type="evaluation")
            db.add(user)
            db.flush()
            db.add(
                Profile(
                    user_id=user.id, diet=saved, budget_paise=50000, city="Bengaluru"
                )
            )
            db.commit()
            s = CartService(db, user, lambda: datetime(2026, 1, 1, 19, tzinfo=IST))
            before = s.update_cart_constraints(Constraints(diet=requested))
            if index in permissions[saved] & permissions[requested]:
                result = s.add_to_cart(Add(dish_id=dish))
                assert result.valid and result.version == before.version + 1
            else:
                with pytest.raises(CartError, match="diet_violation"):
                    s.add_to_cart(Add(dish_id=dish))
                assert s.view_cart() == before
        outer.rollback()
