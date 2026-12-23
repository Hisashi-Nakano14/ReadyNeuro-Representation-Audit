#!/usr/bin/env python
"""ext1 acquisition (R2 cohort + fetch manifest; R4 fetch / verify / preprocess). Prereg: artifacts/ext1_prereg_plan_v1.md
(tag ext1-prereg-freeze-v1). No image is fetched by `cohort`; `fetch` and `preprocess` are started by the user.

  # R2 (CC; ReadyNeuro build venv for the BIDS-name parser): file listings with ETags, participants, cohort + manifest
  /data1/test/readyneuro/tools/ext1/readyneuro_venv/bin/python scripts/ext1_acquisition_v1.py cohort
  # fetch only (user; retries failed files up to 5 rounds; then verifies size + ETag)
  ... ext1_acquisition_v1.py fetch --i-am-the-user-starting-a-long-job
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
ROOT = Path("/data1/test/readyneuro/ext1")
RAW_ROOT = ROOT / "raw"                     # mirror: RAW_ROOT/openneuro.org/<ds>/<bucket key> (bucket layout)
MIRROR = RAW_ROOT / "openneuro.org"
META = ROOT / "metadata"
LOGS = ROOT / "logs"
COHORT_CSV = ART / "ext1_cohort_subjects_v1.csv"
MANIFEST_CSV = ART / "ext1_fetch_manifest_v1.csv"
FETCH_REPORT = ROOT / "fetch_verification_v1.csv"
FETCH_DONE = ROOT / "FETCH_COMPLETE.json"
READYNEURO = Path("/data1/test/readyneuro/sources/ReadyNeuro")
STUDIES = ["ds008579", "ds008985", "ds008765", "ds004665", "ds008919", "ds009062", "ds008557", "ds008942", "ds008844", "ds008507"]
TAG = "ext1-prereg-freeze-v1"
GUARD = "--i-am-the-user-starting-a-long-job"
S3 = "https://s3.amazonaws.com/openneuro.org"
UA = "metadata-audit-client"
NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
MAX_ROUNDS = 5
FORBIDDEN = [Path("/data1/test/readyneuro/raw"), Path("/data1/test/readyneuro/embeddings"),
             Path("/data1/test/readyneuro/baselines"), Path("/data1/test/readyneuro/ext1_pilot")]


def _inside(p: Path, root: Path) -> bool:
    p, root = p.resolve(), root.resolve()
    return p == root or root in p.parents


def assert_safe(p: Path):
    for f in FORBIDDEN:
        if _inside(p, f) or _inside(f, p):
            sys.exit(f"refusing: {p} overlaps {f}")


def require_tag():
    out = subprocess.run(["git", "-C", str(REPO), "tag", "-l", TAG], capture_output=True, text=True).stdout.strip()
    if out != TAG:
        sys.exit(f"refusing: tag {TAG} does not exist")


# ----------------------------------------------------------------------------- pure (unit-tested)
def etag_kind(etag: str) -> str:
    """S3 ETag of openneuro.org objects: single-part = 32 hex (the MD5), multipart = 32 hex + '-' + part count."""
    e = etag.strip('"')
    if re.fullmatch(r"[0-9a-f]{32}", e):
        return "md5"
    if re.fullmatch(r"[0-9a-f]{32}-\d+", e):
        return "multipart"
    return "unknown"


def multipart_etag(path: Path, part_size: int) -> str:
    md5s, n = [], 0
    with open(path, "rb") as f:
        while chunk := f.read(part_size):
            md5s.append(hashlib.md5(chunk).digest())
            n += 1
    return hashlib.md5(b"".join(md5s)).hexdigest() + f"-{n}"


def verify_file(path: Path, size: int, etag: str) -> dict:
    """Accept only: size equal AND (single-part: MD5 == ETag) or (multipart: some standard part size reproduces the
    ETag, including its part count). Anything else (unknown ETag form, absent file, partial) fails."""
    out = {"exists": path.exists(), "size_ok": False, "etag_kind": etag_kind(etag), "etag_ok": False, "detail": "",
           "sha256": "", "ok": False}
    if not out["exists"]:
        out["detail"] = "absent"
        return out
    out["size_ok"] = path.stat().st_size == int(size)
    e = etag.strip('"')
    if out["etag_kind"] == "md5":
        h = hashlib.md5()
        with open(path, "rb") as f:
            for b in iter(lambda: f.read(1 << 22), b""):
                h.update(b)
        out["etag_ok"] = h.hexdigest() == e
        out["detail"] = "md5 match" if out["etag_ok"] else "md5 mismatch"
    elif out["etag_kind"] == "multipart":
        n_parts = int(e.split("-")[1])
        for mib in (8, 16, 5, 32, 50, 64, 100, 128, 10, 15, 25):
            ps = mib << 20
            if -(-int(size) // ps) != n_parts:
                continue
            if multipart_etag(path, ps) == e:
                out["etag_ok"], out["detail"] = True, f"multipart match (part {mib} MiB)"
                break
        else:
            out["detail"] = "multipart not reproduced with standard part sizes"
    else:
        out["detail"] = f"unknown etag form {etag!r}"
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    out["sha256"] = h.hexdigest()
    out["ok"] = bool(out["size_ok"] and out["etag_ok"])
    return out


# ----------------------------------------------------------------------------- listing
def _get(url: str, attempts: int = 5) -> bytes | None:
    for i in range(attempts):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=90) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            time.sleep(2 * (i + 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"failed: {url}")


def s3_list(prefix: str, delimiter: str | None = None):
    keys, prefixes, token = [], [], None
    while True:
        q = {"list-type": "2", "prefix": prefix}
        if delimiter:
            q["delimiter"] = delimiter
        if token:
            q["continuation-token"] = token
        root = ET.fromstring(_get(f"{S3}?{urllib.parse.urlencode(q)}"))
        for c in root.findall(NS + "Contents"):
            keys.append({"key": c.find(NS + "Key").text, "bytes": int(c.find(NS + "Size").text),
                         "etag": c.find(NS + "ETag").text.strip('"'), "last_modified": c.find(NS + "LastModified").text})
        prefixes += [p.find(NS + "Prefix").text for p in root.findall(NS + "CommonPrefixes")]
        if root.find(NS + "IsTruncated").text != "true":
            return keys, prefixes
        token = root.find(NS + "NextContinuationToken").text


def list_study(ds: str) -> dict:
    p = META / ds / "listing.json"
    if p.exists():
        return json.loads(p.read_text())
    top, subs = s3_list(f"{ds}/", "/")
    keys = list(top)
    for s in subs:
        if s.split("/")[1].startswith("sub-"):
            keys += s3_list(s)[0]
    obj = {"accession": ds, "listed": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "keys": keys}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj))
    return obj


def snapshot(ds: str) -> dict:
    q = {"query": f'{{ dataset(id: "{ds}") {{ latestSnapshot {{ tag created hexsha }} }} }}'}
    req = urllib.request.Request("https://openneuro.org/crn/graphql", data=json.dumps(q).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["data"]["dataset"]["latestSnapshot"]


# ----------------------------------------------------------------------------- R2
def cmd_cohort():
    require_tag()
    sys.path.insert(0, str(READYNEURO / "src"))
    from readyneuro.openneuro import _is_bids_file, _parse_bids_name

    import ext1_unseen_feasibility_v1 as audit

    if COHORT_CSV.exists() or MANIFEST_CSV.exists():
        sys.exit("cohort outputs exist; R2 runs once")
    subjects, files, versions, notes = [], [], {}, {}
    for ds in STUDIES:
        L = list_study(ds)
        versions[ds] = snapshot(ds)
        bykey = {k["key"]: k for k in L["keys"]}
        for meta_name in ("participants.tsv", "participants.json", "dataset_description.json"):
            k = f"{ds}/{meta_name}"
            if k in bykey:
                files.append({"study": ds, "subject": "", "role": "dataset_metadata", **bykey[k]})
                body = _get(f"{S3}/{k}")
                (META / ds / meta_name).write_bytes(body)
        table, meta, status = None, {}, "participants.tsv absent"
        tsv = META / ds / "participants.tsv"
        if tsv.exists():
            rows = list(csv.DictReader(tsv.read_text(encoding="utf-8-sig", errors="replace").splitlines(), delimiter="\t"))
            idcol = next((c for c in rows[0] if c and c.strip().lower() in ("participant_id", "bids_id")), None) if rows else None
            if idcol:
                table = {}
                for r in rows:
                    pid = (r.get(idcol) or "").strip()
                    if pid and not pid.startswith("sub-"):
                        pid = f"sub-{pid}"
                    if pid:
                        table[pid] = r
                status = "ok"
            pj = META / ds / "participants.json"
            if pj.exists():
                try:
                    meta = json.loads(pj.read_text(encoding="utf-8-sig"))
                except ValueError:
                    meta = {}
        col = audit.sex_column(table) if table else None
        levels = (next((v for k, v in meta.items() if col and k.strip().lower() == col.strip().lower() and isinstance(v, dict)), {})
                  or {}).get("Levels") if col else None
        # per-subject files (raw BIDS only)
        by_sub = {}
        for k in L["keys"]:
            parts = k["key"].split("/")
            if len(parts) >= 3 and parts[1].startswith("sub-") and _is_bids_file(k["key"]):
                by_sub.setdefault(parts[1], []).append(k)
        sidecars = [k for k in L["keys"] if k["key"].endswith("bold.json") and _is_bids_file(k["key"])]
        for sub, ks in sorted(by_sub.items()):
            sex = audit.norm_sex(table.get(sub, {}).get(col), levels) if (table and col) else None
            t1s = sorted(k["key"] for k in ks if re.search(r"_T1w\.nii[^/]*$", k["key"].rsplit("/", 1)[-1]))
            rest = sorted(k["key"] for k in ks if re.search(r"/func/[^/]*_bold\.nii(\.gz)?$", k["key"])
                          and audit.is_rest_plain(audit.task_label(k["key"])))
            has_t1_anat = any("/anat/" in k["key"] and re.search(r"_T1w\.nii(\.gz)?$", k["key"]) for k in ks)
            eligible = sex in ("F", "M") and bool(rest) and has_t1_anat
            subjects.append({"study": ds, "subject": sub, "sex": sex or "", "n_rest_plain": len(rest),
                             "t1_builder_choice": t1s[0] if t1s else "", "eligible": eligible})
            if not eligible:
                continue
            files.append({"study": ds, "subject": sub, "role": "t1w", **bykey[t1s[0]]})
            need_json = set()
            for r in rest:
                files.append({"study": ds, "subject": sub, "role": "rest_bold", **bykey[r]})
                parsed = _parse_bids_name(re.sub(r"\.nii(\.gz)?$", ".json", r.rsplit("/", 1)[-1]))
                rdir = r.rsplit("/", 1)[0]
                for sc in sidecars:
                    sdir, sname = sc["key"].rsplit("/", 1)
                    if not rdir.startswith(sdir):          # same or ancestor directory (inheritance)
                        continue
                    cand = _parse_bids_name(sname)
                    if parsed and cand and cand[1] == parsed[1] and all(parsed[0].get(a) == b for a, b in cand[0].items()):
                        need_json.add(sc["key"])
            for sc in sorted(need_json):
                files.append({"study": ds, "subject": sub if f"/{sub}/" in sc else "", "role": "bold_sidecar", **bykey[sc]})
    # de-duplicate dataset-level sidecars shared across subjects
    seen, manifest = set(), []
    for f in files:
        if f["key"] in seen:
            continue
        seen.add(f["key"])
        manifest.append({"study": f["study"], "subject": f["subject"], "role": f["role"], "key": f["key"], "bytes": f["bytes"],
                         "etag": f["etag"], "etag_kind": etag_kind(f["etag"]), "last_modified": f["last_modified"],
                         "local_path": str(MIRROR / f["key"])})
    with open(COHORT_CSV, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(subjects[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(subjects)
    with open(MANIFEST_CSV, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(manifest[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(manifest)
    (ART / "ext1_dataset_versions_v1.json").write_text(json.dumps(versions, indent=1))
    summ = {}
    for ds in STUDIES:
        el = [s for s in subjects if s["study"] == ds and s["eligible"]]
        summ[ds] = {"eligible_F": sum(s["sex"] == "F" for s in el), "eligible_M": sum(s["sex"] == "M" for s in el),
                    "bytes": sum(int(m["bytes"]) for m in manifest if m["study"] == ds),
                    "snapshot": versions[ds]["tag"], "snapshot_created": versions[ds]["created"]}
    print(json.dumps(summ, indent=1))
    print("total eligible", sum(s["eligible"] for s in subjects), "files", len(manifest),
          "GB", round(sum(int(m["bytes"]) for m in manifest) / 1e9, 2),
          "etag kinds", {k: sum(m["etag_kind"] == k for m in manifest) for k in ("md5", "multipart", "unknown")})


# ----------------------------------------------------------------------------- R4: fetch (user)
def _download(row: dict) -> str:
    dest = Path(row["local_path"])
    if dest.exists() and dest.stat().st_size == int(row["bytes"]):
        return "skip (complete)"
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    if tmp.exists():
        tmp.unlink()                              # partial files are fetched again from the start
    url = f"{S3}/{urllib.parse.quote(row['key'])}"
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r, open(tmp, "wb") as f:
        for b in iter(lambda: r.read(1 << 22), b""):
            f.write(b)
    if tmp.stat().st_size != int(row["bytes"]):
        raise IOError(f"size {tmp.stat().st_size} != {row['bytes']}")
    tmp.rename(dest)
    return "fetched"


def cmd_fetch(argv):
    require_tag()
    if GUARD not in argv:
        sys.exit(f"refusing to run: long job; the user starts it with {GUARD}")
    fetch_manifest(MANIFEST_CSV, FETCH_REPORT, FETCH_DONE, "ext1-fetch")


def fetch_manifest(manifest: Path, report: Path, done_marker: Path, tag: str):
    assert_safe(ROOT)
    LOGS.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(open(manifest)))
    total = sum(int(r["bytes"]) for r in rows)
    print(f"[{tag}] {len(rows)} files, {total/1e9:.1f} GB -> {MIRROR}", flush=True)
    if done_marker.exists():
        done_marker.rename(done_marker.with_name(f"{done_marker.stem}.{time.strftime('%Y%m%dT%H%M%S')}.json"))
    pending = rows
    for rnd in range(1, MAX_ROUNDS + 1):
        failed = []

        def one(r):
            try:
                return r, _download(r), ""
            except Exception as e:                # noqa: BLE001 -- retried in the next round
                return r, "failed", f"{type(e).__name__}: {e}"
        with ThreadPoolExecutor(8) as pool:
            for i, (r, st, err) in enumerate(pool.map(one, pending), 1):
                if st == "failed":
                    failed.append(r)
                    print(f"[{tag}] round {rnd} FAILED {r['key']} {err}", flush=True)
                if i % 200 == 0:
                    print(f"[{tag}] round {rnd} {i}/{len(pending)} {time.strftime('%H:%M:%S')}", flush=True)
        print(f"[{tag}] round {rnd} done: {len(pending) - len(failed)} ok, {len(failed)} failed", flush=True)
        if not failed:
            break
        pending = failed
        time.sleep(30)
    # verification (size + ETag; forms checked against what S3 returns)
    print(f"[{tag}] verifying size and ETag", flush=True)
    with ThreadPoolExecutor(8) as pool:
        ver = list(pool.map(lambda r: {**r, **verify_file(Path(r["local_path"]), int(r["bytes"]), r["etag"])}, rows))
    if report.exists():
        report.rename(report.with_name(f"{report.stem}.{time.strftime('%Y%m%dT%H%M%S')}.csv"))
    cols = list(ver[0].keys())
    with open(report, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=cols, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(ver)
    n_ok = sum(bool(v.get("ok")) for v in ver)
    done_marker.write_text(json.dumps({"finished": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": len(ver), "ok": n_ok,
                                      "report": str(report)}, indent=1))
    print(f"[{tag}] VERIFIED {n_ok} / {len(ver)} files OK; report {report}", flush=True)
    print(f"[{tag}] DONE", flush=True)


# ----------------------------------------------------------------------------- per-subject preprocessing (ReadyNeuro venv)
TOOLS = Path("/data1/test/readyneuro/tools/ext1")
SHARDS_ROOT = ROOT / "build" / "shards"
WORK = ROOT / "build" / "work"


def build_item(ds: str, sub: str, raw_root: Path) -> dict | None:
    """The work item the builder's discover() would emit if the bucket held only the fetched files: the builder's
    own functions, in subject_files() order (sort -> min_frames -> max_runs -> func_<task>_<i>; first sorted T1w;
    FOV check; run_tr with BIDS inheritance; participants_meta). Paths are read relative to raw_root, the mirror of
    the bucket layout (openneuro.org/<ds>/...)."""
    import fsspec
    import yaml

    sys.path.insert(0, str(READYNEURO / "src"))
    from readyneuro import openneuro as src
    from readyneuro.builder.discover.openneuro import _staged_name

    cfg = yaml.safe_load((READYNEURO / "dataset_configs" / "openneuro.yaml").read_text())
    os.chdir(raw_root)
    fs = fsspec.filesystem("file")
    label = sub.removeprefix("sub-")
    base = f"openneuro.org/{ds}/{sub}"
    files = [str(Path(p).relative_to(raw_root)) for p in fs.glob(str(raw_root / base) + "/**")]
    t1s = sorted(f for f in files if re.search(r"_T1w\.nii[^/]*$", f) and src._is_bids_file(f))
    bolds = sorted(f for f in files if re.search(r"_bold\.nii[^/]*$", f) and src._is_bids_file(f))
    bolds = [b for b in bolds if src._usable_run(b, int(cfg["min_frames"]), fs)][: int(cfg["max_runs_per_subject"])]
    t1 = t1s[0] if t1s else None
    if t1 is not None and not src.is_wholebrain_t1(t1, float(cfg["min_fov_mm"]), fs=fs):
        t1 = None
    if t1 is None or not bolds:
        return None
    runs = [{"idx": i, "run": f"func_{src._task_of(b)}_{i}", "name": _staged_name(f"run-{i:02d}_bold", b),
             "uri": str(raw_root / b), "tr_acq": src.run_tr(b, fs=fs)} for i, b in enumerate(bolds)]
    return {"key": src.work_key(ds, label),
            "deliverables": [{"kind": "pretrain_tar", "space": "native", "split": cfg.get("split", "train")}],
            "sources": {"t1": {"name": _staged_name("T1w", t1), "uri": str(raw_root / t1)}, "runs": runs,
                        "meta": {"accession": ds, **src.participants_meta(ds, label, fs=fs)}}}


def preprocess_one(ds: str, sub: str, raw_root: Path, out_root: Path) -> dict:
    """One subject through the unchanged ReadyNeuro driver (its discover replaced by the item above)."""
    import dataclasses

    import yaml

    sys.path.insert(0, str(READYNEURO / "src"))
    from readyneuro.builder import driver, wrappers

    item = build_item(ds, sub, raw_root)
    if item is None:
        return {"study": ds, "subject": sub, "status": "not buildable (no T1w passing FOV or no usable BOLD)"}
    key = item["key"]
    cfg = yaml.safe_load((READYNEURO / "dataset_configs" / "openneuro.yaml").read_text())
    cfg.update({"subjects": [key], "results_dir": str(out_root / "work" / key / "results"),
                "scratch": str(out_root / "work" / key / "scratch"), "pretrain_root": str(out_root / "shards"),
                "out_profile": None, "workers": 1, "stage_ahead": 1, "batch_workers": 1, "download_workers": 2})
    core = wrappers.CORES["openneuro"]
    wrappers.CORES["openneuro"] = dataclasses.replace(core, discover=lambda c: [item])
    os.chdir(READYNEURO)
    driver.resolve_storage_options(cfg)
    shipped, failed = driver.run(cfg)
    return {"study": ds, "subject": sub, "key": key, "shipped": shipped, "failed": failed,
            "runs": [r["run"] for r in item["sources"]["runs"]], "item": item}


def cmd_preprocess_one(argv):
    """Internal: one subject (called by `preprocess` in a subprocess, or by R3). argv: ds sub raw_root out_root."""
    ds, sub, raw_root, out_root = argv[:4]
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    res = preprocess_one(ds, sub, Path(raw_root), Path(out_root))
    print("RESULT " + json.dumps({k: v for k, v in res.items() if k != "item"}), flush=True)
    sys.exit(0 if res.get("shipped") == 1 else 1)


# ----------------------------------------------------------------------------- R4: preprocess (user)
BUILD = ROOT / "build"
STATUS_CSV = BUILD / "preprocess_status.csv"
PRE_DONE = BUILD / "PREPROCESS_COMPLETE.json"
MAX_PROCS = 12
DEFAULT_PROCS = 10                           # user decision 2026-12-01
FETCH_REPORT_V2 = ROOT / "fetch_verification_v2.csv"
FETCH_DONE_V2 = ROOT / "FETCH_COMPLETE_V2.json"
WAIT_MAX_S = 36 * 3600                       # bounded wait for the fetch to finish
PY = TOOLS / "readyneuro_venv" / "bin" / "python"


def subject_env() -> dict:
    env = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
    env.update({"PATH": f"{TOOLS / 'bin'}:/usr/local/bin:/usr/bin:/bin", "TEMPLATEFLOW_HOME": str(TOOLS / "templateflow"),
                "FS_LICENSE": str(TOOLS / "freesurfer_license.txt"), "CUDA_VISIBLE_DEVICES": "",
                "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
                "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS": "1"})
    return env


def verified_subjects(report: Path) -> tuple[list[tuple[str, str]], list[dict]]:
    """Subjects whose own files AND their study's dataset-level files all passed size + ETag."""
    rows = list(csv.DictReader(open(report)))
    ok = {r["key"]: r.get("ok") == "True" for r in rows}
    by_study_level = {}
    by_subject = {}
    for r in rows:
        (by_subject.setdefault((r["study"], r["subject"]), []) if r["subject"] else by_study_level.setdefault(r["study"], [])).append(r["key"])
    good, bad = [], []
    for (ds, sub), keys in sorted(by_subject.items()):
        failing = [k for k in keys + by_study_level.get(ds, []) if not ok.get(k)]
        if failing:
            bad.append({"study": ds, "subject": sub, "failing_files": ";".join(failing[:5])})
        else:
            good.append((ds, sub))
    return good, bad


