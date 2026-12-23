#!/usr/bin/env python
"""EXT2 ds007857 chain v1: after the main chain, build ds007857 (R and A), select, extract, features, analysis plan 5.

Instruction: artifacts/CC_instruction_ext2_ds007857_chain_v1.md (J7). Plan: artifacts/ext2_analysis_plan_v3.md 5 (+ annex,
+ amendment 1); processing plan artifacts/ext2_processing_plan_v1.md (builder, environment, parallelism, memory).
Run plan: artifacts/ext2_ds007857_chain_run_plan_v1.md. Reused unchanged: scripts/ext2_build_affine_v1.py (per-subject
build-one and geometry QC, loaded once per level), scripts/ext2_pilot_build_v2.py (builder helpers), scripts/ext2_chain_v1.py
(scope wrapper pattern, selection comparison, frozen extraction calls, verification), scripts/ext2_features_v1.py (frozen
features), scripts/ext2_analysis_v1.py analyze_ds007857 (frozen analysis), scripts/ext1_analysis_v4.py (frozen selection,
features). This file adds only the orchestration and the ds paths.

The user starts it (instruction 6.2), after the fetch (scripts/ext2_ds007857_fetch_v2.py) wrote FETCH_VERIFIED.json:
  tmux new-session -d -s ext2_ds007857_chain_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_ds007857_chain_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_ds007857_chain_v1_console.log"
Without the guard flag it prints the plan and the read-only start checks and exits; it writes nothing.

Stages (all but wait_main in their own memory-limited user scope; systemd-run --user --scope -p MemoryMax -p MemorySwapMax=0):
  wait_main    every 5 min: chain_v1/CHAIN_COMPLETE.json -> go on; chain_v1/CHAIN_STOPPED.json -> stop with its reason
  build        every fetched subject, R (rigid_regress) and A (affine), 8 jobs in parallel, ext1's per-build environment,
               MemoryMax 180 GiB (processing plan v1); scratch deleted per subject; transforms and QC records kept.
               Stops (no new build, running ones finish): 4 or more of the first 8 finished subjects of a level with E1
               (A: E1, E3 or E4); E1 subjects (either level) reach 60; /data1 free < 100 GB               (no label)
  build_check  E1 per level, E3 / E4 for A                                                                 (no label)
  select       ext1's frozen selection on the R and on the A shards; E2 (A, selected-run coverage < 0.60), E5 per
               level; R vs A time selection; eligible = not E1-E5 at either level                         (no label)
  extract      the eligible subjects, R and A, 24 models each (13 + 5 random-init + 6 HCPYA), 2 GPUs (2 parts) (no label)
  verify       counts, shapes, NaN / Inf of every embedding file                                           (no label)
  features     frozen ext2_features_v1 (A: D2, Q1, GEO, DENSE, SCALE; R: DENSE) + R D2 / Q1 / GEO through ext1's frozen
               compute_features (as ext1's saved R arrays were made)                                       (no label)
  analyze      frozen ext2_analysis_v1.analyze_ds007857 (b31-probe venv)                                (READS LABELS)
               needs the main results file (chain_v1/analysis/ext2_results_v1.json); "評価できない" (F < 30 or M < 30)
               is the frozen function's own outcome: recorded, then the chain completes
Records under /data1/test/readyneuro/ext2/ds007857/chain_v1/: DS007857_STATUS.json (short), DS007857_COMPLETE.json,
DS007857_STOPPED.json (the chain refuses to start while it exists). The same command resumes: finished stages and
subjects are skipped, interrupted builds are retried, finished models are skipped by the frozen extraction.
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
import signal  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
ME = REPO / "scripts" / "ext2_ds007857_chain_v1.py"
BUILD_AFFINE = REPO / "scripts" / "ext2_build_affine_v1.py"
sys.path.insert(0, str(REPO / "scripts"))
import ext2_chain_v1 as C  # noqa: E402  (stdlib-only at import; functions reused unchanged)

GUARD = "--i-am-the-user-starting-a-long-job"
DS = "ds007857"
SCRATCH_PARENT = "/data1/test/readyneuro/ext2/scratch/"
STAGES = ["wait_main", "build", "build_check", "select", "extract", "verify", "features", "analyze"]
LEVEL_DIR = {"R": "rigid_regress", "A": "affine"}
SPACE = {"R": "native", "A": C.AFFINE_SPACE}
TRANSFORM_FILES = ("t1_to_mni.lta", "t1_to_mni.mat", "mni_to_t1_ras.txt")
LABEL_KEYS = ("age", "sex")
RESULTS_NAME, STOPPED_NAME = "ext2_ds007857_results_v1.json", "ds007857_stopped.json"
OWN_FILES = ["scripts/ext2_ds007857_chain_v1.py", "scripts/ext2_build_affine_v1.py", "scripts/ext2_pilot_build_v2.py"]


def default_cfg() -> dict:
    ds = Path("/data1/test/readyneuro/ext2/ds007857")
    root = ds / "chain_v1"
    main = Path("/data1/test/readyneuro/ext2/chain_v1")
    mc = C.default_cfg()
    rn = "/data1/test/readyneuro/tools/ext1"
    return {
        "root": str(root), "config_path": str(root / "ds_chain_config.json"), "rehearsal": False,
        "raw_root": str(ds / "raw"), "fetch_verified": str(ds / "raw" / "FETCH_VERIFIED.json"),
        "participants_tsv": str(ds / "raw" / "openneuro.org" / DS / "participants.tsv"),
        "participants_json": str(ds / "raw" / "openneuro.org" / DS / "participants.json"),
        "build_roots": {"R": str(ds / "build_rigid"), "A": str(ds / "build_affine")},
        # the main chain (read: its status files; at analyze: its outputs as the training side, paths only)
        "main_root": str(main), "main_results": str(main / "analysis" / "ext2_results_v1.json"),
        "paired_keys": str(main / "analysis" / "paired_cohort_keys.txt"),
        "train_sel_A": str(main / "select_A"), "train_feat_A": str(main / "features" / "A"),
        "train_dense_R": str(main / "features" / "R"), "train_dense_A": str(main / "features" / "A"),
        "train_emb_A": str(main / "embeddings" / "A"),
        "ext1_sel": mc["ext1_sel"], "ext1_feat": mc["ext1_feat"], "ext1_emb": mc["ext1_emb"], "labels_csv": mc["labels_csv"],
        # the build (processing plan v1: builder tag ext2-builder-patch-v1, ext1's per-build environment, 8 x 1 thread)
        "build": {"readyneuro_new": "/data1/test/readyneuro/sources/ReadyNeuro_ext2_v1",
                  "readyneuro_orig": "/data1/test/readyneuro/sources/ReadyNeuro",
                  "rn_python": f"{rn}/readyneuro_venv/bin/python", "venv_python": str(REPO / ".venv" / "bin" / "python"),
                  "tools_bin": f"{rn}/bin", "templateflow": f"{rn}/templateflow", "fs_license": f"{rn}/freesurfer_license.txt",
                  "expected_builder_commit": "30808f39c433790f678a596236b33842b9c1fbf5",
                  "expected_kernel_sha256": {"new": "efbb9a325f16472067ff54af524b37d9a5bdff0e6f93d86aa578ff7732565355",
                                             "orig": "fe16ba0f33ea93cf6ebff29fd80896f74ce2dd45426da812852eb77e2b87cacc"},
                  "max_attempts": 2},
        "procs": 8,
        "qc_ref_shards": {"R": "/data1/test/readyneuro/ext1/build/shards/train/native/ds004665__1031.tar",
                          "A": f"/data1/test/readyneuro/ext2/pilot_v2/affine/shards/train/{C.AFFINE_SPACE}/ds004665__1031.tar"},
        "affine_bold_shape": [97, 115, 97],
        "first_n": 8, "first_hits": 4, "e1_limit": 60, "abort_free_bytes": 100 * 10**9, "need_free_bytes": 250 * 10**9,
        "device": "cuda", "gpus": [0, 1], "cpu_threads": 8, "wait_seconds": 300, "poll_seconds": 30,
        "limits_gib": {"build": 180, "build_check": 8, "select": 24, "extract": 100, "verify": 24, "features": 32, "analyze": 96},
        "required_tags": ["ext2-analysis-plan-v3", "ext2-analysis-plan-v3-amend1", "ext2-analysis-code-freeze-v1",
                          "ext2-ds007857-chain-v1"],
        "freeze_tag": "ext2-analysis-code-freeze-v1", "code_tag": "ext2-ds007857-chain-v1",
        "ckpts": mc["ckpts"], "random_seeds": mc["random_seeds"], "hcpya": mc["hcpya"],
        "weights_sha256": mc["weights_sha256"], "hcpya_registry": mc["hcpya_registry"],
        "hf_cache_main": mc["hf_cache_main"], "hf_cache_hcpya": mc["hf_cache_hcpya"],
        "venv_python": str(REPO / ".venv" / "bin" / "python"), "probe_python": mc["probe_python"],
    }


# ============================================================================= small helpers
def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%dT%H%M%S%f")[:-3]


def load_cfg_arg(argv) -> dict:
    return json.loads(Path(argv[argv.index("--config") + 1]).read_text())


def arg(argv, flag, default=None):
    return argv[argv.index(flag) + 1] if flag in argv else default


def rehearsal(cfg) -> bool:
    """Rehearsal hooks (fake build / extraction, CPU) are honoured only when every output root is under the scratch."""
    roots = [cfg["root"], *cfg["build_roots"].values()]
    return bool(cfg.get("rehearsal")) and all(str(Path(r).resolve()).startswith(SCRATCH_PARENT) for r in roots)


def check_cfg(cfg) -> None:
    if any(k.startswith("rehearsal_") or k == "fake_extract" for k in cfg) and not rehearsal(cfg):
        sys.exit("refusing: rehearsal hooks in a configuration whose roots are not under the rehearsal scratch")


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".tmp{os.getpid()}_{threading.get_ident()}")
    tmp.write_text(json.dumps(obj, indent=1, default=str))
    tmp.replace(p)


def jl(p: Path):
    return json.loads(Path(p).read_text()) if Path(p).exists() else None


def status_path(cfg) -> Path:
    return Path(cfg["root"]) / "DS007857_STATUS.json"


def require_parent(cfg) -> None:
    st = status_path(cfg)
    rid = os.environ.get("EXT2_DS_CHAIN_RUN_ID", "")
    if not rid or not st.exists() or json.loads(st.read_text()).get("run_id") != rid:
        sys.exit("refusing: started outside the ds007857 chain (EXT2_DS_CHAIN_RUN_ID does not match DS007857_STATUS.json)")


PROGRESS_KEYS = ("build_progress", "extract_progress")


class status_lock:
    """An exclusive flock beside DS007857_STATUS.json for its read-modify-writes (stages and parts write progress)."""

    def __init__(self, cfg):
        self.p = Path(cfg["root"]) / ".status.lock"

    def __enter__(self):
        self.p.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(self.p, "a")
        fcntl.flock(self.f, fcntl.LOCK_EX)
        return self

    def __exit__(self, *exc):
        fcntl.flock(self.f, fcntl.LOCK_UN)
        self.f.close()


def update_status(cfg, **kw) -> None:
    """Read-modify-write of the short status (the parent waits on the stage while a stage writes its progress)."""
    sp = status_path(cfg)
    with status_lock(cfg):
        st = jl(sp) or {}
        for k, v in kw.items():
            if isinstance(v, dict) and isinstance(st.get(k), dict) and k == "extract_progress":
                st[k] = {**st[k], **v}
            else:
                st[k] = v
        st["updated"] = now()
        write_json(sp, st)


def results_path(cfg) -> Path:
    return Path(cfg["root"]) / "analysis" / RESULTS_NAME


def load_build_module(level: str):
    """scripts/ext2_build_affine_v1.py, loaded unchanged, with its module constant LEVEL set to this level: its
    build-one and geometry QC then use the level's builder configuration, roots and shard paths (pilot v2 helpers)."""
    spec = importlib.util.spec_from_file_location(f"ext2_build_affine_v1_{level}", BUILD_AFFINE)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    m.LEVEL = LEVEL_DIR[level]
    return m


