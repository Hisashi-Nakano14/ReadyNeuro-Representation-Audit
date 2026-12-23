#!/usr/bin/env python
"""Q4 supplement (EXPLORATORY; CC_instruction_b31_posthoc_q1_run_q5_prep_v1.md, section B): subject-level sign test.

The Q4 permutation test treats the 6 scales as exchangeable within a subject; nested checkpoints make that doubtful.
This supplement does not rely on exchangeability. It is NOT used for any decision: the Q4 result and
"SCALE-TREND FOLLOW-UP = ELIGIBLE" are unchanged.

d_i = mean of c_is over the 3 larger scales (5919, 11837, 22373 h) - mean over the 3 smaller (747, 1520, 2984 h),
c_is = mean correctness over the seeds of scale s (as in Q4), computed in exact rational arithmetic so that d_i = 0 is
exact. Only subjects with d_i != 0 are counted; exact two-sided binomial sign test with probability 0.5.

  /data1/test/venvs/b31-probe/bin/python scripts/b31_posthoc_q4_supplement_v1.py
Writes artifacts/b31_posthoc_q4_supplement_v1.json (refuses to overwrite). No GPU.
"""

from __future__ import annotations

import json
import sys
from fractions import Fraction
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
OUT = ART / "b31_posthoc_q4_supplement_v1.json"
SMALL = (747, 1520, 2984)
LARGE = (5919, 11837, 22373)


def scale_correctness(correct: dict, cfg: list[dict], keys) -> dict:
    """correct: {checkpoint: {key: bool}} -> {key: {scale: Fraction(mean correctness over that scale's seeds)}}."""
    scales = sorted({c["scale_hours"] for c in cfg})
    out = {}
    for k in keys:
        out[k] = {}
        for s in scales:
            ck = [c["id"] for c in cfg if c["scale_hours"] == s]
            out[k][s] = Fraction(sum(int(bool(correct[c][k])) for c in ck), len(ck))
    return out


def split_difference(c_by_scale: dict) -> Fraction:
    """d_i = mean(c over LARGE) - mean(c over SMALL), exact."""
    return sum(c_by_scale[s] for s in LARGE) / 3 - sum(c_by_scale[s] for s in SMALL) / 3


def sign_test(d: list) -> dict:
    """Exact two-sided binomial sign test (p = 0.5) over the non-zero d_i."""
    from scipy.stats import binomtest

    neg = sum(1 for x in d if x < 0)
    pos = sum(1 for x in d if x > 0)
    n = neg + pos
    p = float(binomtest(neg, n, 0.5, alternative="two-sided").pvalue) if n else 1.0
    return {"n_nonzero": n, "n_negative": neg, "n_positive": pos, "n_zero": len(d) - n, "p_two_sided": p}


def main() -> int:
    import b31_posthoc_set2_v1 as s2

    if OUT.exists():
        sys.exit(f"{OUT} exists; run once")
    oof = s2.load_primary_oof()
    keys, _, _ = s2.cohort()
    cfg = s2.plan13()
    correct = {c: {k: t == p for k, (t, p) in v.items()} for c, v in oof.items()}
    cs = scale_correctness(correct, cfg, keys)
    d = [split_difference(cs[k]) for k in keys]
    res = {"status": "exploratory supplement to Q4; not used for any decision (Q4 result and follow-up label unchanged)",
           "small_scales_h": list(SMALL), "large_scales_h": list(LARGE),
           "d_definition": "mean c_is over larger 3 scales - mean over smaller 3 scales (exact rational)",
           **sign_test(d),
           "test": "exact two-sided binomial sign test, probability 0.5, d_i != 0 only",
           "nonzero_subjects": [{"study": k[0], "subject": k[1], "d": str(x), "d_float": float(x)}
                                for k, x in zip(keys, d) if x != 0]}
    OUT.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: res[k] for k in ("n_nonzero", "n_negative", "n_positive", "p_two_sided")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
