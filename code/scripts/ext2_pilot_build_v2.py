#!/usr/bin/env python3
"""EXT2 pilot v2 (criteria v2: K1 changed; tag ext2-pilot-criteria-v2): the builder side (runs with the ReadyNeuro build venv,
/data1/test/readyneuro/tools/ext1/readyneuro_venv/bin/python). Started only by scripts/ext2_pilot_v2.py (the user's
launch); every subcommand except `dry-run` refuses to run unless the environment carries the pilot's run id
(EXT2_PILOT_RUN_ID equal to the run_id in <root>/PILOT_STATUS.json).

Definitions: artifacts/ext2_pilot_metric_definitions_v2.md (tag ext2-pilot-criteria-v2).
Changes from scripts/ext2_pilot_build_v1.py (which is not modified): the noise-floor rebuild rule is the named function
rebuild_targets() (mismatching keys in ascending order, first 3; all if fewer: the same rule as v1, written out); each
build record stores the thread / device environment the build ran with (the same values as ext1's subject_env()).
Builder: changed  /data1/test/readyneuro/sources/ReadyNeuro_ext2_v1 (commit 30808f3, tag ext2-builder-patch-v1)
         unchanged /data1/test/readyneuro/sources/ReadyNeuro (commit 23ddb77) for the noise floor only.

  build-stage --config C --levels rigid_regress,affine   8 subjects in parallel (cfg procs), longest first
  build-one   --config C --level L --key K                one subject through the unchanged driver
  noise-floor --config C                                  K1 (a) comparison; rebuild <= 3 mismatching with 23ddb77
  geometry    --config C                                  K2 / K5 quantities, overlay PNGs
  dry-run     --config C                                  work items + command lines; writes nothing

Label rule: the work item's meta is {"accession": <study>} only; participants.tsv is never opened. The ext1 shards'
bundle json carries age / sex (from ext1's builder): the K1 comparison removes these two keys in memory and never
prints or stores their values.
Scratch: the driver's per-subject eviction is redirected (in this process only) to a MOVE into
<root>/<level>/scratch_kept/<key>/; nothing is deleted.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import resource  # noqa: E402
import shutil  # noqa: E402
import struct  # noqa: E402
import subprocess  # noqa: E402
import tarfile  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import types  # noqa: E402
import zlib  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402
from pathlib import Path  # noqa: E402

AFFINE_SPACE = "MNI152NLin2009cAsym_affine"
LABEL_KEYS = ("age", "sex")
LEVELS = ("rigid_regress", "affine", "noise_floor")
THREAD_DEVICE_KEYS = ("CUDA_VISIBLE_DEVICES", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS",
                      "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS")
ENV_KEYS_COMPARED_WITH_EXT1 = THREAD_DEVICE_KEYS + ("PATH", "TEMPLATEFLOW_HOME", "FS_LICENSE")


def rebuild_targets(mismatching: list[str]) -> list[str]:
    """K1 (b) v2: the mismatching subjects in ascending key order, first 3 (all of them if fewer than 3)."""
    return sorted(mismatching)[:3]


# ----------------------------------------------------------------------------- config / guards
def load_cfg(argv) -> dict:
    p = argv[argv.index("--config") + 1]
    return json.loads(Path(p).read_text())


def arg(argv, flag, default=None):
    return argv[argv.index(flag) + 1] if flag in argv else default


def require_parent(cfg: dict) -> None:
    st = Path(cfg["root"]) / "PILOT_STATUS.json"
    rid = os.environ.get("EXT2_PILOT_RUN_ID", "")
    if not rid or not st.exists() or json.loads(st.read_text()).get("run_id") != rid:
        sys.exit("refusing: started outside the pilot (EXT2_PILOT_RUN_ID does not match PILOT_STATUS.json); "
                 "the user launches scripts/ext2_pilot_v2.py")


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%dT%H%M%S")


def level_info(cfg: dict, level: str) -> dict:
    root = Path(cfg["root"]) / level
    new, orig = cfg["readyneuro_new"], cfg["readyneuro_orig"]
    if level == "rigid_regress":
        return {"builder": new, "space": "native", "extra": {"t1_to_template_model": "rigid",
                                                              "transform_dir": str(root / "transforms")}, "root": root}
    if level == "affine":
        return {"builder": new, "space": AFFINE_SPACE, "extra": {"t1_to_template_model": "affine",
                                                                  "transform_dir": str(root / "transforms")}, "root": root}
    if level == "noise_floor":
        return {"builder": orig, "space": "native", "extra": {}, "root": root}
    raise SystemExit(f"unknown level {level}")


def shard_path(cfg: dict, level: str, key: str) -> Path:
    li = level_info(cfg, level)
    return li["root"] / "shards" / "train" / li["space"] / f"{key}.tar"


def keys(cfg: dict) -> list[str]:
    return [k for k in Path(cfg["subjects_file"]).read_text().split() if k]


def du(p: Path) -> int:
    if not p.exists():
        return 0
    if p.is_file():
        return p.stat().st_size
    return sum(f.stat().st_size for f in p.rglob("*") if f.is_file() and not f.is_symlink())


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


# ----------------------------------------------------------------------------- the work item (no label)
def build_item(builder: Path, ds: str, sub: str, raw_root: Path, space: str) -> dict | None:
    """ext1's build_item (scripts/ext1_acquisition_v1.py, unchanged logic: the builder's own functions in
    subject_files() order) with two differences: meta is {"accession": ds} only (participants.tsv is not opened), and
    the deliverable's space is the level's space."""
    import fsspec
    import yaml

    sys.path.insert(0, str(builder / "src"))
    from readyneuro import openneuro as src
    from readyneuro.builder.discover.openneuro import _staged_name

    bcfg = yaml.safe_load((builder / "dataset_configs" / "openneuro.yaml").read_text())
    here = os.getcwd()
    os.chdir(raw_root)
    try:
        fs = fsspec.filesystem("file")
        label = sub.removeprefix("sub-")
        base = f"openneuro.org/{ds}/{sub}"
        files = [str(Path(p).relative_to(raw_root)) for p in fs.glob(str(raw_root / base) + "/**")]
        t1s = sorted(f for f in files if re.search(r"_T1w\.nii[^/]*$", f) and src._is_bids_file(f))
        bolds = sorted(f for f in files if re.search(r"_bold\.nii[^/]*$", f) and src._is_bids_file(f))
        bolds = [b for b in bolds if src._usable_run(b, int(bcfg["min_frames"]), fs)][: int(bcfg["max_runs_per_subject"])]
        t1 = t1s[0] if t1s else None
        if t1 is not None and not src.is_wholebrain_t1(t1, float(bcfg["min_fov_mm"]), fs=fs):
            t1 = None
        if t1 is None or not bolds:
            return None
        runs = [{"idx": i, "run": f"func_{src._task_of(b)}_{i}", "name": _staged_name(f"run-{i:02d}_bold", b),
                 "uri": str(raw_root / b), "tr_acq": src.run_tr(b, fs=fs)} for i, b in enumerate(bolds)]
        return {"key": src.work_key(ds, label),
                "deliverables": [{"kind": "pretrain_tar", "space": space, "split": bcfg.get("split", "train")}],
                "sources": {"t1": {"name": _staged_name("T1w", t1), "uri": str(raw_root / t1)}, "runs": runs,
                            "meta": {"accession": ds}}}
    finally:
        os.chdir(here)


def builder_cfg(cfg: dict, level: str, key: str) -> dict:
    import yaml

    li = level_info(cfg, level)
    bcfg = yaml.safe_load((Path(li["builder"]) / "dataset_configs" / "openneuro.yaml").read_text())
    w = li["root"] / "work" / key
    bcfg.update({"subjects": [key], "results_dir": str(w / "results"), "scratch": str(w / "scratch"),
                 "pretrain_root": str(li["root"] / "shards"), "out_profile": None, "workers": 1, "stage_ahead": 1,
                 "batch_workers": 1, "download_workers": 2, "spaces": [li["space"]], **li["extra"]})
    return bcfg


class KeepScratch(types.ModuleType):
    """Stands in for the driver module's `shutil`: everything is the real shutil except rmtree of a subject's scratch
    directory, which becomes a move to the kept-scratch directory (pilot only; nothing is deleted)."""

    def __init__(self, scratch: Path, kept: Path):
        super().__init__("shutil_keep_scratch")
        self._scratch, self._kept, self.moved = Path(scratch).resolve(), Path(kept), []

    def __getattr__(self, name):
        return getattr(shutil, name)

    def rmtree(self, path, ignore_errors=False, **kw):
        p = Path(path)
        if p.exists() and p.resolve().parent == self._scratch:
            self._kept.mkdir(parents=True, exist_ok=True)
            dest = self._kept / p.name
            if dest.exists():
                dest = dest.with_name(f"{p.name}.again_{stamp()}")
            shutil.move(str(p), str(dest))
            self.moved.append(str(dest))
            return None
        return shutil.rmtree(path, ignore_errors=ignore_errors, **kw)


def subject_env(cfg: dict) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
    env.update({"PATH": f"{cfg['tools_bin']}:/usr/local/bin:/usr/bin:/bin", "TEMPLATEFLOW_HOME": cfg["templateflow"],
                "FS_LICENSE": cfg["fs_license"], "CUDA_VISIBLE_DEVICES": "", "OMP_NUM_THREADS": "1",
                "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS": "1",
                "PYTHONDONTWRITEBYTECODE": "1"})
    return env


def move_aside(p: Path, tag: str) -> str | None:
    if not p.exists():
        return None
    dest = p.with_name(f"{p.name}.incomplete_{tag}")
    shutil.move(str(p), str(dest))
    return str(dest)


def prepare(cfg: dict, level: str, key: str) -> str:
    tar = shard_path(cfg, level, key)
    if Path(str(tar) + ".done").exists():
        return "complete"
    li, tag = level_info(cfg, level), stamp()
    moved = [m for m in (move_aside(tar, tag), move_aside(li["root"] / "work" / key, tag),
                         move_aside(li["root"] / "scratch_kept" / key, tag),
                         move_aside(li["root"] / "transforms" / key, tag)) if m]
    return "moved incomplete: " + ", ".join(moved) if moved else "absent"


def cmd_build_one(argv) -> int:
    cfg = load_cfg(argv)
    require_parent(cfg)
    level, key = arg(argv, "--level"), arg(argv, "--key")
    li = level_info(cfg, level)
    builder = Path(li["builder"])
    ds, label = key.split("__", 1)
    rec_dir = li["root"] / "build_records"
    rec_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    rec = {"level": level, "key": key, "started": now(), "builder": str(builder), "space": li["space"],
           "thread_device_env": {k: os.environ.get(k) for k in THREAD_DEVICE_KEYS}}
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    item = build_item(builder, ds, f"sub-{label}", Path(cfg["raw_root"]), li["space"])
    if item is None:
        rec.update({"status": "not buildable", "ended": now()})
        (rec_dir / f"{key}.json").write_text(json.dumps(rec, indent=1))
        print("RESULT " + json.dumps({"status": "not buildable"}), flush=True)
        return 1
    import dataclasses

    from readyneuro.builder import driver, wrappers
    import readyneuro
    bcfg = builder_cfg(cfg, level, key)
    keep = KeepScratch(Path(bcfg["scratch"]), li["root"] / "scratch_kept")
    driver.shutil = keep
    core = wrappers.CORES["openneuro"]
    wrappers.CORES["openneuro"] = dataclasses.replace(core, discover=lambda c: [item])
    os.chdir(builder)
    driver.resolve_storage_options(bcfg)
    kernel = driver.preproc_script(core)
    rec.update({"readyneuro_package": str(Path(readyneuro.__file__).resolve()), "kernel": str(kernel),
                "kernel_sha256": sha256_file(Path(kernel)), "n_runs_in_item": len(item["sources"]["runs"]),
                "registration_cfg": li["extra"]})
    if not str(Path(readyneuro.__file__).resolve()).startswith(str(builder.resolve())):
        sys.exit(f"readyneuro imported from {readyneuro.__file__}, not from {builder}")
    shipped, failed = driver.run(bcfg)
    secs = time.time() - t0
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    tar = shard_path(cfg, level, key)
    ok = shipped == 1 and Path(str(tar) + ".done").exists()
    rec.update({"status": "ok" if ok else f"failed (shipped={shipped}, failed={failed})", "ended": now(),
                "seconds": round(secs, 1), "max_child_rss_gib": round(ru.ru_maxrss / 2**20, 3),
                "child_cpu_seconds": round(ru.ru_utime + ru.ru_stime, 1), "kept_scratch": keep.moved,
                "bytes": {"shard": du(tar), "transforms": du(li["root"] / "transforms" / key),
                          "scratch_kept": sum(du(Path(m)) for m in keep.moved)},
                "runs": [r["run"] for r in item["sources"]["runs"]], "item_meta_keys": sorted(item["sources"]["meta"])})
    (rec_dir / f"{key}.json").write_text(json.dumps(rec, indent=1))
    print("RESULT " + json.dumps({"status": rec["status"], "seconds": rec["seconds"]}), flush=True)
    return 0 if ok else 1


# ----------------------------------------------------------------------------- build stage
def ext1_seconds(cfg: dict) -> dict:
    out = {}
    p = Path(cfg["ext1_preprocess_status"])
    if p.exists():
        for r in csv.DictReader(open(p)):
            if r["status"] == "ok":
                out[r["key"]] = float(r["seconds"])
    return out


def run_jobs(cfg: dict, jobs: list[tuple[str, str]], procs: int, tag: str) -> list[dict]:
    root = Path(cfg["root"])
    prog_path = root / f"{tag.upper()}_PROGRESS.json"
    status_csv = root / f"{tag}_status.csv"
    lock = threading.Lock()
    prog = {"started": now(), "procs": procs, "jobs": [f"{l}:{k}" for l, k in jobs], "done": [], "failed": [],
            "running": [], "skipped_complete": []}

    def save():
        tmp = prog_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(prog, indent=1))
        tmp.replace(prog_path)

    def append(row):
        new = not status_csv.exists()
        with open(status_csv, "a", newline="") as h:
            w = csv.DictWriter(h, fieldnames=["time", "level", "key", "status", "seconds", "prior", "error"], lineterminator="\n")
            if new:
                w.writeheader()
            w.writerow(row)

    def one(job):
        level, key = job
        state = prepare(cfg, level, key)
        if state == "complete":
            with lock:
                prog["skipped_complete"].append(f"{level}:{key}")
                save()
                append({"time": now(), "level": level, "key": key, "status": "skipped (complete)", "seconds": 0,
                        "prior": state, "error": ""})
            return {"level": level, "key": key, "status": "skipped (complete)"}
        log = level_info(cfg, level)["root"] / "logs" / f"{key}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with lock:
            prog["running"].append(f"{level}:{key}")
            save()
        t0 = time.time()
        with open(log, "a") as fh:
            fh.write(f"=== start {now()} prior={state}\n")
            fh.flush()
            rc = subprocess.run([cfg["rn_python"], str(Path(__file__).resolve()), "build-one", "--config",
                                 cfg["config_path"], "--level", level, "--key", key], stdout=fh, stderr=subprocess.STDOUT,
                                env=subject_env(cfg), cwd=str(level_info(cfg, level)["builder"])).returncode
        secs = round(time.time() - t0, 1)
        ok = rc == 0 and Path(str(shard_path(cfg, level, key)) + ".done").exists()
        err = ""
        if not ok:
            tail = log.read_text(errors="replace").splitlines()[-60:]
            err = " | ".join(l for l in tail if "Error" in l or "error" in l or "failed" in l or "RESULT" in l)[-600:]
        with lock:
            prog["running"].remove(f"{level}:{key}")
            prog["done" if ok else "failed"].append(f"{level}:{key}")
            save()
            append({"time": now(), "level": level, "key": key, "status": "ok" if ok else f"failed (rc={rc})",
                    "seconds": secs, "prior": state, "error": err})
        print(f"[ext2-pilot-build] {level}:{key} {'ok' if ok else f'FAILED rc={rc}'} {secs}s "
              f"(done {len(prog['done'])}, failed {len(prog['failed'])}, running {len(prog['running'])})", flush=True)
        return {"level": level, "key": key, "status": "ok" if ok else f"failed (rc={rc})", "seconds": secs, "error": err}

    save()
    with ThreadPoolExecutor(procs) as pool:
        res = list(pool.map(one, jobs))
    prog["ended"] = now()
    save()
    return res


def cmd_build_stage(argv) -> int:
    cfg = load_cfg(argv)
    require_parent(cfg)
    levels = arg(argv, "--levels").split(",")
    secs = ext1_seconds(cfg)
    ks = keys(cfg)
    jobs = [(lv, k) for k in sorted(ks, key=lambda k: -secs.get(k, 0.0)) for lv in levels]   # longest first
    print(f"[ext2-pilot-build] {len(jobs)} builds, {cfg['procs']} in parallel, order: {jobs}", flush=True)
    res = run_jobs(cfg, jobs, int(cfg["procs"]), "build")
    bad = [r for r in res if not (r["status"] == "ok" or r["status"].startswith("skipped"))]
    print(f"[ext2-pilot-build] {'DONE' if not bad else 'FAILED'}: {len(res) - len(bad)} ok/complete, {len(bad)} failed", flush=True)
    return 0 if not bad else 1


# ----------------------------------------------------------------------------- K1 (a) and the noise floor
def compare_k1(new: Path, ref: Path, key: str) -> dict:
    """Bitwise comparison of two shards (definitions 1-1). No value of the bundle json is returned."""
    out = {"key": key, "new": str(new), "existing": str(ref), "new_sha256": sha256_file(new), "existing_sha256": sha256_file(ref)}
    with tarfile.open(new) as a, tarfile.open(ref) as b:
        ma, mb = a.getmembers(), b.getmembers()
        names_a, names_b = [m.name for m in ma], [m.name for m in mb]
        out["member_names_equal"] = names_a == names_b
        out["n_members"] = [len(ma), len(mb)]
        differing, note = [], {}
        if names_a == names_b:
            for x, y in zip(ma, mb):
                da, db = a.extractfile(x).read(), b.extractfile(y).read()
                if x.name == f"{key}.json":
                    ja, jb = json.loads(da), json.loads(db)
                    in_new = [k for k in LABEL_KEYS if k in ja]
                    removed = [k for k in LABEL_KEYS if k in jb]
                    for k in LABEL_KEYS:
                        jb.pop(k, None)
                    eq = ja == jb and list(ja) == list(jb) and not in_new
                    note = {"label_keys_removed_from_existing": removed, "label_keys_in_new": in_new,
                            "equal_after_removal": eq,
                            "differing_keys": sorted(k for k in set(ja) | set(jb) if k not in LABEL_KEYS and ja.get(k) != jb.get(k)),
                            "key_order_equal": list(ja) == list(jb)}
                    del ja, jb
                    if not eq:
                        differing.append(x.name)
                elif da != db:
                    differing.append(x.name)
        else:
            out["only_in_new"] = sorted(set(names_a) - set(names_b))
            out["only_in_existing"] = sorted(set(names_b) - set(names_a))
        out["differing_members"] = differing
        out["bundle_json"] = note
    out["bitwise"] = out["member_names_equal"] and not out["differing_members"] and bool(note.get("equal_after_removal"))
    for p in (new, ref):
        release(p)
    return out


def release(p: Path) -> None:
    try:
        fd = os.open(str(p), os.O_RDONLY)
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        os.close(fd)
    except OSError:
        pass


def cmd_noise_floor(argv) -> int:
    cfg = load_cfg(argv)
    require_parent(cfg)
    out_dir = Path(cfg["root"]) / "noise_floor"
    out_dir.mkdir(parents=True, exist_ok=True)
    res = []
    for k in keys(cfg):
        new, ref = shard_path(cfg, "rigid_regress", k), Path(cfg["ext1_shards"]) / f"{k}.tar"
        r = compare_k1(new, ref, k) if new.exists() and ref.exists() else {"key": k, "bitwise": False,
                                                                           "error": "shard missing"}
        res.append(r)
        print(f"[ext2-pilot-k1] {k} bitwise={r['bitwise']}", flush=True)
    mism = sorted(r["key"] for r in res if not r["bitwise"])
    rebuild = rebuild_targets(mism)
    summary = {"created": now(), "definition": "artifacts/ext2_pilot_metric_definitions_v2.md 1-1, 1-2",
               "n_bitwise": sum(r["bitwise"] for r in res), "n_subjects": len(res), "mismatching": mism,
               "rebuilt_with_unchanged_builder": rebuild, "subjects": res}
    (out_dir / "k1_bitwise.json").write_text(json.dumps(summary, indent=1))
    if not rebuild:
        print("[ext2-pilot-k1] all bitwise; no rebuild with the unchanged builder", flush=True)
        return 0
    print(f"[ext2-pilot-k1] rebuilding {rebuild} with the unchanged builder (23ddb77)", flush=True)
    r2 = run_jobs(cfg, [("noise_floor", k) for k in rebuild], min(int(cfg["noise_procs"]), len(rebuild)), "noise_floor")
    bad = [r for r in r2 if not (r["status"] == "ok" or r["status"].startswith("skipped"))]
    return 0 if not bad else 1


# ----------------------------------------------------------------------------- geometry (K2, K5) and overlays
def otsu(values) -> float:
    import numpy as np
    v = np.asarray(values, np.float64)
    hist, edges = np.histogram(v, bins=256, range=(float(v.min()), float(v.max())))
    centers = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(hist).astype(np.float64)
    w1 = w0[-1] - w0
    m0 = np.cumsum(hist * centers)
    mu0 = np.divide(m0, w0, out=np.zeros_like(m0), where=w0 > 0)
    mu1 = np.divide(m0[-1] - m0, w1, out=np.zeros_like(m0), where=w1 > 0)
    between = np.where((w0 > 0) & (w1 > 0), w0 * w1 * (mu0 - mu1) ** 2, -1.0)
    return float(edges[int(np.argmax(between)) + 1])


def read_lta_ras(path: Path, src_img, dst_img):
    import numpy as np
    lines = path.read_text().splitlines()
    typ = next(int(l.split("=")[1].split("#")[0]) for l in lines if l.strip().startswith("type"))
    i = next(k for k, l in enumerate(lines) if l.strip() == "1 4 4")
    m = np.array([[float(x) for x in lines[i + 1 + r].split()] for r in range(4)])
    if typ == 0:
        m = dst_img.affine @ m @ np.linalg.inv(src_img.affine)
    return m, typ


def selected_run_idx(cfg: dict) -> dict:
    out = {}
    for r in csv.DictReader(open(Path(cfg["ext1_sel"]) / "final_runs.csv")):
        out[r["shard"]] = int(r["run_key"].rsplit("_", 1)[1])
    return out


def write_png(path: Path, rgb) -> None:
    import numpy as np
    rgb = np.ascontiguousarray(rgb, dtype=np.uint8)
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))

    def chunk(t, d):
        c = struct.pack(">I", len(d)) + t + d
        return c + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    Path(path).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def overlay_panel(img, brain, cells, centre):
    """3 orthogonal slices (sagittal, coronal, axial) through `centre`: grey = mean EPI on the output grid, red =
    outline of the T1-derived brain mask, green = outline of the patch cells."""
    import numpy as np
    from scipy.ndimage import binary_erosion
    lo, hi = np.percentile(img[brain], [1, 99]) if brain.any() else (0.0, 1.0)
    g = np.clip((img - lo) / max(hi - lo, 1e-6), 0, 1)
    out = []
    for ax in range(3):
        sl = [slice(None)] * 3
        sl[ax] = int(centre[ax])
        gi, bi, ci = g[tuple(sl)], brain[tuple(sl)], cells[tuple(sl)]
        rgb = np.repeat((gi * 255)[..., None], 3, axis=-1).astype(np.uint8)
        for m, col in ((bi, (255, 40, 40)), (ci, (40, 220, 40))):
            edge = m & ~binary_erosion(m)
            rgb[edge] = col
        rgb = np.rot90(rgb)                         # display with the second axis up
        rgb = np.kron(rgb, np.ones((3, 3, 1), np.uint8))
        out.append(rgb)
    hmax = max(r.shape[0] for r in out)
    out = [np.pad(r, ((0, hmax - r.shape[0]), (0, 6), (0, 0))) for r in out]
    return np.concatenate(out, axis=1)


def cmd_geometry(argv) -> int:
    import nibabel as nib
    import numpy as np

    cfg = load_cfg(argv)
    require_parent(cfg)
    root = Path(cfg["root"])
    builder = Path(cfg["readyneuro_new"])
    os.environ["TEMPLATEFLOW_HOME"] = cfg["templateflow"]
    import importlib.util
    spec = importlib.util.spec_from_file_location("kernel_changed", builder / "preprocess" / "openneuro.py")
    kern = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kern)
    mni_t1_path, mni_brain_path = kern.template_grid(), kern.template_grid(desc="brain")
    grid = kern.iso_grid(kern.to_las(nib.load(mni_t1_path)), kern.BOLD_MM)
    mni_brain = nib.load(mni_brain_path)
    rsel = selected_run_idx(cfg)
    out_dir = root / "verify"
    (out_dir / "overlays").mkdir(parents=True, exist_ok=True)
    res = {"created": now(), "definition": "artifacts/ext2_pilot_metric_definitions_v2.md 2, 5",
           "template": mni_t1_path, "levels": {}}
    panels = {}
    for level in ("rigid_regress", "affine"):
        li = level_info(cfg, level)
        rows = {}
        for k in keys(cfg):
            r = {"key": k}
            kept = li["root"] / "scratch_kept" / k
            work, bids = kept / "raw" / "work", kept / "bids" / f"sub-{kern.sanitize_label(k)}"
            label, space = kern.sanitize_label(k), li["space"]
            try:
                M = np.loadtxt(li["root"] / "transforms" / k / "mni_to_t1_ras.txt")
                r["det_T1_to_template"] = float(1.0 / np.linalg.det(M[:3, :3]))
                lta, typ = read_lta_ras(li["root"] / "transforms" / k / "t1_to_mni.lta", nib.load(work / "t1_brain.nii.gz"), mni_brain)
                r["det_from_lta"], r["lta_type"] = float(np.linalg.det(lta[:3, :3])), typ
                bm = nib.load(bids / "anat" / f"sub-{label}_space-{space}_desc-brain_mask.nii.gz")
                seg = nib.load(work / "seg.nii.gz")
                r["V_out_mm3"] = float((np.asarray(bm.dataobj) != 0).sum() * abs(np.linalg.det(bm.affine[:3, :3])))
                r["V_native_mm3"] = float((np.asarray(seg.dataobj) != 0).sum() * abs(np.linalg.det(seg.affine[:3, :3])))
                r["volume_ratio_minus_1"] = r["V_out_mm3"] / (r["V_native_mm3"] * r["det_T1_to_template"]) - 1.0
                i = rsel[k]
                r["selected_run_idx"] = i
                E = nib.load(work / f"moco{i:02d}_mean_reg.nii.gz")
                struct_img = nib.load(work / "t1_1mm.nii.gz")
                G = kern.fsl_to_ras(work / f"epi2t1_{i:02d}.mat", E, struct_img) @ M
                R = np.asarray(kern.resample(G, E, grid, 1).dataobj, np.float64)
                e = np.asarray(E.dataobj, np.float64)
                tau = otsu(e[e > 0])
                segb_img = nib.load(work / "seg_bold.nii.gz")
                if tuple(segb_img.shape[:3]) != tuple(grid.shape[:3]) or not np.allclose(segb_img.affine, grid.affine):
                    raise RuntimeError("seg_bold grid differs from the output grid")
                B = np.asarray(segb_img.dataobj) != 0
                S = R > tau
                r.update({"otsu_tau": tau, "n_signal": int(S.sum()), "n_brain_func": int(B.sum()),
                          "dice": float(2 * (S & B).sum() / max(S.sum() + B.sum(), 1))})
                cov = {}
                for p in sorted((bids / "func").glob(f"sub-{label}_run-*_space-{space}_desc-brain_mask.nii.gz")):
                    idx = int(p.name.split("_run-")[1][:2])
                    fm = np.asarray(nib.load(p).dataobj) != 0
                    cov[idx] = float((fm & B).sum() / max(int(B.sum()), 1))
                r["coverage_all_runs"] = {str(a): b for a, b in sorted(cov.items())}
                r["coverage_selected_run"] = cov.get(i)
                cort = np.zeros(B.shape, bool)
                for p in sorted((bids / "func").glob(f"sub-{label}_run-*_space-{space}_label-corticalGM_mask.nii.gz")):
                    cort |= np.asarray(nib.load(p).dataobj) != 0
                pad = [((n + 5) // 6) * 6 for n in cort.shape]
                cp = np.zeros(pad, np.float64)
                cp[:cort.shape[0], :cort.shape[1], :cort.shape[2]] = cort
                frac = cp.reshape(pad[0] // 6, 6, pad[1] // 6, 6, pad[2] // 6, 6).mean(axis=(1, 3, 5))
                cells = np.kron(frac > 0.1, np.ones((6, 6, 6), bool))[:cort.shape[0], :cort.shape[1], :cort.shape[2]]
                r["n_patch_cells_union"] = int((frac > 0.1).sum())
                centre = np.round(np.argwhere(B).mean(0)).astype(int) if B.any() else np.array(B.shape) // 2
                panels.setdefault(k, {})[level] = overlay_panel(R, B, cells, centre)
                r["ok"] = True
            except Exception as exc:  # noqa: BLE001 -- recorded; verify turns a missing value into "計算できず"
                r["ok"] = False
                r["error"] = f"{type(exc).__name__}: {exc}"[:500]
            rows[k] = r
            print(f"[ext2-pilot-geometry] {level} {k} ok={r['ok']}", flush=True)
        res["levels"][level] = rows
    for k, p in panels.items():
        if len(p) == 2:
            a, b = p["rigid_regress"], p["affine"]
            w = max(a.shape[1], b.shape[1])
            a = np.pad(a, ((0, 0), (0, w - a.shape[1]), (0, 0)))
            b = np.pad(b, ((0, 0), (0, w - b.shape[1]), (0, 0)))
            img = np.concatenate([a, np.full((8, w, 3), 255, np.uint8), b], axis=0)
            path = out_dir / "overlays" / f"{k}_rigid_top_affine_bottom.png"
            write_png(path, img)
            res.setdefault("overlays", []).append(str(path))
    (out_dir / "geometry_metrics.json").write_text(json.dumps(res, indent=1))
    print(f"[ext2-pilot-geometry] wrote {out_dir / 'geometry_metrics.json'}", flush=True)
    return 0


# ----------------------------------------------------------------------------- dry run (writes nothing)
def cmd_dry_run(argv) -> int:
    cfg = load_cfg(argv)
    out = {"levels": {}}
    import importlib.util
    for level in ("rigid_regress", "affine", "noise_floor"):
        li = level_info(cfg, level)
        spec = importlib.util.spec_from_file_location(f"kernel_{level}", Path(li["builder"]) / "preprocess" / "openneuro.py")
        kern = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(kern)
        got = []
        saved = kern.run
        kern.run = lambda block: got.append(block)
        model = li["extra"].get("t1_to_template_model", "rigid")
        try:
            if level == "noise_floor":
                kern.rigid_register(Path("<work>/t1_brain.nii.gz"), "<template brain>", Path("<work>/t1_to_mni.lta"), Path("<work>/t1_to_mni.mat"))
            else:
                kern.rigid_register(Path("<work>/t1_brain.nii.gz"), "<template brain>", Path("<work>/t1_to_mni.lta"),
                                    Path("<work>/t1_to_mni.mat"), model=model)
            kern.rigid_register(Path("<work>/moco00_mean_reg.nii.gz"), "<work>/t1_brain.nii.gz", Path("<work>/epi2t1_00.lta"),
                                Path("<work>/epi2t1_00.mat"))
        finally:
            kern.run = saved
        items = {}
        for k in keys(cfg):
            ds, label = k.split("__", 1)
            it = build_item(Path(li["builder"]), ds, f"sub-{label}", Path(cfg["raw_root"]), li["space"])
            items[k] = None if it is None else {"key": it["key"], "deliverables": it["deliverables"],
                                                "n_runs": len(it["sources"]["runs"]), "runs": [r["run"] for r in it["sources"]["runs"]],
                                                "tr_acq": sorted({r["tr_acq"] for r in it["sources"]["runs"]}),
                                                "meta": it["sources"]["meta"], "t1": it["sources"]["t1"]["name"]}
            for m in list(sys.modules):                  # the next level may use the other builder checkout
                if m == "readyneuro" or m.startswith("readyneuro."):
                    del sys.modules[m]
            sys.path[:] = [p for p in sys.path if not p.endswith("/src")]
        bc = builder_cfg(cfg, level, keys(cfg)[0])
        out["levels"][level] = {
            "builder": li["builder"], "space": li["space"], "registration_cfg": li["extra"],
            "kernel_tool_lines_T1_to_template": [l.strip() for l in got[0].strip().splitlines()],
            "kernel_tool_lines_EPI_to_T1": [l.strip() for l in got[1].strip().splitlines()],
            "build_one_command": f"{cfg['rn_python']} {Path(__file__).resolve()} build-one --config {cfg['config_path']} "
                                 f"--level {level} --key <key>",
            "builder_cfg_overrides_example": {k: bc[k] for k in ("results_dir", "scratch", "pretrain_root", "workers",
                                                                 "stage_ahead", "batch_workers", "download_workers", "spaces")
                                              if k in bc} | li["extra"],
            "items": items if level != "noise_floor" else "(same items as rigid_regress, unchanged builder)"}
    print(json.dumps(out, indent=1, default=str))
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmds = {"build-stage": cmd_build_stage, "build-one": cmd_build_one, "noise-floor": cmd_noise_floor,
            "geometry": cmd_geometry, "dry-run": cmd_dry_run}
    if not argv or argv[0] not in cmds or "--config" not in argv:
        print(__doc__)
        return 2
    return cmds[argv[0]](argv[1:])


if __name__ == "__main__":
    raise SystemExit(main())
