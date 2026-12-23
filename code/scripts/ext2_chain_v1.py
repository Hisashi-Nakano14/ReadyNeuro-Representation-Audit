#!/usr/bin/env python
"""EXT2 unattended chain v1: from the finished affine build to the preregistered analysis.

Instruction: artifacts/CC_instruction_ext2_analysis_code_and_chain_v1.md (H6). Plan: artifacts/ext2_analysis_plan_v3.md
(+ annex, + amendment 1); processing plan artifacts/ext2_processing_plan_v1.md. Run plan: artifacts/ext2_chain_run_plan_v1.md.

The user starts it (section 6 of the instruction):
  tmux new-session -d -s ext2_chain_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python \
      /home/test/CortexMAE-ReadyNeuro/scripts/ext2_chain_v1.py --i-am-the-user-starting-a-long-job 2>&1 | \
      tee -a /data1/test/readyneuro/ext2/logs/ext2_chain_v1_console.log"
Without the guard flag it prints the plan and the read-only start checks and exits; it writes nothing.

Stages (each but wait_build in its own memory-limited user scope; systemd-run --user --scope -p MemoryMax -p MemorySwapMax=0):
  wait_build       every 5 min: build_affine_v1/BUILD_COMPLETE.json -> go on; BUILD_ABORTED.json -> stop with its reason
  build_check      counts, build canary, E1 (failed_list) / E3 / E4 (QC); stop at >= 33 ineligible          (no label)
  select_A         ext1's frozen selection on the A shards; E2 (selected-run coverage < 0.60) / E5; R vs A time selection
  extract_A        24 models (13 + 5 random-init + 6 HCPYA), 2 GPUs, ext1's 2-part scheme (1 process per GPU);
                   canary: after each of the 4 pilot models, the 9 pilot subjects bitwise vs pilot v2         (no label)
  extract_R_hcpya  6 HCPYA models on ext1's 648 (R)                                                            (no label)
  verify           counts, shapes, NaN / Inf of every embedding file                                           (no label)
  features         scripts/ext2_features_v1.py                                                                 (no label)
  analyze          scripts/ext2_analysis_v1.py analyze (b31-probe venv)                                      (READS LABELS)
Records: <root>/CHAIN_STATUS.json (short), <root>/CHAIN_COMPLETE.json, <root>/CHAIN_STOPPED.json (the chain refuses to
start while it exists). The same command resumes: finished stages are skipped, finished models are skipped by the frozen
extraction (incomplete outputs are moved aside, never deleted), partial select / features outputs are moved aside.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import datetime as dt  # noqa: E402
import fcntl  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
ME = REPO / "scripts" / "ext2_chain_v1.py"
GUARD = "--i-am-the-user-starting-a-long-job"
AFFINE_SPACE = "MNI152NLin2009cAsym_affine"
REVISION = "42a31cfb053703cd5d20620699d79d6672ba14a4"
SCRATCH_PARENT = "/data1/test/readyneuro/ext2/scratch/"
STAGES = ["wait_build", "build_check", "select_A", "extract_A", "extract_R_hcpya", "verify", "features", "analyze"]
EXCL_LIMIT, COVERAGE_MIN = 33, 0.60
CANARY_MODELS = [("ckpt", "readyneuro-22373h/seed42"), ("random", "101"), ("ckpt", "hcpya-native/seed42"),
                 ("ckpt", "hcpya-mni/seed42")]
CKPT_SHA256 = {
    "readyneuro-747h/seed42": "ad56e8fb751f12c2d696e8cc682d11f4ed0f84c8914ae7243a8aa3baf615b96e",
    "readyneuro-747h/seed43": "b60b4435fbd8d136e841e9d2a5904031fb27dacd7c308649d67f4d641780d86a",
    "readyneuro-1520h/seed42": "85a445d28eb0ab26a859094079a1c5d0616fee42b4a1df608000b744b24ddfab",
    "readyneuro-1520h/seed43": "b8f6116fbfd957a8dbca9f1b69b4c3dafd3a3ec2f90393667e6b83e9a36af7d8",
    "readyneuro-2984h/seed42": "08a914c9036dc2383b723ced4c1d2b19ec17e3ab14d95da33af323dfbebd472d",
    "readyneuro-2984h/seed43": "3dc7e5f8704a2d96fbdb3d8bda52ca9f36290e7f58c0705690d191b9618f4986",
    "readyneuro-5919h/seed42": "4687cd00fe98c73cd113f99ce9ddc08638cbdf8a769223223412b12b12f898e7",
    "readyneuro-5919h/seed43": "ce5638a20709cabe47c879cffff2b8e36b881d3a3669b84630ac407afb47c423",
    "readyneuro-11837h/seed42": "b28d65e2e1ccc1952e759afcd0d5a088950f30bf24050ff68eb7bc36664f774e",
    "readyneuro-11837h/seed43": "1b0645295866811e8034accd6395c3184cc3b90ed5ef3852c53332f431817053",
    "readyneuro-22373h/seed42": "a8d0e57ea47cc0e5abd518075e76312111c0e972b098b0066e27eb86197b5588",
    "readyneuro-22373h/seed43": "38e6244b31f361b8fb51d7cae1702b24495ec5da851c253c612d07d2f85abb65",
    "readyneuro-22373h/seed44": "5a3fc45dc41dc55a824b59103caed7700cb4cb442700aac557a8b0a6618753f4"}
HCPYA_SHA256 = {
    "hcpya-native/seed42": "4f8d8d3fcf34d9493b2002f01666d209477223eebf97f36e844a452fad3a8457",
    "hcpya-native/seed43": "1c3962718e8b40f26e1de00cc68a16616f0a8a6de7ee3e82f70765c0334e8cfc",
    "hcpya-native/seed44": "799bd55ed0a6820bd164f5e83f6d37dd4cb0f98259cc897b9333cf44398f647d",
    "hcpya-mni/seed42": "3cc3b645ae7ad5fa74702c6f30ed3090a0b639b92f3167a62776cb4467115de0",
    "hcpya-mni/seed43": "232d14f8bd34268dc0aa47ca335e6afe374b4879d33e36c004b24293526dfa77",
    "hcpya-mni/seed44": "10c1045d8bbb2c190437915cd63a0b3f99c12f536f72bee7286b9281fdd20a61"}
SEEDS = ["101", "202", "303", "404", "505"]
ARCH = "readyneuro-747h/seed42"
FROZEN_FILES = ["scripts/ext2_chain_v1.py", "scripts/ext2_analysis_v1.py", "scripts/ext2_features_v1.py",
                "scripts/ext1_analysis_v4.py", "scripts/b31_posthoc_set3_v1.py", "scripts/b31_posthoc_q5_v1.py",
                "scripts/b31_probe_lib.py", "scripts/b31_baseline_lib.py", "scripts/b31_extract_13ckpt_v2.py",
                "scripts/b31_extract_embeddings.py", "scripts/b31_run_posthoc_baselines.py", "scripts/b31_posthoc_q1_v1.py",
                "scripts/b31_primary_v1.py", "scripts/b31_primary_v1_freeze.py", "scripts/b31_posthoc_set2_v1.py",
                "scripts/b31_task_control_audit.py", "scripts/ext2_pilot_v2.py", "scripts/ext1_unseen_feasibility_v1.py",
                "artifacts/ext2_analysis_plan_v3.md", "artifacts/ext2_analysis_plan_v3_amendment1.md",
                "artifacts/b31_decodability_13ckpt_config_v2.yaml", "configs/model.yaml", "src/fmrifm"]


def default_cfg() -> dict:
    root = Path("/data1/test/readyneuro/ext2/chain_v1")
    build = Path("/data1/test/readyneuro/ext2/build_affine_v1")
    ext1 = Path("/data1/test/readyneuro/ext1")
    return {
        "root": str(root), "config_path": str(root / "chain_config.json"), "rehearsal": False,
        "build_root": str(build), "A_shards": str(build / "affine" / "shards" / "train" / AFFINE_SPACE),
        "A_sel": str(root / "select_A"), "features_dir": str(root / "features"),
        "cohort_ids": str(REPO / "artifacts" / "ext2_cohort_648_ids_v1.txt"),
        "cohort_sha256": "9c53ee49103433271e09c6b73fd8ce8f291c83169923876bd199c9c7ecc84344", "n_cohort": 648,
        "canary_file": str(REPO / "artifacts" / "ext2_pilot_subjects_v1.txt"),
        "canary_ref": "/data1/test/readyneuro/ext2/pilot_v2/embeddings",
        "ext1_shards": str(ext1 / "build" / "shards" / "train" / "native"),
        "ext1_sel": str(REPO / "artifacts" / "ext1_results" / "selection"),
        "ext1_results": str(REPO / "artifacts" / "ext1_results" / "ext1_results_v1.json"),
        "labels_csv": str(REPO / "artifacts" / "ext1_cohort_subjects_v1.csv"),
        "ext1_emb": "/data1/test/readyneuro/embeddings/ext1_v1",
        "ext1_emb_random": "/data1/test/readyneuro/embeddings/ext1_v1_random_init",
        "ext1_feat": "/data1/test/readyneuro/baselines/ext1_v1",
        "hf_cache_main": "/data1/test/cache/huggingface", "hf_cache_hcpya": "/data1/test/readyneuro/ext2/hf_cache",
        "venv_python": str(REPO / ".venv" / "bin" / "python"), "probe_python": "/data1/test/venvs/b31-probe/bin/python",
        "device": "cuda", "gpus": [0, 1], "cpu_threads": 8, "analyze_processes": 40, "n_boot": 5000,
        "wait_seconds": 300, "poll_seconds": 30,
        "limits_gib": {"build_check": 8, "select_A": 24, "extract_A": 100, "extract_R_hcpya": 100, "verify": 24,
                       "features": 32, "analyze": 96},
        "min_free_bytes": 60 * 10**9,
        "required_tags": ["ext2-analysis-plan-v3", "ext2-analysis-plan-v3-amend1", "ext2-analysis-code-freeze-v1",
                          "ext2-chain-v1"],
        "code_tag": "ext2-chain-v1",
        "ckpts": list(CKPT_SHA256), "random_seeds": SEEDS, "hcpya": list(HCPYA_SHA256),
        "weights_sha256": {**{f"main:{k}": v for k, v in CKPT_SHA256.items()}, **{f"hcpya:{k}": v for k, v in HCPYA_SHA256.items()}},
        "hcpya_registry": [{"id": k, "hf_repo": "medarc/CortexMAE-ReadyNeuro", "hf_revision": REVISION,
                            "file": f"{k}/model.safetensors", "sha256": v, "step": 200000} for k, v in HCPYA_SHA256.items()],
    }


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%dT%H%M%S")


def load_cfg_arg(argv) -> dict:
    return json.loads(Path(argv[argv.index("--config") + 1]).read_text())


def rehearsal(cfg) -> bool:
    """Rehearsal hooks (fake extraction, CPU) are honoured only under the scratch parent."""
    return bool(cfg.get("rehearsal")) and str(Path(cfg["root"]).resolve()).startswith(SCRATCH_PARENT)


def write_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, default=str))
    tmp.replace(p)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 24), b""):
            h.update(b)
    return h.hexdigest()


def cohort(cfg) -> list[str]:
    return [k for k in Path(cfg["cohort_ids"]).read_text().split() if k]


def emb_dir(cfg, level: str, kind: str, ident: str) -> Path:
    r = Path(cfg["root"]) / "embeddings"
    if kind == "random":
        return r / f"{level}_random_init" / f"seed{ident}" / ARCH
    return r / level / ident


def models_A(cfg) -> list[tuple[str, str]]:
    rest = [("ckpt", c) for c in cfg["ckpts"]] + [("random", s) for s in cfg["random_seeds"]] + [("ckpt", h) for h in cfg["hcpya"]]
    return list(CANARY_MODELS) + [m for m in rest if m not in CANARY_MODELS]


def parts(models: list, n: int = 2) -> list[list]:
    """ext1's 2-part scheme, balanced: the canary models (first in the list) go to part 0 (the pilot's GPU 0)."""
    canary = [m for m in models if m in CANARY_MODELS]
    rest = [m for m in models if m not in CANARY_MODELS]
    out = [list(canary), []]
    for m in rest:
        out[0 if len(out[0]) < len(out[1]) else 1].append(m)
    return out[:n]


def require_parent(cfg) -> None:
    st = Path(cfg["root"]) / "CHAIN_STATUS.json"
    rid = os.environ.get("EXT2_CHAIN_RUN_ID", "")
    if not rid or not st.exists() or json.loads(st.read_text()).get("run_id") != rid:
        sys.exit("refusing: started outside the chain (EXT2_CHAIN_RUN_ID does not match CHAIN_STATUS.json)")


# ============================================================================= the scope wrapper (inside the scope)
def cgroup_dir() -> Path | None:
    try:
        line = next(ln for ln in Path("/proc/self/cgroup").read_text().splitlines() if ln.startswith("0::"))
        return Path("/sys/fs/cgroup") / line.split("::", 1)[1].lstrip("/")
    except (OSError, StopIteration):
        return None


def cmd_scoped(argv) -> int:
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
            rec["memory.events"] = {ln.split()[0]: int(ln.split()[1]) for ln in (cg / "memory.events").read_text().splitlines()}
        except OSError:
            rec["memory.events"] = None
    write_json(rec_path, rec)
    return rc


# ============================================================================= orchestrator
class Chain:
    def __init__(self, cfg: dict, use_scope: bool = True):
        self.cfg, self.root, self.use_scope = cfg, Path(cfg["root"]), use_scope
        self.status_path = self.root / "CHAIN_STATUS.json"
        self.state = json.loads(self.status_path.read_text()) if self.status_path.exists() else {"stages": {}}
        self.log_path = self.root / "logs" / "ext2_chain_v1.log"

    def log(self, msg):
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_path, "a") as f:
            f.write(f"{now()} {msg}\n")
        print(f"[ext2-chain] {msg}", flush=True)

    def save(self):
        self.state["updated"] = now()
        write_json(self.status_path, self.state)

    def mark(self, stage, **kw):
        self.state["stages"].setdefault(stage, {}).update(kw)
        self.state["current_stage"] = stage
        self.save()

    def done(self, stage) -> bool:
        return self.state["stages"].get(stage, {}).get("result") == "ok"

    def env(self, extra=None) -> dict:
        e = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
        e.update({"EXT2_CHAIN_RUN_ID": self.state["run_id"], "PYTHONDONTWRITEBYTECODE": "1"})
        e.update(extra or {})
        return e

    def run_scoped(self, stage: str, cmd: list[str], extra_env=None) -> dict:
        unit = f"ext2-chain-{stage.replace('_', '-').lower()}-{stamp()}"
        rec = self.root / "scopes" / f"{unit}.json"
        log = self.root / "logs" / f"{stage}.log"
        inner = [self.cfg["venv_python"], str(ME), "_scoped", "--config", self.cfg["config_path"], "--record", str(rec),
                 "--log", str(log), "--"] + cmd
        lim = self.cfg["limits_gib"][stage]
        full = (["systemd-run", "--user", "--scope", "--quiet", f"--unit={unit}", "-p", f"MemoryMax={lim}G",
                 "-p", "MemorySwapMax=0", "--description=ext2-chain-v1"] if self.use_scope else []) + inner
        self.mark(stage, started=now(), scope_unit=unit, memory_limit_gib=lim, log=str(log), result="running")
        self.log(f"{stage}: start (scope {unit}, MemoryMax {lim} GiB, no swap); log {log}")
        t0 = time.time()
        rc = subprocess.run(full, env=self.env(extra_env), cwd=str(REPO)).returncode
        r = json.loads(rec.read_text()) if rec.exists() else {"return_code": rc, "note": "no scope record (wrapper killed?)"}
        oom = (r.get("memory.events") or {}).get("oom_kill", 0)
        ok = rc == 0 and r.get("return_code") == 0
        self.mark(stage, ended=now(), seconds=round(time.time() - t0, 1), return_code=rc, inner_return_code=r.get("return_code"),
                  memory_peak_bytes=r.get("memory.peak"), oom_kill=oom, result="ok" if ok else "failed")
        self.log(f"{stage}: rc={rc} inner={r.get('return_code')} peak={r.get('memory.peak')} oom_kill={oom} {round(time.time() - t0)}s")
        return {"ok": ok, "rc": rc, "inner": r.get("return_code"), "log": str(log)}

    def stop(self, stage, reason, extra=None) -> int:
        rec = {"stopped": now(), "run_id": self.state.get("run_id"), "stage": stage, "reason": reason, **(extra or {})}
        write_json(self.root / "CHAIN_STOPPED.json", rec)
        self.state.update({"status": "stopped", "stopped_at_stage": stage, "reason": reason[:300]})
        self.save()
        self.log(f"STOPPED at {stage}: {reason}")
        return 2

    def tail_reason(self, log: str) -> str:
        try:
            lines = Path(log).read_text(errors="replace").splitlines()[-80:]
        except OSError:
            return ""
        keep = [ln for ln in lines if any(w in ln for w in ("STOP", "Error", "error", "FAILED", "refusing", "Traceback", "failed"))]
        return " | ".join(keep[-6:])[-900:]

    def stage_commands(self) -> dict:
        c, cp = self.cfg, self.cfg["config_path"]
        py, pp = c["venv_python"], c["probe_python"]
        th = str(c["cpu_threads"])
        cpu = {"OMP_NUM_THREADS": th, "OPENBLAS_NUM_THREADS": th, "MKL_NUM_THREADS": th, "CUDA_VISIBLE_DEVICES": ""}
        one = {"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "CUDA_VISIBLE_DEVICES": ""}
        return {
            "build_check": ([py, str(ME), "_stage", "build_check", "--config", cp], cpu),
            "select_A": ([py, str(ME), "_stage", "select_A", "--config", cp], cpu),
            "extract_A": ([py, str(ME), "_stage", "extract", "--config", cp, "--level", "A"], {"HF_HUB_OFFLINE": "1"}),
            "extract_R_hcpya": ([py, str(ME), "_stage", "extract", "--config", cp, "--level", "R_hcpya"], {"HF_HUB_OFFLINE": "1"}),
            "verify": ([py, str(ME), "_stage", "verify", "--config", cp], cpu),
            "features": ([py, str(REPO / "scripts" / "ext2_features_v1.py"), "run", "--config", cp], cpu),
            "analyze": ([pp, str(REPO / "scripts" / "ext2_analysis_v1.py"), "analyze", "--config",
                         str(Path(c["root"]) / "analysis_config.json")], one),
        }

    def wait_build(self) -> int | None:
        b = Path(self.cfg["build_root"])
        self.mark("wait_build", started=self.state["stages"].get("wait_build", {}).get("started") or now(), result="waiting")
        while True:
            if (b / "BUILD_ABORTED.json").exists():
                ab = json.loads((b / "BUILD_ABORTED.json").read_text())
                return self.stop("wait_build", f"the build stopped: {ab.get('reason')}", {"build_aborted": ab})
            if (b / "BUILD_COMPLETE.json").exists():
                free = shutil.disk_usage(self.root).free
                if free < self.cfg["min_free_bytes"]:
                    return self.stop("wait_build", f"/data1 free {free / 1e9:.0f} GB < {self.cfg['min_free_bytes'] / 1e9:.0f} GB")
                self.mark("wait_build", ended=now(), result="ok")
                self.log("wait_build: BUILD_COMPLETE.json found")
                return None
            self.state["waiting_since_check"] = now()
            self.save()
            time.sleep(self.cfg["wait_seconds"])

    def run(self) -> int:
        self.state.update({"run_id": uuid.uuid4().hex, "status": "running", "started": now(), "pid": os.getpid()})
        self.state.setdefault("launches", []).append({"started": self.state["started"], "run_id": self.state["run_id"]})
        for k in ("stopped_at_stage", "reason"):
            self.state.pop(k, None)
        self.save()
        cmds = self.stage_commands()
        self.log(f"start: run {self.state['run_id']}; root {self.root}")
        for stage in STAGES:
            if self.done(stage):
                self.log(f"{stage}: already ok, skipped")
                continue
            if stage == "wait_build":
                r = self.wait_build()
                if r is not None:
                    return r
                continue
            if stage == "analyze":
                write_json(self.root / "analysis_config.json", analysis_config(self.cfg))
                res_dir = self.root / "analysis"
                if (res_dir / "analysis_stopped.json").exists():
                    s = json.loads((res_dir / "analysis_stopped.json").read_text())
                    return self.stop(stage, f"the analysis stopped earlier: {s.get('rule')}", {"analysis_stopped": s})
                if (res_dir / "ext2_results_v1.json").exists():
                    self.mark(stage, result="ok", note="ext2_results_v1.json already exists; the analysis is not run again")
                    self.log("analyze: results already exist; not run again")
                    continue
            cmd, env = cmds[stage]
            res = self.run_scoped(stage, cmd, env)
            if not res["ok"]:
                extra = {}
                for name in ("build_check.json", "select_A/select_eligibility.json", "extract_stop.json",
                             "analysis/analysis_stopped.json"):
                    p = self.root / name
                    if p.exists():
                        extra[name] = json.loads(p.read_text())
                return self.stop(stage, f"rc={res['rc']} inner={res['inner']}; log {res['log']}; {self.tail_reason(res['log'])}", extra)
        comp = {"completed": now(), "run_id": self.state["run_id"],
                "results": str(self.root / "analysis" / "ext2_results_v1.json"),
                "summary": str(self.root / "analysis" / "ext2_results_summary_v1.md"),
                "stages": {s: {k: self.state["stages"].get(s, {}).get(k) for k in ("result", "started", "ended", "seconds",
                                                                                     "memory_peak_bytes", "oom_kill")} for s in STAGES}}
        write_json(self.root / "CHAIN_COMPLETE.json", comp)
        self.state.update({"status": "complete", "completed": comp["completed"], "current_stage": None})
        self.save()
        self.log(f"COMPLETE -> {self.root / 'CHAIN_COMPLETE.json'}")
        return 0


def analysis_config(cfg) -> dict:
    """The analysis' inputs (paths only). The label file path is passed through; only analyze() reads it."""
    r = Path(cfg["root"])
    return {"results_dir": str(r / "analysis"), "plan_file": str(REPO / "artifacts" / "ext2_analysis_plan_v3.md"),
            "amend_file": str(REPO / "artifacts" / "ext2_analysis_plan_v3_amendment1.md"),
            "cohort_ids": cfg["cohort_ids"], "cohort_sha256": cfg["cohort_sha256"], "labels_csv": cfg["labels_csv"],
            "build_check": str(r / "build_check.json"), "select_eligibility": str(r / "select_A" / "select_eligibility.json"),
            "select_compare": str(r / "select_A" / "select_compare.json"), "ext1_sel": cfg["ext1_sel"],
            "A_sel": str(r / "select_A"), "ext1_results": cfg["ext1_results"], "ext1_feat": cfg["ext1_feat"],
            "A_feat": str(r / "features" / "A"), "R_dense": str(r / "features" / "R"), "A_dense": str(r / "features" / "A"),
            "ext1_emb": cfg["ext1_emb"], "A_emb": str(r / "embeddings" / "A"), "ext1_emb_random": cfg["ext1_emb_random"],
            "A_emb_random": str(r / "embeddings" / "A_random_init"), "R_emb_hcpya": str(r / "embeddings" / "R_hcpya"),
            "random_arch": ARCH, "ckpts": cfg["ckpts"], "random_seeds": [int(s) for s in cfg["random_seeds"]],
            "hcpya": cfg["hcpya"], "n_boot": cfg["n_boot"], "processes": cfg["analyze_processes"],
            "code_commit": git_rev(cfg.get("code_tag"))}


