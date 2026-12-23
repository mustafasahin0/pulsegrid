//! Redaction port of `backend/app/core/redact.py`.
//!
//! Masks credentials, tokens, and secret-bearing URLs in API responses,
//! audit metadata, and logs. Behaviour mirrors the Python module,
//! including its regex semantics implemented as manual scanners so the
//! `strip_urls` quote handling and `scrub_log_message` patterns match
//! exactly without a regex dependency in Phase 0.

use std::collections::BTreeMap;

pub const WRITER_ROLES: [&str; 2] = ["owner", "admin"];
pub const REDACTED_VALUE: &str = "********";
pub const REDACTED_URL: &str = "[redacted-url]";

pub fn is_writer_role(role: Option<&str>) -> bool {
    role.is_some_and(|r| WRITER_ROLES.contains(&r))
}

/// Human writers may reveal stored credentials (e.g. to verify them).
/// API keys must never be revealed through this path.
pub fn can_reveal_credentials(role: Option<&str>, is_api_key: bool) -> bool {
    !is_api_key && is_writer_role(role)
}

/// Mask every value in a header mapping; keys are preserved.
pub fn redact_headers(headers: Option<&BTreeMap<String, String>>) -> BTreeMap<String, String> {
    let Some(headers) = headers else {
        return BTreeMap::new();
    };
    headers
        .keys()
        .map(|k| (k.clone(), REDACTED_VALUE.to_string()))
        .collect()
}

/// Mask every value in a JSON header object, preserving key order and
/// Python `json.dumps` separators (`', '` / `': '`). `None` and `""`
/// pass through unchanged; invalid JSON or a non-object value is
/// masked as a whole.
pub fn redact_headers_json(headers: Option<&str>) -> Option<String> {
    let headers = headers?;
    if headers.is_empty() {
        return Some(String::new());
    }
    let parsed: Result<serde_json::Value, _> = serde_json::from_str(headers);
    match parsed {
        Ok(serde_json::Value::Object(map)) => {
            let inner = map
                .iter()
                .map(|(k, _)| {
                    format!(
                        "{}: \"{}\"",
                        serde_json::to_string(k).unwrap(),
                        REDACTED_VALUE
                    )
                })
                .collect::<Vec<_>>()
                .join(", ");
            Some(format!("{{{inner}}}"))
        }
        _ => Some(REDACTED_VALUE.to_string()),
    }
}

pub fn is_redacted(value: &str) -> bool {
    value == REDACTED_VALUE
}

/// Port of Python `redacted_value_keys`: the *names* whose value is
/// exactly the `REDACTED_VALUE` sentinel, narrowed by `only`. A
/// non-secret value that merely equals the sentinel is never reported
/// when `only` excludes its key.
pub fn redacted_value_keys(
    mapping: &BTreeMap<String, String>,
    only: Option<&[&str]>,
) -> Vec<String> {
    mapping
        .iter()
        .filter(|(k, v)| is_redacted(v) && only.is_none_or(|only| only.contains(&k.as_str())))
        .map(|(k, _)| k.clone())
        .collect()
}

fn is_scheme_char(b: u8) -> bool {
    b.is_ascii_alphanumeric() || matches!(b, b'+' | b'-' | b'.')
}

