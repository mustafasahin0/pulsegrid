# Agent prompt bundle (harness-neutral)

Neutral, paste-ready copies of the PulseGrid bug agents for use with **any**
coding agent — Claude Code, Codex, Cursor, or a generic chat/agent session
with file, shell, and subagent tools. The bundle registers nothing and
enforces no permissions by itself (that is each harness's job, see
*Permissions* below); it is the portable prompt text plus the runtime
bindings your harness must supply.

The canonical definitions are the Claude Code subagent registrations in
[`.claude/agents/`](../../.claude/agents/) (`bug-fixer.md`,
`bug-hunter.md`, `code-reviewer.md`). Use **one definition source per run** —
do not load both a `.claude/agents` registration and its bundle copy as
competing agents in the same session.

| Bundle file | Role | Canonical source |
|---|---|---|
| `bug-fixer.md` | Fixes one `bug:` issue per cycle: reproduce → fix + tests → gates → PR/CI → isolated live E2E → code-review → hunter verification → merge, looping to a terminal state | `.claude/agents/bug-fixer.md` |
| `bug-hunter.md` | Scans `main` for confirmed bugs (files deduplicated issues) and independently verifies fix PRs (`VERDICT:` is the merge gate) | `.claude/agents/bug-hunter.md` |
| `code-reviewer.md` | Comment-only PR review (`CODE-REVIEW:` marker, advisory pre-check) | `.claude/agents/code-reviewer.md` |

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

| Binding | Meaning | Claude Code (canonical) | Codex / generic |
|---|---|---|---|
| `{{FIX_WORKTREE}}` | Absolute isolated worktree where the fixer edits code | `$TMPDIR/pulsegrid-fix` — the binding baked into `.claude/agents/bug-fixer.md` (expand `$TMPDIR` in the shell) | Your own temp equivalent (e.g. `mktemp -d` + `/pulsegrid-fix`); record the resolved path in the `fixer-claimed` comment |
| Detached worktrees (`<tmpdir>/pulsegrid-main-scan`, `…-verify`, `…-review-<N>`) | Hunter/reviewer read-only worktrees of `main`/PR heads | Harness temp dir (`${TMPDIR:-/tmp}`-style examples already in the prompts) | Same |
| Launch a subagent and wait | Run `code-reviewer` / `bug-hunter`, wait for report, then verify the GitHub marker yourself | The `Agent` tool with `subagent_type` — `bug-fixer`'s `tools:` list includes `Agent`, so it spawns the two as nested subagents and waits for their reports (its prompt limits it to those two; frontmatter cannot restrict agent types) | Spawned subagent if supported; otherwise a separate session loaded with that bundle file |
| Marker posting fallback | If a subagent returns verdict text but cannot post the GitHub comment, the parent posts it **verbatim, exactly once**, then re-verifies from GitHub (already written into the prompts) | Same in all harnesses | Same |
| Permissions / guardrails | Who may edit/run what (see guardrails below) | `tools:` frontmatter in `.claude/agents/*.md` (tool-level only) plus the `Read(.env)` deny rule in `.claude/settings.json`; per-command shell restrictions are enforced by the prompts, not the harness. Unwrapped `-p` sessions honor guardrails by instruction only | Your harness permission config if available; otherwise honor by instruction — the bundle itself enforces nothing |
| Step/turn caps | Runaway-loop backstop (canonical: fixer 200, hunter 250, reviewer 250 turns) | `maxTurns:` frontmatter in `.claude/agents/*.md` | Equivalent step/session limit if supported; otherwise rely on the in-prompt loop bounds |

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
`.claude/agents/*.md` bodies and are **identical except** for the header
on each bundle file and the `{{FIX_WORKTREE}}` substitution. When a
canonical body changes, update the matching bundle body in the same PR
(only binding substitutions may differ). Harness-specific needs belong in
the bindings table above — not as per-harness edits to the bundle bodies —
so the bundle stays one neutral text that any agent can run.