#!/usr/bin/env python
"""ds007857 fetch (instruction artifacts/CC_instruction_ext2_analysis_code_and_chain_v1.md, H8). THE USER RUNS IT.

Method as ext1 (scripts/ext1_acquisition_v1.py, functions imported unchanged): anonymous S3 HTTPS listing of
openneuro.org/ds007857, 8 download threads, up to 5 rounds for failed files, then size + ETag verification of every file.
Files (ext1's rule, without any participant-table filter): participants.tsv, participants.json, dataset_description.json;
per subject with a T1w in anat/ and >= 1 plain-rest BOLD: the first T1w (sorted), every plain-rest BOLD, and the bold.json
sidecars that apply to them (BIDS inheritance). participants.tsv is copied as a file; this script never reads its content.
Destination: /data1/test/readyneuro/ext2/ds007857/raw/openneuro.org/ds007857/ (ext1's mirror layout).
Records (outside the repo): <root>/metadata/{listing.json, snapshot.json, fetch_manifest_v1.csv},
<root>/fetch_verification_v1.csv, <root>/FETCH_COMPLETE.json; log on stdout.

  /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_ds007857_fetch_v1.py \
      --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_ds007857_fetch_v1.log
Without the flag: prints this plan; no network access, nothing written.
  ... ext2_ds007857_fetch_v1.py verify      re-checks size + ETag of the fetched files (no network; new report)
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import shutil  # noqa: E402
import time  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path.insert(0, str(REPO / "scripts"))
DS = "ds007857"
ROOT = Path("/data1/test/readyneuro/ext2/ds007857")
MIRROR = ROOT / "raw" / "openneuro.org"
META = ROOT / "metadata"
MANIFEST = META / "fetch_manifest_v1.csv"
REPORT = ROOT / "fetch_verification_v1.csv"
DONE = ROOT / "FETCH_COMPLETE.json"
GUARD = "--i-am-the-user-starting-a-long-job"
MAX_ROUNDS, THREADS = 5, 8
MIN_FREE = 60 * 10**9
DATASET_FILES = ("participants.tsv", "participants.json", "dataset_description.json")


def manifest_rows(keys: list[dict]) -> tuple[list[dict], dict]:
    """ext1's per-subject file rule (scripts/ext1_acquisition_v1.py cmd_cohort) without the participant-table filter."""
    import ext1_analysis_v4 as e4                       # _parse_bids_name: verbatim ReadyNeuro copy (v4)
    import ext1_unseen_feasibility_v1 as audit          # is_rest_plain, task_label (as ext1)
    from ext1_acquisition_v1 import etag_kind

    bykey = {k["key"]: k for k in keys}
    files = [{"subject": "", "role": "dataset_metadata", **bykey[f"{DS}/{n}"]} for n in DATASET_FILES if f"{DS}/{n}" in bykey]
    by_sub = {}
    for k in keys:
        parts = k["key"].split("/")
        if len(parts) >= 3 and parts[1].startswith("sub-") and not any(p.startswith(".") for p in parts):
            by_sub.setdefault(parts[1], []).append(k)
    sidecars = [k for k in keys if k["key"].endswith("bold.json") and "/derivatives/" not in f"/{k['key']}"]
    summary = {"subjects_listed": len(by_sub), "subjects_fetched": 0, "no_t1w_in_anat": 0, "no_plain_rest": 0}
    for sub, ks in sorted(by_sub.items()):
        t1s = sorted(k["key"] for k in ks if re.search(r"_T1w\.nii[^/]*$", k["key"].rsplit("/", 1)[-1]))
        rest = sorted(k["key"] for k in ks if re.search(r"/func/[^/]*_bold\.nii(\.gz)?$", k["key"])
                      and audit.is_rest_plain(audit.task_label(k["key"])))
        has_anat = any("/anat/" in k["key"] and re.search(r"_T1w\.nii(\.gz)?$", k["key"]) for k in ks)
        if not has_anat:
            summary["no_t1w_in_anat"] += 1
            continue
        if not rest:
            summary["no_plain_rest"] += 1
            continue
        summary["subjects_fetched"] += 1
        files.append({"subject": sub, "role": "t1w", **bykey[t1s[0]]})
        need = set()
        for r in rest:
            files.append({"subject": sub, "role": "rest_bold", **bykey[r]})
            parsed = e4._parse_bids_name(re.sub(r"\.nii(\.gz)?$", ".json", r.rsplit("/", 1)[-1]))
            rdir = r.rsplit("/", 1)[0]
            for sc in sidecars:
                sdir, sname = sc["key"].rsplit("/", 1)
                if not rdir.startswith(sdir):
                    continue
                cand = e4._parse_bids_name(sname)
                if parsed and cand and cand[1] == parsed[1] and all(parsed[0].get(a) == b for a, b in cand[0].items()):
                    need.add(sc["key"])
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
    summary.update({"files": len(rows), "bytes": sum(int(r["bytes"]) for r in rows)})
    return rows, summary


