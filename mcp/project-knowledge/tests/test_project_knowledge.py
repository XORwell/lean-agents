"""Tests for project-knowledge against tests/fixture/ (a tiny made-up repo).

Run: python3 -m unittest discover -s mcp/project-knowledge/tests -q
The stdio end-to-end test needs the `mcp` package and is skipped without it:
  uv run --with mcp python -m unittest discover -s mcp/project-knowledge/tests -q
"""
import asyncio
import os
import shutil
import stat
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parent
FIX = HERE / "fixture"
sys.path.insert(0, str(PKG))
import knowledge as k  # noqa: E402


class Rules(unittest.TestCase):
    def test_outline_has_sections_with_lines_and_skips_code(self):
        out = k.rules(FIX)
        self.assertIn("## Never  (AGENTS.md:8)", out)
        self.assertIn("- Never push to main; open a PR.", out)
        self.assertNotIn("code block is skipped", out)
        self.assertIn("CLAUDE.md: Read [AGENTS.md]", out)  # pointer file in one line
        self.assertLessEqual(len(out.splitlines()), k.RULES_MAX_LINES)

    def test_one_section_in_full(self):
        out = k.rules(FIX, "never")
        self.assertTrue(out.startswith("AGENTS.md:8"))
        self.assertIn("Never commit secrets", out)
        self.assertNotIn("## Tests", out)

    def test_cap_at_60_lines(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "AGENTS.md").write_text("# R\n" + "".join(f"- rule {i}\n" for i in range(200)))
            out = k.rules(Path(d))
            self.assertEqual(len(out.splitlines()), k.RULES_MAX_LINES)
            self.assertIn("rules(section=", out)

    def test_missing(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn("no AGENTS.md", k.rules(Path(d)))


class Decisions(unittest.TestCase):
    def test_all(self):
        out = k.decisions(FIX, "").splitlines()
        self.assertEqual(len(out), 3)
        self.assertTrue(out[0].startswith("ADR 1 [accepted] SQLite for orders — docs/adr/0001-sqlite-for-orders.md"))
        self.assertIn("ADR 3 [superseded by ADR 4]", out[2])  # status from a '## Status' section

    def test_by_issue_from_frontmatter_and_text(self):
        self.assertIn("ADR 2 [proposed] Payments through one provider", k.decisions(FIX, "#9"))
        out = k.decisions(FIX, "#3")  # '#3' only in the text of ADR 1
        self.assertIn("ADR 1", out)
        self.assertNotIn("ADR 2", out)

    def test_by_file(self):
        self.assertIn("ADR 1", k.decisions(FIX, "src/shop/store.py"))  # heuristic from text
        out = k.decisions(FIX, "src/shop/payment.py")  # frontmatter files
        self.assertIn("ADR 2", out)
        self.assertNotIn("ADR 1", out)
        self.assertIn("no ADR about file", k.decisions(FIX, "src/other.py"))

    def test_by_topic(self):
        self.assertIn("ADR 3", k.decisions(FIX, "cookie"))
        self.assertTrue(k.decisions(FIX, "sqlite").startswith("ADR 1"))
        self.assertIn("no ADR about topic", k.decisions(FIX, "kubernetes"))

    def test_adr_in_full(self):
        out = k.adr(FIX, "2")
        self.assertTrue(out.startswith("docs/adr/0002-payments-via-provider.md"))
        self.assertIn("keep no card data", out)
        self.assertIn("SQLite for orders", k.adr(FIX, "ADR-1"))
        self.assertIn("no ADR", k.adr(FIX, "42"))


class Tickets(unittest.TestCase):
    ISSUES = [
        {"number": 1, "title": "Cart rounding", "labels": [{"name": "bug"}, {"name": "lane:api"}]},
        {"number": 2, "title": "Dark mode", "labels": [{"name": "später"}]},
        {"number": 3, "title": "Docs", "labels": []},
    ]

    def test_format_hides_spaeter(self):
        out = k.format_tickets(self.ISSUES)
        self.assertIn("#1 Cart rounding [bug, lane:api]", out)
        self.assertIn("#3 Docs", out)
        self.assertNotIn("Dark mode", out)
        self.assertIn("1 with label 'später' hidden", out)
        self.assertIn("#2 Dark mode", k.format_tickets(self.ISSUES, label="später"))

    def test_lane(self):
        out = k.format_tickets(self.ISSUES, lane="api")
        self.assertEqual(out, "#1 Cart rounding [bug, lane:api]")

    def test_calls_gh_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d, "args")
            gh = Path(d, "gh")
            gh.write_text(f'#!/bin/sh\necho "$@" > {log}\necho \'[{{"number":5,"title":"T","labels":[]}}]\'\n')
            gh.chmod(gh.stat().st_mode | stat.S_IEXEC)
            old = os.environ["PATH"]
            os.environ["PATH"] = d + os.pathsep + old
            try:
                out = k.tickets(FIX, label="bug", state="all")
            finally:
                os.environ["PATH"] = old
            self.assertEqual(out, "#5 T")
            self.assertTrue(log.read_text().startswith("issue list --state all"))
            self.assertIn("--label bug", log.read_text())
        self.assertIn("state must be", k.tickets(FIX, state="weird"))


