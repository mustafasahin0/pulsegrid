//! Drain of agent-queued remediation fire intents.
//!
//! The triage executor (`run_remediation_action`) only inserts a
//! `remediation_fire_intents` row inside the triage transaction; this
//! sweep fires it post-commit through `core::remediation::apply_action`
//! so cooldown, the pending-reservation index, and SSRF per-hop
//! pinning behave exactly as for the event-driven engine. Claims use
//! `FOR UPDATE SKIP LOCKED` and a stale-claim reset, so a crash
//! mid-fire re-queues the intent (bounded by the same duplicate
//! semantics the event engine accepts via the partial unique index).
//!
//! `ai_settings.enabled` is re-checked per intent — the single kill
//! switch at the fire gate. A disabled org parks intents `skipped`
//! with an id-only audit row; no HTTP call is made. The manual
//! event-driven engine is unaffected.

use serde_json::json;
use sqlx::PgPool;
use tracing::{info, warn};

use crate::config::Config;
use crate::core::agent_triage::load_ai_settings;
use crate::core::audit::record_audit;
use crate::core::remediation::{apply_action, load_org_action_data, validate_action_executable};
use crate::error::ApiError;

const BATCH_LIMIT: i64 = 20;
const STALE_CLAIM_SECONDS: i64 = 180;

/// Drain up to `BATCH_LIMIT` pending fire intents. Best-effort per
/// intent: one failure never aborts the batch or the sweep.
pub async fn drain_remediation_fire_intents(pool: &PgPool, config: &Config) {
    if sqlx::query(
        "UPDATE remediation_fire_intents SET status = 'pending', claimed_at = NULL \
         WHERE status = 'claimed' AND claimed_at < now() - make_interval(secs => $1)",
    )
    .bind(STALE_CLAIM_SECONDS)
    .execute(pool)
    .await
    .is_err()
    {
        warn!("remediation intent stale-claim reset failed");
        return;
    }

    type IntentRow = (i32, i32, i32, i32, i32);
    let claimed: Vec<IntentRow> = match sqlx::query_as(
        "UPDATE remediation_fire_intents \
         SET status = 'claimed', claimed_at = now() \
         WHERE id IN (SELECT id FROM remediation_fire_intents \
                      WHERE status = 'pending' ORDER BY id LIMIT $1 \
                      FOR UPDATE SKIP LOCKED) \
         RETURNING id, org_id, action_id, incident_id, proposed_action_id",
    )
    .bind(BATCH_LIMIT)
    .fetch_all(pool)
    .await
    {
        Ok(rows) => rows,
        Err(err) => {
            warn!(%err, "remediation intent claim failed");
            return;
        }
    };

    for (intent_id, org_id, action_id, incident_id, proposed_action_id) in claimed {
        if let Err(err) = process_intent(
            pool,
            config,
            intent_id,
            org_id,
            action_id,
            incident_id,
            proposed_action_id,
        )
        .await
        {
            warn!(%err, intent_id, "remediation intent processing failed");
        }
    }
}

async fn ai_enabled(pool: &PgPool, org_id: i32) -> bool {
    let mut tx = match pool.begin().await {
        Ok(tx) => tx,
        Err(_) => return false,
    };
    let enabled = load_ai_settings(&mut tx, org_id)
        .await
        .map(|s| s.enabled)
        .unwrap_or(false);
    let _ = tx.commit().await;
    enabled
}

async fn mark_terminal(
    pool: &PgPool,
    intent_id: i32,
    status: &str,
    run_id: Option<i32>,
) -> Result<(), ApiError> {
    sqlx::query(
        "UPDATE remediation_fire_intents SET status = $2, run_id = $3, \
         completed_at = now() WHERE id = $1 AND status = 'claimed'",
    )
    .bind(intent_id)
    .bind(status)
    .bind(run_id)
    .execute(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(())
}

#[allow(clippy::too_many_arguments)]
async fn process_intent(
    pool: &PgPool,
    config: &Config,
    intent_id: i32,
    org_id: i32,
    action_id: i32,
    incident_id: i32,
    proposed_action_id: i32,
) -> Result<(), ApiError> {
    // Kill switch re-check: AI may have been disabled after the
    // proposal was claimed. No fire, id-only audit.
    if !ai_enabled(pool, org_id).await {
        mark_terminal(pool, intent_id, "skipped", None).await?;
        let _ = record_audit(
            pool,
            org_id,
            "remediation.agent_fire_skipped",
            "remediation_fire_intent",
            Some(&intent_id.to_string()),
            None,
            Some(&json!({
                "action_id": action_id,
                "incident_id": incident_id,
                "proposed_action_id": proposed_action_id,
            })),
            None,
        )
        .await;
        return Ok(());
    }

    // Re-validate the action: it may have been disabled or re-typed
    // between proposal and drain.
    let Some(data) = load_org_action_data(pool, org_id, action_id).await? else {
        mark_terminal(pool, intent_id, "failed", None).await?;
        return Ok(());
    };
    if validate_action_executable(&data).is_err() {
        mark_terminal(pool, intent_id, "failed", None).await?;
        return Ok(());
    }
    // Monitor-match re-check against the incident's current monitor.
    let incident_monitor: Option<Option<i32>> =
        sqlx::query_scalar("SELECT monitor_id FROM incidents WHERE id = $1 AND org_id = $2")
            .bind(incident_id)
            .bind(org_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    match incident_monitor {
        Some(current) if data.monitor_id.is_none() || data.monitor_id == current => {}
        _ => {
            mark_terminal(pool, intent_id, "skipped", None).await?;
            return Ok(());
        }
    }
    let monitor_name: Option<String> = match data.monitor_id {
        Some(mid) => sqlx::query_scalar::<sqlx::Postgres, String>(
            "SELECT name FROM monitors WHERE id = $1 AND org_id = $2",
        )
        .bind(mid)
        .bind(org_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?,
        None => None,
    };

    match apply_action(
        pool,
        &config.ssrf,
        &data,
        incident_id,
        monitor_name.as_deref(),
    )
    .await
    {
        Ok(run) => {
            // `skipped`/`failed` run outcomes are still `fired`
            // intents: the attempt happened and its outcome lives on
            // the run row.
            mark_terminal(pool, intent_id, "fired", Some(run.id)).await?;
            info!(
                "remediation fire intent #{intent_id} fired as run #{} (action #{action_id})",
                run.id
            );
        }
        Err(err) => {
            warn!(%err, intent_id, "remediation fire intent failed");
            let _ = mark_terminal(pool, intent_id, "failed", None).await;
        }
    }
    Ok(())
}
