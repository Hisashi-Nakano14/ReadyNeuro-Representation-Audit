#!/usr/bin/env python
"""Post hoc set 3 (v1): U1 study share of feature variance, U2 few-shot study identification (nearest centroid),
U3 representational similarity between checkpoints (linear CKA), U4 Manufacturer in unseen studies, U5a/U5b sex in
unseen studies. ALL POST HOC, DESCRIPTIVE.

Spec: artifacts/b31_posthoc_set3_plan_v1.md / .yaml (frozen at tag b31-posthoc-set3-freeze-v1).
Each subcommand runs once (refuses to overwrite its output) and only after the freeze tag exists. No GPU; <= 8 threads.
U5b additionally requires the tag b31-posthoc-q5-results-v1 (Q5 step E finished).

  /data1/test/venvs/b31-probe/bin/python scripts/b31_posthoc_set3_v1.py {u1|u2|u3|u4|u5a|summary|u5b}
"""

from __future__ import annotations

import csv
import json
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
OUT = ART / "b31_posthoc_set3"
sys.path.insert(0, str(REPO / "scripts"))

TAG = "b31-posthoc-set3-freeze-v1"
Q5_RESULTS_TAG = "b31-posthoc-q5-results-v1"
D2_DIR = Path("/data1/test/readyneuro/baselines/b31_primary_v1/simple_stats")
Q1_DIR = Path("/data1/test/readyneuro/baselines/b31_posthoc_q1_v1")
SEX_CSV = ART / "b31_downstream_target_feasibility_v1.csv"
D1_JSON = ART / "b31_baseline_d1_v2.json"
RESULTS_JSON = ART / "b31_posthoc_set3_results_v1.json"
U5B_JSON = ART / "b31_posthoc_set3_u5b_results_v1.json"
N_PERM = 1000
SEED = {"u1": 31001, "u4": 31004, "u5a": 31005, "u5b": 31006}
PRIMARY = "mean1024_K18"
N_FOLDS = 5
LAB_U2 = ("materially above random-init at 1-shot", "not materially above random-init at 1-shot")
LAB_U4 = ("manufacturer decodable in unseen studies", "not shown at this sample size")
LAB_U5 = ("sex decodable across studies", "sex not decodable across studies at this sample size")


# ============================================================================= pure (unit-tested)
def balanced_accuracy(y_true, y_pred) -> float:
    """Mean recall over the classes present in y_true (= sklearn balanced_accuracy_score)."""
    yt, yp = np.asarray(y_true, dtype=object), np.asarray(y_pred, dtype=object)
    return float(np.mean([np.mean(yp[yt == c] == c) for c in sorted(set(yt.tolist()))]))


def recall_by_class(y_true, y_pred) -> dict:
    yt, yp = np.asarray(y_true, dtype=object), np.asarray(y_pred, dtype=object)
    return {c: {"n": int(np.sum(yt == c)), "recall": float(np.mean(yp[yt == c] == c))} for c in sorted(set(yt.tolist()))}


def fit_standardizer(Xtr: np.ndarray):
    """Mean 0 / SD 1 (ddof 0) fitted on Xtr; features constant in Xtr (ptp == 0) are set to 0 for every row."""
    Xtr = np.asarray(Xtr, dtype=np.float64)
    mu, sd, keep = Xtr.mean(0), Xtr.std(0), np.ptp(Xtr, axis=0) > 0
    sd = np.where(keep, sd, 1.0)

    def transform(X):
        Z = (np.asarray(X, dtype=np.float64) - mu) / sd
        Z[:, ~keep] = 0.0
        return Z
    return transform


def unit_rows(Z: np.ndarray) -> np.ndarray:
    return Z / np.maximum(np.linalg.norm(Z, axis=1, keepdims=True), 1e-300)


def nearest_centroid(centroids: np.ndarray, classes, Zte: np.ndarray) -> np.ndarray:
    """Class of the centroid with the largest cosine similarity; ties -> first class in `classes` order."""
    sim = unit_rows(Zte) @ unit_rows(centroids).T
    return np.asarray(classes, dtype=object)[np.argmax(sim, axis=1)]


