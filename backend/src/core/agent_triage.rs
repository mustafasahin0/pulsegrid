//! Agentic incident triage: bounded telemetry tools + autonomous
//! actions. Rust port of `backend/app/core/agent_triage.py`.
//!
//! One `agent_investigations` row is one triage run against one incident.
//! A run is synchronous, bounded and read-only: it executes a fixed
//! sequence of telemetry tools over rows scoped to the caller's org,
//! records every tool's outcome as an `agent_investigation_steps` row,
//! synthesizes a root-cause hypothesis, and *proposes* follow-up actions
//! that the agent auto-executes when the org's AI is enabled (the single
//! kill switch is `ai_settings.enabled`).
//!
//! Invariants preserved from the Python engine:
//!
//! * Org scoping in the query, never a post-filter. `check_results` and
//!   `incident_runbook_runs` carry no `org_id`; both are reached only
//!   through an already-org-scoped incident or monitor.
//! * Evidence is scrubbed (secret-named keys masked, URLs stripped,
//!   length/depth capped) before persistence and again before the LLM.
//! * The LLM key never leaves the process: it appears only in the
//!   request header, never in a row, audit entry, or error string.
//!   `fallback_reason` carries an exception *type name* or a short fixed
//!   string, never `str(exc)`.
//! * The configured LLM endpoint passes `ssrf::validate_http_url` and the
//!   DNS-pinning path (in `core::llm`), with redirects disabled and a
//!   64 KiB bounded body read.
//! * Approvals claim `pending -> approved` with one atomic UPDATE so two
//!   writers execute a proposal exactly once; executors park the row as
//!   `failed` before signalling 404/422 so the decision survives the
//!   handler's commit.

use std::collections::HashMap;
use std::time::{Duration, Instant};

use chrono::{DateTime, Utc};
use serde_json::{json, Map, Value};
use sqlx::{Acquire, PgPool, Postgres, Row, Transaction};

use crate::config::Config;
use crate::core::audit::record_audit;
use crate::core::llm::{
    call_llm, clip, estimate_cost_usd, fit_json_entries, LlmConfig, LLM_EVIDENCE_MAX_CHARS,
};
use crate::core::redact::{strip_urls, REDACTED_VALUE};
use crate::core::security::hash_token;

// --- Bounds (mirror backend/app/core/agent_triage.py) ------------------------

const CHECK_HISTORY_LIMIT: i64 = 10;
const CHECK_WINDOW_HOURS: i64 = 24;
const RECENT_DETAIL_LIMIT: usize = 5;
const DEPLOYMENT_WINDOW_HOURS: i64 = 6;
const DEPLOYMENT_LIMIT: i64 = 5;
const DEPENDENCY_LIMIT: i64 = 20;
const ANOMALY_WINDOW_HOURS: i64 = 24;
const ANOMALY_LIMIT: i64 = 5;
const RECURRENCE_WINDOW_DAYS: i64 = 30;
const RECURRENCE_ID_LIMIT: i64 = 5;
const RUNBOOK_SCAN_LIMIT: i64 = 50;
const RUNBOOK_EVIDENCE_LIMIT: usize = 10;
const EVIDENCE_MAX_ITEMS: usize = 12;
const EVIDENCE_STRING_MAX: usize = 400;
const EVIDENCE_MAX_DEPTH: usize = 4;
const STEP_SUMMARY_MAX: usize = 400;
const SUMMARY_MAX: usize = 4000;
const HYPOTHESIS_MAX: usize = 4000;
const PROPOSAL_TITLE_MAX: usize = 255;
const PROPOSAL_RATIONALE_MAX: usize = 1000;
const EXECUTION_RESULT_MAX: usize = 1000;
const ACTION_DESCRIPTION_MAX: usize = 4000;
const INCIDENT_MESSAGE_MAX: usize = 2000;
const CONFIDENCE_MIN: i32 = 35;
const CONFIDENCE_MAX: i32 = 95;
/// M3 commander proposals (silence/escalation/assignment/resolution)
/// join the original four, so the cap covers every proposal a run can
/// generate instead of truncating the tail. Bumped to 9 for the
/// deterministic `run_remediation_action` proposal.
const MAX_PROPOSALS: usize = 9;
/// Silence duration proposed for a flapping monitor.
const PROPOSED_SILENCE_MINUTES: i64 = 60;
/// Recurrence count at which the monitor counts as flapping.
const FLAPPING_RECURRENCE_THRESHOLD: i64 = 2;

const SYNTHESIZE_TOOL: &str = "synthesize_triage";

const SENSITIVE_KEY_PARTS: &[&str] = &[
    "token",
    "secret",
    "password",
    "passwd",
    "apikey",
    "api_key",
    "authorization",
    "cookie",
    "credential",
    "private_key",
    "ingest_token",
];

const LLM_SYSTEM_PROMPT: &str = "You are a site-reliability triage assistant inside PulseGrid, an uptime monitoring SaaS. You are given a bounded, already-redacted telemetry trace for one incident. Reply with a single JSON object and nothing else, using exactly these keys: \"summary\" (2-4 sentences of plain prose describing what the trace shows), \"root_cause_hypothesis\" (1-3 sentences naming the most likely cause and the evidence for it), and \"confidence_score\" (an integer 0-100 for that hypothesis). Never invent telemetry that is not in the trace, never include URLs, tokens, hostnames or credentials, and never propose commands or run remediation: follow-up actions are executed by the autonomous agent.";

// --- Domain errors -----------------------------------------------------------
// Mapped to HTTP status codes by `crate::api::agent_triage`. Core modules
// do not raise HTTP errors, so the engine signals what went wrong and the
// handler decides what it looks like.

#[derive(Debug)]
pub enum AgentTriageError {
    /// The proposal was already decided — the caller gets a 409.
    Conflict(String),
    /// The proposal's target row is gone from this org — 404. The engine
    /// parks the row as `failed` before raising, so the handler commits
    /// that stamp rather than rolling it back.
    TargetMissing(String),
    /// The proposal's payload or target is inconsistent — 422 (parked).
    Invalid(String),
    /// No executor is registered for the proposal's `action_type` — 422.
    Unsupported(String),
    /// Database failure; the handler rolls back and reports 500.
    Db(sqlx::Error),
}

impl From<sqlx::Error> for AgentTriageError {
    fn from(err: sqlx::Error) -> Self {
        AgentTriageError::Db(err)
    }
}

impl AgentTriageError {
    pub fn message(&self) -> &str {
        match self {
            AgentTriageError::Conflict(m)
            | AgentTriageError::TargetMissing(m)
            | AgentTriageError::Invalid(m)
            | AgentTriageError::Unsupported(m) => m,
            AgentTriageError::Db(_) => "Internal server error",
        }
    }
}

// --- Shared shapes -----------------------------------------------------------

/// The org-scoped incident row a run reasons about.
#[derive(Debug, Clone)]
pub struct IncidentInfo {
    pub id: i32,
    pub org_id: i32,
    pub monitor_id: Option<i32>,
    pub title: String,
    pub severity: String,
    pub status: String,
    pub started_at: Option<DateTime<Utc>>,
    pub acknowledged_at: Option<DateTime<Utc>>,
    pub suppressed_by_dependency: Option<bool>,
    pub fingerprint: Option<String>,
}

#[derive(Debug, Clone)]
pub struct ToolResult {
    pub status: String,
    pub summary: String,
    pub evidence: Value,
}

impl ToolResult {
    fn new(status: &str, summary: String, evidence: Value) -> Self {
        Self {
            status: status.to_string(),
            summary,
            evidence,
        }
    }
}

/// One tool's outcome, persisted as an `agent_investigation_steps` row.
/// Shared mutable state for a run: tools are read-only except the
/// synthesizer, which stamps the parent investigation row and inserts
/// proposals. Nothing commits; the handler owns the transaction.
pub struct ToolContext {
    pub org_id: i32,
    pub incident: IncidentInfo,
    pub investigation_id: i32,
    pub results: HashMap<String, ToolResult>,
}

impl ToolContext {
    fn result(&self, name: &str) -> Option<&ToolResult> {
        self.results.get(name)
    }
}

/// Snapshot of the investigation row after a run, for the trigger audit.
#[derive(Debug, Clone)]
pub struct InvestigationSnapshot {
    pub id: i32,
    pub status: String,
    pub provider: String,
    pub model_name: Option<String>,
    pub fallback_reason: Option<String>,
    pub confidence_score: i32,
}

/// A proposal row, as loaded or as left by an auto-execution.
#[derive(Debug, Clone)]
pub struct ProposedAction {
    pub id: i32,
    pub investigation_id: i32,
    pub org_id: i32,
    pub action_type: String,
    pub title: String,
    pub rationale: String,
    pub payload: Value,
    pub status: String,
    pub decided_by_user_id: Option<i32>,
    pub decided_at: Option<DateTime<Utc>>,
    pub execution_result: Option<String>,
    pub executed_resource_id: Option<i32>,
    pub execution_source: String,
    pub created_at: DateTime<Utc>,
}

/// What an auto-executed proposal did, so the caller can finish the audit row.
#[derive(Debug, Clone)]
pub struct ActionOutcome {
    pub action: ProposedAction,
    pub execution_result: String,
    pub executed_resource_id: Option<i32>,
}

// --- Small helpers -----------------------------------------------------------

fn iso(value: Option<DateTime<Utc>>) -> Option<String> {
    value.map(|v| v.to_rfc3339())
}

fn is_sensitive_key(key: &str) -> bool {
    let lowered = key.to_lowercase();
    SENSITIVE_KEY_PARTS
        .iter()
        .any(|part| lowered.contains(part))
}

/// Bound and redact one evidence value before it is persisted.
///
/// Three layers, applied to every string and every container key:
/// 1. Secret-named values are masked with `REDACTED_VALUE`.
/// 2. URLs are stripped from every string (a stored `error_message` can
///    carry a credential-bearing destination, and this trace is
///    member-readable).
/// 3. Everything is length- and depth-capped.
pub fn scrub_evidence(value: Value, depth: usize) -> Value {
    if depth >= EVIDENCE_MAX_DEPTH {
        return Value::String("[depth-limit]".to_string());
    }
    match value {
        Value::Object(map) => {
            let mut scrubbed = Map::new();
            for (index, (key, item)) in map.into_iter().enumerate() {
                if index >= EVIDENCE_MAX_ITEMS {
                    scrubbed.insert("...".to_string(), Value::String("[truncated]".to_string()));
                    break;
                }
                let name = clip(&key, 64);
                scrubbed.insert(
                    name,
                    if is_sensitive_key(&key) {
                        Value::String(REDACTED_VALUE.to_string())
                    } else {
                        scrub_evidence(item, depth + 1)
                    },
                );
            }
            Value::Object(scrubbed)
        }
        Value::Array(items) => {
            let over_limit = items.len() > EVIDENCE_MAX_ITEMS;
            let mut bounded: Vec<Value> = items
                .into_iter()
                .take(EVIDENCE_MAX_ITEMS)
                .map(|item| scrub_evidence(item, depth + 1))
                .collect();
            if over_limit {
                bounded.push(Value::String("[truncated]".to_string()));
            }
            Value::Array(bounded)
        }
        Value::String(text) => {
            let cleaned = clip(&strip_urls(&text), EVIDENCE_STRING_MAX);
            Value::String(cleaned)
        }
        other => other,
    }
}

/// Serialize scrubbed evidence; an empty trace still stores `{}`.
pub fn evidence_json(evidence: &Value) -> String {
    serde_json::to_string(&scrub_evidence(evidence.clone(), 0)).unwrap_or_else(|_| "{}".to_string())
}

fn str_field<'a>(obj: &'a Value, key: &str) -> Option<&'a str> {
    obj.get(key).and_then(Value::as_str)
}

fn int_field(obj: &Value, key: &str) -> i64 {
    obj.get(key).and_then(Value::as_i64).unwrap_or(0)
}

// --- Telemetry tools ---------------------------------------------------------
// Each tool is a pure reader except the synthesizer. None raises for a
// missing precondition — an absent precondition is a `skipped` step.

#[derive(Debug, Clone)]
struct MonitorInfo {
    id: i32,
    name: String,
    monitor_type: String,
    last_status: Option<String>,
}

