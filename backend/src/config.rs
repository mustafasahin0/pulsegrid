//! Configuration for the Rust service (Phase 1).
//!
//! Reads the env keys documented in `.env.example`, plus the Rust-only
//! keys (`RUST_BIND`, `RUST_API_PREFIXES`). Keys added here mirror the
//! defaults and validation posture the retired Python config enforced:
//!
//! - `SECRET_KEY` is rejected outside development when empty, a known
//!   placeholder, or shorter than 32 characters (mirrors #178).
//! - `CORS_ORIGINS` / `TRUSTED_PROXY_HOSTS` wildcard (`*`) and prefixlen-0
//!   CIDR entries are rejected outside development.
//! - `MFA_ENCRYPTION_KEY` is required outside development and any
//!   configured value is eagerly validated as padded base64url decoding
//!   to exactly 32 bytes (mirrors Python's `mfa_fernet_key` validator).
//! - `LOG_FORMAT` must be `text` or `json`.
//!
//! A missing `DATABASE_URL` or `REDIS_URL` is *not* a startup failure: the
//! service boots degraded (ready reports the component down, rate limiting
//! fails open) so a database blip cannot take the whole stack down. This
//! deliberately differs from the Python lifespan, which fails startup on
//! `init_db`; the Rust service runs no DDL and never needs to.

use std::net::SocketAddr;

use base64::Engine as _;

use crate::core::ssrf::SsrfConfig;

pub const DEFAULT_BIND: &str = "0.0.0.0:8100";

/// Development environments where weak `SECRET_KEY` / wildcard settings
/// are tolerated, mirroring `Settings` validators in `config.py`.
const DEV_ENVIRONMENTS: &[&str] = &["development", "dev", "local", "test", "testing"];

/// Values Python refuses as `SECRET_KEY` outside development.
const INSECURE_SECRET_KEYS: &[&str] = &[
    "",
    "change-me-generate-with-openssl-rand-hex-32",
    "change-me",
    "secret",
    "dev-secret",
    "development",
];

