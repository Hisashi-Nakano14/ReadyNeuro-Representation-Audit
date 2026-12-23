#!/usr/bin/env python
"""Blind technical QC, subject aggregation and integrity manifest for the b31 primary v1 embeddings.

No study labels are used in any computation (study/subject IDs are carried only as row identifiers).
No classifier, no accuracy, no per-study statistics, no dimensionality reduction.

    uv run --no-sync python scripts/b31_aggregate_embeddings.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import stat
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
import b31_probe_lib as lib  # noqa: E402
from b31_extract_embeddings import EMBED_ROOT, SHARDS, frozen_plan, load_config, verify_checkpoint  # noqa: E402

CHECKPOINTS = ["readyneuro-747h/seed42", "readyneuro-22373h/seed42"]
REPS = {"mean1024": 1024, "temporal4096": 4096, "meansd2048": 2048}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 24):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    cfg = load_config()
    runs, k18, k16 = frozen_plan()
    checks, manifest, summary = [], [], {}

    def check(name, ok, detail=""):
        checks.append((name, bool(ok), detail))

    for ckpt in CHECKPOINTS:
        root = EMBED_ROOT / ckpt
        run_meta = json.loads((root / "extraction_run.json").read_text())
        npzs = sorted((root / "clips").glob("*.npz"))
        qcs = sorted((root / "clips").glob("*.qc.json"))
        expected = {r["shard"] for r in runs}
        check(f"{ckpt}: 105 npz + 105 qc json, exactly the primary cohort",
              {p.stem for p in npzs} == expected and {p.name.removesuffix(".qc.json") for p in qcs} == expected,
              f"{len(npzs)} npz / {len(qcs)} qc")
        agg = {"mean1024_K18": [], "temporal4096_K18": [], "meansd2048_K18": [], "mean1024_K16": []}
        clip_ok, clip_count, forwards, n_nan, n_inf = True, {"K18": 0, "K16": 0}, 0, 0, 0
        token_stats = []
        all_clip_vectors = {name: [] for name in REPS}
        for r in runs:
            shard = r["shard"]
            z = np.load(root / "clips" / f"{shard}.npz")
            qc = json.loads((root / "clips" / f"{shard}.qc.json").read_text())
            blocks = list(z["block_index"])
            row_of = {int(b): i for i, b in enumerate(blocks)}
            b18 = [int(c["block_index"]) for c in k18[shard]]   # ordered by clip_index 0..17
            b16 = [int(c["block_index"]) for c in k16[shard]]
            ok = (len(b18) == 18 and len(b16) == 16 and all(b in row_of for b in b18 + b16)
                  and sorted(blocks) == sorted(set(b18) | set(b16))
                  and all(z[name].shape == (len(blocks), d) and z[name].dtype == np.float32 for name, d in REPS.items())
                  and qc["checkpoint_sha256"] == run_meta["verification"]["weights_sha256"]
                  and qc["run_key"] == r["run_key"] and qc["valid_patches"] == int(r["cortical_patches"])
                  and all(c["output_shape"] == [4, int(r["cortical_patches"]), 1024] for c in qc["clips"])
                  and all((c["start_frame"], c["end_frame"]) == (c["block_index"] * 16, c["block_index"] * 16 + 16)
                          for c in qc["clips"]))
            clip_ok &= ok
            for name in REPS:
                n_nan += int(np.isnan(z[name]).sum())
                n_inf += int(np.isinf(z[name]).sum())
                all_clip_vectors[name].append(z[name])
            n_nan += sum(c["n_nan"] for c in qc["clips"])
            n_inf += sum(c["n_inf"] for c in qc["clips"])
            token_stats += [(c["mean"], c["std"], c["min"], c["max"]) for c in qc["clips"]]
            clip_count["K18"] += len(b18)
            clip_count["K16"] += len(b16)
            forwards += len(blocks)
            rows18 = [row_of[b] for b in b18]
            rows16 = [row_of[b] for b in b16]
            agg["mean1024_K18"].append(lib.aggregate_subject(z["mean1024"][rows18]))
            agg["temporal4096_K18"].append(lib.aggregate_subject(z["temporal4096"][rows18]))
            agg["meansd2048_K18"].append(lib.aggregate_subject(z["meansd2048"][rows18]))
            agg["mean1024_K16"].append(lib.aggregate_subject(z["mean1024"][rows16]))
        check(f"{ckpt}: every subject has 18 K18 + 16 K16 clips with 1024/4096/2048 float32 vectors, identities match",
              clip_ok, clip_count)
        check(f"{ckpt}: no NaN/Inf in tokens or pooled vectors", n_nan == 0 and n_inf == 0, {"nan": n_nan, "inf": n_inf})
        check(f"{ckpt}: determinism clips bitwise identical (>= 3)",
              len(run_meta["determinism"]) >= 3 and all(d["bitwise_identical"] for d in run_meta["determinism"]),
              run_meta["determinism"])
        reverified = verify_checkpoint(cfg, ckpt)
        check(f"{ckpt}: checkpoint unchanged after extraction (sha256 re-verified)",
              reverified["weights_sha256"] == run_meta["verification"]["weights_sha256"])

        sub_dir = root / "subject_level"
        if sub_dir.exists():
            sys.exit(f"{sub_dir} exists; refusing to overwrite")
        sub_dir.mkdir()
        order_path = sub_dir / "subject_order.csv"
        with open(order_path, "w", newline="") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(["row", "study", "subject", "shard"])
            for i, r in enumerate(runs):
                writer.writerow([i, r["study"], r["subject"], r["shard"]])
        shapes = {}
        for name, rows in agg.items():
            arr = np.stack(rows).astype(np.float32)
            np.save(sub_dir / f"{name}.npy", arr)
            shapes[name] = list(arr.shape)
        check(f"{ckpt}: subject-level shapes", shapes == {"mean1024_K18": [105, 1024], "temporal4096_K18": [105, 4096],
                                                         "meansd2048_K18": [105, 2048], "mean1024_K16": [105, 1024]}, shapes)
        # Blind, label-free global summaries.
        global_stats = {}
        for name in REPS:
            stacked = np.concatenate(all_clip_vectors[name]).astype(np.float64)
            global_stats[name] = {"n_clip_vectors": int(stacked.shape[0]), "mean": float(stacked.mean()),
                                  "std": float(stacked.std()), "min": float(stacked.min()), "max": float(stacked.max())}
        ts = np.array(token_stats, dtype=np.float64)
        summary[ckpt] = {
            "verification": {k: run_meta["verification"][k] for k in ("weights_sha256", "weights_sha256_expected",
                                                                       "config_sha256", "config_git_blob_sha1",
                                                                       "n_tensors", "safetensors_metadata")},
            "subjects": len(runs), "clips": clip_count, "forwards": forwards,
            "runtime_seconds": run_meta["runtime_seconds"], "peak_vram_gib": run_meta["peak_vram_gib"],
            "determinism": run_meta["determinism"], "environment": run_meta["environment"],
            "global_clip_vector_stats": global_stats,
            "token_stats_over_clips": {"mean_of_means": float(ts[:, 0].mean()), "mean_of_stds": float(ts[:, 1].mean()),
                                       "min": float(ts[:, 2].min()), "max": float(ts[:, 3].max())},
            "subject_level_shapes": shapes,
            "disk_bytes": sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        }
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            rel = path.relative_to(root)
            kind = ("clip_vectors" if path.suffix == ".npz" else "clip_qc" if path.name.endswith(".qc.json")
                    else "qa_tokens" if rel.parts[0] == "qa_tokens" else "subject_level" if rel.parts[0] == "subject_level"
                    else "run_meta")
            shard = path.name.split(".")[0] if kind in ("clip_vectors", "clip_qc") else ""
            manifest.append({"checkpoint": ckpt, "kind": kind, "path": str(path), "shard": shard,
                             "bytes": path.stat().st_size, "sha256": sha256_file(path)})

    # Integrity of inputs that must not change.
    freeze = json.loads((ART / "b31_primary_v1_freeze_checks.json").read_text())
    primary_shards = {r["shard"] for r in runs}
    tar_ok = all(sha256_file(SHARDS / f"{s}.tar") == freeze["shard_sha256"][s] for s in primary_shards)
    check("raw tars of the primary cohort: sha256 == freeze record", tar_ok, len(primary_shards))
    check("all 110 raw tars still read-only", all(not (p.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
                                                  for p in SHARDS.glob("*.tar")))
    dirty = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--untracked-files=no"],
                           capture_output=True, text=True).stdout.strip()
    check("committed artifacts/scripts unchanged (git: no modified tracked files)", not dirty, dirty)
    tracked_embed = subprocess.run(["git", "-C", str(REPO), "ls-files", "--", "*.npz", "*.npy"],
                                   capture_output=True, text=True).stdout.strip()
    check("no embedding file tracked by git", not tracked_embed, tracked_embed)

    with open(ART / "b31_embedding_manifest_v1.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(manifest[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(manifest)
    payload = {"checks": checks, "summary": summary,
               "embedding_root": str(EMBED_ROOT), "embedding_root_disk_bytes":
                   sum(p.stat().st_size for p in EMBED_ROOT.rglob("*") if p.is_file()),
               "manifest_sha256": sha256_file(ART / "b31_embedding_manifest_v1.csv"),
               "config_sha256": sha256_file(ART / "b31_representation_probe_config_v1.yaml"),
               "note": "no study labels used; no classifier, accuracy, bootstrap or permutation run"}
    (ART / "b31_embedding_extraction_checks_v1.json").write_text(json.dumps(payload, indent=1, default=str))
    failed = [c for c in checks if not c[1]]
    for n, ok, d in checks:
        print(("PASS " if ok else "FAIL ") + n + (f"  [{d}]" if not ok else ""))
    print(f"{len(checks)} checks, {len(failed)} failed")
    print(json.dumps({c: {k: s[k] for k in ("clips", "forwards", "runtime_seconds", "peak_vram_gib", "determinism",
                                             "global_clip_vector_stats", "token_stats_over_clips", "disk_bytes")}
                      for c, s in summary.items()}, indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
