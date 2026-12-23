#!/usr/bin/env python
"""Z1-2: per-study pretraining exposure for the 21 primary studies at every ReadyNeuro scale (metadata only).

Built from the EXISTING audits (not rebuilt): artifacts/b31_exposure_trajectories.csv (study x scale) and
artifacts/pretraining_membership_audit.csv (shard-level membership). Existing numbers are cross-checked and
any disagreement is reported, never corrected. No relation to decodability results is computed.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
SCALES = ["747h", "1520h", "2984h", "5919h", "11837h", "22373h"]


def main() -> int:
    studies = sorted({r["study"] for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"})
    traj = {(r["accession"], r["scale"]): r for r in csv.DictReader(open(ART / "b31_exposure_trajectories.csv"))}
    audit = list(csv.DictReader(open(ART / "pretraining_membership_audit.csv")))
    feas = {r["accession"]: r for r in csv.DictReader(open(ART / "b31_evaluation_feasibility.csv"))}
    overlap = [r for r in csv.DictReader(open(ART / "b31_person_overlap_scan_v1.csv")) if r["status"] == "known_overlap_training"]
    by_study = defaultdict(list)
    for r in audit:
        if r["accession"] in studies:
            by_study[r["accession"]].append(r)
    totals = {s: {"subjects": len({(r["accession"], r["subject_dir"]) for r in audit if r[f"train_{s}"] == "yes"}),
                  "hours": sum(float(r["byte_estimated_hours"]) for r in audit if r[f"train_{s}"] == "yes")} for s in SCALES}
    rows, mismatches, holdout_problems = [], [], []
    for st in studies:
        rs = by_study[st]
        b31_subjects = {r["subject_dir"] for r in rs if r["batch"] == "b31"}
        first = next((s for s in SCALES if any(r[f"train_{s}"] == "yes" for r in rs)), "never")
        for s in SCALES:
            train = [r for r in rs if r[f"train_{s}"] == "yes"]
            subj = {r["subject_dir"] for r in train}
            runs = sum(int(r["n_runs_listed"]) for r in train)
            hours = sum(float(r["byte_estimated_hours"]) for r in train)
            t = traj[(st, s)]
            for field, mine in (("train_unique_subjects", len(subj)), ("train_shards", len(train)), ("train_runs_listed", runs)):
                if int(t[field]) != mine:
                    mismatches.append({"study": st, "scale": s, "field": field, "existing": t[field], "recomputed": mine})
            if abs(float(t["train_byte_est_hours"]) - hours) > 1e-3:
                mismatches.append({"study": st, "scale": s, "field": "train_byte_est_hours", "existing": t["train_byte_est_hours"],
                                   "recomputed": round(hours, 3)})
            leak = sorted(b31_subjects & subj)
            if leak:
                holdout_problems.append({"study": st, "scale": s, "b31_subjects_in_training": leak})
            cp = []
            for o in overlap:
                if o["study"] != st:
                    continue
                for c in o["counterparts"].split(";"):
                    lab, batch = c.split("@")
                    in_train = any(r["subject_dir"] == lab and r[f"train_{s}"] == "yes" for r in rs)
                    cp.append(f"{o['subject']}->{lab}({batch}):{'in pretraining' if in_train else 'not in pretraining'}")
            rows.append({
                "study": st, "scale": s, "checkpoint_folder": f"readyneuro-{s}",
                "study_in_pretraining": "yes" if train else "no",
                "train_unique_subjects": len(subj), "train_shards": len(train), "train_runs_listed": runs,
                "train_byte_est_hours": round(hours, 3),
                "share_of_corpus_subjects": round(len(subj) / totals[s]["subjects"], 6),
                "share_of_corpus_byte_est_hours": round(hours / totals[s]["hours"], 6),
                "first_seen_scale": first,
                "EST_expected_clip_draws_of_study": t["EST_sampler_expected_clip_draws_of_study"],
                "EST_expected_draws_per_listed_shard": t["EST_sampler_expected_draws_per_listed_shard"],
                "b31_holdout_subjects": len(b31_subjects),
                "b31_subjects_found_in_pretraining_by_id": len(leak),
                "known_person_counterparts": ";".join(cp),
                "pilot_checkpoint": "yes" if s in ("747h", "22373h") else "no",
                "notes": ("hours = manifest bytes/183000/3600 (byte estimate, +-25% vs sidecar); EST_* assume the current "
                          "loader (uniform shard resampling, 200k x 128 clips); the paper's training code version is not verified"),
            })
    with open(ART / "b31_study_exposure_by_checkpoint_v1.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    checks = json.loads((ART / "pretraining_membership_checks.json").read_text())
    nested = [c for c in checks["checks"] if c[0].startswith("nested")]
    summary = {"studies": len(studies),
               "in_pretraining_747h": sum(1 for r in rows if r["scale"] == "747h" and r["study_in_pretraining"] == "yes"),
               "in_pretraining_22373h": sum(1 for r in rows if r["scale"] == "22373h" and r["study_in_pretraining"] == "yes"),
               "first_seen_distribution": {s: sum(1 for st in studies if next(r for r in rows if r["study"] == st)["first_seen_scale"] == s)
                                           for s in SCALES + ["never"]},
               "nested_checks_from_existing_audit": [(n, ok) for n, ok, *_ in nested],
               "holdout_problems": holdout_problems, "mismatches_vs_existing_audit": mismatches,
               "known_person_counterparts": sorted({r["known_person_counterparts"] for r in rows if r["known_person_counterparts"]}),
               "corpus_totals": totals}
    (ART / "b31_study_exposure_by_checkpoint_v1.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({k: v for k, v in summary.items() if k != "corpus_totals"}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
