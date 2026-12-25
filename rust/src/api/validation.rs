//! Request-body validation mirroring Pydantic/FastAPI 422 responses.
//!
//! Handlers parse `Bytes` into `serde_json::Value` and validate with the
//! helpers here, so `model_fields_set`-style presence semantics
//! (omitted vs explicit `null` vs empty string) survive — the distinction
//! matters for PATCH endpoints with clear sentinels. Error bodies match
//! FastAPI's `{"detail": [{"loc": [...], "msg": ..., "type": ...}]}`.

use chrono::{DateTime, Utc};
use serde_json::{json, Map, Value};

use crate::error::ApiError;

/// bcrypt cannot hash passwords longer than 72 UTF-8 bytes
/// (issue #119; `backend/app/schemas.py`).
pub const BCRYPT_PASSWORD_MAX_BYTES: usize = 72;

pub fn validation_error(loc: Vec<Value>, msg: &str, typ: &str) -> ApiError {
    ApiError::Validation(vec![json!({
        "loc": loc,
        "msg": msg,
        "type": typ,
    })])
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

fn missing(field: &str) -> ApiError {
    validation_error(loc(field), "Field required", "missing")
}

fn wrong_type(field: &str, expected: &str) -> ApiError {
    validation_error(
        loc(field),
        &format!("Input should be a valid {expected}"),
        match expected {
            "string" => "string_type",
            "integer" => "int_type",
            _ => "value_error",
        },
    )
}

/// Parse a request body as JSON, FastAPI-style 422 on malformed JSON.
pub fn parse_json_body(bytes: &[u8]) -> Result<Value, ApiError> {
    serde_json::from_slice(bytes).map_err(|e| {
        validation_error(
            vec![json!("body")],
            &format!("JSON decode error: {e}"),
            "json_invalid",
        )
    })
}

/// Require a JSON object body.
pub fn as_object(body: &Value) -> Result<&Map<String, Value>, ApiError> {
    body.as_object().ok_or_else(|| {
        validation_error(
            vec![json!("body")],
            "Input should be a valid dictionary",
            "dict_type",
        )
    })
}

fn char_len(s: &str) -> usize {
    s.chars().count()
}

fn check_length(
    field: &str,
    value: &str,
    min: Option<usize>,
    max: Option<usize>,
) -> Result<(), ApiError> {
    if let Some(min) = min {
        if char_len(value) < min {
            return Err(validation_error(
                loc(field),
                &format!("String should have at least {min} characters"),
                "string_too_short",
            ));
        }
    }
    if let Some(max) = max {
        if char_len(value) > max {
            return Err(validation_error(
                loc(field),
                &format!("String should have at most {max} characters"),
                "string_too_long",
            ));
        }
    }
    Ok(())
}

pub fn req_string(body: &Value, field: &str) -> Result<String, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Err(missing(field));
    };
    value
        .as_str()
        .map(str::to_string)
        .ok_or_else(|| wrong_type(field, "string"))
}

pub fn req_string_len(
    body: &Value,
    field: &str,
    min: usize,
    max: usize,
) -> Result<String, ApiError> {
    let value = req_string(body, field)?;
    check_length(field, &value, Some(min), Some(max))?;
    Ok(value)
}

/// Optional string: omitted or explicit `null` → `None`.
pub fn opt_string(
    body: &Value,
    field: &str,
    max: Option<usize>,
) -> Result<Option<String>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Some(s) = value.as_str() else {
        return Err(wrong_type(field, "string"));
    };
    check_length(field, s, None, max)?;
    Ok(Some(s.to_string()))
}

/// Whether `field` was present at all (including explicit `null`).
pub fn field_present(body: &Value, field: &str) -> bool {
    as_object(body).is_ok_and(|obj| obj.contains_key(field))
}

fn check_password_bytes(field: &str, value: &str) -> Result<(), ApiError> {
    if value.len() > BCRYPT_PASSWORD_MAX_BYTES {
        return Err(validation_error(
            loc(field),
            "password must be at most 72 bytes when UTF-8 encoded \
             (bcrypt cannot hash longer passwords)",
            "value_error",
        ));
    }
    Ok(())
}

