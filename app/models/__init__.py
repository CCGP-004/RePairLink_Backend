"""Import every model here so Base.metadata knows about all tables (used by Alembic)."""

from app.models.category import ServiceCategory
from app.models.location import Town
from app.models.moderation import AdminLog, Inquiry, Report
from app.models.notification import Notification
from app.models.provider import ProviderService, ServiceProvider
from app.models.request import InspectionFee, Review, ServiceRequest
from app.models.user import User

__all__ = [
    "AdminLog",
    "Inquiry",
    "InspectionFee",
    "Notification",
    "ProviderService",
    "Report",
    "Review",
    "ServiceCategory",
    "ServiceProvider",
    "ServiceRequest",
    "Town",
    "User",
]
