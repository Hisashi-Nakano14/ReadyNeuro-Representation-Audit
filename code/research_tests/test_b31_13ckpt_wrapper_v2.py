"""v2 extraction-wrapper tests (torch environment, no GPU, no forward).

    CUDA_VISIBLE_DEVICES="" /home/test/CortexMAE-ReadyNeuro/.venv/bin/python -m pytest research_tests/test_b31_13ckpt_wrapper_v2.py -q
"""

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
pytest.importorskip("safetensors")
pytest.importorskip("yaml")


def test_wrapper_v2_registry_choices_and_no_gpu_mapping(monkeypatch):
    import b31_extract_13ckpt_v2 as w
    import b31_extract_embeddings as ex

    reg = w.registry()
    assert len(reg) == 13
    assert not hasattr(w, "bind_gpu")
    w.patch_pilot_module(ex, reg)
    assert len(ex.load_config()["checkpoints"]) == 13
    with pytest.raises(SystemExit) as e:
        try:
            ex.main(["--checkpoint", "readyneuro-1520h/seed42", "--verify-only"])
        except FileNotFoundError:
            raise SystemExit("missing weights (expected before download)")
    assert "missing weights" in str(e.value) or "verification FAILED" in str(e.value)
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "0")
    with pytest.raises(SystemExit):
        w.gpu_info()                                   # v2: GPU 1 only, no remapping
    with pytest.raises(SystemExit):
        w.build_parser().parse_args(["--gpu", "0"])    # option removed


def test_wrapper_v2_random_init_root_outside_pretrained_tree():
    import b31_extract_13ckpt_v2 as w

    assert str(w.RANDOM_ROOT) == "/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init"
    assert not str(w.RANDOM_ROOT).startswith(str(w.EMBED_ROOT) + "/")
