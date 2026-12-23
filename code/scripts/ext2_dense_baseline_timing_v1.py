#!/usr/bin/env python3
"""EXT2 feasibility v1, T4-3: time the reconstruction of a subject's mean image and temporal-SD image from an existing
ext1 shard, and their reduction to coarse 6^3 / 12^3 / 24^3 grids. Three subjects only.

The grid and the feature definition of the dense baseline are NOT fixed here (they belong to the preregistration);
the reduction below (cell = floor(i * n / dim) per axis over the whole 2 mm func grid, mean over brain voxels, plus
the brain-voxel fraction) is a stand-in of the same computational cost, used only for timing.

Subjects (rule fixed by the instruction, no label read): the 9 ext1 studies sorted by ID; the first, middle (5th) and
last study; in each, the first included subject by subject ID (artifacts/ext1_results/selection/final_runs.csv, which
has no label column). The bundle sidecar is read for bold_shape only; no other key is kept or printed.

Read: bundle members bold_idx / bold_affine / json, and per run mean.npy / std.npy / json (random access in the tar;
the large values.npy members are not read). Page cache of each shard is released afterwards (posix_fadvise DONTNEED).
Outputs (coarse images) go to /data1/test/readyneuro/ext2/scratch/dense_timing_v1/ and are deleted after timing.
CPU threads <= 4. Writes artifacts/ext2_feasibility/dense_baseline_timing_v1.json (timings, sizes, memory only).
"""
from __future__ import annotations

import csv
import io
import json
import os
import resource
import shutil
import tarfile
import time
from pathlib import Path

for v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[v] = "4"
import numpy as np  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
FINAL_RUNS = REPO / "artifacts" / "ext1_results" / "selection" / "final_runs.csv"
SHARDS = Path("/data1/test/readyneuro/ext1/build/shards/train/native")
SCRATCH = Path("/data1/test/readyneuro/ext2/scratch/dense_timing_v1")
OUT = REPO / "artifacts" / "ext2_feasibility" / "dense_baseline_timing_v1.json"
GRIDS = (6, 12, 24)


