"""Tests for the ext1 unattended chain v2 with stand-in commands (nothing real runs; everything under tmp_path).
The v1 behaviour (order, retry, restart, stop rule, start conditions) is re-tested on v2, plus: memory-limited scope
per stage, a stage killed at its limit -> stopped, recovery of a stale 'running' status, partial outputs moved, Linger
recorded, shard page cache released at start. Two tests use the real `systemd-run --user --scope` with a tiny limit
(a stand-in script allocates 2 GiB inside a 1 GiB scope); they are skipped where no user systemd is available.

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_ext1_unattended_chain_v2.py -q
"""

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ext1_unattended_chain_v2 as ch  # noqa: E402

REAL = [Path("/data1/test/readyneuro/ext1/CHAIN_STATUS.json"), Path("/data1/test/readyneuro/ext1/CHAIN_COMPLETE.json"),
        Path("/data1/test/readyneuro/ext1/logs/ext1_chain_v2.log"), Path("/data1/test/readyneuro/ext1/chain/chain_v2.lock")]
EXISTED = {p: p.exists() for p in REAL}
REAL_STATUS_BYTES = REAL[0].read_bytes() if REAL[0].exists() else None
TAGS = lambda: {"ext1-prereg-freeze-v1", "ext1-analysis-code-freeze-v3"}  # noqa: E731


def setup(tmp_path, decision="use both GPUs (0 and 1)", record=True, pre_done=True):
    p = ch.Paths(ext1=tmp_path / "ext1", art=tmp_path / "art", feat=tmp_path / "feat", emb=tmp_path / "emb",
                 emb_random=tmp_path / "embr")
    (p.res).mkdir(parents=True)
    if record:
        (p.art / "ext1_prereg_external_record_v1.md").write_text("**検証の結果: 2 つ** Verification: OK")
    (p.res / "gpu_decision.X.json").write_text(json.dumps({"decision": decision}))
    (p.res / "gpu_decision.latest").write_text("gpu_decision.X.json\n")
    (p.ext1 / "build").mkdir(parents=True)
    p.shards.mkdir(parents=True)
    for i in range(3):
        (p.shards / f"s{i}.tar").write_bytes(b"x" * 100)
    if pre_done:
        (p.ext1 / "build" / "PREPROCESS_COMPLETE.json").write_text(json.dumps({"ok_or_complete": 3}))
        (p.ext1 / "build" / "preprocess_status.csv").write_text(
            "time,attempt,study,subject,key,status,seconds,error\n"
            "t,1,ds1,sub-a,ds1__a,ok,1,\nt,1,ds1,sub-b,ds1__b,failed (rc=1),1,boom\nt,2,ds1,sub-b,ds1__b,failed (rc=1),1,boom\n")
    return p


class Fake:
    """Stand-in for the v3 commands: records the order and the scope wrapper, creates the files the real ones would."""

    def __init__(self, p, stop_rule="EXT1 = PROCEED", fail=None, verify_ok=True, kill=None):
        self.p, self.stop_rule, self.fail, self.verify_ok = p, stop_rule, dict(fail or {}), verify_ok
        self.kill, self.calls, self.units = dict(kill or {}), [], {}

    def __call__(self, cmd, log):
        name = cmd.split("ext1_analysis_v3.py ")[1].split()[0]
        part = re.search(r"--part=(\d)", cmd)
        tag = f"{name}{part.group(1) if part else ''}"
        scope = re.match(r"systemd-run --user --scope --quiet --unit=(\S+) -p MemoryMax=(\S+) -p MemorySwapMax=0 ", cmd)
        assert scope, cmd                                                   # every stage runs in a limited scope
        self.units[tag] = (scope.group(1), scope.group(2))
        self.calls.append((tag, re.search(r"CUDA_VISIBLE_DEVICES=(\d?)", cmd).group(1)))
        log.parent.mkdir(parents=True, exist_ok=True)
        if self.kill.get(tag, 0) > 0:
            self.kill[tag] -= 1
            return -9
        if self.fail.get(tag, 0) > 0:
            self.fail[tag] -= 1
            log.open("a").write(f"[ext1-extract] part {tag[-1]} FAILED\n")
            return 1
        if name == "select":
            (self.p.res / "selection").mkdir(parents=True, exist_ok=True)
            (self.p.res / "selection" / "selection.json").write_text(json.dumps({"stop_rule": self.stop_rule}))
        elif name == "extract":
            log.open("a").write(f"[ext1-extract] part {part.group(1)} DONE\n")
        elif name == "verify":
            (self.p.res / "extraction_verification.T.json").write_text(json.dumps({"all_ok": self.verify_ok}))
            (self.p.res / "extraction_verification.latest").write_text("extraction_verification.T.json\n")
        elif name == "features":
            self.p.feat.mkdir(parents=True, exist_ok=True)
            (self.p.feat / "features_qc.json").write_text("{}")
        elif name == "analyze":
            (self.p.res / "ext1_results_v1.json").write_text(json.dumps(
                {"H1": {"label": "H1 CONFIRMED"}, "H2": {"label": "H2 NOT CONFIRMED"}, "ASYMMETRY": "ASYMMETRY NOT CONFIRMED"}))
        return 0