async fn org_monitor(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ToolContext,
) -> Result<Option<MonitorInfo>, sqlx::Error> {
    let Some(monitor_id) = ctx.incident.monitor_id else {
        return Ok(None);
    };
    let row = sqlx::query(
        "SELECT id, name, monitor_type, last_status FROM monitors \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(monitor_id)
    .bind(ctx.org_id)
    .fetch_optional(&mut **tx)
    .await?;
    Ok(row.map(|r| MonitorInfo {
        id: r.get("id"),
        name: r.get("name"),
        monitor_type: r.get("monitor_type"),
        last_status: r.get("last_status"),
    }))
}

async fn tool_monitor_checks(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ToolContext,
) -> Result<ToolResult, sqlx::Error> {
    let Some(monitor) = org_monitor(tx, ctx).await? else {
        return Ok(ToolResult::new(
            "skipped",
            "No monitor attached to this incident (heartbeat or external), so \
             there is no check history to read."
                .to_string(),
            json!({"monitor_id": Value::Null}),
        ));
    };
    let Some(started) = ctx.incident.started_at else {
        return Ok(ToolResult::new(
            "skipped",
            "The incident has no start time, so there is no window to bound \
             the check history by."
                .to_string(),
            json!({
                "monitor_id": monitor.id,
                "monitor_name": monitor.name,
                "monitor_last_status": monitor.last_status,
            }),
        ));
    };
    // Closed interval [started - 24h, started]: telemetry that post-dates
    // an incident cannot explain it, and the row at the start instant is
    // the check that opened the incident.
    let window_start = started - Duration::from_secs((CHECK_WINDOW_HOURS * 3600) as u64);
    let rows = sqlx::query(
        "SELECT status, region, latency_ms, status_code, error_message, \
         assertion_error, checked_at FROM check_results \
         WHERE monitor_id = $1 AND checked_at >= $2 AND checked_at <= $3 \
         ORDER BY checked_at DESC, id DESC LIMIT $4",
    )
    .bind(monitor.id)
    .bind(window_start)
    .bind(started)
    .bind(CHECK_HISTORY_LIMIT)
    .fetch_all(&mut **tx)
    .await?;

    let mut status_counts: Map<String, Value> = Map::new();
    for row in &rows {
        let status: String = row.get("status");
        let entry = status_counts.entry(status).or_insert(Value::from(0));
        let current = entry.as_i64().unwrap_or(0);
        *entry = Value::from(current + 1);
    }
    let latencies: Vec<i32> = rows
        .iter()
        .filter_map(|r| r.get::<Option<i32>, _>("latency_ms"))
        .collect();
    let mut latest_error = String::new();
    for row in &rows {
        let detail = row
            .get::<Option<String>, _>("error_message")
            .or_else(|| row.get::<Option<String>, _>("assertion_error"));
        if let Some(detail) = detail {
            let status: String = row.get("status");
            latest_error = format!("{status}: {detail}");
            break;
        }
    }
    let down = status_counts
        .get("down")
        .and_then(Value::as_i64)
        .unwrap_or(0);
    let degraded = status_counts
        .get("degraded")
        .and_then(Value::as_i64)
        .unwrap_or(0);
    let up = status_counts.get("up").and_then(Value::as_i64).unwrap_or(0);
    let recent: Vec<Value> = rows
        .iter()
        .take(RECENT_DETAIL_LIMIT)
        .map(|row| {
            json!({
                "status": row.get::<String, _>("status"),
                "region": row.get::<Option<String>, _>("region"),
                "latency_ms": row.get::<Option<i32>, _>("latency_ms"),
                "status_code": row.get::<Option<i32>, _>("status_code"),
                "checked_at": iso(Some(row.get::<DateTime<Utc>, _>("checked_at"))),
            })
        })
        .collect();
    let evidence = json!({
        "monitor_id": monitor.id,
        "monitor_name": monitor.name,
        "monitor_type": monitor.monitor_type,
        // Present state, read off the monitor row — deliberately NOT
        // derived from `rows`, so it stays "as of now" while everything
        // below describes the window before the incident.
        "monitor_last_status": monitor.last_status,
        "check_window_hours": CHECK_WINDOW_HOURS,
        "window": rows.len(),
        "status_counts": Value::Object(status_counts),
        "max_latency_ms": latencies.iter().max().copied(),
        "latest_error": latest_error,
        "recent": recent,
    });
    if rows.is_empty() {
        return Ok(ToolResult::new(
            "completed",
            format!(
                "No check results for '{}' in the {CHECK_WINDOW_HOURS}h before the incident.",
                monitor.name
            ),
            evidence,
        ));
    }
    Ok(ToolResult::new(
        "completed",
        format!(
            "Last {} checks on '{}' before the incident: {down} down, {degraded} degraded, {up} up.",
            rows.len(),
            monitor.name
        ),
        evidence,
    ))
}

async fn tool_deployments(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ToolContext,
) -> Result<ToolResult, sqlx::Error> {
    let Some(started) = ctx.incident.started_at else {
        return Ok(ToolResult::new(
            "skipped",
            "The incident has no start time, so there is no window to search.".to_string(),
            json!({}),
        ));
    };
    let window_start = started - Duration::from_secs((DEPLOYMENT_WINDOW_HOURS * 3600) as u64);
    // Narrow to deployments scoped to one of the incident monitor's
    // services plus org-wide ones (service_id IS NULL), like the
    // deployments correlate endpoint.
    let service_ids: Vec<i32> = if let Some(monitor_id) = ctx.incident.monitor_id {
        sqlx::query_scalar::<_, i32>(
            "SELECT service_id FROM service_monitors WHERE monitor_id = $1",
        )
        .bind(monitor_id)
        .fetch_all(&mut **tx)
        .await?
    } else {
        Vec::new()
    };
    let (sql, bind_services) = if !service_ids.is_empty() {
        (
            "SELECT id, version, environment, status, deployed_at FROM deployments \
             WHERE org_id = $1 AND deployed_at >= $2 AND deployed_at <= $3 \
             AND (service_id IS NULL OR service_id = ANY($4)) \
             ORDER BY deployed_at DESC, id DESC LIMIT $5",
            true,
        )
    } else {
        (
            "SELECT id, version, environment, status, deployed_at FROM deployments \
             WHERE org_id = $1 AND deployed_at >= $2 AND deployed_at <= $3 \
             AND service_id IS NULL \
             ORDER BY deployed_at DESC, id DESC LIMIT $4",
            false,
        )
    };
    let mut query = sqlx::query(sql)
        .bind(ctx.org_id)
        .bind(window_start)
        .bind(started);
    if bind_services {
        query = query.bind(service_ids);
    }
    let rows = query.bind(DEPLOYMENT_LIMIT).fetch_all(&mut **tx).await?;

    let deployment_rows: Vec<Value> = rows
        .iter()
        .map(|row| {
            let deployed_at: Option<DateTime<Utc>> = row.get("deployed_at");
            let minutes_before_incident = deployed_at.map(|deployed_at| {
                // Floor division like Python `// 60`.
                (started - deployed_at).num_seconds().div_euclid(60)
            });
            json!({
                "deployment_id": row.get::<i32, _>("id"),
                "version": row.get::<String, _>("version"),
                "environment": row.get::<String, _>("environment"),
                "status": row.get::<String, _>("status"),
                "deployed_at": iso(deployed_at),
                "minutes_before_incident": minutes_before_incident,
            })
        })
        .collect();
    let evidence = json!({
        "window_hours": DEPLOYMENT_WINDOW_HOURS,
        "deployment_count": rows.len(),
        "deployments": deployment_rows,
    });
    if rows.is_empty() {
        return Ok(ToolResult::new(
            "completed",
            format!("No deployment in the {DEPLOYMENT_WINDOW_HOURS}h before the incident."),
            evidence,
        ));
    }
    let newest = &rows[0];
    Ok(ToolResult::new(
        "completed",
        format!(
            "{} deployment(s) landed in the {DEPLOYMENT_WINDOW_HOURS}h before the incident; most recent is '{}' in {}.",
            rows.len(),
            newest.get::<String, _>("version"),
            newest.get::<String, _>("environment")
        ),
        evidence,
    ))
}

async fn tool_dependencies(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ToolContext,
) -> Result<ToolResult, sqlx::Error> {
    let Some(monitor) = org_monitor(tx, ctx).await? else {
        return Ok(ToolResult::new(
            "skipped",
            "No monitor attached, so there is no dependency graph to walk.".to_string(),
            json!({}),
        ));
    };
    let upstream_ids: Vec<i32> = sqlx::query_scalar::<_, i32>(
        "SELECT depends_on_monitor_id FROM monitor_dependencies \
         WHERE org_id = $1 AND monitor_id = $2 LIMIT $3",
    )
    .bind(ctx.org_id)
    .bind(monitor.id)
    .bind(DEPENDENCY_LIMIT)
    .fetch_all(&mut **tx)
    .await?;
    let upstreams = if upstream_ids.is_empty() {
        Vec::new()
    } else {
        sqlx::query(
            "SELECT id, name, last_status, is_active FROM monitors \
             WHERE org_id = $1 AND id = ANY($2) ORDER BY id",
        )
        .bind(ctx.org_id)
        .bind(upstream_ids)
        .fetch_all(&mut **tx)
        .await?
    };
    let failing: Vec<_> = upstreams
        .iter()
        .filter(|row| {
            let status: Option<String> = row.get("last_status");
            matches!(status.as_deref(), Some("down") | Some("degraded"))
        })
        .collect();
    let evidence = json!({
        "upstream_count": upstreams.len(),
        "failing_upstream_count": failing.len(),
        "failing_upstream": failing.iter().map(|row| {
            json!({
                "monitor_id": row.get::<i32, _>("id"),
                "name": row.get::<String, _>("name"),
                "last_status": row.get::<Option<String>, _>("last_status"),
            })
        }).collect::<Vec<Value>>(),
        "incident_suppressed_by_dependency": ctx.incident.suppressed_by_dependency.unwrap_or(false),
    });
    if upstreams.is_empty() {
        return Ok(ToolResult::new(
            "completed",
            format!("'{}' has no upstream dependencies recorded.", monitor.name),
            evidence,
        ));
    }
    if failing.is_empty() {
        return Ok(ToolResult::new(
            "completed",
            format!(
                "All {} upstream dependency monitor(s) are healthy.",
                upstreams.len()
            ),
            evidence,
        ));
    }
    let names: Vec<String> = failing
        .iter()
        .take(RUNBOOK_EVIDENCE_LIMIT)
        .map(|row| row.get::<String, _>("name"))
        .collect();
    Ok(ToolResult::new(
        "completed",
        format!(
            "{} of {} upstream monitor(s) are not healthy: {}.",
            failing.len(),
            upstreams.len(),
            names.join(", ")
        ),
        evidence,
    ))
}

async fn tool_anomalies_and_recurrence(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ToolContext,
) -> Result<ToolResult, sqlx::Error> {
    let monitor = org_monitor(tx, ctx).await?;
    let fingerprint = ctx.incident.fingerprint.as_deref();
    if monitor.is_none() && fingerprint.is_none_or(str::is_empty) {
        return Ok(ToolResult::new(
            "skipped",
            "No monitor and no recurrence fingerprint, so there is nothing to \
             correlate against."
                .to_string(),
            json!({}),
        ));
    }
    let mut evidence = json!({
        "anomaly_window_hours": ANOMALY_WINDOW_HOURS,
        "anomaly_count": 0,
        "anomalies": [],
        "recurrence_window_days": RECURRENCE_WINDOW_DAYS,
        "recurrence_count": 0,
        "prior_incident_ids": [],
    });

    if let (Some(monitor), Some(started)) = (&monitor, ctx.incident.started_at) {
        let since = started - Duration::from_secs((ANOMALY_WINDOW_HOURS * 3600) as u64);
        let rows = sqlx::query(
            "SELECT id, z_score, observed_value, baseline_mean, status, detected_at \
             FROM anomaly_events \
             WHERE org_id = $1 AND monitor_id = $2 \
             AND detected_at >= $3 AND detected_at <= $4 \
             ORDER BY detected_at DESC, id DESC LIMIT $5",
        )
        .bind(ctx.org_id)
        .bind(monitor.id)
        .bind(since)
        .bind(started)
        .bind(ANOMALY_LIMIT)
        .fetch_all(&mut **tx)
        .await?;
        let anomaly_values: Vec<Value> = rows
            .iter()
            .map(|row| {
                json!({
                    "event_id": row.get::<i32, _>("id"),
                    "z_score": row.get::<f64, _>("z_score"),
                    "observed_value": row.get::<f64, _>("observed_value"),
                    "baseline_mean": row.get::<f64, _>("baseline_mean"),
                    "status": row.get::<String, _>("status"),
                    "detected_at": iso(Some(row.get::<DateTime<Utc>, _>("detected_at"))),
                })
            })
            .collect();
        evidence["anomaly_count"] = Value::from(anomaly_values.len());
        evidence["anomalies"] = Value::Array(anomaly_values);
    }

    if let (Some(fingerprint), Some(started)) = (fingerprint, ctx.incident.started_at) {
        if !fingerprint.is_empty() {
            let recurrence_since =
                started - Duration::from_secs((RECURRENCE_WINDOW_DAYS * 86_400) as u64);
            // Strictly `< started`: a same-fingerprint incident at the exact
            // start instant is simultaneous, not earlier.
            let count: i64 = sqlx::query_scalar(
                "SELECT COUNT(*) FROM incidents \
             WHERE org_id = $1 AND fingerprint = $2 AND id <> $3 \
             AND started_at >= $4 AND started_at < $5",
            )
            .bind(ctx.org_id)
            .bind(fingerprint)
            .bind(ctx.incident.id)
            .bind(recurrence_since)
            .bind(started)
            .fetch_one(&mut **tx)
            .await?;
            let prior_ids: Vec<i32> = sqlx::query_scalar::<_, i32>(
                "SELECT id FROM incidents \
             WHERE org_id = $1 AND fingerprint = $2 AND id <> $3 \
             AND started_at >= $4 AND started_at < $5 \
             ORDER BY started_at DESC, id DESC LIMIT $6",
            )
            .bind(ctx.org_id)
            .bind(fingerprint)
            .bind(ctx.incident.id)
            .bind(recurrence_since)
            .bind(started)
            .bind(RECURRENCE_ID_LIMIT)
            .fetch_all(&mut **tx)
            .await?;
            evidence["recurrence_count"] = Value::from(count);
            evidence["prior_incident_ids"] =
                Value::Array(prior_ids.into_iter().map(Value::from).collect());
        }
    }

    let anomaly_count = evidence["anomaly_count"].as_i64().unwrap_or(0);
    let recurrence_count = evidence["recurrence_count"].as_i64().unwrap_or(0);
    let mut parts: Vec<String> = Vec::new();
    if anomaly_count > 0 {
        parts.push(format!("{anomaly_count} anomaly event(s) in the window"));
    }
    if recurrence_count > 0 {
        parts.push(format!(
            "{recurrence_count} prior incident(s) share this fingerprint \
             in {RECURRENCE_WINDOW_DAYS} days"
        ));
    }
    if parts.is_empty() {
        return Ok(ToolResult::new(
            "completed",
            "No anomaly events and no recurring incidents found for this window.".to_string(),
            evidence,
        ));
    }
    Ok(ToolResult::new(
        "completed",
        format!("{}.", parts.join("; ")),
        evidence,
    ))
}

async fn tool_match_runbooks(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ToolContext,
) -> Result<ToolResult, sqlx::Error> {
    let Some(monitor) = org_monitor(tx, ctx).await? else {
        return Ok(ToolResult::new(
            "skipped",
            "No monitor attached, and runbooks are matched by their trigger \
             monitor, so there is nothing to match."
                .to_string(),
            json!({}),
        ));
    };
    let rows = sqlx::query(
        "SELECT id, name, auto_attach FROM runbooks \
         WHERE org_id = $1 AND trigger_monitor_id = $2 \
         ORDER BY id LIMIT $3",
    )
    .bind(ctx.org_id)
    .bind(monitor.id)
    .bind(RUNBOOK_SCAN_LIMIT)
    .fetch_all(&mut **tx)
    .await?;
    // `incident_runbook_runs` has no `org_id`; it is reached through the
    // already-org-scoped `incident_id`.
    let attached: Vec<i32> = sqlx::query_scalar::<_, i32>(
        "SELECT runbook_id FROM incident_runbook_runs WHERE incident_id = $1",
    )
    .bind(ctx.incident.id)
    .fetch_all(&mut **tx)
    .await?;
    let attached_set: std::collections::HashSet<i32> = attached.into_iter().collect();
    let candidates = rows
        .iter()
        .filter(|row| !attached_set.contains(&row.get::<i32, _>("id")))
        .count();
    let evidence = json!({
        "candidate_count": candidates,
        "already_attached_count": rows.len() - candidates,
        "runbooks": rows.iter().take(RUNBOOK_EVIDENCE_LIMIT).map(|row| {
            let id = row.get::<i32, _>("id");
            json!({
                "runbook_id": id,
                "name": row.get::<String, _>("name"),
                "auto_attach": row.get::<bool, _>("auto_attach"),
                "already_attached": attached_set.contains(&id),
            })
        }).collect::<Vec<Value>>(),
    });
    if rows.is_empty() {
        return Ok(ToolResult::new(
            "completed",
            format!("No runbook is configured to trigger on '{}'.", monitor.name),
            evidence,
        ));
    }
    Ok(ToolResult::new(
        "completed",
        format!(
            "{} runbook(s) trigger on '{}' ({} not yet attached).",
            rows.len(),
            monitor.name,
            candidates
        ),
        evidence,
    ))
}

// --- Synthesis ------------------------------------------------------------------

#[derive(Debug, Default, Clone)]
struct Signals {
    monitor_name: Option<String>,
    check_window: i64,
    down: i64,
    degraded: i64,
    deployments: i64,
    newest_deployment: Option<String>,
    newest_deployment_environment: Option<String>,
    upstream_total: i64,
    upstream_failing: Vec<String>,
    anomaly_count: i64,
    peak_z_score: Option<f64>,
    recurrence_count: i64,
}

/// Flatten the collected tool results into `Signals`. Only `completed`
/// tools contribute.
fn collect_signals(ctx: &ToolContext) -> Signals {
    let mut signals = Signals::default();
    if let Some(checks) = ctx.result("inspect_monitor_checks") {
        if checks.status == "completed" {
            let counts = checks
                .evidence
                .get("status_counts")
                .cloned()
                .unwrap_or(json!({}));
            signals.monitor_name = str_field(&checks.evidence, "monitor_name").map(str::to_string);
            signals.check_window = int_field(&checks.evidence, "window");
            signals.down = int_field(&counts, "down");
            signals.degraded = int_field(&counts, "degraded");
        }
    }
    if let Some(deployments) = ctx.result("correlate_deployments") {
        if deployments.status == "completed" {
            let rows = deployments
                .evidence
                .get("deployments")
                .cloned()
                .unwrap_or(json!([]));
            signals.deployments = int_field(&deployments.evidence, "deployment_count");
            if let Some(first) = rows.as_array().and_then(|arr| arr.first()) {
                signals.newest_deployment = str_field(first, "version").map(str::to_string);
                signals.newest_deployment_environment =
                    str_field(first, "environment").map(str::to_string);
            }
        }
    }
    if let Some(dependencies) = ctx.result("check_dependencies") {
        if dependencies.status == "completed" {
            signals.upstream_total = int_field(&dependencies.evidence, "upstream_count");
            signals.upstream_failing = dependencies
                .evidence
                .get("failing_upstream")
                .and_then(Value::as_array)
                .map(|arr| {
                    arr.iter()
                        .filter_map(|row| str_field(row, "name").map(str::to_string))
                        .collect()
                })
                .unwrap_or_default();
        }
    }
    if let Some(anomalies) = ctx.result("detect_anomalies_and_recurrence") {
        if anomalies.status == "completed" {
            signals.anomaly_count = int_field(&anomalies.evidence, "anomaly_count");
            signals.recurrence_count = int_field(&anomalies.evidence, "recurrence_count");
            let z_scores: Vec<f64> = anomalies
                .evidence
                .get("anomalies")
                .and_then(Value::as_array)
                .map(|arr| {
                    arr.iter()
                        .filter_map(|row| row.get("z_score").and_then(Value::as_f64))
                        .collect()
                })
                .unwrap_or_default();
            if !z_scores.is_empty() {
                signals.peak_z_score =
                    Some(z_scores.iter().map(|z| z.abs()).fold(f64::NAN, f64::max));
            }
        }
    }
    signals
}

fn deterministic_synthesis(incident: &IncidentInfo, signals: &Signals) -> (String, String, i32) {
    let subject = signals
        .monitor_name
        .as_deref()
        .unwrap_or("the incident's monitor");
    let mut sentences: Vec<String> = vec![format!(
        "Incident '{}' is {} at {} severity.",
        incident.title, incident.status, incident.severity
    )];
    if signals.check_window != 0 {
        sentences.push(format!(
            "Of the {} checks on '{}' before the incident, {} failed and {} were degraded.",
            signals.check_window, subject, signals.down, signals.degraded
        ));
    } else if signals.monitor_name.is_some() {
        sentences.push(format!(
            "'{}' has no check history in the examined window.",
            signals.monitor_name.as_deref().unwrap_or_default()
        ));
    }
    if signals.deployments != 0 {
        sentences.push(format!(
            "{} deployment(s) landed in the {DEPLOYMENT_WINDOW_HOURS}h before the incident, most recently '{}' in {}.",
            signals.deployments,
            signals.newest_deployment.as_deref().unwrap_or(""),
            signals.newest_deployment_environment.as_deref().unwrap_or("")
        ));
    }
    if signals.upstream_total != 0 {
        if !signals.upstream_failing.is_empty() {
            sentences.push(format!(
                "{} of {} upstream monitor(s) are unhealthy: {}.",
                signals.upstream_failing.len(),
                signals.upstream_total,
                signals.upstream_failing
                    [..signals.upstream_failing.len().min(RUNBOOK_EVIDENCE_LIMIT)]
                    .join(", ")
            ));
        } else {
            sentences.push(format!(
                "All {} upstream monitor(s) are healthy.",
                signals.upstream_total
            ));
        }
    }
    if signals.anomaly_count != 0 {
        let peak = match signals.peak_z_score {
            Some(z) => format!(" (peak z-score {z:.1})"),
            None => String::new(),
        };
        sentences.push(format!(
            "{} anomaly event(s) were detected for this monitor in the {ANOMALY_WINDOW_HOURS}h before the incident{peak}.",
            signals.anomaly_count
        ));
    }
    if signals.recurrence_count != 0 {
        sentences.push(format!(
            "{} prior incident(s) share this fingerprint in the {RECURRENCE_WINDOW_DAYS} days before this incident.",
            signals.recurrence_count
        ));
    }

    let (hypothesis, mut confidence) = if !signals.upstream_failing.is_empty() {
        (
            format!(
                "Upstream dependency monitor(s) {} are unhealthy while '{}' is affected, so the outage is most likely downstream of that dependency rather than inside this service.",
                signals.upstream_failing[..signals.upstream_failing.len().min(RUNBOOK_EVIDENCE_LIMIT)].join(", "),
                subject
            ),
            60,
        )
    } else if let Some(deployment) = &signals.newest_deployment {
        (
            format!(
                "Release '{deployment}' ({}) landed inside the {DEPLOYMENT_WINDOW_HOURS}h before the incident and this monitor is covered by that service, so a bad release is the leading suspect until the deployment is ruled out.",
                signals.newest_deployment_environment.as_deref().unwrap_or("")
            ),
            65,
        )
    } else if signals.check_window != 0 && signals.down == signals.check_window {
        (
            format!(
                "Every check in the examined window failed for '{subject}', which points at a full outage of this service rather than a partial degradation; deployment and dependency evidence did not corroborate an external cause."
            ),
            55,
        )
    } else if signals.anomaly_count != 0 {
        (
            format!(
                "'{subject}' tripped anomaly rules {} time(s) in the {ANOMALY_WINDOW_HOURS}h before the incident, so a latency or error-rate shift preceded the incident and is worth correlating with the change history.",
                signals.anomaly_count
            ),
            50,
        )
    } else if signals.check_window != 0 && (signals.down != 0 || signals.degraded != 0) {
        (
            format!(
                "'{subject}' is failing some checks ({} down, {} degraded) without a correlated deployment or upstream failure, so the cause is likely local to this service.",
                signals.down, signals.degraded
            ),
            45,
        )
    } else if signals.recurrence_count != 0 {
        (
            format!(
                "This incident matches {} earlier incident(s) by fingerprint, so it is a known recurring pattern rather than a new failure mode.",
                signals.recurrence_count
            ),
            45,
        )
    } else {
        (
            "No corroborating telemetry signal was found for this incident in \
             the examined window, so the root cause is still unknown; widen \
             the investigation manually."
                .to_string(),
            CONFIDENCE_MIN,
        )
    };

    if signals.deployments != 0 && signals.upstream_failing.is_empty() {
        confidence += 15;
    }
    if signals.anomaly_count != 0 {
        confidence += (signals.anomaly_count * 8).min(15) as i32;
    }
    if signals.recurrence_count != 0 {
        confidence += (signals.recurrence_count * 5).min(10) as i32;
    }
    if signals.check_window != 0 && signals.down != 0 {
        confidence += (signals.down * 5).min(15) as i32;
    }
    let confidence = confidence.clamp(CONFIDENCE_MIN, CONFIDENCE_MAX);
    (
        clip(&sentences.join(" "), SUMMARY_MAX),
        clip(&hypothesis, HYPOTHESIS_MAX),
        confidence,
    )
}

#[derive(Debug, Clone)]
struct ProposalSpec {
    action_type: String,
    title: String,
    rationale: String,
    payload: Value,
}

/// The org's AI settings row, reduced to what the commander needs.
/// `None` when no row exists or the lookup fails — callers treat both
/// as "AI not configured for this org" and stay fail-open.
#[derive(Debug, Clone)]
pub(crate) struct AiSettingsSnapshot {
    pub(crate) enabled: bool,
    model: String,
}

pub(crate) async fn load_ai_settings(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
) -> Option<AiSettingsSnapshot> {
    // SAVEPOINT-guarded: a PostgreSQL error (e.g. the `ai_settings`
    // table absent from a partial schema) aborts the enclosing
    // transaction, so a fail-open `.ok()` alone would poison the
    // caller's run. Rolling back the savepoint leaves it usable.
    let mut nested = tx.begin().await.ok()?;
    let row = sqlx::query("SELECT enabled, model FROM ai_settings WHERE org_id = $1")
        .bind(org_id)
        .fetch_optional(&mut *nested)
        .await;
    match row {
        Ok(Some(row)) => {
            let snapshot = AiSettingsSnapshot {
                enabled: row.get("enabled"),
                model: row.get("model"),
            };
            nested.commit().await.ok()?;
            Some(snapshot)
        }
        Ok(None) => {
            let _ = nested.rollback().await;
            None
        }
        Err(_) => {
            let _ = nested.rollback().await;
            None
        }
    }
}

/// Extra live facts the commander proposals need beyond the tool trace:
/// the monitor's escalation policy, the monitor's latest check status,
/// and a human assignment candidate. Loaded org-scoped; any lookup
/// failure yields `None` fields so generation degrades gracefully
/// instead of failing the run.
#[derive(Debug, Default, Clone)]
struct CommanderContext {
    escalation_policy_id: Option<i32>,
    latest_check_status: Option<String>,
    assignment_user_id: Option<i32>,
    /// Lowest-id enabled `webhook`/`incident_opened` action matching
    /// this incident's monitor (or org-wide when the incident has no
    /// monitor), as `(action_id, name)`. Locator only — the executor
    /// re-loads the row org-scoped before queueing a fire.
    remediation_action: Option<(i32, String)>,
}

async fn load_commander_context(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    monitor_id: Option<i32>,
) -> CommanderContext {
    // Remediation probe first: org-wide actions match even when the
    // incident has no monitor (heartbeat incidents), unlike the
    // monitor-specific probes below.
    let mut context = CommanderContext::default();
    if let Ok(mut nested) = tx.begin().await {
        let result = sqlx::query_as::<_, (i32, String)>(
            "SELECT id, name FROM remediation_actions \
             WHERE org_id = $1 AND enabled IS TRUE \
             AND trigger = 'incident_opened' AND action_type = 'webhook' \
             AND (monitor_id IS NULL OR ($2::integer IS NOT NULL AND monitor_id = $2)) \
             ORDER BY id LIMIT 1",
        )
        .bind(org_id)
        .bind(monitor_id)
        .fetch_optional(&mut *nested)
        .await;
        match result {
            Ok(value) => {
                let _ = nested.commit().await;
                context.remediation_action = value;
            }
            Err(_) => {
                let _ = nested.rollback().await;
            }
        }
    }
    let Some(monitor_id) = monitor_id else {
        return context;
    };
    // Each probe runs in its own SAVEPOINT: a PostgreSQL error aborts
    // the enclosing transaction, so a fail-open read against a missing
    // column/table must roll back to its savepoint instead of
    // poisoning the caller's run. `None` covers "no row", "no policy"
    // (NULL decodes as an error under `i32`), and "probe failed".
    if let Ok(mut nested) = tx.begin().await {
        let result = sqlx::query_scalar::<_, i32>(
            "SELECT escalation_policy_id FROM monitors WHERE id = $1 AND org_id = $2",
        )
        .bind(monitor_id)
        .bind(org_id)
        .fetch_optional(&mut *nested)
        .await;
        match result {
            Ok(value) => {
                let _ = nested.commit().await;
                context.escalation_policy_id = value;
            }
            Err(_) => {
                let _ = nested.rollback().await;
            }
        }
    }
    if let Ok(mut nested) = tx.begin().await {
        let result = sqlx::query_scalar::<_, String>(
            "SELECT status FROM check_results WHERE monitor_id = $1 \
             ORDER BY checked_at DESC, id DESC LIMIT 1",
        )
        .bind(monitor_id)
        .fetch_optional(&mut *nested)
        .await;
        match result {
            Ok(value) => {
                let _ = nested.commit().await;
                context.latest_check_status = value;
            }
            Err(_) => {
                let _ = nested.rollback().await;
            }
        }
    }
    // Prefer an owner, then an admin, then any member: the commander
    // slot should go to the most accountable human on record.
    if let Ok(mut nested) = tx.begin().await {
        let result = sqlx::query_scalar::<_, i32>(
            "SELECT user_id FROM memberships WHERE org_id = $1 \
             ORDER BY CASE role WHEN 'owner' THEN 0 WHEN 'admin' THEN 1 ELSE 2 END, \
             user_id ASC LIMIT 1",
        )
        .bind(org_id)
        .fetch_optional(&mut *nested)
        .await;
        match result {
            Ok(value) => {
                let _ = nested.commit().await;
                context.assignment_user_id = value;
            }
            Err(_) => {
                let _ = nested.rollback().await;
            }
        }
    }
    context
}

/// Turn the collected facts into typed proposals, ordered acknowledge,
/// post-update, silence, escalation, assignment, resolution,
/// create-action-item, attach-runbook. The LLM may replace the
/// *narrative* but never the proposals.
///
/// Commander proposals (M3) are generated for auto-execution when the
/// org's AI is enabled: silence/escalation/assignment/resolution run
/// through the same atomic claim + revalidating executors as the
/// original acknowledge/post-update pair, gated only by the builder
/// preconditions below (e.g. resolution requires the latest check to
/// be `up`).
fn build_proposals(
    ctx: &ToolContext,
    signals: &Signals,
    commander: &CommanderContext,
    hypothesis: &str,
    confidence: i32,
) -> Vec<ProposalSpec> {
    let incident = &ctx.incident;
    let resolved = incident.status == "resolved";
    let mut proposals: Vec<ProposalSpec> = Vec::new();

    if incident.acknowledged_at.is_none() && !resolved {
        proposals.push(ProposalSpec {
            action_type: "acknowledge_incident".to_string(),
            title: "Acknowledge this incident".to_string(),
            rationale: clip(
                "The incident is still unacknowledged, so no owner is \
                 currently on record for it.",
                PROPOSAL_RATIONALE_MAX,
            ),
            payload: json!({}),
        });
    }

    if !resolved {
        proposals.push(ProposalSpec {
            action_type: "post_incident_update".to_string(),
            title: "Post the triage summary to the incident timeline".to_string(),
            rationale: clip(
                "Records what the agent found on the incident timeline so \
                 the next responder does not repeat the investigation.",
                PROPOSAL_RATIONALE_MAX,
            ),
            payload: json!({"message": clip(hypothesis, INCIDENT_MESSAGE_MAX)}),
        });
    }

    // Pre-configured remediation: queue a fire of an enabled
    // webhook/incident_opened action for this monitor (or org-wide).
    // Deterministic and locator-only — the LLM never sees URLs, and
    // the executor re-validates the row org-scoped before queueing.
    // Inserted early so it survives `truncate`.
    if !resolved {
        if let Some((action_id, name)) = &commander.remediation_action {
            proposals.push(ProposalSpec {
                action_type: "run_remediation_action".to_string(),
                title: clip(
                    &format!("Run remediation action '{name}'"),
                    PROPOSAL_TITLE_MAX,
                ),
                rationale: clip(
                    "A remediation action is pre-configured and enabled for \
                     this monitor; running it is SSRF-pinned and \
                     cooldown/reservation-guarded like the event-driven fire.",
                    PROPOSAL_RATIONALE_MAX,
                ),
                payload: json!({ "action_id": action_id }),
            });
        }
    }

    // Flapping monitor: a short silence stops alert spam while the
    // incident is worked. Auto-executed when AI is enabled.
    if !resolved
        && signals.recurrence_count >= FLAPPING_RECURRENCE_THRESHOLD
        && incident.monitor_id.is_some()
    {
        proposals.push(ProposalSpec {
            action_type: "propose_silence".to_string(),
            title: clip(
                &format!(
                    "Silence alerts for {} for {} minutes",
                    signals.monitor_name.as_deref().unwrap_or("this monitor"),
                    PROPOSED_SILENCE_MINUTES
                ),
                PROPOSAL_TITLE_MAX,
            ),
            rationale: clip(
                &format!(
                    "This incident matches {} prior incident(s) by fingerprint, \
                     so the monitor is flapping; a short silence keeps the \
                     page from re-firing until a human takes ownership.",
                    signals.recurrence_count
                ),
                PROPOSAL_RATIONALE_MAX,
            ),
            payload: json!({
                "monitor_id": incident.monitor_id,
                "minutes": PROPOSED_SILENCE_MINUTES,
                "reason": clip(hypothesis, 500),
            }),
        });
    }

    // Critical + unacknowledged + policy configured: advance one
    // escalation step. Auto-executed when AI is enabled.
    if !resolved
        && incident.severity == "critical"
        && incident.acknowledged_at.is_none()
        && commander.escalation_policy_id.is_some()
    {
        proposals.push(ProposalSpec {
            action_type: "propose_escalation".to_string(),
            title: "Escalate this critical incident one step".to_string(),
            rationale: clip(
                "A critical incident is still unacknowledged and the monitor \
                 has an escalation policy; advancing one step pages the next \
                 tier instead of waiting for the policy timer.",
                PROPOSAL_RATIONALE_MAX,
            ),
            payload: json!({
                "escalation_policy_id": commander.escalation_policy_id,
            }),
        });
    }

    // Unassigned commander slot: propose the most accountable human.
    if !resolved && commander.assignment_user_id.is_some() {
        proposals.push(ProposalSpec {
            action_type: "propose_assignment".to_string(),
            title: "Assign a commander to this incident".to_string(),
            rationale: clip(
                "No incident commander is recorded for this incident yet; \
                 assigning one makes ownership explicit before further \
                 action.",
                PROPOSAL_RATIONALE_MAX,
            ),
            payload: json!({
                "user_id": commander.assignment_user_id,
                "role": "commander",
            }),
        });
    }

    // Latest check recovered but the incident is still open: propose
    // resolution. Auto-executed when AI is enabled; the builder
    // precondition (latest check `up`) plus the executor's conditional
    // `status != 'resolved'` update are the safety rails.
    if !resolved && commander.latest_check_status.as_deref() == Some("up") {
        proposals.push(ProposalSpec {
            action_type: "propose_resolution".to_string(),
            title: "Resolve this incident — the monitor is reporting up".to_string(),
            rationale: clip(
                "The monitor's most recent check is 'up' while this incident \
                 is still open, so the failure appears to have cleared. \
                 Auto-resolution requires the latest check to be up.",
                PROPOSAL_RATIONALE_MAX,
            ),
            payload: json!({}),
        });
    }

    let item_title = if let Some(first) = signals.upstream_failing.first() {
        format!(
            "Check the unhealthy upstream dependency '{first}' behind {}",
            signals.monitor_name.as_deref().unwrap_or("this monitor")
        )
    } else if let Some(deployment) = &signals.newest_deployment {
        format!("Review release '{deployment}' against this incident")
    } else {
        format!("Confirm the root cause of incident #{}", incident.id)
    };
    proposals.push(ProposalSpec {
        action_type: "create_action_item".to_string(),
        title: clip(&item_title, PROPOSAL_TITLE_MAX),
        rationale: clip(
            &format!(
                "Agent confidence {confidence}/100. Keeps the follow-up \
                 visible in the action-item queue instead of only in this \
                 triage run."
            ),
            PROPOSAL_RATIONALE_MAX,
        ),
        payload: json!({
            "title": clip(&item_title, PROPOSAL_TITLE_MAX),
            "description": clip(
                &format!(
                    "Agent triage hypothesis: {hypothesis}\n\nEvidence window: {} check(s), {} deployment(s) in {DEPLOYMENT_WINDOW_HOURS}h, {} unhealthy upstream monitor(s), {} anomaly event(s).",
                    signals.check_window,
                    signals.deployments,
                    signals.upstream_failing.len(),
                    signals.anomaly_count
                ),
                ACTION_DESCRIPTION_MAX
            ),
            "priority": if incident.severity == "critical" || confidence >= 75 {
                "high"
            } else {
                "medium"
            },
        }),
    });

    if let Some(match_result) = ctx.result("match_runbooks") {
        if match_result.status == "completed" {
            if let Some(rows) = match_result
                .evidence
                .get("runbooks")
                .and_then(Value::as_array)
            {
                for row in rows {
                    if row
                        .get("already_attached")
                        .and_then(Value::as_bool)
                        .unwrap_or(false)
                    {
                        continue;
                    }
                    let Some(runbook_id) = row.get("runbook_id").and_then(Value::as_i64) else {
                        continue;
                    };
                    let name = row
                        .get("name")
                        .and_then(Value::as_str)
                        .map(|n| clip(n, 120))
                        .filter(|n| !n.is_empty())
                        .unwrap_or_else(|| format!("runbook #{runbook_id}"));
                    proposals.push(ProposalSpec {
                        action_type: "attach_runbook".to_string(),
                        title: clip(&format!("Attach runbook '{name}'"), PROPOSAL_TITLE_MAX),
                        rationale: clip(
                            &format!(
                                "'{name}' is configured to trigger on this \
                                 incident's monitor and is not attached yet."
                            ),
                            PROPOSAL_RATIONALE_MAX,
                        ),
                        payload: json!({"runbook_id": runbook_id}),
                    });
                    break;
                }
            }
        }
    }

    proposals.truncate(MAX_PROPOSALS);
    proposals
}

// --- LLM synthesis -------------------------------------------------------------
// The configured URL passes `ssrf::validate_http_url` and the DNS-pinning
// path, which re-resolves the host, validates the resolved address, and
// sends the request to that IP with the original `Host` header. Redirects
// are not followed.

fn llm_user_prompt(ctx: &ToolContext, det_summary: &str, det_hypothesis: &str) -> String {
    let incident = &ctx.incident;
    let mut base = Map::new();
    base.insert(
        "incident".to_string(),
        json!({
            "id": incident.id,
            "title": clip(&incident.title, 255),
            "severity": incident.severity,
            "status": incident.status,
            "started_at": iso(incident.started_at),
            "acknowledged": incident.acknowledged_at.is_some(),
            "suppressed_by_dependency": incident.suppressed_by_dependency.unwrap_or(false),
        }),
    );
    base.insert(
        "deterministic_baseline".to_string(),
        json!({
            "summary": det_summary,
            "root_cause_hypothesis": det_hypothesis,
        }),
    );
    // Insertion order: tools ran in fixed sequence, and `results` is a
    // HashMap, so iterate the canonical tool order instead. Each entry
    // is scrubbed before it can enter the prompt; fitting drops an
    // entry whole when it exceeds the evidence budget.
    let mut entries: Vec<(String, Value)> = Vec::new();
    for name in [
        "inspect_monitor_checks",
        "correlate_deployments",
        "check_dependencies",
        "detect_anomalies_and_recurrence",
        "match_runbooks",
    ] {
        let Some(result) = ctx.result(name) else {
            continue;
        };
        entries.push((
            name.to_string(),
            scrub_evidence(
                json!({
                    "status": result.status,
                    "summary": result.summary,
                    "evidence": result.evidence,
                }),
                0,
            ),
        ));
    }
    fit_json_entries(Value::Object(base), entries, LLM_EVIDENCE_MAX_CHARS)
}

async fn tool_synthesize(
    tx: &mut Transaction<'_, Postgres>,
    config: &Config,
    ctx: &mut ToolContext,
) -> Result<ToolResult, sqlx::Error> {
    let signals = collect_signals(ctx);
    let (det_summary, det_hypothesis, mut confidence) =
        deterministic_synthesis(&ctx.incident, &signals);
    let mut summary = det_summary;
    let mut hypothesis = det_hypothesis;
    let mut provider = "deterministic".to_string();
    let mut model_name: Option<String> = None;
    let mut fallback_reason: Option<String> = None;
    let mut llm_attempted = false;

    if let Some(llm_config) = LlmConfig::platform(config) {
        llm_attempted = true;
        let outcome = call_llm(
            &llm_config,
            LLM_SYSTEM_PROMPT,
            &llm_user_prompt(ctx, &summary, &hypothesis),
        )
        .await;
        // Metering is best-effort: a missing/failing `ai_runs` write
        // must never break triage (M1, D4).
        let meter_model = outcome
            .model
            .clone()
            .filter(|m| !m.trim().is_empty())
            .unwrap_or_else(|| llm_config.model.clone());
        let _ = sqlx::query(
            "INSERT INTO ai_runs (org_id, kind, model, prompt_tokens, completion_tokens, \
             total_tokens, cost_estimate, fallback_reason) \
             VALUES ($1, 'triage', $2, $3, $4, $5, $6, $7)",
        )
        .bind(ctx.org_id)
        .bind(&meter_model)
        .bind(outcome.prompt_tokens.unwrap_or(0))
        .bind(outcome.completion_tokens.unwrap_or(0))
        .bind(outcome.total_tokens.unwrap_or(0))
        .bind(estimate_cost_usd(
            &meter_model,
            outcome.prompt_tokens,
            outcome.completion_tokens,
        ))
        .bind(if outcome.ok {
            None
        } else {
            Some(outcome.reason.clone())
        })
        .execute(&mut **tx)
        .await;
        if outcome.ok {
            provider = "llm".to_string();
            summary = outcome.summary;
            hypothesis = outcome.hypothesis;
            confidence = outcome.confidence;
            model_name = outcome.model.filter(|m| !m.trim().is_empty()).or_else(|| {
                let m = config.agent_llm_model.trim();
                if m.is_empty() {
                    None
                } else {
                    Some(m.to_string())
                }
            });
        } else {
            fallback_reason = Some(outcome.reason);
        }
    }

    sqlx::query(
        "UPDATE agent_investigations SET provider = $1, model_name = $2, \
         fallback_reason = $3, summary = $4, root_cause_hypothesis = $5, \
         confidence_score = $6 WHERE id = $7 AND org_id = $8",
    )
    .bind(&provider)
    .bind(&model_name)
    .bind(&fallback_reason)
    .bind(&summary)
    .bind(&hypothesis)
    .bind(confidence)
    .bind(ctx.investigation_id)
    .bind(ctx.org_id)
    .execute(&mut **tx)
    .await?;

    // Commander context + AI settings drive proposal generation and
    // auto-execution. Both lookups are fail-open: a missing
    // table/row degrades to "no commander proposals, no auto-execution".
    let ai_settings = load_ai_settings(&mut *tx, ctx.org_id).await;
    let commander = load_commander_context(&mut *tx, ctx.org_id, ctx.incident.monitor_id).await;
    let proposals = build_proposals(ctx, &signals, &commander, &hypothesis, confidence);
    let mut inserted: Vec<(i32, String)> = Vec::new();
    for spec in &proposals {
        let payload_json = serde_json::to_string(&spec.payload).unwrap_or_else(|_| "{}".into());
        let action_id: i32 = sqlx::query_scalar(
            "INSERT INTO agent_proposed_actions \
             (investigation_id, org_id, action_type, title, rationale, payload_json, status) \
             VALUES ($1, $2, $3, $4, $5, $6, 'pending') RETURNING id",
        )
        .bind(ctx.investigation_id)
        .bind(ctx.org_id)
        .bind(clip(&spec.action_type, 64))
        .bind(clip(&spec.title, PROPOSAL_TITLE_MAX))
        .bind(clip(&spec.rationale, PROPOSAL_RATIONALE_MAX))
        .bind(payload_json)
        .fetch_one(&mut **tx)
        .await?;
        inserted.push((action_id, spec.action_type.clone()));
    }

    // D4 metering for the no-LLM path: when AI is enabled for the org
    // but no platform key is configured, still record the run with a
    // fixed fallback reason so usage is visible. Best-effort only.
    if !llm_attempted {
        if let Some(settings) = &ai_settings {
            if settings.enabled {
                // SAVEPOINT-guarded: metering must never poison the run.
                if let Ok(mut nested) = tx.begin().await {
                    let result = sqlx::query(
                        "INSERT INTO ai_runs (org_id, kind, model, prompt_tokens, \
                         completion_tokens, total_tokens, cost_estimate, fallback_reason) \
                         VALUES ($1, 'triage', $2, 0, 0, 0, NULL, 'llm_not_configured')",
                    )
                    .bind(ctx.org_id)
                    .bind(&settings.model)
                    .execute(&mut *nested)
                    .await;
                    if result.is_ok() {
                        let _ = nested.commit().await;
                    } else {
                        let _ = nested.rollback().await;
                    }
                }
            }
        }
    }

    // Full-automatic execution: every proposal inserted by this run is
    // claimed and executed, but only when the org explicitly enabled AI
    // (the single kill switch). When disabled, proposals stay `pending`
    // for visibility. Auto-execution never fails the run: a per-action
    // error is logged and the proposal is parked as `failed`.
    if ai_settings.as_ref().map(|s| s.enabled).unwrap_or(false) {
        auto_execute_all(tx, ctx, &inserted, &provider, &model_name, confidence).await;
        // Self-heal pre-autonomy pending rows for this incident (e.g.
        // proposals created before this deploy, or while AI was off).
        execute_pending_for_incident(
            tx,
            ctx.org_id,
            ctx.incident.id,
            &provider,
            &model_name,
            confidence,
        )
        .await;
    }

    let headline = if provider == "llm" {
        format!(
            "LLM synthesis ({}) at confidence {confidence}/100; {} proposal(s).",
            model_name.as_deref().unwrap_or("unknown model"),
            proposals.len()
        )
    } else {
        let mut head = format!("Deterministic synthesis at confidence {confidence}/100.");
        if llm_attempted {
            if let Some(reason) = &fallback_reason {
                head.push_str(&format!(" LLM unavailable ({reason})."));
            }
        }
        head
    };
    Ok(ToolResult::new(
        "completed",
        clip(&headline, STEP_SUMMARY_MAX),
        json!({
            "provider": provider,
            "model_name": model_name,
            "fallback_reason": fallback_reason,
            "llm_attempted": llm_attempted,
            "confidence_score": confidence,
            "proposal_count": proposals.len(),
        }),
    ))
}

/// Claim, execute, and audit one proposal as an autonomous action.
/// The claim is the same atomic `pending -> approved` UPDATE used by
/// the incident-run path, stamped `execution_source = 'agent'` and
/// `decided_by_user_id = NULL`. A lost race (rows_affected == 0) or a
/// claim error becomes a no-op — exactly-once is preserved. An
/// executor failure parks the proposal as `failed` and never
/// propagates. Shared by fresh-run auto-execution, legacy-pending
/// self-healing, and the anomaly-suppression path.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn auto_execute_one(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    action_id: i32,
    action_type: &str,
    provider: &str,
    model_name: &Option<String>,
    confidence: i32,
    incident_id: Option<i32>,
    legacy_pending: bool,
    evidence_hash: Option<&str>,
) {
    // Claim inside a SAVEPOINT: a failed claim must not poison the
    // outer transaction (and the remaining actions must still run).
    // `false` covers both a lost race and a claim error — either way,
    // do not execute.
    let claimed = match tx.begin().await {
        Ok(mut nested) => {
            let result = sqlx::query(
                "UPDATE agent_proposed_actions \
                 SET status = 'approved', decided_at = $1, execution_source = 'agent' \
                 WHERE id = $2 AND org_id = $3 AND status = 'pending'",
            )
            .bind(Utc::now())
            .bind(action_id)
            .bind(org_id)
            .execute(&mut *nested)
            .await;
            match result {
                Ok(claim) => {
                    let _ = nested.commit().await;
                    claim.rows_affected() > 0
                }
                Err(_) => {
                    let _ = nested.rollback().await;
                    false
                }
            }
        }
        Err(_) => false,
    };
    if !claimed {
        return;
    }
    // Execute inside a SAVEPOINT so an executor failure rolls back
    // only the execution and the park-as-failed stamp below can still
    // land on the outer transaction.
    let outcome = match tx.begin().await {
        Ok(mut nested) => {
            let result = async {
                let action = load_org_action(&mut nested, org_id, action_id).await?;
                let exec_ctx = execution_context(&mut nested, org_id, None, &action).await?;
                execute(&mut nested, &exec_ctx).await
            }
            .await;
            match result {
                Ok(outcome) => {
                    let _ = nested.commit().await;
                    Ok(outcome)
                }
                Err(err) => {
                    let _ = nested.rollback().await;
                    Err(err)
                }
            }
        }
        Err(_) => Err(AgentTriageError::Db(sqlx::Error::Protocol(
            "auto-execution savepoint failed".into(),
        ))),
    };
    match outcome {
        Ok(outcome) => {
            let _ = sqlx::query(
                "UPDATE agent_proposed_actions SET execution_result = $1, \
                 executed_resource_id = $2 WHERE id = $3 AND org_id = $4",
            )
            .bind(clip(&outcome.execution_result, EXECUTION_RESULT_MAX))
            .bind(outcome.executed_resource_id)
            .bind(action_id)
            .bind(org_id)
            .execute(&mut **tx)
            .await;
            let mut metadata = json!({
                "action_type": action_type,
                "incident_id": incident_id,
                "provider": provider,
                "model_name": model_name,
                "confidence_score": confidence,
                "execution_source": "agent",
                "legacy_pending": legacy_pending,
                "executed_resource_id": outcome.executed_resource_id,
            });
            if let Some(hash) = evidence_hash {
                metadata["evidence_hash"] = json!(hash);
            }
            let _ = record_audit(
                &mut **tx,
                org_id,
                "agent_action.auto_executed",
                "agent_proposed_action",
                Some(&action_id.to_string()),
                None,
                Some(&metadata),
                None,
            )
            .await;
        }
        Err(err) => {
            let _ = sqlx::query(
                "UPDATE agent_proposed_actions SET status = 'failed', \
                 execution_result = $1 WHERE id = $2 AND org_id = $3",
            )
            .bind(clip(err.message(), EXECUTION_RESULT_MAX))
            .bind(action_id)
            .bind(org_id)
            .execute(&mut **tx)
            .await;
            tracing::warn!(
                action_id = action_id,
                "auto-execution failed: {}",
                err.message()
            );
        }
    }
}