# ----------------------------------------------------------------------------- U1
def r2_study(X: np.ndarray, labels, perms=None) -> dict:
    X = np.asarray(X, dtype=np.float64)
    keep = np.ptp(X, axis=0) > 0
    Z = fit_standardizer(X)(X)[:, keep]
    studies = sorted(set(labels))
    lab = np.array([studies.index(s) for s in labels])
    N, S = len(lab), len(studies)
    ss_total = float(np.sum(Z ** 2))                       # standardised: overall mean is 0

    def ss_between(lb):
        G = np.zeros((N, S))
        G[np.arange(N), lb] = 1.0
        sums = G.T @ Z
        return float(np.sum(np.sum(sums ** 2, axis=1) / G.sum(0)))
    r2 = ss_between(lab) / ss_total
    out = {"R2_study": r2, "R2_adj": 1 - (1 - r2) * (N - 1) / (N - S), "expected_no_structure": (S - 1) / (N - 1),
           "N": N, "S": S, "n_features_used": int(keep.sum()), "n_features_zero_variance_dropped": int((~keep).sum())}
    if perms is not None:
        null = np.array([ss_between(lab[p]) / ss_total for p in perms])
        out["label_permutation"] = {"n": len(perms), "mean": float(null.mean()), "q95": float(np.quantile(null, 0.95))}
    return out


# ----------------------------------------------------------------------------- U2
def few_shot_folds(k: int, m: int) -> list[int]:
    return [(k + j) % N_FOLDS for j in range(1, m + 1)]


def few_shot(X: np.ndarray, keys, labels, outer: dict, m: int) -> list[str]:
    fold = np.array([outer[k] for k in keys])
    labels = np.asarray(labels, dtype=object)
    pred = np.empty(len(keys), dtype=object)
    for k in range(N_FOLDS):
        tr, te = np.where(np.isin(fold, few_shot_folds(k, m)))[0], np.where(fold == k)[0]
        tf = fit_standardizer(X[tr])
        Ztr = tf(X[tr])
        classes = sorted(set(labels[tr].tolist()))
        cents = np.stack([Ztr[labels[tr] == c].mean(0) for c in classes])
        pred[te] = nearest_centroid(cents, classes, tf(X[te]))
    return [str(p) for p in pred]


# ----------------------------------------------------------------------------- U3
def hsic_unbiased(K: np.ndarray, L: np.ndarray) -> float:
    """Song et al. (2012) unbiased HSIC estimator."""
    n = K.shape[0]
    K, L = K.copy(), L.copy()
    np.fill_diagonal(K, 0.0)
    np.fill_diagonal(L, 0.0)
    one = np.ones(n)
    t1 = float(np.sum(K * L))
    t2 = float(one @ K @ one) * float(one @ L @ one) / ((n - 1) * (n - 2))
    t3 = 2.0 / (n - 2) * float(one @ K @ (L @ one))
    return (t1 + t2 - t3) / (n * (n - 3))


def _centered_gram(X):
    X = np.asarray(X, dtype=np.float64)
    X = X - X.mean(0)
    return X @ X.T


def cka_linear(X, Y) -> float:
    K, L = _centered_gram(X), _centered_gram(Y)
    return float(np.sum(K * L) / np.sqrt(np.sum(K * K) * np.sum(L * L)))


def cka_debiased(X, Y) -> float:
    K, L = _centered_gram(X), _centered_gram(Y)
    return float(hsic_unbiased(K, L) / np.sqrt(hsic_unbiased(K, K) * hsic_unbiased(L, L)))


def cka_pair_means(meta: list[dict], M: np.ndarray) -> dict:
    """meta[i] = {"group": "pretrained"|"random_init", "scale": hours or None}. Off-diagonal pairs only."""
    scales = sorted({x["scale"] for x in meta if x["group"] == "pretrained"})
    rank = {s: i for i, s in enumerate(scales)}
    bins: dict[str, list[float]] = {}
    for i in range(len(meta)):
        for j in range(i + 1, len(meta)):
            a, b = meta[i], meta[j]
            if a["group"] == b["group"] == "pretrained":
                d = abs(rank[a["scale"]] - rank[b["scale"]])
                key = "same_scale_different_seed" if d == 0 else f"scale_rank_difference_{d}"
            elif a["group"] == b["group"] == "random_init":
                key = "random_init_vs_random_init"
            else:
                key = "pretrained_vs_random_init"
            bins.setdefault(key, []).append(float(M[i, j]))
    return {k: {"mean": float(np.mean(v)), "n_pairs": len(v)} for k, v in sorted(bins.items())}


