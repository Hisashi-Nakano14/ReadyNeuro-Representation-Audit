"""Synthetic tests for Q5 v2 (amendment v2: study-spread condition). Nothing written.

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_posthoc_q5_v2.py -q
"""

import sys
from fractions import Fraction
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_posthoc_q5_v2 as v2  # noqa: E402

OK_SIGN = {"n_nonzero": 8, "n_negative": 8, "n_positive": 0, "p_two_sided": 0.0078}


def test_nonzero_by_study_breakdown():
    keys = [("ds004169", "a"), ("ds004169", "b"), ("ds007522", "c"), ("ds000201", "d"), ("ds000201", "e")]
    d = [Fraction(-1, 3), Fraction(1, 6), 0, Fraction(-1, 9), Fraction(-2, 3)]
    out = v2.nonzero_by_study(keys, d)
    assert out == {"ds000201": {"n_nonzero": 2, "n_negative": 2, "n_positive": 0},
                   "ds004169": {"n_nonzero": 2, "n_negative": 1, "n_positive": 1}}
    assert "ds007522" not in out                                   # no informative subject


def test_reading_study_spread():
    lower = "lower with larger scale"
    assert v2.q5_reading_v2(0.01, lower, OK_SIGN, 3) == v2.REPLICATED
    assert v2.q5_reading_v2(0.01, lower, OK_SIGN, 2) == v2.NOT_ACROSS
    assert v2.q5_reading_v2(0.01, lower, OK_SIGN, 1) == v2.NOT_ACROSS
    assert v2.NOT_ACROSS == "not replicated across studies (negative subjects from fewer than 3 studies)"
    # the study condition only matters when both tests hold
    assert v2.q5_reading_v2(0.2, lower, OK_SIGN, 1) == "not replicated"
    assert v2.q5_reading_v2(0.01, "higher with larger scale", OK_SIGN, 5) == "not replicated"
    bad = {"n_nonzero": 10, "n_negative": 6, "n_positive": 4, "p_two_sided": 0.75}
    assert v2.q5_reading_v2(0.01, lower, bad, 5) == "not replicated"
    few = {"n_nonzero": 5, "n_negative": 5, "n_positive": 0, "p_two_sided": 0.0625}
    assert v2.q5_reading_v2(0.001, lower, few, 5) == "not replicated (too few informative subjects)"


def test_other_subcommands_delegate_to_frozen_v1():
    assert v2.v1.__file__.endswith("b31_posthoc_q5_v1.py")
    with pytest.raises(SystemExit):
        v2.main(["extract", "--cohort", "new"])                  # v1 guard: refuses without the flag
    assert v2.FREEZE_TAG == "b31-posthoc-q5-freeze-v2" and v2.v1.FREEZE_TAG == "b31-posthoc-q5-freeze-v1"
