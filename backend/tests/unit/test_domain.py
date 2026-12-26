from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.domain.catalog import Dish, Restaurant
from app.domain.constraints import Allergies, IntentContract, normalize_allergies, tighten
from app.domain.eta import Coordinates, DeliveryEstimate, haversine_km, resolve_destination
from app.domain.lifecycle import OrderStatus, can_cancel, create_schedule, status_at
from app.domain.policy import CartLine, Diet, PolicyOptions, Subject, assess_cart, evaluate
from app.domain.receipt import build_receipt
from app.domain.rules import CONFIG_DIR, AllergenRules, CatalogRules, load_rules
from app.domain.search import SearchCandidate, SearchFilters, search
from scripts.seed import DATA_DIR, SeedData, load_dataset


@dataclass(frozen=True)
class FixedClock:
    instant: datetime

    def now(self) -> datetime:
        return self.instant


@pytest.fixture(scope="module")
def source() -> SeedData:
    return load_dataset(DATA_DIR)


@pytest.fixture(scope="module")
def restaurants(source: SeedData) -> dict[str, Restaurant]:
    return {
        row["_id"]: Restaurant.model_validate(
            {"id": row["_id"], **{key: row[key] for key in Restaurant.model_fields if key != "id"}}
        )
        for row in source.restaurants
    }


def as_dish(row: dict) -> Dish:
    return Dish.model_validate(
        {"id": row["_id"], **{key: row[key] for key in Dish.model_fields if key != "id"}}
    )


@pytest.fixture
def dish(source: SeedData) -> Dish:
    return as_dish(source.dishes[0])


@pytest.fixture
def restaurant(dish: Dish, restaurants: dict[str, Restaurant]) -> Restaurant:
    return restaurants[dish.restaurant_id]


@pytest.fixture
def subject(restaurant: Restaurant) -> Subject:
    coordinates = Coordinates(lat=restaurant.lat, lng=restaurant.lng)
    return Subject(restaurant.city, "veg", resolve_destination(restaurant.city, coordinates, []))


@pytest.fixture
def options(settings: Settings) -> PolicyOptions:
    return PolicyOptions.from_settings(settings)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(datetime(2026, 12, 23, 10, tzinfo=UTC))


@pytest.fixture
def rules() -> CatalogRules:
    return load_rules(CONFIG_DIR / "catalog.yaml", CatalogRules)


def test_allergens_preserve_unknowns_and_contract_only_tightens() -> None:
    config = load_rules(CONFIG_DIR / "allergens.yaml", AllergenRules)
    allergy = normalize_allergies(
        ["Nuts", " tree-nut ", "WHEAT", "seafood", "sesame", " Paneer "], config
    )
    assert allergy.declared == {"peanut", "tree_nut", "gluten", "shellfish", "dairy"}
    assert allergy.unverifiable == {"fish", "sesame"}
    old = IntentContract(
        max_total=300, max_eta_minutes=30, min_spice=2, exclude_allergens=["peanut"]
    )
    merged = tighten(
        old,
        IntentContract(
            max_total=500,
            max_eta_minutes=20,
            min_spice=0,
            max_spice=4,
            exclude_allergens=allergy.declared,
            unverifiable_allergies=allergy.unverifiable,
        ),
    )
    assert (merged.max_total, merged.max_eta_minutes, merged.min_spice, merged.max_spice) == (
        300,
        20,
        2,
        4,
    )
    assert merged.exclude_allergens == allergy.declared
    assert merged.unverifiable_allergies == {"fish", "sesame"}
    with pytest.raises(ValidationError, match="Which limit"):
        tighten(merged, IntentContract(max_spice=1))
    with pytest.raises(ValidationError):
        IntentContract(max_total="300")