#[derive(Debug, Clone, PartialEq)]
pub struct Config {
    pub environment: String,
    /// `SEED_DEMO_DATA` — when true (and a pool exists), startup runs
    /// `core::seed::seed_demo_data` to create the demo tenant. The seed
    /// itself refuses production-like environments and any database
    /// that already has organizations; default false.
    pub seed_demo_data: bool,
    pub log_level: String,
    /// `"text"` or `"json"` (from `LOG_FORMAT`).
    pub log_format: String,
    /// Listen address from `RUST_BIND`.
    pub bind: SocketAddr,
    /// Comma-separated API prefixes routed to Rust (from
    /// `RUST_API_PREFIXES`). Kept for compatibility; nginx routes
    /// every `/api/*` prefix to this service.
    pub api_prefixes: Vec<String>,
    /// `DATABASE_URL` — `postgres://`/`postgresql://` only; any other
    /// scheme leaves the pool unset and ready reports the database
    /// down.
    pub database_url: Option<String>,
    /// `REDIS_URL` — consumed by the ready probe and the rate limiter.
    pub redis_url: Option<String>,
    /// `SECRET_KEY` — shared with the Python stack; never logged.
    pub secret_key: Option<String>,
    /// `METRICS_TOKEN` — bearer token for `GET /api/metrics`.
    pub metrics_token: Option<String>,
    pub access_token_expire_minutes: i64,
    pub refresh_token_expire_days: i64,
    /// `MFA_CHALLENGE_EXPIRE_MINUTES` — TTL of `mfa_challenge` tokens and
    /// their `MfaLoginChallenge` rows (Python default 5).
    pub mfa_challenge_expire_minutes: i64,
    /// `MFA_ENCRYPTION_KEY` — Fernet key (base64, 32 bytes) encrypting
    /// TOTP secrets, OIDC client secrets, and PKCE verifiers at rest.
    /// Mirroring Python: required outside development, and any
    /// configured value is eagerly validated at startup (see
    /// `validate()`). The derived-from-`SECRET_KEY` fallback in
    /// `core::totp` only applies when development leaves it unset.
    pub mfa_encryption_key: Option<String>,
    /// `PUBLIC_BASE_URL` — public origin used to build OIDC redirect
    /// URIs; empty falls back to the request base URL in development.
    pub public_base_url: String,
    /// `OIDC_HTTP_TIMEOUT_SECONDS` (Python default 15).
    pub oidc_http_timeout_seconds: f64,
    /// `OIDC_FLOW_EXPIRE_MINUTES` (Python default 10).
    pub oidc_flow_expire_minutes: i64,
    /// `OIDC_DISCOVERY_CACHE_TTL_SECONDS` (Python default 300).
    pub oidc_discovery_cache_ttl_seconds: i64,
    pub rate_limit_auth_per_minute: i64,
    /// `RATE_LIMIT_INGEST_TOKEN_PER_MINUTE` — per-token ping budget
    /// (Python default 120).
    pub rate_limit_ingest_token_per_minute: i64,
    /// `RATE_LIMIT_INGEST_IP_PER_MINUTE` — per-client-IP ping budget
    /// (Python default 600).
    pub rate_limit_ingest_ip_per_minute: i64,
    pub rate_limit_window_seconds: i64,
    /// `WS_REVALIDATE_INTERVAL_SECONDS` — how often an open `/api/ws`
    /// stream re-checks membership (Python's `_REVALIDATE_INTERVAL_SECONDS`).
    pub ws_revalidate_interval_seconds: f64,
    pub trusted_proxy_hosts: Vec<String>,
    pub cors_origins: Vec<String>,
    /// SSRF guard posture from `SSRF_ALLOW_PRIVATE_TARGETS` /
    /// `SSRF_ALLOWED_HOSTS`, mirroring `app.core.config`.
    pub ssrf: SsrfConfig,
    /// `VAPID_PUBLIC_KEY` — Web Push VAPID public key (base64url).
    pub vapid_public_key: String,
    /// `VAPID_PRIVATE_KEY` — Web Push VAPID private key (base64url
    /// scalar or PEM); server-side secret, never exposed.
    pub vapid_private_key: String,
    /// `VAPID_SUBJECT` — `sub` claim (`mailto:` / `https:` URI).
    pub vapid_subject: String,
    /// `SMTP_HOST` — empty degrades email alerts to the log-only dev
    /// fallback, mirroring Python `send_email_alert`.
    pub smtp_host: Option<String>,
    pub smtp_port: i64,
    pub smtp_user: Option<String>,
    pub smtp_password: Option<String>,
    pub smtp_from: String,
    /// `RETENTION_*_DAYS` global retention windows, mirroring
    /// `app/core/config.py` (Phase 6b retention API).
    pub retention_check_results_days: i64,
    pub retention_synthetic_runs_days: i64,
    pub retention_webhook_deliveries_days: i64,
    pub retention_notification_deliveries_days: i64,
    pub retention_subscriber_notifications_days: i64,
    pub retention_anomaly_events_days: i64,
    pub retention_audit_logs_days: i64,
    pub retention_report_runs_days: i64,
    pub retention_inbound_events_days: i64,
    pub retention_external_dependency_events_days: i64,
    pub retention_remediation_runs_days: i64,
    pub retention_agent_investigations_days: i64,
    pub retention_monitor_revisions_days: i64,
    pub retention_browser_runs_days: i64,
    /// `WORKER_CONCURRENCY` — check-execution semaphore size
    /// (Python default 10).
    pub worker_concurrency: i64,
    /// `CHECK_INTERVAL_SECONDS` — cadence between check cycles
    /// (Python default 30).
    pub check_interval_seconds: i64,
    /// `CERT_CHECK_INTERVAL_SECONDS` — how stale a tracked
    /// certificate's `last_checked_at` must be before the worker
    /// sweep re-probes it (default 3600, range 60..=86400).
    pub cert_check_interval_seconds: i64,
    /// `WORKER_ID` — identity stamped on monitor claims; empty means a
    /// per-process uuid4 hex generated once in `worker_loop`.
    pub worker_id: String,
    /// `WORKER_CLAIM_ENABLED` — atomic per-monitor claims
    /// (migration `0081`); false restores single-worker behaviour.
    pub worker_claim_enabled: bool,
    /// `WORKER_CLAIM_LEASE_SECONDS` — monitor claim lease (30..=1800).
    pub worker_claim_lease_seconds: i64,
    /// `WORKER_SINGLE_FLIGHT_ENABLED` — sweep single-flight leases.
    pub worker_single_flight_enabled: bool,
    /// `WORKER_SINGLE_FLIGHT_LEASE_SECONDS` — sweep lease (60..=3600).
    pub worker_single_flight_lease_seconds: i64,
    /// Stripe grace period (days) before a dunning org is downgraded.
    pub stripe_grace_days: i64,
    /// Billing dunning sweep cadence (seconds).
    pub billing_dunning_interval_seconds: i64,
    /// `STRIPE_SECRET_KEY` — Stripe REST secret; empty means billing is
    /// unconfigured (mirrors Python `is_stripe_configured`).
    pub stripe_secret_key: String,
    /// `STRIPE_WEBHOOK_SECRET` — HMAC secret for webhook verification;
    /// empty means webhooks are unconfigured (503).
    pub stripe_webhook_secret: String,
    /// `STRIPE_API_VERSION` (Python default `2026-12-16.endive`).
    pub stripe_api_version: String,
    /// `STRIPE_PRICE_PRO_MONTHLY` / `STRIPE_PRICE_ENTERPRISE_MONTHLY`
    /// — flat (non-seat) price IDs.
    pub stripe_price_pro_monthly: String,
    pub stripe_price_enterprise_monthly: String,
    /// `STRIPE_PRICE_PRO_PER_SEAT_MONTHLY` /
    /// `STRIPE_PRICE_ENTERPRISE_PER_SEAT_MONTHLY` — per-seat price IDs;
    /// a seat price wins over the flat price when both are set.
    pub stripe_price_pro_per_seat_monthly: String,
    pub stripe_price_enterprise_per_seat_monthly: String,
    /// `STRIPE_TRIAL_DAYS` (Python default 0 = no trial).
    pub stripe_trial_days: i64,
    /// `PROBE_AGENT_SIGNATURE_MAX_SKEW_SECONDS` — signed-request
    /// timestamp tolerance (Python default 300, 60..=900).
    pub probe_agent_signature_max_skew_seconds: i64,
    /// `PROBE_AGENT_ENROLLMENT_TTL_HOURS` — enrollment token lifetime
    /// (Python default 24, 1..=168).
    pub probe_agent_enrollment_ttl_hours: i64,
    /// `PROBE_AGENT_KEY_GRACE_HOURS` — previous signing key validity
    /// after rotation (Python default 24, 1..=168).
    pub probe_agent_key_grace_hours: i64,
    /// `AGENT_LLM_API_URL` — operator-configured OpenAI-compatible
    /// endpoint for agentic incident triage (empty = deterministic only).
    pub agent_llm_api_url: String,
    /// `AGENT_LLM_API_KEY` — server-side secret; never stored, logged,
    /// or returned. Sent only as the LLM `Authorization` header.
    pub agent_llm_api_key: String,
    /// `AGENT_LLM_MODEL` (Python default `gpt-4o-mini`).
    pub agent_llm_model: String,
    /// `AGENT_LLM_TIMEOUT_SECONDS` (Python default 15.0, floored at 1.0
    /// when the LLM call is made).
    pub agent_llm_timeout_seconds: f64,
    /// AI-first UI rollout flag (default off). Per-org `ai_settings.ai_first_ui`
    /// additionally gates the surface; this global flag is the operator kill switch.
    pub ai_first_ui_enabled: bool,
    /// Retention purge kill switch (operator opt-out).
    pub retention_enabled: bool,
    /// Retention purge dry-run kill switch (count only, delete nothing).
    pub retention_dry_run: bool,
    /// Retention purge cadence (seconds).
    pub retention_interval_seconds: i64,
    /// Retention purge per-table batch size.
    pub retention_batch_size: i64,
    /// Retention purge per-org per-run row cap.
    pub retention_max_rows_per_org_per_run: i64,
    /// Internal browser-service base URL (Playwright checks).
    pub browser_service_url: String,
    /// Shared secret sent to the browser service (`X-Browser-Internal-Token`).
    pub browser_internal_token: String,
    /// Self-alerting kill switch: alert operators when the worker's own
    /// cycles degrade sustainedly (off by default).
    pub self_alert_enabled: bool,
    /// Comma-separated operator addresses for self-alerts.
    pub self_alert_emails: String,
    /// Self-alert dry-run kill switch: log decisions, send nothing.
    pub self_alert_dry_run: bool,
    /// Consecutive bad cycles before a degraded alert (1..=20).
    pub self_alert_consecutive_failures: i64,
    /// Minimum gap between self-alerts (seconds, 60..=86400).
    pub self_alert_cooldown_seconds: i64,
    /// Cycle longer than this (seconds) is bad; 0 disables (0..=3600).
    pub self_alert_max_cycle_seconds: i64,
    /// Due-monitors above this count is a backlog; 0 disables (0..=100000).
    pub self_alert_due_backlog_threshold: i64,
}

