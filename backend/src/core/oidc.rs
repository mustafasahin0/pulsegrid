//! OIDC SSO service layer: discovery, JWKS, PKCE, id_token
//! verification — ported from `backend/app/core/oidc.py`.
//!
//! All IdP fetches go through `crate::core::ssrf::pin_http_url` at
//! connect time (DNS re-validated and pinned; Host header and TLS SNI
//! restored via a per-request `reqwest` `resolve()` mapping), never
//! follow redirects, and are bounded in size. Errors carry only
//! closed, log/audit-safe reason strings — never `str(exc)` or URLs.
//!
//! Client secrets and PKCE verifiers are Fernet-encrypted at rest with
//! the same `MFA_ENCRYPTION_KEY` derivation as TOTP secrets (see
//! `crate::core::totp`). States, nonces, and link tokens are stored
//! only as SHA-256 hexdigests.

use std::collections::HashMap;
use std::net::{IpAddr, SocketAddr};
use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine as _};
use jsonwebtoken::{decode, decode_header, Algorithm, DecodingKey, Validation};
use serde_json::Value;
use sha2::{Digest, Sha256};
use subtle::ConstantTimeEq;
use url::Url;

use crate::config::Config;
use crate::core::security::{hash_token, new_token_urlsafe32, random_bytes};
use crate::core::ssrf::{pin_http_url, validate_http_url, SystemResolver};
use crate::core::totp::{decrypt_secret, encrypt_secret, DecryptError};

pub const MAX_BODY_BYTES: usize = 256 * 1024;
pub const ID_TOKEN_LEEWAY_SECONDS: u64 = 30;

// --- Errors (fixed-string reasons only) ---------------------------------------

