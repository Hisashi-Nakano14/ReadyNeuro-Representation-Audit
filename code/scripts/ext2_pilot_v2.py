#!/usr/bin/env python
"""EXT2 pilot v2 (technical check of the affine input; no label is used).

Instructions: artifacts/CC_instruction_ext2_pilot_v1.md and artifacts/CC_instruction_ext2_pilot_prelaunch_fix_v1.md.
Criteria: artifacts/ext2_pilot_criteria_v2.md and artifacts/ext2_pilot_metric_definitions_v2.md (tag ext2-pilot-criteria-v2,
DigiCert 2026-12-08 03:51:05 GMT). Builder change: artifacts/ext2_builder_patch_v1.md (tag ext2-builder-patch-v1).
Run plan: artifacts/ext2_pilot_run_plan_v2.md.
Changes from scripts/ext2_pilot_v1.py (not modified): root pilot_v2; builder side scripts/ext2_pilot_build_v2.py; required
tag ext2-pilot-prep-v2 and ext2-pilot-criteria-v2; a start check that the build environment equals ext1's subject_env()
(threads, device, tools); verify computes K1 as in definitions v2 (k1_v2()).

The user starts it (about 2.3 h; up to about 4.1 h with noise-floor rebuilds; see the run plan):
  tmux new-session -d -s ext2_pilot_v2 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python \
      /home/test/CortexMAE-ReadyNeuro/scripts/ext2_pilot_v2.py --i-am-the-user-starting-a-long-job 2>&1 | \
      tee -a /data1/test/readyneuro/ext2/logs/ext2_pilot_v2_console.log"
Without the guard flag it prints the plan and exits; it writes no file and no log.

Stages (each in its own memory-limited user scope: systemd-run --user --scope -p MemoryMax=<GiB> -p MemorySwapMax=0):
  build_rigid_regress + build_affine  9 subjects x 2 levels, 8 in parallel (ReadyNeuro venv, CPU, 1 thread each)
  noise_floor     K1 (a) comparison with the ext1 shards; only if some differ: rebuild <= 3 with the unchanged builder
  select_affine   ext1's frozen selection code on the affine shards
  extract         GPU 0: affine x {22373h seed42, random-init 101, hcpya-native seed42, hcpya-mni seed42};
                  rigid_regress x 22373h seed42
  features        D2, Q1, dense-baseline candidates (affine; and the existing ext1 rigid shards of the same 9)
  verify          K1-K6 quantities -> <root>/verify/pilot_metrics.json; overlay PNGs
Progress: <root>/PILOT_STATUS.json (and <root>/BUILD_PROGRESS.json during the builds). End: <root>/PILOT_COMPLETE.json.
On a failure the pilot stops at that stage and writes the reason; the same command resumes (finished stages and
finished subjects are skipped; partial outputs are moved aside with a time stamp, never deleted).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import datetime as dt  # noqa: E402
import fcntl  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
ME = REPO / "scripts" / "ext2_pilot_v2.py"
BUILD_SCRIPT = REPO / "scripts" / "ext2_pilot_build_v2.py"
GUARD = "--i-am-the-user-starting-a-long-job"
AFFINE_SPACE = "MNI152NLin2009cAsym_affine"
REVISION = "42a31cfb053703cd5d20620699d79d6672ba14a4"
STAGES = ["build_rigid_regress", "build_affine", "noise_floor", "select_affine", "extract", "features", "verify"]
EXPECTED_MINUTES = {"build": "about 120-130 (18 builds, 8 in parallel; the two longest subjects take 100-105 min each)",
                    "noise_floor": "about 1 if all 9 are bitwise; up to about 105 if some must be rebuilt",
                    "select_affine": "about 1", "extract": "about 6", "features": "about 2", "verify": "about 3"}


def default_cfg() -> dict:
    root = Path("/data1/test/readyneuro/ext2/pilot_v2")
    rn = "/data1/test/readyneuro/tools/ext1"
    return {
        "root": str(root), "config_path": str(root / "pilot_config.json"),
        "subjects_file": str(REPO / "artifacts" / "ext2_pilot_subjects_v1.txt"),
        "raw_root": "/data1/test/readyneuro/ext1/raw",
        "ext1_shards": "/data1/test/readyneuro/ext1/build/shards/train/native",
        "ext1_sel": str(REPO / "artifacts" / "ext1_results" / "selection"),
        "ext1_preprocess_status": "/data1/test/readyneuro/ext1/build/preprocess_status.csv",
        "ext1_emb_22373h": "/data1/test/readyneuro/embeddings/ext1_v1/readyneuro-22373h/seed42",
        "ext1_emb_dirs": ["/data1/test/readyneuro/embeddings/ext1_v1", "/data1/test/readyneuro/embeddings/ext1_v1_random_init"],
        "readyneuro_new": "/data1/test/readyneuro/sources/ReadyNeuro_ext2_v1",
        "readyneuro_orig": "/data1/test/readyneuro/sources/ReadyNeuro",
        "rn_python": f"{rn}/readyneuro_venv/bin/python", "venv_python": str(REPO / ".venv" / "bin" / "python"),
        "tools_bin": f"{rn}/bin", "templateflow": f"{rn}/templateflow", "fs_license": f"{rn}/freesurfer_license.txt",
        "hf_cache_main": "/data1/test/cache/huggingface", "hf_cache_hcpya": "/data1/test/readyneuro/ext2/hf_cache",
        "gpu": 0, "device": "cuda", "procs": 8, "noise_procs": 3,
        "limits_gib": {"build": 180, "noise_floor": 72, "select_affine": 12, "extract": 48, "features": 12, "verify": 24},
        "expected_builder_commit": "30808f39c433790f678a596236b33842b9c1fbf5",
        "expected_kernel_sha256": {"new": "efbb9a325f16472067ff54af524b37d9a5bdff0e6f93d86aa578ff7732565355",
                                   "orig": "fe16ba0f33ea93cf6ebff29fd80896f74ce2dd45426da812852eb77e2b87cacc"},
        "required_tags": ["ext2-pilot-criteria-v2", "ext2-builder-patch-v1", "ext2-pilot-prep-v2"],
        "min_free_bytes": 400 * 10**9, "n_ext1_cohort": 648,
        "models": {"affine": [["ckpt", "readyneuro-22373h/seed42"], ["random", "101"], ["ckpt", "hcpya-native/seed42"],
                              ["ckpt", "hcpya-mni/seed42"]],
                   "rigid_regress": [["ckpt", "readyneuro-22373h/seed42"]]},
        "hcpya_registry": [
            {"id": "hcpya-native/seed42", "hf_repo": "medarc/CortexMAE-ReadyNeuro", "hf_revision": REVISION,
             "file": "hcpya-native/seed42/model.safetensors",
             "sha256": "4f8d8d3fcf34d9493b2002f01666d209477223eebf97f36e844a452fad3a8457", "step": 200000},
            {"id": "hcpya-mni/seed42", "hf_repo": "medarc/CortexMAE-ReadyNeuro", "hf_revision": REVISION,
             "file": "hcpya-mni/seed42/model.safetensors",
             "sha256": "3cc3b645ae7ad5fa74702c6f30ed3090a0b639b92f3167a62776cb4467115de0", "step": 200000}],
    }


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%dT%H%M%S")


def load_cfg_arg(argv) -> dict:
    return json.loads(Path(argv[argv.index("--config") + 1]).read_text())


def keys_of(cfg) -> list[str]:
    return [k for k in Path(cfg["subjects_file"]).read_text().split() if k]


def shards_dir(cfg, level) -> Path:
    return Path(cfg["root"]) / level / "shards" / "train" / (AFFINE_SPACE if level == "affine" else "native")


def require_parent(cfg) -> None:
    st = Path(cfg["root"]) / "PILOT_STATUS.json"
    rid = os.environ.get("EXT2_PILOT_RUN_ID", "")
    if not rid or not st.exists() or json.loads(st.read_text()).get("run_id") != rid:
        sys.exit("refusing: started outside the pilot (EXT2_PILOT_RUN_ID does not match PILOT_STATUS.json)")


# ============================================================================= the scope wrapper (inside the scope)
def cgroup_dir() -> Path | None:
    try:
        line = next(l for l in Path("/proc/self/cgroup").read_text().splitlines() if l.startswith("0::"))
        return Path("/sys/fs/cgroup") / line.split("::", 1)[1].lstrip("/")
    except (OSError, StopIteration):
        return None


def cmd_scoped(argv) -> int:
    """_scoped --config C --record R --log L -- <command...>: run the command (stdout/stderr appended to L) and record
    the scope's memory.peak / memory.events / memory.max afterwards."""
    cfg = load_cfg_arg(argv)
    require_parent(cfg)
    rec_path, log = Path(argv[argv.index("--record") + 1]), Path(argv[argv.index("--log") + 1])
    cmd = argv[argv.index("--") + 1:]
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open(log, "a") as fh:
        fh.write(f"=== {now()} {shlex.join(cmd)}\n")
        fh.flush()
        rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT).returncode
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
    rec_path.parent.mkdir(parents=True, exist_ok=True)
    rec_path.write_text(json.dumps(rec, indent=1))
    return rc


