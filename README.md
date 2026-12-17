# lean-agents

Run coding agents (Claude Code, Codex, Kimi, Pi, Grok) without burning through your token limits.
This repo has a measuring tool, four small skills and a starter kit you can copy into any project.

## The problem

Numbers from one developer's real logs, a few weeks of daily agent use:

- **~97% of all tokens were re-read context** (cache reads), not new work. Every turn re-sends the whole conversation, so cost grows with *session length × turns*.
- **One long migration session used 63M tokens**, because a single session did a job that should have been a dozen tickets.
- **203M tokens in one day** across 4 agents running in parallel.

Cheaper models or shorter prompts barely move this. What does move it: shorter sessions, smaller tool output and less context per turn.

## Quickstart

```sh
git clone <this repo> ~/lean-agents
~/lean-agents/bin/token-report --since 7d --top 10   # where do my tokens go?
~/lean-agents/install.sh ~/code/my-project            # add the starter kit (never overwrites)
```

Then fill in the repo map in `AGENTS.md` of your project.

## What's inside

| Part | What it does | Why it saves tokens |
| --- | --- | --- |
| `bin/token-report` | Lists your most expensive sessions from local logs (Claude Code, Codex, Kimi): total, cache-read share, turns, tokens/turn, plus hints. `--top`, `--since 7d`, `--agent`, `--json`. Python 3, stdlib only. Never reads auth files. | You can't fix what you don't see. It usually shows a handful of long sessions eating most of the budget. |
| `skills/lean-ticket` | Splits a goal into small tickets with files and a "done when" line. | Small tickets mean short sessions. Avoids the 63M-token single session. |
| `skills/lean-brief` | Short handoff template for subagents or a fresh session. | A 20-line brief replaces 200k tokens of history. |
| `skills/lean-tests` | Affected tests only, `-q -x --tb=line \| tail`, full suite once before the PR. | Test logs stay in context and are re-read on every later turn. |
| `skills/session-hygiene` | One task per session, compact at ~50%, end after the PR, 2–3 subagents max, cheap model for search. | Attacks the 97% directly: less context re-read per turn, fewer turns per context. |
| `starter/AGENTS.md` | Short token rules + a slot for a repo map. Read by Codex, Kimi, Pi and Grok. Claude Code reads it via `CLAUDE.md`. | A repo map saves every session the exploration phase. |
| `starter/.claude/settings.json` | Minimal: no auto-enabled project MCP servers, capped Bash output, a few safe allows. | Every MCP tool definition is sent with every request. |
| `starter/scripts/t` | Test wrapper: full log to a file, only the tail on screen. | Same as lean-tests, without having to remember the flags. |
| `starter/{codex,kimi,pi,grok}/` | Short per-agent notes. Grok config runs tools without approval prompts, with deny rules as hard limits. | Settings that keep each tool lean. |

Skills use the `SKILL.md` format (frontmatter `name` / `description`). `install.sh` puts them in `.claude/skills/`. Other agents can be pointed at the files directly.

## token-report

```
$ token-report --top 3
412 sessions, 2.1G tokens, 97% re-read context (cache read)  claude=1.9G  codex=90.0M  kimi=150.0M

 #  agent  last             label               total cache% turns tok/turn
 1  claude 2026-11-20 18:05 big-migration      480.0M    99%  1100   436.4k
    - long session: one task per session, compact at ~50%, end after the PR
    - heavy context per turn: compact or start fresh with a short brief
...
```

(Example output, numbers illustrative.)

Sources read, nothing else:

- `~/.claude/projects/*/*.jsonl` and `<session>/subagents/*.jsonl`: `message.usage`, de-duplicated by message id
- `~/.codex/sessions/**/*.jsonl`: `token_count` events
- `~/.kimi-code/sessions/*/session_*/agents/*/wire.jsonl`: `usage.record` events

Unknown lines and formats are skipped. Tests: `python3 -m unittest discover -s tests -q`.

## License

MIT
