/**
 * Incident-comment mention helpers (pure, no React).
 *
 * Mention syntax mirrors the backend (`app.core.mentions`):
 * `@[Display Name]:<user_id>`. Rendering splits the body on this regex and
 * emits styled text spans — never raw HTML.
 */
export const MENTION_RE = /@\[([^\]\n]{1,120})\]:(\d+)/g;

export type CommentSegment =
  | { kind: "text"; text: string }
  | { kind: "mention"; name: string; userId: number; raw: string };

export function splitCommentBody(body: string): CommentSegment[] {
  const segments: CommentSegment[] = [];
  let lastIndex = 0;
  for (const match of body.matchAll(MENTION_RE)) {
    const index = match.index ?? 0;
    if (index > lastIndex) {
      segments.push({ kind: "text", text: body.slice(lastIndex, index) });
    }
    segments.push({
      kind: "mention",
      name: match[1],
      userId: Number(match[2]),
      raw: match[0],
    });
    lastIndex = index + match[0].length;
  }
  if (lastIndex < body.length) {
    segments.push({ kind: "text", text: body.slice(lastIndex) });
  }
  return segments;
}

/**
 * Picker trigger: the text after the last whitespace, when it starts with
 * `@`. Returns the query after `@` (may be empty) or null when inactive.
 */
export function mentionPickerQuery(text: string): string | null {
  const tail = text.slice(text.lastIndexOf(" ") + 1);
  return tail.startsWith("@") ? tail.slice(1) : null;
}
