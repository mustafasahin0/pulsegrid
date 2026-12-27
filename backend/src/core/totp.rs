//! TOTP (RFC 6238) and backup-code primitives ported from
//! `backend/app/core/totp.py`, plus the Fernet-compatible encryption at
//! rest shared with `core::oidc` (Python's `app/core/oidc.py` encrypts
//! client secrets and PKCE verifiers with the same `mfa_fernet_key`).
//!
//! Fernet wire format (cryptography library): padded base64url of
//! `version(0x80) || timestamp(8, BE) || iv(16) || ciphertext(AES-128-CBC,
//! PKCS#7) || HMAC-SHA256(32)` over everything before the HMAC. The key is
//! 32 bytes: first 16 sign, last 16 encrypt. Decryption verifies the HMAC
//! in constant time before touching the ciphertext and never falls back
//! to plaintext — callers fail closed (503) on any error.

use aes::Aes128;
use base64::{engine::general_purpose::URL_SAFE as B64URL, Engine as _};
use cbc::{Decryptor, Encryptor};
use chrono::{DateTime, Utc};
use cipher::{block_padding::Pkcs7, BlockDecryptMut, BlockEncryptMut, KeyIvInit};
use hmac::{Hmac, KeyInit as _, Mac};
use sha1::Sha1;
use sha2::{Digest, Sha256};
use subtle::ConstantTimeEq;
use zeroize::Zeroize;

use crate::config::Config;
use crate::core::security::{hash_token, random_bytes};

pub const MAX_CONFIRM_ATTEMPTS: i32 = 5;
pub const MAX_CHALLENGE_ATTEMPTS: i32 = 5;
pub const CHALLENGE_TTL_MINUTES: i64 = 5;

const STEP_SECONDS: i64 = 30;
const DIGITS: usize = 6;
const BACKUP_ALPHABET: &[u8] = b"ABCDEFGHJKMNPQRSTUVWXYZ23456789";

/// Undecryptable ciphertext or a bad Fernet key — callers fail closed.
#[derive(Debug)]
pub struct DecryptError;

type HmacSha256 = Hmac<Sha256>;
type HmacSha1 = Hmac<Sha1>;

/// Resolve the 32-byte Fernet key from `Config`, mirroring
/// `Settings.mfa_fernet_key`: an explicit `MFA_ENCRYPTION_KEY` (base64,
/// 32 bytes) wins; otherwise a deterministic key derived from
/// `SECRET_KEY` (`sha256(b"pulsegrid-mfa-v1:" + secret)`).
pub fn fernet_key_bytes(config: &Config) -> Result<[u8; 32], DecryptError> {
    if let Some(configured) = config
        .mfa_encryption_key
        .as_deref()
        .map(str::trim)
        .filter(|v| !v.is_empty())
    {
        let decoded = base64::engine::general_purpose::URL_SAFE
            .decode(configured.as_bytes())
            .map_err(|_| DecryptError)?;
        let mut key = [0u8; 32];
        key.copy_from_slice(decoded.get(..32).ok_or(DecryptError)?);
        if decoded.len() != 32 {
            return Err(DecryptError);
        }
        Ok(key)
    } else {
        let secret = config.secret_key.as_deref().ok_or(DecryptError)?;
        let mut hasher = Sha256::new();
        hasher.update(b"pulsegrid-mfa-v1:");
        hasher.update(secret.as_bytes());
        let digest = hasher.finalize();
        let mut key = [0u8; 32];
        key.copy_from_slice(&digest);
        Ok(key)
    }
}

