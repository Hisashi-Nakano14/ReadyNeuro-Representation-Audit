#!/usr/bin/env python
"""ext1 analyze-stage rehearsal v1 on SYNTHETIC features (instruction CC_instruction_ext1_analyze_fix_v1.md, F3).

Real inputs used as they are: the selection (artifacts/ext1_results/selection: cohort, retained studies, runs, K18
clips), the cohort table (sex), the folds (computed by the analysis code), the ext1 metadata for Manufacturer (the raw
mirror's *_bold.json), and the saved extraction verification report (read by cmd_analyze; copied, not changed).
SYNTHETIC (seeded random numbers, same shapes/dtypes/file layout as the real ones): the clip embeddings of the 13
checkpoints and the 5 random-init seeds (clips/<shard>.npz with block_index, start/end_frame, in_K18, in_K16, mean1024),
D2 (n x 18), Q1_absolute and Q1_normalized (n x 648), subject_order.csv. The real embeddings and features are never read.

  make-inputs   writes the synthetic inputs under DIAG/synthetic_inputs/ (refuses if they exist)
  run           in the analysis environment (b31-probe), inside the analyze stage's scope:
                  ext1_analysis_v4 is imported; only its input/output locations are re-pointed
                    EMB, EMB_RANDOM, FEAT -> the synthetic inputs;  RES -> DIAG/SYNTHETIC_results/
                  then the unchanged entry point ext1_analysis_v4.main(["analyze"]) runs (folds, H1, H2, H3, U1, U2,
                  decision, write_once). The result file is renamed ext1_results_v1.SYNTHETIC_REHEARSAL.json; the real
                  result location (artifacts/ext1_results/) is checked to be untouched.
  run --repeat  the same, a second time, into DIAG/SYNTHETIC_results_repeat/ (same synthetic inputs)
  compare       the two result files must be equal in every value except the run's own time fields ("seconds",
                "created"): the analysis is deterministic (seeded permutations, hash folds, lbfgs) -> the rerun on
                the real features gives the values the failed 2026-12-07 attempt computed in memory; writes
                artifacts/ext1_analyze_fix_records/rehearsal_repeat_compare_v1.json
  check         checks that the result file has every item that CC_instruction_ext1_results_recording_v1.md R2 needs,
                and writes artifacts/ext1_analyze_fix_records/rehearsal_v1.json (time, memory, checks)

Launch of `run` (as the chain launches analyze; same environment variables; MemoryMax 8 GiB = the analyze stage limit):
  systemd-run --user --scope --quiet --unit=ext1-rehearsal-analyze-<time> -p MemoryMax=8G -p MemorySwapMax=0 \
    env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= \
    /data1/test/venvs/b31-probe/bin/python scripts/ext1_analyze_rehearsal_v1.py run
"""

from __future__ import annotations

import csv
import json
import resource
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
DIAG = Path("/data1/test/readyneuro/ext1/diag/analyze_rehearsal_v1")
SYN = DIAG / "synthetic_inputs"
SYN_EMB, SYN_RANDOM, SYN_FEAT = SYN / "embeddings", SYN / "embeddings_random_init", SYN / "baselines"
SYN_RES = DIAG / "SYNTHETIC_results"
OUT_NAME = "ext1_results_v1.SYNTHETIC_REHEARSAL.json"
RECORD = REPO / "artifacts" / "ext1_analyze_fix_records" / "rehearsal_v1.json"
SEED = 20261208


def own_cgroup() -> Path:
    line = [x for x in Path("/proc/self/cgroup").read_text().splitlines() if x.startswith("0::")][0]
    return Path("/sys/fs/cgroup") / line[3:].lstrip("/")


def cg(name: str):
    p = own_cgroup() / name
    return p.read_text().strip() if p.exists() else None


