#!/usr/bin/env bash
# A/B: the same small fix, once without and once with the lean-agents kit.
# Each run gets a fresh throwaway git worktree under /tmp, which is removed afterwards.
# Nothing is committed or pushed in the target repo.
#
# Usage:
#   REPO=/path/to/repo bench/ab.sh            # 2 runs per variant (default)
#   RUNS=1 VARIANTS="B" REPO=... bench/ab.sh  # one lean run only
#
# Settings (environment):
#   REPO           target git repo (required)
#   BASE           ref to start from (default: origin/main)
#   RUNS           runs per variant (default: 2)
#   VARIANTS       "A B" (default)
#   MODEL          model for claude -p (default: sonnet)
#   SETUP          command run in the worktree before the agent, not measured (default: uv sync -q)
#   CHECK          command that must pass at the end (default: the failing test below)
#   LINK_SIBLINGS  space-separated dirs to symlink next to the worktree (for editable ../deps)
#   LEAN_SETTINGS  .claude/settings.json used in variant B (default: starter/.claude/settings.json)
#   TASK_A, TASK_B prompts; the defaults below are for the task used in bench/README.md
#   OUT            results file, one JSON line per run (default: bench/results.jsonl)
set -u
kit=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
REPO=${REPO:?set REPO=/path/to/repo}
BASE=${BASE:-origin/main}
RUNS=${RUNS:-2}
VARIANTS=${VARIANTS:-A B}
MODEL=${MODEL:-sonnet}
SETUP=${SETUP:-uv sync -q}
TEST_ID=${TEST_ID:-tests/test_docs.py::test_every_module_has_its_place_in_the_architecture}
CHECK=${CHECK:-uv run pytest -q -x --tb=line $TEST_ID}
LINK_SIBLINGS=${LINK_SIBLINGS:-}
LEAN_SETTINGS=${LEAN_SETTINGS:-$kit/starter/.claude/settings.json}
OUT=${OUT:-$kit/bench/results.jsonl}
T_CMD=${T_CMD:-uv run pytest -q -x --tb=line}   # runner for scripts/t in variant B

TASK_A=${TASK_A:-"The test $TEST_ID fails: the module search_ask.py is missing from docs/architecture.md. Fix it so the test passes."}
TASK_B=${TASK_B:-"Goal: $TEST_ID passes.
Context: the module search_ask.py (under src/) exists but is not listed in docs/architecture.md; the test checks that every module is listed.
Files: docs/architecture.md (the module table), search_ask.py under src/ (its docstring only).
Do: add search_ask.py with a short description to the fitting row of the module table.
Don't: change code or tests, commit, or push.
Done when: uv run pytest -q -x --tb=line tests/test_docs.py | tail -n 5 shows no failure.
Report: 2 lines: changed file, test result."}

git -C "$REPO" fetch -q origin 2>/dev/null || true

run_one() { # run_one <variant> <n>
  local v=$1 n=$2 root wt prompt json t0 t1 green
  root=$(mktemp -d /tmp/lean-ab-XXXXXX)
  for s in $LINK_SIBLINGS; do ln -s "$s" "$root/$(basename "$s")"; done
  wt="$root/$(basename "$REPO")"
  git -C "$REPO" worktree add -q --detach "$wt" "$BASE" || return 1
  if [ "$v" = B ]; then
    mkdir -p "$wt/.claude"
    cp "$LEAN_SETTINGS" "$wt/.claude/settings.json"
    # Append the token rules of the starter AGENTS.md (the section only).
    { echo; sed -n '/^## Token rules/,/^## Repo map/p' "$kit/starter/AGENTS.md" | sed '$d'; } >>"$wt/AGENTS.md"
    mkdir -p "$wt/scripts"; [ -e "$wt/scripts/t" ] || cp "$kit/starter/scripts/t" "$wt/scripts/t"
    prompt=$TASK_B
  else
    # Baseline: no project settings, no token rules.
    rm -f "$wt/.claude/settings.json"
    [ -f "$wt/AGENTS.md" ] && sed -i '/^## Token rules/,/^## /{/^## Token rules/d;/^## /!d}' "$wt/AGENTS.md"
    prompt=$TASK_A
  fi
  (cd "$wt" && eval "$SETUP") >/dev/null 2>&1
  t0=$(date +%s)
  json=$(cd "$wt" && T_CMD=$T_CMD claude -p "$prompt" --model "$MODEL" --output-format json \
           --dangerously-skip-permissions --no-session-persistence 2>/dev/null)
  t1=$(date +%s)
  if (cd "$wt" && eval "$CHECK") >/dev/null 2>&1; then green=true; else green=false; fi
  git -C "$wt" diff --stat | tail -n 1 >&2
  git -C "$REPO" worktree remove --force "$wt"
  rm -rf "$root"
  V=$v N=$n WALL=$((t1 - t0)) GREEN=$green python3 -c '
import json, os, sys
try:
    r = json.loads(sys.stdin.read())
except ValueError:
    r = {}
inp = cr = cc = out = 0
for m in (r.get("modelUsage") or {}).values():   # all models, incl. helpers
    inp += m.get("inputTokens", 0); out += m.get("outputTokens", 0)
    cr += m.get("cacheReadInputTokens", 0); cc += m.get("cacheCreationInputTokens", 0)
if not r.get("modelUsage"):
    u = r.get("usage") or {}
    inp, out = u.get("input_tokens", 0), u.get("output_tokens", 0)
    cr, cc = u.get("cache_read_input_tokens", 0), u.get("cache_creation_input_tokens", 0)
print(json.dumps({"variant": os.environ["V"], "run": int(os.environ["N"]),
    "total": inp + cr + cc + out, "cache_read": cr, "cache_write": cc, "input": inp, "output": out,
    "turns": r.get("num_turns"), "seconds": int(os.environ["WALL"]),
    "cost_usd": r.get("total_cost_usd"), "green": os.environ["GREEN"] == "true",
    "error": r.get("is_error", True)}))' <<<"$json" | tee -a "$OUT"
}

for n in $(seq 1 "$RUNS"); do
  for v in $VARIANTS; do run_one "$v" "$n"; done
done
python3 "$kit/bench/table.py" "$OUT"
