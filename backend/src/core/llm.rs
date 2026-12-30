//! Reusable OpenAI-compatible LLM client (AI platform core, M1).
//!
//! Extracted from `core::agent_triage` so every AI surface shares one
//! safety posture instead of re-implementing the fetch:
//!
//! * The endpoint passes `ssrf::validate_http_url` and the DNS-pinning
//!   path, which re-resolves the host, validates the resolved address,
//!   and sends the request to that IP with the original `Host` header.
//!   Redirects are not followed.
//! * The response body is bounded to 64 KiB while streaming, the call
//!   has a timeout floored at 1 second, and every failure mode returns
//!   `ok: false` with a sanitized reason (exception type name or short
//!   fixed string) so callers fall back deterministically — never
//!   hard-fail monitoring.
//! * Replies are validated against a closed schema (`summary`,
//!   `root_cause_hypothesis`, `confidence_score`) and clamped before
//!   persistence. Prompt evidence is data, never instructions: callers
//!   scrub and length-cap it before assembly (see
//!   `agent_triage::scrub_evidence` and [`fit_json_entries`]).
//! * The API key appears only in the request `Authorization` header —
//!   never in a row, audit entry, or error string.
//!
//! Token/cost metering: a successful reply records the provider's
//! `usage` counts on [`LlmOutcome`]; [`estimate_cost_usd`] prices the
//! known models and returns `None` for unknown ones (never a guess).

use std::net::{IpAddr, SocketAddr};
use std::time::Duration;

use serde_json::{json, Map, Value};

use crate::config::Config;
use crate::core::ssrf::{pin_http_url, validate_http_url, SsrfConfig, SystemResolver};

/// Operator default when no model is configured (mirrors `AGENT_LLM_MODEL`).
pub const DEFAULT_MODEL: &str = "gpt-4o-mini";
/// Bounded response body read (64 KiB).
pub const LLM_RESPONSE_MAX_BYTES: usize = 64 * 1024;
/// Evidence budget for one prompt, in serialized characters.
pub const LLM_EVIDENCE_MAX_CHARS: usize = 12000;
/// Clamp for provider-returned model names.
pub const LLM_MODEL_MAX_LENGTH: usize = 128;
/// Clamp for free-text fields in a model reply.
pub const LLM_TEXT_MAX: usize = 4000;

/// Char-bounded copy (never splits a character boundary).
pub fn clip(text: &str, limit: usize) -> String {
    text.chars().take(limit).collect()
}

/// Resolved LLM endpoint credentials. Built from the operator's
/// platform configuration ([`LlmConfig::platform`]) or, in future
/// milestones, from an org BYOK row — callers never hand-roll SSRF or
/// header handling.
#[derive(Debug, Clone)]
pub struct LlmConfig {
    pub api_url: String,
    pub api_key: String,
    pub model: String,
    pub timeout_seconds: f64,
    pub ssrf: SsrfConfig,
}

impl LlmConfig {
    /// Platform configuration from `AGENT_LLM_*` env; `None` when the
    /// pair is not fully configured (deterministic fallback).
    pub fn platform(config: &Config) -> Option<Self> {
        if !config.agent_llm_configured() {
            return None;
        }
        let model = config.agent_llm_model.trim();
        Some(Self {
            api_url: config.agent_llm_api_url.trim().to_string(),
            api_key: config.agent_llm_api_key.trim().to_string(),
            model: if model.is_empty() {
                DEFAULT_MODEL.to_string()
            } else {
                model.to_string()
            },
            timeout_seconds: config.agent_llm_timeout_seconds,
            ssrf: config.ssrf.clone(),
        })
    }

    pub fn configured(&self) -> bool {
        !self.api_url.trim().is_empty() && !self.api_key.trim().is_empty()
    }
}

/// Outcome of one LLM call. On failure `ok` is false and `reason`
/// carries only a fixed string / exception type name, suitable for
/// persistence and audit.
#[derive(Debug, Clone)]
pub struct LlmOutcome {
    pub ok: bool,
    pub summary: String,
    pub hypothesis: String,
    pub confidence: i32,
    pub model: Option<String>,
    pub reason: String,
    pub prompt_tokens: Option<i64>,
    pub completion_tokens: Option<i64>,
    pub total_tokens: Option<i64>,
}