/// Required password with Pydantic `min_length=8` / `max_length=128` and
/// the 72-byte bcrypt guard.
pub fn req_password(body: &Value, field: &str) -> Result<String, ApiError> {
    let value = req_string_len(body, field, 8, 128)?;
    check_password_bytes(field, &value)?;
    Ok(value)
}

/// Optional password (accept-invite): omitted or `null` → `None`.
pub fn opt_password(body: &Value, field: &str) -> Result<Option<String>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Some(s) = value.as_str() else {
        return Err(wrong_type(field, "string"));
    };
    check_length(field, s, Some(8), Some(128))?;
    check_password_bytes(field, s)?;
    Ok(Some(s.to_string()))
}

fn is_valid_email_shape(value: &str) -> bool {
    if value.is_empty() || value.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return false;
    }
    let mut parts = value.split('@');
    let Some(local) = parts.next() else {
        return false;
    };
    let Some(domain) = parts.next() else {
        return false;
    };
    if parts.next().is_some() || local.is_empty() || domain.is_empty() {
        return false;
    }
    // Domain needs at least one dot with non-empty labels on both sides.
    let labels: Vec<&str> = domain.split('.').collect();
    labels.len() >= 2 && labels.iter().all(|l| !l.is_empty())
}

/// Validate and canonicalize an account email (strip + lowercase, mirroring
/// `normalize_account_email`). Rejects whitespace/control characters,
/// missing or duplicate `@`, and dot-less domains.
pub fn req_email(body: &Value, field: &str) -> Result<String, ApiError> {
    let raw = req_string(body, field)?;
    let trimmed = raw.trim();
    if !is_valid_email_shape(trimmed) {
        return Err(validation_error(
            loc(field),
            "value is not a valid email address",
            "value_error",
        ));
    }
    Ok(trimmed.to_lowercase())
}

const URL_FORBIDDEN: fn(char) -> bool =
    |c| c.is_whitespace() || matches!(c, '\u{0}'..='\u{1f}' | '\u{7f}');

/// Mirror of `_require_http_url`: only http/https, no whitespace or
/// control characters anywhere, non-empty remainder after `://`.
/// Empty/whitespace-only values are handled by callers as clear
/// sentinels, so this is only called for non-empty values.
pub fn require_http_url(field: &str, value: &str) -> Result<String, ApiError> {
    let invalid = || {
        validation_error(
            loc(field),
            "value must be a valid http or https URL",
            "value_error",
        )
    };
    if value.chars().any(URL_FORBIDDEN) {
        return Err(invalid());
    }
    let Some((scheme, rest)) = value.split_once("://") else {
        return Err(invalid());
    };
    let scheme = scheme.to_ascii_lowercase();
    if scheme != "http" && scheme != "https" {
        return Err(invalid());
    }
    if rest.trim().is_empty() {
        return Err(invalid());
    }
    Ok(value.to_string())
}

/// Integer from a JSON value (rejects floats/strings), FastAPI-style.
pub fn as_integer(value: &Value, field: &str) -> Result<i64, ApiError> {
    value.as_i64().ok_or_else(|| wrong_type(field, "integer"))
}

fn check_int_bounds(
    field: &str,
    value: i64,
    ge: Option<i64>,
    le: Option<i64>,
) -> Result<(), ApiError> {
    if let Some(min) = ge {
        if value < min {
            return Err(validation_error(
                loc(field),
                &format!("Input should be greater than or equal to {min}"),
                "greater_than_or_equal",
            ));
        }
    }
    if let Some(max) = le {
        if value > max {
            return Err(validation_error(
                loc(field),
                &format!("Input should be less than or equal to {max}"),
                "less_than_or_equal",
            ));
        }
    }
    Ok(())
}

fn check_float_bounds(
    field: &str,
    value: f64,
    ge: Option<f64>,
    gt: Option<f64>,
    le: Option<f64>,
) -> Result<(), ApiError> {
    if let Some(min) = ge {
        if value < min {
            return Err(validation_error(
                loc(field),
                &format!("Input should be greater than or equal to {min}"),
                "greater_than_or_equal",
            ));
        }
    }
    if let Some(min) = gt {
        if value <= min {
            return Err(validation_error(
                loc(field),
                &format!("Input should be greater than {min}"),
                "greater_than",
            ));
        }
    }
    if let Some(max) = le {
        if value > max {
            return Err(validation_error(
                loc(field),
                &format!("Input should be less than or equal to {max}"),
                "less_than_or_equal",
            ));
        }
    }
    Ok(())
}

