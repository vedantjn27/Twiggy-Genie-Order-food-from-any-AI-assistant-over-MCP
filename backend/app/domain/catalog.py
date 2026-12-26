"""Validated catalog models shared by policy and persistence."""

from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints

from app.domain.sanitize import display_text

type Allergen = Literal["dairy", "gluten", "soy", "egg", "peanut", "tree_nut", "shellfish"]
type VegType = Literal["veg", "egg", "nonveg"]
type RestaurantId = Annotated[str, StringConstraints(pattern=r"^R[0-9]{3}$")]
type DishId = Annotated[str, StringConstraints(pattern=r"^D[0-9]{4}$")]


def clean_text(value: object) -> object:
    return display_text(value) if isinstance(value, str) else value


type CatalogText = Annotated[str, Field(min_length=1, max_length=120), BeforeValidator(clean_text)]
type Rating = Annotated[float, Field(ge=0, le=5)]


class Restaurant(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: RestaurantId
    name: CatalogText
    city: CatalogText
    cuisine: CatalogText
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    rating: Rating
    open_hours: str = Field(
        pattern=r"^(?:[01][0-9]|2[0-3]):[0-5][0-9]-(?:[01][0-9]|2[0-3]):[0-5][0-9]$"
    )
    is_open: bool
    price_band: int = Field(ge=1, le=4)


class Dish(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")

    id: DishId
    restaurant_id: RestaurantId
    name: CatalogText
    veg_type: VegType
    jain_friendly: bool
    spice_level: int = Field(ge=0, le=5)
    allergens: list[Allergen]
    price: int = Field(gt=0)
    prep_minutes: int = Field(gt=0)
    rating: Rating


class CatalogRestaurant(Restaurant):
    content_flagged: bool


class CatalogDish(Dish):
    city: CatalogText
    base_name: CatalogText
