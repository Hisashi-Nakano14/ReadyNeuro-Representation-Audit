#!/usr/bin/env python
"""Post hoc addendum to the frozen decodability pilot: exact McNemar on the committed OOF predictions.

Added AFTER the primary results were seen (instruction v2, A2). No refitting: only counts the committed
artifacts/b31_probe_oof_predictions_v1.csv. Stops if b - c != 5 for the primary representation.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
OOF = ART / "b31_probe_oof_predictions_v1.csv"
CKPT_A, CKPT_B = "readyneuro-747h/seed42", "readyneuro-22373h/seed42"


def exact_mcnemar(b: int, c: int) -> float:
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, k) for k in range(max(b, c), n + 1)) * 0.5 ** n
    return min(1.0, 2 * tail)


def main() -> int:
    rows = list(csv.DictReader(open(OOF)))
    reps = sorted({r["representation"] for r in rows})
    out = {"label": "POST HOC description added after the primary results were seen",
           "oof_file": OOF.name, "oof_sha256": hashlib.sha256(OOF.read_bytes()).hexdigest(), "results": {}}
    for rep in reps:
        correct = {}
        for r in rows:
            if r["representation"] == rep:
                correct[(r["checkpoint"], r["study"], r["subject"])] = r["correct"] == "1"
        subjects = sorted({(s, sub) for (_, s, sub) in correct})
        a = [correct[(CKPT_A, s, sub)] for s, sub in subjects]
        bb = [correct[(CKPT_B, s, sub)] for s, sub in subjects]
        b = sum(x and not y for x, y in zip(a, bb))
        c = sum(y and not x for x, y in zip(a, bb))
        out["results"][rep] = {"analysis": "primary" if rep == "mean1024_K18" else "prespecified_sensitivity",
                               "n_subjects": len(subjects), "correct_747h": sum(a), "correct_22373h": sum(bb),
                               "b_747h_right_22373h_wrong": b, "c_747h_wrong_22373h_right": c,
                               "both_right": sum(x and y for x, y in zip(a, bb)),
                               "both_wrong": sum((not x) and (not y) for x, y in zip(a, bb)),
                               "exact_mcnemar_two_sided_p": exact_mcnemar(b, c)}
    prim = out["results"]["mean1024_K18"]
    if prim["b_747h_right_22373h_wrong"] - prim["c_747h_wrong_22373h_right"] != 5 or \
            prim["correct_747h"] - prim["correct_22373h"] != 5:
        print("STOP: b - c != 5 for the primary representation", prim)
        return 1
    (ART / "b31_probe_results_addendum_v1.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out["results"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