/// Required integer with optional `ge`/`le` bounds (Pydantic `Field`).
pub fn req_int_range(
    body: &Value,
    field: &str,
    ge: Option<i64>,
    le: Option<i64>,
) -> Result<i64, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Err(missing(field));
    };
    let number = as_integer(value, field)?;
    check_int_bounds(field, number, ge, le)?;
    Ok(number)
}

/// Optional integer with bounds: omitted or explicit `null` → `None`.
pub fn opt_int_range(
    body: &Value,
    field: &str,
    ge: Option<i64>,
    le: Option<i64>,
) -> Result<Option<i64>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let number = as_integer(value, field)?;
    check_int_bounds(field, number, ge, le)?;
    Ok(Some(number))
}

/// Required float with optional `ge`/`gt`/`le` bounds. JSON integers
/// are accepted, mirroring Pydantic's lax float parsing.
pub fn req_float_range(
    body: &Value,
    field: &str,
    ge: Option<f64>,
    gt: Option<f64>,
    le: Option<f64>,
) -> Result<f64, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Err(missing(field));
    };
    let number = value.as_f64().ok_or_else(|| wrong_type(field, "number"))?;
    check_float_bounds(field, number, ge, gt, le)?;
    Ok(number)
}

/// Optional float with bounds: omitted or explicit `null` → `None`.
pub fn opt_float_range(
    body: &Value,
    field: &str,
    ge: Option<f64>,
    gt: Option<f64>,
    le: Option<f64>,
) -> Result<Option<f64>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let number = value.as_f64().ok_or_else(|| wrong_type(field, "number"))?;
    check_float_bounds(field, number, ge, gt, le)?;
    Ok(Some(number))
}

/// Optional boolean: omitted or explicit `null` → `None`.
pub fn opt_bool(body: &Value, field: &str) -> Result<Option<bool>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    value
        .as_bool()
        .map(Some)
        .ok_or_else(|| wrong_type(field, "boolean"))
}

/// Optional string with min/max char bounds: omitted or explicit
/// `null` → `None`.
pub fn opt_string_len(
    body: &Value,
    field: &str,
    min: Option<usize>,
    max: Option<usize>,
) -> Result<Option<String>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Some(s) = value.as_str() else {
        return Err(wrong_type(field, "string"));
    };
    check_length(field, s, min, max)?;
    Ok(Some(s.to_string()))
}

/// Required string from a `Literal[...]`/`Enum` set.
pub fn req_enum(body: &Value, field: &str, allowed: &[&str]) -> Result<String, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Err(missing(field));
    };
    match value {
        Value::String(s) if allowed.contains(&s.as_str()) => Ok(s.clone()),
        Value::String(_) => Err(validation_error(
            loc(field),
            &format!("Input should be one of: {}", allowed.join(", ")),
            "enum",
        )),
        _ => Err(wrong_type(field, "string")),
    }
}

/// Optional enum: omitted or explicit `null` → `None`.
pub fn opt_enum(body: &Value, field: &str, allowed: &[&str]) -> Result<Option<String>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    match value {
        Value::String(s) if allowed.contains(&s.as_str()) => Ok(Some(s.clone())),
        Value::String(_) => Err(validation_error(
            loc(field),
            &format!("Input should be one of: {}", allowed.join(", ")),
            "enum",
        )),
        _ => Err(wrong_type(field, "string")),
    }
}

/// Reject explicit `null` for the given fields when present — the
/// Pydantic `model_validator(mode="after")` `"{field} cannot be null"`
/// pattern used by the PATCH schemas (issues #133/#135/#156).
pub fn reject_explicit_nulls(body: &Value, fields: &[&str]) -> Result<(), ApiError> {
    let Ok(obj) = as_object(body) else {
        return Ok(()); // as_object errors surface when fields are read
    };
    for field in fields {
        if obj.get(*field).is_some_and(Value::is_null) {
            return Err(validation_error(
                vec![json!("body")],
                &format!("Value error, {field} cannot be null"),
                "value_error",
            ));
        }
    }
    Ok(())
}

