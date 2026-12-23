#!/usr/bin/env python
"""EXT2 feasibility v1, T3-4: can the hcpya-native / hcpya-mni encoders (seed42, pinned revision 42a31cfb) be loaded
strictly into the current extraction model class, and does one SYNTHETIC input go through a CPU forward?

No real data is read. CPU only (CUDA hidden), torch threads <= 4. The synthetic input is seeded random noise clipped
to +-3 with the extraction shapes (x [1, 16, N, 216], coord [1, N, 3] on a 12 mm lattice); it is not a brain.
For comparison the same is done for readyneuro-747h/seed42 from the existing b31 cache (read only).

The same checks as the frozen verify_checkpoint (scripts/b31_extract_embeddings.py): weights sha256 vs the pinned
MANIFEST and tree LFS oid, config.yaml git blob vs the pinned tree, safetensors metadata step / artifact / 196 tensors.

Output: artifacts/ext2_feasibility/hcpya_weights_check_v1.json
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
EXT2_SNAP = Path(f"/data1/test/readyneuro/ext2/hf_cache/models--medarc--CortexMAE-ReadyNeuro/snapshots/{REV}")
B31_SNAP = Path(f"/data1/test/cache/huggingface/models--medarc--CortexMAE-ReadyNeuro/snapshots/{REV}")
CARD = Path("/data1/test/readyneuro/sources/hf_model_card")
OUT = REPO / "artifacts" / "ext2_feasibility" / "hcpya_weights_check_v1.json"
TARGETS = [("hcpya-native/seed42", EXT2_SNAP), ("hcpya-mni/seed42", EXT2_SNAP), ("readyneuro-747h/seed42", B31_SNAP)]
N_PATCHES = 650
FORWARD_LIMIT_S = 300


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 24), b""):
            h.update(b)
    return h.hexdigest()


def git_blob_sha1(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def main() -> None:
    import numpy as np
    import torch
    from safetensors import safe_open

    torch.set_num_threads(4)
    sys.path.insert(0, str(REPO / "src"))
    from fmrifm.checkpoint import load_weights
    from fmrifm.config import parse_config
    from fmrifm.model import build_model

    manifest = {r["folder"]: r for r in csv.DictReader(open(CARD / "MANIFEST_42a31cfb.tsv"), delimiter="\t")}
    tree = {x["path"]: x for x in json.loads((CARD / "tree_42a31cfb.json").read_text())}

    rng = np.random.default_rng(20261208)
    side = int(np.ceil(N_PATCHES ** (1 / 3)))
    lattice = np.stack(np.meshgrid(*[np.arange(side)] * 3, indexing="ij"), -1).reshape(-1, 3)[:N_PATCHES]
    coord = (lattice * 12.0 - 60.0).astype(np.float32)[None]                       # [1, N, 3] mm
    x = np.clip(rng.standard_normal((1, 16, N_PATCHES, 216)), -3, 3).astype(np.float32)
    results = []
    for folder, snap in TARGETS:
        d = snap / folder
        w, c = d / "model.safetensors", d / "config.yaml"
        r = {"folder": folder, "revision": REV, "weights_path": str(w), "bytes": w.stat().st_size}
        r["weights_sha256"] = sha256_file(w)
        r["sha256_matches_manifest"] = r["weights_sha256"] == manifest[folder]["sha256"]
        r["sha256_matches_tree_lfs_oid"] = r["weights_sha256"] == tree[f"{folder}/model.safetensors"]["lfs"]["oid"]
        r["config_blob_matches_tree"] = git_blob_sha1(c.read_bytes()) == tree[f"{folder}/config.yaml"]["oid"]
        r["config_sha256"] = sha256_file(c)
        with safe_open(str(w), "pt") as h:
            meta = h.metadata()
            r["n_tensors"] = len(list(h.keys()))
        r["safetensors_metadata"] = meta
        r["manifest_run"] = manifest[folder]["run"]
        r["manifest_step"] = manifest[folder]["step"]
        t0 = time.time()
        cfg = parse_config(["--config", str(c)])
        model = build_model(cfg)
        try:
            load_weights(str(w), model)                                             # strict, encoder only
            r["strict_load"] = "ok"
        except Exception as e:                                                      # noqa: BLE001
            r["strict_load"] = f"failed: {type(e).__name__}: {e}"[:500]
            results.append(r)
            continue
        model = model.eval()
        r["load_seconds"] = round(time.time() - t0, 2)
        t1 = time.time()
        with torch.inference_mode():
            xt, ct = torch.from_numpy(x), torch.from_numpy(coord)
            valid = torch.ones(ct.shape[:2], dtype=torch.bool)
            hidden = model(xt, ct, valid=valid, compute_loss=False)
        sec = time.time() - t1
        out = hidden[0].float().numpy()
        r.update({"forward_seconds_cpu_4threads": round(sec, 2), "forward_within_limit": sec <= FORWARD_LIMIT_S,
                  "output_shape": list(hidden[0].shape), "output_finite": bool(np.isfinite(out).all()),
                  "synthetic_input": {"x": list(x.shape), "coord": list(coord.shape), "seed": 20261208, "n_patches": N_PATCHES}})
        results.append(r)
        del model
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "torch": torch.__version__,
                               "device": "cpu", "torch_threads": torch.get_num_threads(), "results": results}, indent=1, default=str))
    for r in results:
        print({k: r.get(k) for k in ("folder", "sha256_matches_manifest", "sha256_matches_tree_lfs_oid", "config_blob_matches_tree",
                                     "n_tensors", "strict_load", "forward_seconds_cpu_4threads", "output_shape", "output_finite")})


if __name__ == "__main__":
    main()
