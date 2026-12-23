"""Zero-variance column check (user question 2, 2026-12-09). Synthetic data only; synthetic labels; CPU; nothing written
outside the scratchpad. Frozen functions are imported, not modified.

Families: DENSE-OCC / DENSE-INT / DENSE (n = 6 and 12) made with the real ext2_pilot_v2.coarse from synthetic 3-D brains,
Q1 (absolute) made with the real b31_posthoc_q1_v1.cell_features, plus edge cases.
Functions: set3.u5_run (via ext2 sex_ba and directly), ext1 study probe (e4.probe_ba with ext1 inner folds),
e4.fewshot_ext1, set3.r2_study, ext2 ridge_loso (S4), ext2 sex_ba_resid (S5), and the ext2 bootstrap engine (run_tasks).
Each call runs twice: (1) warnings recorded, outputs checked finite; (2) numpy floating errors raised
(divide / invalid / overflow -> exception)."""
import hashlib
import json
import sys
import time
import traceback
import warnings
from pathlib import Path

import numpy as np

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "research_tests")]
sys.dont_write_bytecode = True
import ext2_analysis_v1 as A           # noqa: E402
import ext1_analysis_v4 as e4          # noqa: E402
import b31_posthoc_set3_v1 as s3       # noqa: E402
import b31_posthoc_q1_v1 as q1         # noqa: E402
from ext2_pilot_v2 import coarse       # noqa: E402

N_ST, N_F, N_M = 18, 10, 10
rng = np.random.default_rng(20261209)
studies = np.array([f"st{s:02d}" for s in range(N_ST) for _ in range(N_F + N_M)], dtype=object)
sex = np.array([("F" if i < N_F else "M") for _ in range(N_ST) for i in range(N_F + N_M)], dtype=object)
subj = np.array([f"sub-{s:02d}{i:02d}" for s in range(N_ST) for i in range(N_F + N_M)], dtype=object)
keys = [(a, b) for a, b in zip(studies, subj)]
N = len(keys)


def h(s):
    return int(hashlib.sha256(s.encode()).hexdigest()[:8], 16)


# ext1-style outer folds: per (study, sex) stratum, hash order mod 5
outer = {}
for st in sorted(set(studies)):
    for sx in "FM":
        ks = sorted([k for k, x in zip(keys, sex) if k[0] == st and x == sx], key=lambda k: h(f"{k[0]}|{k[1]}"))
        for i, k in enumerate(ks):
            outer[k] = i % 5
rows = [{"study": k[0], "subject": k[1], "sex": x} for k, x in zip(keys, sex)]

# ---- synthetic brains on a 48 x 54 x 48 grid (2 mm-like); per-study centre shift and FOV cut; sex -> size
shape = (48, 54, 48)
g = np.stack(np.meshgrid(*[np.arange(n) for n in shape], indexing="ij"), -1).astype(np.float64)
dense = {6: [], 12: []}
for i in range(N):
    s = int(studies[i][2:])
    size = 1.0 + (0.04 if sex[i] == "M" else -0.03) + 0.02 * rng.normal()
    shift = np.array([0.0, 0.0, 0.0])
    if s == 3:
        shift = np.array([6.0, 0.0, 0.0])          # study 3 alone reaches cells nobody else reaches
    c = (np.array(shape) - 1) / 2 + shift + rng.normal(scale=0.7, size=3)
    brain = np.sqrt(((g - c) ** 2).sum(-1)) / size < 19.0
    if s == 5:
        brain[:, :, 40:] = False                     # study 5: FOV cut at the top (cells empty only in study 5)
    mean_img = np.where(brain, 100.0 + (2.0 if sex[i] == "F" else 0.0) + rng.normal(size=shape), 0.0).astype(np.float32)
    sd_img = np.where(brain, 5.0 + 0.3 * rng.normal(size=shape), 0.0).astype(np.float32)
    for n in (6, 12):
        cm, cs = coarse(mean_img, brain, n), coarse(sd_img, brain, n)
        dense[n].append(np.concatenate([cm[0], cs[0], cm[1]]))
F = {}
for n in (6, 12):
    X3 = np.stack(dense[n]).astype(np.float64)
    F.update(A.dense_parts(X3, n))

# ---- Q1 (absolute) with the real cell_features: patches in a sub-box (many cells empty for everybody)
q = []
for i in range(N):
    npch = 150 + int(rng.integers(0, 40))
    coord = rng.uniform(-40, 40, size=(npch, 3)) + (5.0 if studies[i] == "st07" else 0.0)
    mu = rng.normal(size=npch) + (0.2 if sex[i] == "F" else 0.0)
    sg = np.abs(rng.normal(1.0, 0.1, size=npch))
    q.append(q1.cell_features(mu, sg, q1.flat_cells(q1.cells_absolute(coord))))
F["Q1_absolute"] = np.stack(q)

# ---- edge cases (added to a small informative block so the families stay usable)
base = rng.normal(size=(N, 5)) + (sex == "F")[:, None] * 0.5
one_subject = np.zeros((N, 1)); one_subject[17, 0] = 1.0
study_const = np.array([float(int(s[2:])) for s in studies])[:, None]
only_study3 = np.where(studies == "st03", 1.0 + rng.normal(scale=0.1, size=N), 0.0)[:, None]
F["EDGE_mixed"] = np.hstack([base, np.zeros((N, 3)), np.ones((N, 3)), one_subject, study_const, only_study3])
F["EDGE_all_constant"] = np.ones((N, 6))

