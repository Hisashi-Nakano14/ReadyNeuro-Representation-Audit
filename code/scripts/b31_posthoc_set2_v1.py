#!/usr/bin/env python
"""Post hoc set 2 (v1): Q2a 1-NN, Q2b random-init alternative representations, Q3 error structure, Q4 exploratory
paired permutation test of an ordered trend across public checkpoints.

Spec: artifacts/b31_posthoc_set2_plan_v1.md / .yaml (frozen at tag b31-posthoc-set2-freeze-v1). ALL POST HOC.
Each subcommand runs once (refuses to overwrite its output) and only after the freeze tag exists. No GPU; <= 8 threads.
Probe fitting uses the frozen scripts/b31_probe_lib.py (nested_cv, metrics) unchanged.

  /data1/test/venvs/b31-probe/bin/python scripts/b31_posthoc_set2_v1.py {q2a|q2b|q3|q4}
"""

from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
OUT = ART / "b31_posthoc_set2"
sys.path.insert(0, str(REPO / "scripts"))
import b31_probe_lib as lib  # noqa: E402

TAG = "b31-posthoc-set2-freeze-v1"
EMBED = Path("/data1/test/readyneuro/embeddings/b31_primary_v1")
RANDOM_ROOT = Path("/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init")
ARCH = "readyneuro-747h/seed42"
SEEDS = (101, 202, 303, 404, 505)
PILOT = ("readyneuro-747h/seed42", "readyneuro-22373h/seed42")
PRIMARY, SENS = "mean1024_K18", ["mean1024_K16", "temporal4096_K18", "meansd2048_K18"]
MATERIAL = 10 / 105
Q4_N, Q4_SEED, Q4_BATCH = 100_000, 20261130, 10_000
ITEMS = {"signature_all": (0, 1, 2, 3), "Manufacturer": (1,), "RepetitionTime": (0,), "MagneticFieldStrength": (3,)}


# ----------------------------------------------------------------------------- shared
def require_tag():
    out = subprocess.run(["git", "-C", str(REPO), "tag", "-l", TAG], capture_output=True, text=True).stdout.strip()
    if out != TAG:
        sys.exit(f"refusing: freeze tag {TAG} does not exist")


def plan13() -> list[dict]:
    import yaml

    return yaml.safe_load((ART / "b31_decodability_13ckpt_config_v2.yaml").read_text())["checkpoints"]


