# Security, Multi-Tenant Isolation & Secret Hygiene

Security and tenant isolation are P0 invariants in PulseGrid. Every feature, fix, and review must enforce these rules without exception.

## 1. Multi-Tenant Isolation & RBAC

- **Org scoping on every query**: Every read, update, delete, and background lookup of tenant-owned resources MUST filter by the authenticated membership's `org_id` (the `CurrentMembership` extractor in `backend/src/api/deps.rs`; no IDOR). Never look up a resource by primary key alone and assume ownership.
- **Role enforcement**: Enforce RBAC consistently on every endpoint:
  - Read-only `member` roles must never be allowed to call write/mutation endpoints (POST/PUT/PATCH/DELETE) unless explicitly designed for members.
  - Admin/owner-only actions (org settings, AI settings/BYOK, invites, API keys, billing/quotas, destructive operations) must require the appropriate elevated role, typically `require_human` + `require_role(&["owner", "admin"])` (API-key principals get a synthetic role and must not mint keys or change org settings).
- **Cross-tenant tests required**: Every new or modified tenant-scoped endpoint must have a test proving a user from Org B cannot read, mutate, or delete Org A's resource (expect `403` or `404`).

## 2. Authentication, Tokens & Secrets

- **Hash at rest**: Passwords, API keys, refresh tokens, invite tokens, confirmation tokens, and BYOK LLM keys must be hashed at rest (`core::security::hash_token`, SHA-256 hex) — never store plaintext secrets in the database.
- **Show once**: Generated secrets (API keys, webhook secrets, share tokens) are returned only on creation/rotation and never echoed in subsequent list/get/patch responses. User-supplied secrets (BYOK keys) are accepted once, stored hashed, and never returned at all.
- **Redaction everywhere**: Use `backend/src/core/redact.rs` to mask credentials, auth headers, and secret URLs in:
  - Write/read API responses (and never clobber stored secrets when a masked placeholder is round-tripped in PATCH/config import).
  - Audit log metadata (`api::audit::record_audit`).
  - Worker and application logs (`core::logging`).
- **Access logs**: Never log raw tokens in URL paths; rely on `core::logging::is_credential_path` for token-path suppression.
- **Environment files**: Never commit `.env`, never read or print `.env` values in agent output, PRs, or comments. Keep `.env.example` in sync with every key read in `backend/src/config.rs`.

## 3. Outbound Requests & SSRF

- All user-controlled outbound URLs/hosts (HTTP/TCP/DNS monitors, webhooks, alert channels, remediation actions, LLM `base_url` overrides, redirects) MUST pass through `backend/src/core/ssrf.rs` (`validate_http_url` at save time, `pin_http_url` for dialing). LLM calls go through the SSRF-pinned fetch path in `backend/src/core/llm.rs` (bounded 64 KiB body, timeout floor, no redirects).
- Re-validate on redirects and strip sensitive headers on cross-origin redirects.

## 4. Input/Output Safety

- **SQL**: Use parameterized SQLx queries only — never interpolate user input into raw SQL.
- **CSV exports**: Sanitize cell values through `backend/src/core/csv_sanitize.rs` to prevent spreadsheet formula injection.
- **Frontend**: Use `frontend/src/lib/safe-url.ts` for any user-supplied URLs (logos, links, redirects). Never introduce `dangerouslySetInnerHTML` or store long-lived secrets in unsafe storage.
- **Nginx & HTTP headers**: Preserve security headers in `nginx/nginx.conf` and never expose internal services (`db`, `redis`, internal metrics) publicly without auth.
