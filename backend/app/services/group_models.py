"""Group credentials and dietary records stay in the expiring group document."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, SecretStr

from app.domain.catalog import Allergen, CatalogText, DishId, RestaurantId
from app.domain.constraints import Diet
from app.domain.receipt import SafetyReceipt
from app.services.accounts import AllergyLabels
from app.services.commerce_models import CheckoutSnapshot, PublicId, Quantity, StrictBody

type Version = Annotated[int, Field(strict=True, ge=0)]


class CreateGroup(StrictBody):
    restaurant_id: RestaurantId


class JoinGroup(StrictBody):
    code: SecretStr = Field(min_length=16, max_length=128)
    name: CatalogText
    diet: Diet
    allergens: AllergyLabels = Field(default_factory=list)


class Member(BaseModel):
    id: PublicId
    name: str
    diet: Diet
    allergens: list[Allergen]
    unknown: list[str]
    token_hash: str | None = None


class GroupItem(StrictBody):
    member_id: PublicId
    dish_id: DishId
    quantity: Quantity
    shared: bool = False


class Edit(StrictBody):
    dish_id: DishId
    quantity: Quantity
    shared: bool = False
    expected_version: Version


class Change(StrictBody):
    expected_version: Version


class PreviewInput(Change):
    acknowledge_unverifiable: bool = Field(default=False, strict=True)


class Confirm(StrictBody):
    confirmation_id: SecretStr = Field(min_length=16, max_length=128)
    acknowledged_total: Quantity | None = None


class Approval(BaseModel):
    digest: str
    expires_at: datetime
    snapshot_hash: str
    profile_version: int


class Group(BaseModel):
    id: PublicId
    host_user_id: PublicId
    restaurant_id: RestaurantId
    code_hash: str
    expires_at: datetime
    members: list[Member]
    items: list[GroupItem] = Field(default_factory=list)
    version: int = 0
    status: Literal["OPEN", "LOCKED", "PLACED"] = "OPEN"
    approval: Approval | None = None
    order_id: PublicId | None = None


class Participant(BaseModel):
    id: PublicId
    name: str


class Conflict(BaseModel):
    member_id: PublicId
    dish_id: DishId | None = None
    code: str


class GroupView(BaseModel):
    id: PublicId
    restaurant_id: RestaurantId
    restaurant: str
    expires_at: datetime
    members: list[Participant]
    items: list[GroupItem]
    version: int
    status: str
    my_member_id: PublicId
    is_host: bool
    conflicts: list[Conflict]
    order_id: PublicId | None


class Created(BaseModel):
    group: GroupView
    code: str


class Joined(BaseModel):
    group: GroupView
    token: str


class Split(BaseModel):
    member_id: PublicId
    amount: int


class GroupPreview(BaseModel):
    snapshot: CheckoutSnapshot
    receipt: SafetyReceipt
    split: list[Split]
    confirmation_id: str
    expires_at: datetime
    requires_ack: bool
    total: int


class GroupMenuItem(BaseModel):
    dish_id: DishId
    name: str
    price: int
    shared_allowed: bool


class GroupMenu(BaseModel):
    items: list[GroupMenuItem]
    unverifiable_allergies: list[str]
