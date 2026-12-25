//! Port of `backend/app/core/channel_secrets.py`.
//!
//! Bearer credentials for PagerDuty/Opsgenie/SMS channels are Fernet
//! encrypted at rest in `alert_channels.secrets_json` (via the shared
//! `core::totp` Fernet implementation, keyed from `MFA_ENCRYPTION_KEY`
//! or the `SECRET_KEY` fallback). Public config stays in `config_json`.
//! Plaintext secrets are never returned by list/get/patch handlers.

use serde_json::{Map, Value};

use crate::config::Config;
use crate::core::totp::{decrypt_secret, encrypt_secret};

/// Channel types whose bearer credentials live in `secrets_json`,
/// keyed by the config field that carries each secret.
pub const SECRET_KEYS_BY_TYPE: &[(&str, &[&str])] = &[
    ("pagerduty", &["routing_key"]),
    ("opsgenie", &["api_key"]),
    ("sms", &["account_sid", "auth_token"]),
];

pub fn secret_keys_for(channel_type: &str) -> Option<&'static [&'static str]> {
    SECRET_KEYS_BY_TYPE
        .iter()
        .find(|(t, _)| *t == channel_type)
        .map(|(_, keys)| *keys)
}

/// Encrypt one plaintext secret (Fernet, same key as TOTP/OIDC).
pub fn encrypt_channel_secret(config: &Config, plain: &str) -> Result<String, ()> {
    encrypt_secret(config, plain).map_err(|_| ())
}

/// Decrypt one stored Fernet ciphertext.
pub fn decrypt_channel_secret(config: &Config, ciphertext: &str) -> Result<String, ()> {
    decrypt_secret(config, ciphertext).map_err(|_| ())
}

/// Split a submitted config into `(public, secret-plaintext)` maps.
/// Secret values are stringified (`str()` parity); keys not in the
/// type's secret list stay public.
pub fn split_channel_config(
    channel_type: &str,
    config: &Map<String, Value>,
) -> (Map<String, Value>, Map<String, Value>) {
    let mut public = Map::new();
    let mut secret = Map::new();
    if let Some(keys) = secret_keys_for(channel_type) {
        for (k, v) in config {
            if keys.contains(&k.as_str()) {
                secret.insert(k.clone(), Value::String(json_scalar_string(v)));
            } else {
                public.insert(k.clone(), v.clone());
            }
        }
    } else {
        public.clone_from(config);
    }
    (public, secret)
}

/// Stringify a JSON scalar the way Python `str()` would for the
/// secret fields (strings pass through unchanged).
fn json_scalar_string(v: &Value) -> String {
    match v {
        Value::String(s) => s.clone(),
        Value::Bool(b) => b.to_string(),
        Value::Number(n) => n.to_string(),
        Value::Null => "None".to_string(),
        other => serde_json::to_string(other).unwrap_or_default(),
    }
}

/// Encrypt a plaintext secret map into the `secrets_json` text form.
/// `None` when the map is empty (Python returns `None`, not `"{}"`).
pub fn encrypt_secrets(
    config: &Config,
    secrets: &Map<String, Value>,
) -> Result<Option<String>, ()> {
    if secrets.is_empty() {
        return Ok(None);
    }
    let mut out = Map::new();
    for (k, v) in secrets {
        let plain = v.as_str().unwrap_or_default();
        out.insert(
            k.clone(),
            Value::String(encrypt_channel_secret(config, plain)?),
        );
    }
    Ok(serde_json::to_string(&Value::Object(out)).ok())
}

