"""Tests for the v3 page-cache release (scripts/ext1_analysis_v3.py: release_file_cache, ShardCacheRelease,
select_subjects). Synthetic tar files in tmp_path only; uses the repo's real ShardReader (needs fmrifm -> .venv).

    /home/test/CortexMAE-ReadyNeuro/.venv/bin/python -m pytest research_tests/test_ext1_v3_cache_release.py -q
"""

import io
import json
import sys
import tarfile
import types
from pathlib import Path

import pytest

pd = pytest.importorskip("fmrifm.pretrain_data")
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ext1_analysis_v3 as a  # noqa: E402


def _tar(path: Path, n_runs: int = 3, seed: int = 0) -> Path:
    with tarfile.open(path, "w") as tf:
        for i in range(n_runs):
            key = f"{path.stem}__run{i}"
            for ext, data in (("json", json.dumps({"kind": "bold", "i": i, "s": seed}).encode()),
                              ("values.npy", bytes((seed + i + k) % 251 for k in range(5000)))):
                ti = tarfile.TarInfo(f"{key}.{ext}")
                ti.size = len(data)
                tf.addfile(ti, io.BytesIO(data))
    return path


def _samples(reader, path):
    return [{k: v for k, v in s.items() if k != "__url__"} for s in reader.sample_stream(str(path))]


def test_release_file_cache_keeps_the_file(tmp_path):
    p = _tar(tmp_path / "x.tar")
    before = p.read_bytes()
    assert a.release_file_cache(p) is True
    assert p.read_bytes() == before
    assert a.release_file_cache(tmp_path / "missing.tar") is False


def test_samples_identical_with_and_without_release(tmp_path):
    paths = [_tar(tmp_path / f"s{i}.tar", seed=i) for i in range(3)]
    r = pd.ShardReader()
    plain = [_samples(r, p) for p in paths]
    with a.ShardCacheRelease():
        released = [_samples(r, p) for p in paths]
    assert plain == released and len(plain[0]) == 3


def test_previous_shards_released_when_the_next_opens_and_rest_at_exit(tmp_path):
    paths = [_tar(tmp_path / f"s{i}.tar", seed=i) for i in range(3)]
    calls = []
    r = pd.ShardReader()
    with a.ShardCacheRelease(release=lambda u: calls.append(u) or True) as rel:
        it0 = iter(r.sample_stream(str(paths[0])))
        next(it0)                                      # abandoned mid-shard, as the extraction does
        assert calls == []
        list(r.sample_stream(str(paths[1])))
        assert calls == [str(paths[0])]
        list(r.sample_stream(str(paths[2])))
        assert calls == [str(paths[0]), str(paths[1])]
    assert calls == [str(p) for p in paths]            # the last one at exit
    assert rel.n_streamed == 3 and rel.n_released == 3


def test_original_method_restored_even_on_error(tmp_path):
    orig = pd.ShardReader.__dict__["sample_stream"]
    with pytest.raises(RuntimeError):
        with a.ShardCacheRelease(release=lambda u: True):
            assert pd.ShardReader.__dict__["sample_stream"] is not orig
            raise RuntimeError("x")
    assert pd.ShardReader.__dict__["sample_stream"] is orig


def test_remote_urls_are_not_released(tmp_path):
    calls = []
    rel = a.ShardCacheRelease(release=lambda u: calls.append(u) or True)
    rel.pending = ["s3://bucket/x.tar", "pipe:cat x", str(tmp_path / "local.tar")]
    rel._release_pending()
    assert calls == [str(tmp_path / "local.tar")]


def test_select_subjects_same_loop_and_release_active(tmp_path, monkeypatch):
    """The v2 loop: unavailable -> 'no preprocessed shard'; else frozen qc_subject + select_rows, in the given order;
    qc_subject runs while ShardReader.sample_stream is the releasing wrapper."""
    orig = pd.ShardReader.__dict__["sample_stream"]
    order, active = [], []
    pv = types.ModuleType("b31_primary_v1")
    pv.SHARDS = None

    def qc_subject(shard, manifest, config, sampler, min_patches):
        order.append(shard)
        active.append(pd.ShardReader.__dict__["sample_stream"] is not orig)
        return {"valid": "yes"}, [{"shard": shard}]
    pv.qc_subject = qc_subject
    q5 = types.ModuleType("b31_posthoc_q5_v1")
    q5._load = lambda name, path: "fz"

    def select_rows(base, qc, runs, cohort, fz):
        if base["shard"].endswith("x"):
            return None, [], [], "K=18 not feasible (M=3)"
        return {"shard": base["shard"], "cohort": cohort}, [base["shard"] + "-18"], [base["shard"] + "-16"], ""
    q5.select_rows = select_rows
    monkeypatch.setitem(sys.modules, "b31_primary_v1", pv)
    monkeypatch.setitem(sys.modules, "b31_posthoc_q5_v1", q5)
    bases = [{"shard": s} for s in ("a", "b_missing", "c", "dx")]
    rows, c18, c16, exc, qc = a.select_subjects(bases, {}, tmp_path, "ext1", available=lambda b: "missing" not in b["shard"],
                                                keep_qc=True)
    assert order == ["a", "c", "dx"] and all(active)
    assert rows == [{"shard": "a", "cohort": "ext1"}, {"shard": "c", "cohort": "ext1"}]
    assert c18 == ["a-18", "c-18"] and c16 == ["a-16", "c-16"]
    assert exc == [{"shard": "b_missing", "reason": "no preprocessed shard"}, {"shard": "dx", "reason": "K=18 not feasible (M=3)"}]
    assert set(qc) == {"a", "c", "dx"} and pv.SHARDS == tmp_path
    assert pd.ShardReader.__dict__["sample_stream"] is orig


def test_features_path_runs_inside_the_release(monkeypatch):
    """compute_features wraps the frozen generator; the generator sees the releasing wrapper."""
    orig = pd.ShardReader.__dict__["sample_stream"]
    seen = []
    ex = types.ModuleType("b31_extract_embeddings")
    ex.frozen_plan, ex.SHARDS = (lambda: None), None
    q1 = types.ModuleType("b31_posthoc_q1_v1")
    q1.cells_absolute, q1.ABS_LO, q1.ABS_HI = (lambda c, lo, hi: c), 0, 1
    q1.subject_features = lambda clips: {"absolute": [1.0], "normalized": [2.0]}
    bl = types.ModuleType("b31_baseline_lib")
    bl.simple_stats_subject = lambda clips: [0.5]
    rp = types.ModuleType("b31_run_posthoc_baselines")

    def subjects_and_inputs():
        seen.append(pd.ShardReader.__dict__["sample_stream"] is not orig)
        yield {"study": "s", "subject": "u"}, []
    rp.subjects_and_inputs = subjects_and_inputs
    for name, mod in (("b31_extract_embeddings", ex), ("b31_posthoc_q1_v1", q1), ("b31_baseline_lib", bl),
                      ("b31_run_posthoc_baselines", rp)):
        monkeypatch.setitem(sys.modules, name, mod)
    order, f = a.compute_features("plan", Path("/nonexistent"))
    assert seen == [True] and order == [("s", "u")]
    assert pd.ShardReader.__dict__["sample_stream"] is orig
