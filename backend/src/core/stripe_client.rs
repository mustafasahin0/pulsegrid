//! Port of `backend/app/core/stripe_client.py`.
//!
//! Form-encoded Stripe REST client (no SDK) plus webhook signature
//! verification. The verification semantics are byte-exact with Python:
//! the signed payload is `"{timestamp}.{raw_body}"`, only `v1` entries
//! count, the timestamp must be ASCII digits only, and the timestamp
//! must be within `tolerance_seconds` (default 300) of `now`. Secrets
//! never appear in logs: only method, path, status, and request id.

use std::time::Duration;

use hmac::{Hmac, KeyInit, Mac};
use serde_json::Value;
use sha2::Sha256;
use subtle::ConstantTimeEq;
use tracing::warn;

pub const DEFAULT_TOLERANCE_SECONDS: i64 = 300;
pub const DEFAULT_API_VERSION: &str = "2026-12-16.endive";
pub const DEFAULT_BASE_URL: &str = "https://api.stripe.com";

/// Stripe API failure. `status_code` is `None` for transport errors
/// (connection failure, timeout, malformed response), mirroring
/// Python's `StripeApiError`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StripeApiError {
    pub status_code: Option<u16>,
}

impl StripeApiError {
    fn status(status: u16) -> Self {
        Self {
            status_code: Some(status),
        }
    }

    fn transport() -> Self {
        Self { status_code: None }
    }
}

impl std::fmt::Display for StripeApiError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self.status_code {
            Some(status) => write!(f, "Stripe API error (status {status})"),
            None => write!(f, "Stripe API transport error"),
        }
    }
}

impl std::error::Error for StripeApiError {}

/// Verify a `Stripe-Signature` header against the RAW request body.
///
/// Returns `true` only when a `t` timestamp and at least one `v1`
/// signature are present, the timestamp is ASCII digits only and
/// within `tolerance_seconds` of `now` (epoch seconds), and one `v1`
/// entry matches the HMAC-SHA256 of `"{timestamp}.{payload}"`
/// (constant-time comparison). Malformed headers never panic.
pub fn verify_webhook_signature(
    payload: &[u8],
    signature_header: Option<&str>,
    secret: &str,
    now: Option<i64>,
    tolerance_seconds: i64,
) -> bool {
    let Some(header) = signature_header else {
        return false;
    };
    let mut timestamp_token: Option<String> = None;
    let mut signatures: Vec<&str> = Vec::new();
    for part in header.split(',') {
        let Some((key, value)) = part.split_once('=') else {
            continue;
        };
        match key.trim() {
            "t" => {
                if timestamp_token.is_none() {
                    timestamp_token = Some(value.trim().to_string());
                }
            }
            "v1" => {
                let value = value.trim();
                if !value.is_empty() {
                    signatures.push(value);
                }
            }
            _ => {}
        }
    }
    let Some(timestamp_token) = timestamp_token else {
        return false;
    };
    if signatures.is_empty() {
        return false;
    }
    // Strict ASCII digits only (Python: `isdigit()` + `isascii()`).
    if timestamp_token.is_empty() || !timestamp_token.bytes().all(|b| b.is_ascii_digit()) {
        return false;
    }
    let Ok(timestamp) = timestamp_token.parse::<i64>() else {
        return false;
    };
    let now = now.unwrap_or_else(|| {
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs() as i64)
            .unwrap_or(0)
    });
    if (now - timestamp).unsigned_abs() as i64 > tolerance_seconds {
        return false;
    }
    let mut signed = Vec::with_capacity(timestamp_token.len() + 1 + payload.len());
    signed.extend_from_slice(timestamp_token.as_bytes());
    signed.push(b'.');
    signed.extend_from_slice(payload);
    let mut mac = Hmac::<Sha256>::new_from_slice(secret.as_bytes()).expect("HMAC accepts any key");
    mac.update(&signed);
    let expected = hex_encode(&mac.finalize().into_bytes());
    signatures.iter().any(|sig| {
        sig.is_ascii() && {
            let left = expected.as_bytes();
            let right = sig.as_bytes();
            if left.len() != right.len() {
                return false;
            }
            // Constant-time comparison over equal-length inputs.
            left.ct_eq(right).into()
        }
    })
}

fn hex_encode(bytes: &[u8]) -> String {
    let mut out = String::with_capacity(bytes.len() * 2);
    for b in bytes {
        out.push_str(&format!("{b:02x}"));
    }
    out
}

/// Form-encode `(key, value)` pairs with Stripe's bracketed nesting
/// already flattened by the caller, e.g. `("metadata[org_id]", "7")`.
fn form_body(pairs: &[(String, String)]) -> String {
    let mut serializer = url::form_urlencoded::Serializer::new(String::new());
    for (key, value) in pairs {
        serializer.append_pair(key, value);
    }
    serializer.finish()
}

pub struct StripeClient {
    secret_key: String,
    api_version: String,
    base_url: String,
    client: reqwest::Client,
}

