//! Port of `backend/app/core/agent_signing.py`.
//!
//! HMAC-SHA256 signing for probe agents (signed data-plane auth).
//! The signing secret is shown exactly once (enrollment / key
//! rotation) and stored Fernet-encrypted via the shared
//! `core::totp` implementation, keyed from `MFA_ENCRYPTION_KEY` or
//! the `SECRET_KEY` fallback — the same at-rest posture as TOTP and
//! channel secrets. Enrollment tokens and nonces are equality-lookup
//! secrets stored as SHA-256 hex only.
//!
//! Canonical string (domain-separated, newline-joined, UTF-8):
//!
//! ```text
//! pulsegrid-agent-v1
//! {METHOD}                # uppercase, as received
//! {PATH}                  # request path + ("?" + query_string if present)
//! {TIMESTAMP}             # raw header value
//! {NONCE}                 # raw header value
//! {sha256_hex(RAW_BODY)}  # exact request bytes; empty body for GET
//! ```

use base64::Engine as _;
use hmac::{Hmac, KeyInit, Mac};
use sha2::{Digest, Sha256};
use subtle::ConstantTimeEq;

use crate::config::Config;
use crate::core::security::random_bytes;
use crate::core::totp::{decrypt_secret, encrypt_secret};

pub const CANONICAL_VERSION: &str = "pulsegrid-agent-v1";
pub const SIGNATURE_PREFIX: &str = "hmac-sha256=";
pub const ENROLLMENT_TOKEN_PREFIX: &str = "pg_agent_enroll_";

/// `secrets.token_urlsafe(n)` equivalent: `n` random bytes,
/// base64url without padding.
fn token_urlsafe(n: usize) -> String {
    base64::engine::general_purpose::URL_SAFE_NO_PAD.encode(random_bytes(n))
}

/// Generate a fresh HMAC signing secret (show-once, opaque).
pub fn generate_signing_secret() -> String {
    token_urlsafe(32)
}

/// Generate a fresh signing-key identifier (selects current vs grace key).
pub fn generate_key_id() -> String {
    token_urlsafe(12)
}

/// Non-secret display hint for a signing secret (first 12 chars).
pub fn secret_prefix(secret: &str) -> String {
    secret.chars().take(12).collect()
}

/// Generate a one-time enrollment token (show-once; store only its hash).
pub fn generate_enrollment_token() -> String {
    format!("{ENROLLMENT_TOKEN_PREFIX}{}", token_urlsafe(32))
}

/// SHA-256 hex of an enrollment token — the only form stored at rest.
pub fn hash_enrollment_token(token: &str) -> String {
    sha256_hex(token.as_bytes())
}

/// SHA-256 hex of a request nonce — the raw nonce is never stored.
pub fn hash_nonce(nonce: &str) -> String {
    sha256_hex(nonce.as_bytes())
}

/// Fernet-encrypt a signing secret for storage (`mfa_fernet_key`).
pub fn encrypt_signing_secret(config: &Config, plain: &str) -> Result<String, ()> {
    encrypt_secret(config, plain).map_err(|_| ())
}

/// Decrypt a stored signing secret; `Err` on bad key/ciphertext.
pub fn decrypt_signing_secret(config: &Config, ciphertext: &str) -> Result<String, ()> {
    decrypt_secret(config, ciphertext).map_err(|_| ())
}

/// The exact string signed by [`sign_request`] (see module docs).
pub fn canonical_request_string(
    method: &str,
    target: &str,
    timestamp: &str,
    nonce: &str,
    body: &[u8],
) -> String {
    [
        CANONICAL_VERSION,
        method.to_ascii_uppercase().as_str(),
        target,
        timestamp,
        nonce,
        &sha256_hex(body),
    ]
    .join("\n")
}

/// HMAC-SHA256 signature over `canonical`, formatted
/// `hmac-sha256=<64 lowercase hex>`.
pub fn sign_request(secret: &str, canonical: &str) -> String {
    let mut mac = Hmac::<Sha256>::new_from_slice(secret.as_bytes()).expect("HMAC accepts any key");
    mac.update(canonical.as_bytes());
    format!(
        "{SIGNATURE_PREFIX}{}",
        hex_encode(&mac.finalize().into_bytes())
    )
}

