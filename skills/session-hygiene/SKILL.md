---
name: session-hygiene
description: Keep agent sessions short and cheap — one task per session, compact at ~50% context, end after the PR, few subagents, cheap model for search. Use at the start of a session, when context passes half full, and when deciding whether to spawn subagents.
---

# Session hygiene

In measured logs about 97% of all tokens were cached context being re-read, not new work. Every turn re-sends the whole conversation, so cost grows with length × turns. Shorter sessions are the biggest lever.

## Rules

1. **One task per session.** One ticket (see `lean-ticket`). New ticket, new session with a `lean-brief`.
2. **Compact at ~50% context**, not at 95%. Better still: write down the state (done, next, open questions) and start fresh.
3. **End the session after the PR**, or once the ticket is done. Don't "just quickly" continue with something else.
4. **Subagents only when they pay off**: broad searches whose result is a short answer, or truly independent work. At most 2–3 at a time. Every subagent re-reads its own context too.
5. **Cheap model for search and exploration.** Save the big model for decisions and hard code.
6. **Keep tool output small**: `| tail`, `-q`, `head -n`, `grep -n`. See `lean-tests`.
7. **Lean config**: no unused MCP servers or plugins. Their tool definitions are part of every request.
8. **Measure**: run `token-report --since 7d` weekly and look at the top sessions.

## Quick check (when in doubt)

- Over ~300 turns or ~20M tokens? → end the session and write a brief.
- Over ~150k tokens per turn? → compact now.
- A single tool call added 50k+ tokens? → that output should have been trimmed.
