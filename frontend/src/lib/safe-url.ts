/**
 * Return `url` only when it is an absolute http(s) URL, else `undefined`.
 *
 * Service `repo_url` and external-dependency `status_url` values are
 * rendered as `<a href>` targets in the dashboard. The API validates them
 * on write (http(s) only, issue #81), but rows stored before that
 * validation may still carry javascript:/data: schemes or scheme-relative
 * values, so the dashboard re-checks defensively before rendering a link.
 * Whitespace and control characters fail the check because browsers strip
 * tabs/newlines inside URLs.
 */
export function safeHttpUrl(url: string | null | undefined): string | undefined {
  if (!url) return undefined;
  return /^https?:\/\/[^\s\x00-\x1f\x7f]+$/i.test(url) ? url : undefined;
}
