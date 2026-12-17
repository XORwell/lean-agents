#!/bin/sh
# Copy the lean-agents starter kit into a project. Never overwrites existing files.
# Usage: ./install.sh /path/to/project
set -eu
src=$(dirname "$(readlink -f "$0")")
dst=${1:?usage: install.sh /path/to/project}
[ -d "$dst" ] || { echo "not a directory: $dst" >&2; exit 1; }

copy() { # copy <from> <to>
  if [ -e "$dst/$2" ]; then echo "skip   $2 (exists)"; return; fi
  mkdir -p "$(dirname "$dst/$2")"
  cp "$src/$1" "$dst/$2"
  echo "added  $2"
}

copy starter/AGENTS.md AGENTS.md
copy starter/CLAUDE.md CLAUDE.md
copy starter/.claude/settings.json .claude/settings.json
copy starter/scripts/t scripts/t
for d in "$src"/skills/*/; do
  n=$(basename "$d")
  copy "skills/$n/SKILL.md" ".claude/skills/$n/SKILL.md"
done
echo
echo "Next:"
echo "  1. Turn off the MCP servers and plugins this project doesn't need: run 'claude mcp list'"
echo "     and 'claude plugin list', then add them to .claude/settings.json as shown in"
echo "     $src/starter/.claude/settings.example.json"
echo "  2. Fill in the repo map in AGENTS.md."
echo "  3. Measure with: $src/bin/token-report --since 7d"