def level_cfg(cfg, lv: str) -> dict:
    """The configuration the production build functions read, for one level (its own root)."""
    r = Path(cfg["build_roots"][lv])
    out = {**cfg["build"], "root": str(r), "config_path": str(r / "build_config.json"), "raw_root": cfg["raw_root"],
           "subjects_file": str(Path(cfg["root"]) / "subjects.txt"), "procs": cfg["procs"],
           "affine_bold_shape": list(cfg["affine_bold_shape"])}
    if rehearsal(cfg):
        out["rehearsal"] = True
        out.update({k: v for k, v in cfg.items() if k.startswith("rehearsal_")})
    return out


def lroot(cfg, lv) -> Path:
    return Path(cfg["build_roots"][lv]) / LEVEL_DIR[lv]


def shard_dir(cfg, lv) -> Path:
    return lroot(cfg, lv) / "shards" / "train" / SPACE[lv]


def shard_file(cfg, lv, key) -> Path:
    return shard_dir(cfg, lv) / f"{key}.tar"


# ============================================================================= subjects (from the verified fetch)
def fetched_subjects(cfg) -> list[dict]:
    """Every subject of the verified fetch manifest, with its BOLD bytes (queue order: largest first). No label."""
    fv = jl(Path(cfg["fetch_verified"]))
    rows = list(csv.DictReader(open(fv["manifest"])))
    subs = collections.OrderedDict()
    for r in rows:
        if r["subject"] and r["role"] in ("t1w", "bold"):
            d = subs.setdefault(r["subject"], {"key": f"{DS}__{r['subject'].removeprefix('sub-')}", "bold_bytes": 0})
            if r["role"] == "bold":
                d["bold_bytes"] += int(r["bytes"])
    return sorted(subs.values(), key=lambda d: (-d["bold_bytes"], d["key"]))


def keys_file(cfg) -> Path:
    return Path(cfg["root"]) / "subjects.txt"


def keys(cfg) -> list[str]:
    return [k for k in keys_file(cfg).read_text().split() if k]


# ============================================================================= per-subject steps (subprocesses)
def cmd_build_one(argv) -> int:
    """ReadyNeuro venv. The production build-one (ext2_build_affine_v1.cmd_build_one, unchanged) for this level."""
    lv = arg(argv, "--level")
    lcfg = load_cfg_arg(argv)
    if lcfg.get("rehearsal") and lcfg.get("rehearsal_fake_build"):
        return fake_build_one(lcfg, lv, arg(argv, "--key"), int(arg(argv, "--attempt")))
    BA = load_build_module(lv)
    rest = [a for a in argv if a not in ("--level", lv)]
    return BA.cmd_build_one(rest)


def cmd_qc_geometry(argv) -> int:
    """ReadyNeuro venv. A only: the production geometry QC (ext2_build_affine_v1.cmd_qc_geometry, unchanged)."""
    lcfg = load_cfg_arg(argv)
    if lcfg.get("rehearsal") and lcfg.get("rehearsal_fake_build"):
        return fake_geometry(lcfg, arg(argv, "--key"))
    BA = load_build_module("A")
    return BA.cmd_qc_geometry([a for a in argv if a not in ("--level", "A")])


def cmd_qc_shard(argv) -> int:
    """.venv (fmrifm). As ext2_build_affine_v1.cmd_qc_shard (schema, space, patch count, run keys, no label key), with a
    fixed reference shard for the member suffixes (ds007857 has no ext1 shard of the same key; the suffix sets are the
    same for every subject: 25 ext1 shards and the 9 pilot affine shards checked, 2026-12-09). The reference's JSON is not
    read. A: bold_shape must be the template grid."""
    lcfg = load_cfg_arg(argv)
    lv, key = arg(argv, "--level"), arg(argv, "--key")
    ref = Path(arg(argv, "--ref"))
    import tarfile
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import ShardReader, build_sampler
    p = Path(lcfg["root"]) / LEVEL_DIR[lv] / "shards" / "train" / SPACE[lv] / f"{key}.tar"
    r = {"key": key, "level": lv, "created": now(), "shard": str(p), "done": Path(str(p) + ".done").exists(), "reference": str(ref)}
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
                  "bold_shape": meta.get("bold_shape"), "label_keys_present": [k for k in LABEL_KEYS if k in meta]})

        def suffixes(tp):
            with tarfile.open(tp) as t:
                names = t.getnames()
            k = Path(tp).name[:-4]
            return (sorted({x[len(k) + 1:] for x in names if x.startswith(k + ".")}),
                    sorted({x.split(".", 1)[1] for x in names if x.startswith(k + "__")}))
        ba, ra = suffixes(p)
        bb, rb = suffixes(ref)
        r.update({"bundle_member_suffixes_equal_reference": ba == bb, "run_member_suffixes_equal_reference": ra == rb,
                  "shard_bytes": p.stat().st_size, "shard_sha256": C.sha256_file(p)})
        shape_ok = lv == "R" or r["bold_shape"] == list(lcfg["affine_bold_shape"])
        r["ok"] = bool(r["done"] and r["first_is_bundle"] and r["schema_version"] == 3 and r["space"] == SPACE[lv] and shape_ok
                       and ba == bb and ra == rb and not r["label_keys_present"] and r.get("n_patches") is not None and run_keys)
    except Exception as exc:  # noqa: BLE001 -- recorded as a failed step
        r.update({"ok": False, "error": f"{type(exc).__name__}: {exc}"[:500]})
    write_json(Path(lcfg["root"]) / LEVEL_DIR[lv] / "qc" / f"{key}.shard.json", r)
    print("RESULT " + json.dumps({"ok": r["ok"]}), flush=True)
    return 0 if r["ok"] else 1


# ---- rehearsal stand-ins (honoured only when the level root is under the scratch; see level_cfg / rehearsal)
def _rehearsal_guard(lcfg) -> None:
    if not str(Path(lcfg["root"]).resolve()).startswith(SCRATCH_PARENT):
        sys.exit("refusing: fake build outside the rehearsal scratch")


def _fault(lcfg, lv, key):
    f = (lcfg.get("rehearsal_ds_faults") or {}).get(key)
    return f if f and f.get("level") in (lv, "both") else None


def fake_build_one(lcfg, lv, key, attempt) -> int:
    """REHEARSAL ONLY: what the builder leaves for one subject (shard, transforms, results manifest, held scratch,
    build record) from synthetic parameters; faults: fail (attempts), E3 (det), E4 (volume, in the geometry)."""
    _rehearsal_guard(lcfg)
    import numpy as np
    sys.path.insert(0, str(REPO / "research_tests"))
    import ext2_synthetic_world_v1 as W
    lr = Path(lcfg["root"]) / LEVEL_DIR[lv]
    time.sleep(float(lcfg.get("rehearsal_build_sleep", 0)))
    f = _fault(lcfg, lv, key)
    rec_path = lr / "build_records" / f"{key}.attempt{attempt}.json"
    if f and f["kind"] == "fail" and attempt in f.get("attempts", [1, 2]):
        write_json(rec_path, {"level": LEVEL_DIR[lv], "key": key, "attempt": attempt, "status": "failed (rehearsal fault)"})
        print("RESULT " + json.dumps({"status": "failed (rehearsal fault)"}), flush=True)
        return 1
    p = (lcfg.get("rehearsal_subject_params") or {}).get(key, {"size": 1.0, "level": 100.0, "shift": [0, 0, 0], "seed": 1})
    tar = lr / "shards" / "train" / SPACE[lv] / f"{key}.tar"
    if lv == "R":
        W.write_shard(tar, key, size=p["size"], mean_level=p["level"], seed=p["seed"], space="native")
    else:
        W.write_shard(tar, key, size=p["sizeA"], mean_level=p["level"], seed=p["seed"] + 7, center_shift=tuple(p["shift"]),
                      space=C.AFFINE_SPACE)
    td = lr / "transforms" / key
    td.mkdir(parents=True, exist_ok=True)
    M = np.eye(4)
    M[:3, :3] = np.diag([p["size"] * 1.01, p["size"], p["size"] * 0.99])
    if f and f["kind"] == "E3":
        M[:3, :3] = np.diag([0.7, 0.7, 0.7])
    np.savetxt(td / "mni_to_t1_ras.txt", M)
    for n in ("t1_to_mni.lta", "t1_to_mni.mat"):
        (td / n).write_text("rehearsal\n")
    res = lr / "work" / key / "results"
    res.mkdir(parents=True, exist_ok=True)
    st, lab = key.split("__", 1)
    (res / "subjects.json").write_text(json.dumps({"items": [{"key": key, "sources": {"runs": [
        {"run": "func_rest_0", "tr_acq": 2.0, "uri": f"{lcfg['raw_root']}/openneuro.org/{st}/sub-{lab}/func/sub-{lab}_task-rest_bold.nii.gz"}]}}]}))
    for d in (lr / "work" / key / "scratch", lr / "hold" / key):
        d.mkdir(parents=True, exist_ok=True)
        (d / "scratch.bin").write_bytes(b"\0" * 1024)
    write_json(rec_path, {"level": LEVEL_DIR[lv], "key": key, "attempt": attempt, "status": "ok", "seconds": 0.1, "rehearsal_fake": True})
    print("RESULT " + json.dumps({"status": "ok"}), flush=True)
    return 0


