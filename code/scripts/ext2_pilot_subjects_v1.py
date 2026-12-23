#!/usr/bin/env python3
"""EXT2 pilot v1, A3: choose the 9 pilot subjects (rule of artifacts/ext2_pilot_criteria_v1.md, "対象").

Input: the ext1 final cohort IDs only (artifacts/ext1_results/selection/final_runs.csv, columns study / subject / shard;
the file has no label column and no other column is read). Per study: subject IDs sorted ascending, the 0-based
floor(n/2)-th; if that is ds004665__003 (its labels were displayed in the feasibility stage), the next one.
Writes artifacts/ext2_pilot_subjects_v1.txt (one shard key per line) and prints the table.
"""
import csv
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FINAL = REPO / "artifacts" / "ext1_results" / "selection" / "final_runs.csv"
OUT = REPO / "artifacts" / "ext2_pilot_subjects_v1.txt"
SKIP = "ds004665__003"

rows = [{k: r[k] for k in ("study", "subject", "shard")} for r in csv.DictReader(open(FINAL))]
assert len(rows) == 648 and len({r["shard"] for r in rows}) == 648
chosen = []
for st in sorted({r["study"] for r in rows}):
    subs = sorted((r for r in rows if r["study"] == st), key=lambda r: r["subject"])
    i = len(subs) // 2
    note = ""
    if subs[i]["shard"] == SKIP:
        i += 1
        note = f"floor(n/2) = {SKIP} -> next"
    chosen.append(subs[i]["shard"])
    print(f"{st}\tn={len(subs)}\tindex={i}\t{subs[i]['shard']}\t{note}")
assert len(chosen) == 9
OUT.write_text("\n".join(chosen) + "\n")
print(f"wrote {OUT}")
