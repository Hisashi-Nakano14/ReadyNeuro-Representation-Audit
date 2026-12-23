#!/usr/bin/env python
"""EXT2 analysis v1 (b31-probe venv: numpy, scikit-learn, threadpoolctl; no fmrifm, no torch).

Plan: artifacts/ext2_analysis_plan_v3.md (tag ext2-analysis-plan-v3) + annex artifacts/ext2_analysis_plan_v3_annex_v1.md
+ amendment 1 artifacts/ext2_analysis_plan_v3_amendment1.md (tag ext2-analysis-plan-v3-amend1).
Instruction: artifacts/CC_instruction_ext2_analysis_code_and_chain_v1.md (H3).

Entry points (only these two read a label file; every other function takes arrays):
  analyze(cfg)            main analysis (plan 3, 4; amendment 1). Run once on real data by the chain's last stage.
  analyze_ds007857(cfg)   plan 5 (analysis 1 and 2). Run later by the ds007857 chain (next instruction).
Frozen ext1 / b31 functions are imported and called unchanged (set3.u5_run, ext1 v4 folds / probe / few-shot, ...).
Run once: an existing result (or stop) file makes both entries refuse to start.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
import warnings  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))

PLAN_TAG, AMEND_TAG, CODE_TAG = "ext2-analysis-plan-v3", "ext2-analysis-plan-v3-amend1", "ext2-analysis-code-freeze-v1"
PLAN_FILE = ART / "ext2_analysis_plan_v3.md"
AMEND_FILE = ART / "ext2_analysis_plan_v3_amendment1.md"
SEED_BOOT, N_BOOT = 20261208, 5000               # plan 3.3
EVAL_LO = 0.55                                    # plan 3.4
LO, HI = 1 / 3, 2 / 3                             # plan 3.5
FLAG_DROP = 0.10                                  # plan 3.7
MATCH_TOL = 1e-12                                 # annex 6.7 (ext1 TOL)
EXCL_LIMIT, MIN_STUDIES, F_MIN, M_MIN = 33, 8, 5, 5   # processing plan v1; ext1 prereg
DENSE_N, DENSE_MAIN = (6, 12, 24), 12             # plan 2.3
DENSE_MISSING_MAX = 0.05                          # amendment 1-2
RIDGE_ALPHAS = tuple(10.0 ** k for k in range(-2, 5))   # plan S4: 1e-2 .. 1e4, 7 values
SEED_U1, N_PERM = 41001, 1000                     # ext1 U1 (plan S7: same procedure)
DS_SEED, DS_REPS, DS_FOLDS, DS_MIN = 20261208, 20, 5, 30   # plan 5
PROD_ROOT = "/data1/test/readyneuro/ext2/chain_v1"          # production: n_boot must be 5,000 there
GEO_NAMES = ("n_patches", "coord_mean_x", "coord_mean_y", "coord_mean_z", "coord_sd_x", "coord_sd_y", "coord_sd_z")
SEXES = ("F", "M")


# ============================================================================= small helpers
def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def sha256_file(p: Path) -> str:
    x = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            x.update(b)
    return x.hexdigest()


def key_of(shard: str) -> tuple[str, str]:
    st, lab = shard.split("__", 1)
    return st, f"sub-{lab}"


def shard_of(key: tuple[str, str]) -> str:
    return f"{key[0]}__{key[1].removeprefix('sub-')}"


def geo_columns() -> list[int]:
    import b31_baseline_lib as bl
    return [bl.D2_FEATURES.index(n) for n in GEO_NAMES]


# ============================================================================= plan text (verbatim outputs)
TABLE_HEADS = {
    ("REMOVED", "REMOVED"): "- GEO が REMOVED、EMB が REMOVED:",
    ("REMOVED", "RETAINED"): "- GEO が REMOVED、EMB が RETAINED:",
    ("REMOVED", "PARTIAL"): "- GEO が REMOVED、EMB が PARTIAL:",
    "GEO_PARTIAL_OR_RETAINED": "- GEO が PARTIAL または RETAINED:",
    "GEO_NOT_EVALUABLE": "- GEO が評価できない:",
}
CAVEAT_FLAG = "表現の大きな劣化の可能性がある"                 # plan 3.7
CAVEAT_LOSO = "1 study の除外で区分の境界を越える"            # plan 3.8
NOT_EVALUABLE = "R で読めないので評価できない"                # plan 3.4
NO_RHO = "その族は ρ による解釈を行わない"                     # plan 3.3


def table_rows(plan_text: str) -> dict:
    """The bullets of plan 3.6, verbatim (head line + its indented continuation lines)."""
    sec = plan_text.split("### 3.6 解釈の表", 1)[1].split("\n### ", 1)[0]
    lines = sec.splitlines()
    out = {}
    for k, head in TABLE_HEADS.items():
        i = lines.index(head)
        block = [lines[i]]
        for ln in lines[i + 1:]:
            if ln.startswith("  ") and ln.strip():
                block.append(ln)
            else:
                break
        out[k] = "\n".join(block)
    return out


def amendment_property_note(amend_text: str) -> str:
    """Amendment 1-1, the paragraph under 理由 (the 1-D classification property), verbatim."""
    sec = amend_text.split("## 追補 1-1", 1)[1]
    para = sec.split("理由\n", 1)[1].split("\n\n", 1)[0]
    return para


# ============================================================================= quantities (plan 3.2-3.5)
def rho(ba_a, ba_r):
    """(BA_A - 0.5) / (BA_R - 0.5); None when the denominator is <= 0 (plan 3.3)."""
    d = ba_r - 0.5
    return None if d <= 0 else (ba_a - 0.5) / d


def band(r) -> str:
    """plan 3.8 bands: <= 1/3, between, >= 2/3; an undefined rho is its own band (annex-2 interpretation)."""
    if r is None:
        return "undefined"
    return "le_1/3" if r <= LO else ("ge_2/3" if r >= HI else "between")


def category(est, ci_lo, ci_hi):
    """plan 3.5. None when rho is not interpreted (undefined estimate or a non-finite interval end)."""
    import math
    if est is None or ci_lo is None or ci_hi is None or not (math.isfinite(ci_lo) and math.isfinite(ci_hi)):
        return None
    if est <= LO and ci_hi < HI:
        return "REMOVED"
    if est >= HI and ci_lo > LO:
        return "RETAINED"
    return "PARTIAL"


def evaluable(ba_r_ci_lo: float) -> bool:
    return bool(ba_r_ci_lo > EVAL_LO)                      # plan 3.4


def quantile_inf(x, q: float) -> float:
    """numpy.quantile (default 'linear'); when the two order statistics around q include an infinity, that infinity."""
    import numpy as np
    x = np.sort(np.asarray(x, dtype=np.float64))
    if np.all(np.isfinite(x)):
        return float(np.quantile(x, q))
    pos = q * (len(x) - 1)
    i = int(np.floor(pos))
    a, b = x[i], x[min(i + 1, len(x) - 1)]
    if np.isinf(a):
        return float(a)
    if pos == i:
        return float(a)
    if np.isinf(b):
        return float(b)
    return float(a + (b - a) * (pos - i))


def ci(values) -> list:
    import numpy as np
    v = np.asarray(values, dtype=np.float64)
    return [float(np.quantile(v, 0.025)), float(np.quantile(v, 0.975))]


def rho_interval(boot_r, boot_a) -> dict:
    """plan 3.3: reps with BA_R - 0.5 <= 0 are kept, as -inf for the lower end and +inf for the upper end."""
    import numpy as np
    r, a = np.asarray(boot_r, np.float64), np.asarray(boot_a, np.float64)
    den = r - 0.5
    ok = den > 0
    val = np.where(ok, (a - 0.5) / np.where(ok, den, 1.0), 0.0)
    lo = quantile_inf(np.where(ok, val, -np.inf), 0.025)
    hi = quantile_inf(np.where(ok, val, np.inf), 0.975)
    return {"ci": [lo, hi], "n_denominator_le_0": int((~ok).sum()), "finite": bool(np.isfinite(lo) and np.isfinite(hi))}


def four(ba_r, ba_a, boot_r=None, boot_a=None) -> dict:
    """The 4 quantities of plan 3.2 (+ intervals of 3.3 when bootstrap values are given)."""
    import numpy as np
    out = {"BA_R": ba_r, "BA_A": ba_a, "dBA": ba_a - ba_r, "rho": rho(ba_a, ba_r)}
    if boot_r is not None:
        br, ba = np.asarray(boot_r, np.float64), np.asarray(boot_a, np.float64)
        ri = rho_interval(br, ba)
        out.update({"BA_R_ci": ci(br), "BA_A_ci": ci(ba), "dBA_ci": ci(ba - br), "rho_ci": ri["ci"],
                    "n_denominator_le_0": ri["n_denominator_le_0"], "rho_ci_finite": ri["finite"]})
    return out


def judge(q: dict) -> dict:
    """plan 3.4 + 3.5 + 3.3 (no rho interpretation if an interval end is not finite)."""
    ev = evaluable(q["BA_R_ci"][0])
    if not ev:
        return {"evaluable": False, "status": "not_evaluable", "note": NOT_EVALUABLE, "category": None}
    if not q["rho_ci_finite"] or q["rho"] is None:
        return {"evaluable": True, "status": "no_rho_interpretation", "note": NO_RHO, "category": None}
    c = category(q["rho"], q["rho_ci"][0], q["rho_ci"][1])
    return {"evaluable": True, "status": c, "note": None, "category": c}


def table_row(geo: dict, emb: dict, rows: dict):
    """plan 3.6. Returns (key, verbatim text) or (None, reason) when the table has no row for the case."""
    if geo["status"] == "not_evaluable":
        return "GEO_NOT_EVALUABLE", rows["GEO_NOT_EVALUABLE"]
    if geo["status"] in ("PARTIAL", "RETAINED"):
        return "GEO_PARTIAL_OR_RETAINED", rows["GEO_PARTIAL_OR_RETAINED"]
    if geo["status"] == "REMOVED":
        if emb["status"] in ("REMOVED", "RETAINED", "PARTIAL"):
            return f"REMOVED|{emb['status']}", rows[("REMOVED", emb["status"])]
        return None, f"no row in the 3.6 table: GEO REMOVED, EMB {emb['status']}"
    return None, f"no row in the 3.6 table: GEO {geo['status']}"


# ============================================================================= bootstrap (plan 3.3; annex 5)
def strata_order(keys: list, sex: list) -> list[list[int]]:
    """Strata (study, sex) ascending (F before M), subjects by ID ascending; positions into `keys`."""
    groups: dict = {}
    for i, (k, s) in enumerate(zip(keys, sex)):
        groups.setdefault((k[0], s), []).append(i)
    return [sorted(groups[g], key=lambda i: keys[i][1]) for g in sorted(groups)]


def bootstrap_indices(keys: list, sex: list, n: int = N_BOOT, seed: int = SEED_BOOT):
    """One default_rng(seed); rep by rep, stratum by stratum: rng.integers(0, n_s, size=n_s). int32 [n, N]."""
    import numpy as np
    strata = [np.asarray(s, dtype=np.int64) for s in strata_order(keys, sex)]
    rng = np.random.default_rng(seed)
    out = np.empty((n, len(keys)), dtype=np.int32)
    for b in range(n):
        out[b] = np.concatenate([s[rng.integers(0, len(s), size=len(s))] for s in strata])
    return out


def index_sha256(idx) -> str:
    import numpy as np
    a = np.ascontiguousarray(idx, dtype="<i4")
    return sha256_bytes(str(a.shape).encode() + a.tobytes())


# ============================================================================= sex identification (plan 3.1)
def sex_ba(X, studies, sex) -> float:
    """The ext1 H2 function, frozen (set3.u5_run): LOSO, training-row standardisation, study-balanced centroids,
    cosine nearest centroid, pooled BA. perms=[] (annex 6.2): its p / null fields are not used."""
    import b31_posthoc_set3_v1 as s3
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return float(s3.u5_run(X, studies, sex, [])["balanced_accuracy_pooled"])


def sex_u5(X, studies, sex) -> dict:
    import b31_posthoc_set3_v1 as s3
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        r = s3.u5_run(X, studies, sex, [])
    return {k: r[k] for k in ("balanced_accuracy_pooled", "per_study_balanced_accuracy", "n_subjects", "n_studies")}


def sex_pred(X, studies, sex):
    """Per-subject predictions of the same procedure (for the audit file only)."""
    import numpy as np
    import b31_posthoc_set3_v1 as s3
    eligible = np.isin(sex, ["F", "M"])
    folds = s3.loso_folds(X, studies, eligible)
    return s3.loso_predict(folds, sex, ["F", "M"], study_balanced=True)


def loso_folds_resid(X, Z, studies, eligible):
    """set3.loso_folds with one added step (plan S5): in each fold, every column of X is regressed on [1, Z] by least
    squares on the training rows; the same coefficients make the residuals of the held-out study. Z=None skips that
    step, and then the folds are those of set3.loso_folds (test 10)."""
    import numpy as np
    import b31_posthoc_set3_v1 as s3
    X = np.asarray(X, dtype=np.float64)
    folds = []
    for s in sorted(set(studies[eligible].tolist())):
        tr = np.where(eligible & (studies != s))[0]
        te = np.where(eligible & (studies == s))[0]
        Xtr, Xte = X[tr], X[te]
        if Z is not None:
            Dtr = np.column_stack([np.ones(len(tr)), np.asarray(Z, np.float64)[tr]])
            Dte = np.column_stack([np.ones(len(te)), np.asarray(Z, np.float64)[te]])
            B = np.linalg.lstsq(Dtr, Xtr, rcond=None)[0]
            Xtr, Xte = Xtr - Dtr @ B, Xte - Dte @ B
        tf = s3.fit_standardizer(Xtr)
        st = sorted(set(studies[tr].tolist()))
        G = np.zeros((len(tr), len(st)))
        G[np.arange(len(tr)), [st.index(x) for x in studies[tr]]] = 1.0
        folds.append({"study": s, "tr": tr, "te": te, "Ztr": tf(Xtr), "Ute": s3.unit_rows(tf(Xte)), "G": G})
    return folds


def sex_ba_resid(X, Z, studies, sex) -> float:
    import numpy as np
    import b31_posthoc_set3_v1 as s3
    eligible = np.isin(sex, ["F", "M"])
    folds = loso_folds_resid(X, Z, studies, eligible)
    idx = np.where(eligible)[0]
    pred = s3.loso_predict(folds, sex, ["F", "M"], study_balanced=True)
    return float(s3.balanced_accuracy(sex[idx], pred[idx]))


# ============================================================================= AUC (amendment 1-1)
def auc_f_gt_m(x, sex) -> float | None:
    """P(value of a woman > value of a man); ties count 1/2 (annex-2 interpretation). None without both sexes."""
    import numpy as np
    x, sex = np.asarray(x, np.float64), np.asarray(sex, dtype=object)
    f, m = np.sort(x[sex == "F"]), np.sort(x[sex == "M"])
    if len(f) == 0 or len(m) == 0:
        return None
    less = np.searchsorted(m, f, side="left")
    leq = np.searchsorted(m, f, side="right")
    return float((less.sum() + 0.5 * (leq - less).sum()) / (len(f) * len(m)))


def auc_study_weighted(x, sex, studies) -> float | None:
    """(b): per-study AUC, weighted by the study's number of subjects (studies with both sexes)."""
    import numpy as np
    x, sex, studies = np.asarray(x, np.float64), np.asarray(sex, dtype=object), np.asarray(studies, dtype=object)
    num = den = 0.0
    for s in sorted(set(studies.tolist())):
        j = studies == s
        a = auc_f_gt_m(x[j], sex[j])
        if a is not None:
            num += a * j.sum()
            den += j.sum()
    return None if den == 0 else float(num / den)