def fake_geometry(lcfg, key) -> int:
    _rehearsal_guard(lcfg)
    import numpy as np
    lr = Path(lcfg["root"]) / "affine"
    M = np.loadtxt(lr / "transforms" / key / "mni_to_t1_ras.txt")
    f = _fault(lcfg, "A", key)
    g = {"key": key, "created": now(), "det_T1_to_template": float(1.0 / np.linalg.det(M[:3, :3])),
         "singular_values_T1_to_template": sorted((float(v) for v in np.linalg.svd(np.linalg.inv(M[:3, :3]), compute_uv=False)), reverse=True),
         "volume_ratio_minus_1": 0.08 if (f and f["kind"] == "E4") else 0.001,
         "runs": {"00": {"coverage": 0.5 if (f and f["kind"] == "E2") else 0.92}}, "ok": True, "rehearsal_fake": True}
    write_json(lr / "qc" / f"{key}.geometry.json", g)
    print("RESULT " + json.dumps({"ok": True}), flush=True)
    return 0


# ============================================================================= the build (inside the build scope, .venv)
class DsBuild:
    """Both levels in one queue of (level, key) jobs, 8 at a time; per job the production steps (build, shard QC,
    transforms, A: geometry QC); at most 2 attempts (2 failures = E1); records as the production build."""

    def __init__(self, cfg: dict):
        self.cfg, self.root = cfg, Path(cfg["root"])
        self.lock = threading.Lock()
        self.keys = keys(cfg)
        self.lcfg = {lv: level_cfg(cfg, lv) for lv in LEVEL_DIR}
        self.abort_reason: str | None = None
        self.running: dict[tuple, int] = {}
        self.final: dict[tuple, dict] = {}            # (lv, key) -> {"ended", "hit", "how"}
        self.log_path = self.root / "logs" / "build.log"
        self.n_done_this_launch = 0
        self.run_id = os.environ.get("EXT2_DS_CHAIN_RUN_ID", "")

    def log(self, msg):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a") as f:
            f.write(f"{now()} {msg}\n")
        print(f"[ds-build] {msg}", flush=True)

    def sp(self, lv, key) -> Path:
        return lroot(self.cfg, lv) / "state" / f"{key}.json"

    def state(self, lv, key) -> dict:
        return jl(self.sp(lv, key)) or {"key": key, "level": lv, "attempts": []}

    def save_state(self, lv, key, st):
        write_json(self.sp(lv, key), st)

    def done_path(self, lv, key) -> Path:
        return lroot(self.cfg, lv) / "done" / f"{key}.json"

    @staticmethod
    def n_failed(st) -> int:
        return sum(1 for a in st["attempts"] if a.get("result") == "failed")

    def qc_hit(self, lv, key) -> bool:
        if lv != "A":
            return False
        q = jl(lroot(self.cfg, lv) / "qc" / f"{key}.json")
        return bool(q and (q["flags"]["E3_det_out_of_range"] or q["flags"]["E4_volume_mismatch"]))

    def load_final(self):
        for lv in LEVEL_DIR:
            for k in self.keys:
                st = self.state(lv, k)
                if self.done_path(lv, k).exists():
                    d = jl(self.done_path(lv, k))
                    self.final[(lv, k)] = {"ended": d.get("completed", ""), "hit": self.qc_hit(lv, k), "how": "done"}
                elif self.n_failed(st) >= int(self.cfg["build"]["max_attempts"]):
                    self.final[(lv, k)] = {"ended": st["attempts"][-1].get("ended", ""), "hit": True, "how": "E1"}

    def e1(self) -> list[tuple]:
        return sorted(j for j, v in self.final.items() if v["how"] == "E1")

    def first_check(self) -> dict:
        out = {}
        for lv in LEVEL_DIR:
            fin = sorted(((v["ended"], k) for (l, k), v in self.final.items() if l == lv))[: int(self.cfg["first_n"])]
            hits = [k for _, k in fin if self.final[(lv, k)]["hit"]]
            out[lv] = {"first_finished": [k for _, k in fin], "hits": hits}
        return out

    def free(self) -> int:
        fb = shutil.disk_usage(Path(self.cfg["build_roots"]["A"]).parent).free
        fake = self.cfg.get("rehearsal_fake_free") if rehearsal(self.cfg) else None
        if fake and self.n_done_this_launch >= int(fake["after_done"]):
            fb = int(fake["bytes"])
        return fb

    def stop_reason(self) -> str | None:
        if self.abort_reason:
            return self.abort_reason
        fc = self.first_check()
        for lv, v in fc.items():
            if len(v["hits"]) >= int(self.cfg["first_hits"]):
                what = "E1" if lv == "R" else "E1, E3 or E4"
                return (f"first {self.cfg['first_n']} finished subjects of {lv}: {len(v['hits'])} with {what} "
                        f"(limit {self.cfg['first_hits']}): {v['hits']}")
        e1_subjects = sorted({k for _, k in self.e1()})
        if len(e1_subjects) >= int(self.cfg["e1_limit"]):
            return f"E1 subjects reached {len(e1_subjects)} (limit {self.cfg['e1_limit']}): {e1_subjects[:20]}"
        fb = self.free()
        if fb < int(self.cfg["abort_free_bytes"]):
            return f"/data1 free {fb / 1e9:.1f} GB < {int(self.cfg['abort_free_bytes']) / 1e9:.0f} GB"
        return None

    def progress(self) -> dict:
        out = {}
        for lv in LEVEL_DIR:
            done = sum(1 for (l, _), v in self.final.items() if l == lv and v["how"] == "done")
            e1 = sum(1 for (l, _), v in self.final.items() if l == lv and v["how"] == "E1")
            out[lv] = {"done": done, "E1": e1, "remaining": len(self.keys) - done - e1}
        out["running"] = len(self.running)
        out["free_gb"] = round(self.free() / 1e9, 1)
        return out

    def save_progress(self, **kw):
        update_status(self.cfg, build_progress={"updated": now(), **self.progress(), **kw})
        for lv in LEVEL_DIR:
            r = Path(self.cfg["build_roots"][lv])
            write_json(r / "BUILD_STATUS.json", {"run_id": self.run_id, "updated": now(), "level": LEVEL_DIR[lv],
                                                 **self.progress()[lv], "chain": str(status_path(self.cfg))})

    # ---- scratch and partial outputs (as ext2_build_affine_v1.Build)
    def delete_scratch(self, lv, key) -> list[str]:
        lr, gone = lroot(self.cfg, lv), []
        for p in (lr / "hold" / key, lr / "work" / key / "scratch"):
            rp = p.resolve()
            if not (rp.is_relative_to(lr.resolve()) and key in rp.parts):
                raise RuntimeError(f"refusing to delete {p}")
            if p.exists():
                shutil.rmtree(p)
                gone.append(str(p))
        return gone

    def move_aside(self, lv, key, why) -> list[str]:
        lr = lroot(self.cfg, lv)
        dest = lr / "incomplete" / f"{key}.{stamp()}"
        moved = []
        tar = shard_file(self.cfg, lv, key)
        for p in (tar, Path(str(tar) + ".done"), lr / "transforms" / key, lr / "qc" / f"{key}.shard.json",
                  lr / "qc" / f"{key}.geometry.json", lr / "qc" / f"{key}.json"):
            if p.exists():
                dest.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(dest / p.name))
                moved.append(str(p))
        if moved:
            (dest / "WHY.txt").write_text(why + "\n")
        return moved

    def run_step(self, lv, key, name, cmd, env) -> tuple[bool, float]:
        log = lroot(self.cfg, lv) / "logs" / f"{key}.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        t0 = time.time()
        with open(log, "a") as fh:
            fh.write(f"=== {now()} step {name}: {shlex.join(cmd)}\n")
            fh.flush()
            rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env,
                                cwd=str(self.cfg["build"]["readyneuro_new"])).returncode
            fh.write(f"=== {now()} step {name}: rc={rc}\n")
        return rc == 0, round(time.time() - t0, 1)

    def tail_error(self, lv, key) -> str:
        try:
            lines = (lroot(self.cfg, lv) / "logs" / f"{key}.log").read_text(errors="replace").splitlines()[-80:]
        except OSError:
            return ""
        keep = [ln for ln in lines if any(w in ln for w in ("Error", "error", "failed", "RESULT", "Traceback"))]
        return " | ".join(keep[-5:])[-600:]

    def _process(self, lv, key, attempt) -> dict:
        cfg, lcfg, B = self.cfg, self.lcfg[lv], _B()
        lr = lroot(cfg, lv)
        st = self.state(lv, key)
        st["attempts"].append({"n": attempt, "started": now(), "result": "running", "run_id": self.run_id})
        self.save_state(lv, key, st)
        self.delete_scratch(lv, key)
        self.move_aside(lv, key, f"left over before attempt {attempt}")
        benv = B.subject_env(lcfg)
        benv.update({"EXT2_BUILD_RUN_ID": self.run_id})
        venv_env = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
        venv_env.update({"EXT2_BUILD_RUN_ID": self.run_id, "CUDA_VISIBLE_DEVICES": "", "OMP_NUM_THREADS": "1",
                         "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "PYTHONDONTWRITEBYTECODE": "1"})
        cp = lcfg["config_path"]
        bpy, vpy = cfg["build"]["rn_python"], cfg["build"]["venv_python"]
        steps = [("build", [bpy, str(ME), "build-one", "--level", lv, "--config", cp, "--key", key, "--attempt", str(attempt)], benv),
                 ("shard", [vpy, str(ME), "qc-shard", "--level", lv, "--config", cp, "--key", key, "--ref",
                            cfg["qc_ref_shards"][lv]], venv_env),
                 ("transforms", None, None)]
        if lv == "A":
            steps.append(("geometry", [bpy, str(ME), "qc-geometry", "--level", "A", "--config", cp, "--key", key], dict(benv)))
        t_all, secs, failed_step, err = time.time(), {}, None, ""
        for name, cmd, env in steps:
            if name == "transforms":
                tdir = lr / "transforms" / key
                miss = [f for f in TRANSFORM_FILES if not (tdir / f).exists() or (tdir / f).stat().st_size == 0]
                if miss:
                    failed_step, err = name, f"missing or empty: {miss}"
                    break
                continue
            ok, secs[name] = self.run_step(lv, key, name, cmd, env)
            if not ok:
                failed_step, err = name, self.tail_error(lv, key)
                break
        a = st["attempts"][-1]
        a.update({"ended": now(), "seconds": round(time.time() - t_all, 1), "step_seconds": secs})
        if failed_step is None:
            tdir = lr / "transforms" / key
            brec = jl(lr / "build_records" / f"{key}.attempt{attempt}.json") or {}
            qc = {"key": key, "level": LEVEL_DIR[lv], "attempt": attempt, "created": now(),
                  "plan": "artifacts/ext2_processing_plan_v1.md", "shard": jl(lr / "qc" / f"{key}.shard.json"),
                  "transforms": {f.name: {"bytes": f.stat().st_size, "sha256": C.sha256_file(f)}
                                 for f in sorted(tdir.iterdir()) if f.is_file()},
                  "build": {k: brec.get(k) for k in ("seconds", "max_child_rss_gib", "child_cpu_seconds", "bytes", "runs",
                                                     "thread_device_env", "kernel_sha256", "registration_cfg", "space")}}
            if lv == "A":
                g = jl(lr / "qc" / f"{key}.geometry.json")
                qc["geometry"] = g
                in_shard = {ri.rsplit("_", 1)[-1] for ri in qc["shard"].get("run_keys", [])}
                for idx, rv in g.get("runs", {}).items():
                    rv["in_shard"] = str(int(idx)) in in_shard
                qc["flags"] = {"E3_det_out_of_range": not (0.5 <= g["det_T1_to_template"] <= 2.0),
                               "E4_volume_mismatch": abs(g["volume_ratio_minus_1"]) > 0.05}
            write_json(lr / "qc" / f"{key}.json", qc)
            write_json(self.done_path(lv, key), {"key": key, "level": LEVEL_DIR[lv], "attempt": attempt, "completed": now(),
                                                 "run_id": self.run_id, "shard": str(shard_file(cfg, lv, key)),
                                                 "shard_sha256": qc["shard"]["shard_sha256"], "qc": str(lr / "qc" / f"{key}.json")})
            a["result"] = "ok"
            a["scratch_deleted"] = self.delete_scratch(lv, key)
        else:
            a.update({"result": "failed", "step": failed_step, "error": err[:600]})
            a["scratch_deleted"] = self.delete_scratch(lv, key)
            a["moved_aside"] = self.move_aside(lv, key, f"attempt {attempt} failed at {failed_step}")
        self.save_state(lv, key, st)
        p = Path(cfg["root"]) / "build_status.csv"
        new = not p.exists()
        with open(p, "a", newline="") as h:
            w = csv.DictWriter(h, fieldnames=["time", "level", "key", "attempt", "result", "step", "seconds", "error"],
                               lineterminator="\n")
            if new:
                w.writeheader()
            w.writerow({"time": now(), "level": lv, "key": key, "attempt": attempt, "result": a["result"],
                        "step": failed_step or "", "seconds": a["seconds"], "error": err[:300]})
        return a

    def order(self) -> list[tuple]:
        return [(lv, k) for k in self.keys for lv in ("R", "A")]       # keys are in queue order (largest BOLD first)

    def run(self) -> int:
        for lv in LEVEL_DIR:
            for k in self.keys:                  # attempts left "running" by a crash or a kill: interrupted, not counted
                st = self.state(lv, k)
                if st["attempts"] and st["attempts"][-1].get("result") == "running":
                    st["attempts"][-1].update({"result": "interrupted", "noted": now()})
                    self.save_state(lv, k, st)
                if self.done_path(lv, k).exists():
                    self.delete_scratch(lv, k)
            write_json(Path(self.lcfg[lv]["config_path"]), self.lcfg[lv])
        self.load_final()
        queue = collections.deque(j for j in self.order() if j not in self.final)
        self.log(f"run {self.run_id}: {len(queue)} jobs to build ({2 * len(self.keys) - len(queue)} done or E1), "
                 f"{self.cfg['procs']} in parallel; first: {list(queue)[:6]}")
        self.save_progress(status="running")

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
                    job = queue.popleft()
                    attempt = self.n_failed(self.state(*job)) + 1
                    self.running[job] = attempt
                    self.save_progress()
                lv, key = job
                self.log(f"{lv} {key}: attempt {attempt} start")
                try:
                    a = self._process(lv, key, attempt)
                except Exception as exc:  # noqa: BLE001 -- the orchestrator itself failed for this job
                    st = self.state(lv, key)
                    if st["attempts"] and st["attempts"][-1].get("result") == "running":
                        st["attempts"][-1].update({"result": "failed", "step": "orchestrator", "ended": now(),
                                                   "error": f"{type(exc).__name__}: {exc}"[:600]})
                        self.save_state(lv, key, st)
                    a = {"result": "failed", "step": "orchestrator", "error": f"{type(exc).__name__}: {exc}", "ended": now()}
                with self.lock:
                    self.running.pop(job, None)
                    if a["result"] == "ok":
                        self.n_done_this_launch += 1
                        self.final[job] = {"ended": a.get("ended", now()), "hit": self.qc_hit(lv, key), "how": "done"}
                    elif attempt < int(self.cfg["build"]["max_attempts"]):
                        queue.appendleft(job)                     # the one retry, next
                    else:
                        self.final[job] = {"ended": a.get("ended", now()), "hit": True, "how": "E1"}
                    self.log(f"{lv} {key}: attempt {attempt} {a['result']}" +
                             (f" at {a.get('step')}: {a.get('error', '')[:200]}" if a["result"] != "ok" else ""))
                    self.save_progress()

        threads = [threading.Thread(target=worker, name=f"w{i}") for i in range(int(self.cfg["procs"]))]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        n_final = len(self.final)
        reason = self.abort_reason or (self.stop_reason() if n_final < 2 * len(self.keys) else None)
        if reason is not None or n_final < 2 * len(self.keys):
            reason = reason or "the queue ended before every job was done or E1"
            rec = {"stopped": now(), "run_id": self.run_id, "reason": reason, "progress": self.progress(),
                   "first_check": self.first_check(), "E1": [list(j) for j in self.e1()]}
            write_json(self.root / "build_stop.json", rec)
            self.save_progress(status="stopped", reason=reason)
            self.log(f"STOPPED: {reason}")
            return 2
        comp = {"completed": now(), "run_id": self.run_id, "n_subjects": len(self.keys), "levels": {}}
        for lv in LEVEL_DIR:
            e1 = sorted(k for (l, k), v in self.final.items() if l == lv and v["how"] == "E1")
            flags = {"E3_det_out_of_range": [], "E4_volume_mismatch": []}
            if lv == "A":
                for k in self.keys:
                    if self.done_path(lv, k).exists():
                        q = jl(lroot(self.cfg, lv) / "qc" / f"{k}.json")
                        for f in flags:
                            if q["flags"][f]:
                                flags[f].append(k)
            lc = {"done": len(self.keys) - len(e1), "failed_E1": len(e1),
                  "failed_list": [{"key": k, "attempts": [{x: a.get(x) for x in ("n", "result", "step", "error")}
                                                          for a in self.state(lv, k)["attempts"]]} for k in e1],
                  "qc_flags": flags if lv == "A" else None}
            comp["levels"][lv] = lc
            write_json(Path(self.cfg["build_roots"][lv]) / "BUILD_COMPLETE.json", {"completed": comp["completed"], **lc})
        comp["first_check"] = self.first_check()
        write_json(self.root / "build_complete.json", comp)
        self.save_progress(status="complete")
        self.log(f"COMPLETE: {json.dumps(self.progress())}")
        return 0


_BMOD = None
_BLOCK = threading.Lock()


def _B():
    """scripts/ext2_pilot_build_v2.py (subject_env and the other helpers the production build uses). Loaded once, under
    a lock, and published only after it has been executed (the build workers are threads)."""
    global _BMOD
    with _BLOCK:
        if _BMOD is None:
            spec = importlib.util.spec_from_file_location("ext2_pilot_build_v2_reused", REPO / "scripts" / "ext2_pilot_build_v2.py")
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
            _BMOD = m
        return _BMOD


def stage_build(cfg) -> int:
    free = shutil.disk_usage(Path(cfg["build_roots"]["A"]).parent).free
    first = not any((lroot(cfg, lv) / "done").exists() for lv in LEVEL_DIR)
    if first and free < int(cfg["need_free_bytes"]):
        write_json(Path(cfg["root"]) / "build_stop.json", {"stopped": now(), "reason": f"/data1 free {free / 1e9:.0f} GB < "
                                                           f"{int(cfg['need_free_bytes']) / 1e9:.0f} GB needed before the build"})
        print(f"[ds-build] STOP: /data1 free {free / 1e9:.0f} GB < {int(cfg['need_free_bytes']) / 1e9:.0f} GB", flush=True)
        return 2
    for lv in LEVEL_DIR:
        Path(cfg["build_roots"][lv]).mkdir(parents=True, exist_ok=True)
    return DsBuild(cfg).run()


# ============================================================================= build_check / select (.venv, no label)
def stage_build_check(cfg) -> int:
    root, ks = Path(cfg["root"]), keys(cfg)
    comp = jl(root / "build_complete.json")
    problems, out = [], {"created": now(), "n_subjects": len(ks)}
    for lv in LEVEL_DIR:
        lr = lroot(cfg, lv)
        E1 = sorted(x["key"] for x in comp["levels"][lv]["failed_list"])
        done = sorted(p.stem for p in (lr / "done").glob("*.json")) if (lr / "done").exists() else []
        if len(done) + len(E1) != len(ks) or set(done) & set(E1) or not set(done) | set(E1) <= set(ks):
            problems.append(f"{lv} counts: done {len(done)} + E1 {len(E1)} != {len(ks)} (or overlap / unknown keys)")
        E3, E4, missing = [], [], []
        for k in done:
            sh = shard_file(cfg, lv, k)
            q = jl(lr / "qc" / f"{k}.json")
            if q is None or not sh.exists() or not Path(str(sh) + ".done").exists():
                missing.append(k)
                continue
            if lv == "A":
                g = q["geometry"]
                f3, f4 = not (0.5 <= g["det_T1_to_template"] <= 2.0), abs(g["volume_ratio_minus_1"]) > 0.05
                if (f3, f4) != (q["flags"]["E3_det_out_of_range"], q["flags"]["E4_volume_mismatch"]):
                    problems.append(f"A {k}: QC flags differ from the recomputed E3 / E4")
                E3 += [k] if f3 else []
                E4 += [k] if f4 else []
        if missing:
            problems.append(f"{lv}: {len(missing)} done subjects without qc / shard: {missing[:5]}")
        if lv == "A" and (sorted(E3), sorted(E4)) != (sorted(comp["levels"]["A"]["qc_flags"]["E3_det_out_of_range"]),
                                                       sorted(comp["levels"]["A"]["qc_flags"]["E4_volume_mismatch"])):
            problems.append("A: build_complete qc_flags differ from the per-subject QC")
        out[lv] = {"n_done": len(done), "E1": E1, "E3": sorted(E3), "E4": sorted(E4),
                   "counts": {"E1": len(E1), "E3": len(E3), "E4": len(E4)}}
    out["problems"] = problems
    write_json(root / "build_check.json", out)
    print(f"[build_check] R {out['R']['counts']}; A {out['A']['counts']}; problems {problems}", flush=True)
    if problems:
        print("[build_check] STOP: " + "; ".join(problems)[:800], flush=True)
        return 3
    return 0


def stage_select(cfg) -> int:
    import b31_posthoc_q5_v1 as q5
    import ext1_analysis_v4 as e4

    root = Path(cfg["root"])
    bc = jl(root / "build_check.json")
    out_root = C.fresh(root / "select")
    ks = sorted(keys(cfg))
    t0, inel, rec = time.time(), {}, {"created": now()}
    for lv in ("R", "A"):
        out = out_root / lv
        out.mkdir()
        lr, sd = lroot(cfg, lv), shard_dir(cfg, lv)
        manifest = {}
        for p in sorted((lr / "work").glob("*/results/subjects.json")):
            for it in json.loads(p.read_text())["items"]:
                manifest[it["key"]] = {"runs": it["sources"]["runs"], "shard": it["key"]}
        E1 = set(bc[lv]["E1"])
        bases = []
        for k in ks:
            st, lab = k.split("__", 1)
            sub = f"sub-{lab}"
            bases.append({"study": st, "subject": sub, "shard": k, "ranking_sha256": e4.h(f"{st}|{sub}|ext1"), "rank_within_study": ""})
        rows, c18, c16, excluded, qc = e4.select_subjects(
            bases, manifest, sd, "ext1",
            available=lambda x: x["shard"] not in E1 and (sd / f"{x['shard']}.tar.done").exists() and x["shard"] in manifest,
            keep_qc=True)
        q5.write_csv(out / "final_runs.csv", rows, q5.RUN_COLUMNS)
        q5.write_csv(out / "final_clips_k18.csv", c18, q5.CLIP_COLUMNS)
        q5.write_csv(out / "final_clips_k16.csv", c16, q5.CLIP_COLUMNS)
        q5.write_csv(out / "excluded.csv", excluded, ["study", "subject", "shard", "ranking_sha256", "rank_within_study", "reason"])
        E5 = sorted(e["shard"] for e in excluded if e["shard"] not in E1)
        unexpected = sorted(e["shard"] for e in excluded if e["shard"] in E1 and e["reason"] != "no preprocessed shard")
        E2, cov = [], {}
        if lv == "A":
            for r in rows:
                g = jl(lr / "qc" / f"{r['shard']}.json")["geometry"]
                rv = g["runs"].get(f"{C.run_index(r['run_key']):02d}")
                if rv is None or rv.get("coverage") is None:
                    print(f"[select] STOP: no coverage record for {r['shard']} {r['run_key']}", flush=True)
                    return 3
                cov[r["shard"]] = rv["coverage"]
                if rv["coverage"] < C.COVERAGE_MIN:
                    E2.append(r["shard"])
        bad = set(bc[lv]["E1"]) | set(bc[lv]["E3"]) | set(bc[lv]["E4"]) | set(E2) | set(E5)
        inel[lv] = sorted(bad)
        qc_clean = {sh: {"subject": {k: v for k, v in s.items() if k not in LABEL_KEYS},
                         "runs": [{k: r.get(k) for k in ("run_key", "rest_class", "stored_frames", "selected_by_rule",
                                                         "eligible_plain_rest")} for r in runs]} for sh, (s, runs) in qc.items()}
        write_json(out / "select_eligibility.json", {
            "created": now(), "level": lv, "E1": sorted(E1), "E2": sorted(E2), "E3": bc[lv]["E3"], "E4": bc[lv]["E4"], "E5": E5,
            "coverage_selected_run": cov, "E2_note": None if lv == "A" else "E2 is a template-space coverage (A QC); not defined at R",
            "counts": {"E1": len(E1), "E2": len(E2), "E3": len(bc[lv]["E3"]), "E4": len(bc[lv]["E4"]), "E5": len(E5),
                       "union": len(bad)},
            "E5_reasons": {e["shard"]: e["reason"] for e in excluded if e["shard"] not in E1}, "unexpected_E1_reasons": unexpected})
        write_json(out / "selection.json", {"created": now(), "n_subjects": len(bases), "n_included": len(rows),
                                            "n_excluded": len(excluded), "rules": "ext1_analysis_v4.select_subjects (frozen; 'ext1')",
                                            "qc": qc_clean})
        rec[lv] = {"included": len(rows), "E2": len(E2), "E5": len(E5), "ineligible": len(bad)}
        if unexpected:
            print(f"[select] STOP: {lv} E1 subjects excluded for another reason: {unexpected[:5]}", flush=True)
            return 3
    runs_R, k18_R, _ = q5.plan_from(out_root / "R", "ext1")
    runs_A, k18_A, _ = q5.plan_from(out_root / "A", "ext1")
    comp = C.compare_selection(runs_R, k18_R, runs_A, k18_A, ks)
    write_json(out_root / "select_compare.json", {"created": now(), **comp})
    elig = [k for k in ks if k not in set(inel["R"]) | set(inel["A"])]
    (out_root / "eligible_keys.txt").write_text("".join(f"{k}\n" for k in elig))
    write_json(out_root / "eligibility.json", {"created": now(), "n_subjects": len(ks), "n_eligible": len(elig),
                                               "ineligible_R": inel["R"], "ineligible_A": inel["A"], "per_level": rec,
                                               "time_selection_n_differ": comp["n_differ"],
                                               "seconds": round(time.time() - t0, 1)})
    print(f"[select] R {rec['R']}; A {rec['A']}; eligible (both levels) {len(elig)}; time selection differs {comp['n_differ']}",
          flush=True)
    if not elig:
        print("[select] STOP: no eligible subject", flush=True)
        return 3
    return 0


# ============================================================================= extraction (2 GPUs, ext1's per-process scheme)
def eligible(cfg) -> list[str]:
    return [k for k in (Path(cfg["root"]) / "select" / "eligible_keys.txt").read_text().split() if k]


def plan_ds(cfg, lv: str):
    import b31_posthoc_q5_v1 as q5
    keep = set(eligible(cfg))
    runs, k18, k16 = q5.plan_from(Path(cfg["root"]) / "select" / lv, "ext1")
    return ([r for r in runs if r["shard"] in keep], {k: v for k, v in k18.items() if k in keep},
            {k: v for k, v in k16.items() if k in keep})


def models(cfg) -> list[tuple[str, str]]:
    return [("ckpt", c) for c in cfg["ckpts"]] + [("random", s) for s in cfg["random_seeds"]] + [("ckpt", h) for h in cfg["hcpya"]]


def parts(cfg) -> list[list]:
    ms = models(cfg)
    return [ms[0::2], ms[1::2]]                 # 12 + 12; each model then runs R and A in the same part


def emb_dir(cfg, lv: str, kind: str, ident: str) -> Path:
    r = Path(cfg["root"]) / "embeddings"
    return r / f"{lv}_random_init" / f"seed{ident}" / C.ARCH if kind == "random" else r / lv / ident


def stage_extract_one(cfg, lv: str, kind: str, ident: str) -> int:
    """As ext2_chain_v1.stage_extract_one (the same frozen calls), with the ds plan, shards and output roots."""
    import b31_extract_13ckpt_v2 as wrap
    import b31_extract_embeddings as ex
    import ext1_analysis_v4 as e4

    plan, sdir = plan_ds(cfg, lv), shard_dir(cfg, lv)
    if cfg["device"] == "cuda":
        info = e4.present_to_frozen_guard(e4.gpu_info())
    else:
        if not rehearsal(cfg):
            sys.exit("device != cuda is allowed only in the rehearsal")
        info = {"physical_gpu_index": None, "device_name": "cpu (rehearsal, fake extraction)"}
    pre_root, rnd_root = Path(cfg["root"]) / "embeddings" / lv, Path(cfg["root"]) / "embeddings" / f"{lv}_random_init"
    ex.SHARDS, ex.qa_clips, ex.frozen_plan = sdir, e4.ext1_qa_clips, (lambda: plan)
    wrap.gpu_info = lambda: info
    wrap.EMBED_ROOT, wrap.RANDOM_ROOT, ex.EMBED_ROOT = pre_root, rnd_root, pre_root
    base_registry = wrap.registry
    wrap.registry = lambda: base_registry() + list(cfg["hcpya_registry"])
    ex.HF_CACHE = Path(cfg["hf_cache_hcpya"] if ident.startswith("hcpya") else cfg["hf_cache_main"])
    out_dir = emb_dir(cfg, lv, kind, ident)
    if rehearsal(cfg) and cfg.get("fake_extract"):
        fcfg = {"A_shards": str(sdir), "ext1_shards": str(sdir)}
        wrap.run_checkpoint = lambda c: C.fake_extract(fcfg, "A", "ckpt", c, plan, out_dir)
        wrap.run_random_init = lambda s: C.fake_extract(fcfg, "A", "random", str(s), plan, out_dir)
    t0 = time.time()
    with e4.ShardCacheRelease() as rel:
        res = wrap.run_checkpoint(ident) if kind == "ckpt" else wrap.run_random_init(int(ident))
    after = e4.post_run_uuid() if cfg["device"] == "cuda" else ""
    rec = {"level": lv, "kind": kind, "id": ident, "wall_seconds": round(time.time() - t0, 1), "n_subjects": len(plan[0]),
           "result": res, "hf_cache": str(ex.HF_CACHE), "shards": str(ex.SHARDS), "post_run_torch_uuid": after,
           "pages_released": rel.n_released, **info}
    if out_dir.exists():
        write_json(out_dir / "ds_run.json", rec)
    print(f"[extract] {lv} {kind}:{ident} {res} {rec['wall_seconds']}s", flush=True)
    if after and info.get("torch_uuid") and after != info.get("torch_uuid"):
        sys.exit("GPU changed during the run")
    return 0 if str(res.get("status", "")).startswith(("ran (rc=0)", "skipped (complete)")) else 1


def stage_extract_part(cfg, part: int) -> int:
    root = Path(cfg["root"])
    stopf = root / "extract_stop.json"
    for kind, ident in parts(cfg)[part]:
        for lv in ("R", "A"):
            if stopf.exists():
                print(f"[extract] part {part}: stop flag present; not starting {lv} {kind}:{ident}", flush=True)
                return 1
            print(f"[extract] part {part} {lv} {kind}:{ident} start {now()}", flush=True)
            rc = subprocess.run([sys.executable, str(ME), "_stage", "extract-one", "--config", cfg["config_path"], "--level", lv,
                                 "--model", f"{kind}:{ident}"]).returncode
            print(f"[extract] part {part} {lv} {kind}:{ident} end {now()} rc={rc}", flush=True)
            update_status(cfg, extract_progress={f"part{part}": {"last": f"{lv} {kind}:{ident}", "rc": rc, "time": now()}})
            if rc != 0:
                write_json(stopf, {"time": now(), "reason": f"{lv} {kind}:{ident} rc={rc}", "part": part})
                return 1
    return 0


def stage_extract(cfg) -> int:
    """As ext2_chain_v1.stage_extract: one process per GPU (part), a stop flag ends the other part."""
    root = Path(cfg["root"])
    stopf = root / "extract_stop.json"
    if stopf.exists():
        shutil.move(str(stopf), str(root / f"extract_stop.before_{stamp()}.json"))
    procs = []
    for part in (0, 1):
        if cfg["device"] == "cuda":
            env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(cfg["gpus"][part]), "CUDA_DEVICE_ORDER": "PCI_BUS_ID",
                   "OMP_NUM_THREADS": "8", "OPENBLAS_NUM_THREADS": "8", "MKL_NUM_THREADS": "8"}
        else:
            env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                   "MKL_NUM_THREADS": "1"}
        procs.append(subprocess.Popen([sys.executable, str(ME), "_stage", "extract-part", "--config", cfg["config_path"],
                                       "--part", str(part)], env=env, start_new_session=True))
    rcs = {}
    while len(rcs) < len(procs):
        for i, p in enumerate(procs):
            if i not in rcs and p.poll() is not None:
                rcs[i] = p.returncode
        if stopf.exists():
            for i, p in enumerate(procs):
                if i not in rcs and p.poll() is None:
                    print(f"[extract] stop flag: terminating part {i}", flush=True)
                    os.killpg(p.pid, signal.SIGTERM)
                    try:
                        p.wait(timeout=120)
                    except subprocess.TimeoutExpired:
                        os.killpg(p.pid, signal.SIGKILL)
                        p.wait()
                    rcs[i] = p.returncode
        time.sleep(cfg["poll_seconds"] if len(rcs) < len(procs) else 0)
    ok = all(v == 0 for v in rcs.values()) and not stopf.exists()
    if not ok and stopf.exists():
        print(f"[extract] STOP: {json.loads(stopf.read_text())['reason']}", flush=True)
    print(f"[extract] {'DONE' if ok else 'FAILED'} {rcs}", flush=True)
    return 0 if ok else 1


