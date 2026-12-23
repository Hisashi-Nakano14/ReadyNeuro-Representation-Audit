#!/usr/bin/env python
"""v2 (amendment v1): post-run verification + subject aggregation for the 13-checkpoint extraction (no GPU, ~minutes).

Changes from v1: random-init tree /data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/ with its own
manifest (written inside that tree); --pretrained-only for use right before the probe job.

For every ADDED checkpoint and every random-init seed whose extraction finished:
  file counts (105 npz + 105 qc + 3 QA tokens + extraction_run.json), K18/K16 blocks vs the frozen clip CSVs,
  vector shapes/dtypes, NaN/Inf in tokens and vectors, determinism record (3 QA clips bitwise identical),
  checkpoint identity (sha256) or, for random-init, weights_loaded == false and distinct init hashes;
then writes subject_level/{mean1024_K18,temporal4096_K18,meansd2048_K18,mean1024_K16}.npy + subject_order.csv
(refuses to overwrite) and a sha256 manifest artifacts/b31_13ckpt_embedding_manifest_v1.csv.
Pilot checkpoints are NOT re-aggregated; their files are only checked against b31_embedding_manifest_v1.csv.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
import b31_probe_lib as lib  # noqa: E402

EMBED = Path("/data1/test/readyneuro/embeddings/b31_primary_v1")
PILOT = ("readyneuro-747h/seed42", "readyneuro-22373h/seed42")
REPS = {"mean1024": 1024, "temporal4096": 4096, "meansd2048": 2048}
RANDOM_SEEDS = (101, 202, 303, 404, 505)
RANDOM_ROOT = Path("/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init")
ARCH = "readyneuro-747h/seed42"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        while b := fh.read(1 << 24):
            h.update(b)
    return h.hexdigest()


def frozen():
    runs = sorted((r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"),
                  key=lambda r: (r["study"], r["subject"]))
    k18, k16 = {}, {}
    for name, tgt in (("b31_primary_v1_final_clips.csv", k18), ("b31_primary_v1_final_clips_k16.csv", k16)):
        for c in csv.DictReader(open(ART / name)):
            tgt.setdefault(c["shard"], []).append(c)
    for t in (k18, k16):
        for v in t.values():
            v.sort(key=lambda c: int(c["clip_index"]))
    return runs, k18, k16


def verify_and_aggregate(root: Path, expected_sha: str | None, runs, k18, k16) -> dict:
    meta = json.loads((root / "extraction_run.json").read_text())
    checks = []
    npz = sorted((root / "clips").glob("*.npz"))
    qcs = sorted((root / "clips").glob("*.qc.json"))
    checks.append(("105 npz + 105 qc", len(npz) == 105 and len(qcs) == 105))
    checks.append(("3 QA token files", len(list((root / "qa_tokens").glob("*.npy"))) == 3))
    checks.append(("determinism: >=3 QA clips bitwise identical",
                   len(meta["determinism"]) >= 3 and all(d["bitwise_identical"] for d in meta["determinism"])))
    if expected_sha:
        checks.append(("checkpoint sha256 == plan", meta["verification"]["weights_sha256"] == expected_sha))
    agg = {k: [] for k in ("mean1024_K18", "temporal4096_K18", "meansd2048_K18", "mean1024_K16")}
    nan = 0
    ok_blocks = True
    for r in runs:
        z = np.load(root / "clips" / f"{r['shard']}.npz")
        qc = json.loads((root / "clips" / f"{r['shard']}.qc.json").read_text())
        row = {int(b): i for i, b in enumerate(z["block_index"])}
        b18 = [int(c["block_index"]) for c in k18[r["shard"]]]
        b16 = [int(c["block_index"]) for c in k16[r["shard"]]]
        ok_blocks &= all(b in row for b in b18 + b16) and qc["run_key"] == r["run_key"]
        ok_blocks &= all(z[n].shape == (len(row), d) and z[n].dtype == np.float32 for n, d in REPS.items())
        nan += sum(int((~np.isfinite(z[n])).sum()) for n in REPS) + sum(c["n_nan"] + c["n_inf"] for c in qc["clips"])
        agg["mean1024_K18"].append(lib.aggregate_subject(z["mean1024"][[row[b] for b in b18]]))
        agg["temporal4096_K18"].append(lib.aggregate_subject(z["temporal4096"][[row[b] for b in b18]]))
        agg["meansd2048_K18"].append(lib.aggregate_subject(z["meansd2048"][[row[b] for b in b18]]))
        agg["mean1024_K16"].append(lib.aggregate_subject(z["mean1024"][[row[b] for b in b16]]))
    checks.append(("frozen K18/K16 blocks present, run keys match, shapes/dtypes", ok_blocks))
    checks.append(("no NaN/Inf", nan == 0))
    sub = root / "subject_level"
    if all(ok for _, ok in checks):
        if sub.exists():
            raise SystemExit(f"{sub} exists; refusing to overwrite")
        sub.mkdir()
        with open(sub / "subject_order.csv", "w", newline="") as h:
            w = csv.writer(h, lineterminator="\n")
            w.writerow(["row", "study", "subject", "shard"])
            for i, r in enumerate(runs):
                w.writerow([i, r["study"], r["subject"], r["shard"]])
        for k, v in agg.items():
            np.save(sub / f"{k}.npy", np.stack(v).astype(np.float32))
    return {"root": str(root), "checks": checks, "ok": all(ok for _, ok in checks)}


def main(argv=None) -> int:
    import argparse

    import yaml

    ap = argparse.ArgumentParser()
    ap.add_argument("--pretrained-only", action="store_true")
    a = ap.parse_args(argv)

    cfg = yaml.safe_load((ART / "b31_decodability_13ckpt_config_v2.yaml").read_text())
    runs, k18, k16 = frozen()
    report, manifest = {"checkpoints": {}, "random_init": {}, "pilot": {}}, []
    pilot_manifest = {r["path"]: r["sha256"] for r in csv.DictReader(open(ART / "b31_embedding_manifest_v1.csv"))}
    for p in PILOT:
        files = [Path(x) for x in pilot_manifest if x.startswith(str(EMBED / p))]
        report["pilot"][p] = {"files": len(files), "sha256_ok": all(sha256_file(f) == pilot_manifest[str(f)] for f in files)}
    for c in cfg["checkpoints"]:
        if c["id"] in PILOT:
            continue
        root = EMBED / c["id"]
        if not (root / "extraction_run.json").exists():
            report["checkpoints"][c["id"]] = "not extracted"
            continue
        if (root / "subject_level").exists():
            report["checkpoints"][c["id"]] = "already aggregated (not repeated)"
        else:
            report["checkpoints"][c["id"]] = verify_and_aggregate(root, c["sha256"], runs, k18, k16)
    hashes = {}
    for s in (() if a.pretrained_only else RANDOM_SEEDS):
        root = RANDOM_ROOT / f"seed{s}" / ARCH
        if not (root / "extraction_run.json").exists():
            report["random_init"][s] = "not extracted"
            continue
        ri = json.loads((root / "random_init.json").read_text())
        hashes[s] = ri.get("encoder_state_dict_sha256_at_init")
        res = "already aggregated" if (root / "subject_level").exists() else verify_and_aggregate(root, None, runs, k18, k16)
        report["random_init"][s] = {"weights_loaded": ri.get("weights_loaded"), "init_hash": hashes[s], "result": res}
    report["random_init_hashes_distinct"] = len(set(hashes.values())) == len(hashes)
    for root in [EMBED / c["id"] for c in cfg["checkpoints"] if c["id"] not in PILOT]:
        if root.exists():
            for f in sorted(x for x in root.rglob("*") if x.is_file()):
                manifest.append({"path": str(f), "bytes": f.stat().st_size, "sha256": sha256_file(f)})
    if manifest:
        with open(ART / "b31_13ckpt_embedding_manifest_v1.csv", "w", newline="") as h:
            w = csv.DictWriter(h, fieldnames=["path", "bytes", "sha256"], lineterminator="\n")
            w.writeheader()
            w.writerows(manifest)
    ri_manifest = []
    for s in (() if a.pretrained_only else RANDOM_SEEDS):
        root = RANDOM_ROOT / f"seed{s}"
        if root.exists():
            for f in sorted(x for x in root.rglob("*") if x.is_file()):
                ri_manifest.append({"path": str(f), "bytes": f.stat().st_size, "sha256": sha256_file(f)})
    if ri_manifest:
        with open(RANDOM_ROOT / "manifest_random_init_v1.csv", "w", newline="") as h:
            w = csv.DictWriter(h, fieldnames=["path", "bytes", "sha256"], lineterminator="\n")
            w.writeheader()
            w.writerows(ri_manifest)
        (RANDOM_ROOT / "verification_random_init_v1.json").write_text(json.dumps(report["random_init"], indent=1, default=str))
    (ART / ("b31_13ckpt_extraction_verification_pretrained_only_v1.json" if a.pretrained_only else "b31_13ckpt_extraction_verification_v1.json")).write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps(report, indent=1, default=str)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