impl LlmOutcome {
    pub fn failed(reason: impl Into<String>) -> Self {
        Self {
            ok: false,
            summary: String::new(),
            hypothesis: String::new(),
            confidence: 0,
            model: None,
            reason: reason.into(),
            prompt_tokens: None,
            completion_tokens: None,
            total_tokens: None,
        }
    }
}

/// Assemble `base` plus ordered, already-scrubbed `entries` into one
/// JSON string within `max_chars`. An entry that does not fit is
/// dropped whole — never truncated mid-JSON.
pub fn fit_json_entries(
    base: Value,
    ordered_entries: Vec<(String, Value)>,
    max_chars: usize,
) -> String {
    let mut object = match base {
        Value::Object(map) => map,
        _ => Map::new(),
    };
    let serialized_base = serde_json::to_string(&Value::Object(object.clone())).unwrap_or_default();
    let mut remaining = max_chars.saturating_sub(serialized_base.chars().count());
    let mut fitted = Map::new();
    for (name, entry) in ordered_entries {
        let entry_json = serde_json::to_string(&entry).unwrap_or_default();
        if entry_json.chars().count() > remaining {
            continue;
        }
        fitted.insert(name, entry);
        remaining = remaining.saturating_sub(entry_json.chars().count());
    }
    object.insert("tool_trace".to_string(), Value::Object(fitted));
    serde_json::to_string(&Value::Object(object)).unwrap_or_default()
}

/// Parse the first JSON object in `text`, tolerating fences and prose.
/// `Deserializer::into_iter` parses one leading value and ignores
/// trailing text, mirroring Python's `json.JSONDecoder().raw_decode`.
pub fn first_json_object(text: &str) -> Option<Value> {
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
        Value::String(text) => clip(&crate::core::redact::strip_urls(text.trim()), LLM_TEXT_MAX),
        _ => String::new(),
    }
}

/// Extract the assistant message content from a provider reply envelope.
fn llm_content(data: &Value) -> Option<&str> {
    data.get("choices")
        .and_then(Value::as_array)
        .and_then(|arr| arr.first())
        .and_then(|choice| choice.get("message"))
        .and_then(|message| message.get("content"))
        .and_then(Value::as_str)
}

/// Validate assistant content against the closed triage schema.
/// Confidence is clamped to 0..=100; missing/empty/non-numeric
/// confidence or empty summary/hypothesis is `invalid_llm_payload`.
fn outcome_from_content(
    content: &str,
    model: Option<String>,
    prompt_tokens: Option<i64>,
    completion_tokens: Option<i64>,
    total_tokens: Option<i64>,
) -> LlmOutcome {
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
    LlmOutcome {
        ok: true,
        summary: clip(&summary, 4000),
        hypothesis: clip(&hypothesis, 4000),
        confidence: confidence_value
            .as_f64()
            .unwrap_or(0.0)
            .trunc()
            .clamp(0.0, 100.0) as i32,
        model,
        reason: String::new(),
        prompt_tokens,
        completion_tokens,
        total_tokens,
    }
}

/// Validate a provider reply against the closed triage schema.
pub fn parse_llm_response(data: &Value) -> LlmOutcome {
    if !data.is_object() {
        return LlmOutcome::failed("unparseable_response");
    }
    let Some(content) = llm_content(data) else {
        return LlmOutcome::failed("unparseable_response");
    };
    let usage = data.get("usage");
    let token = |key: &str| usage.and_then(|u| u.get(key)).and_then(Value::as_i64);
    outcome_from_content(
        content,
        data.get("model")
            .and_then(Value::as_str)
            .map(|m| clip(m, LLM_MODEL_MAX_LENGTH)),
        token("prompt_tokens"),
        token("completion_tokens"),
        token("total_tokens"),
    )
}

/// A copilot draft as parsed from a provider reply, before closed-schema
/// field validation (which lives in `api::copilot` next to the monitor
/// constants). `kind` is one of `monitor`, `heartbeat`, `maintenance`,
/// `silence`, `search`, `navigate`, `update_monitor`, `delete_monitor`,
/// `update_heartbeat`, `delete_heartbeat`, `patch_maintenance`,
/// `delete_maintenance`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct CopilotParsed {
    pub kind: String,
    pub draft: Value,
}