def chain(p, runner, **kw):
    released = kw.pop("released", [])
    args = dict(runner=runner, sleep=lambda s: None, git_tags=TAGS, probe=lambda: (True, ""), running_scopes=lambda: [],
                running_procs=lambda: [], oom_check=lambda u: True, linger_fn=lambda: "yes",
                mem_fn=lambda: {"MemAvailable": 200.0}, release_fn=lambda files: released.extend(files) or len(files))
    args.update(kw)
    return ch.Chain(p, **args)


# ----------------------------------------------------------------------------- v1 behaviour on v2
def test_full_order_two_gpus_limits_and_complete(tmp_path):
    p = setup(tmp_path)
    f = Fake(p)
    released = []
    rc = chain(p, f, released=released).run([ch.GUARD])
    assert rc == 0
    assert [c[0] for c in f.calls] in (["select", "extract0", "extract1", "verify", "features", "analyze"],
                                       ["select", "extract1", "extract0", "verify", "features", "analyze"])
    assert dict(f.calls)["extract0"] == "0" and dict(f.calls)["extract1"] == "1"
    lim = {k: v[1] for k, v in f.units.items()}
    assert lim == {"select": "12G", "extract0": "48G", "extract1": "48G", "verify": "24G", "features": "12G", "analyze": "8G"}
    assert len({u for u, _ in f.units.values()}) == 6 and all(u.startswith("ext1-chain-") for u, _ in f.units.values())
    st = json.loads(p.status.read_text())
    assert st["status"] == "complete" and st["chain_version"] == "v2" and st["linger_at_start"] == "yes"
    assert st["memory_limits_gib"] == ch.LIMITS_GIB and p.complete.exists()
    assert sorted(Path(x).name for x in released) == ["s0.tar", "s1.tar", "s2.tar"]
    assert any(e.get("what", "").startswith("page cache of the shards released") for e in st["events"])


def test_single_gpu_runs_both_parts_sequentially_on_that_gpu(tmp_path):
    p = setup(tmp_path, decision="use GPU 1 only")
    f = Fake(p)
    assert chain(p, f).run([ch.GUARD]) == 0
    assert [c for c in f.calls if c[0].startswith("extract")] == [("extract0", "1"), ("extract1", "1")]


def test_retry_once_then_continue_and_failed_log_kept(tmp_path):
    p = setup(tmp_path)
    f = Fake(p, fail={"extract1": 1})
    assert chain(p, f).run([ch.GUARD]) == 0
    assert [c[0] for c in f.calls].count("extract1") == 2 and [c[0] for c in f.calls].count("extract0") == 1
    kept = list((p.logs / "chain_failed_attempts").glob("ext1_extract_part1.attempt1.*.log"))
    assert len(kept) == 1 and "FAILED" in kept[0].read_text()


