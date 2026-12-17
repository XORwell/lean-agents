#!/usr/bin/env python3
"""Print a markdown table (single runs + mean per variant) from bench/results.jsonl."""
import json
import sys
from statistics import mean

rows = [json.loads(line) for line in open(sys.argv[1] if len(sys.argv) > 1 else "bench/results.jsonl") if line.strip()]
cols = ["total", "cache_read", "cache_write", "input", "output", "turns", "seconds", "cost_usd"]


def fmt(v):
    if isinstance(v, float) and v < 100:
        return f"{v:.2f}"
    if isinstance(v, (int, float)) and v >= 10_000:
        return f"{v / 1000:,.0f}k"
    return f"{v:,.0f}" if isinstance(v, (int, float)) else str(v)


print("| variant | run | " + " | ".join(cols) + " | green |")
print("| --- " * (len(cols) + 3) + "|")
for v in sorted({r["variant"] for r in rows}):
    rs = [r for r in rows if r["variant"] == v]
    for r in rs:
        print(f"| {v} | {r['run']} | " + " | ".join(fmt(r.get(c) or 0) for c in cols) + f" | {'yes' if r['green'] else 'no'} |")
    means = [mean(r.get(c) or 0 for r in rs) for c in cols]
    green = sum(r["green"] for r in rs)
    print(f"| **{v}** | mean | " + " | ".join(f"**{fmt(m)}**" for m in means) + f" | {green}/{len(rs)} |")
