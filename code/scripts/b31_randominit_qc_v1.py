#!/usr/bin/env python
"""Random-init QC (run after J3, no GPU): make sure no pretrained weights were read by the random-init extraction.

Random-init outputs live in /data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed<s>/
readyneuro-747h/seed42/ (subfolder imposed by the frozen pilot main()). Checks:
  1. each seed's encoder state_dict sha256 at initialisation (random_init.json) differs from the encoder state_dict
     sha256 of every one of the 13 pretrained checkpoints (computed the same way: build_model + load_weights on CPU,
     b31_baseline_lib.state_dict_sha256 of model.encoder.state_dict())
  2. the 5 seeds' sha256 are pairwise different
  3. random_init.json has weights_loaded == false
  4. no random-init clip vector equals the pilot (readyneuro-747h/seed42) vector of the same subject and block
  5. an annotated manifest states kind=random-init and the seed for every file
D3's probe must not run unless this QC passes (added to the S3 verification).

  .venv/bin/python scripts/b31_randominit_qc_v1.py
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
RANDOM_ROOT = Path("/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init")
PILOT_ROOT = Path("/data1/test/readyneuro/embeddings/b31_primary_v1/readyneuro-747h/seed42")
ARCH = "readyneuro-747h/seed42"
SEEDS = (101, 202, 303, 404, 505)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        while b := fh.read(1 << 24):
            h.update(b)
    return h.hexdigest()


# ----------------------------------------------------------------------------- pure checks (unit-tested)
def check_records(random_meta: dict, pretrained_hashes: dict) -> list[tuple[str, bool, object]]:
    """random_meta: {seed: random_init.json dict}; pretrained_hashes: {checkpoint: encoder state_dict sha256}."""
    seeds_hash = {s: m.get("encoder_state_dict_sha256_at_init") for s, m in random_meta.items()}
    pre = set(pretrained_hashes.values())
    return [
        ("all 5 seeds present", sorted(random_meta) == list(SEEDS), sorted(random_meta)),
        ("1. no seed hash equals any pretrained hash", all(h and h not in pre for h in seeds_hash.values()),
         {s: h in pre for s, h in seeds_hash.items()}),
        ("2. seed hashes pairwise different", len(set(seeds_hash.values())) == len(seeds_hash), seeds_hash),
        ("3. weights_loaded is false for every seed", all(m.get("weights_loaded") is False for m in random_meta.values()),
         {s: m.get("weights_loaded") for s, m in random_meta.items()}),
        ("pretrained hashes cover 13 checkpoints and are distinct", len(pretrained_hashes) == 13 and len(pre) == 13,
         len(pretrained_hashes)),
    ]


def compare_embeddings(pairs: list[tuple[Path, Path]], tol: float = 1e-6) -> dict:
    """pairs: (random npz, pilot npz) for the same subject. Any equal block vector fails the check."""
    identical, compared, min_diff = 0, 0, np.inf
    for rnd, pil in pairs:
        a, b = np.load(rnd), np.load(pil)
        rows_b = {int(x): i for i, x in enumerate(b["block_index"])}
        for i, blk in enumerate(a["block_index"]):
            j = rows_b.get(int(blk))
            if j is None:
                continue
            d = float(np.max(np.abs(a["mean1024"][i] - b["mean1024"][j])))
            compared += 1
            min_diff = min(min_diff, d)
            identical += d <= tol
    return {"compared_block_vectors": compared, "identical": identical, "min_max_abs_diff": min_diff,
            "ok": compared > 0 and identical == 0}


def annotated_manifest(root: Path) -> list[dict]:
    rows = []
    for s in SEEDS:
        seed_root = root / f"seed{s}"
        if not seed_root.exists():
            continue
        for f in sorted(x for x in seed_root.rglob("*") if x.is_file()):
            rows.append({"kind": "random-init", "seed": s, "architecture_source": ARCH, "weights_loaded": False,
                         "path": str(f), "bytes": f.stat().st_size, "sha256": sha256_file(f)})
    return rows


def check_manifest(rows: list[dict]) -> tuple[str, bool, object]:
    ok = bool(rows) and all(r["kind"] == "random-init" and f"/seed{r['seed']}/" in r["path"] for r in rows) \
        and {r["seed"] for r in rows} == set(SEEDS)
    return ("5. manifest states kind=random-init and the seed for every file", ok, len(rows))


# ----------------------------------------------------------------------------- real-data steps
def pretrained_hashes() -> dict:
    import yaml

    import b31_baseline_lib as bl
    from fmrifm.checkpoint import load_weights
    from fmrifm.config import parse_config
    from fmrifm.model import build_model

    cfg = yaml.safe_load((ART / "b31_decodability_13ckpt_config_v2.yaml").read_text())
    cache = Path("/data1/test/cache/huggingface/models--medarc--CortexMAE-ReadyNeuro/snapshots")
    out = {}
    for c in cfg["checkpoints"]:
        snap = cache / c["hf_revision"] / c["id"]
        model = build_model(parse_config(["--config", str(snap / "config.yaml")]))
        load_weights(str(snap / "model.safetensors"), model)
        out[c["id"]] = bl.state_dict_sha256(model.encoder.state_dict())
    return out


def main() -> int:
    random_meta = {}
    for s in SEEDS:
        f = RANDOM_ROOT / f"seed{s}" / ARCH / "random_init.json"
        if f.exists():
            random_meta[s] = json.loads(f.read_text())
    checks = check_records(random_meta, pretrained_hashes())
    pairs = []
    for s in SEEDS:
        for npz in sorted((RANDOM_ROOT / f"seed{s}" / ARCH / "clips").glob("*.npz")):
            pairs.append((npz, PILOT_ROOT / "clips" / npz.name))
    emb = compare_embeddings(pairs)
    checks.append(("4. no random-init clip vector equals the pilot 747h/seed42 vector", emb["ok"], emb))
    rows = annotated_manifest(RANDOM_ROOT)
    with open(RANDOM_ROOT / "manifest_random_init_annotated_v1.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]) if rows else ["kind"], lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    checks.append(check_manifest(rows))
    passed = all(ok for _, ok, _ in checks)
    report = {"checks": checks, "passed": passed, "d3_probe_allowed": passed}
    for target in (RANDOM_ROOT / "qc_random_init_v1.json", ART / "b31_randominit_qc_v1.json"):
        target.write_text(json.dumps(report, indent=1, default=str))
    for n, ok, d in checks:
        print(("PASS " if ok else "FAIL ") + n)
    print("RANDOM-INIT QC:", "PASS (D3 probe allowed)" if passed else "FAIL (do not run the D3 probe)")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