# ============================================================================= start checks and plan
def git_tags() -> set[str]:
    return set(subprocess.run(["git", "-C", str(REPO), "tag", "-l"], capture_output=True, text=True).stdout.split())


def git_rev(tag) -> str | None:
    if not tag:
        return None
    r = subprocess.run(["git", "-C", str(REPO), "rev-list", "-n", "1", tag], capture_output=True, text=True)
    return r.stdout.strip() or None


def code_identical(tag: str, files: list[str]) -> tuple[bool, str]:
    r = subprocess.run(["git", "-C", str(REPO), "diff", "--name-only", tag, "--", *files], capture_output=True, text=True)
    u = subprocess.run(["git", "-C", str(REPO), "ls-files", "--error-unmatch", *files], capture_output=True, text=True)
    bad = r.stdout.split()
    return (r.returncode == 0 and not bad and u.returncode == 0), (",".join(bad) or u.stderr.strip()[:200])


def weight_path(cfg, key: str) -> Path:
    cache, ident = key.split(":", 1)
    base = Path(cfg["hf_cache_main"] if cache == "main" else cfg["hf_cache_hcpya"])
    return base / "models--medarc--CortexMAE-ReadyNeuro" / "snapshots" / REVISION / ident / "model.safetensors"


def running_chain_scopes() -> list[str]:
    r = subprocess.run(["systemctl", "--user", "list-units", "--type=scope", "--state=running", "--plain", "--no-legend",
                        "ext2-chain-*"], capture_output=True, text=True)
    return [ln.split()[0] for ln in r.stdout.splitlines() if ln.strip()]