# ----------------------------------------------------------------------------- U4 / U5 (leave-one-study-out)
def manufacturer_targets(signatures: dict) -> dict:
    """Study -> D1 Manufacturer string (verbatim), for studies with a non-missing value shared by >= 2 such studies."""
    m = {s: v[1] for s, v in signatures.items() if v[1] != "missing"}
    cnt = Counter(m.values())
    return {s: v for s, v in sorted(m.items()) if cnt[v] >= 2}


def loso_folds(X: np.ndarray, studies: np.ndarray, eligible: np.ndarray) -> list[dict]:
    """One fold per study with eligible subjects; standardiser fitted on the training (eligible, other-study) rows."""
    folds = []
    for s in sorted(set(studies[eligible].tolist())):
        tr = np.where(eligible & (studies != s))[0]
        te = np.where(eligible & (studies == s))[0]
        tf = fit_standardizer(X[tr])
        st = sorted(set(studies[tr].tolist()))
        G = np.zeros((len(tr), len(st)))
        G[np.arange(len(tr)), [st.index(x) for x in studies[tr]]] = 1.0
        folds.append({"study": s, "tr": tr, "te": te, "Ztr": tf(X[tr]), "Ute": unit_rows(tf(X[te])), "G": G})
    return folds


def centroid_weights(y_tr: np.ndarray, G: np.ndarray, classes, study_balanced: bool) -> np.ndarray:
    """(n_classes, n_train) weights; centroid = W @ Ztr. study_balanced: mean over studies of per-study class means."""
    W = np.zeros((len(classes), len(y_tr)))
    for ci, c in enumerate(classes):
        a = (y_tr == c).astype(np.float64)
        if a.sum() == 0:
            continue
        if not study_balanced:
            W[ci] = a / a.sum()
        else:
            n_s = G.T @ a
            present = n_s > 0
            w_s = np.where(present, 1.0 / np.where(present, n_s, 1.0) / present.sum(), 0.0)
            W[ci] = a * (G @ w_s)
    return W


def loso_predict(folds: list[dict], y: np.ndarray, classes, study_balanced: bool) -> np.ndarray:
    pred = np.empty(len(y), dtype=object)
    cls = np.asarray(classes, dtype=object)
    for f in folds:
        W = centroid_weights(y[f["tr"]], f["G"], classes, study_balanced)
        sim = f["Ute"] @ unit_rows(W @ f["Ztr"]).T
        pred[f["te"]] = cls[np.argmax(sim, axis=1)]
    return pred


def perm_p(observed: float, null) -> float:
    null = np.asarray(null)
    return float((1 + np.sum(null >= observed - 1e-12)) / (1 + len(null)))


def u4_study_perms(n_studies: int, n: int, seed: int) -> list[np.ndarray]:
    rng = np.random.default_rng(seed)
    return [rng.permutation(n_studies) for _ in range(n)]


def within_study_perms(studies: np.ndarray, eligible: np.ndarray, n: int, seed: int) -> list[np.ndarray]:
    """Index permutations that shuffle eligible subjects only within their own study."""
    rng = np.random.default_rng(seed)
    groups = [np.where(eligible & (studies == s))[0] for s in sorted(set(studies[eligible].tolist()))]
    out = []
    for _ in range(n):
        p = np.arange(len(studies))
        for g in groups:
            p[g] = g[rng.permutation(len(g))]
        out.append(p)
    return out


