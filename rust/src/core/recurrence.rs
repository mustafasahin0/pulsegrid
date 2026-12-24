//! Incident recurrence fingerprinting & cluster upserts, ported from
//! `backend/app/core/recurrence.py` (V11.2).
//!
//! The fingerprint is a stable, normalized identity for "the same failure
//! again": `<source>|<sorted deduped lowercase title tokens>` hashed with
//! SHA-1 and truncated to 16 hex chars, where `<source>` is `m<monitor_id>`,
//! `h<heartbeat_id>`, or `none`. `record_incident_recurrence` upserts the
//! `incident_clusters` row for that fingerprint, mirroring Python's
//! SAVEPOINT-guarded insert + increment with an atomic
//! `ON CONFLICT DO UPDATE` (PostgreSQL), so a concurrent same-fingerprint
//! creation increments the winner's row instead of failing.

use std::collections::BTreeSet;

use sha1::{Digest, Sha1};
use sqlx::{Acquire, Postgres, Transaction};

/// Truncate to at most `MAX` Unicode scalar values, mirroring Python's
/// `title[:255]` slicing.
fn truncate_chars(value: &str, max: usize) -> String {
    if value.chars().count() <= max {
        return value.to_string();
    }
    value.chars().take(max).collect()
}

/// Port of `normalize_tokens`: lowercase Unicode word runs
/// (`[^\W_]+` — alphanumeric runs, underscore excluded), deduped and
/// sorted.
pub fn normalize_tokens(title: &str) -> Vec<String> {
    let mut tokens: BTreeSet<String> = BTreeSet::new();
    let mut current = String::new();
    for ch in title.chars() {
        if ch.is_alphanumeric() {
            current.extend(ch.to_lowercase());
        } else if !current.is_empty() {
            tokens.insert(std::mem::take(&mut current));
        }
    }
    if !current.is_empty() {
        tokens.insert(current);
    }
    tokens.into_iter().collect()
}

/// Port of `incident_fingerprint`.
pub fn incident_fingerprint(
    monitor_id: Option<i32>,
    heartbeat_id: Option<i32>,
    title: &str,
) -> String {
    let source = if let Some(id) = monitor_id {
        format!("m{id}")
    } else if let Some(id) = heartbeat_id {
        format!("h{id}")
    } else {
        "none".to_string()
    };
    let payload = format!("{}|{}", source, normalize_tokens(title).join(" "));
    let mut hasher = Sha1::new();
    hasher.update(payload.as_bytes());
    let digest = hasher.finalize();
    let hex: String = digest.iter().map(|byte| format!("{byte:02x}")).collect();
    format!("{source}:{}", hex.chars().take(16).collect::<String>())
}

/// Port of `title_similarity`: Jaccard similarity over normalized token
/// sets. Two empty titles are identical (1.0); exactly one empty is 0.0.
pub fn title_similarity(a: &str, b: &str) -> f64 {
    let tokens_a = normalize_tokens(a);
    let tokens_b = normalize_tokens(b);
    let set_a: BTreeSet<&str> = tokens_a.iter().map(String::as_str).collect();
    let set_b: BTreeSet<&str> = tokens_b.iter().map(String::as_str).collect();
    if set_a.is_empty() && set_b.is_empty() {
        return 1.0;
    }
    if set_a.is_empty() || set_b.is_empty() {
        return 0.0;
    }
    let intersection = set_a.intersection(&set_b).count();
    let union = set_a.union(&set_b).count();
    intersection as f64 / union as f64
}

/// Port of `record_incident_recurrence`, called inside the incident-create
/// transaction before commit (the caller has already stamped
/// `incident.fingerprint`). First sighting creates the cluster with
/// `occurrence_count = 1` and `first_seen = last_seen = now()`; repeats
/// increment the count and advance `last_seen`. Fail-open, mirroring
/// Python's re-read failure path: a cluster-index failure must not roll
/// back an incident that was already created.
pub async fn record_incident_recurrence(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    fingerprint: &str,
    title: &str,
) {
    let title = truncate_chars(title, 255);
    // Run the upsert inside a SAVEPOINT (nested sqlx transaction): a
    // PostgreSQL error aborts the enclosing transaction, so without the
    // savepoint a fail-open `warn` would leave the caller's incident
    // transaction poisoned and its commit would fail anyway. Rolling
    // back the savepoint leaves the outer transaction usable.
    let mut nested = match tx.begin().await {
        Ok(nested) => nested,
        Err(err) => {
            tracing::warn!(error = %err, "incident recurrence savepoint failed; continuing");
            return;
        }
    };
    let result = sqlx::query(
        "INSERT INTO incident_clusters (org_id, fingerprint, title, occurrence_count, \
         first_seen, last_seen) \
         VALUES ($1, $2, $3, 1, now(), now()) \
         ON CONFLICT (org_id, fingerprint) DO UPDATE \
         SET occurrence_count = incident_clusters.occurrence_count + 1, \
             last_seen = now()",
    )
    .bind(org_id)
    .bind(fingerprint)
    .bind(&title)
    .execute(&mut *nested)
    .await;
    match result {
        Ok(_) => {
            if let Err(err) = nested.commit().await {
                tracing::warn!(error = %err, "incident recurrence savepoint release failed");
            }
        }
        Err(err) => {
            // Fail-open, as in Python: the cluster is a derived index
            // over incidents; its failure must not sink the incident
            // creation. Roll back only the savepoint.
            let _ = nested.rollback().await;
            tracing::warn!(error = %err, "incident recurrence upsert failed; continuing");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn tokens_are_lowercased_deduped_sorted_and_underscore_splits() {
        assert_eq!(
            normalize_tokens("API_Server Down! down API"),
            vec!["api", "down", "server"]
        );
        assert_eq!(normalize_tokens(""), Vec::<String>::new());
        assert_eq!(normalize_tokens("---"), Vec::<String>::new());
    }

    #[test]
    fn fingerprint_is_stable_and_source_scoped() {
        let a = incident_fingerprint(Some(7), None, "API server down");
        let b = incident_fingerprint(Some(7), None, "down, api SERVER!");
        assert_eq!(a, b);
        // Python parity: `"<source>:<16 hex>"` — the prefix is load-bearing
        // for cross-language cluster matching, so lock the exact vectors.
        assert_eq!(a, "m7:9f5c7af246a17085");
        assert_eq!(
            incident_fingerprint(None, None, "x"),
            "none:34977f569a94edc0"
        );
        assert!(incident_fingerprint(None, Some(7), "API server down").starts_with("h7:"));
        assert_ne!(a, incident_fingerprint(Some(8), None, "API server down"));
        assert_ne!(a, incident_fingerprint(None, Some(7), "API server down"));
        assert_ne!(a, incident_fingerprint(None, None, "API server down"));
        assert_eq!(
            incident_fingerprint(None, None, "x"),
            incident_fingerprint(None, None, "x")
        );
    }

    #[test]
    fn similarity_jaccard_and_degenerate_cases() {
        assert_eq!(title_similarity("", ""), 1.0);
        assert_eq!(title_similarity("", "down"), 0.0);
        assert_eq!(title_similarity("down", ""), 0.0);
        assert_eq!(title_similarity("a b", "a b"), 1.0);
        assert!((title_similarity("a b c", "a b d") - 0.5).abs() < f64::EPSILON);
        assert_eq!(title_similarity("a", "b"), 0.0);
    }
}