def read_only_checks(cfg, hash_weights: bool = True) -> list[tuple[str, bool, str]]:
    out = []
    tags = git_tags()
    for t in cfg["required_tags"]:
        out.append((f"tag {t}", t in tags, ""))
    if cfg.get("code_tag"):
        ok, d = code_identical(cfg["code_tag"], FROZEN_FILES) if cfg["code_tag"] in tags else (False, "tag missing")
        out.append((f"code identical to {cfg['code_tag']} ({len(FROZEN_FILES)} files)", ok, d))
    for key, sha in cfg["weights_sha256"].items():
        p = weight_path(cfg, key)
        if not p.exists():
            out.append((f"weights {key}", False, "missing"))
        elif hash_weights:
            s = sha256_file(p)
            out.append((f"weights {key} sha256", s == sha, s[:12]))
        else:
            out.append((f"weights {key} present (sha256 checked at the start)", True, ""))
    n = cfg["n_cohort"]
    for c in cfg["ckpts"]:
        d = Path(cfg["ext1_emb"]) / c
        k = len(list((d / "clips").glob("*.npz"))) if (d / "clips").is_dir() else 0
        out.append((f"R embeddings {c}", (d / "extraction_run.json").exists() and k >= n, f"{k} files"))
    for s in cfg["random_seeds"]:
        d = Path(cfg["ext1_emb_random"]) / f"seed{s}" / ARCH
        k = len(list((d / "clips").glob("*.npz"))) if (d / "clips").is_dir() else 0
        out.append((f"R embeddings random seed{s}", (d / "extraction_run.json").exists() and k >= n, f"{k} files"))
    for name in ("final_runs.csv", "final_clips_k18.csv", "final_clips_k16.csv"):
        out.append((f"ext1 selection {name}", (Path(cfg["ext1_sel"]) / name).exists(), ""))
    for name in ("D2.npy", "Q1_absolute.npy", "Q1_normalized.npy", "subject_order.csv"):
        out.append((f"ext1 features {name}", (Path(cfg["ext1_feat"]) / name).exists(), ""))
    out.append(("ext1 result record (folds / 3.10) present", Path(cfg["ext1_results"]).exists(), ""))
    if cfg.get("cohort_sha256"):
        out.append(("cohort list sha256", sha256_file(Path(cfg["cohort_ids"])) == cfg["cohort_sha256"], ""))
    out.append(("canary subjects (9)", len(Path(cfg["canary_file"]).read_text().split()) == 9, ""))
    if cfg["device"] == "cuda":
        q = subprocess.run(["nvidia-smi", "--query-gpu=index,name", "--format=csv,noheader"], capture_output=True, text=True)
        n_gpu = len([ln for ln in q.stdout.splitlines() if ln.strip()])
        out.append(("2 GPUs visible", q.returncode == 0 and n_gpu >= 2, f"{n_gpu}"))
    free = shutil.disk_usage("/data1").free
    out.append((f"/data1 free >= {cfg['min_free_bytes'] / 1e9:.0f} GB", free >= cfg["min_free_bytes"], f"{free / 1e9:.0f} GB"))
    busy = running_chain_scopes()
    out.append(("no ext2 chain scope running", not busy, ",".join(busy)))
    out.append(("no CHAIN_STOPPED.json (rename it to resume after a stop)", not (Path(cfg["root"]) / "CHAIN_STOPPED.json").exists(), ""))
    for p in (cfg["venv_python"], cfg["probe_python"]):
        out.append((f"python {p}", Path(p).exists(), ""))
    return out


