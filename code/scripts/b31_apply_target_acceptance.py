#!/usr/bin/env python
"""Apply artifacts/b31_downstream_target_acceptance_criteria_v1.yaml mechanically to the audit table.

Metadata only. Writes artifacts/b31_downstream_target_acceptance_result_v1.json.
"""

from __future__ import annotations

import csv
import hashlib
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
CRIT = ART / "b31_downstream_target_acceptance_criteria_v1.yaml"
TABLE = ART / "b31_downstream_target_feasibility_v1.csv"
OUT = ART / "b31_downstream_target_acceptance_result_v1.json"


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def sd(values, ddof):
    return statistics.stdev(values) if ddof == 1 else statistics.pstdev(values)


def evaluate(rows, crit, target, ddof):
    c = crit["common"]
    col = crit["input"]["sex_value_column" if target == "sex" else "age_value_column"]
    by = defaultdict(list)
    for r in rows:
        by[r["study"]].append(r[col])
    n_missing = sum(v == "" for v in (r[col] for r in rows))
    per_study = {}
    for study, vals in sorted(by.items()):
        present = [v for v in vals if v != ""]
        miss_rate = 1 - len(present) / len(vals)
        cond = {"nonmissing_ge_min": len(present) >= c["eligible_study_min_nonmissing"],
                "study_missing_rate_le_max": miss_rate <= c["eligible_study_missing_rate_max"] + 1e-12}
        info = {"n": len(vals), "nonmissing": len(present), "missing_rate": round(miss_rate, 4)}
        if target == "sex":
            counts = Counter(present)
            info["class_counts"] = dict(counts)
            cond["both_classes"] = counts.get("M", 0) > 0 and counts.get("F", 0) > 0
            cond["each_class_ge_min"] = min(counts.get("M", 0), counts.get("F", 0)) >= crit["sex"]["per_eligible_study"]["min_subjects_per_class"]
        else:
            ages = [float(v) for v in present]
            s = sd(ages, ddof) if len(ages) >= 2 else None
            info["age_sd"] = None if s is None else round(s, 4)
            cond["sd_ge_min"] = s is not None and s >= crit["age"]["per_eligible_study"]["min_sd_years"]
        info["conditions"] = cond
        info["eligible"] = all(cond.values())
        per_study[study] = info
    eligible = [s for s, i in per_study.items() if i["eligible"]]
    overall = {"overall_missing": n_missing, "overall_missing_rate": round(n_missing / len(rows), 4),
               "eligible_studies": len(eligible), "eligible_subjects": sum(per_study[s]["nonmissing"] for s in eligible)}
    checks = {"overall_missing_rate_le_max": overall["overall_missing_rate"] <= c["overall_missing_rate_max"] + 1e-12,
              "eligible_studies_ge_min": overall["eligible_studies"] >= c["eligible_studies_min"],
              "eligible_subjects_ge_min": overall["eligible_subjects"] >= c["eligible_subjects_min"]}
    return {"result": "PASS" if all(checks.values()) else "FAIL", "checks": checks, "overall": overall,
            "eligible_study_ids": eligible, "per_study": per_study}


def main() -> int:
    crit = yaml.safe_load(CRIT.read_text())
    rows = [r for r in csv.DictReader(open(TABLE)) if r["in_primary_cohort"] == "yes"]
    assert len(rows) == 105 and len({r["study"] for r in rows}) == 21
    ddof = crit["age"]["per_eligible_study"]["sd_ddof"]
    sex = evaluate(rows, crit, "sex", ddof)
    age = evaluate(rows, crit, "age", ddof)
    rule = crit["selection_rule"]
    decision = (rule["sex_pass_and_age_pass"] if sex["result"] == age["result"] == "PASS" else
                rule["sex_pass_only"] if sex["result"] == "PASS" else
                rule["age_pass_only"] if age["result"] == "PASS" else rule["both_fail"])
    # Disclosure only: would the open choice (ddof) or the leading-zero ID match have changed anything?
    age_ddof0 = evaluate(rows, crit, "age", 0)
    rows_strict = [dict(r) for r in rows]
    for r in rows_strict:
        if r["participants_id_match"].startswith("numeric") and r["sex_field"].startswith("participants"):
            r["sex_normalised"] = ""
        if r["participants_id_match"].startswith("numeric") and r["age_field"].startswith("participants"):
            r["age_years_continuous"] = ""
    sens = {"age_with_ddof0": {"result": age_ddof0["result"], "eligible_studies": age_ddof0["overall"]["eligible_studies"],
                               "studies_whose_eligibility_differs": sorted(
                                   s for s in age["per_study"] if age["per_study"][s]["eligible"] != age_ddof0["per_study"][s]["eligible"])},
            "without_leading_zero_id_matches": {"sex": evaluate(rows_strict, crit, "sex", ddof)["result"],
                                                "age": evaluate(rows_strict, crit, "age", ddof)["result"]}}
    payload = {"criteria_sha256": sha256(CRIT), "table_sha256": sha256(TABLE),
               "provenance": "criteria written after the audit values had been computed and reported; thresholds verbatim",
               "sex": sex, "age": age, "decision": decision, "disclosure_sensitivity": sens}
    OUT.write_text(json.dumps(payload, indent=1))
    for t, res in (("sex", sex), ("age", age)):
        print(t, res["result"], res["checks"], res["overall"], "eligible:", res["eligible_study_ids"])
    print("decision:", decision)
    print("sensitivity:", json.dumps(sens))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