# ============================================================================= orchestrator
class Pilot:
    def __init__(self, cfg: dict, use_scope: bool = True):
        self.cfg, self.root, self.use_scope = cfg, Path(cfg["root"]), use_scope
        self.status_path = self.root / "PILOT_STATUS.json"
        self.state = json.loads(self.status_path.read_text()) if self.status_path.exists() else {"stages": {}, "events": []}
        self.log_path = self.root / "logs" / "ext2_pilot_v2.log"

    def log(self, msg):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a") as f:
            f.write(f"{now()} {msg}\n")
        print(f"[ext2-pilot] {msg}", flush=True)

    def save(self):
        tmp = self.status_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.state, indent=1, default=str))
        tmp.replace(self.status_path)

    def mark(self, stage, **kw):
        self.state["stages"].setdefault(stage, {}).update(kw)
        self.state["current_stage"] = stage
        self.save()

    def done(self, stage) -> bool:
        return self.state["stages"].get(stage, {}).get("result") == "ok"

    def env(self, extra=None) -> dict:
        e = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
        e.update({"EXT2_PILOT_RUN_ID": self.state["run_id"], "PYTHONDONTWRITEBYTECODE": "1"})
        e.update(extra or {})
        return e

    def run_scoped(self, stage: str, limit_key: str, cmd: list[str], extra_env=None) -> dict:
        unit = f"ext2-pilot-{stage.replace('_', '-')}-{stamp()}"
        rec = self.root / "scopes" / f"{unit}.json"
        log = self.root / "logs" / f"{stage}.log"
        inner = [self.cfg["venv_python"], str(ME), "_scoped", "--config", self.cfg["config_path"], "--record", str(rec),
                 "--log", str(log), "--"] + cmd
        lim = self.cfg["limits_gib"][limit_key]
        full = (["systemd-run", "--user", "--scope", "--quiet", f"--unit={unit}", f"-p", f"MemoryMax={lim}G",
                 "-p", "MemorySwapMax=0", "--description=ext2-pilot-v2"] if self.use_scope else []) + inner
        self.mark(stage, started=now(), scope_unit=unit, memory_limit_gib=lim, command=shlex.join(cmd), log=str(log),
                  scope_record=str(rec), result="running")
        self.log(f"{stage}: start (scope {unit}, MemoryMax {lim} GiB, no swap); log {log}")
        t0 = time.time()
        rc = subprocess.run(full, env=self.env(extra_env), cwd=str(REPO)).returncode
        r = json.loads(rec.read_text()) if rec.exists() else {"return_code": rc, "note": "no scope record (wrapper killed?)"}
        oom = (r.get("memory.events") or {}).get("oom_kill", 0)
        ok = rc == 0 and r.get("return_code") == 0
        self.mark(stage, ended=now(), seconds=round(time.time() - t0, 1), return_code=rc, inner_return_code=r.get("return_code"),
                  memory_peak_bytes=r.get("memory.peak"), oom_kill=oom, result="ok" if ok else "failed")
        self.log(f"{stage}: rc={rc} inner={r.get('return_code')} peak={r.get('memory.peak')} oom_kill={oom} "
                 f"{round(time.time() - t0)}s")
        return {"ok": ok, "rc": rc, "record": r, "log": str(log)}

    def stop(self, stage, reason) -> int:
        self.state.update({"status": "stopped", "stopped_at_stage": stage, "reason": reason, "stopped": now()})
        self.save()
        self.log(f"STOPPED at {stage}: {reason}")
        return 2

    def tail_reason(self, log: str) -> str:
        try:
            lines = Path(log).read_text(errors="replace").splitlines()[-80:]
        except OSError:
            return ""
        keep = [l for l in lines if any(w in l for w in ("Error", "error", "FAILED", "refusing", "Traceback", "failed"))]
        return " | ".join(keep[-6:])[-900:]

    def stage_commands(self) -> dict:
        c, cp = self.cfg, self.cfg["config_path"]
        rn, py = c["rn_python"], c["venv_python"]
        cpu8 = {"OMP_NUM_THREADS": "8", "OPENBLAS_NUM_THREADS": "8", "MKL_NUM_THREADS": "8", "CUDA_VISIBLE_DEVICES": ""}
        gpu = ({"CUDA_VISIBLE_DEVICES": str(c["gpu"]), "CUDA_DEVICE_ORDER": "PCI_BUS_ID"} if c["device"] == "cuda"
               else {"CUDA_VISIBLE_DEVICES": ""})
        return {
            "build": ([rn, str(BUILD_SCRIPT), "build-stage", "--config", cp, "--levels", "rigid_regress,affine"], "build", {}),
            "noise_floor": ([rn, str(BUILD_SCRIPT), "noise-floor", "--config", cp], "noise_floor", {}),
            "select_affine": ([py, str(ME), "_stage", "select_affine", "--config", cp], "select_affine", cpu8),
            "extract": ([py, str(ME), "_stage", "extract", "--config", cp], "extract",
                        {"OMP_NUM_THREADS": "8", "OPENBLAS_NUM_THREADS": "8", "MKL_NUM_THREADS": "8", "HF_HUB_OFFLINE": "1", **gpu}),
            "features": ([py, str(ME), "_stage", "features", "--config", cp], "features", cpu8),
            "verify": ([py, str(ME), "_stage", "verify", "--config", cp], "verify", cpu8),
        }

    def levels_complete(self, level) -> bool:
        return all((shards_dir(self.cfg, level) / f"{k}.tar.done").exists() for k in keys_of(self.cfg))

    def run(self, stages=None) -> int:
        stages = stages or STAGES
        self.state.update({"run_id": uuid.uuid4().hex, "status": "running", "started": now(), "config": self.cfg["config_path"],
                           "launch": {"argv": sys.argv, "pid": os.getpid()}})
        self.state.setdefault("launches", []).append({"started": self.state["started"], "run_id": self.state["run_id"]})
        for k in ("stopped_at_stage", "reason", "stopped"):
            self.state.pop(k, None)
        self.save()
        cmds = self.stage_commands()
        self.log(f"start: run {self.state['run_id']}; stages {stages}; root {self.root}")
        for stage in stages:
            if self.done(stage):
                together = self.state["stages"][stage].get("built_together_in")
                self.log(f"{stage}: ok (built in the same scope {together})" if together and stage == "build_affine"
                         else f"{stage}: already ok, skipped")
                continue
            if stage in ("build_rigid_regress", "build_affine"):
                if self.done("build_rigid_regress") and self.done("build_affine"):
                    continue
                cmd, lk, env = cmds["build"]
                res = self.run_scoped("build_rigid_regress", lk, cmd, env)
                for lv in ("rigid_regress", "affine"):
                    st = f"build_{lv}"
                    self.mark(st, result="ok" if self.levels_complete(lv) else "failed",
                              built_together_in=self.state["stages"]["build_rigid_regress"].get("scope_unit"),
                              progress=str(self.root / "BUILD_PROGRESS.json"))
                if not (self.done("build_rigid_regress") and self.done("build_affine")):
                    return self.stop(stage, f"build failed (rc={res['rc']}); see {self.root}/build_status.csv and "
                                            f"{self.root}/<level>/logs/<key>.log; {self.tail_reason(res['log'])}")
                continue
            cmd, lk, env = cmds[stage]
            res = self.run_scoped(stage, lk, cmd, env)
            if not res["ok"]:
                return self.stop(stage, f"rc={res['rc']} inner={res['record'].get('return_code')}; log {res['log']}; "
                                        f"{self.tail_reason(res['log'])}")
        scopes = []
        for p in sorted((self.root / "scopes").glob("*.json")):
            r = json.loads(p.read_text())
            scopes.append({"unit": p.stem, "return_code": r.get("return_code"), "seconds": r.get("seconds"),
                           "memory.peak": r.get("memory.peak"), "memory.max": r.get("memory.max"),
                           "oom": (r.get("memory.events") or {}).get("oom"),
                           "oom_kill": (r.get("memory.events") or {}).get("oom_kill")})
        comp = {"completed": now(), "run_id": self.state["run_id"], "metrics": str(self.root / "verify" / "pilot_metrics.json"),
                "stages": {s: {k: self.state["stages"].get(s, {}).get(k) for k in ("result", "started", "ended", "seconds",
                                                                                      "memory_peak_bytes", "oom_kill")}
                           for s in STAGES},
                "scopes": scopes, "oom_kill_total": sum(int(s["oom_kill"] or 0) for s in scopes)}
        (self.root / "PILOT_COMPLETE.json").write_text(json.dumps(comp, indent=1))
        self.state.update({"status": "complete", "completed": comp["completed"], "current_stage": None})
        self.save()
        self.log(f"COMPLETE -> {self.root / 'PILOT_COMPLETE.json'}")
        return 0


