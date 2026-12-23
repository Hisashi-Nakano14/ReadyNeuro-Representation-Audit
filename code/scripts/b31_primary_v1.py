#!/usr/bin/env python
"""b31 primary pilot cohort v1: freeze subject ranking, fetch the shards, QC subjects and runs.

No encoder, no inference, no classifier. Steps (subcommands):

  rank      deterministic ranking of eligible b31 subjects in the 22 primary studies
  plan      HEAD every ranked shard: existence, remote size, ETag (no download)
  fetch     download the current selection (top 5 valid-or-untested per study) and QC it;
            replace invalid subjects with the next rank of the same study; repeat until stable
  report    write selected / run-QC / checks artifacts from the downloaded shards

Ranking: sha256("<study_id>|<subject_id>|readyneuro-b31-primary-v1") ascending, where subject_id is
the BIDS subject directory as the ReadyNeuro manifest records it (e.g. ``sub-0087``). Eligible:
b31 shard of a primary study with >= 1 listed run whose BIDS task label is ``rest_plain`` under the
task-control audit's rule. Nothing about sizes, run lengths, scanners or models enters the ranking.

Access: anonymous HTTPS ``https://openneuro.sophont.med/v1/<key>`` (the project's own host for the
R2 bucket; no credentials, no AWS profile). The documented route (``aws --profile
openneuro-public``) needs a credential profile, which this pipeline deliberately does not create.

    uv run --no-sync python scripts/b31_primary_v1.py rank
    uv run --no-sync python scripts/b31_primary_v1.py plan
    uv run --no-sync python scripts/b31_primary_v1.py fetch
    uv run --no-sync python scripts/b31_primary_v1.py report
"""

from __future__ import annotations

import argparse
import collections
import concurrent.futures as cf
import csv
import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import os
import re
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
SOURCES = Path("/data1/test/readyneuro/sources")
RAW = Path("/data1/test/readyneuro/raw/b31_primary_v1")
SHARDS = RAW / "shards"
MARKER = RAW / ".created_by_b31_primary_v1"
HOST = "https://openneuro.sophont.med/v1/"
B31_PREFIX = "openneuro-pretrain-shards-v6-b31/train/native/"
SALT = "readyneuro-b31-primary-v1"
PER_STUDY = 5
CLIP_FRAMES = 16
UA = {"User-Agent": "readyneuro-b31-pilot/1.0"}
SIBLING_FLAGS = {
    "ds002785": "same-collection: AOMIC (PIOP1; siblings ds002790 PIOP2, ds003097 ID1000)",
    "ds002790": "same-collection: AOMIC (PIOP2; siblings ds002785 PIOP1, ds003097 ID1000)",
}
ORDINAL_SESSION = re.compile(r"^ses-(\d+|0*\d+|wave\d+|scan\d+|s\d+|time\d+|t\d+|visit\d+|v\d+|baseline|follow\d*|followup\d*)$", re.I)

# Rest rule and sidecar resolution are imported from the task-control audit so the definitions match.
_spec = importlib.util.spec_from_file_location("tca", REPO / "scripts/b31_task_control_audit.py")
tca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tca)

RANKING_CSV = ART / "b31_primary_v1_subject_ranking.csv"
PLAN_CSV = ART / "b31_primary_v1_download_manifest.csv"
STATE_JSON = ART / "b31_primary_v1_state.json"
SELECTED_CSV = ART / "b31_primary_v1_selected_subjects.csv"
RUN_QC_CSV = ART / "b31_primary_v1_run_qc.csv"
REPLACE_CSV = ART / "b31_primary_v1_replacement_log.csv"
CHECKS_JSON = ART / "b31_primary_v1_checks.json"
BASELINE_JSON = ART / "b31_primary_v1_protected_sha256_before.json"
OWN = {p.name for p in (RANKING_CSV, PLAN_CSV, STATE_JSON, SELECTED_CSV, RUN_QC_CSV, REPLACE_CSV, CHECKS_JSON,
                        BASELINE_JSON)} | {"b31_primary_v1_acquisition_summary.md"}