def write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]), lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def verify(rows: list[dict]) -> int:
    from ext1_acquisition_v1 import verify_file
    print(f"[ds007857-fetch] verifying size and ETag of {len(rows)} files", flush=True)
    with ThreadPoolExecutor(THREADS) as pool:
        ver = list(pool.map(lambda r: {**r, **verify_file(Path(r["local_path"]), int(r["bytes"]), r["etag"])}, rows))
    if REPORT.exists():
        REPORT.rename(REPORT.with_name(f"{REPORT.stem}.{time.strftime('%Y%m%dT%H%M%S')}.csv"))
    write_csv(REPORT, ver)
    n_ok = sum(bool(v.get("ok")) for v in ver)
    if DONE.exists():
        DONE.rename(DONE.with_name(f"{DONE.stem}.{time.strftime('%Y%m%dT%H%M%S')}.json"))
    DONE.write_text(json.dumps({"finished": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "files": len(ver), "ok": n_ok,
                                "bytes": sum(int(r["bytes"]) for r in rows), "report": str(REPORT),
                                "manifest": str(MANIFEST)}, indent=1))
    print(f"[ds007857-fetch] VERIFIED {n_ok} / {len(ver)} files OK; report {REPORT}", flush=True)
    return 0 if n_ok == len(ver) else 1


def fetch() -> int:
    from ext1_acquisition_v1 import _download, s3_list, snapshot

    if DONE.exists():
        print(f"[ds007857-fetch] already complete: {DONE} (use `verify` to re-check)", flush=True)
        return 0
    free = shutil.disk_usage("/data1").free
    if free < MIN_FREE:
        print(f"[ds007857-fetch] refusing: /data1 free {free / 1e9:.0f} GB < {MIN_FREE / 1e9:.0f} GB", flush=True)
        return 2
    META.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    top, subs = s3_list(f"{DS}/", "/")
    keys = list(top)
    for s in subs:
        if s.split("/")[1].startswith("sub-"):
            keys += s3_list(s)[0]
    (META / "listing.json").write_text(json.dumps({"accession": DS, "listed": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "keys": keys}))
    try:
        snap = snapshot(DS)
    except Exception as exc:  # noqa: BLE001 -- recorded, not fatal
        snap = {"error": f"{type(exc).__name__}: {exc}"}
    (META / "snapshot.json").write_text(json.dumps(snap, indent=1))
    rows, summ = manifest_rows(keys)
    write_csv(MANIFEST, rows)
    (META / "manifest_summary.json").write_text(json.dumps({**summ, "snapshot": snap}, indent=1))
    print(f"[ds007857-fetch] listed {len(keys)} keys in {time.time() - t0:.0f}s; snapshot {snap}; {summ}", flush=True)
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
                    print(f"[ds007857-fetch] round {rnd} FAILED {r['key']} {err}", flush=True)
                if i % 100 == 0:
                    print(f"[ds007857-fetch] round {rnd} {i}/{len(pending)} {time.strftime('%H:%M:%S')}", flush=True)
        print(f"[ds007857-fetch] round {rnd} done: {len(pending) - len(failed)} ok, {len(failed)} failed", flush=True)
        if not failed:
            break
        pending = failed
        time.sleep(30)
    rc = verify(rows)
    print(f"[ds007857-fetch] {'DONE' if rc == 0 else 'NOT ALL VERIFIED'} ({time.time() - t0:.0f}s)", flush=True)
    return rc


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["verify"]:
        return verify(list(csv.DictReader(open(MANIFEST))))
    if GUARD in argv:
        return fetch()
    print(__doc__)
    print(f"destination {MIRROR / DS}; {THREADS} threads; expected about 24 GB (T1w + rest, feasibility listing); "
          f"not started (the user adds {GUARD}). Nothing was written.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
