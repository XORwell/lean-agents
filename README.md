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

Then, in your project:

1. **Turn off what the project doesn't need.** The starter `settings.json` already sets `disableClaudeAiConnectors: true`. Local MCP servers and plugins differ per user, so the kit can't list them for you. Find yours with `claude mcp list` and `claude plugin list`, then add the ones this project doesn't need to `.claude/settings.json` as in [`starter/.claude/settings.example.json`](starter/.claude/settings.example.json). This step is where the measured saving came from (see below). Need a claude.ai connector in this project? Set `disableClaudeAiConnectors` to `false`.
2. Fill in the repo map in `AGENTS.md`.

## Does it help? Measured, not claimed

[bench/](bench/README.md) has two small, reproducible measurements with `claude -p`:

- **Tools:** a project `.claude/settings.json` that turns off connectors, MCP servers and plugins the project doesn't need cut a fresh Claude Code session from **133 to 25 tools** and every request by **7.6k tokens** (32.8k → 25.2k). The starter file of that run alone did not; the starter now turns off connectors, and your own servers and plugins go in as shown in [step 1 above](#quickstart) ([details](bench/README.md#1-tools-and-first-request-toolssh)).
- **A/B on a real fix** (a red docs test in a mid-size Python repo, 2 runs each): with the kit **125k instead of 177k tokens (−30%)** and **0.09 instead of 0.14 USD (−35%)**; both variants were green every time. n = 2 on one small task: a hint, not proof. The big lever, shorter sessions, is not measured yet.

## What about quality?

Fair worry: less context could mean worse results. What the kit removes is mostly not task information:

- **Removed:** tool definitions the project never uses, long test logs, old turns of a session that has moved on.
- **Kept or added:** the task itself. The [lean-brief](skills/lean-brief/SKILL.md) gives the agent *more* than a one-line prompt: which files, what not to touch, and when it's done.

In the [A/B](bench/README.md) all 4 runs fixed the test. But a 5-turn task can't show a quality difference either way. The real risks, and what the kit does about them:

| Risk | Counter-measure |
| --- | --- |
| Trimmed test output (`tail`, `-x`) hides a second failure. | The full log stays in a file (`scripts/t`); the full suite runs once before the PR. |
| Compacting or a fresh session loses a decision or constraint. | Write it into the brief or the ticket before you compact; the brief has a "don't" line for this. |
| A turned-off MCP server or plugin was needed after all. | The agent can't use what isn't loaded. Turn it off per project, not globally, and switch it back on when a task needs it. |
| Capping subagents at 2–3 makes big searches slower or shallower. | It's a default, not a hard limit; raise it for research-heavy tasks. |

Not measured yet. The next benchmark should compare normal and lean on the same tickets by: first-pass acceptance in review, rounds of rework per PR, and CI green on the first push.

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
| `starter/.claude/settings.json` (+ `settings.example.json`) | Turns off claude.ai connectors and auto-enabled project MCP servers, caps Bash output, a few safe allows. The example file shows how to turn off your own MCP servers and plugins. | **Measured:** with connectors, unused MCP servers and plugins off, 133 → 25 tools and −7.6k tokens per request (32.8k → 25.2k); most of the −30% in the A/B. Without the user-specific keys the saving depends on your setup: the [bench](bench/README.md) machine's tools came mostly from connectors, local MCP servers and plugins. |
| `starter/scripts/t` | Test wrapper: full log to a file, only the tail on screen. | **Expected:** same as lean-tests, without having to remember the flags. |
| `starter/{codex,kimi,pi,grok}/` | Short per-agent notes. Grok config runs tools without approval prompts, with deny rules as hard limits. | **Expected:** settings that keep each tool lean. |
| `mcp/project-knowledge/` | Read-only MCP server (stdio) for any repo: `rules()`, `decisions(file\|#issue\|topic)`, `adr(n)`, `tickets()`, `search()`, `map()`. Short answers with `path:line` / `#issue`. [README](mcp/project-knowledge/README.md) | **Measured:** one ADR question costs 100–350 tokens instead of ~87k for reading a 236 kB status doc whole; the tool list costs 856 tokens. |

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

Unknown lines and formats are skipped. Tests: `python3 -m unittest discover -s tests -q` (project-knowledge: see [its README](mcp/project-knowledge/README.md#tests)).

## License

MIT