def shard_paths(key: str) -> tuple[Path, Path]:
    tar = BUILD / "shards" / "train" / "native" / f"{key}.tar"
    return tar, Path(str(tar) + ".done")


def prepare_subject(key: str) -> str:
    tar, done = shard_paths(key)
    if done.exists():
        return "complete"
    stamp = time.strftime("%Y%m%dT%H%M%S")
    moved = []
    if tar.exists():
        tar.rename(tar.with_name(f"{tar.name}.incomplete_{stamp}"))
        moved.append("tar")
    w = BUILD / "work" / key
    if w.exists():
        w.rename(w.with_name(f"{key}.incomplete_{stamp}"))
        moved.append("work")
    return "moved incomplete: " + ",".join(moved) if moved else "absent"


def run_subject(ds: str, sub: str) -> dict:
    key = f"{ds}__{sub.removeprefix('sub-')}"
    state = prepare_subject(key)
    if state == "complete":
        return {"study": ds, "subject": sub, "key": key, "status": "skipped (complete)", "seconds": 0, "error": ""}
    (BUILD / "logs").mkdir(parents=True, exist_ok=True)
    log = BUILD / "logs" / f"{key}.log"
    t0 = time.time()
    with open(log, "a") as fh:
        fh.write(f"=== start {time.strftime('%Y-%m-%dT%H:%M:%S%z')} prior={state}\n")
        fh.flush()
        rc = subprocess.run([str(PY), str(Path(__file__).resolve()), "preprocess-one", ds, sub, str(RAW_ROOT), str(BUILD)],
                            stdout=fh, stderr=subprocess.STDOUT, env=subject_env(), cwd=str(READYNEURO)).returncode
    secs = round(time.time() - t0, 1)
    _, done = shard_paths(key)
    ok = rc == 0 and done.exists()
    err = ""
    if not ok:
        tail = log.read_text(errors="replace").splitlines()[-40:]
        err = " | ".join(l for l in tail if "Error" in l or "failed" in l or "RESULT" in l)[-500:]
    return {"study": ds, "subject": sub, "key": key, "status": "ok" if ok else f"failed (rc={rc})", "seconds": secs, "error": err}