def cmd_make_inputs():
    import numpy as np

    import b31_posthoc_set2_v1 as s2
    import ext1_analysis_v4 as a

    if SYN.exists():
        sys.exit(f"{SYN} exists")
    for real in (a.EMB, a.EMB_RANDOM, a.FEAT):
        assert not SYN.resolve().is_relative_to(real.resolve())
    sel = json.loads((a.SEL / "selection.json").read_text())
    runs, k18, k16 = a._plan(a.SEL, "ext1", sel["retained_studies"])
    keys, labels, rows = a.analysed()
    rng = np.random.default_rng(SEED)
    studies = sorted(set(labels))
    shard_of = {(r["study"], r["subject"]): r["shard"] for r in runs}
    sex_of = {(r["study"], r["subject"]): r["sex"] for r in rows}
    models = [SYN_EMB / c["id"] for c in s2.plan13()] + [SYN_RANDOM / f"seed{s}" / a.ARCH for s in a.SEEDS]
    t0 = time.time()
    n_files = 0
    for mi, d in enumerate(models):
        (d / "clips").mkdir(parents=True)
        sep = 0.05 + 0.02 * mi                                       # study separation differs between the models
        centers = {s: rng.normal(size=1024) for s in studies}
        sexdir = rng.normal(size=1024)
        for k in keys:
            sh = shard_of[k]
            b18 = [int(c["block_index"]) for c in k18[sh]]
            b16 = [int(c["block_index"]) for c in k16.get(sh, [])]
            union = sorted(set(b18) | set(b16))
            base = sep * centers[k[0]] + 0.03 * (1 if sex_of[k] == "F" else -1) * sexdir + rng.normal(size=1024)
            mean1024 = (base + rng.normal(scale=0.5, size=(len(union), 1024))).astype(np.float32)
            bi = np.array(union, dtype=np.int64)
            np.savez(d / "clips" / f"{sh}.npz", block_index=bi, start_frame=bi * 16, end_frame=bi * 16 + 16,
                     in_K18=np.array([b in b18 for b in union]), in_K16=np.array([b in b16 for b in union]), mean1024=mean1024)
            n_files += 1
    SYN_FEAT.mkdir(parents=True)
    order = sorted(keys, key=lambda k: (k[1], k[0]), reverse=True)  # a different order than `keys`: the index map is used
    n = len(order)
    lab_c = {s: i for i, s in enumerate(studies)}

    def synth(dim, sep):
        c = rng.normal(size=(len(studies), dim))
        return np.stack([rng.normal(size=dim) + sep * c[lab_c[k[0]]] for k in order]).astype(np.float64)
    np.save(SYN_FEAT / "D2.npy", synth(18, 0.3))
    np.save(SYN_FEAT / "Q1_absolute.npy", synth(648, 0.08))
    np.save(SYN_FEAT / "Q1_normalized.npy", synth(648, 0.08))
    with open(SYN_FEAT / "subject_order.csv", "w", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerows([("study", "subject"), *order])
    (SYN_FEAT / "features_qc.json").write_text(json.dumps({"SYNTHETIC": True, "n_subjects": n}, indent=1))
    man = {"SYNTHETIC": True, "seed": SEED, "n_subjects": n, "n_studies": len(studies), "n_models": len(models),
           "n_npz_files": n_files, "shapes": {"mean1024 per shard": "[n_blocks (K18 u K16), 1024] float32",
                                               "D2": [n, 18], "Q1_absolute": [n, 648], "Q1_normalized": [n, 648]},
           "real_inputs_read": ["artifacts/ext1_results/selection/*", "artifacts/ext1_cohort_subjects_v1.csv"],
           "seconds": round(time.time() - t0, 1)}
    (SYN / "SYNTHETIC_INPUTS_MANIFEST.json").write_text(json.dumps(man, indent=1))
    print(json.dumps(man, indent=1))


def cmd_run():
    import ext1_analysis_v4 as a

    global SYN_RES
    if "--repeat" in sys.argv[2:]:
        SYN_RES = DIAG / "SYNTHETIC_results_repeat"
    if cg("memory.max") in (None, "max") or cg("memory.swap.max") != "0":
        sys.exit(f"refusing: not inside a memory-limited scope without swap ({own_cgroup()})")
    real_out = a.RES / "ext1_results_v1.json"
    real_before = sorted(p.name for p in a.RES.iterdir())
    assert not real_out.exists()
    if SYN_RES.exists():
        sys.exit(f"{SYN_RES} exists")
    SYN_RES.mkdir(parents=True)
    ptr = (a.RES / "extraction_verification.latest").read_text().strip()
    shutil.copy2(a.RES / ptr, SYN_RES / ptr)                         # read by cmd_analyze (all_ok); a copy
    shutil.copy2(a.RES / "extraction_verification.latest", SYN_RES / "extraction_verification.latest")
    a.EMB, a.EMB_RANDOM, a.FEAT, a.RES = SYN_EMB, SYN_RANDOM, SYN_FEAT, SYN_RES
    t0 = time.time()
    rc = a.main(["analyze"])
    wall = time.time() - t0
    (SYN_RES / "ext1_results_v1.json").rename(SYN_RES / OUT_NAME)
    stat = dict(x.split() for x in (cg("memory.stat") or "").splitlines() if x)
    run = {"return_code": rc, "wall_seconds": round(wall, 1), "unit": own_cgroup().name, "memory_max": cg("memory.max"),
           "memory_swap_max": cg("memory.swap.max"), "cgroup_peak_gib": round(int(cg("memory.peak")) / 2**30, 3),
           "cgroup_file_gib_at_end": round(int(stat.get("file", 0)) / 2**30, 3), "memory_events": cg("memory.events"),
           "self_ru_maxrss_gib": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 3),
           "children_ru_maxrss_gib": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 2**20, 3),
           "real_results_folder_unchanged": sorted(p.name for p in (REPO / "artifacts" / "ext1_results").iterdir()) == real_before,
           "real_result_file_absent": not (REPO / "artifacts" / "ext1_results" / "ext1_results_v1.json").exists(),
           "result_file": str(SYN_RES / OUT_NAME)}
    (SYN_RES / "run_measure.json").write_text(json.dumps(run, indent=1))
    print(json.dumps(run, indent=1))


