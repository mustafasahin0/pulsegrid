//! Tracked-certificate sweep (certificate-digest-autotrack).
//!
//! Deterministic, runs regardless of `ai_settings.enabled`: probes
//! stale rows of `tracked_certificates`, refreshes their expiry
//! snapshot, and advances `last_checked_at` on both success and
//! failure. Discovery is read-only — the digest surfaces
//! untracked https hosts as a hint; this sweep never inserts rows.

use chrono::{DateTime, Duration, Utc};
use sqlx::{FromRow, PgPool};
use tokio::sync::Semaphore;

use crate::config::Config;
use crate::core::ssrf::validated_tcp_ip;

/// Fixed probe timeout for the sweep; certificate handshakes are
/// short and a hung peer must not stall the sweep.
const PROBE_TIMEOUT_SECS: f64 = 10.0;

/// Maximum due rows probed per sweep cycle.
const SWEEP_LIMIT: i64 = 500;

/// Concurrent probes in flight (each is a blocking TLS handshake).
const PROBE_CONCURRENCY: usize = 8;

/// Columns of a `tracked_certificates` row the sweep needs.
#[derive(Debug, FromRow)]
struct DueCertificate {
    id: i32,
    org_id: i32,
    hostname: String,
    port: i32,
    warn_days_before: i32,
}

/// `expired` once `expires_at` has passed, `expiring_soon` when it
/// falls within `warn_days_before` days, otherwise `valid`. Mirrors
/// `api::certificates::compute_status` (same boundaries).
fn status_for(
    expires_at: DateTime<Utc>,
    warn_days_before: i32,
    now: DateTime<Utc>,
) -> &'static str {
    if expires_at <= now {
        "expired"
    } else if expires_at <= now + Duration::days(warn_days_before as i64) {
        "expiring_soon"
    } else {
        "valid"
    }
}

/// Truncate a certificate DN string to the column width (255) so a
/// pathological issuer/subject cannot fail the row update.
fn truncate_dn(value: &str) -> String {
    if value.chars().count() <= 255 {
        value.to_string()
    } else {
        value.chars().take(255).collect()
    }
}

/// Rows stale enough to re-probe: never checked, or checked more than
/// `cert_check_interval_seconds` ago. SQL does the filtering so the
/// sweep never loads the whole table into Python-like memory.
async fn due_certificates(pool: &PgPool, config: &Config) -> Vec<DueCertificate> {
    let result = sqlx::query_as::<_, DueCertificate>(
        "SELECT id, org_id, hostname, port, warn_days_before \
         FROM tracked_certificates \
         WHERE last_checked_at IS NULL \
            OR last_checked_at < now() - make_interval(secs => $1) \
         ORDER BY id LIMIT $2",
    )
    .bind(config.cert_check_interval_seconds)
    .bind(SWEEP_LIMIT)
    .fetch_all(pool)
    .await;
    match result {
        Ok(rows) => rows,
        Err(err) => {
            tracing::warn!(error = %err, "certificate sweep: due-row query failed");
            Vec::new()
        }
    }
}

