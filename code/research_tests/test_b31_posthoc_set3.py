"""Synthetic tests for post hoc set 3 (known answers). Writes only to tmp_path.

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_posthoc_set3.py -q
"""

import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_posthoc_set3_v1 as s3  # noqa: E402


def _clusters(n_studies=6, per=5, p=40, noise=0.05, seed=0):
    rng = np.random.default_rng(seed)
    centers = rng.normal(size=(n_studies, p)) * 3
    X, lab = [], []
    for s in range(n_studies):
        for _ in range(per):
            X.append(centers[s] + noise * rng.normal(size=p))
            lab.append(f"s{s}")
    return np.array(X), lab


# ----------------------------------------------------------------------------- shared helpers
def test_standardizer_zero_variance_and_balanced_accuracy():
    Xtr = np.array([[1.0, 5.0], [3.0, 5.0]])
    tf = s3.fit_standardizer(Xtr)
    assert np.allclose(tf(Xtr), [[-1, 0], [1, 0]])
    assert np.allclose(tf(np.array([[2.0, 9.0]])), [[0, 0]])            # constant feature stays 0 on test rows too
    assert s3.balanced_accuracy(["a", "a", "b", "b"], ["a", "b", "b", "b"]) == pytest.approx(0.75)
    assert s3.balanced_accuracy(["a", "a"], ["a", "c"]) == pytest.approx(0.5)   # classes only predicted are ignored


# ----------------------------------------------------------------------------- U1
def test_u1_r2_known_answers():
    X, lab = _clusters(noise=0.0)
    X = np.hstack([X, np.ones((len(X), 1))])                            # a constant feature is dropped
    r = s3.r2_study(X, lab)
    assert r["R2_study"] == pytest.approx(1.0) and r["R2_adj"] == pytest.approx(1.0)
    assert r["n_features_zero_variance_dropped"] == 1
    assert r["expected_no_structure"] == pytest.approx(5 / 29)
    rng = np.random.default_rng(1)
    Xn = rng.normal(size=(30, 2000))                                    # no structure -> R2 near (S-1)/(N-1)
    perms = [rng.permutation(30) for _ in range(50)]
    r0 = s3.r2_study(Xn, lab, perms)
    assert abs(r0["R2_study"] - 5 / 29) < 0.02 and abs(r0["R2_adj"]) < 0.03
    assert abs(r0["label_permutation"]["mean"] - 5 / 29) < 0.02
    # manual formula on a tiny example
    X2 = np.array([[0.0], [2.0], [4.0], [6.0]])
    r2 = s3.r2_study(X2, ["a", "a", "b", "b"])
    assert r2["R2_study"] == pytest.approx(16 / 20)


# ----------------------------------------------------------------------------- U2
def test_u2_few_shot_folds_and_known_answer():
    assert s3.few_shot_folds(3, 1) == [4] and s3.few_shot_folds(3, 4) == [4, 0, 1, 2]
    X, lab = _clusters(n_studies=4, per=5)
    keys = [(s, f"sub{i}") for i, s in enumerate(lab)]
    outer = {k: i % 5 for i, k in enumerate(keys)}                      # one subject per study and fold
    for m in (1, 2, 3, 4):
        assert s3.few_shot(X, keys, lab, outer, m) == lab
    # m = 1: the centroid is the single training subject -> 1-NN on standardised features
    rng = np.random.default_rng(3)
    Xr = rng.normal(size=(20, 10))
    p = s3.few_shot(Xr, keys, lab, outer, 1)
    for k in range(5):
        tr = [i for i in range(20) if outer[keys[i]] == (k + 1) % 5]
        te = [i for i in range(20) if outer[keys[i]] == k]
        tf = s3.fit_standardizer(Xr[tr])
        a, b = s3.unit_rows(tf(Xr[te])), s3.unit_rows(tf(Xr[tr]))
        assert [p[i] for i in te] == [lab[tr[j]] for j in np.argmax(a @ b.T, axis=1)]


# ----------------------------------------------------------------------------- U3
def test_u3_cka_properties():
    rng = np.random.default_rng(4)
    X = rng.normal(size=(105, 64))
    Q, _ = np.linalg.qr(rng.normal(size=(64, 64)))
    assert s3.cka_debiased(X, X) == pytest.approx(1.0) and s3.cka_linear(X, X) == pytest.approx(1.0)
    assert s3.cka_debiased(X, 3.7 * X @ Q) == pytest.approx(1.0)        # orthogonal + isotropic scaling invariance
    assert s3.cka_linear(X, 3.7 * X @ Q) == pytest.approx(1.0)
    assert s3.cka_debiased(X, X + 5.0) == pytest.approx(1.0)            # centring
    deb = [s3.cka_debiased(X, rng.normal(size=(105, 64))) for _ in range(10)]
    assert abs(np.mean(deb)) < 0.02 and max(abs(d) for d in deb) < 0.1    # independent noise: debiased ~ 0
    assert s3.cka_linear(X, rng.normal(size=(105, 64))) > 0.2            # the biased estimator is clearly > 0
    meta = [{"group": "pretrained", "scale": 1}, {"group": "pretrained", "scale": 1}, {"group": "pretrained", "scale": 2},
            {"group": "random_init", "scale": None}, {"group": "random_init", "scale": None}]
    M = np.arange(25, dtype=float).reshape(5, 5)
    pm = s3.cka_pair_means(meta, M)
    assert pm["same_scale_different_seed"] == {"mean": 1.0, "n_pairs": 1}
    assert pm["scale_rank_difference_1"] == {"mean": 4.5, "n_pairs": 2}
    assert pm["random_init_vs_random_init"] == {"mean": 19.0, "n_pairs": 1}
    assert pm["pretrained_vs_random_init"]["n_pairs"] == 6


