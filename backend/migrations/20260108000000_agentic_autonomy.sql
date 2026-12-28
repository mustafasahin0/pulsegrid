-- Agentic autonomy core: full-automatic agent (supersedes D2 tiers).
-- Additive only, chained after 20260107000000_m6_ai_config.sql.
-- * ai_settings.autonomy frozen at 'full_auto' + CHECK; the API no longer
--   reads/writes it. Column retained (not dropped) so existing rows and
--   the frozen history stay valid; a future M8-style drop can remove it.
-- * agent_proposed_actions.execution_source distinguishes agent-executed
--   rows from legacy human decisions; decided_by_user_id stays NULL for
--   agent executions. Additive nullable-with-default column.
-- * copilot_commands.kind/status CHECKs widened for heartbeat/maintenance/
--   silence intents and the 'executed'/'failed' terminal statuses.
-- Revert: drop the CHECKs and execution_source, reset autonomy defaults by
-- hand (sqlx has no downgrade; this file is forward-only).

UPDATE public.ai_settings SET autonomy = 'full_auto';
ALTER TABLE public.ai_settings ALTER COLUMN autonomy SET DEFAULT 'full_auto';
ALTER TABLE public.ai_settings DROP CONSTRAINT IF EXISTS ai_settings_autonomy_check;
ALTER TABLE public.ai_settings ADD CONSTRAINT ai_settings_autonomy_check
    CHECK (autonomy = 'full_auto');

ALTER TABLE public.agent_proposed_actions
    ADD COLUMN IF NOT EXISTS execution_source VARCHAR(16) NOT NULL DEFAULT 'human';
ALTER TABLE public.agent_proposed_actions DROP CONSTRAINT IF EXISTS agent_proposed_actions_execution_source_check;
ALTER TABLE public.agent_proposed_actions ADD CONSTRAINT agent_proposed_actions_execution_source_check
    CHECK (execution_source IN ('human', 'agent'));

ALTER TABLE public.copilot_commands DROP CONSTRAINT IF EXISTS copilot_commands_kind_check;
ALTER TABLE public.copilot_commands ADD CONSTRAINT copilot_commands_kind_check
    CHECK (kind IN ('monitor', 'heartbeat', 'maintenance', 'silence', 'search', 'navigate'));
ALTER TABLE public.copilot_commands DROP CONSTRAINT IF EXISTS copilot_commands_status_check;
ALTER TABLE public.copilot_commands ADD CONSTRAINT copilot_commands_status_check
    CHECK (status IN ('draft', 'confirmed', 'discarded', 'executed', 'failed'));
