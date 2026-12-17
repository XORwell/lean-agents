---
name: lean-brief
description: Write a short, complete handoff for another agent or a fresh session — goal, files, constraints, done-when — instead of pasting history. Use when delegating to a subagent, starting a new session for the next ticket, or handing work to another tool.
---

# Lean brief

A new session with a 20-line brief is cheaper and sharper than an old session carrying 200k tokens of history.

## Template (aim for under 25 lines)

```
Goal: <one sentence, the outcome, not the activity>
Context: <2-3 lines: what exists, what was decided and why>
Files: <paths to read first; nothing else needed>
Do: <steps or the ticket text>
Don't: <out of scope, things not to touch, no push, etc.>
Done when: <command + expected result>
Report: <what to send back, e.g. "3 lines: changed files, test result, open questions">
```

## Rules

- Point to files, don't paste them. The agent can read them.
- Say what was already ruled out, so it isn't tried again.
- Ask for a short report. A long report lands in *your* context.
- No transcript, no logs, no "as discussed above".
- One brief, one task. Two tasks means two briefs.
