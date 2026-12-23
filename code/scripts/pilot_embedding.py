#!/usr/bin/env python
"""Pilot: encode ONE 16-frame clip of ONE ReadyNeuro BOLD run with the released encoder.

Minimal reproduction of the frozen-encoder path, built only from this repository's code:

* data     -- ``fmrifm.pretrain_data.ShardReader`` (``sample_stream`` + ``decode_sample``)
              streams one WebDataset shard and stops after the first BOLD run; nothing
              is written to disk except the outputs below.
* tokens   -- the README "Tokenize without densifying" path: ``build_sampler(config)
              .build_layout(bundle)`` -> ``standardize_frames`` -> ``bold_grid.gather``
              -> clip to +/- ``preproc.clip_value``. All of the subject's patches are used
              (no 96/32 training draw), so ``valid`` is all True and nothing is padded.
* weights  -- ``fmrifm.checkpoint.load_weights`` on the exported ``model.safetensors``
              (strict ``model.encoder.load_state_dict``; the decoder keeps its random init
              and is never called, because ``model(..., compute_loss=False)`` returns the
              encoder output only).
* forward  -- as Brainmarks' ``EvalWrapper`` does it (``src/brainmarks/models/fmrifm.py``):
              ``model.eval()``, ``torch.inference_mode()``, fp16 autocast. Optionally the
              same clip is also pushed through ``EvalWrapper`` itself and compared.

Outputs go to ``<out-root>/<run-id>/`` (a new directory; an existing one is refused):
``embedding_tokens.npy`` [1, T', N, D] float32, the encoder's patch tokens;
``embedding_meanpool.npy`` [1, D], a convenience masked mean over valid tokens (NOT the
paper's read-out -- the paper trains an attention probe / logistic head on the tokens);
``input_x.npy``, ``input_coord.npy``, ``input_valid.npy``, ``patch_voxel_mask.npy`` and
``provenance.json``.

Run from the repository root, on one GPU only:

    CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 uv run --no-sync python scripts/pilot_embedding.py --run-id <new-id>
"""

from __future__ import annotations

import argparse
import datetime as dt
import gc
import hashlib
import json
import os
import platform
import shlex
import subprocess
import sys
import time
from pathlib import Path

DEFAULT_HF_MODEL_REPO = "medarc/CortexMAE-ReadyNeuro"
DEFAULT_HF_MODEL_REVISION = "42a31cfb053703cd5d20620699d79d6672ba14a4"
DEFAULT_CHECKPOINT = "readyneuro-747h/seed42"
DEFAULT_HF_CACHE = "/data1/test/cache/huggingface"
# The README's example shard, pinned to a dataset commit. LFS sha256 and size are from
# the Hub's paths-info API at that commit (recorded, not verified: only a prefix is read).
DEFAULT_DATASET_REVISION = "3f56867e2d42107dfa4dda99f4cb4a91be6d9712"
DEFAULT_SHARD = "shards/ds004604__022.tar"
SHARD_LFS_SHA256 = {
    (DEFAULT_DATASET_REVISION, DEFAULT_SHARD): (
        "1767ee1eff39cc373624198691ec93844c872ad1893cf6559af2665f12d0b2e5",
        76738560,
    )
}
DEFAULT_OUT_ROOT = "/data1/test/readyneuro/pilot"
COUNT_CHUNK = 1 << 16


# --------------------------------------------------------------------------------------
# Byte counter: the script re-invokes itself as a pipe stage so the transfer is measured.
# --------------------------------------------------------------------------------------
def _count_bytes(path: str) -> None:
    """Copy stdin to stdout and record how many bytes passed (also on a broken pipe)."""
    total = 0
    status = "eof"
    stdin, stdout = sys.stdin.buffer, sys.stdout.buffer
    try:
        while chunk := stdin.read1(COUNT_CHUNK):
            stdout.write(chunk)
            total += len(chunk)
        stdout.flush()
    except BrokenPipeError:
        status = "reader_closed"
    finally:
        Path(path).write_text(json.dumps({"bytes": total, "status": status}))
    os._exit(0)


