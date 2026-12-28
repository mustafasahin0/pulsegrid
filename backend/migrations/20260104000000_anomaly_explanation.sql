-- AI anomaly explanation + suppression (M4): attach an evidence-scoped,
-- plain-language explanation to every raised anomaly event, and let the
-- suppression proposer reuse the agent_proposed_actions approval flow.
-- Additive only: new nullable columns on existing tables, new columns
-- on agent_investigations/agent_proposed_actions, and one index.
-- Chained after 20260103000000_copilot_commands.sql. The Rust server
-- runs no DDL at startup; apply with
-- `docker compose run --rm rust /app/pulsegrid-rust migrate` before
-- `up -d`. sqlx migrations have no downgrade() — revert by dropping
-- the added columns (they hold AI annotations, never monitoring data).

ALTER TABLE public.anomaly_events
    ADD COLUMN IF NOT EXISTS explanation TEXT,
    ADD COLUMN IF NOT EXISTS explanation_model VARCHAR(128),
    ADD COLUMN IF NOT EXISTS explanation_confidence INTEGER,
    ADD COLUMN IF NOT EXISTS explanation_source VARCHAR(16) NOT NULL DEFAULT 'deterministic'
        CHECK (explanation_source IN ('deterministic', 'llm')),
    ADD COLUMN IF NOT EXISTS explanation_evidence_hash VARCHAR(64),
    ADD COLUMN IF NOT EXISTS explanation_fallback_reason VARCHAR(255),
    ADD COLUMN IF NOT EXISTS explained_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS anomaly_events_org_monitor_detected_idx
    ON public.anomaly_events (org_id, monitor_id, detected_at DESC);

-- Suppression proposals are agent_proposed_actions rows whose parent
-- investigation has no incident. Make incident_id nullable and record
-- what the investigation is actually about instead: source_type
-- 'incident' (existing rows, default) or 'anomaly', with source_id the
-- monitor id for anomaly investigations.
ALTER TABLE public.agent_investigations
    ALTER COLUMN incident_id DROP NOT NULL,
    ADD COLUMN IF NOT EXISTS source_type VARCHAR(32) NOT NULL DEFAULT 'incident'
        CHECK (source_type IN ('incident', 'anomaly')),
    ADD COLUMN IF NOT EXISTS source_id INTEGER;

-- Denormalised target for suppression proposals so dedup and the
-- anomaly proposals list query stay plain org-scoped SQL (payload_json
-- remains the executor's source of truth).
ALTER TABLE public.agent_proposed_actions
    ADD COLUMN IF NOT EXISTS monitor_id INTEGER,
    ADD COLUMN IF NOT EXISTS rule_id INTEGER;

CREATE INDEX IF NOT EXISTS agent_proposed_actions_org_type_status_idx
    ON public.agent_proposed_actions (org_id, action_type, status);
