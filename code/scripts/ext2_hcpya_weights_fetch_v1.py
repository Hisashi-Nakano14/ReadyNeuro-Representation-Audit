#!/usr/bin/env python
"""EXT2 pilot v1, A7: fetch hcpya-native / hcpya-mni seed43 and seed44 at the pinned revision 42a31cfb into the EXT2
HF cache (seed42 was fetched in the feasibility step), verify all 6, and strictly load each into the extraction model
class on the CPU. No data is read; no forward pass.

Route: huggingface_hub.hf_hub_download(repo, file, revision=42a31cfb..., cache_dir=/data1/test/readyneuro/ext2/hf_cache)
(the same route as the b31 / ext1 weights). Files already in the cache are only verified.
Checks (as the frozen verify_checkpoint): weights sha256 == MANIFEST_42a31cfb.tsv == LFS oid in the pinned tree;
config.yaml git blob sha1 == pinned tree; safetensors metadata step 200000 and 196 tensors; strict load_weights.

    CUDA_VISIBLE_DEVICES= .venv/bin/python scripts/ext2_hcpya_weights_fetch_v1.py
Output: artifacts/ext2_hcpya_weights_v1.json
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import sys
import time
from pathlib import Path

os.environ["CUDA_VISIBLE_DEVICES"] = ""
REPO = Path(__file__).resolve().parent.parent
REV = "42a31cfb053703cd5d20620699d79d6672ba14a4"
HF_REPO = "medarc/CortexMAE-ReadyNeuro"
CACHE = Path("/data1/test/readyneuro/ext2/hf_cache")
CARD = Path("/data1/test/readyneuro/sources/hf_model_card")
OUT = REPO / "artifacts" / "ext2_hcpya_weights_v1.json"
FOLDERS = [f"hcpya-{p}/seed{s}" for p in ("native", "mni") for s in (42, 43, 44)]
FETCH = [f for f in FOLDERS if not f.endswith("seed42")]


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 24), b""):
            h.update(b)
    return h.hexdigest()


def blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def main() -> int:
    import torch
    from huggingface_hub import hf_hub_download
    from safetensors import safe_open

    torch.set_num_threads(4)
    sys.path.insert(0, str(REPO / "src"))
    from fmrifm.checkpoint import load_weights
    from fmrifm.config import parse_config
    from fmrifm.model import build_model

    manifest = {r["folder"]: r for r in csv.DictReader(open(CARD / "MANIFEST_42a31cfb.tsv"), delimiter="\t")}
    tree = {x["path"]: x for x in json.loads((CARD / "tree_42a31cfb.json").read_text())}
    snap = CACHE / "models--medarc--CortexMAE-ReadyNeuro" / "snapshots" / REV
    fetched = []
    for folder in FETCH:
        for name in ("config.yaml", "model.safetensors"):
            t0 = time.time()
            existed = (snap / folder / name).exists()
            p = hf_hub_download(HF_REPO, f"{folder}/{name}", revision=REV, cache_dir=str(CACHE))
            fetched.append({"file": f"{folder}/{name}", "already_cached": existed, "seconds": round(time.time() - t0, 1),
                            "path": p, "bytes": Path(p).stat().st_size})
            print(f"[fetch] {folder}/{name} {'cached' if existed else 'downloaded'} {fetched[-1]['seconds']}s", flush=True)
    results = []
    for folder in FOLDERS:
        w, c = snap / folder / "model.safetensors", snap / folder / "config.yaml"
        r = {"folder": folder, "weights_path": str(w), "bytes": w.stat().st_size, "weights_sha256": sha256_file(w),
             "manifest_run": manifest[folder]["run"], "manifest_step": manifest[folder]["step"]}
        r["sha256_matches_manifest"] = r["weights_sha256"] == manifest[folder]["sha256"]
        r["sha256_matches_tree_lfs_oid"] = r["weights_sha256"] == tree[f"{folder}/model.safetensors"]["lfs"]["oid"]
        r["config_blob_matches_tree"] = blob_sha1(c.read_bytes()) == tree[f"{folder}/config.yaml"]["oid"]
        r["config_sha256"] = sha256_file(c)
        with safe_open(str(w), "pt") as h:
            meta = h.metadata()
            r["n_tensors"] = len(list(h.keys()))
        r["metadata_step"] = meta.get("step")
        r["step_ok"] = int(meta.get("step", -1)) == 200000
        t0 = time.time()
        model = build_model(parse_config(["--config", str(c)]))
        try:
            load_weights(str(w), model)                    # strict, encoder only
            r["strict_load_cpu"] = "ok"
        except Exception as e:  # noqa: BLE001
            r["strict_load_cpu"] = f"failed: {type(e).__name__}: {e}"[:500]
        r["load_seconds"] = round(time.time() - t0, 1)
        del model
        r["ok"] = (r["sha256_matches_manifest"] and r["sha256_matches_tree_lfs_oid"] and r["config_blob_matches_tree"]
                   and r["n_tensors"] == 196 and r["step_ok"] and r["strict_load_cpu"] == "ok")
        results.append(r)
        print(f"[verify] {folder} ok={r['ok']} sha256={r['weights_sha256'][:16]} load={r['strict_load_cpu']}", flush=True)
    out = {"created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "repo": HF_REPO, "revision": REV, "cache_dir": str(CACHE),
           "torch": torch.__version__, "device": "cpu", "fetched": fetched, "results": results,
           "all_ok": all(r["ok"] for r in results)}
    OUT.write_text(json.dumps(out, indent=1))
    print(f"all_ok={out['all_ok']} -> {OUT}")
    return 0 if out["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
