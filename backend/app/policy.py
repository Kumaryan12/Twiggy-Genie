ALLERGENS = frozenset(
    {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
)
ALIASES = {"peanuts": "peanut", "tree_nuts": "tree_nut", "eggs": "egg"}


def normalize(value: str) -> str:
    if not isinstance(value, str):
        raise TypeError("unsupported allergen")
    key = "_".join(value.strip().lower().replace("-", " ").split())
    key = ALIASES.get(key, key)
    if key not in ALLERGENS:
        raise ValueError("unsupported allergen")
    return key


def diet_ok(diet: str, veg_type: str, jain_friendly: bool) -> bool:
    if not isinstance(veg_type, str) or not isinstance(diet, str):
        return False
    if diet == "jain":
        return veg_type == "veg" and jain_friendly is True
    allowed = {
        "veg": {"veg"},
        "eggetarian": {"veg", "egg"},
        "nonveg": {"veg", "egg", "nonveg"},
    }
    return veg_type in allowed.get(diet, ())


def compatible(diet, veg_type, jain_friendly, restrictions, listed):
    if not diet_ok(diet, veg_type, jain_friendly):
        return False
    return allergens_ok(restrictions, listed)


def allergens_ok(restrictions, listed):
    if not isinstance(restrictions, (set, frozenset, list, tuple)):
        return False
    if listed is None:
        return not restrictions
    if not isinstance(listed, (set, frozenset, list, tuple)):
        return False
    try:
        blocked = set(map(normalize, restrictions))
        return blocked.isdisjoint(set(map(normalize, listed)))
    except (TypeError, ValueError):
        return False


def intersection(*diets):
    """Permission sets nest from narrowest to broadest."""
    order = ("jain", "veg", "eggetarian", "nonveg")
    return min((d for d in diets if d is not None), key=order.index, default=None)


def ceiling(*amounts):
    return min((x for x in amounts if x is not None), default=None)