@unittest.skipUnless(shutil.which("rg"), "ripgrep not installed")
class Search(unittest.TestCase):
    def test_hit_with_context_and_indentation(self):
        out = k.search(FIX, "TODO")
        self.assertIn("src/shop/payment.py:2", out)
        self.assertIn(">    2      # TODO: call the provider", out)
        self.assertIn("     1  def charge(amount_cents):", out)

    def test_bad_regex_falls_back_to_text(self):
        self.assertIn("src/shop/store.py:4", k.search(FIX, "open_store("))

    def test_glob_and_no_hits(self):
        out = k.search(FIX, "SQLite", glob="*.md")
        self.assertIn("docs/adr/0001-sqlite-for-orders.md:1", out)
        self.assertFalse([ln for ln in out.splitlines() if ln.startswith("src/")])
        self.assertIn("no hits", k.search(FIX, "zebra-unicorn"))

    def test_max_20_hits(self):
        with tempfile.TemporaryDirectory() as d:
            Path(d, "a.txt").write_text("needle\n" * 30)
            out = k.search(Path(d), "needle")
            self.assertEqual(sum(1 for ln in out.splitlines() if ln.startswith(">")), 20)
            self.assertIn("10 more hits", out)


class Map(unittest.TestCase):
    def test_map(self):
        out = k.project_map(FIX)
        self.assertTrue(out.startswith("README.md — Demo Shop: A tiny shop used as a test fixture."))
        self.assertIn("docs/status.md — What works today and what is next.", out)  # frontmatter description
        self.assertIn("docs/adr/ — 3 decision records", out)
        self.assertNotIn("0001-sqlite", out)


try:  # the repo's own mcp/ folder is a namespace package without ClientSession
    from mcp import ClientSession  # noqa: F401
    HAVE_MCP = True
except ImportError:
    HAVE_MCP = False


@unittest.skipUnless(HAVE_MCP, "mcp package not installed")
class Stdio(unittest.TestCase):
    """Starts server.py over stdio like an agent would, lists tools and calls two."""

    def test_end_to_end(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def run():
            params = StdioServerParameters(command=sys.executable, args=[str(PKG / "server.py"), "--root", str(FIX)])
            async with stdio_client(params) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    tools = sorted(t.name for t in (await s.list_tools()).tools)
                    res = await s.call_tool("decisions", {"query": "#7"})
                    res2 = await s.call_tool("map", {})
                    return tools, res.content[0].text, res2.content[0].text

        tools, dec, mp = asyncio.run(run())
        self.assertEqual(tools, ["adr", "decisions", "map", "rules", "search", "tickets"])
        self.assertIn("ADR 2 [proposed]", dec)
        self.assertIn("README.md", mp)


if __name__ == "__main__":
    unittest.main()