/// Probe one row and persist the outcome. A successful probe refreshes
/// the snapshot and recomputes status; a failed probe advances only
/// `last_checked_at` so the snapshot stays intact and the row is not
/// retried until the next interval. An SSRF block skips the row
/// entirely (untouched) so a newly-blocked host is not silently
/// treated as freshly checked.
async fn sweep_one(pool: &PgPool, config: &Config, row: &DueCertificate) {
    let pinned = match validated_tcp_ip(&config.ssrf, &row.hostname, row.port as u16).await {
        Ok(dial_target) => dial_target,
        Err(_) => return,
    };
    let snapshot =
        super::http::tls_cert_snapshot(&pinned, row.port as u16, PROBE_TIMEOUT_SECS, &row.hostname)
            .await;

    let now = Utc::now();
    match snapshot {
        Some(snapshot) => {
            let status = status_for(snapshot.not_after, row.warn_days_before, now);
            let result = sqlx::query(
                "UPDATE tracked_certificates \
                 SET issuer = $2, subject = $3, expires_at = $4, status = $5, \
                     last_checked_at = $6 \
                 WHERE id = $1 AND org_id = $7",
            )
            .bind(row.id)
            .bind(truncate_dn(&snapshot.issuer))
            .bind(truncate_dn(&snapshot.subject))
            .bind(snapshot.not_after)
            .bind(status)
            .bind(now)
            .bind(row.org_id)
            .execute(pool)
            .await;
            if let Err(err) = result {
                tracing::warn!(
                    certificate_id = row.id,
                    error = %err,
                    "certificate sweep: snapshot update failed"
                );
            }
        }
        None => {
            let result = sqlx::query(
                "UPDATE tracked_certificates \
                 SET last_checked_at = $2 \
                 WHERE id = $1 AND org_id = $3",
            )
            .bind(row.id)
            .bind(now)
            .bind(row.org_id)
            .execute(pool)
            .await;
            if let Err(err) = result {
                tracing::warn!(
                    certificate_id = row.id,
                    error = %err,
                    "certificate sweep: freshness update failed"
                );
            }
        }
    }
}

/// Re-probe stale tracked certificates. Called from
/// `run_sweeps_after_checks` under the `sweep_tracked_certificates`
/// single-flight lease; failure-tolerant per row (log and continue).
pub async fn sweep_tracked_certificates(pool: &PgPool, config: &Config, worker_id: &str) {
    let _ = worker_id;
    let due = due_certificates(pool, config).await;
    if due.is_empty() {
        return;
    }
    let semaphore = std::sync::Arc::new(Semaphore::new(PROBE_CONCURRENCY));
    let mut handles = Vec::with_capacity(due.len());
    for row in due {
        let permit = match semaphore.clone().acquire_owned().await {
            Ok(permit) => permit,
            Err(_) => break,
        };
        let pool = pool.clone();
        let config = config.clone();
        handles.push(tokio::spawn(async move {
            let _permit = permit;
            sweep_one(&pool, &config, &row).await;
        }));
    }
    for handle in handles {
        if let Err(err) = handle.await {
            tracing::warn!(error = %err, "certificate sweep: probe task panicked");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(hour: u32) -> DateTime<Utc> {
        use chrono::TimeZone;
        Utc.with_ymd_and_hms(2027, 1, 1, hour, 0, 0).unwrap()
    }

    #[test]
    fn status_for_boundaries() {
        let now = at(12);
        // Exactly at the warn boundary -> expiring_soon.
        assert_eq!(
            status_for(now + Duration::days(30), 30, now),
            "expiring_soon"
        );
        // One second past the warn boundary -> valid.
        assert_eq!(
            status_for(now + Duration::days(30) + Duration::seconds(1), 30, now),
            "valid"
        );
        // Expiry exactly now -> expired.
        assert_eq!(status_for(now, 30, now), "expired");
        // One second in the future -> expiring_soon (within warn).
        assert_eq!(
            status_for(now + Duration::seconds(1), 30, now),
            "expiring_soon"
        );
        // warn_days_before = 0: anything in the future is valid.
        assert_eq!(status_for(now + Duration::seconds(1), 0, now), "valid");
        assert_eq!(status_for(now + Duration::days(1), 0, now), "valid");
    }

    #[test]
    fn truncate_dn_caps_at_255_chars() {
        let long = "a".repeat(300);
        assert_eq!(truncate_dn(&long).chars().count(), 255);
        assert_eq!(truncate_dn("CN=example.com"), "CN=example.com");
    }

    #[test]
    fn due_filter_window_uses_config_interval() {
        // The SQL filter itself is exercised by integration tests;
        // here pin the default interval the sweep reads.
        let config = Config::default();
        assert_eq!(config.cert_check_interval_seconds, 3600);
    }
}
