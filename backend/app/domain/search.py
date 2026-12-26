"""Rank policy-approved candidates and explain which search filters excluded them."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.clock import Clock
from app.domain.catalog import Dish, Restaurant
from app.domain.constraints import IntentContract, PositiveInt, Spice
from app.domain.policy import CartLine, PolicyOptions, Subject, assess_cart
from app.domain.rules import CatalogRules

type SoftFilter = Literal[
    "max_price", "max_eta_minutes", "min_spice", "max_spice", "cuisine", "min_rating"
]
type FilterValue = int | float | str
SOFT_FILTERS: tuple[SoftFilter, ...] = (
    "max_price",
    "max_eta_minutes",
    "min_spice",
    "max_spice",
    "cuisine",
    "min_rating",
)


class SearchFilters(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    quantity: Annotated[int, Field(strict=True, ge=1, le=1000)] = 1
    max_price: PositiveInt | None = None
    max_eta_minutes: PositiveInt | None = None
    min_spice: Spice | None = None
    max_spice: Spice | None = None
    cuisine: Annotated[str, Field(min_length=1, max_length=120, strict=True)] | None = None
    min_rating: Annotated[float, Field(ge=0, le=5, strict=True)] | None = None
    light: bool = False

    @model_validator(mode="after")
    def validate_spice_range(self) -> "SearchFilters":
        if (
            self.min_spice is not None
            and self.max_spice is not None
            and self.min_spice > self.max_spice
        ):
            raise ValueError("Minimum spice exceeds maximum spice. Which limit should apply?")
        return self


@dataclass(frozen=True, slots=True)
class SearchCandidate:
    dish: Dish
    restaurant: Restaurant
    past_order_affinity: Annotated[float, Field(ge=0, le=1)] = 0.0

    def __post_init__(self) -> None:
        if not 0 <= self.past_order_affinity <= 1:
            raise ValueError("Past-order affinity must be between 0 and 1.")


@dataclass(frozen=True, slots=True)
class Match:
    candidate: SearchCandidate
    eta_minutes: int
    order_total: int
    approximate_eta: bool


@dataclass(frozen=True, slots=True)
class Blocker:
    constraint: SoftFilter
    yours: FilterValue
    nearest_available: FilterValue
    unlocks: int


@dataclass(frozen=True, slots=True)
class SearchResult:
    matches: tuple[Match, ...]
    blocked_by: tuple[Blocker, ...]
    unverifiable_allergies: tuple[str, ...]
    assumptions: tuple[str, ...]
    budget_hint: str | None = None


def _failures(match: Match, filters: SearchFilters) -> dict[SoftFilter, FilterValue]:
    dish = match.candidate.dish
    cuisine = match.candidate.restaurant.cuisine
    failures: dict[SoftFilter, FilterValue] = {}
    if filters.max_price is not None and dish.price > filters.max_price:
        failures["max_price"] = dish.price
    if filters.max_eta_minutes is not None and match.eta_minutes > filters.max_eta_minutes:
        failures["max_eta_minutes"] = match.eta_minutes
    if filters.min_spice is not None and dish.spice_level < filters.min_spice:
        failures["min_spice"] = dish.spice_level
    if filters.max_spice is not None and dish.spice_level > filters.max_spice:
        failures["max_spice"] = dish.spice_level
    rating = match.candidate.restaurant.rating
    if filters.min_rating is not None and rating < filters.min_rating:
        failures["min_rating"] = rating
    if filters.cuisine is not None and cuisine.casefold() != filters.cuisine.strip().casefold():
        failures["cuisine"] = cuisine
    return failures


def _blockers(
    excluded: dict[SoftFilter, list[FilterValue]], filters: SearchFilters
) -> tuple[Blocker, ...]:
    result = []
    for name in SOFT_FILTERS:
        values = excluded.get(name, [])
        yours: FilterValue | None = getattr(filters, name)
        if yours is None or not values:
            continue
        if name == "cuisine":
            frequency = Counter(str(value) for value in values)
            nearest: FilterValue = min(frequency, key=lambda value: (-frequency[value], value))
        elif name in {"min_rating", "min_spice"}:
            nearest = max(value for value in values if not isinstance(value, str))
        else:
            nearest = min(value for value in values if not isinstance(value, str))
        result.append(Blocker(name, yours, nearest, len(values)))
    return tuple(result)


def _rank(matches: list[Match], rules: CatalogRules, budget: int | None) -> tuple[Match, ...]:
    if not matches:
        return ()
    weights = rules.ranking
    min_eta = min(row.eta_minutes for row in matches)
    max_eta = max(row.eta_minutes for row in matches)
    min_price = min(row.order_total for row in matches)
    max_price = max(row.order_total for row in matches)

    def score(row: Match) -> tuple[float, str]:
        candidate = row.candidate
        price_fit = (
            1 - abs(budget - row.order_total) / max(budget, row.order_total)
            if budget is not None and budget > 0
            else (max_price - row.order_total) / max(1, max_price - min_price)
        )
        eta_fit = (max_eta - row.eta_minutes) / max(1, max_eta - min_eta)
        value = (
            weights.rating * (candidate.dish.rating / 5)
            + weights.eta * eta_fit
            + weights.price_fit * price_fit
            + weights.past_order_affinity * candidate.past_order_affinity
        )
        return -value, candidate.dish.id

    return tuple(sorted(matches, key=score))


def search(
    candidates: Iterable[SearchCandidate],
    subject: Subject,
    contract: IntentContract,
    filters: SearchFilters,
    clock: Clock,
    options: PolicyOptions,
    rules: CatalogRules,
) -> SearchResult:
    """Explain only candidates that pass the persisted contract and every other filter."""
    matches: list[Match] = []
    cheapest: Match | None = None
    excluded: dict[SoftFilter, list[FilterValue]] = {}
    assumptions: list[str] = []
    if filters.light:
        cuisines = ", ".join(rules.light.cuisines)
        assumptions.append(
            f"Light means spice at most {rules.light.max_spice}, in {cuisines} cuisine."
        )
    if subject.destination.source == "city_centroid":
        assumptions.append("Delivery estimates use the city's restaurant centroid.")
    for candidate in candidates:
        assessment = assess_cart(
            [CartLine(dish=candidate.dish, quantity=filters.quantity)],
            candidate.restaurant,
            subject,
            contract,
            clock,
            options,
        )
        if assessment.estimate is None or any(v.rule != "max_total" for v in assessment.violations):
            continue
        if filters.light and (
            candidate.dish.spice_level > rules.light.max_spice
            or candidate.restaurant.cuisine not in rules.light.cuisines
        ):
            continue
        match = Match(
            candidate,
            assessment.estimate.total_minutes,
            assessment.totals.total,
            assessment.estimate.approximate,
        )
        failures = _failures(match, filters)
        if assessment.violations:
            if not failures and (cheapest is None or match.order_total < cheapest.order_total):
                cheapest = match
        elif not failures:
            matches.append(match)
        elif len(failures) == 1:
            name, value = next(iter(failures.items()))
            excluded.setdefault(name, []).append(value)

    hint = None
    if not matches and cheapest:
        hint = (
            f"The lowest matching total is ₹{cheapest.order_total} for "
            f"{cheapest.candidate.dish.name}."
        )
    return SearchResult(
        _rank(matches, rules, contract.max_total or subject.default_budget),
        () if matches else _blockers(excluded, filters),
        tuple(sorted(subject.allergies.unverifiable | contract.unverifiable_allergies)),
        tuple(assumptions),
        hint,
    )
