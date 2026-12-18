"""Read-only, compact project knowledge for coding agents. Standard library only.

Every function takes the repo root and returns short text with references
(path:line, #issue) instead of whole files. server.py exposes them over MCP.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

RULE_FILES = ("AGENTS.md", "CLAUDE.md", ".claude/CLAUDE.md")
ADR_DIRS = ("docs/adr", "docs/adrs", "docs/decisions", "adr", "doc/adr")
RULES_MAX_LINES = 60
LINE_MAX = 160
SEARCH_MAX_HITS = 20
SEARCH_CONTEXT = 2
HIDDEN_LABEL = "später"

_ISSUE_RE = re.compile(r"(?<![\w&/])#(\d+)\b")
# path-like tokens: contain a slash or end in a short extension
_PATH_RE = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)+[\w.-]+|[\w-]+\.[A-Za-z]{1,5})(?![\w/])")


def _cut(text: str, n: int = LINE_MAX) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _trim(line: str, n: int = 200) -> str:
    """Shorten a code line but keep its indentation."""
    return line if len(line) <= n else line[: n - 1] + "…"


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _rel(root: Path, path: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


# ---------------------------------------------------------------- rules


def rules(root: Path, section: str = "") -> str:
    """Section outline of AGENTS.md / CLAUDE.md with bullets cut short, or one section in full."""
    seen: set[str] = set()
    out: list[str] = []
    for name in RULE_FILES:
        path = root / name
        text = _read(path)
        if not text.strip() or text.strip() in seen:
            continue
        seen.add(text.strip())
        lines = text.splitlines()
        if section:
            got = _section(lines, section)
            if got is not None:
                start, body = got
                return f"{name}:{start + 1}\n" + "\n".join(body).strip()
            continue
        out.extend(_outline(name, lines))
    if section:
        return f"no section matching {section!r} in {', '.join(RULE_FILES)}"
    if not out:
        return "no AGENTS.md or CLAUDE.md in this repo"
    if len(out) > RULES_MAX_LINES:
        out = out[: RULES_MAX_LINES - 1] + ["… cut; call rules(section=...) for one section in full"]
    return "\n".join(out)


def _outline(name: str, lines: list[str]) -> list[str]:
    nonblank = [ln for ln in lines if ln.strip()]
    if len(nonblank) <= 2 and not any(ln.lstrip().startswith("#") for ln in nonblank):
        return [f"{name}: " + _cut(" ".join(nonblank))]  # pointer file like "Read AGENTS.md"
    out = [f"{name}"]
    in_code = False
    for i, ln in enumerate(lines):
        s = ln.strip()
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code or not s:
            continue
        if s.startswith("#"):
            out.append(f"{s}  ({name}:{i + 1})")
        elif re.match(r"^([-*+]|\d+[.)])\s", s):
            out.append(_cut("- " + re.sub(r"^([-*+]|\d+[.)])\s+", "", s), 120))
    return out


def _section(lines: list[str], wanted: str) -> tuple[int, list[str]] | None:
    wanted = wanted.lower().strip("# ")
    for i, ln in enumerate(lines):
        m = re.match(r"^(#+)\s+(.*)", ln)
        if m and wanted in m.group(2).lower():
            level = len(m.group(1))
            end = len(lines)
            for j in range(i + 1, len(lines)):
                m2 = re.match(r"^(#+)\s", lines[j])
                if m2 and len(m2.group(1)) <= level:
                    end = j
                    break
            return i, lines[i:end]
    return None


# ---------------------------------------------------------------- ADRs


def _adr_dir(root: Path) -> Path | None:
    for d in ADR_DIRS:
        if (root / d).is_dir():
            return root / d
    return None


def _frontmatter(text: str) -> tuple[dict[str, object], str]:
    """Tiny parser for 'key: value' and 'key: [a, b]' / '- item' lists. No YAML dependency."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end < 0:
        return {}, text
    meta: dict[str, object] = {}
    key = None
    for ln in text[4:end].splitlines():
        m = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", ln)
        if m:
            key, val = m.group(1).lower(), m.group(2).strip()
            if val.startswith("[") and val.endswith("]"):
                meta[key] = [v.strip().strip("'\"") for v in val[1:-1].split(",") if v.strip()]
            elif val:
                meta[key] = val.strip("'\"")
            else:
                meta[key] = []
        elif key and re.match(r"^\s+-\s+", ln) and isinstance(meta.get(key), list):
            meta[key].append(re.sub(r"^\s+-\s+", "", ln).strip().strip("'\""))  # type: ignore[union-attr]
    return meta, text[end + 4 :].lstrip("\n")