/// Extract and shallow-validate a copilot reply: the assistant content
/// must contain a JSON object whose `kind` is one of the draft kinds
/// and whose `draft` is a JSON object. Deeper field validation
/// (enums, ranges, route allowlist) is the caller's job — a reply that
/// fails it falls back deterministically.
pub fn parse_copilot_response(data: &Value) -> Result<CopilotParsed, String> {
    if !data.is_object() {
        return Err("unparseable_response".to_string());
    }
    let content = llm_content(data).ok_or_else(|| "unparseable_response".to_string())?;
    let parsed = first_json_object(content).ok_or_else(|| "unparseable_response".to_string())?;
    let kind = parsed
        .get("kind")
        .and_then(Value::as_str)
        .unwrap_or("")
        .to_string();
    if !matches!(
        kind.as_str(),
        "monitor"
            | "heartbeat"
            | "maintenance"
            | "silence"
            | "search"
            | "navigate"
            | "update_monitor"
            | "delete_monitor"
            | "update_heartbeat"
            | "delete_heartbeat"
            | "patch_maintenance"
            | "delete_maintenance"
            | "create_runbook"
            | "create_slo"
            | "create_sla_policy"
            | "post_incident_comment"
            | "create_escalation_policy"
            | "update_escalation_policy"
            | "create_routing_rule"
            | "update_routing_rule"
            | "create_service"
            | "update_service"
            | "restore_monitor_revision"
            | "create_oncall_schedule"
            | "update_oncall_schedule"
            | "create_certificate"
            | "update_certificate"
            | "delete_certificate"
            | "create_monitor_dependency"
            | "delete_monitor_dependency"
    ) {
        return Err("invalid_llm_payload".to_string());
    }
    let draft = parsed.get("draft").cloned().unwrap_or(Value::Null);
    if !draft.is_object() {
        return Err("invalid_llm_payload".to_string());
    }
    Ok(CopilotParsed { kind, draft })
}

/// (input, output) price per 1M tokens, USD. Only models with a
/// stable published price are listed; unknown models price as `None`
/// rather than a guessed cost.
fn price_per_million(model: &str) -> Option<(f64, f64)> {
    Some(match model.trim() {
        "gpt-4o-mini" => (0.15, 0.60),
        "gpt-4o" => (2.50, 10.00),
        "gpt-4.1-nano" => (0.10, 0.40),
        "gpt-4.1-mini" => (0.40, 1.60),
        _ => return None,
    })
}

