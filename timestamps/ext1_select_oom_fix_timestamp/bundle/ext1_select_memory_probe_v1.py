#!/usr/bin/env python
"""ext1 select memory probe v1 (instruction CC_instruction_ext1_select_oom_fix_v1.md, D2/D3). Diagnostic only.

Runs the `select` stage of scripts/ext1_analysis_v2.py (frozen, unchanged) or scripts/ext1_analysis_v3.py on a small,
fixed subset of the ext1 subjects and records memory and time. The module's SEL is pointed to a dedicated diagnostic
folder and cohort_sex() to the subset; nothing else in the module is changed (v3's require_tags is replaced by a
no-op only because the v3 tag does not exist yet; the measurement does not depend on it). Selection does not use any
model output, so the measurement does not touch any result. Never writes to the real outputs.

Run it inside a memory-limited scope, e.g.
  systemd-run --user --scope -p MemoryMax=32G -p MemorySwapMax=0 env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 \
      MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= .venv/bin/python scripts/ext1_select_memory_probe_v1.py --code v3 --n 20
  options: --subset roundrobin (default; nested 5 c 10 c 20) | largest (the subject whose shard holds the largest run)
           --cold  release the subset shards' page cache before the run (posix_fadvise DONTNEED; files unchanged)
"""

from __future__ import annotations

import argparse
import csv
import ctypes
import importlib.util
import json
import os
import resource
import sys
import tarfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
DIAG = Path("/data1/test/readyneuro/ext1/diag/select_memory_v1")
SHARDS = Path("/data1/test/readyneuro/ext1/build/shards/train/native")

_libc = ctypes.CDLL("libc.so.6", use_errno=True)
_libc.mmap.restype = ctypes.c_void_p
_libc.mmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_long]
_libc.munmap.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
_libc.mincore.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p]
PAGE = os.sysconf("SC_PAGE_SIZE")


