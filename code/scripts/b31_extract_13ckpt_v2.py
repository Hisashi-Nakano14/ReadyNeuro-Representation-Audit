#!/usr/bin/env python
"""v2 (amendment v1): run the FROZEN pilot extraction (scripts/b31_extract_embeddings.py main()) for the 13-checkpoint plan.

Changes from v1 (amendment 1.6): GPU 1 only, checkpoints sequential, NO GPU-0 mapping (option removed);
random-init outputs under /data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed<s>/.

The pilot script is not modified. This wrapper only:
  (i)   replaces the checkpoint registry returned by load_config() with the 13 entries of
        artifacts/b31_decodability_13ckpt_config_v2.yaml (same fields: id, hf_repo, hf_revision, file, sha256, step);
  (ii)  lifts the argparse `choices` restriction on --checkpoint;
  (iii) [v1 GPU-0 mapping removed in v2] the process must be started with CUDA_VISIBLE_DEVICES=1 (pilot guard);
  (iv)  random-init mode (design document D3): builds the encoder with a fixed seed and does NOT load weights
        (fmrifm.checkpoint.load_weights is replaced by a recorder); the architecture config comes from
        readyneuro-747h/seed42 (identical config.yaml for all 13); output root
        /data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed<s>/ (the frozen main() appends the
        checkpoint name, so files land in seed<s>/readyneuro-747h/seed42/).
Resume: a checkpoint whose output directory holds extraction_run.json is skipped; an output directory without it is
renamed to <dir>.incomplete_<timestamp> (never deleted) before the run is repeated.

USER-STARTED ONLY (GPU, ~1 h per checkpoint). --dry-run uses no GPU.

  python scripts/b31_extract_13ckpt_v2.py --dry-run --full-checksums
  CUDA_VISIBLE_DEVICES=1 python scripts/b31_extract_13ckpt_v2.py --checkpoints readyneuro-1520h/seed42 --i-am-the-user-starting-a-long-job
  CUDA_VISIBLE_DEVICES=1 python scripts/b31_extract_13ckpt_v2.py --random-init-seeds 101 --i-am-the-user-starting-a-long-job
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
GUARD = "--i-am-the-user-starting-a-long-job"
EMBED_ROOT = Path("/data1/test/readyneuro/embeddings/b31_primary_v1")
RANDOM_ROOT = Path("/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init")
ARCH_CKPT = "readyneuro-747h/seed42"
PILOT = {"readyneuro-747h/seed42", "readyneuro-22373h/seed42"}
RANDOM_SEEDS = (101, 202, 303, 404, 505)


def plan_config() -> dict:
    import yaml

    return yaml.safe_load((ART / "b31_decodability_13ckpt_config_v2.yaml").read_text())


def registry() -> list[dict]:
    return [{k: c[k] for k in ("id", "hf_repo", "hf_revision", "file", "sha256", "step")} for c in plan_config()["checkpoints"]]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(1 << 24):
            h.update(block)
    return h.hexdigest()


def prepare_out_dir(out_dir: Path) -> str:
    if (out_dir / "extraction_run.json").exists():
        return "complete"
    if out_dir.exists():
        target = out_dir.with_name(out_dir.name + ".incomplete_" + dt.datetime.now().strftime("%Y%m%dT%H%M%S"))
        shutil.move(str(out_dir), str(target))
        return f"moved incomplete output to {target}"
    return "absent"


def patch_pilot_module(ex, extra_registry: list[dict]):
    import argparse as ap

    original_load = ex.load_config

    def load_config():
        cfg = original_load()
        cfg = dict(cfg)
        cfg["checkpoints"] = extra_registry
        return cfg

    ex.load_config = load_config
    original_add = ap.ArgumentParser.add_argument

    def add_argument(self, *args, **kwargs):
        if args and args[0] == "--checkpoint":
            kwargs.pop("choices", None)
        return original_add(self, *args, **kwargs)

    ap.ArgumentParser.add_argument = add_argument


def gpu_info() -> dict:
    import os as _os

    if _os.environ.get("CUDA_VISIBLE_DEVICES") != "1":
        sys.exit("v2 runs on GPU 1 only: start the process with CUDA_VISIBLE_DEVICES=1")
    import torch

    return {"physical_gpu_index": 1, "device_name": torch.cuda.get_device_name(0), "gpu_mapping": "none (v2)"}


def run_checkpoint(ckpt: str) -> dict:
    import b31_extract_embeddings as ex

    out_dir = EMBED_ROOT / ckpt
    state = prepare_out_dir(out_dir)
    if state == "complete":
        return {"checkpoint": ckpt, "status": "skipped (complete)"}
    info = gpu_info()
    patch_pilot_module(ex, registry())
    started = dt.datetime.now().isoformat()
    rc = ex.main(["--checkpoint", ckpt])
    (out_dir / "wrapper_run.json").write_text(json.dumps({"checkpoint": ckpt, "started": started, "prior_state": state,
                                                          "return_code": rc, **info}, indent=1))
    return {"checkpoint": ckpt, "status": f"ran (rc={rc})", "prior_state": state}


def run_random_init(seed: int) -> dict:
    import numpy as np
    import random
    import torch

    import b31_baseline_lib as bl
    import b31_extract_embeddings as ex
    import fmrifm.checkpoint as fck
    import fmrifm.model as fmodel

    root = RANDOM_ROOT / f"seed{seed}"
    out_dir = root / ARCH_CKPT
    state = prepare_out_dir(out_dir)
    if state == "complete":
        return {"seed": seed, "status": "skipped (complete)"}
    info = gpu_info()
    patch_pilot_module(ex, registry())
    ex.EMBED_ROOT = root
    record = {}
    original_build = fmodel.build_model

    def seeded_build(config):
        torch.manual_seed(seed)
        np.random.seed(seed)
        random.seed(seed)
        model = original_build(config)
        record["encoder_state_dict_sha256_at_init"] = bl.state_dict_sha256(model.encoder.state_dict())
        return model

    def no_load(path, model, probe=None):
        record["load_weights_called_with"] = str(path)
        record["weights_loaded"] = False

    fmodel.build_model = seeded_build
    fck.load_weights = no_load
    started = dt.datetime.now().isoformat()
    rc = ex.main(["--checkpoint", ARCH_CKPT])
    meta = {"seed": seed, "started": started, "prior_state": state, "return_code": rc,
            "architecture_config_from": ARCH_CKPT, "weights_loaded": False, **record, **info,
            "note": "extraction_run.json / qc.json fields 'checkpoint' and 'checkpoint_sha256' refer to the architecture "
                    "source; NO weights were loaded (see this file)"}
    (out_dir / "random_init.json").write_text(json.dumps(meta, indent=1))
    return {"seed": seed, "status": f"ran (rc={rc})", "prior_state": state, **record}


def dry_run(args) -> int:
    """No GPU: inputs, checksums, output locations and argument parsing only."""
    import csv

    report = {"checks": []}

    def check(name, ok, detail=""):
        report["checks"].append((name, bool(ok), detail))

    cfg = plan_config()
    reg = registry()
    check("13 checkpoints in plan config", len(reg) == 13, len(reg))
    probe_cfg = __import__("yaml").safe_load((ART / "b31_representation_probe_config_v1.yaml").read_text())
    for key, path in (("clips_k18", "b31_primary_v1_final_clips.csv"), ("clips_k16", "b31_primary_v1_final_clips_k16.csv"),
                      ("cohort_final_runs", "b31_primary_v1_final_runs.csv")):
        check(f"frozen input {path} sha256 == probe config", sha256_file(ART / path) == probe_cfg["freeze_hashes_sha256"][key])
    freeze = json.loads((ART / "b31_primary_v1_freeze_checks.json").read_text())
    shards = Path("/data1/test/readyneuro/raw/b31_primary_v1/shards")
    primary = [r["shard"] for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"]
    present = all((shards / f"{s}.tar").exists() for s in primary)
    check("105 primary raw tars present and read-only", present and all(not os.access(shards / f"{s}.tar", os.W_OK) for s in primary))
    if args.full_checksums and present:
        bad = [s for s in primary if sha256_file(shards / f"{s}.tar") != freeze["shard_sha256"][s]]
        check("raw tar sha256 == freeze record (105)", not bad, bad[:5])
    cache = Path("/data1/test/cache/huggingface/models--medarc--CortexMAE-ReadyNeuro/snapshots")
    status = {}
    for c in reg:
        w = cache / c["hf_revision"] / c["file"]
        out = EMBED_ROOT / c["id"]
        entry = {"weights_present": w.exists(), "output_dir": str(out),
                 "output_state": "complete" if (out / "extraction_run.json").exists() else ("partial" if out.exists() else "absent")}
        if w.exists() and args.full_checksums:
            entry["weights_sha256_ok"] = sha256_file(w) == c["sha256"]
        status[c["id"]] = entry
    report["checkpoints"] = status
    check("pilot checkpoints: weights present, sha256 ok, outputs complete",
          all(status[p]["weights_present"] and status[p].get("weights_sha256_ok", True) and status[p]["output_state"] == "complete"
              for p in PILOT))
    report["to_download"] = [c for c, s in status.items() if not s["weights_present"]]
    report["to_extract"] = [c for c, s in status.items() if s["output_state"] != "complete"]
    report["random_init_outputs"] = {s: ("complete" if (RANDOM_ROOT / f"seed{s}" / ARCH_CKPT / "extraction_run.json").exists()
                                         else "absent") for s in RANDOM_SEEDS}
    usage = shutil.disk_usage("/data1")
    report["data1_free_bytes"] = usage.free
    report["random_init_root"] = str(RANDOM_ROOT)
    check("random-init root is outside the pretrained embedding tree", not str(RANDOM_ROOT).startswith(str(EMBED_ROOT) + "/"))
    check("/data1 free space > 50 GB", usage.free > 50e9, usage.free)
    parser_ok = True
    try:
        build_parser().parse_args(["--checkpoints", "readyneuro-1520h/seed42"])
        build_parser().parse_args(["--random-init-seeds", "101"])
    except SystemExit:
        parser_ok = False
    check("argument parsing", parser_ok)
    out = ART / "test_logs" / "b31_13ckpt_extraction_dry_run_v2.json"
    out.write_text(json.dumps(report, indent=1, default=str))
    for n, ok, d in report["checks"]:
        print(("PASS " if ok else "FAIL ") + n + (f"  [{d}]" if d != "" and not ok else ""))
    print("to download:", report["to_download"])
    print("to extract:", report["to_extract"])
    return 0 if all(ok for _, ok, _ in report["checks"]) else 1


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--checkpoints", nargs="*", default=[])
    parser.add_argument("--random-init-seeds", nargs="*", type=int, default=[])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--full-checksums", action="store_true")
    parser.add_argument(GUARD, dest="guard", action="store_true")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.dry_run:
        return dry_run(args)
    if not args.guard:
        sys.exit(f"refusing to run: GPU job; the user starts it with {GUARD}")
    reg_ids = {c["id"] for c in registry()}
    for c in args.checkpoints:
        if c not in reg_ids:
            sys.exit(f"unknown checkpoint {c}")
        if c in PILOT:
            sys.exit(f"{c} is a pilot checkpoint: existing embeddings are reused, never re-extracted")
    for s in args.random_init_seeds:
        if s not in RANDOM_SEEDS:
            sys.exit(f"random-init seed {s} not in {RANDOM_SEEDS}")
    # One checkpoint / seed per process keeps model state separate (the pilot ran one process per checkpoint).
    if len(args.checkpoints) + len(args.random_init_seeds) != 1:
        sys.exit("pass exactly one checkpoint or one random-init seed per process (see the run plan loop)")
    result = run_checkpoint(args.checkpoints[0]) if args.checkpoints else run_random_init(args.random_init_seeds[0])
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
