//! Migrated HTTP handlers, one module per surface.

pub mod action_items;
pub mod api_keys;
pub mod audit;
pub mod auth;
pub mod auth_common;
pub mod auth_me;
pub mod certificates;
pub mod deps;
pub mod external_dependencies;
pub mod health;
pub mod heartbeats;
pub mod incident_comments;
pub mod incident_recurrence;
pub mod incident_roles;
pub mod incident_templates;
pub mod incidents;
pub mod mfa;
pub mod monitor_dependencies;
pub mod monitor_groups;
pub mod monitor_revisions;
pub mod monitors;
pub mod oidc;
pub mod orgs;
pub mod runbooks;
pub mod services;
pub mod validation;
