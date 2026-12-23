"""Bounded LangGraph planner. Private transport and approval data stay outside graph state."""

import json
import re
from time import monotonic
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from ..db import settings
from . import model
from .client import MODEL, PRIVATE, WRITES, Stop
from .events import LABELS
from .language import consent, evidence, language, line
from .policy import authorize, match, relaxation, restrictions, validate_local_edit


class State(TypedDict):
    next_step: str


def amount(paise):
    return f"₹{paise / 100:g}"


def cart_text(cart):
    lines = ", ".join(f"{i['quantity']} × {i['name']}" for i in cart["items"])
    if not lines:
        return "Your cart is empty."
    if not cart["valid"]:
        affected = ", ".join(
            i["name"]
            for i in cart["items"]
            if i["item_id"] in cart["affected_item_ids"]
        )
        return f"Please review {affected or lines}. Issues include {', '.join(cart['reasons'])}. Shall I find compatible replacements?"
    return f"{lines}. Total {amount(cart['total_paise'])}."


def compact(cart):
    return {
        k: cart[k]
        for k in (
            "cart_id",
            "version",
            "constraints",
            "effective_diet",
            "effective_allergens",
            "effective_budget_paise",
            "total_paise",
            "valid",
            "reasons",
        )
    } | {
        "items": [
            {k: i[k] for k in ("name", "item_id", "dish_id", "quantity")}
            for i in cart["items"]
        ]
    }


def choices(name, data):
    if name == "search_restaurants":
        pairs = data["items"]
    elif name == "get_dish":
        pairs = [data]
    else:
        pairs = [{"restaurant": data["restaurant"], "dish": d} for d in data["items"]]
    return [
        {
            "restaurant_id": p["restaurant"]["id"],
            "restaurant": p["restaurant"]["name"],
            "dish_id": d["id"],
            "name": d["name"],
            "price_paise": d["price"]["unit_paise"],
            "eta_minutes": d["delivery"]["eta_minutes"],
            "rating": d["rating"],
            "spice": d["spice_level"],
            "diet": d["veg_type"],
            "allergens": d["allergens"],
            "allergens_known": d["allergens_known"],
            "jain_friendly": d["jain_friendly"],
            "recommendation_reason": p.get("recommendation_reason"),
        }
        for p in pairs
        for d in [p["dish"]]
        if d["eligible"]
    ][:5]