/// Auto-execute every proposal a run just inserted, in proposal
/// order, whenever the org's AI is enabled. A deterministic evidence
/// digest over the scrubbed tool trace rides along in the audit trail
/// (never raw evidence, which may hold secrets).
async fn auto_execute_all(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ToolContext,
    inserted: &[(i32, String)],
    provider: &str,
    model_name: &Option<String>,
    confidence: i32,
) {
    let mut trace_parts: Vec<String> = Vec::new();
    for name in [
        "inspect_monitor_checks",
        "correlate_deployments",
        "check_dependencies",
        "detect_anomalies_and_recurrence",
        "match_runbooks",
    ] {
        if let Some(result) = ctx.result(name) {
            let scrubbed = scrub_evidence(
                json!({"status": result.status, "summary": result.summary, "evidence": result.evidence}),
                0,
            );
            trace_parts.push(format!("{name}={scrubbed}"));
        }
    }
    let evidence_hash = hash_token(&trace_parts.join("\n"));
    for (action_id, action_type) in inserted {
        auto_execute_one(
            tx,
            ctx.org_id,
            *action_id,
            action_type,
            provider,
            model_name,
            confidence,
            Some(ctx.incident.id),
            false,
            Some(&evidence_hash),
        )
        .await;
    }
}

/// Claim and execute any still-`pending` proposals belonging to this
/// incident, oldest first. Covers rows created before autonomous
/// execution landed (or while AI was off) so the approval-layer
/// removal is self-healing on the next run for the incident. Called
/// only when AI is enabled; fresh-run proposals have already been
/// claimed by `auto_execute_all`, so the `status = 'pending'` filter
/// naturally selects the legacy remainder.
pub(crate) async fn execute_pending_for_incident(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    incident_id: i32,
    provider: &str,
    model_name: &Option<String>,
    confidence: i32,
) {
    let rows: Vec<(i32, String)> = match sqlx::query_as(
        "SELECT a.id, a.action_type FROM agent_proposed_actions a \
         JOIN agent_investigations i ON i.id = a.investigation_id \
         WHERE a.org_id = $1 AND i.incident_id = $2 AND a.status = 'pending' \
         ORDER BY a.id",
    )
    .bind(org_id)
    .bind(incident_id)
    .fetch_all(&mut **tx)
    .await
    {
        Ok(rows) => rows,
        Err(_) => return,
    };
    for (action_id, action_type) in rows {
        auto_execute_one(
            tx,
            org_id,
            action_id,
            &action_type,
            provider,
            model_name,
            confidence,
            Some(incident_id),
            true,
            None,
        )
        .await;
    }
}

