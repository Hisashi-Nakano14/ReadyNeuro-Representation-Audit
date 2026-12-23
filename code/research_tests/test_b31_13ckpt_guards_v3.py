"""Post-freeze-safe guard tests (replace the pre-freeze guard tests in test_b31_13ckpt.py / test_b31_13ckpt_v2.py,
which assumed the freeze tag did not exist and therefore EXECUTE `summarize` once the tag exists).
Nothing here runs an analysis on real data.

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_13ckpt_guards_v3.py -q
"""

import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
pytest.importorskip("scipy")
import b31_decodability_13ckpt_v2 as d13  # noqa: E402


def test_long_jobs_refuse_without_user_flag():
    py = sys.executable
    for cmd in (["scripts/b31_extract_13ckpt_v2.py", "--checkpoints", "readyneuro-1520h/seed42"],
                ["scripts/b31_download_13ckpt_weights.py"],
                ["scripts/b31_decodability_13ckpt_v2.py", "probe", "--checkpoint", "readyneuro-1520h/seed42"],
                ["scripts/b31_decodability_13ckpt_v2.py", "baseline-d2"]):
        r = subprocess.run([py, *cmd], cwd=REPO, capture_output=True, text=True)
        assert r.returncode != 0 and "refusing" in (r.stdout + r.stderr)


def test_tag_guard_refuses_when_tag_missing():
    with pytest.raises(SystemExit) as e:
        d13.require_tag("b31-this-tag-does-not-exist")          # in-process; no analysis is started
    assert "refusing" in str(e.value)


def test_d1_v2_refuses_without_new_tag_or_when_output_exists():
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'scripts'); import b31_baseline_d1_v2 as d; "
                        "d.TAG = 'b31-this-tag-does-not-exist'; d.main()"], cwd=REPO, capture_output=True, text=True)
    assert r.returncode != 0 and "refusing" in (r.stdout + r.stderr)
