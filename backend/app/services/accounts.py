"""Typed input and output for account, profile, and token operations."""

from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, model_validator

from app.domain.catalog import Allergen, CatalogText
from app.domain.policy import Diet
from app.domain.sanitize import display_text

type Scope = Literal["web", "mcp", "chat"]
type TokenKind = Literal["refresh", "mcp", "eval", "loopback"]
type AllergyLabels = Annotated[list[CatalogText], Field(max_length=40)]
type Budget = Annotated[int, Field(strict=True, gt=0, le=2**63 - 1)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Signup(Input):
    email: EmailStr
    name: CatalogText
    password: Annotated[SecretStr, Field(min_length=15, max_length=128)]


class Login(Input):
    email: EmailStr
    password: Annotated[SecretStr, Field(min_length=1, max_length=128)]


class Address(Input):
    line: Annotated[str, Field(max_length=300)]
    lat: float | None = Field(default=None, ge=-90, le=90, strict=True)
    lng: float | None = Field(default=None, ge=-180, le=180, strict=True)

    @model_validator(mode="after")
    def validate_address(self) -> Self:
        self.line = display_text(self.line)
        if not self.line:
            raise ValueError("Enter an address.")
        if (self.lat is None) != (self.lng is None):
            raise ValueError("Latitude and longitude must be provided together.")
        return self


class ProfileUpdate(Input):
    name: CatalogText | None = None
    diet: Diet
    city: CatalogText
    allergens: AllergyLabels = Field(default_factory=list)
    address: Address | None = None
    default_budget: Budget | None = None


class EvalProfile(Input):
    diet: Diet
    city: CatalogText
    allergens: AllergyLabels = Field(default_factory=list)
    budget: Budget | None = None


class ProfileSettings(BaseModel):
    phone_approval: bool = False


class PhoneApproval(Input):
    phone_approval: bool = Field(strict=True)


class StoredAddress(Address):
    source: Literal["user_coordinates", "city_centroid"] | None = None


class Profile(BaseModel):
    id: str
    name: str
    email: str | None = None
    diet: Diet | None = None
    city: str | None = None
    address: StoredAddress | None = None
    allergens: list[Allergen] = Field(default_factory=list)
    unverifiable_allergies: list[str] = Field(default_factory=list)
    default_budget: int | None = None
    profile_version: int = 0
    settings: ProfileSettings = Field(default_factory=ProfileSettings)


class Account(Profile):
    password_hash: SecretStr | None = None
    is_eval: bool = False
    expires_at: datetime | None = None


class AccessResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int


class TokenLabel(Input):
    label: CatalogText


class TokenInfo(BaseModel):
    id: str
    label: str
    created_at: datetime
    expires_at: datetime


class Revocation(Input):
    id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]


class CreatedToken(TokenInfo):
    token: str


class TokenPage(BaseModel):
    items: list[TokenInfo]
    next_cursor: str | None


class EvalToken(BaseModel):
    token: str