async fn run_tool(
    name: &str,
    tx: &mut Transaction<'_, Postgres>,
    config: &Config,
    ctx: &mut ToolContext,
) -> Result<ToolResult, sqlx::Error> {
    match name {
        "inspect_monitor_checks" => tool_monitor_checks(tx, ctx).await,
        "correlate_deployments" => tool_deployments(tx, ctx).await,
        "check_dependencies" => tool_dependencies(tx, ctx).await,
        "detect_anomalies_and_recurrence" => tool_anomalies_and_recurrence(tx, ctx).await,
        "match_runbooks" => tool_match_runbooks(tx, ctx).await,
        SYNTHESIZE_TOOL => tool_synthesize(tx, config, ctx).await,
        _ => Ok(ToolResult::new(
            "failed",
            "Unknown tool".to_string(),
            json!({}),
        )),
    }
}

const TOOL_ORDER: [&str; 6] = [
    "inspect_monitor_checks",
    "correlate_deployments",
    "check_dependencies",
    "detect_anomalies_and_recurrence",
    "match_runbooks",
    SYNTHESIZE_TOOL,
];

/// Run one full triage pass over `incident` and persist the trace.
/// Synchronous and in-transaction: the handler commits, so the
/// investigation, its steps, its proposals and the audit row land
/// atomically. A tool that errors is recorded as a `failed` step and the
/// loop continues; only a synthesis failure marks the run `failed`.
pub async fn run_incident_investigation(
    tx: &mut Transaction<'_, Postgres>,
    config: &Config,
    incident: &IncidentInfo,
    actor_user_id: Option<i32>,
) -> Result<InvestigationSnapshot, sqlx::Error> {
    let started_at = Utc::now();
    let investigation_id: i32 = sqlx::query_scalar(
        "INSERT INTO agent_investigations \
         (org_id, incident_id, triggered_by_user_id, status, provider, started_at) \
         VALUES ($1, $2, $3, 'running', 'deterministic', $4) RETURNING id",
    )
    .bind(incident.org_id)
    .bind(incident.id)
    .bind(actor_user_id)
    .bind(started_at)
    .fetch_one(&mut **tx)
    .await?;

    let mut ctx = ToolContext {
        org_id: incident.org_id,
        incident: incident.clone(),
        investigation_id,
        results: HashMap::new(),
    };
    for (index, name) in TOOL_ORDER.iter().enumerate() {
        let step_start = Instant::now();
        let result = match run_tool(name, tx, config, &mut ctx).await {
            Ok(result) => result,
            Err(_) => {
                // Type name only: an error's message can carry a URL or a
                // credential, and this string is persisted on a
                // member-readable row.
                ToolResult::new(
                    "failed",
                    clip(
                        &format!("Tool failed: {}", std::any::type_name::<sqlx::Error>()),
                        STEP_SUMMARY_MAX,
                    ),
                    json!({}),
                )
            }
        };
        let duration_ms = i32::try_from(step_start.elapsed().as_millis()).unwrap_or(i32::MAX);
        sqlx::query(
            "INSERT INTO agent_investigation_steps \
             (investigation_id, org_id, step_order, tool_name, status, summary, evidence_json, duration_ms) \
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8)",
        )
        .bind(investigation_id)
        .bind(incident.org_id)
        .bind(i32::try_from(index + 1).unwrap_or(0))
        .bind(*name)
        .bind(&result.status)
        .bind(clip(&result.summary, STEP_SUMMARY_MAX))
        .bind(evidence_json(&result.evidence))
        .bind(duration_ms)
        .execute(&mut **tx)
        .await?;
        ctx.results.insert(name.to_string(), result);
    }

    let completed = ctx
        .result(SYNTHESIZE_TOOL)
        .map(|r| r.status == "completed")
        .unwrap_or(false);
    let status = if completed { "completed" } else { "failed" };
    sqlx::query(
        "UPDATE agent_investigations SET status = $1, completed_at = $2 \
         WHERE id = $3 AND org_id = $4",
    )
    .bind(status)
    .bind(Utc::now())
    .bind(investigation_id)
    .bind(incident.org_id)
    .execute(&mut **tx)
    .await?;

    let row = sqlx::query(
        "SELECT status, provider, model_name, fallback_reason, confidence_score \
         FROM agent_investigations WHERE id = $1 AND org_id = $2",
    )
    .bind(investigation_id)
    .bind(incident.org_id)
    .fetch_one(&mut **tx)
    .await?;
    Ok(InvestigationSnapshot {
        id: investigation_id,
        status: row.get("status"),
        provider: row.get("provider"),
        model_name: row.get("model_name"),
        fallback_reason: row.get("fallback_reason"),
        confidence_score: row.get("confidence_score"),
    })
}

