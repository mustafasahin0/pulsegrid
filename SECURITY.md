# PulseGrid Security Policy

## Supported Versions

| Version | Supported |
|---|---|
| `main` (v2.x) | ✅ |
| `< v2.0` | ❌ |

## Reporting a Vulnerability

**Please do not report security vulnerabilities through public GitHub issues.**

Report privately via GitHub Security Advisories:
**[Report a vulnerability](https://github.com/mustafasahin0/pulsegrid/security/advisories/new)**

Please include:

- A description of the vulnerability and its impact
- Reproduction steps or a proof of concept
- Affected versions / components
- A suggested fix or mitigation, if you have one

We aim to acknowledge reports within 72 hours and will coordinate the fix
and disclosure timeline with the reporter. Credit is given unless you prefer
to remain anonymous.

## Security Model

### Authentication & sessions

- JWT **access tokens** (30 min) and **refresh tokens** (7 days), signed
  HS256 with `SECRET_KEY`.
- Passwords are hashed with **bcrypt**; plaintext passwords are never stored
  or logged.
- `SECRET_KEY` and `POSTGRES_PASSWORD` must be changed from their defaults
  in `.env` before any real deployment (see `.env.example`).

### Multi-tenancy & RBAC

- Every row is scoped by `org_id`; all queries filter by the caller's
  organization, so tenants cannot read or mutate each other's data.
- Roles: `owner` > `admin` > `member`. Mutating endpoints (monitors,
  incidents, webhooks, API keys, alert channels) require `owner`/`admin`
  via the `WriterRole` dependency. Inviting members and accepting invites
  with elevated roles is restricted to `owner`/`admin`.

### API keys

- Keys are generated with a `pg_live_` prefix; only the **SHA-256 hash** is
  stored server-side.
- The raw key is returned **exactly once** at creation. The stored prefix is
  a non-secret display hint only.
- Accepted via the `X-API-Key` header alongside JWT Bearer auth on all
  `/api/v1/*` endpoints.
- A key is a **dedicated principal, never a human user** (issue #64): its
  org comes from the key itself and it resolves to a transient synthetic
  membership — never to a membership row — so keys keep working when members
  are removed, and removing the org's first member cannot silently rebind a
  key to a different person. Audit rows written under a key carry
  `actor_user_id=None`.
- Keys carry **explicit scopes**: `read` (the default for a new key) and
  `write` (which implies `read`). A `read`-scoped key may use safe methods
  only (`GET`, `HEAD`, `OPTIONS`); every other method requires `write` and
  otherwise returns **403**. The synthetic RBAC role mirrors the scopes —
  `write` is admin-equivalent for `WriterRole` gates, otherwise `member` —
  so a key is never owner-equivalent. Stored scopes are normalized
  defensively on every read: unknown values are dropped, `write` implies
  `read`, and a corrupt or empty value fails closed to read-only.
- Credential- and team-administration surfaces (API-key CRUD, org settings,
  invites/members, probe-agent admin, `/auth/me`, personal saved searches,
  webhook secret reveal) are **human-JWT-only**: a scoped integration key
  cannot reach them even with the `write` scope.
- `last_used_at` is stamped on every authenticated request for auditability.
- Keys can be revoked (deleted) at any time; revocation takes effect
  immediately.

### Rate limiting

- `/api/v1/auth/*` (login, register, refresh, accept-invite) is rate
  limited to **20 requests/minute per client IP** (configurable via
  `RATE_LIMIT_AUTH_PER_MINUTE` / `RATE_LIMIT_WINDOW_SECONDS`).
- The client IP honours `X-Forwarded-For` only from configured trusted
  proxies (`TRUSTED_PROXY_HOSTS`): the immediate peer must be trusted and
  the client is the first untrusted hop from the right of the chain, so a
  client-supplied left-most value can never mint a fresh rate-limit bucket
  or poison audit rows. nginx replaces `X-Forwarded-For` with the actual
  peer address instead of appending to the client-supplied chain, and the
  backend's published port is loopback-only in the compose deployment.
- Counters are Redis fixed-window keys; exceeding the limit returns
  **`429 Too Many Requests`** with a **`Retry-After`** header.
- **Fail-open by design**: if Redis is unavailable, requests are allowed
  through (a 30 s circuit breaker avoids hammering a dead Redis). Rate
  limiting is an abuse deterrent, not the sole brute-force defense — for
  high-security deployments, add edge-level protection (WAF, fail2ban, IP
  allowlists) as well.

### Webhooks

- Outbound webhook deliveries are signed with **HMAC-SHA256** in the
  `X-PulseGrid-Signature` header so receivers can verify authenticity.
- Signing secrets are shown once at creation; store them securely.

### Realtime WebSocket

- The dashboard streams org-scoped events over `/api/ws`, mounted as an
  absolute path (no `/api/v1` prefix).
- The access JWT is offered as the **`Sec-WebSocket-Protocol`** handshake
  header value — a single subprotocol, which browsers pass as
  `new WebSocket(url, [token])` — and the server echoes it back on accept.
  When several comma-separated subprotocols are offered, only the first is
  read as the credential.
- The JWT is **never** accepted as a `?token=` query parameter, and that
  parameter is not read at all. A URL query string lands in nginx/uvicorn
  access logs and proxy history, where a still-valid bearer credential would
  stay replayable (issue #79). A client that sends `?token=` is therefore
  just unauthenticated and is closed with 1008.
- The offered subprotocol is echoed back only after a charset check
  (printable ASCII `0x21`–`0x7e`, at most 4096 characters), so a credential
  can never be reflected into a handshake response header in an unsafe form.
- Missing or invalid credentials complete the handshake and are then closed
  with code **1008** (policy violation) before any event is sent, so clients
  always observe the close code instead of a failed handshake.
- An optional `?org=<slug>` query parameter selects one of the caller's orgs;
  a slug they are not a member of is also closed with 1008 rather than
  silently binding to another org's stream. A slug is not a credential, so —
  unlike the JWT — it may ride in the URL.
- A stream does not outlive its credential (issue #184): it closes with the
  same 1008 when the token's `exp` passes mid-stream, or when the membership
  it was resolved through stops existing (re-checked every 60 seconds).

### Public status page

- Incident updates carry an `is_public` flag; only public updates appear on
  the unauthenticated `/status/{org-slug}` page. Internal notes stay private.

### Email alerts

- SMTP credentials live in environment variables only. When no SMTP host is
  configured, email alerts fall back to log-only delivery (development
  mode) rather than failing silently.

### Metrics endpoint

- `/api/metrics` requires the `METRICS_TOKEN` scrape secret, presented as
  `Authorization: Bearer <token>`. Only that scheme is accepted and only in
  the header: a query-string token would persist in nginx/uvicorn access logs
  and proxy history. While `METRICS_TOKEN` is unset the endpoint fails closed
  with `403`; a missing or wrong credential gets `401`. `/api/health` and
  `/api/ready` stay public so container healthchecks and orchestrators keep
  working.

### Transport encryption (TLS termination)

- The stack itself serves **plaintext HTTP only**: the nginx entrypoint has
  no TLS listener and the compose file provisions no certificates. Every
  deployment that exposes it beyond the local host **must** put a TLS
  terminator (a reverse proxy holding the certificates — Caddy, Traefik,
  HAProxy, a host nginx, …) in front of it. Without one, login credentials,
  password submissions, Bearer access/refresh tokens and API payloads
  traverse the network in the clear and can be harvested passively by any
  on-path observer.
- Compose default (issue #201): the published nginx port binds to
  `127.0.0.1` (`NGINX_BIND`, default `127.0.0.1`) — the same guardrail the
  backend port has always had — so a stock `docker compose up` is reachable
  from the host alone. Set `NGINX_BIND=0.0.0.0` only when the host already
  sits behind a trusted terminator or on a private network you control;
  never to publish plaintext HTTP on a public interface.
- Terminator settings that keep the stack working: terminate TLS and forward
  to the nginx port (`http://127.0.0.1:80` by default), pass the `Host`
  header through unchanged, and support WebSocket upgrade (the realtime
  dashboard streams over `/api/ws`). The backend does not consume
  `X-Forwarded-Proto`, so no application-side change is needed.
- Client-IP caveat: nginx replaces `X-Forwarded-For` with the peer it
  received the request from (issue #68), so with a terminator in front the
  backend attributes requests to the terminator's address — per-IP auth
  rate limiting and audit rows see that address rather than each real
  client. Raise `RATE_LIMIT_AUTH_PER_MINUTE` (shared bucket) or account for
  this in your threat model when deploying this way.

## Known limitations / hardening notes

- CORS origins come from the `CORS_ORIGINS` env var (comma-separated) and
  default to `http://localhost:3000`; tighten them per deployment. A
  wildcard origin combined with credentials is rejected outside development.
- Rate limiting is per-IP only; there is no per-account lockout.
- API keys have **no expiry and no forced rotation** yet: a leaked key stays
  valid until it is explicitly revoked (deleted). Per-key scopes do exist —
  `read` by default, `write` for mutations (see "API keys" above) — so the
  unbounded part is the key lifetime, not the privilege model.
- Credential-bearing routes are kept out of access logs on both sides. nginx
  turns `access_log` off for them, and the backend drops the matching uvicorn
  request lines (`backend/app/core/accesslog.py`, installed at app import
  time), so the suppression also covers direct `:8000` access that bypasses
  nginx. The families are the realtime WebSocket handshake, heartbeat pings,
  inbound ingestion, the public on-call calendar/`.ics` feed, the public
  dashboard share view, and the status-page subscriber opt-in/opt-out links
  (issue #408). The ping/ingest/calendar/share tokens **never
  expire**, and uvicorn also logs WebSocket handshake lines, so a stale
  `?token=` client would otherwise leave a replayable bearer credential in
  shipped container logs. The subscriber links are single-use capability
  tokens rather than permanent credentials — the confirm token is consumed on
  success, the unsubscribe token deactivates a subscription — but the logged
  harm is the same shape: whoever reads the logs can complete an opt-in the
  address owner never performed, or opt an address out. Hashing a token at
  rest does not help here, because the URL still carries the plaintext that
  gets logged. Suppression drops the request line only —
  exception tracebacks on those routes still log with their stacks.
- **No TLS in the shipped stack** (issue #201): the compose deployment
  serves plaintext HTTP and nginx has no TLS listener. Transport encryption
  must come from a terminator you place in front (see "Transport
  encryption" above); the nginx port binds to loopback by default
  (`NGINX_BIND=127.0.0.1`) so a stock start is not publicly exposed, but
  publishing the stack without a terminator is unsupported.