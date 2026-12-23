"""Tests for the ext1 unattended chain v3 with stand-in commands (nothing real runs; everything under tmp_path).
The starting state is the one chain v2 left on 2026-12-07 (select, extract, verify, features ok; analyze failed; status
stopped). v3 must: skip the finished stages and run the analyze stage only, with code v4, in its memory-limited scope;
refuse without the tag ext1-analysis-code-freeze-v4, when an earlier stage is not ok, or when analyze already has a
result; keep the failed v2 attempt in `failed_attempts`; record the code versions; take both locks (v2 and v3).

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_ext1_unattended_chain_v3.py -q
"""

import fcntl
import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ext1_unattended_chain_v3 as ch  # noqa: E402

REAL = [Path("/data1/test/readyneuro/ext1/CHAIN_STATUS.json"), Path("/data1/test/readyneuro/ext1/CHAIN_COMPLETE.json"),
        Path("/data1/test/readyneuro/ext1/logs/ext1_chain_v3.log"), Path("/data1/test/readyneuro/ext1/chain/chain_v3.lock")]
EXISTED = {p: p.exists() for p in REAL}
REAL_STATUS_BYTES = REAL[0].read_bytes() if REAL[0].exists() else None
TAGS = lambda: {"ext1-prereg-freeze-v1", "ext1-analysis-code-freeze-v3", "ext1-analysis-code-freeze-v4"}  # noqa: E731


def v2_left_state(tmp_path, analyze="failed", drop=None):
    """The status chain v2 wrote on 2026-12-07 (shortened), with the outputs the finished stages made."""
    p = ch.Paths(ext1=tmp_path / "ext1", art=tmp_path / "art", feat=tmp_path / "feat", emb=tmp_path / "emb",
                 emb_random=tmp_path / "embr")
    p.res.mkdir(parents=True)
    (p.art / "ext1_prereg_external_record_v1.md").write_text("**検証の結果: 2 つ** Verification: OK")
    (p.res / "gpu_decision.X.json").write_text(json.dumps({"decision": "use both GPUs (0 and 1)"}))
    (p.res / "gpu_decision.latest").write_text("gpu_decision.X.json\n")
    p.sel.mkdir(parents=True)
    (p.sel / "selection.json").write_text(json.dumps({"stop_rule": "EXT1 = PROCEED"}))
    (p.res / "extraction_verification.T.json").write_text(json.dumps({"all_ok": True}))
    (p.res / "extraction_verification.latest").write_text("extraction_verification.T.json\n")
    p.feat.mkdir(parents=True)
    (p.feat / "features_qc.json").write_text("{}")
    p.shards.mkdir(parents=True)
    (p.shards / "s0.tar").write_bytes(b"x")
    p.logs.mkdir(parents=True)
    (p.logs / "ext1_analyze_v2.log").write_text("Traceback ...\nModuleNotFoundError: No module named 'nibabel'\n")
    stages = {s: {"result": "ok"} for s in ("wait_preprocess", "record_preprocess", "select", "extract", "verify", "features")}
    stages["analyze"] = {"started": "2026-12-07T20:07:45+09:00", "log": str(p.logs / "ext1_analyze_v2.log"),
                         "ended": "2026-12-07T20:10:20+09:00", "return_code": 1, "killed_at_memory_limit": False, "result": analyze}
    for d in drop or []:
        stages[d]["result"] = "failed"
    p.ext1.mkdir(parents=True, exist_ok=True)
    p.status.write_text(json.dumps({"stages": stages, "events": [], "status": "stopped", "chain_version": "v2",
                                    "stopped_at_stage": "analyze", "reason": "analyze failed (rc=1)",
                                    "stopped": "2026-12-07T20:10:20+09:00", "started": "2026-12-02T08:46:27+09:00"}))
    return p


class Fake:
    def __init__(self, p, rc=0, kill=False):
        self.p, self.rc, self.kill, self.calls = p, rc, kill, []

    def __call__(self, cmd, log):
        assert "ext1_analysis_v3.py" not in cmd and "ext1_analysis_v4.py" in cmd
        name = cmd.split("ext1_analysis_v4.py ")[1].split()[0]
        scope = re.match(r"systemd-run --user --scope --quiet --unit=(\S+) -p MemoryMax=(\S+) -p MemorySwapMax=0 "
                         r"--description=ext1-chain-v3 ", cmd)
        assert scope, cmd
        self.calls.append((name, scope.group(2), cmd, str(log)))
        log.parent.mkdir(parents=True, exist_ok=True)
        log.open("a").write("ran\n")
        if self.kill:
            return -9
        if self.rc:
            return self.rc
        if name == "analyze":
            (self.p.res / "ext1_results_v1.json").write_text(json.dumps(
                {"H1": {"label": "H1 CONFIRMED"}, "H2": {"label": "H2 NOT CONFIRMED"}, "ASYMMETRY": "ASYMMETRY NOT CONFIRMED"}))
        return 0


