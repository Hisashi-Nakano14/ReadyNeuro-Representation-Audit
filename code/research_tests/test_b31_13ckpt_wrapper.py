"""Extraction-wrapper tests (torch environment, no GPU, no forward).

    CUDA_VISIBLE_DEVICES="" /home/test/CortexMAE-ReadyNeuro/.venv/bin/python -m pytest research_tests/test_b31_13ckpt_wrapper.py -q
"""

import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
pytest.importorskip("safetensors")
pytest.importorskip("yaml")


def test_extraction_wrapper_registry_and_choices(monkeypatch):
    import b31_extract_13ckpt as w
    import b31_extract_embeddings as ex

    reg = w.registry()
    assert len(reg) == 13 and {"readyneuro-747h/seed42", "readyneuro-22373h/seed42"} <= {c["id"] for c in reg}
    w.patch_pilot_module(ex, reg)
    assert len(ex.load_config()["checkpoints"]) == 13
    with pytest.raises(SystemExit) as e:                    # choices lifted: an added id parses, then fails on missing weights only
        try:
            ex.main(["--checkpoint", "readyneuro-1520h/seed42", "--verify-only"])
        except FileNotFoundError:
            raise SystemExit("missing weights (expected before download)")
    assert "missing weights" in str(e.value) or "verification FAILED" in str(e.value)


