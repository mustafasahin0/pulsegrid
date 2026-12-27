//! Port of the billing dunning sweeps from `backend/app/worker.py`
//! (Phase 7b): `downgrade_expired_grace`, `send_grace_reminders`, and
//! `send_trial_end_reminders`.
//!
//! Throttling is handled by `sweeps::SweepThrottles` in `sweeps.rs`
//! (process-local, stamped only when all three steps succeed),
//! matching `run_cycle`'s single `try` around the whole dunning pass.
//! Per-row errors are logged and skipped, mirroring Python's per-row
//! `try`/`except` + `rollback`; a top-level fetch error propagates so
//! the throttle does not stamp.

use chrono::{DateTime, Duration, Utc};
use serde_json::json;
use sqlx::{PgPool, Row};
use tracing::{info, warn};

use crate::config::Config;
use crate::core::delivery::send_email_alert;

const FREE_MAX_MONITORS: i32 = 3;

fn plan_label(tier: &str) -> &str {
    match tier {
        "free" => "Free",
        "pro" => "Pro",
        "enterprise" => "Enterprise",
        other => other,
    }
}

fn billing_link(config: &Config, path: &str) -> String {
    let base = config.public_base_url.trim().trim_end_matches('/');
    if base.is_empty() {
        String::new()
    } else {
        format!("{base}{path}")
    }
}