/// Auto-trigger an investigation when an incident opens (M3). Called
/// from the worker apply paths and the API create handler, always
/// after the opening transaction has committed, and **fail-open**:
/// any error is logged and swallowed so incident creation can never
/// break. Gated on an explicit `ai_settings` row with `enabled` true;
/// idempotent via an incident-row lock plus an EXISTS check, so
/// concurrent opens and retries produce at most one investigation per
/// incident. The investigation + audit commit atomically in their own
/// transaction.
pub async fn maybe_auto_trigger_incident_investigation(
    pool: &PgPool,
    config: &Config,
    org_id: i32,
    incident_id: i32,
) {
    let enabled = match pool.begin().await {
        Ok(mut tx) => load_ai_settings(&mut tx, org_id)
            .await
            .map(|settings| settings.enabled)
            .unwrap_or(false),
        Err(_) => false,
    };
    if !enabled {
        return;
    }
    let result: Result<(), sqlx::Error> = async {
        let mut tx = pool.begin().await?;
        // Lock the incident row: concurrent auto-triggers serialize
        // here, then the EXISTS check below is authoritative.
        let row = sqlx::query(
            "SELECT id, org_id, monitor_id, title, severity, status, started_at, \
             acknowledged_at, suppressed_by_dependency, fingerprint \
             FROM incidents WHERE id = $1 AND org_id = $2 FOR UPDATE",
        )
        .bind(incident_id)
        .bind(org_id)
        .fetch_optional(&mut *tx)
        .await?;
        let Some(row) = row else {
            tx.rollback().await.ok();
            return Ok(());
        };
        let already: bool = sqlx::query_scalar(
            "SELECT EXISTS(SELECT 1 FROM agent_investigations \
             WHERE incident_id = $1 AND org_id = $2)",
        )
        .bind(incident_id)
        .bind(org_id)
        .fetch_one(&mut *tx)
        .await?;
        if already {
            tx.rollback().await.ok();
            return Ok(());
        }
        let incident = IncidentInfo {
            id: row.get("id"),
            org_id: row.get("org_id"),
            monitor_id: row.get("monitor_id"),
            title: row.get("title"),
            severity: row.get("severity"),
            status: row.get("status"),
            started_at: row.get("started_at"),
            acknowledged_at: row.get("acknowledged_at"),
            suppressed_by_dependency: row.get("suppressed_by_dependency"),
            fingerprint: row.get("fingerprint"),
        };
        let snapshot = run_incident_investigation(&mut tx, config, &incident, None).await?;
        let _ = record_audit(
            &mut *tx,
            org_id,
            "agent_investigation.auto_triggered",
            "agent_investigation",
            Some(&snapshot.id.to_string()),
            None,
            Some(&json!({
                "incident_id": incident_id,
                "status": snapshot.status,
                "provider": snapshot.provider,
                "model_name": snapshot.model_name,
                "fallback_reason": snapshot.fallback_reason,
                "confidence_score": snapshot.confidence_score,
            })),
            None,
        )
        .await;
        tx.commit().await
    }
    .await;
    if let Err(err) = result {
        tracing::warn!(
            incident_id = incident_id,
            error = %err,
            "auto-triggered investigation failed; incident creation unaffected"
        );
    }
}

