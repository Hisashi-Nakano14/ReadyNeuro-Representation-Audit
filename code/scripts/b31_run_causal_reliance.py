#!/usr/bin/env python
"""Production skeleton for b31 causal-reliance v1 (fixed-head, LEACE). USER-STARTED ONLY.

Refuses to run (a) without --i-am-the-user-starting-a-long-job, (b) while the sex-balanced cohort decision
is NO-GO, (c) unless a frozen cohort fold file exists. Spec: artifacts/b31_causal_reliance_config_v1.yaml.
Run with the probe venv python (scikit-learn); embeddings are read from the frozen extraction outputs.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
GUARD = "--i-am-the-user-starting-a-long-job"
OUT = Path("/data1/test/readyneuro/causal/b31_v1")
CHECKPOINTS = ["readyneuro-747h/seed42", "readyneuro-22373h/seed42"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--folds", help="frozen cohort fold CSV (study, subject, sex, rank, fold)")
    parser.add_argument("--embeddings", help="[n, 1024] subject representations per checkpoint (npz with keys)")
    parser.add_argument(GUARD, dest="guard", action="store_true")
    args = parser.parse_args(argv)
    if not args.guard:
        sys.exit(f"refusing to run: production job; the user starts it with {GUARD}")
    decision = json.loads((ART / "b31_causal_sex_cohort_feasibility_v1.json").read_text())["decision"]
    if decision.endswith("NO-GO"):
        sys.exit(f"refusing to run: {decision}")
    if not args.folds or not Path(args.folds).exists():
        sys.exit("refusing to run: no frozen cohort fold file")

    import b31_causal_lib as cl

    rows = list(csv.DictReader(open(args.folds)))
    studies = [r["study"] for r in rows]
    sexes = [r["sex"] for r in rows]
    folds = [int(r["fold"]) for r in rows]
    data = np.load(args.embeddings)
    OUT.mkdir(parents=True, exist_ok=True)
    for ckpt in CHECKPOINTS:
        target = OUT / ckpt.replace("/", "_")
        if (target / "done.json").exists():
            continue
        target.mkdir(parents=True, exist_ok=True)
        Z = data[ckpt]
        per_fold = []
        for f in sorted(set(folds)):
            path = target / f"fold{f}.npz"
            if not path.exists():
                res = cl.fold_pipeline(Z, sexes, studies, sexes, folds, f, n_controls=100)
                np.savez(path, **{k: np.asarray(v) for k, v in res.items() if v is not None})
            per_fold.append(dict(np.load(path, allow_pickle=True)))
        # gates, estimands, completeness, QC, bootstrap: assembled from per-fold files per the config
        (target / "done.json").write_text(json.dumps({"checkpoint": ckpt, "folds": len(per_fold)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