def test_fail_twice_stops_and_restart_resumes(tmp_path):
    p = setup(tmp_path)
    f = Fake(p, fail={"extract0": 2})
    assert chain(p, f).run([ch.GUARD]) == 2
    st = json.loads(p.status.read_text())
    assert st["status"] == "stopped" and st["stopped_at_stage"] == "extract" and "failed twice" in st["reason"]
    f2 = Fake(p)
    assert chain(p, f2).run([ch.GUARD]) == 0
    assert [c[0] for c in f2.calls][0] in ("extract0", "extract1") and "select" not in [c[0] for c in f2.calls]


def test_restart_skips_finished_stages(tmp_path):
    p = setup(tmp_path)
    assert chain(p, Fake(p)).run([ch.GUARD]) == 0
    f2 = Fake(p)
    assert chain(p, f2).run([ch.GUARD]) == 0 and f2.calls == []


def test_stop_rule_finishes_without_analysis(tmp_path):
    p = setup(tmp_path)
    f = Fake(p, stop_rule="EXT1 = STOP")
    assert chain(p, f).run([ch.GUARD]) == 0
    assert [c[0] for c in f.calls] == ["select"] and "EXT1 = STOP" in p.complete.read_text()


def test_verify_not_ok_stops(tmp_path):
    p = setup(tmp_path)
    assert chain(p, Fake(p, verify_ok=False)).run([ch.GUARD]) == 2
    assert json.loads(p.status.read_text())["stopped_at_stage"] == "verify"


def test_waits_for_preprocessing_with_polling(tmp_path):
    p = setup(tmp_path, pre_done=False)
    n = {"k": 0}

    def sleep(s):
        n["k"] += 1
        if n["k"] == 2:
            (p.ext1 / "build" / "PREPROCESS_COMPLETE.json").write_text("{}")
    assert chain(p, Fake(p), sleep=sleep).run([ch.GUARD]) == 0 and n["k"] == 2


@pytest.mark.parametrize("missing", ["guard", "tag", "record", "decision", "scope", "busy", "procs", "total"])
def test_start_conditions_refuse(tmp_path, missing):
    p = setup(tmp_path, decision="no extraction" if missing == "decision" else "use both GPUs (0 and 1)",
              record=missing != "record")
    kw = {}
    if missing == "tag":
        kw["git_tags"] = lambda: {"ext1-prereg-freeze-v1", "ext1-analysis-code-freeze-v2"}   # v2 tag is not enough
    if missing == "scope":
        kw["probe"] = lambda: (False, "Failed to connect to bus")
    if missing == "busy":
        kw["running_scopes"] = lambda: ["ext1-chain-select-x.scope"]
    if missing == "procs":
        kw["running_procs"] = lambda: ["123 python ext1_analysis_v3.py select"]
    if missing == "total":
        kw["limits"] = {"extract": 100}
    f = Fake(p)
    assert chain(p, f, **kw).run([] if missing == "guard" else [ch.GUARD]) == 1
    assert f.calls == [] and "refusing" in p.chain_log.read_text()


def test_commands_match_run_plan_v4():
    c = ch.commands([0, 1])
    assert c["select"].endswith("scripts/ext1_analysis_v3.py select") and "CUDA_VISIBLE_DEVICES= " in c["select"]
    assert [x[1] for x in c["extract"][0]] == [
        f"env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES={g} "
        f"HF_HUB_OFFLINE=1 {ch.VENV} {ch.V3} extract --part={g} {ch.GUARD}" for g in (0, 1)]
    assert c["analyze"].startswith("env OMP_NUM_THREADS=8") and ch.PROBE in c["analyze"]
    assert all("ext1_analysis_v2.py" not in str(v) for v in c.values())
    assert ch.concurrent_total(ch.LIMITS_GIB, 2) <= ch.CONCURRENT_MAX_GIB


