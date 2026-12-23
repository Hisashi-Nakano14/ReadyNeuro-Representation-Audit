#!/usr/bin/env python
"""ext1 unattended chain v3 (artifacts/ext1_run_plan_v5.md; amendment artifacts/ext1_analysis_code_amendment_v4.md).
v2 (scripts/ext1_unattended_chain_v2.py) is kept unchanged. Changes from v2:
  * the analysis code is scripts/ext1_analysis_v4.py and the required tag is ext1-analysis-code-freeze-v4 (v4 changes
    only the import of the BIDS-name parser in the analyze stage, which stopped chain v2 on 2026-12-07);
  * it runs the analyze stage only: it refuses to start unless select, extract, verify and features are recorded "ok"
    in CHAIN_STATUS.json (chain v2, code v3, 2026-12-07) and the analyze stage has no "ok" result; their outputs are
    used as they are, and the status file records which code made which output (`code_versions`);
  * the failed analyze attempt of chain v2 (record and stop reason) is moved to `failed_attempts` before the new attempt
    (a copy of the status file is kept in chain/CHAIN_STATUS.before_v3.<time>.json); its log stays as it is
    (ext1_analyze_v2.log); chain v3 writes ext1_chain_v3.log and ext1_analyze_v3.log;
  * bookkeeping: chain_version "v3", scope description ext1-chain-v3; the lock is chain_v3.lock and chain v2's lock
    (chain_v2.lock) is also taken, so v2 and v3 cannot run at the same time; the check for earlier processes also covers
    chain v2 and analysis v4.
The memory-limited scopes, the limits, the status records and the rest are as in v2.

ext1 unattended chain v2 (artifacts/ext1_run_plan_v4.md; amendment artifacts/ext1_analysis_code_amendment_v3.md;
incident artifacts/ext1_incident_20261204_oom_v1.md). v1 (scripts/ext1_unattended_chain_v1.py) is kept unchanged.

Changes from v1:
  * it calls the v3 analysis code (scripts/ext1_analysis_v3.py, tag ext1-analysis-code-freeze-v3), which releases the
    page cache of the shards as it reads them (the cause of the 2026-12-04 stop);
  * every stage runs in its own memory-limited systemd user scope
        systemd-run --user --scope --unit=ext1-chain-<stage>-<time> -p MemoryMax=<limit> -p MemorySwapMax=0 <command>
    If a stage exceeds its limit, the kernel kills that stage only (the desktop session is not involved); the chain
    records status "stopped" with the reason and exits (an extraction part killed this way is not retried). Before
    starting, the chain checks that such a scope can be created, and that no ext1-chain-* scope is still running;
  * at each start it releases the page cache of the ext1 shards (posix_fadvise DONTNEED; the files do not change) and
    records the memory before and after;
  * a status left at "running" by an interrupted run (2026-12-04: systemd-oomd killed the session during select) is
    handled: stages that started but have no result are recorded as interrupted and run again from the beginning; a
    partial output of such a stage is moved to a name with the time (never deleted); finished stages (the wait for and
    the record of the preprocessing) are skipped;
  * the Linger setting of the user at start is recorded; if it is "no", the log says that the chain stops when the
    desktop session ends;
  * a lock file prevents two chains at once; stage limits can be raised on a restart (--limit STAGE=GiB), within a
    total of 180 GiB for the stages that run at the same time.
Otherwise as v1: each stage runs only if the previous one succeeded; one automatic retry of a failed extraction part;
no git operation; nothing is deleted; the same command resumes after a stop.

  # what would run (no job):
  /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_unattended_chain_v3.py --dry-run
"""

from __future__ import annotations

import csv
import datetime as dt
import fcntl
import getpass
import json
import os
import shlex
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
VENV = "/home/test/CortexMAE-ReadyNeuro/.venv/bin/python"
PROBE = "/data1/test/venvs/b31-probe/bin/python"
V4 = "/home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v4.py"
GUARD = "--i-am-the-user-starting-a-long-job"
TAGS = ("ext1-prereg-freeze-v1", "ext1-analysis-code-freeze-v4")
DONE_BEFORE = ("select", "extract", "verify", "features")          # chain v2 (code v3), 2026-12-07; never run by v3
CODE_VERSIONS = {s: "chain v2 with scripts/ext1_analysis_v3.py (tag ext1-analysis-code-freeze-v3), 2026-12-07; output reused "
                    "as it is (v4 changes only the import in the analyze stage)" for s in DONE_BEFORE} | {
                 "analyze": "chain v3 with scripts/ext1_analysis_v4.py (tag ext1-analysis-code-freeze-v4)"}