# ============================================================================= S4 ridge (plan S4; annex 6.8)
def _ridge_fit_predict(Xtr, ytr, Xte, alpha):
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler
    m = Pipeline([("scaler", StandardScaler()), ("ridge", Ridge(alpha=alpha))]).fit(Xtr, ytr)
    return m.predict(Xte)


def ridge_choose_alpha(X, y, studies, alphas=RIDGE_ALPHAS):
    """Inner LOSO over the training studies; MSE over all inner held-out predictions; ties -> the larger alpha."""
    import numpy as np
    mse = {}
    for a in alphas:
        pred = np.empty(len(y))
        for s in sorted(set(studies.tolist())):
            tr, te = studies != s, studies == s
            pred[te] = _ridge_fit_predict(X[tr], y[tr], X[te], a)
        mse[a] = float(np.mean((pred - y) ** 2))
    best = min(mse.values())
    return max(a for a in alphas if mse[a] <= best + 1e-12 * max(1.0, abs(best))), mse


def pearson(a, b):
    import numpy as np
    a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
    if len(a) < 2 or np.ptp(a) == 0 or np.ptp(b) == 0:
        return None
    return float(np.corrcoef(a, b)[0, 1])


def ridge_loso(X, y, studies) -> dict:
    import numpy as np
    X, y, studies = np.asarray(X, np.float64), np.asarray(y, np.float64), np.asarray(studies, dtype=object)
    pred, chosen = np.empty(len(y)), {}
    for s in sorted(set(studies.tolist())):
        tr, te = studies != s, studies == s
        a, _ = ridge_choose_alpha(X[tr], y[tr], studies[tr])
        chosen[s] = a
        pred[te] = _ridge_fit_predict(X[tr], y[tr], X[te], a)
    per, num, den, undefined = {}, 0.0, 0.0, []
    for s in sorted(set(studies.tolist())):
        j = studies == s
        r = pearson(pred[j], y[j])
        per[s] = r
        if r is None:
            undefined.append(s)
        else:
            num += r * j.sum()
            den += j.sum()
    return {"pearson_all": pearson(pred, y), "pearson_study_weighted": None if den == 0 else float(num / den),
            "pearson_by_study": per, "studies_undefined": undefined, "alpha_by_held_out_study": chosen}