impl Default for Config {
    fn default() -> Self {
        Self {
            environment: "development".to_string(),
            seed_demo_data: false,
            log_level: "INFO".to_string(),
            log_format: "text".to_string(),
            bind: DEFAULT_BIND
                .parse()
                .expect("DEFAULT_BIND is a valid SocketAddr"),
            api_prefixes: Vec::new(),
            database_url: None,
            redis_url: None,
            secret_key: None,
            metrics_token: None,
            access_token_expire_minutes: 30,
            refresh_token_expire_days: 7,
            mfa_challenge_expire_minutes: 5,
            mfa_encryption_key: None,
            public_base_url: String::new(),
            oidc_http_timeout_seconds: 15.0,
            oidc_flow_expire_minutes: 10,
            oidc_discovery_cache_ttl_seconds: 300,
            rate_limit_auth_per_minute: 20,
            rate_limit_ingest_token_per_minute: 120,
            rate_limit_ingest_ip_per_minute: 600,
            rate_limit_window_seconds: 60,
            ws_revalidate_interval_seconds: crate::ws::DEFAULT_REVALIDATE_INTERVAL_SECONDS,
            trusted_proxy_hosts: Vec::new(),
            cors_origins: vec!["http://localhost:3000".to_string()],
            vapid_public_key: String::new(),
            vapid_private_key: String::new(),
            vapid_subject: String::new(),
            smtp_host: None,
            smtp_port: 587,
            smtp_user: None,
            smtp_password: None,
            smtp_from: "alerts@pulsegrid.dev".to_string(),
            retention_check_results_days: 90,
            retention_synthetic_runs_days: 90,
            retention_webhook_deliveries_days: 90,
            retention_notification_deliveries_days: 90,
            retention_subscriber_notifications_days: 90,
            retention_anomaly_events_days: 90,
            retention_audit_logs_days: 365,
            retention_report_runs_days: 180,
            retention_inbound_events_days: 90,
            retention_external_dependency_events_days: 90,
            retention_remediation_runs_days: 180,
            retention_agent_investigations_days: 90,
            retention_monitor_revisions_days: 90,
            retention_browser_runs_days: 30,
            worker_concurrency: 10,
            check_interval_seconds: 30,
            cert_check_interval_seconds: 3600,
            worker_id: String::new(),
            worker_claim_enabled: true,
            worker_claim_lease_seconds: 120,
            worker_single_flight_enabled: true,
            worker_single_flight_lease_seconds: 300,
            stripe_grace_days: 7,
            billing_dunning_interval_seconds: 3600,
            stripe_secret_key: String::new(),
            stripe_webhook_secret: String::new(),
            stripe_api_version: "2026-12-16.endive".into(),
            stripe_price_pro_monthly: String::new(),
            stripe_price_enterprise_monthly: String::new(),
            stripe_price_pro_per_seat_monthly: String::new(),
            stripe_price_enterprise_per_seat_monthly: String::new(),
            stripe_trial_days: 0,
            probe_agent_signature_max_skew_seconds: 300,
            probe_agent_enrollment_ttl_hours: 24,
            probe_agent_key_grace_hours: 24,
            agent_llm_api_url: String::new(),
            agent_llm_api_key: String::new(),
            agent_llm_model: "gpt-4o-mini".into(),
            agent_llm_timeout_seconds: 15.0,
            ai_first_ui_enabled: false,
            retention_enabled: true,
            retention_dry_run: false,
            retention_interval_seconds: 3600,
            retention_batch_size: 500,
            retention_max_rows_per_org_per_run: 2000,
            browser_service_url: "http://browser:9000".into(),
            browser_internal_token: String::new(),
            self_alert_enabled: false,
            self_alert_emails: String::new(),
            self_alert_dry_run: true,
            self_alert_consecutive_failures: 3,
            self_alert_cooldown_seconds: 1800,
            self_alert_max_cycle_seconds: 0,
            self_alert_due_backlog_threshold: 0,
            ssrf: SsrfConfig::default(),
        }
    }
}

fn env_str(key: &str) -> Option<String> {
    std::env::var(key).ok().filter(|v| !v.trim().is_empty())
}

