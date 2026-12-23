#!/usr/bin/env python
"""ext1 stage memory probe v1 (instruction CC_instruction_ext1_select_oom_fix_v1.md, D3.5). Diagnostic only; writes
only measure JSON files under /data1/test/readyneuro/ext1/diag/stage_memory_v1/ (no feature values, no results).

  features --n N          (.venv)       v3 compute_features on the N ext1 subjects of the select probe (v3_n<N>);
                                        records memory/time and array shapes only, the values are discarded
  analyze-synthetic       (b31-probe)   the analyze stage's computations (v3 functions: H1 probes in 8 processes, H2,
      --n 648 --h1-sets 8 --perms 50    H3, U1, U2) on SYNTHETIC data of the ext1 size (21 feature sets: 18 x 1024,
                                        D2 18, Q1 2 x 648); --h1-sets limits the H1 probes (one pool wave = peak),
                                        --perms the permutations (time scales linearly; memory does not)
Run inside a memory-limited scope (systemd-run --user --scope -p MemoryMax=32G -p MemorySwapMax=0 ...).
"""

from __future__ import annotations

import argparse
import json
import resource
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
DIAG = Path("/data1/test/readyneuro/ext1/diag/stage_memory_v1")
SEL_PROBE = Path("/data1/test/readyneuro/ext1/diag/select_memory_v1")


def own_cgroup() -> Path:
    line = [x for x in Path("/proc/self/cgroup").read_text().splitlines() if x.startswith("0::")][0]
    return Path("/sys/fs/cgroup") / line[3:].lstrip("/")


def cg(name: str):
    p = own_cgroup() / name
    return p.read_text().strip() if p.exists() else None


def require_scope():
    if cg("memory.max") in (None, "max") or cg("memory.swap.max") != "0":
        sys.exit(f"refusing: not inside a memory-limited scope without swap ({own_cgroup()})")


def mem() -> dict:
    stat = dict(x.split() for x in (cg("memory.stat") or "").splitlines() if x)
    return {"self_ru_maxrss_gib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 3),
            "children_ru_maxrss_gib": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 2**20, 3),
            "cgroup_peak_gib": round(int(cg("memory.peak")) / 2**30, 3), "cgroup_file_gib": round(int(stat.get("file", 0)) / 2**30, 3),
            "cgroup_memory_max": cg("memory.max"), "memory_events": cg("memory.events")}


def write(name: str, rec: dict):
    out = DIAG / f"{name}.json"
    if out.exists():
        sys.exit(f"{out} exists")
    DIAG.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=1, default=str))
    print(json.dumps(rec, indent=1, default=str))


def cmd_features(n: int):
    import ext1_analysis_v3 as a
    plan = a._plan(SEL_PROBE / f"v3_n{n}" / "selection", "ext1", None)
    t0 = time.time()
    order, f = a.compute_features(plan, a.SHARDS)
    rec = {"stage": "features (v3 compute_features)", "n_subjects": len(order), "wall_seconds": round(time.time() - t0, 1),
           "shapes": {k: list(v.shape) for k, v in f.items() if hasattr(v, "shape")}, **mem()}
    del f
    write(f"features_n{n}", rec)