# ============================================================================= DENSE / GEO / families
def dense_parts(X3, n: int) -> dict:
    """features layout [INT mean (n^3), INT sd (n^3), OCC (n^3)] -> the 3 families of plan 2.3."""
    c = n ** 3
    return {f"DENSE_{n}": X3, f"DENSE-INT_{n}": X3[:, :2 * c], f"DENSE-OCC_{n}": X3[:, 2 * c:3 * c]}


# ============================================================================= bootstrap engine (parallel, deterministic)
_G: dict = {}


def _boot_chunk(args):
    """Reps [a, b) of every task; 1 BLAS thread; pure function of the global data and the reps."""
    import numpy as np
    from threadpoolctl import threadpool_limits
    a, b = args
    g = _G
    out = np.full((b - a, len(g["tasks"])), np.nan)
    with threadpool_limits(1):
        for r in range(a, b):
            full = g["idx"][r]
            for t, task in enumerate(g["tasks"]):
                idx = full if task.get("subset") is None else full[g["subsets"][task["subset"]][full]]
                st, sx = g["studies"][idx], g["sex"][idx]
                if task["kind"] == "sex":
                    out[r - a, t] = sex_ba(task["X"][idx], st, sx)
                elif task["kind"] == "sex_resid":
                    out[r - a, t] = sex_ba_resid(task["X"][idx], task["Z"][idx], st, sx)
                elif task["kind"] == "auc_all":
                    v = auc_f_gt_m(task["X"][idx], sx)
                    out[r - a, t] = np.nan if v is None else v
                elif task["kind"] == "auc_study":
                    v = auc_study_weighted(task["X"][idx], sx, st)
                    out[r - a, t] = np.nan if v is None else v
    return a, out


def run_tasks(tasks: list[dict], idx, studies, sex, subsets: dict, processes: int, chunk: int = 25):
    """Values [n_reps, n_tasks]; independent of `processes` (each rep is computed alone, in 1 thread)."""
    import multiprocessing as mp
    import numpy as np
    _G.clear()
    _G.update({"tasks": tasks, "idx": idx, "studies": studies, "sex": sex, "subsets": subsets})
    n = len(idx)
    jobs = [(a, min(a + chunk, n)) for a in range(0, n, chunk)]
    res = np.full((n, len(tasks)), np.nan)
    if processes <= 1:
        for j in jobs:
            a, o = _boot_chunk(j)
            res[a:a + len(o)] = o
    else:
        with mp.get_context("fork").Pool(processes) as pool:
            for a, o in pool.imap_unordered(_boot_chunk, jobs):
                res[a:a + len(o)] = o
    _G.clear()
    return res


# ============================================================================= study identification (S2, S7, S8; 3.7)
def _probe_job(args):
    name, X, keys, labels, outer, rows648 = args
    import ext1_analysis_v4 as e4
    from threadpoolctl import threadpool_limits
    with threadpool_limits(1):
        r = e4.probe_ba(X, keys, labels, outer, inner_fn=lambda o, f: e4.inner_folds(rows648, outer, f))
    return name, r


def _fewshot_job(args):
    name, X, keys, labels, outer, ms = args
    import b31_posthoc_set3_v1 as s3
    import ext1_analysis_v4 as e4
    from threadpoolctl import threadpool_limits
    with threadpool_limits(1):
        return name, {str(m): float(s3.balanced_accuracy(labels, e4.fewshot_ext1(X, keys, labels, outer, m))) for m in ms}


def _u1_job(args):
    name, X, labels, n_keys = args
    import numpy as np
    import b31_posthoc_set3_v1 as s3
    from threadpoolctl import threadpool_limits
    rng = np.random.default_rng(SEED_U1)
    p1 = [rng.permutation(n_keys) for _ in range(N_PERM)]
    with threadpool_limits(1):
        return name, s3.r2_study(X, labels, p1)


def _ridge_job(args):
    name, X, y, studies = args
    from threadpoolctl import threadpool_limits
    with threadpool_limits(1):
        return name, ridge_loso(X, y, studies)


def pool_map(fn, jobs: list, processes: int) -> dict:
    import multiprocessing as mp
    if processes <= 1:
        return dict(map(fn, jobs))
    with mp.get_context("fork").Pool(processes) as pool:
        return dict(pool.imap_unordered(fn, jobs))


# ============================================================================= loaders (no label)
def read_keys(path: Path, sha: str | None = None) -> list[tuple[str, str]]:
    if sha is not None and sha256_file(path) != sha:
        raise SystemExit(f"{path}: sha256 differs from the processing plan record")
    return [key_of(k) for k in path.read_text().split() if k]


def plan_from(sel_dir: Path):
    import b31_posthoc_q5_v1 as q5
    return q5.plan_from(Path(sel_dir), "ext1")


def load_emb(emb_dir: Path, keys, k18: dict):
    """mean1024 averaged over the K18 blocks (lib.aggregate_subject), exactly as ext1 v4 ext1_feature_sets."""
    import numpy as np
    import b31_probe_lib as lib
    rows = []
    for k in keys:
        sh = shard_of(k)
        with np.load(Path(emb_dir) / "clips" / f"{sh}.npz") as z:
            row_of = {int(b): i for i, b in enumerate(z["block_index"])}
            rows.append(lib.aggregate_subject(z["mean1024"][[row_of[int(x["block_index"])] for x in k18[sh]]]))
    return np.stack(rows)


def load_feature(feat_dir: Path, name: str, keys):
    import numpy as np
    order = [tuple(r) for r in list(csv.reader(open(Path(feat_dir) / "subject_order.csv")))[1:]]
    pos = {k: i for i, k in enumerate(order)}
    return np.load(Path(feat_dir) / f"{name}.npy")[[pos[k] for k in keys]]


# ============================================================================= eligibility (no label)
def eligibility(cohort: list, build_check: dict, sel_elig: dict) -> dict:
    """E1..E5 per level (R: ext1's 648, all eligible). A subject can meet several rules; `ineligible` is the union."""
    shards = [shard_of(k) for k in cohort]
    rules = {"E1": set(build_check["E1"]), "E3": set(build_check["E3"]), "E4": set(build_check["E4"]),
             "E2": set(sel_elig["E2"]), "E5": set(sel_elig["E5"])}
    unknown = sorted(set().union(*rules.values()) - set(shards))
    if unknown:
        raise SystemExit(f"eligibility lists name subjects outside the cohort: {unknown[:5]}")
    inel = set().union(*rules.values())
    return {"A": {r: sorted(v) for r, v in rules.items()}, "A_counts": {r: len(v) for r, v in rules.items()},
            "R_counts": {r: 0 for r in rules}, "ineligible": sorted(inel), "n_ineligible": len(inel),
            "paired": [k for k in cohort if shard_of(k) not in inel], "stop": len(inel) >= EXCL_LIMIT}


# ============================================================================= main-analysis pieces (unit-tested)
def match_check(pairs: dict) -> dict:
    """3.10: {name: (record, computed)} -> per name diff and |diff| <= 1e-12."""
    return {n: {"record": a, "computed": b, "diff": b - a, "ok": bool(abs(b - a) <= MATCH_TOL)} for n, (a, b) in pairs.items()}


def mean_four(pts_R: list, pts_A: list, boots_R: list, boots_A: list) -> dict:
    """A family of several models (EMB, RAND mean, HCPYA means): per rep the mean BA over the models, then the 4
    quantities and rho from those means (plan 3.3: EMB averaged before rho)."""
    import numpy as np
    return four(float(np.mean(pts_R)), float(np.mean(pts_A)), np.mean(boots_R, axis=0), np.mean(boots_A, axis=0))


def rho_pair(geoRA, embRA, studies, sex, mask=None) -> dict:
    """Point rho_GEO and rho_EMB (EMB: mean of the BAs, then rho) on the subjects in mask (3.8, 3.9)."""
    import numpy as np
    j = np.ones(len(studies), bool) if mask is None else np.asarray(mask, bool)
    st, sx = studies[j], sex[j]
    g = rho(sex_ba(geoRA[1][j], st, sx), sex_ba(geoRA[0][j], st, sx))
    er = float(np.mean([sex_ba(X[j], st, sx) for X in embRA[0]]))
    ea = float(np.mean([sex_ba(X[j], st, sx) for X in embRA[1]]))
    return {"GEO": g, "EMB": rho(ea, er)}


