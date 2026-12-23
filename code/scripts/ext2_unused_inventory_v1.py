#!/usr/bin/env python
"""EXT2 feasibility v1, T5-3: re-run the ext1 feasibility candidate extraction (scripts/ext1_unseen_feasibility_v1.py,
frozen at tag ext1-unseen-feasibility-v1, imported UNCHANGED) with today's catalog, then (T5-4/5-5) apply the EXT2
exclusions and write the inventory.

Only the cache directory and the output directory are re-pointed (module constants CACHE / LEDGER / ART); the criteria,
rules, regular expressions, STOP_BYTES (450 MB) and the fetch functions are the frozen ones. used_studies() is replaced
by an identical function that reads the same two files from their real locations (ART is re-pointed for the outputs).
Metadata only: GraphQL responses, anonymous S3 list responses, participants.tsv/.json, dataset_description.json,
JSON sidecars. No images.

  python scripts/ext2_unused_inventory_v1.py catalog|prescreen|listing|metadata|review|tabulate   (frozen stages)
  python scripts/ext2_unused_inventory_v1.py inventory     EXT2 exclusions -> artifacts/ext2_unused_study_inventory_v1.tsv
"""
from __future__ import annotations

import csv
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ext1_unseen_feasibility_v1 as m  # noqa: E402  (frozen, unchanged)

REAL_ART = REPO / "artifacts"
OUTDIR = REAL_ART / "ext2_feasibility" / "catalog_rerun_v1"
m.CACHE = Path("/data1/test/readyneuro/sources/ext2_catalog_v1")
m.LEDGER = m.CACHE / "byte_ledger.json"
m.ART = OUTDIR
EXT1_CACHE = Path("/data1/test/readyneuro/sources/ext1_catalog_v1")


def used_studies() -> set[str]:          # identical body, real paths
    a = {r["accession"] for r in csv.DictReader(open(REAL_ART / "b31_pretraining_study_list_v1.csv"))}
    b = {r["accession"] for r in csv.DictReader(open(m.RN / "corpus_manifest.tsv"), delimiter="\t")}
    return a | b


m.used_studies = used_studies

# ---------------------------------------------------------------- EXT2 exclusions (instruction T5-4)
EXT1_PREREG = ["ds008579", "ds008985", "ds008765", "ds004665", "ds008919", "ds009062", "ds008557", "ds008942", "ds008844",
               "ds008507"]                                     # scripts/ext1_acquisition_v1.py STUDIES (tag ext1-prereg-freeze-v1)
DS007544 = "ds007544"
INVENTORY = REAL_ART / "ext2_unused_study_inventory_v1.tsv"
COLUMNS = ["study_id", "publish_date", "n_subjects", "n_sex_label", "n_female", "n_male", "age_range", "manufacturer",
           "field_strength", "tr", "task_or_rest", "coverage_risk", "bold_bytes", "license", "category", "reason"]


def b31_studies() -> list[str]:
    rows = list(csv.DictReader(open(REAL_ART / "b31_primary_v1_final_runs.csv")))
    return sorted({r["study"] for r in rows if r.get("cohort") == "primary"})


def sidecar(a: str, files: dict) -> dict:
    sc = {}
    rest = sorted(k for f in files.values() for k in f["rest"])
    if rest:
        for rel in (re.sub(r"\.nii(\.gz)?$", ".json", rest[0].split("/", 1)[1]), f"task-{m.task_label(rest[0])}_bold.json"):
            b = m._cached(a, rel)
            if b:
                try:
                    sc = json.loads(b.decode("utf-8-sig")) | sc
                except (ValueError, UnicodeDecodeError):
                    pass
    return sc


