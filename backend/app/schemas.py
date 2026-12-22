"""Pydantic v2 request/response schemas."""
import json
import re
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    field_validator,
    model_validator,
)

from app.core.browser_steps import FILL_VALUE_MASK, MAX_BROWSER_STEPS
from app.core.maintenance import normalize_days_csv
from app.core.ssrf import (
    validate_dns_hostname,
    validate_http_url,
    validate_tcp_target,
)

ORM = ConfigDict(from_attributes=True)

Method = Literal["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"]
MonitorType = Literal["http", "tcp", "dns", "grpc", "udp", "browser"]
# V15.1: DNS record types a ``dns`` monitor may query.
DnsRecordType = Literal["A", "AAAA", "CNAME", "MX", "TXT", "NS"]
DNS_RECORD_TYPES: tuple[str, ...] = ("A", "AAAA", "CNAME", "MX", "TXT", "NS")
#: Stored on every non-DNS monitor (the API clears DNS fields then).
DNS_DEFAULT_RECORD_TYPE = "A"
Plan = Literal["free", "pro", "enterprise"]
Role = Literal["owner", "admin", "member"]
Severity = Literal["critical", "major", "minor"]
IncidentStatus = Literal["investigating", "identified", "monitoring", "resolved"]

# TCP targets are "host:port" (no scheme). Port must be 1-65535.
_TCP_TARGET_RE = re.compile(r"^(?P<host>[^:/\s]+):(?P<port>\d{1,5})$")


def _valid_tcp_target(target: str) -> bool:
    match = _TCP_TARGET_RE.match(target)
    return bool(match) and 0 < int(match.group("port")) <= 65535


# V17: gRPC and UDP targets are also host:port, but unlike the TCP
# shape above they accept the bracketed IPv6 form ("[::1]:50051") —
# ``ssrf.validate_tcp_target`` / ``validated_tcp_ip`` already strip
# the brackets, so the save-time and connect-time guards agree with
# this shape check.
_HOST_PORT_RE = re.compile(r"^(?P<host>\[[^\]\s]+\]|[^\s:/]+):(?P<port>\d{1,5})$")


def _valid_host_port(target: str) -> bool:
    match = _HOST_PORT_RE.match(target or "")
    return bool(match) and 0 < int(match.group("port")) <= 65535


# V17: a gRPC monitor names one unary method as "Service/Method"
# (e.g. "health.v1.Health/Check") — exactly one slash, both sides
# non-empty.
_GRPC_METHOD_RE = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$")


def _valid_grpc_method(method: str | None) -> bool:
    return bool(method) and _GRPC_METHOD_RE.match(method) is not None


# V15.1: DNS monitor targets are bare hostnames. An optional scheme
# ("https://example.com") and a trailing root dot ("example.com.") are
# accepted (the worker strips both); paths, ports, userinfo, query
# strings and whitespace are not.
_DNS_LABEL_RE = re.compile(r"^(?!-)[a-zA-Z0-9-]{1,63}(?<!-)$")


def _dns_hostname(target: str) -> str | None:
    """Return the cleaned hostname for a DNS monitor target, or None.

    The worker resolves whatever this returns; keeping the extraction
    here means API validation and the worker agree on what a valid
    DNS target is. A ``/path`` beyond the root slash is rejected.
    """
    raw = (target or "").strip()
    if not raw or any(ch.isspace() for ch in raw):
        return None
    if "://" in raw:
        # Split manually (no urllib import needed): scheme://host[/path].
        rest = raw.split("://", 1)[1]
        host, slash, path = rest.partition("/")
        if slash and path.strip("/"):
            return None
        if not host or "@" in host or ":" in host:
            return None
        if any(ch in host for ch in "?#"):
            return None
    else:
        host = raw
        if any(ch in host for ch in "/?#@:[]\\"):
            return None
    host = host[:-1] if host.endswith(".") else host
    if not host or len(host) > 253:
        return None
    labels = host.split(".")
    if any(not _DNS_LABEL_RE.match(label) for label in labels):
        return None
    return host


def _valid_dns_hostname(target: str) -> bool:
    return _dns_hostname(target) is not None


def _valid_headers_json(raw: str | None) -> bool:
    """Custom headers must be a JSON object with string keys/values."""
    if raw is None or raw == "":
        return True
    try:
        parsed = json.loads(raw)
    except ValueError:
        return False
    return isinstance(parsed, dict) and all(
        isinstance(k, str) and isinstance(v, str) for k, v in parsed.items()
    )


# repo_url (service catalog) and status_url (external dependency) values are
# rendered verbatim as <a href> targets in the dashboard, so only absolute
# http(s) URLs may be stored (issue #81):
# - javascript:/data:/vbscript:/file: schemes would execute or navigate in
#   the dashboard origin (stored click-XSS -> session theft),
# - scheme-relative values (//host/path) resolve against the dashboard
#   origin's protocol in the browser,
# - whitespace / control characters are rejected outright because browsers
#   strip tabs and newlines inside URLs ("java\nscript:" still executes) —
#   what is validated here must be exactly what navigates.
#
# org logo_url (#132) is validated by the same helper because it is likewise a
# browser-loaded value, but its sink differs: an <img src> on the public,
# unauthenticated status page. javascript: does not execute in an <img src>,
# so the exposure there is not click-XSS — it is a request every visitor's
# browser makes to a host the org writer chose (IP/User-Agent/referrer
# disclosure), plus data:/file: URIs fetched from visitor browsers.
_URL_FORBIDDEN_CHARS_RE = re.compile(r"[\s\x00-\x1f\x7f]")


def _require_http_url(value: str | None) -> str | None:
    """Validate an absolute http(s) URL destined for a browser-loaded target.

    Callers are dashboard ``<a href>`` values (``repo_url`` / ``status_url``,
    #81) and the public status page's ``<img src>`` (``logo_url``, #132).

    ``None`` (the clearable case) passes through untouched. Anything else
    must start with ``http://`` or ``https://`` (case-insensitive), contain
    no whitespace or control characters, and carry a non-empty remainder
    after the scheme.
    """
    if value is None:
        return None
    if _URL_FORBIDDEN_CHARS_RE.search(value):
        raise ValueError("URL must not contain whitespace or control characters")
    scheme, sep, rest = value.partition("://")
    if sep != "://" or scheme.lower() not in ("http", "https"):
        raise ValueError("URL must start with http:// or https://")
    if not rest:
        raise ValueError("URL must include a host after the scheme")
    return value


# --- Auth ---------------------------------------------------------------------
def normalize_account_email(value: str) -> str:
    """Canonicalize an account email: trim surrounding space, lowercase.

    ``EmailStr`` canonicalizes only the *domain*, so ``Alice@Example.com``
    survives intact while local-parts are case-insensitive in practice at
    every major provider. PulseGrid's identity invariant is therefore one
    account per mailbox (#88): storing and comparing the address exactly as
    typed let the same mailbox register twice under two case variants — two
    accounts, two workspaces, two sets of invite/audit identities — and
    locked an owner out of the variant they had not registered with. Other
    email flows in this codebase already lowercase first (org invites,
    status-page subscribers); account emails now do too.

    Normalizing at the schema boundary means every handler sees one canonical
    form. The ``strip`` is defensive for values that never passed through
    ``EmailStr`` — e.g. an email read back off an invite row. Display names
    are deliberately left alone.
    """
    return value.strip().lower()


#: bcrypt only accepts passwords of at most 72 **bytes** (UTF-8) and raises
#: ``ValueError`` beyond that (issue #119). Pydantic's ``max_length`` counts
#: *characters*, so schema-valid passwords — 40 ``é`` characters (40 chars,
#: 80 bytes), 100 ASCII characters — reached ``hash_password`` inside the
#: register / accept-invite handlers, and neither call site caught the error,
#: so signup returned HTTP 500 instead of a 422 policy error and the user
#: could never create an account with that password. Enforcing the byte limit
#: at the schema boundary rejects such passwords with 422 before hashing.
BCRYPT_PASSWORD_MAX_BYTES = 72


def _validate_password_bytes(value: str | None) -> str | None:
    """Reject a password whose UTF-8 encoding exceeds bcrypt's 72-byte limit.

    The bound is on encoded *bytes*, not characters: 72 ASCII characters
    pass, 36 ``é`` characters (72 bytes) pass, and 37 (74 bytes) do not.
    ``None`` (the not-provided case on invite acceptance) passes through.
    """
    if value is not None and len(value.encode("utf-8")) > BCRYPT_PASSWORD_MAX_BYTES:
        raise ValueError(
            f"password must be at most {BCRYPT_PASSWORD_MAX_BYTES} bytes "
            "when UTF-8 encoded (bcrypt cannot hash longer passwords)"
        )
    return value


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(default="", max_length=120)
    org_name: str | None = Field(default=None, max_length=120)

    @field_validator("email", mode="after")
    @classmethod
    def _canonical_email(cls, value: str) -> str:
        return normalize_account_email(value)

    @field_validator("password")
    @classmethod
    def _password_within_bcrypt_limit(cls, value: str) -> str:
        # Issue #119: 422 on an over-72-byte password instead of letting
        # bcrypt's ValueError surface as a 500 from the handler.
        return _validate_password_bytes(value)

    @field_validator("full_name", mode="after")
    @classmethod
    def _strip_full_name(cls, value: str) -> str:
        # Issue #136: trim the name the way ``email`` is canonicalized above.
        # A whitespace-only value is truthy but carries no first word, and
        # storing "   " verbatim defeats the ``full_name or email`` display
        # fallbacks (incidents, action items, analytics) — they would render a
        # blank label instead of the address. Stripping here makes the handler
        # see "" and take its email fallback, and keeps the stored name clean.
        # Rejected alternative: ``min_length=1`` does *not* fix this (a 3-space
        # value still satisfies it) and would 422 every client that explicitly
        # sends "" on a public endpoint, while an omitted field — which is not
        # validated against its default — keeps passing.
        return value.strip()


class LoginRequest(BaseModel):
    email: EmailStr
    password: str

    @field_validator("email", mode="after")
    @classmethod
    def _canonical_email(cls, value: str) -> str:
        return normalize_account_email(value)


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


# --- TOTP MFA ---------------------------------------------------------------


class LoginChallengeResponse(BaseModel):
    """Password verified, second factor still required (no tokens issued)."""

    mfa_required: Literal[True] = True
    challenge_token: str
    expires_in: int  # seconds


class MfaVerifyRequest(BaseModel):
    challenge_token: str
    code: str = Field(min_length=4, max_length=32)  # 6-digit TOTP or backup code


class MfaEnrollResponse(BaseModel):
    """Show once — only from POST /mfa/enroll."""

    secret: str
    otpauth_uri: str


