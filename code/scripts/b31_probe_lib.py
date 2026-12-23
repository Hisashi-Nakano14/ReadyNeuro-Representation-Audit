"""Pre-registered representation readout and study-decoding probe for b31 primary v1.

Library only: the functions here define the analysis. Nothing in this module loads a checkpoint,
runs the encoder or touches real embeddings. numpy is required; scikit-learn only for the probe.

Definitions (frozen in artifacts/b31_representation_probe_config_v1.yaml):

* clip tokens: encoder output for one 16-frame clip, ``[T=4, N, D=1024]``, with a spatial validity
  mask ``valid [N]`` (all True for an unpadded single-subject forward; padding is never averaged).
* primary clip vector (1024): arithmetic mean over all valid tokens, i.e. over T and valid N.
* temporal (4096): mean over valid N per time token, then ``[4, 1024]`` flattened time-major
  (index = t * 1024 + d).
* mean+SD (2048): per feature mean and population SD (ddof=0) over all valid ``[T, N]`` tokens,
  concatenated ``[mean(1024), sd(1024)]``.
* subject vector: arithmetic mean of the subject's K pre-frozen clip vectors (K=18 primary, K=16
  sensitivity), per representation.
* pooling arithmetic in float64; stored as float32.
"""

from __future__ import annotations

import hashlib
import importlib.util
from dataclasses import dataclass
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
OUTER_SALT = "b31-probe-fold-v1"
N_OUTER, N_INNER = 5, 4
C_GRID = tuple(float(c) for c in np.logspace(-4, 4, 10))
CHANCE = 1.0 / 21
D_MODEL, T_TOKENS = 1024, 4

_spec = importlib.util.spec_from_file_location("b31_freeze", REPO / "scripts/b31_primary_v1_freeze.py")
_freeze = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_freeze)
even_blocks = _freeze.even_blocks  # the frozen clip rule, single source of truth
BLOCK = _freeze.BLOCK


# ------------------------------------------------------------------------------------ pooling
def pool_clip(tokens: np.ndarray, valid: np.ndarray | None = None) -> dict[str, np.ndarray]:
    """Return the three clip representations from ``tokens [T, N, D]`` and ``valid [N]``."""
    tokens = np.asarray(tokens, dtype=np.float64)
    if tokens.ndim != 3:
        raise ValueError(f"tokens must be [T, N, D], got {tokens.shape}")
    t, n, d = tokens.shape
    valid = np.ones(n, dtype=bool) if valid is None else np.asarray(valid, dtype=bool)
    if valid.shape != (n,) or not valid.any():
        raise ValueError("valid must be [N] with at least one True")
    kept = tokens[:, valid, :]                                # [T, Nv, D]; padding dropped, never averaged
    flat = kept.reshape(-1, d)                                # [T*Nv, D]
    mean = flat.mean(axis=0)
    sd = flat.std(axis=0, ddof=0)
    temporal = kept.mean(axis=1).reshape(-1)                  # [T*D], time-major
    out = {"mean1024": mean, "temporal4096": temporal, "meansd2048": np.concatenate([mean, sd])}
    return {k: v.astype(np.float32) for k, v in out.items()}


def aggregate_subject(clip_vectors: np.ndarray) -> np.ndarray:
    """Arithmetic mean of a subject's K clip vectors ``[K, F]`` -> ``[F]`` (float64 accumulate)."""
    clip_vectors = np.asarray(clip_vectors, dtype=np.float64)
    if clip_vectors.ndim != 2:
        raise ValueError("clip_vectors must be [K, F]")
    return clip_vectors.mean(axis=0).astype(np.float32)


