#!/usr/bin/env python
"""Q5 preparation (post hoc set 2; prepared because Q4 = ELIGIBLE). NOTHING HERE RUNS A MODEL OR DOWNLOADS.

list    (CC, metadata only): new holdout subjects = the 21-study b31 holdout subjects meeting design F criteria
        1, 2, 4, 5 (b31 holdout, plain resting-state listed, no known training-person overlap, not ds005405; any sex)
        that are NOT in the primary 105. Sources: artifacts/b31_causal_sex_cohort_feasibility_v1.csv (criteria),
        artifacts/b31_primary_v1_subject_ranking.csv (existing ranking), artifacts/b31_primary_v1_download_manifest.csv
        (url, size, etag from the pre-download HEAD check). Writes artifacts/b31_posthoc_q5_new_subjects_v1.csv and the
        user's fetch command file artifacts/b31_posthoc_q5_fetch_commands_v1.sh (one explicit line per shard).
verify  (USER, after the fetch; CPU only, read only): size == manifest bytes, multipart-ETag check (same function as the
        primary acquisition), sha256; writes <raw tree>/q5_raw_verification_v1.csv and prints PASS / FAIL.

  /data1/test/venvs/b31-probe/bin/python scripts/b31_posthoc_q5_prepare_v1.py list
  /home/test/CortexMAE-ReadyNeuro/.venv/bin/python scripts/b31_posthoc_q5_prepare_v1.py verify
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
RAW = Path("/data1/test/readyneuro/raw/b31_q5_holdout_extension_v1/shards")
FROZEN_RAW = Path("/data1/test/readyneuro/raw/b31_primary_v1/shards")
LIST_CSV = ART / "b31_posthoc_q5_new_subjects_v1.csv"
FETCH_SH = ART / "b31_posthoc_q5_fetch_commands_v1.sh"
UA = "readyneuro-b31-q5/1.0"


def new_subjects() -> list[dict]:
    prim = {(r["study"], r["subject"]) for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"}
    rank = {(r["study_id"], r["subject_id"]): r for r in csv.DictReader(open(ART / "b31_primary_v1_subject_ranking.csv"))}
    dl = {r["shard"]: r for r in csv.DictReader(open(ART / "b31_primary_v1_download_manifest.csv"))}
    rows = []
    for r in csv.DictReader(open(ART / "b31_causal_sex_cohort_feasibility_v1.csv")):
        if (r["plain_rest_listed"] != "yes" or r["person_overlap_status"].startswith("known") or r["study"] == "ds005405"
                or (r["study"], r["subject"]) in prim):
            continue
        rk, d = rank[(r["study"], r["subject"])], dl[r["shard"]]
        if int(d["remote_bytes"]) != int(r["manifest_bytes"]) or d["size_matches_manifest"] != "yes":
            sys.exit(f"{r['shard']}: size mismatch in the existing HEAD record")
        rows.append({"study": r["study"], "subject": r["subject"], "shard": r["shard"], "file": f"{r['shard']}.tar",
                     "url": d["url"], "bytes": int(r["manifest_bytes"]), "etag": d["etag"], "sex_metadata": r["sex"],
                     "flags": r["flags"], "ranking_sha256": rk["ranking_sha256"], "rank_within_study": rk["rank_within_study"]})
    rows.sort(key=lambda x: (x["study"], x["ranking_sha256"]))
    return rows


def cmd_list():
    rows = new_subjects()
    if LIST_CSV.exists() or FETCH_SH.exists():
        sys.exit("outputs exist; refusing to overwrite")
    with open(LIST_CSV, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    lines = ["#!/bin/bash",
             "# Q5 raw fetch (USER runs this from a terminal; CC never runs it). Anonymous HTTPS, no credentials.",
             f"# {len(rows)} shards, {sum(r['bytes'] for r in rows):,} bytes. Each line skips a shard that is already complete;",
             "# a partial download stays as <shard>.tar.part and is overwritten when the line is run again.",
             f"mkdir -p {RAW}"]
    for r in rows:
        t = RAW / r["file"]
        lines.append(f"[ -e {t} ] || {{ curl -fsS --retry 3 -A {UA} -o {t}.part {r['url']} && mv {t}.part {t}; }}")
    lines.append(f"echo Q5 FETCH FINISHED; ls {RAW} | grep -c '\\.tar$'")
    FETCH_SH.write_text("\n".join(lines) + "\n")
    print(f"{len(rows)} new subjects; {sum(r['bytes'] for r in rows) / 1e9:.2f} GB; written {LIST_CSV.name}, {FETCH_SH.name}")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        while b := fh.read(1 << 24):
            h.update(b)
    return h.hexdigest()


def verify_rows(rows: list[dict], raw: Path, etag_fn) -> list[dict]:
    out = []
    for r in rows:
        p = raw / r["file"]
        rec = {"shard": r["shard"], "present": p.exists()}
        if p.exists():
            size = p.stat().st_size
            rec |= {"bytes": size, "size_ok": size == int(r["bytes"]), "etag_check": etag_fn(p, r["etag"], size),
                    "sha256": sha256_file(p), "partial_left": (p.parent / (p.name + ".part")).exists()}
        rec["ok"] = bool(rec.get("size_ok")) and str(rec.get("etag_check", "")).endswith("match") and not rec.get("partial_left")
        out.append(rec)
    return out


def cmd_verify():
    from b31_primary_v1 import multipart_etag_ok

    rows = list(csv.DictReader(open(LIST_CSV)))
    res = verify_rows(rows, RAW, multipart_etag_ok)
    with open(RAW.parent / "q5_raw_verification_v1.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=sorted({k for r in res for k in r}), lineterminator="\n")
        w.writeheader()
        w.writerows(res)
    bad = [r["shard"] for r in res if not r["ok"]]
    print(f"{len(res) - len(bad)} / {len(res)} shards OK")
    print("Q5 RAW VERIFY: PASS" if not bad else f"Q5 RAW VERIFY: FAIL {bad[:10]}")
    return 0 if not bad else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("cmd", choices=["list", "verify"])
    a = p.parse_args(argv)
    return cmd_list() or 0 if a.cmd == "list" else cmd_verify()


if __name__ == "__main__":
    raise SystemExit(main())
