#!/usr/bin/env python
"""ds007857 fetch v2 (instruction artifacts/CC_instruction_ext2_ds007857_chain_v1.md, J6). THE USER RUNS IT.

v1 (scripts/ext2_ds007857_fetch_v1.py: T1w + rest only) followed ext1's superseded fetch list v1 and is NOT used
(artifacts/ext2_notes_20261209_v1.md 1). v2 applies ext1's fetch list v2 rule (scripts/ext1_acquisition_v1.py
cmd_cohort_v2; artifacts/ext1_acquisition_decision_v1.md 3), i.e. the builder's own rule, to ds007857:
  subjects  every sub-* with a T1w in anat/ and >= 1 plain-rest BOLD (ext1's cohort criteria without the participant
            table, which is copied but never opened)
  per subject  raw-BIDS *_bold.nii* sorted by key -> drop runs with < min_frames frames (the builder's bold_frames, an
            8 KB ranged header read; an unreadable header drops the run) -> the first max_runs_per_subject;
            the builder's T1w (first sorted raw-BIDS *_T1w.nii*); every *_bold.json that applies by BIDS inheritance
  dataset   participants.tsv, participants.json, dataset_description.json
  min_frames / max_runs_per_subject from the builder's dataset_configs/openneuro.yaml (50 / 20), the source ext1 used.
Method as ext1 (functions imported unchanged): anonymous S3 HTTPS listing, 8 download threads, up to 5 rounds for
failed files, then size + ETag verification of every file (scripts/ext1_acquisition_v1.verify_file: single-part ETag =
MD5; multipart ETag reproduced with a standard part size). FETCH_VERIFIED.json is written only if every file passes.
The builder functions run in the ReadyNeuro venv (this script calls itself there: `_select`); .venv runs the rest.
Destination: /data1/test/readyneuro/ext2/ds007857/raw/openneuro.org/ds007857/ (ext1's mirror layout).
Records: <root>/metadata_v2/{listing.json, snapshot.json, fetch_manifest_v2.csv, run_selection_v2.csv,
manifest_summary.json}, <root>/raw/fetch_verification_v2.csv, <root>/raw/FETCH_VERIFIED.json; log on stdout.

The user starts it (instruction 6.1):
  tmux new-session -d -s ext2_ds007857_fetch_v2 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_ds007857_fetch_v2.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_ds007857_fetch_v2.log"
Without the flag: lists the bucket (metadata only), prints the list and the size before the frame filter (the header
reads happen only in the real run) and exits; nothing is written.
  ... ext2_ds007857_fetch_v2.py verify      re-checks size + ETag of the fetched files (no network; new report)
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
ME = REPO / "scripts" / "ext2_ds007857_fetch_v2.py"
sys.path.insert(0, str(REPO / "scripts"))
DS = "ds007857"
ROOT = Path("/data1/test/readyneuro/ext2/ds007857")
RAW = ROOT / "raw"
MIRROR = RAW / "openneuro.org"
META = ROOT / "metadata_v2"
MANIFEST = META / "fetch_manifest_v2.csv"
RUNSEL = META / "run_selection_v2.csv"
REPORT = RAW / "fetch_verification_v2.csv"
VERIFIED = RAW / "FETCH_VERIFIED.json"
GUARD = "--i-am-the-user-starting-a-long-job"
MAX_ROUNDS, THREADS, HEADER_THREADS = 5, 8, 16
MIN_FREE_MARGIN = 60 * 10**9
DATASET_FILES = ("participants.tsv", "participants.json", "dataset_description.json")
READYNEURO = Path("/data1/test/readyneuro/sources/ReadyNeuro")          # the source ext1's cohort_v2 used
RN_PYTHON = "/data1/test/readyneuro/tools/ext1/readyneuro_venv/bin/python"
MB_PER_S = 28.0                                                          # ext1's fetch: 233.3 GB in about 2 h 20 min


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def builder_limits() -> tuple[int, int]:
    import yaml
    cfg = yaml.safe_load((READYNEURO / "dataset_configs" / "openneuro.yaml").read_text())
    return int(cfg["min_frames"]), int(cfg["max_runs_per_subject"])


def listing() -> list[dict]:
    from ext1_acquisition_v1 import s3_list
    top, subs = s3_list(f"{DS}/", "/")
    keys = list(top)
    for s in subs:
        if s.split("/")[1].startswith("sub-"):
            keys += s3_list(s)[0]
    return keys


# ============================================================================= the builder functions (ReadyNeuro venv)
def cmd_select(argv) -> int:
    """_select [--frames]: stdin = {"bolds": [...], "keys": [...]}; stdout = JSON with, per key, is_bids, and per BOLD
    the frame count (builder's bold_frames; None = unreadable header) when --frames is given. No file is written."""
    sys.path.insert(0, str(READYNEURO / "src"))
    from readyneuro import openneuro as src
    data = json.loads(sys.stdin.read())
    out = {"is_bids": {k: bool(src._is_bids_file(k)) for k in data["keys"]}, "frames": {}}
    if "--frames" in argv:
        fs = src._fs()

        def frames(key):
            try:
                return key, src.bold_frames(f"s3://openneuro.org/{key}", fs=fs)
            except src.UnreadableHeader:
                return key, None
        with ThreadPoolExecutor(HEADER_THREADS) as pool:
            out["frames"] = dict(pool.map(frames, data["bolds"]))
    sys.stdout.write(json.dumps(out))
    return 0


def builder_facts(keys: list[dict], with_frames: bool) -> dict:
    bolds = sorted(k["key"] for k in keys if re.search(r"_bold\.nii[^/]*$", k["key"].rsplit("/", 1)[-1]))
    payload = json.dumps({"bolds": bolds, "keys": [k["key"] for k in keys]})
    cmd = [RN_PYTHON, "-I", str(ME), "_select"] + (["--frames"] if with_frames else [])
    r = subprocess.run(cmd, input=payload, capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "HOME": str(Path.home()), "OMP_NUM_THREADS": "1"})
    if r.returncode != 0:
        raise SystemExit(f"_select failed (rc {r.returncode}): {r.stderr[-800:]}")
    return json.loads(r.stdout)