def u4_run(X, studies, targets: dict, perms) -> dict:
    tstud = sorted(targets)
    eligible = np.isin(studies, tstud)
    folds = loso_folds(X, studies, eligible)
    classes = sorted(set(targets.values()))
    lab = np.array([targets[s] for s in tstud], dtype=object)

    def labels_from(study_labels):
        m = dict(zip(tstud, study_labels))
        return np.array([m.get(s) for s in studies], dtype=object)
    y = labels_from(lab)
    pred = loso_predict(folds, y, classes, study_balanced=False)
    idx = np.where(eligible)[0]
    ba = balanced_accuracy(y[idx], pred[idx])
    null = []
    for p in perms:
        yp = labels_from(lab[p])
        null.append(balanced_accuracy(yp[idx], loso_predict(folds, yp, classes, False)[idx]))
    pv = perm_p(ba, null)
    return {"balanced_accuracy": ba, "accuracy": float(np.mean(y[idx] == pred[idx])),
            "recall_by_manufacturer": recall_by_class(y[idx], pred[idx]), "n_studies": len(tstud),
            "n_classes": len(classes), "n_subjects": int(len(idx)), "p_permutation": pv,
            "null_mean": float(np.mean(null)), "reading": LAB_U4[0] if pv <= 0.05 else LAB_U4[1]}


def u5_run(X, studies, sex: np.ndarray, perms) -> dict:
    eligible = np.isin(sex, ["F", "M"])
    folds = loso_folds(X, studies, eligible)
    classes = ["F", "M"]
    idx = np.where(eligible)[0]
    pred = loso_predict(folds, sex, classes, study_balanced=True)
    ba = balanced_accuracy(sex[idx], pred[idx])
    per_study = {}
    for s in sorted(set(studies[idx].tolist())):
        j = idx[studies[idx] == s]
        if np.sum(sex[j] == "F") >= 2 and np.sum(sex[j] == "M") >= 2:
            per_study[s] = balanced_accuracy(sex[j], pred[j])
    null = []
    for p in perms:
        yp = sex[p]
        null.append(balanced_accuracy(yp[idx], loso_predict(folds, yp, classes, True)[idx]))
    pv = perm_p(ba, null)
    return {"balanced_accuracy_pooled": ba, "accuracy": float(np.mean(sex[idx] == pred[idx])),
            "recall_by_sex": recall_by_class(sex[idx], pred[idx]),
            "per_study_balanced_accuracy_mean": float(np.mean(list(per_study.values()))) if per_study else None,
            "per_study_balanced_accuracy": per_study, "n_studies_with_2F_2M": len(per_study),
            "n_subjects": int(len(idx)), "n_studies": len(folds), "p_permutation": pv, "null_mean": float(np.mean(null)),
            "reading": LAB_U5[0] if (pv <= 0.05 and ba >= 0.60 - 1e-12) else LAB_U5[1]}


# ============================================================================= real data
def require_tag(tag: str = TAG):
    out = subprocess.run(["git", "-C", str(REPO), "tag", "-l", tag], capture_output=True, text=True).stdout.strip()
    if out != tag:
        sys.exit(f"refusing: tag {tag} does not exist")


def write_once(path: Path, obj: dict) -> Path:
    if path.exists():
        sys.exit(f"{path} exists; each analysis is run once")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=str))
    return path


def _order_ok(csv_path: Path, keys):
    rr = list(csv.DictReader(open(csv_path)))
    if [(r["study"], r["subject"]) for r in rr] != keys:
        sys.exit(f"{csv_path}: subject order differs from the frozen cohort order")


def feature_sets(keys, pretrained_only: bool = False) -> list[dict]:
    import b31_posthoc_set2_v1 as s2

    out = []
    for c in s2.plan13():
        d = s2.EMBED / c["id"] / "subject_level"
        s2.check_order(d, keys)
        out.append({"name": c["id"], "group": "pretrained", "scale": c["scale_hours"], "seed": c["seed"],
                    "X": np.load(d / f"{PRIMARY}.npy")})
    if pretrained_only:
        return out
    for s in s2.SEEDS:
        d = s2.RANDOM_ROOT / f"seed{s}" / s2.ARCH / "subject_level"
        s2.check_order(d, keys)
        out.append({"name": f"random_init/seed{s}", "group": "random_init", "scale": None, "seed": s,
                    "X": np.load(d / f"{PRIMARY}.npy")})
    _order_ok(D2_DIR / "subject_order.csv", keys)
    out.append({"name": "D2", "group": "D2", "scale": None, "seed": None, "X": np.load(D2_DIR / "subject_features.npy")})
    _order_ok(Q1_DIR / "subject_order.csv", keys)
    for v in ("absolute", "normalized"):
        out.append({"name": f"Q1_{v}", "group": "Q1", "scale": None, "seed": None,
                    "X": np.load(Q1_DIR / f"features_{v}.npy")})
    for f in out:
        if f["X"].shape[0] != len(keys) or not np.all(np.isfinite(f["X"])):
            sys.exit(f"{f['name']}: wrong row count or non-finite values")
    return out