/// Strip a SQLAlchemy driver suffix from a Postgres URL scheme:
/// `postgresql+asyncpg://...` (the form `DATABASE_URL` takes for the
/// Python stack) becomes `postgresql://...` for SQLx. Non-Postgres
/// URLs (e.g. the SQLite URL the parity harness sets) pass through
/// unchanged so `connect_pool` still degrades on them.
pub fn normalize_database_url(raw: &str) -> String {
    if let Some((scheme, rest)) = raw.split_once("://") {
        if let Some(base) = scheme.split_once('+').map(|(b, _)| b) {
            if base == "postgres" || base == "postgresql" {
                return format!("{base}://{rest}");
            }
        }
    }
    raw.to_string()
}

fn env_bool(key: &str, default: bool) -> bool {
    // Same accepted set as `SsrfConfig::from_env` and Python's
    // pydantic bool parsing (`on`, `y`, `t` included).
    std::env::var(key)
        .ok()
        .map(|v| {
            matches!(
                v.trim().to_ascii_lowercase().as_str(),
                "1" | "t" | "true" | "y" | "yes" | "on"
            )
        })
        .unwrap_or(default)
}

fn env_i64(key: &str, default: i64) -> i64 {
    std::env::var(key)
        .ok()
        .and_then(|v| v.trim().parse::<i64>().ok())
        .unwrap_or(default)
}

fn env_list(key: &str) -> Vec<String> {
    std::env::var(key)
        .ok()
        .map(|raw| {
            raw.split(',')
                .map(str::trim)
                .filter(|p| !p.is_empty())
                .map(ToString::to_string)
                .collect()
        })
        .unwrap_or_default()
}

