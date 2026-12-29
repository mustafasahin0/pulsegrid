-- Copilot edit/delete intents: widen copilot_commands.kind to the six new
-- mutating intents (update/delete for monitors, heartbeats and maintenance
-- windows). Additive only, chained after
-- 20260108000000_agentic_autonomy.sql; no existing rows are affected because
-- the widened CHECK only adds values.
-- Revert: re-add the previous 6-value CHECK by hand (sqlx has no downgrade;
-- this file is forward-only).

ALTER TABLE public.copilot_commands DROP CONSTRAINT IF EXISTS copilot_commands_kind_check;
ALTER TABLE public.copilot_commands ADD CONSTRAINT copilot_commands_kind_check
    CHECK (kind IN (
        'monitor', 'heartbeat', 'maintenance', 'silence', 'search', 'navigate',
        'update_monitor', 'delete_monitor',
        'update_heartbeat', 'delete_heartbeat',
        'patch_maintenance', 'delete_maintenance'
    ));
