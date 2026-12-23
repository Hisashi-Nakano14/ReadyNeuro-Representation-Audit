#!/usr/bin/env python
"""C2: metadata-only scan for one person registered under several subject IDs (21 primary studies).

Uses subject labels of all batches (ReadyNeuro manifest), session paths, participants.tsv and the
README / dataset_description texts. No model output. Outputs:
  artifacts/b31_person_overlap_scan_v1.csv                (one row per b31 subject of the 21 studies)
  artifacts/b31_known_person_overlap_replacements_v1.csv  (C: replacement candidates for the primary cohort)

Status rules (documented evidence only):
  known_overlap_training  the same person, by a rule stated in the study's own documentation, also
                          appears under another label in a training batch (b0-b30)
  known_overlap_b31_only  same, but every counterpart is also in b31
  none_known              no documented same-person correspondence found
Flags (never exclusion on their own): related individuals (twins/siblings), cross-dataset overlap
that the metadata mentions but cannot resolve, label collisions that documentation says are distinct.
"""

from __future__ import annotations

import csv
import gzip
import json
import re
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
SRC = Path("/data1/test/readyneuro/sources/openneuro_sidecars")
MANIFEST = Path("/data1/test/readyneuro/sources/ReadyNeuro/manifests/openneuro_rebuild_manifest.jsonl.gz")

# Rules taken from each study's README (quoted evidence kept in the output).
DOCUMENTED_RULES = {
    "ds005713": {
        "rule": "patients sub-NNN (3 digits), healthy volunteers sub-NN (2 digits), patient follow-up sub-NNNfu; "
                "sub-NNN and sub-NNNfu are the same patient; 2-digit and 3-digit labels are different people",
        "evidence": "README: 'MRI data were collected for 119 patients with PTN, organized in folders labeled sub-000, "
                    "and 53 healthy volunteers in folders labeled sub-00. Furthermore, follow-up MRI data are "
                    "available for 64 patients, stored in folders labeled sub-000fu.'",
    },
}
STUDY_FLAGS = {
    "ds004169": "related individuals: twins/siblings (participants.tsv family_id); QTAB adolescent cohort mentioned "
                "in README, cross-dataset person correspondence not resolvable from metadata",
    "ds000221": "README mentions 'overlapping LEMON participants' (LEMON and N&C protocols stored as ses-01/ses-02 of "
                "the same label); cross-dataset correspondence to any other accession not resolvable",
    "ds002785": "same collection as ds002790 / ds003097 (AOMIC); person correspondence across accessions not documented",
    "ds002790": "same collection as ds002785 / ds003097 (AOMIC); person correspondence across accessions not documented",
}


def main() -> int:
    with gzip.open(MANIFEST, "rt") as handle:
        handle.readline()
        manifest = [json.loads(line) for line in handle]
    runs = list(csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")))
    primary = {r["shard"] for r in runs if r["cohort"] == "primary"}
    studies = sorted({r["study"] for r in runs if r["cohort"] == "primary"})
    labels = defaultdict(dict)
    for r in manifest:
        if r["accession"] in studies:
            labels[r["accession"]][r["subject_dir"]] = r["batch"]

    # family_id for ds004169
    fam = {}
    ptsv = SRC / "_participants_21" / "ds004169_participants.tsv"
    if ptsv.exists():
        for row in csv.DictReader(open(ptsv, encoding="utf-8-sig"), delimiter="\t"):
            fam[row["participant_id"]] = row.get("family_id")
    fam_members = defaultdict(list)
    for pid, f in fam.items():
        if f not in (None, "", "n/a"):
            fam_members[f].append(pid)

    rows = []
    for study in studies:
        for subj, batch in sorted(labels[study].items()):
            if batch != "b31":
                continue
            counterparts, status, evidence, flags = [], "none_known", "", []
            if study == "ds005713":
                lab = subj.removeprefix("sub-")
                m = re.fullmatch(r"(\d{3})(fu)?", lab)
                if m:
                    other = f"sub-{m.group(1)}" if m.group(2) else f"sub-{m.group(1)}fu"
                    if other in labels[study]:
                        counterparts.append((other, labels[study][other]))
                elif re.fullmatch(r"\d{2}", lab):
                    same_digits = [l for l in labels[study] if l != subj and re.sub(r"\D", "", l).lstrip("0")
                                   == lab.lstrip("0")]
                    if same_digits:
                        flags.append(f"label collision with {same_digits} documented as different people "
                                     "(2-digit volunteer vs 3-digit patient)")
                if counterparts:
                    status = ("known_overlap_training" if any(b != "b31" for _, b in counterparts)
                              else "known_overlap_b31_only")
                    evidence = DOCUMENTED_RULES[study]["evidence"]
            if study == "ds004169" and subj in fam and fam[subj] not in (None, "", "n/a"):
                rel = [p for p in fam_members[fam[subj]] if p != subj and p in labels[study]]
                rel_train = [p for p in rel if labels[study][p] != "b31"]
                if rel:
                    flags.append(f"related individuals in corpus (family_id {fam[subj]}): {len(rel)} "
                                 f"({len(rel_train)} in training batches) - not the same person")
            if study in STUDY_FLAGS:
                flags.append(STUDY_FLAGS[study])
            rows.append({"study": study, "subject": subj, "shard": f"{study}__{subj.removeprefix('sub-')}",
                         "in_primary_cohort": "yes" if f"{study}__{subj.removeprefix('sub-')}" in primary else "no",
                         "status": status,
                         "counterparts": ";".join(f"{c}@{b}" for c, b in counterparts),
                         "documented_rule": DOCUMENTED_RULES.get(study, {}).get("rule", ""),
                         "evidence": evidence, "flags": " | ".join(flags)})
    with open(ART / "b31_person_overlap_scan_v1.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    # ---- C: replacement candidates for the primary cohort from the frozen ranking ----
    ranking = [r for r in csv.DictReader(open(ART / "b31_primary_v1_subject_ranking.csv"))
               if r["eligible_listed_plain_rest"] == "yes"]
    status_of = {(r["study"], r["subject"]): r["status"] for r in rows}
    rep_rows = []
    for r in rows:
        if r["in_primary_cohort"] == "yes" and r["status"] == "known_overlap_training":
            study = r["study"]
            ranked = sorted((x for x in ranking if x["study_id"] == study), key=lambda x: int(x["rank_within_study"]))
            current = {x["subject"] for x in runs if x["cohort"] == "primary" and x["study"] == study}
            nxt = [x for x in ranked if x["subject_id"] not in current
                   and status_of.get((study, x["subject_id"])) != "known_overlap_training"]
            rep_rows.append({"study": study, "subject_with_known_overlap": r["subject"],
                             "counterpart": r["counterparts"],
                             "eligible_ranked_subjects_in_study": len(ranked),
                             "replacement": nxt[0]["subject_id"] if nxt else "NONE AVAILABLE",
                             "replacement_rank": nxt[0]["rank_within_study"] if nxt else "",
                             "note": "" if nxt else "every eligible b31 subject of this study is already in the primary "
                                                    "cohort; study cannot be kept at 5 known-person-disjoint subjects"})
    with open(ART / "b31_known_person_overlap_replacements_v1.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rep_rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rep_rows)
    from collections import Counter
    print(Counter(r["status"] for r in rows), Counter(r["status"] for r in rows if r["in_primary_cohort"] == "yes"))
    print([(r["study"], r["subject"], r["counterparts"]) for r in rows if r["status"] != "none_known"])
    print([ (r["subject"], r["flags"][:120]) for r in rows if r["study"] in ("ds005713", "ds004169") and r["flags"]][:12])
    print(rep_rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
