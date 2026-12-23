"""Synthetic-data tests of the pre-registered b31 probe plan. No checkpoint, no real embedding.

Run with the isolated probe environment:
    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests -q
"""

import csv
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_probe_lib as lib  # noqa: E402

ART = REPO / "artifacts"


def synthetic_cohort(n_studies=21, per_study=5):
    return [(f"ds{900000 + s:06d}", f"sub-{s:02d}{j:02d}") for s in range(n_studies) for j in range(per_study)]


# ------------------------------------------------------------------ pooling
def test_pooling_dimensions():
    rng = np.random.default_rng(0)
    out = lib.pool_clip(rng.normal(size=(4, 37, 1024)))
    assert out["mean1024"].shape == (1024,)
    assert out["temporal4096"].shape == (4096,)
    assert out["meansd2048"].shape == (2048,)
    assert all(v.dtype == np.float32 for v in out.values())


def test_pooling_definitions_and_padding_excluded():
    rng = np.random.default_rng(1)
    tokens = rng.normal(size=(4, 10, 1024))
    valid = np.array([True] * 7 + [False] * 3)
    padded = tokens.copy()
    padded[:, ~valid, :] = 1e6                       # padding must never leak into any pool
    out = lib.pool_clip(padded, valid)
    kept = tokens[:, :7, :]
    np.testing.assert_allclose(out["mean1024"], kept.reshape(-1, 1024).mean(0), rtol=1e-6, atol=1e-6)
    np.testing.assert_allclose(out["temporal4096"], kept.mean(1).reshape(-1), rtol=1e-6, atol=1e-6)
    np.testing.assert_allclose(out["temporal4096"][1024:2048], kept[1].mean(0), rtol=1e-6, atol=1e-6)  # time-major
    np.testing.assert_allclose(out["meansd2048"][1024:], kept.reshape(-1, 1024).std(0, ddof=0), rtol=1e-6, atol=1e-6)
    np.testing.assert_allclose(out["meansd2048"][:1024], out["mean1024"])


def test_dimension_does_not_depend_on_patch_count():
    rng = np.random.default_rng(2)
    shapes = {n: {k: v.shape for k, v in lib.pool_clip(rng.normal(size=(4, n, 1024))).items()} for n in (551, 724, 937)}
    assert len({tuple(sorted(s.items())) for s in shapes.values()}) == 1


def test_subject_aggregation_is_mean_of_clips():
    clips = np.arange(18 * 3, dtype=np.float32).reshape(18, 3)
    np.testing.assert_allclose(lib.aggregate_subject(clips), clips.mean(0))


# ------------------------------------------------------------------ folds
def test_outer_folds_one_subject_per_study_and_deterministic():
    keys = synthetic_cohort()
    a, b = lib.outer_folds(keys), lib.outer_folds(list(reversed(keys)))
    assert a == b
    for f in range(5):
        studies = [s for (s, _), fold in a.items() if fold == f]
        assert len(studies) == 21 and len(set(studies)) == 21


def test_inner_folds_one_subject_per_study_and_no_leakage():
    keys = synthetic_cohort()
    outer = lib.outer_folds(keys)
    for f in range(5):
        inner = lib.inner_folds(outer, f)
        test = {k for k, v in outer.items() if v == f}
        assert not (set(inner) & test)                               # outer test never in inner CV
        assert len(inner) == 84
        for j in range(4):
            studies = [s for (s, _), v in inner.items() if v == j]
            assert len(studies) == 21 and len(set(studies)) == 21
        assert inner == lib.inner_folds(outer, f)                     # deterministic


def test_wrong_study_size_rejected():
    with pytest.raises(ValueError):
        lib.outer_folds(synthetic_cohort(per_study=4))


# ------------------------------------------------------------------ classifier
def test_select_c_tie_breaks_to_smallest():
    scores = {1e-4: 0.5, 1e-2: 0.7, 1.0: 0.7, 1e4: 0.7 - 1e-15}
    assert lib.select_c(scores) == 1e-2
    assert lib.select_c({c: 0.3 for c in lib.C_GRID}) == min(lib.C_GRID)


def test_c_grid_fixed():
    assert len(lib.C_GRID) == 10
    np.testing.assert_allclose(np.log10(lib.C_GRID), np.linspace(-4, 4, 10))


def test_scaler_is_fit_on_training_rows_only():
    rng = np.random.default_rng(3)
    X_train = rng.normal(size=(84, 16))
    X_test = rng.normal(loc=100.0, size=(21, 16))
    y = np.repeat(np.arange(21), 4)
    model = lib.make_pipeline(1.0).fit(X_train, y)
    np.testing.assert_allclose(model.named_steps["scaler"].mean_, X_train.mean(0))
    model.predict(X_test)                                             # transform must not refit
    np.testing.assert_allclose(model.named_steps["scaler"].mean_, X_train.mean(0))
    assert model.named_steps["clf"].l1_ratio == 0.0 and model.named_steps["clf"].class_weight is None


