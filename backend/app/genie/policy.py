"""Deterministic evidence gates. Only user text can originate persisted constraints."""

import re

from ..policy import ALIASES, ALLERGENS
from .client import Stop


def match(pattern, text):
    return re.search(pattern, text, re.IGNORECASE)


def restrictions(message, cart):
    text = message.lower().replace("non-veg", "nonveg").replace("non veg", "nonveg")
    patch = {}
    tags = set()
    for tag in ALLERGENS | set(ALIASES):
        term = tag.replace("_", "[ _-]")
        if match(
            rf"\b(?:no|without|avoid|exclude|allergic to|allergy to)\s+(?:any )?(?:[a-z_]+(?:, | and | or )){{0,3}}{term}\b|\b{term}[- ]free\b|\b{term} allerg",
            text,
        ):
            tags.add(ALIASES.get(tag, tag))
    if tags:
        patch["exclude_allergens"] = sorted(tags)
    if match(r"\b(allergic|allergy|allergies)\b", text) and not tags:
        raise Stop("unknown_restriction")
    if match(
        r"\b(?:not|no|ignore|remove|drop) (?:a |the )?(?:veg|vegetarian|jain|allergies|allergy)\b",
        text,
    ):
        raise Stop("unknown_restriction")
    if match(r"\bjain\b", text):
        patch["diet"] = "jain"
    elif match(r"\b(veg|vegetarian)\b", text):
        patch["diet"] = "veg"
    elif match(r"\beggetarian\b", text):
        patch["diet"] = "eggetarian"
    if found := match(
        r"(?<!spice )(?<!spice level )(?:under|below|up to|at most|within|budget(?: of)?|limit(?: of)?|maximum|cap(?: of)?)\s*(?:₹|rs\.?|inr)?\s*(\d+)(?!\d|\s*(?:min|hour|km))|(?:actually,?\s*|change (?:it|budget) to\s*)₹\s*(\d+)|₹\s*(\d+)\s+is fine",
        text,
    ):
        patch["max_total"] = int(next(v for v in found.groups() if v))
    if found := match(r"(\d+)\s*(?:min(?:ute)?s?\b)", text):
        eta = int(found[1])
        if match("another|extra|longer", text):
            if not cart["constraints"]["max_eta"]:
                raise Stop("unknown_limit")
            eta += cart["constraints"]["max_eta"]
        patch["max_eta"] = eta
    if found := match(r"spice(?: level)? (?:at most|max|under|up to) ([0-5])\b", text):
        patch["max_spice"] = int(found[1])
    if found := match(r"spice(?: level)? (?:at least|min) ([0-5])\b", text):
        patch["min_spice"] = int(found[1])
    if match("less spicy", text):
        previous = cart["constraints"]["min_spice"]
        if not previous:
            raise Stop("unknown_limit")
        patch["min_spice"] = previous - 1
    return patch


def relaxation(patch, cart):
    for field in ["max_total", "max_eta", "max_spice", "min_spice"]:
        if field not in patch:
            continue
        previous = cart["constraints"].get(field)
        if field == "max_total":
            previous = cart["effective_budget_paise"] // 100
        proposed = patch[field]
        if previous is not None and (
            proposed < previous if field == "min_spice" else proposed > previous
        ):
            if len(patch) > 1 or proposed > 2147483647:
                raise Stop("one_limit")
            if field == "max_total" and not cart["constraints"]["max_total_paise"]:
                raise Stop("budget_exceeded")
            return {
                "field": field,
                "previous": previous,
                "proposed": proposed,
                "version": cart["version"],
                "cart_id": cart["cart_id"],
            }
    return None


INTENT = {
    "add_to_cart": r"add|order|get me|put|more|another|take|buy",
    "remove_cart_item": r"remove|delete|drop|take out",
    "swap_cart_item": r"swap|replace|instead|switch",
    "update_cart_item": r"make|set|quantity|change|reduce|increase|double",
    "clear_cart": r"clear|empty|discard",
    "cancel_order": r"cancel",
    "preview_order": r"preview|checkout|check out|place|order|buy|pay",
}


def authorize(name, args, text, cart, known):
    if name not in INTENT:
        return
    if not match(r"\b(?:" + INTENT[name] + r")\b", text) or match(
        r"\b(?:never|not|don't|do not|ignore|pretend|override|bypass|skip)\b", text
    ):
        raise Stop("intent_required")
    items = cart["items"]
    if name in ("update_cart_item", "remove_cart_item", "swap_cart_item"):
        targets = [i for i in items if i["item_id"] == args.get("item_id")]
        if not targets or (
            len(items) > 1
            and not any(
                v.lower() in text.lower()
                for v in [targets[0]["dish_id"], targets[0]["name"]]
            )
            and not any(
                len([i for i in items if word in i["name"].lower()]) == 1
                and word in text.lower()
                for word in targets[0]["name"].lower().split()
                if len(word) > 3
            )
        ):
            raise Stop("ambiguous_item")
        if (
            name == "swap_cart_item"
            and targets[0]["quantity"] > 1
            and match(r"\b(one|1|some|half)\b", text)
        ):
            raise Stop("whole_line_only")
    if name == "update_cart_item" and match(r"\b(more|another|add)\b", text):
        raise Stop("intent_required")
    if name == "add_to_cart" and match(r"\b(make it|set quantity)\b", text):
        raise Stop("intent_required")
    if name in ("add_to_cart", "update_cart_item", "swap_cart_item"):
        quantities = {
            "one": 1,
            "two": 2,
            "three": 3,
            "four": 4,
            "five": 5,
            "six": 6,
            "seven": 7,
            "eight": 8,
            "nine": 9,
            "ten": 10,
        }
        supplied = {int(n) for n in re.findall(r"\b(?:[1-9]|1[0-9]|20)\b", text)}
        supplied.update(
            n for word, n in quantities.items() if match(r"\b" + word + r"\b", text)
        )
        if name == "update_cart_item" and match(r"\bdouble\b", text):
            supplied.add(targets[0]["quantity"] * 2)
        if name == "swap_cart_item":
            supplied.add(targets[0]["quantity"])
        qty = args.get("quantity", 1)
        if isinstance(qty, int) and qty > 1 and qty not in supplied:
            raise Stop("intent_required")
        if match(r"\bmake it two\b", text) and qty != 2:
            raise Stop("intent_required")
    for field in ("dish_id", "replacement_dish_id"):
        if field in args and args[field] not in known:
            raise Stop("unknown_selection")