@pytest.mark.parametrize(
    ("utc_hour", "utc_minute", "expected"),
    [(12, 29, False), (12, 30, True), (18, 31, True), (20, 29, True), (20, 30, False)],
)
def test_overnight_hours_and_source_closure(
    restaurant: Restaurant, utc_hour: int, utc_minute: int, expected: bool
) -> None:
    from app.domain.policy import restaurant_is_open

    overnight = restaurant.model_copy(update={"open_hours": "18:00-02:00", "is_open": True})
    instant = datetime(2026, 12, 23, utc_hour, utc_minute, tzinfo=UTC)
    assert restaurant_is_open(overnight, instant, enforce_hours=True) is expected
    assert restaurant_is_open(overnight, instant, enforce_hours=False)
    assert not restaurant_is_open(
        overnight.model_copy(update={"is_open": False}), instant, enforce_hours=False
    )


def test_eta_uses_city_centroid_and_slowest_dish(
    restaurant: Restaurant, dish: Dish, subject: Subject, options: PolicyOptions, clock: FixedClock
) -> None:
    city_peer = restaurant.model_copy(update={"lat": restaurant.lat + 0.1})
    outsider = restaurant.model_copy(update={"city": "Outside", "lat": 0})
    destination = resolve_destination(restaurant.city, None, [restaurant, city_peer, outsider])
    assert destination.source == "city_centroid"
    assert destination.coordinates.lat == pytest.approx(restaurant.lat + 0.05)
    assert haversine_km(Coordinates(lat=0, lng=0), Coordinates(lat=1, lng=0)) == pytest.approx(
        111.195, abs=0.001
    )
    with pytest.raises(ValueError):
        resolve_destination("Unknown city", None, [restaurant])
    slow = dish.model_copy(update={"id": "D9999", "prep_minutes": dish.prep_minutes + 10})
    result = assess_cart(
        [CartLine(dish=dish, quantity=3), CartLine(dish=slow, quantity=1)],
        restaurant,
        replace(subject, destination=destination),
        IntentContract(),
        clock,
        options,
    )
    assert result.estimate is not None
    assert result.estimate.prep_minutes == slow.prep_minutes
    assert result.estimate.travel_minutes > 0
    assert result.estimate.approximate
    too_slow = IntentContract(max_eta_minutes=result.estimate.total_minutes - 1)
    assert "max_eta_minutes" in {
        item.rule
        for item in assess_cart(
            [CartLine(dish=slow, quantity=1)],
            restaurant,
            replace(subject, destination=destination),
            too_slow,
            clock,
            options,
        ).violations
    }


@pytest.mark.parametrize(("price", "high_value"), [(1999, False), (2000, False), (2001, True)])
def test_high_value_boundary_with_configured_fees(
    restaurant: Restaurant,
    dish: Dish,
    subject: Subject,
    options: PolicyOptions,
    clock: FixedClock,
    price: int,
    high_value: bool,
) -> None:
    options = replace(options, delivery_fee=15, tax_percent=2.5, high_value_threshold=2000)
    item = dish.model_copy(update={"price": price - 63})
    result = assess_cart(
        [CartLine(dish=item, quantity=1)],
        restaurant,
        replace(subject, default_budget=1900),
        IntentContract(max_total=2000),
        clock,
        options,
    )
    assert result.totals.total == price
    assert result.totals.tax == 48
    assert result.over_default_budget
    assert result.requires_high_value_ack is high_value
    assert any(item.rule == "max_total" for item in result.violations) is high_value


def test_cart_budget_and_receipt_keep_uncertainty_visible(
    restaurant: Restaurant, dish: Dish, subject: Subject, options: PolicyOptions, clock: FixedClock
) -> None:
    profile = replace(subject, allergies=Allergies(frozenset({"peanut"}), frozenset({"fish"})))
    contract = IntentContract(max_total=dish.price)
    assert not evaluate(dish, restaurant, profile, contract, clock, options)
    lines = [CartLine(dish=dish, quantity=2)]
    result = assess_cart(lines, restaurant, profile, contract, clock, options)
    receipt = build_receipt(lines, profile, contract, result)
    assert result.requires_allergy_ack
    assert "UNVERIFIABLE_ALLERGY" in receipt.warnings
    assert any("fish" in warning for warning in receipt.cannot_verify)
    assert any("cross-contact" in warning for warning in receipt.cannot_verify)
    assert ("max_total", "fail") in {(check.rule, check.status) for check in receipt.checks}
    one = [CartLine(dish=dish, quantity=1)]
    one_result = assess_cart(one, restaurant, profile, contract, clock, options)
    assert (
        build_receipt(one, profile, contract, one_result).cart_fingerprint
        != receipt.cart_fingerprint
    )
    with pytest.raises(ValidationError):
        CartLine(dish=dish, quantity=0)


