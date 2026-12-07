"""ORM model registry — importing this package registers all tables."""
from app.models.base import Base
from app.models.models import (
    AlertChannel,
    ApiKey,
    CheckResult,
    Incident,
    IncidentUpdate,
    MaintenanceWindow,
    Membership,
    Monitor,
    Organization,
    OrgInvite,
    StatusSubscriber,
    User,
    WebhookEndpoint,
)

__all__ = [
    "AlertChannel",
    "ApiKey",
    "Base",
    "CheckResult",
    "Incident",
    "IncidentUpdate",
    "MaintenanceWindow",
    "Membership",
    "Monitor",
    "OrgInvite",
    "Organization",
    "StatusSubscriber",
    "User",
    "WebhookEndpoint",
]