# --------------------------------------------------------------------------------------
# Provenance helpers
# --------------------------------------------------------------------------------------
def _git(repo: Path, *args: str) -> str | None:
    try:
        return subprocess.run(
            ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 24):
            digest.update(block)
    return digest.hexdigest()


def _stats(array) -> dict:
    import numpy as np

    array = np.asarray(array)
    finite = np.isfinite(array) if array.dtype.kind == "f" else np.ones(array.shape, bool)
    out = {
        "shape": list(array.shape),
        "dtype": str(array.dtype),
        "n_nan": int(np.isnan(array).sum()) if array.dtype.kind == "f" else 0,
        "n_inf": int(np.isinf(array).sum()) if array.dtype.kind == "f" else 0,
    }
    if finite.any():
        values = array[finite].astype(np.float64)
        out |= {
            "min": float(values.min()),
            "max": float(values.max()),
            "mean": float(values.mean()),
            "std": float(values.std()),
        }
    return out


def _jsonable(value):
    """Drop nothing silently: arrays become summaries, everything else stays as is."""
    import numpy as np

    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.ndarray):
        return {"ndarray_shape": list(value.shape), "dtype": str(value.dtype)}
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, Path):
        return str(value)
    return value


def _environment(torch) -> dict:
    env = {
        "python": sys.version,
        "platform": platform.platform(),
        "torch": torch.__version__,
        "torch_cuda_build": torch.version.cuda,
        "cudnn": torch.backends.cudnn.version() if torch.backends.cudnn.is_available() else None,
        "CUDA_VISIBLE_DEVICES": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "cuda_available": torch.cuda.is_available(),
    }
    if torch.cuda.is_available():
        index = torch.cuda.current_device()
        props = torch.cuda.get_device_properties(index)
        env |= {
            "cuda_device_count_visible": torch.cuda.device_count(),
            "gpu_name": props.name,
            "gpu_capability": f"{props.major}.{props.minor}",
            "gpu_total_memory_gib": round(props.total_memory / 2**30, 2),
            "cuda_driver": _nvidia_smi_driver(),
        }
    for module in ("numpy", "webdataset", "safetensors", "einops", "huggingface_hub"):
        try:
            env[module] = __import__(module).__version__
        except Exception:  # noqa: BLE001 - provenance only
            env[module] = None
    return env


def _nvidia_smi_driver() -> str | None:
    try:
        return subprocess.run(
            ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"],
            check=True, capture_output=True, text=True,
        ).stdout.split()[0]
    except (OSError, subprocess.CalledProcessError, IndexError):
        return None


# --------------------------------------------------------------------------------------
# Main pipeline
# --------------------------------------------------------------------------------------
def resolve_checkpoint(args) -> Path:
    if args.checkpoint_dir:
        return Path(args.checkpoint_dir)
    from huggingface_hub import hf_hub_download

    # Cache only: the checkpoint is already downloaded; never fetch from here.
    weights = hf_hub_download(
        repo_id=args.hf_model_repo,
        filename=f"{args.checkpoint}/model.safetensors",
        revision=args.hf_model_revision,
        cache_dir=args.hf_cache,
        local_files_only=True,
    )
    hf_hub_download(
        repo_id=args.hf_model_repo,
        filename=f"{args.checkpoint}/config.yaml",
        revision=args.hf_model_revision,
        cache_dir=args.hf_cache,
        local_files_only=True,
    )
    return Path(weights).parent


