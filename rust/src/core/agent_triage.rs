//! Agentic incident triage: bounded telemetry tools + human-approved
//! actions. Rust port of `backend/app/core/agent_triage.py`.
//!
//! One `agent_investigations` row is one triage run against one incident.
//! A run is synchronous, bounded and read-only: it executes a fixed
//! sequence of telemetry tools over rows scoped to the caller's org,
//! records every tool's outcome as an `agent_investigation_steps` row,
//! synthesizes a root-cause hypothesis, and *proposes* follow-up actions
//! that an `owner`/`admin` must approve before anything is written.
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
//!   DNS-pinning path, with redirects disabled and a 64 KiB bounded body
//!   read (mirrors `core/ssrf.py` + the OIDC pinned client).
//! * Approvals claim `pending -> approved` with one atomic UPDATE so two
//!   writers execute a proposal exactly once; executors park the row as
//!   `failed` before signalling 404/422 so the decision survives the
//!   handler's commit.

use std::collections::HashMap;
use std::net::{IpAddr, SocketAddr};
use std::time::{Duration, Instant};

use chrono::{DateTime, Utc};
use serde_json::{json, Map, Value};
use sqlx::{Acquire, Postgres, Row, Transaction};

use crate::config::Config;
use crate::core::redact::{strip_urls, REDACTED_VALUE};
use crate::core::ssrf::{pin_http_url, validate_http_url, SystemResolver};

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
const MAX_PROPOSALS: usize = 4;
const LLM_RESPONSE_MAX_BYTES: usize = 64 * 1024;
const LLM_EVIDENCE_MAX_CHARS: usize = 12000;
const LLM_MODEL_MAX_LENGTH: usize = 128;
const LLM_TEXT_MAX: usize = 4000;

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

const LLM_SYSTEM_PROMPT: &str = "You are a site-reliability triage assistant inside PulseGrid, an uptime monitoring SaaS. You are given a bounded, already-redacted telemetry trace for one incident. Reply with a single JSON object and nothing else, using exactly these keys: \"summary\" (2-4 sentences of plain prose describing what the trace shows), \"root_cause_hypothesis\" (1-3 sentences naming the most likely cause and the evidence for it), and \"confidence_score\" (an integer 0-100 for that hypothesis). Never invent telemetry that is not in the trace, never include URLs, tokens, hostnames or credentials, and never propose commands or run remediation: follow-up actions are decided by a human elsewhere.";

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

#[derive(Debug, Clone)]
pub struct LlmOutcome {
    pub ok: bool,
    pub summary: String,
    pub hypothesis: String,
    pub confidence: i32,
    pub model: Option<String>,
    pub reason: String,
}