impl StripeClient {
    pub fn new(secret_key: &str) -> Self {
        Self::with_options(secret_key, DEFAULT_API_VERSION, DEFAULT_BASE_URL, 10.0)
    }

    pub fn with_options(
        secret_key: &str,
        api_version: &str,
        base_url: &str,
        timeout_seconds: f64,
    ) -> Self {
        let client = reqwest::Client::builder()
            .timeout(Duration::from_secs_f64(timeout_seconds.max(0.1)))
            .redirect(reqwest::redirect::Policy::none())
            .build()
            .expect("reqwest client build");
        Self {
            secret_key: secret_key.to_string(),
            api_version: api_version.to_string(),
            base_url: base_url.trim_end_matches('/').to_string(),
            client,
        }
    }

    async fn request(
        &self,
        method: reqwest::Method,
        path: &str,
        form: Option<String>,
        idempotency_key: Option<&str>,
    ) -> Result<Value, StripeApiError> {
        let url = format!("{}{path}", self.base_url);
        let mut req = self
            .client
            .request(method, &url)
            .header("Authorization", format!("Bearer {}", self.secret_key))
            .header("Stripe-Version", self.api_version.clone());
        if let Some(form) = form {
            req = req
                .header("Content-Type", "application/x-www-form-urlencoded")
                .body(form);
        }
        if let Some(key) = idempotency_key {
            req = req.header("Idempotency-Key", key);
        }
        let response = req.send().await.map_err(|_| StripeApiError::transport())?;
        let status = response.status();
        let request_id = response
            .headers()
            .get("Request-Id")
            .and_then(|v| v.to_str().ok())
            .map(str::to_string);
        if !status.is_success() {
            warn!(
                method = %response.url().path(),
                status = status.as_u16(),
                request_id = request_id.as_deref(),
                "Stripe API request failed"
            );
            return Err(StripeApiError::status(status.as_u16()));
        }
        let body = response
            .text()
            .await
            .map_err(|_| StripeApiError::transport())?;
        let parsed: Value = serde_json::from_str(&body).map_err(|_| StripeApiError::transport())?;
        if !parsed.is_object() {
            return Err(StripeApiError::transport());
        }
        Ok(parsed)
    }

    /// `POST /v1/customers` with `metadata[k]` entries.
    pub async fn create_customer(
        &self,
        email: &str,
        name: &str,
        metadata: &[(&str, &str)],
    ) -> Result<Value, StripeApiError> {
        let mut pairs: Vec<(String, String)> = vec![
            ("email".into(), email.to_string()),
            ("name".into(), name.to_string()),
        ];
        for (key, value) in metadata {
            pairs.push((format!("metadata[{key}]"), (*value).to_string()));
        }
        self.request(
            reqwest::Method::POST,
            "/v1/customers",
            Some(form_body(&pairs)),
            None,
        )
        .await
    }

    /// `POST /v1/checkout/sessions` for a subscription checkout.
    #[allow(clippy::too_many_arguments)]
    pub async fn create_checkout_session(
        &self,
        customer_id: &str,
        price_id: &str,
        success_url: &str,
        cancel_url: &str,
        org_id: i32,
        plan_id: &str,
        idempotency_key: &str,
        quantity: i64,
        trial_period_days: Option<i64>,
    ) -> Result<Value, StripeApiError> {
        let mut pairs: Vec<(String, String)> = vec![
            ("mode".into(), "subscription".into()),
            ("customer".into(), customer_id.into()),
            ("line_items[0][price]".into(), price_id.into()),
            ("line_items[0][quantity]".into(), quantity.to_string()),
            ("success_url".into(), success_url.into()),
            ("cancel_url".into(), cancel_url.into()),
            ("metadata[org_id]".into(), org_id.to_string()),
            (
                "subscription_data[metadata][org_id]".into(),
                org_id.to_string(),
            ),
            (
                "subscription_data[metadata][plan_id]".into(),
                plan_id.to_string(),
            ),
        ];
        if let Some(days) = trial_period_days {
            pairs.push((
                "subscription_data[trial_period_days]".into(),
                days.to_string(),
            ));
        }
        self.request(
            reqwest::Method::POST,
            "/v1/checkout/sessions",
            Some(form_body(&pairs)),
            Some(idempotency_key),
        )
        .await
    }

    /// `POST /v1/billing_portal/sessions` (no Idempotency-Key, mirroring
    /// Python).
    pub async fn create_billing_portal_session(
        &self,
        customer_id: &str,
        return_url: &str,
    ) -> Result<Value, StripeApiError> {
        let pairs: Vec<(String, String)> = vec![
            ("customer".into(), customer_id.to_string()),
            ("return_url".into(), return_url.to_string()),
        ];
        self.request(
            reqwest::Method::POST,
            "/v1/billing_portal/sessions",
            Some(form_body(&pairs)),
            None,
        )
        .await
    }

    /// `GET /v1/subscriptions/{id}`.
    pub async fn retrieve_subscription(
        &self,
        subscription_id: &str,
    ) -> Result<Value, StripeApiError> {
        self.request(
            reqwest::Method::GET,
            &format!("/v1/subscriptions/{subscription_id}"),
            None,
            None,
        )
        .await
    }

