"""Single policy engine for dish selection and complete orders."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, time
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict

from app.core.clock import Clock
from app.core.config import Settings
from app.domain.catalog import Dish, Restaurant, VegType
from app.domain.constraints import (
    Allergies,
    IntentContract,
    PositiveInt,
    stricter_diet,
)
from app.domain.constraints import Diet as Diet
from app.domain.eta import DeliveryEstimate, Destination, estimate_delivery

type Rule = Literal[
    "cart",
    "restaurant",
    "diet",
    "allergen",
    "city",
    "open",
    "min_spice",
    "max_spice",
    "max_total",
    "max_eta_minutes",
]

DIETS: dict[Diet, frozenset[VegType]] = {
    "veg": frozenset({"veg"}),
    "jain": frozenset({"veg"}),
    "eggetarian": frozenset({"veg", "egg"}),
    "nonveg": frozenset({"veg", "egg", "nonveg"}),
}
RESTAURANT_TIME_ZONE = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True, slots=True)
class Subject:
    city: str
    diet: Diet
    destination: Destination
    allergies: Allergies = Allergies()
    default_budget: int | None = None


class CartLine(BaseModel):
    model_config = ConfigDict(frozen=True)

    dish: Dish
    quantity: PositiveInt


@dataclass(frozen=True, slots=True)
class PolicyOptions:
    enforce_open_hours: bool
    road_factor: float
    avg_speed_kmph: float
    delivery_fee: int
    tax_percent: float
    high_value_threshold: int

    @classmethod
    def from_settings(cls, settings: Settings) -> "PolicyOptions":
        return cls(
            enforce_open_hours=settings.enforce_open_hours,
            road_factor=settings.road_factor,
            avg_speed_kmph=settings.avg_speed_kmph,
            delivery_fee=settings.delivery_fee,
            tax_percent=settings.tax_percent,
            high_value_threshold=settings.high_value_threshold,
        )


@dataclass(frozen=True, slots=True)
class Violation:
    rule: Rule
    code: str
    detail: str
    dish_id: str | None = None


@dataclass(frozen=True, slots=True)
class Totals:
    subtotal: int
    delivery_fee: int
    tax: int

    @property
    def total(self) -> int:
        return self.subtotal + self.delivery_fee + self.tax


@dataclass(frozen=True, slots=True)
class Assessment:
    violations: tuple[Violation, ...]
    totals: Totals
    estimate: DeliveryEstimate | None
    unverifiable_allergies: frozenset[str]
    over_default_budget: bool
    requires_high_value_ack: bool

    @property
    def requires_allergy_ack(self) -> bool:
        return bool(self.unverifiable_allergies)


def price_cart(lines: Sequence[CartLine], options: PolicyOptions) -> Totals:
    subtotal = sum(line.dish.price * line.quantity for line in lines)
    tax = (Decimal(subtotal) * Decimal(str(options.tax_percent)) / 100).quantize(
        Decimal(1), rounding=ROUND_HALF_UP
    )
    return Totals(subtotal, options.delivery_fee if lines else 0, int(tax))


def restaurant_is_open(restaurant: Restaurant, now: datetime, *, enforce_hours: bool) -> bool:
    if not restaurant.is_open or not enforce_hours:
        return restaurant.is_open
    opening_text, closing_text = restaurant.open_hours.split("-")
    opening, closing = time.fromisoformat(opening_text), time.fromisoformat(closing_text)
    if now.utcoffset() is None:
        raise ValueError("Restaurant hours require a timezone-aware instant.")
    local = now.astimezone(RESTAURANT_TIME_ZONE).time()
    if opening < closing:
        return opening <= local < closing
    if opening > closing:
        return local >= opening or local < closing
    return False


def _check_dish(
    dish: Dish, restaurant: Restaurant, subject: Subject, contract: IntentContract
) -> list[Violation]:
    failures: list[Violation] = []
    if dish.restaurant_id != restaurant.id:
        failures.append(
            Violation("restaurant", "CART_RESTAURANT_CONFLICT", "Wrong restaurant.", dish.id)
        )
    diet = stricter_diet(subject.diet, contract.diet) or subject.diet
    if dish.veg_type not in DIETS[diet] or (diet == "jain" and not dish.jain_friendly):
        failures.append(Violation("diet", "DIET_BLOCKED", f"Diet: {diet}.", dish.id))
    declared = sorted(
        set(dish.allergens) & (subject.allergies.declared | contract.exclude_allergens)
    )
    if declared:
        detail = f"Declared allergens: {', '.join(declared)}."
        failures.append(Violation("allergen", "ALLERGEN_BLOCKED", detail, dish.id))
    spice_limits: tuple[tuple[Rule, int | None, bool], ...] = (
        (
            "min_spice",
            contract.min_spice,
            contract.min_spice is not None and dish.spice_level < contract.min_spice,
        ),
        (
            "max_spice",
            contract.max_spice,
            contract.max_spice is not None and dish.spice_level > contract.max_spice,
        ),
    )
    for rule, limit, outside in spice_limits:
        if outside:
            failures.append(
                Violation(
                    rule,
                    "CONSTRAINT_VIOLATION",
                    f"Spice {dish.spice_level}; limit {limit}.",
                    dish.id,
                )
            )
    return failures


def assess_cart(
    lines: Sequence[CartLine],
    restaurant: Restaurant,
    subject: Subject,
    contract: IntentContract,
    clock: Clock,
    options: PolicyOptions,
) -> Assessment:
    failures: list[Violation] = []
    if not lines:
        failures.append(Violation("cart", "CART_EMPTY", "Add a dish before checking out."))
    if restaurant.city != subject.city:
        failures.append(
            Violation("city", "OUT_OF_CITY", "Restaurant is outside the delivery city.")
        )
    if not restaurant_is_open(restaurant, clock.now(), enforce_hours=options.enforce_open_hours):
        failures.append(Violation("open", "RESTAURANT_CLOSED", "Restaurant is closed."))
    for line in lines:
        failures.extend(_check_dish(line.dish, restaurant, subject, contract))
    totals = price_cart(lines, options)
    estimate = (
        estimate_delivery(
            restaurant,
            subject.destination,
            max(line.dish.prep_minutes for line in lines),
            road_factor=options.road_factor,
            avg_speed_kmph=options.avg_speed_kmph,
        )
        if lines
        else None
    )
    if contract.max_total is not None and totals.total > contract.max_total:
        detail = f"Order total ₹{totals.total} exceeds ₹{contract.max_total}."
        failures.append(Violation("max_total", "CONSTRAINT_VIOLATION", detail))
    if (
        estimate is not None
        and contract.max_eta_minutes is not None
        and estimate.total_minutes > contract.max_eta_minutes
    ):
        detail = f"Estimated {estimate.total_minutes} min exceeds {contract.max_eta_minutes} min."
        failures.append(Violation("max_eta_minutes", "CONSTRAINT_VIOLATION", detail))
    return Assessment(
        tuple(failures),
        totals,
        estimate,
        subject.allergies.unverifiable | contract.unverifiable_allergies,
        subject.default_budget is not None and totals.total > subject.default_budget,
        totals.total > options.high_value_threshold,
    )


def evaluate(
    dish: Dish,
    restaurant: Restaurant,
    subject: Subject,
    contract: IntentContract,
    clock: Clock,
    options: PolicyOptions,
) -> list[Violation]:
    return list(
        assess_cart(
            [CartLine(dish=dish, quantity=1)], restaurant, subject, contract, clock, options
        ).violations
    )