SCALE1 = -np.log(1.0 + 0.05 * (sex == "M") + 0.02 * rng.normal(size=N))
SCALE3 = np.column_stack([SCALE1 / 3 + 0.01 * rng.normal(size=N) for _ in range(3)])


def finite_tree(x):
    if x is None:
        return True
    if isinstance(x, dict):
        return all(finite_tree(v) for v in x.values())
    if isinstance(x, (list, tuple)):
        return all(finite_tree(v) for v in x)
    if isinstance(x, (float, np.floating)):
        return bool(np.isfinite(x))
    if isinstance(x, np.ndarray) and x.dtype.kind == "f":
        return bool(np.isfinite(x).all())
    return True


def call(name, fam, fn):
    out = {"function": name, "family": fam}
    for mode in ("record", "raise"):
        t0 = time.time()
        old = np.seterr(divide="raise", invalid="raise", over="raise", under="ignore") if mode == "raise" else None
        try:
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always")
                r = fn()
            out[mode] = {"ok": True, "finite": finite_tree(r), "seconds": round(time.time() - t0, 1),
                         "warnings": sorted({f"{x.category.__name__}: {str(x.message)[:90]} @{Path(x.filename).name}:{x.lineno}" for x in w})}
            if mode == "record":
                out["value"] = summarize(name, r)
        except Exception as e:  # noqa: BLE001
            tb = traceback.extract_tb(e.__traceback__)[-1]
            out[mode] = {"ok": False, "exception": f"{type(e).__name__}: {e}"[:200], "at": f"{Path(tb.filename).name}:{tb.lineno}"}
        finally:
            if old is not None:
                np.seterr(**old)
    print(json.dumps(out), flush=True)
    return out


def summarize(name, r):
    if isinstance(r, float):
        return round(r, 4)
    if name == "probe":
        return {"balanced_accuracy": r.get("balanced_accuracy"), "n": r["n"]}
    if name == "r2_study":
        return {k: r[k] for k in ("R2_study", "n_features_used", "n_features_zero_variance_dropped")}
    if name == "ridge_S4":
        return {"pearson_all": r["pearson_all"], "pearson_study_weighted": r["pearson_study_weighted"], "undefined": r["studies_undefined"]}
    if name == "u5_direct":
        return {"BA": r["balanced_accuracy_pooled"], "null_mean": r["null_mean"]}
    if name == "fewshot":
        return r
    if name == "u5_folds_finite":
        return r
    if name == "bootstrap":
        return {"shape": list(r.shape), "nan": int(np.isnan(r).sum())}
    return str(r)[:80]


labels_study = [k[0] for k in keys]
perms = [np.random.default_rng(41001).permutation(N) for _ in range(20)]
results = []
fams = ["DENSE-OCC_12", "DENSE-INT_12", "DENSE_12", "DENSE-OCC_6", "DENSE-INT_6", "Q1_absolute", "EDGE_mixed", "EDGE_all_constant"]
for fam in fams:
    X = F[fam]
    ptp = np.ptp(X, 0)
    col = {"family": fam, "n_columns": int(X.shape[1]), "zero_variance_all": int((ptp == 0).sum()),
           "zero_in_some_LOSO_training_fold": int(sum(((np.ptp(X[studies != s], 0) == 0) & (ptp > 0)).sum() > 0
                                                      for s in sorted(set(studies)))),
           "columns_constant_in_some_training_fold": int(np.any([(np.ptp(X[studies != s], 0) == 0) & (ptp > 0)
                                                                for s in sorted(set(studies))], axis=0).sum())}
    print(json.dumps({"columns": col}), flush=True)
    results.append({"columns": col})
    elig = np.isin(sex, ["F", "M"])
    results.append(call("u5_folds_finite", fam, lambda: {"Ztr_finite": all(np.isfinite(f["Ztr"]).all() for f in s3.loso_folds(X, studies, elig)),
                                                         "Ute_finite": all(np.isfinite(f["Ute"]).all() for f in s3.loso_folds(X, studies, elig)),
                                                         "zero_test_rows": int(sum((np.linalg.norm(f["Ute"], axis=1) == 0).sum() for f in s3.loso_folds(X, studies, elig)))}))
    results.append(call("u5_direct", fam, lambda: s3.u5_run(X, studies, sex, [])))
    results.append(call("sex_ba", fam, lambda: A.sex_ba(X, studies, sex)))
    results.append(call("S5_resid", fam, lambda: A.sex_ba_resid(X, SCALE3, studies, sex)))
    results.append(call("fewshot", fam, lambda: {str(m): float(s3.balanced_accuracy(labels_study, e4.fewshot_ext1(X, keys, labels_study, outer, m))) for m in (1, 2, 3, 4)}))
    results.append(call("r2_study", fam, lambda: s3.r2_study(X, labels_study, perms)))
    results.append(call("ridge_S4", fam, lambda: A.ridge_loso(X, SCALE1, studies)))
    if True:
        results.append(call("probe", fam, lambda: e4.probe_ba(X, keys, labels_study, outer, inner_fn=lambda o, f: e4.inner_folds(rows, outer, f))))
    idx = A.bootstrap_indices(keys, list(sex), 10, 20261208)
    tasks = [{"name": "sex", "kind": "sex", "X": X}, {"name": "S5", "kind": "sex_resid", "X": X, "Z": SCALE3}]
    results.append(call("bootstrap", fam, lambda: A.run_tasks(tasks, idx, studies, sex, {}, processes=2)))

Path("/tmp/claude-1001/s/425011097999/scratchpad/zero_var_check.json").write_text(json.dumps(results, indent=1, default=str))
print("DONE", flush=True)
