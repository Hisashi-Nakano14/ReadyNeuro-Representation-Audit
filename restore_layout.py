#!/usr/bin/env python3
"""Copy the files of this repository to the paths they had in the working repository.

Usage: python restore_layout.py --target <clone of SophontAI/CortexMAE-ReadyNeuro> [--dry-run]

Only files whose source in PROVENANCE.tsv is "repo:<path>" and that are unchanged copies are placed. Two lists that
several stages read are written as well: the 648 participants (from the time-stamped archive of the processing plan)
and the nine pilot participants (from the keys of the geometry record of the pilot). Existing files are never
overwritten. No analysis is run.
"""
import argparse
import csv
import hashlib
import json
import shutil
import tarfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN_TAR = HERE / "timestamps/ext2_processing_plan_v1_timestamp/ext2_processing_plan_bundle_v1.tar"
COHORT = "ext2_cohort_648_ids_v1.txt"
COHORT_SHA256 = "9c53ee49103433271e09c6b73fd8ce8f291c83169923876bd199c9c7ecc84344"
GEOMETRY = HERE / "records/data1/ext2/pilot_v2/verify/geometry_metrics.json"
PILOT = "ext2_pilot_subjects_v1.txt"
PILOT_SHA256 = "4c16308c7e6c2862e3aed3cfda8763ac4e7883292bae54b3ae20b7d1aa7718d2"


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def participant_lists():
    with tarfile.open(PLAN_TAR) as tar:
        cohort = tar.extractfile("bundle/" + COHORT).read()
    if hashlib.sha256(cohort).hexdigest() != COHORT_SHA256:
        raise SystemExit("checksum mismatch: list of 648 participants")
    keys = sorted(json.loads(GEOMETRY.read_text(encoding="utf-8"))["levels"]["affine"])
    pilot = ("\n".join(keys) + "\n").encode()
    if hashlib.sha256(pilot).hexdigest() != PILOT_SHA256:
        raise SystemExit("checksum mismatch: list of nine pilot participants")
    return {COHORT: cohort, PILOT: pilot}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True, type=Path)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    target = a.target.resolve()
    if not target.is_dir():
        ap.error(f"not a directory: {target}")
    copied = same = conflict = skipped = 0
    with open(HERE / "PROVENANCE.tsv", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            if not row["source"].startswith("repo:") or row["byte_identical_to_source"] != "yes":
                skipped += 1
                continue
            src = HERE / row["release_path"]
            dst = (target / row["source"][len("repo:"):]).resolve()
            if target not in dst.parents:
                raise SystemExit(f"path outside the target: {row['source']}")
            if sha256(src) != row["sha256"]:
                raise SystemExit(f"checksum mismatch: {row['release_path']}")
            if dst.exists():
                if sha256(dst) == row["sha256"]:
                    same += 1
                else:
                    conflict += 1
                    print("exists with other content, not overwritten:", dst.relative_to(target))
                continue
            if not a.dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)
            copied += 1
    for name, data in participant_lists().items():
        dst = target / "artifacts" / name
        if dst.exists():
            print("list:", name, "already present" if dst.read_bytes() == data else "exists with other content, not overwritten")
        else:
            if not a.dry_run:
                dst.parent.mkdir(parents=True, exist_ok=True)
                dst.write_bytes(data)
            print("list:", name, "written" if not a.dry_run else "to be written")
    print(f"copied {copied}, already present {same}, conflicts {conflict}, not placed {skipped}")


if __name__ == "__main__":
    main()
