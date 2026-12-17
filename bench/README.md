# Benchmarks

Two small, reproducible measurements. Both use `claude -p` headless and read the numbers Claude Code reports itself.
Run on 2026-12-17 with Claude Code 2.1.351.

## 1. Tools and first request (`tools.sh`)

A fresh session in an empty git repo answers "ok". Measured once without and once with a project `.claude/settings.json`.

```sh
bench/tools.sh path/to/settings.json
```

| settings | tools loaded | of them MCP | first request |
| --- | --- | --- | --- |
| none | 133 | 105 | 32.8k tokens |
| `starter/.claude/settings.json` alone | 133 | 105 | 32.8k tokens |
| starter + the four keys below | 25 | 0 | 25.2k tokens |

The starter file as it was then (without `disableClaudeAiConnectors`) changed nothing on this machine: `enableAllProjectMcpServers: false` only affects servers from a project `.mcp.json`. The starter now sets `disableClaudeAiConnectors: true`; the other keys name your own servers and plugins, so they live in [`starter/.claude/settings.example.json`](../starter/.claude/settings.example.json). The current starter alone has not been measured separately.
The tools came from the user's own setup (claude.ai connectors, local MCP servers, plugins).
Turning those off for the project is what saved **7.6k tokens on every request**:

```json
{
  "disableClaudeAiConnectors": true,
  "deniedMcpServers": [{ "serverName": "<a local MCP server you don't need here>" }],
  "enabledPlugins": { "<plugin>@<marketplace>": false }
}
```

Claude Code loads most MCP tool schemas lazily, so the effect is smaller than the tool count suggests. It still adds up: a session with 300 turns re-reads those 7.6k tokens 300 times.

## 2. A/B on a real task (`ab.sh`)

**Task:** in a mid-size Python repo, one module was missing from the architecture doc, so one docs test was red. Fix it until the test is green.

Every run starts from a fresh throwaway `git worktree` of `origin/main` under `/tmp`, which is removed afterwards. Nothing is committed.

- **A, normal:** no project settings, no token rules in `AGENTS.md`. The prompt is the task in one sentence.
- **B, lean:** project settings as in table 1 (starter + the four keys), the token rules of `starter/AGENTS.md` appended to the repo's `AGENTS.md`, `scripts/t`, and the prompt in the [lean-brief](../skills/lean-brief/SKILL.md) format (files, don't, done when, test with `-q -x --tb=line | tail`).

```sh
REPO=/path/to/repo LEAN_SETTINGS=/path/to/settings.json bench/ab.sh
# options: RUNS, VARIANTS, MODEL, SETUP, CHECK, LINK_SIBLINGS, TASK_A, TASK_B (see the script header)
bench/table.py bench/results.jsonl
```

Model `sonnet`, 2 runs per variant. Raw numbers: [results.jsonl](results.jsonl). Tokens summed over all models of the run. (In the measured runs the B prompt named the module by its full path; the default in `ab.sh` now leaves the project name out.)

| variant | run | total | cache read | cache write | input | output | turns | seconds | cost (USD) | test green |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A | 1 | 197k | 164k | 31k | 1,273 | 812 | 5 | 23 | 0.15 | yes |
| A | 2 | 157k | 126k | 29k | 1,271 | 797 | 5 | 21 | 0.14 | yes |
| **A** | mean | **177k** | **145k** | **30k** | 1,272 | 804 | 5 | 22 | **0.14** | 2/2 |
| B | 1 | 125k | 103k | 19k | 1,422 | 764 | 5 | 23 | 0.09 | yes |
| B | 2 | 124k | 104k | 19k | 1,422 | 711 | 4 | 19 | 0.09 | yes |
| **B** | mean | **125k** | **103k** | **19k** | 1,422 | 738 | 4.5 | 21 | **0.09** | 2/2 |

**Result:** B used about **30% fewer tokens** (177k → 125k) and **about 35% less money** (0.14 → 0.09 USD) for the same fix. Both variants fixed it every time, in about the same time and number of turns.

**How far this goes:**

- n = 2 per variant on one small task. This is a hint, not proof.
- Most of the difference is the smaller context per request (table 1: ~7.6k tokens × ~5 requests, plus the cache write of it). The brief and the token rules hardly mattered on a task this small: both variants needed 4 to 5 turns.
- The big savings the kit aims at, shorter sessions and less tool output in long sessions, are not measured here. A 5-turn task can't show them.
- The baseline depends on how many connectors, MCP servers and plugins the user has. With none, A and B would be close.
- Quality is only checked as "test green", which both variants always were. See [What about quality?](../README.md#what-about-quality) for the risks and the metrics a quality benchmark should use (first-pass acceptance in review, rework rounds, CI green on the first push).