def pick_subjects() -> list[dict]:
    rows = list(csv.DictReader(open(FINAL_RUNS)))
    studies = sorted({r["study"] for r in rows})
    chosen = [studies[0], studies[len(studies) // 2], studies[-1]]
    out = []
    for s in chosen:
        r = sorted((x for x in rows if x["study"] == s), key=lambda x: x["subject"])[0]
        out.append({"study": s, "subject": r["subject"], "shard": r["shard"], "frozen_run_key": r["run_key"]})
    return out, studies


def coarse(img: np.ndarray, brain: np.ndarray, n: int) -> np.ndarray:
    ids = [np.minimum((np.arange(d) * n) // d, n - 1) for d in img.shape]
    cell = (ids[0][:, None, None] * n * n + ids[1][None, :, None] * n + ids[2][None, None, :]).ravel()
    b = brain.ravel()
    cnt = np.bincount(cell[b], minlength=n ** 3).astype(np.float64)
    tot = np.bincount(cell, minlength=n ** 3).astype(np.float64)
    s = np.bincount(cell[b], weights=img.ravel()[b].astype(np.float64), minlength=n ** 3)
    mean = np.zeros(n ** 3)
    nz = cnt > 0
    mean[nz] = s[nz] / cnt[nz]
    return np.stack([mean, cnt / tot]).astype(np.float32)


def one(sub: dict) -> dict:
    path = SHARDS / f"{sub['shard']}.tar"
    t0 = time.perf_counter()
    read_bytes = 0
    with tarfile.open(path, "r:") as t:
        members = {m.name: m for m in t.getmembers()}
        t_index = time.perf_counter() - t0

        def npy(name):
            nonlocal read_bytes
            m = members[name]
            read_bytes += m.size
            return np.load(io.BytesIO(t.extractfile(m).read()), allow_pickle=False)

        def js(name):
            nonlocal read_bytes
            m = members[name]
            read_bytes += m.size
            return json.loads(t.extractfile(m).read())

        key = sub["shard"]
        shape = tuple(js(f"{key}.json")["bold_shape"])
        idx = npy(f"{key}.bold_idx.npy")
        _aff = npy(f"{key}.bold_affine.npy")
        runs = sorted(n[: -len(".mean.npy")] for n in members if n.endswith(".mean.npy"))
        per_run = {}
        for r in runs:
            meta = js(f"{r}.json")
            mu = npy(f"{r}.mean.npy").astype(np.float32) * np.float32(meta["mean_scale"])
            sd = npy(f"{r}.std.npy").astype(np.float32) * np.float32(meta["std_scale"])
            per_run[r] = (mu, sd)
        fd = os.open(path, os.O_RDONLY)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        os.close(fd)
    t_read = time.perf_counter() - t0
    t1 = time.perf_counter()
    n_vox = int(np.prod(shape))
    brain = np.zeros(n_vox, bool)
    brain[idx] = True
    brain = brain.reshape(shape)
    images = {}
    for variant, sel in (("frozen_run", [sub["frozen_run_key"]]), ("all_runs_mean", runs)):
        mu = np.mean([per_run[r][0] for r in sel if r in per_run], axis=0)
        sd = np.mean([per_run[r][1] for r in sel if r in per_run], axis=0)
        for name, vals in (("mean", mu), ("sd", sd)):
            dense = np.zeros(n_vox, np.float32)
            dense[idx] = vals
            images[(variant, name)] = dense.reshape(shape)
    t_recon = time.perf_counter() - t1
    t2 = time.perf_counter()
    SCRATCH.mkdir(parents=True, exist_ok=True)
    feats = {}
    for (variant, name), img in images.items():
        for n in GRIDS:
            feats[f"{variant}_{name}_{n}"] = coarse(img, brain, n)
    np.savez(SCRATCH / f"{key}.npz", **feats)
    t_coarse = time.perf_counter() - t2
    out_bytes = (SCRATCH / f"{key}.npz").stat().st_size
    return {**{k: sub[k] for k in ("study", "subject", "shard")}, "frozen_run_in_shard": sub["frozen_run_key"] in per_run,
            "n_runs_in_shard": len(runs), "bold_shape": list(shape), "n_brain_voxels": int(idx.size),
            "shard_bytes": path.stat().st_size, "bytes_read": read_bytes, "seconds_tar_index": round(t_index, 3),
            "seconds_read": round(t_read, 3), "seconds_reconstruct": round(t_recon, 3), "seconds_coarse_3grids_2variants_2images": round(t_coarse, 3),
            "seconds_total": round(t_read + t_recon + t_coarse, 3), "output_npz_bytes": out_bytes,
            "features_per_grid_per_image": {n: 2 * n ** 3 for n in GRIDS}}


def main() -> None:
    subs, studies = pick_subjects()
    t0 = time.perf_counter()
    res = [one(s) for s in subs]
    wall = time.perf_counter() - t0
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2 ** 20
    removed = sorted(p.name for p in SCRATCH.glob("*.npz"))
    shutil.rmtree(SCRATCH)
    out = {"created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "rule": "studies sorted by ID; first, middle (5th of 9), last; first included subject by ID",
           "studies_sorted": studies, "subjects": res, "wall_seconds_3_subjects": round(wall, 3),
           "peak_rss_gib": round(peak, 3), "threads": 4, "labels_read": False, "scratch_outputs_deleted": removed,
           "scratch_dir_exists_after": SCRATCH.exists(),
           "note": "grid/feature definition is a timing stand-in, not the preregistered definition"}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1))
    print(json.dumps({k: v for k, v in out.items() if k != "subjects"}, indent=1))
    for r in res:
        print({k: r[k] for k in ("shard", "n_runs_in_shard", "n_brain_voxels", "bytes_read", "seconds_total")})


if __name__ == "__main__":
    main()
