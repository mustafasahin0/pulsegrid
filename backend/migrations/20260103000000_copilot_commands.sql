-- AI Copilot command bar (M2): persisted NL drafts.
--
-- Additive only. A draft is never executed on creation; confirm
-- re-validates it through the normal monitor path (SSRF, quota,
-- duplicate) inside one transaction that atomically claims the draft.
-- Drafts expire so abandoned LLM output cannot be confirmed later.
CREATE TABLE IF NOT EXISTS copilot_commands (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    org_id      INTEGER NOT NULL REFERENCES organizations(id) ON DELETE CASCADE,
    created_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    kind        VARCHAR(32) NOT NULL CHECK (kind IN ('monitor', 'search', 'navigate')),
    prompt      VARCHAR(1000) NOT NULL,
    draft       JSONB NOT NULL,
    status      VARCHAR(16) NOT NULL DEFAULT 'draft'
                CHECK (status IN ('draft', 'confirmed', 'discarded')),
    fallback    BOOLEAN NOT NULL DEFAULT FALSE,
    fallback_reason VARCHAR(255),
    hint        VARCHAR(1000),
    expires_at  TIMESTAMPTZ NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS copilot_commands_org_id_created_at_idx
    ON copilot_commands (org_id, created_at DESC);
CREATE INDEX IF NOT EXISTS copilot_commands_org_id_status_idx
    ON copilot_commands (org_id, status);
