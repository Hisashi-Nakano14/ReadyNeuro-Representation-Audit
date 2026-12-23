#!/usr/bin/env python
"""EXT2 affine production build v1: the 648 ext1 subjects, affine level only (no label is read).

Instruction: artifacts/CC_instruction_ext2_build_affine_v1.md. Processing plan (preregistration part 1):
artifacts/ext2_processing_plan_v1.md + notes artifacts/ext2_processing_plan_notes_v1.md (tag ext2-processing-plan-v1,
DigiCert 2026-12-08 06:53:59 GMT). Builder: tag ext2-builder-patch-v1 (clone ReadyNeuro_ext2_v1, commit 30808f3).
Run plan: artifacts/ext2_build_affine_run_plan_v1.md. The pilot v2 build code (scripts/ext2_pilot_build_v2.py) is
imported and reused; it is not modified.

The user starts it (about 71-73 h; see the run plan):
  tmux new-session -d -s ext2_build_affine_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python \
      /home/test/CortexMAE-ReadyNeuro/scripts/ext2_build_affine_v1.py --i-am-the-user-starting-a-long-job 2>&1 | \
      tee -a /data1/test/readyneuro/ext2/logs/ext2_build_affine_v1_console.log"
Without the guard flag it prints the plan and the start checks and exits; it writes no file and no log.

One memory-limited user scope (systemd-run --user --scope -p MemoryMax=180G -p MemorySwapMax=0) holds the whole build:
8 subjects in parallel, each build with ext1's environment (1 thread per process, CPU only). Per subject:
  1 build      the unchanged driver with the changed builder (affine), as in the pilot; the driver's scratch eviction is
               redirected to a move into <root>/affine/hold/<key>/ so that the QC can read it
  2 shard      schema check (as the pilot's K3 (a)), patch count (fmrifm build_layout), run keys in the shard
  3 transforms the builder writes them into <root>/affine/transforms/<key>/ (LTA, FSL .mat, RAS matrices); checked
  4 geometry   QC record (notes 3): det(T), singular values, volumes, coverage and Dice of every run
  5 done       <root>/affine/done/<key>.json, then the scratch (hold/<key>, work/<key>/scratch) is deleted
A failure in 1-4: the attempt is recorded, the scratch is deleted, partial outputs are moved aside (never deleted),
and the subject is tried once more (at most 2 attempts; 2 failures = E1). Canary: the 9 pilot v2 subjects are first
in the queue; each is compared bitwise with its pilot v2 affine shard as soon as it is done.
Stops (no new build; running builds finish; <root>/BUILD_ABORTED.json): a canary mismatch (or a canary subject with
E1), /data1 free < 100 GB, 33 failed subjects. Progress: <root>/BUILD_STATUS.json. End: <root>/BUILD_COMPLETE.json.
The same command resumes after a crash or a reboot (subjects with a done mark are skipped). After BUILD_ABORTED.json
it refuses to start until that file is renamed by the user.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import collections  # noqa: E402
import csv  # noqa: E402
import datetime as dt  # noqa: E402
import fcntl  # noqa: E402
import hashlib  # noqa: E402
import importlib.util  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
ME = REPO / "scripts" / "ext2_build_affine_v1.py"
BUILD_V2 = REPO / "scripts" / "ext2_pilot_build_v2.py"
GUARD = "--i-am-the-user-starting-a-long-job"
LEVEL = "affine"
AFFINE_SPACE = "MNI152NLin2009cAsym_affine"
COHORT_SHA256 = "9c53ee49103433271e09c6b73fd8ce8f291c83169923876bd199c9c7ecc84344"
SCRATCH_PARENT = Path("/data1/test/readyneuro/ext2/scratch")
TRANSFORM_FILES = ("t1_to_mni.lta", "t1_to_mni.mat", "mni_to_t1_ras.txt")


def _load_v2():
    spec = importlib.util.spec_from_file_location("ext2_pilot_build_v2_reused", BUILD_V2)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


B = _load_v2()      # reused: build_item, builder_cfg, level_info, shard_path, KeepScratch, subject_env, compare_k1, ...


def default_cfg() -> dict:
    root = Path("/data1/test/readyneuro/ext2/build_affine_v1")
    rn = "/data1/test/readyneuro/tools/ext1"
    return {
        "root": str(root), "config_path": str(root / "build_config.json"),
        "subjects_file": str(REPO / "artifacts" / "ext2_cohort_648_ids_v1.txt"), "cohort_sha256": COHORT_SHA256,
        "n_cohort": 648,
        "canary_file": str(REPO / "artifacts" / "ext2_pilot_subjects_v1.txt"),
        "canary_ref_dir": f"/data1/test/readyneuro/ext2/pilot_v2/affine/shards/train/{AFFINE_SPACE}",
        "raw_root": "/data1/test/readyneuro/ext1/raw",
        "ext1_shards": "/data1/test/readyneuro/ext1/build/shards/train/native",
        "ext1_preprocess_status": "/data1/test/readyneuro/ext1/build/preprocess_status.csv",
        "readyneuro_new": "/data1/test/readyneuro/sources/ReadyNeuro_ext2_v1",
        "readyneuro_orig": "/data1/test/readyneuro/sources/ReadyNeuro",
        "rn_python": f"{rn}/readyneuro_venv/bin/python", "venv_python": str(REPO / ".venv" / "bin" / "python"),
        "tools_bin": f"{rn}/bin", "templateflow": f"{rn}/templateflow", "fs_license": f"{rn}/freesurfer_license.txt",
        "procs": 8, "memory_max_gib": 180,
        "expected_builder_commit": "30808f39c433790f678a596236b33842b9c1fbf5",
        "expected_kernel_sha256": {"new": "efbb9a325f16472067ff54af524b37d9a5bdff0e6f93d86aa578ff7732565355",
                                   "orig": "fe16ba0f33ea93cf6ebff29fd80896f74ce2dd45426da812852eb77e2b87cacc"},
        "required_tags": ["ext2-processing-plan-v1", "ext2-builder-patch-v1", "ext2-build-affine-prep-v1"],
        "start_min_free_bytes": 700 * 10**9, "abort_free_bytes": 100 * 10**9, "fail_limit": 33, "max_attempts": 2,
    }


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")[:-3]


def load_cfg_arg(argv) -> dict:
    return json.loads(Path(argv[argv.index("--config") + 1]).read_text())


def arg(argv, flag, default=None):
    return argv[argv.index(flag) + 1] if flag in argv else default


def keys_of(cfg) -> list[str]:
    return [k for k in Path(cfg["subjects_file"]).read_text().split() if k]


def canary_keys(cfg) -> list[str]:
    return [k for k in Path(cfg["canary_file"]).read_text().split() if k]


def lroot(cfg) -> Path:
    return Path(cfg["root"]) / LEVEL


def shard(cfg, key) -> Path:
    return B.shard_path(cfg, LEVEL, key)


def is_rehearsal(cfg) -> bool:
    return bool(cfg.get("rehearsal")) and Path(cfg["root"]).resolve().is_relative_to(SCRATCH_PARENT)


def check_cfg(cfg) -> None:
    if any(k.startswith("rehearsal_") for k in cfg) and not is_rehearsal(cfg):
        sys.exit("refusing: rehearsal hooks in a configuration whose root is not under the rehearsal scratch")


def require_parent(cfg) -> None:
    st = Path(cfg["root"]) / "BUILD_STATUS.json"
    rid = os.environ.get("EXT2_BUILD_RUN_ID", "")
    if not rid or not st.exists() or json.loads(st.read_text()).get("run_id") != rid:
        sys.exit("refusing: started outside the build (EXT2_BUILD_RUN_ID does not match BUILD_STATUS.json); "
                 "the user launches scripts/ext2_build_affine_v1.py")


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".tmp{os.getpid()}_{threading.get_ident()}")
    tmp.write_text(json.dumps(obj, indent=1, default=str))
    tmp.replace(p)


def free_bytes(cfg) -> int:
    return shutil.disk_usage(Path(cfg["root"]).parent).free


# ============================================================================= per-subject steps (subprocesses)
def cmd_build_one(argv) -> int:
    """ReadyNeuro venv. The pilot's build-one (scripts/ext2_pilot_build_v2.py, same calls) for the affine level, with
    the scratch eviction redirected to <root>/affine/hold/<key>/."""
    cfg = load_cfg_arg(argv)
    check_cfg(cfg)
    require_parent(cfg)
    key, attempt = arg(argv, "--key"), int(arg(argv, "--attempt"))
    li = B.level_info(cfg, LEVEL)
    builder = Path(li["builder"])
    ds, label = key.split("__", 1)
    rec_path = li["root"] / "build_records" / f"{key}.attempt{attempt}.json"
    t0 = time.time()
    rec = {"level": LEVEL, "key": key, "attempt": attempt, "started": now(), "builder": str(builder), "space": li["space"],
           "thread_device_env": {k: os.environ.get(k) for k in B.THREAD_DEVICE_KEYS}}
    import logging
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    item = B.build_item(builder, ds, f"sub-{label}", Path(cfg["raw_root"]), li["space"])
    if item is None:
        rec.update({"status": "not buildable", "ended": now()})
        write_json(rec_path, rec)
        print("RESULT " + json.dumps({"status": "not buildable"}), flush=True)
        return 1
    import dataclasses

    from readyneuro.builder import driver, wrappers
    import readyneuro
    bcfg = B.builder_cfg(cfg, LEVEL, key)
    keep = B.KeepScratch(Path(bcfg["scratch"]), li["root"] / "hold")
    driver.shutil = keep
    core = wrappers.CORES["openneuro"]
    wrappers.CORES["openneuro"] = dataclasses.replace(core, discover=lambda c: [item])
    os.chdir(builder)
    driver.resolve_storage_options(bcfg)
    kernel = driver.preproc_script(core)
    rec.update({"readyneuro_package": str(Path(readyneuro.__file__).resolve()), "kernel": str(kernel),
                "kernel_sha256": B.sha256_file(Path(kernel)), "n_runs_in_item": len(item["sources"]["runs"]),
                "registration_cfg": li["extra"]})
    if not str(Path(readyneuro.__file__).resolve()).startswith(str(builder.resolve())):
        sys.exit(f"readyneuro imported from {readyneuro.__file__}, not from {builder}")
    shipped, failed = driver.run(bcfg)
    secs = time.time() - t0
    import resource
    ru = resource.getrusage(resource.RUSAGE_CHILDREN)
    tar = shard(cfg, key)
    ok = shipped == 1 and Path(str(tar) + ".done").exists()
    fault = (cfg.get("rehearsal_faults") or {}).get(key) if is_rehearsal(cfg) else None
    if ok and fault and fault.get("when") == "post" and attempt in fault.get("attempts", []):
        ok, failed = False, "rehearsal fault injected after the build"
    rec.update({"status": "ok" if ok else f"failed (shipped={shipped}, failed={failed})", "ended": now(),
                "seconds": round(secs, 1), "max_child_rss_gib": round(ru.ru_maxrss / 2**20, 3),
                "child_cpu_seconds": round(ru.ru_utime + ru.ru_stime, 1), "kept_scratch": keep.moved,
                "bytes": {"shard": B.du(tar), "transforms": B.du(li["root"] / "transforms" / key),
                          "scratch": sum(B.du(Path(m)) for m in keep.moved)},
                "runs": [r["run"] for r in item["sources"]["runs"]], "item_meta_keys": sorted(item["sources"]["meta"])})
    write_json(rec_path, rec)
    print("RESULT " + json.dumps({"status": rec["status"], "seconds": rec["seconds"]}), flush=True)
    return 0 if ok else 1


def cmd_qc_shard(argv) -> int:
    """CortexMAE venv (fmrifm). Schema check as the pilot's K3 (a) (definitions v2 3-1), patch count (notes 3-4), the
    run keys in the shard. Writes <root>/affine/qc/<key>.shard.json. No label value is read or written."""
    cfg = load_cfg_arg(argv)
    check_cfg(cfg)
    require_parent(cfg)
    key = arg(argv, "--key")
    import tarfile
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import ShardReader, build_sampler
    p = shard(cfg, key)
    ref = Path(cfg["ext1_shards"]) / f"{key}.tar"
    r = {"key": key, "created": now(), "shard": str(p), "done": Path(str(p) + ".done").exists()}
    try:
        reader = ShardReader()
        sampler = build_sampler(parse_config(["--config", str(REPO / "configs" / "model.yaml")]))
        n, first_kind, meta, run_keys = 0, None, None, []
        for s in reader.sample_stream(str(p)):
            d = reader.decode_sample(s)
            if n == 0:
                first_kind = d.get("_kind")
                meta = json.loads(s["json"])
                r["n_patches"] = len(sampler.build_layout(d).bold_grid) if first_kind == "bundle" else None
            else:
                run_keys.append(d["__key__"])
            del d
            n += 1
        r.update({"decoded_samples": n, "first_is_bundle": first_kind == "bundle", "run_keys": run_keys,
                  "schema_version": meta.get("schema_version"), "space": meta.get("space"),
                  "bold_shape": meta.get("bold_shape"), "label_keys_present": [k for k in B.LABEL_KEYS if k in meta]})

        def suffixes(tp, k):
            with tarfile.open(tp) as t:
                names = t.getnames()
            return (sorted({x[len(k) + 1:] for x in names if x.startswith(k + ".")}),
                    sorted({x.split(".", 1)[1] for x in names if x.startswith(k + "__")}))
        ba, ra = suffixes(p, key)
        bb, rb = suffixes(ref, key)
        with tarfile.open(ref) as t:
            ext1_ver = json.loads(t.extractfile(t.getmember(f"{key}.json")).read()).get("schema_version")
        r.update({"bundle_member_suffixes_equal_ext1": ba == bb, "run_member_suffixes_equal_ext1": ra == rb,
                  "ext1_schema_version": ext1_ver, "shard_bytes": p.stat().st_size, "shard_sha256": B.sha256_file(p)})
        r["ok"] = (r["done"] and r["first_is_bundle"] and r["schema_version"] == ext1_ver == 3 and r["space"] == AFFINE_SPACE
                   and r["bold_shape"] == [97, 115, 97] and ba == bb and ra == rb and not r["label_keys_present"]
                   and r.get("n_patches") is not None)
    except Exception as exc:  # noqa: BLE001 -- recorded as a failed step
        r.update({"ok": False, "error": f"{type(exc).__name__}: {exc}"[:500]})
    for q in (p, ref):
        B.release(q)
    write_json(lroot(cfg) / "qc" / f"{key}.shard.json", r)
    print("RESULT " + json.dumps({"ok": r["ok"]}), flush=True)
    return 0 if r["ok"] else 1


def cmd_qc_geometry(argv) -> int:
    """ReadyNeuro venv. QC record from the held scratch and the saved transforms (notes 3-1, 3-2, 3-3, 3-5): the
    pilot's geometry (scripts/ext2_pilot_build_v2.py cmd_geometry) for one subject, every run, no overlay.
    Writes <root>/affine/qc/<key>.geometry.json."""
    cfg = load_cfg_arg(argv)
    check_cfg(cfg)
    require_parent(cfg)
    key = arg(argv, "--key")
    import nibabel as nib
    import numpy as np
    os.environ["TEMPLATEFLOW_HOME"] = cfg["templateflow"]
    builder = Path(cfg["readyneuro_new"])
    spec = importlib.util.spec_from_file_location("kernel_changed", builder / "preprocess" / "openneuro.py")
    kern = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(kern)
    li = B.level_info(cfg, LEVEL)
    r = {"key": key, "created": now()}
    try:
        mni_t1_path, mni_brain_path = kern.template_grid(), kern.template_grid(desc="brain")
        grid = kern.iso_grid(kern.to_las(nib.load(mni_t1_path)), kern.BOLD_MM)
        mni_brain = nib.load(mni_brain_path)
        held = li["root"] / "hold" / key
        label, space = kern.sanitize_label(key), li["space"]
        work, bids = held / "raw" / "work", held / "bids" / f"sub-{label}"
        tdir = li["root"] / "transforms" / key
        M = np.loadtxt(tdir / "mni_to_t1_ras.txt")
        T3 = np.linalg.inv(M[:3, :3])
        r["det_T1_to_template"] = float(1.0 / np.linalg.det(M[:3, :3]))
        r["singular_values_T1_to_template"] = sorted((float(x) for x in np.linalg.svd(T3, compute_uv=False)), reverse=True)
        lta, typ = B.read_lta_ras(tdir / "t1_to_mni.lta", nib.load(work / "t1_brain.nii.gz"), mni_brain)
        r["det_from_lta"], r["lta_type"] = float(np.linalg.det(lta[:3, :3])), typ
        bm = nib.load(bids / "anat" / f"sub-{label}_space-{space}_desc-brain_mask.nii.gz")
        seg = nib.load(work / "seg.nii.gz")
        r["V_out_mm3"] = float((np.asarray(bm.dataobj) != 0).sum() * abs(np.linalg.det(bm.affine[:3, :3])))
        r["V_native_mm3"] = float((np.asarray(seg.dataobj) != 0).sum() * abs(np.linalg.det(seg.affine[:3, :3])))
        r["volume_ratio_minus_1"] = r["V_out_mm3"] / (r["V_native_mm3"] * r["det_T1_to_template"]) - 1.0
        segb_img = nib.load(work / "seg_bold.nii.gz")
        if tuple(segb_img.shape[:3]) != tuple(grid.shape[:3]) or not np.allclose(segb_img.affine, grid.affine):
            raise RuntimeError("seg_bold grid differs from the output grid")
        Bm = np.asarray(segb_img.dataobj) != 0
        struct_img = nib.load(work / "t1_1mm.nii.gz")
        runs = {}
        for mat in sorted(work.glob("epi2t1_??.mat")):
            i = int(mat.name[7:9])
            q = {}
            E = nib.load(work / f"moco{i:02d}_mean_reg.nii.gz")
            G = kern.fsl_to_ras(mat, E, struct_img) @ M
            R = np.asarray(kern.resample(G, E, grid, 1).dataobj, np.float64)
            e = np.asarray(E.dataobj, np.float64)
            tau = B.otsu(e[e > 0])
            S = R > tau
            q.update({"otsu_tau": tau, "n_signal": int(S.sum()), "n_brain_func": int(Bm.sum()),
                      "dice": float(2 * (S & Bm).sum() / max(S.sum() + Bm.sum(), 1))})
            fmask = bids / "func" / f"sub-{label}_run-{i:02d}_space-{space}_desc-brain_mask.nii.gz"
            if fmask.exists():
                fm = np.asarray(nib.load(fmask).dataobj) != 0
                q["coverage"] = float((fm & Bm).sum() / max(int(Bm.sum()), 1))
            else:
                q["coverage"] = None
            runs[f"{i:02d}"] = q
        r["runs"] = runs
        r["ok"] = bool(runs) and all(v.get("coverage") is not None for v in runs.values())
        if not r["ok"]:
            r["error"] = "no run or a run without its func brain mask"
    except Exception as exc:  # noqa: BLE001 -- recorded as a failed step
        r.update({"ok": False, "error": f"{type(exc).__name__}: {exc}"[:500]})
    write_json(lroot(cfg) / "qc" / f"{key}.geometry.json", r)
    print("RESULT " + json.dumps({"ok": r["ok"]}), flush=True)
    return 0 if r["ok"] else 1


# ============================================================================= orchestration (inside the scope)
class Build:
    def __init__(self, cfg: dict):
        self.cfg, self.root, self.lr = cfg, Path(cfg["root"]), lroot(cfg)
        self.status_path = self.root / "BUILD_STATUS.json"
        self.lock = threading.Lock()
        self.keys = keys_of(cfg)
        self.canary = canary_keys(cfg)
        self.abort_reason: str | None = None
        self.running: dict[str, int] = {}
        self.log_path = self.root / "logs" / "build_affine_v1.log"
        self.status = json.loads(self.status_path.read_text()) if self.status_path.exists() else {}
        self.n_done_this_launch = 0

    # ---- records
    def log(self, msg: str) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a") as f:
            f.write(f"{now()} {msg}\n")
        print(f"[ext2-build] {msg}", flush=True)

    def state_path(self, key) -> Path:
        return self.lr / "state" / f"{key}.json"

    def state(self, key) -> dict:
        p = self.state_path(key)
        return json.loads(p.read_text()) if p.exists() else {"key": key, "attempts": []}

    def save_state(self, key, st) -> None:
        write_json(self.state_path(key), st)

    def done_path(self, key) -> Path:
        return self.lr / "done" / f"{key}.json"

    def is_done(self, key) -> bool:
        return self.done_path(key).exists()

    def n_failed_attempts(self, st) -> int:
        return sum(1 for a in st["attempts"] if a.get("result") == "failed")

    def append_csv(self, row: dict) -> None:
        p = self.root / "build_status.csv"
        new = not p.exists()
        with open(p, "a", newline="") as h:
            w = csv.DictWriter(h, fieldnames=["time", "key", "attempt", "result", "step", "seconds", "error"],
                               lineterminator="\n")
            if new:
                w.writeheader()
            w.writerow(row)

    def counts(self) -> dict:
        done, e1, pending_retry = 0, [], []
        for k in self.keys:
            if self.is_done(k):
                done += 1
                continue
            st = self.state(k)
            nf = self.n_failed_attempts(st)
            if nf >= int(self.cfg["max_attempts"]):
                e1.append(k)
            elif nf and st["attempts"][-1].get("result") == "failed":
                pending_retry.append(k)
        return {"done": done, "E1": e1, "failed_pending_retry": pending_retry}

    def canary_state(self) -> dict:
        checked = {}
        for k in self.canary:
            c = self.state(k).get("canary")
            if c is not None:
                checked[k] = c["bitwise"]
        e1 = [k for k in self.canary if self.n_failed_attempts(self.state(k)) >= int(self.cfg["max_attempts"])]
        if e1 or any(v is False for v in checked.values()):
            s = "failed"
        elif len(checked) == len(self.canary) and all(checked.values()):
            s = "passed"
        else:
            s = "pending"
        return {"state": s, "checked": f"{len(checked)}/{len(self.canary)}", "mismatch": sorted(k for k, v in checked.items() if not v),
                "canary_E1": e1}

    def save_status(self, **kw) -> None:
        c = self.counts()
        failed = c["E1"] + c["failed_pending_retry"]
        self.status.update({
            "updated": now(), "n_cohort": len(self.keys), "done": c["done"], "failed": len(failed), "failed_E1": len(c["E1"]),
            "running": sorted(self.running), "remaining": len(self.keys) - c["done"] - len(c["E1"]),
            "canary": self.canary_state(), "free_gb": round(free_bytes(self.cfg) / 1e9, 1), **kw})
        write_json(self.status_path, self.status)

    # ---- scratch and partial outputs
    def delete_scratch(self, key) -> list[str]:
        gone = []
        for p in (self.lr / "hold" / key, self.lr / "work" / key / "scratch"):
            rp = p.resolve()
            if not (rp.is_relative_to(self.lr.resolve()) and key in rp.parts):
                raise RuntimeError(f"refusing to delete {p}")
            if p.exists():
                shutil.rmtree(p)
                gone.append(str(p))
        return gone

    def move_aside(self, key, why: str) -> list[str]:
        """Partial outputs of a failed or interrupted attempt go to <root>/affine/incomplete/<key>.<stamp>/ (kept)."""
        dest = self.lr / "incomplete" / f"{key}.{stamp()}"
        moved = []
        tar = shard(self.cfg, key)
        for p in (tar, Path(str(tar) + ".done"), self.lr / "transforms" / key, self.lr / "qc" / f"{key}.shard.json",
                  self.lr / "qc" / f"{key}.geometry.json"):
            if p.exists():
                dest.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(dest / p.name))
                moved.append(str(p))
        if moved:
            (dest / "WHY.txt").write_text(why + "\n")
        return moved

    # ---- one subject
    def run_step(self, key, name, cmd, env) -> tuple[bool, float]:
        log = self.lr / "logs" / f"{key}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        with open(log, "a") as fh:
            fh.write(f"=== {now()} step {name}: {shlex.join(cmd)}\n")
            fh.flush()
            rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env,
                                cwd=str(self.cfg["readyneuro_new"])).returncode
            fh.write(f"=== {now()} step {name}: rc={rc}\n")
        return rc == 0, round(time.time() - t0, 1)

    def tail_error(self, key) -> str:
        try:
            lines = (self.lr / "logs" / f"{key}.log").read_text(errors="replace").splitlines()[-80:]
        except OSError:
            return ""
        keep = [l for l in lines if any(w in l for w in ("Error", "error", "failed", "RESULT", "Traceback"))]
        return " | ".join(keep[-5:])[-600:]

    def process(self, key: str, attempt: int) -> dict:
        cfg, rid = self.cfg, self.status["run_id"]
        st = self.state(key)
        st["attempts"].append({"n": attempt, "started": now(), "result": "running", "run_id": rid})
        self.save_state(key, st)
        self.delete_scratch(key)
        self.move_aside(key, f"left over before attempt {attempt}")
        benv = B.subject_env(cfg)
        benv.update({"EXT2_BUILD_RUN_ID": rid})
        venv_env = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
        venv_env.update({"EXT2_BUILD_RUN_ID": rid, "CUDA_VISIBLE_DEVICES": "", "OMP_NUM_THREADS": "1",
                         "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "PYTHONDONTWRITEBYTECODE": "1"})
        geo_env = dict(benv)
        cp = cfg["config_path"]
        steps = [("build", [cfg["rn_python"], str(ME), "build-one", "--config", cp, "--key", key, "--attempt", str(attempt)], benv),
                 ("shard", [cfg["venv_python"], str(ME), "qc-shard", "--config", cp, "--key", key], venv_env),
                 ("transforms", None, None),
                 ("geometry", [cfg["rn_python"], str(ME), "qc-geometry", "--config", cp, "--key", key], geo_env)]
        fault = (cfg.get("rehearsal_faults") or {}).get(key) if is_rehearsal(cfg) else None
        t_all, secs, failed_step, err = time.time(), {}, None, ""
        for name, cmd, env in steps:
            if name == "build" and fault and fault.get("when") == "pre" and attempt in fault.get("attempts", []):
                failed_step, err = name, "rehearsal fault injected before the build"
                break
            if name == "transforms":
                tdir = self.lr / "transforms" / key
                miss = [f for f in TRANSFORM_FILES if not (tdir / f).exists() or (tdir / f).stat().st_size == 0]
                if miss:
                    failed_step, err = name, f"missing or empty: {miss}"
                    break
                continue
            ok, secs[name] = self.run_step(key, name, cmd, env)
            if not ok:
                failed_step, err = name, self.tail_error(key)
                break
        a = st["attempts"][-1]
        a.update({"ended": now(), "seconds": round(time.time() - t_all, 1), "step_seconds": secs})
        if failed_step is None:
            tdir = self.lr / "transforms" / key
            brec = json.loads((self.lr / "build_records" / f"{key}.attempt{attempt}.json").read_text())
            qc = {"key": key, "attempt": attempt, "created": now(), "plan": "artifacts/ext2_processing_plan_v1.md",
                  "notes": "artifacts/ext2_processing_plan_notes_v1.md 3",
                  "shard": json.loads((self.lr / "qc" / f"{key}.shard.json").read_text()),
                  "geometry": json.loads((self.lr / "qc" / f"{key}.geometry.json").read_text()),
                  "transforms": {f.name: {"bytes": f.stat().st_size, "sha256": B.sha256_file(f)}
                                 for f in sorted(tdir.iterdir()) if f.is_file()},
                  "build": {k: brec.get(k) for k in ("seconds", "max_child_rss_gib", "child_cpu_seconds", "bytes", "runs",
                                                     "thread_device_env", "kernel_sha256", "registration_cfg", "space")}}
            g = qc["geometry"]
            in_shard = {ri.rsplit("_", 1)[-1] for ri in qc["shard"].get("run_keys", [])}
            for idx, rv in g.get("runs", {}).items():
                rv["in_shard"] = str(int(idx)) in in_shard
            qc["flags"] = {"E3_det_out_of_range": not (0.5 <= g["det_T1_to_template"] <= 2.0),
                           "E4_volume_mismatch": abs(g["volume_ratio_minus_1"]) > 0.05}
            write_json(self.lr / "qc" / f"{key}.json", qc)
            write_json(self.done_path(key), {"key": key, "attempt": attempt, "completed": now(), "run_id": rid,
                                             "shard": str(shard(cfg, key)), "shard_sha256": qc["shard"]["shard_sha256"],
                                             "qc": str(self.lr / "qc" / f"{key}.json")})
            a["result"] = "ok"
            a["scratch_deleted"] = self.delete_scratch(key)
        else:
            a.update({"result": "failed", "step": failed_step, "error": err[:600]})
            a["scratch_deleted"] = self.delete_scratch(key)
            a["moved_aside"] = self.move_aside(key, f"attempt {attempt} failed at {failed_step}")
        self.save_state(key, st)
        self.append_csv({"time": now(), "key": key, "attempt": attempt, "result": a["result"], "step": failed_step or "",
                         "seconds": a["seconds"], "error": err[:300]})
        return a

    def canary_compare(self, key) -> dict:
        ref = Path(self.cfg["canary_ref_dir"]) / f"{key}.tar"
        try:
            r = B.compare_k1(shard(self.cfg, key), ref, key) if ref.exists() else {"key": key, "bitwise": False,
                                                                                     "error": "pilot v2 shard missing"}
        except Exception as exc:  # noqa: BLE001 -- an unreadable shard is a mismatch
            r = {"key": key, "bitwise": False, "error": f"{type(exc).__name__}: {exc}"[:400]}
        r["file_sha256_equal"] = r.get("new_sha256") == r.get("existing_sha256")
        r["compared"] = now()
        st = self.state(key)
        st["canary"] = r
        self.save_state(key, st)
        return r

    # ---- the loop
    def stop_reason(self) -> str | None:
        if self.abort_reason:
            return self.abort_reason
        cs = self.canary_state()
        if cs["state"] == "failed":
            return f"canary: {json.dumps({k: cs[k] for k in ('mismatch', 'canary_E1')})}"
        c = self.counts()
        nfail = len(c["E1"]) + len(c["failed_pending_retry"])
        if nfail >= int(self.cfg["fail_limit"]):
            return f"failed subjects reached {nfail} (limit {self.cfg['fail_limit']}): {sorted(c['E1'] + c['failed_pending_retry'])}"
        fb = free_bytes(self.cfg)
        fake = self.cfg.get("rehearsal_fake_free") if is_rehearsal(self.cfg) else None
        if fake and self.n_done_this_launch >= int(fake["after_done"]):
            fb = int(fake["bytes"])
        if fb < int(self.cfg["abort_free_bytes"]):
            return f"/data1 free {fb / 1e9:.1f} GB < {int(self.cfg['abort_free_bytes']) / 1e9:.0f} GB"
        return None

    def order(self) -> list[str]:
        secs = B.ext1_seconds(self.cfg)
        can = sorted(self.canary, key=lambda k: (-secs.get(k, 0.0), k))
        rest = sorted((k for k in self.keys if k not in set(self.canary)), key=lambda k: (-secs.get(k, 0.0), k))
        return can + rest

    def run(self) -> int:
        for k in self.keys:                      # attempts left "running" by a crash or a kill: interrupted, not counted
            st = self.state(k)
            if st["attempts"] and st["attempts"][-1].get("result") == "running":
                st["attempts"][-1].update({"result": "interrupted", "noted": now()})
                self.save_state(k, st)
            if self.is_done(k):
                self.delete_scratch(k)
        for k in self.canary:                    # done before a crash but not yet compared
            if self.is_done(k) and self.state(k).get("canary") is None:
                self.canary_compare(k)
        queue = collections.deque()
        for k in self.order():
            if self.is_done(k):
                continue
            st = self.state(k)
            if self.n_failed_attempts(st) >= int(self.cfg["max_attempts"]):
                continue
            queue.append(k)
        self.log(f"run {self.status['run_id']}: {len(queue)} to build ({len(self.keys) - len(queue)} done or E1), "
                 f"{self.cfg['procs']} in parallel; first: {list(queue)[:10]}")
        self.save_status(status="running", this_launch_started=now())

        def worker():
            while True:
                with self.lock:
                    if self.abort_reason is None:
                        r = self.stop_reason()
                        if r and queue:
                            self.abort_reason = r
                            self.log(f"STOP condition: {r}; no new build is started")
                    if self.abort_reason is not None or not queue:
                        return
                    key = queue.popleft()
                    attempt = self.n_failed_attempts(self.state(key)) + 1
                    self.running[key] = attempt
                    self.save_status()
                self.log(f"{key}: attempt {attempt} start")
                try:
                    a = self.process(key, attempt)
                except Exception as exc:  # noqa: BLE001 -- the orchestrator itself failed for this subject
                    st = self.state(key)
                    if st["attempts"] and st["attempts"][-1].get("result") == "running":
                        st["attempts"][-1].update({"result": "failed", "step": "orchestrator", "ended": now(),
                                                   "error": f"{type(exc).__name__}: {exc}"[:600]})
                        self.save_state(key, st)
                    a = {"result": "failed", "step": "orchestrator", "error": f"{type(exc).__name__}: {exc}"}
                can = None
                if a["result"] == "ok" and key in self.canary:
                    can = self.canary_compare(key)
                with self.lock:
                    self.running.pop(key, None)
                    if a["result"] == "ok":
                        self.n_done_this_launch += 1
                    elif attempt < int(self.cfg["max_attempts"]):
                        queue.appendleft(key)                     # the one retry, next
                    msg = f"{key}: attempt {attempt} {a['result']}" + (f" at {a.get('step')}: {a.get('error', '')[:200]}"
                                                                       if a["result"] != "ok" else "")
                    if can is not None:
                        msg += f"; canary bitwise={can['bitwise']}"
                        if not can["bitwise"] and self.abort_reason is None:
                            self.abort_reason = f"canary mismatch: {key} is not bitwise equal to its pilot v2 affine shard"
                            self.log(f"STOP condition: {self.abort_reason}; no new build is started")
                    self.log(msg)
                    self.save_status()

        threads = [threading.Thread(target=worker, name=f"w{i}") for i in range(int(self.cfg["procs"]))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        c, cs = self.counts(), self.canary_state()
        if cs["state"] == "passed" and not (self.root / "canary.json").exists():
            write_json(self.root / "canary.json", {"created": now(), "result": "all bitwise",
                                                   "subjects": {k: self.state(k)["canary"] for k in self.canary}})
        reason = self.abort_reason or (self.stop_reason() if (len(c["E1"]) + c["done"]) < len(self.keys) else None)
        if reason is None and cs["state"] == "failed":
            reason = f"canary: {cs}"
        if reason is not None or (len(c["E1"]) + c["done"]) < len(self.keys):
            reason = reason or "the queue ended before every subject was done or E1"
            ab = {"aborted": now(), "run_id": self.status["run_id"], "reason": reason, "done": c["done"],
                  "failed_E1": c["E1"], "failed_pending_retry": c["failed_pending_retry"], "canary": cs,
                  "free_gb": round(free_bytes(self.cfg) / 1e9, 1)}
            write_json(self.root / "BUILD_ABORTED.json", ab)
            self.save_status(status="aborted", reason=reason)
            self.log(f"ABORTED: {reason}")
            return 2
        flags = {"E3_det_out_of_range": [], "E4_volume_mismatch": []}
        for k in self.keys:
            if self.is_done(k):
                q = json.loads((self.lr / "qc" / f"{k}.json").read_text())
                for f in flags:
                    if q["flags"][f]:
                        flags[f].append(k)
        comp = {"completed": now(), "run_id": self.status["run_id"], "n_cohort": len(self.keys), "done": c["done"],
                "failed_E1": len(c["E1"]),
                "failed_list": [{"key": k, "attempts": [{x: a.get(x) for x in ("n", "result", "step", "error")}
                                                         for a in self.state(k)["attempts"]]} for k in c["E1"]],
                "canary": cs, "qc_flags": flags,
                "note": "E2 and E5 are counted at the select stage (notes 4); E3 / E4 here are QC flags of done subjects"}
        write_json(self.root / "BUILD_COMPLETE.json", comp)
        self.save_status(status="complete", completed=comp["completed"])
        self.log(f"COMPLETE: {c['done']} done, {len(c['E1'])} E1 -> {self.root / 'BUILD_COMPLETE.json'}")
        return 0


def cmd_run(argv) -> int:
    cfg = load_cfg_arg(argv)
    check_cfg(cfg)
    require_parent(cfg)
    return Build(cfg).run()


# ============================================================================= the scope wrapper (inside the scope)
def cgroup_dir() -> Path | None:
    try:
        line = next(l for l in Path("/proc/self/cgroup").read_text().splitlines() if l.startswith("0::"))
        return Path("/sys/fs/cgroup") / line.split("::", 1)[1].lstrip("/")
    except (OSError, StopIteration):
        return None


def cmd_scoped(argv) -> int:
    """_scoped --config C --record R -- <command...>: run the command and record the scope's memory afterwards."""
    cfg = load_cfg_arg(argv)
    require_parent(cfg)
    rec_path = Path(arg(argv, "--record"))
    cmd = argv[argv.index("--") + 1:]
    t0 = time.time()
    rc = subprocess.run(cmd).returncode
    cg = cgroup_dir()
    rec = {"command": cmd, "return_code": rc, "seconds": round(time.time() - t0, 1), "ended": now(), "cgroup": str(cg)}
    if cg is not None:
        for name in ("memory.peak", "memory.max", "memory.swap.max"):
            try:
                rec[name] = (cg / name).read_text().strip()
            except OSError:
                rec[name] = None
        try:
            rec["memory.events"] = {l.split()[0]: int(l.split()[1]) for l in (cg / "memory.events").read_text().splitlines()}
        except OSError:
            rec["memory.events"] = None
    write_json(rec_path, rec)
    return rc


