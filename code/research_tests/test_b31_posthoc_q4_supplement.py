"""Synthetic tests for the Q4 sign-test supplement (no real data, nothing written).

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_posthoc_q4_supplement.py -q
"""

import sys
from fractions import Fraction
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_posthoc_q4_supplement_v1 as sup  # noqa: E402

CFG = [{"id": f"{s}h/seed{i}", "scale_hours": s} for s, n in
       ((747, 2), (1520, 2), (2984, 2), (5919, 2), (11837, 2), (22373, 3)) for i in range(n)]


def test_split_difference_exact_zero_and_sign():
    keys = ["a", "b", "c"]
    correct = {c["id"]: {"a": True, "b": True, "c": True} for c in CFG}
    correct["22373h/seed0"]["b"] = False                     # b: 22373 -> 2/3, others 1 -> d = (2/3 - 1)/3 < 0
    correct["747h/seed0"]["c"] = False                       # c: 747 -> 1/2 -> d = +1/6
    cs = sup.scale_correctness(correct, CFG, keys)
    d = [sup.split_difference(cs[k]) for k in keys]
    assert d == [0, Fraction(-1, 9), Fraction(1, 6)]
    # values that sum to exactly zero with seeds 2 vs 3 are exact (no float residue)
    cs2 = {747: Fraction(1, 2), 1520: Fraction(1, 2), 2984: Fraction(1, 1), 5919: Fraction(1, 2), 11837: Fraction(1, 2),
           22373: Fraction(1, 1)}
    assert sup.split_difference(cs2) == 0


def test_sign_test_counts_and_p():
    r = sup.sign_test([Fraction(-1, 3)] * 6 + [0, 0])
    assert (r["n_nonzero"], r["n_negative"], r["n_positive"], r["n_zero"]) == (6, 6, 0, 2)
    assert r["p_two_sided"] == pytest.approx(2 / 64)
    assert sup.sign_test([-1] * 5)["p_two_sided"] == pytest.approx(2 / 32)
    assert sup.sign_test([0, 0])["p_two_sided"] == 1.0
    assert sup.sign_test([-1, 1])["p_two_sided"] == pytest.approx(1.0)
