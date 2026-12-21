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
