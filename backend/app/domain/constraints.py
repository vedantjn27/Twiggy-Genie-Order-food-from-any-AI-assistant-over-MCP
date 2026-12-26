"""Canonical allergies and ordering constraints shared across transports."""

from dataclasses import dataclass
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.catalog import Allergen
from app.domain.rules import AllergenRules
from app.domain.sanitize import display_text

CANONICAL_ALLERGENS: dict[str, Allergen] = {tag: tag for tag in get_args(Allergen.__value__)}


@dataclass(frozen=True, slots=True)
class Allergies:
    declared: frozenset[Allergen] = frozenset()
    unverifiable: frozenset[str] = frozenset()


def normalize_allergies(values: list[str], rules: AllergenRules) -> Allergies:
    declared: set[Allergen] = set()
    unknown: set[str] = set()
    for value in values:
        term = display_text(value).casefold().replace("-", " ").replace("_", " ")
        term = " ".join(term.split())
        if not term or len(term) > 120:
            raise ValueError("Allergy names must contain between 1 and 120 characters.")
        tag = CANONICAL_ALLERGENS.get(term.replace(" ", "_"))
        if tag is not None:
            declared.add(tag)
        declared.update(rules.aliases.get(term, ()))
        unknown.update(rules.unverifiable.get(term, ()))
        if tag is None and term not in rules.aliases and term not in rules.unverifiable:
            unknown.add(term)
    return Allergies(frozenset(declared), frozenset(unknown))


type PositiveInt = Annotated[int, Field(strict=True, gt=0)]
type Spice = Annotated[int, Field(strict=True, ge=0, le=5)]
type Diet = Literal["veg", "jain", "eggetarian", "nonveg"]


def stricter_diet(first: Diet | None, second: Diet | None) -> Diet | None:
    # All four diets form a nested set, with Jain the most restrictive.
    order: tuple[Diet, ...] = ("jain", "veg", "eggetarian", "nonveg")
    return next((diet for diet in order if diet in (first, second)), None)


class IntentContract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    max_total: PositiveInt | None = None
    diet: Diet | None = None
    max_eta_minutes: PositiveInt | None = None
    min_spice: Spice | None = None
    max_spice: Spice | None = None
    exclude_allergens: frozenset[Allergen] = frozenset()
    unverifiable_allergies: frozenset[str] = frozenset()

    @model_validator(mode="after")
    def validate_spice_range(self) -> "IntentContract":
        if (
            self.min_spice is not None
            and self.max_spice is not None
            and self.min_spice > self.max_spice
        ):
            raise ValueError("Minimum spice exceeds maximum spice. Which limit should apply?")
        return self


def _tighten(left: int | None, right: int | None, *, lower: bool) -> int | None:
    if left is None:
        return right
    if right is None:
        return left
    return min(left, right) if lower else max(left, right)


def tighten(existing: IntentContract, requested: IntentContract) -> IntentContract:
    return IntentContract(
        diet=stricter_diet(existing.diet, requested.diet),
        max_total=_tighten(existing.max_total, requested.max_total, lower=True),
        max_eta_minutes=_tighten(existing.max_eta_minutes, requested.max_eta_minutes, lower=True),
        min_spice=_tighten(existing.min_spice, requested.min_spice, lower=False),
        max_spice=_tighten(existing.max_spice, requested.max_spice, lower=True),
        exclude_allergens=existing.exclude_allergens | requested.exclude_allergens,
        unverifiable_allergies=existing.unverifiable_allergies | requested.unverifiable_allergies,
    )
