#!/usr/bin/env python3
"""Apply the pre-registered prune rule to the scores.

Usage: score.py prereg.json scores.tsv

prereg.json (written and committed before any run):
  {"conditions": ["A", "B", "C"],            # largest text set first
   "statistic": "median",                    # or "mean"
   "margin": 2,                               # the larger set must win by at least this
   "min_replicates": 3}
scores.tsv: condition<TAB>replicate<TAB>score, one line per graded run.

The larger set is compared with each smaller one. It is kept only if it beats
every smaller set by the margin; otherwise the smallest set that no larger set
beats by the margin wins.
"""
import json, statistics, sys
from collections import defaultdict

def main():
    pre = json.load(open(sys.argv[1], encoding="utf-8"))
    scores = defaultdict(list)
    for line in open(sys.argv[2], encoding="utf-8"):
        parts = line.strip().split("\t")
        if len(parts) == 3 and parts[0] in pre["conditions"]:
            scores[parts[0]].append(float(parts[2]))
    stat = getattr(statistics, pre.get("statistic", "median"))
    margin, need = pre["margin"], pre.get("min_replicates", 3)
    conds = pre["conditions"]
    short = [c for c in conds if len(scores[c]) < need]
    if short:
        sys.exit(f"not enough replicates for {', '.join(short)} (need {need}): no verdict")
    agg = {c: stat(scores[c]) for c in conds}
    print("condition\tn\t" + pre.get("statistic", "median") + "\tscores")
    for c in conds:
        print(f"{c}\t{len(scores[c])}\t{agg[c]:.2f}\t{' '.join(f'{s:g}' for s in scores[c])}")
    keep = conds[-1]
    for c in reversed(conds[:-1]):
        if agg[c] - agg[keep] >= margin:
            keep = c
    print(f"\nrule: a larger set is kept only if its {pre.get('statistic','median')} beats the smaller by >= {margin}")
    for c in conds:
        print(f"{c}: {'KEEP' if c == keep else 'PRUNE'}")

if __name__ == "__main__":
    main()
