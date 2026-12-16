"""Validated API schemas for products, offers, and comparisons."""

from datetime import datetime
from decimal import Decimal
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, field_validator


class PriceOffer(BaseModel):
    """A sample offer for one product from a retailer."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1, max_length=40)
    store: str = Field(min_length=1, max_length=80)
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="PKR", pattern=r"^[A-Z]{3}$")
    stock_status: Literal["In stock", "Limited stock", "Out of stock"] = "In stock"
    product_url: str | None = Field(default=None, max_length=2048)

    @field_validator("product_url")
    @classmethod
    def product_url_must_be_safe_http_url(cls, value: str | None) -> str | None:
        if value is None:
            return value
        parsed = urlsplit(value)
        if (
            parsed.scheme.lower() not in {"http", "https"}
            or not parsed.netloc
            or parsed.username is not None
            or parsed.password is not None
        ):
            raise ValueError("Product URLs must be valid HTTP or HTTPS links.")
        return value


class Product(BaseModel):
    """A catalog product and its available sample offers."""

    model_config = ConfigDict(frozen=True)

    id: str = Field(min_length=1, max_length=40)
    name: str = Field(min_length=2, max_length=120)
    brand: str = Field(min_length=1, max_length=80)
    category: str = Field(min_length=1, max_length=60)
    description: str = Field(min_length=5, max_length=400)
    offers: list[PriceOffer] = Field(min_length=1, max_length=20)


class ProductSummary(BaseModel):
    """Compact product representation used in catalog cards."""

    id: str
    name: str
    brand: str
    category: str
    description: str
    lowest_price: Decimal
    offer_count: int
    is_available: bool


class CatalogResponse(BaseModel):
    items: list[ProductSummary]
    total: int
    categories: list[str]
    brands: list[str]
    data_notice: str


class ProductDetailResponse(BaseModel):
    product: ProductSummary
    offers: list[PriceOffer]
    data_notice: str


class ComparisonRequest(BaseModel):
    product_ids: list[str] = Field(min_length=2, max_length=4)

    @field_validator("product_ids")
    @classmethod
    def product_ids_must_be_unique(cls, values: list[str]) -> list[str]:
        if len(values) != len(set(values)):
            raise ValueError("Select each product only once.")
        return values


class ComparisonItem(BaseModel):
    product: ProductSummary
    best_offer: PriceOffer
    offers: list[PriceOffer]
    price_spread: Decimal


class ComparisonResponse(BaseModel):
    items: list[ComparisonItem]
    currency: str = "PKR"
    total_lowest_price: Decimal
    total_highest_price: Decimal
    potential_savings: Decimal
    data_notice: str


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str



class PriceHistoryPoint(BaseModel):
    offer_id: str
    store: str
    price: Decimal
    currency: str
    recorded_at: datetime



class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=10, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if "@" not in normalized or "." not in normalized.rsplit("@", 1)[-1]:
            raise ValueError("Enter a valid email address.")
        return normalized


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserPublic(BaseModel):
    id: int
    email: str
    created_at: datetime
    is_admin: bool = False


class AuthResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    user: UserPublic


class WishlistItem(BaseModel):
    product: ProductSummary
    saved_at: datetime


class WishlistResponse(BaseModel):
    items: list[WishlistItem]


class PriceAlertCreate(BaseModel):
    product_id: str = Field(min_length=1, max_length=40)
    target_price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="PKR", pattern=r"^[A-Z]{3}$")


class PriceAlertResponse(BaseModel):
    id: int
    product_id: str
    product_name: str
    target_price: Decimal
    currency: str
    is_active: bool
    triggered_at: datetime | None
    created_at: datetime


class NotificationResponse(BaseModel):
    id: int
    alert_id: int | None
    message: str
    created_at: datetime
    read_at: datetime | None