def _append_status(row: dict, attempt: int):
    new = not STATUS_CSV.exists()
    with open(STATUS_CSV, "a", newline="") as h:
        w = csv.DictWriter(h, fieldnames=["time", "attempt", "study", "subject", "key", "status", "seconds", "error"],
                           lineterminator="\n")
        if new:
            w.writeheader()
        w.writerow({"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "attempt": attempt, **row})


def cmd_preprocess(argv):
    require_tag()
    dry = "--dry-run" in argv
    if not dry and GUARD not in argv:
        sys.exit(f"refusing to run: long job; the user starts it with {GUARD}")
    procs = DEFAULT_PROCS
    for a in argv:
        if a.startswith("--max-procs="):
            procs = int(a.split("=", 1)[1])
    if not 1 <= procs <= MAX_PROCS:
        sys.exit(f"--max-procs must be 1..{MAX_PROCS}")
    assert_safe(BUILD)
    assert_safe(RAW_ROOT)
    for need in (PY, TOOLS / "freesurfer_8.2.0.sif", TOOLS / "freesurfer_license.txt", TOOLS / "bin" / "mri_synthseg"):
        if not need.exists():
            sys.exit(f"refusing: {need} missing")
    if not MANIFEST_V2.exists():
        sys.exit(f"refusing: {MANIFEST_V2} missing")
    cohort = [r for r in csv.DictReader(open(COHORT_CSV)) if r["eligible"] == "True"]
    print(f"[ext1-preprocess] cohort {len(cohort)} subjects; raw {MIRROR}; output {BUILD}; processes {procs} x 1 thread",
          flush=True)
    if dry:
        done = sum(shard_paths(f"{r['study']}__{r['subject'].removeprefix('sub-')}")[1].exists() for r in cohort)
        print(f"[ext1-preprocess] DRY-RUN: tag ok; guard not required for dry-run; already complete {done}; "
              f"v1 fetch marker {'present' if FETCH_DONE.exists() else 'absent (would wait up to 36 h)'}", flush=True)
        v2 = list(csv.DictReader(open(MANIFEST_V2)))
        have = sum(Path(r["local_path"]).exists() and Path(r["local_path"]).stat().st_size == int(r["bytes"]) for r in v2)
        print(f"[ext1-preprocess] DRY-RUN: then fetch v2 ({len(v2)} files, {sum(int(r['bytes']) for r in v2)/1e9:.1f} GB; "
              f"{have} already complete), verify, preprocess verified subjects with {procs} processes", flush=True)
        return
    t_wait = time.time()
    while not FETCH_DONE.exists():
        if time.time() - t_wait > WAIT_MAX_S:
            sys.exit("[ext1-preprocess] the fetch did not finish within 36 h; stopping")
        print(f"[ext1-preprocess] waiting for the v1 fetch to finish ({FETCH_DONE.name} absent) {time.strftime('%H:%M:%S')}", flush=True)
        time.sleep(300)
    print("[ext1-preprocess] v1 fetch finished; fetching the remaining v2 files", flush=True)
    fetch_manifest(MANIFEST_V2, FETCH_REPORT_V2, FETCH_DONE_V2, "ext1-fetch-v2")
    good, bad = verified_subjects(FETCH_REPORT_V2)
    BUILD.mkdir(parents=True, exist_ok=True)
    with open(BUILD / "not_verified_subjects.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=["study", "subject", "failing_files"], lineterminator="\n")
        w.writeheader()
        w.writerows(bad)
    print(f"[ext1-preprocess] fetch complete; verified subjects {len(good)}, skipped (not verified) {len(bad)}", flush=True)
    results = {}
    for attempt in (1, 2):                    # failed subjects are retried automatically once
        todo = good if attempt == 1 else [(r["study"], r["subject"]) for r in results.values() if r["status"].startswith("failed")]
        if not todo:
            break
        print(f"[ext1-preprocess] attempt {attempt}: {len(todo)} subjects", flush=True)
        with ThreadPoolExecutor(procs) as pool:
            for i, row in enumerate(pool.map(lambda s: run_subject(*s), todo), 1):
                results[row["key"]] = row
                _append_status(row, attempt)
                print(f"[ext1-preprocess] attempt {attempt} {i}/{len(todo)} {row['key']} {row['status']} {row['seconds']}s",
                      flush=True)
    n_ok = sum(r["status"] in ("ok", "skipped (complete)") for r in results.values())
    n_fail = sum(r["status"].startswith("failed") for r in results.values())
    PRE_DONE.write_text(json.dumps({"finished": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "verified_subjects": len(good),
                                    "not_verified": len(bad), "ok_or_complete": n_ok, "failed_after_retry": n_fail,
                                    "status_csv": str(STATUS_CSV)}, indent=1))
    print(f"[ext1-preprocess] {n_ok} ok/complete, {n_fail} failed after one retry, {len(bad)} not verified", flush=True)
    print("[ext1-preprocess] DONE", flush=True)


# ----------------------------------------------------------------------------- R2 v2: all runs (builder rule)
MANIFEST_V2 = ART / "ext1_fetch_manifest_v2.csv"
RUNS_V2 = ART / "ext1_run_selection_v2.csv"


def cmd_cohort_v2():
    """Fetch list v2 (R3 FAIL -> prereg B: no restriction): per eligible subject, the builder's own rule on the bucket
    listing: sort *_bold.nii* (raw BIDS) -> drop runs < min_frames (builder's 8 KB ranged header read, bold_frames)
    -> first max_runs_per_subject; plus the builder's T1w (first sorted *_T1w.nii*) and every applicable *_bold.json.
    v1 (rest + T1w) is kept unchanged; v2 contains all v1 files plus the others."""
    require_tag()
    sys.path.insert(0, str(READYNEURO / "src"))
    import yaml
    from readyneuro import openneuro as src
    from readyneuro.openneuro import _is_bids_file, _parse_bids_name

    if MANIFEST_V2.exists():
        sys.exit(f"{MANIFEST_V2} exists; runs once")
    cfg = yaml.safe_load((READYNEURO / "dataset_configs" / "openneuro.yaml").read_text())
    min_frames, max_runs = int(cfg["min_frames"]), int(cfg["max_runs_per_subject"])
    cohort = [r for r in csv.DictReader(open(COHORT_CSV)) if r["eligible"] == "True"]
    v1 = list(csv.DictReader(open(MANIFEST_CSV)))
    fs = src._fs()
    rows, runsel = {r["key"]: r for r in v1}, []
    for ds in STUDIES:
        L = json.loads((META / ds / "listing.json").read_text())["keys"]
        bykey = {k["key"]: k for k in L}
        sidecars = [k["key"] for k in L if k["key"].endswith("bold.json") and _is_bids_file(k["key"])]
        subs = [r["subject"] for r in cohort if r["study"] == ds]
        by_sub = {}
        for k in L:
            parts = k["key"].split("/")
            if len(parts) >= 3 and parts[1] in subs and _is_bids_file(k["key"]) and re.search(r"_bold\.nii[^/]*$", parts[-1]):
                by_sub.setdefault(parts[1], []).append(k["key"])

        def frames(key):
            try:
                return src.bold_frames(f"s3://openneuro.org/{key}", fs=fs)
            except src.UnreadableHeader:
                return None
        allb = sorted(b for v in by_sub.values() for b in v)
        with ThreadPoolExecutor(16) as pool:
            fr = dict(zip(allb, pool.map(frames, allb)))
        for sub in subs:
            bolds = sorted(by_sub.get(sub, []))
            usable = [b for b in bolds if fr.get(b) is not None and fr[b] >= min_frames]
            chosen = usable[:max_runs]
            for b in bolds:
                runsel.append({"study": ds, "subject": sub, "key": b, "frames": fr.get(b), "usable": b in usable,
                               "chosen": b in chosen, "rest_plain": __import__("ext1_unseen_feasibility_v1").is_rest_plain(
                                   __import__("ext1_unseen_feasibility_v1").task_label(b))})
            for b in chosen:
                if b not in rows:
                    rows[b] = {"study": ds, "subject": sub, "role": "bold", **{k: bykey[b][k] for k in ("key", "bytes", "etag", "last_modified")}}
                parsed = _parse_bids_name(re.sub(r"\.nii(\.gz)?$", ".json", b.rsplit("/", 1)[-1]))
                bdir = b.rsplit("/", 1)[0]
                for sc in sidecars:
                    sdir, sname = sc.rsplit("/", 1)
                    cand = _parse_bids_name(sname)
                    if bdir.startswith(sdir) and parsed and cand and cand[1] == parsed[1] and \
                            all(parsed[0].get(x) == y for x, y in cand[0].items()) and sc not in rows:
                        rows[sc] = {"study": ds, "subject": sub if f"/{sub}/" in sc else "", "role": "bold_sidecar",
                                    **{k: bykey[sc][k] for k in ("key", "bytes", "etag", "last_modified")}}
        print(f"[cohort-v2] {ds}: {len(subs)} subjects, {len(allb)} BOLD headers read", flush=True)
    out = []
    for r in rows.values():
        out.append({"study": r["study"], "subject": r["subject"], "role": r["role"], "key": r["key"], "bytes": r["bytes"],
                    "etag": r["etag"], "etag_kind": etag_kind(r["etag"]), "last_modified": r["last_modified"],
                    "local_path": str(MIRROR / r["key"]), "in_v1": r["key"] in {x["key"] for x in v1}})
    out.sort(key=lambda r: (r["study"], r["subject"], r["key"]))
    with open(MANIFEST_V2, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(out[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(out)
    with open(RUNS_V2, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(runsel[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(runsel)
    v1keys = {x["key"] for x in v1}
    rest_dropped = [r for r in runsel if r["rest_plain"] and not r["chosen"]]
    print(json.dumps({"files": len(out), "GB": round(sum(int(r["bytes"]) for r in out) / 1e9, 1),
                      "new_files": sum(r["key"] not in v1keys for r in out),
                      "new_GB": round(sum(int(r["bytes"]) for r in out if r["key"] not in v1keys) / 1e9, 1),
                      "bold_chosen": sum(r["chosen"] for r in runsel), "bold_unusable_lt50_or_unreadable": sum(not r["usable"] for r in runsel),
                      "bold_beyond_cap": sum(r["usable"] and not r["chosen"] for r in runsel),
                      "rest_plain_not_chosen": len(rest_dropped),
                      "subjects_without_chosen_rest": len({(r["study"], r["subject"]) for r in runsel} -
                                                          {(r["study"], r["subject"]) for r in runsel if r["rest_plain"] and r["chosen"]}),
                      "etag_kinds": {k: sum(r["etag_kind"] == k for r in out) for k in ("md5", "multipart", "unknown")}}, indent=1))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["preprocess-one"]:
        cmd_preprocess_one(argv[1:])
        return 0
    if argv[:1] == ["r3-compare"]:
        cmd_r3_compare()
        return 0
    if argv[:1] == ["preprocess"]:
        cmd_preprocess(argv[1:])
        return 0
    if argv[:1] == ["fetch"]:
        cmd_fetch(argv[1:])
        return 0
    cmds = {"cohort": cmd_cohort, "cohort-v2": cmd_cohort_v2}
    if len(argv) != 1 or argv[0] not in cmds:
        sys.exit("usage: ext1_acquisition_v1.py {cohort|fetch|preprocess}")
    cmds[argv[0]]()
    return 0



# ----------------------------------------------------------------------------- R3 comparison (.venv: fmrifm)
def r3_compare(full_tar: Path, rest_tar: Path, full_run: str, rest_run: str, sampler) -> dict:
    import numpy as np

    import ext1_pipeline_pilot_v1 as pp

    a, b = pp._members(full_tar), pp._members(rest_tar)
    key = full_tar.stem
    res = {"key": key, "full_run": full_run, "rest_only_run": rest_run, "items": {}}
    for suf in ("values.npy", "mean.npy", "std.npy"):
        na, nb = f"{key}__{full_run}.{suf}", f"{key}__{rest_run}.{suf}"
        xa, xb = pp._npy(a[na]), pp._npy(b[nb])
        res["items"][f"run.{suf}"] = {"bitwise": a[na] == b[nb], "shape": [list(xa.shape), list(xb.shape)],
                                      "max_abs_diff": float(np.max(np.abs(xa.astype(np.float64) - xb.astype(np.float64))))
                                      if xa.shape == xb.shape else None}
    ja, jb = json.loads(a[f"{key}__{full_run}.json"]), json.loads(b[f"{key}__{rest_run}.json"])
    res["items"]["run.json"] = {"scale_equal": ja.get("scale") == jb.get("scale"),
                                "keys_differing": {k: [ja.get(k), jb.get(k)] for k in sorted(set(ja) | set(jb)) if ja.get(k) != jb.get(k)}}
    for m in ("bold_idx", "bold_gm", "bold_cortical_gm", "bold_seg", "bold_affine", "t1_values", "t1_idx", "t1_gm",
              "t1_cortical_gm", "t1_seg", "t1_affine"):
        n = f"{key}.{m}.npy"
        res["items"][m] = {"bitwise": a[n] == b[n]}
    res["items"]["bundle.json"] = {"equal": json.loads(a[f"{key}.json"]) == json.loads(b[f"{key}.json"])}
    la, lb = pp._layout(full_tar, sampler), pp._layout(rest_tar, sampler)
    ga, gb = np.asarray(la.bold_grid.centers), np.asarray(lb.bold_grid.centers)
    wa, wb = np.asarray(la.bold_centers), np.asarray(lb.bold_centers)
    res["items"]["patches"] = {"n": [int(len(ga)), int(len(gb))],
                               "grid_centers_bitwise": bool(ga.shape == gb.shape and np.array_equal(ga, gb)),
                               "world_centers_bitwise": bool(wa.shape == wb.shape and np.array_equal(wa, wb))}
    it = res["items"]
    res["pass"] = bool(all(it[f"run.{s}"]["bitwise"] for s in ("values.npy", "mean.npy", "std.npy")) and it["run.json"]["scale_equal"]
                       and all(it[m]["bitwise"] for m in ("bold_idx", "bold_gm", "bold_cortical_gm", "bold_seg",
                                                          "t1_idx", "t1_gm", "t1_cortical_gm", "t1_seg"))
                       and it["patches"]["n"][0] == it["patches"]["n"][1] and it["patches"]["grid_centers_bitwise"]
                       and it["patches"]["world_centers_bitwise"])
    res["verdict"] = "RUN INDEPENDENCE: PASS" if res["pass"] else "RUN INDEPENDENCE: FAIL"
    return res


def cmd_r3_compare():
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import build_sampler

    out = ART / "ext1_run_independence_check_v1.json"
    if out.exists():
        sys.exit(f"{out} exists; run once")
    sampler = build_sampler(parse_config(["--config", str(REPO / "configs/model.yaml")]))
    res = r3_compare(Path("/data1/test/readyneuro/ext1_pilot/build/shards/train/native/ds000030__11104.tar"),
                     Path("/data1/test/readyneuro/ext1_r3/build/shards/train/native/ds000030__11104.tar"),
                     "func_rest_4", "func_rest_0", sampler)
    res["created"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    out.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps(res, indent=1, default=str))


if __name__ == "__main__":
    raise SystemExit(main())
