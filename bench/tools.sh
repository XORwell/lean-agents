#!/usr/bin/env bash
# How many tools does a fresh Claude Code session load, and how big is its first request,
# without and with a project .claude/settings.json?
# Usage: bench/tools.sh [settings.json]   (default: starter/.claude/settings.json)
set -eu
kit=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
settings=$(readlink -f "${1:-$kit/starter/.claude/settings.json}")
for v in without with; do
  d=$(mktemp -d /tmp/lean-tools-XXXXXX)
  git -C "$d" init -q
  if [ $v = with ]; then mkdir -p "$d/.claude"; cp "$settings" "$d/.claude/settings.json"; fi
  (cd "$d" && claude -p "reply ok" --model haiku --output-format stream-json --verbose \
     --max-turns 1 --no-session-persistence 2>/dev/null) | V=$v python3 -c '
import json, os, sys
tools = req = None
for line in sys.stdin:
    r = json.loads(line)
    if r.get("type") == "system" and r.get("subtype") == "init":
        tools = r.get("tools", [])
    if r.get("type") == "result":
        u = r.get("usage", {})
        req = u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
mcp = sum(t.startswith("mcp__") for t in tools or [])
v = os.environ["V"]
print(f"{v:>7} settings: {len(tools or [])} tools ({mcp} MCP), first request {req:,} tokens")'
  rm -rf "$d"
done