def sha256_file(path: Path, chunk: int = 1 << 24) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(chunk):
            digest.update(block)
    return digest.hexdigest()


def protected_hashes() -> dict:
    return {p.name: sha256_file(p) for p in sorted(ART.iterdir()) if p.is_file() and p.name not in OWN}


def load_manifest() -> dict:
    with gzip.open(SOURCES / "ReadyNeuro/manifests/openneuro_rebuild_manifest.jsonl.gz", "rt") as handle:
        handle.readline()
        return {r["shard"]: r for r in map(json.loads, handle) if r["batch"] == "b31"}


def primary_studies() -> list[str]:
    checks = json.loads((ART / "b31_task_control_checks.json").read_text())
    return sorted(checks["cohorts"]["B_rest_ge5"]["studies"])


def run_entities(uri: str) -> dict:
    name = uri.rsplit("/", 1)[1]
    session = re.search(r"/(ses-[^/]+)/", uri)
    run = re.search(r"_run-([^_]+)_", name)
    return {"session": session.group(1) if session else "", "run": run.group(1) if run else "", "filename": name}


# --------------------------------------------------------------------------------------------
def cmd_rank(args) -> None:
    if not BASELINE_JSON.exists():
        BASELINE_JSON.write_text(json.dumps(protected_hashes(), indent=1))
    manifest = load_manifest()
    studies = primary_studies()
    rows = []
    for shard, rec in manifest.items():
        if rec["accession"] not in studies:
            continue
        plain = [run for run in rec["runs"] if tca.rest_class(tca.bids_task(run["uri"])) == "rest_plain"]
        other_rest = sorted({tca.bids_task(run["uri"]) for run in rec["runs"]
                             if tca.rest_class(tca.bids_task(run["uri"])) not in ("rest_plain", "not_rest")})
        key = f"{rec['accession']}|{rec['subject_dir']}|{SALT}"
        rows.append({
            "study_id": rec["accession"], "subject_id": rec["subject_dir"], "shard": shard,
            "hash_input": key, "ranking_sha256": hashlib.sha256(key.encode()).hexdigest(),
            "eligible_listed_plain_rest": "yes" if plain else "no",
            "n_listed_plain_rest_runs": len(plain),
            "listed_plain_rest_labels": ";".join(sorted({tca.bids_task(r["uri"]) for r in plain})),
            "listed_other_rest_labels_excluded": ";".join(other_rest),
        })
    rows.sort(key=lambda r: (r["study_id"], r["eligible_listed_plain_rest"] != "yes", r["ranking_sha256"]))
    rank = collections.Counter()
    for r in rows:
        if r["eligible_listed_plain_rest"] == "yes":
            rank[r["study_id"]] += 1
            r["rank_within_study"] = rank[r["study_id"]]
            r["initial_primary_candidate"] = "yes" if rank[r["study_id"]] <= PER_STUDY else "no"
        else:
            r["rank_within_study"] = ""
            r["initial_primary_candidate"] = "no"
    with open(RANKING_CSV, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} b31 subjects in {len(studies)} studies; eligible per study:",
          dict(sorted(rank.items())))


def read_ranking() -> list[dict]:
    return [r for r in csv.DictReader(open(RANKING_CSV)) if r["eligible_listed_plain_rest"] == "yes"]


def head(shard: str) -> dict:
    url = HOST + B31_PREFIX + shard + ".tar"
    request = urllib.request.Request(url, method="HEAD", headers=UA)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return {"shard": shard, "url": url, "http": response.status,
                        "remote_bytes": int(response.headers.get("Content-Length", -1)),
                        "etag": (response.headers.get("ETag") or "").strip('"'),
                        "last_modified": response.headers.get("Last-Modified", "")}
        except urllib.error.HTTPError as error:
            return {"shard": shard, "url": url, "http": error.code, "remote_bytes": -1, "etag": "", "last_modified": ""}
        except Exception:  # noqa: BLE001
            time.sleep(2 * (attempt + 1))
    return {"shard": shard, "url": url, "http": "error", "remote_bytes": -1, "etag": "", "last_modified": ""}