def chain(p, runner, **kw):
    args = dict(runner=runner, sleep=lambda s: None, git_tags=TAGS, probe=lambda: (True, ""), running_scopes=lambda: [],
                running_procs=lambda: [], oom_check=lambda u: True, linger_fn=lambda: "yes",
                mem_fn=lambda: {"MemAvailable": 200.0}, release_fn=lambda files: len(files))
    args.update(kw)
    return ch.Chain(p, **args)


def test_runs_analyze_only_with_v4_and_completes(tmp_path):
    p = v2_left_state(tmp_path)
    f = Fake(p)
    assert chain(p, f).run([ch.GUARD]) == 0
    assert [(c[0], c[1]) for c in f.calls] == [("analyze", "8G")]                  # nothing else runs
    assert f.calls[0][2].endswith(f"{ch.PROBE} {ch.V4} analyze")
    assert Path(f.calls[0][3]).name == "ext1_analyze_v3.log"
    st = json.loads(p.status.read_text())
    assert st["status"] == "complete" and st["chain_version"] == "v3" and st["stages"]["analyze"]["result"] == "ok"
    assert st["labels"] == {"H1": "H1 CONFIRMED", "H2": "H2 NOT CONFIRMED", "ASYMMETRY": "ASYMMETRY NOT CONFIRMED"}
    assert set(st["code_versions"]) == {"select", "extract", "verify", "features", "analyze"}
    assert "ext1-analysis-code-freeze-v3" in st["code_versions"]["extract"] and "v4" in st["code_versions"]["analyze"]
    for s in ("select", "extract", "verify", "features"):
        assert st["stages"][s] == {"result": "ok"}                                    # untouched
    assert json.loads(p.complete.read_text())["labels"]["H1"] == "H1 CONFIRMED"
    # the failed v2 attempt is kept, with the stop record; a copy of the old status file exists
    fa = st["failed_attempts"]
    assert len(fa) == 1 and fa[0]["stage"] == "analyze" and fa[0]["record"]["return_code"] == 1
    assert fa[0]["chain_stop"]["reason"] == "analyze failed (rc=1)" and fa[0]["chain_stop"]["chain_version"] == "v2"
    snap = Path(fa[0]["status_snapshot"])
    assert snap.exists() and json.loads(snap.read_text())["stages"]["analyze"]["result"] == "failed"
    assert "stopped_at_stage" not in st and "reason" not in st
    assert (p.logs / "ext1_analyze_v2.log").read_text().startswith("Traceback")      # old log unchanged
    assert (p.logs / "ext1_chain_v3.log").exists()


def test_refuses_without_v4_tag(tmp_path):
    p = v2_left_state(tmp_path)
    f = Fake(p)
    before = p.status.read_bytes()
    assert chain(p, f, git_tags=lambda: {"ext1-prereg-freeze-v1", "ext1-analysis-code-freeze-v3"}).run([ch.GUARD]) == 1
    assert f.calls == [] and p.status.read_bytes() == before
    assert "tag ext1-analysis-code-freeze-v4 missing" in (p.logs / "ext1_chain_v3.log").read_text()


def test_refuses_without_guard(tmp_path):
    p = v2_left_state(tmp_path)
    f = Fake(p)
    assert chain(p, f).run([]) == 1 and f.calls == []


@pytest.mark.parametrize("stage", ["select", "extract", "verify", "features"])
def test_refuses_when_an_earlier_stage_is_not_ok(tmp_path, stage):
    p = v2_left_state(tmp_path, drop=[stage])
    f = Fake(p)
    before = p.status.read_bytes()
    assert chain(p, f).run([ch.GUARD]) == 1
    assert f.calls == [] and p.status.read_bytes() == before
    assert f"stages not recorded ok in CHAIN_STATUS.json: ['{stage}']" in (p.logs / "ext1_chain_v3.log").read_text()