def test_dataset_wide_diet_allergen_and_cart_consistency(
    source: SeedData, restaurants: dict[str, Restaurant], options: PolicyOptions, clock: FixedClock
) -> None:
    diets: tuple[Diet, ...] = ("veg", "jain", "eggetarian", "nonveg")
    for record in source.dishes:
        candidate = as_dish(record)
        parent = restaurants[candidate.restaurant_id]
        address = resolve_destination(parent.city, Coordinates(lat=parent.lat, lng=parent.lng), [])
        for diet in diets:
            profile = Subject(parent.city, diet, address, Allergies(frozenset({"peanut"})))
            contract = IntentContract(exclude_allergens=["soy"])
            found = {
                entry.rule
                for entry in assess_cart(
                    [CartLine(dish=candidate, quantity=2)],
                    parent,
                    profile,
                    contract,
                    clock,
                    options,
                ).violations
            }
            expected = set()
            if (
                (diet == "veg" and candidate.veg_type != "veg")
                or (diet == "jain" and (candidate.veg_type != "veg" or not candidate.jain_friendly))
                or (diet == "eggetarian" and candidate.veg_type == "nonveg")
            ):
                expected.add("diet")
            if {"peanut", "soy"} & set(candidate.allergens):
                expected.add("allergen")
            if not parent.is_open:
                expected.add("open")
            assert found == expected, (candidate.id, diet)


def test_blockers_keep_diet_city_and_contract(
    restaurant: Restaurant,
    dish: Dish,
    subject: Subject,
    options: PolicyOptions,
    clock: FixedClock,
    rules: CatalogRules,
) -> None:
    base = dish.model_copy(
        update={"price": 170, "veg_type": "veg", "allergens": [], "spice_level": 1}
    )
    unsafe = base.model_copy(update={"id": "D9997", "price": 151, "allergens": ["peanut"]})
    out_of_city = restaurant.model_copy(update={"city": "Outside"})
    too_expensive = base.model_copy(update={"id": "D9998", "price": 230})
    profile = replace(subject, allergies=Allergies(frozenset({"peanut"}), frozenset({"fish"})))
    candidates = [
        SearchCandidate(base, restaurant),
        SearchCandidate(unsafe, restaurant),
        SearchCandidate(base, out_of_city),
        SearchCandidate(too_expensive, restaurant),
    ]
    result = search(
        candidates,
        profile,
        IntentContract(max_total=200),
        SearchFilters(max_price=150),
        clock,
        options,
        rules,
    )
    assert not result.matches
    assert result.unverifiable_allergies == ("fish",)
    assert [(row.constraint, row.nearest_available, row.unlocks) for row in result.blocked_by] == [
        ("max_price", 170, 1)
    ]
    result = search(
        candidates[:1],
        profile,
        IntentContract(max_total=200),
        SearchFilters(max_price=150, min_spice=2),
        clock,
        options,
        rules,
    )
    assert not result.matches and not result.blocked_by


def test_light_ranking_breaks_ties_by_id(
    restaurant: Restaurant,
    dish: Dish,
    subject: Subject,
    options: PolicyOptions,
    clock: FixedClock,
    rules: CatalogRules,
) -> None:
    parent = restaurant.model_copy(update={"cuisine": "Healthy"})
    first = dish.model_copy(update={"id": "D9997", "spice_level": 2, "allergens": []})
    second = first.model_copy(update={"id": "D9998"})
    too_spicy = first.model_copy(update={"id": "D9996", "spice_level": 3})
    result = search(
        [SearchCandidate(item, parent) for item in (second, first, too_spicy)],
        subject,
        IntentContract(),
        SearchFilters(light=True),
        clock,
        options,
        rules,
    )
    assert [row.candidate.dish.id for row in result.matches] == ["D9997", "D9998"]
    assert any("Light means spice at most 2" in detail for detail in result.assumptions)


