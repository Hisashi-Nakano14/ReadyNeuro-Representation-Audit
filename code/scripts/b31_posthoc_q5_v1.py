#!/usr/bin/env python
"""Q5 (post hoc): holdout extension, independent check of the ordered difference across public checkpoints.

Spec: artifacts/b31_posthoc_q5_plan_v2.md / .yaml (v1 kept unchanged; v2 adds the sign-test criterion C1, fixed before
any new-subject data is touched). Run plan with full commands: artifacts/b31_posthoc_q5_run_plan_v1.md.

Nothing here re-implements the pilot rules. Run selection, clip selection and the input pipeline call the frozen
functions unchanged:
  qc_subject                (scripts/b31_primary_v1.py; SHARDS re-pointed to the cohort's raw tree)
  run_rule_v2, even_blocks  (scripts/b31_primary_v1_freeze.py)
  frozen pilot main()       (scripts/b31_extract_embeddings.py) patched exactly as the 13-checkpoint extraction
                            (scripts/b31_extract_13ckpt_v2.patch_pilot_module / registry / gpu_info / prepare_out_dir);
                            only frozen_plan (-> this cohort's CSVs), SHARDS, EMBED_ROOT and, for the new cohort,
                            qa_clips are replaced.

Subcommands
  select --cohort pilot|new    (CPU, .venv)  run/clip selection CSVs; pilot: compared with the frozen CSVs and state
  inputs-check                 (CPU, .venv)  pilot: x of every forwarded block vs the frozen input_sha256 records;
                                             coord vs the frozen D2 input path (no frozen coord record exists)
  extract --cohort pilot-equiv|new  (USER, GPU 1)  one process per checkpoint
  compare-pilot                (CPU)         pilot-equiv 747h/seed42 embeddings vs the frozen ones, bitwise -> verdict
  verify-new                   (CPU)         completeness / sha256 manifest / NaN / determinism / log of the new run
  probe                        (CPU, b31-probe venv)  C chosen within the 105, refit, predict new subjects, tests
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
GUARD = "--i-am-the-user-starting-a-long-job"
FREEZE_TAG = "b31-posthoc-q5-freeze-v1"

Q5_DIR = ART / "b31_posthoc_q5"
SEL_DIRS = {"pilot": Q5_DIR / "pilot_equiv_selection", "new": Q5_DIR / "new_subjects_selection"}
COHORT_LABEL = {"pilot": "primary", "new": "q5_new"}
CPU_JSON = Q5_DIR / "pilot_equivalence_cpu_v1.json"
EQUIV_JSON = Q5_DIR / "pilot_equivalence_v1.json"
NEW_VERIFY_JSON = Q5_DIR / "new_extraction_verification_v1.json"
RESULTS_JSON = ART / "b31_posthoc_q5_results_v1.json"
NEW_LIST = ART / "b31_posthoc_q5_new_subjects_v1.csv"

FROZEN_RAW = Path("/data1/test/readyneuro/raw/b31_primary_v1/shards")
NEW_RAW = Path("/data1/test/readyneuro/raw/b31_q5_holdout_extension_v1/shards")
NEW_RAW_REPORT = NEW_RAW.parent / "q5_raw_verification_v1.csv"
FROZEN_EMBED = Path("/data1/test/readyneuro/embeddings/b31_primary_v1")
PILOT_EQUIV_ROOT = Path("/data1/test/readyneuro/embeddings/b31_q5_pilot_equiv_v1")
NEW_ROOT = Path("/data1/test/readyneuro/embeddings/b31_q5_holdout_extension_v1")
FORBIDDEN_ROOTS = (FROZEN_EMBED, Path("/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1"),
                   Path("/data1/test/readyneuro/embeddings/b31_reextract_qc_v1"))
NEW_LOG = Path("/data1/test/readyneuro/logs/b31_q5_extract_new_v1.log")
EQUIV_CKPT = "readyneuro-747h/seed42"
PASS = "NEW-SUBJECT PIPELINE EQUIVALENCE: PASS (bitwise)"
NOT_BITWISE = "NEW-SUBJECT PIPELINE EQUIVALENCE: NOT BITWISE"
REPLICATED = "ordered difference across public checkpoints replicated in independent holdout subjects"
Q5_N, Q5_SEED, Q5_BATCH = 100_000, 20261130, 10_000
K18, K16 = 18, 16
RUN_COLUMNS = ["study", "subject", "shard", "cohort", "ranking_sha256", "rank_within_study", "run_key", "session",
               "bids_run", "bids_filename", "source_uri", "task_label", "rest_class", "original_tr_s", "resampled_tr_s",
               "frames", "candidate_blocks_M", "k18_ok", "k16_ok", "cortical_patches", "n_cortical_voxels"]
CLIP_COLUMNS = ["study", "subject", "shard", "cohort", "run_key", "K", "clip_index", "block_index", "candidate_blocks_M",
                "start_frame", "end_frame", "end_frame_inclusive"]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _inside(path: Path, root: Path) -> bool:
    p, r = path.resolve(), root.resolve()
    return p == r or r in p.parents


def assert_safe_root(root: Path):
    for f in FORBIDDEN_ROOTS:
        if _inside(root, f) or _inside(f, root):
            sys.exit(f"refusing: output root {root} overlaps the frozen tree {f}")


def write_csv(path: Path, rows: list[dict], columns: list[str]):
    with open(path, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=columns, lineterminator="\n", extrasaction="raise")
        w.writeheader()
        w.writerows(rows)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while b := fh.read(1 << 24):
            h.update(b)
    return h.hexdigest()


# ----------------------------------------------------------------------------- plan / QA (pure; unit-tested)
def plan_from(sel_dir: Path, cohort: str) -> tuple[list[dict], dict, dict]:
    """Same structure and ordering as the frozen b31_extract_embeddings.frozen_plan(), read from sel_dir."""
    runs = [r for r in csv.DictReader(open(sel_dir / "final_runs.csv")) if r["cohort"] == cohort]
    runs.sort(key=lambda r: (r["study"], r["subject"]))
    k18, k16 = {}, {}
    for name, target in (("final_clips_k18.csv", k18), ("final_clips_k16.csv", k16)):
        for c in csv.DictReader(open(sel_dir / name)):
            target.setdefault(c["shard"], []).append(c)
    for target in (k18, k16):
        for v in target.values():
            v.sort(key=lambda c: int(c["clip_index"]))
    return runs, k18, k16


def new_qa_clips(runs: list[dict], k18: dict) -> list[tuple[str, int]]:
    """Determinism clips for the new cohort (fixed before data): the first 3 studies (sorted) among the included new
    subjects; in each, the included subject with the smallest original rank; its K=18 clip_index 0."""
    out = []
    for study in sorted({r["study"] for r in runs})[:3]:
        first = min((r for r in runs if r["study"] == study), key=lambda r: int(r["rank_within_study"]))
        out.append((first["shard"], int(k18[first["shard"]][0]["block_index"])))
    return out


def select_rows(subject: dict, qc: dict, runs: list[dict], cohort: str, fz) -> tuple[dict | None, list, list, str]:
    """Apply the frozen rules to one subject. Returns (run row | None, K18 clip rows, K16 clip rows, exclusion reason)."""
    if qc.get("valid") != "yes":
        return None, [], [], f"qc_subject: {qc.get('invalid_reason') or 'invalid'}"
    chosen = fz.run_rule_v2(subject["study"], runs)
    if chosen is None:
        return None, [], [], "no stored rest_plain run"
    frames = int(chosen["stored_frames"])
    m = frames // fz.BLOCK
    if m < K18:
        return None, [], [], f"K=18 not feasible (M={m})"
    row = {"study": subject["study"], "subject": subject["subject"], "shard": subject["shard"], "cohort": cohort,
           "ranking_sha256": subject["ranking_sha256"], "rank_within_study": subject["rank_within_study"],
           "run_key": chosen["run_key"], "session": chosen["session"], "bids_run": chosen["bids_run"],
           "bids_filename": chosen["bids_filename"], "source_uri": chosen["source_uri"],
           "task_label": chosen["bids_task_label"], "rest_class": chosen["rest_class"],
           "original_tr_s": chosen["tr_acq_manifest"], "resampled_tr_s": chosen["json_tr"], "frames": frames,
           "candidate_blocks_M": m, "k18_ok": "yes" if m >= K18 else "no", "k16_ok": "yes" if m >= K16 else "no",
           "cortical_patches": qc["cortical_patches"], "n_cortical_voxels": qc["n_cortical_voxels"]}
    clips = {}
    for k in (K18, K16):
        clips[k] = [{"study": row["study"], "subject": row["subject"], "shard": row["shard"], "cohort": cohort,
                     "run_key": row["run_key"], "K": k, "clip_index": i, "block_index": b, "candidate_blocks_M": m,
                     "start_frame": b * fz.BLOCK, "end_frame": b * fz.BLOCK + fz.BLOCK,
                     "end_frame_inclusive": b * fz.BLOCK + fz.BLOCK - 1} for i, b in enumerate(fz.even_blocks(m, k))]
    return row, clips[K18], clips[K16], ""


# ----------------------------------------------------------------------------- statistics (pure; unit-tested)
def ba_present_studies(y_true, y_pred) -> float:
    """Balanced accuracy over the studies present in y_true (mean per-study recall); predictions may be any class."""
    studies = sorted(set(y_true))
    rec = []
    for s in studies:
        idx = [i for i, t in enumerate(y_true) if t == s]
        rec.append(sum(y_pred[i] == s for i in idx) / len(idx))
    return float(sum(rec) / len(rec))


def q5_reading(perm_p: float, direction: str, sign: dict) -> str:
    """C1: replicated only if BOTH the permutation criterion and the sign-test criterion hold."""
    if sign["n_nonzero"] < 6:
        return "not replicated (too few informative subjects)"
    perm_ok = perm_p <= 0.05 and direction == "lower with larger scale"
    sign_ok = sign["p_two_sided"] <= 0.05 and sign["n_negative"] > sign["n_positive"]
    return REPLICATED if (perm_ok and sign_ok) else "not replicated"


def assert_disjoint(primary_keys, new_keys):
    overlap = set(primary_keys) & set(new_keys)
    if overlap:
        raise ValueError(f"new subjects overlap the primary 105: {sorted(overlap)[:5]}")


def select_c_outer(X, y, fold_of, c_grid=None, random_state: int = 0) -> tuple[float, dict]:
    """C chosen within the 105 by CV over the frozen outer folds; mean balanced accuracy; ties -> smallest C."""
    import numpy as np
    from sklearn.metrics import balanced_accuracy_score

    import b31_probe_lib as lib

    c_grid = lib.C_GRID if c_grid is None else c_grid
    X, y, fold_of = np.asarray(X, dtype=np.float64), np.asarray(y), np.asarray(fold_of)
    scores = {}
    for c in c_grid:
        per = []
        for f in sorted(set(fold_of.tolist())):
            tr, va = fold_of != f, fold_of == f
            m = lib.make_pipeline(c, random_state).fit(X[tr], y[tr])
            per.append(balanced_accuracy_score(y[va], m.predict(X[va])))
        scores[c] = float(np.mean(per))
    return lib.select_c(scores), scores


# ----------------------------------------------------------------------------- select (CPU, .venv)
def cohort_subjects(cohort: str) -> list[dict]:
    rank = {(r["study_id"], r["subject_id"]): r for r in csv.DictReader(open(ART / "b31_primary_v1_subject_ranking.csv"))}
    if cohort == "pilot":
        base = [(r["study"], r["subject"], r["shard"]) for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv"))
                if r["cohort"] == "primary"]
    else:
        base = [(r["study"], r["subject"], r["shard"]) for r in csv.DictReader(open(NEW_LIST))]
    out = []
    for study, subject, shard in base:
        rk = rank[(study, subject)]
        if rk["shard"] != shard:
            sys.exit(f"{shard}: shard differs from the ranking record")
        out.append({"study": study, "subject": subject, "shard": shard, "ranking_sha256": rk["ranking_sha256"],
                    "rank_within_study": rk["rank_within_study"]})
    return sorted(out, key=lambda r: (r["study"], r["subject"]))


def require_new_raw_verified():
    if not NEW_RAW_REPORT.exists():
        sys.exit(f"refusing: {NEW_RAW_REPORT} missing (run the Q5 raw verification first)")
    rows = list(csv.DictReader(open(NEW_RAW_REPORT)))
    n_list = sum(1 for _ in csv.DictReader(open(NEW_LIST)))
    if len(rows) != n_list or not all(r["ok"] == "True" for r in rows):
        sys.exit("refusing: the saved Q5 raw verification report is not all OK")


def cmd_select(args):
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import build_sampler

    import b31_primary_v1 as pv

    fz = _load("b31_freeze", REPO / "scripts/b31_primary_v1_freeze.py")
    cohort = args.cohort
    sel = SEL_DIRS[cohort]
    if sel.exists():
        sys.exit(f"{sel} exists; selection is run once")
    if cohort == "new":
        require_new_raw_verified()
    pv.SHARDS = FROZEN_RAW if cohort == "pilot" else NEW_RAW
    config = parse_config(["--config", str(REPO / "configs/model.yaml")])
    sampler = build_sampler(config)
    min_patches = config.data.context_patches + config.data.target_patches
    manifest = pv.load_manifest()
    subjects = cohort_subjects(cohort)
    if cohort == "new":
        assert_disjoint([(r["study"], r["subject"]) for r in cohort_subjects("pilot")],
                        [(r["study"], r["subject"]) for r in subjects])
    t0 = time.time()
    run_rows, c18, c16, excluded, qc_runs = [], [], [], [], {}
    for n, s in enumerate(subjects, 1):
        qc, runs = pv.qc_subject(s["shard"], manifest, config, sampler, min_patches)
        qc_runs[s["shard"]] = (qc, runs)
        row, a, b, reason = select_rows(s, qc, runs, COHORT_LABEL[cohort], fz)
        if row is None:
            excluded.append({**s, "reason": reason})
        else:
            run_rows.append(row)
            c18 += a
            c16 += b
        if n % 15 == 0:
            print(f"[select] {cohort} {n}/{len(subjects)} {time.time() - t0:.0f}s", flush=True)
    sel.mkdir(parents=True)
    write_csv(sel / "final_runs.csv", run_rows, RUN_COLUMNS)
    write_csv(sel / "final_clips_k18.csv", c18, CLIP_COLUMNS)
    write_csv(sel / "final_clips_k16.csv", c16, CLIP_COLUMNS)
    write_csv(sel / "excluded.csv", excluded, ["study", "subject", "shard", "ranking_sha256", "rank_within_study", "reason"])
    summary = {"cohort": cohort, "n_listed": len(subjects), "n_included": len(run_rows), "n_excluded": len(excluded),
               "n_studies_included": len({r["study"] for r in run_rows}), "seconds": round(time.time() - t0, 1),
               "raw_tree": str(pv.SHARDS), "created": dt.datetime.now().astimezone().isoformat(),
               "rules": "qc_subject (b31_primary_v1.py), run_rule_v2 + even_blocks (b31_primary_v1_freeze.py), unchanged"}
    if cohort == "pilot":
        summary["comparison_with_frozen"] = compare_pilot_selection(sel, qc_runs)
    (sel / "selection.json").write_text(json.dumps(summary, indent=1, default=str))
    print(json.dumps({k: v for k, v in summary.items() if k != "comparison_with_frozen"}, indent=1))
    if cohort == "pilot":
        print(json.dumps({k: v for k, v in summary["comparison_with_frozen"].items() if not isinstance(v, list)}, indent=1))


def compare_pilot_selection(sel: Path, qc_runs: dict) -> dict:
    """New selection CSVs vs the frozen CSVs (shared columns, as strings) and qc_subject output vs the frozen state."""
    state = json.loads((ART / "b31_primary_v1_state.json").read_text())["subjects"]
    frozen_runs = [r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"]
    new_runs = list(csv.DictReader(open(sel / "final_runs.csv")))
    fr = {r["shard"]: r for r in frozen_runs}
    run_diffs = []
    for r in new_runs:
        for col in RUN_COLUMNS:
            if fr.get(r["shard"], {}).get(col) != r[col]:
                run_diffs.append({"shard": r["shard"], "column": col, "new": r[col], "frozen": fr.get(r["shard"], {}).get(col)})
    out = {"run_rows_new": len(new_runs), "run_rows_frozen": len(frozen_runs),
           "run_shards_equal": sorted(fr) == sorted(r["shard"] for r in new_runs),
           "run_columns_compared": RUN_COLUMNS, "run_cell_differences": run_diffs}
    for k, frozen_name, new_name in ((18, "b31_primary_v1_final_clips.csv", "final_clips_k18.csv"),
                                     (16, "b31_primary_v1_final_clips_k16.csv", "final_clips_k16.csv")):
        f_rows = [{c: r[c] for c in CLIP_COLUMNS} for r in csv.DictReader(open(ART / frozen_name)) if r["cohort"] == "primary"]
        n_rows = [{c: r[c] for c in CLIP_COLUMNS} for r in csv.DictReader(open(sel / new_name))]
        key = lambda r: (r["shard"], int(r["clip_index"]))
        out[f"clips_K{k}_rows_new"], out[f"clips_K{k}_rows_frozen"] = len(n_rows), len(f_rows)
        out[f"clips_K{k}_identical"] = sorted(n_rows, key=key) == sorted(f_rows, key=key)
    norm = lambda x: json.loads(json.dumps(x, default=str))
    state_diffs = [sh for sh, (qc, runs) in qc_runs.items()
                   if norm(runs) != state[sh]["runs"] or any(norm(qc).get(k) != state[sh].get(k) for k in qc)]
    out["qc_subject_equals_frozen_state"] = not state_diffs
    out["qc_subject_state_differences"] = state_diffs
    out["all_equal"] = (out["run_shards_equal"] and not run_diffs and out["clips_K18_identical"]
                        and out["clips_K16_identical"] and not state_diffs)
    return out


# ----------------------------------------------------------------------------- inputs-check (CPU, .venv; pilot only)
def cmd_inputs_check(args):
    import numpy as np

    import b31_extract_embeddings as ex
    import b31_run_posthoc_baselines as d2

    if CPU_JSON.exists():
        sys.exit(f"{CPU_JSON} exists; run once")
    sel = SEL_DIRS["pilot"]
    sel_summary = json.loads((sel / "selection.json").read_text())
    t0 = time.time()
    # (1) reference: the frozen D2 input path from the frozen CSVs (K=18 blocks), coord and x hashes
    ref = {}
    for run, clips in d2.subjects_and_inputs():
        ref[run["shard"]] = {"coord": hashlib.sha256(clips[0][1].tobytes()).hexdigest(),
                             "coord_dtype_shape": (str(clips[0][1].dtype), clips[0][1].shape),
                             "x18": [hashlib.sha256(x.tobytes()).hexdigest() for x, _ in clips]}
    t_ref = time.time() - t0
    # (2) new path: frozen_plan replaced by the new selection CSVs; every forwarded block (union of K=18 and K=16)
    runs_n, k18_n, k16_n = plan_from(sel, "primary")
    union = {}
    for sh in k18_n:
        rows = {int(c["block_index"]): c for c in k18_n[sh] + k16_n.get(sh, [])}
        union[sh] = [rows[b] for b in sorted(rows)]
    original = ex.frozen_plan
    ex.frozen_plan = lambda: (runs_n, union, k16_n)
    try:
        new = {}
        for run, clips in d2.subjects_and_inputs():
            blocks = [int(c["block_index"]) for c in union[run["shard"]]]
            new[run["shard"]] = {"coord": hashlib.sha256(clips[0][1].tobytes()).hexdigest(),
                                 "coord_dtype_shape": (str(clips[0][1].dtype), clips[0][1].shape),
                                 "x": {b: hashlib.sha256(x.tobytes()).hexdigest() for b, (x, _) in zip(blocks, clips)},
                                 "x_dtype_shape": {(str(x.dtype), x.shape[0], x.shape[2]) for x, _ in clips}}
    finally:
        ex.frozen_plan = original
    # (3) frozen record of every forwarded input (pilot extraction qc.json input_sha256)
    x_cmp, x_eq, coord_eq, k18_cross, missing = 0, 0, 0, 0, []
    for sh, rec in new.items():
        qc = json.loads((FROZEN_EMBED / EQUIV_CKPT / "clips" / f"{sh}.qc.json").read_text())
        frozen = {int(c["block_index"]): c["input_sha256"] for c in qc["clips"]}
        if set(frozen) != set(rec["x"]):
            missing.append(sh)
        for b, h in rec["x"].items():
            x_cmp += 1
            x_eq += frozen.get(b) == h
        coord_eq += rec["coord"] == ref[sh]["coord"] and rec["coord_dtype_shape"] == ref[sh]["coord_dtype_shape"]
        b18 = [int(c["block_index"]) for c in k18_n[sh]]
        k18_cross += [rec["x"][b] for b in b18] == ref[sh]["x18"]
    res = {"selection_all_equal": sel_summary["comparison_with_frozen"]["all_equal"],
           "subjects": len(new), "subjects_frozen": len(ref),
           "x_blocks_compared_with_frozen_record": x_cmp, "x_blocks_bitwise_equal": x_eq,
           "subjects_with_block_set_mismatch": missing,
           "coord_subjects_compared_with_frozen_path": len(new), "coord_subjects_bitwise_equal": int(coord_eq),
           "x_K18_cross_check_with_frozen_path_subjects_equal": int(k18_cross),
           "reference_x": "input_sha256 in the frozen pilot extraction qc.json (readyneuro-747h/seed42; identical inputs for "
                          "every checkpoint), every forwarded block",
           "reference_coord": "the frozen D2 input path driven by the frozen CSVs (no frozen coord record exists)",
           "seconds": {"reference_pass": round(t_ref, 1), "total": round(time.time() - t0, 1)},
           "created": dt.datetime.now().astimezone().isoformat()}
    res["cpu_check_pass"] = bool(res["selection_all_equal"] and len(new) == len(ref) == 105 and x_cmp > 0 and x_eq == x_cmp
                                 and not missing and coord_eq == 105 and k18_cross == 105)
    Q5_DIR.mkdir(parents=True, exist_ok=True)
    CPU_JSON.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


# ----------------------------------------------------------------------------- extract (USER, GPU 1)
def run_one(cohort: str, ckpt: str) -> dict:
    import b31_extract_13ckpt_v2 as wrap        # frozen wrapper (13-checkpoint extraction path)
    import b31_extract_embeddings as ex          # frozen pilot extraction

    root = PILOT_EQUIV_ROOT if cohort == "pilot-equiv" else NEW_ROOT
    sel = SEL_DIRS["pilot" if cohort == "pilot-equiv" else "new"]
    label = COHORT_LABEL["pilot" if cohort == "pilot-equiv" else "new"]
    assert_safe_root(root)
    out_dir = root / ckpt
    state = wrap.prepare_out_dir(out_dir)
    if state == "complete":
        return {"checkpoint": ckpt, "status": "skipped (complete)"}
    info = wrap.gpu_info()                       # exits unless CUDA_VISIBLE_DEVICES=1
    wrap.patch_pilot_module(ex, wrap.registry())
    plan = plan_from(sel, label)
    ex.frozen_plan = lambda: plan
    ex.SHARDS = FROZEN_RAW if cohort == "pilot-equiv" else NEW_RAW
    ex.EMBED_ROOT = root
    if cohort == "new":
        ex.qa_clips = new_qa_clips
    assert ex.EMBED_ROOT / ckpt == out_dir and not any(_inside(out_dir, f) for f in FORBIDDEN_ROOTS)
    started = dt.datetime.now().astimezone().isoformat()
    t0 = time.time()
    rc = ex.main(["--checkpoint", ckpt])
    wall = time.time() - t0
    (out_dir / "q5_run.json").write_text(json.dumps({"cohort": cohort, "checkpoint": ckpt, "started": started,
                                                     "wall_seconds": wall, "prior_state": state, "return_code": rc,
                                                     "selection_dir": str(sel), "raw_tree": str(ex.SHARDS),
                                                     "n_subjects": len(plan[0]), **info}, indent=1))
    return {"checkpoint": ckpt, "status": f"ran (rc={rc})", "prior_state": state, "wall_seconds": round(wall, 1)}


def cmd_extract(args):
    import b31_extract_13ckpt_v2 as wrap

    if not args.guard:
        sys.exit(f"refusing to run: GPU job; the user starts it with {GUARD}")
    if args.cohort == "new":
        eq = json.loads(EQUIV_JSON.read_text()) if EQUIV_JSON.exists() else {}
        if eq.get("verdict") != PASS:
            sys.exit(f"refusing: {EQUIV_JSON.name} is not '{PASS}'")
        require_new_raw_verified()
    sel = SEL_DIRS["pilot" if args.cohort == "pilot-equiv" else "new"]
    if not (sel / "final_runs.csv").exists():
        sys.exit(f"refusing: selection {sel} missing")
    ckpts = [EQUIV_CKPT] if args.cohort == "pilot-equiv" else [c["id"] for c in wrap.registry()]
    if args.checkpoint:                          # child process: exactly one checkpoint
        if args.checkpoint not in ckpts:
            sys.exit(f"{args.checkpoint} is not in this cohort's checkpoint list")
        print(json.dumps(run_one(args.cohort, args.checkpoint), indent=1), flush=True)
        return 0
    rcs = {}
    for c in ckpts:                              # one process per checkpoint, as in the 13-checkpoint run
        print(f"[q5-extract] {args.cohort} {c} start {dt.datetime.now().astimezone().isoformat()}", flush=True)
        rcs[c] = subprocess.run([sys.executable, __file__, "extract", "--cohort", args.cohort, "--checkpoint", c, GUARD]).returncode
        print(f"[q5-extract] {args.cohort} {c} end {dt.datetime.now().astimezone().isoformat()} rc={rcs[c]}", flush=True)
    ok = all(v == 0 for v in rcs.values())
    print(f"[q5-extract] {args.cohort} DONE" if ok else f"[q5-extract] {args.cohort} FAILED {rcs}", flush=True)
    return 0 if ok else 1


# ----------------------------------------------------------------------------- compare-pilot (CPU)
def cmd_compare_pilot(args):
    rq = _load("b31_reextract_qc", REPO / "scripts/b31_reextract_equivalence_qc_v1.py")
    if EQUIV_JSON.exists():
        sys.exit(f"{EQUIV_JSON} exists; compare is run once")
    cpu = json.loads(CPU_JSON.read_text())
    new_dir, ref_dir = PILOT_EQUIV_ROOT / EQUIV_CKPT, FROZEN_EMBED / EQUIV_CKPT
    if not (new_dir / "extraction_run.json").exists():
        sys.exit(f"refusing: {new_dir} has no extraction_run.json (extraction not complete)")
    tree = rq.compare_trees(new_dir, ref_dir)
    meta = json.loads((new_dir / "extraction_run.json").read_text())
    ok = bool(cpu["cpu_check_pass"] and tree["all_bitwise"])
    res = {"verdict": PASS if ok else NOT_BITWISE, "cpu_check_pass": cpu["cpu_check_pass"], "gpu_tree_comparison": tree,
           "runtime_seconds": meta["runtime_seconds"], "determinism_all_bitwise": all(d["bitwise_identical"] for d in meta["determinism"]),
           "criterion": "CPU check (selection, x, coord) and every array of clips/*.npz and qa_tokens/*.npy bitwise",
           "created": dt.datetime.now().astimezone().isoformat()}
    EQUIV_JSON.write_text(json.dumps(res, indent=1, default=str))
    print(f"files {tree['files_compared']}, arrays {tree['arrays_compared']}, equal {tree['arrays_equal']}, "
          f"missing files {len(tree['files_missing_in_new'])}, extra {len(tree['files_extra_in_new'])}")
    print(res["verdict"])


# ----------------------------------------------------------------------------- verify-new (CPU)
def cmd_verify_new(args):
    import numpy as np

    import b31_extract_13ckpt_v2 as wrap

    if NEW_VERIFY_JSON.exists():
        backup = NEW_VERIFY_JSON.with_name(NEW_VERIFY_JSON.stem + "." + dt.datetime.now().strftime("%Y%m%dT%H%M%S") + ".json")
        shutil.copy2(NEW_VERIFY_JSON, backup)
    runs, k18, k16 = plan_from(SEL_DIRS["new"], COHORT_LABEL["new"])
    expected = {r["shard"] for r in runs}
    checks, per, manifest = [], {}, {}

    def check(name, ok, detail=""):
        checks.append([name, bool(ok), detail])

    for c in wrap.registry():
        ck = c["id"]
        d = NEW_ROOT / ck
        meta_p = d / "extraction_run.json"
        if not meta_p.exists():
            check(f"{ck}: extraction_run.json present", False)
            continue
        meta = json.loads(meta_p.read_text())
        npz = {p.stem for p in (d / "clips").glob("*.npz")}
        qcs = {p.name.removesuffix(".qc.json") for p in (d / "clips").glob("*.qc.json")}
        check(f"{ck}: npz and qc.json exactly the included new subjects ({len(expected)})", npz == expected == qcs,
              f"{len(npz)} npz / {len(qcs)} qc")
        bad, n_nan = [], 0
        for r in runs:
            sh = r["shard"]
            if sh not in npz:
                continue
            with np.load(d / "clips" / f"{sh}.npz") as z:
                b = sorted({int(x["block_index"]) for x in k18[sh] + k16[sh]})
                arrs = {k: z[k] for k in z.files}
            n_nan += sum(int((~np.isfinite(arrs[k])).sum()) for k in ("mean1024", "temporal4096", "meansd2048"))
            q = json.loads((d / "clips" / f"{sh}.qc.json").read_text())
            if (arrs["block_index"].tolist() != b or q["run_key"] != r["run_key"]
                    or q["valid_patches"] != int(r["cortical_patches"]) or q["checkpoint_sha256"] != c["sha256"]):
                bad.append(sh)
            n_nan += sum(cc["n_nan"] + cc["n_inf"] for cc in q["clips"])
        check(f"{ck}: blocks, run keys, patch counts and checkpoint sha256 match the selection", not bad, bad[:5])
        check(f"{ck}: no NaN/Inf", n_nan == 0, n_nan)
        check(f"{ck}: determinism clips bitwise (3)", len(meta["determinism"]) == 3
              and all(x["bitwise_identical"] for x in meta["determinism"]), meta["determinism"])
        check(f"{ck}: weights verification has no problems", not meta["verification"]["problems"])
        manifest[ck] = {str(p.relative_to(d)): sha256_file(p) for p in sorted(d.rglob("*")) if p.is_file()}
        per[ck] = {"runtime_seconds": meta["runtime_seconds"], "n_subjects": meta["n_subjects"], "n_files": len(manifest[ck])}
    log_lines = NEW_LOG.read_text(errors="replace").splitlines() if NEW_LOG.exists() else []
    err = [ln for ln in log_lines if "Traceback" in ln or "Error" in ln or "FAILED" in ln]
    check("extraction log present, no Traceback/Error/FAILED, ends with DONE", log_lines and not err
          and any("[q5-extract] new DONE" in ln for ln in log_lines), err[:5])
    res = {"all_ok": all(ok for _, ok, _ in checks), "checks": checks, "per_checkpoint": per,
           "sha256_manifest": manifest, "n_included_new_subjects": len(expected),
           "created": dt.datetime.now().astimezone().isoformat()}
    Q5_DIR.mkdir(parents=True, exist_ok=True)
    NEW_VERIFY_JSON.write_text(json.dumps(res, indent=1, default=str))
    print(f"{sum(ok for _, ok, _ in checks)} / {len(checks)} checks OK; full report: {NEW_VERIFY_JSON}")


# ----------------------------------------------------------------------------- probe (CPU, b31-probe venv)
def cmd_probe(args):
    import numpy as np
    from threadpoolctl import threadpool_limits

    import b31_posthoc_q4_supplement_v1 as sup
    import b31_posthoc_set2_v1 as s2
    import b31_probe_lib as lib

    tag = subprocess.run(["git", "-C", str(REPO), "tag", "-l", FREEZE_TAG], capture_output=True, text=True).stdout.strip()
    if tag != FREEZE_TAG:
        sys.exit(f"refusing: freeze tag {FREEZE_TAG} does not exist")
    if RESULTS_JSON.exists():
        sys.exit(f"{RESULTS_JSON} exists; run once")
    ver = json.loads(NEW_VERIFY_JSON.read_text())
    if not ver["all_ok"]:
        sys.exit("refusing: the saved new-extraction verification report is not all OK")
    keys, labels, outer = s2.cohort()
    fold_of = [outer[k] for k in keys]
    runs, k18, _ = plan_from(SEL_DIRS["new"], COHORT_LABEL["new"])
    new_keys = [(r["study"], r["subject"]) for r in runs]
    assert_disjoint(keys, new_keys)
    y_new = [s for s, _ in new_keys]
    cfg = s2.plan13()
    t0 = time.time()
    per_ckpt, correct = {}, {}
    with threadpool_limits(8):
        for c in cfg:
            ck = c["id"]
            sub = FROZEN_EMBED / ck / "subject_level"
            s2.check_order(sub, keys)
            X = np.load(sub / "mean1024_K18.npy")
            Xn = []
            for r in runs:
                with np.load(NEW_ROOT / ck / "clips" / f"{r['shard']}.npz") as z:
                    row_of = {int(b): i for i, b in enumerate(z["block_index"])}
                    rows18 = [row_of[int(x["block_index"])] for x in k18[r["shard"]]]   # clip_index order 0..17
                    Xn.append(lib.aggregate_subject(z["mean1024"][rows18]))
            Xn = np.stack(Xn)
            c_best, scores = select_c_outer(X, labels, fold_of)
            model = lib.make_pipeline(c_best).fit(np.asarray(X, dtype=np.float64), np.asarray(labels))
            pred = [str(p) for p in model.predict(np.asarray(Xn, dtype=np.float64))]
            correct[ck] = {k: p == t for k, p, t in zip(new_keys, pred, y_new)}
            per_ckpt[ck] = {"scale_hours": c["scale_hours"], "selected_C": c_best, "cv_mean_balanced_accuracy": scores,
                            "balanced_accuracy": ba_present_studies(y_new, pred),
                            "n_correct": int(sum(correct[ck].values())), "n": len(pred),
                            "predictions": [{"study": k[0], "subject": k[1], "pred": p} for k, p in zip(new_keys, pred)]}
            print(f"[q5-probe] {ck} C={c_best:.4g} BA={per_ckpt[ck]['balanced_accuracy']:.4f} "
                  f"correct={per_ckpt[ck]['n_correct']}/{len(pred)}", flush=True)
    scales = sorted({c["scale_hours"] for c in cfg})
    cmat = np.array([[float(np.mean([correct[c["id"]][k] for c in cfg if c["scale_hours"] == s])) for s in scales]
                     for k in new_keys])
    L, ranks = s2.trend_statistic(cmat)
    mean = 3.5 * len(new_keys) * sum(range(1, len(scales) + 1))
    null = s2.permutation_null(ranks, Q5_N, Q5_SEED, Q5_BATCH)
    p = s2.two_sided_p(L, null, mean)
    direction = "lower with larger scale" if L < mean else ("higher with larger scale" if L > mean else "none")
    cs = sup.scale_correctness(correct, cfg, new_keys)
    d = [sup.split_difference(cs[k]) for k in new_keys]
    sign = sup.sign_test(d)
    per_study = {}
    for s, _ in new_keys:
        per_study[s] = per_study.get(s, 0) + 1
    res = {"status": "post hoc; confirmatory analysis of Q5 under plan v2 (C1)", "freeze_tag": FREEZE_TAG,
           "n_new_subjects": len(new_keys), "n_studies": len(per_study), "subjects_per_study": per_study,
           "per_checkpoint": per_ckpt,
           "scale_seed_mean_balanced_accuracy": {str(s): float(np.mean([per_ckpt[c["id"]]["balanced_accuracy"] for c in cfg
                                                                        if c["scale_hours"] == s])) for s in scales},
           "permutation": {"L_observed": L, "null_mean_exact": mean, "direction": direction, "p_two_sided": p,
                           "n_permutations": Q5_N, "seed": Q5_SEED, "batch": Q5_BATCH,
                           "n_subjects_varying_across_scales": int(np.sum(np.ptp(cmat, axis=1) > 0))},
           "sign_test": sign | {"nonzero": [{"study": k[0], "subject": k[1], "d": str(x)} for k, x in zip(new_keys, d) if x != 0]},
           "reading": q5_reading(p, direction, sign), "seconds": round(time.time() - t0, 1)}
    RESULTS_JSON.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({"permutation": res["permutation"], "sign_test": {k: sign[k] for k in sign}, "reading": res["reading"]},
                     indent=1, default=str))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("cmd", choices=["select", "inputs-check", "extract", "compare-pilot", "verify-new", "probe"])
    p.add_argument("--cohort")
    p.add_argument("--checkpoint")
    p.add_argument(GUARD, dest="guard", action="store_true")
    a = p.parse_args(argv)
    if a.cmd == "select" and a.cohort not in ("pilot", "new"):
        sys.exit("select needs --cohort pilot|new")
    if a.cmd == "extract" and a.cohort not in ("pilot-equiv", "new"):
        sys.exit("extract needs --cohort pilot-equiv|new")
    os.environ.setdefault("OMP_NUM_THREADS", "8")
    fn = {"select": cmd_select, "inputs-check": cmd_inputs_check, "extract": cmd_extract,
          "compare-pilot": cmd_compare_pilot, "verify-new": cmd_verify_new, "probe": cmd_probe}[a.cmd]
    return fn(a) or 0


if __name__ == "__main__":
    raise SystemExit(main())