def stage_verify(cfg) -> int:
    res = {}
    for lv in ("R", "A"):
        plan = plan_ds(cfg, lv)
        for kind, ident in models(cfg):
            res[f"{lv}:{kind}:{ident}"] = C.check_model_dir(emb_dir(cfg, lv, kind, ident), plan)
    ok = all(v["ok"] for v in res.values())
    write_json(Path(cfg["root"]) / "verify" / "embedding_verification.json", {"created": now(), "all_ok": ok, "models": res})
    print(f"[verify] {sum(v['ok'] for v in res.values())} / {len(res)} model outputs ok; all_ok={ok}", flush=True)
    return 0 if ok else 1


# ============================================================================= features (.venv, no label)
def features_config(cfg) -> dict:
    r = Path(cfg["root"])
    return {"features_dir": str(r / "features"), "cohort_ids": str(r / "select" / "eligible_keys.txt"),
            "A_sel": str(r / "select" / "A"), "A_shards": str(shard_dir(cfg, "A")), "build_root": cfg["build_roots"]["A"],
            "ext1_sel": str(r / "select" / "R"), "ext1_shards": str(shard_dir(cfg, "R"))}


def stage_features(cfg) -> int:
    """1 the frozen features code (subprocess, its own CLI) on the ds paths; 2 R D2 / Q1 / GEO through ext1's frozen
    compute_features on the R shards and the R selection (the eligible subjects), as ext1's saved R arrays."""
    import numpy as np
    import b31_baseline_lib as bl
    import ext1_analysis_v4 as e4
    import ext2_features_v1 as F

    root = Path(cfg["root"])
    fc = root / "features_config.json"
    write_json(fc, features_config(cfg))
    rc = subprocess.run([sys.executable, str(REPO / "scripts" / "ext2_features_v1.py"), "run", "--config", str(fc)]).returncode
    if rc != 0:
        print(f"[features] STOP: frozen features rc={rc}", flush=True)
        return rc
    d = root / "features" / "R_D2"
    if (d / "R_D2_DONE.json").exists():
        print(f"[features] R D2 already done: {d}", flush=True)
        return 0
    d = C.fresh(d)
    plan = plan_ds(cfg, "R")
    t0 = time.time()
    order, f = e4.compute_features(plan, shard_dir(cfg, "R"))
    if [(r["study"], r["subject"]) for r in plan[0]] != order:
        sys.exit("features: compute_features order differs from the selection order")
    gcol = [bl.D2_FEATURES.index(n) for n in F.GEO_NAMES]
    for k in ("D2", "Q1_absolute", "Q1_normalized"):
        np.save(d / f"{k}.npy", f[k])
    np.save(d / "GEO.npy", f["D2"][:, gcol])
    F.write_order(d / "subject_order.csv", order)
    qc = {"n_subjects": len(order), "finite": {k: bool(np.isfinite(f[k]).all()) for k in ("D2", "Q1_absolute", "Q1_normalized")},
          "patches_out_of_abs_range_total": int(sum(f["patches_out_of_abs_range"])), "seconds": round(time.time() - t0, 1),
          "code": "ext1_analysis_v4.compute_features (frozen)"}
    write_json(d / "R_D2_DONE.json", {"created": now(), **qc})
    print(f"[features] R D2 / Q1 / GEO done: {qc}", flush=True)
    return 0