impl LlmOutcome {
    fn failed(reason: impl Into<String>) -> Self {
        Self {
            ok: false,
            summary: String::new(),
            hypothesis: String::new(),
            confidence: 0,
            model: None,
            reason: reason.into(),
        }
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

/// A proposal row, as loaded or as left by a decision.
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
    pub created_at: DateTime<Utc>,
}

/// What an approved proposal did, so the handler can finish the audit row.
#[derive(Debug, Clone)]
pub struct ActionOutcome {
    pub action: ProposedAction,
    pub execution_result: String,
    pub executed_resource_id: Option<i32>,
}

// --- Small helpers -----------------------------------------------------------

pub fn clip(text: &str, limit: usize) -> String {
    text.chars().take(limit).collect()
}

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

/// Parse the first JSON object in `text`, tolerating fences and prose.
/// `Deserializer::into_iter` parses one leading value and ignores trailing
/// text, mirroring Python's `json.JSONDecoder().raw_decode`.
fn first_json_object(text: &str) -> Option<Value> {
    let mut start = text.find('{')?;
    loop {
        let slice = &text[start..];
        match serde_json::Deserializer::from_str(slice)
            .into_iter::<Value>()
            .next()
        {
            Some(Ok(value)) if value.is_object() => return Some(value),
            _ => {
                start = text[start + 1..].find('{')? + start + 1;
            }
        }
    }
}

/// Bound and URL-strip one string field of the model's reply.
fn clean_llm_text(value: &Value) -> String {
    match value {
        Value::String(text) => clip(&strip_urls(text.trim()), LLM_TEXT_MAX),
        _ => String::new(),
    }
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

/// Turn the collected facts into 1-4 typed proposals, ordered
/// acknowledge, post-update, create-action-item, attach-runbook. The
/// LLM may replace the *narrative* but never the proposals.
fn build_proposals(
    ctx: &ToolContext,
    signals: &Signals,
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
    let serialized_base = serde_json::to_string(&Value::Object(base.clone())).unwrap_or_default();
    let mut remaining = LLM_EVIDENCE_MAX_CHARS.saturating_sub(serialized_base.chars().count());
    let mut trace = Map::new();
    // Insertion order: tools ran in fixed sequence, and `results` is a
    // HashMap, so iterate the canonical tool order instead.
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
        let entry_value = scrub_evidence(
            json!({
                "status": result.status,
                "summary": result.summary,
                "evidence": result.evidence,
            }),
            0,
        );
        let entry = serde_json::to_string(&entry_value).unwrap_or_default();
        if entry.chars().count() > remaining {
            // Never truncate mid-JSON: a step that does not fit is dropped.
            continue;
        }
        if let Ok(parsed) = serde_json::from_str::<Value>(&entry) {
            trace.insert(name.to_string(), parsed);
        }
        remaining = remaining.saturating_sub(entry.chars().count());
    }
    base.insert("tool_trace".to_string(), Value::Object(trace));
    serde_json::to_string(&Value::Object(base)).unwrap_or_default()
}

fn parse_llm_response(data: &Value) -> LlmOutcome {
    if !data.is_object() {
        return LlmOutcome::failed("unparseable_response");
    }
    let content = data
        .get("choices")
        .and_then(Value::as_array)
        .and_then(|arr| arr.first())
        .and_then(|choice| choice.get("message"))
        .and_then(|message| message.get("content"))
        .and_then(Value::as_str);
    let Some(content) = content else {
        return LlmOutcome::failed("unparseable_response");
    };
    let Some(parsed) = first_json_object(content) else {
        return LlmOutcome::failed("unparseable_response");
    };
    let summary = clean_llm_text(parsed.get("summary").unwrap_or(&Value::Null));
    let hypothesis = clean_llm_text(parsed.get("root_cause_hypothesis").unwrap_or(&Value::Null));
    let confidence_value = parsed
        .get("confidence_score")
        .cloned()
        .unwrap_or(Value::Null);
    let valid_confidence = confidence_value.as_bool().is_none()
        && confidence_value.is_number()
        && confidence_value.as_f64().is_some_and(|v| v.is_finite());
    if summary.is_empty() || hypothesis.is_empty() || !valid_confidence {
        return LlmOutcome::failed("invalid_llm_payload");
    }
    let confidence = confidence_value
        .as_f64()
        .unwrap_or(0.0)
        .trunc()
        .clamp(0.0, 100.0) as i32;
    LlmOutcome {
        ok: true,
        summary: clip(&summary, SUMMARY_MAX),
        hypothesis: clip(&hypothesis, HYPOTHESIS_MAX),
        confidence,
        model: data
            .get("model")
            .and_then(Value::as_str)
            .map(|m| clip(m, LLM_MODEL_MAX_LENGTH)),
        reason: String::new(),
    }
}

fn host_from_header(host_header: &str) -> String {
    let bare = host_header.strip_prefix('[').map_or(host_header, |rest| {
        rest.split_once(']').map_or(rest, |(h, _)| h)
    });
    // Split off a non-default port suffix (only for bare host:port).
    if host_header.starts_with('[') {
        bare.to_string()
    } else {
        bare.rsplit_once(':')
            .map_or(bare.to_string(), |(h, _)| h.to_string())
    }
}

async fn call_llm(
    config: &Config,
    ctx: &ToolContext,
    det_summary: &str,
    det_hypothesis: &str,
) -> LlmOutcome {
    // Never raises: every failure mode returns `ok: false` with a
    // sanitized reason (exception type name or short fixed string), so
    // the caller can fall back deterministically.
    let url = config.agent_llm_api_url.trim();
    let key = config.agent_llm_api_key.trim();
    if url.is_empty() || key.is_empty() {
        return LlmOutcome::failed("not_configured");
    }
    let (pinned_url, host_header, sni_hostname) =
        match validate_http_url(&config.ssrf, &SystemResolver, url) {
            Ok(()) => match pin_http_url(&config.ssrf, url).await {
                Ok(pinned) => pinned,
                Err(_) => return LlmOutcome::failed("ssrf_blocked"),
            },
            Err(_) => {
                return LlmOutcome::failed(if url::Url::parse(url).is_err() {
                    "invalid_url"
                } else {
                    "ssrf_blocked"
                });
            }
        };

    let model_name = {
        let m = config.agent_llm_model.trim();
        if m.is_empty() {
            "gpt-4o-mini"
        } else {
            m
        }
    };
    let payload = json!({
        "model": model_name,
        "messages": [
            {"role": "system", "content": LLM_SYSTEM_PROMPT},
            {"role": "user", "content": llm_user_prompt(ctx, det_summary, det_hypothesis)},
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    });
    let timeout_secs = config.agent_llm_timeout_seconds.max(1.0);
    let mut builder = reqwest::Client::builder()
        .timeout(Duration::from_secs_f64(timeout_secs))
        .redirect(reqwest::redirect::Policy::none());
    // When pinning restored a Host header, dial the pinned IP while letting
    // reqwest derive Host/SNI from the restored URL (OIDC pinned-client
    // pattern); keep the explicit Host header as a belt-and-braces fallback.
    let mut effective_url = pinned_url;
    if let Some(header) = &host_header {
        if let Ok(pinned) = url::Url::parse(&effective_url) {
            if let Some(ip) = pinned.host_str().and_then(|h| h.parse::<IpAddr>().ok()) {
                let port = pinned
                    .port_or_known_default()
                    .unwrap_or(if pinned.scheme() == "https" { 443 } else { 80 });
                let original_host = sni_hostname
                    .clone()
                    .unwrap_or_else(|| host_from_header(header));
                // Restore the original host on a clone of the pinned URL so
                // the path, query, and port survive (canonical endpoints
                // live under `/v1/...`); `resolve` still dials the pinned
                // IP, and reqwest derives Host/SNI from the restored URL.
                let mut restored = pinned.clone();
                if restored.set_host(Some(original_host.as_str())).is_ok() {
                    builder = builder.resolve(&original_host, SocketAddr::new(ip, port));
                    effective_url = restored.to_string();
                }
            }
        }
    }
    let client = match builder.build() {
        Ok(client) => client,
        Err(_) => return LlmOutcome::failed("TransportError"),
    };
    let mut request = client.post(&effective_url);
    request = request
        .header("Authorization", format!("Bearer {key}"))
        .header("Content-Type", "application/json")
        .header("Accept", "application/json");
    if let Some(header) = &host_header {
        request = request.header("Host", header);
    }
    // `.json()` needs the reqwest `json` feature, which this crate
    // deliberately does not enable; send the serialized body with the
    // Content-Type header set above instead.
    let mut response = match request.body(payload.to_string()).send().await {
        Ok(response) => response,
        Err(_) => return LlmOutcome::failed("TransportError"),
    };
    if response.status().as_u16() != 200 {
        return LlmOutcome::failed(format!("http_error:{}", response.status().as_u16()));
    }
    let mut chunks: Vec<bytes::Bytes> = Vec::new();
    let mut total = 0usize;
    while let Some(chunk) = match response.chunk().await {
        Ok(chunk) => chunk,
        Err(_) => return LlmOutcome::failed("TransportError"),
    } {
        total += chunk.len();
        if total > LLM_RESPONSE_MAX_BYTES {
            return LlmOutcome::failed("response_too_large");
        }
        chunks.push(chunk);
    }
    let mut raw = Vec::with_capacity(total);
    for chunk in chunks {
        raw.extend_from_slice(&chunk);
    }
    let data: Value = match serde_json::from_slice(&raw) {
        Ok(data) => data,
        Err(_) => return LlmOutcome::failed("unparseable_response"),
    };
    parse_llm_response(&data)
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

    if config.agent_llm_configured() {
        llm_attempted = true;
        let outcome = call_llm(config, ctx, &summary, &hypothesis).await;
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

    let proposals = build_proposals(ctx, &signals, &hypothesis, confidence);
    for spec in &proposals {
        let payload_json = serde_json::to_string(&spec.payload).unwrap_or_else(|_| "{}".into());
        sqlx::query(
            "INSERT INTO agent_proposed_actions \
             (investigation_id, org_id, action_type, title, rationale, payload_json, status) \
             VALUES ($1, $2, $3, $4, $5, $6, 'pending')",
        )
        .bind(ctx.investigation_id)
        .bind(ctx.org_id)
        .bind(clip(&spec.action_type, 64))
        .bind(clip(&spec.title, PROPOSAL_TITLE_MAX))
        .bind(clip(&spec.rationale, PROPOSAL_RATIONALE_MAX))
        .bind(payload_json)
        .execute(&mut **tx)
        .await?;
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
         executed_resource_id, created_at FROM agent_proposed_actions \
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
        created_at: row.get("created_at"),
    })
}

async fn execution_context<'a>(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    actor_user_id: Option<i32>,
    action: &'a ProposedAction,
) -> Result<ExecutionContext<'a>, AgentTriageError> {
    let incident_id: Option<i32> = sqlx::query_scalar(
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
        "create_action_item" => execute_create_action_item(tx, ctx).await,
        "attach_runbook" => execute_attach_runbook(tx, ctx).await,
        _ => Err(AgentTriageError::Unsupported(format!(
            "Unknown agent action type: {}",
            ctx.action.action_type
        ))),
    }
}

