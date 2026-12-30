-- Copilot monitor-dependency intents: widen the copilot_commands.kind
-- CHECK to the 30 values the dispatch recognizes, adding
-- create_monitor_dependency and delete_monitor_dependency.
-- Forward-only; reverting means recreating the constraint over the
-- 28-value set (dropping any rows of the new kinds first).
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
        'restore_monitor_revision',
        'create_oncall_schedule', 'update_oncall_schedule',
        'create_certificate', 'update_certificate', 'delete_certificate',
        'create_monitor_dependency', 'delete_monitor_dependency'
    ));