def test_simulated_lifecycle_and_cancel_boundary(clock: FixedClock, rules: CatalogRules) -> None:
    schedule = create_schedule(
        clock, DeliveryEstimate(20, 10, False), time_scale=2, rules=rules.lifecycle
    )
    assert schedule.delivered_at - schedule.placed_at == timedelta(minutes=15)
    for status, at in schedule.transitions():
        assert status_at(schedule, at) == status
    assert can_cancel(schedule, schedule.accepted_at)
    assert not can_cancel(schedule, schedule.preparing_at)
    assert not can_cancel(schedule, schedule.placed_at - timedelta(seconds=1))
    cancelled_at = schedule.accepted_at
    assert (
        status_at(schedule, schedule.delivered_at, cancelled_at=cancelled_at)
        is OrderStatus.CANCELLED
    )
    assert not can_cancel(schedule, cancelled_at, cancelled_at=cancelled_at)


def test_rule_config_rejects_invalid_lifecycle_order(tmp_path: Path) -> None:
    path = tmp_path / "catalog.yaml"
    original = (CONFIG_DIR / "catalog.yaml").read_text(encoding="utf-8")
    path.write_text(
        original.replace("accepted_prep_fraction: 0.10", "accepted_prep_fraction: 0.90"),
        encoding="utf-8",
    )
    with pytest.raises(ValidationError, match="Acceptance must occur"):
        load_rules(path, CatalogRules)


def test_policy_rejects_missing_cart_wrong_restaurant_and_spice(
    restaurant: Restaurant, dish: Dish, subject: Subject, options: PolicyOptions, clock: FixedClock
) -> None:
    empty = assess_cart([], restaurant, subject, IntentContract(), clock, options)
    assert [row.code for row in empty.violations] == ["CART_EMPTY"]
    assert empty.totals.total == 0
    assert empty.estimate is None
    invalid = dish.model_copy(update={"restaurant_id": "R999", "spice_level": 0})
    assert {"CART_RESTAURANT_CONFLICT", "CONSTRAINT_VIOLATION"} <= {
        row.code
        for row in evaluate(
            invalid, restaurant, subject, IntentContract(min_spice=1), clock, options
        )
    }


def test_search_rating_refers_to_restaurant(
    restaurant: Restaurant,
    dish: Dish,
    subject: Subject,
    options: PolicyOptions,
    clock: FixedClock,
    rules: CatalogRules,
) -> None:
    parent = restaurant.model_copy(update={"rating": 3.5})
    candidate = dish.model_copy(update={"rating": 5.0})
    result = search(
        [SearchCandidate(candidate, parent)],
        subject,
        IntentContract(),
        SearchFilters(min_rating=4),
        clock,
        options,
        rules,
    )
    assert not result.matches
    assert result.blocked_by[0].nearest_available == 3.5


def test_budget_hint_excludes_unsafe_dishes(
    restaurant: Restaurant,
    dish: Dish,
    subject: Subject,
    options: PolicyOptions,
    clock: FixedClock,
    rules: CatalogRules,
) -> None:
    unsafe = dish.model_copy(update={"price": 1, "veg_type": "nonveg"})
    result = search(
        [SearchCandidate(unsafe, restaurant), SearchCandidate(dish, restaurant)],
        subject,
        IntentContract(max_total=1),
        SearchFilters(),
        clock,
        options,
        rules,
    )
    assert not result.matches
    assert result.budget_hint and f"₹{dish.price}" in result.budget_hint
    two = search(
        [SearchCandidate(dish, restaurant)],
        subject,
        IntentContract(max_total=dish.price),
        SearchFilters(quantity=2),
        clock,
        options,
        rules,
    )
    assert not two.matches
    assert two.budget_hint and f"₹{dish.price * 2}" in two.budget_hint