def _as_list(v: object) -> list[str]:
    if isinstance(v, list):
        return [str(x) for x in v]
    if isinstance(v, str):
        return [x.strip() for x in v.split(",") if x.strip()]
    return []


def _parse_adr(root: Path, path: Path) -> dict:
    text = _read(path)
    meta, body = _frontmatter(text)
    lines = body.splitlines()
    title = str(meta.get("title", "")) or next(
        (re.sub(r"^#+\s*", "", ln).strip() for ln in lines if ln.startswith("#")), path.stem
    )
    title = re.sub(r"^(ADR[- ]?)?\d+[.:)]?\s+", "", title, flags=re.I) or title
    status = str(meta.get("status", ""))
    if not status:
        for i, ln in enumerate(lines):
            m = re.match(r"^\**status\**\s*:\s*(.+)", ln.strip(), re.I)
            if m:
                status = m.group(1)
                break
            if re.match(r"^#+\s*status\s*$", ln.strip(), re.I):
                status = next((x.strip() for x in lines[i + 1 :] if x.strip()), "")
                break
    status = _cut(status.strip("* "), 40) or "?"
    issues = {x.lstrip("#") for x in _as_list(meta.get("issues"))} if "issues" in meta else set(_ISSUE_RE.findall(body))
    if "files" in meta:
        files = {f.strip("`") for f in _as_list(meta.get("files"))}
    else:
        files = {m.strip("`") for m in _PATH_RE.findall(body) if not m.startswith("http")}
    summary = _decision_line(lines)
    m = re.match(r"^(\d+)", path.stem)
    return {
        "n": int(m.group(1)) if m else None,
        "path": _rel(root, path),
        "title": title,
        "status": status,
        "issues": issues,
        "files": files,
        "summary": summary,
        "text": body,
    }


def _decision_line(lines: list[str]) -> str:
    """First sentence of the 'Decision' section, else of the first paragraph after the title."""
    start = None
    for i, ln in enumerate(lines):
        if re.match(r"^#+\s*decision", ln.strip(), re.I):
            start = i + 1
            break
    if start is None:
        start = 1 if lines and lines[0].startswith("#") else 0
    for ln in lines[start:]:
        s = ln.strip()
        if not s or s.startswith("#") or re.match(r"^\**status\**\s*:", s, re.I) or s == "---":
            continue
        s = re.sub(r"^([-*+]|\d+[.)])\s+", "", s)
        return _cut(re.split(r"(?<=[.!?])\s", s, maxsplit=1)[0], 120)
    return ""


def _adrs(root: Path) -> list[dict]:
    d = _adr_dir(root)
    if not d:
        return []
    files = [p for p in sorted(d.glob("*.md")) if p.stem.lower() not in ("readme", "index", "template")]
    return [_parse_adr(root, p) for p in files]


def _adr_label(a: dict) -> str:
    n = f"ADR {a['n']}" if a["n"] is not None else a["path"]
    return _cut(f"{n} [{a['status']}] {a['title']} — {a['path']}" + (f": {a['summary']}" if a["summary"] else ""), 220)


