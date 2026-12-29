-- Copilot revision-restore intent: widen the copilot_commands.kind
-- CHECK to the 23 values the dispatch recognizes, adding
-- restore_monitor_revision. Forward-only; reverting means recreating
-- the constraint over the 22-value set (dropping any rows of the new
-- kind first).
ALTER TABLE public.copilot_commands DROP CONSTRAINT IF EXISTS copilot_commands_kind_check;
ALTER TABLE public.copilot_commands ADD CONSTRAINT copilot_commands_kind_check
    CHECK (kind IN (
        'monitor', 'heartbeat', 'maintenance', 'silence', 'search', 'navigate',
        'update_monitor', 'delete_monitor', 'update_heartbeat', 'delete_heartbeat',
        'patch_maintenance', 'delete_maintenance', 'create_runbook', 'create_slo',
        'create_sla_policy', 'post_incident_comment',
        'create_escalation_policy', 'update_escalation_policy',
        'create_routing_rule', 'update_routing_rule',
        'create_service', 'update_service',
        'restore_monitor_revision'
    ));