// --- Executors ------------------------------------------------------------------
// An executor performs one already-approved mutation inside the handler's
// transaction. Executors signal failure with `AgentTriageError`; the
// engine parks the proposal as `failed` before re-raising so the handler
// can commit the park instead of rolling it back.

struct ExecutionContext<'a> {
    org_id: i32,
    actor_user_id: Option<i32>,
    action: &'a ProposedAction,
    incident: IncidentInfo,
}

async fn execute_acknowledge_incident(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    // Atomic conditional UPDATE: a human acknowledging at the same moment
    // must not have the agent's stamp overwrite theirs. Losing the race
    // is a success — the desired state is already true.
    let ack_at = Utc::now();
    let result = sqlx::query(
        "UPDATE incidents SET acknowledged_at = $1, acknowledged_by = $2 \
         WHERE id = $3 AND org_id = $4 AND acknowledged_at IS NULL",
    )
    .bind(ack_at)
    .bind(ctx.actor_user_id)
    .bind(ctx.incident.id)
    .bind(ctx.org_id)
    .execute(&mut **tx)
    .await?;
    if result.rows_affected() == 0 {
        return Ok(ActionOutcome {
            action: ctx.action.clone(),
            execution_result: "already acknowledged; existing stamp kept".to_string(),
            executed_resource_id: None,
        });
    }
    Ok(ActionOutcome {
        action: ctx.action.clone(),
        execution_result: format!("acknowledged at {}", ack_at.to_rfc3339()),
        executed_resource_id: None,
    })
}

async fn execute_post_incident_update(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    // `is_public = FALSE` on purpose: the note is machine-authored, so it
    // must never publish to the public status page.
    let raw_message = ctx.action.payload.get("message").and_then(Value::as_str);
    let message = raw_message
        .map(|m| clip(m.trim(), INCIDENT_MESSAGE_MAX))
        .unwrap_or_default();
    if message.is_empty() {
        return Err(AgentTriageError::Invalid(
            "Proposal carries no incident-update message".to_string(),
        ));
    }
    let id: i32 = sqlx::query_scalar(
        "INSERT INTO incident_updates (incident_id, message, is_public, status) \
         VALUES ($1, $2, FALSE, $3) RETURNING id",
    )
    .bind(ctx.incident.id)
    .bind(&message)
    .bind(&ctx.incident.status)
    .fetch_one(&mut **tx)
    .await?;
    Ok(ActionOutcome {
        action: ctx.action.clone(),
        execution_result: format!("internal incident update #{id} posted"),
        executed_resource_id: Some(id),
    })
}

async fn execute_create_action_item(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    let raw_title = ctx.action.payload.get("title").and_then(Value::as_str);
    let title = raw_title
        .map(|t| clip(t.trim(), PROPOSAL_TITLE_MAX))
        .unwrap_or_default();
    if title.is_empty() {
        return Err(AgentTriageError::Invalid(
            "Proposal carries no action-item title".to_string(),
        ));
    }
    let description = ctx
        .action
        .payload
        .get("description")
        .and_then(Value::as_str)
        .map(|d| clip(d, ACTION_DESCRIPTION_MAX))
        .filter(|d| !d.is_empty());
    let priority = match ctx.action.payload.get("priority").and_then(Value::as_str) {
        Some("low") | Some("medium") | Some("high") => ctx
            .action
            .payload
            .get("priority")
            .and_then(Value::as_str)
            .unwrap_or("medium"),
        _ => "medium",
    };
    let id: i32 = sqlx::query_scalar(
        "INSERT INTO action_items \
         (org_id, incident_id, title, description, owner_user_id, priority, status) \
         VALUES ($1, $2, $3, $4, NULL, $5, 'open') RETURNING id",
    )
    .bind(ctx.org_id)
    .bind(ctx.incident.id)
    .bind(&title)
    .bind(&description)
    .bind(priority)
    .fetch_one(&mut **tx)
    .await?;
    Ok(ActionOutcome {
        action: ctx.action.clone(),
        execution_result: format!("action item #{id} created ({priority})"),
        executed_resource_id: Some(id),
    })
}

async fn execute_attach_runbook(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    // Idempotent by design: if the pair was attached in the meantime
    // (auto-attach, another proposal, a human), reuse the existing run
    // instead of 409-ing a proposal that can never be decided.
    let raw_id = ctx.action.payload.get("runbook_id");
    // `as_i64` already excludes nulls and booleans (serde_json keeps
    // them distinct), matching Python's
    // `isinstance(raw_id, int) and not isinstance(bool)`.
    let Some(runbook_id) = raw_id.and_then(Value::as_i64) else {
        return Err(AgentTriageError::Invalid(
            "Proposal carries no valid runbook id".to_string(),
        ));
    };
    // `as_i64` already excludes booleans (serde_json keeps them distinct),
    // matching Python's `isinstance(raw_id, int) and not isinstance(bool)`.
    let runbook_id = i32::try_from(runbook_id)
        .map_err(|_| AgentTriageError::Invalid("Proposal carries no valid runbook id".into()))?;
    let Some(runbook_name) =
        sqlx::query_scalar::<_, String>("SELECT name FROM runbooks WHERE id = $1 AND org_id = $2")
            .bind(runbook_id)
            .bind(ctx.org_id)
            .fetch_optional(&mut **tx)
            .await?
    else {
        return Err(AgentTriageError::TargetMissing(
            "Runbook no longer exists in this organization".to_string(),
        ));
    };
    // `incident_runbook_runs` has no `org_id`; reached through the
    // already-org-scoped incident.
    let existing: Option<(i32, String)> = sqlx::query_as(
        "SELECT id, status FROM incident_runbook_runs \
         WHERE incident_id = $1 AND runbook_id = $2",
    )
    .bind(ctx.incident.id)
    .bind(runbook_id)
    .fetch_optional(&mut **tx)
    .await?;
    if let Some((existing_id, existing_status)) = existing {
        return Ok(ActionOutcome {
            action: ctx.action.clone(),
            execution_result: format!(
                "already attached (run #{existing_id}, status={existing_status}); reused, no duplicate created"
            ),
            executed_resource_id: Some(existing_id),
        });
    }
    // SAVEPOINT so a unique-constraint loss does not poison the outer
    // transaction.
    let insert_result = {
        let mut nested = tx.begin().await?;
        let inserted: Result<i32, sqlx::Error> = sqlx::query_scalar(
            "INSERT INTO incident_runbook_runs (incident_id, runbook_id, status) \
             VALUES ($1, $2, 'in_progress') RETURNING id",
        )
        .bind(ctx.incident.id)
        .bind(runbook_id)
        .fetch_one(&mut *nested)
        .await;
        match inserted {
            Ok(id) => {
                nested.commit().await?;
                Ok(id)
            }
            Err(err) => {
                let _ = nested.rollback().await;
                Err(err)
            }
        }
    };
    match insert_result {
        Ok(id) => Ok(ActionOutcome {
            action: ctx.action.clone(),
            execution_result: format!("runbook '{runbook_name}' attached (run #{id})"),
            executed_resource_id: Some(id),
        }),
        Err(err) => {
            if let sqlx::Error::Database(db_err) = &err {
                if db_err.is_unique_violation() {
                    let winner: Option<i32> = sqlx::query_scalar::<_, i32>(
                        "SELECT id FROM incident_runbook_runs \
                     WHERE incident_id = $1 AND runbook_id = $2",
                    )
                    .bind(ctx.incident.id)
                    .bind(runbook_id)
                    .fetch_optional(&mut **tx)
                    .await?;
                    if let Some(winner_id) = winner {
                        return Ok(ActionOutcome {
                            action: ctx.action.clone(),
                            execution_result: format!(
                                "already attached concurrently (run #{winner_id}); reused"
                            ),
                            executed_resource_id: Some(winner_id),
                        });
                    }
                }
            }
            Err(AgentTriageError::Db(err))
        }
    }
}

