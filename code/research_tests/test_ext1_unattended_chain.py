"""Tests for the ext1 unattended chain with stand-in commands (nothing real runs; everything under tmp_path).

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_ext1_unattended_chain.py -q
"""

import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ext1_unattended_chain_v1 as ch  # noqa: E402

REAL = [Path("/data1/test/readyneuro/ext1/CHAIN_STATUS.json"), Path("/data1/test/readyneuro/ext1/CHAIN_COMPLETE.json"),
        Path("/data1/test/readyneuro/ext1/logs/ext1_chain_v1.log"), Path("/data1/test/readyneuro/ext1/chain")]
EXISTED = {p: p.exists() for p in REAL}


def setup(tmp_path, decision="use both GPUs (0 and 1)", record=True, pre_done=True):
    p = ch.Paths(ext1=tmp_path / "ext1", art=tmp_path / "art", feat=tmp_path / "feat", emb=tmp_path / "emb",
                 emb_random=tmp_path / "embr")
    (p.res).mkdir(parents=True)
    if record:
        (p.art / "ext1_prereg_external_record_v1.md").write_text("**検証の結果: 2 つ** Verification: OK")
    (p.res / "gpu_decision.X.json").write_text(json.dumps({"decision": decision}))
    (p.res / "gpu_decision.latest").write_text("gpu_decision.X.json\n")
    (p.ext1 / "build").mkdir(parents=True)
    if pre_done:
        (p.ext1 / "build" / "PREPROCESS_COMPLETE.json").write_text(json.dumps({"ok_or_complete": 3}))
        (p.ext1 / "build" / "preprocess_status.csv").write_text(
            "time,attempt,study,subject,key,status,seconds,error\n"
            "t,1,ds1,sub-a,ds1__a,ok,1,\nt,1,ds1,sub-b,ds1__b,failed (rc=1),1,boom\nt,2,ds1,sub-b,ds1__b,failed (rc=1),1,boom\n")
    return p


class Fake:
    """Stand-in for the frozen v2 commands: records the order, creates the files the real ones would create."""

    def __init__(self, p, stop_rule="EXT1 = PROCEED", fail=None, verify_ok=True):
        self.p, self.stop_rule, self.fail, self.verify_ok, self.calls = p, stop_rule, dict(fail or {}), verify_ok, []

    def __call__(self, cmd, log):
        name = cmd.split("ext1_analysis_v2.py ")[1].split()[0]
        part = re.search(r"--part=(\d)", cmd)
        tag = f"{name}{part.group(1) if part else ''}"
        self.calls.append((tag, re.search(r"CUDA_VISIBLE_DEVICES=(\d?)", cmd).group(1)))
        log.parent.mkdir(parents=True, exist_ok=True)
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


TAGS = lambda: {"ext1-prereg-freeze-v1", "ext1-analysis-code-freeze-v2"}  # noqa: E731


def test_full_order_two_gpus_and_complete(tmp_path):
    p = setup(tmp_path)
    f = Fake(p)
    rc = ch.Chain(p, runner=f, sleep=lambda s: None, git_tags=TAGS).run([ch.GUARD])
    assert rc == 0
    assert [c[0] for c in f.calls] == ["select", "extract0", "extract1", "verify", "features", "analyze"] or \
           [c[0] for c in f.calls] == ["select", "extract1", "extract0", "verify", "features", "analyze"]
    assert dict(f.calls)["extract0"] == "0" and dict(f.calls)["extract1"] == "1"
    done = json.loads(p.complete.read_text())
    assert done["labels"]["H1"] == "H1 CONFIRMED"
    st = json.loads(p.status.read_text())
    assert st["status"] == "complete" and all(st["stages"][s]["result"] == "ok" for s in
                                              ("wait_preprocess", "record_preprocess", "select", "extract", "verify", "features", "analyze"))
    summ = json.loads((p.ext1 / "chain" / "preprocess_summary.json").read_text())
    assert summ["n_ok_or_complete"] == 1 and summ["n_failed_after_retry"] == 1      # failed subjects recorded, chain went on


def test_single_gpu_runs_both_parts_sequentially_on_that_gpu(tmp_path):
    p = setup(tmp_path, decision="use GPU 1 only")
    f = Fake(p)
    assert ch.Chain(p, runner=f, sleep=lambda s: None, git_tags=TAGS).run([ch.GUARD]) == 0
    ex = [c for c in f.calls if c[0].startswith("extract")]
    assert ex == [("extract0", "1"), ("extract1", "1")]


def test_retry_once_then_continue_and_failed_log_kept(tmp_path):
    p = setup(tmp_path)
    f = Fake(p, fail={"extract1": 1})
    assert ch.Chain(p, runner=f, sleep=lambda s: None, git_tags=TAGS).run([ch.GUARD]) == 0
    assert [c[0] for c in f.calls].count("extract1") == 2 and [c[0] for c in f.calls].count("extract0") == 1
    kept = list((p.logs / "chain_failed_attempts").glob("ext1_extract_part1.attempt1.*.log"))
    assert len(kept) == 1 and "FAILED" in kept[0].read_text()
    assert "FAILED" not in (p.logs / "ext1_extract_part1.log").read_text()       # what the frozen verify reads