def decisions(root: Path, query: str) -> str:
    """ADRs that concern a file path, an issue (#n) or a topic."""
    all_adrs = _adrs(root)
    if not all_adrs:
        return "no ADR folder found (looked in: " + ", ".join(ADR_DIRS) + ")"
    q = query.strip()
    if not q:
        return "\n".join(_adr_label(a) for a in all_adrs)
    hits: list[dict]
    m = re.fullmatch(r"#?(\d+)", q)
    if m and q.startswith("#"):
        hits = [a for a in all_adrs if m.group(1) in a["issues"]]
        kind = f"issue #{m.group(1)}"
    elif "/" in q or re.search(r"\.[A-Za-z]{1,5}$", q):
        p = q.strip("/").removeprefix("./")
        hits = [a for a in all_adrs if any(_path_match(p, f) for f in a["files"])]
        kind = f"file {p}"
    else:
        words = [w.lower() for w in re.findall(r"\w+", q)]
        scored = []
        for a in all_adrs:
            title, text = a["title"].lower(), a["text"].lower()
            if all(w in title or w in text for w in words):
                scored.append((-sum(w in title for w in words), -sum(text.count(w) for w in words), a["path"], a))
        hits = [s[-1] for s in sorted(scored, key=lambda s: s[:3])]
        kind = f"topic {q!r}"
        if m:  # bare number: also an issue
            hits = [a for a in all_adrs if m.group(1) in a["issues"] and a not in hits] + hits
    if not hits:
        return f"no ADR about {kind} ({len(all_adrs)} ADRs; call decisions('') to list all)"
    return "\n".join(_adr_label(a) for a in hits[:15]) + (f"\n… {len(hits) - 15} more" if len(hits) > 15 else "")


def _path_match(query: str, ref: str) -> bool:
    ref = ref.strip("/").removeprefix("./")
    return query == ref or query.endswith("/" + ref) or ref.endswith("/" + query) or query.startswith(ref + "/")


def adr(root: Path, n: int | str) -> str:
    """One ADR in full, by number or file name."""
    key = str(n).strip().lstrip("#").lower().removeprefix("adr").strip(" -")
    for a in _adrs(root):
        stem = Path(a["path"]).stem.lower()
        if (key.isdigit() and a["n"] == int(key)) or key in (stem, a["path"].lower()):
            return f"{a['path']}\n\n" + _read(root / a["path"]).strip()
    return f"no ADR {n!r}; call decisions('') to list all"


# ---------------------------------------------------------------- tickets


def tickets(root: Path, label: str = "", lane: str = "", state: str = "open", limit: int = 100) -> str:
    """Issues via `gh issue list`: number, title, labels. Label 'später' hidden unless asked for."""
    if state not in ("open", "closed", "all"):
        return "state must be open, closed or all"
    if not shutil.which("gh"):
        return "gh (GitHub CLI) not found"
    cmd = ["gh", "issue", "list", "--state", state, "--limit", str(max(1, min(limit, 500))),
           "--json", "number,title,labels"]
    if label:
        cmd += ["--label", label]
    try:
        r = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"gh failed: {e}"
    if r.returncode != 0:
        return "gh failed: " + _cut(r.stderr.strip() or r.stdout.strip(), 200)
    try:
        issues = json.loads(r.stdout or "[]")
    except json.JSONDecodeError:
        return "gh returned no JSON"
    return format_tickets(issues, label=label, lane=lane)


def format_tickets(issues: list[dict], label: str = "", lane: str = "") -> str:
    lane_l = lane.lower()
    out, hidden = [], 0
    for it in issues:
        names = [lb.get("name", "") for lb in it.get("labels", [])]
        low = [x.lower() for x in names]
        if lane_l and not any(x in (lane_l, f"lane:{lane_l}", f"lane/{lane_l}", f"lane-{lane_l}") for x in low):
            continue
        if HIDDEN_LABEL in low and label.lower() != HIDDEN_LABEL:
            hidden += 1
            continue
        out.append(_cut(f"#{it.get('number')} {it.get('title', '')}" + (f" [{', '.join(names)}]" if names else ""), 200))
    if hidden:
        out.append(f"({hidden} with label '{HIDDEN_LABEL}' hidden; tickets(label='{HIDDEN_LABEL}') shows them)")
    return "\n".join(out) if out else "no issues match"


# ---------------------------------------------------------------- search


