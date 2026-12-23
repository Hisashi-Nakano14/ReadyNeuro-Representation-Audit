#!/usr/bin/env python
"""Download (USER-STARTED) and verify the 11 added checkpoint weights of the 13-checkpoint plan.

Same route as the pilot's 22373h download: huggingface_hub.hf_hub_download at the pinned revision into the HF
cache /data1/test/cache/huggingface. Resumable: files already cached are only verified.
Verification: model.safetensors sha256 == plan config (== HF MANIFEST.tsv == LFS oid in the pinned tree);
config.yaml git-blob sha1 == pinned tree; safetensors metadata step and tensor count.

  python scripts/b31_download_13ckpt_weights.py --list                      # no network
  python scripts/b31_download_13ckpt_weights.py --i-am-the-user-starting-a-long-job
  python scripts/b31_download_13ckpt_weights.py --verify-only               # no network
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
CACHE = Path("/data1/test/cache/huggingface")
TREE = Path("/data1/test/readyneuro/sources/hf_model_card/tree_42a31cfb.json")
GUARD = "--i-am-the-user-starting-a-long-job"
PILOT = {"readyneuro-747h/seed42", "readyneuro-22373h/seed42"}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while block := fh.read(1 << 24):
            h.update(block)
    return h.hexdigest()


def blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def checkpoints():
    import yaml

    return yaml.safe_load((ART / "b31_decodability_13ckpt_config_v1.yaml").read_text())["checkpoints"]


def local_paths(c):
    snap = CACHE / "models--medarc--CortexMAE-ReadyNeuro" / "snapshots" / c["hf_revision"] / c["id"]
    return snap / "model.safetensors", snap / "config.yaml"


def verify(c) -> dict:
    from safetensors import safe_open

    tree = {x["path"]: x for x in json.loads(TREE.read_text())}
    w, cfg = local_paths(c)
    out = {"checkpoint": c["id"], "weights_present": w.exists(), "config_present": cfg.exists()}
    if w.exists():
        out["weights_sha256"] = sha256_file(w)
        out["weights_sha256_ok"] = out["weights_sha256"] == c["sha256"] == tree[c["file"]]["lfs"]["oid"]
        with safe_open(w, "pt") as fh:
            meta = fh.metadata()
            out["n_tensors"] = len(list(fh.keys()))
        out["step_ok"] = int(meta.get("step", -1)) == c["step"]
        out["tensors_ok"] = out["n_tensors"] == 196
    if cfg.exists():
        out["config_blob_ok"] = blob_sha1(cfg.read_bytes()) == tree[f"{c['id']}/config.yaml"]["oid"]
    out["ok"] = all(out.get(k) for k in ("weights_sha256_ok", "step_ok", "tensors_ok", "config_blob_ok"))
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--list", action="store_true")
    p.add_argument("--verify-only", action="store_true")
    p.add_argument(GUARD, dest="guard", action="store_true")
    a = p.parse_args(argv)
    todo = [c for c in checkpoints() if c["id"] not in PILOT]
    if a.list:
        total = sum(c["file_bytes"] for c in todo)
        free = shutil.disk_usage("/data1").free
        for c in todo:
            w, _ = local_paths(c)
            print(f"{c['id']:28s} {c['file_bytes']:>14,d} B  sha256 {c['sha256'][:16]}…  present={w.exists()}")
        print(f"total {total:,d} B ({total / 1e9:.2f} GB); /data1 free {free / 1e9:.0f} GB")
        return 0
    if not a.verify_only:
        if not a.guard:
            sys.exit(f"refusing to download: the user starts it with {GUARD}")
        from huggingface_hub import hf_hub_download

        for c in todo:
            t0 = time.time()
            for name in ("config.yaml", "model.safetensors"):
                hf_hub_download(c["hf_repo"], f"{c['id']}/{name}", revision=c["hf_revision"], cache_dir=str(CACHE))
            print(f"{c['id']}: downloaded/cached in {time.time() - t0:.1f}s", flush=True)
    results = [verify(c) for c in todo]
    out = ART / "test_logs" / "b31_13ckpt_weights_verification_v1.json"
    out.write_text(json.dumps(results, indent=1))
    for r in results:
        print(("OK   " if r["ok"] else "FAIL ") + r["checkpoint"] + ("" if r["weights_present"] else " (not present)"))
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