DECISIONS = {"use both GPUs (0 and 1)": [0, 1], "use GPU 0 only": [0], "use GPU 1 only": [1]}
POLL_S, WAIT_MAX_S = 300, 96 * 3600
CONCURRENT_MAX_GIB = 180
# Memory limit per stage scope (GiB; systemd "G" = GiB), about twice the estimate of artifacts/ext1_run_plan_v4.md.
LIMITS_GIB = {"select": 12, "extract": 48, "verify": 24, "features": 12, "analyze": 8}
RESOURCES = {"wait_preprocess": "none (sleeps)",
             "record_preprocess": "1 core, < 1 GB",
             "select": "8 threads; measured peak RSS 3.5 GiB, scope 4.6 GiB (+ the shard being read, <= 1.6 GB); estimate <= 6.2 GiB",
             "extract": "per part: 1 GPU, 8 threads, 1.5 GiB VRAM; host RSS not measured (estimate 8-10 GiB) + page cache of "
                        "9 x 1.2 GB weights and ~5 GB outputs; estimate <= 25 GiB per part",
             "verify": "8 threads; RSS < 1 GiB (reads outputs file by file) + page cache of ~10 GB outputs; estimate <= 11 GiB",
             "features": "8 threads; measured RSS 2.7-3.6 GiB on 5-20 ext1 subjects, 4.4 GiB on b31 105 (largest run); "
                         "estimate <= 6 GiB",
             "analyze": "8 processes x 1 thread + 1 process; measured scope peak 0.9 GiB on synthetic data of the ext1 size; "
                        "estimate <= 4 GiB"}


@dataclass
class Paths:
    ext1: Path = Path("/data1/test/readyneuro/ext1")
    art: Path = REPO / "artifacts"
    feat: Path = Path("/data1/test/readyneuro/baselines/ext1_v1")
    emb: Path = Path("/data1/test/readyneuro/embeddings/ext1_v1")
    emb_random: Path = Path("/data1/test/readyneuro/embeddings/ext1_v1_random_init")
    extra: dict = field(default_factory=dict)

    @property
    def logs(self) -> Path: return self.ext1 / "logs"
    @property
    def status(self) -> Path: return self.ext1 / "CHAIN_STATUS.json"
    @property
    def complete(self) -> Path: return self.ext1 / "CHAIN_COMPLETE.json"
    @property
    def pre_done(self) -> Path: return self.ext1 / "build" / "PREPROCESS_COMPLETE.json"
    @property
    def shards(self) -> Path: return self.ext1 / "build" / "shards" / "train" / "native"
    @property
    def res(self) -> Path: return self.art / "ext1_results"
    @property
    def sel(self) -> Path: return self.res / "selection"
    @property
    def chain_dir(self) -> Path: return self.ext1 / "chain"
    @property
    def lock(self) -> Path: return self.ext1 / "chain" / "chain_v3.lock"
    @property
    def lock_v2(self) -> Path: return self.ext1 / "chain" / "chain_v2.lock"
    @property
    def chain_log(self) -> Path: return self.logs / "ext1_chain_v3.log"


# ----------------------------------------------------------------------------- commands (run plan v4)
def commands(gpus: list[int]) -> dict:
    cpu8 = "env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES="

    def ext(part: int, gpu: int) -> str:
        return (f"env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID "
                f"CUDA_VISIBLE_DEVICES={gpu} HF_HUB_OFFLINE=1 {VENV} {V4} extract --part={part} {GUARD}")
    if len(gpus) == 2:
        extract = [[(0, ext(0, 0)), (1, ext(1, 1))]]                 # parallel group
    else:
        extract = [[(0, ext(0, gpus[0]))], [(1, ext(1, gpus[0]))]]   # sequential on the one GPU
    return {"select": f"{cpu8} {VENV} {V4} select",
            "extract": extract,
            "verify": f"env OMP_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= {VENV} {V4} verify",
            "features": f"{cpu8} {VENV} {V4} features",
            "analyze": f"{cpu8} {PROBE} {V4} analyze"}