def cmd_check():
    import b31_posthoc_set2_v1 as s2
    import ext1_analysis_v4 as a

    r = json.loads((SYN_RES / OUT_NAME).read_text())
    run = json.loads((SYN_RES / "run_measure.json").read_text())
    ck = [c["id"] for c in s2.plan13()]
    seeds = [f"random_init/seed{s}" for s in a.SEEDS]
    sets = ck + seeds + ["D2", "Q1_absolute", "Q1_normalized"]
    sel = json.loads((a.SEL / "selection.json").read_text())
    c = []

    def need(what, ok):
        c.append({"item": what, "ok": bool(ok)})
    # R2-1 decision
    need("R2-1 H1 label", r["H1"]["label"] in ("H1 CONFIRMED", "H1 NOT CONFIRMED"))
    need("R2-1 H2 label", r["H2"]["label"] in ("H2 CONFIRMED", "H2 NOT CONFIRMED"))
    need("R2-1 ASYMMETRY label", r["ASYMMETRY"] in ("ASYMMETRY CONFIRMED", "ASYMMETRY NOT CONFIRMED"))
    # R2-2 cohort
    need("R2-2 n_subjects", r["n_subjects"] == len(a.analysed()[0]))
    need("R2-2 studies", len(r["studies"]) == len(sel["retained_studies"]))
    need("R2-2 subjects_per_study_sex (F/M per study)", all(set(v) == {"F", "M"} for v in r["subjects_per_study_sex"].values())
         and sum(v["F"] + v["M"] for v in r["subjects_per_study_sex"].values()) == r["n_subjects"])
    need("R2-2 exclusions (selection.json / excluded.csv, not the result file)", (a.SEL / "excluded.csv").exists() and "retained_studies" in sel)
    # R2-3 H1
    ba = r["H1"]["balanced_accuracy"]
    need("R2-3 H1 BA of the 13 checkpoints, 5 seeds, D2, Q1 x2", all(s in ba and "balanced_accuracy" in ba[s] for s in sets))
    need("R2-3 random-init 5-seed mean", isinstance(r["H1"]["random_init_mean"], float))
    need("R2-3 counts a/b/c of 13", set(r["H1"]["counts"]) == {"a", "b", "c"} and set(r["H1"]["per_checkpoint"]) == set(ck))
    # R2-4 H2
    p2 = r["H2"]["per_feature_set"]
    need("R2-4 D2 sex BA and p", "balanced_accuracy_pooled" in p2["D2"] and "p_permutation" in p2["D2"])
    need("R2-4 13 checkpoints sex BA (difference to D2 computable)", all("balanced_accuracy_pooled" in p2[x] for x in ck))
    need("R2-4 condition (a) and (b) count", isinstance(r["H2"]["a"], bool) and isinstance(r["H2"]["b_count"], int)
         and set(r["H2"]["b_per_checkpoint"]) == set(ck))
    # R2-5 H3 and descriptive
    need("R2-5 H3 manufacturer by study + targets", set(r["H3"]["manufacturer_by_study"]) == set(r["studies"]) and "targets" in r["H3"])
    need("R2-5 H3 per feature set BA, p, reading (if >= 2 classes)",
         (len(set(r["H3"]["targets"].values())) < 2) or all({"balanced_accuracy", "p_permutation", "reading"} <= set(r["H3"]["per_feature_set"][s]) for s in sets))
    need("R2-5 descriptive: 13 checkpoint values + seed mean per scale", len(r["H1"]["scale_seed_mean_pretrained"]) >= 1)
    need("R2-5 descriptive: U2 few-shot m=1..4 per set", all(set(r["descriptive"]["U2_fewshot_balanced_accuracy"][s]) == {"1", "2", "3", "4"} for s in sets))
    need("R2-5 descriptive: U1 study share of variance per set", all(s in r["descriptive"]["U1"] for s in sets))
    need("R2-5 descriptive: Q1 (i)/(ii) and pretrained sex", all(s in p2 for s in sets))
    need("code_tag v4", r["code_tag"] == "ext1-analysis-code-freeze-v4")
    need("run: rc 0, real results untouched", run["return_code"] == 0 and run["real_results_folder_unchanged"] and run["real_result_file_absent"])
    rec = {"what": "ext1 analyze stage rehearsal on SYNTHETIC features (instruction F3)",
           "synthetic_inputs": json.loads((SYN / "SYNTHETIC_INPUTS_MANIFEST.json").read_text()),
           "run": run, "result_file": str(SYN_RES / OUT_NAME),
           "stages_reached": {"H1": "label" in r["H1"], "H2": "label" in r["H2"], "H3": bool(r["H3"]["per_feature_set"]),
                              "U1": bool(r["descriptive"]["U1"]), "U2": bool(r["descriptive"]["U2_fewshot_balanced_accuracy"]),
                              "decision": "ASYMMETRY" in r, "write_once": True},
           "H3_manufacturer_by_study (real metadata)": r["H3"]["manufacturer_by_study"], "H3_targets": r["H3"]["targets"],
           "analysis_seconds_reported_by_cmd_analyze": r["seconds"], "checks": c, "all_ok": all(x["ok"] for x in c)}
    if RECORD.exists():
        sys.exit(f"{RECORD} exists")
    RECORD.parent.mkdir(parents=True, exist_ok=True)
    RECORD.write_text(json.dumps(rec, indent=1))
    print(json.dumps({k: rec[k] for k in ("stages_reached", "checks", "all_ok")}, indent=1, ensure_ascii=False))


