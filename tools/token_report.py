#!/usr/bin/env python3
"""token-report: where do your coding-agent tokens go?

Reads local session logs (stdlib only) and lists the most expensive sessions:
  Claude Code  ~/.claude/projects/*/*.jsonl (+ <session>/subagents/*.jsonl)
  Codex        ~/.codex/sessions/**/*.jsonl
  Kimi         ~/.kimi-code/sessions/*/session_*/agents/*/wire.jsonl

Only these patterns are opened. Auth or credential files are never read.
Unknown or broken lines are skipped silently.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

FORBIDDEN = re.compile(r"auth|credential|token\.json|oauth|secret", re.I)

# Hint thresholds (tokens)
LONG_SESSION_TOTAL = 20_000_000
LONG_SESSION_TURNS = 300
HEAVY_TURN = 150_000
BIG_JUMP = 50_000
CACHE_SHARE = 0.90


@dataclass
class Session:
    agent: str
    session_id: str
    label: str = ""
    input: int = 0          # uncached input
    cache_read: int = 0
    cache_creation: int = 0
    output: int = 0
    turns: int = 0          # model calls
    max_jump: int = 0       # largest context growth between two calls
    first: datetime | None = None
    last: datetime | None = None
    hints: list[str] = field(default_factory=list)
    _prev_ctx: int = 0

    @property
    def total(self) -> int:
        return self.input + self.cache_read + self.cache_creation + self.output

    @property
    def cache_share(self) -> float:
        return self.cache_read / self.total if self.total else 0.0

    @property
    def per_turn(self) -> int:
        return self.total // self.turns if self.turns else 0

    def add(self, inp: int, cread: int, ccreate: int, out: int, ts: datetime | None) -> None:
        self.input += inp
        self.cache_read += cread
        self.cache_creation += ccreate
        self.output += out
        self.turns += 1
        ctx = inp + cread + ccreate
        if self._prev_ctx:
            self.max_jump = max(self.max_jump, ctx - self._prev_ctx)
        self._prev_ctx = ctx
        self.seen(ts)

    def new_context(self) -> None:
        """Next call starts a separate context (other file, subagent)."""
        self._prev_ctx = 0

    def seen(self, ts: datetime | None) -> None:
        if ts is None:
            return
        if self.first is None or ts < self.first:
            self.first = ts
        if self.last is None or ts > self.last:
            self.last = ts

    def finish(self) -> None:
        h = []
        if self.total >= LONG_SESSION_TOTAL or self.turns >= LONG_SESSION_TURNS:
            h.append("long session: one task per session, compact at ~50%, end after the PR")
        if self.per_turn >= HEAVY_TURN:
            h.append("heavy context per turn: compact or start fresh with a short brief")
        if self.max_jump >= BIG_JUMP:
            h.append(f"one call added {fmt(self.max_jump)} tokens: trim tool output (tail, -q, head)")
        if self.cache_share >= CACHE_SHARE and self.turns >= 20:
            h.append(f"{self.cache_share:.0%} is re-read context: shorter sessions save the most")
        self.hints = h

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("_prev_ctx")
        d.update(total=self.total, cache_share=round(self.cache_share, 4), per_turn=self.per_turn,
                 first=self.first.isoformat() if self.first else None,
                 last=self.last.isoformat() if self.last else None)
        return d


# ---------------------------------------------------------------- helpers

def safe_files(paths):
    for p in paths:
        if p.is_file() and not FORBIDDEN.search(p.name):
            yield p


def read_jsonl(path: Path):
    try:
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict):
                    yield rec
    except OSError:
        return


def parse_ts(v) -> datetime | None:
    try:
        if isinstance(v, (int, float)):
            return datetime.fromtimestamp(v / 1000 if v > 1e11 else v, tz=timezone.utc)
        if isinstance(v, str):
            return datetime.fromisoformat(v.replace("Z", "+00:00"))
    except (ValueError, OverflowError, OSError):
        pass
    return None


def num(d: dict, key: str) -> int:
    v = d.get(key) if isinstance(d, dict) else None
    return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


# ---------------------------------------------------------------- parsers

def claude_sessions(home: Path):
    base = home / ".claude" / "projects"
    if not base.is_dir():
        return
    for f in safe_files(sorted(base.glob("*/*.jsonl"))):
        s = Session("claude", f.stem)
        files = [f, *safe_files(sorted((f.parent / f.stem / "subagents").glob("*.jsonl")))]
        seen_ids = set()
        for path in files:
            s.new_context()
            for r in read_jsonl(path):
                if not s.label and isinstance(r.get("cwd"), str):
                    s.label = Path(r["cwd"]).name
                msg = r.get("message")
                if not isinstance(msg, dict) or not isinstance(msg.get("usage"), dict):
                    continue
                mid = msg.get("id") or r.get("requestId") or r.get("uuid")
                if mid in seen_ids:
                    continue
                seen_ids.add(mid)
                u = msg["usage"]
                s.add(num(u, "input_tokens"), num(u, "cache_read_input_tokens"),
                      num(u, "cache_creation_input_tokens"), num(u, "output_tokens"),
                      parse_ts(r.get("timestamp")))
        if s.turns:
            yield s


def codex_sessions(home: Path):
    base = home / ".codex" / "sessions"
    if not base.is_dir():
        return
    for f in safe_files(sorted(base.rglob("*.jsonl"))):
        s = Session("codex", f.stem.removeprefix("rollout-"))
        last_total = None
        for r in read_jsonl(f):
            p = r.get("payload")
            if not isinstance(p, dict):
                continue
            if r.get("type") == "session_meta" and isinstance(p.get("cwd"), str):
                s.label = Path(p["cwd"]).name
            if p.get("type") != "token_count" or not isinstance(p.get("info"), dict):
                continue
            info = p["info"]
            tot = num(info.get("total_token_usage"), "total_tokens")
            if tot == last_total:  # duplicate event
                continue
            last_total = tot
            u = info.get("last_token_usage") or {}
            inp, cached = num(u, "input_tokens"), num(u, "cached_input_tokens")
            cwrite = num(u, "cache_write_input_tokens")
            s.add(max(inp - cached - cwrite, 0), cached, cwrite, num(u, "output_tokens"),
                  parse_ts(r.get("timestamp")))
        if s.turns:
            yield s


def kimi_sessions(home: Path):
    base = home / ".kimi-code" / "sessions"
    if not base.is_dir():
        return
    for sdir in sorted(base.glob("*/session_*")):
        if not sdir.is_dir():
            continue
        s = Session("kimi", sdir.name.removeprefix("session_"),
                    label=sdir.parent.name.removeprefix("wd_").rsplit("_", 1)[0])
        for f in safe_files(sorted(sdir.glob("agents/*/wire.jsonl"))):
            s.new_context()
            for r in read_jsonl(f):
                if r.get("type") != "usage.record" or not isinstance(r.get("usage"), dict):
                    continue
                u = r["usage"]
                s.add(num(u, "inputOther"), num(u, "inputCacheRead"), num(u, "inputCacheCreation"),
                      num(u, "output"), parse_ts(r.get("time")))
        if s.turns:
            yield s


PARSERS = {"claude": claude_sessions, "codex": codex_sessions, "kimi": kimi_sessions}


# ---------------------------------------------------------------- report

def fmt(n: int) -> str:
    for div, unit in ((1e9, "G"), (1e6, "M"), (1e3, "k")):
        if n >= div:
            return f"{n / div:.1f}{unit}"
    return str(n)


def parse_since(v: str) -> datetime:
    m = re.fullmatch(r"(\d+)([dh])", v)
    now = datetime.now(timezone.utc)
    if m:
        n = int(m.group(1))
        return now - (timedelta(days=n) if m.group(2) == "d" else timedelta(hours=n))
    try:
        dt = datetime.fromisoformat(v)
    except ValueError:
        raise argparse.ArgumentTypeError("use YYYY-MM-DD, 7d or 12h")
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def collect(home: Path, agents, since: datetime | None):
    out = []
    for name in agents:
        for s in PARSERS[name](home):
            if since and (s.last is None or s.last < since):
                continue
            s.finish()
            out.append(s)
    out.sort(key=lambda s: s.total, reverse=True)
    return out


def summary(sessions) -> dict:
    tot = sum(s.total for s in sessions)
    cr = sum(s.cache_read for s in sessions)
    by_agent = {}
    for s in sessions:
        by_agent[s.agent] = by_agent.get(s.agent, 0) + s.total
    return {"sessions": len(sessions), "total": tot,
            "cache_share": round(cr / tot, 4) if tot else 0.0, "by_agent": by_agent}


def render(sessions, top: int) -> str:
    sm = summary(sessions)
    lines = [f"{sm['sessions']} sessions, {fmt(sm['total'])} tokens, "
             f"{sm['cache_share']:.0%} re-read context (cache read)  "
             + "  ".join(f"{a}={fmt(t)}" for a, t in sorted(sm["by_agent"].items()))]
    if not sessions:
        return lines[0] + "\n"
    hdr = f"{'#':>2}  {'agent':<6} {'last':<16} {'label':<18} {'total':>7} {'cache%':>6} {'turns':>5} {'tok/turn':>8}"
    lines += ["", hdr, "-" * len(hdr)]
    for i, s in enumerate(sessions[:top], 1):
        last = s.last.astimezone().strftime("%Y-%m-%d %H:%M") if s.last else "-"
        lines.append(f"{i:>2}  {s.agent:<6} {last:<16} {s.label[:18]:<18} {fmt(s.total):>7} "
                     f"{s.cache_share:>6.0%} {s.turns:>5} {fmt(s.per_turn):>8}")
        lines += [f"{'':>4}- {h}" for h in s.hints]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="token-report", description=__doc__.splitlines()[0])
    ap.add_argument("--top", type=int, default=10, help="sessions to list (default 10)")
    ap.add_argument("--since", type=parse_since, help="only sessions active since YYYY-MM-DD, 7d or 12h")
    ap.add_argument("--agent", action="append", choices=sorted(PARSERS), help="limit to agent (repeatable)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument("--home", type=Path, default=Path(os.path.expanduser("~")), help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    sessions = collect(a.home, a.agent or sorted(PARSERS), a.since)
    if a.json:
        json.dump({"summary": summary(sessions), "sessions": [s.to_dict() for s in sessions[:a.top]]},
                  sys.stdout, indent=2)
        sys.stdout.write("\n")
    else:
        sys.stdout.write(render(sessions, a.top))
    return 0


if __name__ == "__main__":
    sys.exit(main())
