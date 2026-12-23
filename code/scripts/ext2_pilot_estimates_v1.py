#!/usr/bin/env python
"""EXT2 pilot v1, A8: estimates from ext1's records (no image is read; file sizes, the status csv and logs only).

  .venv/bin/python scripts/ext2_pilot_estimates_v1.py      -> artifacts/ext2_pilot_estimates_v1.json

ext1 preprocessing actuals: /data1/test/readyneuro/ext1/build/preprocess_status.csv (one row per attempt; `time` is the
end, `seconds` the duration), /data1/test/readyneuro/ext1/logs/ext1_preprocess_v1.log (process count),
artifacts/ext1_pipeline_pilot_result_v1.md (peak RSS; the full ext1 run did not record memory).
Production: affine, the 648 subjects of ext1's final selection, at 8 parallel and at ext1's count (12).
ds007857: sizes only (not fetched); raw from the feasibility candidate table.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import shutil
import statistics as st
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
EXT1 = Path("/data1/test/readyneuro/ext1")
OUT = REPO / "artifacts" / "ext2_pilot_estimates_v1.json"
GB = 1e9


def tree_bytes(p: Path) -> int:
    s = 0
    for r, _, fs in os.walk(p):
        for f in fs:
            fp = os.path.join(r, f)
            if not os.path.islink(fp):
                s += os.path.getsize(fp)
    return s


def main() -> int:
    rows = list(csv.DictReader(open(EXT1 / "build" / "preprocess_status.csv")))
    ok = [r for r in rows if r["status"] == "ok"]
    fail = [r for r in rows if r["status"] != "ok"]
    secs = sorted(float(r["seconds"]) for r in ok)
    ends = [dt.datetime.fromisoformat(r["time"]) for r in rows]
    starts = [e - dt.timedelta(seconds=float(r["seconds"] or 0)) for e, r in zip(ends, rows)]
    wall_h = (max(ends) - min(starts)).total_seconds() / 3600
    ev = sorted([(s.timestamp(), 1) for s in starts] + [(e.timestamp(), -1) for e in ends])
    conc, prev, hours_at = 0, ev[0][0], {}
    for t, d in ev:
        hours_at[conc] = hours_at.get(conc, 0.0) + (t - prev) / 3600
        prev, conc = t, conc + d
    log = (EXT1 / "logs" / "ext1_preprocess_v1.log").read_text(errors="replace").splitlines()
    proc_lines = [(i + 1, l) for i, l in enumerate(log) if "processes" in l and "x 1 thread" in l]
    procs = 12
    ok_h, fail_h = sum(secs) / 3600, sum(float(r["seconds"] or 0) for r in fail) / 3600
    packing = (ok_h + fail_h) / procs / wall_h
    final = [r["shard"] for r in csv.DictReader(open(REPO / "artifacts" / "ext1_results" / "selection" / "final_runs.csv"))]
    by = {r["key"]: float(r["seconds"]) for r in ok}
    h648 = sum(by[k] for k in final) / 3600

    def prod(p: int, ratio: float) -> float:
        return h648 * ratio / p / packing

    raw_ext1 = tree_bytes(EXT1 / "raw")
    shards = sorted((EXT1 / "build" / "shards" / "train" / "native").glob("*.tar"))
    sh_ext1 = sum(p.stat().st_size for p in shards)
    emb = tree_bytes(Path("/data1/test/readyneuro/embeddings/ext1_v1")) + tree_bytes(Path("/data1/test/readyneuro/embeddings/ext1_v1_random_init"))
    cand = next(r for r in csv.DictReader(open(REPO / "artifacts" / "ext2_feasibility" / "catalog_rerun_v1" /
                                               "ext1_unseen_candidate_studies_v1.csv")) if r["accession"] == "ds007857")
    raw_ds = int(cand["snapshot_size_bytes"])
    raw_ds_t1rest = int(cand["eligible_t1_rest_bytes"])
    n_ds = int(cand["n_with_t1w"])
    shard_per_raw = sh_ext1 / raw_ext1
    shard_per_subject = sh_ext1 / len(shards)
    ds_rigid = raw_ds * shard_per_raw
    ds_rigid_upper = shard_per_subject * n_ds
    free = shutil.disk_usage("/data1").free
    aff_lo, aff_hi = 1.0, 1.3          # affine / rigid shard size: feasibility assumption until the pilot measures it
    out = {
        "created": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "ext1_actuals": {
            "process_lines_in_log": proc_lines, "processes_used": procs,
            "note_processes": "the log shows a first start with 10 processes replaced about 1 min later by a start with 12; "
                              "only the 12-process start continued (its 5-min wait lines follow); the status csv shows 12 "
                              "builds at once for most of the run",
            "hours_at_concurrency": {str(k): round(v, 2) for k, v in sorted(hours_at.items())},
            "first_start": min(starts).isoformat(), "last_end": max(ends).isoformat(), "wall_hours": round(wall_h, 2),
            "rows": len(rows), "ok": len(ok), "failed_rows": len(fail),
            "ok_process_hours": round(ok_h, 1), "failed_process_hours": round(fail_h, 1),
            "per_subject_minutes_ok": {"median": round(st.median(secs) / 60, 1), "mean": round(st.mean(secs) / 60, 1),
                                       "p90": round(secs[int(0.9 * len(secs))] / 60, 1), "max": round(max(secs) / 60, 1),
                                       "min": round(min(secs) / 60, 1)},
            "packing_efficiency": round(packing, 3),
            "peak_rss": "not recorded in the full ext1 run; ext1 pipeline pilot (artifacts/ext1_pipeline_pilot_result_v1.md "
                        "line 57): one process peak 15.2 GB (SynthSeg), one subject peak 13.6-19.2 GB"},
        "production_affine_648": {
            "process_hours_648_ext1": round(h648, 1),
            "formula": "hours = (sum of ext1 seconds of the 648) x r / P / packing; r = affine time / ext1 time (the pilot "
                       "measures it: verify -> report_only.extrapolation); r = 1 until then",
            "hours_at_8_parallel_r1": round(prod(8, 1.0), 1), "hours_at_12_parallel_r1": round(prod(12, 1.0), 1),
            "hours_at_8_parallel_r1.2": round(prod(8, 1.2), 1), "hours_at_12_parallel_r1.2": round(prod(12, 1.2), 1),
            "memory_at_8": "8 x 19.2 GB = 154 GB (of 251 GB)", "memory_at_12": "12 x 19.2 GB = 230 GB (of 251 GB)",
            "note": "ext1's per-subject times were measured at 12 in parallel; at 8 they may be shorter (less contention), so "
                    "the 8-parallel figure is on the long side when r = 1"},
        "capacity": {
            "ext1_raw_bytes": raw_ext1, "ext1_shards_bytes": sh_ext1, "ext1_shards_n": len(shards),
            "ext1_embeddings_bytes": emb, "shard_bytes_per_raw_byte": round(shard_per_raw, 4),
            "shard_bytes_per_subject": round(shard_per_subject),
            "ds007857": {"raw_snapshot_bytes": raw_ds, "raw_t1w_rest_bytes": raw_ds_t1rest, "n_with_t1w": n_ds,
                         "shards_rigid_bytes_by_raw_ratio": round(ds_rigid), "shards_rigid_bytes_upper_by_subject": round(ds_rigid_upper),
                         "shards_two_levels_bytes": [round(ds_rigid * (1 + aff_lo)), round(ds_rigid * (1 + aff_hi))],
                         "shards_two_levels_bytes_upper": [round(ds_rigid_upper * (1 + aff_lo)), round(ds_rigid_upper * (1 + aff_hi))]},
            "affine_648_shards_bytes": [round(sh_ext1 * aff_lo), round(sh_ext1 * aff_hi)],
            "affine_ratio_assumed": [aff_lo, aff_hi],
            "total_bytes": [round(sh_ext1 * aff_lo + emb + raw_ds + ds_rigid * (1 + aff_lo)),
                            round(sh_ext1 * aff_hi + emb + raw_ds + ds_rigid * (1 + aff_hi))],
            "total_bytes_upper": round(sh_ext1 * aff_hi + emb + raw_ds + ds_rigid_upper * (1 + aff_hi)),
            "free_bytes_now": free, "limit_0.8_free_now": round(0.8 * free),
            "pilot_scratch_kept_estimate_bytes": [180 * 10**9, 230 * 10**9],
            "limit_0.8_free_after_pilot_scratch": [round(0.8 * (free - 230 * 10**9)), round(0.8 * (free - 180 * 10**9))]},
    }
    OUT.write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps(out, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