    /// `POST /v1/subscriptions/{id}` to set the first item's quantity,
    /// with `proration_behavior=create_prorations` and a stable
    /// `seat-sync:{subscription_id}:{quantity}` Idempotency-Key.
    pub async fn update_subscription_quantity(
        &self,
        subscription_id: &str,
        item_id: &str,
        quantity: i64,
    ) -> Result<Value, StripeApiError> {
        let pairs: Vec<(String, String)> = vec![
            ("items[0][id]".into(), item_id.to_string()),
            ("items[0][quantity]".into(), quantity.to_string()),
            ("proration_behavior".into(), "create_prorations".into()),
        ];
        self.request(
            reqwest::Method::POST,
            &format!("/v1/subscriptions/{subscription_id}"),
            Some(form_body(&pairs)),
            Some(&format!("seat-sync:{subscription_id}:{quantity}")),
        )
        .await
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const SECRET: &str = "whsec_test";
    const NOW: i64 = 1_700_000_000;

    fn sign(secret: &str, timestamp: i64, payload: &[u8]) -> String {
        let mut signed = timestamp.to_string().into_bytes();
        signed.push(b'.');
        signed.extend_from_slice(payload);
        let mut mac = Hmac::<Sha256>::new_from_slice(secret.as_bytes()).unwrap();
        mac.update(&signed);
        hex_encode(&mac.finalize().into_bytes())
    }

    #[test]
    fn valid_signature_accepted() {
        let payload = br#"{"id":"evt_1","type":"checkout.session.completed"}"#;
        let header = format!("t={NOW},v1={}", sign(SECRET, NOW, payload));
        assert!(verify_webhook_signature(
            payload,
            Some(&header),
            SECRET,
            Some(NOW),
            300
        ));
    }

    #[test]
    fn tampered_payload_rejected() {
        let header = format!("t={NOW},v1={}", sign(SECRET, NOW, br#"{"id":"evt_1"}"#));
        assert!(!verify_webhook_signature(
            br#"{"id":"evt_2"}"#,
            Some(&header),
            SECRET,
            Some(NOW),
            300
        ));
    }

    #[test]
    fn missing_or_malformed_header_rejected() {
        let payload = b"{}";
        assert!(!verify_webhook_signature(
            payload,
            None,
            SECRET,
            Some(NOW),
            300
        ));
        assert!(!verify_webhook_signature(
            payload,
            Some(""),
            SECRET,
            Some(NOW),
            300
        ));
        assert!(!verify_webhook_signature(
            payload,
            Some("t=abc,v1=00"),
            SECRET,
            Some(NOW),
            300
        ));
        // Non-ASCII digit timestamp rejected.
        assert!(!verify_webhook_signature(
            payload,
            Some("t=١٢٣,v1=00"),
            SECRET,
            Some(NOW),
            300
        ));
        assert!(!verify_webhook_signature(
            payload,
            Some("v1=00"),
            SECRET,
            Some(NOW),
            300
        ));
        assert!(!verify_webhook_signature(
            payload,
            Some("t=1700000000"),
            SECRET,
            Some(NOW),
            300
        ));
        assert!(!verify_webhook_signature(
            payload,
            Some("t=1700000000,v1="),
            SECRET,
            Some(NOW),
            300
        ));
    }

    #[test]
    fn stale_timestamp_rejected_and_tolerance_boundary() {
        let payload = b"{}";
        let header = format!("t={NOW},v1={}", sign(SECRET, NOW, payload));
        assert!(!verify_webhook_signature(
            payload,
            Some(&header),
            SECRET,
            Some(NOW - 301),
            300
        ));
        assert!(verify_webhook_signature(
            payload,
            Some(&header),
            SECRET,
            Some(NOW - 300),
            300
        ));
        assert!(verify_webhook_signature(
            payload,
            Some(&header),
            SECRET,
            Some(NOW + 300),
            300
        ));
        assert!(!verify_webhook_signature(
            payload,
            Some(&header),
            SECRET,
            Some(NOW + 301),
            300
        ));
    }

    #[test]
    fn any_matching_v1_accepted_wrong_secret_rejected() {
        let payload = b"hello";
        let good = sign(SECRET, NOW, payload);
        let header = format!("t={NOW},v1=deadbeef,v1={good}");
        assert!(verify_webhook_signature(
            payload,
            Some(&header),
            SECRET,
            Some(NOW),
            300
        ));
        assert!(!verify_webhook_signature(
            payload,
            Some(&header),
            "whsec_other",
            Some(NOW),
            300
        ));
    }

    #[test]
    fn form_body_encodes_nested_keys() {
        let body = form_body(&[
            ("metadata[org_id]".into(), "7".into()),
            ("line_items[0][price]".into(), "price_1".into()),
        ]);
        assert!(body.contains("metadata%5Borg_id%5D=7"));
        assert!(body.contains("line_items%5B0%5D%5Bprice%5D=price_1"));
    }
}
