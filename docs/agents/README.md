# Agent prompt bundle (harness-neutral)

Neutral, paste-ready copies of the PulseGrid bug agents for use with **any**
coding agent — Claude Code, Codex, Cursor, or a generic chat/agent session
with file, shell, and subagent tools. The bundle registers nothing and
enforces no permissions by itself (that is each harness's job, see
*Permissions* below); it is the portable prompt text plus the runtime
bindings your harness must supply.

The canonical definitions remain [`.opencode/agents/`](../../.opencode/agents/)
(`bug-fixer.md`, `bug-hunter.md`, `code-reviewer.md`), which OpenCode's
scheduled automations load. Use **one definition source per run** — do not
load both the OpenCode file and its bundle copy as competing agents in the
same session.

| Bundle file | Role | Canonical source |
|---|---|---|
| `bug-fixer.md` | Fixes one `bug:` issue per cycle: reproduce → fix + tests → gates → PR/CI → isolated live E2E → code-review → hunter verification → merge, looping to a terminal state | `.opencode/agents/bug-fixer.md` |
| `bug-hunter.md` | Scans `main` for confirmed bugs (files deduplicated issues) and independently verifies fix PRs (`VERDICT:` is the merge gate) | `.opencode/agents/bug-hunter.md` |
| `code-reviewer.md` | Comment-only PR review (`CODE-REVIEW:` marker, advisory pre-check) | `.opencode/agents/code-reviewer.md` |

## How to use

1. Resolve the bindings in the table below for your harness **before**
   prompting. In particular, replace `{{FIX_WORKTREE}}` in `bug-fixer.md`
   with the resolved absolute path, or prepend a binding line such as
   `Bindings: FIX_WORKTREE=/abs/path` to the session prompt.
2. Give the whole bundle file to the agent as its role/system prompt (or
   wrap it in your harness's local agent registration, if you maintain one
   outside this repo).
3. Pair it with a cycle task prompt — the bundle is the standing role
   definition, not the per-cycle instruction. Examples: "Run one bug-fixer
   cycle for one issue/PR, looping until a terminal state"; "Run
   Fix-verification mode only for PR \<N\> at head \<sha\>"; "Review PR
   \<N\> at head \<sha\>".
4. Ensure the agent has equivalents for: file read/edit, shell
   (`git`/`gh`/`docker compose`/`curl`/`python3`), and launching the
   `code-reviewer`/`bug-hunter` subagents (or separate sessions running
   those bundle files) and waiting for their reports.

## Bindings (resolve per harness)

| Binding | Meaning | OpenCode (canonical) | Claude Code | Codex / generic |
|---|---|---|---|---|
| `{{FIX_WORKTREE}}` | Absolute isolated worktree where the fixer edits code | `/private/var/folders/sj/qgvj9pd54jq8vnxh9nwcyj7r0000gn/T/opencode/pulsegrid-fix` (current machine binding) | Same absolute path, or your own temp equivalent (e.g. `mktemp -d` + `/pulsegrid-fix`); record the resolved path in the `fixer-claimed` comment | Same |
| Detached worktrees (`<tmpdir>/pulsegrid-main-scan`, `…-verify`, `…-review-<N>`) | Hunter/reviewer read-only worktrees of `main`/PR heads | Harness temp dir (`${TMPDIR:-/tmp}`-style examples already in the prompts) | Same | Same |
| Launch a subagent and wait | Run `code-reviewer` / `bug-hunter`, wait for report, then verify the GitHub marker yourself | Subagent tool (allowlisted in frontmatter) | `@agent` / Task `subagent_type` if you register the agents locally; otherwise a separate `claude -p` session loaded with that bundle file | Spawned subagent if supported; otherwise a separate session loaded with that bundle file |
| Marker posting fallback | If a subagent returns verdict text but cannot post the GitHub comment, the parent posts it **verbatim, exactly once**, then re-verifies from GitHub (already written into the prompts) | Same in all harnesses | Same | Same |
| Permissions / guardrails | Who may edit/run what (see guardrails below) | `permissions:` frontmatter in `.opencode/agents/*.md` | Your local `.claude/agents` frontmatter `tools:` plus `.claude/settings` permission rules if you wrap the bundle; unwrapped `-p` sessions honor guardrails by instruction only | Your harness permission config if available; otherwise honor by instruction — the bundle itself enforces nothing |
| Step/turn caps | Runaway-loop backstop (canonical: fixer 200, hunter 250, reviewer 250 steps) | `steps:` frontmatter | Equivalent max-turns/session limit if your version supports it | Equivalent step/session limit if supported; otherwise rely on the in-prompt loop bounds |

## Guardrails that must hold in every harness

These are written into the prompts; enforce them with your harness's
permission config wherever one exists:

- Never push to `main`, never force-push, never merge with `--admin`; merge
  only on hunter `VERDICT: APPROVED` at the current head with green CI
  (documented sync-only carry-over excepted).
- Never read or print `.env` values (`.env.example` only); never print
  tokens, passwords, or env values in comments or logs.
- Fixer edits only inside `{{FIX_WORKTREE}}`; hunter/reviewer work only in
  detached worktrees. Never edit, check out, stash, reset, or clean the
  user's checkout or any other worktree.
- Delete only the fixer's own fix branch/worktree; never delete others.
- Live E2E only via `scripts/e2e-smoke.sh` against its unique isolated
  Compose project — never the default `pulsegrid` stack.
- GitHub comments are the durable state: re-derive markers (`fixer-claimed`,
  `CODE-REVIEW:`, `VERDICT:`, verification requests) from `gh` at every
  cycle boundary; a marker from an older head SHA does not cover a new head
  (sync-only carry-over excepted, per the prompts).

## Sync rule

The process bodies in this bundle are derived from the canonical
`.opencode/agents/*.md` bodies and are **identical except** for the header
on each bundle file and the `{{FIX_WORKTREE}}` substitution. When a
canonical body changes, update the matching bundle body in the same PR
(only binding substitutions may differ). Harness-specific needs belong in
the bindings table above — not as per-harness edits to the bundle bodies —
so the bundle stays one neutral text that any agent can run.