def loso_38(geoRA, embRA, studies, sex, kept: list, full_rho: dict) -> dict:
    """3.8: one study removed at a time; rho of GEO and EMB; bands; caveat if any band differs from the full one;
    per-study BA (u5_run per_study_balanced_accuracy; EMB = mean over the models) from R to A and its sign."""
    import numpy as np
    full_band = {f: band(full_rho[f]) for f in ("GEO", "EMB")}
    per = {}
    for s in kept:
        r = rho_pair(geoRA, embRA, studies, sex, studies != s)
        per[s] = {"rho_GEO": r["GEO"], "band_GEO": band(r["GEO"]), "rho_EMB": r["EMB"], "band_EMB": band(r["EMB"])}
    crosses = {f: any(v[f"band_{f}"] != full_band[f] for v in per.values()) for f in ("GEO", "EMB")}
    change = {}
    for f, (XR, XA) in (("GEO", ([geoRA[0]], [geoRA[1]])), ("EMB", embRA)):
        uR = [sex_u5(X, studies, sex)["per_study_balanced_accuracy"] for X in XR]
        uA = [sex_u5(X, studies, sex)["per_study_balanced_accuracy"] for X in XA]
        change[f] = {}
        for s in kept:
            r_ = float(np.mean([u[s] for u in uR])) if all(s in u for u in uR) else None
            a_ = float(np.mean([u[s] for u in uA])) if all(s in u for u in uA) else None
            d = None if (r_ is None or a_ is None) else a_ - r_
            change[f][s] = {"BA_R": r_, "BA_A": a_, "change": d,
                            "sign": None if d is None else ("+" if d > 0 else ("-" if d < 0 else "0"))}
    return {"per_study_removed": per, "rho_range": {f: _range([v[f"rho_{f}"] for v in per.values()]) for f in ("GEO", "EMB")},
            "full_band": full_band, "crosses_band": crosses,
            "caveat": {f: (CAVEAT_LOSO if crosses[f] else None) for f in ("GEO", "EMB")}, "per_study_BA_change": change}


def flag_37(u2_R: list, u2_A: list, emb_status) -> dict:
    """3.7: U2 m = 1, mean over the 13 checkpoints; drop R - A > 0.10 -> caveat when EMB is REMOVED or PARTIAL."""
    import numpy as np
    r, a = float(np.mean(u2_R)), float(np.mean(u2_A))
    drop = r - a
    applies = bool(drop > FLAG_DROP and emb_status in ("REMOVED", "PARTIAL"))
    return {"U2_m1_EMB_mean_R": r, "U2_m1_EMB_mean_A": a, "difference_R_minus_A": drop, "drop_gt_0.10": bool(drop > FLAG_DROP),
            "caveat_applies": applies, "caveat": CAVEAT_FLAG if applies else None}


def sel_39(differ_mask, geoRA, embRA, studies, sex) -> dict:
    """3.9: number of subjects whose run / frames / K18 blocks differ; if >= 1, rho without them."""
    import numpy as np
    m = np.asarray(differ_mask, bool)
    out = {"n_differ": int(m.sum())}
    if m.any():
        r = rho_pair(geoRA, embRA, studies, sex, ~m)
        out.update({"rho_GEO_without": r["GEO"], "rho_EMB_without": r["EMB"]})
    return out


# ============================================================================= main analysis
def _labels_ext1(labels_csv: Path) -> dict:
    """ENTRY-ONLY label read (called from analyze() alone)."""
    return {(r["study"], r["subject"]): r["sex"] for r in csv.DictReader(open(labels_csv)) if r["eligible"] == "True"}


def _write_stop(out_dir: Path, rec: dict) -> Path:
    p = out_dir / "analysis_stopped.json"
    p.write_text(json.dumps(rec, indent=1, default=str))
    return p