# ============================================================================= analysis config (paths only)
def analysis_config(cfg) -> dict:
    r = Path(cfg["root"])
    return {"results_dir": str(r / "analysis"), "participants_tsv": cfg["participants_tsv"],
            "participants_json": cfg["participants_json"], "labels_csv": cfg["labels_csv"],
            "ds_eligible": str(r / "select" / "eligible_keys.txt"), "paired_keys": cfg["paired_keys"], "ckpts": cfg["ckpts"],
            "amend_file": str(REPO / "artifacts" / "ext2_analysis_plan_v3_amendment1.md"),
            "ds_feat_A": str(r / "features" / "A"),
            "train_sel_R": cfg["ext1_sel"], "ds_sel_R": str(r / "select" / "R"),
            "train_feat_R": cfg["ext1_feat"], "ds_feat_R": str(r / "features" / "R_D2"),
            "train_emb_R": cfg["ext1_emb"], "ds_emb_R": str(r / "embeddings" / "R"),
            "train_dense_R": cfg["train_dense_R"], "ds_dense_R": str(r / "features" / "R"),
            "train_sel_A": cfg["train_sel_A"], "ds_sel_A": str(r / "select" / "A"),
            "train_feat_A": cfg["train_feat_A"],
            "train_emb_A": cfg["train_emb_A"], "ds_emb_A": str(r / "embeddings" / "A"),
            "train_dense_A": cfg["train_dense_A"], "ds_dense_A": str(r / "features" / "A"),
            "code_commit": C.git_rev(cfg.get("code_tag"))}


