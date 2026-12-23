"""Tests for the re-extraction equivalence QC (synthetic data only; no GPU, no real embeddings are written).

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_reextract_equivalence_qc.py -q
"""

import json
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_reextract_equivalence_qc_v1 as rq  # noqa: E402


def make_ckpt(root: Path, ckpt: str, seed: int = 0, n_subj: int = 3):
    rng = np.random.default_rng(seed)
    d = root / ckpt
    (d / "clips").mkdir(parents=True)
    (d / "qa_tokens").mkdir()
    for i in range(n_subj):
        blocks = np.arange(4, dtype=np.int64)
        np.savez(d / "clips" / f"ds00000{i}__s{i}.npz", block_index=blocks, start_frame=blocks * 16,
                 end_frame=blocks * 16 + 16, in_K18=np.ones(4, bool), in_K16=np.ones(4, bool),
                 mean1024=rng.normal(size=(4, 1024)).astype(np.float32),
                 temporal4096=rng.normal(size=(4, 4096)).astype(np.float32),
                 meansd2048=rng.normal(size=(4, 2048)).astype(np.float32))
    np.save(d / "qa_tokens" / "ds000000__s0__block000.npy", rng.normal(size=(4, 8, 1024)).astype(np.float16))
    meta = {"runtime_seconds": 1.0, "started": "x", "determinism": [{"bitwise_identical": True}], "environment": {}}
    (d / "extraction_run.json").write_text(json.dumps(meta))
    return d


@pytest.fixture
def trees(tmp_path):
    ref, new = tmp_path / "ref", tmp_path / "new"
    for c in rq.CHECKPOINTS:
        make_ckpt(ref, c, seed=1)
        make_ckpt(new, c, seed=1)          # same seed -> identical arrays
    return new, ref


def test_identical_trees_pass(trees, tmp_path):
    new, ref = trees
    out = tmp_path / "qc.json"
    rq.run_compare(new, ref, out)
    s = json.loads(out.read_text())["summary"]
    assert s["verdict"] == rq.PASS
    assert s["files_compared"] == 2 * 4 and s["arrays_compared"] == 2 * (3 * 8 + 1) and s["arrays_equal"] == s["arrays_compared"]


def test_one_bit_flip_is_not_bitwise(trees, tmp_path):
    new, ref = trees
    f = new / rq.CHECKPOINTS[1] / "clips" / "ds000001__s1.npz"
    with np.load(f) as z:
        arrays = {k: z[k].copy() for k in z.files}
    raw = arrays["temporal4096"].view(np.uint32)
    raw[2, 17] ^= np.uint32(1)                             # flip the least significant mantissa bit
    np.savez(f, **arrays)
    out = tmp_path / "qc.json"
    rq.run_compare(new, ref, out)
    rep = json.loads(out.read_text())
    s = rep["summary"]
    assert s["verdict"] == rq.NOT_BITWISE and s["arrays_differing"] == 1
    assert s["arrays_equal"] == s["arrays_compared"] - 1
    d = rep["per_checkpoint"][rq.CHECKPOINTS[1]]["differing"][0]
    assert d["array"].endswith("ds000001__s1.npz:temporal4096") and d["n_elements_differing"] == 1
    assert 0 < s["max_abs_diff"] < 1e-5 and 0 < s["max_rel_diff"] < 1e-5


def test_missing_file_is_not_bitwise(trees, tmp_path):
    new, ref = trees
    (new / rq.CHECKPOINTS[0] / "clips" / "ds000002__s2.npz").unlink()
    out = tmp_path / "qc.json"
    rq.run_compare(new, ref, out)
    rep = json.loads(out.read_text())
    assert rep["summary"]["verdict"] == rq.NOT_BITWISE and rep["summary"]["files_missing_in_new"] == 1
    assert rep["per_checkpoint"][rq.CHECKPOINTS[0]]["files_missing_in_new"] == ["clips/ds000002__s2.npz"]


def test_missing_array_and_dtype_change_are_not_bitwise(trees):
    new, ref = trees
    f = new / rq.CHECKPOINTS[0] / "clips" / "ds000000__s0.npz"
    with np.load(f) as z:
        arrays = {k: z[k].copy() for k in z.files if k != "meansd2048"}
    arrays["mean1024"] = arrays["mean1024"].astype(np.float64)       # same values, different dtype
    np.savez(f, **arrays)
    r = rq.compare_trees(new / rq.CHECKPOINTS[0], ref / rq.CHECKPOINTS[0])
    assert not r["all_bitwise"] and r["arrays_missing"] == ["clips/ds000000__s0.npz:meansd2048"]
    assert [d["array"] for d in r["differing"]] == ["clips/ds000000__s0.npz:mean1024"]


def test_compare_refuses_incomplete_reextraction_and_overwrite(trees, tmp_path):
    new, ref = trees
    out = tmp_path / "qc.json"
    (new / rq.CHECKPOINTS[1] / "extraction_run.json").unlink()
    with pytest.raises(SystemExit):
        rq.run_compare(new, ref, out)
    assert not out.exists()
    out.write_text("{}")
    with pytest.raises(SystemExit):
        rq.run_compare(new, ref, out)


def test_extract_refuses_without_flag_and_writes_nothing():
    existed = rq.REEXTRACT_ROOT.exists()
    with pytest.raises(SystemExit):
        rq.main(["extract"])
    with pytest.raises(SystemExit):
        rq.main(["extract", "--checkpoint", "readyneuro-747h/seed42"])
    assert rq.REEXTRACT_ROOT.exists() == existed


def test_root_is_separate_from_frozen_trees():
    rq.assert_safe_root(rq.REEXTRACT_ROOT)
    for f in rq.FORBIDDEN_ROOTS:
        with pytest.raises(SystemExit):
            rq.assert_safe_root(f / "sub")
    assert rq.CHECKPOINTS == ("readyneuro-747h/seed42", "readyneuro-22373h/seed42")


def test_extract_path_uses_frozen_main_with_only_the_root_changed(tmp_path, monkeypatch):
    """No GPU: the frozen main() is replaced by a recorder; checks the 13-checkpoint patching and the output root."""
    import argparse

    import b31_extract_13ckpt_v2 as wrap
    import b31_extract_embeddings as ex

    for obj, name in ((ex, "EMBED_ROOT"), (ex, "load_config"), (ex, "main"), (argparse.ArgumentParser, "add_argument")):
        monkeypatch.setattr(obj, name, getattr(obj, name))          # restored on teardown
    monkeypatch.setattr(wrap, "gpu_info", lambda: {"physical_gpu_index": 1, "device_name": "fake", "gpu_mapping": "none (v2)"})
    seen = {}

    def fake_main(argv):
        seen["argv"], seen["root"] = argv, ex.EMBED_ROOT
        seen["registry"] = [c["id"] for c in ex.load_config()["checkpoints"]]
        out = ex.EMBED_ROOT / argv[1]
        (out / "clips").mkdir(parents=True)
        (out / "extraction_run.json").write_text("{}")
        return 0

    monkeypatch.setattr(ex, "main", fake_main)
    r = rq.run_one("readyneuro-22373h/seed42", root=tmp_path)
    assert r["status"] == "ran (rc=0)" and seen["argv"] == ["--checkpoint", "readyneuro-22373h/seed42"]
    assert seen["root"] == tmp_path and len(seen["registry"]) == 13
    assert json.loads((tmp_path / "readyneuro-22373h/seed42" / "reextract_run.json").read_text())["return_code"] == 0
    assert rq.run_one("readyneuro-22373h/seed42", root=tmp_path)["status"] == "skipped (complete)"