STAGE_HOURS = {"wait_build": "until the build ends (BUILD_COMPLETE.json)", "build_check": "< 0.1", "select_A": "about 0.9",
               "extract_A": "about 12.9 (12 models per GPU x about 64 min)", "extract_R_hcpya": "about 3.2 (3 per GPU)",
               "verify": "about 0.2", "features": "about 1.1", "analyze": "about 0.8"}


def print_plan(cfg, checks) -> None:
    ch = Chain.__new__(Chain)
    ch.cfg, ch.root = cfg, Path(cfg["root"])
    cmds = Chain.stage_commands(ch)
    print(__doc__)
    print(f"root: {cfg['root']}\n")
    print("stages (command; memory limit; expected hours):")
    print(f"  wait_build       every {cfg['wait_seconds']} s; {STAGE_HOURS['wait_build']}")
    for name, (cmd, env) in cmds.items():
        e = " ".join(f"{k}={v}" for k, v in env.items())
        print(f"  {name:16s} MemoryMax={cfg['limits_gib'][name]}G  expected: {STAGE_HOURS[name]} h\n      {e} {shlex.join(cmd)}")
    print("\nextraction parts (GPU: models in order):")
    for lv, models in (("A", models_A(cfg)), ("R_hcpya", [("ckpt", h) for h in cfg["hcpya"]])):
        for i, p in enumerate(parts(models)):
            print(f"  {lv} part {i} GPU {cfg['gpus'][i]}: " + ", ".join(f"{k}:{x}" for k, x in p))
    print("\nstart checks (read-only now; repeated at the start):")
    for name, ok, detail in checks:
        print(f"  [{'ok' if ok else 'NO'}] {name} {detail}")
    print(f"\nnot started: the user adds {GUARD}. Nothing was written.")


