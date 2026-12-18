# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.2"]
# ///
"""project-knowledge: read-only MCP server (stdio) with compact access to a repo's knowledge.

Usage: server.py [--root PATH]   (default: the current directory)
No write tools. No network, except `gh` for tickets().
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import knowledge as k  # noqa: E402

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server
from mcp.types import ToolAnnotations

# structured_output=False: no outputSchema and no duplicate structuredContent, text only.
# every tool only reads; tickets() asks GitHub through gh, the rest stays on disk
LOCAL = ToolAnnotations(readOnlyHint=True, openWorldHint=False)
GH = ToolAnnotations(readOnlyHint=True, openWorldHint=True)

INSTRUCTIONS = (
    "Compact, read-only knowledge of this repo. Prefer these tools over reading big docs: "
    "answers are short and point to path:line or #issue; open a file only for the lines you need."
)


def build(root: Path):
    root = root.resolve()
    srv = _Server("project-knowledge", instructions=INSTRUCTIONS)

    @srv.tool(annotations=LOCAL, structured_output=False)
    def rules(section: str = "") -> str:
        """Working rules from AGENTS.md/CLAUDE.md as a short outline (≤60 lines). section: one heading in full."""
        return k.rules(root, section)

    @srv.tool(annotations=LOCAL, structured_output=False)
    def decisions(query: str = "") -> str:
        """ADRs about a file path, an issue (#12) or a topic: number, status, title, one line. Empty: all."""
        return k.decisions(root, query)

    @srv.tool(annotations=LOCAL, structured_output=False)
    def adr(n: str) -> str:
        """One ADR in full, by number (e.g. 3) or file name."""
        return k.adr(root, n)

    @srv.tool(annotations=GH, structured_output=False)
    def tickets(label: str = "", lane: str = "", state: str = "open") -> str:
        """GitHub issues (via gh): number, title, labels. state: open|closed|all. Label 'später' hidden unless asked."""
        return k.tickets(root, label, lane, state)

    @srv.tool(annotations=LOCAL, structured_output=False)
    def search(query: str, glob: str = "") -> str:
        """ripgrep over docs and code: path:line with ±2 lines, max 20 hits. glob e.g. '*.md' or 'src/**'."""
        return k.search(root, query, glob)

    @srv.tool(name="map", annotations=LOCAL, structured_output=False)
    def map_() -> str:
        """Entry map: the important docs, one line each."""
        return k.project_map(root)

    return srv


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", default=".", help="repo root (default: current directory)")
    args = ap.parse_args(argv)
    root = Path(args.root).expanduser()
    if not root.is_dir():
        sys.exit(f"not a directory: {root}")
    build(root).run()


if __name__ == "__main__":
    main()