/// Port of Python `_URL_RE = re.compile(r'["\']?[a-zA-Z][a-zA-Z0-9+.\-]*://\S*')`:
/// an optional leading quote is consumed as part of the match, the
/// destination runs until the first whitespace (quotes inside the
/// destination are kept). Operates on byte offsets; the scheme and
/// `://` are ASCII so slicing is safe.
pub fn strip_urls(text: &str) -> String {
    let bytes = text.as_bytes();
    let mut out = String::with_capacity(text.len());
    let mut i = 0;
    while i < bytes.len() {
        let Some(rel) = text[i..].find("://") else {
            break;
        };
        let idx = i + rel;
        // Scan backwards over scheme chars to find the scheme run.
        let mut start = idx;
        while start > 0 && is_scheme_char(bytes[start - 1]) {
            start -= 1;
        }
        // Python's regex retries at every start position: a digit-prefixed
        // run like `9http://...` matches starting at the first letter, so
        // retry the run from the first alphabetic byte inside it.
        if start < idx && !bytes[start].is_ascii_alphabetic() {
            while start < idx && !bytes[start].is_ascii_alphabetic() {
                start += 1;
            }
        }
        if start < idx && bytes[start].is_ascii_alphabetic() {
            let mut begin = start;
            if begin > 0 && matches!(bytes[begin - 1], b'"' | b'\'') {
                begin -= 1;
            }
            let end = idx
                + 3
                + text[idx + 3..]
                    .find(char::is_whitespace)
                    .unwrap_or(text[idx + 3..].len());
            out.push_str(&text[i..begin]);
            out.push_str(REDACTED_URL);
            i = end;
        } else {
            // Not a URL: copy through `://` and keep scanning.
            out.push_str(&text[i..idx + 3]);
            i = idx + 3;
        }
    }
    out.push_str(&text[i..]);
    out
}

/// Case-insensitive find of `needle` (ASCII) in `text`, returning the
/// byte offset.
fn find_ci(text: &str, needle: &str) -> Option<usize> {
    let lower = text.to_ascii_lowercase();
    lower.find(needle).filter(|_| needle.is_ascii())
}

/// Python regex `\s` on `str` includes vertical tab (`\x0b`), which
/// `u8::is_ascii_whitespace` omits. Match Python's set for the ASCII
/// bytes these passes scan.
fn is_py_whitespace(byte: u8) -> bool {
    byte.is_ascii_whitespace() || byte == 0x0B
}

