from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.models.enums import ProviderType
from app.schemas.common import Latitude, Longitude, Money, ORMModel, Rating
from app.schemas.location import CategoryOut, TownOut


class ProviderProfileIn(BaseModel):
    business_name: str = Field(min_length=2, max_length=150)
    provider_type: ProviderType = ProviderType.INDIVIDUAL
    description: str | None = Field(default=None, max_length=2000)
    address: str | None = Field(default=None, max_length=255)
    supports_home_visit: bool = True
    supports_shop_visit: bool = False
    town_id: int | None = None
    latitude: Latitude | None = None
    longitude: Longitude | None = None

    @model_validator(mode="after")
    def _validate(self) -> "ProviderProfileIn":
        if not (self.supports_home_visit or self.supports_shop_visit):
            raise ValueError("support at least one of home visit or shop visit")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be given together")
        if self.latitude is None and self.town_id is None:
            raise ValueError("give your location (latitude/longitude) or a town")
        return self


class ProviderServiceIn(BaseModel):
    category_id: int
    price_min: Money
    price_max: Money

    @model_validator(mode="after")
    def _validate(self) -> "ProviderServiceIn":
        if self.price_max < self.price_min:
            raise ValueError("price_max must be greater than or equal to price_min")
        return self


class ProviderServiceUpdate(BaseModel):
    price_min: Money
    price_max: Money

    @model_validator(mode="after")
    def _validate(self) -> "ProviderServiceUpdate":
        if self.price_max < self.price_min:
            raise ValueError("price_max must be greater than or equal to price_min")
        return self


class ProviderServiceOut(ORMModel):
    provider_service_id: int
    category: CategoryOut
    price_min: Money
    price_max: Money


class ProviderBrief(ORMModel):
    provider_id: int
    business_name: str
    provider_type: ProviderType
    avg_rating: Rating
    review_count: int
    is_verified: bool


class ProviderOut(ProviderBrief):
    user_id: int
    description: str | None
    address: str | None
    supports_home_visit: bool
    supports_shop_visit: bool
    latitude: float | None
    longitude: float | None
    town: TownOut | None
    services: list[ProviderServiceOut]
    created_at: datetime


class ProviderSearchResult(ProviderOut):
    distance_km: float | None = None