def test_fail_twice_stops_and_restart_resumes(tmp_path):
    p = setup(tmp_path)
    f = Fake(p, fail={"extract0": 2})
    assert ch.Chain(p, runner=f, sleep=lambda s: None, git_tags=TAGS).run([ch.GUARD]) == 2
    st = json.loads(p.status.read_text())
    assert st["status"] == "stopped" and st["stopped_at_stage"] == "extract"
    assert "verify" not in [c[0] for c in f.calls]
    # restart with the same command: select is not repeated, extraction is retried, the chain completes
    f2 = Fake(p)
    assert ch.Chain(p, runner=f2, sleep=lambda s: None, git_tags=TAGS).run([ch.GUARD]) == 0
    assert [c[0] for c in f2.calls][0].startswith("extract") and "select" not in [c[0] for c in f2.calls]
    assert list((p.logs / "chain_failed_attempts").glob("ext1_extract_part0.previous_chain_run.*.log"))


def test_restart_skips_finished_stages(tmp_path):
    p = setup(tmp_path)
    assert ch.Chain(p, runner=Fake(p), sleep=lambda s: None, git_tags=TAGS).run([ch.GUARD]) == 0
    f = Fake(p)
    assert ch.Chain(p, runner=f, sleep=lambda s: None, git_tags=TAGS).run([ch.GUARD]) == 0
    assert f.calls == []


def test_stop_rule_finishes_without_analysis(tmp_path):
    p = setup(tmp_path)
    f = Fake(p, stop_rule="EXT1 = STOP")
    assert ch.Chain(p, runner=f, sleep=lambda s: None, git_tags=TAGS).run([ch.GUARD]) == 0
    assert [c[0] for c in f.calls] == ["select"]
    assert "EXT1 = STOP" in json.loads(p.complete.read_text())["result"]


def test_verify_not_ok_stops(tmp_path):
    p = setup(tmp_path)
    f = Fake(p, verify_ok=False)
    assert ch.Chain(p, runner=f, sleep=lambda s: None, git_tags=TAGS).run([ch.GUARD]) == 2
    assert "features" not in [c[0] for c in f.calls]
    assert json.loads(p.status.read_text())["stopped_at_stage"] == "verify"


def test_waits_for_preprocessing_with_polling(tmp_path):
    p = setup(tmp_path, pre_done=False)
    sleeps = []

    def sleep(s):
        sleeps.append(s)
        if len(sleeps) == 3:
            (p.ext1 / "build" / "PREPROCESS_COMPLETE.json").write_text("{}")
    assert ch.Chain(p, runner=Fake(p), sleep=sleep, git_tags=TAGS).run([ch.GUARD]) == 0
    assert sleeps == [ch.POLL_S] * 3


def test_wait_timeout_stops(tmp_path):
    p = setup(tmp_path, pre_done=False)
    t = iter(range(0, 10**9, 4 * 3600))
    c = ch.Chain(p, runner=Fake(p), sleep=lambda s: None, git_tags=TAGS, clock=lambda: next(t))
    assert c.run([ch.GUARD]) == 2 and json.loads(p.status.read_text())["stopped_at_stage"] == "wait_preprocess"


@pytest.mark.parametrize("missing", ["guard", "tag_prereg", "tag_code", "record", "gpu_report", "gpu_no"])
def test_start_conditions_refuse(tmp_path, missing):
    p = setup(tmp_path, record=missing != "record", decision="no extraction (neither GPU reproduces the pilot)" if missing == "gpu_no"
              else "use both GPUs (0 and 1)")
    if missing == "gpu_report":
        (p.res / "gpu_decision.latest").unlink()
    tags = {"ext1-prereg-freeze-v1", "ext1-analysis-code-freeze-v2"}
    tags -= {"tag_prereg": {"ext1-prereg-freeze-v1"}, "tag_code": {"ext1-analysis-code-freeze-v2"}}.get(missing, set())
    f = Fake(p)
    rc = ch.Chain(p, runner=f, sleep=lambda s: None, git_tags=lambda: tags).run([] if missing == "guard" else [ch.GUARD])
    assert rc == 1 and f.calls == []


def test_commands_match_run_plan_v2():
    plan = (REPO / "artifacts" / "ext1_run_plan_v2.md").read_text()
    c = ch.commands([0, 1])
    for s in ("select", "verify", "features", "analyze"):
        assert c[s] in plan, s
    for _, cmd in c["extract"][0]:
        assert cmd in plan
    one = ch.commands([1])
    assert [x[1] for g in one["extract"] for x in g] == [cmd.replace("CUDA_VISIBLE_DEVICES=0", "CUDA_VISIBLE_DEVICES=1")
                                                         for _, cmd in c["extract"][0]]


def test_no_real_outputs_touched():
    for q in REAL:
        assert q.exists() == EXISTED[q]
