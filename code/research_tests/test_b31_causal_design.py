"""Synthetic-data tests for the b31 causal design (instruction v2, section V). No real data, no model.

    OMP_NUM_THREADS=8 /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_causal_design.py -q
    OMP_NUM_THREADS=8 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python -m pytest research_tests/test_b31_causal_design.py -q -k random_init
"""

import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_baseline_lib as bl  # noqa: E402

needs_sklearn = pytest.importorskip if False else None
try:
    import sklearn  # noqa: F401
    import b31_causal_lib as cl  # noqa: E402
    HAVE_SK = True
except ImportError:  # the torch-only environment runs just the random-init test
    HAVE_SK = False
sk = pytest.mark.skipif(not HAVE_SK, reason="scikit-learn not installed in this environment")
SMALL_C = (1e-2, 1.0, 1e2)


def synth(n_studies=6, per_study=40, p=8, shift=3.0, seed=0, sex_effect=1.5):
    rng = np.random.default_rng(seed)
    centers = rng.normal(size=(n_studies, p)) * shift
    sex_dir = rng.normal(size=p)
    sex_dir /= np.linalg.norm(sex_dir)
    X, studies, sexes = [], [], []
    for s in range(n_studies):
        for j in range(per_study):
            sx = "F" if j % 2 == 0 else "M"
            X.append(centers[s] + (sex_effect if sx == "F" else -sex_effect) * sex_dir + rng.normal(size=p))
            studies.append(f"st{s}")
            sexes.append(sx)
    return np.array(X), studies, sexes


# ------------------------------------------------------------------ cohort / folds
@pytest.mark.parametrize("quota,n_folds,per_fold", [(10, 5, 2), (5, 5, 1), (4, 4, 1)])
def test_sex_balanced_folds_per_tier(quota, n_folds, per_fold):
    cands = [(f"ds{s}", f"sub-{s}{i:02d}{sx}", sx) for s in range(13) for sx in "FM" for i in range(quota + 3)]
    folds = bl and __import__("b31_causal_lib").sex_balanced_folds(cands, quota, n_folds) if HAVE_SK else None
    if folds is None:
        pytest.skip("needs causal lib")
    sex_of = {(s, sub): sx for s, sub, sx in cands}
    for f in range(n_folds):
        for s in {s for s, _ in folds}:
            c = Counter(sex_of[k] for k, v in folds.items() if v == f and k[0] == s)
            assert c == {"F": per_fold, "M": per_fold}
    assert folds == __import__("b31_causal_lib").sex_balanced_folds(list(reversed(cands)), quota, n_folds)


@sk
def test_cohort_ranking_deterministic():
    assert cl.rank_hash("ds1", "sub-1", "F") == cl.rank_hash("ds1", "sub-1", "F")
    assert cl.rank_hash("ds1", "sub-1", "F") != cl.rank_hash("ds1", "sub-1", "M")


# ------------------------------------------------------------------ LEACE (section J unit tests)
@sk
def test_leace_matches_reference_empirical_n_gt_p():
    X, st, _ = synth(n_studies=5, per_study=60, p=6)
    a, b = cl.fit_leace(X, st, "empirical"), cl.fit_leace_reference(X, st)
    np.testing.assert_allclose(a(X), b(X), atol=1e-8)
    assert a.rank == b.rank == 4


@sk
def test_leace_ledoit_wolf_zero_cross_covariance_on_fit_data():
    X, st, _ = synth(n_studies=7, per_study=6, p=40)      # n < p, as in the real design
    e = cl.fit_leace(X, st, "ledoit_wolf")
    Z = np.array([[1.0 if s == c else 0.0 for c in sorted(set(st))] for s in st])
    E = e(X)
    cross = (E - E.mean(0)).T @ (Z - Z.mean(0)) / len(st)
    assert np.abs(cross).max() < 1e-8
    assert e.rank <= 6 and np.isfinite(e.condition_number)


@sk
def test_leace_deterministic():
    X, st, _ = synth(p=30, per_study=5)
    a, b = cl.fit_leace(X, st), cl.fit_leace(X, st)
    assert np.array_equal(a(X), b(X))


# ------------------------------------------------------------------ controls
@sk
def test_pseudo_study_preserves_sex_strata_and_is_deterministic():
    _, st, sx = synth(per_study=10)
    p1 = cl.pseudo_study_labels(st, sx, fold=2, index=7)
    p2 = cl.pseudo_study_labels(st, sx, fold=2, index=7)
    assert p1 == p2 and p1 != list(st)
    for s in "FM":
        assert Counter(p for p, x in zip(p1, sx) if x == s) == Counter(a for a, x in zip(st, sx) if x == s)
    assert cl.pseudo_study_labels(st, sx, 2, 8) != p1