def analyze(cfg: dict) -> int:
    """plan 3 + 4 + amendment 1. Writes <results>/ext2_results_v1.json, ext2_results_summary_v1.md and the audit file
    ext2_predictions_audit_v1.json (per-subject predictions and labels; not zipped). Run once."""
    import numpy as np
    import ext1_analysis_v4 as e4

    t0 = time.time()
    out_dir = Path(cfg["results_dir"])
    res_json = out_dir / "ext2_results_v1.json"
    for p in (res_json, out_dir / "analysis_stopped.json"):
        if p.exists():
            print(f"[ext2-analyze] refusing: {p} exists (the analysis is run once)", flush=True)
            return 4
    if int(cfg["n_boot"]) != N_BOOT and str(out_dir.resolve()).startswith(PROD_ROOT):
        print(f"[ext2-analyze] refusing: n_boot {cfg['n_boot']} != {N_BOOT} under {PROD_ROOT}", flush=True)
        return 2
    out_dir.mkdir(parents=True, exist_ok=True)
    run = {"run_id": uuid.uuid4().hex, "started": now(), "plan_tag": PLAN_TAG, "amendment_tag": AMEND_TAG,
           "code_tag": CODE_TAG, "code_commit": cfg.get("code_commit"), "code_sha256": sha256_file(Path(__file__)),
           "bootstrap_seed": SEED_BOOT, "n_boot": int(cfg["n_boot"]), "processes": int(cfg["processes"])}
    plan_text, amend_text = Path(cfg["plan_file"]).read_text(), Path(cfg["amend_file"]).read_text()
    rows36 = table_rows(plan_text)
    P = int(cfg["processes"])

    # ---- 1 eligibility (no label)
    cohort = read_keys(Path(cfg["cohort_ids"]), cfg.get("cohort_sha256"))
    bc = json.loads(Path(cfg["build_check"]).read_text())
    se = json.loads(Path(cfg["select_eligibility"]).read_text())
    el = eligibility(cohort, bc, se)
    stop_base = {"run": run, "eligibility": {k: el[k] for k in ("A_counts", "R_counts", "n_ineligible")},
                 "n_cohort": len(cohort), "n_paired_before_retention": len(el["paired"])}
    if el["stop"]:
        _write_stop(out_dir, {**stop_base, "stopped": now(), "rule": "E1-E5 ineligible >= 33 (processing plan v1)"})
        print(f"[ext2-analyze] STOP: {el['n_ineligible']} ineligible (>= {EXCL_LIMIT})", flush=True)
        return 3

    # ---- labels: read here only
    sex_all = _labels_ext1(Path(cfg["labels_csv"]))
    rows_p = [{"study": k[0], "subject": k[1], "sex": sex_all[k]} for k in el["paired"]]
    kept = e4.retained_studies(rows_p)
    by_study = {}
    for r in rows_p:
        by_study.setdefault(r["study"], {"F": 0, "M": 0})[r["sex"]] += 1
    if len(kept) < MIN_STUDIES:
        _write_stop(out_dir, {**stop_base, "stopped": now(), "rule": "retained studies < 8", "retained_studies": kept,
                              "n_retained": len(kept), "paired_by_study_sex": by_study})
        print(f"[ext2-analyze] STOP: {len(kept)} retained studies (< {MIN_STUDIES})", flush=True)
        return 3
    keys = sorted(k for k in el["paired"] if k[0] in kept)
    studies = np.array([k[0] for k in keys], dtype=object)
    sex = np.array([sex_all[k] for k in keys], dtype=object)
    labels = [k[0] for k in keys]
    cohort_rec = {"n_cohort": len(cohort), "eligibility": el["A_counts"], "eligibility_R": el["R_counts"],
                  "n_ineligible": el["n_ineligible"], "ineligible_subjects": el["A"], "n_paired": len(keys),
                  "paired_by_study_sex": {s: by_study[s] for s in kept}, "retained_studies": kept,
                  "dropped_studies": sorted(set(by_study) - set(kept)),
                  "stop_rules": {"ineligible_ge_33": False, "retained_lt_8": False}}

    # ---- inputs (R = ext1; A = this chain)
    R_runs, R_k18, _ = plan_from(Path(cfg["ext1_sel"]))
    A_runs, A_k18, _ = plan_from(Path(cfg["A_sel"]))
    ckpts = list(cfg["ckpts"])
    seeds = [int(s) for s in cfg["random_seeds"]]
    hcp = list(cfg["hcpya"])
    gcol = geo_columns()

    # ---- 3 the 3.10 check: ext1's 648, R, D2 and 13 checkpoints vs the ext1 record
    k648 = sorted(cohort)
    st648 = np.array([k[0] for k in k648], dtype=object)
    sx648 = np.array([sex_all[k] for k in k648], dtype=object)
    rec = json.loads(Path(cfg["ext1_results"]).read_text())["H2"]["per_feature_set"]
    check = {}
    D2_648 = load_feature(Path(cfg["ext1_feat"]), "D2", k648)
    check["D2"] = (rec["D2"]["balanced_accuracy_pooled"], sex_ba(D2_648, st648, sx648))
    EMB_R648 = {c: load_emb(Path(cfg["ext1_emb"]) / c, k648, R_k18) for c in ckpts}
    for c in ckpts:
        check[c] = (rec[c]["balanced_accuracy_pooled"], sex_ba(EMB_R648[c], st648, sx648))
    match = match_check(check)
    if not all(v["ok"] for v in match.values()):
        _write_stop(out_dir, {**stop_base, "stopped": now(), "rule": "3.10 check: computed != ext1 record (> 1e-12)",
                              "check_3_10": match, "n_paired": len(keys)})
        print("[ext2-analyze] STOP: the 3.10 check failed", flush=True)
        return 3
    print(f"[ext2-analyze] 3.10 check ok ({len(match)} values)", flush=True)

    # ---- features of the paired cohort
    pos648 = {k: i for i, k in enumerate(k648)}
    ip = [pos648[k] for k in keys]
    F = {}
    D2R, D2A = D2_648[ip], load_feature(Path(cfg["A_feat"]), "D2", keys)
    F["GEO"] = (D2R[:, gcol], D2A[:, gcol])
    F["D2"] = (D2R, D2A)
    for c in ckpts:
        F[f"EMB:{c}"] = (EMB_R648[c][ip], load_emb(Path(cfg["A_emb"]) / c, keys, A_k18))
    for s in seeds:
        F[f"RAND:{s}"] = (load_emb(Path(cfg["ext1_emb_random"]) / f"seed{s}" / cfg["random_arch"], keys, R_k18),
                          load_emb(Path(cfg["A_emb_random"]) / f"seed{s}" / cfg["random_arch"], keys, A_k18))
    for q in ("Q1_absolute", "Q1_normalized"):
        F[q] = (load_feature(Path(cfg["ext1_feat"]), q, keys), load_feature(Path(cfg["A_feat"]), q, keys))
    for h in hcp:
        F[f"HCPYA:{h}"] = (load_emb(Path(cfg["R_emb_hcpya"]) / h, keys, R_k18), load_emb(Path(cfg["A_emb"]) / h, keys, A_k18))
    dense_missing = sorted(set(json.loads((Path(cfg["R_dense"]) / "dense_missing.json").read_text())["missing"]) |
                           set(json.loads((Path(cfg["A_dense"]) / "dense_missing.json").read_text())["missing"]))
    dense_ok = np.array([shard_of(k) not in set(dense_missing) for k in keys])
    n_dense_excl = int((~dense_ok).sum())
    dense_run = n_dense_excl <= DENSE_MISSING_MAX * len(keys)
    if dense_run:
        kd = [k for k, o in zip(keys, dense_ok) if o]
        for n in DENSE_N:
            pr = dense_parts(load_feature(Path(cfg["R_dense"]), f"dense_n{n}", kd), n)
            pa = dense_parts(load_feature(Path(cfg["A_dense"]), f"dense_n{n}", kd), n)
            for name in pr:                               # rows of excluded subjects stay NaN and are never used
                F[name] = (_scatter(pr[name], dense_ok), _scatter(pa[name], dense_ok))
    scale = load_feature(Path(cfg["A_feat"]), "scale", keys)           # [SCALE1, SCALE3 x 3]
    SCALE1, SCALE3 = scale[:, :1], scale[:, 1:4]
    q1_oor = json.loads((Path(cfg["A_feat"]) / "features_qc.json").read_text()).get("patches_out_of_abs_range")

    # ---- point estimates (full paired sample)
    def pt(name, lv):
        X = F[name][0 if lv == "R" else 1]
        if name.startswith("DENSE"):
            return sex_ba(X[dense_ok], studies[dense_ok], sex[dense_ok])
        return sex_ba(X, studies, sex)
    sex_names = ["GEO", "D2", *[f"EMB:{c}" for c in ckpts], *[f"RAND:{s}" for s in seeds], "Q1_absolute", "Q1_normalized",
                 *[f"HCPYA:{h}" for h in hcp]] + ([f for n in DENSE_N for f in dense_parts(np.zeros((1, 3 * n ** 3)), n)]
                                                    if dense_run else [])
    point = {n: {"R": pt(n, "R"), "A": pt(n, "A")} for n in sex_names}
    point_scale = {"SCALE1": sex_ba(SCALE1, studies, sex), "SCALE3": sex_ba(SCALE3, studies, sex)}
    point_s5 = {c: sex_ba_resid(F[f"EMB:{c}"][0], SCALE3, studies, sex) for c in ckpts}
    auc_point = {"all": auc_f_gt_m(SCALE1[:, 0], sex), "study_weighted": auc_study_weighted(SCALE1[:, 0], sex, studies)}
    print(f"[ext2-analyze] point estimates done ({time.time() - t0:.0f}s)", flush=True)

    # ---- bootstrap (one sample set for every family; annex 5)
    idx = bootstrap_indices(keys, list(sex), int(cfg["n_boot"]), SEED_BOOT)
    np.save(out_dir / "bootstrap_indices.npy", idx)
    run["bootstrap_sha256"] = index_sha256(idx)
    run["bootstrap_file_sha256"] = sha256_file(out_dir / "bootstrap_indices.npy")
    boot_names = ["GEO", "D2", *[f"EMB:{c}" for c in ckpts], *[f"RAND:{s}" for s in seeds], "Q1_absolute",
                  "Q1_normalized", *[f"HCPYA:{h}" for h in hcp]] + \
        ([f"{p}_{DENSE_MAIN}" for p in ("DENSE", "DENSE-INT", "DENSE-OCC")] if dense_run else [])
    tasks = []
    for n in boot_names:
        for lv in ("R", "A"):
            tasks.append({"name": f"{n}|{lv}", "kind": "sex", "X": F[n][0 if lv == "R" else 1],
                          "subset": "dense" if n.startswith("DENSE") else None})
    tasks += [{"name": "SCALE1", "kind": "sex", "X": SCALE1}, {"name": "SCALE3", "kind": "sex", "X": SCALE3},
              {"name": "AUC:all", "kind": "auc_all", "X": SCALE1[:, 0]},
              {"name": "AUC:study_weighted", "kind": "auc_study", "X": SCALE1[:, 0]}]
    tasks += [{"name": f"S5:{c}", "kind": "sex_resid", "X": F[f"EMB:{c}"][0], "Z": SCALE3} for c in ckpts]
    B = run_tasks(tasks, idx, studies, sex, {"dense": dense_ok}, P)
    col = {t["name"]: i for i, t in enumerate(tasks)}
    np.save(out_dir / "bootstrap_values.npy", B)
    (out_dir / "bootstrap_columns.json").write_text(json.dumps([t["name"] for t in tasks]))
    print(f"[ext2-analyze] bootstrap done ({time.time() - t0:.0f}s)", flush=True)

    def bcol(name):
        return B[:, col[name]]

    def fam4(name):
        return four(point[name]["R"], point[name]["A"], bcol(f"{name}|R"), bcol(f"{name}|A"))

    embn = [f"EMB:{c}" for c in ckpts]
    main = {"GEO": fam4("GEO"), "EMB": mean_four([point[n]["R"] for n in embn], [point[n]["A"] for n in embn],
                                                 [bcol(f"{n}|R") for n in embn], [bcol(f"{n}|A") for n in embn])}
    for f in main:
        main[f].update(judge(main[f]))
    row_key, row_text = table_row(main["GEO"], main["EMB"], rows36)
    emb_R, emb_A = main["EMB"]["BA_R"], main["EMB"]["BA_A"]
    bemb_R = np.mean([bcol(f"{n}|R") for n in embn], axis=0)
    bemb_A = np.mean([bcol(f"{n}|A") for n in embn], axis=0)

    # ---- study identification (3.7 flag, S2, S7, S8): ext1 folds (annex 6.5)
    rows648 = [{"study": k[0], "subject": k[1], "sex": sex_all[k]} for k in k648]
    outer648 = e4.outer_folds(rows648)
    s7_names = [*[f"EMB:{c}" for c in ckpts], *[f"RAND:{s}" for s in seeds], "D2", "GEO", "Q1_absolute", "Q1_normalized"]
    probe_jobs, few_jobs, u1_jobs = [], [], []
    for lv, j in (("R", 0), ("A", 1)):
        for n in s7_names:
            probe_jobs.append((f"{n}|{lv}", F[n][j], keys, labels, outer648, rows648))
            few_jobs.append((f"{n}|{lv}", F[n][j], keys, labels, outer648, (1, 2, 3, 4)))
            u1_jobs.append((f"{n}|{lv}", F[n][j], labels, len(keys)))
        for h in hcp:
            probe_jobs.append((f"HCPYA:{h}|{lv}", F[f"HCPYA:{h}"][j], keys, labels, outer648, rows648))
        if dense_run:
            kd = [k for k, o in zip(keys, dense_ok) if o]
            ld = [k[0] for k in kd]
            for p in ("DENSE", "DENSE-INT", "DENSE-OCC"):
                nm = f"{p}_{DENSE_MAIN}"
                probe_jobs.append((f"{nm}|{lv}", F[nm][j][dense_ok], kd, ld, outer648, rows648))
                few_jobs.append((f"{nm}|{lv}", F[nm][j][dense_ok], kd, ld, outer648, (1, 4)))
    probes = pool_map(_probe_job, probe_jobs, P)
    fews = pool_map(_fewshot_job, few_jobs, P)
    u1s = pool_map(_u1_job, u1_jobs, P)
    print(f"[ext2-analyze] study identification done ({time.time() - t0:.0f}s)", flush=True)
    flag = flag_37([fews[f"{n}|R"]["1"] for n in embn], [fews[f"{n}|A"]["1"] for n in embn], main["EMB"]["status"])
    geoRA = (F["GEO"][0], F["GEO"][1])
    embRA = ([F[n][0] for n in embn], [F[n][1] for n in embn])
    loso_rec = loso_38(geoRA, embRA, studies, sex, kept, {"GEO": main["GEO"]["rho"], "EMB": main["EMB"]["rho"]})
    diff_keys = set(json.loads(Path(cfg["select_compare"]).read_text())["differs"])
    sel39 = sel_39(np.array([shard_of(k) in diff_keys for k in keys]), geoRA, embRA, studies, sex)

    # ---- secondary
    def emb_mean_diff(lv):
        b = bemb_R if lv == "R" else bemb_A
        p = emb_R if lv == "R" else emb_A
        d2 = point["D2"][lv]
        return {"EMB_minus_D2": float(p - d2), "ci": ci(b - bcol(f"D2|{lv}"))}
    S1 = {"D2": fam4("D2"), "EMB_minus_D2": {"R": emb_mean_diff("R"), "A": emb_mean_diff("A")}}
    S2 = {"run": dense_run, "n_excluded_missing_member": n_dense_excl, "excluded": [shard_of(k) for k, o in zip(keys, dense_ok) if not o],
          "limit_5pct": DENSE_MISSING_MAX * len(keys)}
    if dense_run:
        S2["sex"] = {}
        for n in DENSE_N:
            for p in ("DENSE", "DENSE-INT", "DENSE-OCC"):
                nm = f"{p}_{n}"
                S2["sex"][nm] = fam4(nm) if n == DENSE_MAIN else four(point[nm]["R"], point[nm]["A"])
        S2["study_probe"] = {f"{p}_{DENSE_MAIN}": {lv: _probe_summary(probes[f"{p}_{DENSE_MAIN}|{lv}"]) for lv in ("R", "A")}
                             for p in ("DENSE", "DENSE-INT", "DENSE-OCC")}
        S2["study_fewshot"] = {f"{p}_{DENSE_MAIN}": {lv: fews[f"{p}_{DENSE_MAIN}|{lv}"] for lv in ("R", "A")}
                               for p in ("DENSE", "DENSE-INT", "DENSE-OCC")}
    note = amendment_property_note(amend_text)
    S3 = {f: {"BA": point_scale[f], "BA_ci": ci(bcol(f)), "note_1d_property": note if f == "SCALE1" else None}
          for f in ("SCALE1", "SCALE3")}
    S3["AUC_SCALE1"] = {"all": auc_point["all"], "all_ci": ci(_nonan(bcol("AUC:all"))),
                        "study_weighted": auc_point["study_weighted"], "study_weighted_ci": ci(_nonan(bcol("AUC:study_weighted"))),
                        "definition": "P(SCALE1 of a woman > SCALE1 of a man); ties 1/2"}
    ridge_jobs = [(f"{n}|{lv}", F[n][j], SCALE1[:, 0], studies) for lv, j in (("R", 0), ("A", 1))
                  for n in ["GEO", *[f"EMB:{c}" for c in ckpts]]]
    rid = pool_map(_ridge_job, ridge_jobs, P)
    S4 = {lv: {"GEO": rid[f"GEO|{lv}"],
               "EMB_mean": {m: float(np.mean([rid[f"EMB:{c}|{lv}"][m] for c in ckpts])) if all(rid[f"EMB:{c}|{lv}"][m] is not None for c in ckpts) else None
                            for m in ("pearson_all", "pearson_study_weighted")},
               "EMB_by_checkpoint": {c: rid[f"EMB:{c}|{lv}"] for c in ckpts}} for lv in ("R", "A")}
    bS5 = np.mean([bcol(f"S5:{c}") for c in ckpts], axis=0)
    S5 = {"EMB_R_residual_mean": float(np.mean(list(point_s5.values()))), "ci": ci(bS5), "by_checkpoint": point_s5,
          "EMB_R_without_residualisation_mean": float(emb_R)}
    def famm(names):
        return mean_four([point[n]["R"] for n in names], [point[n]["A"] for n in names],
                         [bcol(f"{n}|R") for n in names], [bcol(f"{n}|A") for n in names])
    S6 = {"RAND_mean": famm([f"RAND:{s}" for s in seeds]),
          "RAND_by_seed": {str(s): fam4(f"RAND:{s}") for s in seeds},
          "Q1_absolute": fam4("Q1_absolute"), "Q1_normalized": fam4("Q1_normalized"),
          "Q1_patches_out_of_abs_range_A": q1_oor}
    S7 = {lv: {"H1_balanced_accuracy": {n: _probe_summary(probes[f"{n}|{lv}"]) for n in s7_names},
               "U1": {n: u1s[f"{n}|{lv}"] for n in s7_names},
               "U2": {n: fews[f"{n}|{lv}"] for n in s7_names}} for lv in ("R", "A")}
    hn, hm = [h for h in hcp if h.startswith("hcpya-native")], [h for h in hcp if h.startswith("hcpya-mni")]
    S8 = {"sex": {"native_mean": famm([f"HCPYA:{h}" for h in hn]), "mni_mean": famm([f"HCPYA:{h}" for h in hm]),
                  "by_model": {h: fam4(f"HCPYA:{h}") for h in hcp}},
          "study_probe": {h: {lv: _probe_summary(probes[f"HCPYA:{h}|{lv}"]) for lv in ("R", "A")} for h in hcp}}
    S9 = {c: fam4(f"EMB:{c}") for c in ckpts}

    results = {"status": "preregistered analysis (ext2)", "run": {**run, "ended": now(), "seconds": round(time.time() - t0, 1)},
               "cohort": cohort_rec, "check_3_10": match,
               "main": {"GEO": main["GEO"], "EMB": main["EMB"], "interpretation_row": {"key": row_key, "text": row_text},
                        "flag_3_7": flag, "loso_3_8": loso_rec, "time_selection_3_9": sel39},
               "secondary": {"S1": S1, "S2": S2, "S3": S3, "S4": S4, "S5": S5, "S6": S6, "S7": S7, "S8": S8, "S9": S9},
               "amendment1": {"AUC_SCALE1": S3["AUC_SCALE1"], "note_1d_property": note,
                              "DENSE_excluded_missing_member": n_dense_excl, "DENSE_run": dense_run}}
    audit = {"note": "per-subject predictions and labels; audit only (not zipped)", "keys": [list(k) for k in keys],
             "sex": list(sex), "sex_pred": {f"{n}|{lv}": list(sex_pred(F[n][j], studies, sex)) for n in ("GEO", "D2")
                                            for lv, j in (("R", 0), ("A", 1))},
             "study_oof": {k: v.get("oof") for k, v in probes.items()}}
    (out_dir / "ext2_predictions_audit_v1.json").write_text(json.dumps(audit, default=str))
    (out_dir / "paired_cohort_keys.txt").write_text("".join(f"{shard_of(k)}\n" for k in keys))
    res_json.write_text(json.dumps(results, indent=1, default=str))
    (out_dir / "ext2_results_summary_v1.md").write_text(summary_md(results))
    print(f"[ext2-analyze] DONE -> {res_json} ({time.time() - t0:.0f}s)", flush=True)
    return 0