async fn recipient_emails(pool: &PgPool, org_id: i32) -> Result<Vec<String>, sqlx::Error> {
    let rows = sqlx::query(
        "SELECT u.email AS email FROM users u \
         JOIN memberships m ON m.user_id = u.id \
         WHERE m.org_id = $1 AND m.role IN ('owner', 'admin')",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await?;
    let mut emails: Vec<String> = rows
        .iter()
        .filter_map(|r| r.get::<Option<String>, _>("email"))
        .filter(|email| !email.is_empty())
        .collect();
    emails.sort();
    emails.dedup();
    Ok(emails)
}

/// True only when every recipient succeeded. No recipients, or any
/// failed send, returns false so the caller does not stamp and the
/// sweep retries next interval.
async fn send_reminder(
    pool: &PgPool,
    config: &Config,
    org_id: i32,
    subject: &str,
    body: &str,
) -> Result<bool, sqlx::Error> {
    let recipients = recipient_emails(pool, org_id).await?;
    if recipients.is_empty() {
        return Ok(false);
    }
    let mut all_sent = true;
    for recipient in &recipients {
        if !send_email_alert(config, std::slice::from_ref(recipient), subject, body).await {
            all_sent = false;
        }
    }
    Ok(all_sent)
}

/// Downgrade dunning orgs past `grace_until` to free/3. Also backfills
/// a deadline for pre-Phase-3 dunning rows with `grace_until IS NULL`
/// (no downgrade on first sweep). Returns the number of downgrades.
pub async fn downgrade_expired_grace(
    pool: &PgPool,
    config: &Config,
    now: DateTime<Utc>,
) -> Result<usize, sqlx::Error> {
    let rows = sqlx::query(
        "SELECT id, org_id, plan_tier, grace_until FROM org_billing \
         WHERE status IN ('past_due', 'incomplete', 'unpaid') AND plan_tier IS NOT NULL AND plan_tier <> 'free'",
    )
    .fetch_all(pool)
    .await?;
    let mut downgraded = 0usize;
    let mut backfilled = 0usize;
    for row in &rows {
        let id: i32 = row.get("id");
        let org_id: i32 = row.get("org_id");
        let plan_tier: String = row.get("plan_tier");
        let grace_until: Option<DateTime<Utc>> = row.get("grace_until");
        if let Some(grace_until) = grace_until {
            if grace_until > now {
                continue;
            }
        } else {
            // First sweep for a pre-Phase-3 row: backfill the deadline
            // only, never downgrade yet.
            let deadline = now + Duration::days(config.stripe_grace_days);
            if let Err(err) = sqlx::query("UPDATE org_billing SET grace_until = $2 WHERE id = $1")
                .bind(id)
                .bind(deadline)
                .execute(pool)
                .await
            {
                warn!(%err, org_id, "billing grace backfill failed");
                continue;
            }
            backfilled += 1;
            continue;
        }
        let mut tx = match pool.begin().await {
            Ok(tx) => tx,
            Err(err) => {
                warn!(%err, org_id, "billing grace downgrade failed");
                continue;
            }
        };
        // Row-lock the org, like Python's `with_for_update()`.
        let locked = sqlx::query("SELECT id FROM organizations WHERE id = $1 FOR UPDATE")
            .bind(org_id)
            .fetch_optional(&mut *tx)
            .await;
        match locked {
            Ok(None) => {
                // Org is gone; drop the transaction.
            }
            Ok(Some(_)) => {
                let metadata_json = json!({ "plan_tier": plan_tier }).to_string();
                let outcome = async {
                    sqlx::query("UPDATE organizations SET plan = 'free', max_monitors = $2 WHERE id = $1")
                        .bind(org_id)
                        .bind(FREE_MAX_MONITORS)
                        .execute(&mut *tx)
                        .await?;
                    sqlx::query(
                        "UPDATE org_billing SET plan_tier = 'free', status = 'canceled', \
                         grace_until = NULL, grace_reminder_sent_at = NULL, \
                         trial_reminder_sent_at = NULL WHERE id = $1",
                    )
                    .bind(id)
                    .execute(&mut *tx)
                    .await?;
                    sqlx::query(
                        "INSERT INTO audit_logs \
                         (org_id, actor_user_id, action, resource_type, resource_id, metadata_json, ip_address) \
                         VALUES ($1, NULL, 'billing.grace_expired', 'org_billing', $2, $3, NULL)",
                    )
                    .bind(org_id)
                    .bind(org_id.to_string())
                    .bind(&metadata_json)
                    .execute(&mut *tx)
                    .await?;
                    tx.commit().await?;
                    Ok::<(), sqlx::Error>(())
                }
                .await;
                if let Err(err) = outcome {
                    warn!(%err, org_id, "billing grace downgrade failed");
                    continue;
                }
                downgraded += 1;
            }
            Err(err) => {
                warn!(%err, org_id, "billing grace downgrade failed");
            }
        }
    }
    if backfilled > 0 {
        info!(
            backfilled,
            "billing dunning: backfilled grace deadline for org(s)"
        );
    }
    Ok(downgraded)
}

/// One grace reminder per dunning org still inside grace.
pub async fn send_grace_reminders(
    pool: &PgPool,
    config: &Config,
    now: DateTime<Utc>,
) -> Result<usize, sqlx::Error> {
    let rows = sqlx::query(
        "SELECT id, org_id, plan_tier, grace_until FROM org_billing \
         WHERE status IN ('past_due', 'incomplete', 'unpaid') AND grace_until IS NOT NULL \
         AND grace_reminder_sent_at IS NULL AND plan_tier IS NOT NULL AND plan_tier <> 'free'",
    )
    .fetch_all(pool)
    .await?;
    let mut reminded = 0usize;
    for row in &rows {
        let id: i32 = row.get("id");
        let org_id: i32 = row.get("org_id");
        let plan_tier: String = row.get("plan_tier");
        let grace_until: DateTime<Utc> = row.get("grace_until");
        if grace_until <= now {
            continue;
        }
        let label = plan_label(&plan_tier);
        let deadline = grace_until.date_naive().to_string();
        let link = billing_link(config, "/dashboard/settings?billing=portal");
        let body = format!(
            "Your PulseGrid {label} payment failed. Your plan stays \
             active until {deadline}, then it downgrades to Free. \
             Update your payment method in Settings > Billing > Manage billing.{}",
            if link.is_empty() {
                String::new()
            } else {
                format!("\n\n{link}")
            }
        );
        let subject = format!("PulseGrid: payment failed — {label} access ends {deadline}");
        match send_reminder(pool, config, org_id, &subject, &body).await {
            Ok(true) => {
                if let Err(err) =
                    sqlx::query("UPDATE org_billing SET grace_reminder_sent_at = $2 WHERE id = $1")
                        .bind(id)
                        .bind(now)
                        .execute(pool)
                        .await
                {
                    warn!(%err, org_id, "grace reminder stamp failed");
                    continue;
                }
                reminded += 1;
            }
            Ok(false) => {}
            Err(err) => warn!(%err, org_id, "grace reminder failed"),
        }
    }
    Ok(reminded)
}

/// One trial-end reminder for trials ending within 72 hours.
pub async fn send_trial_end_reminders(
    pool: &PgPool,
    config: &Config,
    now: DateTime<Utc>,
) -> Result<usize, sqlx::Error> {
    let rows = sqlx::query(
        "SELECT id, org_id, plan_tier, trial_end FROM org_billing \
         WHERE status = 'trialing' AND trial_reminder_sent_at IS NULL AND trial_end IS NOT NULL",
    )
    .fetch_all(pool)
    .await?;
    let horizon = now + Duration::hours(72);
    let mut reminded = 0usize;
    for row in &rows {
        let id: i32 = row.get("id");
        let org_id: i32 = row.get("org_id");
        let plan_tier: Option<String> = row.get("plan_tier");
        let trial_end: DateTime<Utc> = row.get("trial_end");
        if !(now < trial_end && trial_end <= horizon) {
            continue;
        }
        let label = plan_label(plan_tier.as_deref().unwrap_or("free"));
        let end_date = trial_end.date_naive().to_string();
        let link = billing_link(config, "/dashboard/settings?billing=portal");
        let body = format!(
            "Your PulseGrid {label} trial ends on {end_date}. \
             Billing starts then unless you cancel in Settings > Billing.{}",
            if link.is_empty() {
                String::new()
            } else {
                format!("\n\n{link}")
            }
        );
        let subject = format!("PulseGrid: your {label} trial ends {end_date}");
        match send_reminder(pool, config, org_id, &subject, &body).await {
            Ok(true) => {
                if let Err(err) =
                    sqlx::query("UPDATE org_billing SET trial_reminder_sent_at = $2 WHERE id = $1")
                        .bind(id)
                        .bind(now)
                        .execute(pool)
                        .await
                {
                    warn!(%err, org_id, "trial reminder stamp failed");
                    continue;
                }
                reminded += 1;
            }
            Ok(false) => {}
            Err(err) => warn!(%err, org_id, "trial reminder failed"),
        }
    }
    Ok(reminded)
}

/// The full dunning pass in `run_cycle` order: downgrade expired grace,
/// then grace reminders, then trial-end reminders. `Ok(())` only when
/// all three steps complete, so the caller stamps the throttle only on
/// whole-sweep success.
pub async fn run_billing_dunning(
    pool: &PgPool,
    config: &Config,
    now: DateTime<Utc>,
) -> Result<(), sqlx::Error> {
    downgrade_expired_grace(pool, config, now).await?;
    send_grace_reminders(pool, config, now).await?;
    send_trial_end_reminders(pool, config, now).await?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn plan_label_falls_back_to_raw_tier() {
        assert_eq!(plan_label("free"), "Free");
        assert_eq!(plan_label("pro"), "Pro");
        assert_eq!(plan_label("enterprise"), "Enterprise");
        assert_eq!(plan_label("custom"), "custom");
    }

    #[test]
    fn billing_link_needs_a_base_url() {
        let config = Config {
            public_base_url: String::new(),
            ..Config::default()
        };
        assert_eq!(
            billing_link(&config, "/dashboard/settings?billing=portal"),
            ""
        );
        let config = Config {
            public_base_url: "https://app.example.com/".into(),
            ..Config::default()
        };
        assert_eq!(
            billing_link(&config, "/dashboard/settings?billing=portal"),
            "https://app.example.com/dashboard/settings?billing=portal"
        );
    }
}
