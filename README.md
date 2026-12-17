# lean-agents

Run coding agents (Claude Code, Codex, Kimi, Pi, Grok) without burning through your token limits.
This repo has a measuring tool, four small skills and a starter kit you can copy into any project.

## The problem

Measured with `token-report` (and its parser, for the per-day total) on one developer's real logs (Claude Code, Codex, Kimi): 669 sessions on 20 days with logs, **3.6G tokens** in total.

- **97% of all tokens were re-read context** (cache reads), not new work. Every turn re-sends the whole conversation, so cost grows with *session length × turns*.
- **The biggest single session used 591M tokens** in 1,291 turns, because one session did a job that should have been a dozen tickets. 15 sessions used more than 60M each.
- **670M tokens on the busiest day**, with several agents running in parallel.

Cheaper models or shorter prompts barely move this. What does move it: shorter sessions, smaller tool output and less context per turn.

## Quickstart

```sh
git clone <this repo> ~/lean-agents
~/lean-agents/bin/token-report --since 7d --top 10   # where do my tokens go?
~/lean-agents/install.sh ~/code/my-project            # add the starter kit (never overwrites)
```

Then fill in the repo map in `AGENTS.md` of your project.

## Does it help? Measured, not claimed

[bench/](bench/README.md) has two small, reproducible measurements with `claude -p`:

- **Tools:** a project `.claude/settings.json` that turns off connectors, MCP servers and plugins the project doesn't need cut a fresh Claude Code session from **133 to 25 tools** and every request by **7.6k tokens** (32.8k → 25.2k). The starter file alone did not; see [the four keys](bench/README.md#1-tools-and-first-request-toolssh).
- **A/B on a real fix** (a red docs test in a mid-size Python repo, 2 runs each): with the kit **125k instead of 177k tokens (−30%)** and **0.09 instead of 0.14 USD (−35%)**; both variants were green every time. n = 2 on one small task: a hint, not proof. The big lever, shorter sessions, is not measured yet.

## What's inside

The last column says whether a saving was **measured** (with the source) or is **expected** from how context works.

| Part | What it does | Why it saves tokens |
| --- | --- | --- |
| `bin/token-report` | Lists your most expensive sessions from local logs (Claude Code, Codex, Kimi): total, cache-read share, turns, tokens/turn, plus hints. `--top`, `--since 7d`, `--agent`, `--json`. Python 3, stdlib only. Never reads auth files. | **Measured:** on the logs above, 8 of 669 sessions (over 100M each) used 43% of all tokens. |
| `skills/lean-ticket` | Splits a goal into small tickets with files and a "done when" line. | **Expected:** small tickets mean short sessions, avoiding sessions like the 591M one above. |
| `skills/lean-brief` | Short handoff template for subagents or a fresh session. | **Expected:** a 20-line brief replaces 200k tokens of history. In the [A/B](bench/README.md) the brief made no visible difference on a 5-turn task. |
| `skills/lean-tests` | Affected tests only, `-q -x --tb=line \| tail`, full suite once before the PR. | **Expected:** test logs stay in context and are re-read on every later turn. |
| `skills/session-hygiene` | One task per session, compact at ~50%, end after the PR, 2–3 subagents max, cheap model for search. | **Expected:** attacks the 97% directly: less context re-read per turn, fewer turns per context. |
| `starter/AGENTS.md` | Short token rules + a slot for a repo map. Read by Codex, Kimi, Pi and Grok. Claude Code reads it via `CLAUDE.md`. | **Expected:** a repo map saves every session the exploration phase. |
| `starter/.claude/settings.json` | Minimal: no auto-enabled project MCP servers, capped Bash output, a few safe allows. | **Measured, with care:** the file alone changed nothing in [bench](bench/README.md). With connectors, unused MCP servers and plugins also turned off: 133 → 25 tools, −7.6k tokens per request; most of the −30% in the A/B. |
| `starter/scripts/t` | Test wrapper: full log to a file, only the tail on screen. | **Expected:** same as lean-tests, without having to remember the flags. |
| `starter/{codex,kimi,pi,grok}/` | Short per-agent notes. Grok config runs tools without approval prompts, with deny rules as hard limits. | **Expected:** settings that keep each tool lean. |

Skills use the `SKILL.md` format (frontmatter `name` / `description`). `install.sh` puts them in `.claude/skills/`. Other agents can be pointed at the files directly.

## token-report

```
$ token-report --top 3
669 sessions, 3.6G tokens, 97% re-read context (cache read)  claude=3.3G  codex=88.5M  kimi=209.2M

 #  agent  last             label                total cache% turns tok/turn
----------------------------------------------------------------------------
 1  claude 2026-11-22 19:21 projects            591.1M    99%  1291   457.9k
    - long session: one task per session, compact at ~50%, end after the PR
    - heavy context per turn: compact or start fresh with a short brief
    - one call added 53.8k tokens: trim tool output (tail, -q, head)
    - 99% is re-read context: shorter sessions save the most
 2  claude 2026-11-30 00:39 projects            203.9M    98%   605   337.0k
    - long session: one task per session, compact at ~50%, end after the PR
    - heavy context per turn: compact or start fresh with a short brief
    - 98% is re-read context: shorter sessions save the most
...
```

(Real output from the logs above, cut after two sessions.)

Sources read, nothing else:

- `~/.claude/projects/*/*.jsonl` and `<session>/subagents/*.jsonl`: `message.usage`, de-duplicated by message id
- `~/.codex/sessions/**/*.jsonl`: `token_count` events
- `~/.kimi-code/sessions/*/session_*/agents/*/wire.jsonl`: `usage.record` events

Unknown lines and formats are skipped. Tests: `python3 -m unittest discover -s tests -q`.

## License

MIT