def test_refuses_when_analyze_already_has_a_result(tmp_path):
    p = v2_left_state(tmp_path, analyze="ok")
    f = Fake(p)
    assert chain(p, f).run([ch.GUARD]) == 1 and f.calls == []
    p2 = v2_left_state(tmp_path / "b")
    (p2.res / "ext1_results_v1.json").write_text("{}")
    assert chain(p2, f).run([ch.GUARD]) == 1 and f.calls == []


@pytest.mark.parametrize("held", ["chain_v2.lock", "chain_v3.lock"])
def test_either_lock_held_refuses(tmp_path, held):
    p = v2_left_state(tmp_path)
    p.chain_dir.mkdir(parents=True, exist_ok=True)
    fh = open(p.chain_dir / held, "a")
    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        f = Fake(p)
        assert chain(p, f).run([ch.GUARD]) == 1 and f.calls == []
        assert f"another chain holds the lock {held}" in (p.logs / "ext1_chain_v3.log").read_text()
    finally:
        fh.close()


def test_analyze_fails_again_stops_and_restart_keeps_both_attempts(tmp_path):
    p = v2_left_state(tmp_path)
    f = Fake(p, rc=1)
    assert chain(p, f).run([ch.GUARD]) == 2
    st = json.loads(p.status.read_text())
    assert st["status"] == "stopped" and st["stopped_at_stage"] == "analyze" and st["reason"] == "analyze failed (rc=1)"
    assert len(st["failed_attempts"]) == 1 and st["stages"]["analyze"]["result"] == "failed"
    f2 = Fake(p)
    assert chain(p, f2).run([ch.GUARD]) == 0
    st = json.loads(p.status.read_text())
    assert [a["chain_stop"]["chain_version"] for a in st["failed_attempts"]] == ["v2", "v3"]
    assert [c[0] for c in f2.calls] == ["analyze"]


def test_analyze_killed_at_limit_is_reported(tmp_path):
    p = v2_left_state(tmp_path)
    f = Fake(p, kill=True)
    assert chain(p, f).run([ch.GUARD]) == 2
    st = json.loads(p.status.read_text())
    assert st["stages"]["analyze"]["killed_at_memory_limit"] is True
    assert st["reason"] == "analyze exceeded its memory limit of 8 GiB (killed in its own scope)"


def test_limit_can_be_raised_for_analyze(tmp_path):
    p = v2_left_state(tmp_path)
    f = Fake(p)
    assert chain(p, f, limits={"analyze": 16.0}).run([ch.GUARD]) == 0
    assert f.calls[0][1] == "16G"


def test_commands_use_v4_only():
    cmds = ch.commands([0, 1])
    flat = [cmds["select"], cmds["verify"], cmds["features"], cmds["analyze"]] + [c for g in cmds["extract"] for _, c in g]
    assert all(ch.V4 in c and "ext1_analysis_v3.py" not in c for c in flat)
    assert cmds["analyze"] == f"env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= {ch.PROBE} {ch.V4} analyze"
    assert ch.TAGS == ("ext1-prereg-freeze-v1", "ext1-analysis-code-freeze-v4") and ch.LIMITS_GIB["analyze"] == 8


def test_v3_differs_from_v2_only_where_listed():
    """Every top-level function and class of v2 is in v3; the changed ones are exactly the listed ones."""
    import ast

    def parts(path):
        tree = ast.parse(Path(path).read_text())
        f = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        return f, tree
    f2, _ = parts(REPO / "scripts/ext1_unattended_chain_v2.py")
    f3, _ = parts(REPO / "scripts/ext1_unattended_chain_v3.py")
    assert set(f2) <= set(f3) and set(f3) == set(f2)
    changed = {k for k in f2 if ast.dump(f2[k]) != ast.dump(f3[k])}
    assert changed == {"commands", "scope_prefix", "running_ext1_processes", "Paths", "Chain", "dry_run"}
    m2 = {n.name: ast.dump(n) for n in f2["Chain"].body if isinstance(n, ast.FunctionDef)}
    m3 = {n.name: ast.dump(n) for n in f3["Chain"].body if isinstance(n, ast.FunctionDef)}
    assert set(m3) - set(m2) == {"keep_failed_analyze"}
    assert {k for k in m2 if m2[k] != m3[k]} == {"log", "start_reasons", "run", "_run_locked"}


def test_no_real_outputs_touched():
    for p in REAL:
        assert p.exists() == EXISTED[p]
    if REAL_STATUS_BYTES is not None:
        assert REAL[0].read_bytes() == REAL_STATUS_BYTES
