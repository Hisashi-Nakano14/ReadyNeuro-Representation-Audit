#!/usr/bin/env python
"""B1: metadata-only counts of alternative pools for a possible causal-arm redesign (NO adoption decision).

Pools (inside ReadyNeuro only):
  P1  training-side subjects of the 21 primary studies that are in the 747h pretraining set (b0; nested, so all
      13 checkpoints saw them)
  P2  the same condition for every ReadyNeuro study with a plain-rest run
  P3  holdout (b31) subjects of every ReadyNeuro study
Eligibility (design document F): >=1 listed rest_plain run, binary sex clear in metadata, no known person overlap,
not ds005405. Withdrawn studies are excluded (not in the public bucket). Sex: for the 21 primary studies the
participants files + documented Levels are used (b31_target_feasibility_audit rules); for all other studies only the
manifest value, normalised when unambiguous (m/male, f/female), otherwise unknown.
Also writes B1-2: the list of all pretraining studies.
"""

from __future__ import annotations

import csv
import gzip
import importlib.util
import json
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
SRC = Path("/data1/test/readyneuro/sources")
MS = (5, 10, 20, 40)


def mod(name, path):
    spec = importlib.util.spec_from_file_location(name, REPO / path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def main() -> int:
    tca = mod("tca", "scripts/b31_task_control_audit.py")
    tfa = mod("tfa", "scripts/b31_target_feasibility_audit.py")
    with gzip.open(SRC / "ReadyNeuro/manifests/openneuro_rebuild_manifest.jsonl.gz", "rt") as h:
        h.readline()
        recs = [json.loads(l) for l in h]
    corpus = {r["accession"]: r for r in csv.DictReader(open(SRC / "ReadyNeuro/manifests/corpus_manifest.tsv"), delimiter="\t")}
    audit = {(r["batch"], r["shard"]): r for r in csv.DictReader(open(ART / "pretraining_membership_audit.csv"))}
    primary21 = sorted({r["study"] for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"})
    known = {(r["study"], r["subject"]) for r in csv.DictReader(open(ART / "b31_person_overlap_scan_v1.csv"))
             if r["status"] == "known_overlap_training"}
    parts = {s: tfa.load_participants(s) for s in primary21}
    # Other studies: participants files fetched for P2/P3 (small metadata) into _participants_all.
    tfa.PART = SRC / "openneuro_sidecars/_participants_all"
    other = sorted({r["accession"] for r in recs} - set(primary21))
    for st in other:
        if (tfa.PART / f"{st}_participants.tsv").exists():
            parts[st] = tfa.load_participants(st)

    def sex_of(rec):
        st, subj = rec["accession"], rec["subject_dir"]
        if st in parts:
            table, meta, _ = parts[st]
            prow = table.get(subj) or {}
            raw = rec["sex"] if rec["sex"] not in (None, "") else next((prow[c] for c in prow if c.lower() in ("sex", "gender")), None)
            col = "sex" if rec["sex"] not in (None, "") else next((c for c in prow if c.lower() in ("sex", "gender")), "sex")
            levels = next((v.get("Levels") for k, v in meta.items() if k.lower() == col.lower() and isinstance(v, dict)), None)
            return tfa.norm_sex(raw, levels)[0]
        return tfa.norm_sex(rec["sex"], None)[0]

    rows = []
    for rec in recs:
        st = rec["accession"]
        if corpus.get(st, {}).get("withdrawn") == "yes":
            continue
        plain = any(tca.rest_class(tca.bids_task(run["uri"]) or "") == "rest_plain" for run in rec["runs"])
        a = audit[(rec["batch"], rec["shard"])]
        in747 = a["train_747h"] == "yes"
        held = rec["batch"] == "b31"
        pools = []
        if in747 and st in primary21:
            pools.append("P1")
        if in747:
            pools.append("P2")
        if held:
            pools.append("P3")
        if not pools:
            continue
        sx = sex_of(rec)
        eligible = plain and sx in ("F", "M") and (st, rec["subject_dir"]) not in known and st != "ds005405"
        for p in pools:
            rows.append({"pool": p, "study": st, "subject": rec["subject_dir"], "batch": rec["batch"], "plain_rest": plain,
                         "sex": sx or "unknown", "known_overlap": (st, rec["subject_dir"]) in known, "eligible": eligible,
                         "sex_source": "participants+manifest" if st in parts else "manifest only (no participants.tsv)"})
    summary, per_study_rows = {}, []
    for p in ("P3", "P1", "P2"):
        rs = [r for r in rows if r["pool"] == p]
        by = defaultdict(lambda: {"F": 0, "M": 0, "subjects": 0, "sex_known": 0, "plain_rest": 0})
        for r in rs:
            b = by[r["study"]]
            b["subjects"] += 1
            b["sex_known"] += r["sex"] in ("F", "M")
            b["plain_rest"] += bool(r["plain_rest"])
            if r["eligible"]:
                b[r["sex"]] += 1
        if p == "P2":
            by = {s: v for s, v in by.items() if v["plain_rest"] > 0}     # resting-state studies only
        tiers = {m: {"eligible_studies": sum(1 for v in by.values() if v["F"] >= m and v["M"] >= m),
                     "total_subjects": 2 * m * sum(1 for v in by.values() if v["F"] >= m and v["M"] >= m)} for m in MS}
        summary[p] = {"studies": len(by), "studies_with_any_sex_metadata": sum(1 for v in by.values() if v["sex_known"] > 0),
                      "studies_without_sex_metadata": sum(1 for v in by.values() if v["sex_known"] == 0),
                      "eligible_subjects": sum(v["F"] + v["M"] for v in by.values()), "by_m": tiers}
        for s, v in sorted(by.items()):
            per_study_rows.append({"pool": p, "study": s, **v})
    # b31 21 studies: holdout eligible regardless of sex
    b31_any = {}
    for st in primary21:
        rs = [r for r in recs if r["accession"] == st and r["batch"] == "b31"]
        b31_any[st] = sum(1 for r in rs if any(tca.rest_class(tca.bids_task(x["uri"]) or "") == "rest_plain" for x in r["runs"])
                          and (st, r["subject_dir"]) not in known)
    with open(ART / "b31_alternative_pool_feasibility_v1.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(per_study_rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(per_study_rows)
    (ART / "b31_alternative_pool_feasibility_v1.json").write_text(json.dumps({"summary": summary, "b31_21_holdout_eligible_any_sex": b31_any}, indent=1))

    # ---- B1-2: pretraining study list
    by_study = defaultdict(list)
    for (b, s), a in audit.items():
        by_study[a["accession"]].append(a)
    plist = []
    for st, rs in sorted(by_study.items()):
        train = [r for r in rs if r["batch"] != "b31"]
        if not train:
            continue
        rest_any = any(tca.rest_class(lbl) != "not_rest" for r in train for lbl in r["run_labels_listed"].split(";") if lbl
                       for lbl in [tca.internal_task(lbl)])
        plist.append({"accession": st, "withdrawn": corpus.get(st, {}).get("withdrawn") == "yes",
                      "first_seen_scale": rs[0]["study_first_seen_scale"],
                      "train_subjects_747h": len({r["subject_dir"] for r in rs if r["train_747h"] == "yes"}),
                      "train_subjects_22373h": len({r["subject_dir"] for r in rs if r["train_22373h"] == "yes"}),
                      "resting_state_label_present": "yes" if rest_any else "no rest-labelled run (other labels' paradigms unknown)",
                      "holdout_b31_subjects": len({r["subject_dir"] for r in rs if r["batch"] == "b31"}),
                      "in_primary21": st in primary21})
    with open(ART / "b31_pretraining_study_list_v1.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(plist[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(plist)
    print(json.dumps(summary, indent=1))
    print("pretraining studies:", len(plist), "withdrawn among them:", sum(p["withdrawn"] for p in plist),
          "with rest label:", sum(p["resting_state_label_present"] == "yes" for p in plist))
    print("b31 21 holdout eligible (any sex):", b31_any, sum(b31_any.values()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