/// Port of Python `scrub_log_message`: strip URLs first, then
/// `Authorization: Bearer \S+` (case-insensitive), then
/// `(password|secret|token)\s*[=:]\s*\S+` (case-insensitive).
pub fn scrub_log_message(message: Option<&str>) -> Option<String> {
    let message = message?;
    let text = strip_urls(message);

    // Pass 1: Authorization: Bearer <token>.
    let mut out = String::with_capacity(text.len());
    let mut rest = &text[..];
    while let Some(pos) = find_ci(rest, "authorization") {
        let after_key = &rest[pos + "authorization".len()..];
        let mut j = 0;
        while j < after_key.len() && is_py_whitespace(after_key.as_bytes()[j]) {
            j += 1;
        }
        let Some(&b':') = after_key.as_bytes().get(j) else {
            out.push_str(&rest[..pos + 1]);
            rest = &rest[pos + 1..];
            continue;
        };
        j += 1;
        while j < after_key.len() && is_py_whitespace(after_key.as_bytes()[j]) {
            j += 1;
        }
        if !after_key[j..].to_ascii_lowercase().starts_with("bearer") {
            out.push_str(&rest[..pos + 1]);
            rest = &rest[pos + 1..];
            continue;
        }
        j += "bearer".len();
        let before_ws = j;
        while j < after_key.len() && is_py_whitespace(after_key.as_bytes()[j]) {
            j += 1;
        }
        // Python's regex is `bearer\s+\S+`: whitespace is required
        // between the scheme word and the token, and a value must
        // follow. "Bearerx" and a bare "Bearer" are left unchanged.
        if j == before_ws || j >= after_key.len() {
            out.push_str(&rest[..pos + 1]);
            rest = &rest[pos + 1..];
            continue;
        }
        // Separator whitespace is part of the kept prefix (Python's
        // group 1 includes the trailing \s*), so capture after skipping.
        let value_start = j;
        let end = j + after_key[j..]
            .find(char::is_whitespace)
            .unwrap_or(after_key[j..].len());
        out.push_str(&rest[..pos + "authorization".len() + value_start]);
        out.push_str(REDACTED_VALUE);
        rest = &after_key[end..];
    }
    out.push_str(rest);
    let text = out;

    // Pass 2: (password|secret|token)\s*[=:]\s*\S+ (case-insensitive).
    let mut out = String::new();
    let mut rest = &text[..];
    while let Some((pos, key_len)) = ["password", "secret", "token"]
        .iter()
        .filter_map(|k| find_ci(rest, k).map(|p| (p, k.len())))
        .min_by_key(|(p, _)| *p)
    {
        let after_key = &rest[pos + key_len..];
        let mut j = 0;
        while j < after_key.len() && is_py_whitespace(after_key.as_bytes()[j]) {
            j += 1;
        }
        if !matches!(after_key.as_bytes().get(j), Some(b'=') | Some(b':')) {
            out.push_str(&rest[..pos + 1]);
            rest = &rest[pos + 1..];
            continue;
        }
        j += 1;
        while j < after_key.len() && is_py_whitespace(after_key.as_bytes()[j]) {
            j += 1;
        }
        // Python's regex requires a \S+ value; a bare "token=" is
        // left unchanged.
        if j >= after_key.len() {
            out.push_str(&rest[..pos + 1]);
            rest = &rest[pos + 1..];
            continue;
        }
        let end = j + after_key[j..]
            .find(char::is_whitespace)
            .unwrap_or(after_key[j..].len());
        out.push_str(&rest[..pos + key_len + j]);
        out.push_str(REDACTED_VALUE);
        rest = &after_key[end..];
    }
    out.push_str(rest);
    Some(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn headers(pairs: &[(&str, &str)]) -> BTreeMap<String, String> {
        pairs
            .iter()
            .map(|(k, v)| (k.to_string(), v.to_string()))
            .collect()
    }

    #[test]
    fn writer_roles() {
        assert!(is_writer_role(Some("owner")));
        assert!(is_writer_role(Some("admin")));
        assert!(!is_writer_role(Some("member")));
        assert!(!is_writer_role(None));
        assert!(!is_writer_role(Some("writer")));
    }

    #[test]
    fn can_reveal_credentials_table() {
        for (role, is_api_key, expected) in [
            (Some("owner"), false, true),
            (Some("admin"), false, true),
            (Some("member"), false, false),
            (Some("owner"), true, false),
            (Some("admin"), true, false),
            (Some("member"), true, false),
            (None, false, false),
            (None, true, false),
        ] {
            assert_eq!(
                can_reveal_credentials(role, is_api_key),
                expected,
                "{role:?} {is_api_key}"
            );
        }
    }

    #[test]
    fn redact_headers_masks_all_values() {
        assert_eq!(redact_headers(None), BTreeMap::new());
        assert_eq!(redact_headers(Some(&BTreeMap::new())), BTreeMap::new());
        let h = headers(&[("Authorization", "Bearer x"), ("X-API-Key", "s3cret")]);
        assert_eq!(
            redact_headers(Some(&h)),
            headers(&[
                ("Authorization", REDACTED_VALUE),
                ("X-API-Key", REDACTED_VALUE)
            ])
        );
    }

    #[test]
    fn redact_headers_json_table() {
        assert_eq!(redact_headers_json(None), None);
        assert_eq!(redact_headers_json(Some("")), Some(String::new()));
        assert_eq!(
            redact_headers_json(Some(r#"{"X-API-Key": "s3cret"}"#)),
            Some(r#"{"X-API-Key": "********"}"#.to_string())
        );
        assert_eq!(redact_headers_json(Some("{}")), Some("{}".to_string()));
        assert_eq!(
            redact_headers_json(Some("not json")),
            Some(REDACTED_VALUE.to_string())
        );
        assert_eq!(
            redact_headers_json(Some(r#"["s3cret"]"#)),
            Some(REDACTED_VALUE.to_string())
        );
    }

    #[test]
    fn is_redacted_and_redacted_value_keys() {
        assert!(is_redacted(REDACTED_VALUE));
        assert!(!is_redacted("secret"));
        // Only sentinel-valued keys are reported; real values are not.
        let m = headers(&[
            ("password", REDACTED_VALUE),
            ("user", "bob"),
            ("token", REDACTED_VALUE),
            ("note", "Bearer ********x"),
        ]);
        assert_eq!(
            redacted_value_keys(&m, None),
            vec!["password".to_string(), "token".to_string()]
        );
        // `only` narrows to the masked scope: a sentinel-valued
        // non-secret key is left alone.
        assert_eq!(
            redacted_value_keys(&m, Some(&["token", "chat_id"])),
            vec!["token".to_string()]
        );
        assert_eq!(
            redacted_value_keys(&m, Some(&["user"])),
            Vec::<String>::new()
        );
        // Empty mapping yields no keys.
        assert_eq!(
            redacted_value_keys(&BTreeMap::new(), None),
            Vec::<String>::new()
        );
    }

    #[test]
    fn strip_urls_cases() {
        assert_eq!(
            strip_urls("https://example.com?token=abc"),
            "[redacted-url]"
        );
        assert_eq!(
            strip_urls("fetch https://example.com/1 then http://example.com/2 done"),
            "fetch [redacted-url] then [redacted-url] done"
        );
        assert_eq!(
            strip_urls("SSRF guard: invalid URL https://example.com/x"),
            "SSRF guard: invalid URL [redacted-url]"
        );
        assert_eq!(strip_urls("no urls here"), "no urls here");
        assert_eq!(strip_urls("postgres://u:p@db:5432/app"), "[redacted-url]");
        // Quote inside the destination stays part of the match.
        assert_eq!(
            strip_urls(r#""https://status.example.com:99999/a'SUBSECRET""#),
            "[redacted-url]"
        );
        // Digit-prefixed run: the regex retries at the first letter.
        assert_eq!(strip_urls("9http://example.com/SECRET"), "9[redacted-url]");
        assert_eq!(
            strip_urls("no scheme here :// nothing"),
            "no scheme here :// nothing"
        );
        assert_eq!(strip_urls("plain text, no scheme"), "plain text, no scheme");
    }

    #[test]
    fn scrub_log_message_cases() {
        assert_eq!(scrub_log_message(None), None);
        assert_eq!(
            scrub_log_message(Some("Authorization: Bearer abc123")),
            Some("Authorization: Bearer ********".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("password=hunter2 ok")),
            Some("password=******** ok".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("token: xyz789")),
            Some("token: ********".to_string())
        );
        // Python's \S+ requirement: no value, no mask.
        assert_eq!(
            scrub_log_message(Some("Authorization: Bearer")),
            Some("Authorization: Bearer".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("Authorization: Bearer   ")),
            Some("Authorization: Bearer   ".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("token=")),
            Some("token=".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("password: ")),
            Some("password: ".to_string())
        );
        // Python requires whitespace between "Bearer" and the token.
        assert_eq!(
            scrub_log_message(Some("Authorization: Bearerx")),
            Some("Authorization: Bearerx".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("Authorization: Bearer-abc")),
            Some("Authorization: Bearer-abc".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("Authorization: Bearers abc")),
            Some("Authorization: Bearers abc".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("Authorization: Bearer\tabc123")),
            Some("Authorization: Bearer\t********".to_string())
        );
        // Python's \s includes vertical tab (\x0b); mask exactly like
        // Python does in every separator position.
        assert_eq!(
            scrub_log_message(Some("token\x0b=abc")),
            Some("token\x0b=********".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("Authorization: Bearer\x0babc")),
            Some("Authorization: Bearer\x0b********".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("password\x0b: secret1")),
            Some("password\x0b: ********".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("Authorization:\x0bBearer abc")),
            Some("Authorization:\x0bBearer ********".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("token=\x0babc")),
            Some("token=\x0b********".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("secret = shh")),
            Some("secret = ********".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("POST https://example.com/webhook?token=abc failed")),
            Some("POST [redacted-url] failed".to_string())
        );
        assert_eq!(
            scrub_log_message(Some("nothing sensitive")),
            Some("nothing sensitive".to_string())
        );
    }
}
