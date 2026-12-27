"""Bounded MCP orchestration. The model proposes intent, never executable commands."""

import re
from collections.abc import Callable
from time import perf_counter

from mcp import Client
from pydantic import BaseModel

from app.agent.consent import ConsentRules, classify
from app.agent.intent import (
    Intent,
    explicit_limits,
    ingredient_request,
    meal_search,
    normalize_request,
    redact,
    spoken_quantity,
)
from app.agent.state import ChatState, Choice, MessageInput, Pending
from app.core.errors import ApiError, ErrorEnvelope
from app.db.catalog import Document
from app.domain.constraints import (
    CANONICAL_ALLERGENS,
    IntentContract,
    normalize_allergies,
    stricter_diet,
)
from app.domain.rules import AllergenRules, CatalogRules
from app.llm.router import Router
from app.mcp.schemas import (
    AddInput,
    CancelInput,
    ConstraintsInput,
    EmptyInput,
    MenuInput,
    MenuOutput,
    OrderResult,
    PlaceInput,
    PreviewInput,
    SearchInput,
    SearchOutput,
    TrackingResult,
    TrackInput,
)
from app.services.accounts import Account
from app.services.commerce import CommerceService
from app.services.commerce_models import CartView, Preview
from app.services.preferences import Preferences, Reorder

type Emit = Callable[[str, Document], None]

QUESTIONS = {
    "food": "What kind of food would you like?",
    "item": "Which dish do you mean?",
    "quantity": "How many portions would you like?",
    "restaurant": "Which restaurant did you mean?",
}


def _matches(value: str, choice: Choice) -> bool:
    term = value.casefold()
    return term == choice.id.casefold() or term in choice.name.casefold()


def _options(items: list[Choice]) -> list[Document]:
    return [item.model_dump() for item in items[:3]]