STAGE_LOGS = {"select": "ext1_select_v3.log", "verify": "ext1_verify_v3.log", "features": "ext1_features_v3.log",
              "analyze": "ext1_analyze_v3.log"}


def scope_prefix(unit: str, limit_gib: float) -> str:
    return (f"systemd-run --user --scope --quiet --unit={unit} -p MemoryMax={limit_gib:g}G -p MemorySwapMax=0 "
            f"--description=ext1-chain-v3")


def concurrent_total(limits: dict, n_parallel_extract: int) -> float:
    """Largest sum of limits of stages that run at the same time (only the extraction parts run together)."""
    return max(limits["extract"] * n_parallel_extract, *(limits[k] for k in ("select", "verify", "features", "analyze")))


# ----------------------------------------------------------------------------- system probes (replaced in tests)
def probe_scope() -> tuple[bool, str]:
    """Can a memory-limited user scope without swap be created? (runs /bin/true inside one)"""
    try:
        r = subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "-p", "MemoryMax=256M", "-p", "MemorySwapMax=0",
                            "/bin/true"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, f"{type(e).__name__}: {e}"
    return r.returncode == 0, (r.stderr or r.stdout).strip()[:300]


def running_chain_scopes() -> list[str]:
    r = subprocess.run(["systemctl", "--user", "list-units", "--type=scope", "--state=running", "--plain", "--no-legend",
                        "ext1-chain-*"], capture_output=True, text=True)
    return [ln.split()[0] for ln in r.stdout.splitlines() if ln.strip()]


def running_ext1_processes() -> list[str]:
    """Processes of an earlier chain or analysis still alive (pgrep from a list argv does not match itself)."""
    r = subprocess.run(["pgrep", "-af", r"ext1_unattended_chain_v[12]\.py|ext1_analysis_v[234]\.py"], capture_output=True, text=True)
    return [ln for ln in r.stdout.splitlines() if ln.strip()]


def scope_was_oom_killed(unit: str) -> bool:
    r = subprocess.run(["journalctl", "--user", "-u", f"{unit}.scope", "-o", "cat", "--no-pager"], capture_output=True, text=True)
    return "oom-kill" in r.stdout or "OOM killer" in r.stdout


def linger() -> str:
    r = subprocess.run(["loginctl", "show-user", getpass.getuser(), "-p", "Linger", "--value"], capture_output=True, text=True)
    return r.stdout.strip() or f"unknown ({r.stderr.strip()[:100]})"


def meminfo_gib() -> dict:
    vals = {}
    for ln in Path("/proc/meminfo").read_text().splitlines():
        k, v = ln.split(":", 1)
        if k in ("MemTotal", "MemFree", "MemAvailable", "Cached", "SwapTotal", "SwapFree"):
            vals[k] = round(int(v.split()[0]) / 2**20, 1)
    return vals


def release_cache(paths: list[Path]) -> int:
    n = 0
    for p in paths:
        try:
            fd = os.open(str(p), os.O_RDONLY)
        except OSError:
            continue
        try:
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
            n += 1
        except OSError:
            pass
        finally:
            os.close(fd)
    return n


# ----------------------------------------------------------------------------- state
def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%dT%H%M%S")


