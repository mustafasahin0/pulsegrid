//! Demo tenant seed — port of `last-python-state:backend/app/seed.py`.
//!
//! Runs at startup when `SEED_DEMO_DATA` is set and the database has no
//! organizations yet. Creates organization `acme-cloud` (plan: pro), user
//! `demo@pulsegrid.io`, three monitors, ~8h of synthetic check history
//! and one resolved incident with timeline updates. Deterministic
//! (fixed PRNG seed) and idempotent: safe to call on every startup.
//!
//! Never seeds in production-like environments: the demo tenant is a
//! known owner login. Failures propagate to the caller (`main.rs`),
//! which logs and keeps serving — seeding must never block startup.

use chrono::{DateTime, Duration, SubsecRound, Utc};
use sqlx::{PgPool, Postgres, Transaction};

use crate::config::Config;
use crate::core::security::hash_password;

pub const DEMO_EMAIL: &str = "demo@pulsegrid.io";
pub const DEMO_PASSWORD: &str = "demo1234";

const CHECKS_PER_MONITOR: i64 = 96; // 8 hours at 5-minute resolution
const STEP_MINUTES: i64 = 5;
const PRNG_SEED: u64 = 42;

#[derive(Debug, thiserror::Error)]
pub enum SeedError {
    #[error("demo seed password hashing failed: {0}")]
    Hash(#[from] bcrypt::BcryptError),
    #[error(transparent)]
    Sqlx(#[from] sqlx::Error),
}

/// One demo monitor specification, mirroring the Python seed's table.
struct DemoMonitor {
    name: &'static str,
    url: &'static str,
    method: &'static str,
    interval_seconds: i32,
    timeout_ms: i32,
    expected_status: i32,
    keyword: Option<&'static str>,
    base_latency: i32,
}

const DEMO_MONITORS: &[DemoMonitor] = &[
    DemoMonitor {
        name: "Acme Website",
        url: "https://acme.example.com",
        method: "GET",
        interval_seconds: 60,
        timeout_ms: 10000,
        expected_status: 200,
        keyword: None,
        base_latency: 120,
    },
    DemoMonitor {
        name: "Acme API Health",
        url: "https://api.acme.example.com/healthz",
        method: "GET",
        interval_seconds: 30,
        timeout_ms: 5000,
        expected_status: 200,
        keyword: Some("ok"),
        base_latency: 60,
    },
    DemoMonitor {
        name: "Acme Docs",
        url: "https://docs.acme.example.com",
        method: "GET",
        interval_seconds: 300,
        timeout_ms: 15000,
        expected_status: 200,
        keyword: None,
        base_latency: 200,
    },
];

/// Monitor #2 (`Acme API Health`) gets an outage window near the end of
/// history: steps 80–89 inclusive.
const OUTAGE_MONITOR_INDEX: usize = 1;
const OUTAGE_START_STEP: i64 = 80;
const OUTAGE_END_STEP: i64 = 89;

/// Timeline updates for the outage incident, mirroring the Python seed.
/// Each tuple is `(message, status)`.
const OUTAGE_UPDATES: &[(&str, &str)] = &[
    (
        "Automated check detected DOWN: expected status 200, got 503",
        "investigating",
    ),
    (
        "Root cause identified: upstream provider incident. Engineers engaged.",
        "identified",
    ),
    (
        "Provider recovered; watching for stable checks before resolving.",
        "monitoring",
    ),
    ("Monitor recovered; incident auto-resolved.", "resolved"),
];

/// xorshift64* PRNG with a fixed seed — deterministic replacement for
/// Python's `random.Random(42)`; no system randomness, no extra crate.
/// Gaussian draws use the Box-Muller transform.
struct XorShift64Star {
    state: u64,
    spare: Option<f64>,
}

impl XorShift64Star {
    fn new(seed: u64) -> Self {
        // xorshift state must be non-zero.
        Self {
            state: if seed == 0 {
                0x9E37_79B9_7F4A_7C15
            } else {
                seed
            },
            spare: None,
        }
    }

    fn next_u64(&mut self) -> u64 {
        let mut x = self.state;
        x ^= x >> 12;
        x ^= x << 25;
        x ^= x >> 27;
        self.state = x;
        x.wrapping_mul(0x2545_F491_4F6C_DD1D)
    }

    fn next_f64(&mut self) -> f64 {
        // 53 random bits scaled into [0, 1).
        (self.next_u64() >> 11) as f64 / (1u64 << 53) as f64
    }

    fn gauss(&mut self, mean: f64, std_dev: f64) -> f64 {
        if let Some(spare) = self.spare.take() {
            return mean + std_dev * spare;
        }
        let u1 = self.next_f64().max(f64::MIN_POSITIVE); // guard log(0)
        let u2 = self.next_f64();
        let radius = (-2.0 * u1.ln()).sqrt();
        let theta = 2.0 * std::f64::consts::TAU * u2;
        self.spare = Some(radius * theta.sin());
        mean + std_dev * (radius * theta.cos())
    }
}

/// Seed the demo tenant if the database has no organizations.
///
/// Returns `Ok(true)` when seeding happened, `Ok(false)` when skipped
/// (production-like environment, flag off, or organizations already
/// present). On error the transaction is rolled back and the error
/// propagates; the caller decides whether startup may continue.
pub async fn seed_demo_data(pool: &PgPool, config: &Config) -> Result<bool, SeedError> {
    if config.is_production_like() {
        tracing::warn!("demo seeding skipped in production-like environment");
        return Ok(false);
    }
    if !config.seed_demo_data {
        return Ok(false);
    }
    let org_count: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM organizations")
        .fetch_one(pool)
        .await?;
    if org_count > 0 {
        tracing::debug!("demo seeding skipped: organizations already exist");
        return Ok(false);
    }

    let hashed_password = hash_password(DEMO_PASSWORD)?;
    let mut tx = pool.begin().await?;
    let org_id = insert_org(&mut tx).await?;
    let user_id = insert_user(&mut tx, &hashed_password).await?;
    sqlx::query("INSERT INTO memberships (user_id, org_id, role) VALUES ($1, $2, 'owner')")
        .bind(user_id)
        .bind(org_id)
        .execute(&mut *tx)
        .await?;

    let mut rng = XorShift64Star::new(PRNG_SEED);
    let now = Utc::now().trunc_subsecs(0);
    for (index, spec) in DEMO_MONITORS.iter().enumerate() {
        seed_monitor(&mut tx, &mut rng, org_id, index, spec, now).await?;
    }
    tx.commit().await?;
    // Never log the demo password (the Python seed did; do not repeat it).
    tracing::info!("Seeded demo tenant 'acme-cloud' (login: {DEMO_EMAIL})");
    Ok(true)
}

async fn insert_org(tx: &mut Transaction<'_, Postgres>) -> Result<i32, sqlx::Error> {
    sqlx::query_scalar(
        "INSERT INTO organizations (name, slug, plan, max_monitors) \
         VALUES ('Acme Cloud', 'acme-cloud', 'pro', 25) RETURNING id",
    )
    .fetch_one(&mut **tx)
    .await
}

async fn insert_user(
    tx: &mut Transaction<'_, Postgres>,
    hashed_password: &str,
) -> Result<i32, sqlx::Error> {
    sqlx::query_scalar(
        "INSERT INTO users (email, hashed_password, full_name) VALUES ($1, $2, $3) RETURNING id",
    )
    .bind(DEMO_EMAIL)
    .bind(hashed_password)
    .bind("Demo User")
    .fetch_one(&mut **tx)
    .await
}

async fn seed_monitor(
    tx: &mut Transaction<'_, Postgres>,
    rng: &mut XorShift64Star,
    org_id: i32,
    index: usize,
    spec: &DemoMonitor,
    now: DateTime<Utc>,
) -> Result<(), sqlx::Error> {
    let monitor_id: i32 = sqlx::query_scalar(
        "INSERT INTO monitors \
         (org_id, name, url, method, interval_seconds, timeout_ms, expected_status, keyword, is_active) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, true) RETURNING id",
    )
    .bind(org_id)
    .bind(spec.name)
    .bind(spec.url)
    .bind(spec.method)
    .bind(spec.interval_seconds)
    .bind(spec.timeout_ms)
    .bind(spec.expected_status)
    .bind(spec.keyword)
    .fetch_one(&mut **tx)
    .await?;

    let in_outage = index == OUTAGE_MONITOR_INDEX;
    let mut last_status = "up";
    let mut last_latency: i32 = spec.base_latency;
    let mut last_checked: DateTime<Utc> = now;
    for step in 0..CHECKS_PER_MONITOR {
        let checked_at = now - Duration::minutes(STEP_MINUTES * (CHECKS_PER_MONITOR - 1 - step));
        let is_down = in_outage && (OUTAGE_START_STEP..=OUTAGE_END_STEP).contains(&step);
        if is_down {
            last_status = "down";
            insert_check_result(
                tx,
                monitor_id,
                "down",
                None,
                Some(503),
                Some("Expected status 200, got 503"),
                checked_at,
            )
            .await?;
        } else {
            last_status = "up";
            last_latency = (rng.gauss(spec.base_latency as f64, 30.0).trunc() as i32).max(20);
            insert_check_result(
                tx,
                monitor_id,
                "up",
                Some(last_latency),
                Some(200),
                None,
                checked_at,
            )
            .await?;
            last_checked = checked_at;
        }
    }

    sqlx::query(
        "UPDATE monitors SET last_status = $1, last_latency_ms = $2, last_checked_at = $3 \
         WHERE id = $4",
    )
    .bind(last_status)
    .bind(last_latency)
    .bind(last_checked)
    .bind(monitor_id)
    .execute(&mut **tx)
    .await?;

    if in_outage {
        let started_at =
            now - Duration::minutes(STEP_MINUTES * (CHECKS_PER_MONITOR - 1 - OUTAGE_START_STEP));
        let resolved_at = now
            - Duration::minutes(STEP_MINUTES * (CHECKS_PER_MONITOR - 1 - OUTAGE_END_STEP))
            + Duration::minutes(STEP_MINUTES);
        seed_outage_incident(tx, org_id, monitor_id, spec.name, started_at, resolved_at).await?;
    }
    Ok(())
}

async fn insert_check_result(
    tx: &mut Transaction<'_, Postgres>,
    monitor_id: i32,
    status: &str,
    latency_ms: Option<i32>,
    status_code: Option<i32>,
    error_message: Option<&str>,
    checked_at: DateTime<Utc>,
) -> Result<(), sqlx::Error> {
    sqlx::query(
        "INSERT INTO check_results \
         (monitor_id, status, latency_ms, status_code, error_message, checked_at) \
         VALUES ($1, $2, $3, $4, $5, $6)",
    )
    .bind(monitor_id)
    .bind(status)
    .bind(latency_ms)
    .bind(status_code)
    .bind(error_message)
    .bind(checked_at)
    .execute(&mut **tx)
    .await
    .map(|_| ())
}

async fn seed_outage_incident(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    monitor_id: i32,
    monitor_name: &str,
    started_at: DateTime<Utc>,
    resolved_at: DateTime<Utc>,
) -> Result<(), sqlx::Error> {
    let incident_id: i32 = sqlx::query_scalar(
        "INSERT INTO incidents \
         (org_id, monitor_id, title, severity, status, started_at, resolved_at) \
         VALUES ($1, $2, $3, 'major', 'resolved', $4, $5) RETURNING id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(format!("{monitor_name} is down"))
    .bind(started_at)
    .bind(resolved_at)
    .fetch_one(&mut **tx)
    .await?;
    for (message, status) in OUTAGE_UPDATES {
        sqlx::query(
            "INSERT INTO incident_updates (incident_id, message, status) VALUES ($1, $2, $3)",
        )
        .bind(incident_id)
        .bind(message)
        .bind(status)
        .execute(&mut **tx)
        .await?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::XorShift64Star;

    #[test]
    fn prng_is_deterministic_for_seed_42() {
        let mut first = XorShift64Star::new(42);
        let mut second = XorShift64Star::new(42);
        for _ in 0..32 {
            assert_eq!(first.gauss(120.0, 30.0), second.gauss(120.0, 30.0));
        }
    }

    #[test]
    fn prng_uniform_draws_stay_in_unit_interval() {
        let mut rng = XorShift64Star::new(42);
        for _ in 0..1_000 {
            let draw = rng.next_f64();
            assert!((0.0..1.0).contains(&draw), "draw {draw} out of range");
        }
    }

    #[test]
    fn prng_gauss_stays_near_base_latency() {
        let mut rng = XorShift64Star::new(42);
        let draws: Vec<f64> = (0..200).map(|_| rng.gauss(120.0, 30.0)).collect();
        let mean = draws.iter().sum::<f64>() / draws.len() as f64;
        assert!(
            (100.0..140.0).contains(&mean),
            "gaussian mean {mean} drifted from base 120"
        );
        assert!(draws.iter().all(|v| v.is_finite()));
    }
}
