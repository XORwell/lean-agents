---
name: lean-ticket
description: Split a goal into small tickets an agent can finish in one short session, each with the files to touch and a "done when" check. Use before starting any feature, refactor or migration that would take more than one session.
---

# Lean ticket

Long sessions re-read their whole context on every turn, so most of the tokens go there. Small tickets keep sessions short.

## Steps

1. State the goal in one sentence.
2. Find the files involved: `git grep -l`, `ls`. Don't read whole files yet.
3. Cut the work into tickets. A ticket should:
   - fit in one session (roughly under 30 turns),
   - touch at most about 5 files,
   - be checkable on its own.
4. Write each ticket in this format:

```
## T<n>: <verb> <thing>
Files: path/a.py, path/b.py
Do: <2-4 lines, concrete>
Done when: <one command and its expected result, e.g. `pytest tests/test_x.py -q` passes>
Depends on: T<m> | none
```

5. Order the tickets by dependency. Put the riskiest one first.

## Rules

- No ticket says "and also …". Split it.
- A migration is a list of tickets, never one session.
- If you can't write a "Done when" line, the ticket isn't understood yet: ask, don't start.
- Write the tickets to a file such as `TICKETS.md` or the issue tracker. The plan survives the session that way and doesn't need to stay in context.