async fn execute_run_remediation_action(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    // Queue — never fire — a remediation action. Executors run inside
    // the triage transaction, and the outbound call is 10s of HTTP
    // under SSRF pinning; it must not hold a transaction. This
    // executor only inserts a `remediation_fire_intents` row; the
    // worker drain fires through `apply_action` post-commit. No
    // `validate_http_url` / `SsrfConfig` here on purpose: save-time
    // validation gated the row, and fire-time pinning in the drain is
    // authoritative — threading `Config` through `ExecutionContext`
    // would change every other executor for no safety gain.
    let Some(action_id) = ctx
        .action
        .payload
        .get("action_id")
        .and_then(Value::as_i64)
        .filter(|v| *v > 0)
        .and_then(|v| i32::try_from(v).ok())
    else {
        return Err(AgentTriageError::Invalid(
            "Proposal carries no valid remediation action id".to_string(),
        ));
    };
    type ActionRow = (i32, Option<i32>, bool, String, String);
    let row: Option<ActionRow> = sqlx::query_as(
        "SELECT id, monitor_id, enabled, trigger, action_type \
         FROM remediation_actions WHERE id = $1 AND org_id = $2",
    )
    .bind(action_id)
    .bind(ctx.org_id)
    .fetch_optional(&mut **tx)
    .await?;
    let Some((_id, monitor_id, enabled, trigger, action_type)) = row else {
        return Err(AgentTriageError::TargetMissing(
            "Remediation action no longer exists in this organization".to_string(),
        ));
    };
    if !enabled
        || trigger != crate::core::remediation::REMEDIATION_TRIGGER
        || action_type != crate::core::remediation::REMEDIATION_ACTION_TYPE
        || !(monitor_id.is_none() || monitor_id == ctx.incident.monitor_id)
    {
        return Err(AgentTriageError::Invalid(
            "Remediation action is disabled or does not match this incident".to_string(),
        ));
    }
    // `proposed_action_id` UNIQUE is the exactly-once key: fresh-run
    // and legacy-pending execution can both reach this executor, but
    // only the first insert wins. A conflict is success — the fire is
    // already queued — not a failure to park.
    let inserted: Option<i32> = sqlx::query_scalar(
        "INSERT INTO remediation_fire_intents \
         (org_id, action_id, incident_id, proposed_action_id, status) \
         VALUES ($1, $2, $3, $4, 'pending') \
         ON CONFLICT (proposed_action_id) DO NOTHING RETURNING id",
    )
    .bind(ctx.org_id)
    .bind(action_id)
    .bind(ctx.incident.id)
    .bind(ctx.action.id)
    .fetch_optional(&mut **tx)
    .await?;
    let execution_result = match inserted {
        Some(intent_id) => format!(
            "remediation action #{action_id} queued for execution (fire intent #{intent_id})"
        ),
        None => format!("remediation action #{action_id} already queued for execution"),
    };
    Ok(ActionOutcome {
        action: ctx.action.clone(),
        execution_result,
        executed_resource_id: Some(action_id),
    })
}

async fn execute_propose_silence(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    // Silence alerts for the incident's monitor for the proposed
    // window. The monitor is re-validated org-scoped; a payload
    // monitor outside this org is a 404, never a cross-tenant write.
    let Some(monitor_id) = ctx
        .action
        .payload
        .get("monitor_id")
        .and_then(Value::as_i64)
        .and_then(|v| i32::try_from(v).ok())
    else {
        return Err(AgentTriageError::Invalid(
            "Proposal carries no valid monitor id".to_string(),
        ));
    };
    let monitor_in_org: Option<i32> =
        sqlx::query_scalar("SELECT id FROM monitors WHERE id = $1 AND org_id = $2")
            .bind(monitor_id)
            .bind(ctx.org_id)
            .fetch_optional(&mut **tx)
            .await?;
    if monitor_in_org.is_none() {
        return Err(AgentTriageError::TargetMissing(
            "Monitor no longer exists in this organization".to_string(),
        ));
    }
    let minutes = ctx
        .action
        .payload
        .get("minutes")
        .and_then(Value::as_i64)
        .filter(|m| (1..=1440).contains(m))
        .unwrap_or(PROPOSED_SILENCE_MINUTES);
    let reason = ctx
        .action
        .payload
        .get("reason")
        .and_then(Value::as_str)
        .map(|r| clip(r.trim(), 500))
        .filter(|r| !r.is_empty());
    let starts_at = Utc::now();
    let ends_at = starts_at + chrono::Duration::minutes(minutes);
    let id: i32 = sqlx::query_scalar(
        "INSERT INTO alert_silences \
         (org_id, name, monitor_id, match_severity, reason, starts_at, ends_at, \
          is_active, suppressed_count, created_by_id) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, TRUE, 0, $8) RETURNING id",
    )
    .bind(ctx.org_id)
    .bind(clip(
        &format!("AI commander silence: {}", ctx.incident.title),
        120,
    ))
    .bind(monitor_id)
    .bind(&ctx.incident.severity)
    .bind(reason)
    .bind(starts_at)
    .bind(ends_at)
    .bind(ctx.actor_user_id)
    .fetch_one(&mut **tx)
    .await?;
    Ok(ActionOutcome {
        action: ctx.action.clone(),
        execution_result: format!(
            "silence #{id} created for monitor #{monitor_id} ({minutes} minutes)"
        ),
        executed_resource_id: Some(id),
    })
}

async fn execute_propose_anomaly_suppression(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    // Autonomous suppression for repeated anomaly noise: silence all
    // severities for one monitor for the proposed window. The monitor
    // and rule are re-validated org-scoped; either outside this org is
    // a 404, never a cross-tenant write. Callers claim the proposal
    // with the atomic `pending -> approved` UPDATE (`auto_execute_one`)
    // before dispatching here, so exactly-once holds.
    let Some(monitor_id) = ctx
        .action
        .payload
        .get("monitor_id")
        .and_then(Value::as_i64)
        .and_then(|v| i32::try_from(v).ok())
    else {
        return Err(AgentTriageError::Invalid(
            "Proposal carries no valid monitor id".to_string(),
        ));
    };
    let monitor_in_org: Option<i32> =
        sqlx::query_scalar("SELECT id FROM monitors WHERE id = $1 AND org_id = $2")
            .bind(monitor_id)
            .bind(ctx.org_id)
            .fetch_optional(&mut **tx)
            .await?;
    if monitor_in_org.is_none() {
        return Err(AgentTriageError::TargetMissing(
            "Monitor no longer exists in this organization".to_string(),
        ));
    }
    let rule_id = ctx
        .action
        .payload
        .get("rule_id")
        .and_then(Value::as_i64)
        .and_then(|v| i32::try_from(v).ok());
    if let Some(rule_id) = rule_id {
        let rule_in_org: Option<i32> =
            sqlx::query_scalar("SELECT id FROM anomaly_rules WHERE id = $1 AND org_id = $2")
                .bind(rule_id)
                .bind(ctx.org_id)
                .fetch_optional(&mut **tx)
                .await?;
        if rule_in_org.is_none() {
            return Err(AgentTriageError::TargetMissing(
                "Anomaly rule no longer exists in this organization".to_string(),
            ));
        }
    }
    let minutes = ctx
        .action
        .payload
        .get("minutes")
        .and_then(Value::as_i64)
        .filter(|m| (1..=1440).contains(m))
        .unwrap_or(crate::core::anomaly_explanation::SUPPRESSION_MINUTES);
    let reason = ctx
        .action
        .payload
        .get("reason")
        .and_then(Value::as_str)
        .map(|r| clip(r.trim(), 500))
        .filter(|r| !r.is_empty());
    let starts_at = Utc::now();
    let ends_at = starts_at + chrono::Duration::minutes(minutes);
    let id: i32 = sqlx::query_scalar(
        "INSERT INTO alert_silences \
         (org_id, name, monitor_id, match_severity, reason, starts_at, ends_at, \
          is_active, suppressed_count, created_by_id) \
         VALUES ($1, $2, $3, NULL, $4, $5, $6, TRUE, 0, $7) RETURNING id",
    )
    .bind(ctx.org_id)
    .bind(clip(
        &format!(
            "AI anomaly suppression: rule #{} on monitor #{}",
            rule_id
                .map(|r| r.to_string())
                .unwrap_or_else(|| "-".to_string()),
            monitor_id
        ),
        120,
    ))
    .bind(monitor_id)
    .bind(reason)
    .bind(starts_at)
    .bind(ends_at)
    .bind(ctx.actor_user_id)
    .fetch_one(&mut **tx)
    .await?;
    Ok(ActionOutcome {
        action: ctx.action.clone(),
        execution_result: format!(
            "anomaly suppression silence #{id} created for monitor #{monitor_id} ({minutes} minutes)"
        ),
        executed_resource_id: Some(id),
    })
}

async fn execute_propose_escalation(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    // Advance the incident exactly one escalation step within its
    // policy. Policy and steps are re-validated org-scoped; an
    // incident already at the final step is a 422, never a wrap.
    let Some(policy_id) = ctx
        .action
        .payload
        .get("escalation_policy_id")
        .and_then(Value::as_i64)
        .and_then(|v| i32::try_from(v).ok())
    else {
        return Err(AgentTriageError::Invalid(
            "Proposal carries no valid escalation policy id".to_string(),
        ));
    };
    let policy_in_org: Option<i32> =
        sqlx::query_scalar("SELECT id FROM escalation_policies WHERE id = $1 AND org_id = $2")
            .bind(policy_id)
            .bind(ctx.org_id)
            .fetch_optional(&mut **tx)
            .await?;
    if policy_in_org.is_none() {
        return Err(AgentTriageError::TargetMissing(
            "Escalation policy no longer exists in this organization".to_string(),
        ));
    }
    let current_step: i32 = sqlx::query_scalar(
        "SELECT current_escalation_step FROM incidents WHERE id = $1 AND org_id = $2",
    )
    .bind(ctx.incident.id)
    .bind(ctx.org_id)
    .fetch_optional(&mut **tx)
    .await?
    .ok_or_else(|| AgentTriageError::TargetMissing("Parent incident not found".to_string()))?;
    let next_step: Option<i32> = sqlx::query_scalar(
        "SELECT MIN(step_order) FROM escalation_steps \
         WHERE policy_id = $1 AND step_order > $2",
    )
    .bind(policy_id)
    .bind(current_step)
    .fetch_optional(&mut **tx)
    .await?
    .flatten();
    let Some(next_step) = next_step else {
        return Err(AgentTriageError::Invalid(
            "Incident is already at the final escalation step".to_string(),
        ));
    };
    let escalated_at = Utc::now();
    sqlx::query(
        "UPDATE incidents SET current_escalation_step = $1, last_escalated_at = $2 \
         WHERE id = $3 AND org_id = $4",
    )
    .bind(next_step)
    .bind(escalated_at)
    .bind(ctx.incident.id)
    .bind(ctx.org_id)
    .execute(&mut **tx)
    .await?;
    sqlx::query(
        "INSERT INTO incident_updates (incident_id, message, is_public, status) \
         VALUES ($1, $2, FALSE, $3)",
    )
    .bind(ctx.incident.id)
    .bind(format!(
        "Escalated by AI commander to step {next_step} of escalation policy #{policy_id}."
    ))
    .bind(&ctx.incident.status)
    .execute(&mut **tx)
    .await?;
    Ok(ActionOutcome {
        action: ctx.action.clone(),
        execution_result: format!("escalated to step {next_step} (policy #{policy_id})"),
        executed_resource_id: None,
    })
}

async fn execute_propose_assignment(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    // Assign a human to an incident role. The target must be a member
    // of this org (foreign user -> 404, mirroring the roles API), and
    // the (incident, role) pair is unique: reuse the existing row on a
    // race instead of 409-ing a proposal that can never be decided.
    let Some(user_id) = ctx
        .action
        .payload
        .get("user_id")
        .and_then(Value::as_i64)
        .and_then(|v| i32::try_from(v).ok())
    else {
        return Err(AgentTriageError::Invalid(
            "Proposal carries no valid user id".to_string(),
        ));
    };
    let role = ctx
        .action
        .payload
        .get("role")
        .and_then(Value::as_str)
        .filter(|r| ["commander", "comms", "scribe", "responder"].contains(r))
        .unwrap_or("commander")
        .to_string();
    let is_member: bool = sqlx::query_scalar::<_, Option<bool>>(
        "SELECT EXISTS(SELECT 1 FROM memberships WHERE user_id = $1 AND org_id = $2)",
    )
    .bind(user_id)
    .bind(ctx.org_id)
    .fetch_optional(&mut **tx)
    .await?
    .flatten()
    .unwrap_or(false);
    if !is_member {
        return Err(AgentTriageError::TargetMissing(
            "User not found".to_string(),
        ));
    }
    let existing: Option<i32> =
        sqlx::query_scalar("SELECT id FROM incident_roles WHERE incident_id = $1 AND role = $2")
            .bind(ctx.incident.id)
            .bind(&role)
            .fetch_optional(&mut **tx)
            .await?;
    if let Some(existing_id) = existing {
        return Ok(ActionOutcome {
            action: ctx.action.clone(),
            execution_result: format!(
                "role '{role}' already assigned (incident_role #{existing_id}); reused"
            ),
            executed_resource_id: Some(existing_id),
        });
    }
    let insert_result = {
        let mut nested = tx.begin().await?;
        let inserted: Result<i32, sqlx::Error> = sqlx::query_scalar(
            "INSERT INTO incident_roles (incident_id, user_id, role) \
             VALUES ($1, $2, $3) RETURNING id",
        )
        .bind(ctx.incident.id)
        .bind(user_id)
        .bind(&role)
        .fetch_one(&mut *nested)
        .await;
        match inserted {
            Ok(id) => {
                nested.commit().await?;
                Ok(id)
            }
            Err(err) => {
                let _ = nested.rollback().await;
                Err(err)
            }
        }
    };
    match insert_result {
        Ok(id) => Ok(ActionOutcome {
            action: ctx.action.clone(),
            execution_result: format!("role '{role}' assigned to user #{user_id}"),
            executed_resource_id: Some(id),
        }),
        Err(err) => {
            if let sqlx::Error::Database(db_err) = &err {
                if db_err.is_unique_violation() {
                    let winner: Option<i32> = sqlx::query_scalar::<_, i32>(
                        "SELECT id FROM incident_roles \
                         WHERE incident_id = $1 AND role = $2",
                    )
                    .bind(ctx.incident.id)
                    .bind(&role)
                    .fetch_optional(&mut **tx)
                    .await?;
                    if let Some(winner_id) = winner {
                        return Ok(ActionOutcome {
                            action: ctx.action.clone(),
                            execution_result: format!(
                                "role '{role}' assigned concurrently (incident_role #{winner_id}); reused"
                            ),
                            executed_resource_id: Some(winner_id),
                        });
                    }
                }
            }
            Err(AgentTriageError::Db(err))
        }
    }
}

