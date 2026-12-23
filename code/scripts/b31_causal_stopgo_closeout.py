#!/usr/bin/env python
"""G1: mechanical application of the 2026-11-27 stop/go rules to existing artifacts (no new simulation).

Inputs: b31_causal_sex_cohort_feasibility_v1.json, b31_checkpoint_inventory_v1.csv, and the raw per-replicate
simulation output behind b31_causal_design_simulation_v1.csv (results.jsonl; final verdict labels per replicate).
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
SIM = Path("/data1/test/readyneuro/simulation/b31_causal_design_sim_v1/results.jsonl")
FP_MAX, DET_MIN, ELIGIBLE_MIN = 0.10, 0.80, 10


def main() -> int:
    cohort = json.loads((ART / "b31_causal_sex_cohort_feasibility_v1.json").read_text())
    inv = [r for r in csv.DictReader(open(ART / "b31_checkpoint_inventory_v1.csv")) if r["family"] == "readyneuro scaling series"]
    seeds = Counter(r["pretraining_hours"] for r in inv)
    scales = sorted(seeds, key=int)
    scale_gate = len(scales) >= 4 and seeds[scales[0]] >= 3 and seeds[scales[-1]] >= 3
    rows = [json.loads(l) for l in SIM.read_text().splitlines()]
    groups = defaultdict(list)
    for r in rows:
        groups[(r["config"], r["a"], r["acc"], r["rho"])].append(r)
    table = []
    for key, rs in sorted(groups.items()):
        fp = [r for r in rs if r["floor_pass"]]
        eligible = len(fp) >= ELIGIBLE_MIN
        mat = sum(r["verdict"].startswith("material") for r in fp)
        cd = sum(r["verdict"].startswith("control-dependent") for r in fp)
        table.append({"config": key[0], "a": key[1], "ideal_accuracy": key[2], "rho": key[3], "replicates": len(rs),
                      "floor_pass_n": len(fp), "eligible": eligible,
                      "material_final_n": mat, "material_final_rate": round(mat / len(fp), 4) if fp else None,
                      "control_dependent_n": cd, "control_dependent_rate": round(cd / len(fp), 4) if fp else None,
                      "denominator": "floor-passing replicates (final N-rule label; control-dependent not counted)"})
    rho0 = [t for t in table if t["rho"] == 0.0 and t["eligible"]]
    rho1 = [t for t in table if t["rho"] == 1.0 and t["eligible"]]
    fp_gate = "NOT EVALUABLE" if not rho0 else ("PASS" if all(t["material_final_rate"] <= FP_MAX for t in rho0) else "FAIL")
    det_gate = "NOT EVALUABLE" if not rho1 else ("PASS" if all(t["material_final_rate"] >= DET_MIN for t in rho1) else "FAIL")
    production = ("NO-GO" if cohort["decision"].endswith("NO-GO") or fp_gate != "PASS" or det_gate != "PASS" else "GO")
    out = {
        "label": "Causal arm: NO-GO_THIS_DESIGN",
        "rules_provenance": "fixed by the user on 2026-11-27 outside the repository, before opening the CC report; "
                            "this artifact is the first in-repository record of the rules",
        "rules": {"false_positive_gate": "rho=0: material > 10% -> v3 redesign, production NO-GO",
                  "detection_gate": "rho=1: material < 80% -> underpowered, production NO-GO",
                  "scale_claim_gate": ">= 4 scales and >= 3 seeds at both end scales -> scale claims allowed; else "
                                      "'comparison among public checkpoints' only",
                  "eligibility": "only scenarios with >= 10 floor-passing replicates; any eligible scenario outside the "
                                 "criterion fails the gate; no eligible scenario -> not evaluable -> NO-GO",
                  "material_definition": "final N-rule label; control-dependent not counted",
                  "cohort_floor_completeness": "design-document criteria unchanged"},
        "cohort": {"decision": cohort["decision"], "tiers": [{k: t[k] for k in ("tier", "eligible_studies", "required_studies",
                                                                                 "meets_rule")} for t in cohort["tiers"]]},
        "scale_claim_gate": {"scales": [int(s) for s in scales], "seeds_per_scale": {s: seeds[s] for s in scales},
                             "result": "PASS" if scale_gate else "NOT MET -> comparison among public checkpoints only"},
        "simulation_table": table,
        "false_positive_gate": {"eligible_scenarios": len(rho0), "result": fp_gate},
        "detection_gate": {"eligible_scenarios": len(rho1), "result": det_gate},
        "floor_gate_real_data": "not applicable (never run on real data)",
        "completeness_gate_real_data": "not applicable (never run on real data)",
        "production_decision": production,
        "inputs_sha256": {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in
                          [str(ART / "b31_causal_sex_cohort_feasibility_v1.json"), str(ART / "b31_checkpoint_inventory_v1.csv"),
                           str(ART / "b31_causal_design_simulation_v1.csv"), str(SIM)]},
    }
    (ART / "b31_causal_stopgo_closeout_v1.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("scale_claim_gate", "false_positive_gate", "detection_gate", "production_decision")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
