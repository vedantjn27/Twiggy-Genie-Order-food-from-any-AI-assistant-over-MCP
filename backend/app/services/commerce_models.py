"""Commerce input, persistence, and output contracts."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, computed_field, model_validator

from app.domain.catalog import CatalogDish, CatalogRestaurant, DishId, RestaurantId
from app.domain.constraints import IntentContract
from app.domain.lifecycle import OrderSchedule, OrderStatus
from app.domain.policy import Violation
from app.domain.receipt import SafetyReceipt
from app.domain.search import Blocker

type PublicId = Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]
type Quantity = Annotated[int, Field(strict=True, ge=0)]
type ConstraintKey = Literal[
    "diet",
    "max_total",
    "max_eta_minutes",
    "min_spice",
    "max_spice",
    "exclude_allergens",
    "unverifiable_allergies",
]


class StrictBody(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddItem(StrictBody):
    expected_version: Annotated[int, Field(strict=True, ge=0)] | None = None
    dish_id: DishId
    quantity: Quantity = 1
    mode: Literal["add", "set"] = "add"
    replace_cart: bool = False
    replace_dish_id: DishId | None = None
    constraints: IntentContract | None = None

    @model_validator(mode="after")
    def validate_operation(self) -> "AddItem":
        if self.quantity == 0 and self.mode != "set":
            raise ValueError("An added item requires a positive quantity.")
        if self.quantity == 0 and self.replace_cart:
            raise ValueError("Replacing a cart requires a positive quantity.")
        if self.replace_dish_id is not None and (
            self.replace_cart or self.quantity == 0 or self.replace_dish_id == self.dish_id
        ):
            raise ValueError("A swap needs a different dish and a positive quantity.")
        return self


class SetQuantity(StrictBody):
    quantity: Quantity


class CartState(BaseModel):
    user_id: str
    restaurant_id: RestaurantId | None = None
    items: dict[DishId, int] = Field(default_factory=dict)
    contract: IntentContract = Field(default_factory=IntentContract)
    version: int = 0
    active_confirmation: str | None = None


class Money(BaseModel):
    subtotal: int
    delivery_fee: int
    tax: int
    total: int


class CartItem(BaseModel):
    dish_id: DishId
    name: str
    unit_price: int
    quantity: int
    line_total: int


class CartView(BaseModel):
    restaurant_id: RestaurantId | None
    items: list[CartItem]
    totals: Money
    total: int
    eta_minutes: int | None
    approximate_eta: bool
    contract: IntentContract
    version: int
    warnings: list[str]
    blocked_reasons: list[Violation]


class OrderAddress(BaseModel):
    city: str
    line: str | None
    lat: float
    lng: float
    source: Literal["user_coordinates", "city_centroid"]


class CheckoutSnapshot(BaseModel):
    restaurant_id: RestaurantId
    items: list[CartItem]
    totals: Money
    address: OrderAddress
    eta_minutes: int
    prep_minutes: int
    travel_minutes: int
    approximate_eta: bool


class PreviewRequest(StrictBody):
    acknowledge_unverifiable: bool = Field(default=False, strict=True)


class Preview(CheckoutSnapshot):
    confirmation_id: str
    expires_at: datetime
    total: int
    requires_ack: bool
    receipt: SafetyReceipt


class PlaceRequest(StrictBody):
    confirmation_id: Annotated[str, Field(min_length=1, max_length=128)]
    acknowledged_total: Quantity | None = None


class Confirmation(BaseModel):
    user_id: str
    cart_version: int
    profile_version: int
    snapshot: CheckoutSnapshot
    snapshot_hash: str
    expires_at: datetime
    requires_ack: bool
    acknowledged_unverifiable: bool
    approval_id: PublicId | None = None
    approval_grant_id: PublicId | None = None
    receipt: SafetyReceipt | None = None
    used_at: datetime | None = None
    order_id: PublicId | None = None


class PendingApproval(BaseModel):
    approval_id: PublicId
    snapshot: CheckoutSnapshot
    receipt: SafetyReceipt
    expires_at: datetime
    requires_ack: bool
    total: int
    client_label: str


class ApprovalDecision(StrictBody):
    acknowledged_total: Quantity | None = None
    acknowledge_unverifiable: bool = Field(default=False, strict=True)


class StoredOrder(BaseModel):
    id: PublicId
    user_id: str
    host_items: list[CartItem] | None = None
    snapshot: CheckoutSnapshot
    schedule: OrderSchedule
    receipt: SafetyReceipt
    cancelled_at: datetime | None = None


class TimelineEvent(BaseModel):
    status: OrderStatus
    at: datetime
    reached: bool


class OrderView(BaseModel):
    order_id: PublicId
    status: OrderStatus
    restaurant_id: RestaurantId
    items: list[CartItem]
    totals: Money
    total: int
    address: OrderAddress
    placed_at: datetime
    eta_minutes: int
    approximate_eta: bool
    timeline: list[TimelineEvent]
    receipt: SafetyReceipt
    cancellable: bool
    simulated: Literal[True] = True


class OrderPage(BaseModel):
    items: list[OrderView]
    next_cursor: PublicId | None


class DishMatch(BaseModel):
    dish: CatalogDish
    eta_minutes: int


class CatalogRestaurantResult(BaseModel):
    restaurant: CatalogRestaurant

    @computed_field  # type: ignore[prop-decorator]
    @property
    def description(self) -> str | None:
        if self.restaurant.content_flagged:
            return f"{self.restaurant.cuisine} restaurant in {self.restaurant.city}."
        return None


class RestaurantMatch(CatalogRestaurantResult):
    open_now: bool
    matching_dishes: list[DishMatch]


class RestaurantPage(BaseModel):
    restaurants: list[RestaurantMatch]
    budget_hint: str | None = None
    next_cursor: RestaurantId | None
    assumptions: list[str]
    blocked_by: list[Blocker]
    unverifiable_allergies: list[str]


class MenuDish(BaseModel):
    dish: CatalogDish
    allowed: bool
    blocked_reasons: list[Violation]
    eta_minutes: int


class Menu(CatalogRestaurantResult):
    dishes: list[MenuDish]
    unverifiable_allergies: list[str]
    approximate_eta: bool
