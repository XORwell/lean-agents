# Codex

- Reads `AGENTS.md` in the repo, so copy the starter one and fill in the repo map.
- Use `/new` for each ticket and `/compact` once a session gets long. Check usage with `/status`.
- Pick a lower reasoning effort for routine work (`model_reasoning_effort` in `~/.codex/config.toml`, or `/model`).
- Don't enable MCP servers you don't use. Their tool definitions are sent with every request.
- Measure: `token-report --agent codex --since 7d`.
