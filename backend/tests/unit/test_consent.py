import pytest

from app.agent.consent import ConsentRules, classify
from app.agent.intent import (
    Intent,
    explicit_limits,
    ingredient_request,
    meal_search,
    normalize_request,
    spoken_quantity,
)
from app.domain.rules import CONFIG_DIR, load_rules


@pytest.mark.parametrize(
    "value",
    [
        "yes but make it two",
        "haan lekin kam spicy",
        "yes?",
        "yes 🤔",
        "not yes",
        "yes if cheap",
        "yes, ₹2,450 but change the address",
        "no",
        "",
        "yes, ₹24,50",
        "yes, ₹2,450?",
    ],
)
def test_ambiguous_input_cannot_confirm(value: str) -> None:
    rules = load_rules(CONFIG_DIR / "consent.yaml", ConsentRules)
    assert not classify(value, rules).yes


def test_consent_and_amount_boundaries() -> None:
    rules = load_rules(CONFIG_DIR / "consent.yaml", ConsentRules)
    assert classify("Haan kar do", rules).yes
    assert classify("yes, ₹2,450", rules).amount == 2450
    assert classify("yes", rules).amount is None
    assert not classify("yes", rules).allergy_ack
    assert classify("I understand the allergy warning", rules).allergy_ack


def test_explicit_time_and_budget_are_distinct() -> None:
    limits = explicit_limits("order something under ₹300 within 30 minutes")
    assert limits.max_total == 299 and limits.max_eta_minutes == 30
    assert explicit_limits("within 30 minutes").max_total is None


def test_hinglish_amount_and_quantity() -> None:
    for phrase in ("do paneer wali cheez, teen sau ke andar", "दो पनीर वाली चीज़, तीन सौ के अंदर"):
        assert spoken_quantity(phrase) == 2
        assert explicit_limits(phrase).max_total == 299
        assert ingredient_request(phrase, {"पनीर": "paneer"}) == "paneer"
    assert spoken_quantity("do you have paneer?") is None


def test_meal_descriptions_and_group_sizes() -> None:
    proposal = Intent(intent="search", cuisine="dinner", dish="vegetarian dinner")
    result = normalize_request(proposal, "vegetarian dinner for two", {})
    assert result.dish is None and result.cuisine is None and result.quantity == 2
    proposal = Intent(intent="order", dish="dessert")
    result = normalize_request(proposal, "a dessert under 150", {"dessert": "Desserts"})
    assert result.dish is None and result.cuisine == "Desserts"


def test_named_dish_keeps_only_explicit_cuisine() -> None:
    proposal = Intent(intent="search", dish="chicken biryani", cuisine="Indian")
    result = normalize_request(proposal, "chicken biryani for two", {})
    assert result.dish == "chicken biryani" and result.cuisine is None
    assert result.quantity == 2
    proposal = Intent(intent="search", dish="chicken biryani", cuisine="Indian")
    assert normalize_request(proposal, "Indian chicken biryani", {}).cuisine == "Indian"


def test_spice_threshold_requires_a_spice_request() -> None:
    proposal = Intent(intent="search", constraints={"min_spice": 3})
    assert normalize_request(proposal, "dessert", {}).constraints.min_spice is None
    proposal = Intent(intent="search", constraints={"min_spice": 3})
    assert normalize_request(proposal, "spicy food", {}).constraints.min_spice == 3


def test_local_search_requires_recognized_limits() -> None:
    text = "a vegetarian dinner without dairy under 350"
    limits = explicit_limits(text)
    assert meal_search(text, {}, limits) is None
    limits.exclude_allergens = ["dairy"]
    result = meal_search(text, {}, limits)
    assert result and result.intent == "search" and result.constraints.max_total == 349
    assert meal_search(text + " and place it", {}, limits) is None
    named = meal_search("chicken biryani for two", {}, explicit_limits(""))
    assert named and named.intent == "search" and named.quantity == 2
    assert named.dish == "chicken biryani"
