//! Tests for the extracted `core::llm` client: configuration helpers,
//! closed-schema response parsing, SSRF rejection, and the
//! deterministic-fallback contract when no platform key is configured.

use pulsegrid_rust::config::Config;
use pulsegrid_rust::core::llm::{call_llm, parse_llm_response, LlmConfig, LLM_TEXT_MAX};
use serde_json::{json, Value};

#[test]
fn org_aware_configuration_honors_platform_key_and_byok() {
    let cfg = Config::default();
    assert!(!cfg.agent_llm_configured());
    assert!(!cfg.agent_llm_configured_for_org(false));
    assert!(
        cfg.agent_llm_configured_for_org(true),
        "BYOK presence configures the org"
    );

    let cfg = Config {
        agent_llm_api_url: "https://llm.example.test/v1".to_string(),
        agent_llm_api_key: "platform-key".to_string(),
        ..Default::default()
    };
    assert!(cfg.agent_llm_configured());
    assert!(cfg.agent_llm_configured_for_org(false));
}

#[test]
fn platform_llm_config_is_none_when_unconfigured() {
    assert!(LlmConfig::platform(&Config::default()).is_none());
    let cfg = Config {
        agent_llm_api_url: "https://llm.example.test/v1".to_string(),
        ..Default::default()
    };
    // Key missing: still unconfigured (deterministic fallback applies).
    assert!(LlmConfig::platform(&cfg).is_none());
    let cfg = Config {
        agent_llm_api_key: "k".to_string(),
        ..cfg
    };
    let llm = LlmConfig::platform(&cfg).expect("configured");
    assert!(llm.configured());
    assert_eq!(llm.model, "gpt-4o-mini");
}

#[test]
fn parse_llm_response_requires_closed_schema_fields() {
    let envelope = |content: Value, usage: Value| -> Value {
        json!({
            "choices": [{"message": {"content": content}}],
            "model": "gpt-4o-mini",
            "usage": usage,
        })
    };
    let ok = envelope(
        json!(
            r#"{"summary": "API down", "root_cause_hypothesis": "upstream timeout", "confidence_score": 250}"#
        ),
        json!({"prompt_tokens": 42, "completion_tokens": 7, "total_tokens": 49}),
    );
    let outcome = parse_llm_response(&ok);
    assert!(outcome.ok, "{}", outcome.reason);
    assert_eq!(outcome.confidence, 100, "confidence clamps to 100");
    assert_eq!(outcome.prompt_tokens, Some(42));
    assert_eq!(outcome.completion_tokens, Some(7));
    assert_eq!(outcome.total_tokens, Some(49));

    // Missing confidence -> invalid payload (closed schema).
    let missing = envelope(
        json!(r#"{"summary": "x", "root_cause_hypothesis": "y"}"#),
        json!(null),
    );
    assert_eq!(parse_llm_response(&missing).reason, "invalid_llm_payload");

    // Non-JSON content -> unparseable.
    let not_json = envelope(json!("no json"), json!(null));
    assert_eq!(parse_llm_response(&not_json).reason, "unparseable_response");

    // Non-object envelope -> unparseable.
    let not_object = json!("plain string");
    assert_eq!(
        parse_llm_response(&not_object).reason,
        "unparseable_response"
    );

    // Long text is clipped, never rejected.
    let long = envelope(
        json!(format!(
            r#"{{"summary": "{}", "root_cause_hypothesis": "y", "confidence_score": 50}}"#,
            "x".repeat(LLM_TEXT_MAX + 500)
        )),
        json!(null),
    );
    let outcome = parse_llm_response(&long);
    assert!(outcome.ok);
    assert_eq!(outcome.summary.len(), LLM_TEXT_MAX);
}

#[tokio::test]
async fn call_llm_fails_closed_when_unconfigured_and_on_private_literal() {
    // Unconfigured: deterministic fallback, no network attempt.
    let llm = LlmConfig {
        api_url: "https://llm.example.test/v1".to_string(),
        api_key: String::new(),
        model: "gpt-4o-mini".to_string(),
        timeout_seconds: 1.0,
        ssrf: pulsegrid_rust::core::ssrf::SsrfConfig::default(),
    };
    let outcome = call_llm(&llm, "sys", "user").await;
    assert!(!outcome.ok);
    assert_eq!(outcome.reason, "not_configured");

    // Private literal host: SSRF-blocked before any dial.
    let llm = LlmConfig {
        api_url: "http://127.0.0.1:9/v1".to_string(),
        api_key: "k".to_string(),
        model: "gpt-4o-mini".to_string(),
        timeout_seconds: 1.0,
        ssrf: pulsegrid_rust::core::ssrf::SsrfConfig::default(),
    };
    let outcome = call_llm(&llm, "sys", "user").await;
    assert!(!outcome.ok);
    assert_eq!(outcome.reason, "ssrf_blocked");

    // A syntactically invalid URL fails closed without a dial.
    let llm = LlmConfig {
        api_url: "not-a-url".to_string(),
        api_key: "k".to_string(),
        model: "gpt-4o-mini".to_string(),
        timeout_seconds: 1.0,
        ssrf: pulsegrid_rust::core::ssrf::SsrfConfig::default(),
    };
    let outcome = call_llm(&llm, "sys", "user").await;
    assert!(!outcome.ok);
    assert_eq!(outcome.reason, "invalid_url");
}