def cohort():
    rows = sorted((r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"),
                  key=lambda r: (r["study"], r["subject"]))
    keys = [(r["study"], r["subject"]) for r in rows]
    outer = {(r["study"], r["subject"]): int(r["outer_fold"]) for r in csv.DictReader(open(ART / "b31_probe_outer_folds_v1.csv"))}
    return keys, [s for s, _ in keys], outer


def check_order(subject_level: Path, keys):
    rr = list(csv.reader(open(subject_level / "subject_order.csv")))
    i, j = rr[0].index("study"), rr[0].index("subject")
    if [(r[i], r[j]) for r in rr[1:]] != keys:
        sys.exit(f"{subject_level}: subject order differs from the frozen cohort order")


def write_once(name: str, obj: dict) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / name
    if p.exists():
        sys.exit(f"{p} exists; each analysis is run once")
    p.write_text(json.dumps(obj, indent=1, default=str))
    return p


def with_correct(m: dict, y_true, y_pred) -> dict:
    return m | {"n_correct": int(sum(a == b for a, b in zip(y_true, y_pred))), "n": len(y_true)}


# ----------------------------------------------------------------------------- Q2a (pure; unit-tested)
def one_nn(X: np.ndarray, keys, labels, outer) -> list[str]:
    """Frozen outer folds; StandardScaler fit on training; cosine on standardised features; ties -> first training row."""
    from sklearn.preprocessing import StandardScaler

    fold = np.array([outer[k] for k in keys])
    labels = np.asarray(labels)
    pred = np.empty(len(keys), dtype=object)
    for f in sorted(set(fold)):
        tr, te = np.where(fold != f)[0], np.where(fold == f)[0]
        sc = StandardScaler().fit(X[tr])
        a, b = sc.transform(X[te]), sc.transform(X[tr])
        a /= np.maximum(np.linalg.norm(a, axis=1, keepdims=True), 1e-300)
        b /= np.maximum(np.linalg.norm(b, axis=1, keepdims=True), 1e-300)
        pred[te] = labels[tr][np.argmax(a @ b.T, axis=1)]
    return list(pred)


def cmd_q2a():
    require_tag()
    keys, labels, outer = cohort()
    res = {"pretrained": {}, "random_init": {}}
    for c in plan13():
        d = EMBED / c["id"] / "subject_level"
        check_order(d, keys)
        p = one_nn(np.load(d / f"{PRIMARY}.npy"), keys, labels, outer)
        res["pretrained"][c["id"]] = with_correct(lib.metrics(labels, p), labels, p)
    for s in SEEDS:
        d = RANDOM_ROOT / f"seed{s}" / ARCH / "subject_level"
        check_order(d, keys)
        p = one_nn(np.load(d / f"{PRIMARY}.npy"), keys, labels, outer)
        res["random_init"][str(s)] = with_correct(lib.metrics(labels, p), labels, p)
    lin = json.loads((ART / "b31_13ckpt" / "baseline_random_init_v1.json").read_text())
    lin_mean = float(np.mean([lin[str(s)]["balanced_accuracy"] for s in SEEDS]))
    nn_mean = float(np.mean([res["random_init"][str(s)]["balanced_accuracy"] for s in SEEDS]))
    gain = nn_mean - lin_mean
    res["random_init_rule"] = {"one_nn_5seed_mean": nn_mean, "linear_5seed_mean": lin_mean, "difference": gain,
                               "threshold": MATERIAL,
                               "label": "random-init: study information more accessible to a nonlinear probe"
                               if gain >= MATERIAL - 1e-12 else "random-init: no material gain from the nonlinear probe"}
    res["limitation"] = "only one nonlinear probe; no difference does not mean no nonlinearly readable information"
    print(json.dumps(res["random_init_rule"], indent=1))
    write_once("q2a_one_nn_v1.json", res)


# ----------------------------------------------------------------------------- Q2b
def cmd_q2b():
    require_tag()
    import b31_baseline_lib as bl
    from threadpoolctl import threadpool_limits

    keys, labels, outer = cohort()
    summary = json.loads((ART / "b31_13ckpt" / "summary_v1.json").read_text())
    res = {"representations": {}, "not_buildable": []}
    with threadpool_limits(8):
        for rep in SENS:
            files = {s: RANDOM_ROOT / f"seed{s}" / ARCH / "subject_level" / f"{rep}.npy" for s in SEEDS}
            if not all(f.exists() for f in files.values()):
                res["not_buildable"].append(rep)
                continue
            seeds = {}
            for s, f in files.items():
                check_order(f.parent, keys)
                records, chosen = lib.nested_cv(np.load(f), keys, labels, outer)
                yt, yp = [r.true for r in records], [r.pred for r in records]
                seeds[str(s)] = with_correct(lib.metrics(yt, yp), yt, yp) | {"selected_C": {str(k): v["C"] for k, v in chosen.items()}}
                print(rep, s, round(seeds[str(s)]["balanced_accuracy"], 4), flush=True)
            rbas = [seeds[str(s)]["balanced_accuracy"] for s in SEEDS]
            pre = summary[rep]["balanced_accuracy"]
            if len(pre) != 13:
                sys.exit(f"{rep}: pretrained values for {len(pre)} checkpoints (need 13)")
            per = {c: {"pretrained_ba": v, "minus_random_mean": v - float(np.mean(rbas)),
                       "n_seeds_lower": int(sum(v - r > 0 for r in rbas)), "label": bl.judge_random_init(v, rbas)}
                   for c, v in sorted(pre.items())}
            res["representations"][rep] = {"random_init": seeds, "random_init_mean": float(np.mean(rbas)), "d4_per_checkpoint": per,
                                           "n_materially_above": sum(p["label"] == "materially above random-init baseline" for p in per.values()),
                                           "of": 13}
    write_once("q2b_random_init_reps_v1.json", res)


# ----------------------------------------------------------------------------- Q3 (pure parts unit-tested)
def item_stats(errors: list[tuple[str, str]], sig: dict, fields: tuple[int, ...]) -> dict:
    studies = sorted(sig)
    shared, included, expected = 0, 0, []
    for t, p in errors:
        if any(sig[t][j] == "missing" or sig[p][j] == "missing" for j in fields):
            continue
        included += 1
        shared += all(sig[t][j] == sig[p][j] for j in fields)
        others = [s for s in studies if s != t and all(sig[s][j] != "missing" for j in fields)]
        expected.append(np.mean([all(sig[s][j] == sig[t][j] for j in fields) for s in others]) if others else 0.0)
    obs = shared / included if included else None
    exp = float(np.mean(expected)) if expected else None
    conc = obs is not None and exp is not None and obs >= 2 * exp and shared >= 5
    return {"errors_included": included, "errors_excluded_missing": len(errors) - included, "shared": shared,
            "observed_share": obs, "expected_share": exp, "concentrated": bool(conc)}


def load_primary_oof() -> dict:
    """{checkpoint: {(study, subject): (true, pred)}} for the 13 checkpoints' primary OOF predictions."""
    out = {}
    for r in csv.DictReader(open(ART / "b31_probe_oof_predictions_v1.csv")):
        if r["analysis"] == "primary" and r["representation"] == PRIMARY:
            out.setdefault(r["checkpoint"], {})[(r["study"], r["subject"])] = (r["true_study"], r["predicted_study"])
    for c in plan13():
        if c["id"] in PILOT:
            continue
        for r in csv.DictReader(open(ART / "b31_13ckpt" / c["id"].replace("/", "__") / "oof_predictions.csv")):
            if r["representation"] == PRIMARY:
                out.setdefault(c["id"], {})[(r["study"], r["subject"])] = (r["true_study"], r["predicted_study"])
    if len(out) != 13 or any(len(v) != 105 for v in out.values()):
        sys.exit("need 13 checkpoints x 105 primary OOF predictions")
    return out


def cmd_q3():
    require_tag()
    oof = load_primary_oof()
    sig = json.loads((ART / "b31_baseline_d1_v2.json").read_text())["signatures"]
    errors = [(t, p) for c in sorted(oof) for k, (t, p) in sorted(oof[c].items()) if t != p]
    items = {}
    for name, fields in ITEMS.items():
        st = item_stats(errors, sig, fields)
        st["label"] = f"errors concentrated among studies sharing {name}" if st["concentrated"] else "not concentrated"
        items[name] = st
    per_subject = {}
    for c in oof:
        for k, (t, p) in oof[c].items():
            per_subject.setdefault(k, 0)
            per_subject[k] += t != p
    repeated = sorted([{"study": k[0], "subject": k[1], "n_checkpoints_misclassified": n} for k, n in per_subject.items() if n >= 7],
                      key=lambda d: (d["study"], d["subject"]))
    res = {"n_errors": len(errors), "items": items,
           "n_subjects_misclassified_any": sum(n > 0 for n in per_subject.values()),
           "n_subjects_misclassified_ge7_of_13": len(repeated), "subjects_misclassified_ge7_of_13": repeated,
           "misclassification_count_distribution": {str(n): sum(v == n for v in per_subject.values()) for n in range(14)},
           "signature_source": "artifacts/b31_baseline_d1_v2.json (first subject per study)", "test": "none (descriptive)"}
    print(json.dumps({k: {x: v[x] for x in ("observed_share", "expected_share", "shared", "label")} for k, v in items.items()}, indent=1))
    write_once("q3_error_structure_v1.json", res)


# ----------------------------------------------------------------------------- Q4 (pure parts unit-tested)
def trend_statistic(c: np.ndarray) -> tuple[float, np.ndarray]:
    """c: [n_subjects, 6] scale-mean correctness (scales ordered by pretraining hours). Returns (L, within-subject ranks)."""
    from scipy.stats import rankdata

    ranks = rankdata(c, axis=1, method="average")
    w = np.arange(1, c.shape[1] + 1, dtype=float)
    return float((ranks.sum(axis=0) * w).sum()), ranks


def permutation_null(ranks: np.ndarray, n: int, seed: int, batch: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    w = np.arange(1, ranks.shape[1] + 1, dtype=float)
    out = np.empty(n)
    done = 0
    while done < n:
        b = min(batch, n - done)
        perm = np.argsort(rng.random((b, ranks.shape[0], ranks.shape[1])), axis=2)
        permuted = np.take_along_axis(np.broadcast_to(ranks, perm.shape), perm, axis=2)
        out[done:done + b] = (permuted @ w).sum(axis=1)
        done += b
    return out


def two_sided_p(L: float, null: np.ndarray, mean: float) -> float:
    return float((np.sum(np.abs(null - mean) >= abs(L - mean) - 1e-9) + 1) / (len(null) + 1))


def cmd_q4():
    require_tag()
    oof = load_primary_oof()
    keys, _, _ = cohort()
    cfg = plan13()
    scales = sorted({c["scale_hours"] for c in cfg})
    c = np.zeros((len(keys), len(scales)))
    for j, s in enumerate(scales):
        ck = [x["id"] for x in cfg if x["scale_hours"] == s]
        c[:, j] = np.mean([[float(oof[k_][k][0] == oof[k_][k][1]) for k in keys] for k_ in ck], axis=0)
    L, ranks = trend_statistic(c)
    mean = 3.5 * len(keys) * sum(range(1, len(scales) + 1))
    null = permutation_null(ranks, Q4_N, Q4_SEED, Q4_BATCH)
    p = two_sided_p(L, null, mean)
    res = {"status": "exploratory (pattern found in the same data); p is not confirmatory",
           "scales_hours_in_order": scales, "weights": list(range(1, len(scales) + 1)),
           "L_observed": L, "null_mean_exact": mean, "null_mean_empirical": float(null.mean()), "null_sd_empirical": float(null.std()),
           "direction": "lower with larger scale" if L < mean else ("higher with larger scale" if L > mean else "none"),
           "p_two_sided_exploratory": p, "n_permutations": Q4_N, "seed": Q4_SEED, "batch": Q4_BATCH,
           "n_subjects_varying_across_scales": int(np.sum(np.ptp(c, axis=1) > 0)),
           "rank_sums_R_s": dict(zip(map(str, scales), ranks.sum(axis=0).tolist())),
           "mean_c_by_scale": dict(zip(map(str, scales), c.mean(axis=0).tolist())),
           "follow_up": "SCALE-TREND FOLLOW-UP = NO-GO" if p > 0.10 else "SCALE-TREND FOLLOW-UP = ELIGIBLE",
           "rule": "p > 0.10 -> NO-GO; p <= 0.10 -> ELIGIBLE (fixed 2026-11-30 before computation)"}
    print(json.dumps({k: res[k] for k in ("L_observed", "null_mean_exact", "direction", "p_two_sided_exploratory",
                                          "n_subjects_varying_across_scales", "follow_up")}, indent=1))
    write_once("q4_scale_order_trend_v1.json", res)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("cmd", choices=["q2a", "q2b", "q3", "q4"])
    a = p.parse_args(argv)
    {"q2a": cmd_q2a, "q2b": cmd_q2b, "q3": cmd_q3, "q4": cmd_q4}[a.cmd]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