/// Claim, execute, and stamp one proposal. The claim is an atomic
/// `pending -> approved` UPDATE, so two writers approving the same
/// proposal cannot both execute it.
pub async fn approve_proposed_action(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    action_id: i32,
    actor_user_id: Option<i32>,
) -> Result<ActionOutcome, AgentTriageError> {
    let action = load_org_action(tx, org_id, action_id).await?;
    if action.status != "pending" {
        return Err(AgentTriageError::Conflict(format!(
            "Proposal is already {}",
            action.status
        )));
    }
    let known = matches!(
        action.action_type.as_str(),
        "acknowledge_incident" | "post_incident_update" | "create_action_item" | "attach_runbook"
    );
    if !known {
        // Park it so it stops being presented as actionable instead of
        // 500ing forever; the handler commits the park.
        sqlx::query(
            "UPDATE agent_proposed_actions SET status = 'failed', execution_result = $1 \
             WHERE id = $2 AND org_id = $3",
        )
        .bind(clip(
            &format!("unsupported action type: {}", action.action_type),
            EXECUTION_RESULT_MAX,
        ))
        .bind(action.id)
        .bind(org_id)
        .execute(&mut **tx)
        .await?;
        return Err(AgentTriageError::Unsupported(format!(
            "Unknown agent action type: {}",
            action.action_type
        )));
    }

    let now = Utc::now();
    let claim = sqlx::query(
        "UPDATE agent_proposed_actions \
         SET status = 'approved', decided_by_user_id = $1, decided_at = $2 \
         WHERE id = $3 AND org_id = $4 AND status = 'pending'",
    )
    .bind(actor_user_id)
    .bind(now)
    .bind(action.id)
    .bind(org_id)
    .execute(&mut **tx)
    .await?;
    if claim.rows_affected() == 0 {
        // Lost the race: another writer approved or rejected it first.
        // The handler rolls back; nothing of ours was written.
        return Err(AgentTriageError::Conflict(
            "Proposal was already decided".to_string(),
        ));
    }

    let outcome = match async {
        let exec_ctx = execution_context(tx, org_id, actor_user_id, &action).await?;
        execute(tx, &exec_ctx).await
    }
    .await
    {
        Ok(outcome) => outcome,
        Err(err) => {
            // Park the proposal as `failed` before re-raising so the
            // handler commits the decision instead of rolling it back.
            // This covers executor failures AND a missing parent
            // investigation/incident: without the park, the claim above
            // would be committed as `approved` but unexecuted and
            // unretryable (a second approve is a 409).
            let parked = sqlx::query(
                "UPDATE agent_proposed_actions SET status = 'failed', \
                 execution_result = $1 WHERE id = $2 AND org_id = $3",
            )
            .bind(clip(err.message(), EXECUTION_RESULT_MAX))
            .bind(action.id)
            .bind(org_id)
            .execute(&mut **tx)
            .await;
            let _ = parked;
            return Err(err);
        }
    };

    sqlx::query(
        "UPDATE agent_proposed_actions SET execution_result = $1, \
         executed_resource_id = $2 WHERE id = $3 AND org_id = $4",
    )
    .bind(clip(&outcome.execution_result, EXECUTION_RESULT_MAX))
    .bind(outcome.executed_resource_id)
    .bind(action.id)
    .bind(org_id)
    .execute(&mut **tx)
    .await?;

    let mut stamped = action.clone();
    stamped.status = "approved".to_string();
    stamped.decided_by_user_id = actor_user_id;
    stamped.decided_at = Some(now);
    stamped.execution_result = Some(clip(&outcome.execution_result, EXECUTION_RESULT_MAX));
    stamped.executed_resource_id = outcome.executed_resource_id;
    Ok(ActionOutcome {
        action: stamped,
        execution_result: outcome.execution_result,
        executed_resource_id: outcome.executed_resource_id,
    })
}

