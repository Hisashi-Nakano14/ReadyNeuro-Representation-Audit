#!/usr/bin/env python3
"""EXT2 feasibility v1, T8-1: the smallest p the frozen ext1 H3 test could reach.

Uses only the study-level Manufacturer assignment (ext1_results_v1.json H3.targets) and the frozen permutation
generator (b31_posthoc_set3_v1.u4_study_perms, N_PERM 1000, SEED_H3 41004) with the frozen one-sided perm_p rule.
No feature, embedding or subject label is read. Output: artifacts/ext2_feasibility/ext1_h3_min_p_v1.json
"""
import itertools
import json
import sys
from math import comb
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_posthoc_set3_v1 as s3  # noqa: E402  (frozen)

res = json.loads((REPO / "artifacts/ext1_results/ext1_results_v1.json").read_text())
targets = res["H3"]["targets"]
tstud = sorted(targets)
lab = np.array([targets[s] for s in tstud], dtype=object)
perms = s3.u4_study_perms(len(tstud), 1000, 41004)
k = sum(bool(np.all(lab[p] == lab)) for p in perms)
counts = {c: int(sum(lab == c)) for c in sorted(set(lab))}
n_assign = len(set(itertools.permutations(lab)))
out = {"targets": targets, "class_counts": counts, "distinct_assignments": n_assign,
       "distinct_assignments_formula": f"{len(lab)}!/({'!*'.join(str(v) for v in counts.values())}!) = {comb(len(lab), min(counts.values()))}",
       "exact_min_p": 1 / n_assign, "exact_second_p": 2 / n_assign,
       "realized_perms_identical_to_observed": k, "realized_min_p": s3.perm_p(1.0, [1.0] * k + [0.0] * (1000 - k)),
       "rule": "one-sided: p = (1 + #{null >= observed - 1e-12}) / (1 + 1000) (b31_posthoc_set3_v1.perm_p)",
       "observed_p_range_21_feature_sets": [min(v["p_permutation"] for v in res["H3"]["per_feature_set"].values()),
                                            max(v["p_permutation"] for v in res["H3"]["per_feature_set"].values())]}
out_path = REPO / "artifacts/ext2_feasibility/ext1_h3_min_p_v1.json"
out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