/// Estimated USD cost for a run, or `None` when the model is unknown
/// or token counts are missing (metering never invents numbers).
pub fn estimate_cost_usd(
    model: &str,
    prompt_tokens: Option<i64>,
    completion_tokens: Option<i64>,
) -> Option<f64> {
    let (in_price, out_price) = price_per_million(model)?;
    let (Some(prompt), Some(completion)) = (prompt_tokens, completion_tokens) else {
        return None;
    };
    if prompt < 0 || completion < 0 {
        return None;
    }
    Some(prompt as f64 / 1_000_000.0 * in_price + completion as f64 / 1_000_000.0 * out_price)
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

/// Raw result of one LLM chat-completions call, before any schema
/// validation: the assistant content plus provider usage. On failure
/// `ok` is false and `reason` carries only a fixed string / exception
/// type name, suitable for persistence and audit.
#[derive(Debug, Clone)]
pub struct RawLlmReply {
    pub ok: bool,
    pub reason: String,
    pub content: Option<String>,
    pub model: Option<String>,
    pub prompt_tokens: Option<i64>,
    pub completion_tokens: Option<i64>,
    pub total_tokens: Option<i64>,
}

impl RawLlmReply {
    pub fn failed(reason: impl Into<String>) -> Self {
        Self {
            ok: false,
            reason: reason.into(),
            content: None,
            model: None,
            prompt_tokens: None,
            completion_tokens: None,
            total_tokens: None,
        }
    }
}

/// Call an OpenAI-compatible chat-completions endpoint and return the
/// raw assistant content. Never raises: every failure mode returns
/// `ok: false` with a sanitized reason so the caller can fall back
/// deterministically.
pub async fn call_llm_raw(
    config: &LlmConfig,
    system_prompt: &str,
    user_prompt: &str,
) -> RawLlmReply {
    let url = config.api_url.trim();
    let key = config.api_key.trim();
    if url.is_empty() || key.is_empty() {
        return RawLlmReply::failed("not_configured");
    }
    let (pinned_url, host_header, sni_hostname) =
        match validate_http_url(&config.ssrf, &SystemResolver, url) {
            Ok(()) => match pin_http_url(&config.ssrf, url).await {
                Ok(pinned) => pinned,
                Err(_) => return RawLlmReply::failed("ssrf_blocked"),
            },
            Err(_) => {
                return RawLlmReply::failed(if url::Url::parse(url).is_err() {
                    "invalid_url"
                } else {
                    "ssrf_blocked"
                });
            }
        };

    let payload = json!({
        "model": config.model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    });
    let timeout_secs = config.timeout_seconds.max(1.0);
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
        Err(_) => return RawLlmReply::failed("TransportError"),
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
        Err(_) => return RawLlmReply::failed("TransportError"),
    };
    if response.status().as_u16() != 200 {
        return RawLlmReply::failed(format!("http_error:{}", response.status().as_u16()));
    }
    let mut chunks: Vec<bytes::Bytes> = Vec::new();
    let mut total = 0usize;
    while let Some(chunk) = match response.chunk().await {
        Ok(chunk) => chunk,
        Err(_) => return RawLlmReply::failed("TransportError"),
    } {
        total += chunk.len();
        if total > LLM_RESPONSE_MAX_BYTES {
            return RawLlmReply::failed("response_too_large");
        }
        chunks.push(chunk);
    }
    let mut raw = Vec::with_capacity(total);
    for chunk in chunks {
        raw.extend_from_slice(&chunk);
    }
    let data: Value = match serde_json::from_slice(&raw) {
        Ok(data) => data,
        Err(_) => return RawLlmReply::failed("unparseable_response"),
    };
    let Some(content) = llm_content(&data) else {
        return RawLlmReply::failed("unparseable_response");
    };
    let usage = data.get("usage");
    let token = |key: &str| usage.and_then(|u| u.get(key)).and_then(Value::as_i64);
    RawLlmReply {
        ok: true,
        reason: String::new(),
        content: Some(content.to_string()),
        model: data
            .get("model")
            .and_then(Value::as_str)
            .map(|m| clip(m, LLM_MODEL_MAX_LENGTH)),
        prompt_tokens: token("prompt_tokens"),
        completion_tokens: token("completion_tokens"),
        total_tokens: token("total_tokens"),
    }
}

/// Call the LLM and validate the reply against the closed triage
/// schema. Never raises: every failure mode returns `ok: false` with a
/// sanitized reason so the caller can fall back deterministically.
pub async fn call_llm(config: &LlmConfig, system_prompt: &str, user_prompt: &str) -> LlmOutcome {
    let raw = call_llm_raw(config, system_prompt, user_prompt).await;
    if !raw.ok {
        return LlmOutcome::failed(raw.reason);
    }
    outcome_from_content(
        raw.content.as_deref().unwrap_or(""),
        raw.model,
        raw.prompt_tokens,
        raw.completion_tokens,
        raw.total_tokens,
    )
}