pub fn encrypt_secret(config: &Config, plain: &str) -> Result<String, DecryptError> {
    let key = fernet_key_bytes(config)?;
    let (signing_key, encrypt_key) = (key[..16].to_vec(), key[16..].to_vec());
    let iv = random_bytes(16);
    let timestamp = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    let mut head = Vec::with_capacity(1 + 8 + 16);
    head.push(0x80);
    head.extend_from_slice(&timestamp.to_be_bytes());
    head.extend_from_slice(&iv);
    let cipher =
        Encryptor::<Aes128>::new_from_slices(&encrypt_key, &iv).map_err(|_| DecryptError)?;
    let ciphertext = cipher.encrypt_padded_vec_mut::<Pkcs7>(plain.as_bytes());
    let mut mac_input = head.clone();
    mac_input.extend_from_slice(&ciphertext);
    let mut mac = HmacSha256::new_from_slice(&signing_key).map_err(|_| DecryptError)?;
    mac.update(&mac_input);
    let hmac = mac.finalize().into_bytes();
    let mut token = mac_input;
    token.extend_from_slice(&hmac);
    Ok(B64URL.encode(&token))
}

pub fn decrypt_secret(config: &Config, ciphertext: &str) -> Result<String, DecryptError> {
    let key = fernet_key_bytes(config)?;
    let raw = B64URL
        .decode(ciphertext.as_bytes())
        .map_err(|_| DecryptError)?;
    // version(1) + timestamp(8) + iv(16) + at least one block(16) + hmac(32)
    if raw.len() < 73 || raw[0] != 0x80 {
        return Err(DecryptError);
    }
    let (mac_input, stored_hmac) = raw.split_at(raw.len() - 32);
    let mut mac = HmacSha256::new_from_slice(&key[..16]).map_err(|_| DecryptError)?;
    mac.update(mac_input);
    let expected = mac.finalize().into_bytes();
    if expected.as_slice().ct_eq(stored_hmac).unwrap_u8() != 1 {
        return Err(DecryptError);
    }
    let iv = &mac_input[9..25];
    let ct = &mac_input[25..];
    let cipher = Decryptor::<Aes128>::new_from_slices(&key[16..], iv).map_err(|_| DecryptError)?;
    let mut plain = cipher
        .decrypt_padded_vec_mut::<Pkcs7>(ct)
        .map_err(|_| DecryptError)?;
    let result = String::from_utf8(std::mem::take(&mut plain)).map_err(|_| DecryptError)?;
    plain.zeroize();
    Ok(result)
}

/// 20 random bytes, base32-encoded without padding (32 chars).
pub fn generate_secret() -> String {
    let bytes = random_bytes(20);
    let mut out = String::with_capacity(32);
    let mut buffer: u32 = 0;
    let mut bits: u32 = 0;
    for byte in bytes {
        buffer = (buffer << 8) | byte as u32;
        bits += 8;
        while bits >= 5 {
            bits -= 5;
            let idx = ((buffer >> bits) & 0x1F) as usize;
            out.push(b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"[idx] as char);
        }
    }
    if bits > 0 {
        let idx = ((buffer << (5 - bits)) & 0x1F) as usize;
        out.push(b"ABCDEFGHIJKLMNOPQRSTUVWXYZ234567"[idx] as char);
    }
    out
}

fn base32_decode(secret: &str) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let mut buffer: u32 = 0;
    let mut bits: u32 = 0;
    for ch in secret.chars() {
        if ch == '=' {
            continue;
        }
        let value = match ch.to_ascii_uppercase() {
            'A'..='Z' => ch.to_ascii_uppercase() as u32 - 'A' as u32,
            '2'..='7' => ch.to_ascii_uppercase() as u32 - '2' as u32 + 26,
            _ => return None,
        };
        buffer = (buffer << 5) | value;
        bits += 5;
        if bits >= 8 {
            bits -= 8;
            out.push((buffer >> bits & 0xFF) as u8);
        }
    }
    Some(out)
}

fn step_for(unix_seconds: i64) -> i64 {
    unix_seconds.div_euclid(STEP_SECONDS)
}