def scale_means(per_set: dict, sets: list[dict], value) -> dict:
    scales = sorted({f["scale"] for f in sets if f["group"] == "pretrained"})
    return {str(s): float(np.mean([value(per_set[f["name"]]) for f in sets if f["scale"] == s])) for s in scales}


def random_mean(per_set: dict, sets: list[dict], value) -> float:
    return float(np.mean([value(per_set[f["name"]]) for f in sets if f["group"] == "random_init"]))


def sex_of(keys) -> np.ndarray:
    rows = {(r["study"], r["subject"]): r["sex_normalised"] for r in csv.DictReader(open(SEX_CSV))}
    return np.array([rows[k] if rows.get(k) in ("F", "M") else "" for k in keys], dtype=object)


def _limits():
    from threadpoolctl import threadpool_limits
    return threadpool_limits(8)


def cmd_u1():
    import b31_posthoc_set2_v1 as s2
    require_tag()
    keys, labels, _ = s2.cohort()
    sets = feature_sets(keys)
    rng = np.random.default_rng(SEED["u1"])
    perms = [rng.permutation(len(keys)) for _ in range(N_PERM)]
    with _limits():
        per = {f["name"]: r2_study(f["X"], labels, perms) for f in sets}
    res = {"per_feature_set": per, "seed": SEED["u1"], "n_permutations": N_PERM,
           "scale_seed_mean_R2_study": scale_means(per, sets, lambda r: r["R2_study"]),
           "scale_seed_mean_R2_adj": scale_means(per, sets, lambda r: r["R2_adj"]),
           "random_init_mean_R2_study": random_mean(per, sets, lambda r: r["R2_study"]),
           "random_init_mean_R2_adj": random_mean(per, sets, lambda r: r["R2_adj"])}
    write_once(OUT / "u1_v1.json", res)
    print(json.dumps({k: v for k, v in res.items() if k != "per_feature_set"}, indent=1))


def cmd_u2():
    import b31_baseline_lib as bl
    import b31_posthoc_set2_v1 as s2
    require_tag()
    keys, labels, outer = s2.cohort()
    for s in set(labels):                                   # frozen folds: exactly one subject per study and fold
        if sorted(outer[k] for k in keys if k[0] == s) != list(range(N_FOLDS)):
            sys.exit(f"{s}: not one subject per outer fold")
    sets = feature_sets(keys)
    per = {}
    with _limits():
        for f in sets:
            per[f["name"]] = {}
            for m in (1, 2, 3, 4):
                p = few_shot(f["X"], keys, labels, outer, m)
                per[f["name"]][str(m)] = {"balanced_accuracy": balanced_accuracy(labels, p),
                                          "n_correct": int(sum(a == b for a, b in zip(labels, p))), "n": len(p)}
    rnd = [per[f"random_init/seed{s}"]["1"]["balanced_accuracy"] for s in s2.SEEDS]
    rule = {}
    for f in sets:
        if f["group"] == "pretrained":
            j = bl.judge_random_init(per[f["name"]]["1"]["balanced_accuracy"], rnd)
            rule[f["name"]] = LAB_U2[0] if j == "materially above random-init baseline" else LAB_U2[1]
    res = {"per_feature_set": per,
           "scale_seed_mean": {str(m): scale_means(per, sets, lambda r, m=m: r[str(m)]["balanced_accuracy"]) for m in (1, 2, 3, 4)},
           "random_init_mean": {str(m): random_mean(per, sets, lambda r, m=m: r[str(m)]["balanced_accuracy"]) for m in (1, 2, 3, 4)},
           "rule_m1": rule, "n_materially_above_m1": sum(v == LAB_U2[0] for v in rule.values()), "n_pretrained": len(rule),
           "rule": "D4 random-init rule (b31_baseline_lib.judge_random_init): mean diff >= 10/105 and >= 4 of 5 seeds below"}
    write_once(OUT / "u2_v1.json", res)
    print(json.dumps({k: v for k, v in res.items() if k != "per_feature_set"}, indent=1))