/// Cross-field model-validator failure, e.g. `ends_at must be after
/// starts_at` (loc `["body"]`, `Value error, ...`, `value_error`).
pub fn range_violation(msg: &str) -> ApiError {
    validation_error(
        vec![json!("body")],
        &format!("Value error, {msg}"),
        "value_error",
    )
}

/// Parse a JSON value as a datetime. RFC 3339 (with offset or `Z`) is
/// normalized to UTC; naive datetimes are treated as UTC, mirroring
/// Python's `_utc` normalization (SQLite drops tzinfo on read).
pub fn parse_datetime_value(field: &str, value: &Value) -> Result<DateTime<Utc>, ApiError> {
    use chrono::NaiveDateTime;
    let text = value.as_str().ok_or_else(|| {
        validation_error(
            loc(field),
            "Input should be a valid datetime",
            "datetime_type",
        )
    })?;
    if let Ok(parsed) = DateTime::parse_from_rfc3339(text) {
        return Ok(parsed.with_timezone(&Utc));
    }
    for pattern in [
        "%Y-%m-%dT%H:%M:%S%.f",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M:%S%.f",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ] {
        if let Ok(naive) = NaiveDateTime::parse_from_str(text, pattern) {
            return Ok(DateTime::from_naive_utc_and_offset(naive, Utc));
        }
    }
    Err(validation_error(
        loc(field),
        &format!("Input should be a valid datetime, got: {text:?}"),
        "datetime_parsing",
    ))
}

/// Required datetime field.
pub fn req_datetime(body: &Value, field: &str) -> Result<DateTime<Utc>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Err(missing(field));
    };
    parse_datetime_value(field, value)
}

/// Optional datetime: omitted or explicit `null` → `None`.
pub fn opt_datetime(body: &Value, field: &str) -> Result<Option<DateTime<Utc>>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    parse_datetime_value(field, value).map(Some)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn body(s: &str) -> Value {
        serde_json::from_str(s).unwrap()
    }

    #[test]
    fn password_byte_guard() {
        let long = "é".repeat(37); // 74 UTF-8 bytes
        let err =
            req_password(&body(&format!(r#"{{"password": "{long}"}}"#)), "password").unwrap_err();
        assert!(matches!(err, ApiError::Validation(_)));
        let ok = "é".repeat(36); // 72 bytes
        assert!(req_password(&body(&format!(r#"{{"password": "{ok}"}}"#)), "password").is_ok());
        assert!(req_password(&body(r#"{"password": "short"}"#), "password").is_err());
    }

    #[test]
    fn email_validation_and_normalization() {
        assert_eq!(
            req_email(&body(r#"{"email": " Ada@Example.COM "}"#), "email").unwrap(),
            "ada@example.com"
        );
        for bad in [
            r#"{"email": "no-at"}"#,
            r#"{"email": "a@@b.com"}"#,
            r#"{"email": "a@b"}"#,
            r#"{"email": "a b@c.com"}"#,
            r#"{"email": "a@c."}"#,
            r#"{"email": "@c.com"}"#,
        ] {
            assert!(req_email(&body(bad), "email").is_err(), "{bad}");
        }
        assert!(req_email(&body(r#"{"email": 42}"#), "email").is_err());
    }

    #[test]
    fn http_url_rules() {
        assert_eq!(
            require_http_url("logo_url", "https://example.com/x").unwrap(),
            "https://example.com/x"
        );
        for bad in [
            "javascript:alert(1)",
            "ftp://example.com",
            "https://exa mple.com",
            "https://",
            "example.com",
        ] {
            assert!(require_http_url("logo_url", bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn presence_and_opt_string() {
        let b = body(r#"{"name": null, "other": "x"}"#);
        assert!(field_present(&b, "name"));
        assert!(!field_present(&b, "missing"));
        assert_eq!(opt_string(&b, "name", None).unwrap(), None);
        assert_eq!(opt_string(&b, "missing", None).unwrap(), None);
        assert_eq!(opt_string(&b, "other", None).unwrap().as_deref(), Some("x"));
    }

    #[test]
    fn malformed_json_is_422() {
        assert!(matches!(
            parse_json_body(b"{nope"),
            Err(ApiError::Validation(_))
        ));
    }
}