class Chain:
    def __init__(self, paths: Paths, runner=None, sleep=time.sleep, git_tags=None, clock=time.time, limits=None,
                 probe=probe_scope, running_scopes=running_chain_scopes, running_procs=running_ext1_processes,
                 oom_check=scope_was_oom_killed,
                 linger_fn=linger, mem_fn=meminfo_gib, release_fn=release_cache):
        self.p, self.sleep, self.clock = paths, sleep, clock
        self.runner = runner or self._run
        self.git_tags = git_tags or (lambda: set(subprocess.run(["git", "-C", str(REPO), "tag", "-l"],
                                                                capture_output=True, text=True).stdout.split()))
        self.limits = dict(LIMITS_GIB) | dict(limits or {})
        self.probe, self.running_scopes, self.running_procs, self.oom_check = probe, running_scopes, running_procs, oom_check
        self.linger_fn, self.mem_fn, self.release_fn = linger_fn, mem_fn, release_fn
        self.state = json.loads(self.p.status.read_text()) if self.p.status.exists() else {"stages": {}, "events": []}
        self.state.setdefault("events", [])
        self._n = 0

    # -- bookkeeping
    def log(self, msg: str):
        self.p.logs.mkdir(parents=True, exist_ok=True)
        with open(self.p.chain_log, "a") as f:
            f.write(f"{now()} {msg}\n")
        print(f"[ext1-chain-v3] {msg}", flush=True)

    def save(self):
        self.p.ext1.mkdir(parents=True, exist_ok=True)
        tmp = self.p.status.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.state, indent=1, default=str))
        tmp.replace(self.p.status)

    def event(self, **kw):
        self.state["events"].append({"time": now(), **kw})
        self.save()

    def mark(self, stage: str, **kw):
        s = self.state["stages"].setdefault(stage, {"resources_estimate": RESOURCES.get(stage, "")})
        s.update(kw)
        self.save()

    def stop(self, stage: str, reason: str) -> int:
        self.state.update({"status": "stopped", "stopped_at_stage": stage, "reason": reason, "stopped": now()})
        self.save()
        self.log(f"STOPPED at {stage}: {reason}")
        return 2

    # -- running one stage command in its own memory-limited scope
    def unit(self, stage: str) -> str:
        self._n += 1
        return f"ext1-chain-{stage}-{stamp()}-{self._n}"

    def scoped(self, stage: str, cmd: str) -> tuple[str, str]:
        key = "extract" if stage.startswith("extract") else stage
        u = self.unit(stage)
        return u, f"{scope_prefix(u, self.limits[key])} {cmd}"

    def _run(self, cmd: str, log: Path) -> int:
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a") as fh:
            fh.write(f"=== {now()} {cmd}\n")
            fh.flush()
            return subprocess.run(shlex.split(cmd), cwd=str(REPO), stdout=fh, stderr=subprocess.STDOUT).returncode

    def killed_by_limit(self, unit: str, rc: int) -> bool:
        return rc in (-9, 137) and self.oom_check(unit)

    # -- start conditions
    def start_reasons(self, argv) -> tuple[list[str], list[int] | None]:
        out, gpus = [], None
        if GUARD not in argv:
            out.append(f"{GUARD} missing")
        have = self.git_tags()
        out += [f"tag {t} missing" for t in TAGS if t not in have]
        rec = self.p.art / "ext1_prereg_external_record_v1.md"
        txt = rec.read_text() if rec.exists() else ""
        if "検証の結果" not in txt or "Verification: OK" not in txt:
            out.append(f"{rec.name}: missing or not verified")
        ptr = self.p.res / "gpu_decision.latest"
        if not ptr.exists():
            out.append("GPU decision report missing")
        else:
            dec = json.loads((self.p.res / ptr.read_text().strip()).read_text()).get("decision")
            gpus = DECISIONS.get(dec)
            if gpus is None:
                out.append(f"GPU decision does not allow extraction: {dec!r}")
        ok, detail = self.probe()
        if not ok:
            out.append(f"a memory-limited user scope cannot be created (systemd-run --user --scope): {detail}")
        busy = self.running_scopes()
        if busy:
            out.append(f"ext1-chain scopes still running: {busy}")
        procs = self.running_procs()
        if procs:
            out.append(f"earlier ext1 chain/analysis processes still running (pid: command): "
                       f"{[ln[:120] for ln in procs[:3]]}")
        if gpus is not None and concurrent_total(self.limits, 2 if len(gpus) == 2 else 1) > CONCURRENT_MAX_GIB:
            out.append(f"memory limits of stages running together exceed {CONCURRENT_MAX_GIB} GiB: {self.limits}")
        not_ok = [s for s in DONE_BEFORE if not self.done(s)]
        if not_ok:
            out.append(f"chain v3 runs the analyze stage only; stages not recorded ok in {self.p.status.name}: {not_ok}")
        if self.done("analyze") or (self.p.res / "ext1_results_v1.json").exists():
            out.append("the analyze stage already has a result")
        return out, gpus

    # -- stale state of an interrupted run
    def recover_interrupted(self):
        if self.state.get("status") != "running":
            return
        ts = stamp()
        self.p.chain_dir.mkdir(parents=True, exist_ok=True)
        snap = self.p.chain_dir / f"CHAIN_STATUS.before_v2_recovery.{ts}.json"
        shutil.copy2(self.p.status, snap)                            # copy, the original is rewritten below
        interrupted = []
        for stage, rec in list(self.state["stages"].items()):
            if rec.get("started") and not rec.get("result"):
                interrupted.append({"stage": stage, **rec})
                del self.state["stages"][stage]                      # runs again from the beginning
        moved = []
        names = {i["stage"] for i in interrupted}
        if "select" in names and self.p.sel.exists():
            moved.append(self._move_aside(self.p.sel, ts))
        if "features" in names and self.p.feat.exists() and not (self.p.feat / "features_qc.json").exists():
            moved.append(self._move_aside(self.p.feat, ts))
        if "extract" in names:
            for part in (0, 1):
                m = self._archive_part_log(part, "interrupted_previous_run")
                if m:
                    moved.append(m)
        self.state.setdefault("interrupted_attempts", []).append(
            {"detected": now(), "previous_status": "running", "previous_started": self.state.get("started"),
             "stages_without_result": interrupted, "partial_outputs_moved_to": moved, "status_snapshot": str(snap)})
        self.state["status"] = "interrupted (recovered by v2)"
        self.save()
        self.log(f"previous run left status 'running' without an end record; interrupted stages {sorted(names)} will run "
                 f"again from the beginning; moved: {moved or 'nothing'}; snapshot {snap}")

    def keep_failed_analyze(self):
        """The failed analyze attempt of chain v2 (and the stop record) go to `failed_attempts`; a copy of the status
        file is kept. The stage then runs as a new attempt."""
        rec = self.state["stages"].get("analyze")
        if not rec or rec.get("result") == "ok":
            return
        self.p.chain_dir.mkdir(parents=True, exist_ok=True)
        snap = self.p.chain_dir / f"CHAIN_STATUS.before_v3.{stamp()}.json"
        shutil.copy2(self.p.status, snap)
        stop = {k: self.state.get(k) for k in ("status", "stopped_at_stage", "reason", "stopped", "chain_version")}
        self.state.setdefault("failed_attempts", []).append(
            {"stage": "analyze", "recorded_by": "chain v3", "detected": now(), "record": rec, "chain_stop": stop,
             "note": "no result file was written and no value was printed (ModuleNotFoundError in study_manufacturers, "
                     "code v3); counted as a failed attempt without results, not as the preregistered run "
                     "(user decision 2026-12-08; amendment v4)", "status_snapshot": str(snap)})
        del self.state["stages"]["analyze"]
        self.state.pop("stopped", None)
        self.save()
        self.log(f"failed analyze attempt of {stop.get('chain_version')} kept in failed_attempts (log {rec.get('log')}); "
                 f"snapshot {snap}")

    def _move_aside(self, path: Path, ts: str) -> str:
        dst = path.with_name(f"{path.name}.interrupted_{ts}")
        shutil.move(str(path), str(dst))                             # moved, never deleted
        return str(dst)

    # -- stages
    def done(self, stage: str) -> bool:
        return self.state["stages"].get(stage, {}).get("result") == "ok"

    def wait_preprocess(self) -> bool:
        t0 = self.clock()
        self.mark("wait_preprocess", started=now())
        while not self.p.pre_done.exists():
            if self.clock() - t0 > WAIT_MAX_S:
                self.mark("wait_preprocess", ended=now(), result="timeout")
                return False
            self.log(f"waiting for {self.p.pre_done.name}")
            self.sleep(POLL_S)
        self.mark("wait_preprocess", ended=now(), result="ok")
        return True

    def record_preprocess(self):
        b = self.p.ext1 / "build"
        last = {}
        if (b / "preprocess_status.csv").exists():
            for r in csv.DictReader(open(b / "preprocess_status.csv")):
                last[r["key"]] = r
        failed = [{"key": k, "status": r["status"], "error": r["error"][:300]} for k, r in sorted(last.items())
                  if not (r["status"] == "ok" or r["status"].startswith("skipped"))]
        not_ver = list(csv.DictReader(open(b / "not_verified_subjects.csv"))) if (b / "not_verified_subjects.csv").exists() else []
        summ = {"complete_marker": json.loads(self.p.pre_done.read_text()), "n_ok_or_complete": len(last) - len(failed),
                "n_failed_after_retry": len(failed), "failed": failed, "n_not_verified": len(not_ver), "not_verified": not_ver}
        self.p.chain_dir.mkdir(parents=True, exist_ok=True)
        (self.p.chain_dir / "preprocess_summary.json").write_text(json.dumps(summ, indent=1))
        self.mark("record_preprocess", result="ok", ended=now(), n_ok=summ["n_ok_or_complete"], n_failed=len(failed),
                  n_not_verified=len(not_ver), summary=str(self.p.chain_dir / "preprocess_summary.json"))

    def release_shard_cache(self):
        before = self.mem_fn()
        n = self.release_fn(sorted(self.p.shards.glob("*.tar")) if self.p.shards.exists() else [])
        after = self.mem_fn()
        self.event(what="page cache of the shards released at start", n_files=n, memory_gib_before=before, memory_gib_after=after)
        self.log(f"page cache of {n} shard files released; MemAvailable {before.get('MemAvailable')} -> {after.get('MemAvailable')} GiB")

    def simple(self, stage: str, cmd: str) -> tuple[int, bool]:
        """(return code, killed at the memory limit)"""
        log = self.p.logs / STAGE_LOGS[stage]
        unit, full = self.scoped(stage, cmd)
        self.mark(stage, started=now(), command=full, log=str(log), scope_unit=unit, memory_limit_gib=self.limits[stage])
        self.log(f"{stage}: start (scope {unit}, MemoryMax {self.limits[stage]} GiB, no swap)")
        rc = self.runner(full, log)
        killed = rc != 0 and self.killed_by_limit(unit, rc)
        self.mark(stage, ended=now(), return_code=rc, killed_at_memory_limit=killed)
        self.log(f"{stage}: rc={rc}{' (killed at the memory limit)' if killed else ''}")
        return rc, killed

    def _archive_part_log(self, part: int, label: str) -> str | None:
        src = self.p.logs / f"ext1_extract_part{part}.log"
        if not src.exists():
            return None
        dst = self.p.logs / "chain_failed_attempts" / f"ext1_extract_part{part}.{label}.{dt.datetime.now():%Y%m%dT%H%M%S}.log"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))                              # moved, never deleted
        return str(dst)

    def extract(self, groups) -> str | None:
        """None on success, else the reason to stop."""
        prev = self.state["stages"].get("extract", {})
        if prev.get("result") == "failed":                           # restart after a stopped chain: keep old logs aside
            for part in (0, 1):
                moved = self._archive_part_log(part, "previous_chain_run")
                if moved:
                    prev.setdefault("attempts", []).append({"part": part, "previous_log_moved_to": moved})
            prev.pop("result", None)
        self.mark("extract", started=now(), commands=[[c for _, c in g] for g in groups], memory_limit_gib_per_part=self.limits["extract"])
        attempts = self.state["stages"]["extract"].setdefault("attempts", [])
        for group in groups:
            pending = list(group)
            for attempt in (1, 2):                                   # one automatic retry per part
                jobs = [(part, *self.scoped(f"extract-part{part}", cmd)) for part, cmd in pending]
                for part, unit, _ in jobs:
                    self.log(f"extract part {part} attempt {attempt}: start (scope {unit}, MemoryMax {self.limits['extract']} GiB)")
                with ThreadPoolExecutor(len(jobs)) as pool:
                    rcs = list(pool.map(lambda j: self.runner(j[2], self.p.logs / f"ext1_extract_part{j[0]}.log"), jobs))
                killed = []
                for (part, unit, _), rc in zip(jobs, rcs):
                    k = rc != 0 and self.killed_by_limit(unit, rc)
                    attempts.append({"part": part, "attempt": attempt, "return_code": rc, "scope_unit": unit,
                                     "killed_at_memory_limit": k, "ended": now()})
                    self.log(f"extract part {part} attempt {attempt}: rc={rc}{' (killed at the memory limit)' if k else ''}")
                    if k:
                        killed.append(part)
                self.save()
                if killed:
                    self.mark("extract", ended=now(), result="failed", failed_parts=killed)
                    return (f"extraction part(s) {killed} exceeded the memory limit of {self.limits['extract']} GiB "
                            f"(killed in their own scope; not retried)")
                failed = [pc for pc, rc in zip(pending, rcs) if rc != 0 or not self._part_done(pc[0])]
                if not failed:
                    break
                if attempt == 2:
                    self.mark("extract", ended=now(), result="failed", failed_parts=[p for p, _ in failed])
                    return "an extraction part failed twice"
                for part, _ in failed:                               # keep the failed attempt's log (not deleted)
                    moved = self._archive_part_log(part, "attempt1")
                    if moved:
                        attempts.append({"part": part, "attempt1_log_moved_to": moved})
                self.save()
                pending = failed
        self.mark("extract", ended=now(), result="ok")
        return None

    def _part_done(self, part: int) -> bool:
        log = self.p.logs / f"ext1_extract_part{part}.log"
        return log.exists() and f"[ext1-extract] part {part} DONE" in log.read_text(errors="replace")

    def latest_ok(self, stem: str) -> bool:
        ptr = self.p.res / f"{stem}.latest"
        return ptr.exists() and bool(json.loads((self.p.res / ptr.read_text().strip()).read_text()).get("all_ok"))

    def _limit_reason(self, stage: str, rc: int, killed: bool, what: str) -> str:
        return (f"{stage} exceeded its memory limit of {self.limits[stage]} GiB (killed in its own scope)" if killed
                else f"{what} (rc={rc})")

    # -- the chain
    def run(self, argv) -> int:
        self.p.chain_dir.mkdir(parents=True, exist_ok=True)
        locks = []
        try:
            for path in (self.p.lock_v2, self.p.lock):
                fh = open(path, "a")
                locks.append(fh)
                try:
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except OSError:
                    self.log(f"refusing: another chain holds the lock {path.name}")
                    return 1
            return self._run_locked(argv)
        finally:
            for fh in locks:
                try:
                    fcntl.flock(fh, fcntl.LOCK_UN)
                finally:
                    fh.close()

    def _run_locked(self, argv) -> int:
        reasons, gpus = self.start_reasons(argv)
        if reasons:
            self.log("refusing: " + "; ".join(reasons))
            return 1
        self.recover_interrupted()
        self.keep_failed_analyze()
        cmds = commands(gpus)
        lg = self.linger_fn()
        self.state["code_versions"] = CODE_VERSIONS
        self.state.update({"status": "running", "chain_version": "v3", "started": self.state.get("started", now()), "gpus": gpus,
                           "restarted": now() if self.state.get("started") else None, "linger_at_start": lg,
                           "memory_limits_gib": self.limits})
        self.state.pop("reason", None)
        self.state.pop("stopped_at_stage", None)
        self.save()
        self.log(f"start v3, analyze stage only (GPUs {gpus}; memory limits GiB {self.limits}; Linger={lg})")
        if lg != "yes":
            self.log("Linger is not 'yes': when the desktop session ends, the chain also stops")
        self.release_shard_cache()
        if not self.done("wait_preprocess") and not self.wait_preprocess():
            return self.stop("wait_preprocess", "PREPROCESS_COMPLETE.json did not appear within 96 h")
        if not self.done("record_preprocess"):
            self.record_preprocess()
        # select
        sel = self.p.sel / "selection.json"
        if not self.done("select"):
            if not sel.exists():
                if self.p.sel.exists():                              # partial output of an earlier attempt
                    self.event(what="partial selection output moved", to=self._move_aside(self.p.sel, stamp()))
                rc, killed = self.simple("select", cmds["select"])
                if rc != 0 or not sel.exists():
                    self.mark("select", result="failed")
                    return self.stop("select", self._limit_reason("select", rc, killed, "select failed"))
            self.mark("select", result="ok", stop_rule=json.loads(sel.read_text())["stop_rule"])
        if json.loads(sel.read_text())["stop_rule"] != "EXT1 = PROCEED":
            self.state.update({"status": "finished: EXT1 = STOP", "finished": now()})
            self.save()
            self.p.complete.write_text(json.dumps({"finished": now(), "result": "EXT1 = STOP (fewer than 8 retained studies)",
                                                   "selection": str(sel)}, indent=1))
            self.log("EXT1 = STOP: finished without analysis")
            return 0
        # extract
        if not self.done("extract"):
            why = self.extract(cmds["extract"])
            if why:
                return self.stop("extract", why)
        # verify
        if not self.done("verify"):
            rc, killed = self.simple("verify", cmds["verify"])
            ok = rc == 0 and self.latest_ok("extraction_verification")
            self.mark("verify", result="ok" if ok else "failed", all_ok=ok)
            if not ok:
                return self.stop("verify", self._limit_reason("verify", rc, killed,
                                                              "the saved extraction verification report is not all_ok"))
        # features
        if not self.done("features"):
            if not (self.p.feat / "features_qc.json").exists():
                if self.p.feat.exists():                             # partial output of an earlier attempt
                    self.event(what="partial features output moved", to=self._move_aside(self.p.feat, stamp()))
                rc, killed = self.simple("features", cmds["features"])
                if rc != 0 or not (self.p.feat / "features_qc.json").exists():
                    self.mark("features", result="failed")
                    return self.stop("features", self._limit_reason("features", rc, killed, "features failed"))
            self.mark("features", result="ok")
        # analyze
        out = self.p.res / "ext1_results_v1.json"
        if not self.done("analyze"):
            if not out.exists():
                rc, killed = self.simple("analyze", cmds["analyze"])
                if rc != 0 or not out.exists():
                    self.mark("analyze", result="failed")
                    return self.stop("analyze", self._limit_reason("analyze", rc, killed, "analyze failed"))
            self.mark("analyze", result="ok")
        r = json.loads(out.read_text())
        labels = {"H1": r["H1"]["label"], "H2": r["H2"]["label"], "ASYMMETRY": r["ASYMMETRY"]}
        self.state.update({"status": "complete", "finished": now(), "labels": labels})
        self.save()
        self.p.complete.write_text(json.dumps({"finished": now(), "labels": labels, "results": str(out),
                                               "status_file": str(self.p.status)}, indent=1))
        self.log(f"COMPLETE {labels}")
        return 0


