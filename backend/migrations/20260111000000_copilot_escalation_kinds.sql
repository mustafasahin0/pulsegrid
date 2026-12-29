-- Copilot escalation-policy intents: widen copilot_commands.kind with
-- create_escalation_policy and update_escalation_policy (18 kinds
-- total). Additive only, chained after
-- 20260110000000_copilot_authoring_kinds.sql; no existing rows are
-- affected because the widened CHECK only adds values. No
-- escalation-policy tables change.
-- Revert: re-add the previous 16-value CHECK by hand (sqlx has no
-- downgrade; this file is forward-only).

ALTER TABLE public.copilot_commands DROP CONSTRAINT IF EXISTS copilot_commands_kind_check;
ALTER TABLE public.copilot_commands ADD CONSTRAINT copilot_commands_kind_check
    CHECK (kind IN (
        'monitor', 'heartbeat', 'maintenance', 'silence', 'search', 'navigate',
        'update_monitor', 'delete_monitor',
        'update_heartbeat', 'delete_heartbeat',
        'patch_maintenance', 'delete_maintenance',
        'create_runbook', 'create_slo', 'create_sla_policy', 'post_incident_comment',
        'create_escalation_policy', 'update_escalation_policy'
    ));