def cmd_u3():
    import b31_posthoc_set2_v1 as s2
    require_tag()
    keys, _, _ = s2.cohort()
    sets = [f for f in feature_sets(keys) if f["group"] in ("pretrained", "random_init")]
    n = len(sets)
    D, B = np.eye(n), np.eye(n)
    with _limits():
        for i in range(n):
            for j in range(i + 1, n):
                D[i, j] = D[j, i] = cka_debiased(sets[i]["X"], sets[j]["X"])
                B[i, j] = B[j, i] = cka_linear(sets[i]["X"], sets[j]["X"])
    meta = [{"group": f["group"], "scale": f["scale"]} for f in sets]
    res = {"order": [f["name"] for f in sets], "debiased_linear_cka": D.tolist(), "linear_cka": B.tolist(),
           "pair_means_debiased": cka_pair_means(meta, D), "pair_means_linear": cka_pair_means(meta, B)}
    write_once(OUT / "u3_v1.json", res)
    print(json.dumps({"pair_means_debiased": res["pair_means_debiased"], "pair_means_linear": res["pair_means_linear"]}, indent=1))


def cmd_u4():
    import b31_posthoc_set2_v1 as s2
    require_tag()
    keys, labels, _ = s2.cohort()
    targets = manufacturer_targets(json.loads(D1_JSON.read_text())["signatures"])
    studies = np.array(labels, dtype=object)
    perms = u4_study_perms(len(targets), N_PERM, SEED["u4"])
    sets = feature_sets(keys)
    with _limits():
        per = {f["name"]: u4_run(f["X"], studies, targets, perms) for f in sets}
    res = {"targets": targets, "per_feature_set": per, "seed": SEED["u4"], "n_permutations": N_PERM,
           "count_pretrained": sum(per[f["name"]]["reading"] == LAB_U4[0] for f in sets if f["group"] == "pretrained"),
           "count_random_init": sum(per[f["name"]]["reading"] == LAB_U4[0] for f in sets if f["group"] == "random_init"),
           "scale_seed_mean_balanced_accuracy": scale_means(per, sets, lambda r: r["balanced_accuracy"]),
           "random_init_mean_balanced_accuracy": random_mean(per, sets, lambda r: r["balanced_accuracy"]),
           "multiplicity": "no correction (descriptive)"}
    write_once(OUT / "u4_v1.json", res)
    print(json.dumps({k: v for k, v in res.items() if k != "per_feature_set"}, indent=1))


def _u5(keys, sets, seed):
    studies = np.array([s for s, _ in keys], dtype=object)
    sex = sex_of(keys)
    eligible = np.isin(sex, ["F", "M"])
    perms = within_study_perms(studies, eligible, N_PERM, seed)
    with _limits():
        per = {f["name"]: u5_run(f["X"], studies, sex, perms) for f in sets}
    by_study = {s: {"F": int(np.sum((studies == s) & (sex == "F"))), "M": int(np.sum((studies == s) & (sex == "M")))}
                for s in sorted(set(studies[eligible].tolist()))}
    return {"n_subjects_total": len(keys), "n_subjects_binary_sex": int(eligible.sum()),
            "n_F": int(np.sum(sex == "F")), "n_M": int(np.sum(sex == "M")), "sex_by_study": by_study,
            "per_feature_set": per, "seed": seed, "n_permutations": N_PERM,
            "count_pretrained": sum(per[f["name"]]["reading"] == LAB_U5[0] for f in sets if f["group"] == "pretrained"),
            "count_random_init": sum(per[f["name"]]["reading"] == LAB_U5[0] for f in sets if f["group"] == "random_init"),
            "scale_seed_mean_balanced_accuracy": scale_means(per, sets, lambda r: r["balanced_accuracy_pooled"])}