class Agent:
    async def emit(self, kind, **data):
        if self.publish:
            await self.publish(kind, data)

    publish = None

    def __init__(self, commerce, text, turn, history, memory, metrics):
        self.commerce = commerce
        self.original = text
        self.language = language(text)
        self.text = evidence(text)
        self.turn = turn
        self.history = history
        self.memory = memory.copy()
        self.metrics = metrics
        self.seen = set()
        self.reads = set()
        self.cart = None
        self.answer = ""
        self.approval = None
        self.status = "completed"
        self.code = None
        self.proposal = None
        self.patch = {}
        self.actions = []
        self.recommendations = []

    async def call(self, name, **args):
        trace = self.metrics["tool_trace"]
        if len(trace) >= settings.genie_max_tool_calls:
            raise Stop("tool_limit")
        event = {
            "tool": name,
            "label": LABELS[name],
            "outcome": "unknown",
        }
        trace.append(event)
        await self.emit("tool.started", tool=name, label=event["label"])
        start = monotonic()
        try:
            result = await self.commerce.call(name, args)
        except Exception:
            await self.emit(
                "tool.failed",
                tool=name,
                label=event["label"],
                duration_ms=round((monotonic() - start) * 1000, 2),
            )
            raise
        event["duration_ms"] = round((monotonic() - start) * 1000, 2)
        await self.emit(
            "tool.failed" if "error" in result else "tool.completed",
            tool=name,
            label=event["label"],
            duration_ms=event["duration_ms"],
        )
        if name in (WRITES | {"reorder_last"}) and "error" not in result:
            await self.emit("cart.updated", version=result["version"])
        event["outcome"] = result["outcome"]
        if "error" in result:
            code = result["error"]["code"]
            event["error_code"] = code
            if code == "cart_version_conflict" and name != "view_cart":
                self.cart = await self.call("view_cart")
            raise Stop(code, result["error"].get("supported_cuisines", []))
        return result

    async def prepare(self, state):
        self.cart = await self.call("view_cart")
        if self.memory.get("cart_id") != self.cart["cart_id"]:
            self.memory.pop("choices", None)
        if self.text.casefold() == "review my basket for checkout":
            self.proposal = ("preview_order", {})
            return {"next_step": "execute"}
        if match(
            r"^(?:order preview dikhao|basket review karo|ऑर्डर की समीक्षा करो)\s*[.!?।]*$",
            self.original,
        ):
            await self.preview()
            return {"next_step": "finish"}
        command = re.fullmatch(
            r"/(preview|cart|add D[0-9]{4}(?: [1-9][0-9]?)?)", self.text
        )
        if command:
            parts = self.text.split()
            self.proposal = (
                "view_cart" if parts[0] == "/cart" else "preview_order",
                {},
            )
            if parts[0] == "/add":
                self.proposal = (
                    "add_to_cart",
                    {
                        "dish_id": parts[1],
                        "quantity": int(parts[2]) if len(parts) > 2 else 1,
                    },
                )
            return {"next_step": "execute"}
        if consent(self.original) or self.text.lower().strip(" .!?") in {
            "yes",
            "approve",
            "no",
            "confirmed",
            "place it",
        }:
            self.answer = self.saying(
                "decision",
                "Use the decision buttons on the exact preview. Request a new preview if needed.",
            )
            self.status = "clarification"
            return {"next_step": "finish"}
        if match(
            r"^\s*(?:order something|something nice|order food)[.!? ]*$", self.text
        ):
            self.answer = model.QUESTIONS["WHICH_FOOD"]
            self.status = "clarification"
            return {"next_step": "finish"}
        if len(self.cart["items"]) != 1 and match(
            r"^(make it (?:\d+|one|two|three|four|five|six|seven|eight|nine|ten)|remove that|double it)\b",
            self.text,
        ):
            raise Stop("ambiguous_item")
        self.patch = restrictions(self.text, self.cart)
        if change := relaxation(self.patch, self.cart):
            self.approval = ("preference", change)
            self.answer = f"Change {change['field']} from {change['previous']} to {change['proposed']} for this cart? Your saved ceiling still applies."
            return {"next_step": "finish"}
        if self.patch:
            await self.mutate("update_cart_constraints", self.patch)
            if self.cart["items"] and not self.cart["valid"]:
                return {"next_step": "finish"}
        if self.language != "en":
            if match(
                r"^(?:mera |मेरा )?(?:budget \d+(?: hai| है)?)\s*[.!?।]*$", self.text
            ):
                self.answer = line("saved", self.language)
                return {"next_step": "finish"}
            if quantity := match(
                r"^make it (\d+)(?: from (\d+))?\s*[.!?।]*$", self.text
            ):
                if len(self.cart["items"]) != 1:
                    raise Stop("ambiguous_item")
                item = self.cart["items"][0]
                if quantity[2] and int(quantity[2]) != item["quantity"]:
                    raise Stop("ambiguous_item")
                if not 1 <= int(quantity[1]) <= 20:
                    raise Stop("intent_required")
                self.proposal = (
                    "update_cart_item",
                    {
                        "item_id": item["item_id"],
                        "quantity": int(quantity[1]),
                    },
                )
                return {"next_step": "execute"}
            if match(r"^(?:track|cancel) order\s*[.!?।]*$", self.text):
                data = await self.call("list_orders", page_size=5)
                self.memory["orders"] = [
                    {
                        key: row["fulfilment"][key]
                        for key in ("order_id", "reference", "status")
                    }
                    for row in data["items"]
                ]
                if len(data["items"]) != 1:
                    self.answer = line("which_order", self.language)
                    self.status = "clarification"
                    return {"next_step": "finish"}
                order = data["items"][0]["fulfilment"]
                self.proposal = (
                    "cancel_order" if self.text.startswith("cancel") else "track_order",
                    {"order_id": order["order_id"]},
                )
                return {"next_step": "execute"}
            if match(
                r"^(?:bhai\s+)?(?:(?:under|within) \d+\s+)?(?:kuch |कुछ )?"
                r"spicy\s+(?:(?:veg|vegetarian|jain)\s+)?(?:khana|food|खाना)"
                r"(?:\s+(?:chahiye|चाहिए))?\s*[.!?।]*$",
                self.text,
            ):
                filters = {"min_spice": 3, "page_size": 5}
                strict = match(r"\bunder (\d+)\b", self.text)
                if strict and int(strict[1]) > 1:
                    filters["max_total"] = int(strict[1]) - 1
                data = await self.call("search_restaurants", **filters)
                self.show_choices(
                    data,
                    line("choices", self.language),
                    line("no_choices", self.language),
                )
                return {"next_step": "finish"}
        if await self.history_or_grounded_request():
            return {"next_step": "finish"}
        if not settings.groq_api_key.get_secret_value():
            raise Stop("model_unavailable")
        return {"next_step": "plan"}

    def saying(self, key, english, **values):
        return english if self.language == "en" else line(key, self.language, **values)

    async def preview(self):
        preview = await self.call(
            "preview_order", expected_version=self.cart["version"]
        )
        self.approval = ("purchase", preview)
        total = amount(preview["total_paise"])
        self.answer = self.saying(
            "preview",
            f"Review the order for {total} and explicitly approve or reject it.",
            total=total,
        )

    async def history_or_grounded_request(self):
        text = self.text.strip().rstrip(".!?")
        if self.language != "en":
            text = re.split(r",\s*without\b", text, maxsplit=1)[0]
        usual = match(r"^(?:please )?(?:reorder|order) my usual (.{2,120})$", text)
        if usual or match(
            r"^(?:please )?(?:reorder (?:my )?last (?:meal|order)|order the same thing as last time)$",
            text,
        ):
            command = {"expected_cart_id": self.cart["cart_id"]}
            if usual:
                command["dish_name"] = usual[1]
            await self.mutate("reorder_last", command)
            preview = await self.call(
                "preview_order", expected_version=self.cart["version"]
            )
            self.approval = ("purchase", preview)
            scope = "usual dish" if usual else "latest delivered meal"
            self.answer = f"I copied your {scope} to the basket. Review the current total of {amount(preview['total_paise'])} before approving."
            return True
        if match(r"^(?:show|list) (?:me )?my (?:previous|past|recent) orders$", text):
            data = await self.call("list_orders", page_size=5)
            self.answer = (
                "Previous orders: "
                + ", ".join(
                    row["fulfilment"]["reference"]
                    + " ("
                    + row["fulfilment"]["status"]
                    + ")"
                    for row in data["items"]
                )
                if data["items"]
                else "No previous orders found."
            )
            return True
        if match(
            r"^(?:what should i eat (?:today|now)|recommend something i might like|find my usual meal|suggest something similar to my last order|what do i normally order|recommend food for me)$",
            text,
        ):
            data = await self.call("search_restaurants", personalized=True, page_size=5)
            self.show_choices(
                data,
                "Here are eligible options in your city.",
                "No compatible matches within your current limits.",
            )
            return True
        # Named-venue resolution never substitutes another restaurant for an order.
        if venue := match(
            r"^(?:please )?(?:order|get food|show food) from (.{1,120}?)(?:,.*)?$", text
        ):
            result = await self.call("search_restaurants", venue_name=venue[1].strip())
            state = result["venue_resolution"]
            if state == "missing":
                self.answer = "No compatible matches. I couldn't find that restaurant in the catalogue for your city. Would you like options from other restaurants?"
            elif state == "ambiguous":
                self.status = "clarification"
                self.answer = "Which exact restaurant name should I use?"
            elif state == "closed":
                self.answer = "That restaurant is currently closed. Would you like options from open restaurants?"
            else:
                self.show_choices(
                    result,
                    "Here are compatible dishes at that restaurant. Which would you like?",
                    "No compatible matches at that restaurant.",
                )
            return True
        if self.cart["effective_allergens"]:
            named = match(
                r"^(?:i want|i'd like|order|give me) (.{2,120}?)(?: please)?$", text
            ) or match(r"^(.{2,120}?) please$", text)
            if named:
                result = await self.call(
                    "search_restaurants", dish_name=named[1], page_size=5
                )
                if (
                    result["dish_conflict"]
                    or result["dish_metadata_unknown"]
                    or result["dish_missing_in_city"]
                ):
                    excluded = ", ".join(result["dish_conflict"])
                    explanation = (
                        f"The matching dishes list allergens you exclude ({excluded})."
                        if excluded
                        else "I couldn't find that dish in the catalogue for your city."
                        if result["dish_missing_in_city"]
                        else "I can't verify the allergen information for the requested dish."
                    )
                    self.show_choices(
                        result,
                        self.saying(
                            "choices",
                            explanation
                            + " Here are compatible alternatives under your current restrictions.",
                        ),
                        self.saying(
                            "no_choices",
                            explanation
                            + " I found no compatible alternatives under your current restrictions.",
                        ),
                    )
                    return True
        return False

    def show_choices(self, data, message, empty):
        self.recommendations = choices("search_restaurants", data)
        # Ranked purchase signals stay out of persistent model reference context.
        self.memory["choices"] = [
            {key: value for key, value in row.items() if key != "recommendation_reason"}
            for row in self.recommendations
        ]
        self.answer = message if self.recommendations else empty

    async def plan(self, state):
        if self.metrics["model_calls"] >= settings.genie_max_model_calls:
            raise Stop("model_limit")
        self.metrics["model_calls"] += 1
        context = {
            "request": self.original,
            "history": self.history,
            "current_cart": compact(self.cart),
            "references": self.memory,
            "executed": self.actions,
            "last_result": self.answer[:700],
        }
        if self.language != "en":
            context["explicit_language_evidence"] = self.text
        while (
            len(json.dumps(context).encode()) > settings.genie_max_history_tokens
            and context["history"]
        ):
            context["history"] = context["history"][1:]
        await self.emit("model.started")
        start = monotonic()
        try:
            self.proposal = await model.propose(
                context, self.commerce.definitions, self.metrics
            )
        finally:
            elapsed = round((monotonic() - start) * 1000, 2)
            self.metrics["provider_ms"] = self.metrics.get("provider_ms", 0) + elapsed
            await self.emit("model.finished", duration_ms=elapsed)
        name, _ = self.proposal
        if name in model.QUESTIONS or name == "DONE":
            if name != "DONE" or not self.answer:
                self.answer = model.QUESTIONS.get(name, model.QUESTIONS["WHICH_FOOD"])
                self.status = "clarification"
            return {"next_step": "finish"}
        return {"next_step": "execute"}

    async def mutate(self, name, args):
        key = f"{self.turn}.{len(self.actions)}"
        self.cart = await self.call(
            name, **args, expected_version=self.cart["version"], idempotency_key=key
        )
        self.actions.append(name)
        self.answer = cart_text(self.cart)

    async def discover(self, name, args):
        explicit = match(
            r"^(?:find|show(?: me)?|recommend|i want) ([\w -]{2,48}) cuisine[.!? ]*$",
            self.text,
        )
        if explicit:
            if match(r"\b(?:or|and)\b", explicit[1]):
                raise Stop("ambiguous_cuisine")
            args = args | {"cuisine": explicit[1].strip()}
        try:
            return await self.call(name, **args)
        except Stop as exc:
            if exc.code != "unknown_cuisine":
                raise
            proposed = args.get("cuisine", "")
            if proposed and match(
                r"(?<!\w)" + re.escape(proposed) + r"(?!\w)", self.text
            ):
                raise Stop("unavailable_cuisine") from None
            grounded = [
                cuisine
                for cuisine in exc.cuisines
                if isinstance(cuisine, str)
                and match(r"(?<!\w)" + re.escape(cuisine) + r"(?!\w)", self.text)
            ]
            if len(grounded) != 1:
                raise Stop("ambiguous_cuisine") from None
            # Retry this read once. Other structured filters remain exactly as proposed.
            return await self.call(name, **(args | {"cuisine": grounded[0]}))

    async def execute(self, state):
        name, args = self.proposal
        if name not in MODEL:
            raise Stop("forbidden_tool")
        if set(args) & PRIVATE or not set(args) <= set(
            self.commerce.schemas[name]["properties"]
        ):
            raise Stop("invalid_arguments")
        self.commerce.validate(name, args)
        signature = (name, json.dumps(args, sort_keys=True))
        if name in {
            "search_restaurants",
            "get_menu",
            "get_dish",
            "view_cart",
            "list_orders",
            "track_order",
        }:
            read = (signature, self.cart["version"])
            if read in self.reads:
                raise Stop("ambiguous_item")
            self.reads.add(read)
        elif signature in self.seen:
            raise Stop("repeated_call")
        self.seen.add(signature)
        known = (
            {d["dish_id"] for d in self.memory.get("choices", [])}
            | {i["dish_id"] for i in self.cart["items"]}
            | set(re.findall(r"\bD\d{4}\b", self.text))
        )
        authorize(name, args, self.text, self.cart, known)
        if self.language != "en":
            validate_local_edit(
                name, args, self.text, self.cart, self.memory.get("choices", [])
            )
        if name == "update_cart_constraints":
            if args != self.patch or not self.patch:
                raise Stop("ungrounded_constraint")
            # The controller already applied this exact user instruction.
            return {"next_step": "plan"}
        if name in WRITES:
            if (
                name == "add_to_cart"
                and not match(r"\b(add|order|get me|put|take|buy)\b", self.text)
                and not self.cart["items"]
            ):
                raise Stop("intent_required")
            if name == "add_to_cart":
                args.setdefault("quantity", 1)
                if any(
                    n == "add_to_cart"
                    and json.loads(a).get("dish_id") == args.get("dish_id")
                    and a != signature[1]
                    for n, a in self.seen
                ):
                    raise Stop("repeated_call")
            await self.mutate(name, args)
            if not self.text.startswith("/") and match(
                r"\b(and|then|checkout|preview)\b", self.text
            ):
                return {"next_step": "plan"}
            if self.language != "en" and self.cart["valid"]:
                self.answer = line("updated", self.language)
        elif name == "preview_order":
            await self.preview()
        elif name == "clear_cart":
            self.approval = ("clear", self.cart)
            self.answer = (
                "Clear every item in this cart? Order restrictions will remain."
            )
        elif name in {"track_order", "cancel_order"}:
            order = await self.call("track_order", order_id=args.get("order_id"))
            self.memory["orders"] = [
                {k: order[k] for k in ("order_id", "reference", "status")}
            ]
            self.answer = f"{order['reference']} is {order['status']}. Original ETA about {order['original_eta_minutes']} min."
            if order["remaining_wall_seconds"] is not None:
                self.answer += f" About {order['remaining_wall_seconds']} seconds left in this simulation."
            self.answer = self.saying("tracking", self.answer, status=order["status"])
            if name == "cancel_order":
                if not order["can_cancel"]:
                    raise Stop("cancellation_closed")
                self.approval = ("cancel", self.memory["orders"][0])
                self.answer += " " + self.saying("cancel", "Cancel this order?")
        elif name == "view_cart":
            self.answer = cart_text(self.cart)
        elif name == "list_orders":
            data = await self.call(name, **args)
            orders = [
                {k: i["fulfilment"][k] for k in ("order_id", "reference", "status")}
                for i in data["items"][:5]
            ]
            self.memory["orders"] = orders
            self.answer = (
                ", ".join(f"{i['reference']} is {i['status']}" for i in orders)
                or "No orders found."
            )
            if orders and match(r"\b(track|cancel)\b", self.text):
                self.actions.append(name)
                return {"next_step": "plan"}
        else:
            if set(args) & {"exclude_allergens", "diet", "jain_friendly"}:
                tags = set(args.get("exclude_allergens") or [])
                if (
                    not tags <= set(self.cart["effective_allergens"])
                    or (
                        args.get("diet") and args["diet"] != self.cart["effective_diet"]
                    )
                    or (
                        args.get("jain_friendly")
                        and self.cart["effective_diet"] != "jain"
                    )
                ):
                    raise Stop("unknown_restriction")
            if name == "search_restaurants" and str(args.get("q", "")).lower() in {
                "breakfast",
                "lunch",
                "dinner",
                "food",
                "meal",
                "snack",
                "something",
            }:
                args.pop("q")
            # Search prices are inclusive whole INR. Respect strict language
            # without changing the saved profile or relaxing any smaller cap.
            strict = match(
                r"(?<!spice )(?<!spice level )\b(?:under|below)\s*(?:₹|rs\.?|inr)?\s*(\d+)\b(?!\s*(?:min|hour|km))",
                self.text,
            )
            if strict and name != "get_dish" and int(strict[1]) > 1:
                args["max_total"] = min(
                    int(strict[1]) - 1, args.get("max_total") or int(strict[1])
                )
            data = await self.discover(name, args)
            rows = choices(name, data)
            self.memory["choices"] = rows
            self.answer = f"No compatible matches within {amount(self.cart['effective_budget_paise'])} and your dietary, allergy and availability limits. Would you like a different cuisine or to review the price and ETA limits?"
            if rows:
                self.answer = "\n".join(
                    f"{n}. {d['name']} ({d['dish_id']}) at {d['restaurant']} · {amount(d['price_paise'])} · {d['rating']}/5 · about {d['eta_minutes']} min"
                    for n, d in enumerate(rows, 1)
                )
                if match(r"\bbest\b", self.text):
                    self.answer = (
                        f"First by {args.get('sort', 'rating')} among eligible matches. "
                        + self.answer.splitlines()[0]
                    )
                    self.memory["choices"] = rows[:1]
                self.recommendations = self.memory["choices"]
                if self.language != "en":
                    self.answer = line("choices", self.language) + "\n" + self.answer
                self.actions.append(name)
                if match(
                    r"\b(add|order|swap|replace|get me|put|instead|buy)\b"
                    if name == "get_menu"
                    else r"\b(add|order|swap|replace|get me|put|instead|buy|menu)\b",
                    self.text,
                ):
                    return {"next_step": "plan"}
            elif self.language != "en":
                self.answer = line("no_choices", self.language)
        return {"next_step": "finish"}

    async def run(self):
        builder = StateGraph(State)
        builder.add_node("prepare", self.prepare)
        builder.add_node("plan", self.plan)
        builder.add_node("execute", self.execute)
        builder.add_edge(START, "prepare")
        for node in ("prepare", "plan", "execute"):
            builder.add_conditional_edges(
                node,
                lambda s: s["next_step"],
                {"finish": END, "plan": "plan", "execute": "execute"},
            )
        with tracing_context(enabled=False):
            await builder.compile().ainvoke(
                {"next_step": "prepare"},
                {"recursion_limit": 2 * settings.genie_max_model_calls + 6},
            )
