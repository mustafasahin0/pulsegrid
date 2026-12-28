//! Ports of `backend/app/core/` helpers.

// Python `ValueError` parity: these ports signal bad input with
// `Result<_, ()>` by design (callers map it to 422 / fail-closed).
#[allow(clippy::result_unit_err)]
pub mod agent_signing;
pub mod agent_triage;
pub mod anomaly_explanation;
pub mod audit;
pub mod billing;
#[allow(clippy::result_unit_err)]
pub mod channel_secrets;
pub mod csv_sanitize;
pub mod database;
pub mod delivery;
pub mod drafting;
pub mod llm;
pub mod logging;
pub mod maintenance;
pub mod mentions;
pub mod migrations;
pub mod oidc;
pub mod ratelimit;
pub mod recurrence;
pub mod redact;
pub mod remediation;
pub mod reports;
pub mod retention;
pub mod routing;
pub mod security;
pub mod seed;
pub mod self_alerting;
pub mod ssrf;
pub mod stripe_client;
pub mod totp;
#[allow(clippy::result_unit_err)]
pub mod webpush;

/// Python `round(value, places)` semantics: round-half-to-even on the
/// decimal value, for float parity with the Python endpoints (SLO
/// error budgets, scorecards, anomaly stats).
pub fn round_py(value: f64, places: i32) -> f64 {
    let factor = 10f64.powi(places);
    (value * factor).round_ties_even() / factor
}

#[cfg(test)]
mod tests {
    use super::round_py;

    #[test]
    fn round_py_half_even() {
        assert_eq!(round_py(2.5, 0), 2.0);
        assert_eq!(round_py(3.5, 0), 4.0);
        assert_eq!(round_py(99.995, 2), 100.0);
        assert_eq!(round_py(99.994, 2), 99.99);
        assert_eq!(round_py(0.125, 2), 0.12);
        assert_eq!(round_py(0.375, 2), 0.38);
    }
}