# ============================================================================= orchestrator
class DsChain:
    def __init__(self, cfg: dict, use_scope: bool = True):
        self.cfg, self.root, self.use_scope = cfg, Path(cfg["root"]), use_scope
        self.state = jl(status_path(cfg)) or {"stages": {}}
        self.state.setdefault("stages", {})
        self.log_path = self.root / "logs" / "ds007857_chain_v1.log"

    def log(self, msg):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a") as f:
            f.write(f"{now()} {msg}\n")
        print(f"[ds007857-chain] {msg}", flush=True)

    def save(self):
        with status_lock(self.cfg):
            cur = jl(status_path(self.cfg)) or {}
            for k in PROGRESS_KEYS:                          # written by the stages themselves (update_status)
                if k in cur:
                    self.state[k] = cur[k]
            self.state["updated"] = now()
            write_json(status_path(self.cfg), self.state)

    def mark(self, stage, **kw):
        self.state["stages"].setdefault(stage, {}).update(kw)
        self.state["current_stage"] = stage
        self.save()

    def done(self, stage) -> bool:
        return self.state["stages"].get(stage, {}).get("result") == "ok"

    def env(self, extra=None) -> dict:
        e = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
        e.update({"EXT2_DS_CHAIN_RUN_ID": self.state["run_id"], "PYTHONDONTWRITEBYTECODE": "1"})
        e.update(extra or {})
        return e

    def run_scoped(self, stage: str, cmd: list[str], extra_env=None) -> dict:
        unit = f"ext2-ds007857-{stage.replace('_', '-').lower()}-{stamp()}"
        rec = self.root / "scopes" / f"{unit}.json"
        log = self.root / "logs" / f"{stage}.log"
        inner = [self.cfg["venv_python"], str(ME), "_scoped", "--config", self.cfg["config_path"], "--record", str(rec),
                 "--log", str(log), "--"] + cmd
        lim = self.cfg["limits_gib"][stage]
        full = (["systemd-run", "--user", "--scope", "--quiet", f"--unit={unit}", "-p", f"MemoryMax={lim}G",
                 "-p", "MemorySwapMax=0", "--description=ext2-ds007857-chain-v1"] if self.use_scope else []) + inner
        self.mark(stage, started=now(), scope_unit=unit, memory_limit_gib=lim, log=str(log), result="running")
        self.log(f"{stage}: start (scope {unit}, MemoryMax {lim} GiB, no swap); log {log}")
        t0 = time.time()
        rc = subprocess.run(full, env=self.env(extra_env), cwd=str(REPO)).returncode
        r = jl(rec) or {"return_code": rc, "note": "no scope record (wrapper killed?)"}
        oom = (r.get("memory.events") or {}).get("oom_kill", 0)
        ok = rc == 0 and r.get("return_code") == 0
        self.mark(stage, ended=now(), seconds=round(time.time() - t0, 1), return_code=rc, inner_return_code=r.get("return_code"),
                  memory_peak_bytes=r.get("memory.peak"), oom_kill=oom, result="ok" if ok else "failed")
        self.log(f"{stage}: rc={rc} inner={r.get('return_code')} peak={r.get('memory.peak')} oom_kill={oom} {round(time.time() - t0)}s")
        return {"ok": ok, "rc": rc, "inner": r.get("return_code"), "log": str(log)}

    def stop(self, stage, reason, extra=None) -> int:
        rec = {"stopped": now(), "run_id": self.state.get("run_id"), "stage": stage, "reason": reason, **(extra or {})}
        write_json(self.root / "DS007857_STOPPED.json", rec)
        self.state.update({"status": "stopped", "stopped_at_stage": stage, "reason": reason[:300]})
        self.save()
        self.log(f"STOPPED at {stage}: {reason}")
        return 2

    def stage_commands(self) -> dict:
        c, cp = self.cfg, self.cfg["config_path"]
        py, pp = c["venv_python"], c["probe_python"]
        th = str(c["cpu_threads"])
        cpu = {"OMP_NUM_THREADS": th, "OPENBLAS_NUM_THREADS": th, "MKL_NUM_THREADS": th, "CUDA_VISIBLE_DEVICES": ""}
        one = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "CUDA_VISIBLE_DEVICES": ""}
        return {
            "build": ([py, str(ME), "_stage", "build", "--config", cp], one),
            "build_check": ([py, str(ME), "_stage", "build_check", "--config", cp], cpu),
            "select": ([py, str(ME), "_stage", "select", "--config", cp], cpu),
            "extract": ([py, str(ME), "_stage", "extract", "--config", cp], {"HF_HUB_OFFLINE": "1"}),
            "verify": ([py, str(ME), "_stage", "verify", "--config", cp], cpu),
            "features": ([py, str(ME), "_stage", "features", "--config", cp], cpu),
            "analyze": ([pp, str(REPO / "scripts" / "ext2_analysis_v1.py"), "analyze-ds007857", "--config",
                         str(self.root / "analysis_config.json")], one),
        }

    def wait_main(self) -> int | None:
        m = Path(self.cfg["main_root"])
        self.mark("wait_main", started=self.state["stages"].get("wait_main", {}).get("started") or now(), result="waiting")
        while True:
            if (m / "CHAIN_STOPPED.json").exists():
                s = jl(m / "CHAIN_STOPPED.json")
                return self.stop("wait_main", f"the main chain stopped: {s.get('stage')}: {str(s.get('reason'))[:400]}",
                                 {"main_chain_stopped": {k: s.get(k) for k in ("stopped", "stage", "reason")}})
            if (m / "CHAIN_COMPLETE.json").exists():
                self.mark("wait_main", ended=now(), result="ok")
                self.log("wait_main: main CHAIN_COMPLETE.json found")
                return None
            self.state["waiting_since_check"] = now()
            self.save()
            time.sleep(self.cfg["wait_seconds"])

    def run(self) -> int:
        self.state.update({"run_id": uuid.uuid4().hex, "status": "running", "started": now(), "pid": os.getpid()})
        self.state.setdefault("launches", []).append({"started": self.state["started"], "run_id": self.state["run_id"]})
        self.state["launches"] = self.state["launches"][-10:]
        for k in ("stopped_at_stage", "reason"):
            self.state.pop(k, None)
        self.save()
        cmds = self.stage_commands()
        self.log(f"start: run {self.state['run_id']}; root {self.root}")
        for stage in STAGES:
            if self.done(stage):
                self.log(f"{stage}: already ok, skipped")
                continue
            if stage == "wait_main":
                r = self.wait_main()
                if r is not None:
                    return r
                continue
            if stage == "build" and not keys_file(self.cfg).exists():
                subs = fetched_subjects(self.cfg)
                keys_file(self.cfg).write_text("".join(f"{d['key']}\n" for d in subs))
                write_json(self.root / "subjects_order.json", {"created": now(), "rule": "BOLD bytes descending, then key",
                                                               "subjects": subs})
            if stage == "analyze":
                if not Path(self.cfg["main_results"]).exists():
                    return self.stop(stage, f"the main results file is missing: {self.cfg['main_results']}")
                if not Path(self.cfg["paired_keys"]).exists():
                    return self.stop(stage, f"the main paired cohort file is missing: {self.cfg['paired_keys']}")
                write_json(self.root / "analysis_config.json", analysis_config(self.cfg))
            cmd, env = cmds[stage]
            res = self.run_scoped(stage, cmd, env)
            if stage == "analyze" and not res["ok"] and res["inner"] == 3 and (self.root / "analysis" / STOPPED_NAME).exists():
                self.mark(stage, result="ok", outcome="評価できない")
                self.log("analyze: 評価できない (F < 30 or M < 30; the frozen function's record)")
                continue
            if not res["ok"]:
                extra = {}
                for name in ("build_stop.json", "build_check.json", "select/eligibility.json", "extract_stop.json"):
                    p = self.root / name
                    if p.exists():
                        extra[name] = jl(p)
                reason = C.Chain.tail_reason(self, res["log"])
                if stage == "build" and (self.root / "build_stop.json").exists():
                    reason = jl(self.root / "build_stop.json")["reason"]
                return self.stop(stage, f"rc={res['rc']} inner={res['inner']}; log {res['log']}; {reason}", extra)
        an = self.root / "analysis"
        not_eval = (an / STOPPED_NAME).exists()
        comp = {"completed": now(), "run_id": self.state["run_id"],
                "result": "評価できない" if not_eval else "evaluated",
                "results": str(an / (STOPPED_NAME if not_eval else RESULTS_NAME)),
                "not_evaluable_record": jl(an / STOPPED_NAME) if not_eval else None,
                "stages": {s: {k: self.state["stages"].get(s, {}).get(k) for k in ("result", "started", "ended", "seconds",
                                                                                     "memory_peak_bytes", "oom_kill")} for s in STAGES}}
        write_json(self.root / "DS007857_COMPLETE.json", comp)
        self.state.update({"status": "complete", "completed": comp["completed"], "current_stage": None, "result": comp["result"]})
        self.save()
        self.log(f"COMPLETE ({comp['result']}) -> {self.root / 'DS007857_COMPLETE.json'}")
        return 0


