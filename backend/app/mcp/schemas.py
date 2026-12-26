"""Public MCP contracts. Only the bearer token supplies user identity."""

from typing import Annotated, Literal

from mcp.server.mcpserver.utilities.func_metadata import ArgModelBase
from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domain.catalog import Allergen, CatalogText, DishId, RestaurantId, VegType
from app.domain.constraints import Diet, IntentContract, PositiveInt, Spice, normalize_allergies
from app.domain.lifecycle import OrderStatus
from app.domain.policy import Violation
from app.domain.rules import AllergenRules
from app.domain.search import Blocker
from app.services.commerce_models import (
    AddItem,
    OrderView,
    PublicId,
    Quantity,
    TimelineEvent,
)


class ToolInput(ArgModelBase):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class ConstraintsInput(ToolInput):
    diet: Diet | None = None
    max_total: PositiveInt | None = None
    max_eta_minutes: PositiveInt | None = None
    min_spice: Spice | None = None
    max_spice: Spice | None = None
    exclude_allergens: list[CatalogText] = Field(default_factory=list, max_length=40)

    @model_validator(mode="after")
    def validate_spice(self) -> "ConstraintsInput":
        IntentContract(min_spice=self.min_spice, max_spice=self.max_spice)
        return self

    def contract(self, rules: AllergenRules) -> IntentContract:
        allergies = normalize_allergies(self.exclude_allergens, rules)
        return IntentContract(
            diet=self.diet,
            max_total=self.max_total,
            max_eta_minutes=self.max_eta_minutes,
            min_spice=self.min_spice,
            max_spice=self.max_spice,
            exclude_allergens=allergies.declared,
            unverifiable_allergies=allergies.unverifiable,
        )


class SearchInput(ToolInput):
    quantity: Annotated[int, Field(strict=True, ge=1, le=1000)] = 1
    light: bool = False
    query: CatalogText | None = None
    cuisine: CatalogText | None = None
    veg_only: bool = False
    max_price: PositiveInt | None = None
    min_rating: Annotated[float, Field(strict=True, ge=0, le=5)] | None = None
    max_eta_minutes: PositiveInt | None = None
    min_spice: Spice | None = None
    max_spice: Spice | None = None
    dish_query: CatalogText | None = None
    open_only: bool = True
    limit: Annotated[int, Field(strict=True, ge=1, le=10)] = 10
    constraints: ConstraintsInput | None = None


class MenuInput(ToolInput):
    restaurant_id: RestaurantId
    dish_query: CatalogText | None = None
    include_blocked: bool = False


class AddInput(ToolInput):
    expected_version: Annotated[int, Field(strict=True, ge=0)] | None = None
    dish_id: DishId
    quantity: Quantity = 1
    mode: Literal["add", "set"] = "add"
    replace_dish_id: DishId | None = None
    replace_cart: bool = False
    constraints: ConstraintsInput | None = None

    def change(self, rules: AllergenRules) -> AddItem:
        return AddItem(
            **self.model_dump(exclude={"constraints"}),
            constraints=self.constraints.contract(rules) if self.constraints else None,
        )


class EmptyInput(ToolInput):
    pass


class PreviewInput(ToolInput):
    acknowledge_unverifiable: bool = Field(default=False, strict=True)
    expected_version: Annotated[int, Field(strict=True, ge=0)] | None = None


class PlaceInput(ToolInput):
    confirmation_id: Annotated[str, Field(min_length=1, max_length=128)]
    acknowledged_total: Quantity | None = None


class TrackInput(ToolInput):
    order_id: PublicId | None = None


class CancelInput(ToolInput):
    order_id: PublicId


class PublicDish(BaseModel):
    id: DishId
    name: str
    price: int
    veg_type: VegType
    jain_friendly: bool
    spice_level: int
    allergens: list[Allergen]
    eta_minutes: int


class RestaurantHit(BaseModel):
    id: RestaurantId
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    matching_dishes: list[PublicDish]


class SearchOutput(BaseModel):
    restaurants: list[RestaurantHit]
    budget_hint: str | None = None
    assumptions: list[str]
    blocked_by: list[Blocker]
    unverifiable_allergies: list[str]


class MenuItem(PublicDish):
    allowed: bool
    blocked_reasons: list[Violation]


class MenuOutput(BaseModel):
    restaurant_id: RestaurantId
    name: str
    dishes: list[MenuItem]
    approximate_eta: bool
    unverifiable_allergies: list[str]


class OrderResult(BaseModel):
    order_id: PublicId
    status: OrderStatus
    eta_minutes: int
    approximate_eta: bool
    simulated: Literal[True] = True

    @classmethod
    def from_order(cls, order: OrderView) -> "OrderResult":
        return cls(
            order_id=order.order_id,
            status=order.status,
            eta_minutes=order.eta_minutes,
            approximate_eta=order.approximate_eta,
        )


class TrackingResult(OrderResult):
    timeline: list[TimelineEvent]
    cancellable: bool