def _scatter(M3, ok):
    import numpy as np
    out = np.full((len(ok), M3.shape[1]), np.nan, dtype=np.float64)
    out[ok] = M3
    return out


def _nonan(x):
    import numpy as np
    x = np.asarray(x, np.float64)
    return x[np.isfinite(x)]


def _range(v):
    v = [x for x in v if x is not None]
    return [min(v), max(v)] if v else None


def _probe_summary(r: dict) -> dict:
    return {k: r[k] for k in ("balanced_accuracy", "macro_f1", "accuracy", "n_correct", "n", "selected_C")}


# ============================================================================= summary md (mechanical)
def _f(x, d=4):
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.{d}f}" if x == x and abs(x) != float("inf") else str(x)
    return str(x)


def _ci(v):
    return "—" if not v else f"[{_f(v[0])}, {_f(v[1])}]"


def summary_md(r: dict) -> str:
    m, c = r["main"], r["cohort"]
    L = ["# EXT2 results v1 (summary, filled mechanically)", "",
         f"- run: `{r['run']['run_id']}`, {r['run']['started']} → {r['run']['ended']}",
         f"- plan: `{r['run']['plan_tag']}`, amendment: `{r['run']['amendment_tag']}`, code: `{r['run']['code_tag']}` "
         f"(`{r['run']['code_commit']}`)",
         f"- bootstrap: seed {r['run']['bootstrap_seed']}, {r['run']['n_boot']} reps, sha256 `{r['run']['bootstrap_sha256']}`",
         "", "## cohort", "",
         f"- cohort {c['n_cohort']}; ineligible {c['n_ineligible']} (A: {c['eligibility']}; R: {c['eligibility_R']})",
         f"- paired cohort {c['n_paired']}; retained studies {len(c['retained_studies'])}; stop rules {c['stop_rules']}", "",
         "| study | F | M |", "|---|---:|---:|"]
    L += [f"| {s} | {v['F']} | {v['M']} |" for s, v in c["paired_by_study_sex"].items()]
    L += ["", "## 3.10 check", "", "| set | record | computed | diff |", "|---|---:|---:|---:|"]
    L += [f"| {n} | {_f(v['record'], 6)} | {_f(v['computed'], 6)} | {v['diff']:.2e} |" for n, v in r["check_3_10"].items()]
    L += ["", "## main (GEO, EMB)", "", "| family | BA_R | BA_A | ΔBA | ρ | n(den ≤ 0) | evaluable | category |",
          "|---|---|---|---|---|---:|---|---|"]
    for f in ("GEO", "EMB"):
        q = m[f]
        L.append(f"| {f} | {_f(q['BA_R'])} {_ci(q['BA_R_ci'])} | {_f(q['BA_A'])} {_ci(q['BA_A_ci'])} | {_f(q['dBA'])} "
                 f"{_ci(q['dBA_ci'])} | {_f(q['rho'])} {_ci(q['rho_ci'])} | {q['n_denominator_le_0']} | {q['evaluable']} | "
                 f"{q['status']}{(' — ' + q['note']) if q.get('note') else ''} |")
    L += ["", "### 3.6 row", "", m["interpretation_row"]["text"] if m["interpretation_row"]["key"] else
          f"({m['interpretation_row']['text']})", "", "### 3.7 flag", "",
          f"- U2 (m = 1) EMB mean: R {_f(m['flag_3_7']['U2_m1_EMB_mean_R'])}, A {_f(m['flag_3_7']['U2_m1_EMB_mean_A'])}, "
          f"R − A {_f(m['flag_3_7']['difference_R_minus_A'])}; caveat: {m['flag_3_7']['caveat'] or 'none'}", "",
          "### 3.8 leave one study out", "", "| study removed | ρ_GEO | band | ρ_EMB | band |", "|---|---|---|---|---|"]
    L += [f"| {s} | {_f(v['rho_GEO'])} | {v['band_GEO']} | {_f(v['rho_EMB'])} | {v['band_EMB']} |"
          for s, v in m["loso_3_8"]["per_study_removed"].items()]
    L += ["", f"- range: {m['loso_3_8']['rho_range']}; caveat: {m['loso_3_8']['caveat']}", "",
          "| study | GEO BA_R | GEO BA_A | sign | EMB BA_R | EMB BA_A | sign |", "|---|---|---|---|---|---|---|"]
    ps = m["loso_3_8"]["per_study_BA_change"]
    L += [f"| {s} | {_f(ps['GEO'][s]['BA_R'])} | {_f(ps['GEO'][s]['BA_A'])} | {ps['GEO'][s]['sign']} | "
          f"{_f(ps['EMB'][s]['BA_R'])} | {_f(ps['EMB'][s]['BA_A'])} | {ps['EMB'][s]['sign']} |" for s in ps["GEO"]]
    t = m["time_selection_3_9"]
    L += ["", "### 3.9 time selection", "", f"- subjects whose run / frames / K18 blocks differ: {t['n_differ']}"
          + (f"; without them ρ_GEO {_f(t.get('rho_GEO_without'))}, ρ_EMB {_f(t.get('rho_EMB_without'))}" if t["n_differ"] else ""),
          "", "## secondary (numbers in ext2_results_v1.json)", ""]
    s = r["secondary"]
    L.append(f"- S1 D2: BA_R {_f(s['S1']['D2']['BA_R'])}, BA_A {_f(s['S1']['D2']['BA_A'])}, ρ {_f(s['S1']['D2']['rho'])} {_ci(s['S1']['D2']['rho_ci'])}")
    L.append(f"- S2 DENSE run: {s['S2']['run']}; excluded (missing member): {s['S2']['n_excluded_missing_member']}")
    if s["S2"]["run"]:
        for nm, q in s["S2"]["sex"].items():
            L.append(f"  - {nm}: BA_R {_f(q['BA_R'])}, BA_A {_f(q['BA_A'])}, ρ {_f(q['rho'])} {_ci(q.get('rho_ci'))}")
    L.append(f"- S3 SCALE1 BA {_f(s['S3']['SCALE1']['BA'])} {_ci(s['S3']['SCALE1']['BA_ci'])}; SCALE3 BA {_f(s['S3']['SCALE3']['BA'])} "
             f"{_ci(s['S3']['SCALE3']['BA_ci'])}; AUC (a) {_f(s['S3']['AUC_SCALE1']['all'])} {_ci(s['S3']['AUC_SCALE1']['all_ci'])}, "
             f"(b) {_f(s['S3']['AUC_SCALE1']['study_weighted'])} {_ci(s['S3']['AUC_SCALE1']['study_weighted_ci'])}")
    L.append(f"  - note (amendment 1-1): {r['amendment1']['note_1d_property']}")
    L.append(f"- S4 EMB mean Pearson: R {s['S4']['R']['EMB_mean']}, A {s['S4']['A']['EMB_mean']}")
    L.append(f"- S5 residual EMB (R) mean BA {_f(s['S5']['EMB_R_residual_mean'])} {_ci(s['S5']['ci'])}")
    L.append(f"- S6 RAND mean: BA_R {_f(s['S6']['RAND_mean']['BA_R'])}, BA_A {_f(s['S6']['RAND_mean']['BA_A'])}")
    L.append(f"- S8 HCPYA native mean ρ {_f(s['S8']['sex']['native_mean']['rho'])}; mni mean ρ {_f(s['S8']['sex']['mni_mean']['rho'])}")
    L.append("")
    return "\n".join(L) + "\n"