impl Config {
    /// Build from the process environment.
    ///
    /// Returns `Err` on a value Python would reject (weak secret outside
    /// development, wildcard CORS/proxy settings outside development,
    /// invalid `LOG_FORMAT` or bind address) so the service fails
    /// startup loudly instead of running with an unsafe posture.
    pub fn from_env() -> Result<Self, String> {
        let defaults = Self::default();
        let log_format = env_str("LOG_FORMAT").unwrap_or_else(|| "text".into());
        if log_format != "text" && log_format != "json" {
            return Err(format!(
                "LOG_FORMAT must be 'text' or 'json', got '{log_format}'"
            ));
        }
        let bind = match std::env::var("RUST_BIND") {
            Ok(raw) => raw
                .trim()
                .parse::<SocketAddr>()
                .map_err(|e| format!("invalid RUST_BIND '{raw}': {e}"))?,
            Err(_) => defaults.bind,
        };
        let rate_limit_auth_per_minute = env_i64("RATE_LIMIT_AUTH_PER_MINUTE", 20);
        if rate_limit_auth_per_minute <= 0 {
            return Err("RATE_LIMIT_AUTH_PER_MINUTE must be positive".into());
        }
        let rate_limit_ingest_token_per_minute = env_i64("RATE_LIMIT_INGEST_TOKEN_PER_MINUTE", 120);
        if rate_limit_ingest_token_per_minute <= 0 {
            return Err("RATE_LIMIT_INGEST_TOKEN_PER_MINUTE must be positive".into());
        }
        let rate_limit_ingest_ip_per_minute = env_i64("RATE_LIMIT_INGEST_IP_PER_MINUTE", 600);
        if rate_limit_ingest_ip_per_minute <= 0 {
            return Err("RATE_LIMIT_INGEST_IP_PER_MINUTE must be positive".into());
        }
        let rate_limit_window_seconds = env_i64("RATE_LIMIT_WINDOW_SECONDS", 60);
        if rate_limit_window_seconds <= 0 {
            return Err("RATE_LIMIT_WINDOW_SECONDS must be positive".into());
        }
        let cors_origins = match env_str("CORS_ORIGINS") {
            Some(raw) => raw
                .split(',')
                .map(str::trim)
                .filter(|p| !p.is_empty())
                .map(ToString::to_string)
                .collect(),
            None => defaults.cors_origins,
        };
        let worker_concurrency = env_i64("WORKER_CONCURRENCY", 10);
        if worker_concurrency <= 0 {
            return Err("WORKER_CONCURRENCY must be positive".into());
        }
        let check_interval_seconds = env_i64("CHECK_INTERVAL_SECONDS", 30);
        if check_interval_seconds <= 0 {
            return Err("CHECK_INTERVAL_SECONDS must be positive".into());
        }
        let cert_check_interval_seconds = env_i64("CERT_CHECK_INTERVAL_SECONDS", 3600);
        if !(60..=86400).contains(&cert_check_interval_seconds) {
            return Err("CERT_CHECK_INTERVAL_SECONDS must be between 60 and 86400".into());
        }
        let worker_claim_lease_seconds = env_i64("WORKER_CLAIM_LEASE_SECONDS", 120);
        if !(30..=1800).contains(&worker_claim_lease_seconds) {
            return Err("WORKER_CLAIM_LEASE_SECONDS must be between 30 and 1800".into());
        }
        let worker_single_flight_lease_seconds = env_i64("WORKER_SINGLE_FLIGHT_LEASE_SECONDS", 300);
        if !(60..=3600).contains(&worker_single_flight_lease_seconds) {
            return Err("WORKER_SINGLE_FLIGHT_LEASE_SECONDS must be between 60 and 3600".into());
        }
        let stripe_grace_days = env_i64("STRIPE_GRACE_DAYS", 7);
        if !(1..=30).contains(&stripe_grace_days) {
            return Err("STRIPE_GRACE_DAYS must be between 1 and 30".into());
        }
        let billing_dunning_interval_seconds = env_i64("BILLING_DUNNING_INTERVAL_SECONDS", 3600);
        if !(300..=86400).contains(&billing_dunning_interval_seconds) {
            return Err("BILLING_DUNNING_INTERVAL_SECONDS must be between 300 and 86400".into());
        }
        let stripe_trial_days = env_i64("STRIPE_TRIAL_DAYS", 0);
        if stripe_trial_days < 0 {
            return Err("STRIPE_TRIAL_DAYS must not be negative".into());
        }
        let probe_agent_signature_max_skew_seconds =
            env_i64("PROBE_AGENT_SIGNATURE_MAX_SKEW_SECONDS", 300);
        if !(60..=900).contains(&probe_agent_signature_max_skew_seconds) {
            return Err("PROBE_AGENT_SIGNATURE_MAX_SKEW_SECONDS must be between 60 and 900".into());
        }
        let probe_agent_enrollment_ttl_hours = env_i64("PROBE_AGENT_ENROLLMENT_TTL_HOURS", 24);
        if !(1..=168).contains(&probe_agent_enrollment_ttl_hours) {
            return Err("PROBE_AGENT_ENROLLMENT_TTL_HOURS must be between 1 and 168".into());
        }
        let probe_agent_key_grace_hours = env_i64("PROBE_AGENT_KEY_GRACE_HOURS", 24);
        if !(1..=168).contains(&probe_agent_key_grace_hours) {
            return Err("PROBE_AGENT_KEY_GRACE_HOURS must be between 1 and 168".into());
        }
        let retention_interval_seconds = env_i64("RETENTION_INTERVAL_SECONDS", 3600);
        if !(300..=86400).contains(&retention_interval_seconds) {
            return Err("RETENTION_INTERVAL_SECONDS must be between 300 and 86400".into());
        }
        let retention_batch_size = env_i64("RETENTION_BATCH_SIZE", 500);
        if !(1..=5000).contains(&retention_batch_size) {
            return Err("RETENTION_BATCH_SIZE must be between 1 and 5000".into());
        }
        let retention_max_rows_per_org_per_run =
            env_i64("RETENTION_MAX_ROWS_PER_ORG_PER_RUN", 2000);
        if !(retention_batch_size..=100000).contains(&retention_max_rows_per_org_per_run) {
            return Err(
                "RETENTION_MAX_ROWS_PER_ORG_PER_RUN must be at least RETENTION_BATCH_SIZE and at most 100000".into(),
            );
        }
        let self_alert_consecutive_failures = env_i64("SELF_ALERT_CONSECUTIVE_FAILURES", 3);
        if !(1..=20).contains(&self_alert_consecutive_failures) {
            return Err("SELF_ALERT_CONSECUTIVE_FAILURES must be between 1 and 20".into());
        }
        let self_alert_cooldown_seconds = env_i64("SELF_ALERT_COOLDOWN_SECONDS", 1800);
        if !(60..=86400).contains(&self_alert_cooldown_seconds) {
            return Err("SELF_ALERT_COOLDOWN_SECONDS must be between 60 and 86400".into());
        }
        let self_alert_max_cycle_seconds = env_i64("SELF_ALERT_MAX_CYCLE_SECONDS", 0);
        if !(0..=3600).contains(&self_alert_max_cycle_seconds) {
            return Err("SELF_ALERT_MAX_CYCLE_SECONDS must be between 0 and 3600".into());
        }
        let self_alert_due_backlog_threshold = env_i64("SELF_ALERT_DUE_BACKLOG_THRESHOLD", 0);
        if !(0..=100000).contains(&self_alert_due_backlog_threshold) {
            return Err("SELF_ALERT_DUE_BACKLOG_THRESHOLD must be between 0 and 100000".into());
        }
        let cfg = Self {
            environment: env_str("ENVIRONMENT").unwrap_or_else(|| "development".into()),
            seed_demo_data: env_bool("SEED_DEMO_DATA", false),
            log_level: env_str("LOG_LEVEL").unwrap_or_else(|| "INFO".into()),
            log_format,
            bind,
            api_prefixes: env_list("RUST_API_PREFIXES"),
            database_url: env_str("DATABASE_URL").map(|raw| normalize_database_url(&raw)),
            redis_url: env_str("REDIS_URL"),
            secret_key: env_str("SECRET_KEY"),
            metrics_token: env_str("METRICS_TOKEN"),
            access_token_expire_minutes: env_i64("ACCESS_TOKEN_EXPIRE_MINUTES", 30),
            refresh_token_expire_days: env_i64("REFRESH_TOKEN_EXPIRE_DAYS", 7),
            mfa_challenge_expire_minutes: env_i64("MFA_CHALLENGE_EXPIRE_MINUTES", 5),
            mfa_encryption_key: env_str("MFA_ENCRYPTION_KEY"),
            public_base_url: env_str("PUBLIC_BASE_URL").unwrap_or_default(),
            oidc_http_timeout_seconds: std::env::var("OIDC_HTTP_TIMEOUT_SECONDS")
                .ok()
                .and_then(|v| v.trim().parse::<f64>().ok())
                .filter(|v| *v >= 1.0)
                .unwrap_or(15.0),
            oidc_flow_expire_minutes: env_i64("OIDC_FLOW_EXPIRE_MINUTES", 10),
            oidc_discovery_cache_ttl_seconds: env_i64("OIDC_DISCOVERY_CACHE_TTL_SECONDS", 300),
            rate_limit_auth_per_minute,
            rate_limit_ingest_token_per_minute,
            rate_limit_ingest_ip_per_minute,
            rate_limit_window_seconds,
            ws_revalidate_interval_seconds: std::env::var("WS_REVALIDATE_INTERVAL_SECONDS")
                .ok()
                .and_then(|v| v.trim().parse::<f64>().ok())
                .filter(|v| *v > 0.0)
                .unwrap_or(crate::ws::DEFAULT_REVALIDATE_INTERVAL_SECONDS),
            trusted_proxy_hosts: env_list("TRUSTED_PROXY_HOSTS"),
            cors_origins,
            vapid_public_key: env_str("VAPID_PUBLIC_KEY").unwrap_or_default(),
            vapid_private_key: env_str("VAPID_PRIVATE_KEY").unwrap_or_default(),
            vapid_subject: env_str("VAPID_SUBJECT").unwrap_or_default(),
            smtp_host: env_str("SMTP_HOST").filter(|v| !v.trim().is_empty()),
            smtp_port: env_i64("SMTP_PORT", 587),
            smtp_user: env_str("SMTP_USER"),
            smtp_password: env_str("SMTP_PASSWORD"),
            smtp_from: env_str("SMTP_FROM").unwrap_or_else(|| "alerts@pulsegrid.dev".into()),
            retention_check_results_days: env_i64("RETENTION_CHECK_RESULTS_DAYS", 90),
            retention_synthetic_runs_days: env_i64("RETENTION_SYNTHETIC_RUNS_DAYS", 90),
            retention_webhook_deliveries_days: env_i64("RETENTION_WEBHOOK_DELIVERIES_DAYS", 90),
            retention_notification_deliveries_days: env_i64(
                "RETENTION_NOTIFICATION_DELIVERIES_DAYS",
                90,
            ),
            retention_subscriber_notifications_days: env_i64(
                "RETENTION_SUBSCRIBER_NOTIFICATIONS_DAYS",
                90,
            ),
            retention_anomaly_events_days: env_i64("RETENTION_ANOMALY_EVENTS_DAYS", 90),
            retention_audit_logs_days: env_i64("RETENTION_AUDIT_LOGS_DAYS", 365),
            retention_report_runs_days: env_i64("RETENTION_REPORT_RUNS_DAYS", 180),
            retention_inbound_events_days: env_i64("RETENTION_INBOUND_EVENTS_DAYS", 90),
            retention_external_dependency_events_days: env_i64(
                "RETENTION_EXTERNAL_DEPENDENCY_EVENTS_DAYS",
                90,
            ),
            retention_remediation_runs_days: env_i64("RETENTION_REMEDIATION_RUNS_DAYS", 180),
            retention_agent_investigations_days: env_i64("RETENTION_AGENT_INVESTIGATIONS_DAYS", 90),
            retention_monitor_revisions_days: env_i64("RETENTION_MONITOR_REVISIONS_DAYS", 90),
            retention_browser_runs_days: env_i64("RETENTION_BROWSER_RUNS_DAYS", 30),
            worker_concurrency,
            check_interval_seconds,
            cert_check_interval_seconds,
            worker_id: env_str("WORKER_ID").unwrap_or_default(),
            worker_claim_enabled: env_bool("WORKER_CLAIM_ENABLED", true),
            worker_claim_lease_seconds,
            worker_single_flight_enabled: env_bool("WORKER_SINGLE_FLIGHT_ENABLED", true),
            worker_single_flight_lease_seconds,
            stripe_grace_days,
            billing_dunning_interval_seconds,
            stripe_secret_key: env_str("STRIPE_SECRET_KEY").unwrap_or_default(),
            stripe_webhook_secret: env_str("STRIPE_WEBHOOK_SECRET").unwrap_or_default(),
            stripe_api_version: env_str("STRIPE_API_VERSION")
                .unwrap_or_else(|| "2026-12-16.endive".into()),
            stripe_price_pro_monthly: env_str("STRIPE_PRICE_PRO_MONTHLY").unwrap_or_default(),
            stripe_price_enterprise_monthly: env_str("STRIPE_PRICE_ENTERPRISE_MONTHLY")
                .unwrap_or_default(),
            stripe_price_pro_per_seat_monthly: env_str("STRIPE_PRICE_PRO_PER_SEAT_MONTHLY")
                .unwrap_or_default(),
            stripe_price_enterprise_per_seat_monthly: env_str(
                "STRIPE_PRICE_ENTERPRISE_PER_SEAT_MONTHLY",
            )
            .unwrap_or_default(),
            stripe_trial_days,
            probe_agent_signature_max_skew_seconds,
            probe_agent_enrollment_ttl_hours,
            probe_agent_key_grace_hours,
            agent_llm_api_url: env_str("AGENT_LLM_API_URL").unwrap_or_default(),
            agent_llm_api_key: env_str("AGENT_LLM_API_KEY").unwrap_or_default(),
            agent_llm_model: env_str("AGENT_LLM_MODEL").unwrap_or_else(|| "gpt-4o-mini".into()),
            agent_llm_timeout_seconds: std::env::var("AGENT_LLM_TIMEOUT_SECONDS")
                .ok()
                .and_then(|v| v.trim().parse::<f64>().ok())
                .unwrap_or(15.0),
            ai_first_ui_enabled: env_bool("AI_FIRST_UI_ENABLED", false),
            retention_enabled: env_bool("RETENTION_ENABLED", true),
            retention_dry_run: env_bool("RETENTION_DRY_RUN", false),
            retention_interval_seconds,
            retention_batch_size,
            retention_max_rows_per_org_per_run,
            browser_service_url: env_str("BROWSER_SERVICE_URL")
                .unwrap_or_else(|| "http://browser:9000".into()),
            browser_internal_token: env_str("BROWSER_INTERNAL_TOKEN").unwrap_or_default(),
            self_alert_enabled: env_bool("SELF_ALERT_ENABLED", false),
            self_alert_emails: env_str("SELF_ALERT_EMAILS").unwrap_or_default(),
            self_alert_dry_run: env_bool("SELF_ALERT_DRY_RUN", true),
            self_alert_consecutive_failures,
            self_alert_cooldown_seconds,
            self_alert_max_cycle_seconds,
            self_alert_due_backlog_threshold,
            ssrf: SsrfConfig::from_env(),
        };
        cfg.validate()?;
        Ok(cfg)
    }

