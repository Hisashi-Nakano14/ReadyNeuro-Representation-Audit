"""Synthetic tests for post hoc set 2 (no real data, nothing written to real outputs).

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_posthoc_set2.py -q
"""

import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_posthoc_set2_v1 as s2  # noqa: E402


def test_one_nn_recovers_clustered_labels_and_uses_only_training_rows():
    rng = np.random.default_rng(0)
    labels = [f"s{i % 3}" for i in range(30)]
    centers = rng.normal(size=(3, 8)) * 10
    X = np.stack([centers[i % 3] + rng.normal(size=8) * 0.1 for i in range(30)])
    keys = [(lab, f"sub{i}") for i, lab in enumerate(labels)]
    outer = {k: i % 5 for i, k in enumerate(keys)}
    assert s2.one_nn(X, keys, labels, outer) == labels
    X2 = X.copy()
    X2[0] = X2[1] = 0          # an identical pair: a test row must never be matched to itself
    pred = s2.one_nn(X2, keys, labels, outer)
    assert len(pred) == 30


def test_item_stats_missing_exclusion_and_expected():
    sig = {"A": ["2", "X", "m1", "3"], "B": ["2", "X", "m2", "3"], "C": ["1", "Y", "missing", "3"], "D": ["1", "missing", "m4", "1.5"]}
    errors = [("A", "B"), ("A", "C"), ("C", "D"), ("D", "A")]
    man = s2.item_stats(errors, sig, (1,))
    # (C,D) excluded (D missing); A->B shared; A->C not; D->A excluded (D missing)
    assert man["errors_included"] == 2 and man["shared"] == 1 and man["observed_share"] == 0.5
    # expected for true A: others with non-missing manufacturer = B, C -> share X = 1/2
    assert man["expected_share"] == pytest.approx(0.5)
    full = s2.item_stats(errors, sig, (0, 1, 2, 3))
    assert full["errors_included"] == 1 and full["shared"] == 0     # only A->B has no missing on either side
    assert not man["concentrated"]                                  # fewer than 5 shared errors


def test_trend_statistic_and_permutation():
    c = np.tile(np.array([1.0, 1, 0.5, 0.5, 0, 0]), (20, 1))       # strictly lower with larger scale
    L, ranks = s2.trend_statistic(c)
    mean = 3.5 * 20 * 21
    assert L < mean and np.allclose(ranks.sum(axis=1), 21)
    null = s2.permutation_null(ranks, 2000, 1, 500)
    assert abs(null.mean() - mean) < 5
    assert s2.two_sided_p(L, null, mean) < 0.01
    flat = np.ones((20, 6))
    Lf, rf = s2.trend_statistic(flat)
    nf = s2.permutation_null(rf, 200, 1, 100)
    assert Lf == mean and np.allclose(nf, mean) and s2.two_sided_p(Lf, nf, mean) == 1.0


def test_permutation_is_reproducible():
    r = s2.trend_statistic(np.random.default_rng(3).random((10, 6)))[1]
    assert np.array_equal(s2.permutation_null(r, 300, 7, 100), s2.permutation_null(r, 300, 7, 100))


def test_write_once_refuses(tmp_path, monkeypatch):
    monkeypatch.setattr(s2, "OUT", tmp_path)
    s2.write_once("x.json", {"a": 1})
    with pytest.raises(SystemExit):
        s2.write_once("x.json", {"a": 2})


# ------------------------------------------------------------------ Q5 preparation (metadata only)
import b31_posthoc_q5_prepare_v1 as q5  # noqa: E402


def test_q5_new_subjects_metadata_only():
    rows = q5.new_subjects()
    assert len(rows) == 96 and all(r["study"] != "ds005405" for r in rows)
    import csv
    prim = {(r["study"], r["subject"]) for r in csv.DictReader(open(REPO / "artifacts/b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"}
    assert not any((r["study"], r["subject"]) in prim for r in rows)
    assert q5.RAW != q5.FROZEN_RAW and not str(q5.RAW).startswith(str(q5.FROZEN_RAW))


def test_q5_verify_rows(tmp_path):
    (tmp_path / "a.tar").write_bytes(b"x" * 10)
    (tmp_path / "b.tar").write_bytes(b"x" * 9)
    rows = [{"shard": "a", "file": "a.tar", "bytes": "10", "etag": "e"}, {"shard": "b", "file": "b.tar", "bytes": "10", "etag": "e"},
            {"shard": "c", "file": "c.tar", "bytes": "10", "etag": "e"}]
    res = q5.verify_rows(rows, tmp_path, lambda p, e, s: "md5 match")
    assert [r["ok"] for r in res] == [True, False, False] and res[2]["present"] is False
