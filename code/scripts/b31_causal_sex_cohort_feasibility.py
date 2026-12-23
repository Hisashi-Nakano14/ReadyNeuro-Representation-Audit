#!/usr/bin/env python
"""F: metadata-only feasibility of a sex-balanced causal cohort (instruction v2, section F).

Candidates: b31 held-out subjects of the 21 primary resting-state studies with
  1. b31 holdout, 2. >= 1 listed plain-rest run (task-control rule), 3. binary sex (M/F) in metadata,
  4. no known training-person overlap (C2 scan), 5. not ds005405. Other flags are kept, never excluded.
Ranking (all tiers): sha256("<study_id>|<subject_id>|<sex>|b31-causal-sex-v1") ascending, sex in {F, M}.
Tiers are evaluated mechanically A+ -> A -> B -> NO-GO; no condition is relaxed afterwards.
No raw download, no model output.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import importlib.util
import json
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
MANIFEST = Path("/data1/test/readyneuro/sources/ReadyNeuro/manifests/openneuro_rebuild_manifest.jsonl.gz")
SALT = "b31-causal-sex-v1"
TIERS = [("A+", 10, 12, 5), ("A", 5, 8, 5), ("B", 4, 10, 4)]  # (name, per-sex quota, min studies, n folds)

_spec = importlib.util.spec_from_file_location("tca", REPO / "scripts/b31_task_control_audit.py")
tca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tca)


def main() -> int:
    runs = list(csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")))
    studies = sorted({r["study"] for r in runs if r["cohort"] == "primary"})
    with gzip.open(MANIFEST, "rt") as handle:
        handle.readline()
        b31 = [r for r in map(json.loads, handle) if r["batch"] == "b31" and r["accession"] in studies]
    sex = {(r["study"], r["subject"]): r["sex_normalised"]
           for r in csv.DictReader(open(ART / "b31_downstream_target_feasibility_v1.csv"))}
    overlap = {(r["study"], r["subject"]): r for r in csv.DictReader(open(ART / "b31_person_overlap_scan_v1.csv"))}
    rows = []
    for rec in sorted(b31, key=lambda r: (r["accession"], r["subject_dir"])):
        key = (rec["accession"], rec["subject_dir"])
        plain = any(tca.rest_class(tca.bids_task(run["uri"])) == "rest_plain" for run in rec["runs"])
        s = sex.get(key, "")
        ov = overlap[key]
        reasons = []
        if rec["accession"] == "ds005405":
            reasons.append("ds005405 excluded")
        if not plain:
            reasons.append("no plain-rest run listed")
        if s not in ("F", "M"):
            reasons.append("sex not binary/unknown")
        if ov["status"] == "known_overlap_training":
            reasons.append("known training-person overlap")
        rank_key = f"{rec['accession']}|{rec['subject_dir']}|{s}|{SALT}" if s in ("F", "M") else ""
        rows.append({"study": rec["accession"], "subject": rec["subject_dir"], "shard": rec["shard"],
                     "sex": s or "unknown", "plain_rest_listed": "yes" if plain else "no",
                     "person_overlap_status": ov["status"], "flags": ov["flags"],
                     "candidate": "yes" if not reasons else "no", "exclusion_reasons": ";".join(reasons),
                     "rank_hash_input": rank_key,
                     "rank_sha256": hashlib.sha256(rank_key.encode()).hexdigest() if rank_key else "",
                     "manifest_bytes": rec["bytes"]})
    by = defaultdict(lambda: {"F": [], "M": []})
    for r in rows:
        if r["candidate"] == "yes":
            by[r["study"]][r["sex"]].append(r)
    for st in by.values():
        for v in st.values():
            v.sort(key=lambda r: r["rank_sha256"])

    tier_table, adopted = [], None
    for name, quota, min_studies, n_folds in TIERS:
        eligible = sorted(s for s in studies if len(by[s]["F"]) >= quota and len(by[s]["M"]) >= quota)
        tier_table.append({"tier": name, "per_sex_quota": quota, "eligible_studies": len(eligible),
                           "required_studies": min_studies, "subjects_if_adopted": len(eligible) * 2 * quota,
                           "eligible_study_ids": eligible, "meets_rule": len(eligible) >= min_studies})
        if len(eligible) >= min_studies:
            adopted = (name, quota, n_folds, eligible)
            break
    decision = "NO-GO" if adopted is None else adopted[0]
    for r in rows:
        r["selected_tier"] = ""
        r["fold"] = ""
    fold_rows = []
    if adopted:
        name, quota, n_folds, eligible = adopted
        for s in eligible:
            for sx in ("F", "M"):
                for rank, r in enumerate(by[s][sx][:quota]):
                    r["selected_tier"] = name
                    r["fold"] = rank % n_folds
                    fold_rows.append({"study": s, "subject": r["subject"], "sex": sx, "rank": rank,
                                      "fold": rank % n_folds})
    with open(ART / "b31_causal_sex_cohort_feasibility_v1.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    if fold_rows:
        with open(ART / f"b31_causal_sex_cohort_folds_{decision}_v1.csv", "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(fold_rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(fold_rows)
    excl = Counter(reason for r in rows for reason in r["exclusion_reasons"].split(";") if reason)
    per_study = {s: {"F": len(by[s]["F"]), "M": len(by[s]["M"]),
                     "b31_total": sum(r["study"] == s for r in rows)} for s in studies}
    summary = {"decision": f"SEX-BALANCED CAUSAL COHORT = {decision}", "tiers": tier_table,
               "candidates": sum(r["candidate"] == "yes" for r in rows), "b31_subjects": len(rows),
               "exclusions_by_reason": dict(excl), "candidates_per_study": per_study,
               "known_overlap_excluded": [(r["study"], r["subject"]) for r in rows
                                          if "known training-person overlap" in r["exclusion_reasons"]]}
    (ART / "b31_causal_sex_cohort_feasibility_v1.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