# ============================================================================= the rule (no participant table)
def manifest_rows(keys: list[dict], facts: dict, min_frames: int, max_runs: int, with_frames: bool):
    """ext1 cmd_cohort (subject criteria without the participant table) + cmd_cohort_v2 (files). Pure given `facts`."""
    import ext1_analysis_v4 as e4                       # _parse_bids_name: verbatim ReadyNeuro copy (v4)
    import ext1_unseen_feasibility_v1 as audit          # is_rest_plain, task_label (as ext1)
    from ext1_acquisition_v1 import etag_kind

    is_bids = facts["is_bids"]
    fr = facts.get("frames") or {}
    bykey = {k["key"]: k for k in keys}
    files = [{"subject": "", "role": "dataset_metadata", **bykey[f"{DS}/{n}"]} for n in DATASET_FILES if f"{DS}/{n}" in bykey]
    sidecars = [k["key"] for k in keys if k["key"].endswith("bold.json") and is_bids[k["key"]]]
    by_sub = {}
    for k in keys:
        parts = k["key"].split("/")
        if len(parts) >= 3 and parts[1].startswith("sub-") and not any(p.startswith(".") for p in parts):
            by_sub.setdefault(parts[1], []).append(k["key"])
    runsel, summary = [], {"subjects_listed": len(by_sub), "subjects_fetched": 0, "no_t1w_in_anat": 0, "no_plain_rest": 0,
                           "bold_listed": 0, "bold_chosen": 0, "bold_unusable_lt_min_frames_or_unreadable": 0,
                           "bold_beyond_cap": 0, "frames_read": with_frames, "min_frames": min_frames,
                           "max_runs_per_subject": max_runs}
    for sub, ks in sorted(by_sub.items()):
        has_t1_anat = any("/anat/" in k and re.search(r"_T1w\.nii(\.gz)?$", k) for k in ks)
        rest = [k for k in ks if re.search(r"/func/[^/]*_bold\.nii(\.gz)?$", k) and audit.is_rest_plain(audit.task_label(k))]
        if not has_t1_anat:
            summary["no_t1w_in_anat"] += 1
            continue
        if not rest:
            summary["no_plain_rest"] += 1
            continue
        t1s = sorted(k for k in ks if re.search(r"_T1w\.nii[^/]*$", k.rsplit("/", 1)[-1]) and is_bids[k])
        bolds = sorted(k for k in ks if re.search(r"_bold\.nii[^/]*$", k.rsplit("/", 1)[-1]) and is_bids[k])
        usable = [b for b in bolds if (fr.get(b) is not None and fr[b] >= min_frames)] if with_frames else list(bolds)
        chosen = usable[:max_runs]
        summary["subjects_fetched"] += 1
        summary["bold_listed"] += len(bolds)
        summary["bold_chosen"] += len(chosen)
        summary["bold_unusable_lt_min_frames_or_unreadable"] += len(bolds) - len(usable)
        summary["bold_beyond_cap"] += len(usable) - len(chosen)
        for b in bolds:
            runsel.append({"subject": sub, "key": b, "frames": fr.get(b) if with_frames else "", "usable": b in usable,
                           "chosen": b in chosen, "rest_plain": audit.is_rest_plain(audit.task_label(b))})
        if t1s:
            files.append({"subject": sub, "role": "t1w", **bykey[t1s[0]]})
        need = set()
        for b in chosen:
            files.append({"subject": sub, "role": "bold", **bykey[b]})
            parsed = e4._parse_bids_name(re.sub(r"\.nii(\.gz)?$", ".json", b.rsplit("/", 1)[-1]))
            bdir = b.rsplit("/", 1)[0]
            for sc in sidecars:
                sdir, sname = sc.rsplit("/", 1)
                cand = e4._parse_bids_name(sname)
                if bdir.startswith(sdir) and parsed and cand and cand[1] == parsed[1] and \
                        all(parsed[0].get(x) == y for x, y in cand[0].items()):
                    need.add(sc)
        for sc in sorted(need):
            files.append({"subject": sub if f"/{sub}/" in sc else "", "role": "bold_sidecar", **bykey[sc]})
    seen, rows = set(), []
    for f in files:
        if f["key"] in seen:
            continue
        seen.add(f["key"])
        rows.append({"study": DS, "subject": f["subject"], "role": f["role"], "key": f["key"], "bytes": f["bytes"],
                     "etag": f["etag"], "etag_kind": etag_kind(f["etag"]), "last_modified": f["last_modified"],
                     "local_path": str(MIRROR / f["key"])})
    rows.sort(key=lambda r: (r["subject"], r["key"]))
    summary.update({"files": len(rows), "bytes": sum(int(r["bytes"]) for r in rows),
                    "bytes_by_role": {ro: sum(int(r["bytes"]) for r in rows if r["role"] == ro)
                                      for ro in ("dataset_metadata", "t1w", "bold", "bold_sidecar")},
                    "rest_plain_not_chosen": sum(1 for r in runsel if r["rest_plain"] and not r["chosen"]),
                    "subjects_without_chosen_rest": len({r["subject"] for r in runsel} -
                                                        {r["subject"] for r in runsel if r["rest_plain"] and r["chosen"]}),
                    "etag_kinds": {k: sum(r["etag_kind"] == k for r in rows) for k in ("md5", "multipart", "unknown")}})
    return rows, runsel, summary


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]), lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def minutes(nbytes: int) -> float:
    return nbytes / (MB_PER_S * 1e6) / 60