/// Merge a PATCH config into stored secrets: present keys are
/// re-encrypted, absent keys keep their existing ciphertext, `null`
/// values count as absent. Returns `(public config, secrets_json)`.
pub fn merge_patch_secrets(
    config: &Config,
    channel_type: &str,
    existing_secrets_json: Option<&str>,
    incoming: &Map<String, Value>,
) -> Result<(Map<String, Value>, Option<String>), ()> {
    let keys = secret_keys_for(channel_type).unwrap_or(&[]);
    let mut public = Map::new();
    let mut secret_plain: Map<String, Value> = Map::new();
    for (k, v) in incoming {
        if keys.contains(&k.as_str()) && !v.is_null() {
            secret_plain.insert(k.clone(), Value::String(json_scalar_string(v)));
        } else if !keys.contains(&k.as_str()) {
            public.insert(k.clone(), v.clone());
        }
    }
    // Preserve ciphertext for absent secret keys.
    if let Some(existing) = existing_secrets_json {
        if let Ok(Value::Object(stored)) = serde_json::from_str::<Value>(existing) {
            for (k, v) in stored {
                if keys.contains(&k.as_str()) && !secret_plain.contains_key(&k) && v.is_string() {
                    secret_plain.insert(k, v);
                }
            }
        }
    }
    // Re-encrypt only freshly submitted plaintext; preserved entries
    // already hold ciphertext.
    let mut out = Map::new();
    for (k, v) in &secret_plain {
        if incoming.get(k).is_some_and(|x| !x.is_null()) {
            let plain = v.as_str().unwrap_or_default();
            out.insert(
                k.clone(),
                Value::String(encrypt_channel_secret(config, plain)?),
            );
        } else {
            out.insert(k.clone(), v.clone());
        }
    }
    let secrets_json = if out.is_empty() {
        None
    } else {
        serde_json::to_string(&Value::Object(out)).ok()
    };
    Ok((public, secrets_json))
}

/// Decrypt stored secrets, fail-closed: `None` on missing/unparseable
/// JSON, missing key, non-string value, or decrypt failure. Types with
/// no secret keys return an empty map (not `None`).
pub fn decrypt_stored_secrets(
    config: &Config,
    channel_type: &str,
    secrets_json: Option<&str>,
) -> Option<Map<String, Value>> {
    let Some(keys) = secret_keys_for(channel_type) else {
        // Types with no declared secret keys have nothing to decrypt.
        return Some(Map::new());
    };
    let Some(raw) = secrets_json.filter(|s| !s.is_empty()) else {
        return None;
    };
    let Value::Object(stored) = serde_json::from_str::<Value>(raw).ok()? else {
        return None;
    };
    let mut out = Map::new();
    for key in keys {
        let Some(Value::String(ct)) = stored.get(*key) else {
            return None;
        };
        out.insert(
            (*key).to_string(),
            Value::String(decrypt_channel_secret(config, ct).ok()?),
        );
    }
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::Config;

    fn test_config() -> Config {
        Config {
            secret_key: Some("integration-test-secret-at-least-32-chars-long".into()),
            ..Config::default()
        }
    }

    #[test]
    fn split_and_round_trip() {
        let cfg = test_config();
        let mut input = Map::new();
        input.insert("routing_key".into(), Value::String("pd-key-123".into()));
        input.insert("source".into(), Value::String("PulseGrid".into()));
        let (public, secret) = split_channel_config("pagerduty", &input);
        assert!(!public.contains_key("routing_key"));
        assert!(public.contains_key("source"));
        let stored = encrypt_secrets(&cfg, &secret).unwrap().unwrap();
        let decoded = decrypt_stored_secrets(&cfg, "pagerduty", Some(&stored)).unwrap();
        assert_eq!(decoded["routing_key"], "pd-key-123");
    }

    #[test]
    fn decrypt_missing_key_fails_closed() {
        let cfg = test_config();
        assert!(decrypt_stored_secrets(&cfg, "pagerduty", None).is_none());
        assert!(decrypt_stored_secrets(&cfg, "pagerduty", Some("{}")).is_none());
        // No-secret type always returns an empty map.
        assert!(decrypt_stored_secrets(&cfg, "slack", None).is_some());
        assert!(decrypt_stored_secrets(&cfg, "slack", Some("{}")).is_some());
    }

    #[test]
    fn merge_preserves_absent_secret() {
        let cfg = test_config();
        let mut first = Map::new();
        first.insert("routing_key".into(), Value::String("first-key-1".into()));
        let (_, secret) = split_channel_config("pagerduty", &first);
        let stored = encrypt_secrets(&cfg, &secret).unwrap().unwrap();
        let mut patch = Map::new();
        patch.insert("source".into(), Value::String("Other".into()));
        let (public, merged) =
            merge_patch_secrets(&cfg, "pagerduty", Some(&stored), &patch).unwrap();
        assert_eq!(public["source"], "Other");
        let decoded = decrypt_stored_secrets(&cfg, "pagerduty", merged.as_deref()).unwrap();
        assert_eq!(decoded["routing_key"], "first-key-1");
    }
}
