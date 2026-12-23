#!/usr/bin/env python
"""Q1 (post hoc): spatial input-statistics baseline. Spec: artifacts/b31_posthoc_q1_spec_v1.md / .yaml.

Runs once, only after the local tag b31-posthoc-q1-freeze-v1 exists. No GPU; <= 8 threads.

features  (.venv, needs fmrifm): reads the frozen K=18 inputs through the frozen D2 generator
          (scripts/b31_run_posthoc_baselines.subjects_and_inputs, unchanged) and writes [105, 648] float64 features for
          the absolute and the normalised variant to /data1/test/readyneuro/baselines/b31_posthoc_q1_v1/ (refuses if the
          directory exists).
probe     (b31-probe venv): the frozen b31_probe_lib.nested_cv + metrics on each variant; applies the fixed readings;
          writes artifacts/b31_posthoc_q1_results_v1.json (refuses to overwrite).

  env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES="" \
      /home/test/CortexMAE-ReadyNeuro/.venv/bin/python scripts/b31_posthoc_q1_v1.py features
  env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 \
      /data1/test/venvs/b31-probe/bin/python scripts/b31_posthoc_q1_v1.py probe
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
TAG = "b31-posthoc-q1-freeze-v1"
FEAT = Path("/data1/test/readyneuro/baselines/b31_posthoc_q1_v1")
OUT_JSON = ART / "b31_posthoc_q1_results_v1.json"
ABS_LO = np.array([-77.0, -115.0, -49.0])
ABS_HI = np.array([67.0, 77.0, 71.0])
N_SIDE = 6
N_CELLS = N_SIDE ** 3
MATERIAL = 10 / 105
TOL = 1e-12
VARIANTS = ("absolute", "normalized")


# ----------------------------------------------------------------------------- pure feature functions (unit-tested)
def patch_values(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """x [T, N, 216] -> (mu_p [N], sigma_p [N]): per-voxel temporal mean / SD (ddof=0), averaged over all 216 voxels."""
    x = np.asarray(x, dtype=np.float64)
    if x.ndim != 3:
        raise ValueError("x must be [T, N, P]")
    return x.mean(axis=0).mean(axis=1), x.std(axis=0, ddof=0).mean(axis=1)


def _axis_cells(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    idx = np.floor(num / den).astype(np.int64)
    return np.minimum(idx, N_SIDE - 1)                      # the maximum goes to the last cell


def cells_absolute(coord: np.ndarray, lo: np.ndarray = ABS_LO, hi: np.ndarray = ABS_HI) -> np.ndarray:
    """Per-axis cell index [N, 3] on the fixed grid; half-open [a, b), the maximum in the last cell; stops if outside."""
    coord = np.asarray(coord, dtype=np.float64)
    if np.any(coord < lo) or np.any(coord > hi):
        raise ValueError("coordinate outside the fixed absolute range")
    width = (hi - lo) / N_SIDE
    return _axis_cells(coord - lo, width)


def cells_normalized(coord: np.ndarray) -> np.ndarray:
    """floor(6 * (v - min) / (max - min)) per subject and axis; zero-range axis -> 0; the maximum in the last cell."""
    coord = np.asarray(coord, dtype=np.float64)
    mn, mx = coord.min(axis=0), coord.max(axis=0)
    rng = mx - mn
    out = np.zeros(coord.shape, dtype=np.int64)
    for j in range(coord.shape[1]):
        if rng[j] > 0:
            out[:, j] = _axis_cells(N_SIDE * (coord[:, j] - mn[j]), rng[j])
    return out


def flat_cells(idx: np.ndarray) -> np.ndarray:
    return idx[:, 0] * N_SIDE * N_SIDE + idx[:, 1] * N_SIDE + idx[:, 2]


def cell_features(mu: np.ndarray, sigma: np.ndarray, g: np.ndarray) -> np.ndarray:
    """[f1(216), f2(216), f3(216)]; empty cells are 0; f3 = count / N."""
    counts = np.bincount(g, minlength=N_CELLS).astype(np.float64)
    s1 = np.bincount(g, weights=mu, minlength=N_CELLS)
    s2 = np.bincount(g, weights=sigma, minlength=N_CELLS)
    nz = counts > 0
    f1, f2 = np.zeros(N_CELLS), np.zeros(N_CELLS)
    f1[nz], f2[nz] = s1[nz] / counts[nz], s2[nz] / counts[nz]
    return np.concatenate([f1, f2, counts / len(g)])


def clip_features(x: np.ndarray, coord: np.ndarray) -> dict[str, np.ndarray]:
    x = np.asarray(x)
    coord = np.asarray(coord)
    if coord.ndim != 2 or coord.shape[1] != 3 or x.shape[1] != coord.shape[0]:
        raise ValueError("x must be [T, N, P] and coord [N, 3]")
    mu, sigma = patch_values(x)
    return {"absolute": cell_features(mu, sigma, flat_cells(cells_absolute(coord))),
            "normalized": cell_features(mu, sigma, flat_cells(cells_normalized(coord)))}


def subject_features(clips) -> dict[str, np.ndarray]:
    per = [clip_features(x, c) for x, c in clips]
    return {v: np.mean([p[v] for p in per], axis=0) for v in VARIANTS}


# ----------------------------------------------------------------------------- readings (unit-tested)
def read_vs_pretrained(pretrained_ba: float, baseline_ba: float) -> str:
    if pretrained_ba - baseline_ba < MATERIAL - TOL:
        return "no material separation at this sample size"
    return "spatial statistics below pretrained; not interpreted"


def read_vs_random(baseline_ba: float, random_mean: float) -> str:
    if baseline_ba - random_mean >= MATERIAL - TOL:
        return "spatial statistics above random-init"
    return "not materially separated from random-init"


# ----------------------------------------------------------------------------- shared
def require_tag():
    out = subprocess.run(["git", "-C", str(REPO), "tag", "-l", TAG], capture_output=True, text=True).stdout.strip()
    if out != TAG:
        sys.exit(f"refusing: freeze tag {TAG} does not exist")


def cohort():
    """Frozen cohort order (study, subject), labels and frozen outer folds (identical to the primary probe inputs)."""
    rows = sorted((r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"),
                  key=lambda r: (r["study"], r["subject"]))
    keys = [(r["study"], r["subject"]) for r in rows]
    outer = {(r["study"], r["subject"]): int(r["outer_fold"]) for r in csv.DictReader(open(ART / "b31_probe_outer_folds_v1.csv"))}
    return keys, [s for s, _ in keys], outer


def run_probe(X: np.ndarray, keys, labels, outer, nested=None) -> dict:
    import b31_probe_lib as lib

    nested = nested or lib.nested_cv
    records, chosen = nested(X, keys, labels, outer)
    yt, yp = [r.true for r in records], [r.pred for r in records]
    res = lib.metrics(yt, yp) | {"n_correct": int(sum(a == b for a, b in zip(yt, yp))), "n": len(yt)}
    folds = {}
    for f in sorted({r.fold for r in records}):
        ft = [r.true for r in records if r.fold == f]
        fp = [r.pred for r in records if r.fold == f]
        folds[str(f)] = lib.metrics(ft, fp) | {"n_correct": int(sum(a == b for a, b in zip(ft, fp))), "n": len(ft),
                                               "selected_C": chosen[f]["C"]}
    return {"metrics": res, "per_fold": folds, "selected_C": {str(f): c["C"] for f, c in chosen.items()},
            "oof": [{"study": r.study, "subject": r.subject, "fold": r.fold, "true": r.true, "pred": r.pred} for r in records]}


# ----------------------------------------------------------------------------- commands
def cmd_features():
    require_tag()
    from b31_run_posthoc_baselines import subjects_and_inputs

    if FEAT.exists():
        sys.exit(f"{FEAT} exists; each analysis is run once")
    FEAT.mkdir(parents=True)
    keys, _, _ = cohort()
    t0 = time.time()
    feats = {v: [] for v in VARIANTS}
    order, qc = [], {"n_clips": [], "coords_integer_valued": True, "n_patches": [], "empty_cells_absolute": [],
                     "empty_cells_normalized": []}
    for run, clips in subjects_and_inputs():
        order.append((run["study"], run["subject"]))
        f = subject_features(clips)
        for v in VARIANTS:
            feats[v].append(f[v])
        coord = np.asarray(clips[0][1], dtype=np.float64)
        qc["n_clips"].append(len(clips))
        qc["n_patches"].append(int(coord.shape[0]))
        qc["coords_integer_valued"] &= bool(np.all(coord == np.round(coord)))
        qc["empty_cells_absolute"].append(int(np.sum(f["absolute"][2 * N_CELLS:] == 0)))
        qc["empty_cells_normalized"].append(int(np.sum(f["normalized"][2 * N_CELLS:] == 0)))
        if len(order) % 15 == 0:
            print(f"[q1] {len(order)}/105 subjects, {time.time() - t0:.0f}s", flush=True)
    if order != keys:
        sys.exit("subject order of the D2 generator differs from the frozen cohort order")
    for v in VARIANTS:
        np.save(FEAT / f"features_{v}.npy", np.stack(feats[v]).astype(np.float64))
    with open(FEAT / "subject_order.csv", "w", newline="") as h:
        csv.writer(h, lineterminator="\n").writerows([("study", "subject"), *order])
    qc |= {"seconds": round(time.time() - t0, 1), "n_subjects": len(order),
           "all_18_clips": all(n == 18 for n in qc["n_clips"])}
    (FEAT / "features_qc.json").write_text(json.dumps(qc, indent=1))
    print(json.dumps({k: qc[k] for k in ("seconds", "n_subjects", "all_18_clips", "coords_integer_valued")}, indent=1))


def cmd_probe():
    require_tag()
    from threadpoolctl import threadpool_limits

    if OUT_JSON.exists():
        sys.exit(f"{OUT_JSON} exists; each analysis is run once")
    keys, labels, outer = cohort()
    rr = list(csv.reader(open(FEAT / "subject_order.csv")))
    if [tuple(r) for r in rr[1:]] != keys:
        sys.exit("feature subject order differs from the frozen cohort order")
    pre = json.loads((ART / "b31_13ckpt" / "summary_v1.json").read_text())["mean1024_K18"]["balanced_accuracy"]
    rnd = json.loads((ART / "b31_13ckpt" / "baseline_random_init_v1.json").read_text())
    rnd_mean = float(np.mean([rnd[s]["balanced_accuracy"] for s in ("101", "202", "303", "404", "505")]))
    t0 = time.time()
    res = {"status": "post hoc", "spec": "artifacts/b31_posthoc_q1_spec_v1.md", "freeze_tag": TAG, "variants": {},
           "random_init_5seed_mean": rnd_mean, "material": MATERIAL}
    with threadpool_limits(8):
        for v in VARIANTS:
            X = np.load(FEAT / f"features_{v}.npy")
            if X.shape != (105, 3 * N_CELLS) or not np.isfinite(X).all():
                sys.exit(f"{v}: bad feature matrix {X.shape}")
            out = run_probe(X, keys, labels, outer)
            ba = out["metrics"]["balanced_accuracy"]
            out["vs_pretrained"] = {c: {"pretrained_ba": p, "difference": p - ba, "label": read_vs_pretrained(p, ba)}
                                    for c, p in pre.items()}
            out["label_counts"] = {lab: sum(d["label"] == lab for d in out["vs_pretrained"].values())
                                   for lab in sorted({d["label"] for d in out["vs_pretrained"].values()})}
            out["vs_random_init"] = {"difference": ba - rnd_mean, "label": read_vs_random(ba, rnd_mean)}
            res["variants"][v] = out
            print(json.dumps({v: {"balanced_accuracy": ba, "n_correct": out["metrics"]["n_correct"],
                                  "label_counts": out["label_counts"], "vs_random_init": out["vs_random_init"]}}, indent=1), flush=True)
    res["seconds"] = round(time.time() - t0, 1)
    OUT_JSON.write_text(json.dumps(res, indent=1, default=str))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("cmd", choices=["features", "probe"])
    a = p.parse_args(argv)
    {"features": cmd_features, "probe": cmd_probe}[a.cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
