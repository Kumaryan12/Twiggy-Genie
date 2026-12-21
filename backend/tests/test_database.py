import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError


def test_round_trip_and_seed(seeded):
    with seeded.connect() as conn:
        for table, count in {
            "restaurants": 120,
            "dishes": 3000,
            "allergens": 7,
            "dish_allergens": 3133,
        }.items():
            assert conn.scalar(text(f"SELECT count(*) FROM {table}")) == count
        assert (
            conn.scalar(
                text("SELECT count(*) FROM restaurants WHERE closing_time<opening_time")
            )
            == 12
        )
        assert (
            conn.scalar(text("SELECT count(*) FROM restaurants WHERE NOT is_open")) == 9
        )
        assert (
            conn.scalar(text("SELECT count(*) FROM dishes WHERE spice_level=0")) == 430
        )
        assert (
            conn.scalar(
                text(
                    "SELECT count(*) FROM dishes d WHERE allergens_known AND NOT EXISTS (SELECT FROM dish_allergens a WHERE a.dish_id=d.id)"
                )
            )
            == 875
        )
        assert (
            conn.scalar(
                text(
                    "SELECT price_paise FROM dishes WHERE id='D0001' AND restaurant_id='R001'"
                )
            )
            == 34300
        )
        assert set(
            conn.scalars(
                text("SELECT allergen FROM dish_allergens WHERE dish_id='D0003'")
            )
        ) == {"tree_nut", "gluten"}


@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO dish_allergens VALUES ('missing','egg')",
        "INSERT INTO dish_allergens VALUES ('D0003','gluten')",
        "UPDATE dishes SET price_paise=0 WHERE id='D0001'",
        "UPDATE dishes SET veg_type='x' WHERE id='D0001'",
        "UPDATE restaurants SET lat=91 WHERE id='R001'",
        "DELETE FROM restaurants WHERE id='R001'",
    ],
)
def test_constraints(seeded, statement):
    with pytest.raises(IntegrityError), seeded.begin() as conn:
        conn.execute(text(statement))


@pytest.mark.parametrize(
    "statement,state",
    [
        ("insert into carts(id,user_id) values(gen_random_uuid(),:u)", "23505"),
        (
            "insert into cart_items(id,cart_id,dish_id,quantity) values(gen_random_uuid(),:c,'D0001',1)",
            "23505",
        ),
        (
            "insert into cart_items(id,cart_id,dish_id,quantity) values(gen_random_uuid(),:c,'missing',1)",
            "23503",
        ),
        ("update cart_items set quantity=0 where cart_id=:c", "23514"),
        ("update cart_items set quantity=21 where cart_id=:c", "23514"),
        ("insert into cart_allergens values(:c,'peanut'),(:c,'peanut')", "23505"),
        (
            "insert into cart_constraints(cart_id,max_total_paise) values(:c,-1)",
            "23514",
        ),
    ],
)
def test_cart_integrity(seeded, statement, state):
    from uuid import uuid4

    ids = {"u": uuid4(), "c": uuid4()}
    with seeded.connect() as conn:
        conn.execute(
            text(
                "insert into users(id,email,account_type) values(:u,'cart@example.org','evaluation')"
            ),
            ids,
        )
        conn.execute(text("insert into carts(id,user_id) values(:c,:u)"), ids)
        conn.execute(
            text(
                "insert into cart_items(id,cart_id,dish_id,quantity) values(gen_random_uuid(),:c,'D0001',1)"
            ),
            ids,
        )
        with pytest.raises(IntegrityError) as caught:
            conn.execute(text(statement), ids)
        assert caught.value.orig.sqlstate == state
