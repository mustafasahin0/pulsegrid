//! Port of `backend/app/core/retention.py`: effective-window resolution.
//!
//! Only the API-facing half is ported here — `WINDOWS` and
//! `resolve_effective_days`. The purge job (`purge_all`, `TABLE_SPECS`,
//! safety predicates) lives in the Python worker and stays Phase 7.
//!
//! Semantics mirror Python exactly: a stored per-org value wins when set,
//! otherwise the global `RETENTION_*_DAYS` default applies, and the
//! resolved value must sit inside the window bounds or resolution fails
//! closed with `"{field} must be between {min} and {max} days"`.

use crate::config::Config;

/// One retention window: `(settings-row field, global config field,
/// min days, max days)` — the single source of truth shared by config
/// validation, the PATCH schema bounds, and `resolve_effective_days`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Window {
    pub field: &'static str,
    pub min: i32,
    pub max: i32,
}

pub const WINDOWS: &[Window] = &[
    Window {
        field: "check_results_days",
        min: 30,
        max: 365,
    },
    Window {
        field: "synthetic_runs_days",
        min: 30,
        max: 365,
    },
    Window {
        field: "webhook_deliveries_days",
        min: 30,
        max: 365,
    },
    Window {
        field: "notification_deliveries_days",
        min: 30,
        max: 365,
    },
    Window {
        field: "subscriber_notifications_days",
        min: 30,
        max: 365,
    },
    Window {
        field: "anomaly_events_days",
        min: 30,
        max: 365,
    },
    Window {
        field: "audit_logs_days",
        min: 90,
        max: 1825,
    },
    Window {
        field: "report_runs_days",
        min: 30,
        max: 730,
    },
    Window {
        field: "inbound_events_days",
        min: 30,
        max: 365,
    },
    Window {
        field: "external_dependency_events_days",
        min: 30,
        max: 365,
    },
    Window {
        field: "remediation_runs_days",
        min: 30,
        max: 730,
    },
    Window {
        field: "agent_investigations_days",
        min: 30,
        max: 365,
    },
    Window {
        field: "monitor_revisions_days",
        min: 7,
        max: 365,
    },
];

/// Global `RETENTION_*_DAYS` defaults, read from the shared `Config`.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct RetentionGlobals {
    pub check_results_days: i32,
    pub synthetic_runs_days: i32,
    pub webhook_deliveries_days: i32,
    pub notification_deliveries_days: i32,
    pub subscriber_notifications_days: i32,
    pub anomaly_events_days: i32,
    pub audit_logs_days: i32,
    pub report_runs_days: i32,
    pub inbound_events_days: i32,
    pub external_dependency_events_days: i32,
    pub remediation_runs_days: i32,
    pub agent_investigations_days: i32,
    pub monitor_revisions_days: i32,
    /// Global-only window (no per-org column), kept for parity.
    pub browser_runs_days: i32,
}

impl RetentionGlobals {
    pub fn from_config(cfg: &Config) -> Self {
        Self {
            check_results_days: cfg.retention_check_results_days as i32,
            synthetic_runs_days: cfg.retention_synthetic_runs_days as i32,
            webhook_deliveries_days: cfg.retention_webhook_deliveries_days as i32,
            notification_deliveries_days: cfg.retention_notification_deliveries_days as i32,
            subscriber_notifications_days: cfg.retention_subscriber_notifications_days as i32,
            anomaly_events_days: cfg.retention_anomaly_events_days as i32,
            audit_logs_days: cfg.retention_audit_logs_days as i32,
            report_runs_days: cfg.retention_report_runs_days as i32,
            inbound_events_days: cfg.retention_inbound_events_days as i32,
            external_dependency_events_days: cfg.retention_external_dependency_events_days as i32,
            remediation_runs_days: cfg.retention_remediation_runs_days as i32,
            agent_investigations_days: cfg.retention_agent_investigations_days as i32,
            monitor_revisions_days: cfg.retention_monitor_revisions_days as i32,
            browser_runs_days: cfg.retention_browser_runs_days as i32,
        }
    }

    pub fn value_for(&self, field: &str) -> Option<i32> {
        Some(match field {
            "check_results_days" => self.check_results_days,
            "synthetic_runs_days" => self.synthetic_runs_days,
            "webhook_deliveries_days" => self.webhook_deliveries_days,
            "notification_deliveries_days" => self.notification_deliveries_days,
            "subscriber_notifications_days" => self.subscriber_notifications_days,
            "anomaly_events_days" => self.anomaly_events_days,
            "audit_logs_days" => self.audit_logs_days,
            "report_runs_days" => self.report_runs_days,
            "inbound_events_days" => self.inbound_events_days,
            "external_dependency_events_days" => self.external_dependency_events_days,
            "remediation_runs_days" => self.remediation_runs_days,
            "agent_investigations_days" => self.agent_investigations_days,
            "monitor_revisions_days" => self.monitor_revisions_days,
            _ => return None,
        })
    }
}

/// Per-org stored `OrgRetentionSettings` window columns (NULL = unset).
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub struct StoredRetention {
    pub check_results_days: Option<i32>,
    pub synthetic_runs_days: Option<i32>,
    pub webhook_deliveries_days: Option<i32>,
    pub notification_deliveries_days: Option<i32>,
    pub subscriber_notifications_days: Option<i32>,
    pub anomaly_events_days: Option<i32>,
    pub audit_logs_days: Option<i32>,
    pub report_runs_days: Option<i32>,
    pub inbound_events_days: Option<i32>,
    pub external_dependency_events_days: Option<i32>,
    pub remediation_runs_days: Option<i32>,
    pub agent_investigations_days: Option<i32>,
    pub monitor_revisions_days: Option<i32>,
}