#[derive(Debug)]
pub enum OidcError {
    Discovery(DiscoveryReason),
    Jwks(JwksReason),
    TokenExchange,
    IdToken,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DiscoveryReason {
    SsrfBlocked,
    Invalid,
    Unreachable,
}

impl DiscoveryReason {
    /// Audit/response-safe reason string (Python `DiscoveryError.reason`).
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::SsrfBlocked => "ssrf_blocked",
            Self::Invalid => "invalid_discovery",
            Self::Unreachable => "discovery_unreachable",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum JwksReason {
    SsrfBlocked,
    Invalid,
    Unreachable,
}

impl OidcError {
    pub fn discovery(reason: DiscoveryReason) -> Self {
        Self::Discovery(reason)
    }
}

// --- Generation / hashing ------------------------------------------------------

/// SHA-256 hexdigest — the only form of state/nonce/link token stored.
pub fn hash_state_token(value: &str) -> String {
    hash_token(value)
}

pub fn new_state() -> String {
    new_token_urlsafe32()
}

pub fn new_nonce() -> String {
    new_token_urlsafe32()
}

pub fn new_pkce_verifier() -> String {
    // `secrets.token_urlsafe(64)`: 64 random bytes, base64url no padding.
    let bytes = random_bytes(64);
    URL_SAFE_NO_PAD.encode(bytes)
}

pub fn pkce_challenge(verifier: &str) -> String {
    let mut hasher = Sha256::new();
    hasher.update(verifier.as_bytes());
    URL_SAFE_NO_PAD.encode(hasher.finalize())
}

pub fn new_link_token() -> String {
    new_token_urlsafe32()
}

/// Issuer comparison normalization: strip exactly one trailing slash.
pub fn normalize_issuer_url(url: &str) -> &str {
    url.strip_suffix('/').unwrap_or(url)
}

// --- Encryption at rest ---------------------------------------------------------

pub fn encrypt_client_secret(config: &Config, plain: &str) -> Result<String, DecryptError> {
    encrypt_secret(config, plain)
}

pub fn decrypt_client_secret(config: &Config, ciphertext: &str) -> Result<String, DecryptError> {
    decrypt_secret(config, ciphertext)
}

pub fn encrypt_pkce_verifier(config: &Config, plain: &str) -> Result<String, DecryptError> {
    encrypt_secret(config, plain)
}

pub fn decrypt_pkce_verifier(config: &Config, ciphertext: &str) -> Result<String, DecryptError> {
    decrypt_secret(config, ciphertext)
}

// --- Save-time issuer validation -------------------------------------------------

/// Save-time validation for a provider `issuer_url`. https-only
/// unconditionally — the explicit scheme check runs *before* SSRF
/// validation because the SSRF helper returns early under
/// `SSRF_ALLOW_PRIVATE_TARGETS`, and that monitor opt-in must never
/// weaken IdP trust. Callers map `false` to 422.
pub fn is_valid_issuer_url(config: &Config, url: &str) -> bool {
    let Ok(parsed) = Url::parse(url) else {
        return false;
    };
    if !parsed.scheme().eq_ignore_ascii_case("https") {
        return false;
    }
    validate_http_url(&config.ssrf, &SystemResolver, url).is_ok()
}

// --- HTTP seam -------------------------------------------------------------------

enum PinnedError {
    Ssrf,
    TooLarge,
    Transport,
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

/// One pinned, bounded, redirect-free request. Returns `(status, body)`.
/// Non-200 answers return an empty body (Python parity). Callers map
/// `PinnedError` by variant only.
async fn pinned_request(
    config: &Config,
    method: reqwest::Method,
    url: &str,
    headers: &[(&str, &str)],
    form: Option<&[(String, String)]>,
    basic_auth: Option<(&str, &str)>,
) -> Result<(u16, Vec<u8>), PinnedError> {
    let (pinned_url, host_header, sni) = pin_http_url(&config.ssrf, url)
        .await
        .map_err(|_| PinnedError::Ssrf)?;
    let mut builder = reqwest::Client::builder()
        .timeout(Duration::from_secs_f64(
            config.oidc_http_timeout_seconds.max(1.0),
        ))
        .redirect(reqwest::redirect::Policy::none());
    let request_url = match host_header {
        Some(header) => {
            let pinned = Url::parse(&pinned_url).map_err(|_| PinnedError::Transport)?;
            let ip: IpAddr = pinned
                .host_str()
                .and_then(|h| h.parse().ok())
                .ok_or(PinnedError::Transport)?;
            let port = pinned
                .port_or_known_default()
                .ok_or(PinnedError::Transport)?;
            // Rebuild the URL with the original host so reqwest derives
            // the Host header and TLS SNI from it, while `resolve`
            // dials the SSRF-validated pinned IP.
            let original_host = sni.unwrap_or_else(|| host_from_header(header.as_str()));
            let mut restored = pinned.clone();
            restored
                .set_host(Some(original_host.as_str()))
                .map_err(|_| PinnedError::Transport)?;
            builder = builder.resolve(&original_host, SocketAddr::new(ip, port));
            restored.to_string()
        }
        None => pinned_url,
    };
    let client = builder.build().map_err(|_| PinnedError::Transport)?;
    let mut req = client.request(method, &request_url);
    for (name, value) in headers {
        req = req.header(*name, *value);
    }
    if let Some(form) = form {
        let mut serializer = url::form_urlencoded::Serializer::new(String::new());
        for (key, value) in form {
            serializer.append_pair(key, value);
        }
        req = req
            .header("Content-Type", "application/x-www-form-urlencoded")
            .body(serializer.finish());
    }
    if let Some((user, pass)) = basic_auth {
        req = req.basic_auth(user, Some(pass));
    }
    let mut response = req.send().await.map_err(|_| PinnedError::Transport)?;
    let status = response.status().as_u16();
    if status != 200 {
        return Ok((status, Vec::new()));
    }
    let mut chunks: Vec<u8> = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|_| PinnedError::Transport)? {
        if chunks.len() + chunk.len() > MAX_BODY_BYTES {
            return Err(PinnedError::TooLarge);
        }
        chunks.extend_from_slice(&chunk);
    }
    Ok((status, chunks))
}

fn parse_json_object(body: &[u8]) -> Option<Value> {
    let value: Value = serde_json::from_slice(body).ok()?;
    if value.is_object() {
        Some(value)
    } else {
        None
    }
}

fn map_discovery_error(err: PinnedError) -> OidcError {
    match err {
        PinnedError::Ssrf => OidcError::Discovery(DiscoveryReason::SsrfBlocked),
        PinnedError::TooLarge | PinnedError::Transport => {
            OidcError::Discovery(DiscoveryReason::Unreachable)
        }
    }
}

fn map_jwks_error(err: PinnedError) -> OidcError {
    match err {
        PinnedError::Ssrf => OidcError::Jwks(JwksReason::SsrfBlocked),
        PinnedError::TooLarge | PinnedError::Transport => OidcError::Jwks(JwksReason::Unreachable),
    }
}

// --- Discovery --------------------------------------------------------------------

#[derive(Debug, Clone)]
pub struct DiscoveryDocument {
    pub issuer: String,
    pub authorization_endpoint: String,
    pub token_endpoint: String,
    pub jwks_uri: String,
    pub token_endpoint_auth_methods: Vec<String>,
}

fn invalid_discovery() -> OidcError {
    OidcError::Discovery(DiscoveryReason::Invalid)
}

pub fn validate_discovery(doc: &Value, issuer_url: &str) -> Result<DiscoveryDocument, OidcError> {
    let issuer = doc.get("issuer").and_then(Value::as_str).unwrap_or("");
    if normalize_issuer_url(issuer) != normalize_issuer_url(issuer_url) {
        return Err(invalid_discovery());
    }
    let mut endpoints = std::collections::HashMap::new();
    for key in ["authorization_endpoint", "token_endpoint", "jwks_uri"] {
        let Some(value) = doc
            .get(key)
            .and_then(Value::as_str)
            .filter(|v| !v.is_empty())
        else {
            return Err(invalid_discovery());
        };
        let Ok(parsed) = Url::parse(value) else {
            return Err(invalid_discovery());
        };
        if !parsed.scheme().eq_ignore_ascii_case("https") {
            return Err(invalid_discovery());
        }
        endpoints.insert(key, value.to_string());
    }
    let Some(response_types) = doc
        .get("response_types_supported")
        .and_then(Value::as_array)
    else {
        return Err(invalid_discovery());
    };
    if !response_types.iter().any(|v| v.as_str() == Some("code")) {
        return Err(invalid_discovery());
    }
    if let Some(grant_types) = doc.get("grant_types_supported").and_then(Value::as_array) {
        if !grant_types
            .iter()
            .any(|v| v.as_str() == Some("authorization_code"))
        {
            return Err(invalid_discovery());
        }
    }
    if let Some(scopes) = doc.get("scopes_supported").and_then(Value::as_array) {
        if !scopes.iter().any(|v| v.as_str() == Some("openid")) {
            return Err(invalid_discovery());
        }
    }
    let advertised = doc
        .get("token_endpoint_auth_methods_supported")
        .and_then(Value::as_array);
    let auth_methods: Vec<String> = advertised
        .map(|arr| {
            arr.iter()
                .filter_map(Value::as_str)
                .map(str::to_string)
                .collect()
        })
        .unwrap_or_default();
    // When advertised, at least one client-secret method must be present
    // (Python accepts a missing field, defaulting to empty).
    if advertised.is_some()
        && !auth_methods.contains(&"client_secret_basic".to_string())
        && !auth_methods.contains(&"client_secret_post".to_string())
    {
        return Err(invalid_discovery());
    }
    Ok(DiscoveryDocument {
        issuer: issuer.to_string(),
        authorization_endpoint: endpoints["authorization_endpoint"].clone(),
        token_endpoint: endpoints["token_endpoint"].clone(),
        jwks_uri: endpoints["jwks_uri"].clone(),
        token_endpoint_auth_methods: auth_methods,
    })
}

type DiscoveryCache = Mutex<HashMap<String, (Instant, DiscoveryDocument)>>;

fn discovery_cache() -> &'static DiscoveryCache {
    static CACHE: OnceLock<DiscoveryCache> = OnceLock::new();
    CACHE.get_or_init(|| Mutex::new(HashMap::new()))
}

/// Test/maintenance hook: drop all cached discovery documents.
pub fn clear_discovery_cache() {
    discovery_cache().lock().unwrap().clear();
}

pub async fn fetch_discovery(
    config: &Config,
    issuer_url: &str,
    force: bool,
) -> Result<DiscoveryDocument, OidcError> {
    if !force {
        let mut cache = discovery_cache().lock().unwrap();
        let fresh = cache
            .get(issuer_url)
            .filter(|(expires_at, _)| *expires_at > Instant::now())
            .cloned();
        if let Some((_, cached)) = fresh {
            return Ok(cached);
        }
        cache.remove(issuer_url);
    }
    let url = format!(
        "{}/.well-known/openid-configuration",
        normalize_issuer_url(issuer_url)
    );
    let (status, body) = pinned_request(
        config,
        reqwest::Method::GET,
        &url,
        &[("Accept", "application/json")],
        None,
        None,
    )
    .await
    .map_err(map_discovery_error)?;
    if status != 200 {
        return Err(OidcError::Discovery(DiscoveryReason::Unreachable));
    }
    let Some(doc) = parse_json_object(&body) else {
        return Err(invalid_discovery());
    };
    let validated = validate_discovery(&doc, issuer_url)?;
    let ttl = Duration::from_secs(config.oidc_discovery_cache_ttl_seconds.max(1) as u64);
    discovery_cache().lock().unwrap().insert(
        issuer_url.to_string(),
        (Instant::now() + ttl, validated.clone()),
    );
    Ok(validated)
}

// --- JWKS -------------------------------------------------------------------------

fn key_for_kid(keys: &[Value], kid: &str) -> Option<DecodingKey> {
    for jwk in keys {
        if jwk.get("kid").and_then(Value::as_str) == Some(kid)
            && jwk.get("kty").and_then(Value::as_str) == Some("RSA")
        {
            if let (Some(n), Some(e)) = (
                jwk.get("n").and_then(Value::as_str),
                jwk.get("e").and_then(Value::as_str),
            ) {
                if let Ok(key) = DecodingKey::from_rsa_components(n, e) {
                    return Some(key);
                }
            }
        }
    }
    None
}

/// Fetch and structurally validate a JWKS document (no cache).
pub async fn fetch_jwks(config: &Config, jwks_uri: &str) -> Result<Vec<Value>, OidcError> {
    let (status, body) = pinned_request(
        config,
        reqwest::Method::GET,
        jwks_uri,
        &[("Accept", "application/json")],
        None,
        None,
    )
    .await
    .map_err(map_jwks_error)?;
    if status != 200 {
        return Err(OidcError::Jwks(JwksReason::Unreachable));
    }
    let Some(doc) = parse_json_object(&body) else {
        return Err(OidcError::Jwks(JwksReason::Invalid));
    };
    let Some(keys) = doc.get("keys").and_then(Value::as_array) else {
        return Err(OidcError::Jwks(JwksReason::Invalid));
    };
    Ok(keys.iter().filter(|key| key.is_object()).cloned().collect())
}

// --- id_token verification ----------------------------------------------------------

pub async fn verify_id_token_for_discovery(
    config: &Config,
    token: &str,
    discovery: &DiscoveryDocument,
    client_id: &str,
    expected_issuer: &str,
    expected_nonce_hash: &str,
) -> Result<Value, OidcError> {
    let header = decode_header(token).map_err(|_| OidcError::IdToken)?;
    if header.alg != Algorithm::RS256 {
        return Err(OidcError::IdToken);
    }
    let Some(kid) = header.kid.as_deref().filter(|k| !k.is_empty()) else {
        return Err(OidcError::IdToken);
    };
    let mut keys = fetch_jwks(config, &discovery.jwks_uri).await?;
    let mut key = key_for_kid(&keys, kid);
    if key.is_none() {
        // Key rotation: refetch once, then fail.
        keys = fetch_jwks(config, &discovery.jwks_uri).await?;
        key = key_for_kid(&keys, kid);
    }
    let Some(key) = key else {
        return Err(OidcError::IdToken);
    };
    verify_id_token_with_key(&key, token, client_id, expected_issuer, expected_nonce_hash)
}

/// Verify an RS256 id_token against an already-selected signing key:
/// audience/issuer/required-claim checks, expiry with the OIDC leeway,
/// and a constant-time nonce-digest comparison. Split out of
/// `verify_id_token_for_discovery` so the signature/claim/nonce logic
/// is unit-testable without a live JWKS endpoint (SSRF blocks a
/// loopback mock IdP in this crate's test environment).
fn verify_id_token_with_key(
    key: &DecodingKey,
    token: &str,
    client_id: &str,
    expected_issuer: &str,
    expected_nonce_hash: &str,
) -> Result<Value, OidcError> {
    let mut validation = Validation::new(Algorithm::RS256);
    validation.set_audience(&[client_id]);
    validation.set_issuer(&[expected_issuer]);
    validation.set_required_spec_claims(&["exp", "iat", "aud", "iss", "sub"]);
    validation.leeway = ID_TOKEN_LEEWAY_SECONDS;
    validation.validate_exp = true;
    let data = decode::<Value>(token, key, &validation).map_err(|_| OidcError::IdToken)?;
    let nonce = data
        .claims
        .get("nonce")
        .and_then(Value::as_str)
        .ok_or(OidcError::IdToken)?;
    let digest = hash_token(nonce);
    // Constant-time compare; a length mismatch also fails closed.
    if digest.len() != expected_nonce_hash.len()
        || !bool::from(digest.as_bytes().ct_eq(expected_nonce_hash.as_bytes()))
    {
        return Err(OidcError::IdToken);
    }
    Ok(data.claims)
}

// --- Token exchange ------------------------------------------------------------------

pub async fn exchange_code(
    config: &Config,
    discovery: &DiscoveryDocument,
    code: &str,
    code_verifier: &str,
    redirect_uri: &str,
    client_id: &str,
    client_secret: &str,
) -> Result<String, OidcError> {
    let mut form: Vec<(String, String)> = vec![
        ("grant_type".into(), "authorization_code".into()),
        ("code".into(), code.to_string()),
        ("code_verifier".into(), code_verifier.to_string()),
        ("redirect_uri".into(), redirect_uri.to_string()),
        ("client_id".into(), client_id.to_string()),
    ];
    let methods = &discovery.token_endpoint_auth_methods;
    let basic_auth = if !methods.is_empty()
        && !methods.contains(&"client_secret_basic".to_string())
        && methods.contains(&"client_secret_post".to_string())
    {
        form.push(("client_secret".into(), client_secret.to_string()));
        None
    } else {
        Some((client_id, client_secret))
    };
    let (status, body) = pinned_request(
        config,
        reqwest::Method::POST,
        &discovery.token_endpoint,
        &[],
        Some(&form),
        basic_auth,
    )
    .await
    .map_err(|_| OidcError::TokenExchange)?;
    if status != 200 {
        return Err(OidcError::TokenExchange);
    }
    let Some(doc) = parse_json_object(&body) else {
        return Err(OidcError::TokenExchange);
    };
    doc.get("id_token")
        .and_then(Value::as_str)
        .filter(|v| !v.is_empty())
        .map(str::to_string)
        .ok_or(OidcError::TokenExchange)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn test_config() -> Config {
        Config::default()
    }

    fn discovery_doc() -> Value {
        serde_json::json!({
            "issuer": "https://idp.example",
            "authorization_endpoint": "https://idp.example/auth",
            "token_endpoint": "https://idp.example/token",
            "jwks_uri": "https://idp.example/keys",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code"],
            "scopes_supported": ["openid", "email"],
            "token_endpoint_auth_methods_supported": ["client_secret_basic"]
        })
    }

    #[test]
    fn discovery_accepts_trailing_slash_mismatch() {
        let doc = validate_discovery(&discovery_doc(), "https://idp.example/").unwrap();
        assert_eq!(doc.issuer, "https://idp.example");
    }

    #[test]
    fn discovery_rejects_wrong_issuer_and_http_endpoints() {
        let mut doc = discovery_doc();
        doc["issuer"] = Value::String("https://evil.example".into());
        assert!(matches!(
            validate_discovery(&doc, "https://idp.example"),
            Err(OidcError::Discovery(DiscoveryReason::Invalid))
        ));
        let mut doc = discovery_doc();
        doc["token_endpoint"] = Value::String("http://idp.example/token".into());
        assert!(validate_discovery(&doc, "https://idp.example").is_err());
        let mut doc = discovery_doc();
        doc["response_types_supported"] = serde_json::json!(["token"]);
        assert!(validate_discovery(&doc, "https://idp.example").is_err());
    }

    #[test]
    fn discovery_rejects_post_only_without_basic_and_accepts_post_only() {
        let mut doc = discovery_doc();
        doc["token_endpoint_auth_methods_supported"] = serde_json::json!(["none"]);
        assert!(validate_discovery(&doc, "https://idp.example").is_err());
        let mut doc = discovery_doc();
        doc["token_endpoint_auth_methods_supported"] = serde_json::json!(["client_secret_post"]);
        assert!(validate_discovery(&doc, "https://idp.example").is_ok());
    }

    #[test]
    fn pkce_challenge_is_s256_unpadded() {
        let challenge = pkce_challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk");
        assert_eq!(challenge, "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM");
        assert!(!challenge.contains('='));
    }

    #[test]
    fn normalize_issuer_strips_exactly_one_slash() {
        assert_eq!(
            normalize_issuer_url("https://idp.example/"),
            "https://idp.example"
        );
        assert_eq!(
            normalize_issuer_url("https://idp.example//"),
            "https://idp.example/"
        );
        assert_eq!(
            normalize_issuer_url("https://idp.example"),
            "https://idp.example"
        );
    }

    #[test]
    fn client_secret_round_trips_through_fernet() {
        let mut config = test_config();
        config.secret_key = Some("test-secret-key-at-least-32-chars-long".into());
        let encrypted = encrypt_client_secret(&config, "s3cr3t").unwrap();
        assert_eq!(
            decrypt_client_secret(&config, &encrypted).unwrap(),
            "s3cr3t"
        );
        assert!(decrypt_client_secret(&config, "not-a-fernet-token").is_err());
    }

    #[test]
    fn validate_issuer_requires_https() {
        let config = test_config();
        assert!(!is_valid_issuer_url(&config, "http://idp.example"));
        assert!(!is_valid_issuer_url(&config, "not a url"));
    }

    // --- RS256 id_token verification (throwaway test keypair) -----------------
    //
    // Generated once with `openssl genrsa` (2048-bit). The private half is
    // embedded as standard-base64 PKCS#1 DER for signing; the public half
    // is embedded as a JWKS `n`/`e` pair. Not a production secret.

    const TEST_PRIVATE_KEY_DER_B64: &str = "MIIEpAIBAAKCAQEA7D7xTpd6wqy5ZkHG1W2r44jipSsZzzwAVRQKCmLIrbuepGXVp9OPh+O7NL/H7+7TbFYNeMlG5GJe5m25qfyz0gCZqux4RvLxLsyWIThUT2qb963cUb4MDOS1dt+werbSvoGPYX9VU3BsicOpvJVcgJMzLCQlDv2mm1TeEVO6p045m54iodOSsaRAwi4wDizDrRl59Q3ubSTd3bxOk6AmSiN8uR7heIiQhuEOEsAC/cxpcHDmuY6/a1Lg2AvO+H9nEbjXeY1ijzsSrDhWi7Ni0G/fbI19MxP/DzN8Qez1hKeCt3Eq5Og97qYO6IyUWt7KNTobpwy3pqIWmGVdHMMACwIDAQABAoIBAHzx6SO8v8NYIJHxddyJLWCgk+Xw/qx4umBEwe6uQh6IXSXrae1h2cZv7iG+0FqYQB9K/8MDCMhfMnvCSnCZ4uzNPniEqjQz5tTuhPQ623RJGQYMYLqmva7QAx1EvwyXxqvUz+UruA/yJKVT42CGyi6CK41L7IGaK1R5tR0K4Gv80f1OVU8cpmftPdZP3gGyrsWH9mAHw3MmHfERhMg+85PGs4HTshxA1QG2DolkzSYLpafi+u/uIKbh34mDllMik+RyOBZRaslECdDO4JvZkXME6Oi6Vqv/+LVScf/S8oP1H7pkWTsVw8AbD+gorrQpmWrmP/bcEFt3PjILCaOqr9kCgYEA/eeH4thIyL58y+tvIh6bHvh4iPmqNWWxKeawj1c0yCJaMzZKDaCgQsGHz1TFDBl+HU2r0UUD+/rdaxOtvQCfl6B9xWeMfR1uV1XO4bHUH+gPKcJo05H1XVpQNOesTD9gJXHxha56WQJ8ZcN9hHHewuQ1mgiKgTCBkokufaZZV+UCgYEA7jIZ95Ki4KoS8p2F7DkF8chOdQh9sBIc53Ul5NirH58lgSMd8pdIK3tdRqJcu+M6oZQV+YIJFDA8N4BwavKDS5kKHQjIQtGFc1tAfdlYrpxgAElIoO0m5gfaA7f0+AL20R8mnpOyjdZU5bEtpdnT0BEcTAyK3CTIUwIQ3EREmS8CgYEAnE4haDPPss0ZlIuuUanXwtwhj+lqsA6XXv0mKkf8NUx4jNhaBEOjBRWQ3sEHwSgcbDu5j03WYxQPpPBrX1P362cgphrV8NviZp9riaNou++nDgUhdUWAcGS9xaPtfM7zCHo5vhsoNI2EOT18ksFq6j2FBftGELvkuGn9FdsHW0UCgYEAl2R0qKwkpdKzFE0Wb5uWsaP0aeIpsJzyjhIhMaCcsw590eQ2BpgsoKZaFKjhc/HqtAPhK6KAjrpRq50Q1oio9oWgre+FCSMORNF83gAko2Z0hfoOFWplzNK0uKRVKMUJhsTb0PJjDE9rykmgj8cxHw+hApz+LQmb4VZwzO7/ArUCgYAa0xUEE62F5tKQXnCdyYPA+jlInQF7J1JKCnBHTQHB2usWB/6EH8FNm6gF2M7ytwGdaR98jSD2b4/Uj3il9qlMi7caHJLbKIbY2C+KJLv1a4+XRafmVy+AycVFBdLJXCZfEubQLHNIA2qjMcuJ0m04UphpG/27rWtBFpMrcnsWJA==";
    const TEST_JWK_N: &str = "7D7xTpd6wqy5ZkHG1W2r44jipSsZzzwAVRQKCmLIrbuepGXVp9OPh-O7NL_H7-7TbFYNeMlG5GJe5m25qfyz0gCZqux4RvLxLsyWIThUT2qb963cUb4MDOS1dt-werbSvoGPYX9VU3BsicOpvJVcgJMzLCQlDv2mm1TeEVO6p045m54iodOSsaRAwi4wDizDrRl59Q3ubSTd3bxOk6AmSiN8uR7heIiQhuEOEsAC_cxpcHDmuY6_a1Lg2AvO-H9nEbjXeY1ijzsSrDhWi7Ni0G_fbI19MxP_DzN8Qez1hKeCt3Eq5Og97qYO6IyUWt7KNTobpwy3pqIWmGVdHMMACw";
    const TEST_JWK_KID: &str = "test-key";

    fn test_jwks() -> Vec<Value> {
        vec![serde_json::json!({
            "kid": TEST_JWK_KID,
            "kty": "RSA",
            "alg": "RS256",
            "use": "sig",
            "n": TEST_JWK_N,
            "e": "AQAB",
        })]
    }

    fn sign_id_token(claims: &Value) -> String {
        use base64::Engine as _;
        use jsonwebtoken::{encode, EncodingKey, Header};
        let der = base64::engine::general_purpose::STANDARD
            .decode(TEST_PRIVATE_KEY_DER_B64)
            .unwrap();
        let mut header = Header::new(Algorithm::RS256);
        header.kid = Some(TEST_JWK_KID.into());
        encode(&header, claims, &EncodingKey::from_rsa_der(&der)).unwrap()
    }

    fn valid_claims(now: i64) -> Value {
        serde_json::json!({
            "iss": "https://idp.example",
            "aud": "pulsegrid-client",
            "sub": "user-123",
            "exp": now + 600,
            "iat": now - 10,
            "email": "jane@example.com",
            "email_verified": true,
            "name": "Jane",
            "nonce": "nonce-abc",
        })
    }

    fn verify_with_test_key(token: &str, expected_nonce_hash: &str) -> Result<Value, OidcError> {
        let key = key_for_kid(&test_jwks(), TEST_JWK_KID).expect("test JWKS must resolve");
        verify_id_token_with_key(
            &key,
            token,
            "pulsegrid-client",
            "https://idp.example",
            expected_nonce_hash,
        )
    }

    #[test]
    fn id_token_verifies_against_jwks_key() {
        let now = chrono::Utc::now().timestamp();
        let token = sign_id_token(&valid_claims(now));
        let claims = verify_with_test_key(&token, &hash_token("nonce-abc")).unwrap();
        assert_eq!(claims["sub"], Value::String("user-123".into()));
        assert_eq!(claims["email"], Value::String("jane@example.com".into()));
        assert_eq!(claims["email_verified"], Value::Bool(true));
    }

    #[test]
    fn id_token_rejects_wrong_audience_and_issuer() {
        let now = chrono::Utc::now().timestamp();
        let mut claims = valid_claims(now);
        claims["aud"] = Value::String("someone-else".into());
        assert!(verify_with_test_key(&sign_id_token(&claims), &hash_token("nonce-abc")).is_err());
        let mut claims = valid_claims(now);
        claims["iss"] = Value::String("https://evil.example".into());
        assert!(verify_with_test_key(&sign_id_token(&claims), &hash_token("nonce-abc")).is_err());
    }

    #[test]
    fn id_token_rejects_expired_and_missing_claims() {
        let now = chrono::Utc::now().timestamp();
        let mut claims = valid_claims(now);
        claims["exp"] = Value::Number(serde_json::Number::from(now - 3600));
        assert!(verify_with_test_key(&sign_id_token(&claims), &hash_token("nonce-abc")).is_err());
        let mut claims = valid_claims(now);
        claims.as_object_mut().unwrap().remove("sub");
        assert!(verify_with_test_key(&sign_id_token(&claims), &hash_token("nonce-abc")).is_err());
    }

    #[test]
    fn id_token_rejects_bad_nonce_and_missing_nonce() {
        let now = chrono::Utc::now().timestamp();
        let token = sign_id_token(&valid_claims(now));
        assert!(verify_with_test_key(&token, &hash_token("wrong-nonce")).is_err());
        let mut claims = valid_claims(now);
        claims.as_object_mut().unwrap().remove("nonce");
        assert!(verify_with_test_key(&sign_id_token(&claims), &hash_token("nonce-abc")).is_err());
    }

    #[test]
    fn id_token_rejects_tampered_payload() {
        let now = chrono::Utc::now().timestamp();
        let token = sign_id_token(&valid_claims(now));
        let mut parts: Vec<&str> = token.split('.').collect();
        assert_eq!(parts.len(), 3);
        let mut payload: Value =
            serde_json::from_slice(&URL_SAFE_NO_PAD.decode(parts[1]).unwrap()).unwrap();
        payload["email"] = Value::String("mallory@example.com".into());
        let forged_payload = URL_SAFE_NO_PAD.encode(serde_json::to_vec(&payload).unwrap());
        parts[1] = &forged_payload;
        let tampered = parts.join(".");
        assert!(verify_with_test_key(&tampered, &hash_token("nonce-abc")).is_err());
    }

    #[test]
    fn jwks_key_lookup_requires_matching_kid() {
        assert!(key_for_kid(&test_jwks(), TEST_JWK_KID).is_some());
        assert!(key_for_kid(&test_jwks(), "unknown-kid").is_none());
    }
}