def main_launch(argv, cfg=None, start: bool | None = None) -> int:
    """start: production -> the guard flag in argv; the rehearsal entry passes start=True (it never uses the flag)."""
    cfg = cfg or default_cfg()
    if start is None:
        start = GUARD in argv
    if not start:
        print_plan(cfg, read_only_checks(cfg, hash_weights=False))
        return 0
    if (Path(cfg["root"]) / "CHAIN_STOPPED.json").exists():
        print(f"[ext2-chain] refusing: {cfg['root']}/CHAIN_STOPPED.json exists (rename it to resume)", flush=True)
        return 2
    checks = read_only_checks(cfg, hash_weights=True)
    bad = [(n, d) for n, ok, d in checks if not ok]
    if bad:
        print(f"[ext2-chain] refusing to start: {bad}", flush=True)
        return 2
    probe = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "-p", "MemoryMax=256M", "-p", "MemorySwapMax=0",
                            "/bin/true"], capture_output=True, text=True)
    if probe.returncode != 0:
        print(f"[ext2-chain] refusing to start: a memory-limited user scope cannot be created: {probe.stderr[:300]}", flush=True)
        return 2
    root = Path(cfg["root"])
    root.mkdir(parents=True, exist_ok=True)
    lock = open(root / "chain.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("[ext2-chain] refusing: another chain process holds the lock", flush=True)
        return 2
    write_json(Path(cfg["config_path"]), cfg)
    ch = Chain(cfg)
    ch.state.setdefault("start_checks", []).append({"time": now(), "n_checks": len(checks), "all_ok": True})
    return ch.run()


# ============================================================================= stages (inside their scope, .venv)
def stage_build_check(cfg) -> int:
    b, root = Path(cfg["build_root"]), Path(cfg["root"])
    comp = json.loads((b / "BUILD_COMPLETE.json").read_text())
    keys = cohort(cfg)
    E1 = sorted(x["key"] for x in comp["failed_list"])
    done = sorted(p.stem for p in (b / "affine" / "done").glob("*.json"))
    problems = []
    if len(done) + len(E1) != len(keys) or set(done) & set(E1) or not set(done) | set(E1) <= set(keys):
        problems.append(f"counts: done {len(done)} + E1 {len(E1)} != {len(keys)} (or overlap / unknown keys)")
    if comp.get("canary", {}).get("state") != "passed":
        problems.append(f"build canary: {comp.get('canary')}")
    E3, E4, missing = [], [], []
    for k in done:
        qp, sh = b / "affine" / "qc" / f"{k}.json", Path(cfg["A_shards"]) / f"{k}.tar"
        if not qp.exists() or not sh.exists() or not Path(str(sh) + ".done").exists():
            missing.append(k)
            continue
        q = json.loads(qp.read_text())
        g = q["geometry"]
        f3, f4 = not (0.5 <= g["det_T1_to_template"] <= 2.0), abs(g["volume_ratio_minus_1"]) > 0.05
        if (f3, f4) != (q["flags"]["E3_det_out_of_range"], q["flags"]["E4_volume_mismatch"]):
            problems.append(f"{k}: QC flags differ from the recomputed E3 / E4")
        if f3:
            E3.append(k)
        if f4:
            E4.append(k)
    if missing:
        problems.append(f"{len(missing)} done subjects without qc / shard: {missing[:5]}")
    if (sorted(E3), sorted(E4)) != (sorted(comp["qc_flags"]["E3_det_out_of_range"]), sorted(comp["qc_flags"]["E4_volume_mismatch"])):
        problems.append("BUILD_COMPLETE qc_flags differ from the per-subject QC")
    inel = sorted(set(E1) | set(E3) | set(E4))
    rec = {"created": now(), "n_cohort": len(keys), "n_done": len(done), "E1": E1, "E3": sorted(E3), "E4": sorted(E4),
           "counts": {"E1": len(E1), "E3": len(E3), "E4": len(E4), "union": len(inel)}, "problems": problems,
           "build_canary": comp.get("canary")}
    write_json(root / "build_check.json", rec)
    print(f"[build_check] {rec['counts']}; problems {problems}", flush=True)
    if problems:
        print("[build_check] STOP: " + "; ".join(problems)[:800], flush=True)
        return 3
    if len(inel) >= EXCL_LIMIT:
        print(f"[build_check] STOP: {len(inel)} ineligible (E1/E3/E4) >= {EXCL_LIMIT}", flush=True)
        return 3
    return 0


def fresh(d: Path) -> Path:
    if d.exists():
        dest = d.with_name(f"{d.name}.incomplete_{stamp()}")
        shutil.move(str(d), str(dest))
        print(f"previous partial output moved to {dest}", flush=True)
    d.mkdir(parents=True)
    return d


def run_index(run_key: str) -> int:
    return int(run_key.rsplit("_", 1)[1])


def compare_selection(runs_R, k18_R, runs_A, k18_A, shards) -> dict:
    """3.9: run, frames, K18 blocks of R (ext1) vs A, per subject included in both."""
    bR, bA = {r["shard"]: r for r in runs_R}, {r["shard"]: r for r in runs_A}
    differs, detail = [], {}
    for k in shards:
        if k not in bR or k not in bA:
            continue
        d = []
        if bR[k]["run_key"].split("__", 2)[2] != bA[k]["run_key"].split("__", 2)[2]:
            d.append("run")
        if int(bR[k]["frames"]) != int(bA[k]["frames"]):
            d.append("frames")
        if [int(c["block_index"]) for c in k18_R[k]] != [int(c["block_index"]) for c in k18_A[k]]:
            d.append("K18_blocks")
        if d:
            differs.append(k)
            detail[k] = d
    return {"differs": differs, "n_differ": len(differs), "detail": detail}


def stage_select_A(cfg) -> int:
    sys.path.insert(0, str(REPO / "scripts"))
    import b31_posthoc_q5_v1 as q5
    import ext1_analysis_v4 as e4

    root, b = Path(cfg["root"]), Path(cfg["build_root"])
    out = fresh(root / "select_A")
    bc = json.loads((root / "build_check.json").read_text())
    sd = Path(cfg["A_shards"])
    manifest = {}
    for p in sorted((b / "affine" / "work").glob("*/results/subjects.json")):
        for it in json.loads(p.read_text())["items"]:
            manifest[it["key"]] = {"runs": it["sources"]["runs"], "shard": it["key"]}
    E1 = set(bc["E1"])
    bases = []
    for k in sorted(cohort(cfg)):
        st, lab = k.split("__", 1)
        sub = f"sub-{lab}"
        bases.append({"study": st, "subject": sub, "shard": k, "ranking_sha256": e4.h(f"{st}|{sub}|ext1"), "rank_within_study": ""})
    t0 = time.time()
    rows, c18, c16, excluded, qc = e4.select_subjects(
        bases, manifest, sd, "ext1",
        available=lambda x: x["shard"] not in E1 and (sd / f"{x['shard']}.tar.done").exists() and x["shard"] in manifest,
        keep_qc=True)
    q5.write_csv(out / "final_runs.csv", rows, q5.RUN_COLUMNS)
    q5.write_csv(out / "final_clips_k18.csv", c18, q5.CLIP_COLUMNS)
    q5.write_csv(out / "final_clips_k16.csv", c16, q5.CLIP_COLUMNS)
    q5.write_csv(out / "excluded.csv", excluded, ["study", "subject", "shard", "ranking_sha256", "rank_within_study", "reason"])
    qc_clean = {sh: {"subject": {k: v for k, v in s.items() if k not in ("age", "sex")},
                     "runs": [{k: r.get(k) for k in ("run_key", "rest_class", "stored_frames", "selected_by_rule",
                                                     "eligible_plain_rest")} for r in runs]} for sh, (s, runs) in qc.items()}
    E5 = sorted(e["shard"] for e in excluded if e["shard"] not in E1)
    unexpected = sorted(e["shard"] for e in excluded if e["shard"] in E1 and e["reason"] != "no preprocessed shard")
    E2, cov = [], {}
    for r in rows:
        g = json.loads((b / "affine" / "qc" / f"{r['shard']}.json").read_text())["geometry"]
        rv = g["runs"].get(f"{run_index(r['run_key']):02d}")
        if rv is None or rv.get("coverage") is None:
            print(f"[select_A] STOP: no coverage record for {r['shard']} {r['run_key']}", flush=True)
            return 3
        cov[r["shard"]] = rv["coverage"]
        if rv["coverage"] < COVERAGE_MIN:
            E2.append(r["shard"])
    inel = sorted(set(bc["E1"]) | set(bc["E3"]) | set(bc["E4"]) | set(E2) | set(E5))
    elig = {"created": now(), "E2": sorted(E2), "E5": E5, "coverage_selected_run": cov,
            "counts": {"E1": len(bc["E1"]), "E2": len(E2), "E3": len(bc["E3"]), "E4": len(bc["E4"]), "E5": len(E5),
                       "union": len(inel)}, "E5_reasons": {e["shard"]: e["reason"] for e in excluded if e["shard"] not in E1},
            "unexpected_E1_reasons": unexpected}
    write_json(out / "select_eligibility.json", elig)
    runs_R, k18_R, _ = q5.plan_from(Path(cfg["ext1_sel"]), "ext1")
    runs_A, k18_A, _ = q5.plan_from(out, "ext1")
    comp = compare_selection(runs_R, k18_R, runs_A, k18_A, sorted(cohort(cfg)))
    write_json(out / "select_compare.json", {"created": now(), **comp})
    write_json(out / "selection.json", {"created": now(), "seconds": round(time.time() - t0, 1), "n_subjects": len(bases),
                                        "n_included": len(rows), "n_excluded": len(excluded),
                                        "rules": "ext1_analysis_v4.select_subjects (frozen; cohort 'ext1'; ext1 ranking hash)",
                                        "qc": qc_clean})
    print(f"[select_A] included {len(rows)}; E2 {len(E2)}, E5 {len(E5)}; union E1-E5 {len(inel)}; time selection differs "
          f"{comp['n_differ']}", flush=True)
    if unexpected:
        print(f"[select_A] STOP: E1 subjects excluded for another reason: {unexpected[:5]}", flush=True)
        return 3
    if len(inel) >= EXCL_LIMIT:
        print(f"[select_A] STOP: {len(inel)} ineligible (E1-E5) >= {EXCL_LIMIT}", flush=True)
        return 3
    return 0


# ----------------------------------------------------------------------------- extraction
def plan_for(cfg, level: str):
    sys.path.insert(0, str(REPO / "scripts"))
    import b31_posthoc_q5_v1 as q5
    if level == "A":
        return q5.plan_from(Path(cfg["root"]) / "select_A", "ext1"), Path(cfg["A_shards"])
    keep = set(cohort(cfg))
    runs, k18, k16 = q5.plan_from(Path(cfg["ext1_sel"]), "ext1")
    runs = [r for r in runs if r["shard"] in keep]
    return (runs, {k: v for k, v in k18.items() if k in keep}, {k: v for k, v in k16.items() if k in keep}), Path(cfg["ext1_shards"])


def fake_extract(cfg, level, kind, ident, plan, out_dir: Path) -> dict:
    """REHEARSAL ONLY (rehearsal(cfg) is true; root under the scratch parent): writes embedding files in the frozen
    layout from the synthetic shards (a projection of the brain size and mean level), so that every later line runs."""
    import io
    import tarfile

    import numpy as np
    if (out_dir / "extraction_run.json").exists():
        return {"status": "skipped (complete)"}
    if out_dir.exists():
        shutil.move(str(out_dir), str(out_dir.with_name(out_dir.name + ".incomplete_" + stamp())))
    runs, k18, k16 = plan
    sd = Path(cfg["A_shards"] if level == "A" else cfg["ext1_shards"])
    seed = int(hashlib.sha256(f"{kind}:{ident}".encode()).hexdigest()[:8], 16)
    W = np.random.default_rng(seed).normal(size=(3, 1024)).astype(np.float32)
    noise = 3.0 if kind == "random" else 0.3
    (out_dir / "clips").mkdir(parents=True)
    for r in runs:
        sh = r["shard"]
        with tarfile.open(sd / f"{sh}.tar") as t:
            idx = np.load(io.BytesIO(t.extractfile(f"{sh}.bold_idx.npy").read()))
            mu = np.load(io.BytesIO(t.extractfile(f"{r['run_key']}.mean.npy").read())) \
                if f"{r['run_key']}.mean.npy" in t.getnames() else np.zeros(1)
        f = np.array([np.log(len(idx)) - 10.0, float(np.mean(mu)) / 100.0 - 1.0, 1.0], np.float32)
        blocks = sorted({int(c["block_index"]) for c in k18[sh]} | {int(c["block_index"]) for c in k16[sh]})
        rng = np.random.default_rng([seed, int(hashlib.sha256(sh.encode()).hexdigest()[:8], 16)])
        base = 10.0 * (f @ W)
        m = np.stack([base + noise * rng.normal(size=1024).astype(np.float32) for _ in blocks]).astype(np.float32)
        np.savez(out_dir / "clips" / f"{sh}.npz", block_index=np.asarray(blocks), mean1024=m,
                 temporal4096=np.tile(m, (1, 4)), meansd2048=np.tile(m, (1, 2)))
        npat = int(r.get("cortical_patches") or 0)
        (out_dir / "clips" / f"{sh}.qc.json").write_text(json.dumps({"clips": [
            {"output_shape": [4, npat, 1024], "n_nan": 0, "n_inf": 0, "pooled_finite": True} for _ in blocks]}))
    write_json(out_dir / "extraction_run.json", {"rehearsal_fake": True, "model": f"{kind}:{ident}", "n": len(runs)})
    return {"status": "ran (rc=0)", "fake": True}


def stage_extract_one(cfg, level: str, kind: str, ident: str) -> int:
    sys.path.insert(0, str(REPO / "scripts"))
    import b31_extract_13ckpt_v2 as wrap
    import b31_extract_embeddings as ex
    import ext1_analysis_v4 as e4

    plan, sdir = plan_for(cfg, level)
    lv = "A" if level == "A" else "R_hcpya"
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
        wrap.run_checkpoint = lambda c: fake_extract(cfg, level, "ckpt", c, plan, out_dir)
        wrap.run_random_init = lambda s: fake_extract(cfg, level, "random", str(s), plan, out_dir)
    t0 = time.time()
    with e4.ShardCacheRelease() as rel:
        res = wrap.run_checkpoint(ident) if kind == "ckpt" else wrap.run_random_init(int(ident))
    after = e4.post_run_uuid() if cfg["device"] == "cuda" else ""
    rec = {"level": lv, "kind": kind, "id": ident, "wall_seconds": round(time.time() - t0, 1), "n_subjects": len(plan[0]),
           "result": res, "hf_cache": str(ex.HF_CACHE), "shards": str(ex.SHARDS), "post_run_torch_uuid": after,
           "pages_released": rel.n_released, **info}
    if out_dir.exists():
        write_json(out_dir / "ext2_run.json", rec)
    print(f"[extract] {lv} {kind}:{ident} {res} {rec['wall_seconds']}s", flush=True)
    if after and info.get("torch_uuid") and after != info.get("torch_uuid"):
        sys.exit("GPU changed during the run")
    return 0 if str(res.get("status", "")).startswith(("ran (rc=0)", "skipped (complete)")) else 1


def canary_compare(cfg, kind: str, ident: str) -> dict:
    """The 9 pilot subjects: A embedding files == pilot v2 files (same arrays, dtype, shape, values)."""
    import numpy as np
    ref = Path(cfg["canary_ref"]) / ("affine" if kind == "ckpt" else "affine_random_init")
    ref = ref / ident if kind == "ckpt" else ref / f"seed{ident}" / ARCH
    new = emb_dir(cfg, "A", kind, ident)
    per = {}
    for k in Path(cfg["canary_file"]).read_text().split():
        a, b = new / "clips" / f"{k}.npz", ref / "clips" / f"{k}.npz"
        if not a.exists() or not b.exists():
            per[k] = {"bitwise": False, "reason": "missing " + ("new" if not a.exists() else "reference")}
            continue
        with np.load(a) as x, np.load(b) as y:
            same = set(x.files) == set(y.files) and all(
                x[f].dtype == y[f].dtype and x[f].shape == y[f].shape and np.array_equal(x[f], y[f]) for f in x.files)
        per[k] = {"bitwise": bool(same)}
    return {"model": f"{kind}:{ident}", "compared": now(), "all_bitwise": all(v["bitwise"] for v in per.values()), "subjects": per}


def stage_extract_part(cfg, level: str, part: int) -> int:
    """One GPU: its models one after the other, each in its own process (ext1's scheme). Canary after a pilot model."""
    root = Path(cfg["root"])
    models = models_A(cfg) if level == "A" else [("ckpt", h) for h in cfg["hcpya"]]
    mine = parts(models)[part]
    stopf = root / "extract_stop.json"
    for kind, ident in mine:
        if stopf.exists():
            print(f"[extract] part {part}: stop flag present; not starting {kind}:{ident}", flush=True)
            return 1
        print(f"[extract] {level} part {part} {kind}:{ident} start {now()}", flush=True)
        rc = subprocess.run([sys.executable, str(ME), "_stage", "extract-one", "--config", cfg["config_path"], "--level", level,
                             "--model", f"{kind}:{ident}"]).returncode
        print(f"[extract] {level} part {part} {kind}:{ident} end {now()} rc={rc}", flush=True)
        if rc != 0:
            write_json(stopf, {"time": now(), "reason": f"{level} {kind}:{ident} rc={rc}", "part": part})
            return 1
        if level == "A" and (kind, ident) in CANARY_MODELS:
            cp = root / "canary" / f"{kind}_{ident.replace('/', '_')}.json"
            c = canary_compare(cfg, kind, ident)
            write_json(cp, c)
            print(f"[extract] canary {kind}:{ident}: all_bitwise={c['all_bitwise']}", flush=True)
            if not c["all_bitwise"]:
                write_json(stopf, {"time": now(), "reason": f"canary mismatch {kind}:{ident}",
                                   "subjects": {k: v for k, v in c["subjects"].items() if not v["bitwise"]}})
                return 1
    return 0


def stage_extract(cfg, level: str) -> int:
    root = Path(cfg["root"])
    stopf = root / "extract_stop.json"
    if stopf.exists():
        shutil.move(str(stopf), str(root / f"extract_stop.before_{stamp()}.json"))
    procs = []
    for part in (0, 1):
        if cfg["device"] == "cuda":
            g = str(cfg["gpus"][part])
            env = {**os.environ, "CUDA_VISIBLE_DEVICES": g, "CUDA_DEVICE_ORDER": "PCI_BUS_ID", "OMP_NUM_THREADS": "8",
                   "OPENBLAS_NUM_THREADS": "8", "MKL_NUM_THREADS": "8"}
        else:
            env = {**os.environ, "CUDA_VISIBLE_DEVICES": "", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                   "MKL_NUM_THREADS": "1"}
        procs.append(subprocess.Popen([sys.executable, str(ME), "_stage", "extract-part", "--config", cfg["config_path"],
                                       "--level", level, "--part", str(part)], env=env, start_new_session=True))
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
    print(f"[extract] {level} {'DONE' if ok else 'FAILED'} {rcs}", flush=True)
    return 0 if ok else 1


# ----------------------------------------------------------------------------- verify
def check_model_dir(d: Path, plan) -> dict:
    import numpy as np
    sys.path.insert(0, str(REPO / "scripts"))
    import ext1_analysis_v4 as e4
    runs, k18, k16 = plan
    bad = {}
    for r in runs:
        sh = r["shard"]
        z, q = d / "clips" / f"{sh}.npz", d / "clips" / f"{sh}.qc.json"
        if not z.exists() or not q.exists():
            bad[sh] = "missing"
            continue
        n_rows = len({int(c["block_index"]) for c in k18[sh]} | {int(c["block_index"]) for c in k16[sh]})
        with np.load(z) as a:
            shapes = (a["mean1024"].shape == (n_rows, 1024) and a["temporal4096"].shape == (n_rows, 4096)
                      and a["meansd2048"].shape == (n_rows, 2048) and len(a["block_index"]) == n_rows)
            finite = all(np.isfinite(a[f]).all() for f in a.files if a[f].dtype.kind == "f")
        qc = json.loads(q.read_text())
        clips = all(c["n_nan"] == 0 and c["n_inf"] == 0 and c["pooled_finite"] for c in qc["clips"])
        e4.release_file_cache(z)
        if not (shapes and finite and clips):
            bad[sh] = {"shapes": bool(shapes), "finite": bool(finite), "clips": bool(clips)}
    return {"dir": str(d), "complete": (d / "extraction_run.json").exists(), "n_expected": len(runs),
            "n_bad": len(bad), "bad": dict(list(bad.items())[:20]), "ok": (d / "extraction_run.json").exists() and not bad}


def stage_verify(cfg) -> int:
    res = {}
    for level, models in (("A", models_A(cfg)), ("R_hcpya", [("ckpt", h) for h in cfg["hcpya"]])):
        plan, _ = plan_for(cfg, level)
        for kind, ident in models:
            res[f"{level}:{kind}:{ident}"] = check_model_dir(emb_dir(cfg, level, kind, ident), plan)
    canary = {p.name: json.loads(p.read_text())["all_bitwise"] for p in sorted((Path(cfg["root"]) / "canary").glob("*.json"))}
    ok = all(v["ok"] for v in res.values()) and len(canary) == len(CANARY_MODELS) and all(canary.values())
    write_json(Path(cfg["root"]) / "verify" / "embedding_verification.json",
               {"created": now(), "all_ok": ok, "canary": canary, "models": res})
    print(f"[verify] {sum(v['ok'] for v in res.values())} / {len(res)} model outputs ok; canary {canary}; all_ok={ok}", flush=True)
    return 0 if ok else 1


def dryrun_extract(cfg) -> int:
    """Read-only: the production extraction command lines (part and per-model), GPU per part, output directory state,
    and the frozen pre-run check of every weight file (b31_extract_embeddings.verify_checkpoint: sha256, config, pinned
    tree) with the same registry and HF cache re-pointing as stage_extract_one. Writes nothing; no GPU is used."""
    sys.path.insert(0, str(REPO / "scripts"))
    import b31_extract_13ckpt_v2 as wrap
    import b31_extract_embeddings as ex

    reg = wrap.registry() + list(cfg["hcpya_registry"])
    base = ex.load_config()
    vcfg = {**base, "checkpoints": reg}
    py, cp = cfg["venv_python"], cfg["config_path"]
    bad = 0
    for level, models in (("A", models_A(cfg)), ("R_hcpya", [("ckpt", h) for h in cfg["hcpya"]])):
        lv = "A" if level == "A" else "R_hcpya"
        for part, mine in enumerate(parts(models)):
            g = cfg["gpus"][part]
            print(f"\n[{level} part {part}] CUDA_VISIBLE_DEVICES={g} CUDA_DEVICE_ORDER=PCI_BUS_ID OMP_NUM_THREADS=8 "
                  f"{shlex.join([py, str(ME), '_stage', 'extract-part', '--config', cp, '--level', level, '--part', str(part)])}")
            for kind, ident in mine:
                ck = ident if kind == "ckpt" else ARCH
                ex.HF_CACHE = Path(cfg["hf_cache_hcpya"] if ck.startswith("hcpya") else cfg["hf_cache_main"])
                try:
                    v = ex.verify_checkpoint(vcfg, ck)
                    ok = v["weights_sha256"] == v["weights_sha256_expected"] and not v.get("problems")
                    note = f"weights sha256 ok={v['weights_sha256'] == v['weights_sha256_expected']} problems={v.get('problems')}"
                except (Exception, SystemExit) as exc:  # noqa: BLE001 -- reported (verify_checkpoint raises SystemExit)
                    ok, note = False, f"{type(exc).__name__}: {exc}"[:300]
                out = emb_dir(cfg, lv, kind, ident)
                state = "complete" if (out / "extraction_run.json").exists() else ("partial" if out.exists() else "absent")
                bad += (not ok) + (state != "absent")
                print(f"  {shlex.join([py, str(ME), '_stage', 'extract-one', '--config', cp, '--level', level, '--model', f'{kind}:{ident}'])}"
                      f"\n      weights {ck} ({ex.HF_CACHE.name}): {'ok' if ok else 'NO'} {note}; output {out}: {state}")
    print(f"\ndry-run: {bad} problem(s); nothing was written")
    return 0 if bad == 0 else 1


def cmd_stage(argv) -> int:
    cfg = load_cfg_arg(argv)
    require_parent(cfg)
    name = argv[0]
    arg = lambda f: argv[argv.index(f) + 1]  # noqa: E731
    if name == "build_check":
        return stage_build_check(cfg)
    if name == "select_A":
        return stage_select_A(cfg)
    if name == "extract":
        return stage_extract(cfg, arg("--level"))
    if name == "extract-part":
        return stage_extract_part(cfg, arg("--level"), int(arg("--part")))
    if name == "extract-one":
        kind, ident = arg("--model").split(":", 1)
        return stage_extract_one(cfg, arg("--level"), kind, ident)
    if name == "verify":
        return stage_verify(cfg)
    sys.exit(f"unknown stage {name}")


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["_scoped"]:
        return cmd_scoped(argv[1:])
    if argv[:1] == ["_stage"]:
        return cmd_stage(argv[1:])
    if argv[:1] == ["_dryrun-extract"]:               # read-only; production config; nothing written
        return dryrun_extract(default_cfg())
    if argv[:1] == ["_rehearsal"]:     # _rehearsal <config> [plan|start]: root under the scratch parent; no guard flag
        cfg = json.loads(Path(argv[1]).read_text())
        if not rehearsal(cfg):
            sys.exit("refusing: _rehearsal needs a config with rehearsal=true and a root under the scratch parent")
        return main_launch([], cfg, start=argv[2:3] == ["start"])
    return main_launch(argv)


if __name__ == "__main__":
    raise SystemExit(main())
