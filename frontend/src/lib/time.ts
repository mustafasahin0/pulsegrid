/**
 * Parse an API timestamp. The backend (SQLite) returns naive UTC datetimes
 * without an offset designator; those are UTC, not browser-local time.
 */
export function parseIso(iso: string): Date {
  return new Date(/(?:Z|[+-]\d{2}:?\d{2})$/.test(iso) ? iso : `${iso}Z`);
}