class MfaConfirmRequest(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


class MfaConfirmResponse(BaseModel):
    mfa_enabled: Literal[True] = True
    backup_codes: list[str]  # SHOW ONCE — only from confirm


class MfaStatusResponse(BaseModel):
    mfa_enabled: bool
    confirmed_at: datetime | None = None
    backup_codes_remaining: int = 0


class MfaStepUpRequest(BaseModel):
    """Disable + backup-code regeneration: current password and factor."""

    password: str
    code: str = Field(min_length=4, max_length=32)


class MfaBackupCodesResponse(BaseModel):
    backup_codes: list[str]  # SHOW ONCE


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
    # V3.3: public status page branding.
    brand_color: str | None = None
    logo_url: str | None = None
    announcement_banner: str | None = None
    created_at: datetime


class MeResponse(BaseModel):
    user: UserRead
    organization: OrgRead
    role: Role
    # Handler-computed (derived from a confirmed UserTotpSecret row);
    # deliberately not on UserRead, which is validated from the ORM row.
    mfa_enabled: bool = False


class UserOrgRead(BaseModel):
    """One of the caller's org memberships (issue #80 org switcher).

    Returned by ``GET /auth/orgs``; the ``organization.slug`` is what the
    ``X-Org-Slug`` header (and the WS ``?org=`` parameter) select on.
    """

    organization: OrgRead
    role: Role


# --- Orgs ----------------------------------------------------------------------
class OrgUpdateRequest(BaseModel):
    # #61: ``plan``/``max_monitors`` are billing-owned and deliberately not
    # tenant-writable here; ``extra="forbid"`` makes attempts to send them
    # fail with 422 instead of silently self-upgrading the org.
    model_config = ConfigDict(extra="forbid")

    # #177: ``name`` is a NOT NULL column (``Organization.name`` is
    # ``String(120)``) and every other name field in the API requires
    # ``min_length=1``. It was ``str | None`` with only ``max_length``, so an
    # explicit null fell through the handler's ``is not None`` guard to a
    # misleading 200 no-op that still wrote an org.update audit row, and an
    # empty string blanked the org name on the public status page. The
    # ``_no_null_name`` validator below rejects the null; ``min_length=1``
    # rejects the empty string. Omitting ``name`` remains the no-op path (the
    # default is not validated, so it never reaches the guard).
    name: str | None = Field(default=None, min_length=1, max_length=120)
    # V3.3: public status page branding. brand_color is a 6-digit hex color
    # ("#rrggbb"); empty string clears a branding field back to NULL.
    brand_color: str | None = Field(
        default=None, pattern=r"^#?[0-9a-fA-F]{6}$", max_length=7
    )
    logo_url: str | None = Field(default=None, max_length=2048)
    announcement_banner: str | None = Field(default=None, max_length=280)

    @model_validator(mode="after")
    def _no_null_name(self) -> "OrgUpdateRequest":
        # #177: ``name`` is the only NOT NULL field on this schema. The three
        # branding fields are ``nullable=True`` and their explicit null is the
        # documented "clear this branding field" path (orgs.py assigns them via
        # ``model_fields_set``, not ``is not None``), so a blanket
        # reject-all-nulls here would be a silent regression — guard ``name``
        # only. Mirrors ``ProbeAgentUpdateRequest`` (#156) /
        # ``MonitorGroupPatchRequest`` (#133). Omitting ``name`` does not put it
        # in ``model_fields_set``, so the empty-body no-op keeps working.
        if "name" in self.model_fields_set and self.name is None:
            raise ValueError("name cannot be null")
        return self

    @field_validator("logo_url")
    @classmethod
    def _logo_url_must_be_http(cls, value: str | None) -> str | None:
        # Rendered verbatim as <img src> on the *public, unauthenticated*
        # status page for every visitor (#132), so only absolute http(s) URLs
        # may be stored: a scheme-relative or data:/file:/javascript: value
        # turns the trusted status page into a beacon that sends each visitor's
        # IP/User-Agent/referrer to a host the org writer chose.
        #
        # Validation stays on the request schema. OrgRead / StatusPageResponse
        # must keep serving whatever is already stored: a read-side validator
        # would turn any legacy bad value into a 500 on a page that needs no
        # auth, which is worse than the current behavior.
        #
        # Empty / whitespace-only is the documented "clear this branding field"
        # sentinel (orgs.py maps it to NULL), so it passes through as None
        # rather than being rejected — that contract predates this fix.
        if value is not None and not value.strip():
            return None
        return _require_http_url(value)


# --- Team: invites & members ------------------------------------------------------
# Owners cannot be invited — ownership transfers are out of scope.
InviteRole = Literal["admin", "member"]


class InviteCreateRequest(BaseModel):
    email: EmailStr
    role: InviteRole = "member"


class InviteRead(BaseModel):
    """Creation response only (WriterRole-gated): carries the token once.

    #75: the token is the shareable secret — it must never appear in
    member-facing listings. Use ``PendingInviteRead`` for those.
    """

    model_config = ORM
    id: int
    org_id: int
    email: EmailStr
    role: str
    token: str
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime


class PendingInviteRead(BaseModel):
    """Token-free pending-invite view for the members listing (#75).

    ``GET /orgs/members`` is open to every human org member, including the
    read-only ``member`` role. Serializing the invite token there let a
    read-only member steal a pending admin invite and escalate; the token
    is returned exactly once, in the WriterRole-gated creation response.
    """

    model_config = ORM
    id: int
    org_id: int
    email: EmailStr
    role: str
    expires_at: datetime
    accepted_at: datetime | None
    created_at: datetime


class MemberRead(BaseModel):
    model_config = ORM
    id: int
    email: EmailStr
    full_name: str
    role: str
    joined_at: datetime | None


class OrgMembersResponse(BaseModel):
    members: list[MemberRead]
    pending_invites: list[PendingInviteRead]


class AcceptInviteRequest(BaseModel):
    """Accept an org invite.

    Two modes: new users post ``password`` (plus optional ``name``) to create
    their account and join in one step; existing users call the endpoint with
    a Bearer token instead (their email must match the invite).
    """

    token: str
    password: str | None = Field(default=None, min_length=8, max_length=128)
    name: str | None = Field(default=None, max_length=120)

    @field_validator("password")
    @classmethod
    def _password_within_bcrypt_limit(cls, value: str | None) -> str | None:
        # Issue #119: the new-user path hashes this password too, so it gets
        # the same 72-byte bound as RegisterRequest — 422 instead of a 500.
        return _validate_password_bytes(value)


# --- API keys ---------------------------------------------------------------------
#: Scope vocabulary for API keys (issue #64). Keys are read-only unless a
#: human explicitly grants ``write``; ``write`` implies ``read``.
ApiKeyScope = Literal["read", "write"]
API_KEY_SCOPES: tuple[str, ...] = ("read", "write")


def normalize_api_key_scopes(scopes: list[str] | None) -> list[str]:
    """Canonicalize a requested/granted scope list.

    Unknown values are dropped, ``write`` implies ``read``, duplicates
    collapse, and the result is ordered read-then-write. An empty
    result falls back to read-only (the least-privilege default).
    """
    granted = {scope for scope in (scopes or []) if scope in API_KEY_SCOPES}
    if "write" in granted:
        granted.add("read")
    if not granted:
        granted = {"read"}
    return [scope for scope in API_KEY_SCOPES if scope in granted]


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    # Optional explicit scopes; omitted means read-only. Unknown scopes
    # and an empty list are rejected (422) so a typo cannot silently
    # mint a key with broader (or no) privileges than intended.
    scopes: list[ApiKeyScope] | None = Field(default=None, min_length=1)

    @field_validator("scopes", mode="after")
    @classmethod
    def _normalize_scopes(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return normalize_api_key_scopes(value)


class ApiKeyRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    key_prefix: str
    scopes: list[str] = Field(default_factory=list)
    last_used_at: datetime | None
    created_at: datetime


class ApiKeyCreated(ApiKeyRead):
    """Creation response — carries the raw key exactly once."""

    key: str


# --- Probe agents (V16.1) ----------------------------------------------------------
class ProbeAgentCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    # "legacy" (default, back-compatible) authenticates with the
    # X-Agent-Token bearer; "signed" creates a pending agent whose
    # data-plane requests are HMAC-signed (see ProbeAgentSignedCreated).
    auth_mode: Literal["legacy", "signed"] = "legacy"


class ProbeAgentUpdateRequest(BaseModel):
    """Partial update — only the provided fields change.

    ``name`` is a NOT NULL column and ``is_active`` is a defaulted NOT NULL
    column, so an explicit ``null`` on either is a client error and is
    rejected here (issue #156: the null used to fall through the handler's
    ``is not None`` guards to a misleading 200 no-op that still wrote an
    update audit row). Omitting a field remains the no-op path.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_null_fields(self) -> "ProbeAgentUpdateRequest":
        for field_name in ("name", "is_active"):
            if getattr(self, field_name) is None and field_name in self.model_fields_set:
                raise ValueError(f"{field_name} cannot be null")
        return self


class ProbeAgentRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    token_prefix: str
    is_active: bool
    last_seen_at: datetime | None
    is_online: bool
    # Signed data-plane auth: "legacy" (X-Agent-Token) or "signed"
    # (HMAC). key_id / signing_secret_prefix / enrollment_expires_at
    # are display hints only — signing secret material is never
    # serialized here (show-once at enroll/rotation only).
    auth_mode: str = "legacy"
    key_id: str | None = None
    signing_secret_prefix: str | None = None
    enrollment_expires_at: datetime | None = None
    # V16.2: monitors currently assigned to this agent. Response-only
    # (counted by the probe-agents API, not an ORM column).
    assigned_monitors: int = 0
    created_by_user_id: int | None
    created_at: datetime


# V16.3: check-result statuses an agent may report (the check pipeline's
# vocabulary — anything else is rejected with 422).
AgentResultStatus = Literal["up", "down", "degraded"]


class ProbeAgentResultCreate(BaseModel):
    """One executed check posted back by a probe agent (V16.3).

    ``checked_at`` must be timezone-aware; the endpoint additionally
    bounds it to [now-24h, now+5min] (422 outside) and enforces a
    monotonicity guard (#183): a result older than the monitor's last
    applied one is rejected (409), and an exact retry of the last
    applied result is an idempotent no-op (200) — only a strictly
    newer result creates a row.
    """

    monitor_id: int
    status: AgentResultStatus
    latency_ms: int | None = Field(default=None, ge=0)
    status_code: int | None = Field(default=None, ge=100, le=599)
    error_message: str | None = Field(default=None, max_length=2000)
    assertion_error: str | None = Field(default=None, max_length=500)
    checked_at: datetime

    @field_validator("checked_at")
    @classmethod
    def _checked_at_must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("checked_at must include a timezone offset")
        return value


class ProbeAgentResultCreated(BaseModel):
    """Ingestion response — the persisted result's identity."""

    id: int
    status: str
    checked_at: datetime


class ProbeAgentJobRead(BaseModel):
    """One due monitor handed to a probe agent (V16.2 polling).

    Carries everything the agent needs to execute the check itself.
    Agents are trusted org runners, so custom request headers travel
    with the job (their values must still never be logged). Agent-
    assigned monitors ignore ``regions_json``: the agent executes
    each job exactly once.
    """

    monitor_id: int
    name: str
    monitor_type: str
    url: str
    method: str
    interval_seconds: int
    timeout_ms: int
    expected_status: int
    keyword: str | None
    request_headers_json: str | None
    request_body: str | None
    json_path_assertion: str | None
    degraded_threshold_ms: int | None


class ProbeAgentCreated(ProbeAgentRead):
    """Creation response — carries the raw token exactly once."""

    token: str


class ProbeAgentSignedCreated(ProbeAgentRead):
    """Signed-mode creation response — carries the one-time enrollment
    token exactly once. The agent exchanges it at POST /probe-agents/enroll
    for a show-once HMAC signing secret; the enrollment token itself
    cannot sign anything."""

    enrollment_token: str
    enrollment_expires_at: datetime


class ProbeAgentEnrollRequest(BaseModel):
    """Enrollment exchange: the one-time token is the credential."""

    agent_id: int
    enrollment_token: str = Field(min_length=1)


class ProbeAgentEnrolled(BaseModel):
    """Enrollment response — the HMAC signing secret exactly once."""

    agent_id: int
    key_id: str
    signing_secret: str
    signing_secret_prefix: str


class ProbeAgentRotateResponse(BaseModel):
    """Key-rotation response — the new signing secret exactly once.

    The previous key verifies until ``previous_key_expires_at``.
    """

    agent_id: int
    key_id: str
    signing_secret: str
    signing_secret_prefix: str
    previous_key_expires_at: datetime


class ProbeAgentHeartbeatResponse(BaseModel):
    agent_id: int
    ok: bool


# --- Alert channels -----------------------------------------------------------------
AlertChannelType = Literal[
    "slack",
    "email",
    "telegram",
    "discord",
    "teams",
    "pagerduty",
    "opsgenie",
    "sms",
    "webpush",
]

#: Issue #187: characters that must never appear in an alert-channel email
#: recipient — C0 controls (CR/LF included), DEL, any whitespace, and comma.
#: Recipients reach the SMTP ``To:`` header verbatim, so these would corrupt
#: the header (the email policy raises ValueError on any ``splitlines()``
#: boundary, dead-lettering every delivery for the incident) or inject an
#: extra recipient. Note the whitespace class also matches NEL (U+0085),
#: LINE SEPARATOR (U+2028) and PARAGRAPH SEPARATOR (U+2029) — the three
#: splitlines boundaries outside C0 — keeping this validator co-extensive
#: with the worker boundary's widened ``_HEADER_CONTROL_RE``. The worker
#: boundary (``worker._send_smtp_email``) also sanitizes; this rejects bad
#: values at save time so a channel can never be configured with one.
_EMAIL_RECIPIENT_BAD_RE = re.compile(r"[\x00-\x1f\x7f\s,]")


def _check_webhook_url(channel_type: str, config: dict[str, Any]) -> None:
    url = config.get("webhook_url")
    label = {"slack": "Slack", "discord": "Discord", "teams": "Microsoft Teams"}[
        channel_type
    ]
    if not isinstance(url, str) or not url.startswith("https://"):
        raise ValueError(
            f"{label} channels require config.webhook_url "
            "(an https:// incoming-webhook URL)"
        )


def _check_bearer_secret(
    label: str, value: Any, key: str, *, min_length: int = 8, max_length: int = 256
) -> None:
    """A PagerDuty/Opsgenie credential: non-empty, whitespace-free, bounded."""
    if (
        not isinstance(value, str)
        or not value
        or any(char.isspace() for char in value)
        or not (min_length <= len(value) <= max_length)
    ):
        raise ValueError(
            f"{label} channels require config.{key} "
            f"(a {min_length}–{max_length} character string without whitespace)"
        )


def _check_optional_text(
    label: str, value: Any, key: str, *, max_length: int
) -> None:
    if value is not None and (
        not isinstance(value, str) or not value or len(value) > max_length
    ):
        raise ValueError(
            f"{label} channel config.{key} must be a non-empty string "
            f"of at most {max_length} characters"
        )


#: SMS (Twilio-compatible) numbers: E.164 shape only — leading ``+``, first
#: digit 1–9, 8–15 digits total. No country-code lookup (no ``phonenumbers``
#: dependency); no normalization, spaces/dashes/parentheses are rejected.
_SMS_E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")
_SMS_BODY_TEMPLATE_FIELDS = frozenset({"text", "severity", "monitor_name"})
_SMS_BODY_TEMPLATE_TOKEN_RE = re.compile(r"\{([^{}]*)\}")


def _validate_sms_config(config: dict[str, Any]) -> dict[str, Any]:
    """Validate an SMS (Twilio-compatible) channel config.

    Secrets (``account_sid``/``auth_token``) are bearer credentials and are
    split into ``secrets_json`` downstream; ``from_number``/``recipients``
    are public E.164 numbers, ``consent_confirmed`` is the TCPA consent
    attestation, and ``body_template`` may only use ``{text}``,
    ``{severity}`` and ``{monitor_name}``. Returns a normalized copy with
    ``recipients`` deduplicated (first occurrence wins).
    """
    _check_bearer_secret(
        "SMS", config.get("account_sid"), "account_sid", min_length=8
    )
    _check_bearer_secret(
        "SMS", config.get("auth_token"), "auth_token", min_length=8
    )
    from_number = config.get("from_number")
    if not isinstance(from_number, str) or not _SMS_E164_RE.match(from_number):
        raise ValueError(
            "SMS channels require config.from_number (an E.164 number, "
            "e.g. +15551234567)"
        )
    recipients = config.get("recipients")
    if (
        not isinstance(recipients, list)
        or not recipients
        or len(recipients) > 20
        or not all(
            isinstance(r, str) and _SMS_E164_RE.match(r) for r in recipients
        )
    ):
        raise ValueError(
            "SMS channels require config.recipients (a non-empty list of "
            "at most 20 E.164 numbers, e.g. +15551234567)"
        )
    if config.get("consent_confirmed") is not True:
        raise ValueError(
            "SMS channels require config.consent_confirmed to be true "
            "(every recipient has consented to incident SMS alerts)"
        )
    template = config.get("body_template")
    if template is not None:
        if not isinstance(template, str) or not template or len(template) > 500:
            raise ValueError(
                "SMS channel config.body_template must be a non-empty string "
                "of at most 500 characters"
            )
        for token in _SMS_BODY_TEMPLATE_TOKEN_RE.findall(template):
            if token not in _SMS_BODY_TEMPLATE_FIELDS:
                raise ValueError(
                    "SMS channel config.body_template may only use "
                    "{text}, {severity} and {monitor_name} placeholders"
                )
        # Reject stray/unbalanced braces left after removing valid tokens.
        if "{" in _SMS_BODY_TEMPLATE_TOKEN_RE.sub("", template) or "}" in (
            _SMS_BODY_TEMPLATE_TOKEN_RE.sub("", template)
        ):
            raise ValueError(
                "SMS channel config.body_template contains an invalid "
                "placeholder"
            )
    normalized = dict(config)
    normalized["recipients"] = list(dict.fromkeys(recipients))
    return normalized


def validate_alert_channel_config(channel_type: str, config: Any) -> dict[str, Any]:
    """Validate a channel ``config`` object for *channel_type* (V15.2).

    Shared by the create schema and the alert-channels PATCH endpoint
    (which raises 422 from the ``ValueError``). Required keys:
    slack/discord/teams → ``webhook_url`` (https); telegram →
    ``bot_token`` + ``chat_id`` (str or int); email → ``emails``;
    pagerduty → ``routing_key`` (+ optional ``source``/``service_id``);
    opsgenie → ``api_key`` (+ optional ``region``/``priority``/``team_id``);
    sms → ``account_sid`` + ``auth_token`` (secrets), ``from_number``,
    ``recipients`` (E.164) and ``consent_confirmed``; webpush → no config
    (empty/absent dict only; dispatch fans out by org to the org's push
    subscriptions). Returns the config dict, normalized for sms
    (deduplicated ``recipients``).
    """
    if not isinstance(config, dict):
        raise ValueError("config must be a JSON object")
    if channel_type in ("slack", "discord", "teams"):
        _check_webhook_url(channel_type, config)
        # Issue #62: a channel webhook URL is fetched by the worker, so
        # it gets the same SSRF validation as monitor/webhook URLs.
        validate_http_url(config["webhook_url"])
    elif channel_type == "telegram":
        token = config.get("bot_token")
        if not isinstance(token, str) or not token.strip():
            raise ValueError(
                "Telegram channels require config.bot_token (the bot token)"
            )
        chat_id = config.get("chat_id")
        if (
            isinstance(chat_id, bool)
            or not isinstance(chat_id, (str, int))
            or (isinstance(chat_id, str) and not chat_id.strip())
        ):
            raise ValueError(
                "Telegram channels require config.chat_id "
                "(the target chat id, e.g. -1001234567890 or @channel)"
            )
    elif channel_type == "email":
        emails = config.get("emails")
        if (
            not isinstance(emails, list)
            or not emails
            or not all(isinstance(e, str) and "@" in e for e in emails)
        ):
            raise ValueError(
                "Email channels require config.emails "
                "(a non-empty list of recipient addresses)"
            )
        # Issue #187: the @-only check above let CR/LF, whitespace, and
        # commas through into the SMTP To: header — reject them here so a
        # channel can never be saved with a header-injecting recipient.
        for addr in emails:
            if _EMAIL_RECIPIENT_BAD_RE.search(addr):
                raise ValueError(
                    "Email channel recipients must not contain "
                    "whitespace, commas, or control characters"
                )
    elif channel_type == "pagerduty":
        _check_bearer_secret(
            "PagerDuty", config.get("routing_key"), "routing_key", min_length=8
        )
        _check_optional_text("PagerDuty", config.get("source"), "source", max_length=100)
        _check_optional_text(
            "PagerDuty", config.get("service_id"), "service_id", max_length=128
        )
    elif channel_type == "opsgenie":
        _check_bearer_secret("Opsgenie", config.get("api_key"), "api_key", min_length=8)
        region = config.get("region")
        if region is not None and region not in ("us", "eu"):
            raise ValueError('Opsgenie channel config.region must be "us" or "eu"')
        priority = config.get("priority")
        if priority is not None and priority not in ("P1", "P2", "P3", "P4", "P5"):
            raise ValueError("Opsgenie channel config.priority must be one of P1–P5")
        _check_optional_text(
            "Opsgenie", config.get("team_id"), "team_id", max_length=128
        )
    elif channel_type == "sms":
        return _validate_sms_config(config)
    elif channel_type == "webpush":
        if config:
            raise ValueError(
                "Web Push channels take no config — dispatch fans out to "
                "the organization's push subscriptions"
            )
        return {}
    else:
        raise ValueError(f"Unknown alert channel type {channel_type!r}")
    return config


# V15.3: active-hours windows use strict HH:MM (00:00–23:59).
_ACTIVE_HOURS_TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


def validate_active_hours(value: Any) -> list[dict[str, Any]] | None:
    """Validate/normalize an ``active_hours`` schedule (V15.3).

    Returns the normalized window list, or None when the value means
    "always active" (None or an empty list). Each window must be an
    object with ``days`` (non-empty subset of 0–6, 0 = Monday),
    ``start``/``end`` (HH:MM) and ``timezone`` (loadable via
    ``zoneinfo.ZoneInfo``); anything else is a ValueError (422).
    ``end <= start`` is allowed and means the window crosses midnight.
    """
    if value is None:
        return None
    if not isinstance(value, list):
        raise ValueError(
            "active_hours must be a list of windows "
            '({"days": [0..6], "start": "HH:MM", "end": "HH:MM", '
            '"timezone": "Area/City"}) or null'
        )
    if not value:
        return None
    windows: list[dict[str, Any]] = []
    for i, window in enumerate(value):
        if not isinstance(window, dict):
            raise ValueError(f"active_hours[{i}] must be an object")
        days = window.get("days")
        if (
            not isinstance(days, list)
            or not days
            or any(
                isinstance(d, bool) or not isinstance(d, int) or not 0 <= d <= 6
                for d in days
            )
        ):
            raise ValueError(
                f"active_hours[{i}].days must be a non-empty list of "
                "weekdays 0 (Monday) to 6 (Sunday)"
            )
        for key in ("start", "end"):
            raw = window.get(key)
            if not isinstance(raw, str) or not _ACTIVE_HOURS_TIME_RE.match(raw):
                raise ValueError(
                    f"active_hours[{i}].{key} must be HH:MM (00:00–23:59)"
                )
        tz_name = window.get("timezone")
        if not isinstance(tz_name, str) or not tz_name.strip():
            raise ValueError(f"active_hours[{i}].timezone is required")
        try:
            ZoneInfo(tz_name)
        except Exception as exc:  # noqa: BLE001 — any load failure is a 422
            raise ValueError(
                f"active_hours[{i}].timezone {tz_name!r} is not a known time zone"
            ) from exc
        windows.append(
            {
                "days": sorted(set(days)),
                "start": window["start"],
                "end": window["end"],
                "timezone": tz_name,
            }
        )
    return windows


class AlertChannelCreateRequest(BaseModel):
    type: AlertChannelType
    config: dict[str, Any]
    # V15.3: optional receiving schedule; null/omitted = always active.
    active_hours: list[dict[str, Any]] | None = None

    @model_validator(mode="after")
    def _check_config(self) -> "AlertChannelCreateRequest":
        # Keep the (sms-normalized) return value: deduplicated recipients.
        self.config = validate_alert_channel_config(self.type, self.config)
        self.active_hours = validate_active_hours(self.active_hours)
        return self


class AlertChannelPatchRequest(BaseModel):
    is_active: bool | None = None
    # V15.2: wholesale config replacement (e.g. webhook/token
    # rotation), validated against the channel's immutable type by
    # the PATCH endpoint. Omitted = config untouched.
    config: dict[str, Any] | None = None
    # V15.3: replacement receiving schedule. Omitted = untouched;
    # explicit null (or []) clears the schedule back to always-active.
    active_hours: list[dict[str, Any]] | None = None

    @model_validator(mode="after")
    def _check_active_hours(self) -> "AlertChannelPatchRequest":
        if "active_hours" in self.model_fields_set:
            self.active_hours = validate_active_hours(self.active_hours)
        return self

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "AlertChannelPatchRequest":
        """Issue #135: ``alert_channels.is_active`` is NOT NULL.

        An explicit null reached the handler's ``exclude_unset`` setattr
        loop and failed at commit with an unhandled IntegrityError (a 500
        with a traceback). ``config`` is NOT NULL too but needs no guard
        here: the endpoint pops it and runs ``validate_alert_channel_config``,
        which rejects a non-dict with a 422 before any commit.
        ``active_hours`` is nullable — an explicit null clears the schedule.
        """
        for field_name in ("is_active",):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class AlertChannelRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    type: str
    config: dict[str, Any]
    # V15.3: parsed receiving schedule; null = always active.
    active_hours: list[dict[str, Any]] | None = None
    is_active: bool
    created_at: datetime


class PushSubscriptionCreate(BaseModel):
    """Browser Web Push subscription keys, as returned by PushManager.

    ``endpoint`` must be an https:// URL (validated against SSRF rules);
    ``p256dh`` must decode to a 65-byte uncompressed P-256 point and
    ``auth`` to at least 16 bytes. ``auth`` is encrypted at rest and
    never returned by any read.
    """

    endpoint: str = Field(min_length=1, max_length=2048)
    p256dh: str = Field(min_length=1, max_length=256)
    auth: str = Field(min_length=1, max_length=256)

    @field_validator("endpoint")
    @classmethod
    def _check_endpoint(cls, value: str) -> str:
        if not value.startswith("https://"):
            raise ValueError("push subscription endpoint must be an https:// URL")
        validate_http_url(value)
        return value

    @field_validator("p256dh")
    @classmethod
    def _check_p256dh(cls, value: str) -> str:
        from app.core.webpush import b64url_decode

        try:
            point = b64url_decode(value)
        except ValueError as exc:
            raise ValueError("p256dh must be base64url-encoded") from exc
        if len(point) != 65 or not point.startswith(b"\x04"):
            raise ValueError(
                "p256dh must be a 65-byte uncompressed P-256 public key"
            )
        return value

    @field_validator("auth")
    @classmethod
    def _check_auth(cls, value: str) -> str:
        from app.core.webpush import b64url_decode

        try:
            secret = b64url_decode(value)
        except ValueError as exc:
            raise ValueError("auth must be base64url-encoded") from exc
        if len(secret) < 16:
            raise ValueError("auth must decode to at least 16 bytes")
        return value


class PushSubscriptionRead(BaseModel):
    """One of the caller's push subscriptions (key material withheld)."""

    id: int
    endpoint_host: str
    created_at: datetime
    last_used_at: datetime | None = None


class VapidPublicKey(BaseModel):
    """The deployment's VAPID public key, for PushManager.subscribe."""

    public_key: str


class NotificationDeliveryRead(BaseModel):
    """One alert-channel notification attempt from the V14.2 ledger."""

    model_config = ORM
    id: int
    org_id: int
    #: Null once the channel has been deleted (ledger survives, SET NULL).
    channel_id: int | None = None
    incident_id: int | None = None
    channel_type: str
    event_type: str
    #: delivered | retry_scheduled | failed | dead (V14.1 vocabulary).
    status: str
    #: 1-based attempt number within the logical notification.
    attempt: int = 1
    #: UUID shared by every attempt of one logical notification.
    group_id: str | None = None
    #: When the worker sweep will retry this attempt; null when terminal.
    next_attempt_at: datetime | None = None
    error_message: str | None = None
    #: Downstream HTTP status (webhook/chat channels); null for email
    #: and transport failures.
    response_status: int | None = None
    #: Sanitized retry payload (never holds a webhook URL/bot token).
    payload_json: str
    created_at: datetime


# --- Monitors -------------------------------------------------------------------
# V4.3: probe regions a monitor can be checked from.
VALID_REGIONS: tuple[str, ...] = ("us-east", "eu-west", "ap-south")


def _unknown_regions(regions: list[str]) -> list[str]:
    return [r for r in regions if r not in VALID_REGIONS]


def _region_error(unknown: list[str]) -> ValueError:
    return ValueError(
        f"Unknown region(s): {', '.join(unknown)}. "
        f"Allowed regions: {', '.join(VALID_REGIONS)}"
    )


# V6.2: free-form monitor tags. Normalize a tag list — strip whitespace,
# reject blank or oversized entries, dedupe preserving order. An empty
# result is fine (means "no tags"); bulk add_tag checks for that
# separately since there it would be a no-op.
def _clean_tags(tags: list[str]) -> list[str]:
    cleaned: list[str] = []
    for tag in tags:
        t = tag.strip()
        if not t:
            raise ValueError("tags must not contain blank entries")
        if len(t) > 50:
            raise ValueError("each tag must be 50 characters or fewer")
        if t not in cleaned:
            cleaned.append(t)
    return cleaned


# --- V18: browser (multi-step) monitor steps (Synthetics Phase 2a) -----------
#
# Discriminated by ``action``; every step carries a display ``name`` and a
# per-step ``timeout_ms`` (bounded by the monitor's own timeout in the
# validators below). Unknown actions/fields are 422 via extra="forbid".
#: Step models shared by the create/update validators and MonitorRead.
class _BrowserStepBase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=80)
    timeout_ms: int = Field(default=10000, ge=100, le=30000)


class GotoStep(_BrowserStepBase):
    action: Literal["goto"]
    url: str = Field(min_length=1, max_length=2048)


class ClickStep(_BrowserStepBase):
    action: Literal["click"]
    selector: str = Field(min_length=1, max_length=500)


class FillStep(_BrowserStepBase):
    action: Literal["fill"]
    selector: str = Field(min_length=1, max_length=500)
    value: str = Field(max_length=4096)


class AssertTextStep(_BrowserStepBase):
    action: Literal["assert_text"]
    selector: str | None = Field(default=None, max_length=500)
    text: str = Field(min_length=1, max_length=1000)


class AssertVisibleStep(_BrowserStepBase):
    action: Literal["assert_visible"]
    selector: str = Field(min_length=1, max_length=500)


class WaitStep(_BrowserStepBase):
    action: Literal["wait"]
    selector: str | None = Field(default=None, max_length=500)
    ms: int | None = Field(default=None, ge=100, le=30000)

    @model_validator(mode="after")
    def _check_selector_ms_xor(self) -> "WaitStep":
        if (self.selector is None) == (self.ms is None):
            raise ValueError("wait steps require exactly one of selector or ms")
        return self


BrowserStep = Annotated[
    GotoStep | ClickStep | FillStep | AssertTextStep | AssertVisibleStep | WaitStep,
    Field(discriminator="action"),
]


def _validate_browser_step_list(
    steps: list[BrowserStep],
    *,
    timeout_ms: int | None = None,
    allow_masked_fill: bool = False,
) -> None:
    """Structural + save-time SSRF validation shared by create/update.

    Enforces the ≤10 cap, first-step-goto, goto URL SSRF, masked-sentinel
    fill rejection, and (when the overall timeout is known) per-step
    timeout ≤ monitor timeout. Effective-row checks that need stored
    values (interval/regions/timeout) live in the monitors API.

    ``allow_masked_fill`` is set only by config import: a masked export
    carries the ``"***"`` sentinel, which the import resolves against
    the stored monitor (see ``_guard_withheld_credentials``) instead of
    rejecting outright. Create/PATCH keep the strict rejection.
    """
    if not steps:
        raise ValueError("Browser monitors require at least one step")
    if len(steps) > MAX_BROWSER_STEPS:
        raise ValueError(
            f"Browser monitors support at most {MAX_BROWSER_STEPS} steps"
        )
    if steps[0].action != "goto":
        raise ValueError("The first browser step must be a goto step")
    for step in steps:
        if step.action == "goto":
            validate_http_url(step.url)
        if (
            step.action == "fill"
            and step.value == FILL_VALUE_MASK
            and not allow_masked_fill
        ):
            raise ValueError(
                'fill step value cannot be "***" (the masked placeholder); '
                "submit the real value"
            )
        if timeout_ms is not None and step.timeout_ms > timeout_ms:
            raise ValueError(
                "Each browser step timeout_ms must not exceed the "
                "monitor's timeout_ms"
            )


class MonitorCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=8, max_length=2048)  # URL (http) or host:port (tcp)
    method: Method = "GET"
    interval_seconds: int = Field(default=60, ge=30, le=86400)
    timeout_ms: int = Field(default=10000, ge=100, le=60000)
    expected_status: int = Field(default=200, ge=100, le=599)
    keyword: str | None = Field(default=None, max_length=255)
    monitor_type: MonitorType = "http"
    # V15.1: DNS record monitors. For non-DNS types these are cleared
    # (record type back to the "A" default, expected value to None) by
    # the validator below — DNS fields are meaningless there.
    dns_record_type: DnsRecordType = DNS_DEFAULT_RECORD_TYPE
    dns_expected_value: str | None = Field(default=None, max_length=255)
    # V17: gRPC / UDP synthetic monitors (Phase 1). For non-matching
    # types these are cleared by the validator below — the same
    # convention as dns_*. ``grpc_use_tls`` None on create means
    # plaintext; the worker treats None as False.
    grpc_method: str | None = Field(default=None, max_length=255)
    grpc_use_tls: bool | None = None
    udp_payload: str | None = Field(default=None, max_length=65536)
    udp_expected_response: str | None = Field(default=None, max_length=255)
    # V18: ordered multi-step browser check. Required for ``browser``
    # monitors; cleared for every other type (see validator below).
    browser_steps: list[BrowserStep] | None = None
    ssl_expiry_warn_days: int | None = Field(default=14, ge=0, le=365)
    # V3.1: rich HTTP assertions & degraded latency thresholds.
    request_headers_json: str | None = None
    request_body: str | None = None
    json_path_assertion: str | None = Field(default=None, max_length=255)
    degraded_threshold_ms: int | None = Field(default=None, ge=1, le=300000)
    # V4.2: on-call escalation policy applied to this monitor's incidents.
    escalation_policy_id: int | None = None
    # V16.2: assign to a self-hosted probe agent (null = PulseGrid
    # cloud). Only http/tcp monitors may be assigned in V16 — DNS
    # monitors always run on the cloud worker (422 otherwise).
    probe_agent_id: int | None = None
    # V4.3: multi-region probing & failure confirmation.
    regions: list[str] = Field(default_factory=lambda: ["us-east"])
    failure_threshold: int = Field(default=1, ge=1, le=100)
    # V6.2: group membership & free-form tags.
    group_id: int | None = None
    tags: list[str] = Field(default_factory=list)
    is_active: bool = True

    @model_validator(mode="after")
    def _check_tcp_target(self) -> "MonitorCreateRequest":
        if self.monitor_type == "tcp" and not _valid_tcp_target(self.url):
            raise ValueError(
                "TCP monitors require a host:port target (e.g. db.example.com:5432)"
            )
        if self.monitor_type == "dns":
            if not _valid_dns_hostname(self.url):
                raise ValueError(
                    "DNS monitors require a valid hostname "
                    "(e.g. example.com — no spaces, port or path)"
                )
            # An empty expected value means "any non-empty answer".
            if self.dns_expected_value is not None:
                self.dns_expected_value = self.dns_expected_value.strip() or None
        else:
            # Clearing convention: DNS fields only exist on DNS monitors.
            self.dns_record_type = DNS_DEFAULT_RECORD_TYPE  # type: ignore[assignment]
            self.dns_expected_value = None
        # V17: gRPC / UDP monitors target a host:port. gRPC needs a
        # "Service/Method" (Phase 1 is a unary liveness probe); UDP's
        # expected response is stripped, empty meaning "any reply".
        # Clearing convention, as for DNS: fields only exist on the
        # type they configure.
        if self.monitor_type == "grpc":
            if not _valid_host_port(self.url):
                raise ValueError(
                    "gRPC monitors require a host:port target "
                    "(e.g. api.example.com:443)"
                )
            if not _valid_grpc_method(self.grpc_method):
                raise ValueError(
                    "gRPC monitors require a grpc_method in "
                    '"Service/Method" form (e.g. health.v1.Health/Check)'
                )
            self.udp_payload = None
            self.udp_expected_response = None
        elif self.monitor_type == "udp":
            if not _valid_host_port(self.url):
                raise ValueError(
                    "UDP monitors require a host:port target "
                    "(e.g. dns.example.com:53)"
                )
            if self.udp_expected_response is not None:
                self.udp_expected_response = self.udp_expected_response.strip() or None
            self.grpc_method = None
            self.grpc_use_tls = None
        else:
            self.grpc_method = None
            self.grpc_use_tls = None
            self.udp_payload = None
            self.udp_expected_response = None
        # V18: browser monitors are cloud-only, single-region, and
        # always start from a validated http(s) URL with an ordered
        # step list. Non-browser types clear browser_steps (clearing
        # convention, as for dns_*/grpc_*/udp_*).
        if self.monitor_type == "browser":
            if self.browser_steps is None:
                raise ValueError("Browser monitors require browser_steps")
            validate_http_url(self.url)
            _validate_browser_step_list(
                self.browser_steps, timeout_ms=self.timeout_ms
            )
            if self.interval_seconds < 60:
                raise ValueError(
                    "Browser monitors require interval_seconds of at least 60"
                )
            if self.regions != ["us-east"]:
                raise ValueError(
                    'Browser monitors run in a single region: ["us-east"]'
                )
        else:
            self.browser_steps = None
        # Issue #62 (SSRF): http/tcp targets are fetched by the worker
        # from inside the deployment network — reject non-public
        # destinations at save time (connect time re-validates).
        # V16.4 fix: monitors ASSIGNED to a probe agent are exempt —
        # the trusted runner inside the org's network executes them
        # (reaching internal targets is the point of an agent) and the
        # cloud worker never fetches them. The endpoint still
        # validates agent ownership (404) regardless of this exemption.
        if self.probe_agent_id is None:
            if self.monitor_type == "http":
                validate_http_url(self.url)
            elif self.monitor_type in ("tcp", "grpc", "udp"):
                # V17: grpc/udp dial the same host:port shape from the
                # cloud worker, so the TCP save-time guard applies.
                validate_tcp_target(self.url)
        # Issue #96 (SSRF): a dns target is *resolved* by the cloud
        # worker's resolver, which inside the deployment reaches docker
        # service names and internal suffixes, and a mismatching
        # dns_expected_value echoes up to five answers back to tenant
        # readers — an internal-DNS oracle. DNS monitors are never
        # agent-assigned (rejected below), so there is no probe-agent
        # exemption to honour here and the guard always applies. The
        # worker re-assesses the name and the answers at check time.
        if self.monitor_type == "dns":
            validate_dns_hostname(self.url)
        if not _valid_headers_json(self.request_headers_json):
            raise ValueError(
                "request_headers_json must be a JSON object of string "
                'headers (e.g. {"X-API-Key": "secret"})'
            )
        # V16.2: probe agents execute only http/tcp checks in V16.
        # V17: grpc/udp are cloud-only in Phase 1, like dns.
        # V18: browser monitors are cloud-only too.
        if (
            self.monitor_type in ("dns", "grpc", "udp", "browser")
            and self.probe_agent_id is not None
        ):
            raise ValueError(
                f"{self.monitor_type.upper()} monitors cannot be assigned "
                "to a probe agent (only http/tcp monitors can in V16)"
            )
        return self

    @model_validator(mode="after")
    def _check_regions(self) -> "MonitorCreateRequest":
        if not self.regions:
            raise ValueError("regions must contain at least one region")
        unknown = _unknown_regions(self.regions)
        if unknown:
            raise _region_error(unknown)
        # Dedupe while preserving order.
        self.regions = list(dict.fromkeys(self.regions))
        return self

    @model_validator(mode="after")
    def _check_tags(self) -> "MonitorCreateRequest":
        self.tags = _clean_tags(self.tags)
        return self


class MonitorUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    url: str | None = Field(default=None, min_length=8, max_length=2048)
    method: Method | None = None
    interval_seconds: int | None = Field(default=None, ge=30, le=86400)
    timeout_ms: int | None = Field(default=None, ge=100, le=60000)
    expected_status: int | None = Field(default=None, ge=100, le=599)
    keyword: str | None = Field(default=None, max_length=255)
    monitor_type: MonitorType | None = None
    # V15.1: DNS fields. Explicit null expected value clears it; the
    # monitors API applies the same clearing convention as create when
    # the *effective* type (patch over stored row) is not DNS.
    dns_record_type: DnsRecordType | None = None
    dns_expected_value: str | None = Field(default=None, max_length=255)
    # V17: gRPC / UDP fields. Explicit null clears them (like
    # dns_expected_value); the monitors API applies the same clearing
    # convention when the *effective* type is not grpc/udp.
    grpc_method: str | None = Field(default=None, max_length=255)
    grpc_use_tls: bool | None = None
    udp_payload: str | None = Field(default=None, max_length=65536)
    udp_expected_response: str | None = Field(default=None, max_length=255)
    # V18: explicit null clears the steps; the monitors API applies the
    # clearing convention when the *effective* type is not browser.
    browser_steps: list[BrowserStep] | None = None
    ssl_expiry_warn_days: int | None = Field(default=None, ge=0, le=365)
    # V3.1: rich HTTP assertions & degraded latency thresholds.
    request_headers_json: str | None = None
    request_body: str | None = None
    json_path_assertion: str | None = Field(default=None, max_length=255)
    degraded_threshold_ms: int | None = Field(default=None, ge=1, le=300000)
    # V4.2: on-call escalation policy applied to this monitor's incidents.
    escalation_policy_id: int | None = None
    # V16.2: probe-agent assignment. An explicit null clears the
    # assignment (back to PulseGrid cloud); omitted leaves it unchanged.
    # The monitors API validates the effective type/agent pair.
    probe_agent_id: int | None = None
    # V4.3: multi-region probing & failure confirmation.
    regions: list[str] | None = None
    failure_threshold: int | None = Field(default=None, ge=1, le=100)
    # V6.2: group membership & free-form tags. An explicit null group_id
    # ungroups the monitor; ``tags`` replaces the whole list (an empty
    # list clears it).
    group_id: int | None = None
    tags: list[str] | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _check_regions(self) -> "MonitorUpdateRequest":
        if "regions" in self.model_fields_set:
            if not self.regions:
                raise ValueError("regions must contain at least one region")
            unknown = _unknown_regions(self.regions)
            if unknown:
                raise _region_error(unknown)
            self.regions = list(dict.fromkeys(self.regions))
        if (
            "failure_threshold" in self.model_fields_set
            and self.failure_threshold is None
        ):
            raise ValueError("failure_threshold must be an integer >= 1")
        return self

    @model_validator(mode="after")
    def _check_tags(self) -> "MonitorUpdateRequest":
        if "tags" in self.model_fields_set:
            if self.tags is None:
                raise ValueError("tags must be a list of strings (or omitted)")
            self.tags = _clean_tags(self.tags)
        return self

    @model_validator(mode="after")
    def _check_tcp_target(self) -> "MonitorUpdateRequest":
        # Only when the patch itself switches the monitor to TCP and also
        # carries a target; otherwise the worker reports an invalid target
        # at check time.
        if (
            self.monitor_type == "tcp"
            and self.url is not None
            and not _valid_tcp_target(self.url)
        ):
            raise ValueError(
                "TCP monitors require a host:port target (e.g. db.example.com:5432)"
            )
        # V15.1: same rule for DNS patches that carry a target. Patches
        # that switch *to* DNS without a url, or retarget an existing DNS
        # monitor, are validated against the effective row in the
        # monitors API (which can see the stored url/type).
        if (
            self.monitor_type == "dns"
            and self.url is not None
            and not _valid_dns_hostname(self.url)
        ):
            raise ValueError(
                "DNS monitors require a valid hostname "
                "(e.g. example.com — no spaces, port or path)"
            )
        # V17: same rule for gRPC/UDP patches that carry a target, and
        # for a grpc_method a patch itself sets. Patches that switch to
        # grpc/udp without the other field are validated against the
        # effective row in the monitors API.
        if (
            self.monitor_type == "grpc"
            and self.url is not None
            and not _valid_host_port(self.url)
        ):
            raise ValueError(
                "gRPC monitors require a host:port target "
                "(e.g. api.example.com:443)"
            )
        if (
            self.monitor_type == "udp"
            and self.url is not None
            and not _valid_host_port(self.url)
        ):
            raise ValueError(
                "UDP monitors require a host:port target "
                "(e.g. dns.example.com:53)"
            )
        if (
            "grpc_method" in self.model_fields_set
            and self.grpc_method is not None
            and not _valid_grpc_method(self.grpc_method)
        ):
            raise ValueError(
                "grpc_method must be in \"Service/Method\" form "
                "(e.g. health.v1.Health/Check)"
            )
        # V18: a browser patch carrying a target validates it here; the
        # full effective-row rules (start URL, steps, interval, regions,
        # probe agent, step timeouts vs the effective timeout) are
        # re-validated in the monitors API against the stored row.
        if self.monitor_type == "browser" and self.url is not None:
            validate_http_url(self.url)
        if (
            "browser_steps" in self.model_fields_set
            and self.browser_steps is not None
        ):
            _validate_browser_step_list(
                self.browser_steps, timeout_ms=self.timeout_ms
            )
        if (
            self.monitor_type == "browser"
            and "interval_seconds" in self.model_fields_set
            and self.interval_seconds is not None
            and self.interval_seconds < 60
        ):
            raise ValueError(
                "Browser monitors require interval_seconds of at least 60"
            )
        if (
            self.monitor_type == "browser"
            and "regions" in self.model_fields_set
            and self.regions != ["us-east"]
        ):
            raise ValueError(
                'Browser monitors run in a single region: ["us-east"]'
            )
        # Issue #96 (SSRF): the same guard as create, for a patch that
        # carries both the type and a target. Everything else — a url-only
        # patch, or a type switch with no url — is re-validated against
        # the *effective* row in the monitors API, which can see the
        # stored url/type. A dns monitor can never be agent-assigned (the
        # handler rejects that with 422), so no exemption applies here.
        if self.monitor_type == "dns" and self.url is not None:
            validate_dns_hostname(self.url)
        # Issue #62 (SSRF): validate a patched url against the patch's
        # explicit type when present; when the type is not in the patch
        # the shape of the url picks the interpretation here and the
        # monitors API re-validates against the effective (stored) type.
        # V16.4 fix: only validate here when this patch EXPLICITLY
        # clears the agent assignment (effective state unassigned for
        # sure). Assigning an agent in the same patch, or leaving a
        # stored assignment untouched, defers to the monitors API,
        # which validates the *effective* assignment — agent-assigned
        # monitors are exempt (trusted runner executes them).
        if (
            self.url is not None
            and "url" in self.model_fields_set
            and "probe_agent_id" in self.model_fields_set
            and self.probe_agent_id is None
        ):
            if self.monitor_type == "http":
                validate_http_url(self.url)
            elif self.monitor_type == "tcp":
                validate_tcp_target(self.url)
            elif self.monitor_type is None:
                if _valid_tcp_target(self.url) and "://" not in self.url:
                    validate_tcp_target(self.url)
                else:
                    validate_http_url(self.url)
        if (
            self.monitor_type in ("http", "tcp", "grpc", "udp")
            and "dns_record_type" in self.model_fields_set
        ):
            self.dns_record_type = DNS_DEFAULT_RECORD_TYPE  # type: ignore[assignment]
        if (
            self.monitor_type in ("http", "tcp", "grpc", "udp")
            and "dns_expected_value" in self.model_fields_set
        ):
            self.dns_expected_value = None
        if "dns_expected_value" in self.model_fields_set and isinstance(
            self.dns_expected_value, str
        ):
            self.dns_expected_value = self.dns_expected_value.strip() or None
        # V17: clearing convention for the grpc/udp fields, mirroring
        # DNS above (the monitors API does the same for the effective
        # row, so a switch with no new fields also clears them).
        if self.monitor_type in ("http", "tcp", "dns"):
            for field_name in (
                "grpc_method",
                "grpc_use_tls",
                "udp_payload",
                "udp_expected_response",
                "browser_steps",
            ):
                if field_name in self.model_fields_set:
                    setattr(self, field_name, None)
        elif self.monitor_type == "grpc":
            for field_name in (
                "udp_payload",
                "udp_expected_response",
                "browser_steps",
            ):
                if field_name in self.model_fields_set:
                    setattr(self, field_name, None)
        elif self.monitor_type == "udp":
            for field_name in ("grpc_method", "grpc_use_tls", "browser_steps"):
                if field_name in self.model_fields_set:
                    setattr(self, field_name, None)
        elif self.monitor_type == "browser":
            for field_name in (
                "grpc_method",
                "grpc_use_tls",
                "udp_payload",
                "udp_expected_response",
            ):
                if field_name in self.model_fields_set:
                    setattr(self, field_name, None)
        if "udp_expected_response" in self.model_fields_set and isinstance(
            self.udp_expected_response, str
        ):
            self.udp_expected_response = self.udp_expected_response.strip() or None
        if "request_headers_json" in self.model_fields_set and not _valid_headers_json(
            self.request_headers_json
        ):
            raise ValueError(
                "request_headers_json must be a JSON object of string "
                'headers (e.g. {"X-API-Key": "secret"})'
            )
        return self

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "MonitorUpdateRequest":
        """Issue #135: the NOT NULL ``monitors`` columns cannot be nulled.

        ``regions`` / ``tags`` / ``failure_threshold`` already had their own
        guards (``_check_regions`` / ``_check_tags``) and are deliberately not
        repeated here — this extends the existing structure instead of adding
        a competing validator. Everything else listed maps to a
        ``Mapped[...]`` column without ``nullable=True``, so an explicit null
        reached the handler's setattr loop and failed at commit with an
        unhandled IntegrityError (500). The nullable columns (``keyword``,
        ``request_headers_json``, ``request_body``, ``json_path_assertion``,
        ``degraded_threshold_ms``, ``dns_expected_value``,
        ``grpc_method`` / ``grpc_use_tls`` / ``udp_payload`` /
        ``udp_expected_response``, ``ssl_expiry_warn_days`` and the
        ``escalation_policy_id`` / ``probe_agent_id`` / ``group_id``
        links) are intentional clears and stay unguarded.

        Defined *after* ``_check_tcp_target`` on purpose: that validator
        rewrites ``dns_record_type`` to ``DNS_DEFAULT_RECORD_TYPE`` when the
        patch itself sets ``monitor_type`` to http/tcp, and this rewrite must
        keep winning so the normalization path is unchanged. Where nothing
        normalizes it — a stored DNS monitor, or a patch that does not carry
        ``monitor_type`` — an explicit null now 422s instead of hitting the
        NOT NULL column.
        """
        for field_name in (
            "name",
            "url",
            "method",
            "interval_seconds",
            "timeout_ms",
            "expected_status",
            "monitor_type",
            "dns_record_type",
            "is_active",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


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
    monitor_type: str
    # V15.1: DNS record configuration ("A"/None on non-DNS monitors).
    dns_record_type: str
    dns_expected_value: str | None
    # V17: gRPC / UDP configuration (None on non-matching monitors).
    # ``udp_payload`` is masked to "***" for non-writer reads by the
    # monitors API (it may carry credentials).
    grpc_method: str | None
    grpc_use_tls: bool | None
    udp_payload: str | None
    udp_expected_response: str | None
    # V18: parsed browser steps (None on non-browser monitors). Fill
    # values are masked to "***" for non-writer reads by the API.
    browser_steps: list[BrowserStep] | None = None
    ssl_expiry_warn_days: int | None
    request_headers_json: str | None
    request_body: str | None
    json_path_assertion: str | None
    degraded_threshold_ms: int | None
    escalation_policy_id: int | None
    # V16.2: assigned probe agent (null = PulseGrid cloud executes it).
    probe_agent_id: int | None
    # V4.3: parsed from regions_json by the ORM property.
    regions: list[str]
    failure_threshold: int
    # V6.2: group_id is the FK column (null = ungrouped); tags comes from
    # the ORM property that parses the tags JSON column.
    group_id: int | None
    tags: list[str]
    is_active: bool
    last_status: str | None
    last_latency_ms: int | None
    last_checked_at: datetime | None
    created_at: datetime
    # Response-only: stamped from the monitor's latest check result.
    ssl_expiry_days: int | None = None
    # V16.2 response-only: name of the assigned probe agent (null on
    # cloud monitors) — stamped by the monitors API like ssl_expiry_days.
    probe_agent_name: str | None = None


class BrowserStepResult(BaseModel):
    """One executed browser step's outcome (V18).

    Deliberately excludes selectors, fill values and expected text so
    run history can never echo secrets back to readers.
    """

    name: str
    action: str
    status: Literal["pass", "fail"]
    duration_ms: int
    error: str | None = None


class BrowserRunRead(BaseModel):
    """One browser-service execution (V18).

    The screenshot blob is never serialized here — ``screenshot_available``
    tells the UI to offer the authenticated screenshot endpoint instead.
    """

    model_config = ORM
    id: int
    monitor_id: int
    status: str
    total_duration_ms: int
    step_results: list[BrowserStepResult] = []
    error_message: str | None
    screenshot_available: bool = False
    ran_at: datetime


class CheckResultRead(BaseModel):
    model_config = ORM
    id: int
    monitor_id: int
    status: str
    # V4.3: which probe region produced this result.
    region: str
    latency_ms: int | None
    status_code: int | None
    error_message: str | None
    assertion_error: str | None
    ssl_expiry_days: int | None
    checked_at: datetime


class MonitorStats(BaseModel):
    monitor_id: int
    window_hours: int = 24
    total_checks: int
    up_checks: int
    down_checks: int
    degraded_checks: int = 0
    uptime_percent: float
    avg_latency_ms: float | None
    last_status: str | None


# --- V4.3: latency percentiles & per-region metrics ------------------------------
class LatencyMetrics(BaseModel):
    p50_ms: float | None
    p95_ms: float | None
    p99_ms: float | None
    avg_ms: float | None
    uptime_pct: float | None
    total_checks: int


class MonitorMetrics(BaseModel):
    monitor_id: int
    days: int
    generated_at: datetime
    overall: LatencyMetrics
    regions: dict[str, LatencyMetrics]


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
    # Null for heartbeat incidents (V4.1) — those carry heartbeat_id instead.
    monitor_id: int | None
    heartbeat_id: int | None = None
    title: str
    severity: Severity
    status: IncidentStatus
    started_at: datetime
    resolved_at: datetime | None
    # V3.2: acknowledgement (MTTA input) — set via POST /incidents/{id}/acknowledge.
    acknowledged_at: datetime | None = None
    acknowledged_by: int | None = None
    # V11.2: recurrence fingerprint — null on incidents created before then.
    fingerprint: str | None = None
    # V12.2: true when the worker opened this incident while an upstream
    # dependency was already down — alerts, webhooks, subscriber
    # notifications and remediation were skipped for it.
    suppressed_by_dependency: bool | None = None
    created_at: datetime


class IncidentPatchRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    severity: Severity | None = None
    status: IncidentStatus | None = None

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "IncidentPatchRequest":
        """Issue #135: all three ``incidents`` columns are NOT NULL.

        ``patch_incident`` applies ``model_dump(exclude_unset=True)`` through
        a plain setattr loop, so an explicit null reached commit and raised an
        unhandled IntegrityError (500). The nullable incident columns
        (``monitor_id``, ``heartbeat_id``, ``fingerprint``,
        ``suppressed_by_dependency``, the resolved/acknowledged/escalated
        timestamps) are not patch fields here and are unaffected.
        """
        for field_name in ("title", "severity", "status"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class IncidentUpdateRead(BaseModel):
    model_config = ORM
    id: int
    incident_id: int
    message: str
    is_public: bool
    status: str
    created_at: datetime


# --- Incident comments (internal, authored; separate from IncidentUpdate) -----
class _IncidentCommentBody(BaseModel):
    body: str = Field(min_length=1, max_length=4000)

    @field_validator("body", mode="after")
    @classmethod
    def _reject_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("body cannot be blank")
        return value


class IncidentCommentCreateRequest(_IncidentCommentBody):
    pass


class IncidentCommentPatchRequest(_IncidentCommentBody):
    pass


class IncidentCommentRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    incident_id: int
    author_id: int | None
    author_name: str
    author_email: str | None
    body: str
    mentioned_user_ids: list[int]
    edited_at: datetime | None
    is_deleted: bool
    created_at: datetime


class IncidentCommentListResponse(BaseModel):
    items: list[IncidentCommentRead]
    total: int
    limit: int
    offset: int


# --- V11.2: incident recurrence (clusters & similar incidents) ------------------------
class IncidentClusterRead(BaseModel):
    """One recurring-incident pattern (a fingerprint group)."""

    model_config = ORM
    id: int
    org_id: int
    fingerprint: str
    # Title of the first occurrence — the cluster's display label.
    title: str
    occurrence_count: int
    first_seen: datetime
    last_seen: datetime


class SimilarIncidentRead(BaseModel):
    """One ranked "similar incident" hit with its match metadata."""

    incident: IncidentRead
    # Jaccard similarity (0.0–1.0) of the two titles' normalized tokens.
    similarity: float
    # True when the fingerprints match exactly (same target + same tokens).
    same_fingerprint: bool


# --- Postmortems (V4.4) ---------------------------------------------------------------
class ActionItem(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    owner: str | None = Field(default=None, max_length=255)
    done: bool = False


class PostmortemUpsertRequest(BaseModel):
    summary: str | None = None
    root_cause: str | None = None
    impact: str | None = None
    action_items: list[ActionItem] = []
    is_public: bool = False


class PostmortemRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    incident_id: int
    summary: str | None = None
    root_cause: str | None = None
    impact: str | None = None
    # Parsed from the model's action_items_json column via from_attributes.
    action_items: list[ActionItem] = []
    is_public: bool
    published_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


# --- Maintenance windows (V3.2, recurring V13.1) --------------------------------------
#: Longest a single maintenance window may last.
MAX_MAINTENANCE_DURATION = timedelta(days=30)


def _as_utc_dt(value: datetime) -> datetime:
    """Treat naive datetimes as UTC so mixed-offset inputs stay comparable."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


class MaintenanceWindowCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    # None = org-wide window covering every monitor in the organization.
    monitor_id: int | None = None
    starts_at: datetime
    ends_at: datetime
    # V13.1 recurrence: the template row is occurrence #1; later
    # occurrences are materialized by the worker/API (see
    # app.core.maintenance). ``recurrence_days`` is a CSV of lowercase
    # weekday tokens for weekly rules; ``recurrence_until`` is the
    # inclusive last occurrence start.
    recurrence: Literal["none", "daily", "weekly", "monthly"] = "none"
    recurrence_interval: int = Field(default=1, ge=1, le=12)
    recurrence_days: str | None = None
    recurrence_until: datetime | None = None
    # V13.2: public exposure + opt-in subscriber notices.
    is_public: bool = True
    notify_subscribers: bool = False

    @model_validator(mode="after")
    def _check_rules(self) -> "MaintenanceWindowCreateRequest":
        starts_at = _as_utc_dt(self.starts_at)
        ends_at = _as_utc_dt(self.ends_at)
        if ends_at <= starts_at:
            raise ValueError("ends_at must be after starts_at")
        if ends_at - starts_at > MAX_MAINTENANCE_DURATION:
            raise ValueError("maintenance window duration must be 30 days or less")
        # Store the normalized weekday CSV (lowercase, deduped, Mon-first).
        self.recurrence_days = normalize_days_csv(self.recurrence_days)
        if self.recurrence == "weekly" and not self.recurrence_days:
            raise ValueError(
                "weekly recurrence requires at least one valid weekday "
                "(mon,tue,wed,thu,fri,sat,sun)"
            )
        if self.recurrence_until is not None:
            if _as_utc_dt(self.recurrence_until) <= starts_at:
                raise ValueError("recurrence_until must be after starts_at")
        if self.recurrence == "none" and (
            self.recurrence_interval != 1
            or self.recurrence_days is not None
            or self.recurrence_until is not None
        ):
            raise ValueError(
                "recurrence fields are only allowed when recurrence is "
                "daily, weekly or monthly"
            )
        return self


class MaintenanceWindowPatchRequest(BaseModel):
    """``PATCH /maintenance-windows/{id}`` body — only present fields change.

    Template rows only: patching a materialized occurrence (``parent_id``
    set) is rejected by the endpoint with 400 — edit the series, not an
    occurrence. Explicit nulls clear ``recurrence_days`` /
    ``recurrence_until``; the merged state is validated by the endpoint
    (weekly needs weekdays, ``recurrence_until`` after ``starts_at``,
    no recurrence fields on ``none``, duration <= 30 days).
    """

    title: str | None = Field(default=None, min_length=1, max_length=255)
    monitor_id: int | None = None
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    recurrence: Literal["none", "daily", "weekly", "monthly"] | None = None
    recurrence_interval: int | None = Field(default=None, ge=1, le=12)
    recurrence_days: str | None = None
    recurrence_until: datetime | None = None
    # V13.2 flags — only present fields change.
    is_public: bool | None = None
    notify_subscribers: bool | None = None

    @field_validator("recurrence_days")
    @classmethod
    def _normalize_days(cls, value: str | None) -> str | None:
        return normalize_days_csv(value)

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "MaintenanceWindowPatchRequest":
        """Issue #135: the NOT NULL ``maintenance_windows`` columns.

        Two distinct failures are closed here:

        * ``starts_at`` / ``ends_at`` — ``patch_maintenance_window`` merges
          the patch onto the stored row and immediately calls
          ``as_utc(merged["starts_at"])`` (``app/core/maintenance.py``), which
          dereferences ``None.tzinfo`` and raises AttributeError. That crash
          happens *before* any commit, so it was a 500 on a required bound
          rather than the NOT NULL IntegrityError the other fields produce.
        * ``title`` / ``recurrence`` / ``recurrence_interval`` / ``is_public``
          / ``notify_subscribers`` — NOT NULL columns; an explicit null
          reached commit and raised an unhandled IntegrityError (500).

        ``monitor_id``, ``recurrence_days`` and ``recurrence_until`` are
        nullable and stay clearable, as the class docstring documents.
        """
        for field_name in (
            "title",
            "starts_at",
            "ends_at",
            "recurrence",
            "recurrence_interval",
            "is_public",
            "notify_subscribers",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class MaintenanceWindowRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    monitor_id: int | None
    title: str
    starts_at: datetime
    ends_at: datetime
    created_by: int | None
    created_at: datetime
    # V13.1 recurrence rule + series membership. ``next_occurrence_at``
    # is computed per request (the next time the series actually runs at
    # or after now — the template's own start when still future, else the
    # first expanded occurrence); null for one-off windows.
    recurrence: Literal["none", "daily", "weekly", "monthly"]
    recurrence_interval: int
    recurrence_days: str | None
    recurrence_until: datetime | None
    parent_id: int | None
    next_occurrence_at: datetime | None = None
    # V13.2 flags.
    is_public: bool
    notify_subscribers: bool


class MaintenanceOccurrencePreview(BaseModel):
    """One computed occurrence from :func:`GET /maintenance-windows/{id}/occurrences`."""

    starts_at: datetime
    ends_at: datetime


#: Notice kinds the worker plans for a maintenance window (V13.2).
MaintenanceNoticeKind = Literal["reminder_24h", "starting_1h", "started"]
#: Delivery lifecycle of a planned notice.
MaintenanceNoticeStatus = Literal["pending", "sent", "failed", "skipped"]


class MaintenanceNoticeRead(BaseModel):
    """One planned maintenance notice (:func:`GET /maintenance-windows/notices`)."""

    model_config = ORM
    id: int
    org_id: int
    window_id: int
    kind: str
    scheduled_for: datetime
    status: str
    sent_at: datetime | None
    error_message: str | None
    created_at: datetime


#: Lifecycle of a maintenance-calendar event relative to now (V13.3).
MaintenanceEventStatus = Literal["upcoming", "active", "ended"]


class MaintenanceCalendarEvent(BaseModel):
    """One maintenance occurrence on the dashboard calendar (V13.3).

    ``id`` is the underlying window row's id — virtual occurrences of a
    recurring template (computed on the fly when the worker has not
    materialized them yet) all carry the template's id.
    ``occurrence_start`` is the key events are deduped and sorted by;
    ``starts_at``/``ends_at`` are the occurrence's actual bounds.
    """

    id: int
    occurrence_start: datetime
    title: str
    starts_at: datetime
    ends_at: datetime
    monitor_id: int | None
    monitor_name: str | None
    is_recurring: bool
    status: MaintenanceEventStatus


# --- Dashboard stats (V3.2) -------------------------------------------------------------
class DashboardStats(BaseModel):
    """Org-wide dashboard aggregates including MTTA/MTTR incident averages."""

    total_monitors: int
    active_monitors: int
    up_monitors: int
    down_monitors: int
    degraded_monitors: int
    open_incidents: int
    # Mean time to acknowledge: acknowledged_at - started_at over incidents
    # that have been acknowledged. Mean time to resolve: resolved_at -
    # started_at over resolved incidents. None when there is no data yet.
    mtta_seconds: float | None = None
    mttr_seconds: float | None = None


# --- Webhooks ---------------------------------------------------------------------
#: Event types an endpoint can subscribe to (V5.3). ``heartbeat.missed`` is
#: emitted by the worker heartbeat scan; ``webhook.test`` only ever fires
#: from the manual test endpoint (which bypasses filtering by design).
WEBHOOK_EVENT_TYPES = (
    "incident.opened",
    "incident.resolved",
    "heartbeat.missed",
    "check.status_changed",
    "webhook.test",
)


def _validate_events(value: list[str] | None) -> list[str] | None:
    if value is None:
        return None
    unknown = sorted(set(value) - set(WEBHOOK_EVENT_TYPES))
    if unknown:
        raise ValueError(f"unknown webhook event types: {', '.join(unknown)}")
    return value


class WebhookCreateRequest(BaseModel):
    url: str = Field(min_length=8, max_length=2048)
    secret: str | None = Field(default=None, max_length=128)
    name: str | None = Field(default=None, max_length=120)
    #: Subscribed event types; None (the default) subscribes to every event.
    events: list[str] | None = None
    is_active: bool = True
    #: Total attempts per logical delivery before dead-lettering (V14.1);
    #: 1 restores the legacy single-shot behaviour.
    max_attempts: int = Field(default=5, ge=1, le=10)

    @model_validator(mode="after")
    def _check_events(self) -> "WebhookCreateRequest":
        _validate_events(self.events)
        validate_http_url(self.url)  # Issue #62 (SSRF)
        return self


class WebhookPatchRequest(BaseModel):
    """Partial update — omitted fields are untouched.

    Only ``url`` and ``is_active`` are NOT NULL columns and so reject an
    explicit ``null`` (#133). The others are deliberately nullable and
    stay clearable: ``name`` (a nullable column), ``events`` (``events_json``
    NULL means "subscribed to every event" — the pre-V5.3 dispatch
    behaviour, and the way a caller unsubscribes from everything), and
    ``max_attempts`` (the router pops an explicit null as "leave
    unchanged" rather than rejecting it).
    """

    url: str | None = Field(default=None, min_length=8, max_length=2048)
    name: str | None = Field(default=None, max_length=120)
    #: Replaces the subscription list wholesale; None subscribes to every event.
    events: list[str] | None = None
    is_active: bool | None = None
    #: Total attempts per logical delivery (V14.1), bounded 1-10.
    max_attempts: int | None = Field(default=None, ge=1, le=10)

    @model_validator(mode="after")
    def _no_null_required(self) -> "WebhookPatchRequest":
        # url / is_active only — see the class docstring for why name,
        # events and max_attempts are intentionally absent.
        for field in ("url", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self

    @model_validator(mode="after")
    def _check_events(self) -> "WebhookPatchRequest":
        _validate_events(self.events)
        if self.url is not None:  # Issue #62 (SSRF)
            validate_http_url(self.url)
        return self


class WebhookRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    url: str
    name: str | None = None
    secret_hint: str
    #: Null means "all events" (legacy endpoint or explicit unsubscribe-all).
    events: list[str] | None = None
    is_active: bool
    #: Total attempts per logical delivery before dead-lettering (V14.1).
    max_attempts: int = 5
    created_at: datetime


class WebhookSecret(BaseModel):
    """Full signing secret, fetched on demand for the copy button (V5.3)."""

    secret: str


class WebhookDeliveryRead(BaseModel):
    model_config = ORM
    id: int
    endpoint_id: int
    event_type: str
    payload_json: str
    response_status: int | None = None
    #: Round-trip duration of this attempt in milliseconds (V14.1).
    duration_ms: int | None = None
    success: bool
    error_message: str | None = None
    delivered_at: datetime
    #: 1-based attempt number within the logical delivery (V14.1).
    attempt: int = 1
    #: delivered | retry_scheduled | failed | dead (V14.1).
    status: str | None = None
    #: When the worker sweep will retry this attempt; null when terminal.
    next_attempt_at: datetime | None = None
    #: UUID shared by every attempt of one logical delivery.
    group_id: str | None = None


class WebhookTestResult(BaseModel):
    delivered: bool
    status_code: int | None = None
    error: str | None = None


class AlertChannelTestResult(BaseModel):
    """Result of POST /alert-channels/{id}/test — mirrors WebhookTestResult.

    A test fires one *real* trigger against PagerDuty/Opsgenie (single
    attempt, no retry scheduling); ``delivered``/``status_code`` report
    that attempt, and ``error`` is a generic reason when nothing was
    attempted (invalid channel configuration).
    """

    delivered: bool
    status_code: int | None = None
    error: str | None = None


# --- Public status page -------------------------------------------------------------
class StatusDailyBucket(BaseModel):
    """One day of check history for a monitor (V3.3 90-day bar strip).

    ``status`` is the worst-of-day aggregate (down > degraded > up);
    ``"none"`` means no checks were recorded that day.
    """

    date: str  # YYYY-MM-DD
    status: str  # up | degraded | down | none
    checks: int
    downs: int


class StatusMonitor(BaseModel):
    id: int
    name: str
    is_active: bool
    last_status: str | None
    last_checked_at: datetime | None
    uptime_percent_24h: float | None
    # V3.3: 90 daily buckets, oldest first, always 90 entries ending today.
    daily_buckets: list[StatusDailyBucket] = []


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
    """One incident on the main public status page.

    ``monitor_id``/``monitor_name`` are null for heartbeat incidents (V4.1),
    which carry a heartbeat instead — ``heartbeat_name`` then holds the
    resolved display name (null only if the heartbeat row is gone or the
    incident carries neither source id). Mirrors ``StatusArchiveIncident``.
    """

    id: int
    monitor_id: int | None = None
    monitor_name: str | None = None
    heartbeat_name: str | None = None
    title: str
    severity: str
    status: str
    started_at: datetime
    resolved_at: datetime | None = None
    updates: list[StatusIncidentUpdate] = []


class StatusPostmortem(BaseModel):
    """Published postmortem as shown on the public status page (V4.4)."""

    id: int
    incident_id: int
    incident_title: str
    severity: str
    summary: str | None = None
    root_cause: str | None = None
    impact: str | None = None
    action_items: list[ActionItem] = []
    published_at: datetime | None = None


class StatusUpcomingMaintenance(BaseModel):
    """One upcoming public maintenance window (V13.2).

    Used both in the status page payload (``upcoming_maintenance``) and
    by ``GET /public/status/{slug}/maintenance``.
    """

    id: int
    title: str
    starts_at: datetime
    ends_at: datetime
    # None = org-wide window covering every monitor.
    monitor_name: str | None = None
    is_recurring: bool = False


class StatusPageResponse(BaseModel):
    org_name: str
    org_slug: str
    generated_at: datetime
    monitors: list[StatusMonitor]
    recent_checks: list[StatusCheck]
    open_incidents: list[StatusIncident]
    recently_resolved_incidents: list[StatusIncident] = []
    #: Issue #193: true when any incident list or the public-update total was
    #: capped — the newest ``STATUS_PAGE_*_LIMIT`` entries were kept and the
    #: oldest dropped, so this payload is partial rather than complete.
    truncated: bool = False
    # V4.4: published postmortems, newest first.
    postmortems: list[StatusPostmortem] = []
    # V3.3: org branding for the status page chrome.
    brand_color: str | None = None
    logo_url: str | None = None
    announcement_banner: str | None = None
    # V13.2: public, not-ended windows starting within the next 14 days
    # (active windows included), soonest first.
    upcoming_maintenance: list[StatusUpcomingMaintenance] = []


class SubscribeRequest(BaseModel):
    email: EmailStr


class SubscribeResponse(BaseModel):
    # "subscribed" (webhook, issue #98) | "already_subscribed" |
    # "confirmation_sent" (email double opt-in pending) | "confirmed"
    status: str
    message: str


class UnsubscribeResponse(BaseModel):
    status: str
    message: str


# --- V3.4: audit logs & SLA report export ---------------------------------------
class AuditLogRead(BaseModel):
    id: int
    org_id: int
    actor_user_id: int | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    # Parsed metadata_json (None when absent or unparseable).
    metadata: dict[str, Any] | None = None
    ip_address: str | None = None
    created_at: datetime


class AuditLogListResponse(BaseModel):
    items: list[AuditLogRead]
    total: int
    limit: int
    offset: int


class SlaMonitorRow(BaseModel):
    monitor_id: int
    name: str
    total_checks: int
    # None when the monitor has no checks in the window.
    uptime_percent: float | None = None
    # Estimated from down checks × monitor interval (see reports.py).
    downtime_minutes: float
    incident_count: int


class SlaSummary(BaseModel):
    monitor_count: int
    total_checks: int
    avg_uptime_percent: float | None = None
    total_downtime_minutes: float
    total_incidents: int


class SlaReport(BaseModel):
    org_name: str
    org_slug: str
    days: int
    generated_at: datetime
    monitors: list[SlaMonitorRow]
    summary: SlaSummary


# --- Heartbeats / cron-job monitoring (V4.1) ---------------------------------------
class HeartbeatCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    expected_interval_seconds: int = Field(default=3600, ge=30, le=31_536_000)
    grace_seconds: int = Field(default=60, ge=0, le=86_400)


class HeartbeatUpdateRequest(BaseModel):
    """Partial update — omitted fields are untouched.

    Every patchable column is NOT NULL on ``Heartbeat`` (the status /
    last-ping columns are owned by the ping ingest and the check worker),
    so an explicit ``null`` is rejected with a 422 rather than being
    written into the row and failing at commit (#133).
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    expected_interval_seconds: int | None = Field(default=None, ge=30, le=31_536_000)
    grace_seconds: int | None = Field(default=None, ge=0, le=86_400)
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_null_required(self) -> "HeartbeatUpdateRequest":
        for field in ("name", "expected_interval_seconds", "grace_seconds", "is_active"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class HeartbeatRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    # The ping URL secret — returned in full only to a *human* writer role
    # (the tier that builds the curl snippet; issue #76 masks it, along
    # with API keys of either scope, on member-facing reads). Unlike API
    # keys this is stored in the clear because it must be copy-pastable
    # into a cron job.
    token: str
    expected_interval_seconds: int
    grace_seconds: int
    status: str  # pending | up | down
    last_ping_at: datetime | None
    last_ping_ip: str | None
    last_payload: str | None
    is_active: bool
    created_at: datetime


class HeartbeatPingResponse(BaseModel):
    """Response to GET|POST /ping/{token} — kept tiny so it's safe to log."""

    status: Literal["ok"] = "ok"
    name: str


# --- Escalation policies (V4.2) ----------------------------------------------------
class EscalationStepCreate(BaseModel):
    """One rung of a policy: notify *alert_channel_id* after *delay_minutes*."""

    alert_channel_id: int
    # 0 fires as soon as the incident is open; the cap keeps typos from
    # silently parking an escalation for weeks.
    delay_minutes: int = Field(default=0, ge=0, le=10_080)


class EscalationStepRead(BaseModel):
    model_config = ORM
    id: int
    policy_id: int
    step_order: int
    delay_minutes: int
    alert_channel_id: int


class EscalationPolicyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    # Steps are ordered by list position; step_order is assigned server-side.
    steps: list[EscalationStepCreate] = Field(min_length=1)


class EscalationPolicyUpdateRequest(BaseModel):
    """Partial update — only the provided fields change.

    ``name`` is a NOT NULL column and ``steps`` is a required
    wholesale-replace collection (``min_length=1`` at creation), so an
    explicit ``null`` on either is a client error and is rejected here
    (issue #156: the null used to fall through the handler's ``is not
    None`` guards to a misleading 200 no-op). ``description`` maps to a
    nullable column and an explicit ``null`` remains the documented
    "clear this" path — it is deliberately NOT in the guard list, and a
    blanket reject-all-nulls here would be a silent regression.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    # When provided, replaces the policy's steps wholesale (re-numbered from 1).
    steps: list[EscalationStepCreate] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _no_null_fields(self) -> "EscalationPolicyUpdateRequest":
        # ``description`` is intentionally absent — nullable clear path.
        for field_name in ("name", "steps"):
            if getattr(self, field_name) is None and field_name in self.model_fields_set:
                raise ValueError(f"{field_name} cannot be null")
        return self


class EscalationPolicyRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    description: str | None
    created_at: datetime
    steps: list[EscalationStepRead] = []


# --- Synthetic multi-step workflows (V5.1) -----------------------------------------
class WorkflowStep(BaseModel):
    """One HTTP request inside a synthetic workflow.

    Later steps can reference values extracted by earlier ones through
    ``{{var}}`` placeholders in ``url``, ``headers``, and ``body``.
    ``extract_var`` / ``extract_path`` pull a JSON value out of this step's
    response (dotted path, e.g. ``data.token`` or ``items.0.id``);
    ``assert_contains`` requires a substring in the response body.
    """

    name: str = Field(min_length=1, max_length=120)
    method: Method = "GET"
    url: str = Field(min_length=1, max_length=2048)
    headers: dict[str, str] | None = None
    body: str | None = Field(default=None, max_length=8192)
    expected_status: int = Field(default=200, ge=100, le=599)
    extract_var: str | None = Field(default=None, max_length=64)
    extract_path: str | None = Field(default=None, max_length=255)
    assert_contains: str | None = Field(default=None, max_length=512)

    @model_validator(mode="after")
    def _check_extraction_pair(self) -> "WorkflowStep":
        # Extraction only makes sense as a pair: a variable with no path can
        # never be populated, and a path with no variable would be discarded.
        if bool(self.extract_var) != bool(self.extract_path):
            raise ValueError("extract_var and extract_path must be set together")
        # Issue #62 (SSRF): steps are fetched by the worker. Templated
        # urls (``{{var}}`` placeholders, filled from earlier steps) are
        # validated against the rendered url at run time instead.
        if "{{" not in self.url:
            validate_http_url(self.url)
        return self


class WorkflowStepResult(BaseModel):
    """Outcome of one step within a SyntheticRun (parsed from step JSON)."""

    name: str
    status: Literal["pass", "fail"]
    duration_ms: int
    status_code: int | None = None
    error: str | None = None


class SyntheticWorkflowCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    interval_seconds: int = Field(default=300, ge=60, le=86_400)
    steps: list[WorkflowStep] = Field(min_length=1, max_length=20)
    is_active: bool = True


class SyntheticWorkflowUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    interval_seconds: int | None = Field(default=None, ge=60, le=86_400)
    # When provided, replaces the workflow's steps wholesale (revalidated).
    steps: list[WorkflowStep] | None = Field(default=None, min_length=1, max_length=20)
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "SyntheticWorkflowUpdateRequest":
        """Issue #135 — ``steps`` is the silent-data-loss half of this bug.

        ``name`` / ``interval_seconds`` / ``is_active`` map to NOT NULL
        columns and 500'd with an unhandled IntegrityError at commit, like
        the other endpoints.

        ``steps`` did **not** 500. ``update_workflow`` stores
        ``json.dumps(updates["steps"])`` into the NOT NULL ``steps_json``
        column, so ``{"steps": null}`` wrote the four-character string
        ``"null"`` and returned **200**; the model's defensive ``steps``
        property then parsed that as a non-list and fell back to ``[]``, so
        the workflow silently lost every step and kept reporting success.
        Rejecting the explicit null here is what preserves ``steps_json`` —
        a 422 that still wiped the column would not fix the data loss.
        """
        for field_name in ("name", "interval_seconds", "steps", "is_active"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class SyntheticWorkflowRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    interval_seconds: int
    # Populated from the ORM's defensive ``steps`` property (parsed from
    # steps_json); the write path validates every step, so rows are well-formed.
    steps: list[WorkflowStep] = []
    is_active: bool
    last_status: str | None  # up | down | null (never run)
    last_duration_ms: int | None
    last_run_at: datetime | None
    created_at: datetime


class SyntheticRunRead(BaseModel):
    model_config = ORM
    id: int
    workflow_id: int
    status: str  # up | down
    total_duration_ms: int
    step_results: list[WorkflowStepResult] = []
    error_message: str | None
    ran_at: datetime


# --- SLOs & error budgets (V5.2) -------------------------------------------------
class SloTargetCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    monitor_id: int
    # Realistic SLO band; the 100 - target_pct allowance stays > 0 so the
    # burn-rate division is always well-defined.
    target_pct: float = Field(ge=90.0, le=99.999)
    window_days: int = Field(default=30, ge=1, le=365)
    burn_rate_threshold: float = Field(default=2.0, ge=1.0, le=100.0)


class SloTargetUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    monitor_id: int | None = None
    target_pct: float | None = Field(default=None, ge=90.0, le=99.999)
    window_days: int | None = Field(default=None, ge=1, le=365)
    burn_rate_threshold: float | None = Field(default=None, ge=1.0, le=100.0)

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "SloTargetUpdateRequest":
        """Issue #135 — every ``slo_targets`` column is NOT NULL, so all five.

        ``monitor_id`` failed differently from its siblings: ``update_slo``
        resolves the target monitor for the response *before* applying
        anything, so an explicit null reached ``_get_org_monitor`` with None,
        found nothing and raised **404 "Monitor not found"** — blaming a
        missing monitor for a malformed body, on a row whose monitor plainly
        exists. It is a NOT NULL column, so the correct answer is 422. The
        other four reached commit and raised an unhandled IntegrityError (500).
        """
        for field_name in (
            "name",
            "monitor_id",
            "target_pct",
            "window_days",
            "burn_rate_threshold",
        ):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class SloTargetRead(BaseModel):
    """SLO configuration plus live error-budget metrics.

    Built explicitly in the API layer (the computed fields are not ORM
    attributes). Uptime counts ``degraded`` checks as good and estimates
    downtime as down checks x monitor interval — the same conventions as
    the V3.4 SLA report. ``current_uptime_pct`` is None when the window
    holds no checks.
    """

    id: int
    org_id: int
    monitor_id: int
    monitor_name: str
    name: str
    target_pct: float
    window_days: int
    burn_rate_threshold: float
    created_at: datetime
    current_uptime_pct: float | None
    error_budget_total_minutes: float
    error_budget_remaining_minutes: float
    error_budget_remaining_pct: float
    burn_rate: float
    status: str  # healthy | warning | exhausted


# --- On-call schedules & rotation overrides (V5.4) --------------------------------
class OnCallParticipant(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: str = Field(min_length=3, max_length=255)


class OnCallScheduleCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    # Display timezone only — rotation math is anchored in UTC.
    timezone: str = Field(default="UTC", min_length=1, max_length=64)
    rotation_type: Literal["daily", "weekly"] = "weekly"
    handoff_hour_utc: int = Field(default=9, ge=0, le=23)
    participants: list[OnCallParticipant] = Field(min_length=1, max_length=20)


class OnCallSchedulePatchRequest(BaseModel):
    """Partial update — omitted fields are untouched. No field may be set
    to an explicit ``null`` (#133): ``name``, ``timezone``, ``rotation_type``
    and ``handoff_hour_utc`` are NOT NULL columns, and ``participants`` —
    although its ``participants_json`` column *is* nullable — is assigned
    through a property setter that does ``json.dumps(list(value))``, so a
    null raises ``TypeError`` before the handler ever commits. A roster is
    replaced wholesale or not at all; there is no "clear the roster"
    meaning here (an empty roster is rejected at create time by
    ``min_length=1``)."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    rotation_type: Literal["daily", "weekly"] | None = None
    handoff_hour_utc: int | None = Field(default=None, ge=0, le=23)
    participants: list[OnCallParticipant] | None = Field(
        default=None, min_length=1, max_length=20
    )

    @model_validator(mode="after")
    def _no_null_fields(self) -> "OnCallSchedulePatchRequest":
        for field in (
            "name",
            "timezone",
            "rotation_type",
            "handoff_hour_utc",
            "participants",
        ):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class OnCallScheduleRead(BaseModel):
    # participants parsed from the model's participants_json column via
    # from_attributes (same pattern as PostmortemRead.action_items).
    model_config = ORM

    id: int
    org_id: int
    name: str
    timezone: str
    rotation_type: str
    handoff_hour_utc: int
    participants: list[OnCallParticipant] = []
    # V15.4: whether a public .ics feed token is minted (the token
    # itself is only returned by the owner/admin mint endpoint).
    has_calendar_token: bool = False
    created_at: datetime


class OnCallCalendarTokenRead(BaseModel):
    """Mint-or-return result for a schedule's public .ics feed (V15.4)."""

    schedule_id: int
    token: str
    #: Path of the public unauthenticated feed (``text/calendar``).
    feed_path: str


class OnCallOverrideCreateRequest(BaseModel):
    responder_name: str = Field(min_length=1, max_length=120)
    responder_email: str = Field(min_length=3, max_length=255)
    starts_at: datetime
    ends_at: datetime
    reason: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _check_range(self) -> "OnCallOverrideCreateRequest":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class OnCallOverrideRead(BaseModel):
    model_config = ORM

    id: int
    schedule_id: int
    responder_name: str
    responder_email: str
    starts_at: datetime
    ends_at: datetime
    reason: str | None
    created_at: datetime


class OnCallResponder(BaseModel):
    name: str
    email: str


class OnCallCurrent(BaseModel):
    """Who is on call right now for one schedule.

    ``source`` says where the responder came from: an active override
    (``starts_at <= now < ends_at``, latest wins) takes precedence over
    the computed rotation slot. ``next_handoff_at`` is the override's end
    while an override is active, otherwise the next rotation boundary —
    and None when the schedule has no usable participants.
    """

    schedule_id: int
    responder: OnCallResponder | None
    source: Literal["override", "rotation", "none"]
    active_override: OnCallOverrideRead | None
    next_handoff_at: datetime | None


# --- Alert silences & notification suppression (V6.1) ---------------------------
class AlertSilenceCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    # None = org-wide scope (every monitor); a value scopes the silence to
    # that one monitor.
    monitor_id: int | None = None
    # None = any severity; otherwise the only severity this silence covers.
    match_severity: Severity | None = None
    reason: str | None = Field(default=None, max_length=500)
    starts_at: datetime
    ends_at: datetime

    @model_validator(mode="after")
    def _check_range(self) -> "AlertSilenceCreateRequest":
        if self.ends_at <= self.starts_at:
            raise ValueError("ends_at must be after starts_at")
        return self


class AlertSilencePatchRequest(BaseModel):
    """Partial update — omitted fields are untouched; explicit nulls clear
    the optional scope filters (``monitor_id`` / ``match_severity`` /
    ``reason``).

    ``name`` and ``is_active`` are NOT NULL columns and cannot be nulled: the
    validator below rejects them with 422 (issue #135 — before that they
    reached commit and raised an unhandled IntegrityError, so this docstring
    was promising an enforcement the code did not have).

    A null window bound is a *third* case and is deliberately not rejected
    here: ``update_silence`` skips explicit nulls on ``starts_at`` /
    ``ends_at`` ("a no-op, not a wipe"), so the stored bound survives and the
    endpoint answers 200. ``test_v6_silences`` pins that convention.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    monitor_id: int | None = None
    match_severity: Severity | None = None
    reason: str | None = Field(default=None, max_length=500)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "AlertSilencePatchRequest":
        """Issue #135: ``alert_silences.name`` / ``.is_active`` are NOT NULL.

        Only these two. ``monitor_id`` / ``match_severity`` / ``reason`` are
        nullable scope filters the docstring documents as clearable, and the
        window bounds are handled by the endpoint's own no-op convention
        rather than by a schema rejection — see the class docstring.
        """
        for field_name in ("name", "is_active"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class AlertSilenceRead(BaseModel):
    model_config = ORM

    id: int
    org_id: int
    name: str
    monitor_id: int | None
    match_severity: str | None
    reason: str | None
    starts_at: datetime
    ends_at: datetime
    is_active: bool
    suppressed_count: int
    created_by_id: int | None
    created_at: datetime


# --- Monitor groups, tags & bulk operations (V6.2) ------------------------------
_SLUG_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
_COLOR_PATTERN = r"^#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})$"


class MonitorGroupCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    # URL-safe handle; when omitted the router derives one from ``name``.
    # Must be unique within the org — the router 409s on collision.
    slug: str | None = Field(default=None, max_length=120, pattern=_SLUG_PATTERN)
    description: str | None = Field(default=None, max_length=500)
    color: str = Field(default="#3b82f6", pattern=_COLOR_PATTERN)


class MonitorGroupPatchRequest(BaseModel):
    """Partial update — omitted fields are untouched. ``description`` can be
    cleared with null; ``name``, ``slug`` and ``color`` cannot (all three are
    NOT NULL columns on ``MonitorGroup`` — #133 added ``name`` to the guard,
    which previously covered only ``slug`` and ``color``)."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, max_length=120, pattern=_SLUG_PATTERN)
    description: str | None = Field(default=None, max_length=500)
    color: str | None = Field(default=None, pattern=_COLOR_PATTERN)

    @model_validator(mode="after")
    def _no_null_required(self) -> "MonitorGroupPatchRequest":
        for field in ("name", "slug", "color"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class MonitorGroupRead(BaseModel):
    model_config = ORM

    id: int
    org_id: int
    name: str
    slug: str
    description: str | None
    color: str
    created_at: datetime


class MonitorBulkRequest(BaseModel):
    """One action over many monitors at once — every id must belong to the
    org (the router 404s otherwise; there is no partial application).

    ``assign_group`` requires ``group_id`` (an explicit null ungroups);
    ``add_tag`` requires ``tags`` and merges them into each monitor's
    existing tags without duplicating.
    """

    action: Literal["pause", "resume", "assign_group", "add_tag", "delete"]
    monitor_ids: list[int] = Field(min_length=1)
    group_id: int | None = None
    tags: list[str] | None = None

    @model_validator(mode="after")
    def _check_payload(self) -> "MonitorBulkRequest":
        if self.action == "assign_group" and "group_id" not in self.model_fields_set:
            raise ValueError("group_id is required for action 'assign_group'")
        if self.action == "add_tag":
            if self.tags is None:
                raise ValueError("tags is required for action 'add_tag'")
            cleaned = _clean_tags(self.tags)
            if not cleaned:
                raise ValueError("at least one tag is required for action 'add_tag'")
            self.tags = cleaned
        return self


class MonitorBulkResult(BaseModel):
    action: str
    affected: int


# --- V6.3: status page subscribers & incident broadcasts ------------------------
SubscriberChannel = Literal["email", "webhook"]

# Deliberately loose email check — we lowercase before storing, and full RFC
# validation is not the gate here (deliverability is the mail server's job).
_SUBSCRIBER_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class StatusSubscriberSubscribeRequest(BaseModel):
    """Channel-aware subscribe payload for the public status page (V6.3).

    ``endpoint`` is an email address for ``channel='email'`` (normalized to
    lowercase) or an http(s) URL for ``channel='webhook'``.
    """

    channel: SubscriberChannel = "email"
    endpoint: str = Field(max_length=500)

    @model_validator(mode="after")
    def _validate_endpoint(self) -> "StatusSubscriberSubscribeRequest":
        self.endpoint = self.endpoint.strip()
        if not self.endpoint:
            raise ValueError("endpoint is required")
        if self.channel == "email":
            if not _SUBSCRIBER_EMAIL_RE.match(self.endpoint):
                raise ValueError("endpoint must be a valid email address")
            self.endpoint = self.endpoint.lower()
        elif not self.endpoint.startswith(("http://", "https://")):
            raise ValueError("webhook endpoint must start with http:// or https://")
        else:
            # Issue #62 (SSRF): the public subscribe endpoint must not
            # become an unauthenticated SSRF vector into the worker.
            validate_http_url(self.endpoint)
        return self


class StatusSubscriberRead(BaseModel):
    """Subscriber as shown in the dashboard — never carries the token."""

    model_config = ORM

    id: int
    org_id: int
    channel: str
    endpoint: str
    is_active: bool
    created_at: datetime


class SubscriberNotificationRead(BaseModel):
    """Broadcast log row with the joined subscriber/incident context."""

    model_config = ORM

    id: int
    subscriber_id: int
    incident_id: int
    status: str
    created_at: datetime
    subscriber_endpoint: str
    channel: str
    incident_title: str
    #: V14.3 webhook-delivery bookkeeping (additive; email rows keep 0).
    event_type: str = "incident.opened"
    attempts: int = 0
    next_attempt_at: datetime | None = None
    last_error: str | None = None
    delivered_at: datetime | None = None


# --- V6.4: custom dashboards & shareable views -----------------------------------
DashboardWidgetType = Literal[
    "uptime_summary", "open_incidents", "slo_summary", "monitor_group_status"
]

# Cap so a single dashboard can't grow an unbounded widget list.
MAX_DASHBOARD_WIDGETS = 24


class DashboardWidget(BaseModel):
    """One widget spec stored in ``custom_dashboards.widgets_json``.

    ``monitor_id`` / ``group_id`` narrow a widget to a single monitor or
    group (validated against the org at write time); NULL means the widget
    covers the whole org. ``title`` overrides the type's default heading.
    """

    type: DashboardWidgetType
    title: str | None = Field(default=None, max_length=120)
    monitor_id: int | None = None
    group_id: int | None = None


class CustomDashboardCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    widgets: list[DashboardWidget] = Field(
        default_factory=list, max_length=MAX_DASHBOARD_WIDGETS
    )


class CustomDashboardPatchRequest(BaseModel):
    """Partial update — only the fields present in the payload change."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=500)
    widgets: list[DashboardWidget] | None = Field(
        default=None, max_length=MAX_DASHBOARD_WIDGETS
    )
    is_public: bool | None = None


class CustomDashboardRead(BaseModel):
    """Dashboard as returned by the API (``widgets`` reads the model property)."""

    model_config = ORM

    id: int
    org_id: int
    name: str
    description: str | None
    widgets: list[DashboardWidget]
    is_public: bool
    # The sole capability credential for the public
    # /public/dashboards/{share_token} view — returned in full only to a
    # *human* writer role; member-facing reads mask it for everyone else,
    # API keys of either scope included (issue #92, mirroring the heartbeat
    # ping / inbound ingest capability tokens, #76). The response shape is
    # unchanged (still a string), so no frontend/type changes are needed.
    share_token: str
    created_by_id: int | None
    created_at: datetime
    updated_at: datetime


class WidgetData(BaseModel):
    """One computed widget: its resolved title plus live aggregated data."""

    type: str
    title: str
    data: dict[str, Any]


class DashboardDataResponse(BaseModel):
    dashboard_id: int
    generated_at: datetime
    widgets: list[WidgetData]


class PublicDashboardResponse(BaseModel):
    """Read-only public view — never carries the share token or org id."""

    id: int
    name: str
    description: str | None
    org_name: str
    generated_at: datetime
    widgets: list[WidgetData]


# --- V7.1: incident runbooks & checklist execution --------------------------------

# Cap so a single runbook can't grow an unbounded checklist.
MAX_RUNBOOK_STEPS = 50

RunbookRunStatus = Literal["in_progress", "completed", "abandoned"]


class RunbookStep(BaseModel):
    """One checklist step stored in ``runbooks.steps_json``."""

    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1000)


class RunbookCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    # URL-safe handle; when omitted the router derives one from ``name``.
    # Unique within the org — the router 409s on collision.
    slug: str | None = Field(default=None, max_length=120, pattern=_SLUG_PATTERN)
    description: str | None = Field(default=None, max_length=500)
    steps: list[RunbookStep] = Field(
        default_factory=list, max_length=MAX_RUNBOOK_STEPS
    )
    # When set together with auto_attach, opening a manual incident for this
    # monitor starts a runbook run automatically.
    trigger_monitor_id: int | None = None
    auto_attach: bool = False


class RunbookPatchRequest(BaseModel):
    """Partial update — only the fields present in the payload change.

    ``description`` and ``trigger_monitor_id`` can be cleared with null;
    ``slug`` cannot (NOT NULL). ``steps`` replaces the whole checklist.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, max_length=120, pattern=_SLUG_PATTERN)
    description: str | None = Field(default=None, max_length=500)
    steps: list[RunbookStep] | None = Field(
        default=None, max_length=MAX_RUNBOOK_STEPS
    )
    trigger_monitor_id: int | None = None
    auto_attach: bool | None = None

    @model_validator(mode="after")
    def _no_null_slug(self) -> "RunbookPatchRequest":
        if "slug" in self.model_fields_set and self.slug is None:
            raise ValueError("slug cannot be null")
        return self


class RunbookRead(BaseModel):
    """Runbook as returned by the API (``steps`` reads the model property)."""

    model_config = ORM

    id: int
    org_id: int
    name: str
    slug: str
    description: str | None
    steps: list[RunbookStep]
    trigger_monitor_id: int | None
    auto_attach: bool
    created_by_id: int | None
    created_at: datetime
    updated_at: datetime


class IncidentRunbookRunRead(BaseModel):
    """One runbook run on an incident, with the runbook's live step list.

    ``completed_steps`` are indices into ``steps``; the router validates
    them against the runbook's current step count on every write.
    """

    id: int
    incident_id: int
    runbook_id: int
    runbook_name: str
    steps: list[RunbookStep]
    completed_steps: list[int]
    status: str
    started_at: datetime
    completed_at: datetime | None


class IncidentRunbookRunPatchRequest(BaseModel):
    """Check off / uncheck steps or flip the run's status.

    Indices are validated against the runbook's current step count by the
    router (out of range → 422). Completing every step auto-flips the run
    to ``completed`` and stamps ``completed_at``.

    Neither field can be cleared with null: both map to ``NOT NULL`` columns
    (``completed_steps_json`` and ``status``, ``models.py``) and neither is
    clearable by design. An explicit null is therefore a client error (422),
    not a silent 200 no-op — ``update_incident_runbook_run`` skips
    ``is not None`` fields, so without this guard the null would be ignored
    while still being audited as changed and returned as a success (#166).
    An empty ``completed_steps`` list is still valid and clears the checklist.
    """

    completed_steps: list[int] | None = None
    status: RunbookRunStatus | None = None

    @model_validator(mode="after")
    def _no_null_required(self) -> "IncidentRunbookRunPatchRequest":
        for field in ("completed_steps", "status"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


# --- V7.2: service catalog & dependency graph ----------------------------------

ServiceTier = Literal["tier1", "tier2", "tier3"]
DependencyRelationship = Literal["hard", "soft"]
# Computed per service from its linked monitors (not stored).
ServiceHealthStatus = Literal["up", "degraded", "down", "unknown"]


class ServiceCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    # URL-safe handle; when omitted the router derives one from ``name``.
    # Unique within the org — the router 409s on collision.
    slug: str | None = Field(default=None, max_length=120, pattern=_SLUG_PATTERN)
    tier: ServiceTier = "tier2"
    owner_email: str | None = Field(default=None, max_length=255)
    repo_url: str | None = Field(default=None, max_length=2048)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("repo_url")
    @classmethod
    def _repo_url_must_be_http(cls, value: str | None) -> str | None:
        # Rendered as an <a href> in the dashboard — http(s) only (#81).
        return _require_http_url(value)


class ServicePatchRequest(BaseModel):
    """Partial update — only the fields present in the payload change.

    ``owner_email`` / ``repo_url`` / ``description`` can be cleared with
    null; ``name`` / ``slug`` / ``tier`` cannot (NOT NULL).
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, max_length=120, pattern=_SLUG_PATTERN)
    tier: ServiceTier | None = None
    owner_email: str | None = Field(default=None, max_length=255)
    repo_url: str | None = Field(default=None, max_length=2048)
    description: str | None = Field(default=None, max_length=500)

    @field_validator("repo_url")
    @classmethod
    def _repo_url_must_be_http(cls, value: str | None) -> str | None:
        # Rendered as an <a href> in the dashboard — http(s) only (#81).
        return _require_http_url(value)

    @model_validator(mode="after")
    def _no_null_required(self) -> "ServicePatchRequest":
        for field in ("name", "slug", "tier"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ServiceRead(BaseModel):
    """Service as returned by the API."""

    model_config = ORM

    id: int
    org_id: int
    name: str
    slug: str
    tier: str
    owner_email: str | None
    repo_url: str | None
    description: str | None
    created_at: datetime


class ServiceMonitorRead(BaseModel):
    """A monitor linked to a service, with its live check signal."""

    id: int
    name: str
    url: str
    is_active: bool
    last_status: str | None  # up | down | degraded | None (never checked)
    last_checked_at: datetime | None


class ServiceHealth(BaseModel):
    """Health computed from a service's *active* linked monitors.

    ``down`` wins over ``degraded`` wins over ``up``; a service with no
    linked monitors (or none ever checked) reads as ``unknown``.
    """

    status: ServiceHealthStatus
    monitors: list[ServiceMonitorRead]


class ServiceDependencyCreateRequest(BaseModel):
    depends_on_service_id: int
    relationship_type: DependencyRelationship = "hard"


class ServiceDependencyRead(BaseModel):
    """One dependency edge, with both endpoint service names for display."""

    id: int
    service_id: int
    service_name: str
    depends_on_service_id: int
    depends_on_name: str
    relationship_type: str


class ServiceGraphNode(BaseModel):
    """One node of the service graph.

    ``dependencies`` / ``dependents`` are the outgoing / incoming edge
    endpoint ids; ``impacted_services`` lists the transitive dependents
    affected *right now* (non-empty only while the node is down or
    degraded).
    """

    id: int
    name: str
    slug: str
    tier: str
    health: ServiceHealth
    dependencies: list[int]
    dependents: list[int]
    impacted_services: list[int]


class ServiceGraphEdge(BaseModel):
    id: int
    service_id: int
    depends_on_service_id: int
    relationship_type: str


class ServiceGraphResponse(BaseModel):
    """Nodes with computed health + edges + per-node downstream impact."""

    nodes: list[ServiceGraphNode]
    edges: list[ServiceGraphEdge]


# --- Incident roles & SLA metrics (V7.3) ------------------------------------------------

IncidentRoleName = Literal["commander", "comms", "scribe", "responder"]

# Fallback targets used by the metrics endpoint when the org has no
# SLA policy row for a severity (mirrors the column server_defaults).
DEFAULT_ACK_TARGET_MINUTES = 15
DEFAULT_RESOLVE_TARGET_MINUTES = 120
SLA_SEVERITIES = ("critical", "major", "minor")


class IncidentRoleAssignRequest(BaseModel):
    user_id: int
    role: IncidentRoleName


class IncidentRoleRead(BaseModel):
    """One role assignment, with the assignee's display fields joined in
    (built manually in the router — not pure ORM mode)."""

    id: int
    incident_id: int
    user_id: int
    user_name: str
    user_email: str
    role: str
    assigned_at: datetime


class SlaPolicyCreateRequest(BaseModel):
    severity: Severity
    ack_target_minutes: int = Field(default=15, ge=1, le=525600)
    resolve_target_minutes: int = Field(default=120, ge=1, le=525600)


class SlaPolicyPatchRequest(BaseModel):
    """Partial update — only the targets change; ``severity`` identifies
    the policy and is not editable (both columns are NOT NULL, so an
    explicit null is a 422)."""

    ack_target_minutes: int | None = Field(default=None, ge=1, le=525600)
    resolve_target_minutes: int | None = Field(default=None, ge=1, le=525600)

    @model_validator(mode="after")
    def _no_null_targets(self) -> "SlaPolicyPatchRequest":
        for field in ("ack_target_minutes", "resolve_target_minutes"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class SlaPolicyRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    severity: str
    ack_target_minutes: int
    resolve_target_minutes: int
    created_at: datetime


class SeveritySlaMetrics(BaseModel):
    """SLA compliance for one severity bucket.

    Rates are percentages over the incidents that have the relevant
    timestamp (acked / resolved); unacked or unresolved incidents count
    toward neither side and the rate stays None when there are no
    samples. Targets come from the org's policy row or the defaults.
    """

    severity: str
    total_incidents: int
    ack_target_minutes: int
    resolve_target_minutes: int
    ack_compliant: int
    ack_violations: int
    ack_compliance_rate: float | None
    resolve_compliant: int
    resolve_violations: int
    resolve_compliance_rate: float | None


class IncidentMetricsResponse(BaseModel):
    """Org-wide incident metrics: MTTA / MTTR in minutes plus the SLA
    compliance breakdown by severity."""

    total_incidents: int
    acknowledged_incidents: int
    resolved_incidents: int
    mtta_minutes: float | None
    mttr_minutes: float | None
    by_severity: list[SeveritySlaMetrics]


# --- Scheduled reports & executive digests (V7.4) ----------------------------------

ReportCadence = Literal["daily", "weekly", "monthly"]

ReportType = Literal["uptime_summary", "slo_compliance", "incident_digest"]

# CADENCE_PERIOD_DAYS (the trailing window each cadence covers) lives in
# app.core.reports — not here — so the worker can compute a report's due
# window without importing the schema layer.


class ScheduledReportCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    cadence: ReportCadence
    report_type: ReportType
    recipients: list[EmailStr] = Field(default_factory=list)


class ScheduledReportPatchRequest(BaseModel):
    """Partial update — every column is NOT NULL, so an explicit null on
    any field is a 422."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    cadence: ReportCadence | None = None
    report_type: ReportType | None = None
    recipients: list[EmailStr] | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_null_fields(self) -> "ScheduledReportPatchRequest":
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ScheduledReportRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    cadence: str
    report_type: str
    recipients: list[str]
    is_active: bool
    last_sent_at: datetime | None
    created_at: datetime


class ReportRunRead(BaseModel):
    """One generated run — built manually in the router (``summary`` is
    the parsed ``summary_json`` payload, not an ORM column)."""

    id: int
    report_id: int
    period_start: datetime
    period_end: datetime
    summary: dict[str, Any]
    status: str
    created_at: datetime


# --- Anomaly detection & latency baseline alerts (V8.1) --------------------------

AnomalyMetric = Literal["latency_ms"]

AnomalyEventStatus = Literal["open", "acknowledged"]


class AnomalyRuleCreateRequest(BaseModel):
    monitor_id: int
    metric: AnomalyMetric = "latency_ms"
    z_score_threshold: float = Field(default=3.0, gt=0, le=100)
    baseline_window_hours: int = Field(default=24, ge=1, le=24 * 30)


class AnomalyRulePatchRequest(BaseModel):
    """Partial update — every column is NOT NULL, so an explicit null on
    any field is a 422."""

    metric: AnomalyMetric | None = None
    z_score_threshold: float | None = Field(default=None, gt=0, le=100)
    baseline_window_hours: int | None = Field(default=None, ge=1, le=24 * 30)
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_null_fields(self) -> "AnomalyRulePatchRequest":
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class AnomalyRuleRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    monitor_id: int
    metric: str
    z_score_threshold: float
    baseline_window_hours: int
    is_active: bool
    created_at: datetime


class AnomalyEventRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    rule_id: int
    monitor_id: int
    observed_value: float
    baseline_mean: float
    baseline_stddev: float
    z_score: float
    status: str
    detected_at: datetime


class AnomalyEventListResponse(BaseModel):
    """Paginated anomaly event history — mirrors ``AuditLogListResponse``."""

    items: list[AnomalyEventRead]
    total: int
    limit: int
    offset: int


class AnomalyEvaluateRequest(BaseModel):
    """Optional evaluation body: an explicit observed value (defaults to
    the monitor's latest recorded latency) and/or a single rule to run."""

    observed_value: float | None = Field(default=None, ge=0)
    rule_id: int | None = None


class AnomalyEvaluationResult(BaseModel):
    """Outcome of evaluating one rule. Baseline statistics are None when
    the window held fewer than two samples (nothing to compare against)."""

    rule_id: int
    monitor_id: int
    metric: str
    observed_value: float | None
    baseline_mean: float | None
    baseline_stddev: float | None
    z_score: float | None
    z_score_threshold: float
    sample_count: int
    is_anomaly: bool
    event: AnomalyEventRead | None = None


class AnomalyEvaluateResponse(BaseModel):
    monitor_id: int
    results: list[AnomalyEvaluationResult]
    events: list[AnomalyEventRead]


# --- External dependencies & third-party status tracking (V8.2) -------------------

DependencyStatus = Literal["operational", "degraded", "outage", "maintenance"]

# The statuses the summary endpoint reports counts for, in display order.
DEPENDENCY_STATUSES: tuple[str, ...] = (
    "operational",
    "degraded",
    "outage",
    "maintenance",
)


class ExternalDependencyCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    provider: str = Field(default="custom", min_length=1, max_length=30)
    status_url: str | None = Field(default=None, max_length=500)

    @field_validator("status_url")
    @classmethod
    def _status_url_must_be_http(cls, value: str | None) -> str | None:
        # Rendered as an <a href> in the dashboard — http(s) only (#81).
        return _require_http_url(value)


class ExternalDependencyPatchRequest(BaseModel):
    """Partial update. ``name`` / ``provider`` are NOT NULL columns, so an
    explicit null on them is a 422; ``status_url`` / ``last_note`` are
    nullable and may be cleared with an explicit null."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    provider: str | None = Field(default=None, min_length=1, max_length=30)
    status_url: str | None = Field(default=None, max_length=500)
    last_note: str | None = Field(default=None, max_length=2000)

    @field_validator("status_url")
    @classmethod
    def _status_url_must_be_http(cls, value: str | None) -> str | None:
        # Rendered as an <a href> in the dashboard — http(s) only (#81).
        return _require_http_url(value)

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "ExternalDependencyPatchRequest":
        for field in ("name", "provider"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


class ExternalDependencyRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    provider: str
    status_url: str | None
    current_status: str
    last_checked_at: datetime | None
    last_note: str | None
    created_at: datetime


class ExternalDependencyEventRead(BaseModel):
    model_config = ORM
    id: int
    dependency_id: int
    previous_status: str
    new_status: str
    note: str | None
    recorded_at: datetime


class ExternalDependencyStatusUpdateRequest(BaseModel):
    """Status change body — the transition is recorded in the event
    history and ``last_checked_at`` is stamped to now."""

    status: DependencyStatus
    note: str | None = Field(default=None, max_length=2000)


class ExternalDependencySummary(BaseModel):
    """Org-wide counts by current status."""

    total: int
    operational: int
    degraded: int
    outage: int
    maintenance: int


# --- V8.3: inbound alert integrations & webhook ingestion -------------------------

InboundSeverity = Literal["info", "warning", "critical"]

# Severities an inbound alert may carry; the integration's default
# severity is used when a payload omits (or misnames) one.
INBOUND_SEVERITIES: tuple[str, ...] = ("info", "warning", "critical")

# Inbound severity → incident severity (incidents are critical|major|minor).
INBOUND_TO_INCIDENT_SEVERITY: dict[str, str] = {
    "info": "minor",
    "warning": "major",
    "critical": "critical",
}


class InboundIntegrationCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    source_type: str = Field(default="generic", min_length=1, max_length=30)
    default_severity: InboundSeverity = "warning"
    auto_create_incident: bool = True


class InboundIntegrationPatchRequest(BaseModel):
    """Partial update — only the provided fields change.

    All columns are NOT NULL, so an explicit ``null`` for any of them is
    rejected (toggling means sending ``false``/``true``).
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    source_type: str | None = Field(default=None, min_length=1, max_length=30)
    default_severity: InboundSeverity | None = None
    auto_create_incident: bool | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "InboundIntegrationPatchRequest":
        for field_name in (
            "name",
            "source_type",
            "default_severity",
            "auto_create_incident",
            "is_active",
        ):
            if getattr(self, field_name) is None and field_name in self.model_fields_set:
                raise ValueError(f"{field_name} cannot be null")
        return self


class InboundIntegrationRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    source_type: str
    # The sole credential for the public /ingest/{token} endpoint —
    # returned in full only to a *human* writer role; member-facing reads
    # mask it for everyone else, API keys of either scope included
    # (issue #76, mirroring the heartbeat ping token).
    ingest_token: str
    default_severity: str
    auto_create_incident: bool
    is_active: bool
    events_received: int
    created_at: datetime


class InboundEventRead(BaseModel):
    model_config = ORM
    id: int
    integration_id: int
    org_id: int
    external_id: str | None
    title: str
    severity: str
    payload_json: str
    incident_id: int | None
    received_at: datetime


class IngestResponse(BaseModel):
    """Receipt for one public ingest call."""

    received: bool
    event_id: int
    incident_id: int | None


# --- V8.4: incident templates & quick-declare workflows ------------------------------


class IncidentTemplateCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    # URL-safe handle; when omitted the router derives one from ``name``.
    # Unique within the org — the router 409s on collision.
    slug: str | None = Field(default=None, max_length=120, pattern=_SLUG_PATTERN)
    default_title: str = Field(min_length=1, max_length=255)
    # Fallback severity when a quick-declare omits one.
    default_severity: Severity = "major"
    # Optional opening message for the initial incident update.
    default_message: str | None = Field(default=None, max_length=4000)
    # Whether the initial incident update is public (declare can override).
    is_public: bool = True
    # Runbook attached automatically on declare; must belong to the org.
    default_runbook_id: int | None = None


class IncidentTemplatePatchRequest(BaseModel):
    """Partial update — only the provided fields change.

    ``default_message`` and ``default_runbook_id`` are nullable columns,
    so an explicit ``null`` clears them. Every other column is NOT NULL,
    so an explicit ``null`` is rejected (toggling means sending
    ``false``/``true``).
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    slug: str | None = Field(default=None, max_length=120, pattern=_SLUG_PATTERN)
    default_title: str | None = Field(default=None, min_length=1, max_length=255)
    default_severity: Severity | None = None
    default_message: str | None = Field(default=None, max_length=4000)
    is_public: bool | None = None
    default_runbook_id: int | None = None

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "IncidentTemplatePatchRequest":
        for field_name in (
            "name",
            "slug",
            "default_title",
            "default_severity",
            "is_public",
        ):
            if getattr(self, field_name) is None and field_name in self.model_fields_set:
                raise ValueError(f"{field_name} cannot be null")
        return self


class IncidentTemplateRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    slug: str
    default_title: str
    default_severity: str
    default_message: str | None
    is_public: bool
    default_runbook_id: int | None
    created_by_id: int | None
    created_at: datetime


class IncidentTemplateDeclareRequest(BaseModel):
    """Per-call overrides for a quick-declare; anything omitted falls
    back to the template's defaults."""

    title: str | None = Field(default=None, min_length=1, max_length=255)
    # Overrides the template's default_message when set (even to null,
    # which declares without an initial update).
    message: str | None = Field(default=None, max_length=4000)
    severity: Severity | None = None
    # Applies to the initial incident update — the incident itself has
    # no public flag.
    is_public: bool | None = None
    # When set, the monitor must belong to the same org (404 otherwise).
    monitor_id: int | None = None


class IncidentTemplateDeclareResponse(BaseModel):
    """Result of a quick-declare: the incident, plus the attached run
    run (when the template had a default runbook)."""

    incident: IncidentRead
    runbook_run_id: int | None


# --- V9.1: deployment & release tracking (change events) ---------------------------

DeploymentStatus = Literal["succeeded", "failed", "in_progress", "rolled_back"]


class DeploymentCreateRequest(BaseModel):
    version: str = Field(min_length=1, max_length=120)
    # Free-form environment label (production / staging / …); the column
    # is a plain string, so no DDL is needed to add new ones.
    environment: str = Field(default="production", min_length=1, max_length=50)
    # Optional catalog service (V7.2) the deployment belongs to; must
    # exist in the org (404 otherwise).
    service_id: int | None = None
    commit_sha: str | None = Field(default=None, max_length=64)
    summary: str | None = Field(default=None, max_length=4000)
    deployed_by: str | None = Field(default=None, max_length=255)
    status: DeploymentStatus = "succeeded"
    # Optional backdated timestamp for retroactive logging; defaults to
    # now. Also the anchor for incident correlation.
    deployed_at: datetime | None = None


class DeploymentPatchRequest(BaseModel):
    """Partial update — only the provided fields change.

    ``service_id``, ``commit_sha``, ``summary`` and ``deployed_by`` are
    nullable columns, so an explicit ``null`` clears them. Every other
    column is NOT NULL, so an explicit ``null`` is rejected.
    """

    version: str | None = Field(default=None, min_length=1, max_length=120)
    environment: str | None = Field(default=None, min_length=1, max_length=50)
    service_id: int | None = None
    commit_sha: str | None = Field(default=None, max_length=64)
    summary: str | None = Field(default=None, max_length=4000)
    deployed_by: str | None = Field(default=None, max_length=255)
    status: DeploymentStatus | None = None
    deployed_at: datetime | None = None

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "DeploymentPatchRequest":
        for field_name in ("version", "environment", "status", "deployed_at"):
            if getattr(self, field_name) is None and field_name in self.model_fields_set:
                raise ValueError(f"{field_name} cannot be null")
        return self


class DeploymentRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    service_id: int | None
    environment: str
    version: str
    commit_sha: str | None
    summary: str | None
    deployed_by: str | None
    status: str
    deployed_at: datetime


class DeploymentCorrelateResponse(BaseModel):
    """Deployments that could have caused an incident.

    ``deployments`` are the org's deployments that landed within
    ``window_minutes`` before the incident started — narrowed to the
    incident's services (plus org-wide, service-less deployments) when
    the incident's monitor belongs to catalog services.
    """

    incident_id: int
    incident_title: str
    incident_started_at: datetime
    window_minutes: int
    window_start: datetime
    deployments: list[DeploymentRead]


# --- V9.2: SSL/TLS certificate expiry inventory ----------------------------------

CertificateStatus = Literal["valid", "expiring_soon", "expired"]


class CertificateCreateRequest(BaseModel):
    """Register a hostname to track.

    Only the tracking parameters live here — the observed certificate
    snapshot (``issuer`` / ``subject`` / ``expires_at``) and the derived
    ``status`` are written exclusively by ``record-check``.
    """

    hostname: str = Field(min_length=1, max_length=255)
    port: int = Field(default=443, ge=1, le=65535)
    # How many days ahead of expiry to flip the status to
    # ``expiring_soon`` on the next check.
    warn_days_before: int = Field(default=30, ge=0, le=365)


class CertificatePatchRequest(BaseModel):
    """Partial update — only the provided fields change.

    All patchable columns are NOT NULL (the snapshot/status columns are
    owned by ``record-check``), so an explicit ``null`` is rejected.
    """

    hostname: str | None = Field(default=None, min_length=1, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    warn_days_before: int | None = Field(default=None, ge=0, le=365)

    @model_validator(mode="after")
    def _no_null_fields(self) -> "CertificatePatchRequest":
        for field_name in ("hostname", "port", "warn_days_before"):
            if getattr(self, field_name) is None and field_name in self.model_fields_set:
                raise ValueError(f"{field_name} cannot be null")
        return self


class CertificateCheckRequest(BaseModel):
    """Observed snapshot for ``record-check`` — every field optional.

    A bare ``{}`` just stamps ``last_checked_at`` and recomputes
    ``status`` from the stored ``expires_at``; provided fields overwrite
    the stored snapshot (an explicit ``null`` clears that column).
    """

    issuer: str | None = Field(default=None, max_length=255)
    subject: str | None = Field(default=None, max_length=255)
    expires_at: datetime | None = None


class CertificateRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    hostname: str
    port: int
    issuer: str | None
    subject: str | None
    expires_at: datetime | None
    warn_days_before: int
    status: CertificateStatus
    last_checked_at: datetime | None
    created_at: datetime


# --- V9.3: notification routing rules & route simulator -------------------------


class RoutingRuleCreateRequest(BaseModel):
    """Register a routing rule.

    ``target_config`` is the channel-specific config object (``{"emails":
    [...]}`` for email, ``{"webhook_url": ...}`` for a hook). The two
    match filters narrow the rule: a filter left NULL matches anything,
    so a rule with neither set is the catch-all.
    """

    name: str = Field(min_length=1, max_length=120)
    # Lower fires first.
    priority: int = Field(default=100, ge=0, le=1000)
    match_severity: str | None = Field(default=None, min_length=1, max_length=20)
    match_tag: str | None = Field(default=None, min_length=1, max_length=120)
    target_channel: str = Field(default="email", min_length=1, max_length=40)
    target_config: dict[str, Any] = Field(default_factory=dict)
    is_active: bool = True


class RoutingRulePatchRequest(BaseModel):
    """Partial update — only the provided fields change.

    The NOT NULL columns reject an explicit ``null``; the two match
    filters are nullable, so an explicit ``null`` there *clears* the
    filter (the rule then matches any severity / any tag set).
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    priority: int | None = Field(default=None, ge=0, le=1000)
    match_severity: str | None = Field(default=None, min_length=1, max_length=20)
    match_tag: str | None = Field(default=None, min_length=1, max_length=120)
    target_channel: str | None = Field(default=None, min_length=1, max_length=40)
    target_config: dict[str, Any] | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "RoutingRulePatchRequest":
        for field_name in (
            "name",
            "priority",
            "target_channel",
            "target_config",
            "is_active",
        ):
            if (
                getattr(self, field_name) is None
                and field_name in self.model_fields_set
            ):
                raise ValueError(f"{field_name} cannot be null")
        return self


class RoutingRuleRead(BaseModel):
    """A rule as returned by the API.

    ``target_config`` comes from the model's parsing property, so invalid
    stored JSON degrades to ``{}`` instead of breaking a listing.
    """

    model_config = ORM
    id: int
    org_id: int
    name: str
    priority: int
    match_severity: str | None
    match_tag: str | None
    target_channel: str
    target_config: dict[str, Any]
    is_active: bool
    created_at: datetime


class RouteSimulateRequest(BaseModel):
    """A candidate alert payload to match against the org's active rules.

    ``severity`` is optional (a rule with a ``match_severity`` filter
    only matches when it equals this), and ``tags`` defaults to an empty
    list. Neither is required — an empty payload matches exactly the
    rules whose filters are all unset.
    """

    severity: str | None = Field(default=None, max_length=20)
    tags: list[str] = Field(default_factory=list, max_length=50)


# --- V9.4: organization quotas & usage metering ---------------------------------


class OrgQuotaPatchRequest(BaseModel):
    """Partial update of the org's metering limits (``PATCH /usage/quotas``).

    Every field is optional; an omitted field is left untouched. The
    columns are all NOT NULL, so an *explicit* null is rejected — there
    is no &ldquo;clear a limit&rdquo; semantics here (unlike the V9.3
    routing-rule filters, which are nullable by design).

    Issue #93 / #61: ``plan_tier`` and ``max_monitors`` are deliberately
    absent — the plan tier and the enforced monitor limit are
    billing-owned (``Organization.plan`` / ``Organization.max_monitors``)
    and not tenant-writable. ``extra="forbid"`` makes attempts to send
    them fail with 422 instead of silently rewriting a displayed limit.
    """

    # #93: billing-owned fields must be rejected, not silently ignored.
    model_config = ConfigDict(extra="forbid")

    max_members: int | None = Field(default=None, ge=0, le=100000)
    max_webhooks: int | None = Field(default=None, ge=0, le=100000)
    max_status_subscribers: int | None = Field(default=None, ge=0, le=1000000)

    @model_validator(mode="after")
    def _no_null_fields(self) -> "OrgQuotaPatchRequest":
        for field_name in (
            "max_members",
            "max_webhooks",
            "max_status_subscribers",
        ):
            if getattr(self, field_name) is None and field_name in self.model_fields_set:
                raise ValueError(f"{field_name} cannot be null")
        return self


class OrgQuotaRead(BaseModel):
    """The org's metering limits as stored (response of ``PATCH
    /usage/quotas``).

    Issue #93: no ``plan_tier`` / ``max_monitors`` — the plan tier and the
    enforced monitor limit live on the billing-owned Organization row and
    are surfaced by ``GET /usage/summary`` / ``GET /orgs/current``, not by
    this quotas-row view.
    """

    model_config = ORM

    id: int
    org_id: int
    max_members: int
    max_webhooks: int
    max_status_subscribers: int
    updated_at: datetime


class BillingPlanRead(BaseModel):
    """One entry in the config-defined plan catalog (``GET /billing/plans``).

    ``available`` is False when the plan's Stripe Price ID is not
    configured — checkout for that plan answers 503. ``seat_limit`` is
    always null in Phase 1 (per-seat pricing is Phase 2).
    """

    plan_id: str
    label: str
    max_monitors: int
    seat_limit: int | None = None
    available: bool
    trial_days: int | None = None


class BillingSubscriptionRead(BaseModel):
    """The org's billing state (``GET /billing/subscription``).

    ``plan`` / ``max_monitors`` are the billing-owned Organization row
    (the enforced values); ``status`` is the Stripe subscription status
    verbatim, or ``"none"`` when the org has no billing row yet, in
    which case ``plan_tier`` falls back to the org's current plan.
    Stripe identifiers and secrets are never included.
    """

    org_id: int
    plan: str
    max_monitors: int
    status: str
    plan_tier: str | None = None
    price_id: str | None = None
    current_period_end: datetime | None = None
    trial_end: datetime | None = None
    grace_until: datetime | None = None
    cancel_at_period_end: bool = False
    seat_limit: int | None = None
    quantity: int | None = None
    member_count: int


class CheckoutRequest(BaseModel):
    """Start a Stripe Checkout Session for a paid plan.

    ``plan_id`` is validated in the handler (not by a Literal) so that
    ``free`` and unknown plans answer 400, per the billing API contract.
    """

    plan_id: str = Field(min_length=1, max_length=32)


class CheckoutResponse(BaseModel):
    """Hosted Checkout redirect target — the only Stripe field exposed."""

    url: str


class PortalSessionResponse(BaseModel):
    """Hosted Billing Portal redirect target — the only Stripe field exposed."""

    url: str


class OrgRetentionSettingsPatchRequest(BaseModel):
    """Partial update of the org's retention windows.

    Every field is optional; an omitted field is left untouched. An
    *explicit* ``null`` resets the field to inherit the global default
    (the columns are nullable by design — the deliberate contrast with
    ``OrgQuotaPatchRequest``, whose NOT NULL columns reject nulls).
    Bounds mirror ``app.core.retention.WINDOWS`` and the
    ``RETENTION_*_DAYS`` config validation. ``extra="forbid"`` rejects
    unknown fields with 422.
    """

    model_config = ConfigDict(extra="forbid")

    check_results_days: int | None = Field(default=None, ge=30, le=365)
    synthetic_runs_days: int | None = Field(default=None, ge=30, le=365)
    webhook_deliveries_days: int | None = Field(default=None, ge=30, le=365)
    notification_deliveries_days: int | None = Field(default=None, ge=30, le=365)
    subscriber_notifications_days: int | None = Field(default=None, ge=30, le=365)
    anomaly_events_days: int | None = Field(default=None, ge=30, le=365)
    audit_logs_days: int | None = Field(default=None, ge=90, le=1825)
    report_runs_days: int | None = Field(default=None, ge=30, le=730)
    inbound_events_days: int | None = Field(default=None, ge=30, le=365)
    external_dependency_events_days: int | None = Field(default=None, ge=30, le=365)
    remediation_runs_days: int | None = Field(default=None, ge=30, le=730)
    agent_investigations_days: int | None = Field(default=None, ge=30, le=365)
    monitor_revisions_days: int | None = Field(default=None, ge=7, le=365)


class OrgRetentionSettingsRead(BaseModel):
    """Stored retention windows plus resolved effective values.

    Stored ``*_days`` are NULL when inheriting; ``effective_*_days``
    is the stored value or the global default, computed by the handler
    via ``app.core.retention.resolve_effective_days`` (never ORM-mapped).
    """

    model_config = ORM

    id: int
    org_id: int
    check_results_days: int | None
    synthetic_runs_days: int | None
    webhook_deliveries_days: int | None
    notification_deliveries_days: int | None
    subscriber_notifications_days: int | None
    anomaly_events_days: int | None
    audit_logs_days: int | None
    report_runs_days: int | None
    inbound_events_days: int | None
    external_dependency_events_days: int | None
    remediation_runs_days: int | None
    agent_investigations_days: int | None
    monitor_revisions_days: int | None
    last_purged_at: datetime | None
    updated_at: datetime
    effective_check_results_days: int
    effective_synthetic_runs_days: int
    effective_webhook_deliveries_days: int
    effective_notification_deliveries_days: int
    effective_subscriber_notifications_days: int
    effective_anomaly_events_days: int
    effective_audit_logs_days: int
    effective_report_runs_days: int
    effective_inbound_events_days: int
    effective_external_dependency_events_days: int
    effective_remediation_runs_days: int
    effective_agent_investigations_days: int
    effective_monitor_revisions_days: int


class UsageResource(BaseModel):
    """One metered resource: live count against the org's limit."""

    resource: str
    used: int
    limit: int
    utilization_pct: float


class UsageSummary(BaseModel):
    """The org's plan tier plus every metered resource's utilization.

    Issue #93: ``plan_tier`` is the org's billing-owned plan (derived from
    ``Organization.plan`` — the same value ``GET /orgs/current`` reports),
    and the monitors resource's limit is ``Organization.max_monitors``,
    the column monitor creation enforces. The other limits are the
    informational metering values from the org's ``org_quotas`` row.
    """

    plan_tier: str
    updated_at: datetime
    resources: list[UsageResource]


# --- V10.1: chaos / GameDay drills & fault injection exercises ----------------------

#: The fault classes a drill can inject. Free-form drill names live in
#: ``name``; the type is a closed set so the summary and UI can label
#: every drill.
DrillType = Literal[
    "failover",
    "latency",
    "error_injection",
    "resource_exhaustion",
    "network_partition",
    "dependency_failure",
]

DrillStatus = Literal["planned", "running", "completed"]


class ChaosDrillCreateRequest(BaseModel):
    """Plan a drill.

    Only the planning parameters live here — the lifecycle fields
    (``status`` / ``started_at`` / ``ended_at`` / ``passed`` /
    ``outcome_notes``) are written exclusively by ``/start`` and
    ``/complete``, never from client input.
    """

    name: str = Field(min_length=1, max_length=120)
    drill_type: DrillType = "failover"
    # Optional catalog service (V7.2) the drill targets; must exist in
    # the org (404 otherwise).
    service_id: int | None = None
    # The resilience hypothesis under test ("if X fails, Y absorbs it").
    hypothesis: str | None = Field(default=None, max_length=4000)


class ChaosDrillPatchRequest(BaseModel):
    """Partial update — planning fields only.

    Status transitions go through ``/start`` and ``/complete`` so
    ``started_at`` / ``ended_at`` / ``passed`` stay consistent with the
    lifecycle. ``service_id`` and ``hypothesis`` are nullable columns,
    so an explicit ``null`` clears them; ``name`` and ``drill_type``
    are NOT NULL, so an explicit ``null`` is rejected.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    drill_type: DrillType | None = None
    service_id: int | None = None
    hypothesis: str | None = Field(default=None, max_length=4000)

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "ChaosDrillPatchRequest":
        for field_name in ("name", "drill_type"):
            if getattr(self, field_name) is None and field_name in self.model_fields_set:
                raise ValueError(f"{field_name} cannot be null")
        return self


class ChaosDrillRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    service_id: int | None
    drill_type: str
    hypothesis: str | None
    status: str
    started_at: datetime | None
    ended_at: datetime | None
    outcome_notes: str | None
    passed: bool | None
    created_by_id: int | None
    created_at: datetime


class ChaosDrillCompleteRequest(BaseModel):
    """Verdict recorded when a running drill is completed."""

    passed: bool
    outcome_notes: str | None = Field(default=None, max_length=4000)


class ChaosDrillSummary(BaseModel):
    """Org-wide drill statistics.

    ``pass_rate`` is the percent of *completed* drills that passed
    (rounded to one decimal), or ``None`` when nothing has completed
    yet — no data, not a zero percent pass rate.
    """

    total: int
    planned: int
    running: int
    completed: int
    passed: int
    failed: int
    pass_rate: float | None


# --- V10.2: config-as-code (JSON export, import & snapshots) -------------------------

class ConfigMonitorExport(BaseModel):
    """One monitor in portable form — configuration only.

    Org-local references (``escalation_policy_id`` / ``group_id``) and
    runtime state (ids, last check results, timestamps) are deliberately
    excluded: they cannot travel across orgs or environments, so the
    export round-trips every field that defines *how* the monitor
    checks. ``request_headers`` is the parsed ``request_headers_json``
    column (null when unset).
    """

    name: str
    url: str
    method: str
    interval_seconds: int
    timeout_ms: int
    expected_status: int
    keyword: str | None
    monitor_type: str
    dns_record_type: str
    dns_expected_value: str | None
    # V17: gRPC / UDP configuration (None on non-matching monitors).
    grpc_method: str | None
    grpc_use_tls: bool | None
    udp_payload: str | None
    udp_expected_response: str | None
    # V18: browser (multi-step) monitor steps (None on non-browser).
    browser_steps: list[BrowserStep] | None = None
    ssl_expiry_warn_days: int | None
    request_headers: dict[str, str] | None
    request_body: str | None
    json_path_assertion: str | None
    degraded_threshold_ms: int | None
    regions: list[str]
    failure_threshold: int
    tags: list[str]
    is_active: bool


class ConfigSloExport(BaseModel):
    """One SLO in portable form — references its monitor by name."""

    monitor: str
    name: str
    target_pct: float
    window_days: int
    burn_rate_threshold: float


class ConfigExport(BaseModel):
    """GET /config/export — the org's full monitor + SLO configuration."""

    version: int
    exported_at: datetime
    monitors: list[ConfigMonitorExport]
    slos: list[ConfigSloExport]


class ConfigMonitorImport(BaseModel):
    """One monitor in an import payload — same bounds as MonitorCreateRequest.

    Defaults match the regular monitor API so a hand-written payload and
    an exported one behave identically on import (and diff cleanly
    against monitors created either way).
    """

    name: str = Field(min_length=1, max_length=120)
    url: str = Field(min_length=8, max_length=2048)  # URL (http) or host:port (tcp)
    method: Method = "GET"
    interval_seconds: int = Field(default=60, ge=30, le=86400)
    timeout_ms: int = Field(default=10000, ge=100, le=60000)
    expected_status: int = Field(default=200, ge=100, le=599)
    keyword: str | None = Field(default=None, max_length=255)
    monitor_type: MonitorType = "http"
    # V15.1: same defaults/clearing as the regular monitor API, so
    # pre-V15 payloads without these keys still import.
    dns_record_type: DnsRecordType = DNS_DEFAULT_RECORD_TYPE
    dns_expected_value: str | None = Field(default=None, max_length=255)
    # V17: gRPC / UDP configuration; defaults match the regular
    # monitor API so a hand-written payload and an exported one
    # behave identically on import.
    grpc_method: str | None = Field(default=None, max_length=255)
    grpc_use_tls: bool | None = None
    udp_payload: str | None = Field(default=None, max_length=65536)
    udp_expected_response: str | None = Field(default=None, max_length=255)
    # V18: browser (multi-step) monitor steps; required for ``browser``
    # monitors, cleared for every other type (same as the monitor API).
    browser_steps: list[BrowserStep] | None = None
    ssl_expiry_warn_days: int | None = Field(default=14, ge=0, le=365)
    # Serialized back to the request_headers_json column on import; an
    # empty dict means "no headers" (same as null).
    request_headers: dict[str, str] | None = None
    request_body: str | None = None
    json_path_assertion: str | None = Field(default=None, max_length=255)
    degraded_threshold_ms: int | None = Field(default=None, ge=1, le=300000)
    regions: list[str] = Field(default_factory=lambda: ["us-east"])
    failure_threshold: int = Field(default=1, ge=1, le=100)
    tags: list[str] = Field(default_factory=list)
    is_active: bool = True

    @model_validator(mode="after")
    def _check_tcp_target(self) -> "ConfigMonitorImport":
        if self.monitor_type == "tcp" and not _valid_tcp_target(self.url):
            raise ValueError(
                "TCP monitors require a host:port target (e.g. db.example.com:5432)"
            )
        if self.monitor_type == "dns":
            if not _valid_dns_hostname(self.url):
                raise ValueError(
                    "DNS monitors require a valid hostname "
                    "(e.g. example.com — no spaces, port or path)"
                )
            if self.dns_expected_value is not None:
                self.dns_expected_value = self.dns_expected_value.strip() or None
        else:
            self.dns_record_type = DNS_DEFAULT_RECORD_TYPE  # type: ignore[assignment]
            self.dns_expected_value = None
        # V17: grpc/udp imports follow the same host:port + method rules
        # and clearing convention as the regular monitor API.
        if self.monitor_type == "grpc":
            if not _valid_host_port(self.url):
                raise ValueError(
                    "gRPC monitors require a host:port target "
                    "(e.g. api.example.com:443)"
                )
            if not _valid_grpc_method(self.grpc_method):
                raise ValueError(
                    "gRPC monitors require a grpc_method in "
                    '"Service/Method" form (e.g. health.v1.Health/Check)'
                )
            self.udp_payload = None
            self.udp_expected_response = None
        elif self.monitor_type == "udp":
            if not _valid_host_port(self.url):
                raise ValueError(
                    "UDP monitors require a host:port target "
                    "(e.g. dns.example.com:53)"
                )
            if self.udp_expected_response is not None:
                self.udp_expected_response = self.udp_expected_response.strip() or None
            self.grpc_method = None
            self.grpc_use_tls = None
        else:
            self.grpc_method = None
            self.grpc_use_tls = None
            self.udp_payload = None
            self.udp_expected_response = None
        # V18: browser imports mirror the monitor API — steps required,
        # start URL SSRF-checked, single-region, ≥60s interval.
        if self.monitor_type == "browser":
            if self.browser_steps is None:
                raise ValueError("Browser monitors require browser_steps")
            validate_http_url(self.url)
            # Masked fill values ("***" from a member export) are
            # resolved against the stored monitor by the import guard
            # instead of rejected here.
            _validate_browser_step_list(
                self.browser_steps,
                timeout_ms=self.timeout_ms,
                allow_masked_fill=True,
            )
            if self.interval_seconds < 60:
                raise ValueError(
                    "Browser monitors require interval_seconds of at least 60"
                )
            if self.regions != ["us-east"]:
                raise ValueError(
                    'Browser monitors run in a single region: ["us-east"]'
                )
        else:
            self.browser_steps = None
        # Issue #62 (SSRF): imports create real monitors — same guard
        # as the regular monitor API.
        if self.monitor_type == "http":
            validate_http_url(self.url)
        elif self.monitor_type in ("tcp", "grpc", "udp"):
            validate_tcp_target(self.url)
        elif self.monitor_type == "dns":
            # Issue #96 (SSRF): an import has no probe-agent field, so
            # every imported dns monitor is resolved by the cloud worker.
            validate_dns_hostname(self.url)
        return self

    @model_validator(mode="after")
    def _check_regions(self) -> "ConfigMonitorImport":
        if not self.regions:
            raise ValueError("regions must contain at least one region")
        unknown = _unknown_regions(self.regions)
        if unknown:
            raise _region_error(unknown)
        # Dedupe while preserving order.
        self.regions = list(dict.fromkeys(self.regions))
        return self

    @model_validator(mode="after")
    def _check_tags(self) -> "ConfigMonitorImport":
        self.tags = _clean_tags(self.tags)
        return self


class ConfigSloImport(BaseModel):
    """One SLO in an import payload — ``monitor`` names the monitor to attach to.

    Same bounds as SloTargetCreateRequest; the monitor is resolved by
    name within the org (payload monitors first, then existing rows).
    """

    monitor: str = Field(min_length=1, max_length=120)
    name: str = Field(min_length=1, max_length=120)
    target_pct: float = Field(ge=90.0, le=99.999)
    window_days: int = Field(default=30, ge=1, le=365)
    burn_rate_threshold: float = Field(default=2.0, ge=1.0, le=100.0)


class ConfigImportRequest(BaseModel):
    """POST /config/import body.

    ``dry_run`` defaults to true — the safe default: a payload is only
    previewed unless the caller explicitly asks for the apply. Monitors
    upsert by name within the org; SLOs upsert by (monitor name, SLO
    name). Org-local references (groups, escalation policies) are not
    part of the payload and are never touched.
    """

    name: str = Field(min_length=1, max_length=120)
    dry_run: bool = True
    monitors: list[ConfigMonitorImport] = Field(default_factory=list)
    slos: list[ConfigSloImport] = Field(default_factory=list)


ConfigImportAction = Literal["create", "update", "unchanged", "error"]


class ConfigImportItem(BaseModel):
    """Per-item outcome of an import — one per payload monitor/SLO, in order.

    ``error`` items are skipped (they never block the rest of the
    payload); ``detail`` explains why.
    """

    kind: Literal["monitor", "slo"]
    name: str
    action: ConfigImportAction
    detail: str | None = None


class ConfigImportResult(BaseModel):
    """POST /config/import response (preview or apply).

    ``snapshot_id`` is set only on a real apply — dry runs write
    nothing, not even a snapshot row.
    """

    dry_run: bool
    snapshot_id: int | None = None
    monitors_created: int
    monitors_updated: int
    slos_created: int
    slos_updated: int
    items: list[ConfigImportItem]


class ConfigSnapshotRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    name: str
    format: str
    payload_json: str
    monitors_count: int
    slos_count: int
    created_by_id: int | None
    created_at: datetime


class ConfigSnapshotListResponse(BaseModel):
    """Paginated snapshot history — mirrors ``AuditLogListResponse``."""

    items: list[ConfigSnapshotRead]
    total: int
    limit: int
    offset: int


# --- V10.3: downtime cost & business impact calculator ------------------------------


class ServiceCostProfileCreateRequest(BaseModel):
    """Register what a slice of the estate costs when it's down.

    ``service_id`` optionally links the profile to a service (validated
    to exist within the org); an org-wide profile leaves it null and
    acts as the fallback for incidents no service profile covers.
    """

    name: str = Field(min_length=1, max_length=120)
    service_id: int | None = None
    # $ per minute of downtime — the headline number (default $100/min).
    cost_per_minute_usd: float = Field(default=100.0, ge=0.0, le=1_000_000.0)
    # Extra $ per downtime hour on top of the minute cost (0 = none).
    sla_penalty_per_hour_usd: float = Field(default=0.0, ge=0.0, le=1_000_000.0)
    affected_users_estimate: int = Field(default=0, ge=0, le=1_000_000_000)


class ServiceCostProfilePatchRequest(BaseModel):
    """Partial update — only the provided fields change.

    An explicit ``null`` for ``service_id`` detaches the profile (it
    becomes org-wide); every other column is NOT NULL, so nulling it
    is rejected.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    service_id: int | None = None
    cost_per_minute_usd: float | None = Field(default=None, ge=0.0, le=1_000_000.0)
    sla_penalty_per_hour_usd: float | None = Field(default=None, ge=0.0, le=1_000_000.0)
    affected_users_estimate: int | None = Field(default=None, ge=0, le=1_000_000_000)

    @model_validator(mode="after")
    def _no_null_fields(self) -> "ServiceCostProfilePatchRequest":
        for field_name in (
            "name",
            "cost_per_minute_usd",
            "sla_penalty_per_hour_usd",
            "affected_users_estimate",
        ):
            if getattr(self, field_name) is None and field_name in self.model_fields_set:
                raise ValueError(f"{field_name} cannot be null")
        return self


class ServiceCostProfileRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    service_id: int | None
    name: str
    cost_per_minute_usd: float
    sla_penalty_per_hour_usd: float
    affected_users_estimate: int
    created_at: datetime


class ImpactSeverityBreakdown(BaseModel):
    """One severity row of the impact report (fixed critical/major/minor
    order; zero rows are included so the shape is always complete)."""

    severity: str
    incident_count: int
    downtime_minutes: float
    cost_usd: float
    sla_penalty_usd: float
    total_usd: float


class DowntimeImpactReport(BaseModel):
    """GET /cost-profiles/impact — estimated downtime cost for a window.

    Minutes come from incident lifespans (``started_at`` →
    ``resolved_at``, or → now while still open); USD figures come from
    the matching cost profile (service-specific first, org-wide as
    fallback). Incidents without any matching profile still count
    toward ``incident_count`` / ``total_downtime_minutes`` but add
    $0.
    """

    days: int
    window_start: datetime
    incident_count: int
    total_downtime_minutes: float
    total_cost_usd: float
    total_sla_penalty_usd: float
    total_impact_usd: float
    by_severity: list[ImpactSeverityBreakdown]


# --- V10.4: unified global search & saved queries ---------------------------------

#: Entity types the global search queries — also the only valid values
#: for a saved search's ``entity_types``.
SEARCH_ENTITY_TYPES: tuple[str, ...] = (
    "monitors",
    "incidents",
    "services",
    "runbooks",
    "deployments",
)

#: Types a saved search selects when the client omits them — the same
#: default as the ``entity_types_json`` column's server default.
DEFAULT_SAVED_SEARCH_TYPES: tuple[str, ...] = (
    "monitors",
    "incidents",
    "services",
    "runbooks",
)


def _validated_entity_types(value: list[str]) -> list[str]:
    """Shared validation for the saved-search create/patch payloads.

    Rejects empty selections and unknown types; dedupes while keeping
    the caller's order (order is cosmetic — results always come back
    grouped by type).
    """
    if not value:
        raise ValueError("entity_types cannot be empty")
    unknown = sorted({t for t in value if t not in SEARCH_ENTITY_TYPES})
    if unknown:
        raise ValueError(
            f"Unknown entity types: {', '.join(unknown)} "
            f"(allowed: {', '.join(SEARCH_ENTITY_TYPES)})"
        )
    deduped: dict[str, None] = {}
    for entity_type in value:
        deduped.setdefault(entity_type, None)
    return list(deduped)


class SearchResultItem(BaseModel):
    """One hit in the grouped search response.

    ``subtitle`` / ``status`` / ``severity`` are type-specific display
    hints (monitor URL, incident status/severity, deployment status,
    service tier, ...) and ``timestamp`` is the row's display time
    (created / started / deployed) — any of them may be null.
    """

    id: int
    title: str
    subtitle: str | None = None
    status: str | None = None
    severity: str | None = None
    timestamp: datetime | None = None


class SearchTypeResults(BaseModel):
    """Matches for one entity type (capped at 50 hits per type)."""

    count: int
    items: list[SearchResultItem]


class GlobalSearchResponse(BaseModel):
    """GET /search — grouped, org-scoped hits across entity types.

    ``results`` contains only the requested types; ``total`` is the
    sum of the per-type counts (each capped at 50 matches).
    """

    query: str
    total: int
    results: dict[str, SearchTypeResults]


class SavedSearchCreateRequest(BaseModel):
    """Save the current search for later (personal to the caller).

    ``entity_types`` defaults to the four browseable types (the same
    default as the column's server default); empty or unknown
    selections are rejected.
    """

    name: str = Field(min_length=1, max_length=120)
    query: str = Field(min_length=1, max_length=500)
    entity_types: list[str] = Field(
        default_factory=lambda: list(DEFAULT_SAVED_SEARCH_TYPES)
    )

    @model_validator(mode="after")
    def _check_entity_types(self) -> "SavedSearchCreateRequest":
        self.entity_types = _validated_entity_types(self.entity_types)
        return self


class SavedSearchPatchRequest(BaseModel):
    """Partial update — only the provided fields change.

    Every column is NOT NULL, so an explicit null on any field is a
    client error.
    """

    name: str | None = Field(default=None, min_length=1, max_length=120)
    query: str | None = Field(default=None, min_length=1, max_length=500)
    entity_types: list[str] | None = None

    @model_validator(mode="after")
    def _check_fields(self) -> "SavedSearchPatchRequest":
        for field_name in ("name", "query", "entity_types"):
            if getattr(self, field_name) is None and field_name in self.model_fields_set:
                raise ValueError(f"{field_name} cannot be null")
        if self.entity_types is not None:
            self.entity_types = _validated_entity_types(self.entity_types)
        return self


class SavedSearchRead(BaseModel):
    model_config = ORM
    id: int
    org_id: int
    user_id: int
    name: str
    query: str
    #: Parsed from ``entity_types_json`` by the ORM property.
    entity_types: list[str]
    created_at: datetime


# --- V11.1: monitor configuration revisions (history & restore) -------------------


class MonitorRevisionRead(BaseModel):
    """One recorded point in a monitor's configuration history."""

    model_config = ORM
    id: int
    monitor_id: int
    #: 1-based within the monitor (1 = the initial create).
    version: int
    #: The monitor config at this point in time — parsed from the
    #: ``snapshot`` JSON column by the ORM property.
    snapshot: dict[str, Any]
    #: Attributed user id, or null for API-key-driven writes.
    changed_by_id: int | None
    change_summary: str
    created_at: datetime


class RevisionDiffChange(BaseModel):
    """One field that differs between two revisions."""

    field: str
    from_value: Any
    to_value: Any


class RevisionDiffResponse(BaseModel):
    """Field-level diff between two revisions of one monitor.

    ``changes`` lists only the fields whose values differ (in
    ``MONITOR_CONFIG_FIELDS`` order); an empty list means the two
    revisions describe the same configuration.
    """

    monitor_id: int
    from_version: int
    to_version: int
    from_revision_id: int
    to_revision_id: int
    changes: list[RevisionDiffChange]


# --- V11.3: Alert fatigue analytics (team health) ----------------------------------


class AlertFatigueUserStats(BaseModel):
    """One team member's page load inside the analysis window."""

    user_id: int
    full_name: str
    email: str
    #: Incidents whose on-call responder was this user when they started.
    pages_received: int
    #: Of those, the ones that started between 22:00 and 07:00 org-local.
    off_hours_pages: int


class AckLatencyStats(BaseModel):
    """Nearest-rank percentiles of acknowledgement latency (minutes)."""

    acknowledged_count: int
    p50_minutes: float | None
    p90_minutes: float | None


class NoisiestMonitorStats(BaseModel):
    """One monitor's incident-noise profile plus tuning suggestions."""

    monitor_id: int
    name: str
    incident_count: int
    #: Check-result down/up flips inside the window (0 when no checks recorded).
    flap_count: int
    #: Incidents this monitor auto-resolved within five minutes.
    fast_auto_resolved_count: int
    suggestions: list[str]


class AlertFatigueReport(BaseModel):
    """Org-wide alert-fatigue analytics for the trailing window (V11.3).

    Computed entirely from existing rows (incidents, incident updates,
    check results, on-call schedules/overrides) — no cache table.
    """

    days: int
    window_start: datetime
    #: IANA timezone used for the off-hours window (org on-call tz, else UTC).
    timezone: str
    total_incidents: int
    off_hours_incidents: int
    #: Incidents resolved inside the window.
    resolved_count: int
    #: Resolved by an auto-resolve path within five minutes of starting.
    auto_resolved_fast_count: int
    #: ``auto_resolved_fast_count / resolved_count``; null with no resolutions.
    auto_resolved_fast_ratio: float | None
    ack_latency: AckLatencyStats
    users: list[AlertFatigueUserStats]
    noisiest_monitors: list[NoisiestMonitorStats]


# --- V14.4: Delivery health & dead-letter console -----------------------------------


class DeliveryHealthTotals(BaseModel):
    """Org-wide logical-delivery totals for the window (all sources)."""

    attempts: int
    delivered: int
    #: Logical deliveries whose latest attempt is terminal failed/dead.
    failed: int
    #: ``delivered / attempts``; null when there were no logical deliveries.
    success_rate: float | None
    #: Most recent error seen in the window; null when nothing errored.
    last_error: str | None = None
    last_delivered_at: datetime | None = None


class DeliveryHealthTarget(BaseModel):
    """Per-target delivery health for one window."""

    #: webhook | notification | subscriber_webhook
    source: str
    target_id: int | None = None
    target_label: str
    attempts: int
    delivered: int
    #: Logical deliveries whose latest attempt is terminal failed/dead.
    failed: int
    #: ``delivered / attempts``; null when the target had no attempts.
    success_rate: float | None
    last_error: str | None = None
    last_delivered_at: datetime | None = None


class DeliveryHealthReport(BaseModel):
    """Delivery health over a trailing window (V14.4).

    Counting rule (precise): for webhook and notification deliveries,
    attempts are grouped by ``group_id`` (a null group is a singleton
    group per row). A logical delivery is counted in the window when
    it has at least one attempt row inside the window, and its outcome
    is its *latest attempt inside the window* (max attempt number,
    then id): ``delivered`` → delivered, ``failed``/``dead`` →
    failed, ``retry_scheduled`` → in-flight (counted in ``attempts``
    only). Subscriber-webhook rows have no groups and count directly
    (``sent`` → delivered, ``failed`` → failed, ``queued``/
    ``retry_scheduled`` → in-flight). ``attempts`` therefore counts
    logical deliveries, not raw attempt rows. Org totals aggregate
    every logical delivery in the org (including notification groups
    whose channel was since deleted — those appear in totals but in
    no per-target row); per-target rows additionally include targets
    with zero activity in the window (success rate null).
    """

    days: int
    window_start: datetime
    totals: DeliveryHealthTotals
    targets: list[DeliveryHealthTarget]


class DeadLetterItem(BaseModel):
    """One dead-lettered logical delivery across all sources (V14.4)."""

    #: webhook | notification | subscriber_webhook
    source: str
    #: Webhook/notification delivery id, or subscriber notification id.
    delivery_id: int
    #: Webhook endpoint id (source=webhook only) — replay needs both ids.
    endpoint_id: int | None = None
    #: Alert channel id (source=notification; null if channel deleted).
    channel_id: int | None = None
    subscriber_id: int | None = None
    target_label: str | None = None
    event_type: str
    #: failed | dead (subscriber rows are always failed — see V14.3).
    status: str
    #: Latest attempt number (webhook/notification) or attempts made
    #: (subscriber_webhook).
    attempt: int
    error_message: str | None = None
    #: Timestamp of the latest attempt (subscriber rows: row created_at).
    occurred_at: datetime


# --- V11.4: Public status history & uptime calendar ---------------------------------

class StatusArchiveIncident(BaseModel):
    """One incident in the public history archive.

    Only ``is_public`` timeline updates travel with it — internal notes
    never leave the API. ``monitor_id``/``monitor_name`` are null for
    heartbeat incidents (V4.1), which carry a heartbeat instead.
    """

    id: int
    monitor_id: int | None = None
    monitor_name: str | None = None
    title: str
    severity: str
    status: str
    started_at: datetime
    resolved_at: datetime | None = None
    updates: list[StatusIncidentUpdate] = []


class StatusArchiveMonth(BaseModel):
    """One calendar month of the incident archive (incidents newest first)."""

    #: ``YYYY-MM`` in UTC.
    month: str
    incidents: list[StatusArchiveIncident] = []


class StatusHistoryResponse(BaseModel):
    """GET /public/status/{slug}/history — incidents grouped by month.

    Only months with at least one incident are returned, newest month
    first. ``window_start`` is the first day of the oldest month in the
    requested window (incidents older than that are excluded).
    """

    org_slug: str
    org_name: str
    #: Org brand color, for page chrome on the public history view.
    brand_color: str | None = None
    #: How many calendar months were requested (the ``?months=`` value).
    months_returned: int
    #: ``YYYY-MM-DD`` — first day of the oldest month in the window.
    window_start: str
    generated_at: datetime
    #: Issue #188: true when the window held more incidents or public
    #: updates than this response carries — the newest
    #: ``HISTORY_INCIDENT_LIMIT`` incidents and ``HISTORY_UPDATE_LIMIT``
    #: updates were kept and the oldest entries dropped.
    truncated: bool = False
    months: list[StatusArchiveMonth] = []


class StatusCalendarDay(BaseModel):
    """One day of a component's uptime calendar.

    ``status`` is the worst-of-day aggregate (down > degraded > up);
    ``"none"`` means no checks were recorded that day. ``uptime_percent``
    follows the house convention: degraded checks count as good, so it is
    ``100 * (checks - downs) / checks`` (null with no checks).
    """

    date: str  # YYYY-MM-DD
    status: str  # up | degraded | down | none
    checks: int
    downs: int
    uptime_percent: float | None = None


class StatusCalendarComponent(BaseModel):
    """One public component (monitor) with its daily uptime calendar."""

    monitor_id: int
    name: str
    is_active: bool
    #: Uptime across the whole window (same convention as per-day).
    uptime_percent: float | None = None
    #: Oldest first, always exactly ``days`` entries ending today.
    days: list[StatusCalendarDay] = []


class StatusCalendarResponse(BaseModel):
    """GET /public/status/{slug}/calendar — per-day uptime per component."""

    org_slug: str
    org_name: str
    brand_color: str | None = None
    days: int
    #: ``YYYY-MM-DD`` window bounds, inclusive.
    window_start: str
    window_end: str
    generated_at: datetime
    components: list[StatusCalendarComponent] = []


# --- Auto-remediation (V12.1) --------------------------------------------------------
#: Trigger fired when an incident opens. Kept as a Literal for API input;
#: the model column is a plain string so future triggers need no DDL.
RemediationTrigger = Literal["incident_opened"]
#: The only action type today: an outbound HTTP request.
RemediationActionType = Literal["webhook"]


class RemediationActionCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    #: None = org-wide (fires for every incident in the org); a set id
    #: narrows the action to that monitor's incidents.
    monitor_id: int | None = None
    trigger: RemediationTrigger = "incident_opened"
    action_type: RemediationActionType = "webhook"
    url: str = Field(min_length=8, max_length=2048)
    method: Method = "POST"
    #: Custom request headers; they override the JSON content-type default.
    headers: dict[str, str] | None = None
    #: Optional body with ``{{monitor.name}}`` / ``{{incident.id}}``
    #: placeholders; None sends the request without a body.
    body_template: str | None = None
    #: Throttle window in seconds (0 = no throttle). A fire blocked by
    #: cooldown is recorded as a ``skipped`` run instead of an HTTP call.
    cooldown_seconds: int = Field(default=0, ge=0, le=604800)
    enabled: bool = True

    @model_validator(mode="after")
    def _check_url_ssrf(self) -> "RemediationActionCreateRequest":
        validate_http_url(self.url)  # Issue #62 (SSRF)
        return self


class RemediationActionPatchRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    #: Absent leaves the scope untouched; explicit null makes it org-wide.
    monitor_id: int | None = None
    url: str | None = Field(default=None, min_length=8, max_length=2048)
    method: Method | None = None
    #: Replaces the header map wholesale; explicit null clears it.
    headers: dict[str, str] | None = None
    #: Explicit null clears the template (requests then send no body).
    body_template: str | None = None
    cooldown_seconds: int | None = Field(default=None, ge=0, le=604800)
    enabled: bool | None = None

    @model_validator(mode="after")
    def _check_url_ssrf(self) -> "RemediationActionPatchRequest":
        if self.url is not None:  # Issue #62 (SSRF)
            validate_http_url(self.url)
        return self

    @model_validator(mode="after")
    def _no_null_required_fields(self) -> "RemediationActionPatchRequest":
        """Issue #135: the NOT NULL ``remediation_actions`` columns.

        ``update_action`` applies ``model_dump(exclude_unset=True)`` through a
        setattr loop, so an explicit null reached commit and raised an
        unhandled IntegrityError (500).

        ``monitor_id`` (NULL = org-wide), ``headers`` and ``body_template``
        are nullable and stay clearable, exactly as the field comments above
        document — over-rejecting them would break org-wide scoping and the
        documented "send no body" clear.
        """
        for field_name in ("name", "url", "method", "cooldown_seconds", "enabled"):
            if field_name in self.model_fields_set and getattr(self, field_name) is None:
                raise ValueError(f"{field_name} cannot be null")
        return self


class RemediationActionRead(BaseModel):
    id: int
    org_id: int
    name: str
    monitor_id: int | None = None
    #: Denormalized for the UI; null when the action is org-wide.
    monitor_name: str | None = None
    trigger: str
    action_type: str
    url: str
    method: str
    headers: dict[str, str] = {}
    body_template: str | None = None
    cooldown_seconds: int
    enabled: bool
    created_at: datetime


class RemediationRunRead(BaseModel):
    model_config = ORM
    id: int
    action_id: int
    incident_id: int | None = None
    #: pending | success | failed | skipped (pending = reservation in
    #: flight; skipped = blocked by cooldown or an in-flight reservation).
    status: str
    response_code: int | None = None
    duration_ms: int | None = None
    error: str | None = None
    created_at: datetime


class RemediationTestResult(BaseModel):
    """Outcome of ``POST /remediation-actions/{id}/test`` (V12.1)."""

    success: bool
    status_code: int | None = None
    error: str | None = None
    duration_ms: int


# --- Monitor dependencies & cascade suppression (V12.2) ----------------------------
class MonitorDependencyCreateRequest(BaseModel):
    """Body of ``POST /monitors/{id}/dependencies``.

    Self-dependencies, duplicate edges and edges that would close a cycle
    are rejected (422 / 409 / 422 — same contract as service dependencies).
    """

    depends_on_monitor_id: int = Field(ge=1)


class MonitorDependencyRead(BaseModel):
    """One dependency edge with both endpoints resolved.

    ``depends_on_monitor_status`` is the *depended-on* monitor's current
    ``last_status`` ("up" | "down" | "degraded" | None) — the same signal
    the worker consults for cascade suppression. Built manually by the
    router (names come from a batched monitor lookup, not the edge row).
    """

    id: int
    monitor_id: int
    monitor_name: str
    depends_on_monitor_id: int
    depends_on_monitor_name: str
    depends_on_monitor_status: str | None
    created_at: datetime


class MonitorDependencyList(BaseModel):
    """``GET /monitors/{id}/dependencies`` — both directions.

    ``depends_on``: monitors this one depends on (upstream).
    ``used_by``: monitors that depend on this one (downstream).
    """

    depends_on: list[MonitorDependencyRead]
    used_by: list[MonitorDependencyRead]


class MonitorDependencyGraphNode(BaseModel):
    """One monitor in the org-wide dependency graph."""

    id: int
    name: str
    last_status: str | None
    is_active: bool


class MonitorDependencyEdge(BaseModel):
    """One directed edge: ``monitor_id`` depends on ``depends_on_monitor_id``."""

    monitor_id: int
    depends_on_monitor_id: int


class MonitorDependencyGraph(BaseModel):
    """``GET /monitor-dependencies/graph`` — org-scoped nodes + edges.

    Nodes cover every monitor referenced by at least one edge (monitors
    with no dependencies are omitted — the graph shows the dependency
    structure, not the full monitor inventory).
    """

    nodes: list[MonitorDependencyGraphNode]
    edges: list[MonitorDependencyEdge]


# --- Reliability scorecards (V12.3) -------------------------------------------------
class ScorecardWeekRead(BaseModel):
    """One 7-day bucket inside a scorecard (oldest -> newest order).

    A week with no checks and no incidents is "no data": every computed
    field is None while the counts stay at 0, so the weeks array always
    has exactly ``weeks`` entries and the sparkline can show the gap.
    """

    week_start: datetime
    week_end: datetime
    score: float | None
    grade: str | None
    uptime_pct: float | None
    checks_total: int
    checks_down: int
    incident_count: int
    mttr_minutes: float | None
    error_budget_remaining_pct: float | None


class ServiceScorecardRead(BaseModel):
    """Weekly scorecard for one monitor group (or the Ungrouped bucket).

    ``group_id`` is None for the synthetic Ungrouped row; ``color`` is the
    group's display color (None for Ungrouped). ``current_*`` mirror the
    newest week; ``trend_delta`` is current - previous week (None when
    either is missing, e.g. weeks=1 or a no-data previous week).
    """

    group_id: int | None
    name: str
    color: str | None
    monitor_count: int
    weeks: list[ScorecardWeekRead]
    current_score: float | None
    current_grade: str | None
    trend_delta: float | None


class ScorecardReport(BaseModel):
    """``GET /scorecards`` — per-service weekly scores for an org.

    ``weights`` echoes the component weighting (uptime 40, error budget 25,
    MTTR 20, incident count 15) so clients can display the formula without
    hardcoding it. ``scorecards`` is ordered by group name, Ungrouped last;
    groups without monitors are omitted entirely.
    """

    weeks: int
    window_start: datetime
    generated_at: datetime
    weights: dict[str, int]
    scorecards: list[ServiceScorecardRead]


# --- Structured action items (V12.4) ------------------------------------------------


class ActionItemCreateRequest(BaseModel):
    """``POST /action-items`` body.

    ``incident_id`` / ``postmortem_id`` must reference rows in the
    caller's org (404 otherwise) and ``owner_user_id`` must be an org
    member. A body arriving with ``status="done"`` is stamped
    ``completed_at`` immediately — the column is never accepted from
    the client.
    """

    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    incident_id: int | None = None
    postmortem_id: int | None = None
    owner_user_id: int | None = None
    priority: Literal["low", "medium", "high"] = "medium"
    status: Literal["open", "in_progress", "done"] = "open"
    due_date: date | None = None


class ActionItemPatchRequest(BaseModel):
    """``PATCH /action-items/{id}`` body — only the fields present change.

    Moving ``status`` to ``done`` stamps ``completed_at``; moving away
    from ``done`` clears it. Explicit nulls clear the optional links,
    owner and due date.
    """

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    incident_id: int | None = None
    postmortem_id: int | None = None
    owner_user_id: int | None = None
    priority: Literal["low", "medium", "high"] | None = None
    status: Literal["open", "in_progress", "done"] | None = None
    due_date: date | None = None


class ActionItemRead(BaseModel):
    """One structured action item.

    ``owner_name`` is resolved server-side (full name, falling back to
    email) so list views render without a second fetch; null when the
    item is unassigned or the user row is gone.
    """

    model_config = ORM

    id: int
    org_id: int
    incident_id: int | None
    postmortem_id: int | None
    owner_user_id: int | None
    owner_name: str | None
    title: str
    description: str | None
    priority: str
    status: str
    due_date: date | None
    created_at: datetime
    completed_at: datetime | None


class ActionItemSummary(BaseModel):
    """``GET /action-items/summary`` — org-wide counters.

    ``overdue`` counts items whose ``due_date`` is before today and
    whose status is not ``done``; buckets are not mutually exclusive
    (an open item past its due date counts in both ``open`` and
    ``overdue``), but done items are never overdue.
    """

    open: int
    in_progress: int
    done: int
    overdue: int


# --- Agentic incident triage -------------------------------------------------
# Read models mirror app.core.agent_triage's persisted rows. The agent writes
# these tables; the API only reads them back and exposes the decision
# endpoints. Nothing here accepts an agent-authored value as trusted input:
# approval re-validates every payload parameter against the live org rows.


class AgentInvestigationStepRead(BaseModel):
    """One tool step of an investigation trace.

    ``evidence`` is the parsed, **already-redacted** ``evidence_json`` (the
    model's ``evidence`` property), so a member-facing read never has to
    re-scrub it. ``status`` is ``completed``, ``skipped`` (precondition
    absent — e.g. a heartbeat incident has no monitor to inspect) or
    ``failed`` (the tool raised; the run continued).
    """

    model_config = ORM

    id: int
    investigation_id: int
    org_id: int
    step_order: int
    tool_name: str
    status: str
    summary: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    duration_ms: int
    created_at: datetime


class AgentProposedActionRead(BaseModel):
    """A proposal awaiting (or carrying) a human decision.

    ``status`` is ``pending`` until an ``owner``/``admin`` decides, then
    ``approved`` (executed — ``execution_result`` and ``executed_resource_id``
    record what happened) or ``rejected``. ``failed`` marks an approval whose
    execution raised, which is deliberately distinguishable from a decline.
    """

    model_config = ORM

    id: int
    investigation_id: int
    org_id: int
    action_type: str
    title: str
    rationale: str
    payload: dict[str, Any] = Field(default_factory=dict)
    status: str
    decided_by_user_id: int | None
    decided_at: datetime | None
    execution_result: str | None
    executed_resource_id: int | None
    created_at: datetime


class AgentProposedActionRejectRequest(BaseModel):
    """``POST /agent-proposed-actions/{action_id}/reject`` body.

    ``reason`` is optional free text the decider supplies for the audit log
    and for the next reader of this trace. Length-capped like every other
    user-authored note field; it is stored verbatim and never interpreted.
    """

    reason: str | None = Field(default=None, max_length=500)


class AgentInvestigationRead(BaseModel):
    """One triage run, list form.

    ``provider`` is ``deterministic`` when the heuristic engine produced the
    synthesis and ``llm`` when a configured endpoint did; ``fallback_reason``
    is a sanitized explanation of why an ``llm`` run degraded to the
    heuristic engine (never the key, never a raw exception string).
    ``step_count`` / ``pending_action_count`` let a list render without
    fetching the trace; the detail endpoint carries the rows themselves.
    """

    model_config = ORM

    id: int
    org_id: int
    incident_id: int
    incident_title: str | None = None
    triggered_by_user_id: int | None
    status: str
    provider: str
    model_name: str | None
    fallback_reason: str | None
    summary: str
    root_cause_hypothesis: str
    confidence_score: int
    step_count: int = 0
    pending_action_count: int = 0
    started_at: datetime
    completed_at: datetime | None
    created_at: datetime


class AgentInvestigationDetailRead(AgentInvestigationRead):
    """Detail form: the same row plus the full trace and every proposal."""

    steps: list[AgentInvestigationStepRead] = Field(default_factory=list)
    proposed_actions: list[AgentProposedActionRead] = Field(default_factory=list)


class AgentInvestigationListResponse(BaseModel):
    """Paginated investigation history — mirrors ``AuditLogListResponse``."""

    items: list[AgentInvestigationRead]
    total: int
    limit: int
    offset: int


# --- OIDC SSO ---------------------------------------------------------------

_OIDC_SLUG_RE = re.compile(r"^[a-z0-9-]{1,64}$")


class OidcProviderCreate(BaseModel):
    slug: str = Field(min_length=1, max_length=64, pattern=_OIDC_SLUG_RE.pattern)
    display_name: str = Field(min_length=1, max_length=120)
    issuer_url: str = Field(min_length=1, max_length=2048)
    client_id: str = Field(min_length=1, max_length=255)
    client_secret: str = Field(min_length=1)
    scopes: str = Field(default="openid email profile", max_length=255)


class OidcProviderUpdate(BaseModel):
    """Partial update. ``slug`` is immutable (authorize URLs embed it).

    ``client_secret`` omitted keeps the stored value; a new value rotates
    it. Submitting the masked sentinel (``********``) is rejected 422.
    """

    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    issuer_url: str | None = Field(default=None, min_length=1, max_length=2048)
    client_id: str | None = Field(default=None, min_length=1, max_length=255)
    scopes: str | None = Field(default=None, max_length=255)
    enabled: bool | None = None
    client_secret: str | None = Field(default=None, min_length=1)


class OidcProviderRead(BaseModel):
    """Admin read form — never carries the client secret."""

    model_config = ORM

    id: int
    org_id: int
    slug: str
    display_name: str
    issuer_url: str
    client_id: str
    enabled: bool
    scopes: str
    has_client_secret: bool = True
    discovery_verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class OidcProviderCreateResponse(OidcProviderRead):
    """Create (and rotation) response — the ONLY form carrying the secret.

    ``client_secret`` is returned exactly once, here. Subsequent reads
    omit it entirely; only ``has_client_secret`` is exposed.
    """

    client_secret: str


class OidcProviderListResponse(BaseModel):
    items: list[OidcProviderRead]
    total: int
    limit: int
    offset: int


class OidcProviderTestResult(BaseModel):
    """Discovery-test result. A failed test is a result (HTTP 200), not
    an error; ``error`` is a sanitized reason enum, never a URL/body."""

    ok: bool
    issuer: str | None = None
    authorization_endpoint_present: bool = False
    token_endpoint_present: bool = False
    jwks_uri_present: bool = False
    discovery_verified_at: datetime | None = None
    error: str | None = None


class OidcPublicProvider(BaseModel):
    """Unauthenticated login-page listing: enabled providers only."""

    org_slug: str
    provider_slug: str
    display_name: str


class OidcCallbackRequest(BaseModel):
    code: str = Field(min_length=1)
    state: str = Field(min_length=1)


class OidcAuthenticatedResponse(BaseModel):
    status: Literal["authenticated"] = "authenticated"
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class OidcLinkRequiredResponse(BaseModel):
    status: Literal["link_required"] = "link_required"
    link_token: str
    expires_in: int


class OidcLoginChallengeResponse(BaseModel):
    status: Literal["login_challenge"] = "login_challenge"
    challenge_token: str
    expires_in: int


class OidcNoAccountResponse(BaseModel):
    status: Literal["no_account"] = "no_account"


class OidcUnverifiedEmailResponse(BaseModel):
    status: Literal["unverified_email"] = "unverified_email"


OidcCallbackResponse = Annotated[
    OidcAuthenticatedResponse
    | OidcLinkRequiredResponse
    | OidcLoginChallengeResponse
    | OidcNoAccountResponse
    | OidcUnverifiedEmailResponse,
    Field(discriminator="status"),
]


class OidcLinkRequest(BaseModel):
    link_token: str = Field(min_length=1)


class OidcLinkResponse(BaseModel):
    status: Literal["linked"] = "linked"


class OidcLinkRead(BaseModel):
    provider_id: int
    provider_slug: str
    display_name: str
    issuer: str
    linked_at: datetime