def cmd_inventory():
    """Counts labels (allowed by T5) per study; joins no label with any image-derived quantity."""
    if INVENTORY.exists():
        sys.exit(f"{INVENTORY} exists; written once")
    res = json.loads((OUTDIR / "ext1_unseen_feasibility_result_v1.json").read_text())
    rows = list(csv.DictReader(open(OUTDIR / "ext1_unseen_candidate_studies_v1.csv")))
    used = used_studies()
    b31 = set(b31_studies())
    notes = json.loads((m.CACHE / "review_notes.json").read_text()) if (m.CACHE / "review_notes.json").exists() else {}
    side = json.loads((m.CACHE / "ext2_side_notes.json").read_text()) if (m.CACHE / "ext2_side_notes.json").exists() else {}
    out = []
    for r in rows:
        a = r["accession"]
        if r["passes_all_conditions"] != "True" or r["tier"] not in ("A", "A+"):
            continue
        listed = m.listing(a)
        files = m.subject_files(listed["keys"])
        sc = sidecar(a, files)
        bold_bytes = sum(sz for k, sz in listed["keys"] if re.search(r"_bold\.nii(\.gz)?$", k) and m.is_bids_file(k))
        if a in b31:
            cat_, why = "除外", "b31 の study"
        elif a in EXT1_PREREG:
            cat_, why = "除外", "ext1 で事前登録した study" + ("（前処理で全員が被覆率 60% 未満）" if a == "ds008942" else "")
        elif a == DS007544:
            cat_, why = "除外", "ds008557（ext1）と同じ project（Naturalistic Social Mind）。参加者の重なりの可能性"
        elif a in used:
            cat_, why = "除外", "pretraining に使われた study"
        elif a in side:
            cat_, why = "別枠", side[a]
        else:
            cat_, why = "候補", ("older（corpus の固定日の時点で存在。含まれなかった理由は不明）" if r["new_or_older"] == "older" else "new")
        rest_n = int(r["n_with_rest_plain"])
        task_rest = "rest（task の run もある）" if any(f["bold"] and len(f["bold"]) > len(f["rest"]) for f in files.values()) else "rest"
        fs = sc.get("MagneticFieldStrength")
        risk = []
        if fs is not None and float(fs) >= 6.5:            # 7T (some sidecars record 6.98)
            risk.append("7T（slab の可能性）")
        if a == "ds008942":
            risk.append("前処理で被覆率 29〜45%")
        out.append({"study_id": a, "publish_date": r["publish_date"], "n_subjects": r["n_subject_dirs"],
                    "n_sex_label": r["n_sex_clear"], "n_female": r["eligible_F"], "n_male": r["eligible_M"],
                    "age_range": f"{r['age_min']}–{r['age_max']}" if r["age_min"] else "記載なし",
                    "manufacturer": sc.get("Manufacturer", "記載なし"), "field_strength": fs if fs is not None else "記載なし",
                    "tr": sc.get("RepetitionTime", "記載なし"), "task_or_rest": task_rest,
                    "coverage_risk": "; ".join(risk) or ("未確認（header は読まない）"),
                    "bold_bytes": bold_bytes, "license": r["license"], "category": cat_,
                    "reason": why + (f"。注: {notes[a]}" if a in notes else "")})
    with open(INVENTORY, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=COLUMNS, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    cand = [o for o in out if o["category"] == "候補"]
    n = sum(int(o["n_female"]) + int(o["n_male"]) for o in cand)
    ra = len(cand) >= 4 and n >= 150
    rb = (not ra) and len(cand) >= 2 and n >= 60
    cls = "R-A" if ra else ("R-B" if rb else "R-C")
    cand_new = [o for o in cand if not o["reason"].startswith("older")]
    n_new = sum(int(o["n_female"]) + int(o["n_male"]) for o in cand_new)
    summ = {"catalog_rerun": {k: res[k] for k in ("catalog_public_datasets", "used_studies", "condition_counts", "new", "older",
                                                   "new_plus_older", "decision")},
            "byte_ledger": res["byte_ledger"], "b31_studies": sorted(b31), "ext1_prereg": EXT1_PREREG,
            "inventory_rows": len(out), "by_category": {c: sum(o["category"] == c for o in out) for c in ("候補", "別枠", "除外")},
            "candidates": [o["study_id"] for o in cand], "candidates_F": sum(int(o["n_female"]) for o in cand),
            "candidates_M": sum(int(o["n_male"]) for o in cand), "candidates_total": n, "class_appendix_A": cls,
            "reference_new_only": {"studies": [o["study_id"] for o in cand_new], "total": n_new,
                                   "class": "R-A" if (len(cand_new) >= 4 and n_new >= 150) else
                                   ("R-B" if len(cand_new) >= 2 and n_new >= 60 else "R-C")}}
    (OUTDIR / "inventory_summary_v1.json").write_text(json.dumps(summ, indent=1, ensure_ascii=False))
    print(json.dumps(summ, indent=1, ensure_ascii=False))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    OUTDIR.mkdir(parents=True, exist_ok=True)
    m.CACHE.mkdir(parents=True, exist_ok=True)
    if argv == ["inventory"]:
        cmd_inventory()
        return 0
    return m.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
