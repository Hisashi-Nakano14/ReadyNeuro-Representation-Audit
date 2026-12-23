#!/usr/bin/env python
"""D1 v2: metadata acquisition signatures (no classifier), with JSON-safe output.

Fixes the post-freeze failure of `b31_run_posthoc_baselines.py d1` (TypeError: tuple keys in `missing_pattern`).
The aggregation is unchanged: the metadata collection is the frozen runner's cmd_d1 logic line for line, and the
signatures are computed by the FROZEN `b31_baseline_lib.acquisition_signatures` (not modified). Only the
`missing_pattern` keys are converted from tuples of booleans to strings, e.g.
  (False, False, True, False) -> "RepetitionTime=present|Manufacturer=present|ManufacturersModelName=missing|MagneticFieldStrength=present"
Used by D1 only; D2, D3, D4 and J1-J5 do not import this file.

  .venv/bin/python scripts/b31_baseline_d1_v2.py      # requires tag b31-posthoc-baseline-freeze-v2
"""

from __future__ import annotations

import csv
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
FIELDS = ["RepetitionTime", "Manufacturer", "ManufacturersModelName", "MagneticFieldStrength"]
OUT = ART / "b31_baseline_d1_v2.json"
TAG = "b31-posthoc-baseline-freeze-v2"


def pattern_key(pattern) -> str:
    return "|".join(f"{f}={'missing' if miss else 'present'}" for f, miss in zip(FIELDS, pattern))


def jsonable_d1(out: dict) -> dict:
    """Convert the frozen function's tuple-keyed missing_pattern into string keys; nothing else changes."""
    fixed = dict(out)
    fixed["missing_pattern"] = {pattern_key(k): v for k, v in out["missing_pattern"].items()}
    fixed["missing_pattern_key_format"] = "field=missing|present joined by '|' in the order " + ",".join(FIELDS)
    return fixed


def collect_meta() -> tuple[dict, dict]:
    """Identical to the frozen runner's cmd_d1 metadata collection."""
    spec = importlib.util.spec_from_file_location("tca", REPO / "scripts/b31_task_control_audit.py")
    tca = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tca)
    cache = Path("/data1/test/readyneuro/sources/openneuro_sidecars")
    runs = [r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"]
    meta = {}
    for r in runs:
        sc, _ = tca.resolve_sidecar(cache, tca.sidecar_keys(r["source_uri"], r["task_label"]), False)
        sc = sc or {}
        meta.setdefault(r["study"], []).append({"RepetitionTime": r["original_tr_s"] or None,
                                                "Manufacturer": sc.get("Manufacturer"),
                                                "ManufacturersModelName": sc.get("ManufacturersModelName"),
                                                "MagneticFieldStrength": sc.get("MagneticFieldStrength")})
    return {s: v[0] for s, v in meta.items()}, meta


def run_d1() -> dict:
    import b31_baseline_lib as bl

    study_meta, meta = collect_meta()
    out = bl.acquisition_signatures(study_meta) | {"within_study_variation": {
        s: len({json.dumps(x, sort_keys=True) for x in v}) for s, v in meta.items()}}
    return jsonable_d1(out)


def main() -> int:
    tag = subprocess.run(["git", "-C", str(REPO), "tag", "-l", TAG], capture_output=True, text=True).stdout.strip()
    if tag != TAG:
        sys.exit(f"refusing: tag {TAG} does not exist")
    if OUT.exists():
        sys.exit(f"{OUT} exists; D1 is run once")
    out = run_d1()
    text = json.dumps(out, indent=1)
    assert json.loads(text) == out
    OUT.write_text(text)
    print(json.dumps({k: out[k] for k in ("n_unique_signature_studies", "max_studies_sharing_signature",
                                          "per_field_unique_count", "missing_pattern")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
