//! Security primitives ported from `backend/app/core/security.py`.
//!
//! The Python and Rust stacks share `SECRET_KEY` and must accept each
//! other's JWTs, so this module mirrors PyJWT's behaviour exactly:
//! HS256 only, `sub` as a stringified user id, `type` claim
//! (`access`/`refresh`/`mfa_challenge`), `iat`/`exp` in epoch seconds, and
//! zero clock leeway (jsonwebtoken's default is 60s — it is reset to 0
//! here). Token families (API keys, probe-agent tokens, invites,
//! confirmations, unsubscribe links) are hashed at rest as hex SHA-256
//! digests, never plaintext.

use chrono::{DateTime, TimeZone, Utc};
use jsonwebtoken::{decode, encode, Algorithm, DecodingKey, EncodingKey, Header, Validation};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use subtle::ConstantTimeEq;

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Claims {
    pub sub: String,
    #[serde(rename = "type")]
    pub kind: String,
    pub iat: Option<i64>,
    pub exp: i64,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub jti: Option<String>,
}

/// Hash any token family at rest (hex SHA-256), mirroring
/// `hash_api_key` / `hash_probe_token` / `hash_invite_token` /
// `hash_confirmation_token` / `hash_unsubscribe_token`.
pub fn hash_token(token: &str) -> String {
    let mut hasher = Sha256::new();
    hasher.update(token.as_bytes());
    hex_encode(&hasher.finalize())
}

fn hex_encode(bytes: &[u8]) -> String {
    let mut out = String::with_capacity(bytes.len() * 2);
    for b in bytes {
        out.push_str(&format!("{b:02x}"));
    }
    out
}

fn now_unix() -> i64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs() as i64)
        .unwrap_or(0)
}

pub fn create_token(
    secret: &str,
    user_id: i64,
    token_type: &str,
    expires_delta_seconds: i64,
    jti: Option<String>,
) -> Result<String, jsonwebtoken::errors::Error> {
    create_token_exp(secret, user_id, token_type, expires_delta_seconds, jti)
        .map(|(token, _)| token)
}

/// Like [`create_token`] but also returns the `exp` as a `DateTime<Utc>`
/// so callers can persist it (refresh-token / MFA-challenge rows must
/// expire at the same instant as the JWT).
pub fn create_token_exp(
    secret: &str,
    user_id: i64,
    token_type: &str,
    expires_delta_seconds: i64,
    jti: Option<String>,
) -> Result<(String, DateTime<Utc>), jsonwebtoken::errors::Error> {
    let now = now_unix();
    let claims = Claims {
        sub: user_id.to_string(),
        kind: token_type.to_string(),
        iat: Some(now),
        exp: now + expires_delta_seconds,
        jti,
    };
    let expires_at = Utc
        .timestamp_opt(claims.exp, 0)
        .single()
        .unwrap_or_else(Utc::now);
    let token = encode(
        &Header::new(Algorithm::HS256),
        &claims,
        &EncodingKey::from_secret(secret.as_bytes())?,
    )?;
    Ok((token, expires_at))
}

/// Access token, mirroring `create_access_token`.
pub fn create_access_token(
    secret: &str,
    user_id: i64,
    expire_minutes: i64,
) -> Result<String, jsonwebtoken::errors::Error> {
    create_token(secret, user_id, "access", expire_minutes * 60, None)
}

/// Refresh token with a required `jti`, mirroring `create_refresh_token`;
/// returns the token and its `exp` for the `refresh_tokens` row.
pub fn create_refresh_token(
    secret: &str,
    user_id: i64,
    jti: &str,
    expire_days: i64,
) -> Result<(String, DateTime<Utc>), jsonwebtoken::errors::Error> {
    create_token_exp(
        secret,
        user_id,
        "refresh",
        expire_days * 24 * 60 * 60,
        Some(jti.to_string()),
    )
}

/// MFA challenge token, mirroring `create_mfa_challenge_token`.
pub fn create_mfa_challenge_token(
    secret: &str,
    user_id: i64,
    jti: &str,
    expire_minutes: i64,
) -> Result<(String, DateTime<Utc>), jsonwebtoken::errors::Error> {
    create_token_exp(
        secret,
        user_id,
        "mfa_challenge",
        expire_minutes * 60,
        Some(jti.to_string()),
    )
}

const BASE64URL_ALPHABET: &[u8; 64] =
    b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_";

