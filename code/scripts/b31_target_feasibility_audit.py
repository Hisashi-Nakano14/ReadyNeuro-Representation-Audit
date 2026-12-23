#!/usr/bin/env python
"""Metadata-only feasibility of age / sex as downstream targets for representation-level reliance.

Uses: ReadyNeuro shard manifest (age/sex as sampled), the bundle JSON inside the local primary
shards (read-only), and OpenNeuro participants.tsv / participants.json / participants.xlsx fetched
for the 21 primary studies. No embedding is read, no model is run, no classifier is fitted.

Rules (fixed here, applied without looking at any model output):
  sex   normalise only unambiguous strings (m/male -> M, f/female -> F, case-insensitive) or numeric
        codes whose meaning is documented in participants.json Levels. Anything else (o, other, n/a,
        undocumented codes) stays unknown.
  age   continuous years only when the field is age at scan in years: ReadyNeuro age (validated against
        participants.tsv where both exist), or a participants column documented as age at the matching
        MRI session. Binned ages, age groups and ages at another event (e.g. stroke) are NOT continuous
        ages and are recorded as such.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
import re
import statistics
import tarfile
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
PART = Path("/data1/test/readyneuro/sources/openneuro_sidecars/_participants_21")
SHARDS = Path("/data1/test/readyneuro/raw/b31_primary_v1/shards")
MANIFEST = Path("/data1/test/readyneuro/sources/ReadyNeuro/manifests/openneuro_rebuild_manifest.jsonl.gz")
OUT_CSV = ART / "b31_downstream_target_feasibility_v1.csv"
OUT_JSON = ART / "b31_downstream_target_feasibility_checks_v1.json"

# Study-specific notes derived from participants.json / README text (documented, not inferred).
AGE_FIELD_NOTES = {
    "ds000201": ("AgeGroup", "binned_group", "participants.json: Young 20-30 / Old 65-75 years"),
    "ds000221": ("age (5-year bins)", "binned_5y", "column name states 5-year bins"),
    "ds004884": ("age_at_stroke", "age_at_other_event", "participants.json: age at the time of stroke, not at scan"),
    "ds004856": ("AgeMRI_W{k}", "continuous_session_matched", "participants.json: age at wave k MRI scan (years)"),
}
NO_PARTICIPANT_AGE_SEX = {"ds006148", "ds007286"}
SEX_MAP = {"m": "M", "male": "M", "f": "F", "female": "F"}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_xlsx_first_sheet(path: Path) -> list[dict]:
    """Minimal stdlib reader for the first worksheet of an .xlsx (shared strings + inline values)."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
                shared.append("".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")))
        sheet = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    rows = []
    for row in sheet.iter(f"{{{ns['m']}}}row"):
        cells = {}
        for c in row.findall("m:c", ns):
            col = re.match(r"[A-Z]+", c.get("r")).group(0)
            v = c.find("m:v", ns)
            if c.get("t") == "s" and v is not None:
                cells[col] = shared[int(v.text)]
            elif c.get("t") == "inlineStr":
                cells[col] = "".join(t.text or "" for t in c.iter(f"{{{ns['m']}}}t"))
            else:
                cells[col] = v.text if v is not None else ""
        rows.append(cells)
    header = rows[0]
    return [{header[k]: r.get(k, "") for k in header} for r in rows[1:]]


def load_participants(study: str) -> tuple[dict, dict, str]:
    tsv, js, xl = PART / f"{study}_participants.tsv", PART / f"{study}_participants.json", PART / f"{study}_participants.xlsx"
    meta = json.loads(js.read_text(encoding="utf-8-sig")) if js.exists() else {}
    if tsv.exists():
        rows = list(csv.DictReader(open(tsv, encoding="utf-8-sig"), delimiter="\t"))
        source = "participants.tsv"
    elif xl.exists():
        rows = read_xlsx_first_sheet(xl)
        source = "participants.xlsx"
    else:
        return {}, meta, "none"
    idcol = next((c for c in rows[0] if c.lower() in ("participant_id", "bids_id")), None)
    table = {}
    for r in rows:
        pid = (r.get(idcol) or "").strip()
        if pid and not pid.startswith("sub-"):
            pid = f"sub-{pid}"
        if pid:
            table[pid] = r
    return table, meta, source


def norm_sex(value, levels: dict | None):
    if value is None:
        return None, "missing"
    v = str(value).strip()
    if v == "" or v.lower() in ("n/a", "na", "nan", "none"):
        return None, "missing"
    if v.lower() in SEX_MAP:
        return SEX_MAP[v.lower()], "string"
    if levels and v in levels:
        mapped = SEX_MAP.get(str(levels[v]).strip().lower()) or {"men": "M", "women": "F"}.get(str(levels[v]).strip().lower())
        if mapped:
            return mapped, f"documented code {v}={levels[v]}"
    return None, f"unnormalised value {v!r}"


def to_float(value):
    try:
        x = float(str(value).strip())
        return x if x == x else None
    except (TypeError, ValueError):
        return None


def main() -> int:
    with gzip.open(MANIFEST, "rt") as handle:
        handle.readline()
        manifest = [json.loads(line) for line in handle]
    runs = list(csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")))
    primary = {r["shard"]: r for r in runs if r["cohort"] == "primary"}
    studies = sorted({r["study"] for r in primary.values()})
    b31 = [r for r in manifest if r["batch"] == "b31" and r["accession"] in studies]
    labels_by_study = defaultdict(dict)
    for r in manifest:
        labels_by_study[r["accession"]][r["subject_dir"].removeprefix("sub-")] = r["batch"]

    rows, checks = [], []
    parts = {s: load_participants(s) for s in studies}
    for rec in sorted(b31, key=lambda r: (r["accession"], r["subject_dir"])):
        study, subj, shard = rec["accession"], rec["subject_dir"], rec["shard"]
        table, meta, psource = parts[study]
        prow, id_match = table.get(subj), "exact"
        if prow is None:
            # All-digit labels that differ only by leading zeros (e.g. sub-23971 vs sub-023971) are matched
            # when the numeric value maps one-to-one; anything else stays unmatched.
            digits = subj.removeprefix("sub-")
            cands = [k for k in table if digits.isdigit() and k.removeprefix("sub-").isdigit()
                     and int(k.removeprefix("sub-")) == int(digits)]
            prow, id_match = (table[cands[0]], f"numeric (leading zeros): {cands[0]}") if len(cands) == 1 else ({}, "unmatched")
        bundle_age = bundle_sex = None
        in_primary = shard in primary
        if in_primary:
            with tarfile.open(SHARDS / f"{shard}.tar") as t:
                b = json.load(t.extractfile(next(m for m in t.getmembers() if m.name == f"{shard}.json")))
            bundle_age, bundle_sex = b.get("age"), b.get("sex")
        session = primary[shard]["session"] if in_primary else ""
        # ---- sex ----
        sex_field, sex_raw, sex_source = None, None, None
        if rec["sex"] not in (None, ""):
            sex_field, sex_raw, sex_source = "readyneuro.sex", rec["sex"], "readyneuro_manifest"
        else:
            col = next((c for c in prow if c.lower() in ("sex", "gender")), None)
            if col:
                sex_field, sex_raw, sex_source = f"{psource}:{col}", prow[col], psource
        levels = None
        if sex_field:
            key = sex_field.split(":")[-1].split(".")[-1]
            levels = next((v.get("Levels") for k, v in meta.items() if k.lower() == key.lower() and isinstance(v, dict)), None)
            if sex_source == "readyneuro_manifest":
                levels = next((v.get("Levels") for k, v in meta.items() if k.lower() in ("sex", "gender")
                               and isinstance(v, dict)), None)
        sex, sex_rule = norm_sex(sex_raw, levels)
        p_sex_col = next((c for c in prow if c.lower() in ("sex", "gender")), None)
        p_sex, _ = norm_sex(prow.get(p_sex_col), next((v.get("Levels") for k, v in meta.items() if p_sex_col and
                                                       k.lower() == p_sex_col.lower() and isinstance(v, dict)), None))
        # ---- age ----
        age, age_type, age_field, age_note = None, "missing", None, ""
        if study in AGE_FIELD_NOTES and study != "ds004856":
            field, age_type, age_note = AGE_FIELD_NOTES[study]
            age_field = f"{psource}:{field}"
            age_raw = prow.get(field)
        elif study == "ds004856":
            k = re.match(r"ses-wave(\d+)", session).group(1) if in_primary else None
            field = f"AgeMRI_W{k}" if k else "AgeMRI_W? (session unknown for non-primary subject)"
            age_raw = prow.get(field) if k else None
            age = to_float(age_raw)
            age_type = "continuous_session_matched" if age is not None else "missing"
            age_field, age_note = f"{psource}:{field}", AGE_FIELD_NOTES[study][2]
        else:
            age_raw = rec["age"]
            age = to_float(age_raw)
            if age is not None:
                age_type, age_field = "continuous_years", "readyneuro.age"
            else:
                col = next((c for c in prow if c.lower() == "age"), None)
                age_raw = prow.get(col) if col else None
                age = to_float(age_raw)
                if age is not None:
                    age_type, age_field = "continuous_years", f"{psource}:{col}"
                    units = (meta.get(col) or {}).get("Units") if isinstance(meta.get(col), dict) else None
                    age_note = f"units={units!r}; session not specified by the column"
        if age_type in ("binned_group", "binned_5y", "age_at_other_event"):
            age = None
        p_age_col = next((c for c in prow if c.lower() == "age"), None)
        p_age = to_float(prow.get(p_age_col)) if p_age_col else None
        rows.append({
            "study": study, "subject": subj, "shard": shard, "in_primary_cohort": "yes" if in_primary else "no",
            "selected_session": session,
            "sex_field": sex_field or "", "sex_raw": "" if sex_raw is None else sex_raw, "sex_normalised": sex or "",
            "sex_rule": sex_rule, "sex_participants_normalised": p_sex or "",
            "sex_sources_agree": "" if not (sex and p_sex) else ("yes" if sex == p_sex else "NO"),
            "age_field": age_field or "", "age_raw": "" if age_raw is None else age_raw,
            "age_years_continuous": "" if age is None else age, "age_type": age_type, "age_note": age_note,
            "age_participants_value": "" if p_age is None else p_age,
            "age_sources_agree": "" if (age is None or p_age is None or age_field != "readyneuro.age")
            else ("yes" if abs(age - p_age) < 1e-6 else "NO"),
            "bundle_age": "" if bundle_age is None else bundle_age, "bundle_sex": "" if bundle_sex is None else bundle_sex,
            "bundle_matches_manifest": "" if not in_primary else
            ("yes" if (bundle_age == rec["age"] and bundle_sex == rec["sex"]) else "NO"),
            "participants_source": psource, "participants_id_match": id_match if table else "no participants file",
        })
    with open(OUT_CSV, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

    def per_study(subset):
        out = {}
        for s in studies:
            rs = [r for r in subset if r["study"] == s]
            ages = [float(r["age_years_continuous"]) for r in rs if r["age_years_continuous"] != ""]
            sexes = Counter(r["sex_normalised"] or "unknown" for r in rs)
            out[s] = {"n": len(rs), "age_n": len(ages),
                      "age_types": dict(Counter(r["age_type"] for r in rs)),
                      "age_min": min(ages) if ages else None, "age_median": statistics.median(ages) if ages else None,
                      "age_max": max(ages) if ages else None,
                      "age_sd": statistics.pstdev(ages) if len(ages) > 1 else None,
                      "sex_counts": dict(sexes),
                      "sex_both_classes": sexes.get("M", 0) > 0 and sexes.get("F", 0) > 0}
        return out

    def overall(subset, stats):
        ages = [(r["study"], float(r["age_years_continuous"])) for r in subset if r["age_years_continuous"] != ""]
        vals = [a for _, a in ages]
        eta2 = None
        if len({s for s, _ in ages}) > 1:
            grand = statistics.mean(vals)
            groups = defaultdict(list)
            for s, a in ages:
                groups[s].append(a)
            ss_between = sum(len(g) * (statistics.mean(g) - grand) ** 2 for g in groups.values())
            ss_total = sum((a - grand) ** 2 for a in vals)
            eta2 = ss_between / ss_total if ss_total else None
        sex = Counter(r["sex_normalised"] or "unknown" for r in subset)
        return {
            "subjects": len(subset),
            "age_available": len(vals), "age_missing_or_not_continuous": len(subset) - len(vals),
            "age_studies_with_any": sum(1 for s in stats.values() if s["age_n"] > 0),
            "age_studies_with_ge3": sum(1 for s in stats.values() if s["age_n"] >= 3),
            "age_range": [min(vals), max(vals)] if vals else None,
            "age_eta2_between_study": eta2,
            "age_within_study_sd_median": statistics.median([s["age_sd"] for s in stats.values() if s["age_sd"] is not None])
            if any(s["age_sd"] is not None for s in stats.values()) else None,
            "sex_counts": dict(sex),
            "sex_known": sex.get("M", 0) + sex.get("F", 0),
            "sex_studies_with_any_known": sum(1 for s in stats.values() if s["sex_counts"].get("M", 0) + s["sex_counts"].get("F", 0) > 0),
            "sex_studies_with_both_classes": sum(1 for s in stats.values() if s["sex_both_classes"]),
        }

    prim_rows = [r for r in rows if r["in_primary_cohort"] == "yes"]
    stats_primary, stats_b31 = per_study(prim_rows), per_study(rows)
    # same-person label pairs (base vs suffixed follow-up) touching b31 — README-documented for ds005713
    pairs = []
    for s in studies:
        labs = labels_by_study[s]
        for l, b in labs.items():
            m = re.match(r"^(.*\d)([A-Za-z]+)$", l)
            if m and m.group(1) in labs and "b31" in (b, labs[m.group(1)]):
                pairs.append({"study": s, "base": f"sub-{m.group(1)}", "base_batch": labs[m.group(1)],
                              "suffixed": f"sub-{l}", "suffixed_batch": b,
                              "b31_subject_in_primary": any(f"{s}__{x}" in primary for x in (m.group(1), l)
                                                            if (labs[x] if x in labs else None) == "b31")})
    checks.append(("primary rows 105", len(prim_rows) == 105, len(prim_rows)))
    checks.append(("bundle age/sex == manifest for all primary", all(r["bundle_matches_manifest"] == "yes" for r in prim_rows)))
    checks.append(("no sex disagreement between manifest and participants file",
                   not [r for r in rows if r["sex_sources_agree"] == "NO"],
                   [(r["study"], r["subject"]) for r in rows if r["sex_sources_agree"] == "NO"][:10]))
    checks.append(("no age disagreement between manifest and participants file",
                   not [r for r in rows if r["age_sources_agree"] == "NO"],
                   [(r["study"], r["subject"], r["age_raw"], r["age_participants_value"]) for r in rows
                    if r["age_sources_agree"] == "NO"][:10]))
    payload = {"checks": checks,
               "primary": {"overall": overall(prim_rows, stats_primary), "per_study": stats_primary},
               "b31_all_21_studies": {"overall": overall(rows, stats_b31), "per_study": stats_b31,
                                      "manifest_bytes_not_yet_downloaded":
                                          sum(r["bytes"] for r in b31 if r["shard"] not in primary)},
               "same_person_label_pairs_touching_b31": pairs,
               "sources": {"manifest_sha256": sha256(MANIFEST),
                           "participants_files": {p.name: sha256(p) for p in sorted(PART.iterdir()) if p.is_file()}},
               "rules": __doc__}
    OUT_JSON.write_text(json.dumps(payload, indent=1, default=str))
    for n, ok, *d in checks:
        print(("PASS " if ok else "FLAG ") + n + (f"  {d[0]}" if d and not ok else ""))
    print(json.dumps({k: payload[k]["overall"] for k in ("primary", "b31_all_21_studies")}, indent=1, default=str))
    print(json.dumps(pairs, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
