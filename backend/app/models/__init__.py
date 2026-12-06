"""ORM model registry — importing this package registers all tables."""
from app.models.base import Base
from app.models.models import (
    AlertChannel,
    ApiKey,
    CheckResult,
    Incident,
    IncidentUpdate,
    Membership,
    Monitor,
    Organization,
    OrgInvite,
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
    "Membership",
    "Monitor",
    "OrgInvite",
    "Organization",
    "User",
    "WebhookEndpoint",
]