def cmd_scoped(argv) -> int:
    """As ext2_chain_v1.cmd_scoped, under this chain's run id."""
    cfg = load_cfg_arg(argv)
    require_parent(cfg)
    rec_path, log = Path(arg(argv, "--record")), Path(arg(argv, "--log"))
    cmd = argv[argv.index("--") + 1:]
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open(log, "a") as fh:
        fh.write(f"=== {now()} {shlex.join(cmd)}\n")
        fh.flush()
        rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT).returncode
    cg = C.cgroup_dir()
    rec = {"command": cmd, "return_code": rc, "seconds": round(time.time() - t0, 1), "ended": now(), "cgroup": str(cg)}
    if cg is not None:
        for name in ("memory.peak", "memory.max", "memory.swap.max"):
            try:
                rec[name] = (cg / name).read_text().strip()
            except OSError:
                rec[name] = None
        try:
            rec["memory.events"] = {ln.split()[0]: int(ln.split()[1]) for ln in (cg / "memory.events").read_text().splitlines()}
        except OSError:
            rec["memory.events"] = None
    write_json(rec_path, rec)
    return rc


# ============================================================================= start checks, plan, launch
def running_scopes() -> list[str]:
    r = subprocess.run(["systemctl", "--user", "list-units", "--type=scope", "--state=running", "--plain", "--no-legend",
                        "ext2-ds007857-*"], capture_output=True, text=True)
    return [ln.split()[0] for ln in r.stdout.splitlines() if ln.strip()]


def fetch_check(cfg) -> tuple[bool, str]:
    p = Path(cfg["fetch_verified"])
    if not p.exists():
        return False, f"{p} missing (the user runs scripts/ext2_ds007857_fetch_v2.py first)"
    fv = jl(p)
    man = Path(fv.get("manifest", ""))
    if not man.exists() or C.sha256_file(man) != fv.get("manifest_sha256"):
        return False, "fetch manifest missing or changed since the verification"
    rows = list(csv.DictReader(open(man)))
    bad = [r["key"] for r in rows if not Path(r["local_path"]).exists() or Path(r["local_path"]).stat().st_size != int(r["bytes"])]
    if fv.get("ok") != fv.get("files") or len(rows) != fv.get("files") or bad:
        return False, f"{len(bad)} files absent or of another size: {bad[:3]}"
    return True, f"{fv['files']} files, {fv['bytes'] / 1e9:.1f} GB, {fv.get('subjects')} subjects, verified {fv.get('verified')}"


