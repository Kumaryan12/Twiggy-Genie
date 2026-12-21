ALLERGENS = frozenset(
    {"dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish"}
)
ALIASES = {"peanuts": "peanut", "tree_nuts": "tree_nut", "eggs": "egg"}


def normalize(value: str) -> str:
    key = "_".join(value.strip().lower().replace("-", " ").split())
    key = ALIASES.get(key, key)
    if key not in ALLERGENS:
        raise ValueError("unsupported allergen")
    return key


def diet_ok(diet: str, veg_type: str, jain_friendly: bool) -> bool:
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
    if not restrictions:
        return True
    if listed is None:
        return False
    return set(map(normalize, restrictions)).isdisjoint(map(normalize, listed))
