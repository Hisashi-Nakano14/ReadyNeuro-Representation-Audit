#!/usr/bin/env python
"""Extract pre-registered b31 primary v1 clip representations for ONE checkpoint (one process).

Follows artifacts/b31_representation_probe_config_v1.yaml. No classifier, no accuracy, no study-level
statistics. Run selection and clip blocks are read from the frozen CSVs only (never recomputed).

Per subject, the union of the frozen K=18 and K=16 block indices is forwarded, one block per forward
(batch size 1), under model.eval(), torch.inference_mode() and fp16 autocast, without torch.compile.
Each block's tokens [4, N, 1024] are pooled into mean1024 / temporal4096 / meansd2048 (float64
accumulate, float32 storage) with scripts/b31_probe_lib.pool_clip. Full tokens are kept only for the
pre-registered QA clips (K=18 clip_index 0 of the rank-1 primary subject of ds000030, ds000201,
ds000221), which are also re-forwarded at the end as the determinism check.

    CUDA_VISIBLE_DEVICES=1 OMP_NUM_THREADS=8 uv run --no-sync python scripts/b31_extract_embeddings.py \
        --checkpoint readyneuro-747h/seed42
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
SHARDS = Path("/data1/test/readyneuro/raw/b31_primary_v1/shards")
EMBED_ROOT = Path("/data1/test/readyneuro/embeddings/b31_primary_v1")
HF_CACHE = Path("/data1/test/cache/huggingface")
TREE = Path("/data1/test/readyneuro/sources/hf_model_card/tree_42a31cfb.json")
QA_STUDIES = ["ds000030", "ds000201", "ds000221"]
sys.path.insert(0, str(REPO / "scripts"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 24):
            digest.update(block)
    return digest.hexdigest()


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def load_config() -> dict:
    import yaml

    return yaml.safe_load((ART / "b31_representation_probe_config_v1.yaml").read_text())


def verify_checkpoint(cfg: dict, checkpoint: str) -> dict:
    """Locate the pinned snapshot and check it against the pre-registration. Raises on mismatch."""
    from safetensors import safe_open

    entry = next(c for c in cfg["checkpoints"] if c["id"] == checkpoint)
    snap = HF_CACHE / "models--medarc--CortexMAE-ReadyNeuro" / "snapshots" / entry["hf_revision"] / checkpoint
    weights, config_yaml = snap / "model.safetensors", snap / "config.yaml"
    tree = {x["path"]: x for x in json.loads(TREE.read_text())}
    out = {"checkpoint": checkpoint, "hf_repo": entry["hf_repo"], "hf_revision": entry["hf_revision"],
           "weights_path": str(weights), "config_path": str(config_yaml)}
    out["weights_sha256"] = sha256_file(weights)
    out["weights_sha256_expected"] = entry["sha256"]
    out["weights_lfs_oid_in_pinned_tree"] = tree[entry["file"]]["lfs"]["oid"]
    out["config_sha256"] = sha256_file(config_yaml)
    out["config_git_blob_sha1"] = git_blob_sha1(config_yaml.read_bytes())
    out["config_git_blob_expected_from_pinned_tree"] = tree[f"{checkpoint}/config.yaml"]["oid"]
    with safe_open(weights, "pt") as handle:
        meta = handle.metadata()
        out["n_tensors"] = len(list(handle.keys()))
    out["safetensors_metadata"] = meta
    problems = []
    if out["weights_sha256"] != entry["sha256"]:
        problems.append("weights sha256 != pre-registered")
    if out["weights_sha256"] != out["weights_lfs_oid_in_pinned_tree"]:
        problems.append("weights sha256 != pinned tree LFS oid")
    if out["config_git_blob_sha1"] != out["config_git_blob_expected_from_pinned_tree"]:
        problems.append("config.yaml blob != pinned tree")
    if int(meta.get("step", -1)) != entry["step"]:
        problems.append(f"step {meta.get('step')} != {entry['step']}")
    if meta.get("artifact") != "fmrifm-encoder" or out["n_tensors"] != 196:
        problems.append("not the 196-tensor fmrifm encoder export")
    out["problems"] = problems
    if problems:
        raise SystemExit(f"checkpoint verification FAILED for {checkpoint}: {problems}")
    return out


def frozen_plan() -> tuple[list[dict], dict, dict]:
    runs = [r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"]
    runs.sort(key=lambda r: (r["study"], r["subject"]))  # fixed subject row order
    k18, k16 = {}, {}
    for name, target in (("b31_primary_v1_final_clips.csv", k18), ("b31_primary_v1_final_clips_k16.csv", k16)):
        for c in csv.DictReader(open(ART / name)):
            target.setdefault(c["shard"], []).append(c)
    for target in (k18, k16):
        for v in target.values():
            v.sort(key=lambda c: int(c["clip_index"]))
    return runs, k18, k16


def qa_clips(runs: list[dict], k18: dict) -> list[tuple[str, int]]:
    out = []
    for study in QA_STUDIES:
        rank1 = next(r for r in runs if r["study"] == study and r["rank_within_study"] == "1")
        out.append((rank1["shard"], int(k18[rank1["shard"]][0]["block_index"])))
    return out


def stats(array) -> dict:
    import numpy as np

    a = np.asarray(array, dtype=np.float64)
    finite = np.isfinite(a)
    v = a[finite]
    return {"n_nan": int(np.isnan(a).sum()), "n_inf": int(np.isinf(a).sum()),
            "mean": float(v.mean()) if v.size else None, "std": float(v.std()) if v.size else None,
            "min": float(v.min()) if v.size else None, "max": float(v.max()) if v.size else None}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--checkpoint", required=True, choices=["readyneuro-747h/seed42", "readyneuro-22373h/seed42"])
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args(argv)

    cfg = load_config()
    verification = verify_checkpoint(cfg, args.checkpoint)
    print(json.dumps({k: v for k, v in verification.items() if k != "safetensors_metadata"}, indent=1))
    if args.verify_only:
        return 0
    if os.environ.get("CUDA_VISIBLE_DEVICES") != "1":
        sys.exit("run with CUDA_VISIBLE_DEVICES=1")

    import numpy as np
    import torch

    torch.set_num_threads(int(cfg["compute"]["cpu_threads_max"]))
    from fmrifm.checkpoint import load_weights
    from fmrifm.config import parse_config
    from fmrifm.model import build_model
    from fmrifm.pretrain_data import ShardReader, build_sampler, standardize_frames

    import b31_probe_lib as lib

    out_dir = EMBED_ROOT / args.checkpoint
    if out_dir.exists():
        sys.exit(f"{out_dir} exists; refusing to overwrite")
    (out_dir / "clips").mkdir(parents=True)
    (out_dir / "qa_tokens").mkdir()

    started = dt.datetime.now(dt.timezone.utc).astimezone()
    t_start = time.time()
    model_cfg = parse_config(["--config", verification["config_path"]])
    model = build_model(model_cfg)
    load_weights(verification["weights_path"], model)       # strict, encoder only
    device = torch.device("cuda")
    model = model.to(device).eval()
    data_cfg = parse_config(["--config", str(REPO / "configs/model.yaml")])
    sampler = build_sampler(data_cfg)
    limit = data_cfg.preproc.clip_value
    reader = ShardReader()

    runs, k18, k16 = frozen_plan()
    qa = set(qa_clips(runs, k18))
    torch.cuda.reset_peak_memory_stats(device)

    def forward(x_np, coord_np):
        x = torch.from_numpy(x_np[None]).to(device)
        coord = torch.from_numpy(coord_np[None]).to(device)
        valid = torch.ones(coord.shape[:2], dtype=torch.bool, device=device)
        with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
            hidden = model(x.float(), coord.float(), valid=valid, compute_loss=False)
        return hidden[0]                                       # [4, N, 1024], raw autocast dtype

    subject_qc, manifest_rows, qa_saved, determinism = [], [], {}, []
    inputs_for_recheck = {}
    for n_subj, run in enumerate(runs, 1):
        t0 = time.time()
        shard = run["shard"]
        blocks18 = [int(c["block_index"]) for c in k18[shard]]
        blocks16 = [int(c["block_index"]) for c in k16[shard]]
        union = sorted(set(blocks18) | set(blocks16))
        stream = iter(reader.sample_stream(str(SHARDS / f"{shard}.tar")))
        bundle = reader.decode_sample(next(stream))
        layout = sampler.build_layout(bundle)
        bold = None
        for sample in stream:
            decoded = reader.decode_sample(sample)
            if decoded["__key__"] == run["run_key"]:
                bold = decoded
                break
        if bold is None:
            raise RuntimeError(f"{shard}: frozen run {run['run_key']} not found")
        frames_by_voxel = bold["bold_values"][layout.bold_rows].T.astype(np.float32)
        if frames_by_voxel.shape[0] != int(run["frames"]):
            raise RuntimeError(f"{shard}: frames {frames_by_voxel.shape[0]} != frozen {run['frames']}")
        if len(layout.bold_grid) != int(run["cortical_patches"]):
            raise RuntimeError(f"{shard}: patches {len(layout.bold_grid)} != frozen {run['cortical_patches']}")
        patches = layout.bold_grid.gather(standardize_frames(frames_by_voxel))
        coord_np = layout.bold_centers.astype(np.float32)
        pooled = {"mean1024": [], "temporal4096": [], "meansd2048": []}
        clip_qc = []
        for b in union:
            start, end = b * lib.BLOCK, b * lib.BLOCK + lib.BLOCK
            x_np = np.clip(patches[start:end], -limit, limit).astype(np.float32)
            tokens = forward(x_np, coord_np)
            tok = tokens.float().cpu().numpy()
            reps = lib.pool_clip(tok)
            for name in pooled:
                pooled[name].append(reps[name])
            q = {"block_index": b, "start_frame": start, "end_frame": end, "in_K18": b in blocks18,
                 "in_K16": b in blocks16, "input_sha256": hashlib.sha256(x_np.tobytes()).hexdigest(),
                 "output_shape": list(tokens.shape), "output_dtype": str(tokens.dtype),
                 "valid_patches": int(coord_np.shape[0]), **stats(tok),
                 "pooled_finite": all(bool(np.isfinite(v).all()) for v in reps.values())}
            clip_qc.append(q)
            if (shard, b) in qa:
                np.save(out_dir / "qa_tokens" / f"{shard}__block{b:03d}.npy", tokens.cpu().numpy())
                qa_saved[(shard, b)] = tok
                inputs_for_recheck[(shard, b)] = (x_np, coord_np)
        arrays = {name: np.stack(v).astype(np.float32) for name, v in pooled.items()}
        npz_path = out_dir / "clips" / f"{shard}.npz"
        np.savez(npz_path, block_index=np.array(union, dtype=np.int64),
                 start_frame=np.array(union, dtype=np.int64) * lib.BLOCK,
                 end_frame=np.array(union, dtype=np.int64) * lib.BLOCK + lib.BLOCK,
                 in_K18=np.array([b in blocks18 for b in union]), in_K16=np.array([b in blocks16 for b in union]),
                 **arrays)
        qc = {"study": run["study"], "subject": run["subject"], "shard": shard, "run_key": run["run_key"],
              "checkpoint": args.checkpoint, "checkpoint_sha256": verification["weights_sha256"],
              "frames": int(run["frames"]), "valid_patches": int(coord_np.shape[0]),
              "n_blocks_forwarded": len(union), "n_K18": len(blocks18), "n_K16": len(blocks16),
              "K18_blocks_present": sorted(blocks18) == sorted(set(blocks18) & set(union)),
              "shapes": {k: list(v.shape) for k, v in arrays.items()},
              "seconds": round(time.time() - t0, 3), "clips": clip_qc}
        (out_dir / "clips" / f"{shard}.qc.json").write_text(json.dumps(qc, indent=1))
        subject_qc.append(qc)
        if n_subj % 10 == 0 or n_subj == len(runs):
            print(f"[extract] {args.checkpoint} {n_subj}/{len(runs)} subjects, {time.time() - t_start:.0f}s", flush=True)

    # Determinism: re-forward the pre-registered QA clips with identical inputs.
    for (shard, b), (x_np, coord_np) in sorted(inputs_for_recheck.items()):
        again = forward(x_np, coord_np).float().cpu().numpy()
        first = qa_saved[(shard, b)]
        determinism.append({"shard": shard, "block_index": b, "bitwise_identical": bool(np.array_equal(first, again)),
                            "max_abs_diff": float(np.abs(first - again).max())})
    runtime = time.time() - t_start
    peak = torch.cuda.max_memory_allocated(device) / 2**30
    props = torch.cuda.get_device_properties(0)
    run_meta = {
        "checkpoint": args.checkpoint, "verification": verification, "started": started.isoformat(),
        "finished": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(), "runtime_seconds": runtime,
        "peak_vram_gib": peak, "determinism": determinism, "qa_clips": sorted(map(list, qa)),
        "n_subjects": len(subject_qc), "n_forwards": sum(q["n_blocks_forwarded"] for q in subject_qc),
        "environment": {"python": sys.version.split()[0], "torch": torch.__version__, "cuda": torch.version.cuda,
                        "gpu": props.name, "CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"),
                        "torch_threads": torch.get_num_threads(), "OMP_NUM_THREADS": os.environ.get("OMP_NUM_THREADS"),
                        "platform": platform.platform(),
                        "git_commit": subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True,
                                                     text=True).stdout.strip()},
        "config_sha256": sha256_file(ART / "b31_representation_probe_config_v1.yaml"),
    }
    (out_dir / "extraction_run.json").write_text(json.dumps(run_meta, indent=1, default=str))
    print(json.dumps({k: run_meta[k] for k in ("runtime_seconds", "peak_vram_gib", "determinism", "n_subjects",
                                               "n_forwards")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
