//! Notification routing rule matching (V9.3, issue #129), ported from
//! `backend/app/core/routing.py`.
//!
//! One source of truth for *"would this rule fire for this candidate
//! alert?"*, shared by the route simulator (`app.api.v1.routing_rules`)
//! and the real dispatch path (`app.worker.dispatch_alerts`): a rule
//! fires when it is active *and* every filter that is **set** is
//! satisfied — a NULL `match_severity` covers any severity, a NULL
//! `match_tag` covers any tag set (a set `match_tag` must be one of the
//! payload's tags). Rules fire in `priority` ascending order, ties
//! broken on `id`.

/// The fields of a routing rule that decide whether it fires.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct RuleMatchInput<'a> {
    pub is_active: bool,
    pub match_severity: Option<&'a str>,
    pub match_tag: Option<&'a str>,
}

/// Would *rule* fire for a candidate payload of this severity and tags?
///
/// Every filter that is *set* must be satisfied; an unset filter matches
/// anything, so a rule with neither set is the catch-all. Inactive rules
/// never match.
pub fn rule_matches(rule: &RuleMatchInput<'_>, severity: Option<&str>, tags: &[String]) -> bool {
    if !rule.is_active {
        return false;
    }
    if let Some(want) = rule.match_severity {
        if want != severity.unwrap_or("") {
            return false;
        }
    }
    if let Some(tag) = rule.match_tag {
        if !tags.iter().any(|t| t == tag) {
            return false;
        }
    }
    true
}

/// The subset of *rules* that fire for this candidate, in fire order.
///
/// The caller must fetch *rules* already ordered by `(priority, id)`
/// ascending — see `fetch_org_rules` in the routing-rules API module —
/// which preserves fire order through this filter.
pub fn rules_firing<'a>(
    rules: &[&'a RuleMatchInput<'a>],
    severity: Option<&str>,
    tags: &[String],
) -> Vec<&'a RuleMatchInput<'a>> {
    rules
        .iter()
        .copied()
        .filter(|rule| rule_matches(rule, severity, tags))
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rule<'a>(
        is_active: bool,
        severity: Option<&'a str>,
        tag: Option<&'a str>,
    ) -> RuleMatchInput<'a> {
        RuleMatchInput {
            is_active,
            match_severity: severity,
            match_tag: tag,
        }
    }

    #[test]
    fn inactive_never_matches() {
        let r = rule(false, None, None);
        assert!(!rule_matches(&r, Some("critical"), &[]));
    }

    #[test]
    fn unset_filters_match_anything() {
        let r = rule(true, None, None);
        assert!(rule_matches(&r, Some("minor"), &["a".to_string()]));
        assert!(rule_matches(&r, None, &[]));
    }

    #[test]
    fn severity_must_match_when_set() {
        let r = rule(true, Some("critical"), None);
        assert!(rule_matches(&r, Some("critical"), &[]));
        assert!(!rule_matches(&r, Some("minor"), &[]));
        assert!(!rule_matches(&r, None, &[]));
    }

    #[test]
    fn tag_must_be_present_when_set() {
        let r = rule(true, None, Some("payments"));
        assert!(rule_matches(
            &r,
            None,
            &["x".to_string(), "payments".to_string()]
        ));
        assert!(!rule_matches(&r, None, &["x".to_string()]));
        assert!(!rule_matches(&r, None, &[]));
    }

    #[test]
    fn both_filters_must_be_satisfied() {
        let r = rule(true, Some("major"), Some("db"));
        assert!(rule_matches(&r, Some("major"), &["db".to_string()]));
        assert!(!rule_matches(&r, Some("critical"), &["db".to_string()]));
        assert!(!rule_matches(&r, Some("major"), &[]));
    }

    #[test]
    fn rules_firing_preserves_order_and_excludes_non_firing() {
        let rules = [
            rule(true, None, None),
            rule(false, None, None),
            rule(true, Some("minor"), None),
            rule(true, Some("critical"), None),
        ];
        let refs: Vec<&RuleMatchInput> = rules.iter().collect();
        let firing = rules_firing(&refs, Some("critical"), &[]);
        assert_eq!(firing.len(), 2);
        assert!(firing[0].match_severity.is_none());
        assert_eq!(firing[1].match_severity, Some("critical"));
    }
}
