"""Tests for tools/token_report.py with synthetic fixtures. Run: python3 -m unittest -q"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
import token_report as tr  # noqa: E402


def write_jsonl(path: Path, records):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w") as fh:
        for r in records:
            fh.write(r if isinstance(r, str) else json.dumps(r))
            fh.write("\n")


def claude_msg(mid, inp, cread, ccreate, out, ts="2026-12-01T10:00:00Z"):
    return {"type": "assistant", "timestamp": ts, "cwd": "/tmp/demo-repo",
            "message": {"id": mid, "usage": {"input_tokens": inp, "cache_read_input_tokens": cread,
                                             "cache_creation_input_tokens": ccreate, "output_tokens": out}}}


def codex_tc(total, inp, cached, out, ts="2026-12-02T10:00:00Z"):
    u = {"input_tokens": inp, "cached_input_tokens": cached, "cache_write_input_tokens": 0,
         "output_tokens": out, "total_tokens": inp + out}
    return {"timestamp": ts, "type": "event_msg",
            "payload": {"type": "token_count", "info": {"total_token_usage": {"total_tokens": total},
                                                        "last_token_usage": u}}}


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        h = self.home
        # Claude: duplicated message id (streamed blocks), one broken line, one subagent file
        proj = h / ".claude/projects/-tmp-demo-repo"
        write_jsonl(proj / "s1.jsonl", [
            {"type": "user", "message": {"content": "hi"}},
            claude_msg("m1", 10, 1000, 500, 50),
            claude_msg("m1", 10, 1000, 500, 50),
            "{broken json",
            claude_msg("m2", 5, 80_000, 100, 20, ts="2026-12-01T11:00:00Z"),
        ])
        write_jsonl(proj / "s1/subagents/agent-a.jsonl", [claude_msg("m3", 1, 100, 0, 9)])
        # Codex: meta, null info, duplicate token_count
        write_jsonl(h / ".codex/sessions/2026/12/02/rollout-x.jsonl", [
            {"type": "session_meta", "payload": {"cwd": "/tmp/other"}},
            {"type": "event_msg", "payload": {"type": "token_count", "info": None}},
            codex_tc(1100, 1000, 600, 100),
            codex_tc(1100, 1000, 600, 100),
            codex_tc(3300, 2000, 1500, 200),
        ])
        # Kimi: usage.record in main and subagent wire files
        sdir = h / ".kimi-code/sessions/wd_demo_abc123/session_k1/agents"
        rec = {"type": "usage.record", "time": 1796200000000,
               "usage": {"inputOther": 100, "output": 10, "inputCacheRead": 900, "inputCacheCreation": 0}}
        write_jsonl(sdir / "main/wire.jsonl", [{"type": "turn.prompt"}, rec])
        write_jsonl(sdir / "agent-0/wire.jsonl", [rec])
        # Auth files must never be opened
        write_jsonl(h / ".codex/sessions/auth.jsonl", [codex_tc(9, 9, 0, 9)])
        (h / ".kimi-code/credentials").mkdir(parents=True)

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            tr.main(["--home", str(self.home), *args])
        return buf.getvalue()


class TestParsers(Fixture):
    def test_claude_dedupes_and_includes_subagents(self):
        [s] = list(tr.claude_sessions(self.home))
        self.assertEqual(s.turns, 3)
        self.assertEqual(s.input, 16)
        self.assertEqual(s.cache_read, 81_100)
        self.assertEqual(s.cache_creation, 600)
        self.assertEqual(s.output, 79)
        self.assertEqual(s.label, "demo-repo")
        self.assertGreaterEqual(s.max_jump, 78_000)

    def test_codex_skips_duplicates_and_splits_cache(self):
        [s] = list(tr.codex_sessions(self.home))
        self.assertEqual(s.session_id, "x")
        self.assertEqual(s.turns, 2)
        self.assertEqual(s.cache_read, 2100)
        self.assertEqual(s.input, 900)
        self.assertEqual(s.output, 300)
        self.assertEqual(s.label, "other")

    def test_kimi_sums_all_agents(self):
        [s] = list(tr.kimi_sessions(self.home))
        self.assertEqual((s.turns, s.total), (2, 2020))
        self.assertEqual(s.label, "demo")

    def test_missing_dirs_are_fine(self):
        empty = Path(self.tmp.name) / "nothing"
        self.assertEqual(tr.collect(empty, sorted(tr.PARSERS), None), [])


class TestReport(Fixture):
    def test_sorted_by_total_and_hints(self):
        ss = tr.collect(self.home, sorted(tr.PARSERS), None)
        self.assertEqual([s.agent for s in ss], ["claude", "codex", "kimi"])
        self.assertTrue(any("trim tool output" in h for h in ss[0].hints))

    def test_json_top_and_since(self):
        d = json.loads(self.run_cli("--json", "--top", "1"))
        self.assertEqual(d["summary"]["sessions"], 3)
        self.assertEqual(len(d["sessions"]), 1)
        self.assertEqual(d["sessions"][0]["agent"], "claude")
        d = json.loads(self.run_cli("--json", "--since", "2026-12-02"))
        self.assertEqual(sorted(s["agent"] for s in d["sessions"]), ["codex", "kimi"])

    def test_agent_filter_and_text(self):
        out = self.run_cli("--agent", "kimi")
        self.assertIn("1 sessions", out)
        self.assertIn("kimi", out)
        self.assertNotIn("claude", out)

    def test_hint_thresholds(self):
        s = tr.Session("claude", "big")
        for _ in range(400):
            s.add(0, 200_000, 0, 100, None)
        s.finish()
        text = " ".join(s.hints)
        self.assertIn("long session", text)
        self.assertIn("heavy context", text)
        self.assertIn("re-read context", text)

    def test_since_parsing(self):
        self.assertIsNotNone(tr.parse_since("7d").tzinfo)
        self.assertIsNotNone(tr.parse_since("2026-01-01").tzinfo)

    def test_fmt(self):
        self.assertEqual(tr.fmt(63_000_000), "63.0M")
        self.assertEqual(tr.fmt(999), "999")


if __name__ == "__main__":
    unittest.main()
