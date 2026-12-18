# project-knowledge (MCP server)

A small, read-only MCP server (stdio) that gives a coding agent compact access to a repo's knowledge. The agent asks a question and gets a short answer with references (`path:line`, `#issue`). It doesn't have to read a 200 kB status doc or every ADR to find one rule.

Works for any repo. Python, the official [`mcp`](https://pypi.org/project/mcp/) SDK (1.x and 2.x), no other dependencies.

| Tool | Answer |
| --- | --- |
| `rules(section?)` | Outline of `AGENTS.md` / `CLAUDE.md`: headings with `path:line` and bullets cut short, at most 60 lines. `section="tests"` returns that one section in full. |
| `decisions(query)` | ADRs (`docs/adr/*.md`, also `docs/decisions/`, `adr/`) about a **file** (`src/x/store.py`), an **issue** (`#12`) or a **topic** (`sqlite`). One line each: number, status, title, path, first sentence of the decision. Empty query: all ADRs. |
| `adr(n)` | One ADR in full, by number or file name. |
| `tickets(label?, lane?, state=open)` | GitHub issues through `gh issue list`: number, title, labels. `lane="api"` matches the labels `api`, `lane:api`, `lane/api` and `lane-api`. Issues labelled `später` are hidden unless you ask for that label. |
| `search(query, glob?)` | ripgrep over docs and code (respects `.gitignore`, smart case; a query that isn't valid regex is searched as plain text). Hits as `path:line` with ±2 lines, at most 20. |
| `map()` | The entry map: top-level docs and `docs/**/*.md`, one line each (frontmatter `description`, else heading + first sentence). ADRs collapsed into one line. |

**ADR format.** Optional frontmatter is used when present:

```markdown
---
title: Payments through one provider
status: proposed
issues: [7, 9]
files:
  - src/shop/payment.py
---
```

Without frontmatter, the title is the first heading, the status comes from a `Status: …` line or a `## Status` section, and issues (`#n`) and file paths are read from the text.

**Limits.** No write tools. No network, except `gh` for `tickets()` (uses your existing `gh` login). The repo root is `--root PATH` or the current directory. Needs `rg` for `search()` and `gh` for `tickets()`; the other tools need neither.

## Install

Clone lean-agents (as in the [Quickstart](../../README.md#quickstart), here `~/lean-agents`) and have [uv](https://docs.astral.sh/uv/) installed. `uv run --script` reads the dependencies from the head of `server.py`, so there's nothing else to install.

### Claude Code

`.mcp.json` in the project root (Claude Code starts the server in the project, so the current directory is the repo root):

```json
{
  "mcpServers": {
    "project-knowledge": {
      "command": "uv",
      "args": ["run", "--quiet", "--script", "${HOME}/lean-agents/mcp/project-knowledge/server.py"]
    }
  }
}
```

The lean-agents starter sets `enableAllProjectMcpServers: false`, so also allow this one server in `.claude/settings.json`:

```json
{ "enabledMcpjsonServers": ["project-knowledge"] }
```

Or for yourself only, without a file in the repo:

```sh
claude mcp add project-knowledge -- uv run --quiet --script ~/lean-agents/mcp/project-knowledge/server.py
```

### Codex

`~/.codex/config.toml`:

```toml
[mcp_servers.project-knowledge]
command = "uv"
args = ["run", "--quiet", "--script", "/home/you/lean-agents/mcp/project-knowledge/server.py"]
```

Codex starts the server in the directory you start `codex` in. To pin one repo, add `"--root", "/path/to/repo"` to `args`.

### Without uv

```sh
pip install "mcp>=1.2"
python3 ~/lean-agents/mcp/project-knowledge/server.py --root /path/to/repo
```

## Measured

`measure.py` sends each text once to `claude -p` (model haiku) and subtracts an empty baseline, so the numbers come from Claude's own tokenizer, not an estimate. It prints only sizes, no text of the repo:

```sh
uv run mcp/project-knowledge/measure.py --root /path/to/repo --read docs/status.md \
  --call 'decisions={"query":"sqlite"}' --call 'search={"query":"FTS5"}' --call 'adr={"n":"3"}'
```

Run on 2026-12-18 with Claude Code 2.1.352 on a private mid-size Python repo (66 ADRs, a 236 kB `docs/status.md`):

| What the agent loads | Tokens |
| --- | ---: |
| tool list (6 tools, full JSON schemas) | 856 |
| `rules()` | 1,109 |
| `map()` | 2,102 |
| `decisions("sqlite")`: 3 ADRs | 246 |
| `decisions(<a source file>)`: 1 ADR | 94 |
| `adr(3)`: one ADR in full | 331 |
| `search("FTS5")`: 7 hits with context | 1,065 |
| **read `docs/status.md` whole** | **86,807** |
| read `AGENTS.md` whole (for comparison with `rules()`) | 1,809 |

One question about a decision costs about **100–350 tokens instead of ~87k** for reading the status doc whole. Every later turn re-reads what a turn loaded, so the gap adds up over a session.

The tool list costs 856 tokens on every request, but only if the client loads it. Recent Claude Code versions load MCP tool schemas lazily, so there it's usually less. Not measured yet: whether agents actually *choose* these tools over reading files, and whether answers stay as good. The server's instructions tell them to prefer the tools.

## Tests

```sh
python3 -m unittest discover -s mcp/project-knowledge/tests -q                     # without mcp: stdio test skipped
uv run --with mcp python -m unittest discover -s mcp/project-knowledge/tests -q    # all, incl. a stdio round trip
```

The tests run against [`tests/fixture/`](tests/fixture/), a tiny made-up repo with three ADRs (heading style, frontmatter style, `## Status` section). `tickets()` is tested with a fake `gh` on `PATH`, so the tests need no network.
