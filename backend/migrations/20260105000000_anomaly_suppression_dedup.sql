-- M4 follow-up: make anomaly-suppression proposal dedup race-safe.
-- maybe_propose_suppression checks for a pending proposal before inserting;
-- two concurrent evaluates could both pass the check. A partial unique
-- index on (org_id, monitor_id, rule_id) for pending
-- propose_anomaly_suppression rows makes the insert atomic: the proposer
-- uses ON CONFLICT DO NOTHING and rolls the companion investigation back
-- when no row is inserted.
CREATE UNIQUE INDEX IF NOT EXISTS agent_proposed_actions_pending_suppression_idx
    ON agent_proposed_actions (org_id, monitor_id, rule_id)
    WHERE action_type = 'propose_anomaly_suppression' AND status = 'pending';
