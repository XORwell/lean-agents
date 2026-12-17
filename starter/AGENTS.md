# AGENTS.md

Read by Codex, Kimi, Pi, Grok and others. Claude Code reads it via `CLAUDE.md` (`@AGENTS.md`).
Keep this file short: it is sent with every request.

## Token rules

- One task per session. When it's done (or the PR is open), stop.
- Read only the files you need. Use `git grep -n`, `ls` and `sed -n 'a,bp'` before opening whole files.
- Keep command output short: `-q`, `| tail -n 30`, `| head`. Never print lockfiles, logs or generated files in full.
- Tests: run the affected tests with `scripts/t <path>`. Run the full suite once before the PR.
- Subagents only for broad searches or independent work. At most 2–3.
- Don't restate the plan or the diff in chat. Report briefly: what changed, test result, open questions.

## Repo map

<!-- Fill in 5-15 lines. This saves every session from exploring. -->
- `src/`: …
- `tests/`: …
- Entry point: …
- Build: `…`   Test: `scripts/t`   Lint: `…`

## Conventions

<!-- Only what an agent would otherwise get wrong. -->
-