def cmd_u5a():
    import b31_posthoc_set2_v1 as s2
    require_tag()
    keys, _, _ = s2.cohort()
    sets = feature_sets(keys)
    res = _u5(keys, sets, SEED["u5a"])
    res["random_init_mean_balanced_accuracy"] = random_mean(res["per_feature_set"], sets,
                                                            lambda r: r["balanced_accuracy_pooled"])
    write_once(OUT / "u5a_v1.json", res)
    print(json.dumps({k: v for k, v in res.items() if k != "per_feature_set"}, indent=1))


def cmd_summary():
    require_tag()
    parts = {u: json.loads((OUT / f"{u}_v1.json").read_text()) for u in ("u1", "u2", "u3", "u4", "u5a")}
    res = {"status": "post hoc, descriptive; spec written before the user saw the Q1 and Q5 results; set 3 ends the "
                     "addition of analyses", "freeze_tag": TAG, "script": "scripts/b31_posthoc_set3_v1.py"} | parts
    write_once(RESULTS_JSON, res)
    print(f"wrote {RESULTS_JSON}")


def new_subject_features(ck: str, runs, k18) -> np.ndarray:
    """Same aggregation as the Q5 v2 probe: K18 clips in clip_index order -> mean over clips of mean1024."""
    import b31_posthoc_q5_v1 as q5
    import b31_probe_lib as lib

    Xn = []
    for r in runs:
        with np.load(q5.NEW_ROOT / ck / "clips" / f"{r['shard']}.npz") as z:
            row_of = {int(b): i for i, b in enumerate(z["block_index"])}
            rows18 = [row_of[int(x["block_index"])] for x in k18[r["shard"]]]
            Xn.append(lib.aggregate_subject(z["mean1024"][rows18]))
    return np.stack(Xn)


def cmd_u5b():
    import b31_posthoc_q5_v1 as q5
    import b31_posthoc_set2_v1 as s2
    require_tag()
    require_tag(Q5_RESULTS_TAG)
    if not json.loads(q5.NEW_VERIFY_JSON.read_text())["all_ok"]:
        sys.exit("refusing: the saved new-extraction verification report is not all OK")
    keys, _, _ = s2.cohort()
    runs, k18, _ = q5.plan_from(q5.SEL_DIRS["new"], q5.COHORT_LABEL["new"])
    new_keys = [(r["study"], r["subject"]) for r in runs]
    q5.assert_disjoint(keys, new_keys)
    sets = feature_sets(keys, pretrained_only=True)
    for f in sets:
        f["X"] = np.concatenate([f["X"], new_subject_features(f["name"], runs, k18)])
        if not np.all(np.isfinite(f["X"])):
            sys.exit(f"{f['name']}: non-finite values")
    all_keys = keys + new_keys
    res = _u5(all_keys, sets, SEED["u5b"])
    res = {"status": "post hoc, descriptive (set 3 U5b)", "freeze_tag": TAG, "requires": Q5_RESULTS_TAG,
           "n_b31_subjects": len(keys), "n_q5_new_subjects": len(new_keys),
           "n_binary_sex_b31": int(np.isin(sex_of(keys), ["F", "M"]).sum()),
           "n_binary_sex_q5_new": int(np.isin(sex_of(new_keys), ["F", "M"]).sum())} | res
    write_once(U5B_JSON, res)
    print(json.dumps({k: v for k, v in res.items() if k != "per_feature_set"}, indent=1))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmds = {"u1": cmd_u1, "u2": cmd_u2, "u3": cmd_u3, "u4": cmd_u4, "u5a": cmd_u5a, "summary": cmd_summary,
            "u5b": cmd_u5b}
    if len(argv) != 1 or argv[0] not in cmds:
        sys.exit(f"usage: b31_posthoc_set3_v1.py {{{'|'.join(cmds)}}}")
    t0 = time.time()
    cmds[argv[0]]()
    print(f"[set3] {argv[0]} done in {time.time() - t0:.1f} s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