# ============================================================================= ds007857 (plan 5)
def ds_bootstrap(sub_ids: list, sex: list, n: int = N_BOOT, seed: int = DS_SEED):
    """Strata F then M; subjects by ID ascending; rng.integers per stratum (annex 5, item 7)."""
    keys = [("ds", s) for s in sub_ids]
    return bootstrap_indices(keys, sex, n, seed)


def ds_analysis1(Xtr, st_tr, sx_tr, Xte, sx_te) -> object:
    """Training side fixed: ext1 paired cohort, fit_standardizer + study-balanced centroids (set3). Returns predictions."""
    import numpy as np
    import b31_posthoc_set3_v1 as s3
    Xtr, Xte = np.asarray(Xtr, np.float64), np.asarray(Xte, np.float64)
    tf = s3.fit_standardizer(Xtr)
    st = sorted(set(st_tr.tolist()))
    G = np.zeros((len(Xtr), len(st)))
    G[np.arange(len(Xtr)), [st.index(x) for x in st_tr]] = 1.0
    W = s3.centroid_weights(np.asarray(sx_tr, dtype=object), G, ["F", "M"], True)
    return s3.nearest_centroid(W @ tf(Xtr), ["F", "M"], tf(Xte))


def ds_analysis2(X, sx, reps: int = DS_REPS, seed0: int = DS_SEED):
    """20 x stratified 5-fold (shuffle, random_state seed0 + r); training-side standardisation, per-sex means, cosine."""
    import numpy as np
    from sklearn.model_selection import StratifiedKFold
    import b31_posthoc_set3_v1 as s3
    X, sx = np.asarray(X, np.float64), np.asarray(sx, dtype=object)
    out = []
    for r in range(reps):
        pred = np.empty(len(sx), dtype=object)
        for tr, te in StratifiedKFold(DS_FOLDS, shuffle=True, random_state=seed0 + r).split(X, sx):
            tf = s3.fit_standardizer(X[tr])
            Z = tf(X[tr])
            cents = np.stack([Z[sx[tr] == c].mean(0) for c in ("F", "M")])
            pred[te] = s3.nearest_centroid(cents, ["F", "M"], tf(X[te]))
        out.append(float(s3.balanced_accuracy(sx, pred)))
    return out


def ds_splits(sx, reps: int = DS_REPS, seed0: int = DS_SEED):
    import numpy as np
    from sklearn.model_selection import StratifiedKFold
    sx = np.asarray(sx, dtype=object)
    return [[te.tolist() for _, te in StratifiedKFold(DS_FOLDS, shuffle=True, random_state=seed0 + r).split(np.zeros(len(sx)), sx)]
            for r in range(reps)]


def ds_evaluable(sx) -> bool:
    return sum(x == "F" for x in sx) >= DS_MIN and sum(x == "M" for x in sx) >= DS_MIN