def resident_bytes(path: Path) -> int:
    """Bytes of the file in the page cache (mmap + mincore; read-only, does not load the file)."""
    size = path.stat().st_size
    if size == 0:
        return 0
    fd = os.open(str(path), os.O_RDONLY)
    try:
        a = _libc.mmap(None, size, 1, 1, fd, 0)
        if a in (None, ctypes.c_void_p(-1).value):
            raise OSError(ctypes.get_errno(), "mmap")
        vec = (ctypes.c_ubyte * ((size + PAGE - 1) // PAGE))()
        rc = _libc.mincore(a, size, vec)
        _libc.munmap(a, size)
        if rc != 0:
            raise OSError(ctypes.get_errno(), "mincore")
        return sum(b & 1 for b in bytes(vec)) * PAGE
    finally:
        os.close(fd)


def drop_cache(path: Path):
    fd = os.open(str(path), os.O_RDONLY)
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
    finally:
        os.close(fd)


def own_cgroup() -> Path:
    line = [x for x in Path("/proc/self/cgroup").read_text().splitlines() if x.startswith("0::")][0]
    return Path("/sys/fs/cgroup") / line[3:].lstrip("/")


def cgroup_info(cg: Path) -> dict:
    def rd(name):
        p = cg / name
        return p.read_text().strip() if p.exists() else None
    stat = dict(x.split() for x in (rd("memory.stat") or "").splitlines() if x)
    return {"cgroup": str(cg), "memory.max": rd("memory.max"), "memory.swap.max": rd("memory.swap.max"),
            "memory.peak_bytes": int(rd("memory.peak")) if rd("memory.peak") else None,
            "memory.current_bytes": int(rd("memory.current")) if rd("memory.current") else None,
            "stat_anon_bytes": int(stat.get("anon", 0)), "stat_file_bytes": int(stat.get("file", 0)),
            "memory.pressure": rd("memory.pressure"), "memory.events": rd("memory.events")}


def io_read_bytes() -> int:
    for line in Path("/proc/self/io").read_text().splitlines():
        if line.startswith("read_bytes:"):
            return int(line.split()[1])
    return -1


def load(code: str):
    path = REPO / "scripts" / f"ext1_analysis_{code}.py"
    spec = importlib.util.spec_from_file_location(f"ext1_analysis_{code}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def available_subjects(mod) -> list[tuple[str, str]]:
    manifest = mod.ext1_manifest()
    out = []
    for (st, sub) in sorted(mod.cohort_sex()):
        key = f"{st}__{sub.removeprefix('sub-')}"
        if (SHARDS / f"{key}.tar.done").exists() and key in manifest:
            out.append((st, sub))
    return out


def roundrobin(subjects: list[tuple[str, str]]) -> list[tuple[str, str]]:
    by = {}
    for st, sub in subjects:
        by.setdefault(st, []).append((st, sub))
    order, i = [], 0
    while any(i < len(v) for v in by.values()):
        order += [v[i] for _, v in sorted(by.items()) if i < len(v)]
        i += 1
    return order


def largest_run_subject(subjects: list[tuple[str, str]]) -> tuple[tuple[str, str], dict]:
    """The subject whose shard holds the largest values.npy member (tar headers only; no array is read)."""
    best, info = None, {}
    for st, sub in subjects:
        key = f"{st}__{sub.removeprefix('sub-')}"
        with tarfile.open(SHARDS / f"{key}.tar") as tf:
            for m in tf:
                if m.name.endswith("values.npy") and (best is None or m.size > info["values_npy_bytes"]):
                    best, info = (st, sub), {"shard": key, "member": m.name, "values_npy_bytes": m.size}
    return best, info


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", choices=["v2", "v3"], required=True)
    ap.add_argument("--n", type=int, default=0)
    ap.add_argument("--subset", choices=["roundrobin", "largest"], default="roundrobin")
    ap.add_argument("--cold", action="store_true")
    a = ap.parse_args()
    cg = own_cgroup()
    info0 = cgroup_info(cg)
    if info0["memory.max"] in (None, "max") or info0["memory.swap.max"] != "0":
        sys.exit(f"refusing: not inside a memory-limited scope without swap ({info0['cgroup']}, max={info0['memory.max']}, "
                 f"swap.max={info0['memory.swap.max']})")
    mod = load(a.code)
    subjects = available_subjects(mod)
    extra = {}
    if a.subset == "largest":
        chosen, extra = largest_run_subject(subjects)
        subset = [chosen]
        name = f"{a.code}_largest"
    else:
        subset = roundrobin(subjects)[:a.n]
        name = f"{a.code}_n{a.n}"
    out = DIAG / name
    if out.exists():
        sys.exit(f"{out} exists")
    sex = mod.cohort_sex()
    keys = [f"{st}__{sub.removeprefix('sub-')}" for st, sub in subset]
    tars = [SHARDS / f"{k}.tar" for k in keys]
    if a.cold:
        for t in tars:
            drop_cache(t)
    res0 = sum(resident_bytes(t) for t in tars)
    mod.SEL = out / "selection"
    mod.cohort_sex = lambda: {k: sex[k] for k in subset}
    if a.code == "v3":
        mod.require_tags = lambda *need: None
    rb0, t0 = io_read_bytes(), time.time()
    mod.cmd_select()
    wall = time.time() - t0
    rb1 = io_read_bytes()
    res1 = sum(resident_bytes(t) for t in tars)
    rec = {"code": f"scripts/ext1_analysis_{a.code}.py select (SEL and cohort_sex re-pointed to the subset)",
           "subset": a.subset, "n_subjects": len(subset), "subjects": [list(x) for x in subset], **extra,
           "cold_start": a.cold, "shard_bytes_total": sum(t.stat().st_size for t in tars),
           "shards_resident_before_bytes": res0, "shards_resident_after_bytes": res1,
           "process_read_bytes_from_storage": rb1 - rb0, "wall_seconds": round(wall, 2),
           "ru_maxrss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
           "cgroup_at_start": info0, "cgroup_at_end": cgroup_info(cg),
           "threads_env": {k: os.environ.get(k) for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS")}}
    (out / "measure.json").write_text(json.dumps(rec, indent=1))
    print(json.dumps({k: v for k, v in rec.items() if k not in ("subjects", "cgroup_at_start")}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