def cmd_compare():
    a = json.loads((SYN_RES / OUT_NAME).read_text())
    b = json.loads((DIAG / "SYNTHETIC_results_repeat" / OUT_NAME).read_text())
    diffs = []

    def walk(x, y, path):
        if path in ("/seconds", "/created"):
            return
        if isinstance(x, dict) and isinstance(y, dict):
            if set(x) != set(y):
                diffs.append((path, "keys"))
            for k in set(x) & set(y):
                walk(x[k], y[k], f"{path}/{k}")
        elif isinstance(x, list) and isinstance(y, list):
            if len(x) != len(y):
                diffs.append((path, "length"))
            for i, (u, v) in enumerate(zip(x, y)):
                walk(u, v, f"{path}/{i}")
        elif x != y or type(x) is not type(y):
            diffs.append((path, "value"))
    walk(a, b, "")
    n_leaves = len(json.dumps(a))
    rec = {"first": str(SYN_RES / OUT_NAME), "repeat": str(DIAG / "SYNTHETIC_results_repeat" / OUT_NAME),
           "ignored_fields": ["/seconds", "/created"], "n_differences": len(diffs), "differences": diffs[:50],
           "identical_except_time_fields": not diffs, "first_json_chars": n_leaves}
    out = REPO / "artifacts" / "ext1_analyze_fix_records" / "rehearsal_repeat_compare_v1.json"
    if out.exists():
        sys.exit(f"{out} exists")
    out.write_text(json.dumps(rec, indent=1))
    print(json.dumps(rec, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"make-inputs": cmd_make_inputs, "run": cmd_run, "check": cmd_check, "compare": cmd_compare}.get(cmd, lambda: sys.exit(__doc__))()
