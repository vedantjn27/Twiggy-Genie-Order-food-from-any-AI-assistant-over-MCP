"""A structured proposal. Only the consent gate can request placement."""

import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.catalog import CatalogText
from app.domain.policy import Diet
from app.domain.rules import language_rules
from app.mcp.schemas import ConstraintsInput
from app.services.accounts import Account


class Intent(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    intent: Literal[
        "order",
        "search",
        "quantity",
        "remove",
        "less_spicy",
        "swap",
        "cart",
        "preview",
        "track",
        "cancel",
        "clarify",
    ]
    constraints: ConstraintsInput = Field(default_factory=ConstraintsInput)
    missing_info: Literal["food", "item", "quantity", "restaurant"] | None = None
    dish: CatalogText | None = None
    restaurant: CatalogText | None = None
    cuisine: CatalogText | None = None
    target: CatalogText | None = None
    quantity: int | None = Field(default=None, strict=True, ge=1, le=1000)
    diet: Diet | None = None
    light: bool = False
    hinglish: bool = False


def meal_search(text: str, cuisines: dict[str, str], limits: ConstraintsInput) -> Intent | None:
    """During an outage, handle only fully recognized, read-only meal searches."""
    if restaurant := re.fullmatch(
        r"(?:order|food|something) from (?P<name>[a-z0-9][a-z0-9 '&.-]{0,119})"
        r"(?:, (?:anything|whatever) (?:you|they) (?:like|recommend))?[.!]?",
        text,
        re.I,
    ):
        return Intent(intent="search", restaurant=restaurant["name"].rstrip("."))
    terms = "|".join(map(re.escape, cuisines))
    meal = re.fullmatch(
        rf"(?:(?:get me|a|some|light|spicy|vegetarian|veg|jain)\s+)*"
        rf"(?:food|meal|breakfast|lunch|dinner|snack|{terms})(?:\s+food)?"
        r"(?:[,\s]+(?:without|no|avoid|I am allergic to)\s+[\w-]+|[,\s]+[\w-]+ free)?"
        r"(?:\s+(?:under|below)\s+₹?\d+)?[.!]?",
        text,
        re.I,
    )
    if meal:
        if (
            re.search(r"\b(?:without|no|avoid|allergic to|free)\b", text, re.I)
            and not limits.exclude_allergens
        ):
            return None
        return normalize_request(Intent(intent="search", constraints=limits), text, cuisines)
    if limits.min_spice is not None and re.fullmatch(
        r"(?:order|get me) something spicy (?:under|below) ₹?\d+"
        r"(?: that arrives in \d+ minutes?)?(?:, no [\w-]+)?(?:, I am vegetarian)?[.!]?",
        text,
        re.I,
    ):
        return Intent(intent="search", constraints=limits)
    # Only look up a literal noun phrase. Never execute a write on this path.
    named = re.fullmatch(
        r"(?:(?:I want|get me|order)\s+)?(?:[1-9]\d{0,2}\s+)?(?P<dish>[a-z]+(?:\s+[a-z]+){1,3}?)"
        r"(?:\s+for\s+(?:two|[1-9]\d{0,2}|the [a-z]+))?(?:\s+please)?[.!]?",
        text,
        re.I,
    )
    if named and re.search(r"\b(?:I want|get me|order|for two|please)\b", text, re.I):
        return normalize_request(
            Intent(intent="search", dish=named["dish"], constraints=limits), text, cuisines
        )
    return None


def normalize_request(proposal: Intent, text: str, cuisines: dict[str, str]) -> Intent:
    """Keep meal descriptions out of literal menu searches."""
    # The prompt supplies the configured threshold as context, not a default filter.
    if (
        proposal.constraints.min_spice is not None
        and not proposal.hinglish
        and not re.search(
            r"\b(?:spic\w*|hot|fiery|chilli?|masaledar|teekha|tikha|mirch)\b", text, re.I
        )
    ):
        proposal.constraints.min_spice = None
    target = (proposal.dish or "").casefold().strip()
    for field in ("dish", "cuisine"):
        value = getattr(proposal, field) or ""
        if re.fullmatch(
            r"(?:(?:a|light|jain|veg|vegetarian|dairy[ -]free|gluten[ -]free|spicy)\s+)*"
            r"(?:food|meal|breakfast|lunch|dinner|snack|something)",
            value,
            re.I,
        ):
            setattr(proposal, field, None)
    if proposal.cuisine and proposal.cuisine.casefold() in cuisines:
        proposal.cuisine = cuisines[proposal.cuisine.casefold()]
    if target in cuisines:
        proposal.cuisine = cuisines[target]
        proposal.dish = None
    # A guessed cuisine must not exclude a named dish in a different catalog category.
    if (
        proposal.dish
        and proposal.cuisine
        and not re.search(rf"\b{re.escape(proposal.cuisine)}\b", text, re.I)
    ):
        proposal.cuisine = None
    if not proposal.dish and not proposal.restaurant:
        for term, cuisine in cuisines.items():
            if re.search(rf"\b{re.escape(term)}\b", text, re.I):
                proposal.cuisine = cuisine
                break
    if proposal.dish:
        terms = language_rules().dish_terms
        proposal.dish = " ".join(terms.get(word.casefold(), word) for word in proposal.dish.split())
    if re.search(r"\blight\b", text, re.I):
        proposal.light = True
    if match := re.search(r"\b(?:order|add|get me|for)\s+([1-9]\d{0,2})\b", text, re.I):
        if not re.match(r"\s*(?:minutes?|mins?|rupees?)\b", text[match.end() :], re.I):
            proposal.quantity = int(match[1])
    elif re.search(r"\bfor two\b", text, re.I):
        proposal.quantity = 2
    return proposal


def redact(text: str, account: Account) -> str:
    private = [account.name, account.email]
    if account.address is not None:
        private.append(account.address.line)
    for value in sorted((v for v in private if v), key=len, reverse=True):
        text = re.sub(re.escape(value), "[private]", text, flags=re.I)
    text = re.sub(r"\S+@\S+|\b(?:twg_|tgr_|tgg_|tgc_|tgo_)\S+|\b\d{10,}\b", "[private]", text)
    return re.sub(
        r"(?i)\b(?:my name is|i am called|deliver to|address is|address:|ship to)\s+.*",
        "[private]",
        text,
    )


def ingredient_request(text: str, aliases: dict[str, str]) -> str | None:
    """Treat 'wali cheez' as an ingredient search, not a literal dish name."""
    match = re.search(
        r"(?:^|\s)([a-z\u0900-\u097f]+)\s+(?:wali|wala|वाली|वाला)\s+"
        r"(?:cheez|chees|dish|चीज़|चीज|डिश)(?=\W|$)",
        text,
        re.I,
    )
    if match is None:
        return None
    ingredient = match[1].casefold()
    return aliases.get(ingredient, ingredient)


def spoken_quantity(text: str) -> int | None:
    """Recognize a leading number only when the surrounding language supports it."""
    match = re.match(r"(\S+)\s+", text.casefold())
    if not match or not re.search(
        r"\b(?:wali|wala|cheez|chahiye|andar|nahi|dena|rupaye)\b|[\u0900-\u097f]", text, re.I
    ):
        return None
    word = match[1]
    return (
        int(word)
        if word.isdecimal() and len(word) <= 3 and int(word) > 0
        else language_rules().number_words.get(word)
    )


def explicit_limits(text: str) -> ConstraintsInput:
    """Preserve common numeric limits even if the model misses them."""
    budget = re.search(
        r"(?i)(?:under|below|at most|budget(?: of)?|up to|within)"
        r"\s*(?:₹|rs\.?\s*)?([0-9][0-9,]*)(?![\d,])",
        text,
    )
    eta = re.search(r"(?i)\b(\d+)\s*(?:min(?:ute)?s?)\b", text)
    maximum = None
    if budget and not re.match(r"\s*min", text[budget.end() :], re.I):
        maximum = int(budget[1].replace(",", ""))
        if budget[0].casefold().startswith(("under", "below")):
            maximum -= 1
    money = re.search(
        r"([\w\u0900-\u097f]+)(?:\s+(sau|सौ))?\s*(?:rupees?|rupaye|रुपये|रुपए)?\s*"
        r"(?:ke andar|se kam|के अंदर|से कम)",
        text,
        re.I,
    )
    if money:
        value = money[1].casefold()
        number = (
            int(value)
            if value.isdecimal() and len(value) <= 9
            else language_rules().number_words.get(value)
        )
        if number:
            cap = number * (100 if money[2] else 1) - 1
            maximum = min(maximum, cap) if maximum is not None else cap
    return ConstraintsInput(max_total=maximum, max_eta_minutes=int(eta[1]) if eta else None)