def cmd_plan(args) -> None:
    manifest = load_manifest()
    ranking = read_ranking()
    with cf.ThreadPoolExecutor(8) as pool:
        heads = list(pool.map(head, [r["shard"] for r in ranking]))
    by = {h["shard"]: h for h in heads}
    rows = []
    for r in ranking:
        h = by[r["shard"]]
        rows.append({**{k: r[k] for k in ("study_id", "subject_id", "shard", "rank_within_study",
                                          "initial_primary_candidate")},
                     **h, "manifest_bytes": manifest[r["shard"]]["bytes"],
                     "size_matches_manifest": "yes" if h["remote_bytes"] == manifest[r["shard"]]["bytes"] else "NO"})
    with open(PLAN_CSV, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    initial = [r for r in rows if r["initial_primary_candidate"] == "yes"]
    free = os.statvfs("/data1")
    print(json.dumps({
        "ranked_shards": len(rows), "http_status": collections.Counter(str(r["http"]) for r in rows),
        "size_mismatch_vs_manifest": sum(r["size_matches_manifest"] != "yes" for r in rows),
        "initial_110": len(initial), "initial_bytes": sum(r["remote_bytes"] for r in initial),
        "all_ranked_bytes": sum(r["remote_bytes"] for r in rows if r["remote_bytes"] > 0),
        "data1_free_bytes": free.f_bavail * free.f_frsize,
    }, indent=1, default=str))


# --------------------------------------------------------------------------------------------
def multipart_etag_ok(path: Path, etag: str, size: int) -> str:
    """Plain ETag = MD5; multipart '<md5>-N' is tried for part sizes consistent with N."""
    if not etag:
        return "no etag"
    if "-" not in etag:
        md5 = hashlib.md5()
        with open(path, "rb") as handle:
            while block := handle.read(1 << 24):
                md5.update(block)
        return "md5 match" if md5.hexdigest() == etag else "MD5 MISMATCH"
    digest, parts = etag.split("-")
    parts = int(parts)
    mib = 1 << 20
    candidates = sorted({p * mib for p in (5, 8, 10, 16, 25, 32, 50, 64, 100, 128, 256, 512, 1024)} |
                        {-(-size // parts)})
    candidates = [p for p in candidates if (parts - 1) * p < size <= parts * p]
    for part in candidates:
        md5s = []
        with open(path, "rb") as handle:
            while block := handle.read(part):
                md5s.append(hashlib.md5(block).digest())
        if len(md5s) == parts and hashlib.md5(b"".join(md5s)).hexdigest() == digest:
            return f"multipart match (part {part // mib if part % mib == 0 else part} {'MiB' if part % mib == 0 else 'B'})"
    return f"multipart not verifiable (tried {len(candidates)} part sizes)"


def download(row: dict) -> dict:
    target = SHARDS / f"{row['shard']}.tar"
    partial = target.with_name(target.name + ".part")
    log = {"shard": row["shard"], "url": row["url"], "remote_bytes": int(row["remote_bytes"]), "etag": row["etag"]}
    if target.exists():
        return log | {"status": "already_complete", "local_bytes": target.stat().st_size}
    for attempt in range(1, 4):
        started = time.time()
        try:
            request = urllib.request.Request(row["url"], headers=UA)
            with urllib.request.urlopen(request, timeout=60) as response, open(partial, "wb") as out:
                while block := response.read(1 << 23):
                    out.write(block)
            size = partial.stat().st_size
            if size != int(row["remote_bytes"]) or size != int(row["manifest_bytes"]):
                raise IOError(f"size {size} != remote {row['remote_bytes']} / manifest {row['manifest_bytes']}")
            os.replace(partial, target)
            return log | {"status": "complete", "attempt": attempt, "local_bytes": size,
                          "seconds": round(time.time() - started, 1)}
        except Exception as error:  # noqa: BLE001
            partial.unlink(missing_ok=True)
            log["last_error"] = f"{type(error).__name__}: {error}"
            time.sleep(5 * attempt)
    return log | {"status": "failed"}


def integrity(shard: str, plan: dict) -> dict:
    path = SHARDS / f"{shard}.tar"
    return {"sha256_local": sha256_file(path), "etag_check": multipart_etag_ok(path, plan["etag"], path.stat().st_size)}


# --------------------------------------------------------------------------------------------
def qc_subject(shard: str, manifest: dict, config, sampler, min_patches: int) -> tuple[dict, list[dict]]:
    """Read one local shard with the repo's ShardReader; never touches the encoder."""
    from fmrifm.pretrain_data import ShardReader

    rec = manifest[shard]
    by_label = {run["run"]: run for run in rec["runs"]}
    reader = ShardReader()
    path = SHARDS / f"{shard}.tar"
    subject = {"shard": shard, "readable": "no", "error": ""}
    runs: list[dict] = []
    try:
        bundle = None
        for sample in reader.sample_stream(str(path)):
            meta = json.loads(sample["json"])
            decoded = reader.decode_sample(sample)
            if bundle is None:
                if decoded["_kind"] != "bundle":
                    raise ValueError("first sample is not a bundle")
                bundle = decoded
                layout = sampler.build_layout(bundle)
                subject.update({
                    "bundle_subject": meta.get("subject"), "bundle_split": meta.get("split"),
                    "bundle_space": meta.get("space"), "schema_version": meta.get("schema_version"),
                    "bold_shape": "x".join(map(str, meta.get("bold_shape", []))),
                    "bold_mm": meta.get("bold_mm"), "age": meta.get("age"), "sex": meta.get("sex"),
                    "n_inbrain_voxels": int(len(bundle["bold_idx"])),
                    "n_cortical_voxels": int(layout.bold_rows.sum()),
                    "cortical_patches": len(layout.bold_grid),
                    "patches_ge_min": "yes" if len(layout.bold_grid) >= min_patches else "no",
                })
                continue
            key = decoded["__key__"]
            label = key.split("__", 2)[2] if key.count("__") >= 2 else key
            listed = by_label.get(label)
            uri = listed["uri"] if listed else ""
            task = tca.bids_task(uri) if uri else meta.get("task", "")
            ent = run_entities(uri) if uri else {"session": "", "run": "", "filename": ""}
            frames = int(decoded["bold_values"].shape[1])
            runs.append({
                "shard": shard, "run_key": key, "run_label": label, "listed_in_manifest": "yes" if listed else "no",
                "source_uri": uri, "session": ent["session"], "bids_run": ent["run"], "bids_filename": ent["filename"],
                "bids_task_label": task, "json_task": meta.get("task"), "json_phase": meta.get("phase"),
                "rest_class": tca.rest_class(task) if task else "unknown",
                "tr_acq_manifest": listed.get("tr_acq") if listed else "",
                "json_tr": meta.get("tr"), "json_nyquist_tr": meta.get("nyquist_tr"),
                "json_n_frames": meta.get("n_frames"), "stored_frames": frames,
                "frames_consistent": "yes" if meta.get("n_frames") in (None, frames) else "NO",
                "full_16f_clips": frames // CLIP_FRAMES,
            })
        if bundle is None:
            raise ValueError("empty shard")
        if subject["bundle_subject"] != shard:
            raise ValueError(f"bundle subject {subject['bundle_subject']!r} != shard {shard!r}")
        subject["readable"] = "yes"
    except Exception as error:  # noqa: BLE001
        subject["error"] = f"{type(error).__name__}: {error}"
    subject["stored_runs"] = len(runs)
    subject["listed_runs"] = len(rec["runs"])
    eligible = [r for r in runs if r["rest_class"] == "rest_plain"]
    # Pre-registered rule: lexicographic (session, BIDS run entity), filename as final tie-break.
    eligible.sort(key=lambda r: (r["session"], r["bids_run"], r["bids_filename"]))
    for i, r in enumerate(eligible):
        r["eligible_plain_rest"] = "yes"
        r["selected_by_rule"] = "yes" if i == 0 else "no"
    for r in runs:
        r.setdefault("eligible_plain_rest", "no")
        r.setdefault("selected_by_rule", "no")
    chosen = eligible[0] if eligible else None
    subject.update({
        "n_stored_plain_rest_runs": len(eligible),
        "selected_run_key": chosen["run_key"] if chosen else "",
        "selected_frames": chosen["stored_frames"] if chosen else 0,
        "selected_clips": chosen["full_16f_clips"] if chosen else 0,
        "all_plain_rest_frames": sum(r["stored_frames"] for r in eligible),
        "all_plain_rest_clips": sum(r["full_16f_clips"] for r in eligible),
    })
    reason = ""
    if subject["readable"] != "yes":
        reason = "shard unreadable/corrupt"
    elif not eligible:
        reason = "no stored plain-rest run"
    elif chosen["full_16f_clips"] < 1:
        reason = "selected run has no full 16-frame clip"
    elif subject["patches_ge_min"] != "yes":
        reason = f"cortical patches < {min_patches} (loader skip)"
    subject["valid"] = "yes" if not reason else "no"
    subject["invalid_reason"] = reason
    return subject, runs


def load_state() -> dict:
    return json.loads(STATE_JSON.read_text()) if STATE_JSON.exists() else {"subjects": {}, "downloads": {},
                                                                           "replacements": []}


def save_state(state: dict) -> None:
    STATE_JSON.write_text(json.dumps(state, indent=1, default=str))


def cmd_fetch(args) -> None:
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import build_sampler

    if RAW.exists() and not MARKER.exists():
        sys.exit(f"{RAW} exists and was not created by this script; refusing to touch it")
    if not RAW.exists():
        SHARDS.mkdir(parents=True)
        MARKER.write_text(dt.datetime.now().isoformat())
    config = parse_config(["--config", str(REPO / "configs/model.yaml")])
    sampler = build_sampler(config)
    min_patches = config.data.context_patches + config.data.target_patches
    manifest = load_manifest()
    plan = {r["shard"]: r for r in csv.DictReader(open(PLAN_CSV))}
    ranking = read_ranking()
    by_study = collections.defaultdict(list)
    for r in sorted(ranking, key=lambda r: int(r["rank_within_study"])):
        by_study[r["study_id"]].append(r)
    state = load_state()

    while True:
        # Current selection: walk each study's ranking, skipping subjects already found invalid.
        todo = []
        for study, ranked in by_study.items():
            chosen = [r for r in ranked if state["subjects"].get(r["shard"], {}).get("valid") != "no"][:PER_STUDY]
            todo += [r for r in chosen if r["shard"] not in state["subjects"]]
        if not todo:
            break
        need = sum(int(plan[r["shard"]]["remote_bytes"]) for r in todo)
        free = os.statvfs("/data1")
        if free.f_bavail * free.f_frsize < 2 * need:
            sys.exit(f"not enough space on /data1 for {need} bytes x2")
        print(f"[fetch] downloading {len(todo)} shards, {need / 1e9:.2f} GB", flush=True)
        with cf.ThreadPoolExecutor(args.workers) as pool:
            for log in pool.map(lambda r: download(plan[r["shard"]]), todo):
                state["downloads"][log["shard"]] = log
                print(f"[fetch] {log['shard']}: {log['status']}", flush=True)
        save_state(state)
        for r in todo:
            shard = r["shard"]
            if state["downloads"][shard]["status"] not in ("complete", "already_complete"):
                subj = {"shard": shard, "valid": "no", "invalid_reason": "shard unavailable (download failed)"}
                runs = []
            else:
                state["downloads"][shard].update(integrity(shard, plan[shard]))
                subj, runs = qc_subject(shard, manifest, config, sampler, min_patches)
            subj.update({"study_id": r["study_id"], "subject_id": r["subject_id"],
                         "rank_within_study": int(r["rank_within_study"]), "ranking_sha256": r["ranking_sha256"]})
            state["subjects"][shard] = subj | {"runs": runs}
            if subj["valid"] == "no":
                state["replacements"].append({"study_id": r["study_id"], "subject_id": r["subject_id"],
                                              "shard": shard, "rank": int(r["rank_within_study"]),
                                              "reason": subj["invalid_reason"]})
            print(f"[qc] {shard}: valid={subj['valid']} {subj.get('invalid_reason', '')}", flush=True)
        save_state(state)
    print("[fetch] selection stable")


# --------------------------------------------------------------------------------------------
def cmd_report(args) -> None:
    state = load_state()
    manifest = load_manifest()
    plan = {r["shard"]: r for r in csv.DictReader(open(PLAN_CSV))}
    ranking = read_ranking()
    by_study = collections.defaultdict(list)
    for r in sorted(ranking, key=lambda r: int(r["rank_within_study"])):
        by_study[r["study_id"]].append(r)
    feas = {r["accession"]: r for r in csv.DictReader(open(ART / "b31_evaluation_feasibility.csv"))}
    cache = SOURCES / "openneuro_sidecars"
    selected, run_rows, replacements = [], [], []
    for study, ranked in sorted(by_study.items()):
        chosen = [r for r in ranked if state["subjects"].get(r["shard"], {}).get("valid") == "yes"][:PER_STUDY]
        for r in ranked:
            s = state["subjects"].get(r["shard"])
            if s and s["valid"] == "no":
                replacements.append(s)
        study_sessions = sorted({run["session"] for r in ranked if r["shard"] in state["subjects"]
                                 for run in state["subjects"][r["shard"]]["runs"] if run["session"]})
        for r in chosen:
            s = state["subjects"][r["shard"]]
            run = next(x for x in s["runs"] if x["selected_by_rule"] == "yes")
            sidecar, source = tca.resolve_sidecar(cache, tca.sidecar_keys(run["source_uri"], run["bids_task_label"]), False)
            sidecar = sidecar or {}
            dl = state["downloads"][r["shard"]]
            sessions = sorted({x["session"] for x in s["runs"] if x["session"]})
            nonordinal = sorted({x for x in study_sessions if not ORDINAL_SESSION.match(x)})
            selected.append({
                "study_id": study, "subject_id": r["subject_id"], "shard": r["shard"],
                "rank_within_study": r["rank_within_study"], "ranking_sha256": r["ranking_sha256"],
                "ranking_hash_input": r["hash_input"],
                "selected_run_key": run["run_key"], "selected_bids_filename": run["bids_filename"],
                "selected_session": run["session"], "selected_bids_run": run["bids_run"],
                "rest_task_label": run["bids_task_label"], "rest_class": run["rest_class"],
                "TaskName": sidecar.get("TaskName"), "sidecar_source": source,
                "n_stored_plain_rest_runs": s["n_stored_plain_rest_runs"],
                "tr_acq_original": run["tr_acq_manifest"], "tr_sidecar": sidecar.get("RepetitionTime"),
                "stored_tr": run["json_tr"], "selected_frames": run["stored_frames"],
                "selected_full_16f_clips": run["full_16f_clips"],
                "all_plain_rest_frames": s["all_plain_rest_frames"], "all_plain_rest_clips": s["all_plain_rest_clips"],
                "cortical_patches": s["cortical_patches"], "n_cortical_voxels": s["n_cortical_voxels"],
                "scanner_manufacturer": sidecar.get("Manufacturer"), "scanner_model": sidecar.get("ManufacturersModelName"),
                "field_strength": sidecar.get("MagneticFieldStrength"),
                "subject_sessions": ";".join(sessions), "study_multi_session": "yes" if len(study_sessions) > 1 else "no",
                "study_session_labels": ";".join(study_sessions),
                "study_nonordinal_session_labels_flag": ";".join(nonordinal),
                "known_sibling_collection_flag": SIBLING_FLAGS.get(study, ""),
                "study_license": feas[study]["study_license"],
                "study_train_subjects_747h": feas[study]["train_subjects_747h"],
                "study_train_subjects_22373h": feas[study]["train_subjects_22373h"],
                "local_path": str(SHARDS / f"{r['shard']}.tar"), "local_bytes": dl.get("local_bytes"),
                "remote_bytes": dl.get("remote_bytes"), "etag": dl.get("etag"), "etag_check": dl.get("etag_check"),
                "sha256_local": dl.get("sha256_local"),
            })
            for x in s["runs"]:
                run_rows.append({"study_id": study, "subject_id": r["subject_id"], **x})
    for s in state["subjects"].values():
        if s["shard"] not in {x["shard"] for x in selected}:
            for x in s["runs"]:
                run_rows.append({"study_id": s["study_id"], "subject_id": s["subject_id"], **x,
                                 "note": "not in final cohort" + (f" ({s['invalid_reason']})" if s.get("invalid_reason") else "")})
    for name, rows in ((SELECTED_CSV, selected), (RUN_QC_CSV, run_rows)):
        fields = list(dict.fromkeys(k for row in rows for k in row))
        with open(name, "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    # Replacement log: original subject, reason, the subject that took its slot.
    rep_rows = []
    for study, ranked in sorted(by_study.items()):
        final = [x["subject_id"] for x in selected if x["study_id"] == study]
        tested = [r for r in ranked if r["shard"] in state["subjects"]]
        initial = [r["subject_id"] for r in ranked[:PER_STUDY]]
        incoming = [s for s in final if s not in initial]
        for bad in [r for r in tested if state["subjects"][r["shard"]]["valid"] == "no"]:
            rep_rows.append({"study_id": study, "original_subject": bad["subject_id"], "original_rank": bad["rank_within_study"],
                             "reason": state["subjects"][bad["shard"]]["invalid_reason"],
                             "replacement_subject": incoming.pop(0) if incoming else "NONE AVAILABLE"})
    with open(REPLACE_CSV, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["study_id", "original_subject", "original_rank", "reason",
                                                    "replacement_subject"])
        writer.writeheader()
        writer.writerows(rep_rows)

    frames = [x["selected_frames"] for x in selected]
    clips = [x["selected_full_16f_clips"] for x in selected]

    def dist(values):
        q = statistics.quantiles(values, n=20, method="inclusive")
        return {"min": min(values), "p5": q[0], "median": statistics.median(values), "p95": q[-1], "max": max(values),
                "mean": statistics.mean(values)}

    per_study = collections.Counter(x["study_id"] for x in selected)
    before = json.loads(BASELINE_JSON.read_text())
    after = protected_hashes()
    du = sum(p.stat().st_size for p in SHARDS.glob("*.tar"))
    partial = sorted(p.name for p in SHARDS.glob("*.part"))
    downloaded = [d for d in state["downloads"].values() if d["status"] in ("complete", "already_complete")]
    checks = [
        ("22 studies with 5 valid subjects", len(per_study) == 22 and set(per_study.values()) == {PER_STUDY},
         dict(per_study)),
        ("110 subjects selected", len(selected) == 110, len(selected)),
        ("no partial files left", not partial, partial),
        ("every downloaded shard: local size == remote size == manifest bytes",
         all(d["local_bytes"] == d["remote_bytes"] == manifest[d["shard"]]["bytes"] for d in downloaded), ""),
        ("every selected subject's run is plain rest", all(x["rest_class"] == "rest_plain" for x in selected), ""),
        ("every selected subject has >= 1 full clip", all(x["selected_full_16f_clips"] >= 1 for x in selected), ""),
        ("every selected subject has >= 128 cortical patches",
         all(int(x["cortical_patches"]) >= 128 for x in selected), ""),
        ("stored frames == run json n_frames for every QC'd run",
         all(r.get("frames_consistent") == "yes" for r in run_rows), ""),
        ("selected bundle split == train (b31 shards are stored under train/)",
         all(state["subjects"][x["shard"]].get("bundle_split") == "train" for x in selected),
         collections.Counter(state["subjects"][x["shard"]].get("bundle_split") for x in selected)),
        ("protected artifacts unchanged (sha256 before rank vs now)", before == after,
         sorted(set(before) ^ set(after)) or [k for k in before if before[k] != after.get(k)]),
    ]
    payload = {
        "generated": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        "repo_commit": os.popen(f"git -C {REPO} rev-parse HEAD").read().strip(),
        "access": {"method": "anonymous HTTPS GET/HEAD", "host": HOST, "prefix": B31_PREFIX,
                   "credentials": "none; no AWS profile created or used"},
        "ranking": {"salt": SALT, "hash_input_format": "<study_id>|<subject_id>|" + SALT,
                    "subject_id_format": "BIDS subject directory as in the ReadyNeuro manifest (e.g. sub-0087)",
                    "eligibility": "b31 shard with >=1 listed rest_plain run (b31_task_control_audit.REST_RULES)"},
        "run_rule": "first stored rest_plain run by lexicographic (session, BIDS run entity, filename)",
        "checks": [(n, bool(ok), d) for n, ok, d in checks],
        "studies": len(per_study), "subjects": len(selected),
        "replacements": rep_rows,
        "subjects_tested": len(state["subjects"]),
        "downloaded_shards": len(downloaded),
        "downloaded_bytes": sum(d["local_bytes"] for d in downloaded),
        "disk_bytes_raw_dir": du,
        "frames_selected_run": dist(frames), "clips_selected_run": dist(clips),
        "clips_all_plain_rest_runs": dist([x["all_plain_rest_clips"] for x in selected]),
        "clips_per_study_min": {s: min(x["selected_full_16f_clips"] for x in selected if x["study_id"] == s)
                                for s in sorted(per_study)},
        "cortical_patches": dist([int(x["cortical_patches"]) for x in selected]),
        "etag_checks": collections.Counter(str(d.get("etag_check")) for d in downloaded),
        "k_coverage": {k: sum(c >= k for c in clips) for k in (5, 8, 10, 12, 15, 18, 20, 25, 30)},
        "protected_sha256": before,
    }
    CHECKS_JSON.write_text(json.dumps(payload, indent=1, default=str))
    failed = [c for c in checks if not c[1]]
    print(f"{len(checks)} checks, {len(failed)} failed")
    for n, ok, d in checks:
        print(("PASS " if ok else "FAIL ") + n + (f" [{d}]" if not ok or isinstance(d, (int, str)) else ""))
    print(json.dumps({k: payload[k] for k in ("studies", "subjects", "replacements", "subjects_tested",
                                              "downloaded_bytes", "disk_bytes_raw_dir", "frames_selected_run",
                                              "clips_selected_run", "clips_all_plain_rest_runs", "cortical_patches",
                                              "etag_checks", "k_coverage", "clips_per_study_min")}, indent=1, default=str))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("rank")
    sub.add_parser("plan")
    fetch = sub.add_parser("fetch")
    fetch.add_argument("--workers", type=int, default=4)
    sub.add_parser("report")
    args = parser.parse_args(argv)
    {"rank": cmd_rank, "plan": cmd_plan, "fetch": cmd_fetch, "report": cmd_report}[args.cmd](args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
