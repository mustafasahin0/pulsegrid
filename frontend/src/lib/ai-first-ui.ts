import type { AiSettings } from "./types";

/**
 * Effective AI-first UI flag for an org: the per-org `ai_settings.ai_first_ui`
 * toggle OR the global operator kill switch (`AI_FIRST_UI_ENABLED`,
 * surfaced as `ai_first_ui_global`). Used for R0 deprecation hiding —
 * e.g. incident templates — so a missing/failed settings fetch fails
 * open (flag off) and the legacy UI stays visible.
 */
export function isAiFirstUiEnabled(
  settings: Pick<AiSettings, "ai_first_ui" | "ai_first_ui_global"> | null | undefined,
): boolean {
  return Boolean(settings?.ai_first_ui || settings?.ai_first_ui_global);
}
