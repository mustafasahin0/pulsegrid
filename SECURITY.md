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
  `/api/v1/*` endpoints. Keys are org-scoped and resolve to the org's
  first membership (the owner) for RBAC purposes.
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
- API keys have no per-key scopes or expiry yet (org-wide write access).
- The WebSocket stream authenticates via an access JWT passed as a
  `?token=` query parameter (browsers cannot set headers on WS handshakes);
  missing or invalid tokens are rejected before any data flows.
- **No TLS in the shipped stack** (issue #201): the compose deployment
  serves plaintext HTTP and nginx has no TLS listener. Transport encryption
  must come from a terminator you place in front (see "Transport
  encryption" above); the nginx port binds to loopback by default
  (`NGINX_BIND=127.0.0.1`) so a stock start is not publicly exposed, but
  publishing the stack without a terminator is unsupported.