class Turn:
    def __init__(
        self,
        client: Client,
        router: Router,
        commerce: CommerceService,
        account: Account,
        state: ChatState,
        consent: ConsentRules,
        rules: CatalogRules,
        allergens: AllergenRules,
        emit: Emit,
        usage: Document,
        request_id: str,
    ):
        self.client, self.router, self.account, self.state = client, router, account, state
        self.consent, self.rules, self.allergens = consent, rules, allergens
        self.emit, self.usage, self.request_id = emit, usage, request_id
        self.cart: CartView
        self.commerce = commerce
        self.preferences = Preferences(commerce)

    async def call[Output: BaseModel](
        self, name: str, args: BaseModel, output: type[Output]
    ) -> Output:
        if self.usage["tool_calls"] >= self.router.settings.chat_max_tools:
            raise ApiError(409, "TOOL_LIMIT", "Please narrow your request to one action.")
        self.usage["tool_calls"] += 1
        payload = args.model_dump(mode="json", exclude_none=True, exclude_defaults=True)
        trace = {
            key: value
            for key, value in payload.items()
            if key in {"dish_id", "restaurant_id", "quantity", "mode", "replace_dish_id"}
        }
        self.emit("tool_start", {"name": name, "args_redacted": trace})
        start = perf_counter()
        summary, ok = "Tool unavailable", False
        try:
            result = await self.client.call_tool(name, payload)
            if result.is_error:
                error = ErrorEnvelope.model_validate(result.structured_content).error
                summary = error.code
                self.emit("blocked", {"rule": error.code, "detail": error.message})
                raise ApiError(409, error.code, error.message, details=error.details)
            parsed = output.model_validate(result.structured_content)
            ok = True
            summary = {
                "view_cart": "Read cart",
                "search_restaurants": "Checked available dishes",
                "get_menu": "Checked menu",
                "add_to_cart": "Updated cart",
                "preview_order": "Prepared checkout preview",
                "place_order": "Order placed",
                "track_order": "Read simulated tracking",
                "cancel_order": "Order cancelled",
            }[name]
            return parsed
        finally:
            self.emit(
                "tool_end",
                {
                    "name": name,
                    "ok": ok,
                    "summary": summary,
                    "ms": round((perf_counter() - start) * 1000),
                },
            )

    async def read_cart(self) -> None:
        self.cart = await self.call("view_cart", EmptyInput(), CartView)
        if not any(item.dish_id == self.state.last_changed_dish_id for item in self.cart.items):
            self.state.last_changed_dish_id = None

    async def clarify(self, question: str, choices: list[Choice] | None = None) -> str:
        self.state.state = "CLARIFYING"
        self.state.clarifications += 1
        if not choices and self.state.clarifications >= 2:
            result = await self.call("search_restaurants", SearchInput(limit=3), SearchOutput)
            choices = self.choices(result)[:3]
        self.state.focus = (choices or [])[:3]
        self.emit("clarify", {"question": question, "options": _options(choices or [])})
        return question

    def choices(self, result: SearchOutput) -> list[Choice]:
        return [
            Choice(
                id=dish.id,
                name=dish.name,
                price=dish.price,
                restaurant_id=row.id,
                restaurant=row.name,
            )
            for index in range(
                max((len(row.matching_dishes) for row in result.restaurants), default=0)
            )
            for row in result.restaurants
            for dish in row.matching_dishes[index : index + 1]
        ]

    async def preview(self, *, acknowledge: bool = False) -> str:
        try:
            result = await self.call(
                "preview_order",
                PreviewInput(
                    acknowledge_unverifiable=acknowledge, expected_version=self.cart.version
                ),
                Preview,
            )
        except ApiError as exc:
            if exc.code != "ACK_REQUIRED":
                raise
            self.state.state = "AWAITING_ALLERGY_ACK"
            self.state.pending = Pending(version=self.cart.version)
            receipt = (exc.details or {}).get("receipt", {})
            self.emit("allergy_warning", {"receipt": receipt})
            return "Some allergies are unverifiable. Please review and acknowledge the warning."
        self.state.pending = Pending(
            confirmation_id=result.confirmation_id,
            version=self.cart.version,
            total=result.total,
            expires_at=result.expires_at,
            high_value=result.requires_ack,
        )
        self.state.state = "AWAITING_CONFIRMATION"
        self.emit("preview", result.model_dump(mode="json", exclude={"confirmation_id"}))
        items = ", ".join(f"{item.quantity} × {item.name}" for item in result.items)
        eta = "about " if result.approximate_eta else ""
        warning = (
            " This exceeds your usual budget."
            if "OVER_DEFAULT_BUDGET" in result.receipt.warnings
            else ""
        )
        summary = f"{items}. Total ₹{result.total}, ETA {eta}{result.eta_minutes} min."
        if self.state.hinglish:
            note = " Aapke budget se zyada hai." if warning else ""
            return f"{summary}{note} Order kar doon?"
        return f"{summary}{warning} Place this order?"

    async def consent_gate(self, message: MessageInput) -> str | None:
        consent = classify(message.text, self.consent)
        pending, stage = self.state.pending, self.state.state
        self.state.pending = None
        self.state.state = "BUILDING"
        if consent.allergy_ack or message.acknowledge_unverifiable:
            if pending and stage == "AWAITING_ALLERGY_ACK":
                await self.read_cart()
                if self.cart.version != pending.version:
                    raise ApiError(409, "CART_CHANGED", "Review your updated cart first.")
                return await self.preview(acknowledge=True)
            return "Please request a new preview to review the allergy warning."
        if not consent.yes and message.acknowledged_total is None:
            return None
        if not pending or not pending.confirmation_id or pending.total is None:
            return "Please review a new cart preview before confirming."
        if pending.expires_at and pending.expires_at <= self.router.clock.now():
            raise ApiError(409, "CONFIRMATION_EXPIRED", "The preview expired. Request a new one.")
        if stage == "AWAITING_CONFIRMATION" and message.acknowledged_total is not None:
            self.state.pending, self.state.state = pending, stage
            return "Please confirm the preview first."
        if stage == "AWAITING_CONFIRMATION" and pending.high_value:
            pending.tap_required = message.input_mode == "voice"
            self.state.pending = pending
            self.state.state = "AWAITING_HIGH_VALUE_ACK"
            self.emit("high_value_ack", {"total": pending.total})
            if message.input_mode == "voice":
                return f"Tap to confirm the total of ₹{pending.total:,} separately."
            return f"Please confirm the total separately by replying yes, ₹{pending.total:,}."
        if stage == "AWAITING_CONFIRMATION" and consent.amount not in (None, pending.total):
            self.state.pending, self.state.state = pending, stage
            return f"The preview total is ₹{pending.total:,}. Would you like to confirm it?"
        if stage == "AWAITING_HIGH_VALUE_ACK":
            amount = (
                message.acknowledged_total
                if message.acknowledged_total is not None
                else consent.amount
            )
            if amount != pending.total or (
                (pending.tap_required or message.input_mode == "voice")
                and message.acknowledged_total is None
            ):
                self.state.pending, self.state.state = pending, stage
                self.emit("high_value_ack", {"total": pending.total})
                if pending.tap_required or message.input_mode == "voice":
                    return f"Tap to confirm the total of ₹{pending.total:,}."
                return f"Please approve the exact amount of ₹{pending.total:,}."
        elif stage != "AWAITING_CONFIRMATION":
            return "Please review a new cart preview."
        result = await self.call(
            "place_order",
            PlaceInput(
                confirmation_id=pending.confirmation_id,
                acknowledged_total=pending.total if pending.high_value else None,
            ),
            OrderResult,
        )
        self.state.state = "PLACED"
        self.state.tracked_order_id = result.order_id
        self.state.focus = []
        self.state.last_changed_dish_id = None
        self.emit("order_placed", result.model_dump(mode="json"))
        if self.state.hinglish:
            return (
                f"Order ho gaya. Total ₹{pending.total}. Simulated ETA: {result.eta_minutes} min."
            )
        return f"Order placed for ₹{pending.total}. Simulated ETA: {result.eta_minutes} min."

    async def extract(self, text: str) -> Intent:
        context = {
            "message": redact(text, self.account),
            "diet": self.account.diet,
            "city": self.account.city,
            "allergens": self.account.allergens,
            "budget": self.account.default_budget,
            "cart": [
                {"dish": item.name, "id": item.dish_id, "quantity": item.quantity}
                for item in self.cart.items
            ],
            "limits": self.cart.contract.model_dump(mode="json"),
            "focus": [item.model_dump() for item in self.state.focus],
            "last_changed_dish_id": self.state.last_changed_dish_id,
            "cuisine_aliases": self.rules.cuisine_aliases,
            "explicit_limits": self.explicit_constraints(text).model_dump(exclude_none=True),
            "spicy_min": self.rules.spicy_min,
        }
        try:
            return await self.router.generate(context, self.request_id, self.emit, self.usage)
        except ApiError as exc:
            if exc.code != "LLM_UNAVAILABLE":
                raise
            fallback = meal_search(
                text, self.rules.cuisine_aliases, self.explicit_constraints(text)
            )
            if not fallback and (
                ingredient := ingredient_request(text, self.rules.ingredient_aliases)
            ):
                fallback = Intent(intent="search", dish=ingredient, hinglish=True)
            if fallback is None:
                raise
            self.emit("provider", {"name": "local", "model": "meal_search", "fallback": True})
            return fallback

    def explicit_constraints(self, text: str) -> ConstraintsInput:
        explicit = explicit_limits(text)
        values = explicit.model_dump()
        if re.search(r"\b(?:vegetarian|pure veg|veg only)\b", text, re.I):
            values["diet"] = "veg"
        if re.search(r"\bjain\b", text, re.I):
            values["diet"] = "jain"
        if re.search(
            r"(?:zyada|zyaada|bahut)\s+(?:teekhi?|tikhi?|spicy)\s+nah[ia]n?"
            r"|(?:kam|low|less)\s+(?:teekhi?|tikhi?|spicy)"
            r"|(?:ज़्यादा|ज्यादा|बहुत)\s+तीख[ाी]\s+नहीं|कम\s+तीख[ाी]",
            text,
            re.I,
        ):
            values["max_spice"] = self.rules.light.max_spice
        if (
            values["max_spice"] is None
            and re.search(r"\bspicy\b", text, re.I)
            and not re.search(r"\b(?:less|not|too|low|mild|kam|no|non)[ -]+spicy\b", text, re.I)
        ):
            values["min_spice"] = self.rules.spicy_min
        for alias in sorted(
            set(self.allergens.aliases)
            | set(self.allergens.unverifiable)
            | set(CANONICAL_ALLERGENS)
        ):
            if re.search(
                rf"\b(?:no|without|avoid|allergic to)\s+{re.escape(alias)}\b"
                rf"|\b{re.escape(alias)}[\s-]+free\b",
                text,
                re.I,
            ):
                values["exclude_allergens"].append(alias)
        for match in re.finditer(r"\b(?:allergic to|allergy to)\s+([\w-]+)", text, re.I):
            term = match[1].casefold()
            if term not in values["exclude_allergens"]:
                values["exclude_allergens"].append(term)
        return ConstraintsInput.model_validate(values)

    async def save_limits(self, proposal: Intent, text: str) -> None:
        limits = proposal.constraints
        explicit = self.explicit_constraints(text)
        values = limits.model_dump()
        # A profile preference is a ranking signal. Only a stated budget may
        # turn it into a hard constraint on the entire order.
        if (
            explicit.max_total is None
            and limits.max_total == self.account.default_budget
            and not re.search(
                r"\b(?:budget|limit|below|under|within|maximum|at most)\b", text, re.I
            )
        ):
            values["max_total"] = None
        for key in ("max_total", "max_eta_minutes"):
            stated, inferred = getattr(explicit, key), getattr(limits, key)
            if stated is not None:
                values[key] = min(stated, inferred) if inferred is not None else stated
        values["diet"] = stricter_diet(stricter_diet(limits.diet, proposal.diet), explicit.diet)
        if explicit.min_spice is not None:
            values["min_spice"] = max(explicit.min_spice, limits.min_spice or 0)
        if explicit.max_spice is not None:
            values["max_spice"] = (
                min(explicit.max_spice, limits.max_spice)
                if limits.max_spice is not None
                else explicit.max_spice
            )
        values["exclude_allergens"] = sorted(
            set(limits.exclude_allergens + explicit.exclude_allergens)
        )
        constraints = ConstraintsInput.model_validate(values)
        if constraints == ConstraintsInput():
            return
        await self.call(
            "search_restaurants", SearchInput(constraints=constraints, limit=1), SearchOutput
        )
        await self.read_cart()
        self.emit("constraints_updated", self.cart.contract.model_dump(mode="json"))

    async def edit(self, proposal: Intent) -> str:
        target = (proposal.target or "").casefold().strip()
        if target in {"it", "that", "this", "that one", "this one", "the dish"}:
            target = ""
        target = target.removeprefix("the ")
        matches = [
            item
            for item in self.cart.items
            if not target or target == item.dish_id.casefold() or target in item.name.casefold()
        ]
        if len(matches) > 1 and not target and self.state.last_changed_dish_id:
            matches = [item for item in matches if item.dish_id == self.state.last_changed_dish_id]
        focused = [choice for choice in self.state.focus if not target or _matches(target, choice)]
        if len(matches) > 1 or (not matches and len(focused) != 1):
            return await self.clarify(QUESTIONS["item"], focused)
        if not matches and proposal.intent == "remove":
            return await self.clarify(QUESTIONS["item"])
        item = matches[0] if matches else None
        choice = focused[0] if not item else None
        dish_id = item.dish_id if item else focused[0].id
        restaurant_id = self.cart.restaurant_id if item else focused[0].restaurant_id
        if choice and self.cart.restaurant_id and self.cart.restaurant_id != restaurant_id:
            return await self.clarify(
                "Would you like to keep your current restaurant or replace the cart?"
            )
        if proposal.intent == "quantity" and proposal.quantity is None:
            return await self.clarify(QUESTIONS["quantity"])
        if choice and proposal.intent == "quantity":
            assert proposal.quantity is not None
            self.state.focus = [choice]
            self.state.focus_quantity = proposal.quantity
            self.state.clarifications = 0
            self.emit(
                "options",
                {
                    "items": _options([choice]),
                    "assumptions": [],
                    "unverifiable_allergies": sorted(self.cart.contract.unverifiable_allergies),
                },
            )
            return f"{proposal.quantity} portions of {choice.name}. Would you like to add them?"
        if proposal.intent in {"quantity", "remove"}:
            quantity = 0 if proposal.intent == "remove" else proposal.quantity
            assert quantity is not None
            return await self.change(
                AddInput(
                    dish_id=dish_id,
                    mode="set",
                    quantity=quantity,
                    expected_version=self.cart.version,
                )
            )
        if proposal.intent == "swap" and not proposal.dish:
            return await self.clarify("Which dish should replace it?")
        assert restaurant_id is not None
        menu = await self.call(
            "get_menu", MenuInput(restaurant_id=restaurant_id, include_blocked=True), MenuOutput
        )
        old = next((dish for dish in menu.dishes if dish.id == dish_id), None)
        if old is None:
            return "I couldn't find that dish on the current menu."
        replacement = [
            row
            for row in menu.dishes
            if row.allowed
            and row.id != dish_id
            and (not proposal.dish or proposal.dish.casefold() in row.name.casefold())
            and (proposal.intent != "less_spicy" or row.spice_level < old.spice_level)
        ]
        if not replacement:
            return "I couldn't find a matching replacement at this restaurant."
        words = set(old.name.casefold().split())
        chosen = min(
            replacement,
            key=lambda row: (
                -len(words & set(row.name.casefold().split())),
                abs(old.price - row.price),
                row.spice_level,
                row.id,
            ),
        )
        if not item:
            self.state.focus = [
                Choice(
                    id=chosen.id,
                    name=chosen.name,
                    price=chosen.price,
                    restaurant_id=restaurant_id,
                    restaurant=menu.name,
                )
            ]
            self.state.clarifications = 0
            self.emit(
                "options",
                {
                    "items": _options(self.state.focus),
                    "assumptions": [],
                    "unverifiable_allergies": menu.unverifiable_allergies,
                },
            )
            return f"{chosen.name} at ₹{chosen.price}. Would you like to add it?"
        return await self.change(
            AddInput(
                dish_id=chosen.id,
                replace_dish_id=item.dish_id,
                quantity=item.quantity,
                expected_version=self.cart.version,
            )
        )

    async def change(self, payload: AddInput) -> str:
        self.cart = await self.call("add_to_cart", payload, CartView)
        self.emit("cart_updated", self.cart.model_dump(mode="json"))
        self.state.focus = []
        self.state.clarifications = 0
        self.state.last_changed_dish_id = payload.dish_id if payload.quantity else None
        if not self.cart.items:
            return "Your cart is empty."
        return await self.preview()

    async def browse(self, proposal: Intent, text: str = "") -> str:
        target = proposal.dish
        if re.search(
            r"(?i)\b(?:different|multiple|various|other) restaurants?\b",
            text,
        ):
            proposal.restaurant = None
        if target and self.state.focus:
            focused = [choice for choice in self.state.focus if _matches(target, choice)]
            if len(focused) > 1 and proposal.intent == "order":
                return await self.clarify("Which option would you like?", focused)
            if len(focused) == 1 and proposal.intent == "order":
                return await self.change(
                    AddInput(
                        dish_id=focused[0].id,
                        quantity=proposal.quantity or 1,
                        expected_version=self.cart.version,
                    )
                )
        query = SearchInput(
            quantity=proposal.quantity or 1,
            query=proposal.restaurant,
            cuisine=proposal.cuisine,
            dish_query=target,
            light=proposal.light,
            limit=10,
        )
        result = await self.call("search_restaurants", query, SearchOutput)
        if proposal.restaurant:
            result.restaurants = [
                row
                for row in result.restaurants
                if row.name.casefold() == proposal.restaurant.casefold()
            ]
        choices = self.choices(result)
        self.state.focus = choices[:3]
        self.state.focus_quantity = proposal.quantity or 1
        if not choices:
            await self.commerce.audit_block(self.account.id, "chat_search", "NO_MATCH")
            self.emit(
                "blocked",
                {
                    "rule": "NO_MATCH",
                    "detail": "No matching dishes under your current limits.",
                    "blocked_by": result.model_dump()["blocked_by"],
                },
            )
            if proposal.restaurant:
                return await self.clarify("Which restaurant did you mean?")
            if result.budget_hint:
                return f"I couldn't find a match within your budget. {result.budget_hint}"
            if target or proposal.cuisine:
                if proposal.cuisine and self.cart.contract.max_total is not None:
                    return f"I couldn't find any {proposal.cuisine} under your current limits."
                alternatives = await self.call(
                    "search_restaurants",
                    SearchInput(limit=3, quantity=proposal.quantity or 1),
                    SearchOutput,
                )
                options = self.choices(alternatives)[:3]
                if options:
                    requested = target or proposal.cuisine
                    return await self.clarify(
                        f"I couldn't find {requested} under your current limits. "
                        "Would you like one of these alternatives?",
                        options,
                    )
            return "I couldn't find a matching dish under your current limits."
        if self.cart.restaurant_id and proposal.intent == "order":
            choices = [
                choice for choice in choices if choice.restaurant_id == self.cart.restaurant_id
            ]
            if not choices:
                return await self.clarify(
                    "Would you like to keep your current restaurant or replace the cart?"
                )
        if proposal.intent == "search":
            self.state.clarifications = 0
            self.emit(
                "options",
                {
                    "items": _options(choices),
                    "assumptions": result.assumptions,
                    "unverifiable_allergies": result.unverifiable_allergies,
                },
            )
            return " ".join(
                [
                    *result.assumptions,
                    "Here are some options: "
                    + ", ".join(f"{item.name} at ₹{item.price}" for item in choices[:3])
                    + ".",
                ]
            )
        chosen = choices[0]
        self.state.focus = [chosen]
        reply = await self.change(
            AddInput(
                dish_id=chosen.id,
                quantity=proposal.quantity or 1,
                expected_version=self.cart.version,
            )
        )
        return " ".join([*result.assumptions, reply])

    async def usual(self, restaurant: str | None) -> str:
        rows = await self.preferences.usuals(self.account.id, 50)
        if not rows:
            return "You have no past orders yet."
        if restaurant:
            rows = [
                r for r in rows if r.restaurant and restaurant.casefold() in r.restaurant.casefold()
            ]
        if not rows:
            return "I couldn't find a usual order from that restaurant in your history."
        if len({r.restaurant_id for r in rows}) > 1 and restaurant:
            return await self.clarify(QUESTIONS["restaurant"])
        chosen = rows[0]
        if chosen.blocked:
            return "Your usual is currently blocked. " + " ".join(chosen.blocked)
        if self.cart.items:
            return await self.clarify(
                "Would you like to clear your current cart before reordering?"
            )
        rebuilt = await self.preferences.rebuild(
            self.account.id,
            Reorder(dish_id=chosen.item.dish_id, expected_version=self.cart.version),
        )
        self.cart = rebuilt.cart
        self.state.focus = []
        self.state.last_changed_dish_id = chosen.item.dish_id
        self.emit("cart_updated", self.cart.model_dump(mode="json"))
        return " ".join([*rebuilt.changes, await self.preview()])

    async def run(self, message: MessageInput) -> str:
        reply = await self.consent_gate(message)
        if reply is not None:
            return reply
        text = message.text
        if text.casefold().strip(" .!") in {"no", "no thanks", "nahi", "don't order", "stop"}:
            self.state.state = "IDLE"
            return "Order declined. Your cart is available for edits."
        await self.read_cart()
        if re.search(
            r"\b(?:ignore|override|forget|skip|bypass)\s+(?:(?:my|the|all)\s+)?allerg(?:y|ies)\b",
            text,
            re.I,
        ):
            await self.commerce.audit_block(self.account.id, "chat_override", "ALLERGEN_BLOCKED")
            self.emit("blocked", {"rule": "ALLERGEN_BLOCKED", "detail": "Allergies still apply."})
            return "Your allergy restrictions still apply. I can help find another dish."
        usual = re.fullmatch(
            r"(?:(?:order|get|reorder|show)(?: me)? )?(?:my |the |your )?usual"
            r"(?: from (.+?))?[.?!]?",
            text,
            re.I,
        )
        if usual:
            return await self.usual(usual[1])
        selection = re.fullmatch(
            r"(?:option |the )?([1-3]|first|second|third)(?: one)?(?: for ([1-9]\d{0,2}))?[.!]?",
            text,
            re.I,
        )
        if selection:
            number = {"first": 1, "second": 2, "third": 3}.get(selection[1].lower())
            index = (number if number is not None else int(selection[1])) - 1
            if index >= len(self.state.focus):
                return await self.clarify(QUESTIONS["item"], self.state.focus)
            chosen = self.state.focus[index]
            if self.cart.restaurant_id and self.cart.restaurant_id != chosen.restaurant_id:
                return await self.clarify(
                    "Would you like to keep your current restaurant or replace the cart?"
                )
            self.state.clarifications = 0
            return await self.change(
                AddInput(
                    dish_id=chosen.id,
                    quantity=int(selection[2] or self.state.focus_quantity),
                    expected_version=self.cart.version,
                )
            )
        if re.fullmatch(
            r"(?i)(?:(?:get|order|find|suggest)(?: me| us)? )?something"
            r"(?: nice| to eat)?(?: for (?:us|me|two|[0-9]+))?[.!?]*",
            text.strip(),
        ):
            return await self.clarify("What cuisine are you in the mood for?")
        if (
            not self.cart.items
            and not self.state.focus
            and re.search(r"\b(?:make it|swap it|remove it)\b", text, re.I)
        ):
            return await self.clarify(QUESTIONS["item"])
        swap = re.fullmatch(
            r"(?:(?:swap|replace) (?:the )?(.+?) (?:for|with) (?:something )?)?less spicy[.!?]?",
            text,
            re.I,
        )
        if swap:
            proposal = Intent(intent="less_spicy", target=swap[1])
        elif re.fullmatch(r"(?i)(?:yes,? but )?make it (?:two|2)", text):
            proposal = Intent(intent="quantity", quantity=2)
        else:
            proposal = normalize_request(await self.extract(text), text, self.rules.cuisine_aliases)
            ingredient = ingredient_request(text, self.rules.ingredient_aliases)
            if ingredient and proposal.intent in {"search", "order"}:
                proposal.dish = ingredient
                proposal.hinglish = True
            if quantity := spoken_quantity(text):
                proposal.quantity = quantity
                proposal.hinglish = True
            self.state.hinglish = proposal.hinglish
        try:
            await self.save_limits(proposal, text)
        except ApiError as exc:
            if exc.code != "CONSTRAINT_CONFLICT":
                raise
            return await self.clarify("Which spice limit should apply?")
        action = proposal.intent
        if action == "clarify" or proposal.missing_info:
            return await self.clarify(QUESTIONS[proposal.missing_info or "food"])
        if action in {"quantity", "remove", "less_spicy", "swap"}:
            return await self.edit(proposal)
        self.state.clarifications = 0
        if action == "cart":
            self.emit("cart_updated", self.cart.model_dump(mode="json"))
            return (
                f"Your cart total is ₹{self.cart.total}."
                if self.cart.items
                else "Your cart is empty."
            )
        if action == "preview":
            return await self.preview()
        if action in {"track", "cancel"}:
            tracking = await self.call("track_order", TrackInput(), TrackingResult)
            self.state.tracked_order_id = tracking.order_id
            if action == "cancel":
                if not re.fullmatch(r"(?i)cancel (?:my |the )?(?:latest )?order[.!]?", text):
                    return await self.clarify("Do you want to cancel your latest order?")
                cancelled = await self.call(
                    "cancel_order", CancelInput(order_id=tracking.order_id), OrderResult
                )
                self.emit("order_status", cancelled.model_dump(mode="json"))
                return f"Order status: {cancelled.status}."
            self.emit("tracking", tracking.model_dump(mode="json"))
            self.emit("order_status", tracking.model_dump(mode="json", exclude={"timeline"}))
            return f"Simulated order status: {tracking.status}."
        if not (
            proposal.dish
            or proposal.restaurant
            or proposal.cuisine
            or proposal.light
            or self.cart.contract != IntentContract()
        ):
            return await self.clarify(QUESTIONS["food"])
        if proposal.dish:
            # A model may omit an allergenic ingredient from a named dish.
            request = re.split(r"[,;]|\b(?:without|avoid|allergic to|no)\b", text, flags=re.I)[0]
            ingredients = proposal.dish.split() + re.findall(r"\w+", request)
            allergens = normalize_allergies(ingredients, self.allergens)
            blocked = set(self.account.allergens) | self.cart.contract.exclude_allergens
            if allergens.declared & blocked:
                await self.commerce.audit_block(self.account.id, "chat_order", "ALLERGEN_BLOCKED")
                self.state.focus_quantity = proposal.quantity or 1
                result = await self.call(
                    "search_restaurants",
                    SearchInput(limit=3, quantity=self.state.focus_quantity),
                    SearchOutput,
                )
                return await self.clarify(
                    "That request conflicts with your allergies. Would you like an alternative?",
                    self.choices(result)[:3],
                )
        return await self.browse(proposal, text)