fn totp_code_counter(secret: &str, counter: i64) -> Option<String> {
    let key = base32_decode(secret)?;
    let mut mac = HmacSha1::new_from_slice(&key).ok()?;
    mac.update(&counter.to_be_bytes());
    let digest = mac.finalize().into_bytes();
    let offset = (digest[digest.len() - 1] & 0x0F) as usize;
    let binary = u32::from_be_bytes([
        digest[offset],
        digest[offset + 1],
        digest[offset + 2],
        digest[offset + 3],
    ]) & 0x7FFF_FFFF;
    Some(format!(
        "{:0width$}",
        binary % 10u32.pow(DIGITS as u32),
        width = DIGITS
    ))
}

/// RFC 6238 code for `secret` at the current time step.
pub fn totp_code(secret: &str) -> Option<String> {
    totp_code_at(secret, Utc::now())
}

/// RFC 6238 code for `secret` at instant `at` (Python `totp_code(..., at=...)`).
pub fn totp_code_at(secret: &str, at: DateTime<Utc>) -> Option<String> {
    totp_code_counter(secret, step_for(at.timestamp()))
}

/// Verify a TOTP code, returning the matched time step or `None`.
/// Current step +/- 1 window, replay guard rejects steps at or below
/// `last_verified_step`. Non-6-digit input returns `None`.
pub fn verify_totp(secret: &str, code: &str, last_verified_step: Option<i64>) -> Option<i64> {
    if code.len() != 6 || !code.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .ok()?
        .as_secs() as i64;
    let current = step_for(now);
    for candidate in current - 1..=current + 1 {
        if last_verified_step.is_some_and(|last| candidate <= last) {
            continue;
        }
        if let Some(expected) = totp_code_counter(secret, candidate) {
            if expected.as_bytes().ct_eq(code.as_bytes()).unwrap_u8() == 1 {
                return Some(candidate);
            }
        }
    }
    None
}

fn percent_encode(value: &str) -> String {
    let mut out = String::new();
    for byte in value.bytes() {
        match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                out.push(byte as char)
            }
            _ => out.push_str(&format!("%{byte:02X}")),
        }
    }
    out
}

pub fn build_otpauth_uri(secret: &str, email: &str) -> String {
    format!(
        "otpauth://totp/PulseGrid:{}?issuer=PulseGrid&secret={secret}&digits=6&period=30&algorithm=SHA1",
        percent_encode(email)
    )
}

pub fn generate_backup_codes(count: usize) -> Vec<String> {
    (0..count)
        .map(|_| {
            // Alphabet has 31 entries (I, L, O, 0, 1 excluded): reject
            // bytes >= 31*8 to keep the mapping unbiased.
            let half = |rng: &mut Vec<u8>| -> String {
                let mut s = String::with_capacity(4);
                while s.len() < 4 {
                    if let Some(&byte) = rng.last() {
                        if (byte as usize) < 31 * 8 {
                            s.push(BACKUP_ALPHABET[(byte % 31) as usize] as char);
                        }
                        rng.pop();
                    } else {
                        rng.extend(random_bytes(8));
                    }
                }
                s
            };
            let mut pool = random_bytes(16);
            format!("{}-{}", half(&mut pool), half(&mut pool))
        })
        .collect()
}

pub fn normalize_backup_code(value: &str) -> String {
    value
        .chars()
        .filter(|c| !c.is_whitespace() && *c != '-')
        .collect::<String>()
        .to_uppercase()
}