/// URL-safe base64 without padding, mirroring Python's
/// `secrets.token_urlsafe`.
fn base64url_encode(bytes: &[u8]) -> String {
    let mut out = String::with_capacity(bytes.len().div_ceil(3) * 4);
    for chunk in bytes.chunks(3) {
        let b0 = chunk[0] as u32;
        let b1 = *chunk.get(1).unwrap_or(&0) as u32;
        let b2 = *chunk.get(2).unwrap_or(&0) as u32;
        let n = (b0 << 16) | (b1 << 8) | b2;
        out.push(BASE64URL_ALPHABET[(n >> 18) as usize & 0x3F] as char);
        out.push(BASE64URL_ALPHABET[(n >> 12) as usize & 0x3F] as char);
        if chunk.len() > 1 {
            out.push(BASE64URL_ALPHABET[(n >> 6) as usize & 0x3F] as char);
        }
        if chunk.len() > 2 {
            out.push(BASE64URL_ALPHABET[n as usize & 0x3F] as char);
        }
    }
    out
}

/// Read `n` bytes from the OS CSPRNG (`/dev/urandom`). Falls back to a
/// mixing of the clock and process id only if the device is unavailable
/// (never expected on supported platforms); callers still hash at rest.
pub fn random_bytes(n: usize) -> Vec<u8> {
    if let Ok(mut file) = std::fs::File::open("/dev/urandom") {
        use std::io::Read;
        let mut buf = vec![0u8; n];
        if file.read_exact(&mut buf).is_ok() {
            return buf;
        }
    }
    let mut seed = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_nanos() as u64)
        .unwrap_or(0x9E37_79B9_7F4A_7C15)
        ^ ((std::process::id() as u64) << 32);
    (0..n)
        .map(|_| {
            seed ^= seed << 13;
            seed ^= seed >> 7;
            seed ^= seed << 17;
            (seed & 0xFF) as u8
        })
        .collect()
}

/// `secrets.token_urlsafe(32)` equivalent: 32 random bytes, base64url.
pub fn new_token_urlsafe32() -> String {
    base64url_encode(&random_bytes(32))
}

/// API key, mirroring `generate_api_key` (`pg_live_` + `token_urlsafe(32)`).
pub fn generate_api_key() -> String {
    format!("pg_live_{}", new_token_urlsafe32())
}

/// Raw invite token, mirroring `generate_invite_token`
/// (`secrets.token_urlsafe(32)`); only the SHA-256 digest is stored.
pub fn generate_invite_token() -> String {
    new_token_urlsafe32()
}

/// Verify a JWT signature and expiry. Returns the claims on success;
/// any signature, algorithm, expiry, or malformed-input failure is `Err`.
/// Callers enforce `type` (e.g. `access` only for authenticated routes)
/// exactly as `_user_for_jwt` does in `deps.py`.
pub fn decode_token(secret: &str, token: &str) -> Result<Claims, jsonwebtoken::errors::Error> {
    let mut validation = Validation::new(Algorithm::HS256);
    // PyJWT enforces expiry with zero leeway; jsonwebtoken defaults to 60.
    validation.leeway = 0;
    validation.validate_exp = true;
    decode::<Claims>(
        token,
        &DecodingKey::from_secret(secret.as_bytes())?,
        &validation,
    )
    .map(|data| data.claims)
}

pub fn verify_password(plain_password: &str, hashed_password: &str) -> bool {
    // bcrypt rejects inputs over 72 bytes; Python's checkpw raises
    // ValueError in that case and the caller treats it as a failed login.
    if plain_password.len() > 72 {
        return false;
    }
    bcrypt::verify(plain_password, hashed_password).unwrap_or(false)
}

pub fn hash_password(password: &str) -> Result<String, bcrypt::BcryptError> {
    bcrypt::hash(password, bcrypt::DEFAULT_COST)
}

/// True when `METRICS_TOKEN` is configured (non-empty after trimming),
/// mirroring `metrics_token_configured`.
pub fn metrics_token_configured(configured: Option<&str>) -> bool {
    configured.is_some_and(|v| !v.trim().is_empty())
}

/// Constant-time bearer-token check against `METRICS_TOKEN`, mirroring
/// `verify_metrics_token` exactly: split on the first space, the scheme
/// is compared case-insensitively after trimming, and both sides are
/// trimmed before the constant-time byte comparison (Python compares
/// `token.encode("utf-8")` via `hmac.compare_digest`). This accepts
/// e.g. `bearer  <token> ` and a padded configured token, just like
/// Python — do not tighten it back to an exact `Bearer ` prefix.
pub fn verify_metrics_token(configured: Option<&str>, authorization: Option<&str>) -> bool {
    let Some(raw_expected) = configured else {
        return false;
    };
    let expected = raw_expected.trim();
    let Some(header) = authorization else {
        return false;
    };
    let Some((scheme, presented)) = header.split_once(' ') else {
        return false;
    };
    if !scheme.trim().eq_ignore_ascii_case("bearer") {
        return false;
    }
    let presented = presented.trim();
    if expected.is_empty() || presented.is_empty() {
        return false;
    }
    let (expected_b, actual_b) = (expected.as_bytes(), presented.as_bytes());
    if expected_b.len() != actual_b.len() {
        return false;
    }
    expected_b.ct_eq(actual_b).unwrap_u8() == 1
}

