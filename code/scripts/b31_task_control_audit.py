#!/usr/bin/env python
"""Can a task-controlled study-decoding cohort be built inside the b31 holdout? (metadata only)

b31 is a **subject-disjoint, study-overlapping holdout**. Inputs:

* ``artifacts/b31_evaluation_feasibility.csv`` (previous audit, read-only) -- study flags;
* ReadyNeuro ``openneuro_rebuild_manifest.jsonl.gz`` -- each listed run's internal label,
  OpenNeuro source URI (whose BIDS filename carries ``task-<label>``) and acquired TR;
* optional, with ``--fetch``: public OpenNeuro BIDS sidecars (``*_bold.json``, top-level
  ``task-*_bold.json``, ``dataset_description.json``, ``README``) fetched anonymously over HTTPS
  for the candidate studies only. JSON/text files are size-capped; no imaging data is fetched.
  OpenNeuro keys are unversioned: these are today's files, not necessarily the snapshot the
  corpus was built from.

    uv run --no-sync python scripts/b31_task_control_audit.py --fetch   # once, fills the cache
    uv run --no-sync python scripts/b31_task_control_audit.py           # analysis from cache
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import csv
import datetime as dt
import gzip
import hashlib
import json
import re
import statistics
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
S3_HTTPS = "https://s3.amazonaws.com/openneuro.org/"
MAX_BYTES = 2_000_000
SIBLING_PAIRS = [("ds005896", "ds005901"), ("ds002785", "ds002790")]
SIDECAR_FIELDS = ["TaskName", "RepetitionTime", "Manufacturer", "ManufacturersModelName",
                  "MagneticFieldStrength", "InstitutionName", "InstitutionAddress", "StationName",
                  "DeviceSerialNumber", "SoftwareVersions", "Instructions", "TaskDescription",
                  "CogAtlasID", "PhaseEncodingDirection", "MultibandAccelerationFactor"]

# ---- resting-state rule (applied to the lower-cased BIDS task label) -------------------------
# rest_plain   : rest / resting / restingstate, optionally prefixed "bold", optionally suffixed by a
#                run number or a phase-encoding direction (ap/pa). Eyes condition not in the label.
# rest_eyes_open / rest_eyes_closed : the label states the eyes condition.
# rest_modified: rest acquired under a stated manipulation (pre/post an intervention, sedation
#                depth awake/light/deep/recovery). Not pooled with rest_plain.
# not_rest     : everything else, including look-alikes such as "restaurative", "fix", "baseline".
REST_RULES = [
    ("rest_eyes_open", re.compile(r"^rest(ing)?(state)?eyesopen$")),
    ("rest_eyes_closed", re.compile(r"^rest(ing)?(state)?eyesclosed$")),
    ("rest_modified", re.compile(r"^rest(pre|post|awake|light|deep|recovery)$")),
    ("rest_plain", re.compile(r"^(bold)?rest(ing)?(state)?(\d+|ap|pa)?$")),
]
POOLABLE_REST = {"rest_plain", "rest_eyes_open", "rest_eyes_closed"}


def rest_class(label: str) -> str:
    for name, pattern in REST_RULES:
        if pattern.match(label.lower()):
            return name
    return "not_rest"


def bids_task(uri: str) -> str | None:
    match = re.search(r"_task-([^_]+)_", uri.rsplit("/", 1)[1])
    return match.group(1) if match else None


def internal_task(run_label: str) -> str:
    return re.sub(r"_\d+$", "", run_label.removeprefix("func_"))


def sidecar_keys(uri: str, task: str) -> list[str]:
    """Run-level sidecar, then the dataset-level task file (BIDS inheritance, simplified)."""
    key = uri.removeprefix("s3://openneuro.org/")
    accession = key.split("/", 1)[0]
    name = key.rsplit("/", 1)[1]
    entities = dict(re.findall(r"(acq|rec|dir|echo)-([^_]+)", name))
    keys = [re.sub(r"\.nii(\.gz)?$", ".json", key)]
    if entities.get("acq"):
        keys.append(f"{accession}/task-{task}_acq-{entities['acq']}_bold.json")
    keys.append(f"{accession}/task-{task}_bold.json")
    return keys


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---- fetch ------------------------------------------------------------------------------------
def fetch_one(key: str, cache: Path) -> dict:
    target = cache / key
    status_file = target.with_name(target.name + ".status")
    if status_file.exists():
        return json.loads(status_file.read_text())
    request = urllib.request.Request(S3_HTTPS + key, headers={"User-Agent": "metadata-audit/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            status = {"key": key, "status": "too_large"}
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            status = {"key": key, "status": "ok", "bytes": len(data)}
    except urllib.error.HTTPError as error:
        status = {"key": key, "status": f"http_{error.code}"}
    except Exception as error:  # noqa: BLE001 - recorded, never fatal
        status = {"key": key, "status": f"error: {type(error).__name__}"}
    target.parent.mkdir(parents=True, exist_ok=True)
    status_file.write_text(json.dumps(status))
    return status


def read_json(cache: Path, key: str) -> dict | None:
    path = cache / key
    if not path.exists():
        return None
    try:
        value = json.loads(path.read_text(errors="replace"))
        return value if isinstance(value, dict) else None
    except json.JSONDecodeError:
        return None


def resolve_sidecar(cache: Path, keys: list[str], fetch: bool) -> tuple[dict | None, str]:
    """First existing key wins; run-level sidecars are not merged with inherited ones."""
    for key in keys:
        if fetch:
            fetch_one(key, cache)
        value = read_json(cache, key)
        if value is not None:
            return value, key
    return None, "none"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sources", type=Path, default=Path("/data1/test/readyneuro/sources"))
    parser.add_argument("--out", type=Path, default=REPO / "artifacts")
    parser.add_argument("--fetch", action="store_true", help="fetch missing sidecars into the cache")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)

    cache = args.sources / "openneuro_sidecars"
    manifest_path = args.sources / "ReadyNeuro/manifests/openneuro_rebuild_manifest.jsonl.gz"
    feasibility_path = args.out / "b31_evaluation_feasibility.csv"
    out_csv = args.out / "b31_task_control_audit.csv"
    out_cohort = args.out / "b31_task_control_cohorts.csv"
    out_checks = args.out / "b31_task_control_checks.json"
    protected = sorted(p for p in args.out.iterdir()
                       if p.is_file() and p.name.startswith(("pretraining_membership_", "b31_evaluation_feasibility",
                                                             "b31_exposure_trajectories")))
    before = {p.name: sha256(p) for p in protected}
    checks: list[tuple[str, bool, str]] = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok), str(detail)))

    feas = {r["accession"]: r for r in csv.DictReader(open(feasibility_path))}
    primary = sorted(a for a, r in feas.items() if r["recommended_primary_decoding_set"] == "yes")
    public = {a for a, r in feas.items() if r["study_withdrawn"] == "no"}
    with gzip.open(manifest_path, "rt") as handle:
        handle.readline()
        held = [r for r in map(json.loads, handle) if r["batch"] == "b31" and r["accession"] in public]
    check("35 primary studies loaded", len(primary) == 35, len(primary))

    # ---- run table ----
    runs = []
    for record in held:
        for run in record["runs"]:
            label = bids_task(run["uri"])
            runs.append(dict(accession=record["accession"], shard=record["shard"], subject=record["subject_dir"],
                             uri=run["uri"], run_label=run["run"], internal_task=internal_task(run["run"]),
                             bids_task=label, tr_acq=run.get("tr_acq")))
    mismatch = [r for r in runs if r["bids_task"] is None or r["bids_task"] != r["internal_task"]]
    check("BIDS filename task == internal run label task for every b31 run", not mismatch, len(mismatch))

    # ---- sidecars (candidate studies only) ----
    wanted = [r for r in runs if r["accession"] in primary]
    if args.fetch:
        with cf.ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda r: resolve_sidecar(cache, sidecar_keys(r["uri"], r["bids_task"]), True), wanted))
        extra = [f"{a}/{name}" for pair in SIBLING_PAIRS for a in pair
                 for name in ("dataset_description.json", "README", "README.md", "participants.json")]
        extra += [f"{a}/dataset_description.json" for a in primary]
        with cf.ThreadPoolExecutor(args.workers) as pool:
            list(pool.map(lambda k: fetch_one(k, cache), extra))
    for r in wanted:
        sidecar, source = resolve_sidecar(cache, sidecar_keys(r["uri"], r["bids_task"]), False)
        r["sidecar_source"] = source if sidecar else "none"
        for field in SIDECAR_FIELDS:
            value = (sidecar or {}).get(field)
            r[field] = json.dumps(value) if isinstance(value, (list, dict)) else value
    fetched = [json.loads(p.read_text()) for p in cache.rglob("*.status")] if cache.exists() else []
    fetch_stats = collections.Counter(s["status"] for s in fetched)
    fetched_bytes = sum(s.get("bytes", 0) for s in fetched)

    # ---- per (study, task label) rows ----
    by_study_task = collections.defaultdict(list)
    for r in runs:
        by_study_task[(r["accession"], r["bids_task"])].append(r)
    label_studies = collections.defaultdict(set)
    for (acc, task) in by_study_task:
        label_studies[task.lower()].add(acc)

    rows = []
    for (acc, task), rs in sorted(by_study_task.items()):
        f = feas[acc]
        task_names = sorted({str(r.get("TaskName")) for r in rs if r.get("TaskName") is not None})
        text = " ".join(str(r.get(k) or "") for r in rs for k in ("TaskName", "Instructions", "TaskDescription")).lower()
        eyes = sorted({m for m in ("eyes open", "eyes closed", "eyes-open", "eyes-closed", "fixation", "fixate", "cross")
                       if m in text})
        scanners = sorted({f"{r.get('Manufacturer')}|{r.get('ManufacturersModelName')}|{r.get('MagneticFieldStrength')}"
                           for r in rs if r.get("Manufacturer") or r.get("ManufacturersModelName")})
        sidecar_tr = sorted({f"{float(r['RepetitionTime']):g}" for r in rs
                             if isinstance(r.get("RepetitionTime"), (int, float))})
        rc = rest_class(task)
        taskname_rest = [n for n in task_names if "rest" in n.lower() or n.lower().startswith("rfmri")]
        rows.append({
            "accession": acc,
            "in_primary35": "yes" if acc in primary else "no",
            "study_in_all_scales_747h_to_22373h": f["study_in_all_scales_747h_to_22373h"],
            "study_b31_subjects": int(f["b31_unique_subjects"]),
            "bids_task_label": task,
            "internal_run_task_label": sorted({r["internal_task"] for r in rs})[0],
            "TaskName_sidecar": ";".join(task_names) if acc in primary else "not fetched (outside primary35)",
            "rest_class_by_label": rc,
            "taskname_label_rest_agreement": (
                "" if acc not in primary or not task_names else
                "agree" if bool(taskname_rest) == (rc != "not_rest") else "DISAGREE"),
            "b31_subjects_with_task": len({r["subject"] for r in rs}),
            "b31_runs_listed": len(rs),
            "tr_acq_manifest": ";".join(sorted({f"{r['tr_acq']:g}" for r in rs if r["tr_acq"]})),
            "tr_sidecar": ";".join(sidecar_tr),
            "scanner_sidecar": ";".join(scanners),
            "eyes_or_fixation_text_mentions": ";".join(eyes),
            "runs_with_Instructions_or_TaskDescription": (sum(bool(r.get("Instructions") or r.get("TaskDescription"))
                                                              for r in rs) if acc in primary else ""),
            "sidecar_source_kinds": ";".join(sorted({"run" if s.endswith(".json") and "/sub-" in s else
                                                     ("dataset" if s != "none" else "none")
                                                     for s in (r.get("sidecar_source", "none") for r in rs)})),
            "n_b31_studies_with_same_label": len(label_studies[task.lower()]),
            "paradigm_identity": ("resting-state (label rule)" if rc in POOLABLE_REST else
                                  "rest under a manipulation (not pooled)" if rc == "rest_modified" else
                                  "same label, paradigm unknown" if len(label_studies[task.lower()]) > 1 else
                                  "unique label in b31"),
        })
    with open(out_csv, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    # ---- rest cohort per study (all public b31 studies) ----
    rest_rows = []
    for acc in sorted(public):
        rs = [r for r in runs if r["accession"] == acc]
        if not rs:
            continue
        classes = collections.defaultdict(set)
        for r in rs:
            classes[rest_class(r["bids_task"])].add(r["subject"])
        pooled = set().union(*(classes[c] for c in POOLABLE_REST))
        rest_tr = sorted({f"{r['tr_acq']:g}" for r in rs if rest_class(r["bids_task"]) in POOLABLE_REST and r["tr_acq"]})
        rest_labels = sorted({r["bids_task"] for r in rs if rest_class(r["bids_task"]) in POOLABLE_REST})
        rest_rows.append({
            "accession": acc, "in_primary35": "yes" if acc in primary else "no",
            "study_in_all_scales_747h_to_22373h": feas[acc]["study_in_all_scales_747h_to_22373h"],
            "study_license": feas[acc]["study_license"], "eval_overlap": feas[acc]["eval_overlap"],
            "b31_subjects": int(feas[acc]["b31_unique_subjects"]),
            "b31_rest_subjects_pooled": len(pooled),
            "b31_rest_plain_subjects": len(classes["rest_plain"]),
            "b31_rest_eyes_open_subjects": len(classes["rest_eyes_open"]),
            "b31_rest_eyes_closed_subjects": len(classes["rest_eyes_closed"]),
            "b31_rest_modified_subjects": len(classes["rest_modified"]),
            "rest_labels": ";".join(rest_labels), "rest_tr_acq": ";".join(rest_tr),
            "rest_tr_single_value": "yes" if len(rest_tr) == 1 else ("no" if rest_tr else ""),
        })
    with open(out_cohort, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rest_rows[0]))
        writer.writeheader()
        writer.writerows(rest_rows)

    eligible = [r for r in rest_rows if r["study_in_all_scales_747h_to_22373h"] == "yes"
                and not r["eval_overlap"] and r["study_license"] in {"CC0", "PDDL", "other: pd"}]
    rest_tiers = {f">={k}": [r["accession"] for r in eligible if r["b31_rest_subjects_pooled"] >= k] for k in (2, 3, 5, 10, 20)}
    check("every study with >=5 rest subjects is in primary35",
          all(r["in_primary35"] == "yes" for r in rest_rows if r["b31_rest_subjects_pooled"] >= 5))

    # ---- shared non-rest labels ----
    shared = []
    for label, accs in sorted(label_studies.items()):
        if rest_class(label) != "not_rest" or len(accs) < 2:
            continue
        per = {a: len({r["subject"] for r in runs if r["accession"] == a and r["bids_task"].lower() == label}) for a in accs}
        allscale = {a: n for a, n in per.items() if feas[a]["study_in_all_scales_747h_to_22373h"] == "yes"}
        shared.append(dict(label=label, n_studies=len(accs), n_studies_ge3=sum(n >= 3 for n in allscale.values()),
                           n_studies_ge5=sum(n >= 5 for n in allscale.values()),
                           per_study=dict(sorted(allscale.items(), key=lambda kv: -kv[1])),
                           paradigm="same label, paradigm unknown"))
    shared.sort(key=lambda d: (-d["n_studies_ge5"], -d["n_studies_ge3"], -d["n_studies"]))

    # ---- sibling evidence ----
    siblings = []
    for a, b in SIBLING_PAIRS:
        info = {}
        for acc in (a, b):
            desc = read_json(cache, f"{acc}/dataset_description.json") or {}
            readme = ""
            for name in ("README", "README.md"):
                path = cache / acc / name
                if path.exists():
                    readme = path.read_text(errors="replace")
                    break
            srs = [r for r in wanted if r["accession"] == acc]
            info[acc] = dict(
                Name=desc.get("Name"), Authors=desc.get("Authors"), DatasetDOI=desc.get("DatasetDOI"),
                ReferencesAndLinks=desc.get("ReferencesAndLinks"), Funding=desc.get("Funding"),
                tasks=sorted({r["bids_task"] for r in srs}),
                tr=sorted({f"{r['tr_acq']:g}" for r in srs if r["tr_acq"]}),
                scanners=sorted({f"{r.get('Manufacturer')}|{r.get('ManufacturersModelName')}|{r.get('MagneticFieldStrength')}"
                                 for r in srs}),
                institutions=sorted({str(r.get("InstitutionName")) for r in srs}),
                stations=sorted({str(r.get("StationName")) for r in srs}),
                serials=sorted({str(r.get("DeviceSerialNumber")) for r in srs}),
                software=sorted({str(r.get("SoftwareVersions")) for r in srs}),
                subjects=sorted({r["subject"] for r in srs}),
                readme_head=readme[:1500],
            )
        ia, ib = info[a], info[b]
        authors_a = set(ia["Authors"] or []) if isinstance(ia["Authors"], list) else set()
        authors_b = set(ib["Authors"] or []) if isinstance(ib["Authors"], list) else set()
        siblings.append(dict(pair=[a, b], info=info,
                             shared_authors=sorted(authors_a & authors_b),
                             same_scanner_strings=sorted(set(ia["scanners"]) & set(ib["scanners"])),
                             same_institution=sorted(set(ia["institutions"]) & set(ib["institutions"]) - {"None"}),
                             same_station=sorted(set(ia["stations"]) & set(ib["stations"]) - {"None"}),
                             same_serial=sorted(set(ia["serials"]) & set(ib["serials"]) - {"None"}),
                             shared_subject_labels=sorted(set(ia["subjects"]) & set(ib["subjects"]))))

    # Label collisions: a b31 subject label that also names a training subject of the sibling study.
    with gzip.open(manifest_path, "rt") as handle:
        handle.readline()
        all_records = [json.loads(line) for line in handle]
    for sib in siblings:
        a, b = sib["pair"]
        coll = {}
        for x, y in ((a, b), (b, a)):
            held_x = {r["subject_dir"] for r in all_records if r["accession"] == x and r["batch"] == "b31"}
            train_y = {r["subject_dir"] for r in all_records if r["accession"] == y and r["batch"] != "b31"}
            coll[f"{x}_b31_labels_also_in_{y}_training"] = sorted(held_x & train_y)
        sib["b31_label_collisions"] = coll
        # Does a shared label denote the same person? Compare sex across accessions (manifest, then participants.tsv).
        for source in ("manifest", "participants.tsv"):
            if source == "manifest":
                sa = {r["subject_dir"]: r["sex"] for r in all_records if r["accession"] == a and r["sex"]}
                sb = {r["subject_dir"]: r["sex"] for r in all_records if r["accession"] == b and r["sex"]}
            else:
                pa, pb = (cache / "_participants" / f"{acc}_participants.tsv" for acc in (a, b))
                if not (pa.exists() and pb.exists()):
                    continue
                sa = {r["participant_id"]: r.get("Sex") for r in csv.DictReader(open(pa), delimiter="\t")}
                sb = {r["participant_id"]: r.get("Sex") for r in csv.DictReader(open(pb), delimiter="\t")}
            common = [k for k in set(sa) & set(sb) if sa[k] in ("M", "F") and sb[k] in ("M", "F")]
            if not common:
                sib[f"sex_agreement_shared_labels_{source}"] = "no sex data"
                continue
            fa = sum(v == "F" for v in sa.values() if v in ("M", "F")) / sum(v in ("M", "F") for v in sa.values())
            fb = sum(v == "F" for v in sb.values() if v in ("M", "F")) / sum(v in ("M", "F") for v in sb.values())
            sib[f"sex_agreement_shared_labels_{source}"] = dict(
                agree=sum(sa[k] == sb[k] for k in common), n=len(common),
                expected_if_unrelated=round(fa * fb + (1 - fa) * (1 - fb), 3))
    sibling_verdicts = {
        "ds005896/ds005901": dict(
            same_collection="CONFIRMED by metadata (identical dataset_description Name/Authors/Funding and README: AHDC study)",
            same_scanner="CONFIRMED by metadata (same InstitutionName CCBBI and DeviceSerialNumber 167002 in run sidecars)",
            same_participant_source="same cohort (AHDC) CONFIRMED; individual overlap PROBABLE but UNLINKABLE: README reports "
                                    "110 of 120 wave-6 scans were also scanned at wave 3, participant counts (262 / 120) match "
                                    "wave 3 / wave 6, but shared subject labels do not denote the same person (sex agreement at "
                                    "chance) -- which accession is which wave is NOT stated (unknown)",
            decision="exclude BOTH from the primary cohort: each accession's b31 subjects may be the same persons as the "
                     "other accession's training subjects under different labels, so person-level holdout fails"),
        "ds002785/ds002790": dict(
            same_collection="CONFIRMED by metadata (both READMEs: part of AOMIC; identical author lists; names AOMIC-PIOP1/PIOP2)",
            same_scanner="unknown (both Philips; model, station and serial absent from sidecars)",
            same_participant_source="unknown; no metadata evidence of shared individuals (shared labels' sex agreement at "
                                    "chance level, so labels are independent numbering)",
            decision="keep both, flagged; sensitivity analysis merges them into one class or drops ds002790"),
    }

    AHDC = ("ds005896", "ds005901")
    # Systematic screen of the 35 candidates: shared dataset Name or >=2 shared authors (dataset_description.json).
    descs = {a: read_json(cache, f"{a}/dataset_description.json") or {} for a in primary}
    author_sets = {a: {str(x).strip().lower() for x in (d.get("Authors") or []) if str(x).strip()} for a, d in descs.items()}
    pair_screen = []
    for i, a in enumerate(primary):
        for b in primary[i + 1:]:
            shared_auth = author_sets[a] & author_sets[b]
            same_name = bool(descs[a].get("Name")) and descs[a].get("Name") == descs[b].get("Name")
            if same_name or len(shared_auth) >= 2:
                pair_screen.append(dict(pair=[a, b], same_name=same_name, shared_authors=sorted(shared_auth),
                                        names=[descs[a].get("Name"), descs[b].get("Name")]))
    check("dataset_description.json available for every primary study", all(descs.values()),
          [a for a, d in descs.items() if not d])

    # Cohort definitions (rest = POOLABLE_REST by the label rule).
    rest_by = {r["accession"]: r for r in eligible}
    def cohort(min_subj, extra_exclude=()):
        return sorted(a for a, r in rest_by.items() if r["b31_rest_subjects_pooled"] >= min_subj and a not in extra_exclude)
    rest_subjects = collections.defaultdict(list)
    for record in held:
        if any(rest_class(bids_task(run["uri"])) in POOLABLE_REST for run in record["runs"]):
            rest_subjects[record["accession"]].append(record)
    def bytes_range(accs, k):
        lo = hi = 0
        for acc in accs:
            sizes = sorted(r["bytes"] for r in rest_subjects[acc])
            lo += sum(sizes[:k]); hi += sum(sizes[-k:])
        return [lo, hi]
    rest_runs_per_subject = {a: min(sum(rest_class(bids_task(run["uri"])) in POOLABLE_REST for run in r["runs"])
                                    for r in rest_subjects[a]) for a in rest_by if rest_subjects[a]}
    cohorts = {
        "A_rest_ge10": cohort(10, AHDC),
        "B_rest_ge5": cohort(5, AHDC),
        "B_rest_ge5_TR2": [a for a in cohort(5, AHDC) if rest_by[a]["rest_tr_acq"] == "2"],
    }
    cohort_info = {name: dict(studies=accs, n=len(accs),
                              subjects_per_study=10 if name.startswith("A") else 5,
                              chance=round(1 / len(accs), 4) if accs else None,
                              bytes_range=bytes_range(accs, 10 if name.startswith("A") else 5),
                              tr_values=dict(collections.Counter(rest_by[a]["rest_tr_acq"] for a in accs)),
                              min_rest_runs_per_subject=dict(collections.Counter(rest_runs_per_subject[a] for a in accs)))
                   for name, accs in cohorts.items()}
    shared_ok = [d for d in shared if d["n_studies_ge5"] >= 3]

    after = {p.name: sha256(p) for p in protected}
    check("protected previous artifacts unchanged", before == after, sorted(before))

    payload = dict(
        generated=dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        inputs={"feasibility_csv": [str(feasibility_path), before.get(feasibility_path.name)],
                "manifest": [str(manifest_path), sha256(manifest_path)]},
        protected_sha256=before, checks=checks,
        rest_rule=[(n, p.pattern) for n, p in REST_RULES], poolable=sorted(POOLABLE_REST),
        rest_like_labels_seen={c: sorted({r["bids_task"].lower() for r in runs if rest_class(r["bids_task"]) == c})
                               for c in ("rest_plain", "rest_eyes_open", "rest_eyes_closed", "rest_modified")},
        rest_lookalikes_not_rest=sorted({r["bids_task"].lower() for r in runs
                                         if "rest" in r["bids_task"].lower() and rest_class(r["bids_task"]) == "not_rest"}),
        sidecar_fetch=dict(status_counts=fetch_stats, bytes=fetched_bytes, cache=str(cache),
                           runs_considered=len(wanted),
                           runs_with_sidecar=sum(r["sidecar_source"] != "none" for r in wanted)),
        rest_tiers_eligible=rest_tiers, shared_labels=shared[:40], shared_labels_ge3_studies_ge5=shared_ok,
        siblings=siblings, sibling_verdicts=sibling_verdicts, sibling_screen_primary35=pair_screen, cohorts=cohort_info,
    )
    out_checks.write_text(json.dumps(payload, indent=1, default=str))
    failed = [c for c in checks if not c[1]]
    print(f"{len(checks)} checks, {len(failed)} failed")
    for c in checks:
        print(("PASS " if c[1] else "FAIL ") + c[0] + (f" [{c[2]}]" if c[2] else ""))
    print(json.dumps({k: payload[k] for k in ("rest_like_labels_seen", "rest_lookalikes_not_rest", "sidecar_fetch",
                                              "rest_tiers_eligible", "cohorts", "sibling_screen_primary35")},
                     indent=1, default=str))
    for sib in siblings:
        print(sib["pair"], sib["b31_label_collisions"],
              {k: v for k, v in sib.items() if k.startswith("sex_agreement")})
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