def read_only_checks(cfg, hash_weights: bool = True) -> list[tuple[str, bool, str]]:
    out = []
    tags = C.git_tags()
    for t in cfg["required_tags"]:
        out.append((f"tag {t}", t in tags, ""))
    if cfg.get("freeze_tag"):
        ok, d = C.code_identical(cfg["freeze_tag"], C.FROZEN_FILES) if cfg["freeze_tag"] in tags else (False, "tag missing")
        out.append((f"frozen analysis / features code identical to {cfg['freeze_tag']} ({len(C.FROZEN_FILES)} files)", ok, d))
    if cfg.get("code_tag"):
        files = C.FROZEN_FILES + OWN_FILES
        ok, d = C.code_identical(cfg["code_tag"], files) if cfg["code_tag"] in tags else (False, "tag missing")
        out.append((f"code identical to {cfg['code_tag']} ({len(files)} files)", ok, d))
    b = cfg["build"]
    head = subprocess.run(["git", "-C", b["readyneuro_new"], "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    out.append(("changed builder at the tagged commit", head == b["expected_builder_commit"], head[:12]))
    for which, root in (("new", b["readyneuro_new"]), ("orig", b["readyneuro_orig"])):
        p = Path(root) / "preprocess" / "openneuro.py"
        s = C.sha256_file(p) if p.exists() else ""
        out.append((f"kernel sha256 ({which})", s == b["expected_kernel_sha256"][which], s[:12]))
    BA = load_build_module("A")
    same, detail = BA.build_env_matches_ext1(level_cfg(cfg, "A"))
    out.append(("build env (threads, device, tools) == ext1 subject_env()", same, detail[:160]))
    out.append(("FreeSurfer license file present (not read)", Path(b["fs_license"]).exists(), ""))
    for lv, p in cfg["qc_ref_shards"].items():
        out.append((f"QC reference shard {lv}", Path(p).exists() and Path(p + ".done").exists(), Path(p).name))
    for key, sha in cfg["weights_sha256"].items():
        p = C.weight_path(cfg, key)
        if not p.exists():
            out.append((f"weights {key}", False, "missing"))
        elif hash_weights:
            s = C.sha256_file(p)
            out.append((f"weights {key} sha256", s == sha, s[:12]))
        else:
            out.append((f"weights {key} present (sha256 checked at the start)", True, ""))
    ok, d = fetch_check(cfg)
    out.append(("FETCH_VERIFIED.json (fetch v2) and its files", ok, d))
    for c in cfg["ckpts"]:
        dd = Path(cfg["ext1_emb"]) / c
        out.append((f"R training embeddings {c}", (dd / "extraction_run.json").exists(), ""))
    for name in ("final_runs.csv", "final_clips_k18.csv", "final_clips_k16.csv"):
        out.append((f"ext1 selection {name}", (Path(cfg["ext1_sel"]) / name).exists(), ""))
    out.append(("ext1 features D2", (Path(cfg["ext1_feat"]) / "D2.npy").exists(), ""))
    if cfg["device"] == "cuda":
        q = subprocess.run(["nvidia-smi", "--query-gpu=index,name", "--format=csv,noheader"], capture_output=True, text=True)
        n_gpu = len([ln for ln in q.stdout.splitlines() if ln.strip()])
        out.append(("2 GPUs visible", q.returncode == 0 and n_gpu >= 2, f"{n_gpu}"))
    free = shutil.disk_usage("/data1").free
    started = any((lroot(cfg, lv) / "done").exists() for lv in LEVEL_DIR)
    need = int(cfg["abort_free_bytes"]) if started else int(cfg["need_free_bytes"])
    out.append((f"/data1 free >= {need / 1e9:.0f} GB ({'resume' if started else 'ds007857 build + embeddings + scratch + stop line'})",
                free >= need, f"{free / 1e9:.0f} GB"))
    busy = running_scopes()
    out.append(("no ds007857 chain scope running", not busy, ",".join(busy)))
    out.append(("no DS007857_STOPPED.json (rename it to resume after a stop)", not (Path(cfg["root"]) / "DS007857_STOPPED.json").exists(), ""))
    out.append((f"no ds results yet ({RESULTS_NAME} / {STOPPED_NAME}; run once)",
                not results_path(cfg).exists() and not (results_path(cfg).parent / STOPPED_NAME).exists(), ""))
    for p in (cfg["venv_python"], cfg["probe_python"], b["rn_python"]):
        out.append((f"python {p}", Path(p).exists(), ""))
    return out


STAGE_HOURS = {"wait_main": "until the main chain ends (about 2026-12-12 14-18 h)", "build": "about 30-38",
               "build_check": "< 0.1", "select": "about 0.2-0.5", "extract": "about 13-14 (48 runs on 2 GPUs)",
               "verify": "about 0.1", "features": "about 0.2-0.5", "analyze": "about 0.1-0.5"}


def print_plan(cfg, checks) -> None:
    ch = DsChain.__new__(DsChain)
    ch.cfg, ch.root = cfg, Path(cfg["root"])
    cmds = DsChain.stage_commands(ch)
    print(__doc__)
    print(f"root: {cfg['root']}; build roots: {cfg['build_roots']}; main chain: {cfg['main_root']}\n")
    print(f"stages (memory limit; expected hours):\n  wait_main  every {cfg['wait_seconds']} s; {STAGE_HOURS['wait_main']}")
    for name, (cmd, env) in cmds.items():
        e = " ".join(f"{k}={v}" for k, v in env.items())
        print(f"  {name:11s} MemoryMax={cfg['limits_gib'][name]}G  expected: {STAGE_HOURS[name]} h\n      {e} {shlex.join(cmd)}")
    print("\nextraction parts (GPU: models in order; each model R then A):")
    for i, p in enumerate(parts(cfg)):
        print(f"  part {i} GPU {cfg['gpus'][i]}: " + ", ".join(f"{k}:{x}" for k, x in p))
    if Path(cfg["fetch_verified"]).exists():
        subs = fetched_subjects(cfg)
        print(f"\nbuild queue: {len(subs)} subjects x 2 levels, {cfg['procs']} jobs at a time; head {[d['key'] for d in subs[:5]]}")
    print(f"build stops: {cfg['first_hits']} or more of the first {cfg['first_n']} finished subjects of a level with E1 "
          f"(A: E1/E3/E4); E1 subjects reach {cfg['e1_limit']}; /data1 free < {cfg['abort_free_bytes'] / 1e9:.0f} GB")
    print("\nstart checks (read-only now; repeated at the start):")
    for name, ok, detail in checks:
        print(f"  [{'ok' if ok else 'NO'}] {name} {detail}")
    print(f"\nnot started: the user adds {GUARD}. Nothing was written.")


def main_launch(argv, cfg=None, start: bool | None = None) -> int:
    cfg = cfg or default_cfg()
    check_cfg(cfg)
    if start is None:
        start = GUARD in argv
    if not start:
        print_plan(cfg, read_only_checks(cfg, hash_weights=False))
        return 0
    root = Path(cfg["root"])
    if (root / "DS007857_STOPPED.json").exists():
        print(f"[ds007857-chain] refusing: {root}/DS007857_STOPPED.json exists (rename it to resume)", flush=True)
        return 2
    checks = read_only_checks(cfg, hash_weights=True)
    bad = [(n, d) for n, ok, d in checks if not ok]
    if bad:
        print(f"[ds007857-chain] refusing to start: {bad}", flush=True)
        return 2
    probe = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "-p", "MemoryMax=256M", "-p", "MemorySwapMax=0",
                            "/bin/true"], capture_output=True, text=True)
    if probe.returncode != 0:
        print(f"[ds007857-chain] refusing to start: a memory-limited user scope cannot be created: {probe.stderr[:300]}", flush=True)
        return 2
    root.mkdir(parents=True, exist_ok=True)
    lock = open(root / "chain.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("[ds007857-chain] refusing: another ds007857 chain process holds the lock", flush=True)
        return 2
    write_json(Path(cfg["config_path"]), cfg)
    ch = DsChain(cfg)
    ch.state.setdefault("start_checks", []).append({"time": now(), "n_checks": len(checks), "all_ok": True})
    ch.state["start_checks"] = ch.state["start_checks"][-10:]
    return ch.run()


def cmd_stage(argv) -> int:
    name = argv[0]
    cfg = load_cfg_arg(argv)
    check_cfg(cfg)
    require_parent(cfg)
    if name == "build":
        return stage_build(cfg)
    if name == "build_check":
        return stage_build_check(cfg)
    if name == "select":
        return stage_select(cfg)
    if name == "extract":
        return stage_extract(cfg)
    if name == "extract-part":
        return stage_extract_part(cfg, int(arg(argv, "--part")))
    if name == "extract-one":
        kind, ident = arg(argv, "--model").split(":", 1)
        return stage_extract_one(cfg, arg(argv, "--level"), kind, ident)
    if name == "verify":
        return stage_verify(cfg)
    if name == "features":
        return stage_features(cfg)
    sys.exit(f"unknown stage {name}")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    sub = {"build-one": cmd_build_one, "qc-shard": cmd_qc_shard, "qc-geometry": cmd_qc_geometry, "_scoped": cmd_scoped}
    if argv and argv[0] in sub:
        return sub[argv[0]](argv[1:])
    if argv[:1] == ["_stage"]:
        return cmd_stage(argv[1:])
    if argv[:1] == ["_rehearsal"]:     # _rehearsal <config> [plan|start]: every root under the scratch; no guard flag
        cfg = json.loads(Path(argv[1]).read_text())
        if not rehearsal(cfg):
            sys.exit("refusing: _rehearsal needs a config with rehearsal=true and every root under the scratch parent")
        return main_launch([], cfg, start=argv[2:3] == ["start"])
    return main_launch(argv)


if __name__ == "__main__":
    raise SystemExit(main())
