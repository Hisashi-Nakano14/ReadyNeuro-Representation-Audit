"""Tests for the Q5 raw verification v2 (writes only to tmp_path). Uses the strings the real ETag function returns.

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_posthoc_q5_raw_verify_v2.py -q
"""

import csv
import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_posthoc_q5_raw_verify_v2 as v2  # noqa: E402
from b31_primary_v1 import multipart_etag_ok  # noqa: E402


def test_acceptance_is_exactly_the_primary_criterion():
    # every string multipart_etag_ok can return; only "multipart match ..." was accepted by the primary freeze
    assert v2.etag_accepted("multipart match (part 8 MiB)")
    assert v2.etag_accepted("multipart match (part 50 MiB)")
    assert v2.etag_accepted("multipart match (part 1234567 B)")
    for s in ("md5 match", "MD5 MISMATCH", "no etag", "multipart not verifiable (tried 3 part sizes)", "", None):
        assert not v2.etag_accepted(s)
    freeze = (REPO / "scripts/b31_primary_v1_freeze.py").read_text()
    assert 'startswith("multipart match")' in freeze


def _multipart_etag(data: bytes, part: int) -> str:
    md5s = [hashlib.md5(data[i:i + part]).digest() for i in range(0, len(data), part)]
    return hashlib.md5(b"".join(md5s)).hexdigest() + f"-{len(md5s)}"


def test_verify_with_the_real_etag_function_and_backup(tmp_path):
    mib = 1 << 20
    good = b"a" * (5 * mib + 7)                      # 2 parts of 5 MiB -> "multipart match (part 5 MiB)"
    (tmp_path / "g.tar").write_bytes(good)
    (tmp_path / "s.tar").write_bytes(good[:-1])      # wrong size
    (tmp_path / "p.tar").write_bytes(good)
    (tmp_path / "p.tar.part").write_bytes(b"x")      # leftover partial
    (tmp_path / "m.tar").write_bytes(good)           # wrong etag digest
    e = _multipart_etag(good, 5 * mib)
    rows = [{"shard": n, "file": f"{n}.tar", "bytes": str(len(good)), "etag": e} for n in ("g", "s", "p")]
    rows.append({"shard": "m", "file": "m.tar", "bytes": str(len(good)), "etag": "0" * 32 + "-2"})
    rows.append({"shard": "x", "file": "x.tar", "bytes": "10", "etag": e})       # absent
    report = tmp_path / "report.csv"
    report.write_text("old\n")
    res, backup = v2.verify(rows, tmp_path, multipart_etag_ok, report)
    assert res[0]["etag_check"].startswith("multipart match")
    assert [r["ok"] for r in res] == [True, False, False, False, False]
    assert backup is not None and backup.read_text() == "old\n"
    saved = list(csv.DictReader(open(report)))
    assert [r["ok"] for r in saved] == ["True", "False", "False", "False", "False"]