/// Decide a proposal against without executing anything.
pub async fn reject_proposed_action(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    action_id: i32,
    actor_user_id: Option<i32>,
    reason: Option<&str>,
) -> Result<ProposedAction, AgentTriageError> {
    let action = load_org_action(tx, org_id, action_id).await?;
    if action.status != "pending" {
        return Err(AgentTriageError::Conflict(format!(
            "Proposal is already {}",
            action.status
        )));
    }
    // The reason lives on the proposal row only, never in audit metadata.
    let note = reason
        .filter(|r| !r.trim().is_empty())
        .map(|r| clip(r, EXECUTION_RESULT_MAX))
        .unwrap_or_else(|| "no reason given".to_string());
    let now = Utc::now();
    let result = sqlx::query(
        "UPDATE agent_proposed_actions \
         SET status = 'rejected', decided_by_user_id = $1, decided_at = $2, \
         execution_result = $3 \
         WHERE id = $4 AND org_id = $5 AND status = 'pending'",
    )
    .bind(actor_user_id)
    .bind(now)
    .bind(format!("rejected: {note}"))
    .bind(action.id)
    .bind(org_id)
    .execute(&mut **tx)
    .await?;
    if result.rows_affected() == 0 {
        return Err(AgentTriageError::Conflict(
            "Proposal was already decided".to_string(),
        ));
    }
    let mut rejected = action;
    rejected.status = "rejected".to_string();
    rejected.decided_by_user_id = actor_user_id;
    rejected.decided_at = Some(now);
    rejected.execution_result = Some(format!("rejected: {note}"));
    Ok(rejected)
}

#[cfg(test)]
mod tests {
    use super::*;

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
        let proposals = build_proposals(&ctx, &signals, &hypothesis, confidence);
        assert!(proposals.len() <= MAX_PROPOSALS);
        assert_eq!(proposals[0].action_type, "acknowledge_incident");
        assert_eq!(
            proposals[2].payload["priority"],
            Value::String("high".to_string()),
            "critical severity forces high priority"
        );
    }
}
