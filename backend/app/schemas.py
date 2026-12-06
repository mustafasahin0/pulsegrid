"""Pydantic v2 request/response schemas."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

ORM = ConfigDict(from_attributes=True)

Method = Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"]
Plan = Literal["free", "pro", "enterprise"]
Role = Literal["owner", "admin", "member"]
Severity = Literal["critical", "major", "minor"]
IncidentStatus = Literal["investigating", "identified", "monitoring", "resolved"]


# --- Auth ---------------------------------------------------------------------
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)
    org_name: str | None = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserRead(BaseModel):
    model_config = ORM
    id: int
    email: EmailStr
    full_name: str


class OrgRead(BaseModel):
    model_config = ORM
    id: int
    name: str
    slug: str
    plan: Plan
    max_monitors: int
    created_at: datetime


class MeResponse(BaseModel):
    user: UserRead
    organization: OrgRead
    role: Role


# --- Orgs ----------------------------------------------------------------------
class OrgUpdateRequest(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    plan: Plan | None = None
    max_monitors: int | None = Field(default=None, ge=1, le=1000)


# --- Monitors -------------------------------------------------------------------
class MonitorCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=8, max_length=2048)
    method: Method = "GET"
    interval_seconds: int = Field(default=60, ge=30, le=86400)
    timeout_ms: int = Field(default=10000, ge=100, le=60000)
    expected_status: int = Field(default=200, ge=100, le=599)
    keyword: str | None = Field(default=None, max_length=255)
    is_active: bool = True


class MonitorUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    url: str | None = Field(default=None, min_length=8, max_length=2048)
    method: Method | None = None
    interval_seconds: int | None = Field(default=None, ge=30, le=86400)
    timeout_ms: int | None = Field(default=None, ge=100, le=60000)
    expected_status: int | None = Field(default=None, ge=100, le=599)
    keyword: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None


class MonitorRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    url: str
    method: str
    interval_seconds: int
    timeout_ms: int
    expected_status: int
    keyword: str | None
    is_active: bool
    last_status: str | None
    last_latency_ms: int | None
    last_checked_at: datetime | None
    created_at: datetime


class CheckResultRead(BaseModel):
    model_config = ORM
    id: int
    monitor_id: int
    status: str
    latency_ms: int | None
    status_code: int | None
    error_message: str | None
    checked_at: datetime


class MonitorStats(BaseModel):
    monitor_id: int
    window_hours: int = 24
    total_checks: int
    up_checks: int
    down_checks: int
    uptime_percent: float
    avg_latency_ms: float | None
    last_status: str | None


# --- Incidents -------------------------------------------------------------------
class IncidentCreateRequest(BaseModel):
    monitor_id: int
    title: str = Field(min_length=1, max_length=255)
    severity: Severity = "major"


class IncidentUpdateRequest(BaseModel):
    message: str = Field(min_length=1)
    is_public: bool = True


class IncidentRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    monitor_id: int
    title: str
    severity: Severity
    status: IncidentStatus
    started_at: datetime
    resolved_at: datetime | None
    created_at: datetime


class IncidentPatchRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    severity: Severity | None = None
    status: IncidentStatus | None = None


class IncidentUpdateRead(BaseModel):
    model_config = ORM
    id: int
    incident_id: int
    message: str
    is_public: bool
    status: str
    created_at: datetime


# --- Webhooks ---------------------------------------------------------------------
class WebhookCreateRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    secret: str | None = Field(default=None, max_length=128)
    is_active: bool = True


class WebhookPatchRequest(BaseModel):
    url: str | None = Field(default=None, min_length=8, max_length=2048)
    is_active: bool | None = None


class WebhookRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    url: str
    secret_hint: str
    is_active: bool
    created_at: datetime


class WebhookTestResult(BaseModel):
    delivered: bool
    status_code: int | None = None
    error: str | None = None


# --- Public status page -------------------------------------------------------------
class StatusMonitor(BaseModel):
    id: int
    name: str
    is_active: bool
    last_status: str | None
    last_checked_at: datetime | None
    uptime_percent_24h: float | None


class StatusCheck(BaseModel):
    monitor_id: int
    monitor_name: str
    status: str
    latency_ms: int | None
    status_code: int | None
    checked_at: datetime


class StatusIncidentUpdate(BaseModel):
    id: int
    message: str
    status: str
    created_at: datetime


class StatusIncident(BaseModel):
    id: int
    monitor_id: int
    monitor_name: str
    title: str
    severity: str
    status: str
    started_at: datetime
    resolved_at: datetime | None = None
    updates: list[StatusIncidentUpdate] = []


class StatusPageResponse(BaseModel):
    org_name: str
    org_slug: str
    generated_at: datetime
    monitors: list[StatusMonitor]
    recent_checks: list[StatusCheck]
    open_incidents: list[StatusIncident]
    recently_resolved_incidents: list[StatusIncident] = []