# ----------------------------------------------------------------------------- v2: memory limit
def test_stage_killed_at_limit_stops_with_reason(tmp_path):
    p = setup(tmp_path)
    f = Fake(p, kill={"select": 1})
    assert chain(p, f).run([ch.GUARD]) == 2
    st = json.loads(p.status.read_text())
    assert st["status"] == "stopped" and st["stopped_at_stage"] == "select"
    assert "exceeded its memory limit of 12 GiB" in st["reason"] and st["stages"]["select"]["killed_at_memory_limit"] is True
    assert [c[0] for c in f.calls] == ["select"]


def test_extract_part_killed_at_limit_is_not_retried(tmp_path):
    p = setup(tmp_path)
    f = Fake(p, kill={"extract0": 1})
    assert chain(p, f).run([ch.GUARD]) == 2
    st = json.loads(p.status.read_text())
    assert "exceeded the memory limit of 48 GiB" in st["reason"] and "not retried" in st["reason"]
    assert [c[0] for c in f.calls].count("extract0") == 1
    f2 = Fake(p)                                                     # restart (e.g. with a raised limit) resumes
    assert chain(p, f2, limits={"extract": 60}).run([ch.GUARD]) == 0
    assert f2.units["extract0"][1] == "60G" and "select" not in [c[0] for c in f2.calls]


def test_sigkill_without_oom_record_is_a_plain_failure(tmp_path):
    p = setup(tmp_path)
    assert chain(p, Fake(p, kill={"select": 1}), oom_check=lambda u: False).run([ch.GUARD]) == 2
    st = json.loads(p.status.read_text())
    assert st["reason"] == "select failed (rc=-9)" and st["stages"]["select"]["killed_at_memory_limit"] is False


# ----------------------------------------------------------------------------- v2: stale 'running' state
def _stale_v1_state(p):
    p.status.write_text(json.dumps({
        "stages": {"wait_preprocess": {"started": "a", "ended": "b", "result": "ok"},
                   "record_preprocess": {"result": "ok", "ended": "b", "n_ok": 648},
                   "select": {"started": "2026-12-04T00:31:27+09:00", "command": "v1 select", "log": "x"}},
        "events": [], "status": "running", "started": "2026-12-02T08:46:27+09:00", "gpus": [0, 1], "restarted": None}))


def test_recovery_from_stale_running_select_from_scratch_partial_moved(tmp_path):
    p = setup(tmp_path, pre_done=True)
    _stale_v1_state(p)
    before = p.status.read_bytes()
    (p.res / "selection").mkdir()
    (p.res / "selection" / "final_runs.csv").write_text("partial")
    f = Fake(p)
    assert chain(p, f).run([ch.GUARD]) == 0
    assert [c[0] for c in f.calls][0] == "select"                    # select again from the beginning
    st = json.loads(p.status.read_text())
    ia = st["interrupted_attempts"][0]
    assert [s["stage"] for s in ia["stages_without_result"]] == ["select"] and ia["previous_status"] == "running"
    moved = [Path(m) for m in ia["partial_outputs_moved_to"]]
    assert len(moved) == 1 and moved[0].name.startswith("selection.interrupted_") and (moved[0] / "final_runs.csv").read_text() == "partial"
    assert Path(ia["status_snapshot"]).read_bytes() == before        # the old status is kept as a copy
    assert st["stages"]["record_preprocess"]["n_ok"] == 648          # finished stages kept and skipped
    assert st["status"] == "complete" and st["started"] == "2026-12-02T08:46:27+09:00"


def test_recovery_without_partial_output_and_preprocess_skipped(tmp_path):
    p = setup(tmp_path, pre_done=False)                              # no PREPROCESS_COMPLETE needed: stage is ok
    _stale_v1_state(p)
    f = Fake(p)
    assert chain(p, f, sleep=lambda s: pytest.fail("must not wait")).run([ch.GUARD]) == 0
    st = json.loads(p.status.read_text())
    assert st["interrupted_attempts"][0]["partial_outputs_moved_to"] == []