impl StoredRetention {
    pub fn value_for(&self, field: &str) -> Option<i32> {
        match field {
            "check_results_days" => self.check_results_days,
            "synthetic_runs_days" => self.synthetic_runs_days,
            "webhook_deliveries_days" => self.webhook_deliveries_days,
            "notification_deliveries_days" => self.notification_deliveries_days,
            "subscriber_notifications_days" => self.subscriber_notifications_days,
            "anomaly_events_days" => self.anomaly_events_days,
            "audit_logs_days" => self.audit_logs_days,
            "report_runs_days" => self.report_runs_days,
            "inbound_events_days" => self.inbound_events_days,
            "external_dependency_events_days" => self.external_dependency_events_days,
            "remediation_runs_days" => self.remediation_runs_days,
            "agent_investigations_days" => self.agent_investigations_days,
            "monitor_revisions_days" => self.monitor_revisions_days,
            _ => None,
        }
    }
}

fn bound_error(field: &str, min: i32, max: i32) -> String {
    format!("{field} must be between {min} and {max} days")
}

/// Validate one candidate value against its window (Python `_effective_days_for_field`
/// bounds check, without the stored/global fallback).
pub fn validate_window_value(field: &str, value: i32) -> Result<(), String> {
    let window = WINDOWS
        .iter()
        .find(|w| w.field == field)
        .ok_or_else(|| format!("unknown retention field '{field}'"))?;
    if (window.min..=window.max).contains(&value) {
        Ok(())
    } else {
        Err(bound_error(field, window.min, window.max))
    }
}

/// Stored value when set, else the global default — validated, in
/// `WINDOWS` order. Errors on an out-of-bounds stored (or global) value so
/// callers fail closed rather than purging on a corrupt window.
pub fn resolve_effective_days(
    stored: Option<&StoredRetention>,
    globals: &RetentionGlobals,
) -> Result<Vec<(&'static str, i32)>, String> {
    let mut out = Vec::with_capacity(WINDOWS.len());
    for window in WINDOWS {
        let value = stored
            .and_then(|s| s.value_for(window.field))
            .or_else(|| globals.value_for(window.field))
            .ok_or_else(|| bound_error(window.field, window.min, window.max))?;
        if !(window.min..=window.max).contains(&value) {
            return Err(bound_error(window.field, window.min, window.max));
        }
        out.push((window.field, value));
    }
    Ok(out)
}

#[cfg(test)]
mod tests {
    use super::*;

    fn defaults() -> RetentionGlobals {
        RetentionGlobals::from_config(&Config::default())
    }

    #[test]
    fn defaults_match_python() {
        let g = defaults();
        assert_eq!(g.check_results_days, 90);
        assert_eq!(g.synthetic_runs_days, 90);
        assert_eq!(g.webhook_deliveries_days, 90);
        assert_eq!(g.notification_deliveries_days, 90);
        assert_eq!(g.subscriber_notifications_days, 90);
        assert_eq!(g.anomaly_events_days, 90);
        assert_eq!(g.audit_logs_days, 365);
        assert_eq!(g.report_runs_days, 180);
        assert_eq!(g.inbound_events_days, 90);
        assert_eq!(g.external_dependency_events_days, 90);
        assert_eq!(g.remediation_runs_days, 180);
        assert_eq!(g.agent_investigations_days, 90);
        assert_eq!(g.monitor_revisions_days, 90);
        assert_eq!(g.browser_runs_days, 30);
    }

    #[test]
    fn stored_wins_over_global_and_order_is_windows() {
        let stored = StoredRetention {
            audit_logs_days: Some(500),
            monitor_revisions_days: Some(7),
            ..Default::default()
        };
        let resolved = resolve_effective_days(Some(&stored), &defaults()).unwrap();
        assert_eq!(resolved.len(), 13);
        assert_eq!(resolved[0], ("check_results_days", 90));
        assert_eq!(resolved[6], ("audit_logs_days", 500));
        assert_eq!(resolved[12], ("monitor_revisions_days", 7));
    }

    #[test]
    fn out_of_bounds_stored_fails_closed() {
        let stored = StoredRetention {
            audit_logs_days: Some(89),
            ..Default::default()
        };
        let err = resolve_effective_days(Some(&stored), &defaults()).unwrap_err();
        assert_eq!(err, "audit_logs_days must be between 90 and 1825 days");
    }

    #[test]
    fn none_stored_uses_globals() {
        let resolved = resolve_effective_days(None, &defaults()).unwrap();
        assert_eq!(resolved[6], ("audit_logs_days", 365));
        assert_eq!(resolved[7], ("report_runs_days", 180));
    }

    #[test]
    fn validate_window_value_bounds() {
        assert!(validate_window_value("monitor_revisions_days", 7).is_ok());
        assert!(validate_window_value("monitor_revisions_days", 6).is_err());
        assert!(validate_window_value("audit_logs_days", 1825).is_ok());
        assert!(validate_window_value("audit_logs_days", 1826).is_err());
    }
}