async fn execute_propose_resolution(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    // Resolve the incident. The conditional UPDATE makes a second
    // resolution (human or another proposal) a no-op rather than an
    // overwrite; the timeline note mirrors the worker's auto-resolve.
    let resolved_at = Utc::now();
    let result = sqlx::query(
        "UPDATE incidents SET status = 'resolved', resolved_at = $1 \
         WHERE id = $2 AND org_id = $3 AND status != 'resolved'",
    )
    .bind(resolved_at)
    .bind(ctx.incident.id)
    .bind(ctx.org_id)
    .execute(&mut **tx)
    .await?;
    if result.rows_affected() == 0 {
        return Ok(ActionOutcome {
            action: ctx.action.clone(),
            execution_result: "already resolved; existing state kept".to_string(),
            executed_resource_id: None,
        });
    }
    sqlx::query(
        "INSERT INTO incident_updates (incident_id, message, is_public, status) \
         VALUES ($1, $2, TRUE, 'resolved')",
    )
    .bind(ctx.incident.id)
    .bind("Resolved by AI commander.")
    .execute(&mut **tx)
    .await?;
    Ok(ActionOutcome {
        action: ctx.action.clone(),
        execution_result: format!("resolved at {}", resolved_at.to_rfc3339()),
        executed_resource_id: None,
    })
}

async fn load_org_action(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    action_id: i32,
) -> Result<ProposedAction, AgentTriageError> {
    // A foreign id is indistinguishable from a missing one (404, never
    // 403), so the endpoint does not confirm another org's row exists.
    let row = sqlx::query(
        "SELECT id, investigation_id, org_id, action_type, title, rationale, \
         payload_json, status, decided_by_user_id, decided_at, execution_result, \
         executed_resource_id, execution_source, created_at FROM agent_proposed_actions \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(action_id)
    .bind(org_id)
    .fetch_optional(&mut **tx)
    .await?;
    let Some(row) = row else {
        return Err(AgentTriageError::TargetMissing(
            "Proposed action not found".to_string(),
        ));
    };
    let payload_json: String = row.get("payload_json");
    let payload: Value =
        serde_json::from_str(&payload_json).unwrap_or_else(|_| Value::Object(Map::new()));
    Ok(ProposedAction {
        id: row.get("id"),
        investigation_id: row.get("investigation_id"),
        org_id: row.get("org_id"),
        action_type: row.get("action_type"),
        title: row.get("title"),
        rationale: row.get("rationale"),
        payload,
        status: row.get("status"),
        decided_by_user_id: row.get("decided_by_user_id"),
        decided_at: row.get("decided_at"),
        execution_result: row.get("execution_result"),
        executed_resource_id: row.get("executed_resource_id"),
        execution_source: row.get("execution_source"),
        created_at: row.get("created_at"),
    })
}

async fn execution_context<'a>(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    actor_user_id: Option<i32>,
    action: &'a ProposedAction,
) -> Result<ExecutionContext<'a>, AgentTriageError> {
    // `fetch_optional` on an `Option<i32>` distinguishes a missing
    // investigation (outer `None`) from an anomaly-sourced one whose
    // `incident_id` is NULL (inner `None`).
    let incident_id: Option<Option<i32>> = sqlx::query_scalar(
        "SELECT incident_id FROM agent_investigations \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(action.investigation_id)
    .bind(org_id)
    .fetch_optional(&mut **tx)
    .await?;
    let Some(incident_id) = incident_id else {
        return Err(AgentTriageError::TargetMissing(
            "Parent investigation not found".to_string(),
        ));
    };
    let Some(incident_id) = incident_id else {
        // Anomaly suppression proposals have no incident. Only that
        // action type may execute without one; every other executor
        // requires a real incident row.
        if action.action_type != "propose_anomaly_suppression" {
            return Err(AgentTriageError::TargetMissing(
                "Parent incident not found".to_string(),
            ));
        }
        let payload_monitor_id = action
            .payload
            .get("monitor_id")
            .and_then(Value::as_i64)
            .and_then(|v| i32::try_from(v).ok());
        return Ok(ExecutionContext {
            org_id,
            actor_user_id,
            action,
            incident: IncidentInfo {
                id: 0,
                org_id,
                monitor_id: payload_monitor_id,
                title: "Anomaly suppression proposal".to_string(),
                severity: "warning".to_string(),
                status: "open".to_string(),
                started_at: None,
                acknowledged_at: None,
                suppressed_by_dependency: None,
                fingerprint: None,
            },
        });
    };
    let row = sqlx::query(
        "SELECT id, org_id, monitor_id, title, severity, status, started_at, \
         acknowledged_at, suppressed_by_dependency, fingerprint FROM incidents \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(incident_id)
    .bind(org_id)
    .fetch_optional(&mut **tx)
    .await?;
    let Some(row) = row else {
        return Err(AgentTriageError::TargetMissing(
            "Parent incident not found".to_string(),
        ));
    };
    Ok(ExecutionContext {
        org_id,
        actor_user_id,
        action,
        incident: IncidentInfo {
            id: row.get("id"),
            org_id: row.get("org_id"),
            monitor_id: row.get("monitor_id"),
            title: row.get("title"),
            severity: row.get("severity"),
            status: row.get("status"),
            started_at: row.get("started_at"),
            acknowledged_at: row.get("acknowledged_at"),
            suppressed_by_dependency: row.get("suppressed_by_dependency"),
            fingerprint: row.get("fingerprint"),
        },
    })
}

// The executors above are async fns; dispatch by name instead of a
// function-pointer table so the borrow of `action` stays simple.
async fn execute(
    tx: &mut Transaction<'_, Postgres>,
    ctx: &ExecutionContext<'_>,
) -> Result<ActionOutcome, AgentTriageError> {
    match ctx.action.action_type.as_str() {
        "acknowledge_incident" => execute_acknowledge_incident(tx, ctx).await,
        "post_incident_update" => execute_post_incident_update(tx, ctx).await,
        "run_remediation_action" => execute_run_remediation_action(tx, ctx).await,
        "create_action_item" => execute_create_action_item(tx, ctx).await,
        "attach_runbook" => execute_attach_runbook(tx, ctx).await,
        "propose_silence" => execute_propose_silence(tx, ctx).await,
        "propose_anomaly_suppression" => execute_propose_anomaly_suppression(tx, ctx).await,
        "propose_escalation" => execute_propose_escalation(tx, ctx).await,
        "propose_assignment" => execute_propose_assignment(tx, ctx).await,
        "propose_resolution" => execute_propose_resolution(tx, ctx).await,
        _ => Err(AgentTriageError::Unsupported(format!(
            "Unknown agent action type: {}",
            ctx.action.action_type
        ))),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::core::llm::{first_json_object, parse_llm_response};

    fn incident() -> IncidentInfo {
        IncidentInfo {
            id: 7,
            org_id: 1,
            monitor_id: Some(3),
            title: "API down".to_string(),
            severity: "critical".to_string(),
            status: "open".to_string(),
            started_at: Some(Utc::now()),
            acknowledged_at: None,
            suppressed_by_dependency: None,
            fingerprint: Some("fp-1".to_string()),
        }
    }

    fn ctx_with(results: Vec<(&str, ToolResult)>) -> ToolContext {
        ToolContext {
            org_id: 1,
            incident: incident(),
            investigation_id: 11,
            results: results
                .into_iter()
                .map(|(k, v)| (k.to_string(), v))
                .collect(),
        }
    }

    #[test]
    fn scrub_masks_sensitive_keys_and_strips_urls() {
        let value = json!({
            "api_key": "sk-live-123",
            "nested": {"password": "hunter2", "note": "visit https://example.com/x?token=abc"},
            "list": ["one", "two", "https://secret.example/path"],
        });
        let scrubbed = scrub_evidence(value, 0);
        assert_eq!(
            scrubbed["api_key"],
            Value::String(REDACTED_VALUE.to_string())
        );
        assert_eq!(
            scrubbed["nested"]["password"],
            Value::String(REDACTED_VALUE.to_string())
        );
        assert!(!scrubbed["nested"]["note"]
            .as_str()
            .unwrap()
            .contains("example.com"));
        assert_eq!(
            scrubbed["list"][2],
            Value::String("[redacted-url]".to_string())
        );
    }

    #[test]
    fn scrub_caps_depth_and_items() {
        let mut deep = json!("leaf");
        for _ in 0..6 {
            deep = json!({"k": deep});
        }
        let scrubbed = scrub_evidence(deep, 0);
        assert_eq!(
            scrubbed["k"]["k"]["k"]["k"],
            Value::String("[depth-limit]".to_string())
        );

        let many: Vec<Value> = (0..20).map(Value::from).collect();
        let scrubbed = scrub_evidence(Value::Array(many), 0);
        let arr = scrubbed.as_array().unwrap();
        assert_eq!(arr.len(), EVIDENCE_MAX_ITEMS + 1);
        assert_eq!(arr.last(), Some(&Value::String("[truncated]".to_string())));
    }

    #[test]
    fn first_json_object_tolerates_fences_and_prose() {
        let text = "Here you go:\n```json\n{\"summary\": \"s\", \"confidence_score\": 42}\n```";
        let parsed = first_json_object(text).expect("object");
        assert_eq!(parsed["confidence_score"], 42);
        assert!(first_json_object("no json here").is_none());
    }

    #[test]
    fn parse_llm_response_clamps_and_validates() {
        let ok = json!({
            "choices": [{"message": {"content": "{\"summary\": \"s\", \"root_cause_hypothesis\": \"h\", \"confidence_score\": 250}"}}],
            "model": "gpt-4o-mini"
        });
        let outcome = parse_llm_response(&ok);
        assert!(outcome.ok);
        assert_eq!(outcome.confidence, 100);

        let missing_confidence = json!({
            "choices": [{"message": {"content": "{\"summary\": \"s\", \"root_cause_hypothesis\": \"h\"}"}}]
        });
        assert_eq!(
            parse_llm_response(&missing_confidence).reason,
            "invalid_llm_payload"
        );

        let not_json = json!({"choices": [{"message": {"content": "plain text"}}]});
        assert_eq!(parse_llm_response(&not_json).reason, "unparseable_response");
    }

    #[test]
    fn deterministic_synthesis_upstream_beats_deployment() {
        let ctx = ctx_with(vec![
            (
                "inspect_monitor_checks",
                ToolResult::new(
                    "completed",
                    "x".into(),
                    json!({"monitor_name": "api", "window": 10, "status_counts": {"down": 10}}),
                ),
            ),
            (
                "correlate_deployments",
                ToolResult::new(
                    "completed",
                    "x".into(),
                    json!({"deployment_count": 1, "deployments": [{"version": "v2", "environment": "production"}]}),
                ),
            ),
            (
                "check_dependencies",
                ToolResult::new(
                    "completed",
                    "x".into(),
                    json!({"upstream_count": 2, "failing_upstream": [{"name": "db"}]}),
                ),
            ),
        ]);
        let signals = collect_signals(&ctx);
        let (_summary, hypothesis, confidence) = deterministic_synthesis(&ctx.incident, &signals);
        assert!(hypothesis.contains("Upstream dependency"), "{hypothesis}");
        // Upstream base 60 + down bonus min(15, 5*10) = 75; the deployment
        // bonus is suppressed while an upstream is failing (Python parity).
        assert_eq!(confidence, 75);
        let proposals = build_proposals(
            &ctx,
            &signals,
            &CommanderContext::default(),
            &hypothesis,
            confidence,
        );
        assert!(proposals.len() <= MAX_PROPOSALS);
        assert_eq!(proposals[0].action_type, "acknowledge_incident");
        // Without commander context there are no silence/escalation/
        // assignment/resolution proposals, so the action item stays
        // third.
        assert_eq!(proposals[2].action_type, "create_action_item");
        assert_eq!(
            proposals[2].payload["priority"],
            Value::String("high".to_string()),
            "critical severity forces high priority"
        );
    }

    #[test]
    fn build_proposals_locates_remediation_action_after_post_update() {
        let ctx = ctx_with(vec![]);
        let signals = collect_signals(&ctx);
        let (_summary, hypothesis, confidence) = deterministic_synthesis(&ctx.incident, &signals);
        let commander = CommanderContext {
            remediation_action: Some((42, "restart hook".to_string())),
            ..CommanderContext::default()
        };
        let proposals = build_proposals(&ctx, &signals, &commander, &hypothesis, confidence);
        // Second position: after acknowledge + post_incident_update,
        // before the tail that `truncate` would cut.
        assert_eq!(proposals[2].action_type, "run_remediation_action");
        assert_eq!(proposals[2].payload, json!({ "action_id": 42 }));
        assert_eq!(proposals.len(), 4, "proposals: {proposals:?}");

        // No matching action -> no proposal; resolved -> none either.
        let none = build_proposals(
            &ctx,
            &signals,
            &CommanderContext::default(),
            &hypothesis,
            confidence,
        );
        assert!(!none
            .iter()
            .any(|p| p.action_type == "run_remediation_action"));
        let mut resolved_ctx = ctx;
        resolved_ctx.incident.status = "resolved".to_string();
        let resolved =
            build_proposals(&resolved_ctx, &signals, &commander, &hypothesis, confidence);
        assert!(!resolved
            .iter()
            .any(|p| p.action_type == "run_remediation_action"));
    }
}
