-- Copilot authoring intents: widen copilot_commands.kind with
-- create_runbook, create_slo, create_sla_policy, post_incident_comment
-- (16 kinds total). Additive only, chained after
-- 20260109000000_copilot_edit_delete_kinds.sql; no existing rows are
-- affected because the widened CHECK only adds values.
-- Revert: re-add the previous 12-value CHECK by hand (sqlx has no
-- downgrade; this file is forward-only).

ALTER TABLE public.copilot_commands DROP CONSTRAINT IF EXISTS copilot_commands_kind_check;
ALTER TABLE public.copilot_commands ADD CONSTRAINT copilot_commands_kind_check
    CHECK (kind IN (
        'monitor', 'heartbeat', 'maintenance', 'silence', 'search', 'navigate',
        'update_monitor', 'delete_monitor',
        'update_heartbeat', 'delete_heartbeat',
        'patch_maintenance', 'delete_maintenance',
        'create_runbook', 'create_slo', 'create_sla_policy', 'post_incident_comment'
    ));
