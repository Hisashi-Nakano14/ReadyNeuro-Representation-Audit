"""Synthetic tests for Q1 (no real data read except the frozen cohort/fold CSVs; nothing written to real outputs).

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_posthoc_q1.py -q
"""

import csv
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_posthoc_q1_v1 as q1  # noqa: E402


def test_patch_values_include_padding_and_ddof0():
    x = np.zeros((16, 1, 216))
    x[:8, 0, 0], x[8:, 0, 0] = 1.0, 3.0          # one voxel: mean 2, SD 1 (ddof 0); the other 215 are padding zeros
    mu, sd = q1.patch_values(x)
    assert mu[0] == pytest.approx(2 / 216) and sd[0] == pytest.approx(1 / 216)


def test_boundary_coordinates_absolute():
    lo, hi = q1.ABS_LO, q1.ABS_HI
    c = np.array([lo, hi, lo + np.array([24, 32, 20]), lo + np.array([23.9, 31.9, 19.9]), [-53.0, -19.0, -9.0]])
    idx = q1.cells_absolute(c)
    assert idx[0].tolist() == [0, 0, 0]
    assert idx[1].tolist() == [5, 5, 5]                       # the maximum goes to the last cell
    assert idx[2].tolist() == [1, 1, 1]                       # a boundary value starts the next cell ([a, b))
    assert idx[3].tolist() == [0, 0, 0]
    assert idx[4].tolist() == [1, 3, 2]                       # -53 = -77+24, -19 = -115+96, -9 = -49+40
    with pytest.raises(ValueError):
        q1.cells_absolute(np.array([[68.0, 0.0, 0.0]]))


def test_normalized_boundaries_and_zero_range_axis():
    c = np.array([[0.0, 5.0, 10.0], [12.0, 5.0, 22.0], [24.0, 5.0, 34.0], [72.0, 5.0, 82.0]])
    idx = q1.cells_normalized(c)
    assert idx[:, 1].tolist() == [0, 0, 0, 0]                 # zero-range axis -> first cell
    assert idx[:, 0].tolist() == [0, 1, 2, 5]                 # 6*12/72 = 1 exactly; maximum -> 5
    assert idx[:, 2].tolist() == [0, 1, 2, 5]


def test_empty_cells_and_f3_sum():
    rng = np.random.default_rng(0)
    coord = np.array([[-77.0, -115.0, -49.0], [-65.0, -103.0, -37.0], [67.0, 77.0, 71.0]])
    x = rng.normal(size=(16, 3, 216))
    f = q1.clip_features(x, coord)["absolute"]
    f1, f2, f3 = f[:216], f[216:432], f[432:]
    assert f3.sum() == pytest.approx(1.0)
    assert np.count_nonzero(f3) == 2                          # first two patches share cell 0, the third is cell 215
    assert f3[0] == pytest.approx(2 / 3) and f3[215] == pytest.approx(1 / 3)
    mu, sd = q1.patch_values(x)
    assert f1[0] == pytest.approx(mu[:2].mean()) and f2[215] == pytest.approx(sd[2])
    empty = f3 == 0
    assert np.all(f1[empty] == 0) and np.all(f2[empty] == 0)


def test_absolute_and_normalized_differ():
    rng = np.random.default_rng(1)
    coord = np.array([[-41.0, -55.0, -1.0], [-29.0, -43.0, 11.0], [-17.0, -31.0, 23.0]])
    x = rng.normal(size=(16, 3, 216))
    f = q1.clip_features(x, coord)
    assert f["absolute"][432:].sum() == pytest.approx(1) and f["normalized"][432:].sum() == pytest.approx(1)
    assert np.flatnonzero(f["absolute"][432:]).tolist() != np.flatnonzero(f["normalized"][432:]).tolist()
    assert np.flatnonzero(f["normalized"][432:]).tolist() == [0, 3 * 36 + 3 * 6 + 3, 215]


def test_subject_feature_is_mean_of_clips():
    rng = np.random.default_rng(2)
    coord = np.array([[-77.0, -115.0, -49.0], [67.0, 77.0, 71.0]])
    clips = [(rng.normal(size=(16, 2, 216)), coord) for _ in range(3)]
    s = q1.subject_features(clips)
    assert np.allclose(s["absolute"], np.mean([q1.clip_features(*c)["absolute"] for c in clips], axis=0))


def test_readings():
    m = q1.MATERIAL
    assert q1.read_vs_pretrained(0.9, 0.9 - m) == "spatial statistics below pretrained; not interpreted"
    assert q1.read_vs_pretrained(0.9, 0.9 - m + 0.01) == "no material separation at this sample size"
    assert q1.read_vs_pretrained(0.5, 0.9) == "no material separation at this sample size"
    assert q1.read_vs_random(0.621 + m, 0.621) == "spatial statistics above random-init"
    assert q1.read_vs_random(0.70, 0.621) == "not materially separated from random-init"
    assert q1.read_vs_pretrained(100 / 105, 90 / 105) == "spatial statistics below pretrained; not interpreted"


def test_probe_receives_primary_folds_and_labels():
    keys, labels, outer = q1.cohort()
    runs = sorted((r for r in csv.DictReader(open(REPO / "artifacts/b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"),
                  key=lambda r: (r["study"], r["subject"]))
    frozen_outer = {(r["study"], r["subject"]): int(r["outer_fold"])
                    for r in csv.DictReader(open(REPO / "artifacts/b31_probe_outer_folds_v1.csv"))}
    assert keys == [(r["study"], r["subject"]) for r in runs] and labels == [r["study"] for r in runs]
    assert outer == frozen_outer and len(keys) == 105
    seen = {}

    def fake_nested(X, k, lab, out):
        seen.update(X=X, k=k, lab=lab, out=out)
        import b31_probe_lib as lib
        recs = [lib.OOFRecord(s, sub, out[(s, sub)], s, s, {}, 1.0) for s, sub in k]
        return recs, {f: {"C": 1.0} for f in range(5)}

    X = np.zeros((105, 648))
    res = q1.run_probe(X, keys, labels, outer, nested=fake_nested)
    assert seen["k"] == keys and seen["lab"] == labels and seen["out"] == frozen_outer and seen["X"] is X
    assert res["metrics"]["n_correct"] == 105 and len(res["per_fold"]) == 5
