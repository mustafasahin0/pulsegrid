# Frontend & API Contract Rules

## API Contract Alignment

- `frontend/src/lib/types.ts` is the TypeScript mirror of `backend/app/schemas.py`. Whenever a backend request/response schema changes or a new endpoint is added, update `types.ts` and `frontend/src/lib/api.ts` in the same PR.
- Keep pagination envelopes (`items`, `total`, etc.) and error shapes consistent with existing endpoints.

## Auth, Session & Security

- **Session bootstrap & cross-tab sync**: Reuse `frontend/src/lib/session-bootstrap.ts` and `frontend/src/lib/session-sync.ts`. Do not bypass token-refresh locking or cross-tab logout/refresh propagation.
- **URL safety**: Validate any user-supplied URL (e.g., status page logo, external link) through `frontend/src/lib/safe-url.ts` before rendering `href` or `src`.
- **Show-once secrets**: When a backend endpoint returns a one-time token/secret, display clear copy telling the user it will not be shown again and never persist it in `localStorage`.

## UI & State Hygiene

- Handle loading, empty, and error states cleanly — clear stale error banners on retry/navigation and roll back optimistic/pager state on failed fetches.
- Reuse shared components in `frontend/src/components/` (`modal.tsx`, `badges.tsx`, `kpi-card.tsx`, etc.) and Tailwind utility patterns.

## Frontend Quality Gates

Run both before pushing any frontend change (mirrored by CI's `Frontend (build)` job):

```bash
cd frontend && npm test       # runs `node --test tests/` regression guards
cd frontend && npm run build  # TypeScript + Next.js production build
```

- In isolated git worktrees, `frontend/node_modules` MUST be a real install (`npm ci`) — never symlink `node_modules`, because Next.js's build trace-copy step fails on symlinks.
