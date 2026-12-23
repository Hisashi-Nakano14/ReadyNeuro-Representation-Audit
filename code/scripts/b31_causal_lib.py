"""Causal-reliance building blocks for b31 (instruction v2, sections F and H-R). Library only.

Nothing here touches real data. Every function is exercised by research_tests/test_b31_causal_design.py
on synthetic data. Real-data use requires a separately frozen config and a user-started job.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

import numpy as np

C_GRID = tuple(float(c) for c in np.logspace(-4, 4, 10))
EIG_FLOOR_REL = 1e-8
MATERIAL_FRACTION = 0.50
FLOOR_BA = 0.60
COMPLETENESS_MARGIN = 0.05
SEEDS = {"pseudo_study": 424242, "random_control": 515151, "completeness_perm": 626262, "cluster_bootstrap": 161803}


# --------------------------------------------------------------------------- cohort / folds
def rank_hash(study: str, subject: str, sex: str, salt: str = "b31-causal-sex-v1") -> str:
    return hashlib.sha256(f"{study}|{subject}|{sex}|{salt}".encode()).hexdigest()


def sex_balanced_folds(candidates: list[tuple[str, str, str]], quota: int, n_folds: int) -> dict:
    """candidates: (study, subject, sex in {F, M}). Per study and sex keep the first `quota` by rank_hash;
    rank r goes to fold r mod n_folds. Returns {(study, subject): fold} for selected subjects only."""
    by = {}
    for study, subject, sex in candidates:
        by.setdefault((study, sex), []).append(subject)
    folds = {}
    for (study, sex), subs in by.items():
        ranked = sorted(subs, key=lambda s: rank_hash(study, s, sex))
        if len(ranked) < quota:
            continue
        for r, s in enumerate(ranked[:quota]):
            folds[(study, s)] = r % n_folds
    studies = {st for st, _ in folds}
    complete = {st for st in studies if sum(1 for (s2, _), _f in folds.items() if s2 == st) == 2 * quota}
    return {k: v for k, v in folds.items() if k[0] in complete}


# --------------------------------------------------------------------------- covariance / LEACE
def ledoit_wolf(X: np.ndarray) -> np.ndarray:
    from sklearn.covariance import LedoitWolf

    return LedoitWolf(assume_centered=False).fit(np.asarray(X, dtype=np.float64)).covariance_


def empirical_cov(X: np.ndarray) -> np.ndarray:
    Xc = np.asarray(X, dtype=np.float64) - X.mean(0)
    return Xc.T @ Xc / X.shape[0]


@dataclass
class AffineEraser:
    mean: np.ndarray
    A: np.ndarray          # x -> x - A (x - mean)
    rank: int
    condition_number: float

    def __call__(self, X: np.ndarray) -> np.ndarray:
        X = np.asarray(X, dtype=np.float64)
        return X - (X - self.mean) @ self.A.T


def _sym_sqrt_and_invsqrt(S: np.ndarray):
    vals, vecs = np.linalg.eigh(S)
    floor = EIG_FLOOR_REL * vals.max()
    vals_f = np.maximum(vals, floor)
    sqrt = (vecs * np.sqrt(vals_f)) @ vecs.T
    inv_sqrt = (vecs * (1.0 / np.sqrt(vals_f))) @ vecs.T
    return sqrt, inv_sqrt, float(vals_f.max() / vals_f.min())


def fit_leace(X: np.ndarray, labels, covariance: str = "ledoit_wolf", tol: float = 1e-10) -> AffineEraser:
    """LEACE (Belrose et al. 2023): r(x) = x - W^+ P W (x - mu), W = Sigma_XX^{-1/2}, P projects onto
    col(W Sigma_XZ). Fitted on the rows given (outer training only), in float64."""
    X = np.asarray(X, dtype=np.float64)
    classes = sorted(set(labels))
    Z = np.array([[1.0 if l == c else 0.0 for c in classes] for l in labels])
    mu = X.mean(0)
    S = ledoit_wolf(X) if covariance == "ledoit_wolf" else empirical_cov(X)
    Sxz = (X - mu).T @ (Z - Z.mean(0)) / X.shape[0]
    sqrt, inv_sqrt, cond = _sym_sqrt_and_invsqrt(S)
    M = inv_sqrt @ Sxz
    U, s, _ = np.linalg.svd(M, full_matrices=False)
    r = int((s > tol * max(s.max(), 1e-300)).sum())
    U = U[:, :r]
    A = sqrt @ (U @ U.T) @ inv_sqrt
    return AffineEraser(mu, A, r, cond)


def fit_leace_reference(X: np.ndarray, labels) -> AffineEraser:
    """Independent reference path (scipy sqrtm + pinv) for the empirical-covariance n > p case."""
    from scipy.linalg import sqrtm

    X = np.asarray(X, dtype=np.float64)
    classes = sorted(set(labels))
    Z = np.array([[1.0 if l == c else 0.0 for c in classes] for l in labels])
    mu = X.mean(0)
    S = empirical_cov(X)
    W = np.real(np.linalg.inv(sqrtm(S)))
    Winv = np.real(sqrtm(S))
    Sxz = (X - mu).T @ (Z - Z.mean(0)) / X.shape[0]
    B = W @ Sxz
    P = B @ np.linalg.pinv(B)
    return AffineEraser(mu, Winv @ P @ W, int(np.linalg.matrix_rank(B)), float(np.linalg.cond(S)))


def pseudo_study_labels(studies, sexes, fold: int, index: int) -> list:
    """Permute study labels within each sex stratum (outer training rows only). Deterministic seed."""
    rng = np.random.default_rng(np.random.SeedSequence([SEEDS["pseudo_study"], fold, index]))
    studies = np.asarray(studies, dtype=object).copy()
    sexes = np.asarray(sexes)
    for sx in sorted(set(sexes)):
        idx = np.where(sexes == sx)[0]
        studies[idx] = studies[rng.permutation(idx)]
    return list(studies)


def random_control(X_train: np.ndarray, leace: AffineEraser, fold: int, index: int,
                   covariance: str = "ledoit_wolf") -> tuple[AffineEraser, float]:
    """Rank-matched random removal in the whitened training-data row space, scaled so that the RMS L2
    displacement on the training rows equals that of `leace`. Returns (eraser, scale). The scale is
    NOT capped: scale > 1 is recorded and flagged (decision recorded in b31_cc_design_decisions_v1.md)."""
    X = np.asarray(X_train, dtype=np.float64)
    mu = X.mean(0)
    S = ledoit_wolf(X) if covariance == "ledoit_wolf" else empirical_cov(X)
    sqrt, inv_sqrt, cond = _sym_sqrt_and_invsqrt(S)
    Wc = (X - mu) @ inv_sqrt                                   # whitened, centered training rows
    _, sv, Vt = np.linalg.svd(Wc, full_matrices=False)
    span = Vt[sv > 1e-10 * sv.max()].T                          # basis of the training row space
    r = leace.rank
    rng = np.random.default_rng(np.random.SeedSequence([SEEDS["random_control"], fold, index]))
    G = rng.standard_normal((span.shape[1], r))
    Q, R = np.linalg.qr(G)
    Q = Q * np.sign(np.diag(R))                                 # Haar-uniform orthonormal basis
    B = span @ Q
    A1 = sqrt @ (B @ B.T) @ inv_sqrt
    disp_leace = np.sqrt(np.mean(np.sum(((X - mu) @ leace.A.T) ** 2, axis=1)))
    disp_rand = np.sqrt(np.mean(np.sum(((X - mu) @ A1.T) ** 2, axis=1)))
    scale = float(disp_leace / disp_rand) if disp_rand > 0 else 0.0
    return AffineEraser(mu, scale * A1, r, cond), scale


# --------------------------------------------------------------------------- f_Y (sex predictor)
def make_sex_head(c: float):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    return Pipeline([("scaler", StandardScaler()),
                     ("clf", LogisticRegression(C=c, l1_ratio=0.0, solver="lbfgs", max_iter=10000, tol=1e-6,
                                                random_state=0))])


def select_c_logloss(scores: dict, atol: float = 1e-12) -> float:
    best = min(scores.values())
    return min(c for c, s in scores.items() if s <= best + atol)


def fit_sex_head(X_train, y_train, inner_fold_ids, c_grid=C_GRID):
    """C by inner-CV log loss (inner folds = given ids, stratified by study x sex by construction); refit."""
    from sklearn.metrics import log_loss

    X_train, y_train, inner = np.asarray(X_train), np.asarray(y_train), np.asarray(inner_fold_ids)
    scores = {}
    for c in c_grid:
        losses = []
        for j in sorted(set(inner)):
            tr, va = inner != j, inner == j
            m = make_sex_head(c).fit(X_train[tr], y_train[tr])
            losses.append(log_loss(y_train[va], m.predict_proba(X_train[va]), labels=m.classes_))
        scores[c] = float(np.mean(losses))
    c_best = select_c_logloss(scores)
    return make_sex_head(c_best).fit(X_train, y_train), c_best, scores


def per_subject_logloss(model, X, y) -> np.ndarray:
    p = model.predict_proba(np.asarray(X))
    col = {c: i for i, c in enumerate(model.classes_)}
    return -np.log(np.clip(p[np.arange(len(y)), [col[v] for v in y]], 1e-15, 1.0))


def fixed_head_delta(model, eraser: AffineEraser, X_test, y_test) -> np.ndarray:
    """PRIMARY: the head fitted on original Z is reused unchanged on E(Z)."""
    return per_subject_logloss(model, eraser(X_test), y_test) - per_subject_logloss(model, X_test, y_test)


def recoverability_after_erasure(X_train, y_train, X_test, y_test, eraser: AffineEraser, inner_fold_ids):
    """SECONDARY (not fixed-head): refit the head on erased training features, evaluate on erased test."""
    model, c, _ = fit_sex_head(eraser(X_train), y_train, inner_fold_ids)
    return per_subject_logloss(model, eraser(X_test), y_test), c


# --------------------------------------------------------------------------- gates and rules
def floor_gate(y_true, y_pred, studies) -> dict:
    from sklearn.metrics import balanced_accuracy_score

    pooled = balanced_accuracy_score(y_true, y_pred)
    per = []
    for s in sorted(set(studies)):
        idx = [i for i, x in enumerate(studies) if x == s]
        per.append(balanced_accuracy_score([y_true[i] for i in idx], [y_pred[i] for i in idx]))
    mean_study = float(np.mean(per))
    ok = pooled >= FLOOR_BA and mean_study >= FLOOR_BA
    return {"pooled_ba": float(pooled), "mean_study_ba": mean_study,
            "result": "PASS" if ok else "DOWNSTREAM SEX SIGNAL FLOOR = FAIL"}


def completeness_gate(ba_observed: float, null_distribution, n_studies: int) -> str:
    chance = 1.0 / n_studies
    p95 = float(np.percentile(np.asarray(null_distribution), 95))
    ok = ba_observed <= chance + COMPLETENESS_MARGIN and ba_observed <= p95
    return "COMPLETE" if ok else "REMOVAL COMPLETENESS = INCOMPLETE"


def judge_reliance(L0: float, excess_pooled: float, excess_study_mean: float,
                   random_adj_pooled: float, random_adj_study_mean: float, completeness: str) -> dict:
    """Section N decision rules; sign is never used, magnitude relative to skill S0 = ln2 - L0."""
    S0 = float(np.log(2) - L0)
    if S0 <= 0:
        return {"S0": S0, "verdict": "LOG-LOSS SKILL = ABSENT", "interpret": False}
    material = excess_pooled / S0 >= MATERIAL_FRACTION and excess_study_mean / S0 >= MATERIAL_FRACTION
    material_random = (random_adj_pooled / S0 >= MATERIAL_FRACTION
                       and random_adj_study_mean / S0 >= MATERIAL_FRACTION)
    verdict = "material fixed-head reliance on the study component" if material else "no material reliance at this sample size"
    if material != material_random:
        verdict = "control-dependent"
    incomplete = completeness != "COMPLETE"
    if incomplete and verdict.startswith("material"):
        verdict += " (lower bound: removal incomplete)"
    elif incomplete and verdict.startswith("no material"):
        verdict = "inconclusive due to incomplete removal"
    return {"S0": S0, "ratio_pooled": excess_pooled / S0, "ratio_study_mean": excess_study_mean / S0,
            "ratio_random_pooled": random_adj_pooled / S0, "ratio_random_study_mean": random_adj_study_mean / S0,
            "verdict": verdict, "interpret": True}


def oof_erased_features(X, studies, folds, covariance="ledoit_wolf"):
    """Section O step 1: each subject is erased by the eraser fitted on the other folds only."""
    X = np.asarray(X, dtype=np.float64)
    folds = np.asarray(folds)
    out = np.empty_like(X)
    for f in sorted(set(folds)):
        tr, te = folds != f, folds == f
        eraser = fit_leace(X[tr], [studies[i] for i in np.where(tr)[0]], covariance)
        out[te] = eraser(X[te])
    return out


def study_probe_cv(F, studies, folds, c_grid=C_GRID) -> float:
    """Section O step 2: fresh linear study probe, same fold structure, C chosen on the training side."""
    from sklearn.metrics import balanced_accuracy_score

    return float(balanced_accuracy_score(list(studies), list(study_probe_predictions(F, studies, folds, c_grid))))


def study_probe_predictions(F, studies, folds, c_grid=C_GRID):
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import balanced_accuracy_score
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    F, studies, folds = np.asarray(F), np.asarray(studies), np.asarray(folds)
    preds = np.empty(len(studies), dtype=object)
    for f in sorted(set(folds)):
        tr, te = np.where(folds != f)[0], np.where(folds == f)[0]
        inner = folds[tr]
        best, best_c = -1, None
        for c in c_grid:
            accs = []
            for j in sorted(set(inner)):
                a, b = tr[inner != j], tr[inner == j]
                m = Pipeline([("s", StandardScaler()), ("c", LogisticRegression(C=c, l1_ratio=0.0, max_iter=5000))])
                accs.append(balanced_accuracy_score(studies[b], m.fit(F[a], studies[a]).predict(F[b])))
            if np.mean(accs) > best + 1e-12:
                best, best_c = float(np.mean(accs)), c
        m = Pipeline([("s", StandardScaler()), ("c", LogisticRegression(C=best_c, l1_ratio=0.0, max_iter=5000))])
        preds[te] = m.fit(F[tr], studies[tr]).predict(F[te])
    return preds


def fold_pipeline(Z, y, studies, sexes, folds, f, n_controls=100, covariance="ledoit_wolf", c_grid=C_GRID):
    """One outer fold of the primary design. Only training rows reach any fit (eraser, head, controls);
    test rows are only transformed / scored. Returns per-test-subject quantities."""
    Z = np.asarray(Z, dtype=np.float64)
    y, studies, sexes, folds = (np.asarray(a, dtype=object) for a in (y, studies, sexes, folds))
    tr, te = np.where(folds != f)[0], np.where(folds == f)[0]
    inner = folds[tr]
    eraser = fit_leace(Z[tr], list(studies[tr]), covariance)
    head, c_best, _ = fit_sex_head(Z[tr], y[tr], inner, c_grid)
    base = per_subject_logloss(head, Z[te], y[te])
    d_study = fixed_head_delta(head, eraser, Z[te], y[te])
    d_pseudo, d_random, scales = [], [], []
    for i in range(n_controls):
        pe = fit_leace(Z[tr], pseudo_study_labels(studies[tr], sexes[tr], f, i), covariance)
        d_pseudo.append(fixed_head_delta(head, pe, Z[te], y[te]))
        rc, sc = random_control(Z[tr], eraser, f, i, covariance)
        d_random.append(fixed_head_delta(head, rc, Z[te], y[te]))
        scales.append(sc)
    return {"test_index": te, "C": c_best, "base_loss": base, "pred_original": head.predict(Z[te]),
            "pred_erased": head.predict(eraser(Z[te])), "delta_study": d_study,
            "delta_pseudo_mean": np.mean(d_pseudo, axis=0) if n_controls else None,
            "delta_random_mean": np.mean(d_random, axis=0) if n_controls else None,
            "random_scales": scales, "eraser_rank": eraser.rank, "eraser_condition_number": eraser.condition_number}


def naive_completeness_probe(X_train, studies_train, X_test, studies_test) -> float:
    """The ORIGINAL (rejected) check: probe fitted on erased outer-training, scored on erased outer-test.
    Kept only to document that it collapses to chance (section O)."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import balanced_accuracy_score
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    e = fit_leace(X_train, studies_train, "empirical")
    m = Pipeline([("s", StandardScaler()), ("c", LogisticRegression(C=1.0, l1_ratio=0.0, max_iter=5000))])
    return float(balanced_accuracy_score(studies_test, m.fit(e(X_train), studies_train).predict(e(X_test))))