#[cfg(test)]
mod tests {
    use super::*;

    const SECRET: &str = "test-secret-key-that-is-at-least-32-chars-long";

    #[test]
    fn hash_token_matches_python_sha256_vectors() {
        // sha256("pg_live_test") / sha256("") — Python's hashlib.hexdigest().
        assert_eq!(
            hash_token("pg_live_test"),
            "e28d43f0893134062d859b3e6ee0bd8dec5c7a5bb5af7a9a1dfeac771ec46015"
        );
        assert_eq!(
            hash_token(""),
            "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        );
    }

    #[test]
    fn jwt_round_trip_and_tamper_rejection() {
        let token = create_token(SECRET, 42, "access", 1800, None).unwrap();
        let claims = decode_token(SECRET, &token).unwrap();
        assert_eq!(claims.sub, "42");
        assert_eq!(claims.kind, "access");
        assert_eq!(claims.exp - claims.iat.unwrap(), 1800);

        let mut tampered = token.clone();
        let last = tampered.pop().unwrap();
        tampered.push(if last == 'A' { 'B' } else { 'A' });
        assert!(decode_token(SECRET, &tampered).is_err());
        assert!(decode_token("wrong-secret-that-is-also-long-enough-32", &token).is_err());
    }

    #[test]
    fn expired_token_is_rejected() {
        let token = create_token(SECRET, 1, "access", -10, None).unwrap();
        assert!(decode_token(SECRET, &token).is_err());
    }

    #[test]
    fn metrics_token_semantics() {
        assert!(metrics_token_configured(Some("  token  ")));
        assert!(!metrics_token_configured(None));
        assert!(!metrics_token_configured(Some("")));
        assert!(!metrics_token_configured(Some("   ")));
        assert!(verify_metrics_token(Some("s3cret"), Some("Bearer s3cret")));
        assert!(!verify_metrics_token(Some("s3cret"), Some("Bearer s3creT")));
        // Python trims both sides and lowercases the scheme.
        assert!(verify_metrics_token(Some("s3cret"), Some("Bearer s3cret ")));
        assert!(verify_metrics_token(Some("s3cret"), Some("bearer s3cret")));
        assert!(verify_metrics_token(Some("s3cret"), Some("Bearer  s3cret")));
        assert!(verify_metrics_token(
            Some("  s3cret  "),
            Some("Bearer s3cret")
        ));
        assert!(!verify_metrics_token(Some("s3cret"), Some("s3cret")));
        assert!(!verify_metrics_token(Some("s3cret"), Some("Bearer")));
        assert!(!verify_metrics_token(Some("s3cret"), Some("Bearer ")));
        assert!(!verify_metrics_token(
            Some("s3cret"),
            Some("Bearer\ts3cret")
        ));
        assert!(!verify_metrics_token(None, Some("Bearer s3cret")));
        assert!(!verify_metrics_token(Some("s3cret"), None));
    }

    #[test]
    fn token_exp_helpers_match_claims() {
        let (refresh, expires_at) = create_refresh_token(SECRET, 7, "jti-1", 7).unwrap();
        let claims = decode_token(SECRET, &refresh).unwrap();
        assert_eq!(claims.kind, "refresh");
        assert_eq!(claims.jti.as_deref(), Some("jti-1"));
        assert_eq!(expires_at.timestamp(), claims.exp);
        assert_eq!(claims.exp - claims.iat.unwrap(), 7 * 24 * 60 * 60);

        let access = create_access_token(SECRET, 7, 30).unwrap();
        let claims = decode_token(SECRET, &access).unwrap();
        assert_eq!(claims.kind, "access");
        assert!(claims.jti.is_none());
        assert_eq!(claims.exp - claims.iat.unwrap(), 1800);

        let (challenge, _) = create_mfa_challenge_token(SECRET, 7, "jti-2", 5).unwrap();
        let claims = decode_token(SECRET, &challenge).unwrap();
        assert_eq!(claims.kind, "mfa_challenge");
        assert_eq!(claims.exp - claims.iat.unwrap(), 300);
    }

    #[test]
    fn generated_tokens_have_expected_shape() {
        let key = generate_api_key();
        assert!(key.starts_with("pg_live_"));
        assert_eq!(key.len(), "pg_live_".len() + 43);
        assert_ne!(key, generate_api_key());
        let invite = generate_invite_token();
        assert_eq!(invite.len(), 43);
        assert!(invite
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_'));
    }

    #[test]
    fn password_hash_round_trip() {
        let hashed = hash_password("correct horse battery staple").unwrap();
        assert!(verify_password("correct horse battery staple", &hashed));
        assert!(!verify_password("wrong password", &hashed));
        assert!(!verify_password("x".repeat(80).as_str(), &hashed));
    }
}