def test_interrupted_extract_logs_moved_and_rerun(tmp_path):
    p = setup(tmp_path)
    st = {"stages": {"wait_preprocess": {"result": "ok"}, "record_preprocess": {"result": "ok"},
                     "select": {"result": "ok"}, "extract": {"started": "t"}}, "events": [], "status": "running", "started": "s"}
    (p.res / "selection").mkdir()
    (p.res / "selection" / "selection.json").write_text(json.dumps({"stop_rule": "EXT1 = PROCEED"}))
    p.status.write_text(json.dumps(st))
    p.logs.mkdir(parents=True)
    (p.logs / "ext1_extract_part0.log").write_text("half")
    f = Fake(p)
    assert chain(p, f).run([ch.GUARD]) == 0
    assert "select" not in [c[0] for c in f.calls] and {"extract0", "extract1"} <= {c[0] for c in f.calls}
    kept = list((p.logs / "chain_failed_attempts").glob("ext1_extract_part0.interrupted_previous_run.*.log"))
    assert len(kept) == 1 and kept[0].read_text() == "half"


def test_linger_no_is_logged(tmp_path):
    p = setup(tmp_path)
    assert chain(p, Fake(p), linger_fn=lambda: "no").run([ch.GUARD]) == 0
    assert "the chain also stops" in p.chain_log.read_text()
    assert json.loads(p.status.read_text())["linger_at_start"] == "no"


def test_lock_refuses_second_chain(tmp_path):
    import fcntl
    p = setup(tmp_path)
    p.chain_dir.mkdir(parents=True, exist_ok=True)
    with open(p.lock, "a") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        f = Fake(p)
        assert chain(p, f).run([ch.GUARD]) == 1 and f.calls == []


def test_no_real_outputs_touched():
    for q in REAL:
        assert q.exists() == EXISTED[q]
    if REAL_STATUS_BYTES is not None:
        assert REAL[0].read_bytes() == REAL_STATUS_BYTES


# ----------------------------------------------------------------------------- real systemd scope (harmless)
HAVE_SCOPE = shutil.which("systemd-run") and ch.probe_scope()[0]
ALLOC = "import sys; n=int(sys.argv[1])<<20; b=bytearray(n); [b.__setitem__(i,1) for i in range(0,n,4096)]; print('ok', flush=True)"


@pytest.mark.skipif(not HAVE_SCOPE, reason="no user systemd scope available")
def test_real_scope_kills_only_the_stage_and_the_chain_detects_it(tmp_path, monkeypatch):
    """A stand-in select allocates 2 GiB inside a 1 GiB scope: it is killed, the caller (this test) lives, the chain
    records 'stopped' with the memory-limit reason (journal checked by the real oom_check)."""
    p = setup(tmp_path)
    script = tmp_path / "alloc.py"
    script.write_text(ALLOC)
    monkeypatch.setattr(ch, "commands", lambda gpus: {"select": f"{sys.executable} -I {script} 2048 ext1_analysis_v3.py select",
                                                      "extract": [], "verify": "", "features": "", "analyze": ""})
    c = ch.Chain(p, sleep=lambda s: None, git_tags=TAGS, limits={"select": 1}, running_procs=lambda: [],
                 linger_fn=lambda: "yes", release_fn=lambda files: len(files))
    assert c.run([ch.GUARD]) == 2
    st = json.loads(p.status.read_text())
    assert st["stages"]["select"]["return_code"] in (-9, 137)
    assert st["stages"]["select"]["killed_at_memory_limit"] is True
    assert "exceeded its memory limit of 1 GiB" in st["reason"]


@pytest.mark.skipif(not HAVE_SCOPE, reason="no user systemd scope available")
def test_real_scope_within_limit_runs_normally(tmp_path):
    script = tmp_path / "alloc.py"
    script.write_text(ALLOC)
    r = subprocess.run(shlex_split(f"{ch.scope_prefix('ext1-chain-test-ok-' + tmp_path.name[-8:], 1)} {sys.executable} -I {script} 256"),
                       capture_output=True, text=True)
    assert r.returncode == 0 and "ok" in r.stdout


def shlex_split(s):
    import shlex
    return shlex.split(s)