# ============================================================================= start checks and plan
def git_tags() -> set[str]:
    return set(subprocess.run(["git", "-C", str(REPO), "tag", "-l"], capture_output=True, text=True).stdout.split())


def sha256(p: Path) -> str:
    import hashlib
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


def read_only_checks(cfg) -> list[tuple[str, bool, str]]:
    out = []
    tags = git_tags()
    for t in cfg["required_tags"]:
        out.append((f"tag {t}", t in tags, ""))
    head = subprocess.run(["git", "-C", cfg["readyneuro_new"], "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    out.append(("changed builder at the tagged commit", head == cfg["expected_builder_commit"], head))
    for which, root in (("new", cfg["readyneuro_new"]), ("orig", cfg["readyneuro_orig"])):
        p = Path(root) / "preprocess" / "openneuro.py"
        s = sha256(p) if p.exists() else ""
        out.append((f"kernel sha256 ({which})", s == cfg["expected_kernel_sha256"][which], s[:12]))
    ks = keys_of(cfg)
    out.append(("9 pilot subjects", len(ks) == 9, ",".join(ks)))
    miss = [k for k in ks if not (Path(cfg["ext1_shards"]) / f"{k}.tar.done").exists()]
    out.append(("ext1 shards of the 9 present", not miss, ",".join(miss)))
    miss = [k for k in ks if not (Path(cfg["raw_root"]) / "openneuro.org" / k.split("__")[0] / f"sub-{k.split('__', 1)[1]}").is_dir()]
    out.append(("ext1 raw of the 9 present", not miss, ",".join(miss)))
    snap = Path(cfg["hf_cache_hcpya"]) / "models--medarc--CortexMAE-ReadyNeuro" / "snapshots" / REVISION
    for e in cfg["hcpya_registry"]:
        out.append((f"weights {e['id']}", (snap / e["file"]).exists(), ""))
    snap2 = Path(cfg["hf_cache_main"]) / "models--medarc--CortexMAE-ReadyNeuro" / "snapshots" / REVISION
    for f in ("readyneuro-22373h/seed42/model.safetensors", "readyneuro-747h/seed42/model.safetensors"):
        out.append((f"weights {f.split('/model')[0]}", (snap2 / f).exists(), ""))
    free = shutil.disk_usage("/data1").free
    out.append(("/data1 free >= 400 GB", free >= cfg["min_free_bytes"], f"{free / 1e9:.0f} GB"))
    for p in (cfg["rn_python"], cfg["venv_python"]):
        out.append((f"python {p}", Path(p).exists(), ""))
    if cfg["device"] == "cuda":
        q = subprocess.run(["nvidia-smi", f"--id={cfg['gpu']}", "--query-gpu=index,name,memory.used",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True)
        used = int(q.stdout.strip().split(", ")[2]) if q.returncode == 0 and q.stdout.strip() else None
        out.append((f"GPU {cfg['gpu']} visible, < 8 GiB in use", used is not None and used < 8192, q.stdout.strip()))
    r = subprocess.run(["systemctl", "--user", "list-units", "--type=scope", "--state=running", "--plain", "--no-legend",
                        "ext2-pilot-*"], capture_output=True, text=True)
    busy = [l.split()[0] for l in r.stdout.splitlines() if l.strip()]
    out.append(("no ext2-pilot scope running", not busy, ",".join(busy)))
    same, detail = build_env_matches_ext1(cfg)
    out.append(("build env (threads, device, tools) == ext1 subject_env()", same, detail))
    return out


def build_env_matches_ext1(cfg) -> tuple[bool, str]:
    """The pilot's per-build environment against ext1's (scripts/ext1_acquisition_v1.subject_env, imported, not run)."""
    import importlib.util
    sys.path.insert(0, str(REPO / "scripts"))
    spec = importlib.util.spec_from_file_location("ext2_build_v2_envcheck", BUILD_SCRIPT)
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    import ext1_acquisition_v1 as acq
    ours, theirs = b.subject_env(cfg), acq.subject_env()
    diff = {k: (ours.get(k), theirs.get(k)) for k in b.ENV_KEYS_COMPARED_WITH_EXT1 if ours.get(k) != theirs.get(k)}
    return not diff, (json.dumps(diff) if diff else "equal: " + ",".join(b.ENV_KEYS_COMPARED_WITH_EXT1))


def print_plan(cfg, checks) -> None:
    p = Pilot.__new__(Pilot)
    p.cfg, p.root = cfg, Path(cfg["root"])
    cmds = Pilot.stage_commands(p)
    print(__doc__)
    print(f"root: {cfg['root']}\nsubjects: {keys_of(cfg)}\n")
    print("stages (command; memory limit; expected time):")
    for name, (cmd, lk, env) in cmds.items():
        e = " ".join(f"{k}={v}" for k, v in env.items())
        print(f"  {name:14s} MemoryMax={cfg['limits_gib'][lk]}G  expected: {EXPECTED_MINUTES[name]} min\n      {e} {shlex.join(cmd)}")
    print("\nstart checks (read-only now; repeated at the start):")
    for name, ok, detail in checks:
        print(f"  [{'ok' if ok else 'NO'}] {name} {detail}")
    print(f"\nnot started: the user adds {GUARD}. Nothing was written.")


def main_launch(argv) -> int:
    cfg = default_cfg()
    checks = read_only_checks(cfg)
    if GUARD not in argv:
        print_plan(cfg, checks)
        return 0
    bad = [(n, d) for n, ok, d in checks if not ok]
    if bad:
        print(f"[ext2-pilot] refusing to start: {bad}", flush=True)
        return 2
    return start(cfg, checks)


def start(cfg: dict, checks: list) -> int:
    """After the guard and the read-only checks: scope probe, lock, config file, then the stages."""
    probe = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "-p", "MemoryMax=256M", "-p", "MemorySwapMax=0",
                            "/bin/true"], capture_output=True, text=True)
    if probe.returncode != 0:
        print(f"[ext2-pilot] refusing to start: a memory-limited user scope cannot be created: {probe.stderr[:300]}", flush=True)
        return 2
    root = Path(cfg["root"])
    root.mkdir(parents=True, exist_ok=True)
    lock = open(root / "pilot.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("[ext2-pilot] refusing: another pilot process holds the lock", flush=True)
        return 2
    Path(cfg["config_path"]).write_text(json.dumps(cfg, indent=1))
    pilot = Pilot(cfg)
    pilot.state.setdefault("start_checks", []).append({"time": now(), "checks": [list(c) for c in checks]})
    return pilot.run()


# ============================================================================= stages run inside their scope (.venv)
def stage_select_affine(cfg) -> int:
    sys.path.insert(0, str(REPO / "scripts"))
    import b31_posthoc_q5_v1 as q5
    import ext1_analysis_v4 as e4

    root = Path(cfg["root"])
    out = root / "selection_affine"
    if out.exists():
        dest = out.with_name(f"selection_affine.incomplete_{stamp()}")
        shutil.move(str(out), str(dest))
        print(f"[select_affine] previous partial output moved to {dest}", flush=True)
    sd = shards_dir(cfg, "affine")
    manifest = {}
    for p in sorted((root / "affine" / "work").glob("*/results/subjects.json")):
        for it in json.loads(p.read_text())["items"]:
            manifest[it["key"]] = {"runs": it["sources"]["runs"], "shard": it["key"]}
    bases = []
    for k in sorted(keys_of(cfg)):
        st, lab = k.split("__", 1)
        sub = f"sub-{lab}"
        bases.append({"study": st, "subject": sub, "shard": k, "ranking_sha256": e4.h(f"{st}|{sub}|ext1"), "rank_within_study": ""})
    t0 = time.time()
    rows, c18, c16, excluded, qc = e4.select_subjects(bases, manifest, sd, "ext1",
                                                      available=lambda b: (sd / f"{b['shard']}.tar.done").exists()
                                                      and b["shard"] in manifest, keep_qc=True)
    out.mkdir(parents=True)
    q5.write_csv(out / "final_runs.csv", rows, q5.RUN_COLUMNS)
    q5.write_csv(out / "final_clips_k18.csv", c18, q5.CLIP_COLUMNS)
    q5.write_csv(out / "final_clips_k16.csv", c16, q5.CLIP_COLUMNS)
    q5.write_csv(out / "excluded.csv", excluded, ["study", "subject", "shard", "ranking_sha256", "rank_within_study", "reason"])
    qc_clean = {}
    for shard, (s, runs) in qc.items():
        qc_clean[shard] = {"subject": {k: v for k, v in s.items() if k not in ("age", "sex")},
                           "runs": [{k: r.get(k) for k in ("run_key", "rest_class", "stored_frames", "selected_by_rule",
                                                            "eligible_plain_rest")} for r in runs]}
    res = {"created": now(), "seconds": round(time.time() - t0, 1), "n_subjects": len(bases), "n_included": len(rows),
           "n_excluded": len(excluded), "excluded": [{k: e[k] for k in ("shard", "reason")} for e in excluded],
           "rules": "ext1_analysis_v4.select_subjects (frozen qc_subject + select_rows, cohort 'ext1', ext1 ranking hash)",
           "qc": qc_clean}
    (out / "selection.json").write_text(json.dumps(res, indent=1, default=str))
    print(f"[select_affine] included {len(rows)} of {len(bases)}; excluded {res['excluded']}", flush=True)
    return 0


def rigid_plan(cfg):
    sys.path.insert(0, str(REPO / "scripts"))
    import b31_posthoc_q5_v1 as q5
    runs, k18, k16 = q5.plan_from(Path(cfg["ext1_sel"]), "ext1")
    ks = set(keys_of(cfg))
    runs = [r for r in runs if r["shard"] in ks]
    return runs, {k: v for k, v in k18.items() if k in ks}, {k: v for k, v in k16.items() if k in ks}


def affine_plan(cfg):
    sys.path.insert(0, str(REPO / "scripts"))
    import b31_posthoc_q5_v1 as q5
    return q5.plan_from(Path(cfg["root"]) / "selection_affine", "ext1")


class CpuShim:
    """Rehearsal only (cfg device == "cpu"): lets the frozen GPU extraction main() run on the CPU."""

    def __enter__(self):
        import torch
        self.torch = torch
        self.saved = (torch.device, torch.cuda.reset_peak_memory_stats, torch.cuda.max_memory_allocated,
                      torch.cuda.get_device_properties)
        import contextlib
        self.saved2 = (torch.autocast, torch.cuda.is_available)
        real = torch.device
        torch.device = lambda spec, *a: real("cpu") if str(spec).startswith("cuda") else real(spec, *a)
        torch.cuda.reset_peak_memory_stats = lambda *a, **k: None
        torch.cuda.max_memory_allocated = lambda *a, **k: 0
        torch.cuda.get_device_properties = lambda *a, **k: type("P", (), {"name": "cpu (rehearsal)"})()
        torch.autocast = lambda *a, **k: contextlib.nullcontext()     # float32 on the CPU; no CUDA call
        torch.cuda.is_available = lambda: False
        return self

    def __exit__(self, *exc):
        t = self.torch
        t.device, t.cuda.reset_peak_memory_stats, t.cuda.max_memory_allocated, t.cuda.get_device_properties = self.saved
        t.autocast, t.cuda.is_available = self.saved2
        return False


class OsProxy:
    """Rehearsal only: what the frozen extraction module sees as `os`; its environ says CUDA_VISIBLE_DEVICES=1 (the
    frozen check) while the real process environment keeps no GPU visible."""

    def __init__(self):
        self.environ = {**os.environ, "CUDA_VISIBLE_DEVICES": "1"}

    def __getattr__(self, name):
        return getattr(os, name)


def stage_extract_one(cfg, level: str, kind: str, ident: str) -> int:
    sys.path.insert(0, str(REPO / "scripts"))
    import b31_extract_13ckpt_v2 as wrap
    import b31_extract_embeddings as ex
    import ext1_analysis_v4 as e4

    root = Path(cfg["root"])
    plan = affine_plan(cfg) if level == "affine" else rigid_plan(cfg)
    if cfg["device"] == "cuda":
        info = e4.present_to_frozen_guard(e4.gpu_info())
        shim = None
    else:
        if os.environ.get("CUDA_VISIBLE_DEVICES", None) != "":
            sys.exit("rehearsal on the CPU needs CUDA_VISIBLE_DEVICES='' (no GPU visible)")
        ex.os = OsProxy()                                   # the frozen main() checks CUDA_VISIBLE_DEVICES == "1"
        info = {"physical_gpu_index": None, "device_name": "cpu (rehearsal)", "note": "rehearsal on CPU"}
        shim = CpuShim()
    pre_root, rnd_root = root / "embeddings" / level, root / "embeddings" / f"{level}_random_init"
    ex.SHARDS, ex.qa_clips, ex.frozen_plan = shards_dir(cfg, level), e4.ext1_qa_clips, (lambda: plan)
    wrap.gpu_info = lambda: info
    wrap.EMBED_ROOT, wrap.RANDOM_ROOT, ex.EMBED_ROOT = pre_root, rnd_root, pre_root
    base_registry = wrap.registry
    wrap.registry = lambda: base_registry() + list(cfg["hcpya_registry"])
    ex.HF_CACHE = Path(cfg["hf_cache_hcpya"] if ident.startswith("hcpya") else cfg["hf_cache_main"])
    t0 = time.time()
    try:
        if shim:
            shim.__enter__()
        with e4.ShardCacheRelease() as rel:
            res = wrap.run_checkpoint(ident) if kind == "ckpt" else wrap.run_random_init(int(ident))
    finally:
        if shim:
            shim.__exit__(None, None, None)
    out_dir = (pre_root / ident) if kind == "ckpt" else (rnd_root / f"seed{ident}" / wrap.ARCH_CKPT)
    after = e4.post_run_uuid() if cfg["device"] == "cuda" else ""
    cuda_init = None
    if cfg["device"] != "cuda":
        import torch
        cuda_init = bool(torch.cuda.is_initialized())
    rec = {"level": level, "kind": kind, "id": ident, "wall_seconds": round(time.time() - t0, 1), "n_subjects": len(plan[0]),
           "cuda_initialized_in_rehearsal": cuda_init,
           "result": res, "hf_cache": str(ex.HF_CACHE), "shards": str(ex.SHARDS), "post_run_torch_uuid": after,
           "pages_released": rel.n_released, **info}
    if out_dir.exists():
        (out_dir / "ext2_run.json").write_text(json.dumps(rec, indent=1, default=str))
    print(f"[extract] {level} {kind}:{ident} {res} {rec['wall_seconds']}s", flush=True)
    if after and info.get("torch_uuid") and after != info.get("torch_uuid"):
        sys.exit("GPU changed during the run")
    return 0 if str(res.get("status", "")).startswith(("ran (rc=0)", "skipped (complete)")) else 1


def stage_extract(cfg) -> int:
    rcs = {}
    for level in ("rigid_regress", "affine"):
        for kind, ident in cfg["models"][level]:
            tag = f"{level}:{kind}:{ident}"
            print(f"[extract] {tag} start {now()}", flush=True)
            rcs[tag] = subprocess.run([sys.executable, str(ME), "_stage", "extract-one", "--config", cfg["config_path"],
                                       "--level", level, "--model", f"{kind}:{ident}"]).returncode
            print(f"[extract] {tag} end {now()} rc={rcs[tag]}", flush=True)
            if rcs[tag] != 0:
                print(f"[extract] FAILED {tag}; stopping the stage", flush=True)
                return 1
    print("[extract] DONE", flush=True)
    return 0


def coarse(img, brain, n):
    import numpy as np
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


def dense_candidates(plan, sdir: Path) -> dict:
    """Mean image and temporal-SD image of the selected run (shard mean.npy / std.npy x scale, put back on the 2 mm grid
    with bold_idx) on 6^3 / 12^3 / 24^3 cells (the feasibility timing function). Only bold_shape is taken from the
    bundle json; no other key is kept."""
    import io
    import tarfile

    import numpy as np
    runs, _, _ = plan
    out = {}
    for r in runs:
        key, path = r["shard"], sdir / f"{r['shard']}.tar"
        with tarfile.open(path, "r:") as t:
            mem = {m.name: m for m in t.getmembers()}
            npy = lambda n: np.load(io.BytesIO(t.extractfile(mem[n]).read()), allow_pickle=False)  # noqa: E731
            shape = tuple(json.loads(t.extractfile(mem[f"{key}.json"]).read())["bold_shape"])
            idx = npy(f"{key}.bold_idx.npy")
            meta = json.loads(t.extractfile(mem[f"{r['run_key']}.json"]).read())
            mu = npy(f"{r['run_key']}.mean.npy").astype(np.float32) * np.float32(meta["mean_scale"])
            sd = npy(f"{r['run_key']}.std.npy").astype(np.float32) * np.float32(meta["std_scale"])
        n_vox = int(np.prod(shape))
        brain = np.zeros(n_vox, bool)
        brain[idx] = True
        brain = brain.reshape(shape)
        for name, vals in (("mean", mu), ("sd", sd)):
            dense = np.zeros(n_vox, np.float32)
            dense[idx] = vals
            dense = dense.reshape(shape)
            for n in (6, 12, 24):
                out[f"{key}__{name}_{n}"] = coarse(dense, brain, n)
    return out


def stage_features(cfg) -> int:
    import numpy as np
    sys.path.insert(0, str(REPO / "scripts"))
    import ext1_analysis_v4 as e4

    root = Path(cfg["root"]) / "features"
    if root.exists():
        dest = root.with_name(f"features.incomplete_{stamp()}")
        shutil.move(str(root), str(dest))
    for level, plan, sdir in (("affine", affine_plan(cfg), shards_dir(cfg, "affine")),
                              ("rigid_existing", rigid_plan(cfg), Path(cfg["ext1_shards"]))):
        t0 = time.time()
        order, f = e4.compute_features(plan, sdir)
        d = root / level
        d.mkdir(parents=True)
        for k in ("D2", "Q1_absolute", "Q1_normalized"):
            np.save(d / f"{k}.npy", f[k])
        with open(d / "subject_order.csv", "w", newline="") as fh:
            csv.writer(fh, lineterminator="\n").writerows([("study", "subject"), *order])
        dense = dense_candidates(plan, sdir)
        np.savez(d / "dense_candidates.npz", **dense)
        qc = {"n_subjects": len(order), "patches_out_of_abs_range": f["patches_out_of_abs_range"],
              "seconds": round(time.time() - t0, 1),
              "finite": {k: bool(np.isfinite(f[k]).all()) for k in ("D2", "Q1_absolute", "Q1_normalized")},
              "dense_finite": bool(all(np.isfinite(v).all() for v in dense.values())), "dense_n_arrays": len(dense)}
        (d / "features_qc.json").write_text(json.dumps(qc, indent=1))
        print(f"[features] {level}: {qc}", flush=True)
    return 0


# ============================================================================= verify (.venv) -> pilot_metrics.json
def decode_pairs(path_a: Path, path_b: Path):
    """Max |bold_values_a - bold_values_b| over runs with the same key, and the patch-centre sets (fmrifm decode)."""
    import numpy as np
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import ShardReader, build_sampler
    sampler = build_sampler(parse_config(["--config", str(REPO / "configs/model.yaml")]))
    reader = ShardReader()

    def runs_and_centres(p):
        it = iter(reader.sample_stream(str(p)))
        bundle = reader.decode_sample(next(it))
        cen = {tuple(map(float, c)) for c in np.asarray(sampler.build_layout(bundle).bold_centers, np.float64)}
        return it, cen
    ia, ca = runs_and_centres(path_a)
    ib, cb = runs_and_centres(path_b)
    va = {d["__key__"]: d["bold_values"] for d in map(reader.decode_sample, ia)}
    dmax, keys_equal = 0.0, True
    vb_keys = []
    for d in map(reader.decode_sample, ib):
        k = d["__key__"]
        vb_keys.append(k)
        if k not in va or va[k].shape != d["bold_values"].shape:
            keys_equal = False
            continue
        dmax = max(dmax, float(np.abs(va[k].astype(np.float64) - d["bold_values"].astype(np.float64)).max()))
    keys_equal = keys_equal and set(vb_keys) == set(va)
    return {"max_abs_diff": dmax if keys_equal else None, "run_keys_equal": keys_equal, "patch_sets_equal": ca == cb,
            "n_patches": [len(ca), len(cb)]}


def _shard_layout_and_runs(path: Path, reader, sampler, keep_runs: bool):
    it = iter(reader.sample_stream(str(path)))
    bundle = reader.decode_sample(next(it))
    if bundle.get("_kind") != "bundle":
        raise ValueError(f"{path}: first sample is not a bundle")
    layout = sampler.build_layout(bundle)
    runs = {}
    if keep_runs:
        for s in it:
            d = reader.decode_sample(s)
            runs[d["__key__"]] = d["bold_values"]
        it = None
    return layout, runs, it


def compare_patches(path_x: Path, path_ref: Path, chunk: int = 64) -> dict:
    """Definitions v2, 1-2: patch sets (by bold_centers, world mm) of x and ref; P = size of the symmetric difference;
    Jaccard; M = max |x - ref| over the COMMON patches of the run values gathered into patches by
    layout.bold_grid.gather (bold_rows voxels; 0 at masked-out positions; before per-frame standardisation and clipping),
    over all runs and frames. M is None (not defined) if the run keys or a run's frame count differ."""
    import numpy as np
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import ShardReader, build_sampler
    sampler = build_sampler(parse_config(["--config", str(REPO / "configs/model.yaml")]))
    reader = ShardReader()
    lx, rx, _ = _shard_layout_and_runs(path_x, reader, sampler, keep_runs=True)
    lr, _, it = _shard_layout_and_runs(path_ref, reader, sampler, keep_runs=False)
    cx = [tuple(map(float, c)) for c in np.asarray(lx.bold_centers, np.float64)]
    cr = [tuple(map(float, c)) for c in np.asarray(lr.bold_centers, np.float64)]
    sx, sr = set(cx), set(cr)
    common = sorted(sx & sr)
    px, pr = {c: i for i, c in enumerate(cx)}, {c: i for i, c in enumerate(cr)}
    ix = np.array([px[c] for c in common], dtype=np.int64)
    ir = np.array([pr[c] for c in common], dtype=np.int64)
    union = sx | sr
    out = {"P": len(sx ^ sr), "jaccard": (len(common) / len(union)) if union else 1.0, "n_patches_x": len(sx),
           "n_patches_ref": len(sr), "n_common": len(common)}
    defined, seen, m = True, set(), 0.0
    for s in it:
        d = reader.decode_sample(s)
        k, vr = d["__key__"], d["bold_values"]
        seen.add(k)
        if k not in rx or rx[k].shape[1] != vr.shape[1]:
            defined = False
            continue
        vx = rx[k]
        if len(common) == 0:
            continue
        ax = np.asarray(vx[lx.bold_rows], np.float32)
        ar = np.asarray(vr[lr.bold_rows], np.float32)
        for f0 in range(0, vx.shape[1], chunk):
            gx = lx.bold_grid.gather(ax[:, f0:f0 + chunk].T, ix)
            gr = lr.bold_grid.gather(ar[:, f0:f0 + chunk].T, ir)
            if gx.size:
                m = max(m, float(np.abs(gx.astype(np.float64) - gr.astype(np.float64)).max()))
    if seen != set(rx):
        defined = False
    out.update({"M": m if defined else None, "run_keys_and_frames_equal": defined})
    return out


def _bitwise(path_a: Path, path_b: Path, key: str) -> dict:
    import importlib.util
    spec = importlib.util.spec_from_file_location("ext2_build_v2_k1", BUILD_SCRIPT)
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    return b.compare_k1(path_a, path_b, key)


def k1_v2(k1: dict, new_dir: Path, existing_dir: Path, rerun_dir: Path) -> dict:
    """K1 v2 (criteria v2; definitions v2 1-1, 1-2). k1 = noise_floor/k1_bitwise.json (the 1-1 comparison).
    result: "a" | "b" | "c" | None (a rebuilt subject's shard is missing -> not computable)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("ext2_build_v2_rule", BUILD_SCRIPT)
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    mism = sorted(k1["mismatching"])
    out = {"definition": "artifacts/ext2_pilot_metric_definitions_v2.md 1-1, 1-2", "n_bitwise": k1["n_bitwise"],
           "n_subjects": k1.get("n_subjects"), "mismatching": mism,
           "bitwise_1_1": {s["key"]: {x: s.get(x) for x in ("bitwise", "member_names_equal", "differing_members", "bundle_json",
                                                            "new_sha256", "existing_sha256", "error")} for s in k1["subjects"]}}
    if not mism:
        out.update({"result": "a", "rebuilt": [], "per_subject": {}})
        return out
    rebuilt = b.rebuild_targets(mism)
    if rebuilt != list(k1.get("rebuilt_with_unchanged_builder", rebuilt)):
        out.update({"result": None, "error": f"rebuilt {k1.get('rebuilt_with_unchanged_builder')} != rule {rebuilt}"})
        return out
    per, missing = {}, []
    for k in mism:
        new, ex = new_dir / f"{k}.tar", existing_dir / f"{k}.tar"
        cn = compare_patches(new, ex)
        r = {"rebuilt": k in rebuilt, "D": cn["M"], "P_D": cn["P"], "jaccard": cn["jaccard"],
             "n_patches_new": cn["n_patches_x"], "n_patches_existing": cn["n_patches_ref"], "n_common": cn["n_common"],
             "jaccard_ok": cn["jaccard"] >= 0.99}
        if k in rebuilt:
            rr = rerun_dir / f"{k}.tar"
            if not Path(str(rr) + ".done").exists():
                missing.append(k)
                r["error"] = "rerun shard missing"
            else:
                cf = compare_patches(rr, ex)
                bw = _bitwise(new, rr, k)
                cnr = compare_patches(new, rr)
                b2 = (r["D"] is not None and cf["M"] is not None and r["D"] <= 2 * cf["M"] and r["P_D"] <= 2 * cf["P"])
                r.update({"F": cf["M"], "P_F": cf["P"], "jaccard_rerun_existing": cf["jaccard"],
                          "b1_new_vs_rerun_bitwise": bool(bw["bitwise"]), "new_vs_rerun_differing_members": bw.get("differing_members"),
                          "new_vs_rerun_max_abs": cnr["M"], "new_vs_rerun_P": cnr["P"], "b2": bool(b2)})
                r["satisfied_by"] = "b1" if r["b1_new_vs_rerun_bitwise"] else ("b2" if b2 else None)
        per[k] = r
    i_ok = all(per[k].get("satisfied_by") for k in rebuilt)
    ii_ok = all(per[k]["jaccard_ok"] for k in mism)
    out.update({"rebuilt": rebuilt, "per_subject": per, "i_all_rebuilt_b1_or_b2": i_ok, "ii_all_mismatching_jaccard_ge_0.99": ii_ok,
                "result": None if missing else ("b" if (i_ok and ii_ok) else "c"), "missing_rerun": missing})
    return out


def schema_check(cfg, key: str) -> dict:
    import tarfile
    from fmrifm.pretrain_data import ShardReader
    p = shards_dir(cfg, "affine") / f"{key}.tar"
    r = {"key": key, "done": Path(str(p) + ".done").exists()}
    try:
        reader = ShardReader()
        n, first_kind, meta = 0, None, None
        for s in reader.sample_stream(str(p)):
            d = reader.decode_sample(s)
            if n == 0:
                first_kind = d.get("_kind")
                meta = json.loads(s["json"])
            n += 1
        r.update({"decoded_samples": n, "first_is_bundle": first_kind == "bundle",
                  "schema_version": meta.get("schema_version"), "space": meta.get("space"), "bold_shape": meta.get("bold_shape"),
                  "label_keys_present": [k for k in ("age", "sex") if k in meta]})
        def suffixes(tp, k):
            with tarfile.open(tp) as t:
                names = t.getnames()
            b = sorted({n[len(k) + 1:] for n in names if n.startswith(k + ".")})
            rr = sorted({n.split(".", 1)[1] for n in names if n.startswith(k + "__")})
            return b, rr
        ba, ra = suffixes(p, key)
        bb, rb = suffixes(Path(cfg["ext1_shards"]) / f"{key}.tar", key)
        r.update({"bundle_member_suffixes_equal_ext1": ba == bb, "run_member_suffixes_equal_ext1": ra == rb})
        ext1_ver = None
        with tarfile.open(Path(cfg["ext1_shards"]) / f"{key}.tar") as t:
            ext1_ver = json.loads(t.extractfile(t.getmember(f"{key}.json")).read()).get("schema_version")
        r["ext1_schema_version"] = ext1_ver
        r["ok"] = (r["done"] and r["first_is_bundle"] and r["schema_version"] == ext1_ver == 3 and r["space"] == AFFINE_SPACE
                   and r["bold_shape"] == [97, 115, 97] and ba == bb and ra == rb)
    except Exception as exc:  # noqa: BLE001
        r.update({"ok": False, "error": f"{type(exc).__name__}: {exc}"[:400]})
    return r


def embedding_check(cfg, level, kind, ident, plan, ref_files: dict) -> dict:
    import numpy as np
    root = Path(cfg["root"])
    out_dir = (root / "embeddings" / level / ident) if kind == "ckpt" else \
        (root / "embeddings" / f"{level}_random_init" / f"seed{ident}" / "readyneuro-747h/seed42")
    runs, k18, k16 = plan
    by = {r["shard"]: r for r in runs}
    per = {}
    for k in keys_of(cfg):
        z, q = out_dir / "clips" / f"{k}.npz", out_dir / "clips" / f"{k}.qc.json"
        if k not in by or not z.exists() or not q.exists():
            per[k] = {"ok": False, "reason": "not selected" if k not in by else "output missing"}
            continue
        a = np.load(z)
        qc = json.loads(q.read_text())
        n_rows = len({int(c["block_index"]) for c in k18[k]} | {int(c["block_index"]) for c in k16[k]})
        npat = int(by[k]["cortical_patches"])
        shapes_ok = (set(a.files) == set(ref_files.get(k, a.files)) and a["mean1024"].shape == (n_rows, 1024)
                     and a["temporal4096"].shape == (n_rows, 4096) and a["meansd2048"].shape == (n_rows, 2048))
        clip_ok = all(c["output_shape"] == [4, npat, 1024] and c["n_nan"] == 0 and c["n_inf"] == 0 and c["pooled_finite"]
                      for c in qc["clips"])
        finite = all(np.isfinite(a[f]).all() for f in a.files if a[f].dtype.kind == "f")
        per[k] = {"ok": bool(shapes_ok and clip_ok and finite), "rows": n_rows, "patches": npat, "shapes_ok": bool(shapes_ok),
                  "clips_ok": bool(clip_ok), "finite": bool(finite)}
    return {"model": f"{kind}:{ident}", "dir": str(out_dir), "complete": (out_dir / "extraction_run.json").exists(),
            "ok": all(v["ok"] for v in per.values()) and (out_dir / "extraction_run.json").exists(), "subjects": per}


def cv(x):
    import numpy as np
    x = np.asarray([v for v in x if v is not None], np.float64)
    return float(x.std(ddof=1) / x.mean()) if len(x) > 1 and x.mean() != 0 else None


def journal_oomd(since: str) -> dict:
    r = subprocess.run(["journalctl", "--since", since.replace("T", " ")[:19], "-u", "systemd-oomd", "-o", "cat", "--no-pager"],
                       capture_output=True, text=True)
    txt = (r.stdout or "") + (r.stderr or "")
    readable = r.returncode == 0 and "insufficient permissions" not in txt.lower() and "no journal files" not in txt.lower()
    kills = [l for l in (r.stdout or "").splitlines() if "Killed" in l]
    return {"readable": readable, "n_kill_lines": len(kills), "kill_lines": kills[:10], "note": txt[:300] if not readable else ""}


def stage_verify(cfg) -> int:
    import numpy as np
    root = Path(cfg["root"])
    env = {**os.environ}
    g = subprocess.run([cfg["rn_python"], str(BUILD_SCRIPT), "geometry", "--config", cfg["config_path"]], env=env)
    if g.returncode != 0:
        print("[verify] geometry failed", flush=True)
        return 1
    geo = json.loads((root / "verify" / "geometry_metrics.json").read_text())
    ks = keys_of(cfg)
    m = {"created": now(), "definitions": "artifacts/ext2_pilot_metric_definitions_v2.md", "subjects": ks}

    # K1
    k1 = json.loads((root / "noise_floor" / "k1_bitwise.json").read_text())
    k1b = k1_v2(k1, shards_dir(cfg, "rigid_regress"), Path(cfg["ext1_shards"]),
                root / "noise_floor" / "shards" / "train" / "native")
    m["K1"] = k1b

    # K2, K5
    G = geo["levels"]
    m["K2"] = {"per_subject": {k: {"det_T1_to_template": G["affine"][k].get("det_T1_to_template"),
                                    "det_from_lta": G["affine"][k].get("det_from_lta"), "lta_type": G["affine"][k].get("lta_type"),
                                    "V_out_mm3": G["affine"][k].get("V_out_mm3"), "V_native_mm3": G["affine"][k].get("V_native_mm3"),
                                    "volume_ratio_minus_1": G["affine"][k].get("volume_ratio_minus_1"),
                                    "dice_affine": G["affine"][k].get("dice"), "dice_rigid": G["rigid_regress"][k].get("dice"),
                                    "otsu_tau_affine": G["affine"][k].get("otsu_tau"), "otsu_tau_rigid": G["rigid_regress"][k].get("otsu_tau"),
                                    "ok_affine": G["affine"][k].get("ok"), "ok_rigid": G["rigid_regress"][k].get("ok"),
                                    "error": G["affine"][k].get("error") or G["rigid_regress"][k].get("error")} for k in ks},
               "rigid_det_T1_to_template": {k: G["rigid_regress"][k].get("det_T1_to_template") for k in ks},
               "V_out_rigid_mm3": {k: G["rigid_regress"][k].get("V_out_mm3") for k in ks},
               "CV_V_out_affine": cv([G["affine"][k].get("V_out_mm3") for k in ks]),
               "CV_V_out_rigid": cv([G["rigid_regress"][k].get("V_out_mm3") for k in ks])}
    m["K5"] = {"coverage_selected_run_affine": {k: G["affine"][k].get("coverage_selected_run") for k in ks},
               "coverage_selected_run_rigid": {k: G["rigid_regress"][k].get("coverage_selected_run") for k in ks},
               "coverage_all_runs_affine": {k: G["affine"][k].get("coverage_all_runs") for k in ks},
               "coverage_all_runs_rigid": {k: G["rigid_regress"][k].get("coverage_all_runs") for k in ks}}
    m["K5"]["n_failing_affine"] = sum(1 for v in m["K5"]["coverage_selected_run_affine"].values() if v is None or v < 0.60)

    # K3
    sel = json.loads((root / "selection_affine" / "selection.json").read_text())
    aplan, rplan = affine_plan(cfg), rigid_plan(cfg)
    ref_files = {}
    for k in ks:
        p = Path(cfg["ext1_emb_22373h"]) / "clips" / f"{k}.npz"
        if p.exists():
            ref_files[k] = np.load(p).files
    emb = [embedding_check(cfg, "affine", kind, ident, aplan, ref_files) for kind, ident in cfg["models"]["affine"]]
    d = {}
    rr = root / "embeddings" / "rigid_regress" / "readyneuro-22373h/seed42" / "clips"
    for k in ks:
        a, b = rr / f"{k}.npz", Path(cfg["ext1_emb_22373h"]) / "clips" / f"{k}.npz"
        if not (a.exists() and b.exists()):
            d[k] = {"bitwise": False, "reason": "missing"}
            continue
        za, zb = np.load(a), np.load(b)
        same = set(za.files) == set(zb.files)
        diffs = {}
        for f in zb.files:
            if f in za.files:
                eq = za[f].dtype == zb[f].dtype and za[f].shape == zb[f].shape and np.array_equal(za[f], zb[f])
                same = same and eq
                if not eq and za[f].shape == zb[f].shape and za[f].dtype.kind in "fiub":
                    diffs[f] = float(np.abs(za[f].astype(np.float64) - zb[f].astype(np.float64)).max())
        d[k] = {"bitwise": bool(same), "max_abs_diff": diffs}
    m["K3"] = {"a_schema": {k: schema_check(cfg, k) for k in ks},
               "b_select": {"n_included": sel["n_included"], "n_excluded": sel["n_excluded"], "excluded": sel["excluded"]},
               "c_extract": emb, "d_rigid_regress_vs_ext1_22373h": d,
               "rigid_regress_extraction_complete": (root / "embeddings" / "rigid_regress" / "readyneuro-22373h/seed42" /
                                                     "extraction_run.json").exists()}

    # K4
    fa = root / "features" / "affine"
    fq = json.loads((fa / "features_qc.json").read_text())
    tr = {k: all((root / "affine" / "transforms" / k / n).exists() and (root / "affine" / "transforms" / k / n).stat().st_size > 0
                 for n in ("t1_to_mni.lta", "t1_to_mni.mat")) for k in ks}
    m["K4"] = {"features_affine": fq, "features_rigid_existing": json.loads((root / "features" / "rigid_existing" / "features_qc.json").read_text()),
               "transforms_saved": tr}

    # K6
    scopes = []
    for p in sorted((root / "scopes").glob("*.json")):
        r = json.loads(p.read_text())
        scopes.append({"unit": p.stem, "return_code": r.get("return_code"), "memory.peak": r.get("memory.peak"),
                       "oom_kill": (r.get("memory.events") or {}).get("oom_kill"), "oom": (r.get("memory.events") or {}).get("oom")})
    status = json.loads((root / "PILOT_STATUS.json").read_text())
    first_start = (status.get("launches") or [{}])[0].get("started", status.get("started"))
    import shutil as _sh
    free = _sh.disk_usage(cfg["root"]).free
    ext1_total = sum(p.stat().st_size for p in Path(cfg["ext1_shards"]).glob("*.tar"))
    n9_aff = sum((shards_dir(cfg, "affine") / f"{k}.tar").stat().st_size for k in ks if (shards_dir(cfg, "affine") / f"{k}.tar").exists())
    n9_ext = sum((Path(cfg["ext1_shards"]) / f"{k}.tar").stat().st_size for k in ks)
    tdirs = [sum(f.stat().st_size for f in (root / "affine" / "transforms" / k).rglob("*") if f.is_file())
             for k in ks if (root / "affine" / "transforms" / k).exists()]
    emb_bytes = sum(f.stat().st_size for dd in cfg["ext1_emb_dirs"] for f in Path(dd).rglob("*") if f.is_file())
    S = ext1_total * (n9_aff / n9_ext) if n9_ext else None
    X = (sum(tdirs) / len(tdirs)) * cfg["n_ext1_cohort"] if tdirs else None
    C = (S + X + emb_bytes) if S is not None and X is not None else None
    m["K6"] = {"a_scopes_before_verify": scopes, "a_journal_oomd": journal_oomd(first_start),
               "b_capacity": {"S_shards_648": S, "X_transforms_648": X, "E_embeddings": emb_bytes, "C_total": C,
                              "ext1_shards_total": ext1_total, "affine_9_shards": n9_aff, "ext1_9_shards": n9_ext,
                              "free_bytes_at_verify": free, "limit_0.8_free": 0.8 * free}}

    # report-only (B3)
    ext1_rows = {r["shard"]: r for r in csv.DictReader(open(Path(cfg["ext1_sel"]) / "final_runs.csv")) if r["shard"] in set(ks)}
    aff_rows = {r["shard"]: r for r in csv.DictReader(open(root / "selection_affine" / "final_runs.csv"))}
    def clips(path):
        out = {}
        for c in csv.DictReader(open(path)):
            out.setdefault(c["shard"], []).append(int(c["block_index"]))
        return out
    e18, e16 = clips(Path(cfg["ext1_sel"]) / "final_clips_k18.csv"), clips(Path(cfg["ext1_sel"]) / "final_clips_k16.csv")
    a18, a16 = clips(root / "selection_affine" / "final_clips_k18.csv"), clips(root / "selection_affine" / "final_clips_k16.csv")
    sel_cmp = {}
    for k in ks:
        e, a = ext1_rows.get(k), aff_rows.get(k)
        sel_cmp[k] = None if a is None else {
            "run_same": e["run_key"] == a["run_key"], "frames": [e["frames"], a["frames"]],
            "candidate_blocks_M": [e["candidate_blocks_M"], a["candidate_blocks_M"]],
            "k18_same": sorted(e18.get(k, [])) == sorted(a18.get(k, [])), "k16_same": sorted(e16.get(k, [])) == sorted(a16.get(k, [])),
            "run_rigid": e["run_key"].split("__")[-1], "run_affine": a["run_key"].split("__")[-1]}
    patches = {"rigid_ext1": {k: int(ext1_rows[k]["cortical_patches"]) for k in ks},
               "affine": {k: (int(aff_rows[k]["cortical_patches"]) if k in aff_rows else None) for k in ks}}
    patches["cv_rigid"] = cv(list(patches["rigid_ext1"].values()))
    patches["cv_affine"] = cv(list(patches["affine"].values()))
    d2r, d2a = np.load(root / "features" / "rigid_existing" / "D2.npy"), np.load(fa / "D2.npy")
    names = ["n_patches", "coord_mean_x", "coord_mean_y", "coord_mean_z", "coord_sd_x", "coord_sd_y", "coord_sd_z"]
    coord = {"rows_order": "features/<level>/subject_order.csv",
             "rigid_existing": {n: d2r[:, 11 + i].tolist() for i, n in enumerate(names)},
             "affine": {n: d2a[:, 11 + i].tolist() for i, n in enumerate(names)}}
    coord["cv"] = {lv: {n: cv(v) if n in ("n_patches",) or "sd" in n else None for n, v in coord[lv].items()}
                   for lv in ("rigid_existing", "affine")}
    coord["sd_across_subjects"] = {lv: {n: float(np.std(v, ddof=1)) for n, v in coord[lv].items()} for lv in ("rigid_existing", "affine")}
    recs = {}
    for lv in ("rigid_regress", "affine", "noise_floor"):
        for p in sorted((root / lv / "build_records").glob("*.json")):
            r = json.loads(p.read_text())
            recs.setdefault(lv, {})[r["key"]] = {x: r.get(x) for x in ("status", "seconds", "max_child_rss_gib", "child_cpu_seconds", "bytes")}
    ext1_secs = {}
    for r in csv.DictReader(open(cfg["ext1_preprocess_status"])):
        if r["status"] == "ok":
            ext1_secs[r["key"]] = float(r["seconds"])
    final648 = [r["shard"] for r in csv.DictReader(open(Path(cfg["ext1_sel"]) / "final_runs.csv"))]
    tot648 = sum(ext1_secs.get(k, 0.0) for k in final648)
    extrap = {}
    for lv in ("rigid_regress", "affine"):
        s9 = sum(recs.get(lv, {}).get(k, {}).get("seconds") or 0 for k in ks)
        e9 = sum(ext1_secs.get(k, 0.0) for k in ks)
        ratio = s9 / e9 if e9 else None
        extrap[lv] = {"sum_seconds_9": s9, "sum_ext1_seconds_9": e9, "ratio_to_ext1": ratio,
                      "ext1_total_seconds_648": tot648,
                      "hours_648_at_8_parallel": (ratio * tot648 / 8 / 3600) if ratio else None,
                      "hours_648_at_12_parallel_ext1_count": (ratio * tot648 / 12 / 3600) if ratio else None,
                      "max_child_rss_gib": max((v.get("max_child_rss_gib") or 0) for v in recs.get(lv, {}).values()) if recs.get(lv) else None,
                      "bytes_mean": {b: (sum((v.get("bytes") or {}).get(b, 0) for v in recs.get(lv, {}).values()) / max(len(recs.get(lv, {})), 1))
                                     for b in ("shard", "transforms", "scratch_kept")}}
    m["report_only"] = {"patch_counts": patches, "coordinate_features_D2": coord, "selection_rigid_vs_affine": sel_cmp,
                        "determinants_affine": {k: G["affine"][k].get("det_T1_to_template") for k in ks},
                        "build_records": recs, "extrapolation": extrap, "overlays": geo.get("overlays", []),
                        "q1_out_of_range": {"affine": fq.get("patches_out_of_abs_range"),
                                            "rigid_existing": m["K4"]["features_rigid_existing"].get("patches_out_of_abs_range")}}

    # evaluation by the script (B2 checks it against the definitions)
    ev = {}
    ev["K1"] = k1b["result"]            # "a", "b", "c", or None (not computable -> PILOT_INCOMPLETE)
    k2rows = m["K2"]["per_subject"]
    def k2ok(r):
        try:
            return (0.5 <= r["det_T1_to_template"] <= 2.0 and abs(r["volume_ratio_minus_1"]) <= 0.05
                    and r["dice_affine"] >= r["dice_rigid"] - 0.02)
        except (TypeError, KeyError):
            return None
    k2 = {k: k2ok(r) for k, r in k2rows.items()}
    ev["K2_per_subject"] = k2
    cva, cvr = m["K2"]["CV_V_out_affine"], m["K2"]["CV_V_out_rigid"]
    ev["K2"] = (None if any(v is None for v in k2.values()) or cva is None or cvr is None else
                bool(all(k2.values()) and cva < cvr))
    ev["K3"] = bool(all(v["ok"] for v in m["K3"]["a_schema"].values()) and sel["n_included"] == len(ks)
                    and all(e["ok"] for e in emb) and (ev["K1"] != "a" or all(v["bitwise"] for v in d.values())))
    ev["K4"] = bool(all(fq["finite"].values()) and fq["dense_finite"] and fq["n_subjects"] == len(ks) and all(tr.values()))
    ev["K5"] = m["K5"]["n_failing_affine"] <= 1
    oom_before = sum(int(s["oom_kill"] or 0) for s in scopes)
    jr = m["K6"]["a_journal_oomd"]
    ev["K6a_before_verify"] = oom_before == 0 and all(s["return_code"] not in (-9, 137) for s in scopes) and \
        (not jr["readable"] or jr["n_kill_lines"] == 0)
    ev["K6b"] = C is not None and C <= 0.8 * free
    ev["note"] = "computed by the script from the definitions; CC checks it in B2 (verify's own scope is in PILOT_COMPLETE.json)"
    m["evaluation_by_script"] = ev
    out = root / "verify" / "pilot_metrics.json"
    out.write_text(json.dumps(m, indent=1, default=str))
    print(f"[verify] wrote {out}; evaluation_by_script={json.dumps(ev, default=str)}", flush=True)
    return 0


def cmd_stage(argv) -> int:
    cfg = load_cfg_arg(argv)
    require_parent(cfg)
    name = argv[0]
    if name == "select_affine":
        return stage_select_affine(cfg)
    if name == "extract":
        return stage_extract(cfg)
    if name == "extract-one":
        kind, ident = argv[argv.index("--model") + 1].split(":", 1)
        return stage_extract_one(cfg, argv[argv.index("--level") + 1], kind, ident)
    if name == "features":
        return stage_features(cfg)
    if name == "verify":
        return stage_verify(cfg)
    sys.exit(f"unknown stage {name}")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["_scoped"]:
        return cmd_scoped(argv[1:])
    if argv[:1] == ["_stage"]:
        return cmd_stage(argv[1:])
    return main_launch(argv)


if __name__ == "__main__":
    raise SystemExit(main())