@sk
def test_random_control_rank_and_distortion_matching():
    X, st, _ = synth(n_studies=6, per_study=8, p=30)
    e = cl.fit_leace(X, st)
    rc, scale = cl.random_control(X, e, fold=0, index=3)
    assert rc.rank == e.rank and np.linalg.matrix_rank(rc.A, tol=1e-8) == e.rank
    rms = lambda er: np.sqrt(np.mean(np.sum((er(X) - X) ** 2, axis=1)))
    assert abs(rms(rc) - rms(e)) < 1e-8 * max(1.0, rms(e))
    rc2, scale2 = cl.random_control(X, e, fold=0, index=3)
    assert np.array_equal(rc.A, rc2.A) and scale == scale2 and scale > 0


# ------------------------------------------------------------------ fixed head vs retrained head, leakage
@sk
def test_fixed_head_is_not_refit_and_recoverability_is_separate():
    X, st, sx = synth(n_studies=4, per_study=20, p=10)
    folds = np.array([(i // 2) % 4 for i in range(len(st))])
    tr, te = folds != 0, folds == 0
    head, c, _ = cl.fit_sex_head(X[tr], np.array(sx)[tr], folds[tr], SMALL_C)
    coef = head.named_steps["clf"].coef_.copy()
    e = cl.fit_leace(X[tr], list(np.array(st)[tr]))
    cl.fixed_head_delta(head, e, X[te], list(np.array(sx)[te]))
    assert np.array_equal(coef, head.named_steps["clf"].coef_)
    losses, c2 = cl.recoverability_after_erasure(X[tr], np.array(sx)[tr], X[te], list(np.array(sx)[te]), e, folds[tr])
    assert len(losses) == te.sum()


@sk
def test_fold_pipeline_no_subject_or_study_label_leakage():
    X, st, sx = synth(n_studies=4, per_study=20, p=10)
    folds = [(i // 2) % 4 for i in range(len(st))]
    seen = {"leace": [], "head": []}
    orig_leace, orig_head = cl.fit_leace, cl.make_sex_head

    def spy_leace(Xf, labels, covariance="ledoit_wolf", tol=1e-10):
        seen["leace"].append({r.tobytes() for r in np.asarray(Xf, dtype=np.float64)})
        return orig_leace(Xf, labels, covariance, tol)

    def spy_head(c):
        pipe = orig_head(c)
        fit = pipe.fit

        def rec(Xf, yf):
            seen["head"].append({r.tobytes() for r in np.asarray(Xf, dtype=np.float64)})
            return fit(Xf, yf)
        pipe.fit = rec
        return pipe

    cl.fit_leace, cl.make_sex_head = spy_leace, spy_head
    try:
        out = cl.fold_pipeline(X, sx, st, sx, folds, f=1, n_controls=3, c_grid=SMALL_C)
    finally:
        cl.fit_leace, cl.make_sex_head = orig_leace, orig_head
    test_rows = {X[i].astype(np.float64).tobytes() for i in range(len(st)) if folds[i] == 1}
    assert seen["leace"] and seen["head"]
    assert all(r.isdisjoint(test_rows) for r in seen["leace"] + seen["head"])
    # study labels of test subjects cannot influence anything: change them and compare
    st2 = [("zz" if folds[i] == 1 else s) for i, s in enumerate(st)]
    out2 = cl.fold_pipeline(X, sx, st2, sx, folds, f=1, n_controls=3, c_grid=SMALL_C)
    assert np.array_equal(out["delta_study"], out2["delta_study"])
    assert np.allclose(out["delta_pseudo_mean"], out2["delta_pseudo_mean"])


@sk
def test_sex_head_c_selection_uses_training_only():
    X, st, sx = synth(n_studies=4, per_study=20, p=10)
    folds = np.array([(i // 2) % 4 for i in range(len(st))])
    tr = folds != 0
    m1, c1, s1 = cl.fit_sex_head(X[tr], np.array(sx)[tr], folds[tr], SMALL_C)
    X_mod = X.copy()
    X_mod[~tr] += 100.0                                     # test rows changed drastically
    m2, c2, s2 = cl.fit_sex_head(X_mod[tr], np.array(sx)[tr], folds[tr], SMALL_C)
    assert c1 == c2 and s1 == s2
    assert cl.select_c_logloss({0.1: 0.5, 1.0: 0.5, 10.0: 0.6}) == 0.1


# ------------------------------------------------------------------ completeness gate (section O)
def _gate(X, st, sx, folds, n_perm=19, seed=626262):
    F = cl.oof_erased_features(X, st, folds)
    ba = cl.study_probe_cv(F, st, folds, SMALL_C)
    rng = np.random.default_rng(seed)
    strata = [f"{f}|{s}" for f, s in zip(folds, sx)]
    null = [cl.study_probe_cv(F, cl.permute_within(st, strata, rng), folds, SMALL_C) for _ in range(n_perm)]
    return ba, null


@sk
def test_completeness_gate_incomplete_without_erasure():
    X, st, sx = synth(n_studies=6, per_study=30, p=8, shift=3.0)
    folds = [i % 5 for i in range(len(st))]
    ba = cl.study_probe_cv(X, st, folds, SMALL_C)            # unerased features
    null = [0.17, 0.15, 0.2, 0.18, 0.16]
    assert cl.completeness_gate(ba, null, 6) == "REMOVAL COMPLETENESS = INCOMPLETE"


@sk
def test_completeness_gate_incomplete_with_partial_erasure():
    X, st, sx = synth(n_studies=6, per_study=40, p=8, shift=3.0)
    folds = np.array([i % 5 for i in range(len(st))])
    coarse = [s if s in ("st0", "st1") else "rest" for s in st]   # erases only part of the study rank
    F = np.empty_like(X)
    for f in range(5):
        e = cl.fit_leace(X[folds != f], [coarse[i] for i in np.where(folds != f)[0]])
        F[folds == f] = e(X[folds == f])
    ba = cl.study_probe_cv(F, st, folds, SMALL_C)
    assert cl.completeness_gate(ba, [1 / 6] * 20, 6) == "REMOVAL COMPLETENESS = INCOMPLETE"


@sk
def test_completeness_gate_complete_when_erasure_works_and_naive_method_is_chance():
    X, st, sx = synth(n_studies=6, per_study=100, p=6, shift=2.0, seed=3)
    folds = [i % 5 for i in range(len(st))]
    ba, null = _gate(X, st, sx, folds)
    assert cl.completeness_gate(ba, null, 6) == "COMPLETE", (ba, np.percentile(null, 95))
    folds = np.array(folds)
    naive = cl.naive_completeness_probe(X[folds != 0], [st[i] for i in np.where(folds != 0)[0]],
                                        X[folds == 0], [st[i] for i in np.where(folds == 0)[0]])
    record = REPO / "artifacts" / "b31_synthetic_naive_completeness_record_v1.txt"
    record.write_text(f"naive (rejected) completeness probe balanced accuracy on synthetic n>>p data: {naive:.4f}; "
                      f"chance {1/6:.4f}; out-of-fold method: {ba:.4f}\n")
    assert abs(naive - 1 / 6) < 0.06


@sk
def test_completeness_probe_predictions_ignore_own_fold_labels():
    X, st, sx = synth(n_studies=4, per_study=20, p=6)
    folds = [i % 4 for i in range(len(st))]
    p1 = cl.study_probe_predictions(X, st, folds, SMALL_C)
    st2 = [("st0" if folds[i] == 2 else s) for i, s in enumerate(st)]
    p2 = cl.study_probe_predictions(X, st2, folds, SMALL_C)
    idx = [i for i in range(len(st)) if folds[i] == 2]
    assert list(p1[idx]) == list(p2[idx])


# ------------------------------------------------------------------ decision rules (sections I, N)
@sk
def test_judge_reliance_branches():
    ln2 = np.log(2)
    assert cl.judge_reliance(ln2 + 0.01, 0.5, 0.5, 0.5, 0.5, "COMPLETE")["verdict"] == "LOG-LOSS SKILL = ABSENT"
    S0 = 0.2
    L0 = ln2 - S0
    assert cl.judge_reliance(L0, 0.11, 0.12, 0.11, 0.12, "COMPLETE")["verdict"].startswith("material")
    assert cl.judge_reliance(L0, 0.05, 0.12, 0.05, 0.12, "COMPLETE")["verdict"] == "no material reliance at this sample size"
    assert cl.judge_reliance(L0, 0.11, 0.12, 0.01, 0.01, "COMPLETE")["verdict"] == "control-dependent"
    assert cl.judge_reliance(L0, 0.05, 0.05, 0.05, 0.05, "REMOVAL COMPLETENESS = INCOMPLETE")["verdict"] == \
        "inconclusive due to incomplete removal"
    assert "lower bound" in cl.judge_reliance(L0, 0.2, 0.2, 0.2, 0.2, "REMOVAL COMPLETENESS = INCOMPLETE")["verdict"]


@sk
def test_floor_gate():
    y = ["F", "M"] * 10
    st = [f"s{i // 4}" for i in range(20)]
    assert cl.floor_gate(y, y, st)["result"] == "PASS"
    assert cl.floor_gate(y, ["F"] * 20, st)["result"] == "DOWNSTREAM SEX SIGNAL FLOOR = FAIL"


@sk
def test_cluster_bootstrap_deterministic():
    eff = {(f"s{i // 3}", i): float(i % 5) for i in range(30)}
    study_of = {k: k[0] for k in eff}
    assert cl.cluster_bootstrap(eff, study_of, 500) == cl.cluster_bootstrap(eff, study_of, 500)


# ------------------------------------------------------------------ baselines (section D)
def test_simple_stats_18_features():
    rng = np.random.default_rng(0)
    x = np.clip(rng.normal(size=(16, 50, 216)), -3, 3)
    coord = rng.normal(size=(50, 3)) * 40
    f = bl.simple_stats_clip(x, coord)
    assert f.shape == (18,) and len(bl.D2_FEATURES) == 18
    assert f[11] == 50 and abs(f[0] - x.mean()) < 1e-12 and abs(f[7] - (x <= -2.99).mean()) < 1e-12
    np.testing.assert_allclose(f[15:], coord.std(0, ddof=0))


def test_materiality_rules():
    assert abs(bl.MATERIAL - 10 / 105) < 1e-15
    assert bl.judge_simple_stats(0.94, 0.90) == "no material separation at this sample size"
    assert bl.judge_simple_stats(0.94, 0.80) == "simple statistics below pretrained; not interpreted"
    assert bl.judge_random_init(0.94, [0.5, 0.6, 0.55, 0.7, 0.95]) == "materially above random-init baseline"
    assert bl.judge_random_init(0.94, [0.5, 0.6, 0.95, 0.97, 0.96]) == "not materially separated"
    assert bl.judge_random_init(0.94, [0.9, 0.9, 0.9, 0.9, 0.9]) == "not materially separated"


def test_acquisition_signatures_keep_missing():
    out = bl.acquisition_signatures({"a": {"RepetitionTime": 2.0, "Manufacturer": "X", "ManufacturersModelName": None,
                                           "MagneticFieldStrength": 3},
                                     "b": {"RepetitionTime": 2.0, "Manufacturer": "X", "ManufacturersModelName": None,
                                           "MagneticFieldStrength": 3},
                                     "c": {"RepetitionTime": 1.0, "Manufacturer": "Y", "ManufacturersModelName": "Z",
                                           "MagneticFieldStrength": 3}})
    assert out["n_unique_signature_studies"] == 1 and out["max_studies_sharing_signature"] == 2
    assert out["signatures"]["a"][2] == "missing"


def test_random_init_state_dict_hash_deterministic_without_forward():
    torch = pytest.importorskip("torch")
    pytest.importorskip("fmrifm")
    from fmrifm.config import parse_config
    import tempfile

    cfg_text = ("model: {dim: 40, n_heads: 2, depth: 2, decoder_dim: 20, decoder_head_dim: 10, decoder_depth: 1, "
                "patch_size: 2, temporal_patch_size: 2, drop_path_rate: 0.0, pos_max_wavelength: 300.0}\n"
                "preproc: {clip_frames: 4, clip_value: 3.0, patch_valid_fraction_threshold: 0.1}\n")
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as fh:
        fh.write(cfg_text)
    cfg = parse_config(["--config", fh.name])
    _, h1 = bl.build_random_init_encoder(cfg, 101)
    _, h2 = bl.build_random_init_encoder(cfg, 101)
    _, h3 = bl.build_random_init_encoder(cfg, 202)
    assert h1 == h2 and h1 != h3


# ------------------------------------------------------------------ repository state
def test_existing_tracked_artifacts_unchanged():
    out = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--untracked-files=no"],
                         capture_output=True, text=True).stdout.strip()
    assert out == "", out
