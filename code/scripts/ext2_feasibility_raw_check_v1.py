#!/usr/bin/env python3
"""EXT2 feasibility v1, T2-7 / C3: are the raw files that route A needs still on disk for the 648 ext1 subjects?

Read-only. Compares the fetch record (fetch_verification_v2.csv: one row per file with bytes and local_path) with the
files on disk by existence and size only (stat). No hash is recomputed (criteria C3). No label is read: the 648
subjects come from final_runs.csv (study, subject, shard), which has no label column.
Also counts the shards (tar + .done) of the 648 and whether the builder's per-subject scratch (intermediates) is empty.

Output: artifacts/ext2_feasibility/raw_check_v1.json
"""
from __future__ import annotations

import csv
import json
import os
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EXT1 = Path("/data1/test/readyneuro/ext1")
FETCH = EXT1 / "fetch_verification_v2.csv"
FINAL_RUNS = REPO / "artifacts" / "ext1_results" / "selection" / "final_runs.csv"
SHARDS = EXT1 / "build" / "shards" / "train" / "native"
WORK = EXT1 / "build" / "work"
OUT = REPO / "artifacts" / "ext2_feasibility" / "raw_check_v1.json"


def main() -> None:
    included = sorted({(r["study"], r["subject"]) for r in csv.DictReader(open(FINAL_RUNS))})
    shard_of = {(r["study"], r["subject"]): r["shard"] for r in csv.DictReader(open(FINAL_RUNS))}
    inc = set(included)
    rows = list(csv.DictReader(open(FETCH)))
    per_role = Counter()
    missing, size_bad = [], []
    bytes_recorded = bytes_on_disk = 0
    subj_files = Counter()
    study_level = {r["study"] for r in rows if not r["subject"]}
    for r in rows:
        if r["subject"] and (r["study"], r["subject"]) not in inc:
            continue
        if not r["subject"] and r["study"] not in {s for s, _ in inc}:
            continue
        per_role[r["role"]] += 1
        if r["subject"]:
            subj_files[(r["study"], r["subject"])] += 1
        p = Path(r["local_path"])
        rec = int(r["bytes"])
        bytes_recorded += rec
        if not p.exists():
            missing.append(r["key"])
            continue
        size = p.stat().st_size
        bytes_on_disk += size
        if size != rec:
            size_bad.append({"key": r["key"], "recorded": rec, "on_disk": size})
    subj_without_files = [f"{s}/{u}" for s, u in included if subj_files[(s, u)] == 0]
    # T1w and bold per subject (role names as recorded)
    roles_by_subj = {}
    for r in rows:
        if r["subject"] and (r["study"], r["subject"]) in inc:
            roles_by_subj.setdefault((r["study"], r["subject"]), Counter())[r["role"]] += 1
    shards_ok = sum((SHARDS / f"{shard_of[k]}.tar").exists() and (SHARDS / f"{shard_of[k]}.tar.done").exists() for k in included)
    shard_bytes = sum((SHARDS / f"{shard_of[k]}.tar").stat().st_size for k in included if (SHARDS / f"{shard_of[k]}.tar").exists())
    scratch_nonempty = []
    for k in included:
        sc = WORK / shard_of[k] / "scratch"
        if sc.exists() and any(os.scandir(sc)):
            scratch_nonempty.append(shard_of[k])
    out = {
        "n_included_subjects": len(included),
        "n_studies": len({s for s, _ in included}),
        "fetch_record": str(FETCH),
        "files_checked": sum(per_role.values()),
        "files_by_role": dict(per_role),
        "missing": missing,
        "size_mismatch": size_bad,
        "subjects_without_any_recorded_file": subj_without_files,
        "subjects_with_role_counts_min": {role: min(c.get(role, 0) for c in roles_by_subj.values()) for role in per_role if role != "dataset_metadata"},
        "bytes_recorded": bytes_recorded,
        "bytes_on_disk": bytes_on_disk,
        "hash_recomputed": False,
        "shards_tar_and_done_present": shards_ok,
        "shard_bytes_648": shard_bytes,
        "builder_scratch_nonempty_subjects": scratch_nonempty,
        "study_level_metadata_studies": sorted(study_level & {s for s, _ in included}),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k not in ("missing", "size_mismatch")} | {"n_missing": len(missing), "n_size_mismatch": len(size_bad)}, indent=1))


if __name__ == "__main__":
    main()
