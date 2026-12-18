# /// script
# requires-python = ">=3.10"
# dependencies = ["mcp>=1.2"]
# ///
"""Measure the token cost of project-knowledge on a repo: tool list, typical answers, and a big doc read whole.

Tokens are counted by Claude itself: each text is sent once to `claude -p` (model haiku) and compared with
an empty baseline, so the numbers are Claude's tokenizer, not an estimate. Costs a few cents per run.

  uv run mcp/project-knowledge/measure.py --root ~/code/repo --read docs/status.md \
      --call 'decisions={"query":"sqlite"}' --call 'search={"query":"TODO"}'

Default calls: rules(), map(). Prints a table; no text of the repo is printed.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


async def collect(root: Path, calls: list[tuple[str, dict]]) -> list[tuple[str, str]]:
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(command=sys.executable, args=[str(HERE / "server.py"), "--root", str(root)])
    out = []
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            tools = (await s.list_tools()).tools
            listing = [t.model_dump(mode="json", by_alias=True, exclude_none=True) for t in tools]  # as sent on the wire
            out.append((f"tool list ({len(tools)} tools)", json.dumps(listing, ensure_ascii=False)))
            for name, args in calls:
                res = await s.call_tool(name, args)
                text = "".join(getattr(c, "text", "") for c in res.content)
                label = f"{name}({', '.join(f'{k}={v!r}' for k, v in args.items())})"
                out.append((label, text))
    return out


def request_tokens(text: str, cwd: str) -> int:
    prompt = "Reply with the single word ok. Ignore everything after this line.\n\n" + text
    r = subprocess.run(
        ["claude", "-p", "--model", "haiku", "--output-format", "json", "--max-turns", "1",
         "--no-session-persistence", "--strict-mcp-config", "--tools", ""],
        input=prompt, capture_output=True, text=True, cwd=cwd, timeout=300,
    )
    u = json.loads(r.stdout).get("usage", {})
    return u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", required=True)
    ap.add_argument("--read", action="append", default=[], help="file (relative to root) an agent would read whole")
    ap.add_argument("--call", action="append", default=[], help='tool call as name={"arg": "value"}')
    a = ap.parse_args()
    root = Path(a.root).expanduser().resolve()
    calls = [("rules", {}), ("map", {})]
    for c in a.call:
        name, _, js = c.partition("=")
        calls.append((name, json.loads(js) if js else {}))
    items = asyncio.run(collect(root, calls))
    items += [(f"read {p} whole", (root / p).read_text(encoding="utf-8", errors="replace")) for p in a.read]
    with tempfile.TemporaryDirectory() as d:
        base = request_tokens("", d)
        print(f"| what | characters | tokens |\n| --- | ---: | ---: |")
        for label, text in items:
            print(f"| {label} | {len(text):,} | {request_tokens(text, d) - base:,} |")


if __name__ == "__main__":
    main()