def permute_within(studies, strata, rng) -> list:
    studies = np.asarray(studies, dtype=object).copy()
    strata = np.asarray(strata, dtype=object)
    for s in sorted(set(map(str, strata))):
        idx = np.where(strata.astype(str) == s)[0]
        studies[idx] = studies[rng.permutation(idx)]
    return list(studies)


def cluster_bootstrap(effect_by_subject: dict, study_of: dict, n_boot: int = 10000, seed: int = SEEDS["cluster_bootstrap"]):
    """Section R: resample studies with replacement; aggregate the subject effects of the chosen studies."""
    rng = np.random.default_rng(seed)
    studies = sorted(set(study_of.values()))
    members = {s: [k for k in effect_by_subject if study_of[k] == s] for s in studies}
    stats = np.empty(n_boot)
    for b in range(n_boot):
        pick = rng.integers(0, len(studies), len(studies))
        vals = [effect_by_subject[k] for i in pick for k in members[studies[i]]]
        stats[b] = np.mean(vals)
    return {"ci95": [float(np.percentile(stats, 2.5)), float(np.percentile(stats, 97.5))], "n_boot": n_boot,
            "seed": seed, "note": "conditional descriptive CI; not used for any decision"}


def qc_metrics(Z_before, Z_after, Z_train) -> dict:
    """Section P: descriptive off-manifold QC per subject (no thresholds)."""
    Zb, Za, Zt = (np.asarray(a, dtype=np.float64) for a in (Z_before, Z_after, Z_train))
    disp = np.linalg.norm(Za - Zb, axis=1)
    S = ledoit_wolf(Zt)
    Sinv = np.linalg.inv(S)
    d = Za - Zt.mean(0)
    maha = np.sqrt(np.einsum("ij,jk,ik->i", d, Sinv, d))
    nn = np.min(np.linalg.norm(Za[:, None, :] - Zt[None, :, :], axis=2), axis=1)
    return {"l2": disp, "rel_l2": disp / np.linalg.norm(Zb, axis=1), "norm_before": np.linalg.norm(Zb, axis=1),
            "norm_after": np.linalg.norm(Za, axis=1), "mahalanobis": maha, "nn_distance": nn}