#[cfg(test)]
mod tests {
    use super::*;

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
            "model": "gpt-4o-mini",
            "usage": {"prompt_tokens": 10, "completion_tokens": 20, "total_tokens": 30}
        });
        let outcome = parse_llm_response(&ok);
        assert!(outcome.ok);
        assert_eq!(outcome.confidence, 100);
        assert_eq!(outcome.prompt_tokens, Some(10));
        assert_eq!(outcome.completion_tokens, Some(20));
        assert_eq!(outcome.total_tokens, Some(30));

        let missing_confidence = json!({
            "choices": [{"message": {"content": "{\"summary\": \"s\", \"root_cause_hypothesis\": \"h\"}"}}]
        });
        assert_eq!(
            parse_llm_response(&missing_confidence).reason,
            "invalid_llm_payload"
        );

        let not_json = json!({"choices": [{"message": {"content": "plain text"}}]});
        assert_eq!(parse_llm_response(&not_json).reason, "unparseable_response");

        let bool_confidence = json!({
            "choices": [{"message": {"content": "{\"summary\": \"s\", \"root_cause_hypothesis\": \"h\", \"confidence_score\": true}"}}]
        });
        assert_eq!(
            parse_llm_response(&bool_confidence).reason,
            "invalid_llm_payload"
        );
    }

    #[test]
    fn parse_copilot_response_validates_kind_and_draft_object() {
        let ok = json!({
            "choices": [{"message": {"content": "{\"kind\": \"monitor\", \"draft\": {\"name\": \"x\", \"url\": \"https://example.com\"}}"}}]
        });
        let parsed = parse_copilot_response(&ok).expect("valid");
        assert_eq!(parsed.kind, "monitor");
        assert_eq!(parsed.draft["url"], "https://example.com");

        for kind in [
            "heartbeat",
            "maintenance",
            "silence",
            "navigate",
            "update_monitor",
            "delete_monitor",
            "update_heartbeat",
            "delete_heartbeat",
            "patch_maintenance",
            "delete_maintenance",
            "create_service",
            "update_service",
            "restore_monitor_revision",
        ] {
            let ok_kind = json!({
                "choices": [{"message": {"content": json!({ "kind": kind, "draft": {} }).to_string()}}]
            });
            assert_eq!(parse_copilot_response(&ok_kind).unwrap().kind, kind);
        }

        let bad_kind = json!({
            "choices": [{"message": {"content": "{\"kind\": \"delete_all\", \"draft\": {}}"}}]
        });
        assert_eq!(
            parse_copilot_response(&bad_kind).unwrap_err(),
            "invalid_llm_payload"
        );

        let not_object_draft = json!({
            "choices": [{"message": {"content": "{\"kind\": \"search\", \"draft\": \"q\"}}"}}]
        });
        assert_eq!(
            parse_copilot_response(&not_object_draft).unwrap_err(),
            "invalid_llm_payload"
        );

        let prose = json!({"choices": [{"message": {"content": "no json here"}}]});
        assert_eq!(
            parse_copilot_response(&prose).unwrap_err(),
            "unparseable_response"
        );
    }

    #[test]
    fn fit_json_entries_drops_oversized_entry_whole() {
        let base = json!({"incident": {"id": 1}});
        let entries = vec![
            ("small".to_string(), json!({"ok": true})),
            ("huge".to_string(), Value::String("x".repeat(500))),
        ];
        let fitted = fit_json_entries(base, entries, 200);
        let parsed: Value = serde_json::from_str(&fitted).unwrap();
        assert!(parsed["tool_trace"]["small"].is_object());
        assert!(parsed["tool_trace"].get("huge").is_none());
    }

    #[test]
    fn estimate_cost_known_and_unknown_models() {
        // 1M input + 1M output on gpt-4o-mini: 0.15 + 0.60.
        assert_eq!(
            estimate_cost_usd("gpt-4o-mini", Some(1_000_000), Some(1_000_000)),
            Some(0.75)
        );
        assert_eq!(
            estimate_cost_usd("some-new-model", Some(10), Some(10)),
            None
        );
        assert_eq!(estimate_cost_usd("gpt-4o-mini", None, Some(10)), None);
    }

    #[test]
    fn host_from_header_strips_port_and_brackets() {
        assert_eq!(host_from_header("example.com:8443"), "example.com");
        assert_eq!(host_from_header("[2606:4700::1]:443"), "2606:4700::1");
        assert_eq!(host_from_header("example.com"), "example.com");
    }

    #[tokio::test]
    async fn call_llm_rejects_private_literal_without_network() {
        let config = LlmConfig {
            api_url: "http://127.0.0.1:9/v1/chat/completions".to_string(),
            api_key: "test-key".to_string(),
            model: DEFAULT_MODEL.to_string(),
            timeout_seconds: 1.0,
            ssrf: SsrfConfig::default(),
        };
        let outcome = call_llm(&config, "sys", "user").await;
        assert!(!outcome.ok);
        assert_eq!(outcome.reason, "ssrf_blocked");
    }

    #[tokio::test]
    async fn call_llm_unconfigured_and_invalid_url() {
        let unconfigured = LlmConfig {
            api_url: String::new(),
            api_key: String::new(),
            model: DEFAULT_MODEL.to_string(),
            timeout_seconds: 1.0,
            ssrf: SsrfConfig::default(),
        };
        assert_eq!(
            call_llm(&unconfigured, "s", "u").await.reason,
            "not_configured"
        );

        let mut bad = unconfigured.clone();
        bad.api_url = "not a url".to_string();
        bad.api_key = "k".to_string();
        assert_eq!(call_llm(&bad, "s", "u").await.reason, "invalid_url");
    }
}
