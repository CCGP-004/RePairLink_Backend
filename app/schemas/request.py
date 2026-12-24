from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.models.enums import FulfillmentMode, LocationSource, RequestStatus
from app.schemas.common import Latitude, Longitude, Money, ORMModel
from app.schemas.location import CategoryOut, TownOut
from app.schemas.provider import ProviderBrief
from app.schemas.user import ContactOut, PersonBrief


class ServiceRequestCreate(BaseModel):
    provider_id: int
    category_id: int
    fulfillment_mode: FulfillmentMode
    location_source: LocationSource
    latitude: Latitude | None = None
    longitude: Longitude | None = None
    town_id: int | None = Field(
        default=None, description="Required when location_source is 'manual' (e.g. Matale)."
    )
    address: str | None = Field(default=None, max_length=255)
    is_emergency: bool = False
    description: str = Field(min_length=5, max_length=2000)

    @model_validator(mode="after")
    def _validate_location(self) -> "ServiceRequestCreate":
        if self.location_source == LocationSource.GPS:
            if self.latitude is None or self.longitude is None:
                raise ValueError("latitude and longitude are required for a GPS location")
        elif self.town_id is None:
            raise ValueError("town_id is required when the town is selected manually")
        return self


class RejectIn(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class InspectionFeeCreate(BaseModel):
    amount: Money = Field(gt=0, le=Decimal("10000000"))
    reason: str = Field(min_length=3, max_length=500, examples=["Travel cost for a 2-day job"])
    is_multi_day_job: bool = True


class InspectionFeeOut(ORMModel):
    fee_id: int
    request_id: int
    provider_id: int
    amount: Money
    reason: str
    is_multi_day_job: bool
    created_at: datetime


class ReviewCreate(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=1000)


class ReviewOut(ORMModel):
    review_id: int
    request_id: int
    customer_id: int
    provider_id: int
    rating: int
    comment: str | None
    created_at: datetime


class ProviderReviewOut(ReviewOut):
    customer: PersonBrief


class ServiceRequestOut(ORMModel):
    request_id: int
    customer: PersonBrief
    provider: ProviderBrief
    category: CategoryOut
    town: TownOut | None
    fulfillment_mode: FulfillmentMode
    location_source: LocationSource
    latitude: float | None
    longitude: float | None
    address: str | None
    is_emergency: bool
    description: str
    status: RequestStatus
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime


class ServiceRequestDetail(ServiceRequestOut):
    inspection_fees: list[InspectionFeeOut]
    total_inspection_fee: Money
    review: ReviewOut | None
    # Contact details are only revealed after the provider accepts (UC04).
    customer_contact: ContactOut | None = None
    provider_contact: ContactOut | None = None