# ============================================================================= start checks, plan, launch
def git_tags() -> set[str]:
    return set(subprocess.run(["git", "-C", str(REPO), "tag", "-l"], capture_output=True, text=True).stdout.split())


def build_env_matches_ext1(cfg) -> tuple[bool, str]:
    """The per-build environment against ext1's (scripts/ext1_acquisition_v1.subject_env, imported, not run)."""
    sys.path.insert(0, str(REPO / "scripts"))
    import ext1_acquisition_v1 as acq
    ours, theirs = B.subject_env(cfg), acq.subject_env()
    diff = {k: (ours.get(k), theirs.get(k)) for k in B.ENV_KEYS_COMPARED_WITH_EXT1 if ours.get(k) != theirs.get(k)}
    return not diff, (json.dumps(diff) if diff else "equal: " + ",".join(B.ENV_KEYS_COMPARED_WITH_EXT1))


def required_free(cfg, ks) -> tuple[int, str]:
    """700 GB at the first launch (instruction E4). On a resume, the shards already written count: 700 GB times the
    share of subjects not yet done (at least the 100 GB stop threshold)."""
    done_dir = lroot(cfg) / "done"
    n_done = sum(1 for k in ks if (done_dir / f"{k}.json").exists()) if done_dir.exists() else 0
    if n_done == 0 or not ks:
        return int(cfg["start_min_free_bytes"]), "first launch"
    need = max(int(cfg["start_min_free_bytes"] * (len(ks) - n_done) / len(ks)), int(cfg["abort_free_bytes"]))
    return need, f"resume: {len(ks) - n_done} of {len(ks)} not done"