def stream_first_run(shard_url: str, run_index: int, count_file: Path):
    """Return (bundle, bundle_json, run_decoded, run_json, raw_run_members, bytes_info)."""
    import numpy as np

    from fmrifm.pretrain_data import ShardReader

    reader = ShardReader()
    if shard_url.startswith(("http://", "https://")):
        # Same curl call webdataset makes for https://, piped through the byte counter.
        curl = ["curl", "--connect-timeout", "30", "--retry", "30", "--retry-delay", "2",
                "-f", "-s", "-L", shard_url]
        counter = [sys.executable, "-I", str(Path(__file__).resolve()), "--_count-bytes-to",
                   str(count_file)]
        source = f"pipe:{shlex.join(curl)} | {shlex.join(counter)}"
    else:
        source = shard_url  # local path or s3:// (ShardReader.stream_url handles s3)

    stream = reader.sample_stream(source)
    bundle = bundle_json = run = run_json = run_members = None
    seen_runs = 0
    try:
        for sample in stream:
            meta = json.loads(sample["json"])
            decoded = reader.decode_sample(sample)
            if bundle is None:
                if decoded["_kind"] != "bundle":
                    raise RuntimeError(f"{shard_url}: first sample is not a subject bundle")
                bundle, bundle_json = decoded, meta
                continue
            if decoded["_kind"] != "bold":
                continue
            subject = bundle["__key__"]
            if not decoded["__key__"].startswith(f"{subject}__"):
                raise RuntimeError(f"run {decoded['__key__']!r} does not belong to {subject!r}")
            if seen_runs == run_index:
                run, run_json = decoded, meta
                run_members = sorted(k for k in sample if not k.startswith("__"))
                run["_raw_values_dtype"] = str(np.load(
                    __import__("io").BytesIO(sample["values.npy"]), allow_pickle=False).dtype)
                break
            seen_runs += 1
    finally:
        stream.close()
        del stream
        gc.collect()

    if run is None:
        raise RuntimeError(f"{shard_url}: fewer than {run_index + 1} BOLD runs")

    bytes_info = {"method": "local/s3 (not counted)"}
    if source.startswith("pipe:"):
        for _ in range(100):  # the counter writes once the reader end of the pipe closes
            if count_file.exists():
                break
            time.sleep(0.1)
        bytes_info = (json.loads(count_file.read_text()) if count_file.exists()
                      else {"bytes": None, "status": "counter did not report"})
        bytes_info["method"] = "bytes curl wrote into the pipe (excludes TCP buffering)"
        count_file.unlink(missing_ok=True)
    return bundle, bundle_json, run, run_json, run_members, bytes_info


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--shard-url", default=None,
                        help="shard to read (default: README example shard at a pinned HF dataset commit)")
    parser.add_argument("--dataset-revision", default=DEFAULT_DATASET_REVISION)
    parser.add_argument("--shard-path", default=DEFAULT_SHARD)
    parser.add_argument("--checkpoint", default=DEFAULT_CHECKPOINT)
    parser.add_argument("--checkpoint-dir", default=None,
                        help="directory with model.safetensors + config.yaml (default: HF cache)")
    parser.add_argument("--hf-model-repo", default=DEFAULT_HF_MODEL_REPO)
    parser.add_argument("--hf-model-revision", default=DEFAULT_HF_MODEL_REVISION)
    parser.add_argument("--hf-cache", default=DEFAULT_HF_CACHE)
    parser.add_argument("--run-index", type=int, default=0, help="which BOLD run of the shard (0 = first)")
    parser.add_argument("--clip-index", type=int, default=0, help="which non-overlapping clip (0 = first)")
    parser.add_argument("--out-root", default=DEFAULT_OUT_ROOT)
    parser.add_argument("--run-id", default=None, help="output subdirectory (default: timestamp)")
    parser.add_argument("--device", default="cuda")
    parser.add_argument("--no-evalwrapper-check", action="store_true",
                        help="skip re-encoding the clip through Brainmarks' EvalWrapper")
    parser.add_argument("--_count-bytes-to", dest="count_bytes_to", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    if args.count_bytes_to:
        _count_bytes(args.count_bytes_to)  # never returns

    if args.device.startswith("cuda") and not os.environ.get("CUDA_VISIBLE_DEVICES"):
        parser.error("set CUDA_VISIBLE_DEVICES (e.g. CUDA_VISIBLE_DEVICES=1) so only one GPU is used")

    import numpy as np
    import torch

    from fmrifm.checkpoint import load_weights
    from fmrifm.config import parse_config
    from fmrifm.model import build_model
    from fmrifm.pretrain_data import build_sampler, standardize_frames

    started = dt.datetime.now(dt.timezone.utc).astimezone()
    repo = Path(__file__).resolve().parent.parent
    shard_url = args.shard_url or (
        f"https://huggingface.co/datasets/medarc/ReadyNeuro/resolve/"
        f"{args.dataset_revision}/{args.shard_path}"
    )
    run_id = args.run_id or started.strftime("%Y%m%dT%H%M%S")
    out_dir = Path(args.out_root) / run_id
    if out_dir.exists():
        parser.error(f"{out_dir} already exists; pick another --run-id")
    out_dir.mkdir(parents=True)

    def log(message: str) -> None:
        print(f"[pilot] {message}", flush=True)

    # ---- model -------------------------------------------------------------------------
    ckpt_dir = resolve_checkpoint(args)
    weights_path, config_path = ckpt_dir / "model.safetensors", ckpt_dir / "config.yaml"
    config = parse_config(["--config", str(config_path)])
    model = build_model(config)
    n_total = sum(p.numel() for p in model.parameters())
    n_encoder = sum(p.numel() for p in model.encoder.parameters())
    load_weights(weights_path, model)  # strict, encoder only
    from safetensors import safe_open

    with safe_open(weights_path, "pt") as handle:
        file_keys = sorted(handle.keys())
        file_meta = handle.metadata()
    encoder_keys = sorted(model.encoder.state_dict())
    if file_keys != encoder_keys:  # load_weights is strict already; this is belt and braces
        raise RuntimeError("safetensors keys differ from model.encoder.state_dict()")
    device = torch.device(args.device)
    model = model.to(device).eval()
    log(f"weights {weights_path} ({len(file_keys)} encoder tensors, step {file_meta.get('step')})")

    # ---- data --------------------------------------------------------------------------
    t0 = time.time()
    bundle, bundle_json, run, run_json, run_members, bytes_info = stream_first_run(
        shard_url, args.run_index, out_dir / ".bytes.json"
    )
    log(f"streamed bundle {bundle['__key__']} + run {run['__key__']} in {time.time() - t0:.1f}s, "
        f"{bytes_info.get('bytes')} bytes")

    sampler = build_sampler(config)
    layout = sampler.build_layout(bundle)
    T, limit = config.preproc.clip_frames, config.preproc.clip_value
    frames_by_voxel = run["bold_values"][layout.bold_rows].T.astype(np.float32)  # (frames, cortical voxels)
    n_frames = frames_by_voxel.shape[0]
    n_clips = n_frames // T
    if args.clip_index >= n_clips:
        raise RuntimeError(f"run has {n_frames} frames = {n_clips} clips of {T}; clip {args.clip_index} absent")
    patches = layout.bold_grid.gather(standardize_frames(frames_by_voxel))  # (frames, patches, 216)
    start = args.clip_index * T
    x_np = np.clip(patches[start : start + T], -limit, limit).astype(np.float32)[None]  # (1, T, N, P)
    coord_np = layout.bold_centers.astype(np.float32)[None]  # (1, N, 3), world mm
    valid_np = np.ones(coord_np.shape[:2], dtype=bool)  # one subject, nothing padded
    voxel_mask = layout.bold_grid.valid_voxels  # (N, 216): cortical voxels within each patch
    log(f"x {x_np.shape} {x_np.dtype}, coord {coord_np.shape}, valid {valid_np.shape} (all True), "
        f"frames {n_frames}, clip [{start}, {start + T})")

    # ---- forward (EvalWrapper semantics: eval + inference_mode + fp16 autocast) --------
    x = torch.from_numpy(x_np).to(device)
    coord = torch.from_numpy(coord_np).to(device)
    valid = torch.from_numpy(valid_np).to(device)
    if device.type == "cuda":
        torch.cuda.reset_peak_memory_stats(device)
    t0 = time.time()
    with torch.inference_mode(), torch.autocast(device.type, dtype=torch.float16):
        hidden = model(x.float(), coord.float(), valid=valid, compute_loss=False)
    if device.type == "cuda":
        torch.cuda.synchronize(device)
    forward_s = time.time() - t0
    raw_dtype = str(hidden.dtype)
    tokens = hidden.float().cpu().numpy()  # (1, T', N, D)
    peak_gib = torch.cuda.max_memory_allocated(device) / 2**30 if device.type == "cuda" else None
    log(f"encoder output {tuple(hidden.shape)} {raw_dtype} in {forward_s:.2f}s, peak {peak_gib} GiB")

    evalwrapper = {"ran": False}
    if not args.no_evalwrapper_check:
        # Brainmarks itself is the optional `eval` extra; without it, stand in for its two
        # names exactly as tests/conftest.py does, so the repo's EvalWrapper can be imported.
        try:
            import brainmarks.models.base  # noqa: F401
            import brainmarks.models.registry  # noqa: F401
            stubbed = False
        except ImportError:
            import types
            from collections import namedtuple

            base = types.ModuleType("brainmarks.models.base")
            base.Embeddings = namedtuple("Embeddings", "cls pooled tokens pad_mask")
            registry = types.ModuleType("brainmarks.models.registry")
            registry.register_model = lambda function: function
            sys.modules.setdefault("brainmarks.models.base", base)
            sys.modules.setdefault("brainmarks.models.registry", registry)
            stubbed = True
        from brainmarks.models.fmrifm import EvalWrapper

        wrapper = EvalWrapper(model, clip_frames=T)
        emb = wrapper({"x": x, "coord": coord, "valid": valid})
        wrapped = emb.tokens.reshape(tokens.shape).cpu().numpy()
        evalwrapper = {
            "ran": True,
            "brainmarks_stubbed_like_tests_conftest": stubbed,
            "tokens_shape": list(emb.tokens.shape),
            "pad_mask_any": bool(emb.pad_mask.any()),
            "bitwise_equal": bool(np.array_equal(wrapped, tokens)),
            "max_abs_diff": float(np.abs(wrapped - tokens).max()),
        }
        log(f"EvalWrapper cross-check: {evalwrapper}")

    # ---- checks and save ---------------------------------------------------------------
    token_stats = _stats(tokens)
    finite = token_stats["n_nan"] == 0 and token_stats["n_inf"] == 0
    meanpool = tokens.mean(axis=(1, 2))  # valid is all True, so this is the masked mean
    np.save(out_dir / "embedding_tokens.npy", tokens)
    np.save(out_dir / "embedding_meanpool.npy", meanpool)
    np.save(out_dir / "input_x.npy", x_np)
    np.save(out_dir / "input_coord.npy", coord_np)
    np.save(out_dir / "input_valid.npy", valid_np)
    np.save(out_dir / "patch_voxel_mask.npy", voxel_mask)

    git_status = _git(repo, "status", "--porcelain")
    provenance = {
        "pipeline": "scripts/pilot_embedding.py",
        "run_id": run_id,
        "started": started.isoformat(),
        "finished": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(),
        "command": [sys.executable, *sys.argv],
        "repo": {
            "path": str(repo),
            "commit": _git(repo, "rev-parse", "HEAD"),
            "dirty_files": git_status.splitlines() if git_status else [],
            "script_sha256": _sha256(Path(__file__).resolve()),
        },
        "checkpoint": {
            "name": args.checkpoint,
            "hf_repo": args.hf_model_repo,
            "hf_revision": args.hf_model_revision,
            "dir": str(ckpt_dir),
            "weights_sha256": _sha256(weights_path),
            "weights_bytes": weights_path.stat().st_size,
            "safetensors_metadata": file_meta,
            "n_tensors": len(file_keys),
            "encoder_only": not any(k.startswith(("decoder", "encoder.")) for k in file_keys),
            "load": "fmrifm.checkpoint.load_weights -> model.encoder.load_state_dict(strict=True)",
            "params_total_build_model": n_total,
            "params_encoder": n_encoder,
            "params_decoder_random_init_unused": n_total - n_encoder,
            "config_yaml": config_path.read_text(),
        },
        "config_resolved": {
            "model": _jsonable(vars(config.model)),
            "preproc": _jsonable(vars(config.preproc)),
            "pos_min_wavelength": config.model.resolved_pos_min_wavelength,
        },
        "input": {
            "shard_url": shard_url,
            "dataset_revision": args.dataset_revision if args.shard_url is None else None,
            "shard_lfs_sha256_from_hub": (SHARD_LFS_SHA256.get((args.dataset_revision, args.shard_path))
                                          if args.shard_url is None else None),
            "bytes_streamed": bytes_info,
            "subject_key": bundle["__key__"],
            "run_key": run["__key__"],
            "run_index": args.run_index,
            "run_members": run_members,
            "run_values_stored_dtype": run["_raw_values_dtype"],
            "bundle_json": _jsonable(bundle_json),
            "run_json": _jsonable(run_json),
            "bold_shape": list(bundle["bold_shape"]),
            "bold_affine": np.asarray(bundle["bold_affine"]).reshape(4, 4).tolist(),
            "n_inbrain_voxels": int(len(bundle["bold_idx"])),
            "n_cortical_voxels": int(layout.bold_rows.sum()),
            "run_frames": int(n_frames),
            "frame_interval_s": "1.0 per README/ARCHITECTURE (resampled to 1 s); see run_json for source TR",
            "clip_frames": T,
            "clip_index": args.clip_index,
            "clip_frame_range": [start, start + T],
            "n_full_clips_in_run": int(n_clips),
            "n_patches": int(coord_np.shape[1]),
            "patch_size_vox": config.model.patch_size,
            "patch_valid_fraction_threshold": config.preproc.patch_valid_fraction_threshold,
            "patch_cortical_voxel_fraction": _stats(voxel_mask.mean(axis=1)),
            "coord_world_mm": _stats(coord_np),
            "valid": {"all_true": bool(valid_np.all()), "n_valid": int(valid_np.sum()),
                      "note": "single subject, no padding to a max_patches budget"},
            "x_before_model": _stats(x_np),
            "x_fraction_at_clip_limit": float((np.abs(x_np) >= limit).mean()),
            "preprocessing": ("ShardReader.decode_sample (int8*scale -> float16) -> rows bold_cortical_gm "
                              "-> standardize_frames (per-frame z across cortical voxels, whole run) "
                              "-> PatchGrid.gather -> clip +/-clip_value"),
        },
        "forward": {
            "mode": "model.eval(); torch.inference_mode(); torch.autocast(float16); compute_loss=False",
            "device": str(device),
            "compiled": False,
            "seconds": forward_s,
            "peak_allocated_gib": peak_gib,
            "raw_output_dtype": raw_dtype,
            "saved_dtype": "float32",
            "decoder_called": False,
        },
        "output": {
            "dir": str(out_dir),
            "embedding_tokens": token_stats | {"axes": "[batch, time_tokens (16 frames / 4), patches, dim]"},
            "embedding_meanpool": _stats(meanpool) | {
                "note": "convenience mean over all valid tokens; not the paper's read-out"},
            "finite": finite,
            "evalwrapper_check": evalwrapper,
        },
        "environment": _environment(torch),
    }
    (out_dir / "provenance.json").write_text(json.dumps(provenance, indent=2, default=str) + "\n")
    log(f"tokens {token_stats}")
    log(f"saved to {out_dir}")
    if not finite:
        log("FAIL: NaN/Inf in encoder output")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
