# Browser service (Python, internal only)

Runs multi-step Chromium checks for `browser` monitors. Internal-network
only: no host port, no nginx route; the Rust check worker calls
`POST /v1/runs` synchronously with `X-Browser-Internal-Token`.

Extracted from `backend/app/browser_service/` in Phase 9a of the Rust
migration; `app/` carries exactly the dependency closure it imports
(`browser_service`, `core/{config,database,ssrf}`, `models`), so this
package builds standalone. The browser service stays Python in the
migration's final state (plan §10); the frozen duplicate under
`backend/` is removed in Phase 9b.

Schema is owned by `backend/migrations/` (sqlx) — this service only reads
and writes `browser_runs` rows against the migrated database.
