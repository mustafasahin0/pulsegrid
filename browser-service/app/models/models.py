"""PulseGrid ORM models (SQLAlchemy 2.0 typed mappings).

Enum-like columns (plan, role, method, severity, incident status, check
status) are stored as short strings for portability between PostgreSQL and
SQLite (tests); allowed values are validated in the Pydantic schemas.
"""
import json
import uuid
from datetime import UTC, date, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    plan: Mapped[str] = mapped_column(String(20), default="free", server_default="free")
    max_monitors: Mapped[int] = mapped_column(
        Integer, default=3, server_default="3"
    )
    # V3.3: public status page branding (rendered by /status/{slug} & badge).
    brand_color: Mapped[str | None] = mapped_column(
        String(32), nullable=True, default="#10b981", server_default="#10b981"
    )
    logo_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    announcement_banner: Mapped[str | None] = mapped_column(
        String(280), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    monitors: Mapped[list["Monitor"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    status_subscribers: Mapped[list["StatusSubscriber"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    heartbeats: Mapped[list["Heartbeat"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    escalation_policies: Mapped[list["EscalationPolicy"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    synthetic_workflows: Mapped[list["SyntheticWorkflow"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    slo_targets: Mapped[list["SloTarget"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    memberships: Mapped[list["Membership"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("user_id", "org_id", name="uq_membership_user_org"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(20), default="member", server_default="member")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped["User"] = relationship(back_populates="memberships")
    organization: Mapped["Organization"] = relationship(back_populates="memberships")


class RefreshToken(Base):
    """Server-side rotation state for one refresh token (issue #116).

    One row per issued refresh token, keyed by the JWT's ``jti``. ``/auth/
    refresh`` spends the presented row (``consumed_at``) and mints its
    replacement inside the same ``family_id`` chain; presenting a row that is
    already consumed or revoked means the chain was replayed, so the whole
    family is revoked — the stolen token *and* everything minted from it stop
    working, which is also what makes theft detectable at all.
    """

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        UniqueConstraint("jti", name="uq_refresh_tokens_jti"),
        Index("ix_refresh_tokens_family_id", "family_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    #: The JWT's ``jti`` claim — this token's identity in the table. The token
    #: string itself is deliberately never stored: a DB read must not hand out
    #: a replayable credential.
    jti: Mapped[str] = mapped_column(String(36))
    #: One chain per login; each rotation continues it, so replay detection
    #: can revoke an entire stolen lineage at once.
    family_id: Mapped[str] = mapped_column(String(36))
    #: Mirrors the token's own ``exp``, read from the same clock instant that
    #: signed it, so the row cannot drift from the JWT it describes.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    #: Set when the token is exchanged. Non-null => already spent.
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    #: Set when the family is revoked after a replay, or the user is gone.
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class UserTotpSecret(Base):
    """One TOTP enrollment per user: pending until confirmed, then active.

    ``secret_encrypted`` is Fernet ciphertext (see ``app/core/totp.py``) —
    a TOTP secret must be *usable* to verify codes, so it cannot be hashed
    like a password; encryption at rest plus strict access (never returned
    after enrollment, never logged) is the control. ``mfa_enabled`` is
    derived from ``confirmed_at IS NOT NULL``; it is never stored.
    """

    __tablename__ = "user_totp_secrets"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_user_totp_secrets_user"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    secret_encrypted: Mapped[str] = mapped_column(Text)
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )  # NULL = pending enrollment
    last_verified_step: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True
    )  # replay guard: reject steps <= this
    failed_attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )  # confirm attempts while pending
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class UserMfaBackupCode(Base):
    """One recovery code per row; only the SHA-256 digest is stored."""

    __tablename__ = "user_mfa_backup_codes"
    __table_args__ = (
        UniqueConstraint("user_id", "code_hash", name="uq_mfa_backup_codes_user_hash"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    code_hash: Mapped[str] = mapped_column(String(64))
    used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MfaLoginChallenge(Base):
    """Server-side state for one short-lived MFA login challenge.

    Mirrors RefreshToken's jti-keyed, spend-atomically pattern: the
    challenge JWT carries only ``jti``/``sub``/``type``/``exp``; the row
    enforces single-use and the attempt cap.
    """

    __tablename__ = "mfa_login_challenges"
    __table_args__ = (
        UniqueConstraint("jti", name="uq_mfa_login_challenges_jti"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    jti: Mapped[str] = mapped_column(String(36))
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    failed_attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Monitor(Base):
    __tablename__ = "monitors"
    # Issue #180: the config-as-code importer resolves monitors by name, so a
    # duplicate name in one org makes it update an arbitrary row. Enforced at
    # the API layer (409 probe in monitors.py) with this constraint as the
    # backstop; migration 0063 dedupes pre-existing rows before adding it.
    __table_args__ = (
        UniqueConstraint("org_id", "name", name="uq_monitors_org_name"),
        Index("ix_monitors_claim_expires_at", "claim_expires_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(2048))
    method: Mapped[str] = mapped_column(String(10), default="GET", server_default="GET")
    interval_seconds: Mapped[int] = mapped_column(
        Integer, default=60, server_default="60"
    )
    timeout_ms: Mapped[int] = mapped_column(
        Integer, default=10000, server_default="10000"
    )
    expected_status: Mapped[int] = mapped_column(
        Integer, default=200, server_default="200"
    )
    keyword: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # V3.1: rich HTTP assertions & degraded latency thresholds.
    request_headers_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    json_path_assertion: Mapped[str | None] = mapped_column(String(255), nullable=True)
    degraded_threshold_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    monitor_type: Mapped[str] = mapped_column(
        String(8), default="http", server_default="http"
    )  # http | tcp | dns | grpc | udp | browser
    # V15.1: DNS record monitors. Non-DNS monitors always store the
    # defaults (cleared by the API schemas — see schemas.py).
    dns_record_type: Mapped[str] = mapped_column(
        String(8), default="A", server_default="A"
    )  # A | AAAA | CNAME | MX | TXT | NS
    dns_expected_value: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    # V17: gRPC / UDP synthetic monitors (Phase 1). Nullable,
    # type-specific config, cleared by the API schemas for
    # non-matching types — same convention as the dns_* columns.
    # grpc_method: "Service/Method" (e.g. health.v1.Health/Check);
    # grpc_use_tls: TLS channel when truthy, plaintext otherwise.
    # udp_payload: datagram text (may carry credentials — masked on
    # member-facing reads); udp_expected_response: substring that must
    # appear in the first reply datagram (null/empty = any reply).
    grpc_method: Mapped[str | None] = mapped_column(String(255), nullable=True)
    grpc_use_tls: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    udp_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    udp_expected_response: Mapped[str | None] = mapped_column(
        String(255), nullable=True
    )
    # V18 / Synthetics Phase 2a: ordered browser-check steps as a JSON
    # array of validated step objects. Only meaningful on ``browser``
    # monitors; NULL on all others (cleared by the API schemas). The
    # ``browser_steps`` property parses/serializes it; fill values are
    # masked on member-facing reads (see monitors._monitor_read).
    browser_steps_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    ssl_expiry_warn_days: Mapped[int | None] = mapped_column(
        Integer, nullable=True, default=14, server_default="14"
    )
    # V4.2: on-call escalation policy applied to this monitor's incidents.
    escalation_policy_id: Mapped[int | None] = mapped_column(
        ForeignKey("escalation_policies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # V16.2: probe agent assignment (self-hosted runner). NULL =
    # PulseGrid cloud executes this monitor; set = the named agent
    # executes it instead (the cloud worker skips assigned monitors,
    # even while the agent is offline — they go stale). Deleting an
    # agent unassigns its monitors (SET NULL), never deletes them.
    probe_agent_id: Mapped[int | None] = mapped_column(
        ForeignKey("probe_agents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # V4.3: multi-region probing & failure confirmation.
    regions_json: Mapped[str | None] = mapped_column(
        Text, nullable=True, default='["us-east"]', server_default='["us-east"]'
    )
    failure_threshold: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1"
    )
    # V6.2: group membership & free-form tags. Deleting a group ungroups
    # its monitors (SET NULL); it never deletes them.
    group_id: Mapped[int | None] = mapped_column(
        ForeignKey("monitor_groups.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    # JSON array of tag strings; the ``tags`` property parses/serializes it
    # (same pattern as regions_json / regions above).
    tags_json: Mapped[str] = mapped_column(
        "tags", Text, default="[]", server_default="[]"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    last_status: Mapped[str | None] = mapped_column(String(10), nullable=True)
    # up | down | degraded (plain string column — "degraded" needs no DDL)
    last_latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Worker replica claim (worker-scaling): ownership lease taken by an
    # atomic conditional UPDATE before probing. ``claim_token`` is the
    # ownership proof, ``claim_worker_id`` diagnostic only, and
    # ``claim_expires_at`` the lease deadline a peer may take over once
    # passed. All three are cleared together in the same transaction as
    # the check results they gate.
    claim_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    claim_worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    claim_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    organization: Mapped["Organization"] = relationship(back_populates="monitors")
    escalation_policy: Mapped["EscalationPolicy | None"] = relationship(
        back_populates="monitors"
    )
    check_results: Mapped[list["CheckResult"]] = relationship(
        back_populates="monitor", cascade="all, delete-orphan"
    )
    incidents: Mapped[list["Incident"]] = relationship(
        back_populates="monitor", cascade="all, delete-orphan"
    )
    slo_targets: Mapped[list["SloTarget"]] = relationship(
        back_populates="monitor", cascade="all, delete-orphan"
    )

    @property
    def regions(self) -> list[str]:
        """Configured probe regions parsed from ``regions_json`` (V4.3).

        Defensive fallback to ``["us-east"]`` so hand-edited or legacy rows
        (NULL / empty / invalid JSON) can never break a worker cycle.
        """
        if not self.regions_json:
            return ["us-east"]
        try:
            parsed = json.loads(self.regions_json)
        except ValueError:
            return ["us-east"]
        if not isinstance(parsed, list) or not parsed:
            return ["us-east"]
        return [str(r) for r in parsed]

    @regions.setter
    def regions(self, value: list[str]) -> None:
        self.regions_json = json.dumps(list(value))

    @property
    def tags(self) -> list[str]:
        """Free-form tags parsed from the ``tags`` JSON column (V6.2).

        Defensive fallback to ``[]`` so hand-edited or legacy rows
        (NULL / empty / invalid JSON) can never break a response.
        """
        if not self.tags_json:
            return []
        try:
            parsed = json.loads(self.tags_json)
        except ValueError:
            return []
        if not isinstance(parsed, list):
            return []
        return [str(t) for t in parsed]

    @tags.setter
    def tags(self, value: list[str]) -> None:
        self.tags_json = json.dumps(list(value))

    @property
    def browser_steps(self) -> list[dict[str, Any]] | None:
        """Ordered browser-check steps parsed from ``browser_steps_json``.

        Returns ``None`` when unset (non-browser monitor) and ``[]`` for a
        corrupt/empty value so callers can treat both as "no steps"
        defensively without breaking a response or a worker cycle.
        """
        if not self.browser_steps_json:
            return None
        try:
            parsed = json.loads(self.browser_steps_json)
        except ValueError:
            return []
        if not isinstance(parsed, list):
            return []
        return [step for step in parsed if isinstance(step, dict)]

    @browser_steps.setter
    def browser_steps(self, value: list[dict[str, Any]] | None) -> None:
        self.browser_steps_json = (
            json.dumps(list(value)) if value is not None else None
        )


class MonitorDependency(Base):
    """Directed monitor-to-monitor dependency edge (V12.2).

    ``monitor_id`` depends on ``depends_on_monitor_id`` — e.g. the API
    gateway depends on the database. When a monitor goes down while any
    of its upstream dependencies is currently down, the worker opens its
    incident with ``suppressed_by_dependency`` set (collateral failure:
    alerts, webhooks and remediation are skipped). Self-dependencies and
    cycles are prevented at the API layer (same pattern as
    ``service_dependencies``); deleting either monitor CASCADEs the edge.
    """

    __tablename__ = "monitor_dependencies"
    __table_args__ = (
        UniqueConstraint(
            "monitor_id",
            "depends_on_monitor_id",
            name="uq_monitor_dependencies_pair",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    depends_on_monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class CheckResult(Base):
    __tablename__ = "check_results"
    __table_args__ = (Index("ix_check_results_monitor_checked", "monitor_id", "checked_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(10))  # up | down | degraded
    region: Mapped[str] = mapped_column(
        String(20), default="us-east", server_default="us-east"
    )
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    assertion_error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ssl_expiry_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    # V16.3: probe agent that executed this check (agent-ingested
    # results only; NULL for cloud-worker checks). ``region`` stores
    # ``agent:<agent_id>`` for these rows. SET NULL: deleting an agent
    # keeps its historical results, unattributed.
    probe_agent_id: Mapped[int | None] = mapped_column(
        ForeignKey("probe_agents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    monitor: Mapped["Monitor"] = relationship(back_populates="check_results")


class Heartbeat(Base):
    """Cron-job / heartbeat monitor (V4.1).

    The job pings ``GET|POST /api/v1/ping/{token}`` on its own schedule; the
    worker marks the heartbeat ``down`` and opens an incident when the
    expected check-in window (``expected_interval_seconds`` +
    ``grace_seconds``) passes without a ping. A ping flips it back ``up``
    and auto-resolves any open heartbeat incident.
    """

    __tablename__ = "heartbeats"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # Shareable secret carried in the ping URL — returned to the owner on
    # create (like an invite token, not hashed: it must be copy-pastable).
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expected_interval_seconds: Mapped[int] = mapped_column(
        Integer, default=3600, server_default="3600"
    )
    grace_seconds: Mapped[int] = mapped_column(
        Integer, default=60, server_default="60"
    )
    status: Mapped[str] = mapped_column(
        String(10), default="pending", server_default="pending"
    )  # pending | up | down
    last_ping_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_ping_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_payload: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    organization: Mapped["Organization"] = relationship(back_populates="heartbeats")
    incidents: Mapped[list["Incident"]] = relationship(
        back_populates="heartbeat", cascade="all, delete-orphan"
    )


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    # Exactly one of monitor_id / heartbeat_id is set: monitor incidents
    # keep monitor_id; V4.1 heartbeat incidents use heartbeat_id instead.
    monitor_id: Mapped[int | None] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), nullable=True, index=True
    )
    heartbeat_id: Mapped[int | None] = mapped_column(
        ForeignKey("heartbeats.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    severity: Mapped[str] = mapped_column(
        String(20), default="major", server_default="major"
    )  # critical | major | minor
    status: Mapped[str] = mapped_column(
        String(20), default="investigating", server_default="investigating"
    )  # investigating | identified | monitoring | resolved
    # V11.2: recurrence fingerprint — normalized (source, title tokens);
    # incidents that fingerprint identically share one incident_clusters
    # row (computed in app/core/recurrence.py at creation time). Null on
    # rows created before V11.2.
    fingerprint: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    # V12.2: TRUE when the worker opened this incident while one of the
    # monitor's upstream dependencies was already down (collateral
    # failure). Such incidents stay visible on dashboards but are skipped
    # by alert/webhook dispatch, subscriber notifications, and V12.1
    # remediation actions. It records the CREATION-TIME cause only: the
    # escalation sweep does not trust it and instead re-evaluates the
    # monitor's current dependency state every sweep (issue #292), so a
    # recovered upstream releases a held escalation. NULL/False otherwise
    # (incl. pre-V12.2 rows).
    suppressed_by_dependency: Mapped[bool | None] = mapped_column(
        Boolean, nullable=True
    )
    # Issue #142 / #280: stable identity marker for the worker-opened incident
    # kinds whose lifecycle the check worker has to find again on a later
    # cycle. ``"ssl_warning"`` is stamped only by the TLS-expiry path and
    # ``"monitor_down"`` only by the monitor down path; every other incident
    # (heartbeat, operator-declared, template declare, inbound alert) and every
    # row created before its path began stamping it leaves it NULL. NULL means
    # "not this worker kind" in every query that reads it, which is the
    # fail-open direction on an alerting path: misclassifying a row can only
    # let one more incident open, never silence one. That is also why neither
    # marker may be backfilled from a title shape — ``Incident`` carries no
    # worker-vs-operator discriminator, so a ``LIKE`` cannot tell the worker's
    # row from an operator's look-alike. The title is NOT the identity — it
    # embeds the mutable ``monitor.name``.
    kind: Mapped[str | None] = mapped_column(String(32), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # V3.2: incident acknowledgement (feeds the MTTA/MTTR dashboard stats).
    acknowledged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    acknowledged_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # V4.2: escalation state — the highest policy step that has fired and
    # when it fired (None until the first step). Acknowledging halts
    # further escalation.
    current_escalation_step: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    last_escalated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    monitor: Mapped["Monitor | None"] = relationship(back_populates="incidents")
    heartbeat: Mapped["Heartbeat | None"] = relationship(back_populates="incidents")
    updates: Mapped[list["IncidentUpdate"]] = relationship(
        back_populates="incident", cascade="all, delete-orphan",
        order_by="IncidentUpdate.created_at",
    )
    # V6.3: broadcast log rows die with the incident (mirrors the DB-level
    # ON DELETE CASCADE — matters for SQLite tests, which don't enforce FKs).
    notifications: Mapped[list["SubscriberNotification"]] = relationship(
        back_populates="incident", cascade="all, delete-orphan"
    )


class IncidentUpdate(Base):
    __tablename__ = "incident_updates"

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    message: Mapped[str] = mapped_column(Text)
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    status: Mapped[str] = mapped_column(String(20))  # incident status at time of update
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    incident: Mapped["Incident"] = relationship(back_populates="updates")


class IncidentComment(Base):
    """Internal, authored comment on an incident.

    Deliberately separate from ``IncidentUpdate`` (the public,
    subscriber-fanned-out timeline): comments are internal-only, carry an
    author, and never reach status pages or subscriber fan-out. Soft-
    deleted via ``deleted_at`` so the thread shape survives deletion.
    """

    __tablename__ = "incident_comments"
    __table_args__ = (
        Index("ix_incident_comments_incident_created", "incident_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    author_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    edited_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class IncidentCommentMention(Base):
    """A resolved ``@[Display Name]:<user_id>`` mention on an incident comment.

    Only resolved mentions (current org members, not the author) are
    stored; the set is replaced wholesale on comment edit.
    """

    __tablename__ = "incident_comment_mentions"
    __table_args__ = (
        UniqueConstraint(
            "comment_id", "mentioned_user_id", name="uq_incident_comment_mention"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    comment_id: Mapped[int] = mapped_column(
        ForeignKey("incident_comments.id", ondelete="CASCADE"), index=True
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE")
    )
    mentioned_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )


class Postmortem(Base):
    """Blameless postmortem for an incident (V4.4).

    One per incident (``incident_id`` is unique) and deleted with it.
    ``action_items_json`` stores a JSON list of ``{title, owner, done}``
    objects. Once ``is_public`` is True and ``published_at`` is stamped the
    postmortem appears on the public status page and in the RSS feed.
    """

    __tablename__ = "postmortems"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), unique=True, index=True
    )
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    root_cause: Mapped[str | None] = mapped_column(Text, nullable=True)
    impact: Mapped[str | None] = mapped_column(Text, nullable=True)
    action_items_json: Mapped[str] = mapped_column(
        Text, default="[]", server_default="[]"
    )
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def action_items(self) -> list[dict[str, Any]]:
        """Action items parsed from ``action_items_json`` (V4.4).

        Defensive fallback to ``[]`` so hand-edited or legacy rows
        (NULL / empty / invalid JSON) can never break the Markdown export
        or the public feed.
        """
        if not self.action_items_json:
            return []
        try:
            parsed = json.loads(self.action_items_json)
        except ValueError:
            return []
        if not isinstance(parsed, list):
            return []
        return [item for item in parsed if isinstance(item, dict)]

    @action_items.setter
    def action_items(self, value: list[dict[str, Any]]) -> None:
        self.action_items_json = json.dumps(list(value))


class WebhookEndpoint(Base):
    """Outbound webhook endpoint.

    V5.3 adds ``name`` and ``events_json`` (a JSON list of subscribed event
    types). ``events_json`` NULL means "receive every event" — the pre-V5.3
    dispatch behaviour, kept for endpoints created before subscriptions.

    V14.1 adds ``max_attempts`` (default 5, API-bounded 1-10): the total
    number of attempts for one logical delivery before a retryable failure
    is dead-lettered. ``1`` restores the legacy single-shot behaviour.
    """

    __tablename__ = "webhook_endpoints"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str | None] = mapped_column(String(120))
    url: Mapped[str] = mapped_column(String(2048))
    secret: Mapped[str] = mapped_column(String(128))
    events_json: Mapped[str | None] = mapped_column(Text)
    max_attempts: Mapped[int] = mapped_column(
        Integer, default=5, server_default="5", nullable=False
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    deliveries: Mapped[list["WebhookDelivery"]] = relationship(
        back_populates="endpoint", cascade="all, delete-orphan"
    )

    @property
    def events(self) -> list[str] | None:
        """Parsed subscription list; None means "all events" (V5.3)."""
        if not self.events_json:
            return None
        try:
            parsed = json.loads(self.events_json)
        except ValueError:
            return None
        if not isinstance(parsed, list):
            return None
        return [item for item in parsed if isinstance(item, str)]

    @events.setter
    def events(self, value: list[str] | None) -> None:
        self.events_json = json.dumps(list(value)) if value is not None else None


class WebhookDelivery(Base):
    """One signed outbound delivery attempt (V5.3 delivery log).

    Written by the worker dispatcher for every event fired at an endpoint
    and by the manual "test fire" endpoint. ``success`` is true for 2xx
    responses; transport failures leave ``response_status`` null and put
    the exception summary in ``error_message``.

    V14.1 adds retry bookkeeping. Each attempt is an immutable log row;
    all attempts of one logical delivery share ``group_id`` and carry a
    1-based ``attempt`` number. ``status`` vocabulary:

    * ``delivered`` — 2xx; ``success`` is kept in sync (``status ==
      "delivered"``) for back-compat with pre-V14.1 readers.
    * ``retry_scheduled`` — retryable failure (transport error, 429, 5xx)
      with attempts remaining; ``next_attempt_at`` says when the worker
      sweep re-POSTs the stored ``payload_json`` as the next attempt row.
      When that retry fires the scheduled row itself is left untouched:
      it is superseded by the newer attempt in its group (the sweep
      skips scheduled rows that already have a higher attempt), and the
      group's logical state is its latest attempt.
    * ``failed`` — terminal non-retryable failure (other 4xx), or a
      retryable failure on a delivery where no retry was scheduled
      (``schedule_retry=False``, e.g. the synchronous test fire).
    * ``dead`` — dead-letter: a retryable failure on the final allowed
      attempt (``attempt >= endpoint.max_attempts``), or a scheduled
      retry whose endpoint is inactive when the sweep comes due.
      Manual replay (allowed on ``failed``/``dead`` rows only, and only
      on the group's latest attempt — a superseded row is a 409, issue
      #168) is the way out of the dead-letter queue.
    """

    __tablename__ = "webhook_deliveries"
    __table_args__ = (
        Index("ix_webhook_deliveries_status_retry", "status", "next_attempt_at"),
        # Retention purge candidate scan (migration 0072).
        Index(
            "ix_webhook_deliveries_status_delivered_at",
            "status",
            "delivered_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    endpoint_id: Mapped[int] = mapped_column(
        ForeignKey("webhook_endpoints.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    payload_json: Mapped[str] = mapped_column(Text)
    response_status: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    success: Mapped[bool] = mapped_column(Boolean)
    error_message: Mapped[str | None] = mapped_column(Text)
    delivered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    attempt: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), default="failed", server_default="failed", nullable=False
    )
    group_id: Mapped[str | None] = mapped_column(
        String(36),
        index=True,
        default=lambda: str(uuid.uuid4()),
    )
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    endpoint: Mapped["WebhookEndpoint"] = relationship(back_populates="deliveries")


class OrgInvite(Base):
    """Email invite for a user to join an organization with a given role.

    The token is the shareable secret (returned once, in the invite payload);
    acceptance is single-use and time-boxed via ``expires_at``. Only its
    SHA-256 digest is stored (#403): ``POST /orgs/invites`` generates the
    plaintext, hands it back in that one response, and writes
    :func:`~app.core.security.hash_invite_token` of it, so a database read
    yields an inert digest rather than a credential that still mints a
    membership. ``POST /auth/accept-invite`` looks the presented token up by
    the same digest.

    At most one *live pending* invite may exist per (org, mailbox): the
    partial unique index ``uq_org_invite_pending`` enforces it at the
    database layer so a concurrent ``POST /orgs/invites`` cannot slip a
    second pending invite past the check-then-act guard (#169). Rows that
    are accepted (history) or superseded (displaced by a newer invite, or
    expired and re-invited over) fall outside the index predicate and
    coexist freely — a plain unique constraint would 500 the deliberate
    re-invite-after-expiry flow.
    """

    __tablename__ = "org_invites"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    email: Mapped[str] = mapped_column(String(255), index=True)
    role: Mapped[str] = mapped_column(
        String(20), default="member", server_default="member"
    )  # admin | member (owners cannot be invited)
    #: SHA-256 digest of the invite token, never the token itself (#403) —
    #: the plaintext exists only in the one creation response that issued it.
    token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    superseded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        # #169: one live pending invite per (org, mailbox). ``lower(email)``
        # matches the create guard's mailbox semantics (#88 canonicalization;
        # legacy rows may carry mixed case). The predicate references only
        # columns — no ``now()`` — because PostgreSQL index predicates must
        # be immutable; expiry is handled by the application marking expired
        # pendings superseded before re-inviting, not by the index.
        Index(
            "uq_org_invite_pending",
            "org_id",
            text("lower(email)"),
            unique=True,
            sqlite_where=text("accepted_at IS NULL AND superseded_at IS NULL"),
            postgresql_where=text("accepted_at IS NULL AND superseded_at IS NULL"),
        ),
    )


class ApiKey(Base):
    """Org-scoped API key (X-API-Key header auth).

    Only the SHA-256 hash is stored; the raw ``pg_live_...`` key is shown
    exactly once at creation. ``key_prefix`` is a non-secret display hint.

    Keys are a dedicated principal, NOT a human user (issue #64): they
    carry explicit ``scopes`` (``read`` by default; ``write`` implies
    ``read``) and act on their own org. Auth resolution never goes
    through a membership, so removing the org's first member cannot
    silently rebind a key to a different person.
    """

    __tablename__ = "api_keys"

    #: Scope vocabulary for API keys (canonical order: read, then write).
    SCOPES: tuple[str, ...] = ("read", "write")

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    key_prefix: Mapped[str] = mapped_column(String(32), index=True)
    hashed_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # JSON array of scope strings; new keys default to read-only.
    scopes_json: Mapped[str] = mapped_column(
        Text, default='["read"]', server_default='["read"]'
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def scopes(self) -> list[str]:
        """Granted scopes, defensively normalized (issue #64).

        Unknown values are dropped, ``write`` implies ``read``, and any
        corrupt/empty stored value fails closed to read-only so a
        hand-edited row can never widen a key's privileges.
        """
        granted: set[str] = set()
        if self.scopes_json:
            try:
                parsed = json.loads(self.scopes_json)
            except ValueError:
                parsed = None
            if isinstance(parsed, list):
                granted = {str(s) for s in parsed} & set(self.SCOPES)
        if "write" in granted:
            granted.add("read")
        if not granted:
            granted = {"read"}
        return [scope for scope in self.SCOPES if scope in granted]

    @scopes.setter
    def scopes(self, value: list[str]) -> None:
        wanted = set(value) & set(self.SCOPES)
        if "write" in wanted:
            wanted.add("read")
        if not wanted:
            wanted = {"read"}
        self.scopes_json = json.dumps(
            [scope for scope in self.SCOPES if scope in wanted]
        )


class ProbeAgent(Base):
    """Self-hosted probe agent (V16.1) — a trusted org runner.

    Mirrors :class:`ApiKey`: only the SHA-256 hash is stored; the raw
    ``pg_agent_...`` token is shown exactly once at creation.
    ``token_prefix`` is a non-secret display hint. Agents authenticate
    with the ``X-Agent-Token`` header; ``last_seen_at`` is stamped on
    every authenticated agent request (heartbeat, jobs, results).
    """

    __tablename__ = "probe_agents"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    token_prefix: Mapped[str] = mapped_column(String(32), index=True)
    hashed_token: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # Signed data-plane auth (app/core/agent_signing.py): "legacy" agents
    # authenticate with the X-Agent-Token bearer above; "signed" agents
    # authenticate with HMAC-SHA256 signatures over the raw request and
    # never send the token. server_default keeps pre-existing rows
    # "legacy" on migration-built databases, matching create_all.
    auth_mode: Mapped[str] = mapped_column(
        String(16), default="legacy", server_default="legacy"
    )
    # Current signing key id (selects current vs grace-period previous
    # secret); NULL for legacy and pending (un-enrolled) agents.
    key_id: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    # Fernet-encrypted (mfa_fernet_key) HMAC signing secret. Must be
    # *usable* for verification, so it is encrypted, never hashed, and
    # never serialized by any read. signing_secret_prefix is the
    # display-only hint (first chars of the raw secret).
    signing_secret_encrypted: Mapped[str | None] = mapped_column(Text, nullable=True)
    signing_secret_prefix: Mapped[str | None] = mapped_column(
        String(16), nullable=True
    )
    # Grace-period previous key after writer-initiated rotation: both
    # key ids verify until previous_key_expires_at, then the old key
    # returns 401. Only one grace key is retained.
    previous_key_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    previous_signing_secret_encrypted: Mapped[str | None] = mapped_column(
        Text, nullable=True
    )
    previous_key_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # One-time enrollment bootstrap for signed agents: only the SHA-256
    # hash is stored (cleared on successful enroll, when
    # enrollment_used_at is stamped atomically). Pending agents are
    # is_active=False and serve no data-plane requests.
    enrollment_token_hash: Mapped[str | None] = mapped_column(
        String(64), unique=True, index=True, nullable=True
    )
    enrollment_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    enrollment_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    last_seen_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def is_online(self) -> bool:
        """Active and seen within the last 120 seconds."""
        if not self.is_active or self.last_seen_at is None:
            return False
        seen = self.last_seen_at
        if seen.tzinfo is None:
            seen = seen.replace(tzinfo=UTC)
        return (datetime.now(UTC) - seen).total_seconds() <= 120


class ProbeAgentNonce(Base):
    """Replay-protection record for signed probe-agent requests.

    One row per accepted signed request, keyed by the SHA-256 hash of
    the raw nonce (never the raw nonce itself). Recorded only *after*
    the signature verifies, so unauthenticated callers cannot burn
    nonces. The ``(agent_id, nonce_hash)`` unique constraint is the
    replay guard: a duplicate insert raises ``IntegrityError`` and the
    dependency answers 409. Rows are inert once ``expires_at`` passes
    (the signing window has closed); stale rows are pruned lazily per
    agent on the next signed request.
    """

    __tablename__ = "probe_agent_nonces"
    __table_args__ = (
        UniqueConstraint(
            "agent_id", "nonce_hash", name="uq_probe_agent_nonce_agent_hash"
        ),
        Index("ix_probe_agent_nonces_agent_expires", "agent_id", "expires_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(
        ForeignKey("probe_agents.id", ondelete="CASCADE"), index=True
    )
    nonce_hash: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )


class AlertChannel(Base):
    """Outbound alert destination (webhook chat services or email).

    ``config_json`` holds the type-specific config as a JSON object:
    slack/discord/teams -> {"webhook_url": ...}; telegram ->
    {"bot_token": ..., "chat_id": ...}; email -> {"emails": [...]}.
    PagerDuty -> {"source": ..., "service_id": ...} and Opsgenie ->
    {"region": ..., "priority": ..., "team_id": ...} keep only
    non-secret config here; their bearer credentials live, Fernet
    encrypted, in ``secrets_json`` (see ``app/core/channel_secrets.py``)
    and are never returned by any read.

    V15.3: ``active_hours_json`` holds an optional receiving schedule
    — a JSON list of ``{"days": [0..6], "start": "HH:MM",
    "end": "HH:MM", "timezone": "Area/City"}`` windows (0 = Monday;
    ``end <= start`` means the window crosses midnight). NULL/empty
    means the channel is always active. The worker gates *new*
    dispatches on it; already-ledgered retries/replays are not
    re-gated (mirroring how silences only gate dispatch).
    """

    __tablename__ = "alert_channels"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    # slack | email | telegram | discord | teams | pagerduty | opsgenie
    # (String(10) fits all: "pagerduty" is the longest, 9 chars)
    type: Mapped[str] = mapped_column(String(10))
    config_json: Mapped[str] = mapped_column(Text)
    # JSON object mapping secret config keys (routing_key / api_key) to
    # Fernet ciphertexts; NULL for legacy types and pre-0073 rows.
    secrets_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    active_hours_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def active_hours(self) -> list[dict] | None:
        """Parsed receiving schedule (V15.3); None = always active.

        Defensive fallback to None so a hand-edited/unparseable
        column can never break dispatch (same pattern as
        ``Monitor.regions``).
        """
        if not self.active_hours_json:
            return None
        try:
            parsed = json.loads(self.active_hours_json)
        except ValueError:
            return None
        if not isinstance(parsed, list) or not parsed:
            return None
        return [w for w in parsed if isinstance(w, dict)] or None

    @active_hours.setter
    def active_hours(self, value: list[dict] | None) -> None:
        self.active_hours_json = json.dumps(value) if value else None


class PushSubscription(Base):
    """One browser's Web Push subscription for one user in one org.

    Invariants: ``endpoint`` is globally unique (a push-service
    endpoint belongs to exactly one browser registration); the shared
    ``auth`` secret is Fernet-encrypted at rest in
    ``auth_encrypted`` (``settings.mfa_fernet_key``) and, like
    ``p256dh``, is never returned by any read endpoint; rows are
    scoped by ``user_id`` AND ``org_id`` on every query (own rows
    only) and pruned when the push service answers 410/404.
    ``last_used_at`` is set on subscribe/refresh and on every
    successful send. A ``webpush`` AlertChannel itself carries no
    per-subscription config — dispatch fans out by org.
    """

    __tablename__ = "push_subscriptions"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(Text)
    auth_encrypted: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_used_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class NotificationDelivery(Base):
    """One alert-channel notification attempt (V14.2 delivery ledger).

    Written by the worker's ``deliver_alert_notification`` helper for every
    Slack/email send to an :class:`AlertChannel` (incident lifecycle
    dispatch and escalation-step notifications). Each attempt is an
    immutable log row; all attempts of one logical notification share
    ``group_id`` and carry a 1-based ``attempt`` number. ``status`` uses
    the V14.1 vocabulary — ``delivered`` / ``retry_scheduled`` (the sweep
    re-sends as the next attempt row) / ``failed`` (terminal
    non-retryable, e.g. a Slack 4xx other than 429) / ``dead`` (retryable
    failure at the attempt cap, or a scheduled retry whose channel was
    deleted/inactive/invalid when it came due). The cap is the constant
    ``NOTIFICATION_MAX_ATTEMPTS`` (4) in the worker — channels carry no
    per-row attempt config.

    ``org_id`` CASCADEs with the organization. ``channel_id`` and
    ``incident_id`` are SET NULL at the DB level so the ledger survives
    channel/incident deletion (like ``RemediationRun.incident_id``);
    rows die only with their org. A row whose channel was deleted
    (``channel_id`` NULL) can be listed in the org log but cannot be
    replayed to a live channel.

    ``payload_json`` is the *sanitized retry payload* — for Slack the
    message payload only (``{"text": ...}``), **never the webhook URL or
    any secret**: the URL is re-read from the channel's current config
    at (re)send time. For email it is ``{"to": [...], "subject": ...,
    "body": ...}`` as sent. ``response_status`` holds the Slack HTTP
    status (null for email and transport failures); ``error_message``
    holds a generic failure summary that never embeds the Slack URL.

    V15.2: telegram/discord/teams channels ledger identically — the
    stored payload is ``{"text": ...}`` only; the Telegram bot token /
    chat id and the Discord/Teams webhook URLs are re-read from the
    channel config on every attempt and never enter the ledger.
    """

    __tablename__ = "notification_deliveries"
    __table_args__ = (
        # Retention purge candidate scan (migration 0072).
        Index(
            "ix_notification_deliveries_org_status_created",
            "org_id",
            "status",
            "created_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    channel_id: Mapped[int | None] = mapped_column(
        ForeignKey("alert_channels.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    incident_id: Mapped[int | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    # slack | email | telegram | discord | teams
    channel_type: Mapped[str] = mapped_column(String(10))
    event_type: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(
        String(16), default="failed", server_default="failed", nullable=False
    )
    attempt: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1", nullable=False
    )
    group_id: Mapped[str | None] = mapped_column(
        String(36), index=True, default=lambda: str(uuid.uuid4())
    )
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    response_status: Mapped[int | None] = mapped_column(Integer)
    payload_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class EscalationPolicy(Base):
    """On-call escalation policy (V4.2).

    An ordered list of :class:`EscalationStep` rows. While an incident on a
    bound monitor stays open and unacknowledged, the worker notifies each
    step's alert channel once the step's ``delay_minutes`` have elapsed
    (first step measured from the incident start, later steps from the
    previous one). Acknowledging an incident halts its escalation.
    """

    __tablename__ = "escalation_policies"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    organization: Mapped["Organization"] = relationship(
        back_populates="escalation_policies"
    )
    steps: Mapped[list["EscalationStep"]] = relationship(
        back_populates="policy",
        cascade="all, delete-orphan",
        order_by="EscalationStep.step_order",
    )
    monitors: Mapped[list["Monitor"]] = relationship(back_populates="escalation_policy")


class EscalationStep(Base):
    """One rung of an :class:`EscalationPolicy`.

    ``step_order`` is 1-based and assigned by the API (list position). The
    step fires once ``delay_minutes`` have elapsed since the incident
    started (first step) or since the previous step fired
    (``Incident.last_escalated_at``).
    """

    __tablename__ = "escalation_steps"

    id: Mapped[int] = mapped_column(primary_key=True)
    policy_id: Mapped[int] = mapped_column(
        ForeignKey("escalation_policies.id", ondelete="CASCADE"), index=True
    )
    step_order: Mapped[int] = mapped_column(Integer)
    delay_minutes: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    alert_channel_id: Mapped[int] = mapped_column(
        ForeignKey("alert_channels.id", ondelete="CASCADE"), index=True
    )

    policy: Mapped["EscalationPolicy"] = relationship(back_populates="steps")


class MaintenanceWindow(Base):
    """Planned-maintenance period during which incident opening is suppressed.

    A window with ``monitor_id`` set covers a single monitor; a window with
    ``monitor_id`` NULL covers the whole organization. Checks keep running
    and recording results inside a window — only the incident lifecycle
    (and the alerts derived from it) is suppressed while the window is
    active (``starts_at <= now <= ends_at``).

    V13.1 adds recurrence: ``recurrence`` is ``none`` (default), ``daily``,
    ``weekly`` or ``monthly``; ``recurrence_interval`` is the stride (days /
    weeks / months), ``recurrence_days`` a CSV of lowercase weekday tokens
    for weekly rules and ``recurrence_until`` an inclusive last start. The
    template row is occurrence #1; later occurrences are materialized as
    ordinary rows whose ``parent_id`` points back at the template, so the
    suppression query above keeps working unchanged. ``parent_id`` NULL =
    template or one-off.

    V13.2 adds ``is_public`` (surface the window on the public status
    page, default on) and ``notify_subscribers`` (opt in to email notices
    24 h / 1 h before the window and at its start, default off). Planned
    notices live in :class:`MaintenanceNotice`.
    """

    __tablename__ = "maintenance_windows"
    __table_args__ = (
        UniqueConstraint(
            "parent_id", "starts_at", name="uq_maintenance_occurrence_parent_start"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    monitor_id: Mapped[int | None] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    recurrence: Mapped[str] = mapped_column(
        String(16), default="none", server_default="none"
    )
    recurrence_interval: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1"
    )
    recurrence_days: Mapped[str | None] = mapped_column(String(64), nullable=True)
    recurrence_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("maintenance_windows.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    # V13.2: public status page exposure + opt-in subscriber notices.
    is_public: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    notify_subscribers: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )

    # Plain relationship on purpose: no ORM cascade (it would lazy-load in
    # async context) — Postgres enforces the FK CASCADE, and the API deletes
    # notice rows explicitly because SQLite tests don't enforce FKs.
    notices: Mapped[list["MaintenanceNotice"]] = relationship(back_populates="window")


class MaintenanceNotice(Base):
    """Planned subscriber notice for a maintenance window (V13.2).

    One row per ``(window_id, kind)`` — the unique constraint
    ``uq_maintenance_notice_kind`` is the planner's idempotency guard.
    ``kind`` is ``reminder_24h`` / ``starting_1h`` / ``started``; the
    worker plans the rows ahead of the window start and
    ``send_due_maintenance_notices`` emails the org's active email
    subscribers when ``scheduled_for`` arrives, moving ``status`` through
    ``pending`` -> ``sent`` / ``failed`` / ``skipped`` (``sent_at`` and
    ``error_message`` record the delivery details).
    """

    __tablename__ = "maintenance_notices"
    __table_args__ = (
        UniqueConstraint("window_id", "kind", name="uq_maintenance_notice_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    window_id: Mapped[int] = mapped_column(
        ForeignKey("maintenance_windows.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(
        String(16), default="pending", server_default="pending"
    )
    sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    window: Mapped["MaintenanceWindow"] = relationship(back_populates="notices")


class StatusSubscriber(Base):
    """Channel subscriber to an org's public status page (V3.3, evolved V6.3).

    Anyone can subscribe without an account; ``unsubscribe_token`` is the
    one-way secret carried in the unsubscribe link of incident emails.
    Issue #98 (double opt-in for email): a brand-new or re-subscribed email
    row starts ``is_active = False`` carrying a single-use ``confirm_token``
    and is activated only by the confirmation link emailed to the address —
    subscribing can never silently reactivate an address the owner
    unsubscribed. Unsubscribing deactivates the row (``is_active = False``)
    rather than deleting it and clears any pending ``confirm_token``, so a
    stale confirm link can never undo an opt-out. V6.3 adds ``channel``
    ('email' | 'webhook') and renames ``email`` to ``endpoint`` so webhook
    subscribers share the same table; legacy email rows keep their address
    untouched. Webhook rows are unaffected by #98 and stay active on
    subscribe (``confirm_token`` is NULL for them and for confirmed rows).
    """

    __tablename__ = "status_subscribers"
    __table_args__ = (
        # Issue #137: the DB-level backstop the subscribe handlers' bare
        # check-then-insert lacked. One row per (org, channel, endpoint), so two
        # concurrent subscribes for the same address cannot stack duplicates —
        # duplicate incident broadcasts, and an opt-out through one copy's token
        # leaving the other active. The INSERT loser catches IntegrityError and
        # settles against the winner's row; migration 0057 collapses any rows
        # the un-backstopped race already created before adding the constraint.
        UniqueConstraint(
            "org_id",
            "channel",
            "endpoint",
            name="uq_status_subscribers_org_channel_endpoint",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    channel: Mapped[str] = mapped_column(
        String(16), default="email", server_default="email"
    )
    endpoint: Mapped[str] = mapped_column(String(500), index=True)
    #: Issue #418: what is carried is the SHA-256 *digest* of the token,
    #: never the token itself (``hash_unsubscribe_token``), mirroring the
    #: #403 treatment of ``confirm_token`` below. The plaintext lives only
    #: in the unsubscribe link printed in incident emails; unsubscribe
    #: handlers hash the presented token before the lookup, so a database
    #: read yields an inert digest. ``String(64)`` holds the hexdigest
    #: exactly, so #418 needed no column change.
    unsubscribe_token: Mapped[str] = mapped_column(
        String(64), unique=True, index=True
    )
    #: Issue #98: single-use double-opt-in token. Pending email rows carry it
    #: until the owner activates via the confirm link; consumed (NULL) on
    #: confirmation and on unsubscribe. Webhook rows never carry one.
    #:
    #: Issue #403: what is carried is the SHA-256 *digest* of the token, never
    #: the token. The plaintext is generated at subscribe time, goes only into
    #: the confirmation email, and is passed to
    #: :func:`~app.api.v1.status_subscribers.send_subscription_confirmation`
    #: as an argument — the row is never read back to rebuild the link, so a
    #: database read yields an inert digest instead of a link that still
    #: activates an address its owner never touched.
    confirm_token: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True, index=True
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    organization: Mapped["Organization"] = relationship(back_populates="status_subscribers")
    notifications: Mapped[list["SubscriberNotification"]] = relationship(
        back_populates="subscriber", cascade="all, delete-orphan"
    )


class SubscriberNotification(Base):
    """One queued incident broadcast per (subscriber, incident) (V6.3).

    Rows are fanned out when a public incident opens or a public incident
    update is posted, stamped with the ``event_type`` of their fan-out
    path (``incident.opened`` from the dispatch fan-out,
    ``incident.updated`` from the incidents-router update fan-out) so
    the row-keyed delivery sweep can emit the right event.

    Email rows are delivered inline by ``_notify_status_subscribers``
    (stamped ``sent``/``failed`` at fan-out time, ``attempts`` stays 0).
    Webhook rows are delivered by the V14.3 worker sweep
    (``deliver_subscriber_webhooks``): ``queued`` → POST → ``sent``
    (``delivered_at`` set, ``attempts`` incremented), retryable failure
    → ``retry_scheduled`` with the shared backoff in
    ``next_attempt_at``, up to 4 attempts. Unlike webhooks/notifications
    (V14.1/V14.2) there is deliberately **no ``dead`` status here**:
    ``failed`` remains the single terminal failure name (existing
    vocabulary) for non-retryable errors, exhaustion, and inactive
    subscribers — ``last_error`` carries the reason. Webhook
    subscribers have no signing secret, so deliveries are unsigned
    (no HMAC); the sweep sends ``X-PulseGrid-Event`` /
    ``X-PulseGrid-Source: status-subscription`` headers instead.
    """

    __tablename__ = "subscriber_notifications"
    __table_args__ = (
        # Retention purge candidate scan (migration 0072).
        Index(
            "ix_subscriber_notifications_status_created",
            "status",
            "created_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    subscriber_id: Mapped[int] = mapped_column(
        ForeignKey("status_subscribers.id", ondelete="CASCADE"), index=True
    )
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(
        String(64), default="incident.opened", server_default="incident.opened"
    )
    status: Mapped[str] = mapped_column(
        String(16), default="queued", server_default="queued"
    )
    attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0", nullable=False
    )
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    subscriber: Mapped["StatusSubscriber"] = relationship(back_populates="notifications")
    incident: Mapped["Incident"] = relationship(back_populates="notifications")


class AuditLog(Base):
    """Append-only trail of org-scoped mutations (V3.4).

    Written by ``record_audit`` (app/api/v1/audit.py) inside the same
    transaction as the mutation it describes. ``actor_user_id`` is NULL
    when the actor cannot be resolved (e.g. user deleted later — the FK
    is SET NULL, keeping the row). ``metadata_json`` holds a small JSON
    object with non-sensitive context (names, changed fields).
    """

    __tablename__ = "audit_logs"
    __table_args__ = (
        # Retention purge candidate scan (migration 0072).
        Index("ix_audit_logs_org_created", "org_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    actor_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(64), index=True)
    resource_type: Mapped[str] = mapped_column(String(32), index=True)
    resource_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class SyntheticWorkflow(Base):
    """User-defined multi-step HTTP flow executed on a schedule (V5.1).

    ``steps_json`` holds an ordered list of step objects
    (``{name, method, url, headers, body, expected_status, extract_var,
    extract_path, assert_contains}``). Later steps reference values
    extracted by earlier ones through ``{{var}}`` placeholders in the URL,
    headers, and body. The worker (``app.worker.run_due_workflows``) runs
    due workflows and stamps ``last_status`` / ``last_duration_ms`` /
    ``last_run_at`` after each execution.
    """

    __tablename__ = "synthetic_workflows"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    interval_seconds: Mapped[int] = mapped_column(
        Integer, default=300, server_default="300"
    )
    steps_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]")
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    last_status: Mapped[str | None] = mapped_column(String(10), nullable=True)
    last_duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_run_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    organization: Mapped["Organization"] = relationship(back_populates="synthetic_workflows")
    runs: Mapped[list["SyntheticRun"]] = relationship(
        back_populates="workflow", cascade="all, delete-orphan"
    )

    @property
    def steps(self) -> list[dict[str, Any]]:
        """Workflow steps parsed from ``steps_json``.

        Defensive fallback to ``[]`` so hand-edited or legacy rows (NULL /
        empty / invalid JSON / non-list) can never break a worker cycle.
        """
        if not self.steps_json:
            return []
        try:
            parsed = json.loads(self.steps_json)
        except ValueError:
            return []
        if not isinstance(parsed, list):
            return []
        return [step for step in parsed if isinstance(step, dict)]


class WorkerLease(Base):
    """Single-flight lease for one non-idempotent worker sweep.

    One row per sweep ``name`` (unique). A replica claims it with an atomic
    conditional ``UPDATE`` (or ``INSERT`` on first use) and releases by
    expiring it immediately; an expired lease may be taken over. The lease
    is purely advisory bookkeeping — ``holder_token`` is the ownership
    proof, ``worker_id`` is diagnostic only.
    """

    __tablename__ = "worker_leases"
    __table_args__ = (
        UniqueConstraint("name", name="uq_worker_leases_name"),
        Index("ix_worker_leases_expires_at", "expires_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    holder_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    worker_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    acquired_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class SyntheticRun(Base):
    """One execution of a synthetic workflow (V5.1).

    ``step_results_json`` holds the ordered per-step result objects
    (``{name, status, duration_ms, status_code, error}``) captured up to —
    and including — the first failing step. ``status`` is "up" only when
    every step passed; when the run is "down", ``error_message`` names the
    failing step and why.
    """

    __tablename__ = "synthetic_runs"
    __table_args__ = (
        # Retention purge candidate scan (migration 0072).
        Index("ix_synthetic_runs_workflow_ran", "workflow_id", "ran_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workflow_id: Mapped[int] = mapped_column(
        ForeignKey("synthetic_workflows.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(10))
    total_duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    step_results_json: Mapped[str] = mapped_column(
        Text, default="[]", server_default="[]"
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    ran_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    workflow: Mapped["SyntheticWorkflow"] = relationship(back_populates="runs")

    @property
    def step_results(self) -> list[dict[str, Any]]:
        """Per-step results parsed from ``step_results_json`` (defensive)."""
        if not self.step_results_json:
            return []
        try:
            parsed = json.loads(self.step_results_json)
        except ValueError:
            return []
        if not isinstance(parsed, list):
            return []
        return [step for step in parsed if isinstance(step, dict)]


class BrowserRun(Base):
    """One execution of a browser (multi-step) monitor (V18, Phase 2a).

    Mirrors ``SyntheticRun`` plus a denormalized ``org_id`` (direct
    retention scope) and a failure-only ``screenshot_png`` blob. The
    browser service persists this row before responding; the worker
    persists the corresponding ``CheckResult`` through the unchanged
    ``apply_check_results`` path. ``step_results_json`` holds
    ``[{name, action, status, duration_ms, error}]`` only — never a
    selector, fill value, or expected text.
    """

    __tablename__ = "browser_runs"
    __table_args__ = (
        Index("ix_browser_runs_monitor_ran", "monitor_id", "ran_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(10))  # up | down | degraded
    total_duration_ms: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    step_results_json: Mapped[str] = mapped_column(
        Text, default="[]", server_default="[]"
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    screenshot_png: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True
    )
    ran_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )

    @property
    def step_results(self) -> list[dict[str, Any]]:
        """Per-step results parsed from ``step_results_json`` (defensive)."""
        if not self.step_results_json:
            return []
        try:
            parsed = json.loads(self.step_results_json)
        except ValueError:
            return []
        if not isinstance(parsed, list):
            return []
        return [step for step in parsed if isinstance(step, dict)]


class SloTarget(Base):
    """Service-level objective for a monitor (V5.2).

    Defines an availability ``target_pct`` over a rolling ``window_days``
    window. The error budget is the downtime this target allows
    (``window_days * 1440 * (100 - target_pct)`` percent of minutes); live
    uptime, remaining budget minutes and burn rate are computed from
    CheckResult rows at request time (see ``app/api/v1/slos.py``). Deleted
    together with its monitor.
    """

    __tablename__ = "slo_targets"
    # Issue #180: SLO names are resolved per monitor by the config importer
    # (and the SLO routers); a duplicate name on one monitor makes those
    # lookups hit an arbitrary row. API-layer 409 probe in slos.py, this
    # constraint as the backstop; migration 0063 dedupes first.
    __table_args__ = (
        UniqueConstraint("monitor_id", "name", name="uq_slo_targets_monitor_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # Availability target in percent (e.g. 99.9); bounded 90–99.999 in the API.
    target_pct: Mapped[float] = mapped_column(Float)
    window_days: Mapped[int] = mapped_column(
        Integer, default=30, server_default="30"
    )
    # Burn rate at or above which the SLO flips to "warning".
    burn_rate_threshold: Mapped[float] = mapped_column(
        Float, default=2.0, server_default="2.0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    organization: Mapped["Organization"] = relationship(back_populates="slo_targets")
    monitor: Mapped["Monitor"] = relationship(back_populates="slo_targets")


class OnCallSchedule(Base):
    """Ordered on-call participant rotation (V5.4).

    ``participants_json`` holds an ordered JSON list of ``{name, email}``
    dicts. ``rotation_type`` is ``daily`` or ``weekly``; at every handoff
    boundary (``handoff_hour_utc`` on each day / each week, anchored to the
    schedule's creation timestamp) the active responder advances by one.
    """

    __tablename__ = "oncall_schedules"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # IANA-style display timezone; rotation math itself is UTC-based.
    timezone: Mapped[str] = mapped_column(String(64), default="UTC", server_default="UTC")
    rotation_type: Mapped[str] = mapped_column(
        String(16), default="weekly", server_default="weekly"
    )
    handoff_hour_utc: Mapped[int] = mapped_column(
        Integer, default=9, server_default="9"
    )
    participants_json: Mapped[str | None] = mapped_column(Text)
    # V15.4: public .ics calendar feed token (NULL until minted;
    # revoke = set NULL, rotation = revoke + mint again).
    calendar_token: Mapped[str | None] = mapped_column(
        String(64), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    overrides: Mapped[list["OnCallOverride"]] = relationship(
        back_populates="schedule", cascade="all, delete-orphan"
    )

    @property
    def has_calendar_token(self) -> bool:
        """Whether a public calendar feed token is currently minted.

        The token itself is only ever returned by the owner/admin
        mint endpoint (mint-or-return); schedule reads expose just
        this boolean so ordinary members cannot fetch the feed URL.
        """
        return bool(self.calendar_token)

    @property
    def participants(self) -> list[dict[str, Any]]:
        """Participants parsed from ``participants_json`` (V5.4).

        Defensive fallback to ``[]`` so hand-edited or legacy rows
        (NULL / empty / invalid JSON) render as "nobody on call" instead
        of breaking the schedule views.
        """
        if not self.participants_json:
            return []
        try:
            parsed = json.loads(self.participants_json)
        except ValueError:
            return []
        if not isinstance(parsed, list):
            return []
        return [item for item in parsed if isinstance(item, dict)]

    @participants.setter
    def participants(self, value: list[dict[str, Any]]) -> None:
        self.participants_json = json.dumps(list(value))


class OnCallOverride(Base):
    """Ad-hoc responder swap covering a time window (V5.4).

    While ``starts_at <= now < ends_at``, the override's responder takes
    precedence over the rotation slot computation. Deleting the schedule
    cascades (ORM-level, so it works on SQLite too; the FK carries
    ``ondelete="CASCADE"`` for PostgreSQL).
    """

    __tablename__ = "oncall_overrides"

    id: Mapped[int] = mapped_column(primary_key=True)
    schedule_id: Mapped[int] = mapped_column(
        ForeignKey("oncall_schedules.id", ondelete="CASCADE"), index=True
    )
    responder_name: Mapped[str] = mapped_column(String(120))
    responder_email: Mapped[str] = mapped_column(String(255))
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reason: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    schedule: Mapped["OnCallSchedule"] = relationship(back_populates="overrides")


class AlertSilence(Base):
    """Time-bounded alert silence / notification suppression (V6.1).

    While ``is_active`` and ``starts_at <= now <= ends_at`` (inclusive, the
    maintenance-window convention), the silence suppresses incident alert
    dispatch — alert channels and status-page subscribers. Matching:
    NULL ``monitor_id`` is org-wide (a set value matches only that
    monitor); NULL ``match_severity`` covers every severity (a set value
    matches only that one). ``suppressed_count`` tallies the alerts this
    silence has dropped so far.
    """

    __tablename__ = "alert_silences"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # NULL = org-wide scope (every monitor); set = that monitor only.
    monitor_id: Mapped[int | None] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), nullable=True, index=True
    )
    # NULL = any severity; otherwise one of critical | major | minor.
    match_severity: Mapped[str | None] = mapped_column(String(20), nullable=True)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    suppressed_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class MonitorGroup(Base):
    """Named, colored group for organizing an org's monitors (V6.2).

    Monitors reference a group through ``monitors.group_id`` (SET NULL on
    delete — dropping a group ungroups its monitors, it never deletes
    them). ``slug`` is a URL-safe, per-org-unique handle (enforced by the
    ``uq_monitor_groups_org_slug`` constraint — migration 0059 — and the
    API layer 409s on collision); ``color`` is a hex color used by the
    dashboard.
    """

    __tablename__ = "monitor_groups"
    __table_args__ = (
        UniqueConstraint("org_id", "slug", name="uq_monitor_groups_org_slug"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    color: Mapped[str] = mapped_column(
        String(32), default="#3b82f6", server_default="#3b82f6"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class CustomDashboard(Base):
    """User-built dashboard definition (V6.4).

    ``widgets_json`` holds an ordered JSON array of widget specs (each a
    dict with at least a ``type`` key); the ``widgets`` property parses it
    defensively. ``share_token`` is a unique, unguessable handle that —
    together with ``is_public`` — exposes a read-only public view of the
    dashboard at ``/api/v1/public/dashboards/{share_token}``.
    """

    __tablename__ = "custom_dashboards"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Ordered JSON array of widget spec dicts; '[]' when empty.
    widgets_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]")
    is_public: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    share_token: Mapped[str] = mapped_column(String(64), unique=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def widgets(self) -> list[dict[str, Any]]:
        """Parsed widget specs; malformed or non-list JSON reads as empty."""
        try:
            parsed = json.loads(self.widgets_json)
        except (TypeError, ValueError):
            return []
        if not isinstance(parsed, list):
            return []
        return [w for w in parsed if isinstance(w, dict)]

    @widgets.setter
    def widgets(self, value: list[dict[str, Any]]) -> None:
        self.widgets_json = json.dumps(list(value))


class Runbook(Base):
    """Reusable incident response runbook (V7.1).

    ``steps_json`` holds an ordered JSON array of checklist step dicts
    (``{"title": ..., "description": ...}``); the ``steps`` property parses
    it defensively. ``trigger_monitor_id`` together with ``auto_attach``
    starts a run automatically when a manual incident is opened for that
    monitor.
    """

    __tablename__ = "runbooks"
    __table_args__ = (
        UniqueConstraint("org_id", "slug", name="uq_runbooks_org_slug"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # URL-safe handle, unique within the org (enforced by the
    # ``uq_runbooks_org_slug`` constraint — migration 0059 — and the API
    # layer 409s on collision; same convention as monitor groups V6.2).
    slug: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Ordered JSON array of step dicts; '[]' when empty.
    steps_json: Mapped[str] = mapped_column(Text, default="[]", server_default="[]")
    # When set with auto_attach, opening a manual incident for this monitor
    # starts a run. SET NULL — deleting a monitor keeps the runbook, it
    # just clears the trigger.
    trigger_monitor_id: Mapped[int | None] = mapped_column(
        ForeignKey("monitors.id", ondelete="SET NULL"), nullable=True, index=True
    )
    auto_attach: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0")
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    @property
    def steps(self) -> list[dict[str, Any]]:
        """Parsed checklist steps; malformed or non-list JSON reads as empty."""
        try:
            parsed = json.loads(self.steps_json)
        except (TypeError, ValueError):
            return []
        if not isinstance(parsed, list):
            return []
        return [s for s in parsed if isinstance(s, dict)]

    @steps.setter
    def steps(self, value: list[dict[str, Any]]) -> None:
        self.steps_json = json.dumps(list(value))


class IncidentRunbookRun(Base):
    """One runbook execution attached to an incident (V7.1).

    ``completed_steps_json`` holds the JSON array of completed step indices
    (into the runbook's current ``steps``); ``status`` is ``in_progress``
    until every step is checked off (auto-completed by the router) or the
    run is explicitly completed / abandoned.

    At most one run may exist per ``(incident_id, runbook_id)``: the attach
    endpoint's "409 if already attached" promise, enforced at the database
    layer by the ``uq_incident_runbook_runs_pair`` constraint (migration
    0065) so a concurrent attach cannot slip a second in-progress run past
    the check-then-act guard (#170). The constraint is deliberately PLAIN,
    not partial like #169's invite index: the 409 guard counts runs of ANY
    status — a completed or abandoned run still blocks re-attach (there is
    no detach flow) — so no legitimate second row exists for a pair and a
    plain constraint matches the application invariant exactly.
    """

    __tablename__ = "incident_runbook_runs"
    __table_args__ = (
        # #170: one run per (incident, runbook), any status. Migration 0065
        # dedupes pre-fix duplicate rows (merging completed steps into the
        # keeper) before adding this constraint; the attach endpoint's
        # IntegrityError fallback translates a race loss into the same 409
        # the sequential guard returns.
        UniqueConstraint("incident_id", "runbook_id", name="uq_incident_runbook_runs_pair"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    runbook_id: Mapped[int] = mapped_column(
        ForeignKey("runbooks.id", ondelete="CASCADE"), index=True
    )
    # JSON array of completed step indices; '[]' when nothing is done yet.
    completed_steps_json: Mapped[str] = mapped_column(
        Text, default="[]", server_default="[]"
    )
    status: Mapped[str] = mapped_column(
        String(20), default="in_progress", server_default="in_progress"
    )  # in_progress | completed | abandoned
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    @property
    def completed_steps(self) -> list[int]:
        """Parsed completed step indices, deduped and sorted; malformed
        JSON (or non-int entries) reads as empty."""
        try:
            parsed = json.loads(self.completed_steps_json)
        except (TypeError, ValueError):
            return []
        if not isinstance(parsed, list):
            return []
        return sorted({i for i in parsed if isinstance(i, int)})

    @completed_steps.setter
    def completed_steps(self, value: list[int]) -> None:
        self.completed_steps_json = json.dumps(sorted({int(i) for i in value}))


class Service(Base):
    """Catalog entry for a logical service (V7.2).

    ``tier`` is ``tier1``/``tier2``/``tier3`` (default ``tier2``) — a plain
    string column so it needs no DDL to evolve. ``slug`` is unique within
    the org (enforced by the ``uq_services_org_slug`` constraint —
    migration 0059 — and the API layer 409s on collision; same convention
    as monitor groups V6.2 and runbooks V7.1).
    """

    __tablename__ = "services"
    __table_args__ = (
        UniqueConstraint("org_id", "slug", name="uq_services_org_slug"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(120))
    tier: Mapped[str] = mapped_column(
        String(20), default="tier2", server_default="tier2"
    )  # tier1 | tier2 | tier3
    owner_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    repo_url: Mapped[str | None] = mapped_column(String(2048), nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ServiceMonitor(Base):
    """Link between a service and one of its monitors (V7.2).

    A service's computed health is the worst ``last_status`` among its
    *active* linked monitors (``down`` > ``degraded`` > ``up``; no signal
    at all reads as ``unknown``).

    One row per (service, monitor) pair — enforced by the
    ``uq_service_monitors_pair`` constraint (migration 0060). The link
    handler's duplicate probe is check-then-act (#153), so the constraint
    is the real gate: two concurrent POSTs for the same pair collide here
    and the handler translates the loser into the documented 409.
    """

    __tablename__ = "service_monitors"
    __table_args__ = (
        UniqueConstraint(
            "service_id", "monitor_id", name="uq_service_monitors_pair"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), index=True
    )
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )


class ServiceDependency(Base):
    """Directed dependency edge (V7.2): ``service_id`` depends on
    ``depends_on_service_id``.

    ``relationship_type`` is ``hard`` or ``soft``. Cycles are prevented at
    the API layer (the graph endpoint walks these edges for impact).

    One row per (service, depends_on_service) pair — enforced by the
    ``uq_service_dependencies_pair`` constraint (migration 0060). The edge
    handler's duplicate probe is check-then-act (#153), so the constraint
    is the real gate for duplicate creates (translated into the documented
    409); opposite-edge creates (A→B and B→A) are distinct pairs the
    constraint cannot see, so the handler additionally serializes them with
    a row lock on both endpoint services plus a post-flush cycle re-check.
    """

    __tablename__ = "service_dependencies"
    __table_args__ = (
        UniqueConstraint(
            "service_id",
            "depends_on_service_id",
            name="uq_service_dependencies_pair",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), index=True
    )
    depends_on_service_id: Mapped[int] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), index=True
    )
    relationship_type: Mapped[str] = mapped_column(
        String(20), default="hard", server_default="hard"
    )  # hard | soft


class IncidentRole(Base):
    """Incident role assignment (V7.3): who is doing what during an incident.

    ``role`` is ``commander`` / ``comms`` / ``scribe`` / ``responder`` —
    one row per (incident, role); the same user may hold several roles.
    Rows die with their incident (mirrors the DB-level ON DELETE CASCADE —
    matters for SQLite tests, which don't enforce FKs).

    One row per (incident, role) is enforced by the ``uq_incident_roles_pair``
    constraint (migration 0061). The assign handler's duplicate probe is
    check-then-act (#154), so the constraint is the real gate: two concurrent
    POSTs for the same role collide here and the handler translates the loser
    into the documented 409.
    """

    __tablename__ = "incident_roles"
    __table_args__ = (
        UniqueConstraint("incident_id", "role", name="uq_incident_roles_pair"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    role: Mapped[str] = mapped_column(String(20))  # commander | comms | scribe | responder
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class SlaPolicy(Base):
    """Org-scoped incident response-time targets per severity (V7.3).

    One policy per severity per org — enforced by the ``uq_sla_policies_pair``
    constraint (migration 0061), not merely by the API layer's duplicate
    probe: that probe is check-then-act (#154), so two concurrent POSTs for
    the same severity collide on the constraint and the handler translates
    the loser into the documented 409. (The old docstring claimed the API
    layer enforced this, which is exactly the claim the race falsified.)

    The metrics endpoint joins these against incident timestamps to compute
    the SLA compliance rate by severity; defaults are 15 min to ack and
    120 min to resolve.
    """

    __tablename__ = "sla_policies"
    __table_args__ = (
        UniqueConstraint("org_id", "severity", name="uq_sla_policies_pair"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    severity: Mapped[str] = mapped_column(String(20))  # critical | major | minor
    ack_target_minutes: Mapped[int] = mapped_column(
        Integer, default=15, server_default="15"
    )
    resolve_target_minutes: Mapped[int] = mapped_column(
        Integer, default=120, server_default="120"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ScheduledReport(Base):
    """Recurring executive report definition (V7.4).

    ``cadence`` is ``daily`` / ``weekly`` / ``monthly`` and ``report_type``
    is ``uptime_summary`` / ``slo_compliance`` / ``incident_digest``.
    ``recipients_json`` holds a JSON array of email addresses. Runs die
    with the report (mirrors the DB-level ON DELETE CASCADE — matters for
    SQLite tests, which don't enforce FKs).
    """

    __tablename__ = "scheduled_reports"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    cadence: Mapped[str] = mapped_column(String(20))  # daily | weekly | monthly
    report_type: Mapped[str] = mapped_column(
        String(30)
    )  # uptime_summary | slo_compliance | incident_digest
    recipients_json: Mapped[str] = mapped_column(
        Text, default="[]", server_default="[]"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    last_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    runs: Mapped[list["ReportRun"]] = relationship(
        back_populates="report", cascade="all, delete-orphan"
    )

    @property
    def recipients(self) -> list[str]:
        return json.loads(self.recipients_json)


class ReportRun(Base):
    """One generated digest for a scheduled report (V7.4).

    Covers ``[period_start, period_end)`` — the trailing window implied by
    the report's cadence at run time. ``summary_json`` holds the rendered
    digest payload as JSON text.
    """

    __tablename__ = "report_runs"
    __table_args__ = (
        # Retention purge candidate scan (migration 0072).
        Index("ix_report_runs_report_created", "report_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    report_id: Mapped[int] = mapped_column(
        ForeignKey("scheduled_reports.id", ondelete="CASCADE"), index=True
    )
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    summary_json: Mapped[str] = mapped_column(
        Text, default="{}", server_default="{}"
    )
    status: Mapped[str] = mapped_column(
        String(20), default="completed", server_default="completed"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    report: Mapped["ScheduledReport"] = relationship(back_populates="runs")


class AnomalyRule(Base):
    """Statistical baseline rule for one monitor (V8.1).

    Evaluations compare an observed value (or the monitor's latest check
    latency) against the mean/stddev of ``check_results`` inside the
    trailing ``baseline_window_hours`` window; an anomaly event is raised
    when ``abs(z_score) >= z_score_threshold``. ``metric`` is currently
    ``latency_ms`` — the column is a plain string so more metrics can be
    added without DDL. Events die with the rule (mirrors the DB-level ON
    DELETE CASCADE — matters for SQLite tests, which don't enforce FKs).
    """

    __tablename__ = "anomaly_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    metric: Mapped[str] = mapped_column(
        String(30), default="latency_ms", server_default="latency_ms"
    )
    z_score_threshold: Mapped[float] = mapped_column(
        Float, default=3.0, server_default="3.0"
    )
    baseline_window_hours: Mapped[int] = mapped_column(
        Integer, default=24, server_default="24"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    events: Mapped[list["AnomalyEvent"]] = relationship(
        back_populates="rule", cascade="all, delete-orphan"
    )


class AnomalyEvent(Base):
    """One detected anomaly for a rule (V8.1).

    Stores the observed value plus the baseline statistics it was
    compared against, so the event stays interpretable even after the
    rule or the check history changes. ``status`` is ``open`` or
    ``acknowledged``.
    """

    __tablename__ = "anomaly_events"
    __table_args__ = (
        # Retention purge candidate scan (migration 0072).
        Index(
            "ix_anomaly_events_org_status_detected",
            "org_id",
            "status",
            "detected_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    rule_id: Mapped[int] = mapped_column(
        ForeignKey("anomaly_rules.id", ondelete="CASCADE"), index=True
    )
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    observed_value: Mapped[float] = mapped_column(Float)
    baseline_mean: Mapped[float] = mapped_column(Float)
    baseline_stddev: Mapped[float] = mapped_column(Float)
    z_score: Mapped[float] = mapped_column(Float)
    status: Mapped[str] = mapped_column(
        String(20), default="open", server_default="open"
    )  # open | acknowledged
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    rule: Mapped["AnomalyRule"] = relationship(back_populates="events")


class ExternalDependency(Base):
    """A third-party provider the org tracks (V8.2).

    ``provider`` is a free-form string (aws, cloudflare, stripe, github,
    custom …) so new providers need no DDL. ``current_status`` is one of
    ``operational`` / ``degraded`` / ``outage`` / ``maintenance`` and is
    updated via the status endpoint, which records every transition in
    ``external_dependency_events``. Events die with the dependency
    (mirrors the DB-level ON DELETE CASCADE — matters for SQLite tests,
    which don't enforce FKs).
    """

    __tablename__ = "external_dependencies"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    provider: Mapped[str] = mapped_column(
        String(30), default="custom", server_default="custom"
    )
    status_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    current_status: Mapped[str] = mapped_column(
        String(20), default="operational", server_default="operational"
    )  # operational | degraded | outage | maintenance
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    events: Mapped[list["ExternalDependencyEvent"]] = relationship(
        back_populates="dependency", cascade="all, delete-orphan"
    )


class ExternalDependencyEvent(Base):
    """One status transition of an external dependency (V8.2).

    Stores both the previous and the new status so the history stays
    interpretable even if the dependency's current status changes again.
    """

    __tablename__ = "external_dependency_events"
    __table_args__ = (
        # Retention purge candidate scan (migration 0072).
        Index(
            "ix_external_dependency_events_dep_recorded",
            "dependency_id",
            "recorded_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    dependency_id: Mapped[int] = mapped_column(
        ForeignKey("external_dependencies.id", ondelete="CASCADE"), index=True
    )
    previous_status: Mapped[str] = mapped_column(String(20))
    new_status: Mapped[str] = mapped_column(String(20))
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    dependency: Mapped["ExternalDependency"] = relationship(back_populates="events")


class InboundIntegration(Base):
    """An inbound webhook endpoint the org hands to an alert source (V8.3).

    The unique ``ingest_token`` is the secret that forms the public
    ``POST /api/v1/ingest/{token}`` URL — no session auth. ``source_type``
    is a free-form label (grafana, sentry, pagerduty, generic …),
    ``default_severity`` is the fallback when a payload omits one, and
    ``auto_create_incident`` decides whether each alert also opens an
    incident. Events die with the integration (mirrors the DB-level ON
    DELETE CASCADE — matters for SQLite tests, which don't enforce FKs).
    """

    __tablename__ = "inbound_integrations"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    source_type: Mapped[str] = mapped_column(
        String(30), default="generic", server_default="generic"
    )
    ingest_token: Mapped[str] = mapped_column(String(64), unique=True)
    default_severity: Mapped[str] = mapped_column(
        String(20), default="warning", server_default="warning"
    )  # info | warning | critical
    auto_create_incident: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    events_received: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    events: Mapped[list["InboundEvent"]] = relationship(
        back_populates="integration", cascade="all, delete-orphan"
    )


class InboundEvent(Base):
    """One ingested inbound alert (V8.3).

    Stores the extracted title/severity/external_id plus the raw payload
    (truncated) and the incident the event created, if any. ``org_id`` is
    denormalized from the integration so events can be queried org-wide
    without a join.
    """

    __tablename__ = "inbound_events"
    __table_args__ = (
        # Retention purge candidate scan (migration 0072).
        Index("ix_inbound_events_org_received", "org_id", "received_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    integration_id: Mapped[int] = mapped_column(
        ForeignKey("inbound_integrations.id", ondelete="CASCADE"), index=True
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    external_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    title: Mapped[str] = mapped_column(String(255))
    severity: Mapped[str] = mapped_column(String(20))  # info | warning | critical
    payload_json: Mapped[str] = mapped_column(Text)
    incident_id: Mapped[int | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    integration: Mapped["InboundIntegration"] = relationship(back_populates="events")


class IncidentTemplate(Base):
    """Reusable incident declaration blueprint (V8.4).

    ``default_title``/``default_severity``/``default_message`` are what a
    quick-declare opens an incident with (the declare endpoint accepts
    per-call overrides); ``is_public`` decides whether the initial
    incident update is public. ``default_runbook_id`` — when set — is
    attached automatically (as an ``IncidentRunbookRun``) when an incident
    is declared from the template. ``slug`` is unique within the org
    (enforced by the ``uq_incident_templates_org_slug`` constraint —
    migration 0059 — and the API layer 409s on collision; same convention
    as runbooks in V7.1).
    """

    __tablename__ = "incident_templates"
    __table_args__ = (
        UniqueConstraint("org_id", "slug", name="uq_incident_templates_org_slug"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(120))
    default_title: Mapped[str] = mapped_column(String(255))
    default_severity: Mapped[str] = mapped_column(
        String(20), default="major", server_default="major"
    )  # critical | major | minor
    default_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    # SET NULL — deleting a runbook keeps the template, it just clears the
    # default. Mirrors Runbook.trigger_monitor_id.
    default_runbook_id: Mapped[int | None] = mapped_column(
        ForeignKey("runbooks.id", ondelete="SET NULL"), nullable=True, index=True
    )
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Deployment(Base):
    """A logged change event — deployment or release (V9.1).

    ``version``/``commit_sha`` identify what shipped, ``environment`` is a
    free-form label (production by default), and ``status`` is
    ``succeeded``/``failed``/``in_progress``/``rolled_back`` (validated in
    the schemas). ``service_id`` — when set — links the deployment to a
    catalog service (V7.2); deleting the service keeps the history and
    just clears the link (ON DELETE SET NULL). ``deployed_at`` is both
    the timeline ordering key and the anchor for incident correlation:
    ``GET /deployments/correlate/{incident_id}`` returns the deployments
    that landed within a window before an incident started.
    """

    __tablename__ = "deployments"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    # SET NULL — deleting a service keeps the deployment, it just clears
    # the link. Mirrors IncidentTemplate.default_runbook_id.
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    environment: Mapped[str] = mapped_column(
        String(50), default="production", server_default="production"
    )
    version: Mapped[str] = mapped_column(String(120))
    commit_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    deployed_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="succeeded", server_default="succeeded"
    )  # succeeded | failed | in_progress | rolled_back
    deployed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        server_default=func.now(),
    )


class TrackedCertificate(Base):
    """SSL/TLS certificate expiry inventory entry (V9.2).

    One row per hostname an org watches for TLS expiry. ``expires_at`` /
    ``issuer`` / ``subject`` hold the last observed snapshot (written by
    ``POST /certificates/{id}/record-check``), and ``status`` is derived
    there — ``expired`` when ``expires_at`` is past, ``expiring_soon``
    within ``warn_days_before`` days, else ``valid``. Never trusted from
    client input.
    """

    __tablename__ = "tracked_certificates"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    hostname: Mapped[str] = mapped_column(String(255))
    port: Mapped[int] = mapped_column(Integer, default=443, server_default="443")
    issuer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject: Mapped[str | None] = mapped_column(String(255), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    warn_days_before: Mapped[int] = mapped_column(
        Integer, default=30, server_default="30"
    )
    status: Mapped[str] = mapped_column(
        String(20), default="valid", server_default="valid"
    )  # valid | expiring_soon | expired
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RoutingRule(Base):
    """Notification routing rule (V9.3).

    One row per rule in an org's ordered routing table. A rule matches a
    candidate alert payload when it is active *and* every filter that is
    set is satisfied: ``match_severity`` (NULL = any severity) must equal
    the payload's severity, and ``match_tag`` (NULL = any tags) must be
    one of the payload's tags. Matching rules are reported in ``priority``
    ascending order (ties on id), which is the order they would fire in.
    """

    __tablename__ = "routing_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # Lower fires first.
    priority: Mapped[int] = mapped_column(
        Integer, default=100, server_default="100"
    )
    match_severity: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )
    match_tag: Mapped[str | None] = mapped_column(String(120), nullable=True)
    target_channel: Mapped[str] = mapped_column(
        String(40), default="email", server_default="email"
    )
    # Channel config as a JSON object: {"emails": [...]} for email,
    # {"webhook_url": ...} for a hook. The ``target_config`` property
    # parses/serializes it (same pattern as Monitor.tags / regions).
    target_config_json: Mapped[str] = mapped_column(
        Text, default="{}", server_default="{}"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def target_config(self) -> dict[str, Any]:
        """Channel config parsed from ``target_config_json`` (V9.3).

        Defensive fallback to ``{}`` so hand-edited or legacy rows
        (NULL / empty / invalid JSON / a JSON array) can never break a
        response.
        """
        if not self.target_config_json:
            return {}
        try:
            parsed = json.loads(self.target_config_json)
        except ValueError:
            return {}
        if not isinstance(parsed, dict):
            return {}
        return parsed

    @target_config.setter
    def target_config(self, value: dict[str, Any]) -> None:
        self.target_config_json = json.dumps(dict(value))


class OrgQuota(Base):
    """An org's informational metering limits (V9.4, #93).

    One row per org (``org_id`` is UNIQUE) — auto-provisioned with the
    metering defaults the first time ``GET /usage/summary`` reads it. The
    summary reports live counts against these limits; ``PATCH
    /usage/quotas`` (writer/admin) adjusts them.

    Issue #93: the plan tier and the monitor limit are *not* stored here.
    They live on the billing-owned ``Organization`` row (``plan`` /
    ``max_monitors`` — the columns monitor creation and config import
    enforce), and the summary derives them from there, so the displayed
    limits can never diverge from the enforced ones. This row's former
    ``plan_tier`` / ``max_monitors`` mirror was dropped in migration
    0054.
    """

    __tablename__ = "org_quotas"

    id: Mapped[int] = mapped_column(primary_key=True)
    # unique=True already creates a unique index — that doubles as the
    # lookup index, so no separate index=True here.
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), unique=True
    )
    max_members: Mapped[int] = mapped_column(
        Integer, default=20, server_default="20"
    )
    max_webhooks: Mapped[int] = mapped_column(
        Integer, default=25, server_default="25"
    )
    max_status_subscribers: Mapped[int] = mapped_column(
        Integer, default=500, server_default="500"
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        onupdate=func.now(),
    )


class OrgRetentionSettings(Base):
    """Per-org data-retention windows (feature/data-retention).

    One row per org (``org_id`` is UNIQUE) — auto-provisioned all-NULL
    the first time ``GET``/``PATCH /retention/settings`` reads it,
    mirroring ``OrgQuota`` provisioning. A NULL window inherits the
    global ``RETENTION_*_DAYS`` default, so changing a global default
    later affects every org that never customized. Retention is tenant
    policy, not metering, so it lives here and not on ``OrgQuota`` or
    the billing-owned ``Organization`` row (plan/``max_monitors``).
    ``last_purged_at`` is stamped by the worker purge job.
    """

    __tablename__ = "org_retention_settings"

    id: Mapped[int] = mapped_column(primary_key=True)
    # unique=True already creates a unique index — that doubles as the
    # lookup index, so no separate index=True here.
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), unique=True
    )
    check_results_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    synthetic_runs_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    webhook_deliveries_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notification_deliveries_days: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    subscriber_notifications_days: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    anomaly_events_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    audit_logs_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    report_runs_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inbound_events_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    external_dependency_events_days: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    remediation_runs_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    agent_investigations_days: Mapped[int | None] = mapped_column(
        Integer, nullable=True
    )
    monitor_revisions_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_purged_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=func.now(),
        server_default=func.now(),
        onupdate=func.now(),
    )


class ChaosDrill(Base):
    """A chaos / GameDay drill — fault injection exercise (V10.1).

    One row per planned (or run) resilience exercise. ``drill_type`` is
    the injected fault class (failover / latency / error_injection /
    resource_exhaustion / network_partition / dependency_failure —
    validated in the schemas), ``hypothesis`` records what the drill is
    meant to prove, and ``service_id`` — when set — links the drill to a
    catalog service (V7.2); deleting the service keeps the history and
    just clears the link (ON DELETE SET NULL). The lifecycle is
    ``planned`` → ``running`` (``POST /{id}/start`` stamps
    ``started_at``) → ``completed`` (``POST /{id}/complete`` stamps
    ``ended_at`` and records the ``passed`` verdict and
    ``outcome_notes``); ``passed`` stays NULL until the drill completes.
    """

    __tablename__ = "chaos_drills"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # SET NULL — deleting a service keeps the drill history, it just
    # clears the link. Mirrors Deployment.service_id.
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("services.id", ondelete="SET NULL"), nullable=True
    )
    drill_type: Mapped[str] = mapped_column(
        String(20), default="failover", server_default="failover"
    )
    # failover | latency | error_injection | resource_exhaustion |
    # network_partition | dependency_failure
    hypothesis: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default="planned", server_default="planned"
    )  # planned | running | completed
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    outcome_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Verdict recorded at completion — null until the drill completes.
    passed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ConfigSnapshot(Base):
    """A config-as-code snapshot — one applied JSON import (V10.2).

    Rows are written by ``POST /config/import`` only on a real apply
    (``dry_run`` previews record nothing): ``payload_json`` holds the
    applied document (version + monitors + slos, re-importable as-is),
    ``monitors_count`` / ``slos_count`` the payload sizes, and
    ``created_by_id`` the user who applied it (SET NULL — deleting the
    user keeps the history, it just clears the attribution). Snapshots
    are append-only history; deleting the org deletes them (CASCADE).
    """

    __tablename__ = "config_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # json | (future formats — yaml, terraform, ... — get a new value)
    format: Mapped[str] = mapped_column(
        String(20), default="json", server_default="json"
    )
    # The applied document (version + monitors + slos) as JSON text.
    payload_json: Mapped[str] = mapped_column(Text)
    monitors_count: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    slos_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class ServiceCostProfile(Base):
    """What downtime costs this org — one cost profile (V10.3).

    ``cost_per_minute_usd`` prices each minute of incident downtime,
    ``sla_penalty_per_hour_usd`` adds an SLA penalty per downtime hour
    (0 by default — no penalty unless configured), and
    ``affected_users_estimate`` records the blast radius. ``service_id``
    is optional: a profile linked to a service prices incidents on that
    service's monitors, while an org-wide profile (``service_id`` NULL)
    is the fallback for everything else. Rows die with their org
    (CASCADE); deleting a service deletes its profiles too (mirrors the
    DB-level ON DELETE CASCADE — matters for SQLite tests, which don't
    enforce FKs).
    """

    __tablename__ = "service_cost_profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    service_id: Mapped[int | None] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(120))
    cost_per_minute_usd: Mapped[float] = mapped_column(
        Float, default=100.0, server_default="100.0"
    )
    sla_penalty_per_hour_usd: Mapped[float] = mapped_column(
        Float, default=0.0, server_default="0.0"
    )
    affected_users_estimate: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class SavedSearch(Base):
    """A named, personal saved search query (V10.4).

    ``entity_types_json`` holds the selected entity types as a JSON
    array of strings; the ``entity_types`` property parses/serializes
    it (same pattern as Monitor.tags / regions_json). Rows are scoped
    to an org *and* the user who saved them — saved queries are
    personal, so they die with either parent (CASCADE, mirroring
    ``memberships.user_id``).
    """

    __tablename__ = "saved_searches"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    query: Mapped[str] = mapped_column(String(500))
    # JSON array of entity-type strings; defaults to the four
    # browseable types (deployments excluded — same default as the
    # migration's server_default).
    entity_types_json: Mapped[str] = mapped_column(
        Text,
        default='["monitors","incidents","services","runbooks"]',
        server_default='["monitors","incidents","services","runbooks"]',
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def entity_types(self) -> list[str]:
        """Selected entity types parsed from ``entity_types_json``.

        Defensive fallback to ``[]`` so hand-edited or legacy rows
        (NULL / empty / invalid JSON) can never break a response.
        """
        if not self.entity_types_json:
            return []
        try:
            parsed = json.loads(self.entity_types_json)
        except ValueError:
            return []
        if not isinstance(parsed, list):
            return []
        return [str(t) for t in parsed]

    @entity_types.setter
    def entity_types(self, value: list[str]) -> None:
        self.entity_types_json = json.dumps(list(value))


class MonitorRevision(Base):
    """One point in a monitor's configuration history (V11.1).

    Written by the monitors API on every create, effective update and
    restore. ``version`` is the 1-based revision number within the
    monitor (1 = the initial create); ``snapshot_json`` holds the
    monitor's configurable fields as a JSON object — the ``snapshot``
    property parses it (same pattern as Monitor.tags / regions_json).
    ``changed_by_id`` attributes the change to a user (SET NULL —
    deleting the user keeps the history, it just clears the
    attribution); writes via API keys leave it NULL. Rows die with
    their monitor (CASCADE) and their org (CASCADE).

    At most one row may exist per ``(monitor_id, version)``:
    ``record_revision`` computes the next version with an unlocked
    ``max(version)`` read-then-write, so two concurrent PATCH/restore
    calls can both read the same maximum and both stage the same
    version. The ``uq_monitor_revisions_monitor_version`` constraint
    (migration 0066) is the backstop that rejects the loser instead of
    letting the audit trail carry one version twice, and lets a
    ``(monitor_id, version)`` lookup — the one ``/revisions/diff`` uses
    — resolve to exactly one snapshot instead of whichever the planner
    returns first (#186). The constraint is unique PER MONITOR, never
    globally on ``version``: a second monitor legitimately starts again
    at version 1.
    """

    __tablename__ = "monitor_revisions"
    __table_args__ = (
        # #186: one revision per (monitor, version). Migration 0066
        # dedupes pre-existing duplicates (keeping the highest id per
        # pair) and drops the former non-unique
        # ``ix_monitor_revisions_monitor_version`` index, whose columns
        # the unique index below now covers exactly.
        UniqueConstraint(
            "monitor_id", "version", name="uq_monitor_revisions_monitor_version"
        ),
        # Retention purge candidate scan (migration 0072).
        Index("ix_monitor_revisions_monitor_created", "monitor_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    monitor_id: Mapped[int] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    # The monitor config at this point in time, as JSON text (column
    # name "snapshot" per the migration; attribute keeps the _json
    # suffix convention).
    snapshot_json: Mapped[str] = mapped_column("snapshot", Text)
    changed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    change_summary: Mapped[str] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def snapshot(self) -> dict[str, Any]:
        """Config snapshot parsed from ``snapshot_json``.

        Defensive fallback to ``{}`` so hand-edited or corrupt rows
        can never break a response (restore validates separately and
        rejects bad snapshots with a 400).
        """
        if not self.snapshot_json:
            return {}
        try:
            parsed = json.loads(self.snapshot_json)
        except ValueError:
            return {}
        if not isinstance(parsed, dict):
            return {}
        return parsed


class IncidentCluster(Base):
    """Recurring-incident pattern (V11.2).

    One row per (org, fingerprint): every incident whose fingerprint
    matches — same monitor/heartbeat target plus the same normalized
    title tokens (computed in ``app/core/recurrence.py`` at creation
    time) — increments ``occurrence_count`` and advances ``last_seen``;
    ``first_seen`` keeps the first sighting. ``title`` is the label of
    the first occurrence. The unique constraint on
    ``(org_id, fingerprint)`` is the upsert guard: the cluster insert
    runs under a SAVEPOINT (see ``record_incident_recurrence``), which
    catches the ``IntegrityError`` a concurrent same-fingerprint creator
    raises and increments the winner's row instead — so the race
    upserts rather than rolling the caller's whole transaction (and the
    incident) back. Rows die with their org (CASCADE). Incidents
    themselves keep a nullable ``fingerprint`` column pointing back at
    the pattern.
    """

    __tablename__ = "incident_clusters"
    __table_args__ = (
        UniqueConstraint(
            "org_id", "fingerprint", name="uq_incident_clusters_org_fingerprint"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    fingerprint: Mapped[str] = mapped_column(String(64))
    # Title of the first occurrence — display label for the cluster.
    title: Mapped[str] = mapped_column(String(255))
    occurrence_count: Mapped[int] = mapped_column(
        Integer, default=1, server_default="1"
    )
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class RemediationAction(Base):
    """Org-scoped auto-remediation action (V12.1).

    When an incident opens, the worker executes every enabled action of
    the incident's org whose ``monitor_id`` is NULL (org-wide) or matches
    the incident's monitor. ``trigger`` / ``action_type`` are string
    columns with a single supported value each today (``incident_opened``
    / ``webhook``) so future values need no DDL. ``headers_json`` holds a
    JSON object of string headers (the ``headers`` property parses it —
    same pattern as Monitor.tags). ``body_template`` supports the
    ``{{monitor.name}}`` and ``{{incident.id}}`` placeholders, rendered
    at fire time (``app/core/remediation.py``). ``cooldown_seconds``
    throttles repeat fires; a blocked fire is recorded as a ``skipped``
    run. Deleting a monitor CASCADEs its actions — a scoped action never
    silently broadens to the whole org.
    """

    __tablename__ = "remediation_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(120))
    # NULL => org-wide; a set monitor scopes the action to that monitor.
    monitor_id: Mapped[int | None] = mapped_column(
        ForeignKey("monitors.id", ondelete="CASCADE"), nullable=True, index=True
    )
    trigger: Mapped[str] = mapped_column(
        String(40), default="incident_opened", server_default="incident_opened"
    )
    action_type: Mapped[str] = mapped_column(
        String(20), default="webhook", server_default="webhook"
    )
    url: Mapped[str] = mapped_column(String(2048))
    method: Mapped[str] = mapped_column(
        String(10), default="POST", server_default="POST"
    )
    # JSON object of string headers; the ``headers`` property
    # parses/serializes it (same pattern as Monitor.tags).
    headers_json: Mapped[str | None] = mapped_column("headers", Text, nullable=True)
    body_template: Mapped[str | None] = mapped_column(Text, nullable=True)
    cooldown_seconds: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    @property
    def headers(self) -> dict[str, str]:
        """Custom request headers parsed from the ``headers`` JSON column.

        Defensive fallback to ``{}`` so hand-edited or corrupt rows can
        never break a worker cycle.
        """
        if not self.headers_json:
            return {}
        try:
            parsed = json.loads(self.headers_json)
        except ValueError:
            return {}
        if not isinstance(parsed, dict):
            return {}
        return {str(k): str(v) for k, v in parsed.items()}

    @headers.setter
    def headers(self, value: dict[str, str] | None) -> None:
        self.headers_json = (
            json.dumps({str(k): str(v) for k, v in value.items()})
            if value is not None
            else None
        )


class RemediationRun(Base):
    """One execution attempt of a remediation action (V12.1).

    ``status`` is pending (an attempt reserved before its outbound call
    is sent — issue #164), success (2xx response), failed (non-2xx or
    transport error — ``response_code`` stays null on transport errors
    and the exception summary lands in ``error``) or skipped (blocked by
    the action's cooldown, or by another attempt of the same action
    already in flight — no HTTP call was made). ``incident_id`` is SET
    NULL at the DB level so the run log survives incident deletion;
    rows die with their action (CASCADE).
    """

    __tablename__ = "remediation_runs"
    __table_args__ = (
        # Issue #164: the DB-level backstop the check-then-fire cooldown
        # lacked. ``_apply_action`` used to persist its run row only AFTER
        # the outbound HTTP call, so two monitors of one org failing in the
        # same worker cycle both passed the cooldown check and both fired
        # (the second fire was not even recorded as skipped). The
        # reserve-before-send path commits a ``pending`` row first; this
        # partial unique index admits only one per action, so the loser of
        # a same-instant reserve race gets IntegrityError and is recorded
        # as a skip. Rows left behind by a fire that died mid-flight are
        # expired by TTL in ``_expire_stale_reservations``. Migration 0062
        # creates the index (no dedupe needed — pending rows cannot
        # predate the fix).
        Index(
            "uq_remediation_runs_one_pending_per_action",
            "action_id",
            unique=True,
            sqlite_where=text("status = 'pending'"),
            postgresql_where=text("status = 'pending'"),
        ),
        # Retention purge candidate scan (migration 0072).
        Index(
            "ix_remediation_runs_action_status_created",
            "action_id",
            "status",
            "created_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    action_id: Mapped[int] = mapped_column(
        ForeignKey("remediation_actions.id", ondelete="CASCADE"), index=True
    )
    # NULL for manual test fires and for incidents deleted since.
    incident_id: Mapped[int | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    status: Mapped[str] = mapped_column(String(20))  # pending | success | failed | skipped
    response_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


# --- V12.4: structured action items ------------------------------------------------


class ActionItem(Base):
    """Follow-up task tracked per organization (V12.4).

    Optionally linked to an incident and/or a postmortem and assignable
    to an org member. All three links are SET NULL at the DB level so an
    item survives the deletion of its source rows (or of the assignee);
    ``org_id`` CASCADEs. The API stamps ``completed_at`` when ``status``
    flips to ``done`` and clears it when an item is reopened — the column
    is never set from a request body. ``due_date`` is a calendar date
    (no time component); an item is overdue when its due date is before
    today and its status is not ``done``.
    """

    __tablename__ = "action_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    # NULL for standalone items and for incidents deleted since.
    incident_id: Mapped[int | None] = mapped_column(
        ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    postmortem_id: Mapped[int | None] = mapped_column(
        ForeignKey("postmortems.id", ondelete="SET NULL"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    priority: Mapped[str] = mapped_column(
        String(20), default="medium", server_default="medium"
    )  # low | medium | high
    status: Mapped[str] = mapped_column(
        String(20), default="open", server_default="open"
    )  # open | in_progress | done
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class AgentInvestigation(Base):
    """One bounded agentic triage run against a single incident (V17).

    The agent is **human-in-the-loop and read-only**: it never mutates
    production state itself. A run collects org-scoped telemetry through a
    fixed sequence of tool steps (:class:`AgentInvestigationStep`),
    synthesizes a root-cause hypothesis, and *proposes* follow-up actions
    (:class:`AgentProposedAction`) that an ``owner``/``admin`` must approve
    before anything is written. See ``app/core/agent_triage.py``.

    ``provider`` records which synthesizer produced the conclusion:
    ``deterministic`` (the zero-config heuristic engine, always available)
    or ``llm`` (an operator-configured OpenAI-compatible endpoint). When an
    LLM run fails — SSRF block, timeout, HTTP error, unparseable reply —
    the run falls back to deterministic synthesis and stamps
    ``fallback_reason`` with a *sanitized* explanation, so a degraded
    configuration is visible instead of silent. ``AGENT_LLM_API_KEY`` is
    never stored on this row, never logged, and never returned.

    ``org_id`` and ``incident_id`` are both denormalised onto the row (and
    onto both child tables) so every read can be scoped by the caller's
    org in a single indexed predicate — the multi-tenant invariant
    (``.claude/rules/security-and-tenancy.md``) is enforced at the query,
    not by joining through the incident.
    """

    __tablename__ = "agent_investigations"
    __table_args__ = (
        # The dashboard's primary access path is "investigations for this
        # incident, newest first" within one org; the composite index covers
        # the org + incident filter and the created_at ordering together so
        # the list endpoint never sorts a scanned set.
        Index("ix_agent_investigations_org_incident", "org_id", "incident_id", "created_at"),
        # Retention purge candidate scan (migration 0072).
        Index(
            "ix_agent_investigations_org_status_started",
            "org_id",
            "status",
            "started_at",
            "id",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    incident_id: Mapped[int] = mapped_column(
        ForeignKey("incidents.id", ondelete="CASCADE"), index=True
    )
    # NULL for API-key principals: the synthetic key user has no id (issue
    # #64), so a run triggered by a write-scoped key is attributed to the
    # org rather than impersonating a human. Mirrors AuditLog.actor_user_id.
    triggered_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(
        String(32), default="completed", server_default="completed"
    )  # running | completed | failed
    provider: Mapped[str] = mapped_column(
        String(32), default="deterministic", server_default="deterministic"
    )  # deterministic | llm
    model_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # Sanitized reason an LLM run fell back to deterministic synthesis.
    # Never carries the API key, the request body, or a raw exception
    # string that could embed the configured destination URL.
    fallback_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    root_cause_hypothesis: Mapped[str] = mapped_column(
        Text, default="", server_default=""
    )
    # 0-100, clamped by the synthesizer. Not a percentage of anything
    # measurable — it is the engine's stated confidence in the hypothesis,
    # surfaced so a reviewer can weigh it.
    confidence_score: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    steps: Mapped[list["AgentInvestigationStep"]] = relationship(
        back_populates="investigation",
        cascade="all, delete-orphan",
        order_by="AgentInvestigationStep.step_order",
    )
    proposed_actions: Mapped[list["AgentProposedAction"]] = relationship(
        back_populates="investigation",
        cascade="all, delete-orphan",
        order_by="AgentProposedAction.id",
    )


class AgentInvestigationStep(Base):
    """One tool step of an :class:`AgentInvestigation` — the audit trace.

    Persisted so an engineer can see *why* the agent reached its
    conclusion: which tool ran, what it concluded, how long it took, and
    whether it succeeded. ``status`` is ``completed``, ``skipped`` (the
    step's precondition was absent — e.g. a heartbeat incident has no
    monitor, so the check-inspection step has nothing to read) or
    ``failed`` (the tool raised; the run continues, because one broken
    telemetry source must not abort triage).

    ``evidence_json`` holds a **bounded, redacted** JSON object. Every
    value that could carry a credential or a destination URL is passed
    through ``app.core.redact`` before it is written — the step trace is
    readable by any org member, including ``member`` role, so it is a
    member-facing surface and is held to the same rule as a monitor's
    request headers (issue #70). ``duration_ms`` is measured per step so a
    slow tool is visible without inferring it from wall-clock timestamps.
    """

    __tablename__ = "agent_investigation_steps"

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("agent_investigations.id", ondelete="CASCADE"), index=True
    )
    # Denormalised from the parent so a step can be org-scoped in one
    # predicate without joining (and so a stray query cannot read another
    # org's trace by guessing an investigation id).
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    step_order: Mapped[int] = mapped_column(Integer)
    tool_name: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(
        String(32), default="completed", server_default="completed"
    )  # completed | skipped | failed
    summary: Mapped[str] = mapped_column(Text, default="", server_default="")
    # JSON-serialized bounded dict; redacted before persistence. '{}' when
    # the step produced no evidence.
    evidence_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    investigation: Mapped["AgentInvestigation"] = relationship(
        back_populates="steps"
    )

    @property
    def evidence(self) -> dict[str, Any]:
        """``evidence_json`` parsed into the read form (``{}`` when empty).

        Same defensive pattern as :attr:`Monitor.regions`: the step trace is
        a member-facing surface, so a hand-edited or truncated row degrades
        to an empty dict instead of raising inside a list response. A
        non-object JSON value (an array, a bare string) also degrades, since
        the writer only ever serializes a dict.
        """
        if not self.evidence_json:
            return {}
        try:
            parsed = json.loads(self.evidence_json)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}


class AgentProposedAction(Base):
    """A typed follow-up the agent *proposed*; nothing runs until approved.

    This table is the human-in-the-loop boundary. The agent writes only
    proposals here — it never creates an ``ActionItem``, posts an
    ``IncidentUpdate``, attaches a runbook, or acknowledges an incident on
    its own. ``owner``/``admin`` approve (which executes the mutation
    through ``app.core.agent_triage.execute_proposed_action``) or reject
    with an optional reason, and every decision is audited.

    ``action_type`` selects the executor: ``create_action_item``,
    ``post_incident_update``, ``attach_runbook`` or ``acknowledge_incident``.
    ``payload_json`` carries that action's parameters (e.g.
    ``{"runbook_id": 7}``).

    ``status`` is ``pending`` until decided, then ``approved`` (executed —
    ``executed_resource_id`` and ``execution_result`` record what happened)
    or ``rejected``. ``failed`` is reserved for an approval whose execution
    raised, so a broken proposal is distinguishable from one a human
    declined. Deciding an already-decided action is a 409 at the API layer;
    the status transition is claimed atomically so two concurrent approvals
    cannot both execute the same proposal (the #172 claim pattern).
    """

    __tablename__ = "agent_proposed_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    investigation_id: Mapped[int] = mapped_column(
        ForeignKey("agent_investigations.id", ondelete="CASCADE"), index=True
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    action_type: Mapped[str] = mapped_column(String(64))
    title: Mapped[str] = mapped_column(String(255))
    rationale: Mapped[str] = mapped_column(Text, default="", server_default="")
    # JSON-serialized action parameters. '{}' when the action needs none.
    payload_json: Mapped[str] = mapped_column(Text, default="{}", server_default="{}")
    status: Mapped[str] = mapped_column(
        String(32), default="pending", server_default="pending"
    )  # pending | approved | rejected | failed
    # NULL for API-key principals and for a decider whose user row was
    # deleted later (SET NULL keeps the decision row, unattributed).
    decided_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    decided_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Human-readable outcome of execution, or the reject reason. Sanitized:
    # it can quote an exception, so it never carries the LLM key or a raw
    # destination URL.
    execution_result: Mapped[str | None] = mapped_column(Text, nullable=True)
    # PK of the row the approved action created/modified (ActionItem id,
    # IncidentUpdate id, IncidentRunbookRun id, or the incident id for an
    # acknowledgement). NULL until approved.
    executed_resource_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    investigation: Mapped["AgentInvestigation"] = relationship(
        back_populates="proposed_actions"
    )

    @property
    def payload(self) -> dict[str, Any]:
        """``payload_json`` parsed into the read form (``{}`` when empty).

        Degrades like :attr:`AgentInvestigationStep.evidence`. The executor
        re-validates every parameter it reads from here against the live org
        rows rather than trusting this dict, so a corrupt payload surfaces as
        a rejected approval, not as a crash while rendering a list.
        """
        if not self.payload_json:
            return {}
        try:
            parsed = json.loads(self.payload_json)
        except ValueError:
            return {}
        return parsed if isinstance(parsed, dict) else {}


class OidcProvider(Base):
    """One per-org OIDC identity provider (authorization-code + PKCE).

    ``client_secret_encrypted`` is Fernet ciphertext (see
    ``app/core/oidc.py``) — the secret must be usable for the token
    exchange, so it cannot be hashed; it is returned exactly once, on
    create/rotation, and never on reads. ``slug`` is immutable after
    creation because authorize/callback URLs embed it.
    """

    __tablename__ = "oidc_providers"
    __table_args__ = (
        UniqueConstraint("org_id", "slug", name="uq_oidc_providers_org_slug"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    slug: Mapped[str] = mapped_column(String(64))
    display_name: Mapped[str] = mapped_column(String(120))
    issuer_url: Mapped[str] = mapped_column(String(2048))
    client_id: Mapped[str] = mapped_column(String(255))
    client_secret_encrypted: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default="1"
    )
    scopes: Mapped[str] = mapped_column(
        String(255), default="openid email profile", server_default="openid email profile"
    )
    discovery_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class UserOidcIdentity(Base):
    """A linked (user, provider) -> IdP subject binding.

    Created only via the explicit authenticated link step, never by the
    callback. ``email_at_link`` is audit/debug context only and is never
    used as a lookup key after linking.
    """

    __tablename__ = "user_oidc_identities"
    __table_args__ = (
        UniqueConstraint(
            "provider_id", "subject", name="uq_oidc_identities_provider_subject"
        ),
        UniqueConstraint(
            "user_id", "provider_id", name="uq_oidc_identities_user_provider"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("oidc_providers.id", ondelete="CASCADE"), index=True
    )
    issuer: Mapped[str] = mapped_column(String(2048))
    subject: Mapped[str] = mapped_column(String(255))
    email_at_link: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class OidcLoginFlow(Base):
    """Server-side state for one in-flight authorization-code flow.

    Only the SHA-256 digest of the ``state`` and ``nonce`` is stored; the
    PKCE verifier is Fernet-encrypted because it is usable. The row is
    spent atomically on first callback presentation.
    """

    __tablename__ = "oidc_login_flows"
    __table_args__ = (
        UniqueConstraint("state_hash", name="uq_oidc_login_flows_state_hash"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("oidc_providers.id", ondelete="CASCADE"), index=True
    )
    purpose: Mapped[str] = mapped_column(
        String(16), default="login", server_default="login"
    )
    state_hash: Mapped[str] = mapped_column(String(64))
    code_verifier_encrypted: Mapped[str] = mapped_column(Text)
    nonce_hash: Mapped[str] = mapped_column(String(64))
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    failed_attempts: Mapped[int] = mapped_column(
        Integer, default=0, server_default="0"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class OidcPendingLink(Base):
    """Single-use challenge for linking a verified IdP identity to an
    existing password account. Kept separate from login flows so link
    tokens cannot be confused with authorization states. Only the
    SHA-256 digest of the token is stored."""

    __tablename__ = "oidc_pending_links"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_oidc_pending_links_token_hash"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[int] = mapped_column(
        ForeignKey("oidc_providers.id", ondelete="CASCADE"), index=True
    )
    token_hash: Mapped[str] = mapped_column(String(64))
    subject: Mapped[str] = mapped_column(String(255))
    issuer: Mapped[str] = mapped_column(String(2048))
    email: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(120), default="")
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True
    )
    consumed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class OrgBilling(Base):
    """Billing-owned Stripe linkage for one organization (Phase 1).

    One row per org (``org_id`` UNIQUE). ``status`` mirrors Stripe's
    subscription status verbatim; ``plan_tier`` is the catalog plan last
    applied to the billing-owned ``Organization.plan`` /
    ``Organization.max_monitors`` by ``app.core.billing`` — tenants never
    write either. ``seat_limit`` / ``quantity`` are reserved for Phase 2
    per-seat pricing and stay NULL in Phase 1. ``last_event_created``
    is the monotonic guard against out-of-order subscription events.
    No Stripe secrets are ever stored here.
    """

    __tablename__ = "org_billing"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        unique=True,
        index=True,
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True, index=True
    )
    stripe_subscription_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True, unique=True, index=True
    )
    status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    price_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    plan_tier: Mapped[str | None] = mapped_column(String(20), nullable=True)
    current_period_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    trial_end: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancel_at_period_end: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default="0"
    )
    seat_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    quantity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_event_created: Mapped[int | None] = mapped_column(Integer, nullable=True)
    grace_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    grace_reminder_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    trial_reminder_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )


class StripeWebhookEvent(Base):
    """Idempotency ledger for verified Stripe webhook deliveries.

    A row is inserted (keyed by the UNIQUE ``stripe_event_id``) before any
    effect is applied; a re-delivery hits the constraint, rolls back, and
    is acknowledged without re-applying. No payload is stored — raw
    events can carry customer PII and Phase 1 needs no replay.
    """

    __tablename__ = "stripe_webhook_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    stripe_event_id: Mapped[str] = mapped_column(
        String(64), unique=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(64))
    org_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    processed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