def search(root: Path, query: str, glob: str = "") -> str:
    """ripgrep over the repo (respects .gitignore): path:line with ±2 lines, at most 20 hits."""
    if not query:
        return "empty query"
    rg = shutil.which("rg")
    if not rg:
        return "ripgrep (rg) not found"
    base = [rg, "--line-number", "--no-heading", "--color=never", "--smart-case", "--sort=path",
            "--max-columns=300", "--max-count=50"]
    if glob:
        base += ["--glob", glob]
    hits: list[tuple[str, int]] = []
    total = 0
    for fixed in (False, True):
        cmd = base + (["--fixed-strings"] if fixed else []) + ["-e", query, "--", "."]
        try:
            r = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as e:
            return f"rg failed: {e}"
        if r.returncode == 2 and not fixed and not r.stdout:
            continue  # bad regex: retry as plain text
        if r.returncode not in (0, 1):
            return "rg failed: " + _cut(r.stderr.strip(), 200)
        for ln in r.stdout.splitlines():
            m = re.match(r"^(.*?):(\d+):", ln)
            if m:
                total += 1
                if len(hits) < SEARCH_MAX_HITS:
                    hits.append((m.group(1).removeprefix("./"), int(m.group(2))))
        break
    if not hits:
        return f"no hits for {query!r}" + (f" in {glob}" if glob else "")
    return _with_context(root, hits) + (f"\n… {total - len(hits)} more hits; narrow the query or glob" if total > len(hits) else "")


def _with_context(root: Path, hits: list[tuple[str, int]]) -> str:
    blocks: list[str] = []
    by_file: dict[str, list[int]] = {}
    for path, line in hits:
        by_file.setdefault(path, []).append(line)
    for path, lines in by_file.items():
        src = _read(root / path).splitlines()
        lines_set = set(lines)
        # merge overlapping windows
        windows: list[list[int]] = []
        for ln in sorted(lines_set):
            lo, hi = max(1, ln - SEARCH_CONTEXT), min(len(src), ln + SEARCH_CONTEXT)
            if windows and lo <= windows[-1][1] + 1:
                windows[-1][1] = max(windows[-1][1], hi)
            else:
                windows.append([lo, hi])
        for lo, hi in windows:
            first = min(x for x in lines_set if lo <= x <= hi)
            body = [f"{'>' if i in lines_set else ' '}{i:>5}  {_trim(src[i - 1].rstrip())}"
                    for i in range(lo, hi + 1)]
            blocks.append(f"{path}:{first}\n" + "\n".join(x.rstrip() for x in body))
    return "\n".join(blocks)


# ---------------------------------------------------------------- map

MAP_TOP = ("README.md", "AGENTS.md", "CLAUDE.md", "CONTRIBUTING.md", "ARCHITECTURE.md", "SECURITY.md", "CHANGELOG.md")
MAP_MAX = 40


def doc_line(path: Path) -> str:
    """Frontmatter description, else first heading, else first non-empty line."""
    meta, body = _frontmatter(_read(path))
    if meta.get("description"):
        return _cut(str(meta["description"]), 120)
    heading = ""
    for ln in body.splitlines():
        s = ln.strip()
        if not s or s.startswith(("<!--", "[!", "![", "---")):
            continue
        if s.startswith("#"):
            heading = heading or s.lstrip("# ").strip()
            continue
        if heading:
            s = re.sub(r"^([-*+]|\d+[.)])\s+", "", s)
            first = re.split(r"(?<=[.!?])\s", s, maxsplit=1)[0]
            return _cut(f"{heading}: {first}", 120)
        return _cut(s, 120)
    return heading or "(empty)"


def project_map(root: Path) -> str:
    """The entry map: top-level docs and docs/**/*.md, one line each. ADRs collapsed to one line."""
    out: list[str] = []
    seen: set[Path] = set()
    for name in MAP_TOP:
        p = root / name
        if p.is_file():
            seen.add(p)
            out.append(f"{name} — {doc_line(p)}")
    for p in sorted(root.glob("*.md")):
        if p not in seen:
            seen.add(p)
            out.append(f"{p.name} — {doc_line(p)}")
    adr_dir = _adr_dir(root)
    docs = root / "docs"
    if docs.is_dir():
        for p in sorted(docs.rglob("*.md")):
            if adr_dir and adr_dir in p.parents:
                continue
            if any(part.startswith(".") for part in p.relative_to(root).parts):
                continue
            out.append(f"{_rel(root, p)} — {doc_line(p)}")
    if adr_dir:
        n = len(list(adr_dir.glob("*.md")))
        out.append(f"{_rel(root, adr_dir)}/ — {n} decision records; use decisions(query) and adr(n)")
    if not out:
        return "no Markdown docs found"
    if len(out) > MAP_MAX:
        out = out[:MAP_MAX] + [f"… {len(out) - MAP_MAX} more docs; use search(query, glob='*.md')"]
    return "\n".join(out)
