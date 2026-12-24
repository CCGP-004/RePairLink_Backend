from enum import StrEnum

from sqlalchemy import Enum as SAEnum


class UserRole(StrEnum):
    CUSTOMER = "customer"
    PROVIDER = "provider"
    ADMIN = "admin"


class ProviderType(StrEnum):
    INDIVIDUAL = "individual"
    COMPANY = "company"


class FulfillmentMode(StrEnum):
    HOME_VISIT = "home_visit"
    SHOP_VISIT = "shop_visit"


class LocationSource(StrEnum):
    GPS = "gps"
    MANUAL = "manual"


class RequestStatus(StrEnum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    COMPLETED = "completed"


class ReportStatus(StrEnum):
    OPEN = "open"
    UNDER_REVIEW = "under_review"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class InquiryStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    RESOLVED = "resolved"


def enum_type(enum_cls: type[StrEnum]) -> SAEnum:
    """Store enums as their string values in a VARCHAR column (portable, migration-friendly)."""
    return SAEnum(
        enum_cls,
        native_enum=False,
        length=20,
        values_callable=lambda members: [m.value for m in members],
        validate_strings=True,
    )