# ============================================================================= verify / fetch
def verify(rows: list[dict]) -> int:
    from ext1_acquisition_v1 import verify_file
    print(f"[ds007857-fetch-v2] verifying size and ETag of {len(rows)} files", flush=True)
    with ThreadPoolExecutor(THREADS) as pool:
        ver = list(pool.map(lambda r: {**r, **verify_file(Path(r["local_path"]), int(r["bytes"]), r["etag"])}, rows))
    if REPORT.exists():
        REPORT.rename(REPORT.with_name(f"{REPORT.stem}.{time.strftime('%Y%m%dT%H%M%S')}.csv"))
    write_csv(REPORT, ver)
    n_ok = sum(bool(v.get("ok")) for v in ver)
    bad = [v["key"] for v in ver if not v.get("ok")]
    if VERIFIED.exists():
        VERIFIED.rename(VERIFIED.with_name(f"{VERIFIED.stem}.{time.strftime('%Y%m%dT%H%M%S')}.json"))
    if n_ok == len(ver):
        VERIFIED.write_text(json.dumps({"verified": now(), "files": len(ver), "ok": n_ok,
                                        "bytes": sum(int(r["bytes"]) for r in rows),
                                        "subjects": len({r["subject"] for r in rows if r["subject"]}),
                                        "manifest": str(MANIFEST), "manifest_sha256": sha256(MANIFEST),
                                        "report": str(REPORT), "rule": "ext1 fetch list v2 (builder rule), fetch v2",
                                        "script": str(ME)}, indent=1))
        print(f"[ds007857-fetch-v2] VERIFIED {n_ok} / {len(ver)} files OK -> {VERIFIED}", flush=True)
        return 0
    print(f"[ds007857-fetch-v2] NOT VERIFIED: {len(bad)} of {len(ver)} files failed: {bad[:10]}; report {REPORT}", flush=True)
    return 1


