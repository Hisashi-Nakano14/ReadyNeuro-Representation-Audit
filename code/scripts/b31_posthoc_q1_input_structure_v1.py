#!/usr/bin/env python
"""Q1 (post hoc set 2): label-free input structure for the spatial-baseline SPEC DRAFT. No probe, no per-study summary.

Reads only the bundle (first sample) of each of the 105 frozen primary shards and records: coordinate dimension, dtype,
per-subject and pooled coordinate ranges (world mm), number of patches, the per-patch valid-voxel fraction, the patch
inclusion threshold. Labels (study) are not used in any summary. Writes
artifacts/b31_posthoc_q1_input_structure_v1.json (refuses to overwrite). CPU only.

  /home/test/CortexMAE-ReadyNeuro/.venv/bin/python scripts/b31_posthoc_q1_input_structure_v1.py
"""

from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
OUT = ART / "b31_posthoc_q1_input_structure_v1.json"
SHARDS = Path("/data1/test/readyneuro/raw/b31_primary_v1/shards")


def q(a) -> dict:
    a = np.asarray(a, dtype=float)
    return {"min": float(a.min()), "p05": float(np.quantile(a, 0.05)), "median": float(np.median(a)),
            "p95": float(np.quantile(a, 0.95)), "max": float(a.max())}


def main() -> int:
    if OUT.exists():
        sys.exit(f"{OUT} exists; refusing to overwrite")
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import ShardReader, build_sampler

    cfg = parse_config(["--config", str(REPO / "configs/model.yaml")])
    sampler, reader = build_sampler(cfg), ShardReader()
    runs = [r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"]
    t0 = time.time()
    n_patches, mins, maxs, valid_frac, shapes, dims, dtypes, match = [], [], [], [], [], set(), set(), 0
    for r in runs:
        layout = sampler.build_layout(reader.decode_sample(next(iter(reader.sample_stream(str(SHARDS / f"{r['shard']}.tar"))))))
        c = layout.bold_centers
        dims.add(int(c.shape[1]))
        dtypes.add(str(c.dtype))
        n_patches.append(c.shape[0])
        match += c.shape[0] == int(r["cortical_patches"])
        mins.append(c.min(0))
        maxs.append(c.max(0))
        valid_frac.extend(layout.bold_grid.valid_voxels.mean(axis=1).tolist())
        shapes.append(tuple(int(x) for x in layout.bold_grid.valid_voxels.shape))
    mins, maxs = np.array(mins), np.array(maxs)
    ext = maxs - mins
    out = {
        "n_subjects": len(runs), "seconds": round(time.time() - t0, 1),
        "coord": {"dimension": sorted(dims), "dtype": sorted(dtypes), "unit": "world millimetres (patch centres)",
                  "pooled_range_per_axis": {"min": mins.min(0).tolist(), "max": maxs.max(0).tolist()},
                  "per_subject_min_per_axis": [q(mins[:, j]) for j in range(mins.shape[1])],
                  "per_subject_max_per_axis": [q(maxs[:, j]) for j in range(maxs.shape[1])],
                  "per_subject_extent_per_axis": [q(ext[:, j]) for j in range(ext.shape[1])]},
        "patches_per_subject": q(n_patches) | {"matches_frozen_cortical_patches": f"{match}/{len(runs)}"},
        "valid_voxel_fraction_per_patch": q(valid_frac) | {"n_patches_pooled": len(valid_frac)},
        "patch_inclusion_threshold": float(sampler.patch_valid_fraction_threshold),
        "patch_size": int(sampler.patch_size), "voxels_per_patch": int(sampler.patch_size) ** 3,
        "x_per_clip": {"shape": "[16, N, 216]", "dtype": "float32",
                       "padding": "out-of-mask voxels inside an included patch are 0 (PatchGrid.gather)",
                       "clip_value": float(cfg.preproc.clip_value)},
        "labels_used": False,
    }
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps({k: out[k] for k in ("n_subjects", "seconds", "patch_inclusion_threshold")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
