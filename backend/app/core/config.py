"""Application settings loaded from environment / .env (pydantic-settings)."""
import ipaddress
import json
from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Environments where the public .env.example placeholders and the demo seed
# are acceptable (local development / tests only).
DEVELOPMENT_ENVIRONMENTS = frozenset(
    {"development", "dev", "local", "test", "testing"}
)
# Environments that must never receive demo credentials, even on request.
PRODUCTION_ENVIRONMENTS = frozenset({"production", "prod"})

# Known-public placeholder values shipped in .env.example / compose. Anyone
# can forge a JWT with the default SECRET_KEY, and the default DB password
# is public too, so startup outside development must refuse both.
KNOWN_INSECURE_SECRET_KEYS = frozenset({
    "",
    "change-me-generate-with-openssl-rand-hex-32",
})
KNOWN_INSECURE_DB_PASSWORDS = frozenset({"change-me-strong-password"})

# Minimum SECRET_KEY length outside development (issue #178). Membership in
# KNOWN_INSECURE_SECRET_KEYS alone refused only the exact public
# placeholders, so any other short or guessable value signed HS256 JWTs that
# an attacker could brute-force offline from one captured token. 32
# characters is the floor; `openssl rand -hex 32` (the recipe the error
# message below recommends) yields 64 hex chars.
MIN_SECRET_KEY_LENGTH = 32


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # General
    environment: str = "development"
    log_level: str = "INFO"
    # Log emission format for the backend and worker (app/core/logging_config).
    # "text" preserves the historical human-readable shape; "json" emits one
    # JSON object per line for log aggregators. Invalid values fail at
    # startup via the validator below.
    log_format: str = "text"

    @field_validator("log_format")
    @classmethod
    def _validate_log_format(cls, value: str) -> str:
        if value not in ("text", "json"):
            raise ValueError('LOG_FORMAT must be "text" or "json"')
        return value

    # Database / cache
    # Development-only fallback (compose always injects DATABASE_URL);
    # rejected outside development by the validator below.
    database_url: str = (
        "postgresql+asyncpg://pulsegrid:change-me-strong-password@db:5432/pulsegrid"
    )
    redis_url: str = "redis://redis:6379/0"

    # Security. No hardcoded fallback: unset/known values are rejected
    # outside development (generate with `openssl rand -hex 32`).
    secret_key: str = ""
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # Scrape secret for the Prometheus endpoint /api/metrics (issue #94).
    # Callers present it as `Authorization: Bearer <token>`; the endpoint
    # answers 401 without it and 403 while it is unset. Empty (the default)
    # therefore *disables* the endpoint — unconfigured fails closed and
    # never means "open to every client that can reach the proxy".
    metrics_token: str = ""

    # CORS origins (CORSMiddleware in app/main.py), comma-separated via
    # CORS_ORIGINS; empty disables cross-origin access entirely. Stored as
    # a raw string (a list[str] field would be JSON-decoded by
    # pydantic-settings) and exposed parsed via `cors_origin_list`. The
    # default is a restrictive local-dev origin, never "*": a wildcard
    # origin must not be combined with credentials (enforced below,
    # outside development). Programmatic callers may pass a list; the
    # pre-validator normalizes it to the comma-joined string form.
    cors_origins: str = "http://localhost:3000"

    @property
    def cors_origin_list(self) -> list[str]:
        text = self.cors_origins.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                parsed = json.loads(text)
            except json.JSONDecodeError:
                parsed = None
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        return [part.strip() for part in text.split(",") if part.strip()]

    # Rate limiting (auth endpoints — /api/v1/auth/*)
    rate_limit_auth_per_minute: int = 20
    rate_limit_window_seconds: int = 60

    # TOTP MFA (app/core/totp.py). MFA_ENCRYPTION_KEY is a Fernet key
    # (base64, 32 bytes) encrypting TOTP secrets at rest; required outside
    # development, where a key derived from SECRET_KEY is used instead so
    # local/CI runs need no extra env. MFA_CHALLENGE_EXPIRE_MINUTES bounds
    # the short-lived login challenge JWT and its server-side row.
    mfa_encryption_key: str = ""
    mfa_challenge_expire_minutes: int = 5

    @property
    def mfa_fernet_key(self) -> bytes:
        """Fernet key bytes for TOTP-secret encryption at rest.

        An explicitly configured ``MFA_ENCRYPTION_KEY`` is validated as a
        Fernet key (raising ``ValueError`` if malformed). Outside a
        configured key, development/test derives a deterministic key from
        ``SECRET_KEY`` so no extra env is needed; production startup
        refuses an empty key before this property is ever used.
        """
        import base64
        import hashlib

        configured = self.mfa_encryption_key.strip()
        if configured:
            # Import here (not at module top) so a missing/invalid
            # ``cryptography`` install surfaces at use, not import time.
            from cryptography.fernet import Fernet

            try:
                Fernet(configured.encode("ascii"))
            except (ValueError, UnicodeEncodeError) as exc:
                raise ValueError(
                    "MFA_ENCRYPTION_KEY is not a valid Fernet key (base64, "
                    "32 bytes); generate one with "
                    "`python -c \"from cryptography.fernet import Fernet; "
                    "print(Fernet.generate_key().decode())\"`"
                ) from exc
            return configured.encode("ascii")
        digest = hashlib.sha256(
            b"pulsegrid-mfa-v1:" + self.secret_key.encode("utf-8")
        ).digest()
        return base64.urlsafe_b64encode(digest)

    # Web Push / VAPID (app/core/webpush.py). The deployment generates one
    # P-256 signing key pair (public key base64url uncompressed point,
    # private key base64url 32-byte scalar or PEM); the public key is
    # served to browsers, the private key never leaves the server. All
    # three are optional: push is opt-in, and a webpush send with an
    # unconfigured/invalid key fails closed (skip + no ledger row) rather
    # than crashing dispatch. There is deliberately no startup refusal
    # (unlike MFA_ENCRYPTION_KEY) — the key may be provisioned after
    # deploy. Rotating the private key invalidates all subscriptions.
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = ""

    # Stripe billing (app/core/stripe_client.py, app/api/v1/billing.py).
    # All optional, mirroring the VAPID block above: an empty
    # stripe_secret_key disables billing (checkout answers 503, the
    # webhook answers 503 without the signing secret) without any
    # startup refusal — the operator can provision keys after deploy.
    # Secrets live only here / in the environment, never in the DB or
    # any API response. Price IDs are operator-managed in the Stripe
    # Dashboard; an empty price ID makes that plan unavailable for
    # checkout. stripe_api_version pins the Stripe-Version header sent
    # on every request (2026-12-16.endive at introduction).
    stripe_secret_key: str = ""
    stripe_webhook_secret: str = ""
    stripe_api_version: str = "2026-12-16.endive"
    stripe_price_pro_monthly: str = ""
    stripe_price_enterprise_monthly: str = ""
    # Per-seat monthly recurring Price IDs (Phase 2). When set, Checkout
    # bills per Membership (quantity = member count) and quantity syncs on
    # invite-accept / member removal; when empty, the flat *_monthly price
    # above is used (quantity 1). Trial length for first checkouts only;
    # 0 disables trials.
    stripe_price_pro_per_seat_monthly: str = ""
    stripe_price_enterprise_per_seat_monthly: str = ""
    stripe_trial_days: int = 0
    # Phase 3 dunning: PulseGrid-side grace window (days) after a first
    # payment failure / dunning status, and the worker sweep interval.
    # These do not change Stripe's retry schedule.
    stripe_grace_days: int = 7
    billing_dunning_interval_seconds: int = 3600

    # Rate limiting for the public token-authenticated ingestion surfaces
    # (issue #189 — /api/v1/ping/{token} and /api/v1/ingest/{ingest_token}):
    # two fixed-window buckets per request. The per-token bucket bounds what
    # one credential can do per minute from ANY source (a leaked token cannot
    # be hammered to auto-resolve incidents, storm alerts, or grow the
    # tables); the per-client-IP bucket bounds unauthenticated token guessing
    # and single-source floods across many tokens. Defaults are generous for
    # machine cadences — one cron ping per minute or Alertmanager-style
    # re-notifications on group intervals sit far below 120/min per token,
    # and many legitimate senders may share one egress address, so the IP
    # budget is looser still. Raise both if your consolidation host or alert
    # fan-out legitimately exceeds them; 429 responses carry Retry-After.
    rate_limit_ingest_token_per_minute: int = 120
    rate_limit_ingest_ip_per_minute: int = 600

    # Trusted reverse proxies (comma-separated IPs/CIDRs via
    # TRUSTED_PROXY_HOSTS; "*" — and any trust-all CIDR such as 0.0.0.0/0 or
    # ::/0 — trusts any peer and is development-only, enforced below).
    # Forwarding headers (X-Forwarded-For) are honoured for client-IP rate
    # limiting/audit only when the immediate peer is trusted; empty (the
    # default) trusts no proxy, so the peer IP is always used and a spoofed
    # header cannot mint a fresh rate-limit bucket (issue #68).
    trusted_proxy_hosts: str = ""

    @property
    def trusted_proxy_list(self) -> list[str]:
        text = self.trusted_proxy_hosts.strip()
        if not text:
            return []
        return [part.strip() for part in text.split(",") if part.strip()]

    # SSRF guard (app.core.ssrf): tenant-supplied URLs/hosts must resolve
    # to public IPs. The opt-in below is for self-hosted deployments whose
    # tenants are trusted to point monitors at internal targets; the
    # per-host allowlist is the narrower alternative.
    ssrf_allow_private_targets: bool = False
    ssrf_allowed_hosts: str = ""

    # Agentic incident triage (app.core.agent_triage). The whole feature is
    # OPTIONAL and degrades to the deterministic heuristic engine when unset:
    # an empty agent_llm_api_url or agent_llm_api_key means no outbound call
    # is ever attempted. The key is a deployment-level secret (one per
    # deployment, not per tenant) — it is never logged, never echoed in an
    # API response, and never written into an investigation row. The
    # configured URL still goes through the SSRF guard before it is called,
    # exactly like every other operator-supplied outbound target.
    agent_llm_api_url: str = ""
    agent_llm_api_key: str = ""
    agent_llm_model: str = "gpt-4o-mini"
    agent_llm_timeout_seconds: float = 15.0

    @property
    def agent_llm_configured(self) -> bool:
        """True when an LLM endpoint is usable for triage synthesis.

        Both halves are required: a URL without a key would fail auth on
        every synthesis, and a key without a URL has nowhere to send. Either
        half alone is treated as unconfigured so the deterministic engine
        runs instead of burning the request timeout on a guaranteed failure.
        """
        return bool(
            self.agent_llm_api_url.strip() and self.agent_llm_api_key.strip()
        )

    # OIDC SSO (app/core/oidc.py). Opt-in and per-org: no startup check may
    # require these, so an unset public_base_url must not break password
    # login. public_base_url is the public origin used to build the OIDC
    # redirect_uri; when set outside development it must be https://, and
    # when unset in production the authorize endpoint returns 503 rather
    # than guessing a public origin (development/test falls back to the
    # request base URL). The other knobs bound IdP fetches and flow state.
    public_base_url: str = ""
    oidc_http_timeout_seconds: float = 15.0
    oidc_flow_expire_minutes: int = 10
    oidc_discovery_cache_ttl_seconds: int = 300

    # Worker. There is no global check-timeout knob: every check is bounded
    # by its monitor's own timeout_ms (issue #127 removed the dead
    # check_timeout_seconds setting, which no application code ever read).
    worker_concurrency: int = 10
    check_interval_seconds: int = 30
    # Multi-replica scaling: per-monitor atomic claims (see
    # app.worker.claim_monitor) and single-flight leases for the
    # non-idempotent sweeps. Empty worker_id means a per-process uuid4
    # hex, generated once in worker_loop. Claim state lives only in the
    # database — never Redis — so claiming works with Redis down.
    worker_id: str = ""
    worker_claim_enabled: bool = True
    worker_claim_lease_seconds: int = 120
    worker_single_flight_enabled: bool = True
    worker_single_flight_lease_seconds: int = 300

    # Self-alerting (app/core/self_alerting, wired into worker_loop). A
    # process-local degradation detector emails OPERATOR addresses only
    # (SELF_ALERT_EMAILS) when the worker's own cycles degrade sustainedly.
    # Off and dry-run by default: enabling is a two-step opt-in (enable,
    # then un-dry-run). Bounds enforced in _reject_known_public_defaults.
    self_alert_enabled: bool = False
    self_alert_emails: str = ""
    self_alert_dry_run: bool = True
    self_alert_consecutive_failures: int = 3
    self_alert_cooldown_seconds: int = 1800
    # 0 disables duration-based detection; otherwise a cycle longer than
    # this many seconds counts as a bad cycle (2 * CHECK_INTERVAL_SECONDS
    # is the recommended operator value).
    self_alert_max_cycle_seconds: int = 0
    # 0 disables backlog detection; otherwise a cycle with more due
    # monitors than this counts as a bad cycle.
    self_alert_due_backlog_threshold: int = 0

    # Data retention (feature/data-retention): global defaults for the
    # per-org retention windows (NULL on OrgRetentionSettings inherits
    # these). The worker purge job honours retention_enabled /
    # retention_dry_run as its two operator kill switches. Window bounds
    # below are enforced here, in the PATCH schema, and defensively in
    # app/core/retention.py when resolving effective values.
    retention_enabled: bool = True
    retention_dry_run: bool = False
    retention_interval_seconds: int = 3600
    retention_batch_size: int = 500
    retention_max_rows_per_org_per_run: int = 2000
    retention_check_results_days: int = 90
    retention_synthetic_runs_days: int = 90
    retention_webhook_deliveries_days: int = 90
    retention_notification_deliveries_days: int = 90
    retention_subscriber_notifications_days: int = 90
    retention_anomaly_events_days: int = 90
    retention_audit_logs_days: int = 365
    retention_report_runs_days: int = 180
    retention_inbound_events_days: int = 90
    retention_external_dependency_events_days: int = 90
    retention_remediation_runs_days: int = 180
    retention_agent_investigations_days: int = 90
    retention_monitor_revisions_days: int = 90
    # Synthetics Phase 2a: browser_runs (incl. failure screenshots) purge
    # on a global-only window — no per-org override, so this is not part
    # of the OrgRetentionSettings WINDOWS set.
    retention_browser_runs_days: int = 30

    # Signed probe agents (app/core/agent_signing.py, app/api/deps.py):
    # HMAC-SHA256 data-plane signing for self-hosted runners. Bounds are
    # validated in _reject_known_public_defaults below so a misconfigured
    # deployment fails at startup rather than accepting stale or
    # unbounded enrollment/rotation windows. Signing secrets are
    # Fernet-encrypted with MFA_ENCRYPTION_KEY above — no separate key.
    probe_agent_signature_max_skew_seconds: int = 300
    probe_agent_enrollment_ttl_hours: int = 24
    probe_agent_key_grace_hours: int = 24

    # Synthetics Phase 2a: internal browser service (separate Compose
    # service, no host port). browser_internal_token is a shared secret
    # between worker/backend and the service; empty = fail closed.
    browser_service_url: str = "http://browser:9000"
    browser_internal_token: str = ""
    browser_concurrency: int = 2

    # Alerting (SMTP). When smtp_host is unset (the default), email alerts
    # fall back to log-only delivery for local development.
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "alerts@pulsegrid.dev"

    # Startup behaviour. None means "environment default": demo seeding
    # (which creates a known demo/owner login) only in development.
    seed_demo_data: bool | None = None

    @field_validator("seed_demo_data", mode="before")
    @classmethod
    def _empty_seed_demo_data_means_unset(cls, value: object) -> object:
        # .env.example ships `SEED_DEMO_DATA=` (empty) so a fresh
        # `.env.example` -> `.env` copy defers to the environment default
        # below instead of pinning seeding off in every environment.
        # Pydantic rejects "" for a bool field, so normalise an empty /
        # whitespace-only value to None (unset) before coercion; explicit
        # "true"/"false" (or True/False) are left untouched.
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="before")
    @classmethod
    def _normalize_cors_origins_input(cls, data: object) -> object:
        # Accept a programmatic list for the raw-string CORS field.
        if isinstance(data, dict):
            value = data.get("cors_origins")
            if isinstance(value, (list, tuple)):
                data = {
                    **data,
                    "cors_origins": ",".join(
                        str(item).strip() for item in value if str(item).strip()
                    ),
                }
        return data

    @model_validator(mode="after")
    def _reject_known_public_defaults(self):
        env = self.environment.strip().lower()
        is_development = env in DEVELOPMENT_ENVIRONMENTS

        if self.seed_demo_data is None:
            self.seed_demo_data = is_development

        if env in PRODUCTION_ENVIRONMENTS and self.seed_demo_data:
            raise ValueError(
                "seed_demo_data must be False in production "
                "(it creates a known demo owner account)"
            )

        if not is_development and "*" in self.cors_origin_list:
            raise ValueError(
                "CORS_ORIGINS must not contain '*' outside development: "
                "a wildcard origin combined with credentials lets any "
                "website make credentialed cross-origin API calls"
            )

        if not is_development and "*" in self.trusted_proxy_list:
            raise ValueError(
                "TRUSTED_PROXY_HOSTS must not contain '*' outside "
                "development: trusting every peer lets any client spoof "
                "X-Forwarded-For and bypass per-IP rate limiting"
            )

        # CIDR equivalents of the literal "*": a prefixlen-0 network
        # (0.0.0.0/0, ::/0, or an equivalently written x.x.x.x/0, which
        # ip_network(strict=False) normalises to /0) trusts every peer and
        # forwarding hop exactly like "*" does, so it must be rejected too
        # (issue #173). Hostname / non-IP entries and narrow CIDRs are left
        # untouched — _is_trusted_proxy only treats a prefixlen-0 network as
        # trust-all.
        if not is_development:
            for entry in self.trusted_proxy_list:
                try:
                    network = ipaddress.ip_network(entry, strict=False)
                except ValueError:
                    continue  # hostname / non-IP entry: exact-match semantics
                if network.prefixlen == 0:
                    raise ValueError(
                        "TRUSTED_PROXY_HOSTS must not contain the trust-all "
                        f"network '{entry}' outside development: trusting "
                        "every peer lets any client spoof X-Forwarded-For "
                        "and bypass per-IP rate limiting"
                    )

        if not is_development and not self.mfa_encryption_key.strip():
            raise ValueError(
                "MFA_ENCRYPTION_KEY is unset; set a Fernet key outside "
                "development (generate with `python -c \"from "
                "cryptography.fernet import Fernet; "
                "print(Fernet.generate_key().decode())\"`) — development "
                "and tests derive one from SECRET_KEY instead"
            )
        # Validate a configured key eagerly so a malformed value fails at
        # startup, not on the first MFA enrollment.
        if self.mfa_encryption_key.strip():
            _ = self.mfa_fernet_key

        # Retention purge tuning bounds (data-retention): interval/batch
        # throttles and per-window day bounds mirror the PATCH schema
        # (schemas.OrgRetentionSettingsPatchRequest) and
        # app.core.retention.WINDOWS — a misconfigured default must fail
        # at startup, not silently purge on wrong windows.
        # Signed probe-agent bounds (app/core/agent_signing.py): the
        # signature window must leave room for real agent clock skew
        # without opening a wide replay window; enrollment TTL and the
        # rotation grace window are operational windows, not security
        # windows, but both must stay positive and bounded.
        if not 60 <= self.probe_agent_signature_max_skew_seconds <= 900:
            raise ValueError(
                "PROBE_AGENT_SIGNATURE_MAX_SKEW_SECONDS must be between 60 and 900"
            )
        if not 1 <= self.probe_agent_enrollment_ttl_hours <= 168:
            raise ValueError(
                "PROBE_AGENT_ENROLLMENT_TTL_HOURS must be between 1 and 168"
            )
        if not 1 <= self.probe_agent_key_grace_hours <= 168:
            raise ValueError("PROBE_AGENT_KEY_GRACE_HOURS must be between 1 and 168")

        if not 1 <= self.stripe_grace_days <= 30:
            raise ValueError("STRIPE_GRACE_DAYS must be between 1 and 30")
        if not 30 <= self.worker_claim_lease_seconds <= 1800:
            raise ValueError(
                "WORKER_CLAIM_LEASE_SECONDS must be between 30 and 1800"
            )
        if not 60 <= self.worker_single_flight_lease_seconds <= 3600:
            raise ValueError(
                "WORKER_SINGLE_FLIGHT_LEASE_SECONDS must be between 60 and 3600"
            )
        if not 300 <= self.billing_dunning_interval_seconds <= 86400:
            raise ValueError(
                "BILLING_DUNNING_INTERVAL_SECONDS must be between 300 and 86400"
            )
        if not 300 <= self.retention_interval_seconds <= 86400:
            raise ValueError(
                "RETENTION_INTERVAL_SECONDS must be between 300 and 86400"
            )
        if not 1 <= self.retention_batch_size <= 5000:
            raise ValueError("RETENTION_BATCH_SIZE must be between 1 and 5000")
        if not (
            self.retention_batch_size
            <= self.retention_max_rows_per_org_per_run
            <= 100000
        ):
            raise ValueError(
                "RETENTION_MAX_ROWS_PER_ORG_PER_RUN must be at least "
                "RETENTION_BATCH_SIZE and at most 100000"
            )
        for _attr, _min, _max in (
            ("retention_check_results_days", 30, 365),
            ("retention_synthetic_runs_days", 30, 365),
            ("retention_webhook_deliveries_days", 30, 365),
            ("retention_notification_deliveries_days", 30, 365),
            ("retention_subscriber_notifications_days", 30, 365),
            ("retention_anomaly_events_days", 30, 365),
            ("retention_audit_logs_days", 90, 1825),
            ("retention_report_runs_days", 30, 730),
            ("retention_inbound_events_days", 30, 365),
            ("retention_external_dependency_events_days", 30, 365),
            ("retention_remediation_runs_days", 30, 730),
            ("retention_agent_investigations_days", 30, 365),
            ("retention_monitor_revisions_days", 7, 365),
            ("retention_browser_runs_days", 30, 365),
        ):
            if not _min <= getattr(self, _attr) <= _max:
                raise ValueError(
                    f"{_attr.upper()} must be between {_min} and {_max}"
                )

        if not is_development and self.public_base_url.strip():
            if not self.public_base_url.strip().lower().startswith("https://"):
                raise ValueError(
                    "PUBLIC_BASE_URL must start with https:// outside "
                    "development: it is used to build the OIDC redirect_uri "
                    "and a plain-http origin would leak the authorization "
                    "code in transit"
                )

        # Self-alerting bounds (all environments — the detector is safe
        # everywhere because it is off/dry-run by default, but nonsense
        # values fail fast at startup rather than silently disabling it).
        if not 1 <= self.self_alert_consecutive_failures <= 20:
            raise ValueError(
                "SELF_ALERT_CONSECUTIVE_FAILURES must be between 1 and 20"
            )
        if not 60 <= self.self_alert_cooldown_seconds <= 86400:
            raise ValueError(
                "SELF_ALERT_COOLDOWN_SECONDS must be between 60 and 86400"
            )
        if not 0 <= self.self_alert_max_cycle_seconds <= 3600:
            raise ValueError(
                "SELF_ALERT_MAX_CYCLE_SECONDS must be between 0 and 3600"
            )
        if not 0 <= self.self_alert_due_backlog_threshold <= 100000:
            raise ValueError(
                "SELF_ALERT_DUE_BACKLOG_THRESHOLD must be between 0 and 100000"
            )

        if not is_development:
            if self.secret_key.strip() in KNOWN_INSECURE_SECRET_KEYS:
                raise ValueError(
                    "SECRET_KEY is unset or a known public default; set a "
                    "strong generated secret outside development "
                    "(e.g. `openssl rand -hex 32`)"
                )
            # Issue #178: any *other* value used to pass regardless of
            # strength. Measured after stripping, like the membership check
            # above, so padding cannot smuggle a short key past the guard.
            if len(self.secret_key.strip()) < MIN_SECRET_KEY_LENGTH:
                raise ValueError(
                    "SECRET_KEY is too short outside development: it must be "
                    f"at least {MIN_SECRET_KEY_LENGTH} characters (e.g. `openssl "
                    "rand -hex 32`). A short key lets an attacker brute-force "
                    "the HS256 signing secret offline from a captured token "
                    "and forge tokens for any user."
                )
            if any(
                f":{password}@" in self.database_url
                for password in KNOWN_INSECURE_DB_PASSWORDS
            ):
                raise ValueError(
                    "DATABASE_URL uses a known public default password; "
                    "set a strong POSTGRES_PASSWORD outside development"
                )
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