def sha256(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def fetch() -> int:
    from ext1_acquisition_v1 import _download, snapshot

    if VERIFIED.exists():
        print(f"[ds007857-fetch-v2] already verified: {VERIFIED} (use `verify` to re-check)", flush=True)
        return 0
    t0 = time.time()
    min_frames, max_runs = builder_limits()
    keys = listing()
    facts = builder_facts(keys, with_frames=True)
    rows, runsel, summ = manifest_rows(keys, facts, min_frames, max_runs, with_frames=True)
    need = summ["bytes"] - sum(Path(r["local_path"]).stat().st_size for r in rows if Path(r["local_path"]).exists())
    free = shutil.disk_usage("/data1").free
    if free < need + MIN_FREE_MARGIN:
        print(f"[ds007857-fetch-v2] refusing: /data1 free {free / 1e9:.0f} GB < {need / 1e9:.0f} GB to fetch + "
              f"{MIN_FREE_MARGIN / 1e9:.0f} GB", flush=True)
        return 2
    META.mkdir(parents=True, exist_ok=True)
    (META / "listing.json").write_text(json.dumps({"accession": DS, "listed": now(), "keys": keys}))
    try:
        snap = snapshot(DS)
    except Exception as exc:  # noqa: BLE001 -- recorded, not fatal
        snap = {"error": f"{type(exc).__name__}: {exc}"}
    (META / "snapshot.json").write_text(json.dumps(snap, indent=1))
    write_csv(MANIFEST, rows)
    write_csv(RUNSEL, runsel)
    (META / "manifest_summary.json").write_text(json.dumps({**summ, "snapshot": snap, "created": now()}, indent=1))
    print(f"[ds007857-fetch-v2] listed {len(keys)} keys, read {len(facts['frames'])} BOLD headers "
          f"({time.time() - t0:.0f}s); snapshot {snap}; {json.dumps(summ)}", flush=True)
    pending = rows
    for rnd in range(1, MAX_ROUNDS + 1):
        failed = []

        def one(r):
            try:
                return r, _download(r), ""
            except Exception as e:  # noqa: BLE001 -- retried in the next round
                return r, "failed", f"{type(e).__name__}: {e}"
        with ThreadPoolExecutor(THREADS) as pool:
            for i, (r, st, err) in enumerate(pool.map(one, pending), 1):
                if st == "failed":
                    failed.append(r)
                    print(f"[ds007857-fetch-v2] round {rnd} FAILED {r['key']} {err}", flush=True)
                if i % 100 == 0:
                    print(f"[ds007857-fetch-v2] round {rnd} {i}/{len(pending)} {time.strftime('%H:%M:%S')}", flush=True)
        print(f"[ds007857-fetch-v2] round {rnd} done: {len(pending) - len(failed)} ok, {len(failed)} failed", flush=True)
        if not failed:
            break
        pending = failed
        time.sleep(30)
    rc = verify(rows)
    print(f"[ds007857-fetch-v2] {'DONE' if rc == 0 else 'NOT ALL VERIFIED'} ({time.time() - t0:.0f}s)", flush=True)
    return rc


def plan() -> int:
    """No flag: list the bucket (metadata only), apply the rule without the header reads, print; write nothing."""
    print(__doc__)
    min_frames, max_runs = builder_limits()
    keys = listing()
    facts = builder_facts(keys, with_frames=False)
    rows, runsel, summ = manifest_rows(keys, facts, min_frames, max_runs, with_frames=False)
    print(f"listing: {len(keys)} keys under s3://openneuro.org/{DS}/ (metadata only; no header was read)")
    print(f"rule: min_frames {min_frames}, max_runs_per_subject {max_runs} (from {READYNEURO}/dataset_configs/openneuro.yaml)")
    for k in ("subjects_listed", "subjects_fetched", "no_t1w_in_anat", "no_plain_rest", "bold_listed", "bold_chosen",
              "bold_beyond_cap", "files"):
        print(f"  {k}: {summ[k]}")
    print(f"  bytes: {summ['bytes'] / 1e9:.2f} GB  " + ", ".join(f"{k} {v / 1e9:.2f} GB" for k, v in summ["bytes_by_role"].items()))
    print(f"  etag kinds: {summ['etag_kinds']}")
    print(f"  tasks of the BOLD files: {dict(sorted(task_counts(runsel).items()))}")
    print(f"upper bound before the frame filter (runs with < {min_frames} frames are dropped in the real run).")
    print(f"expected time: about {minutes(summ['bytes']):.0f} min at {MB_PER_S:.0f} MB/s (ext1's fetch rate) + header reads "
          f"(about 1 min) + verification (MD5, a few min)")
    print(f"destination {MIRROR / DS}; {THREADS} threads; not started (the user adds {GUARD}). Nothing was written.")
    return 0


def task_counts(runsel) -> dict:
    import ext1_unseen_feasibility_v1 as audit
    out = {}
    for r in runsel:
        t = audit.task_label(r["key"]) or "?"
        out[t] = out.get(t, 0) + 1
    return out


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["_select"]:
        return cmd_select(argv[1:])
    if argv[:1] == ["verify"]:
        return verify(list(csv.DictReader(open(MANIFEST))))
    if GUARD in argv:
        return fetch()
    return plan()


if __name__ == "__main__":
    sys.exit(main())
