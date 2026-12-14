# Security, Multi-Tenant Isolation & Secret Hygiene

Security and tenant isolation are P0 invariants in PulseGrid. Every feature, fix, and review must enforce these rules without exception.

## 1. Multi-Tenant Isolation & RBAC

- **Org scoping on every query**: Every read, update, delete, and background lookup of tenant-owned resources MUST filter by the authenticated user's `org_id` (no IDOR). Never look up a resource by primary key alone and assume ownership.
- **Role enforcement**: Enforce RBAC consistently on every endpoint:
  - Read-only `member` roles must never be allowed to call write/mutation endpoints (POST/PUT/PATCH/DELETE) unless explicitly designed for members.
  - Admin/owner-only actions (org settings, invites, API keys, billing/quotas, destructive operations) must require the appropriate elevated role.
- **Cross-tenant tests required**: Every new or modified tenant-scoped endpoint must have a test proving a user from Org B cannot read, mutate, or delete Org A's resource (expect `403` or `404`).

## 2. Authentication, Tokens & Secrets

- **Hash at rest**: Passwords, API keys, refresh tokens, invite tokens, and confirmation tokens must be hashed at rest — never store plaintext secrets in the database.
- **Show once**: Generated secrets (API keys, webhook secrets, share tokens) are returned only on creation/rotation and never echoed in subsequent list/get/patch responses.
- **Redaction everywhere**: Use `backend/app/core/redact.py` to mask credentials, auth headers, and secret URLs in:
  - Write/read API responses (and never clobber stored secrets when a masked placeholder is round-tripped in PATCH/config import).
  - Audit log metadata (`audit.py`).
  - Worker and application logs.
- **Access logs**: Never log raw tokens in URL paths; rely on `backend/app/core/accesslog.py` for token-path suppression.
- **Environment files**: Never commit `.env`, never read or print `.env` values in agent output, PRs, or comments. Keep `.env.example` in sync with every key read in `backend/app/core/config.py`.

## 3. Outbound Requests & SSRF

- All user-controlled outbound URLs/hosts (HTTP/TCP/DNS monitors, webhooks, alert channels, remediation actions, redirects) MUST pass through `backend/app/core/ssrf.py`.
- Re-validate on redirects and strip sensitive headers on cross-origin redirects.

## 4. Input/Output Safety

- **SQL**: Use SQLAlchemy parameterized queries only — never interpolate user input into raw SQL.
- **CSV exports**: Sanitize cell values through `backend/app/core/csv_sanitize.py` to prevent spreadsheet formula injection.
- **Frontend**: Use `frontend/src/lib/safe-url.ts` for any user-supplied URLs (logos, links, redirects). Never introduce `dangerouslySetInnerHTML` or store long-lived secrets in unsafe storage.
- **Nginx & HTTP headers**: Preserve security headers in `nginx/nginx.conf` and never expose internal services (`db`, `redis`, internal metrics) publicly without auth.