def read_only_checks(cfg) -> list[tuple[str, bool, str]]:
    out = []
    tags = git_tags()
    for t in cfg["required_tags"]:
        out.append((f"tag {t}", t in tags, ""))
    head = subprocess.run(["git", "-C", cfg["readyneuro_new"], "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    out.append(("changed builder at the tagged commit", head == cfg["expected_builder_commit"], head))
    for which, root in (("new", cfg["readyneuro_new"]), ("orig", cfg["readyneuro_orig"])):
        p = Path(root) / "preprocess" / "openneuro.py"
        s = B.sha256_file(p) if p.exists() else ""
        out.append((f"kernel sha256 ({which})", s == cfg["expected_kernel_sha256"][which], s[:12]))
    cf = Path(cfg["subjects_file"])
    s = B.sha256_file(cf) if cf.exists() else ""
    out.append(("cohort list sha256 == recorded", s == cfg["cohort_sha256"], s[:12]))
    ks = keys_of(cfg) if cf.exists() else []
    out.append((f"cohort has {cfg['n_cohort']} unique subjects", len(ks) == len(set(ks)) == int(cfg["n_cohort"]), str(len(ks))))
    miss = [k for k in ks if not (Path(cfg["raw_root"]) / "openneuro.org" / k.split("__")[0] / f"sub-{k.split('__', 1)[1]}").is_dir()]
    out.append((f"raw of the {len(ks)} present", not miss, ",".join(miss[:10])))
    miss = [k for k in ks if not (Path(cfg["ext1_shards"]) / f"{k}.tar.done").exists()]
    out.append((f"ext1 shards of the {len(ks)} present (schema reference)", not miss, ",".join(miss[:10])))
    can = canary_keys(cfg)
    out.append((f"canary: {len(can)} subjects, all in the cohort", len(can) == (9 if not is_rehearsal(cfg) else len(can)) and set(can) <= set(ks), ",".join(can)))
    miss = [k for k in can if not (Path(cfg["canary_ref_dir"]) / f"{k}.tar").exists()
            or not (Path(cfg["canary_ref_dir"]) / f"{k}.tar.done").exists()]
    out.append(("pilot v2 affine shards of the canary present", not miss, ",".join(miss)))
    free = free_bytes(cfg)
    need, note = required_free(cfg, ks)
    out.append((f"/data1 free >= {need / 1e9:.0f} GB ({note})", free >= need, f"{free / 1e9:.0f} GB"))
    for p in (cfg["rn_python"], cfg["venv_python"]):
        out.append((f"python {p}", Path(p).exists(), ""))
    r = subprocess.run(["systemctl", "--user", "list-units", "--type=scope", "--state=running", "--plain", "--no-legend",
                        "ext2-build-affine-*"], capture_output=True, text=True)
    busy = [l.split()[0] for l in r.stdout.splitlines() if l.strip()]
    out.append(("no ext2-build-affine scope running", not busy, ",".join(busy)))
    same, detail = build_env_matches_ext1(cfg)
    out.append(("build env (threads, device, tools) == ext1 subject_env()", same, detail))
    root = Path(cfg["root"])
    out.append(("no BUILD_ABORTED.json (rename it to resume after a stop)", not (root / "BUILD_ABORTED.json").exists(), ""))
    return out


def print_plan(cfg, checks) -> None:
    print(__doc__)
    ks = keys_of(cfg) if Path(cfg["subjects_file"]).exists() else []
    b = Build.__new__(Build)
    b.cfg, b.keys, b.canary = cfg, ks, canary_keys(cfg)
    order = Build.order(b) if ks else []
    root = Path(cfg["root"])
    print(f"root: {root}\ncohort: {cfg['subjects_file']} ({len(ks)} subjects)\ncanary (first in the queue): {b.canary}")
    print(f"queue head: {order[:12]}\nqueue tail: {order[-3:]}")
    print(f"scope: MemoryMax={cfg['memory_max_gib']}G, MemorySwapMax=0; {cfg['procs']} subjects in parallel")
    print(f"stops: canary mismatch, free < {cfg['abort_free_bytes'] / 1e9:.0f} GB, {cfg['fail_limit']} failed subjects")
    if (root / "BUILD_STATUS.json").exists():
        st = json.loads((root / "BUILD_STATUS.json").read_text())
        print(f"existing status: {json.dumps({k: st.get(k) for k in ('status', 'done', 'failed', 'remaining', 'canary')})}")
    print("\nstart checks (read-only now; repeated at the start):")
    for name, ok, detail in checks:
        print(f"  [{'ok' if ok else 'NO'}] {name} {detail}")
    print(f"\nnot started: the user adds {GUARD}. Nothing was written.")


def start(cfg: dict, checks: list, use_scope: bool = True) -> int:
    """After the guard and the start checks: scope probe, lock, config, status, then the build in one scope."""
    check_cfg(cfg)
    root = Path(cfg["root"])
    if (root / "BUILD_COMPLETE.json").exists():
        print(f"[ext2-build] already complete: {root / 'BUILD_COMPLETE.json'}", flush=True)
        return 0
    if (root / "BUILD_ABORTED.json").exists():
        print(f"[ext2-build] refusing: {root / 'BUILD_ABORTED.json'} exists (the build stopped; see its reason). "
              "Rename it to resume after the cause is dealt with.", flush=True)
        return 2
    probe = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "-p", "MemoryMax=256M", "-p", "MemorySwapMax=0",
                            "/bin/true"], capture_output=True, text=True)
    if probe.returncode != 0:
        print(f"[ext2-build] refusing to start: a memory-limited user scope cannot be created: {probe.stderr[:300]}", flush=True)
        return 2
    root.mkdir(parents=True, exist_ok=True)
    lock = open(root / "build.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("[ext2-build] refusing: another build process holds the lock", flush=True)
        return 2
    Path(cfg["config_path"]).write_text(json.dumps(cfg, indent=1))
    sp = root / "BUILD_STATUS.json"
    st = json.loads(sp.read_text()) if sp.exists() else {"started": now()}
    rid = uuid.uuid4().hex
    st.update({"run_id": rid, "status": "starting", "this_launch_started": now()})
    st.setdefault("launches", []).append({"started": now(), "run_id": rid, "pid": os.getpid()})
    st["launches"] = st["launches"][-5:]
    write_json(sp, st)
    (root / "logs").mkdir(parents=True, exist_ok=True)
    with open(root / "logs" / "start_checks.jsonl", "a") as f:
        f.write(json.dumps({"time": now(), "run_id": rid, "checks": [list(c) for c in checks]}) + "\n")
    unit = f"ext2-build-affine-{stamp()}"
    rec = root / "scopes" / f"{unit}.json"
    inner = [cfg["venv_python"], str(ME), "_scoped", "--config", cfg["config_path"], "--record", str(rec), "--",
             cfg["venv_python"], str(ME), "_run", "--config", cfg["config_path"]]
    full = (["systemd-run", "--user", "--scope", "--quiet", f"--unit={unit}", "-p", f"MemoryMax={cfg['memory_max_gib']}G",
             "-p", "MemorySwapMax=0", "--description=ext2-build-affine-v1"] if use_scope else []) + inner
    env = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
    env.update({"EXT2_BUILD_RUN_ID": rid, "PYTHONDONTWRITEBYTECODE": "1", "CUDA_VISIBLE_DEVICES": ""})
    st["scope_unit"], st["scope_record"] = unit, str(rec)
    write_json(sp, st)
    print(f"[ext2-build] start: run {rid}; scope {unit} (MemoryMax {cfg['memory_max_gib']} GiB, no swap); root {root}", flush=True)
    rc = subprocess.run(full, env=env, cwd=str(REPO)).returncode
    r = json.loads(rec.read_text()) if rec.exists() else {"return_code": rc, "note": "no scope record (killed?)"}
    if (root / "BUILD_COMPLETE.json").exists():
        print(f"[ext2-build] COMPLETE -> {root / 'BUILD_COMPLETE.json'}", flush=True)
        return 0
    if not (root / "BUILD_ABORTED.json").exists():
        reason = (f"the build scope ended without BUILD_COMPLETE.json (rc={rc}, inner rc={r.get('return_code')}, "
                  f"memory.events={r.get('memory.events')}, peak={r.get('memory.peak')})")
        write_json(root / "BUILD_ABORTED.json", {"aborted": now(), "run_id": rid, "reason": reason, "scope_record": r})
        st = json.loads(sp.read_text())
        st.update({"status": "aborted", "reason": reason})
        write_json(sp, st)
    print(f"[ext2-build] STOPPED -> {root / 'BUILD_ABORTED.json'}", flush=True)
    return 2


def main_launch(argv) -> int:
    cfg = default_cfg()
    checks = read_only_checks(cfg)
    if GUARD not in argv:
        print_plan(cfg, checks)
        return 0
    bad = [(n, d) for n, ok, d in checks if not ok]
    if bad:
        print(f"[ext2-build] refusing to start: {bad}", flush=True)
        return 2
    return start(cfg, checks)


def cmd_rehearsal_start(argv) -> int:
    """Rehearsal only (synthetic data): start() with a rehearsal configuration whose root is under the scratch."""
    cfg = load_cfg_arg(argv)
    if not is_rehearsal(cfg):
        sys.exit("refusing: not a rehearsal configuration")
    return start(cfg, read_only_checks(cfg))


def cmd_dry_run(argv) -> int:
    """ReadyNeuro venv. The work items of every subject (as the build makes them) and the queue order; writes nothing."""
    cfg = load_cfg_arg(argv) if "--config" in argv else default_cfg()
    li = B.level_info(cfg, LEVEL)
    ks = keys_of(cfg)
    b = Build.__new__(Build)
    b.cfg, b.keys, b.canary = cfg, ks, canary_keys(cfg)
    order = Build.order(b)
    items, none = {}, []
    for k in ks:
        ds, label = k.split("__", 1)
        it = B.build_item(Path(li["builder"]), ds, f"sub-{label}", Path(cfg["raw_root"]), li["space"])
        if it is None:
            none.append(k)
            continue
        items[k] = {"n_runs": len(it["sources"]["runs"]), "meta": it["sources"]["meta"],
                    "deliverables": it["deliverables"], "key_equal": it["key"] == k}
    bc = B.builder_cfg(cfg, LEVEL, ks[0])
    out = {"n_cohort": len(ks), "n_items": len(items), "not_buildable": none,
           "all_keys_equal": all(v["key_equal"] for v in items.values()),
           "meta_keys": sorted({x for v in items.values() for x in v["meta"]}),
           "spaces": sorted({d["space"] for v in items.values() for d in v["deliverables"]}),
           "runs_per_subject": dict(collections.Counter(v["n_runs"] for v in items.values())),
           "total_runs": sum(v["n_runs"] for v in items.values()),
           "canary": b.canary, "queue_head": order[:12], "canary_first": set(order[:len(b.canary)]) == set(b.canary),
           "queue_len": len(order), "queue_unique": len(set(order)) == len(order) == len(ks),
           "builder_cfg_example": {k: bc[k] for k in ("results_dir", "scratch", "pretrain_root", "workers", "spaces")} | li["extra"],
           "build_one_command": f"{cfg['rn_python']} {ME} build-one --config {cfg['config_path']} --key <key> --attempt <n>",
           "subject_env_keys_compared": {k: B.subject_env(cfg).get(k) for k in B.THREAD_DEVICE_KEYS}}
    print(json.dumps(out, indent=1))
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    sub = {"build-one": cmd_build_one, "qc-shard": cmd_qc_shard, "qc-geometry": cmd_qc_geometry, "_run": cmd_run,
           "_scoped": cmd_scoped, "_rehearsal_start": cmd_rehearsal_start, "dry-run": cmd_dry_run}
    if argv and argv[0] in sub:
        return sub[argv[0]](argv[1:])
    return main_launch(argv)


if __name__ == "__main__":
    raise SystemExit(main())