    /// LLM synthesis configured for agentic triage: both the endpoint
    /// URL and the API key must be non-blank (mirrors Python
    /// `Settings.agent_llm_configured`).
    pub fn agent_llm_configured(&self) -> bool {
        !self.agent_llm_api_url.trim().is_empty() && !self.agent_llm_api_key.trim().is_empty()
    }

    /// True when LLM calls can be made for an org: either the platform key
    /// (AGENT_LLM_*) is configured, or the org has a BYOK key on file
    /// (`byok_present` — presence of `ai_settings.api_key_hash`). M1 stores
    /// BYOK keys hash-only, so a BYOK-only org records "configured" here
    /// while dispatch still runs on the platform key until BYOK dispatch
    /// ships; callers must keep the deterministic fallback when the platform
    /// key is absent (see `core::llm::LlmConfig::platform`).
    pub fn agent_llm_configured_for_org(&self, byok_present: bool) -> bool {
        self.agent_llm_configured() || byok_present
    }

    /// True outside the development environment set.
    pub fn is_production_like(&self) -> bool {
        !DEV_ENVIRONMENTS.contains(&self.environment.to_ascii_lowercase().as_str())
    }

    fn validate(&self) -> Result<(), String> {
        if self.is_production_like() {
            match &self.secret_key {
                None => {
                    return Err("SECRET_KEY must be set outside development".into());
                }
                // Python validates the stripped key; whitespace padding
                // must not smuggle a short placeholder past the check.
                Some(key) if INSECURE_SECRET_KEYS.contains(&key.trim()) => {
                    return Err("SECRET_KEY is a known insecure placeholder".into());
                }
                Some(key) if key.trim().len() < 32 => {
                    return Err(
                        "SECRET_KEY must be at least 32 characters outside development".into(),
                    );
                }
                _ => {}
            }
            if self
                .mfa_encryption_key
                .as_deref()
                .map(str::trim)
                .is_none_or(str::is_empty)
            {
                return Err(
                    "MFA_ENCRYPTION_KEY is unset; set a Fernet key outside development \
                     (generate with `python -c \"from cryptography.fernet import Fernet; \
                     print(Fernet.generate_key().decode())\"`) — development and tests \
                     derive one from SECRET_KEY instead"
                        .into(),
                );
            }
            if self.cors_origins.iter().any(|o| o == "*") {
                return Err("CORS_ORIGINS must not contain '*' outside development".into());
            }
            for entry in &self.trusted_proxy_hosts {
                if entry == "*" {
                    return Err(
                        "TRUSTED_PROXY_HOSTS must not contain '*' outside development".into(),
                    );
                }
                if let Some((_, prefix)) = entry.rsplit_once('/') {
                    if prefix == "0" {
                        return Err(
                            "TRUSTED_PROXY_HOSTS must not contain a prefixlen-0 CIDR".into()
                        );
                    }
                }
            }
        }
        // Eagerly validate a configured MFA key in every environment so a
        // malformed value fails at startup, not on the first enrollment
        // (mirrors Python `mfa_fernet_key`, called from the validator).
        // Same padded base64url + exactly-32-bytes rule as `core::totp`.
        // Retention windows mirror Python's config validators and
        // `core::retention::WINDOWS` bounds (+ browser 30..=365).
        for (name, value, min, max) in [
            (
                "RETENTION_CHECK_RESULTS_DAYS",
                self.retention_check_results_days,
                30,
                365,
            ),
            (
                "RETENTION_SYNTHETIC_RUNS_DAYS",
                self.retention_synthetic_runs_days,
                30,
                365,
            ),
            (
                "RETENTION_WEBHOOK_DELIVERIES_DAYS",
                self.retention_webhook_deliveries_days,
                30,
                365,
            ),
            (
                "RETENTION_NOTIFICATION_DELIVERIES_DAYS",
                self.retention_notification_deliveries_days,
                30,
                365,
            ),
            (
                "RETENTION_SUBSCRIBER_NOTIFICATIONS_DAYS",
                self.retention_subscriber_notifications_days,
                30,
                365,
            ),
            (
                "RETENTION_ANOMALY_EVENTS_DAYS",
                self.retention_anomaly_events_days,
                30,
                365,
            ),
            (
                "RETENTION_AUDIT_LOGS_DAYS",
                self.retention_audit_logs_days,
                90,
                1825,
            ),
            (
                "RETENTION_REPORT_RUNS_DAYS",
                self.retention_report_runs_days,
                30,
                730,
            ),
            (
                "RETENTION_INBOUND_EVENTS_DAYS",
                self.retention_inbound_events_days,
                30,
                365,
            ),
            (
                "RETENTION_EXTERNAL_DEPENDENCY_EVENTS_DAYS",
                self.retention_external_dependency_events_days,
                30,
                365,
            ),
            (
                "RETENTION_REMEDIATION_RUNS_DAYS",
                self.retention_remediation_runs_days,
                30,
                730,
            ),
            (
                "RETENTION_AGENT_INVESTIGATIONS_DAYS",
                self.retention_agent_investigations_days,
                30,
                365,
            ),
            (
                "RETENTION_MONITOR_REVISIONS_DAYS",
                self.retention_monitor_revisions_days,
                7,
                365,
            ),
            (
                "RETENTION_BROWSER_RUNS_DAYS",
                self.retention_browser_runs_days,
                30,
                365,
            ),
        ] {
            if !(min..=max).contains(&value) {
                return Err(format!("{name} must be between {min} and {max} days"));
            }
        }
        if let Some(key) = self
            .mfa_encryption_key
            .as_deref()
            .map(str::trim)
            .filter(|k| !k.is_empty())
        {
            let decoded = base64::engine::general_purpose::URL_SAFE
                .decode(key)
                .map_err(|_| {
                    "MFA_ENCRYPTION_KEY is not valid base64url; set a Fernet key \
                 (generate with `python -c \"from cryptography.fernet import Fernet; \
                 print(Fernet.generate_key().decode())\"`)"
                        .to_string()
                })?;
            if decoded.len() != 32 {
                return Err(
                    "MFA_ENCRYPTION_KEY must decode to exactly 32 bytes; set a Fernet key \
                     (generate with `python -c \"from cryptography.fernet import Fernet; \
                     print(Fernet.generate_key().decode())\"`)"
                        .into(),
                );
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn defaults_are_unrouted_and_loopback_safe() {
        let cfg = Config::default();
        assert_eq!(cfg.bind.to_string(), DEFAULT_BIND);
        assert!(cfg.api_prefixes.is_empty());
        assert!(!cfg.ssrf.allow_private_targets);
        assert!(cfg.ssrf.allowed_hosts.is_empty());
        assert_eq!(cfg.access_token_expire_minutes, 30);
    }

    #[test]
    fn database_url_scheme_normalization() {
        assert_eq!(
            normalize_database_url("postgresql+asyncpg://u:p@db:5432/app"),
            "postgresql://u:p@db:5432/app"
        );
        assert_eq!(
            normalize_database_url("postgres+psycopg://u:p@db:5432/app"),
            "postgres://u:p@db:5432/app"
        );
        assert_eq!(
            normalize_database_url("postgresql://u:p@db:5432/app"),
            "postgresql://u:p@db:5432/app"
        );
        // Non-Postgres URLs are untouched so connect_pool degrades.
        assert_eq!(
            normalize_database_url("sqlite+aiosqlite:///:memory:"),
            "sqlite+aiosqlite:///:memory:"
        );
    }

    #[test]
    fn dev_allows_missing_secret() {
        let cfg = Config {
            environment: "development".into(),
            secret_key: None,
            ..Config::default()
        };
        assert!(cfg.validate().is_ok());
    }

    /// Padded base64url of 32 bytes (0x07 repeated) — a valid Fernet key.
    const VALID_MFA_KEY: &str = "BwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwcHBwc=";

    #[test]
    fn prod_rejects_weak_and_short_secrets() {
        for bad in [
            None,
            Some("".to_string()),
            Some("change-me".into()),
            Some("short".into()),
        ] {
            let cfg = Config {
                environment: "production".into(),
                secret_key: bad.clone(),
                mfa_encryption_key: Some(VALID_MFA_KEY.into()),
                ..Config::default()
            };
            assert!(cfg.validate().is_err(), "secret {bad:?} must be rejected");
        }
        let cfg = Config {
            environment: "production".into(),
            secret_key: Some("a".repeat(32)),
            mfa_encryption_key: Some(VALID_MFA_KEY.into()),
            ..Config::default()
        };
        assert!(cfg.validate().is_ok());
    }

    #[test]
    fn prod_rejects_wildcard_cors_and_proxy() {
        let base = || Config {
            environment: "production".into(),
            secret_key: Some("a".repeat(32)),
            mfa_encryption_key: Some(VALID_MFA_KEY.into()),
            ..Config::default()
        };
        assert!(Config {
            cors_origins: vec!["*".into()],
            ..base()
        }
        .validate()
        .is_err());
        assert!(Config {
            trusted_proxy_hosts: vec!["*".into()],
            ..base()
        }
        .validate()
        .is_err());
        assert!(Config {
            trusted_proxy_hosts: vec!["0.0.0.0/0".into()],
            ..base()
        }
        .validate()
        .is_err());
        assert!(Config {
            trusted_proxy_hosts: vec!["172.16.0.0/12".into()],
            ..base()
        }
        .validate()
        .is_ok());
    }

    #[test]
    fn prod_requires_mfa_encryption_key() {
        let base = || Config {
            environment: "production".into(),
            secret_key: Some("a".repeat(32)),
            ..Config::default()
        };
        assert!(base().validate().is_err(), "missing key must be rejected");
        assert!(Config {
            mfa_encryption_key: Some(String::new()),
            ..base()
        }
        .validate()
        .is_err());
        assert!(Config {
            mfa_encryption_key: Some("   ".into()),
            ..base()
        }
        .validate()
        .is_err());
        assert!(Config {
            mfa_encryption_key: Some(VALID_MFA_KEY.into()),
            ..base()
        }
        .validate()
        .is_ok());
    }

    #[test]
    fn dev_allows_empty_mfa_encryption_key() {
        let cfg = Config {
            environment: "development".into(),
            mfa_encryption_key: Some(String::new()),
            ..Config::default()
        };
        assert!(cfg.validate().is_ok());
    }

    #[test]
    fn malformed_mfa_encryption_key_rejected_in_all_environments() {
        for env in ["development", "production"] {
            let base = || Config {
                environment: env.into(),
                secret_key: Some("a".repeat(32)),
                ..Config::default()
            };
            // Non-base64url characters.
            assert!(Config {
                mfa_encryption_key: Some("not!base64".into()),
                ..base()
            }
            .validate()
            .is_err());
            // Valid base64url but decodes to 3 bytes, not 32.
            assert!(Config {
                mfa_encryption_key: Some("AQID".into()),
                ..base()
            }
            .validate()
            .is_err());
            // Unpadded 32-byte encoding is rejected: the padded engine
            // (like Python's urlsafe_b64decode) requires padding.
            assert!(Config {
                mfa_encryption_key: Some(VALID_MFA_KEY.trim_end_matches('=').into()),
                ..base()
            }
            .validate()
            .is_err());
            assert!(Config {
                mfa_encryption_key: Some(VALID_MFA_KEY.into()),
                ..base()
            }
            .validate()
            .is_ok());
        }
    }
}
