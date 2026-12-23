#!/usr/bin/env python
"""ext1 unattended chain v1 (artifacts/ext1_run_plan_v3.md, note artifacts/ext1_unattended_chain_note_v1.md).

Waits for the preprocessing to finish, then calls the FROZEN v2 commands (scripts/ext1_analysis_v2.py, tag
ext1-analysis-code-freeze-v2) in the order of run plan v2: select -> extract (GPU decision) -> verify -> features ->
analyze. Each stage runs only if the previous one succeeded; every go / no-go decision is automatic. No git operation,
nothing is deleted. Started ONCE by the user; restarting the same command skips finished stages.

  # what would run (no GPU, no job):
  /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_unattended_chain_v1.py --dry-run
"""

from __future__ import annotations

import csv
import datetime as dt
import json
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
V2 = "/home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py"
GUARD = "--i-am-the-user-starting-a-long-job"
TAGS = ("ext1-prereg-freeze-v1", "ext1-analysis-code-freeze-v2")
DECISIONS = {"use both GPUs (0 and 1)": [0, 1], "use GPU 0 only": [0], "use GPU 1 only": [1]}
N_MODELS = 18
POLL_S, WAIT_MAX_S = 300, 96 * 3600
RESOURCES = {"wait_preprocess": "none (sleeps; the preprocessing uses its own 12 processes)",
             "record_preprocess": "1 core, < 1 GB",
             "select": "8 threads (1 process), about 2-4 GB",
             "extract": "per GPU part: 1 GPU, 8 CPU threads, about 6-10 GB RAM, about 2 GB VRAM; both parts at once on 2 GPUs",
             "verify": "8 threads, about 2 GB (reads about 10 GB of outputs)",
             "features": "8 threads, about 2-4 GB",
             "analyze": "8 processes x 1 thread (probes) + 1 process with 8 threads, about 8 GB in total"}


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
    def res(self) -> Path: return self.art / "ext1_results"
    @property
    def chain_log(self) -> Path: return self.logs / "ext1_chain_v1.log"


# ----------------------------------------------------------------------------- commands (run plan v2, verbatim)
def commands(gpus: list[int]) -> dict:
    cpu8 = "env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES="

    def ext(part: int, gpu: int) -> str:
        return (f"env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID "
                f"CUDA_VISIBLE_DEVICES={gpu} HF_HUB_OFFLINE=1 {VENV} {V2} extract --part={part} {GUARD}")
    if len(gpus) == 2:
        extract = [[(0, ext(0, 0)), (1, ext(1, 1))]]                 # parallel group
    else:
        extract = [[(0, ext(0, gpus[0]))], [(1, ext(1, gpus[0]))]]   # sequential on the one GPU
    return {"select": f"{cpu8} {VENV} {V2} select",
            "extract": extract,
            "verify": f"env OMP_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= {VENV} {V2} verify",
            "features": f"{cpu8} {VENV} {V2} features",
            "analyze": f"{cpu8} {PROBE} {V2} analyze"}


STAGE_LOGS = {"select": "ext1_select_v1.log", "verify": "ext1_verify_v1.log", "features": "ext1_features_v1.log",
              "analyze": "ext1_analyze_v1.log"}


# ----------------------------------------------------------------------------- state
def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


