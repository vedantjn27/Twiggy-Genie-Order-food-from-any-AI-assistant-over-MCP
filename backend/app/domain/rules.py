"""Load and validate domain rules from the backend configuration directory."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.core.config import BACKEND_ROOT
from app.domain.catalog import Allergen

CONFIG_DIR = BACKEND_ROOT / "config"


class RuleConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False, strict=True)


class AllergenRules(RuleConfig):
    aliases: dict[str, list[Allergen]]
    unverifiable: dict[str, list[str]]


class LanguageRules(RuleConfig):
    city_aliases: dict[str, str]
    number_words: dict[str, Annotated[int, Field(gt=0, le=1000)]]
    dish_terms: dict[str, str]


@lru_cache(maxsize=1)
def language_rules() -> LanguageRules:
    return load_rules(CONFIG_DIR / "language.yaml", LanguageRules)


class LightRules(RuleConfig):
    max_spice: int = Field(ge=0, le=5)
    cuisines: list[str] = Field(min_length=1)


class RankingWeights(RuleConfig):
    rating: float = Field(ge=0)
    eta: float = Field(ge=0)
    price_fit: float = Field(ge=0)
    past_order_affinity: float = Field(ge=0)

    @model_validator(mode="after")
    def validate_weights(self) -> "RankingWeights":
        if self.rating + self.eta + self.price_fit + self.past_order_affinity <= 0:
            raise ValueError("At least one ranking weight must be positive.")
        return self


class LifecycleRules(RuleConfig):
    accepted_prep_fraction: float = Field(gt=0, lt=1)
    preparing_prep_fraction: float = Field(gt=0, lt=1)

    @model_validator(mode="after")
    def validate_sequence(self) -> "LifecycleRules":
        if self.accepted_prep_fraction >= self.preparing_prep_fraction:
            raise ValueError("Acceptance must occur before preparation.")
        return self


class CatalogRules(RuleConfig):
    spicy_min: int = Field(ge=0, le=5)
    cuisine_aliases: dict[str, str] = Field(default_factory=dict)
    ingredient_aliases: dict[str, str] = Field(default_factory=dict)
    light: LightRules
    ranking: RankingWeights
    lifecycle: LifecycleRules


def load_rules[Config: BaseModel](path: Path, model: type[Config]) -> Config:
    return model.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