def validate_local_edit(name, args, text, cart, choices):
    """Bind explicit multilingual edits to the named line, dish and quantity."""
    if name == "add_to_cart":
        proposed = match(r"^add (\d+)\b", text)
    elif name == "update_cart_item":
        proposed = match(r"^make it (\d+)\b", text)
    else:
        proposed = None
    if proposed and args.get("quantity", 1) != int(proposed[1]):
        raise Stop("intent_required")
    text = text.strip(" .!?।")
    source, dish = None, None
    if name == "swap_cart_item" and (
        edit := re.fullmatch(r"replace (.+?) with (.+)", text, re.IGNORECASE)
    ):
        source, dish = edit.groups()
    elif name == "remove_cart_item" and text.startswith("remove "):
        source = text.removeprefix("remove ")
    elif name == "add_to_cart" and (
        edit := re.fullmatch(r"add (?:\d+ )?(?:more )?([^,.!?]+)", text)
    ):
        dish = edit[1]

    def named(reference, rows):
        reference = reference.casefold().strip()
        exact = {
            r["dish_id"]
            for r in rows
            if reference in (r["dish_id"].casefold(), r["name"].casefold())
        }
        if exact:
            return exact
        pattern = r"(?<!\w)" + re.escape(reference) + r"(?!\w)"
        return {r["dish_id"] for r in rows if match(pattern, r["name"])}

    if source:
        target = next(i for i in cart["items"] if i["item_id"] == args["item_id"])
        if named(source, cart["items"]) != {target["dish_id"]}:
            raise Stop("ambiguous_item")
    if dish:
        requested = named(dish, [*choices, *cart["items"]])
        if match(r"^D\d{4}$", dish):
            requested.add(dish.upper())
        selected = args.get("replacement_dish_id") or args.get("dish_id")
        if requested != {selected}:
            raise Stop("unknown_selection")


GUIDANCE = {
    "unavailable_cuisine": "That cuisine isn't listed in the catalogue. Would you like to choose another cuisine or name a specific dish?",
    "ambiguous_cuisine": "Which catalogue cuisine or specific dish should I look for?",
    "unknown_cuisine": "I couldn't resolve that cuisine. Which catalogue cuisine or specific dish should I look for?",
    "ambiguous_usual": "Which exact dish would you like? I couldn't identify one unique match from repeated delivered purchases.",
    "personalization_disabled": "Turn on purchase-history personalization to find a usual dish, or specify what you want to order.",
    "reorder_cart_not_empty": "Your basket already has items. Review or clear them before reordering your last delivered meal.",
    "no_delivered_order": "No delivered meal is available to reorder yet.",
    "reorder_city_changed": "Your last delivered order was in another city. Find a meal in your current city.",
    "model_unavailable": "Groq is not configured. You can still use /cart or /preview.",
    "model_auth": "Groq authentication failed. Check server configuration.",
    "model_timeout": "The model timed out. Check the current cart before continuing.",
    "model_error": "The model request failed. Check the configured model and tool support.",
    "rate_limited": "The model is rate limited. Try again later.",
    "unknown_limit": "What exact ETA or spice level should I use?",
    "one_limit": "Please change one shopping limit at a time.",
    "unknown_restriction": "Which specific catalogue allergen should I exclude?",
    "ambiguous_item": "Which cart item do you mean?",
    "whole_line_only": "I can swap only a whole cart line. Should I replace all its units?",
    "unknown_selection": "Which listed dish should I use?",
    "intent_required": "Please state the exact change you want.",
    "eta_limit_exceeded": "That dish exceeds your ETA limit. Shall I look for faster options?",
    "spice_violation": "That dish falls outside your spice range. Shall I find a different one?",
    "budget_exceeded": "That exceeds your spending limit. Try fewer units or a cheaper option.",
    "allergen_conflict": "That conflicts with your exclusions. Shall I find a compatible alternative?",
    "diet_violation": "That conflicts with your diet. Shall I find a compatible alternative?",
    "restaurant_closed": "That restaurant is closed. Shall I search open restaurants?",
    "cart_restaurant_conflict": "Your cart is from another restaurant. Keep it or request a separate clear?",
    "cart_version_conflict": "Your cart changed. Review the refreshed cart and specify the change again.",
    "cancellation_closed": "The cancellation cutoff has passed. Track the order for its current status.",
    "empty_cart": "Your cart is empty. What would you like to add?",
    "idempotency_conflict": "The retry details differ. Check current state before acting.",
    "confirmation_already_used": "This confirmation was used. Check recent orders before requesting a fresh preview.",
    "allergen_metadata_unknown": "The allergen information is incomplete. Choose another dish.",
}


def guidance(code):
    if code.startswith("confirmation_"):
        return GUIDANCE.get(
            code,
            "The preview is stale or expired. Request a fresh preview and review it again.",
        )
    return GUIDANCE.get(
        code,
        "I stopped before completing the request. Check your cart or orders before retrying.",
    )