class Chain:
    def __init__(self, paths: Paths, runner=None, sleep=time.sleep, git_tags=None, clock=time.time):
        self.p, self.sleep, self.clock = paths, sleep, clock
        self.runner = runner or self._run
        self.git_tags = git_tags or (lambda: set(subprocess.run(["git", "-C", str(REPO), "tag", "-l"],
                                                                capture_output=True, text=True).stdout.split()))
        self.state = json.loads(self.p.status.read_text()) if self.p.status.exists() else {"stages": {}, "events": []}

    # -- bookkeeping
    def log(self, msg: str):
        self.p.logs.mkdir(parents=True, exist_ok=True)
        with open(self.p.chain_log, "a") as f:
            f.write(f"{now()} {msg}\n")
        print(f"[ext1-chain] {msg}", flush=True)

    def save(self):
        self.p.ext1.mkdir(parents=True, exist_ok=True)
        tmp = self.p.status.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.state, indent=1, default=str))
        tmp.replace(self.p.status)

    def mark(self, stage: str, **kw):
        s = self.state["stages"].setdefault(stage, {"resources_estimate": RESOURCES.get(stage, "")})
        s.update(kw)
        self.save()

    def stop(self, stage: str, reason: str) -> int:
        self.state.update({"status": "stopped", "stopped_at_stage": stage, "reason": reason, "stopped": now()})
        self.save()
        self.log(f"STOPPED at {stage}: {reason}")
        return 2

    def _run(self, cmd: str, log: Path) -> int:
        log.parent.mkdir(parents=True, exist_ok=True)
        with open(log, "a") as fh:
            fh.write(f"=== {now()} {cmd}\n")
            fh.flush()
            return subprocess.run(shlex.split(cmd), cwd=str(REPO), stdout=fh, stderr=subprocess.STDOUT).returncode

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
        return out, gpus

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
        (self.p.ext1 / "chain").mkdir(parents=True, exist_ok=True)
        (self.p.ext1 / "chain" / "preprocess_summary.json").write_text(json.dumps(summ, indent=1))
        self.mark("record_preprocess", result="ok", ended=now(), n_ok=summ["n_ok_or_complete"], n_failed=len(failed),
                  n_not_verified=len(not_ver), summary=str(self.p.ext1 / "chain" / "preprocess_summary.json"))

    def simple(self, stage: str, cmd: str) -> int:
        log = self.p.logs / STAGE_LOGS[stage]
        self.mark(stage, started=now(), command=cmd, log=str(log))
        self.log(f"{stage}: start")
        rc = self.runner(cmd, log)
        self.mark(stage, ended=now(), return_code=rc)
        self.log(f"{stage}: rc={rc}")
        return rc

    def _archive_part_log(self, part: int, label: str) -> str | None:
        src = self.p.logs / f"ext1_extract_part{part}.log"
        if not src.exists():
            return None
        dst = self.p.logs / "chain_failed_attempts" / f"ext1_extract_part{part}.{label}.{dt.datetime.now():%Y%m%dT%H%M%S}.log"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))                              # moved, never deleted
        return str(dst)

    def extract(self, groups) -> bool:
        prev = self.state["stages"].get("extract", {})
        if prev.get("result") == "failed":                           # restart after a stopped chain: keep old logs aside
            for part in (0, 1):
                moved = self._archive_part_log(part, "previous_chain_run")
                if moved:
                    prev.setdefault("attempts", []).append({"part": part, "previous_log_moved_to": moved})
            prev.pop("result", None)
        self.mark("extract", started=now(), commands=[[c for _, c in g] for g in groups])
        attempts = self.state["stages"]["extract"].setdefault("attempts", [])
        for group in groups:
            pending = list(group)
            for attempt in (1, 2):                                   # one automatic retry per part
                with ThreadPoolExecutor(len(pending)) as pool:
                    rcs = list(pool.map(lambda pc: (pc[0], self.runner(pc[1], self.p.logs / f"ext1_extract_part{pc[0]}.log")), pending))
                for part, rc in rcs:
                    attempts.append({"part": part, "attempt": attempt, "return_code": rc, "ended": now()})
                    self.log(f"extract part {part} attempt {attempt}: rc={rc}")
                self.save()
                failed = [pc for pc, (_, rc) in zip(pending, rcs) if rc != 0 or not self._part_done(pc[0])]
                if not failed:
                    break
                if attempt == 2:
                    self.mark("extract", ended=now(), result="failed", failed_parts=[p for p, _ in failed])
                    return False
                for part, _ in failed:                               # keep the failed attempt's log (not deleted)
                    moved = self._archive_part_log(part, "attempt1")
                    if moved:
                        attempts.append({"part": part, "attempt1_log_moved_to": moved})
                self.save()
                pending = failed
        self.mark("extract", ended=now(), result="ok")
        return True

    def _part_done(self, part: int) -> bool:
        log = self.p.logs / f"ext1_extract_part{part}.log"
        return log.exists() and f"[ext1-extract] part {part} DONE" in log.read_text(errors="replace")

    def latest_ok(self, stem: str) -> bool:
        ptr = self.p.res / f"{stem}.latest"
        return ptr.exists() and bool(json.loads((self.p.res / ptr.read_text().strip()).read_text()).get("all_ok"))

    # -- the chain
    def run(self, argv) -> int:
        reasons, gpus = self.start_reasons(argv)
        if reasons:
            self.log("refusing: " + "; ".join(reasons))
            return 1
        cmds = commands(gpus)
        self.state.update({"status": "running", "started": self.state.get("started", now()), "gpus": gpus,
                           "restarted": now() if self.state.get("started") else None})
        self.state.pop("reason", None)
        self.state.pop("stopped_at_stage", None)
        self.save()
        self.log(f"start (GPUs {gpus})")
        if not self.done("wait_preprocess") and not self.wait_preprocess():
            return self.stop("wait_preprocess", "PREPROCESS_COMPLETE.json did not appear within 96 h")
        if not self.done("record_preprocess"):
            self.record_preprocess()
        # select
        sel = self.p.res / "selection" / "selection.json"
        if not self.done("select"):
            if not sel.exists():
                rc = self.simple("select", cmds["select"])
                if rc != 0 or not sel.exists():
                    self.mark("select", result="failed")
                    return self.stop("select", f"select failed (rc={rc})")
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
            if not self.extract(cmds["extract"]):
                return self.stop("extract", "an extraction part failed twice")
        # verify
        if not self.done("verify"):
            rc = self.simple("verify", cmds["verify"])
            ok = rc == 0 and self.latest_ok("extraction_verification")
            self.mark("verify", result="ok" if ok else "failed", all_ok=ok)
            if not ok:
                return self.stop("verify", "the saved extraction verification report is not all_ok")
        # features
        if not self.done("features"):
            if not (self.p.feat / "features_qc.json").exists():
                rc = self.simple("features", cmds["features"])
                if rc != 0 or not (self.p.feat / "features_qc.json").exists():
                    self.mark("features", result="failed")
                    return self.stop("features", f"features failed (rc={rc})")
            self.mark("features", result="ok")
        # analyze
        out = self.p.res / "ext1_results_v1.json"
        if not self.done("analyze"):
            if not out.exists():
                rc = self.simple("analyze", cmds["analyze"])
                if rc != 0 or not out.exists():
                    self.mark("analyze", result="failed")
                    return self.stop("analyze", f"analyze failed (rc={rc})")
            self.mark("analyze", result="ok")
        r = json.loads(out.read_text())
        labels = {"H1": r["H1"]["label"], "H2": r["H2"]["label"], "ASYMMETRY": r["ASYMMETRY"]}
        self.state.update({"status": "complete", "finished": now(), "labels": labels})
        self.save()
        self.p.complete.write_text(json.dumps({"finished": now(), "labels": labels, "results": str(out),
                                               "status_file": str(self.p.status)}, indent=1))
        self.log(f"COMPLETE {labels}")
        return 0


def dry_run(paths: Paths) -> int:
    ch = Chain(paths)
    reasons, gpus = ch.start_reasons([GUARD])
    print("start conditions (with the guard flag):", "OK" if not reasons else reasons)
    cmds = commands(gpus or [0, 1])
    print(f"GPUs: {gpus}")
    print("1 wait for", paths.pre_done, f"(every {POLL_S} s, at most 96 h)")
    print("2 record the preprocessing result ->", paths.ext1 / "chain" / "preprocess_summary.json")
    print("3 select:  ", cmds["select"])
    for i, g in enumerate(cmds["extract"]):
        for part, c in g:
            print(f"4 extract (group {i}{', parallel' if len(g) > 1 else ''}) part {part}: {c}")
    print("5 verify:  ", cmds["verify"])
    print("6 features:", cmds["features"])
    print("7 analyze: ", cmds["analyze"])
    print("status:", paths.status, "| log:", paths.chain_log, "| complete marker:", paths.complete)
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    sys.path.insert(0, str(REPO / "scripts"))
    paths = Paths()
    if "--dry-run" in argv:
        return dry_run(paths)
    return Chain(paths).run(argv)


if __name__ == "__main__":
    raise SystemExit(main())