# ----------------------------------------------------------------------------- U4
def test_u4_targets_and_shared_manufacturer_direction():
    sig = {"a": ["2", "X", "", ""], "b": ["2", "X", "", ""], "c": ["2", "Y", "", ""], "d": ["2", "Y", "", ""],
           "e": ["2", "Y", "", ""], "f": ["2", "Z", "", ""], "g": ["2", "missing", "", ""]}
    assert s3.manufacturer_targets(sig) == {"a": "X", "b": "X", "c": "Y", "d": "Y", "e": "Y"}
    # 10 target studies (5 X, 5 Y) so that the study-level permutation can reach p <= 0.05 (252 labelings)
    sig.update({s: ["2", "X" if s in "hij" else "Y", "", ""] for s in "hijkl"})
    assert len(s3.manufacturer_targets(sig)) == 10
    rng = np.random.default_rng(5)
    man = {"a": 0, "b": 0, "c": 1, "d": 1, "e": 1, "f": 0, "g": 1, "h": 0, "i": 0, "j": 0, "k": 1, "l": 1}
    direction = rng.normal(size=30) * 4
    X, studies = [], []
    for s in "abcdefghijkl":
        own = rng.normal(size=30) * 0.5                                 # study-specific offset
        for _ in range(4):
            X.append(own + (direction if man[s] else -direction) + 0.3 * rng.normal(size=30))
            studies.append(s)
    targets = s3.manufacturer_targets(sig)
    perms = s3.u4_study_perms(len(targets), 99, 7)
    assert all(sorted(p) == list(range(10)) for p in perms)
    r = s3.u4_run(np.array(X), np.array(studies, dtype=object), targets, perms)
    assert r["balanced_accuracy"] == 1.0 and r["n_studies"] == 10 and r["n_classes"] == 2 and r["n_subjects"] == 40
    assert r["p_permutation"] <= 0.05 and r["reading"] == s3.LAB_U4[0]


# ----------------------------------------------------------------------------- U5
def test_u5_study_balanced_centroid_and_perms():
    G = np.array([[1, 0], [1, 0], [1, 0], [0, 1]], dtype=float)         # study A: 3 subjects, study B: 1
    y = np.array(["F", "F", "M", "F"], dtype=object)
    W = s3.centroid_weights(y, G, ["F", "M"], study_balanced=True)
    assert np.allclose(W[0], [0.25, 0.25, 0, 0.5])                      # mean of per-study means, not pooled mean
    assert np.allclose(W[1], [0, 0, 1, 0])
    Wp = s3.centroid_weights(y, G, ["F", "M"], study_balanced=False)
    assert np.allclose(Wp[0], [1 / 3, 1 / 3, 0, 1 / 3])
    studies = np.array(list("aaaabbbcc"), dtype=object)
    sex = np.array(["F", "M", "M", "", "F", "F", "M", "M", ""], dtype=object)
    elig = np.isin(sex, ["F", "M"])
    for p in s3.within_study_perms(studies, elig, 20, 1):
        assert np.all(studies[p] == studies) and np.all(p[~elig] == np.where(~elig)[0])
        assert np.all(elig[p] == elig)


def test_u5_shared_sex_direction_known_answer():
    rng = np.random.default_rng(6)
    direction = rng.normal(size=30) * 4
    X, studies, sex = [], [], []
    for s in range(6):
        own = rng.normal(size=30) * 2
        for i in range(6):
            sx = "F" if i % 2 == 0 else "M"
            X.append(own + (direction if sx == "F" else -direction) + 0.3 * rng.normal(size=30))
            studies.append(f"s{s}")
            sex.append(sx if i < 5 else "")                             # one unknown per study: not predicted
    studies, sex = np.array(studies, dtype=object), np.array(sex, dtype=object)
    perms = s3.within_study_perms(studies, np.isin(sex, ["F", "M"]), 99, 2)
    r = s3.u5_run(np.array(X), studies, sex, perms)
    assert r["balanced_accuracy_pooled"] == 1.0 and r["n_subjects"] == 30 and r["n_studies"] == 6
    assert r["n_studies_with_2F_2M"] == 6 and r["per_study_balanced_accuracy_mean"] == 1.0
    assert r["p_permutation"] <= 0.05 and r["reading"] == s3.LAB_U5[0]
    rng2 = np.random.default_rng(8)
    rn = s3.u5_run(rng2.normal(size=(36, 30)), studies, sex, perms)      # no signal -> not decodable
    assert rn["reading"] == s3.LAB_U5[1]


def test_reading_thresholds_and_write_once(tmp_path):
    assert s3.perm_p(0.7, [0.7, 0.1, 0.2]) == pytest.approx(2 / 4)
    p = s3.write_once(tmp_path / "x.json", {"a": 1})
    assert p.exists()
    with pytest.raises(SystemExit):
        s3.write_once(tmp_path / "x.json", {"a": 2})
    with pytest.raises(SystemExit):
        s3.main(["nonexistent"])
