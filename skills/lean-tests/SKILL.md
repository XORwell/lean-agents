---
name: lean-tests
description: Run only the tests that matter with short output (quiet, stop at first failure, one-line tracebacks, tail), and the full suite once before the PR. Use whenever running tests, builds or linters inside an agent session.
---

# Lean tests

Test output goes straight into context and is re-read on every later turn. A 5,000-line pytest log in turn 10 is still paid for in turn 200.

## While working

Run only the affected tests, quietly:

```sh
pytest tests/test_thing.py -q -x --tb=line 2>&1 | tail -n 30
npm test -- path/to/thing.test.ts --silent 2>&1 | tail -n 30
go test ./pkg/thing/ 2>&1 | tail -n 30
cargo test thing -q 2>&1 | tail -n 30
```

Or use the wrapper in `starter/scripts/t`, which does this for you.

## Before the PR

Run the full suite once, still with short output:

```sh
pytest -q --tb=line 2>&1 | tail -n 40
```

## Rules

- `-x` / fail fast: fix the first failure, then re-run.
- Always `| tail`. If you need more, `grep` the specific failure rather than printing everything.
- Builds and installs: `> /tmp/build.log 2>&1; tail -n 20 /tmp/build.log`.
- Never print whole lockfiles, generated files or minified bundles.
- Don't re-run the full suite after every edit.