def cmd_analyze_synthetic(n: int, h1_sets: int, perms: int, sep: float = 0.8):
    import numpy as np
    from concurrent.futures import ProcessPoolExecutor

    import b31_posthoc_set3_v1 as s3
    import ext1_analysis_v3 as a

    rng = np.random.default_rng(20261207)
    studies = [f"ds{i:06d}" for i in range(9)]
    rows = [{"study": studies[i % 9], "subject": f"sub-{i:04d}", "sex": "F" if rng.random() < 0.5 else "M"} for i in range(n)]
    rows.sort(key=lambda r: (r["study"], r["subject"]))
    keys = [(r["study"], r["subject"]) for r in rows]
    labels = [k[0] for k in keys]
    lab_idx = np.array([studies.index(s) for s in labels])
    outer = a.outer_folds(rows)

    def synth(d):
        centers = rng.normal(size=(9, d))
        return rng.normal(size=(n, d)) + sep * centers[lab_idx]
    sets = [{"name": f"ckpt{i}", "group": "pretrained", "scale": i // 2, "X": synth(1024).astype(np.float32)} for i in range(13)]
    sets += [{"name": f"random_init/seed{s}", "group": "random_init", "scale": None, "X": synth(1024).astype(np.float32)} for s in a.SEEDS]
    sets += [{"name": "D2", "group": "D2", "scale": None, "X": synth(18)},
             {"name": "Q1_absolute", "group": "Q1", "scale": None, "X": synth(648)},
             {"name": "Q1_normalized", "group": "Q1", "scale": None, "X": synth(648)}]
    t, rec = {}, {"stage": "analyze (v3 functions) on synthetic data", "n_subjects": n, "n_studies": 9, "n_feature_sets": len(sets),
                  "h1_sets_run": h1_sets, "perms": perms, "separation": sep, "perms_in_real_run": a.N_PERM}
    t0 = time.time()
    with ProcessPoolExecutor(8) as pool:
        h1 = dict(pool.map(a._probe_job, [(f["name"], f["X"], keys, labels, outer, rows) for f in sets[:h1_sets]]))
    t["H1_probes"] = round(time.time() - t0, 1)
    rec["H1_balanced_accuracy_synthetic"] = {k: round(v["balanced_accuracy"], 3) for k, v in h1.items()}
    rec["after_H1"] = mem()
    st = np.array(labels, dtype=object)
    sex = np.array([r["sex"] for r in rows], dtype=object)
    t0 = time.time()
    p2 = s3.within_study_perms(st, np.isin(sex, ["F", "M"]), perms, a.SEED_H2)
    for f in sets:
        s3.u5_run(f["X"], st, sex, p2)
    t["H2"] = round(time.time() - t0, 1)
    t0 = time.time()
    targets = {s: ("Siemens" if i % 3 == 0 else "GE" if i % 3 == 1 else "Philips") for i, s in enumerate(studies)}
    p3 = s3.u4_study_perms(len(targets), perms, a.SEED_H3)
    for f in sets:
        s3.u4_run(f["X"], st, targets, p3)
    t["H3"] = round(time.time() - t0, 1)
    t0 = time.time()
    p1 = [rng.permutation(n) for _ in range(perms)]
    for f in sets:
        s3.r2_study(f["X"], labels, p1)
    t["U1"] = round(time.time() - t0, 1)
    t0 = time.time()
    for f in sets:
        for m in (1, 2, 3, 4):
            a.fewshot_ext1(f["X"], keys, labels, outer, m)
    t["U2"] = round(time.time() - t0, 1)
    scale = a.N_PERM / perms
    rec["seconds"] = t
    rec["seconds_extrapolated_to_real_run"] = {"H1_probes (21 sets, 8 processes)": round(t["H1_probes"] * -(-len(sets) // 8) / -(-h1_sets // 8), 0),
                                               "H2": round(t["H2"] * scale, 0), "H3": round(t["H3"] * scale, 0),
                                               "U1": round(t["U1"] * scale, 0), "U2": t["U2"]}
    rec["end"] = mem()
    write(f"analyze_synthetic_n{n}_h1sets{h1_sets}_perms{perms}" + ("" if sep == 0.8 else f"_sep{sep:g}"), rec)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["features", "analyze-synthetic"])
    ap.add_argument("--n", type=int, default=648)
    ap.add_argument("--h1-sets", type=int, default=8)
    ap.add_argument("--perms", type=int, default=50)
    ap.add_argument("--sep", type=float, default=0.8, help="study separation of the synthetic data")
    x = ap.parse_args()
    require_scope()
    if x.cmd == "features":
        cmd_features(x.n)
    else:
        cmd_analyze_synthetic(x.n, x.h1_sets, x.perms, x.sep)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