def _ds_labels(participants_tsv: Path, participants_json: Path | None) -> dict:
    """ENTRY-ONLY label read for ds007857 (called from analyze_ds007857() alone); ext1 feasibility parsing rules."""
    import ext1_unseen_feasibility_v1 as uf
    raw = Path(participants_tsv).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")
    rows = list(csv.DictReader(text.splitlines(), delimiter="\t"))
    idcol = next(c for c in rows[0] if c and c.strip().lower() in ("participant_id", "bids_id"))
    table = {}
    for r in rows:
        pid = (r.get(idcol) or "").strip()
        if pid:
            table[pid if pid.startswith("sub-") else f"sub-{pid}"] = r
    meta = json.loads(Path(participants_json).read_text(encoding="utf-8-sig")) if participants_json and Path(participants_json).exists() else {}
    col = uf.sex_column(table)
    levels = (next((v for k, v in meta.items() if col and k.strip().lower() == col.strip().lower() and isinstance(v, dict)), {})
              or {}).get("Levels") if col else None
    return {pid: uf.norm_sex(r.get(col), levels) for pid, r in table.items()}


def analyze_ds007857(cfg: dict) -> int:
    """plan 5. cfg: results_dir, participants_tsv/json, eligible ds keys file (both levels), ds feature/embedding dirs
    per level, ds selections per level, and the main analysis' inputs for the training side (paired cohort)."""
    import numpy as np

    out_dir = Path(cfg["results_dir"])
    res = out_dir / "ext2_ds007857_results_v1.json"
    for p in (res, out_dir / "ds007857_stopped.json"):
        if p.exists():
            print(f"[ext2-ds007857] refusing: {p} exists (run once)", flush=True)
            return 4
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    run = {"run_id": uuid.uuid4().hex, "started": now(), "plan_tag": PLAN_TAG, "amendment_tag": AMEND_TAG, "code_tag": CODE_TAG,
           "code_sha256": sha256_file(Path(__file__)), "seed": DS_SEED}
    # labels (entry only)
    ds_sex_all = _ds_labels(Path(cfg["participants_tsv"]), cfg.get("participants_json"))
    sex_all = _labels_ext1(Path(cfg["labels_csv"]))
    ds_keys = [key_of(k) for k in Path(cfg["ds_eligible"]).read_text().split() if k]
    ds_keys = sorted(k for k in ds_keys if ds_sex_all.get(k[1]) in SEXES)
    dsx = np.array([ds_sex_all[k[1]] for k in ds_keys], dtype=object)
    counts = {"F": int((dsx == "F").sum()), "M": int((dsx == "M").sum()), "n": len(ds_keys)}
    if not ds_evaluable(list(dsx)):
        (out_dir / "ds007857_stopped.json").write_text(json.dumps({"run": run, "counts": counts, "result": "評価できない",
                                                                   "rule": "F < 30 or M < 30 (plan 5)"}, indent=1))
        return 3
    tr_keys = read_keys(Path(cfg["paired_keys"]))
    st_tr = np.array([k[0] for k in tr_keys], dtype=object)
    sx_tr = np.array([sex_all[k] for k in tr_keys], dtype=object)
    gcol = geo_columns()
    ckpts = list(cfg["ckpts"])
    X = {}
    for lv in ("R", "A"):
        tr_sel = plan_from(Path(cfg[f"train_sel_{lv}"]))[1]
        ds_sel = plan_from(Path(cfg[f"ds_sel_{lv}"]))[1]
        d2tr, d2ds = load_feature(Path(cfg[f"train_feat_{lv}"]), "D2", tr_keys), load_feature(Path(cfg[f"ds_feat_{lv}"]), "D2", ds_keys)
        X[("GEO", lv)] = (d2tr[:, gcol], d2ds[:, gcol])
        X[("D2", lv)] = (d2tr, d2ds)
        for c in ckpts:
            X[(f"EMB:{c}", lv)] = (load_emb(Path(cfg[f"train_emb_{lv}"]) / c, tr_keys, tr_sel), load_emb(Path(cfg[f"ds_emb_{lv}"]) / c, ds_keys, ds_sel))
    miss = set()
    for lv in ("R", "A"):
        miss |= set(json.loads((Path(cfg[f"ds_dense_{lv}"]) / "dense_missing.json").read_text())["missing"])
        miss |= set(json.loads((Path(cfg[f"train_dense_{lv}"]) / "dense_missing.json").read_text())["missing"])
    ds_dense_ok = np.array([shard_of(k) not in miss for k in ds_keys])
    tr_dense_ok = np.array([shard_of(k) not in miss for k in tr_keys])
    dense_run = (~ds_dense_ok).sum() <= DENSE_MISSING_MAX * len(ds_keys)
    if dense_run:
        for lv in ("R", "A"):
            a = load_feature(Path(cfg[f"train_dense_{lv}"]), f"dense_n{DENSE_MAIN}", [k for k, o in zip(tr_keys, tr_dense_ok) if o])
            b = load_feature(Path(cfg[f"ds_dense_{lv}"]), f"dense_n{DENSE_MAIN}", [k for k, o in zip(ds_keys, ds_dense_ok) if o])
            X[(f"DENSE_{DENSE_MAIN}", lv)] = (a, b)
    scale = load_feature(Path(cfg["ds_feat_A"]), "scale", ds_keys)
    # analysis 1
    idx = ds_bootstrap([k[1] for k in ds_keys], list(dsx))
    a1 = {}
    fams = ["GEO", "D2", "EMB"] + ([f"DENSE_{DENSE_MAIN}"] if dense_run else [])

    def ba_of(pred, sx):
        import b31_posthoc_set3_v1 as s3
        return float(s3.balanced_accuracy(sx, pred))

    for f in fams:
        names = [f"EMB:{c}" for c in ckpts] if f == "EMB" else [f]
        pts, boots = {}, {}
        for lv in ("R", "A"):
            ba_n, bb_n = [], []
            for n in names:
                xtr, xte = X[(n, lv)]
                m_tr = tr_dense_ok if n.startswith("DENSE") else np.ones(len(tr_keys), bool)
                m_te = ds_dense_ok if n.startswith("DENSE") else np.ones(len(ds_keys), bool)
                pred = np.empty(len(ds_keys), dtype=object)
                pred[m_te] = ds_analysis1(xtr, st_tr[m_tr], sx_tr[m_tr], xte, None)
                ba_n.append(ba_of(pred[m_te], dsx[m_te]))
                bb_n.append([ba_of(pred[i][m_te[i]], dsx[i][m_te[i]]) for i in idx])
            pts[lv], boots[lv] = float(np.mean(ba_n)), np.mean(bb_n, axis=0)
        a1[f] = four(pts["R"], pts["A"], boots["R"], boots["A"])
    # analysis 2 (same splits for every family and level)
    a2 = {}
    for f in ["GEO", "D2", "EMB"] + ([f"DENSE_{DENSE_MAIN}"] if dense_run else []):
        names = [f"EMB:{c}" for c in ckpts] if f == "EMB" else [f]
        mean_sd = {}
        for lv in ("R", "A"):
            per_rep = np.mean([ds_analysis2(X[(n, lv)][1][ds_dense_ok] if n.startswith("DENSE") else X[(n, lv)][1],
                                            dsx[ds_dense_ok] if n.startswith("DENSE") else dsx) for n in names], axis=0)
            mean_sd[lv] = {"mean": float(np.mean(per_rep)), "sd": float(np.std(per_rep, ddof=1)), "per_rep": per_rep.tolist()}
        a2[f] = {**mean_sd, **four(mean_sd["R"]["mean"], mean_sd["A"]["mean"])}
    for f, cols in (("SCALE1", slice(0, 1)), ("SCALE3", slice(1, 4))):
        per_rep = ds_analysis2(scale[:, cols], dsx)
        a2[f] = {"mean": float(np.mean(per_rep)), "sd": float(np.std(per_rep, ddof=1)), "per_rep": per_rep}
    out = {"run": {**run, "ended": now(), "seconds": round(time.time() - t0, 1), "bootstrap_sha256": index_sha256(idx)},
           "counts": counts, "dense_run": bool(dense_run), "dense_excluded": int((~ds_dense_ok).sum()),
           "analysis1": a1, "analysis2": a2, "AUC_SCALE1_all": auc_f_gt_m(scale[:, 0], dsx),
           "note_1d_property": amendment_property_note(Path(cfg["amend_file"]).read_text())}
    res.write_text(json.dumps(out, indent=1, default=str))
    return 0


# ============================================================================= CLI (used by the chain only)
def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) >= 3 and argv[0] in ("analyze", "analyze-ds007857") and argv[1] == "--config":
        cfg = json.loads(Path(argv[2]).read_text())
        return analyze(cfg) if argv[0] == "analyze" else analyze_ds007857(cfg)
    print(__doc__)
    print("usage (by the chain): ext2_analysis_v1.py analyze --config <analysis_config.json>")
    return 0


if __name__ == "__main__":
    sys.exit(main())
