import pytest
from app.policy import compatible, diet_ok, normalize


@pytest.mark.parametrize(
    "diet,expected",
    [
        ("veg", [True, True, False, False]),
        ("jain", [True, False, False, False]),
        ("eggetarian", [True, True, True, False]),
        ("nonveg", [True] * 4),
    ],
)
def test_matrix(diet, expected):
    assert [
        diet_ok(diet, k, j)
        for k, j in [("veg", True), ("veg", False), ("egg", True), ("nonveg", False)]
    ] == expected


@pytest.mark.parametrize(
    "tags,ok", [(None, False), ([], True), (["peanut"], False), (["soy"], True)]
)
def test_allergens(tags, ok):
    assert compatible("veg", "veg", True, ["peanuts"], tags) == ok


def test_unknown():
    with pytest.raises(ValueError):
        normalize("unlisted")