def clip_frames(n_frames: int, k: int) -> list[tuple[int, int]]:
    """Frozen K-clip windows ``[start, end)`` for a run of ``n_frames``."""
    return [(b * BLOCK, b * BLOCK + BLOCK) for b in even_blocks(n_frames // BLOCK, k)]


# ------------------------------------------------------------------------------------ folds
def subject_hash(study: str, subject: str, salt: str = OUTER_SALT) -> str:
    return hashlib.sha256(f"{study}|{subject}|{salt}".encode()).hexdigest()


def outer_folds(subjects: list[tuple[str, str]], n_folds: int = N_OUTER) -> dict[tuple[str, str], int]:
    """Within each study, sort subjects by hash; position 0..n_folds-1 is the outer fold."""
    by_study: dict[str, list[str]] = {}
    for study, subject in subjects:
        by_study.setdefault(study, []).append(subject)
    folds = {}
    for study, subs in by_study.items():
        if len(subs) != n_folds or len(set(subs)) != n_folds:
            raise ValueError(f"{study} must have exactly {n_folds} distinct subjects, has {subs}")
        for position, subject in enumerate(sorted(subs, key=lambda s: subject_hash(study, s))):
            folds[(study, subject)] = position
    return folds


def inner_folds(outer: dict[tuple[str, str], int], held_out: int) -> dict[tuple[str, str], int]:
    """Inner folds of the training part of outer fold ``held_out``.

    Within each study the 4 training subjects keep their outer hash order; their position 0..3 is the
    inner fold. Equivalently inner fold j is the j-th remaining outer fold, so each inner validation
    fold holds exactly one subject per study and the assignment is identical for every checkpoint.
    """
    remaining = [f for f in range(N_OUTER) if f != held_out]
    return {key: remaining.index(f) for key, f in outer.items() if f != held_out}


# ------------------------------------------------------------------------------------ probe
def make_pipeline(c: float, random_state: int = 0, max_iter: int = 10_000, tol: float = 1e-6):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    return Pipeline([
        ("scaler", StandardScaler(with_mean=True, with_std=True)),
        # sklearn >= 1.8: l1_ratio=0 is the pure L2 penalty; with >= 3 classes lbfgs minimises the
        # multinomial loss. No class_weight (21 balanced classes).
        ("clf", LogisticRegression(C=c, l1_ratio=0.0, solver="lbfgs", max_iter=max_iter, tol=tol,
                                   fit_intercept=True, class_weight=None, random_state=random_state)),
    ])


def select_c(mean_scores: dict[float, float], atol: float = 1e-12) -> float:
    """Best mean inner balanced accuracy; ties (within atol) go to the smallest C (strongest L2)."""
    best = max(mean_scores.values())
    return min(c for c, s in mean_scores.items() if s >= best - atol)


def metrics(y_true, y_pred) -> dict[str, float]:
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score

    return {
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
    }


@dataclass
class OOFRecord:
    study: str
    subject: str
    fold: int
    true: str
    pred: str
    proba: dict[str, float]
    chosen_c: float


def nested_cv(X: np.ndarray, keys: list[tuple[str, str]], labels: list[str],
              outer: dict[tuple[str, str], int], c_grid=C_GRID, random_state: int = 0) -> tuple[list[OOFRecord], dict]:
    """Outer 5-fold / inner 4-fold nested CV; returns out-of-fold records and per-fold C choices.

    Every scaler is fitted on that step's training rows only (it lives inside the Pipeline).
    """
    from sklearn.metrics import balanced_accuracy_score

    X = np.asarray(X, dtype=np.float64)
    labels = np.asarray(labels)
    fold_of = np.array([outer[k] for k in keys])
    records, chosen = [], {}
    for f in range(N_OUTER):
        train, test = np.where(fold_of != f)[0], np.where(fold_of == f)[0]
        inner = inner_folds(outer, f)
        inner_of = np.array([inner[keys[i]] for i in train])
        scores = {}
        for c in c_grid:
            per_fold = []
            for j in range(N_INNER):
                tr, va = train[inner_of != j], train[inner_of == j]
                model = make_pipeline(c, random_state).fit(X[tr], labels[tr])
                per_fold.append(balanced_accuracy_score(labels[va], model.predict(X[va])))
            scores[c] = float(np.mean(per_fold))
        c_best = select_c(scores)
        chosen[f] = {"C": c_best, "inner_mean_balanced_accuracy": scores}
        model = make_pipeline(c_best, random_state).fit(X[train], labels[train])
        proba = model.predict_proba(X[test])
        classes = list(model.classes_)
        for row, i in enumerate(test):
            records.append(OOFRecord(keys[i][0], keys[i][1], f, str(labels[i]), str(classes[int(np.argmax(proba[row]))]),
                                     {cls: float(p) for cls, p in zip(classes, proba[row])}, c_best))
    return records, chosen


# ------------------------------------------------------------------------------------ inference
def paired_bootstrap(true: dict, pred_a: dict, pred_b: dict, study_of: dict, n_boot: int, seed: int) -> dict:
    """Study-stratified paired subject bootstrap of balanced_accuracy(b) - balanced_accuracy(a).

    Predictions are fixed out-of-fold predictions; each replicate resamples, within every study,
    as many subjects as it has (5) with replacement, and evaluates both checkpoints on that sample.
    """
    from sklearn.metrics import balanced_accuracy_score

    rng = np.random.default_rng(seed)
    studies = sorted(set(study_of.values()))
    members = {s: sorted(k for k in study_of if study_of[k] == s) for s in studies}
    deltas = np.empty(n_boot)
    for r in range(n_boot):
        sample = [m[i] for s in studies for m in [members[s]] for i in rng.integers(0, len(m), len(m))]
        yt = [true[k] for k in sample]
        deltas[r] = (balanced_accuracy_score(yt, [pred_b[k] for k in sample])
                     - balanced_accuracy_score(yt, [pred_a[k] for k in sample]))
    keys = list(true)
    point = (balanced_accuracy_score([true[k] for k in keys], [pred_b[k] for k in keys])
             - balanced_accuracy_score([true[k] for k in keys], [pred_a[k] for k in keys]))
    return {"delta": float(point), "ci95": [float(np.percentile(deltas, 2.5)), float(np.percentile(deltas, 97.5))],
            "p_delta_gt_0": float((deltas > 0).mean()), "n_boot": n_boot, "seed": seed}


def permute_labels(keys: list[tuple[str, str]], labels: list[str], outer: dict, rng: np.random.Generator) -> list[str]:
    """Subject-level label permutation within each outer fold.

    Each outer fold holds one subject per study, so permuting labels inside a fold keeps exactly one
    subject per (permuted) class in every outer and every inner fold, and 5 subjects per class overall.
    """
    labels = np.asarray(labels, dtype=object).copy()
    fold_of = np.array([outer[k] for k in keys])
    for f in range(N_OUTER):
        idx = np.where(fold_of == f)[0]
        labels[idx] = labels[rng.permutation(idx)]
    return list(labels)