def test_nested_cv_no_leakage_and_records():
    rng = np.random.default_rng(4)
    keys = synthetic_cohort()
    labels = [s for s, _ in keys]
    centers = {s: rng.normal(size=8) * 3 for s in set(labels)}
    X = np.stack([centers[s] + rng.normal(size=8) for s in labels])
    outer = lib.outer_folds(keys)
    seen_scaler_rows = []
    original = lib.make_pipeline

    def spy(c, random_state=0, **kw):
        pipe = original(c, random_state, **kw)
        fit = pipe.fit

        def recording_fit(Xf, yf):
            seen_scaler_rows.append({tuple(np.round(r, 12)) for r in Xf})
            return fit(Xf, yf)
        pipe.fit = recording_fit
        return pipe

    lib.make_pipeline = spy
    try:
        records, chosen = lib.nested_cv(X, keys, labels, outer, c_grid=lib.C_GRID[3:6])
    finally:
        lib.make_pipeline = original
    assert len(records) == 105 and len({(r.study, r.subject) for r in records}) == 105
    for r in records:
        assert r.fold == outer[(r.study, r.subject)]
        assert abs(sum(r.proba.values()) - 1) < 1e-9 and len(r.proba) == 21
    # the refit for outer fold f (scaler + classifier) never sees a fold-f row
    row = {k: tuple(np.round(X[i], 12)) for i, k in enumerate(keys)}
    refits = [rows for rows in seen_scaler_rows if len(rows) == 84]
    assert len(refits) == 5
    for f, rows in enumerate(refits):
        test_rows = {row[k] for k, v in outer.items() if v == f}
        assert rows.isdisjoint(test_rows) and len(rows) == 84
    inner_fits = [rows for rows in seen_scaler_rows if len(rows) == 63]
    assert len(inner_fits) == 5 * 4 * 3
    # each inner fit excludes its outer test fold and exactly one other (inner validation) fold
    fold_rows = {f: {row[k] for k, v in outer.items() if v == f} for f in range(5)}
    for rows in inner_fits:
        excluded = [f for f in range(5) if rows.isdisjoint(fold_rows[f])]
        included = [f for f in range(5) if fold_rows[f] <= rows]
        assert len(excluded) == 2 and len(included) == 3
    assert lib.metrics([r.true for r in records], [r.pred for r in records])["balanced_accuracy"] > 0.5


# ------------------------------------------------------------------ inference specs
def test_permutation_keeps_one_per_class_per_fold():
    keys = synthetic_cohort()
    labels = [s for s, _ in keys]
    outer = lib.outer_folds(keys)
    permuted = lib.permute_labels(keys, labels, outer, np.random.default_rng(314159))
    assert sorted(permuted) == sorted(labels)
    for f in range(5):
        fold_labels = [permuted[i] for i, k in enumerate(keys) if outer[k] == f]
        assert len(set(fold_labels)) == 21
    assert permuted != labels


def test_bootstrap_is_paired_stratified_and_deterministic():
    keys = synthetic_cohort()
    true = {k: k[0] for k in keys}
    study_of = {k: k[0] for k in keys}
    pred_a = {k: (k[0] if i % 3 == 0 else "x") for i, k in enumerate(keys)}
    pred_b = dict(true)
    r1 = lib.paired_bootstrap(true, pred_a, pred_b, study_of, 200, 271828)
    r2 = lib.paired_bootstrap(true, pred_a, pred_b, study_of, 200, 271828)
    assert r1 == r2 and r1["delta"] > 0 and r1["ci95"][0] <= r1["delta"] <= r1["ci95"][1]
    same = lib.paired_bootstrap(true, pred_b, pred_b, study_of, 50, 1)
    assert same["delta"] == 0 and same["ci95"] == [0.0, 0.0]          # paired: identical predictions -> 0


def test_chance_value():
    assert lib.CHANCE == pytest.approx(0.047619047619, abs=1e-12)


# ------------------------------------------------------------------ frozen clip definitions (metadata only)
@pytest.mark.parametrize("k,name", [(18, "b31_primary_v1_final_clips.csv"), (16, "b31_primary_v1_final_clips_k16.csv")])
def test_clip_rule_matches_frozen_clip_files(k, name):
    runs = {r["shard"]: r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv"))}
    by = {}
    for c in csv.DictReader(open(ART / name)):
        by.setdefault(c["shard"], []).append((int(c["clip_index"]), int(c["start_frame"]), int(c["end_frame"])))
    assert len(by) == 110
    for shard, clips in by.items():
        expected = lib.clip_frames(int(runs[shard]["frames"]), k)
        assert [(s, e) for _, s, e in sorted(clips)] == expected
        assert [i for i, _, _ in sorted(clips)] == list(range(k))


def test_outer_fold_file_matches_rule():
    path = ART / "b31_probe_outer_folds_v1.csv"
    if not path.exists():
        pytest.skip("fold file not generated yet")
    rows = list(csv.DictReader(open(path)))
    regenerated = lib.outer_folds([(r["study"], r["subject"]) for r in rows])
    assert all(int(r["outer_fold"]) == regenerated[(r["study"], r["subject"])] for r in rows)
    assert len(rows) == 105