/// Constant-time check of a presented signature; `false` on any
/// malformation. Never panics (mirrors Python's `compare_digest` guard).
pub fn verify_request_signature(secret: &str, canonical: &str, presented: &str) -> bool {
    let Some(presented_hex) = presented.strip_prefix(SIGNATURE_PREFIX) else {
        return false;
    };
    let mut mac = Hmac::<Sha256>::new_from_slice(secret.as_bytes()).expect("HMAC accepts any key");
    mac.update(canonical.as_bytes());
    let expected = hex_encode(&mac.finalize().into_bytes());
    if expected.len() != presented_hex.len() {
        return false;
    }
    expected.as_bytes().ct_eq(presented_hex.as_bytes()).into()
}

fn sha256_hex(data: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(data);
    hex_encode(&hasher.finalize())
}

fn hex_encode(bytes: &[u8]) -> String {
    let mut out = String::with_capacity(bytes.len() * 2);
    for b in bytes {
        out.push_str(&format!("{b:02x}"));
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn test_config() -> Config {
        Config {
            secret_key: Some("test-secret-key-at-least-32-chars-long".to_string()),
            ..Default::default()
        }
    }

    #[test]
    fn canonical_string_matches_python_shape() {
        let canonical = canonical_request_string(
            "post",
            "/api/v1/probe-agents/me/results?x=1",
            "1700000000",
            "nonce-1234567890123456789012",
            br#"{"monitor_id":1}"#,
        );
        let expected_hash = sha256_hex(br#"{"monitor_id":1}"#);
        assert_eq!(
            canonical,
            format!(
                "pulsegrid-agent-v1\nPOST\n/api/v1/probe-agents/me/results?x=1\n1700000000\nnonce-1234567890123456789012\n{expected_hash}"
            )
        );
    }

    #[test]
    fn sign_and_verify_round_trip() {
        let secret = generate_signing_secret();
        let canonical =
            canonical_request_string("GET", "/api/v1/probe-agents/me/jobs", "1", "n", b"");
        let sig = sign_request(&secret, &canonical);
        assert!(sig.starts_with(SIGNATURE_PREFIX));
        assert_eq!(sig.len(), SIGNATURE_PREFIX.len() + 64);
        assert!(verify_request_signature(&secret, &canonical, &sig));
    }

    #[test]
    fn verify_rejects_malformed_and_tampered() {
        let secret = "s3cr3t";
        let canonical = canonical_request_string("GET", "/x", "1", "n", b"");
        let sig = sign_request(secret, &canonical);
        assert!(!verify_request_signature(
            secret,
            &canonical,
            &sig[..sig.len() - 2]
        ));
        assert!(!verify_request_signature(
            secret,
            &canonical,
            &sig.replace("hmac-sha256=", "sha256=")
        ));
        assert!(!verify_request_signature("other", &canonical, &sig));
        let other = canonical_request_string("GET", "/y", "1", "n", b"");
        assert!(!verify_request_signature(secret, &other, &sig));
        assert!(!verify_request_signature(
            secret,
            &canonical,
            "hmac-sha256=zz"
        ));
        assert!(!verify_request_signature(secret, &canonical, ""));
    }

    #[test]
    fn hashes_are_sha256_hex() {
        assert_eq!(
            hash_enrollment_token("abc"),
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
        assert_eq!(hash_nonce("abc").len(), 64);
    }

    #[test]
    fn generators_have_expected_shapes() {
        let secret = generate_signing_secret();
        assert!(secret.len() >= 40);
        assert!(generate_key_id().len() >= 12);
        let token = generate_enrollment_token();
        assert!(token.starts_with(ENROLLMENT_TOKEN_PREFIX));
        assert_eq!(secret_prefix("abcdefghijklmnop"), "abcdefghijkl");
        assert_eq!(secret_prefix("short"), "short");
    }

    #[test]
    fn fernet_round_trip_with_default_config() {
        let config = test_config();
        let encrypted = encrypt_signing_secret(&config, "top-secret").unwrap();
        assert_ne!(encrypted, "top-secret");
        assert_eq!(
            decrypt_signing_secret(&config, &encrypted).unwrap(),
            "top-secret"
        );
        assert!(decrypt_signing_secret(&config, "not-a-fernet-token").is_err());
    }
}