pub fn hash_backup_code(normalized: &str) -> String {
    hash_token(normalized)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn test_config() -> Config {
        Config {
            secret_key: Some("test-secret-key-at-least-32-chars-long".into()),
            ..Config::default()
        }
    }

    #[test]
    fn totp_rfc6238_vector() {
        // RFC 6238 Appendix B, SHA-1, secret "12345678901234567890".
        let secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"; // base32 of ASCII "12345678901234567890"
                                                         // RFC 6238 Appendix B: T=59 -> counter 1 -> 94287082 (6-digit tail).
        assert_eq!(totp_code_counter(secret, 1).as_deref(), Some("287082"));
        // T=1111111109 -> counter 37037036 -> 07081804 (6-digit tail).
        assert_eq!(
            totp_code_counter(secret, 37037036).as_deref(),
            Some("081804")
        );
        // T=1111111111 -> counter 37037037 -> 050471.
        assert_eq!(
            totp_code_counter(secret, 37037037).as_deref(),
            Some("050471")
        );
    }

    #[test]
    fn verify_totp_accepts_current_and_rejects_replay() {
        let secret = generate_secret();
        assert_eq!(secret.len(), 32);
        let now = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .unwrap()
            .as_secs() as i64;
        let code = totp_code_counter(&secret, step_for(now)).unwrap();
        let matched = verify_totp(&secret, &code, None);
        assert!(matched.is_some());
        // Replay at the matched step is rejected.
        assert!(verify_totp(&secret, &code, matched).is_none());
        assert!(verify_totp(&secret, "000000", None).is_none());
        assert!(verify_totp(&secret, "12345", None).is_none());
        assert!(verify_totp(&secret, "abcdef", None).is_none());
    }

    #[test]
    fn otpauth_uri_matches_python() {
        assert_eq!(
            build_otpauth_uri("ABC123", "a+b@example.com"),
            "otpauth://totp/PulseGrid:a%2Bb%40example.com?issuer=PulseGrid&secret=ABC123&digits=6&period=30&algorithm=SHA1"
        );
    }

    #[test]
    fn backup_codes_shape_and_normalization() {
        let codes = generate_backup_codes(10);
        assert_eq!(codes.len(), 10);
        assert!(codes.iter().all(|c| {
            c.len() == 9
                && c.as_bytes()[4] == b'-'
                && c.bytes()
                    .filter(|b| *b != b'-')
                    .all(|b| BACKUP_ALPHABET.contains(&b))
        }));
        assert_eq!(normalize_backup_code(" abcd-efgh "), "ABCDEFGH");
        assert_eq!(
            normalize_backup_code("abcd-efgh"),
            normalize_backup_code("ABCDEFGH")
        );
        let digest = hash_backup_code("ABCDEFGH");
        assert_eq!(digest.len(), 64);
        assert!(digest.bytes().all(|b| b.is_ascii_hexdigit()));
        assert_eq!(digest, hash_backup_code("ABCDEFGH"));
    }

    #[test]
    fn fernet_decrypts_python_generated_token() {
        // Generated with Python's cryptography Fernet using the key
        // derived from SECRET_KEY exactly as Settings.mfa_fernet_key
        // derives it. Proves byte-level interop with the Python stack.
        let cfg = test_config();
        let token = "gAAAAABrK85TAmsM8SbLk7zPPbOBk_kXQhCiO4i7HwgXeH5RxwJPPZUb2On6DYxXgKdDHm5AdF5ZJLgzYSn5uLndPm1gS7CehjKyJgycLVV-84OktkPEo-o=";
        assert_eq!(decrypt_secret(&cfg, token).unwrap(), "JBSWY3DPEHPK3PXP");
    }

    #[test]
    fn fernet_round_trip_and_tamper_rejection() {
        let cfg = test_config();
        let token = encrypt_secret(&cfg, "JBSWY3DPEHPK3PXP").unwrap();
        assert_eq!(decrypt_secret(&cfg, &token).unwrap(), "JBSWY3DPEHPK3PXP");
        let mut tampered = token.clone();
        let last = tampered.pop().unwrap();
        tampered.push(if last == 'A' { 'B' } else { 'A' });
        assert!(decrypt_secret(&cfg, &tampered).is_err());
        let other = Config {
            secret_key: Some("a-different-secret-key-at-least-32-chars".into()),
            ..Config::default()
        };
        assert!(decrypt_secret(&other, &token).is_err());
    }
}