def parse_limits(argv) -> dict:
    out = {}
    for a in argv:
        if a.startswith("--limit="):
            k, v = a.split("=", 1)[1].split("=", 1)
            if k not in LIMITS_GIB:
                sys.exit(f"unknown stage in {a}; stages: {sorted(LIMITS_GIB)}")
            out[k] = float(v)
    return out


def dry_run(paths: Paths, limits: dict) -> int:
    ch = Chain(paths, limits=limits)
    reasons, gpus = ch.start_reasons([GUARD])
    print("start conditions (with the guard flag):", "OK" if not reasons else reasons)
    print(f"Linger now: {linger()}; memory now (GiB): {meminfo_gib()}")
    print(f"status file: {paths.status} (status now: {ch.state.get('status')!r}; stages with a result: "
          f"{[k for k, v in ch.state.get('stages', {}).items() if v.get('result')]}; "
          f"started without a result: {[k for k, v in ch.state.get('stages', {}).items() if v.get('started') and not v.get('result')]})")
    cmds = commands(gpus or [0, 1])
    lim = ch.limits
    print(f"GPUs: {gpus}; memory limits (GiB, no swap): {lim}; largest total at once: "
          f"{concurrent_total(lim, 2 if (gpus or [0, 1]) == [0, 1] else 1)} (max {CONCURRENT_MAX_GIB})")
    print("0 release the page cache of the shards in", paths.shards)
    print("1 wait for", paths.pre_done, f"(every {POLL_S} s, at most 96 h)  [skipped if already ok]")
    print("2 record the preprocessing result ->", paths.chain_dir / "preprocess_summary.json", " [skipped if already ok]")
    skip = {k: ("[skip: ok in status]" if ch.done(k) else "[NOT ok: chain v3 refuses to start]") for k in DONE_BEFORE}
    print("chain v3 runs the analyze stage only; the earlier stages:", skip)
    print("code versions recorded in the status file:", json.dumps(CODE_VERSIONS, indent=1))
    print("3 select:  ", skip["select"], scope_prefix("ext1-chain-select-<time>", lim["select"]), cmds["select"])
    for i, g in enumerate(cmds["extract"]):
        for part, c in g:
            print(f"4 extract (group {i}{', parallel' if len(g) > 1 else ''}) part {part}:", skip["extract"],
                  scope_prefix(f"ext1-chain-extract-part{part}-<time>", lim["extract"]), c)
    print("5 verify:  ", skip["verify"], scope_prefix("ext1-chain-verify-<time>", lim["verify"]), cmds["verify"])
    print("6 features:", skip["features"], scope_prefix("ext1-chain-features-<time>", lim["features"]), cmds["features"])
    print("7 analyze:  [RUNS]" if not ch.done("analyze") else "7 analyze:  [already ok]", scope_prefix("ext1-chain-analyze-<time>", lim["analyze"]), cmds["analyze"])
    print("log:", paths.chain_log, "| complete marker:", paths.complete)
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    sys.path.insert(0, str(REPO / "scripts"))
    paths = Paths()
    limits = parse_limits(argv)
    if "--dry-run" in argv:
        return dry_run(paths, limits)
    return Chain(paths, limits=limits).run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
