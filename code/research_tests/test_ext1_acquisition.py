"""Synthetic tests for ext1 acquisition helpers (tmp_path only; no network).

    /data1/test/readyneuro/tools/ext1/readyneuro_venv/bin/python -m pytest research_tests/test_ext1_acquisition.py -q
"""

import csv
import hashlib
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ext1_acquisition_v1 as a  # noqa: E402


def test_etag_forms_and_verify(tmp_path):
    data = b"x" * (9 << 20)
    f = tmp_path / "f.bin"
    f.write_bytes(data)
    md5 = hashlib.md5(data).hexdigest()
    assert a.etag_kind(md5) == "md5" and a.etag_kind(f'"{md5}"') == "md5"
    assert a.etag_kind(md5 + "-2") == "multipart" and a.etag_kind("xyz") == "unknown"
    assert a.verify_file(f, len(data), md5)["ok"]
    assert not a.verify_file(f, len(data), "0" * 32)["ok"]
    assert not a.verify_file(f, len(data) + 1, md5)["ok"]
    mp = a.multipart_etag(f, 8 << 20)
    v = a.verify_file(f, len(data), mp)
    assert v["ok"] and v["detail"].startswith("multipart match")
    assert not a.verify_file(tmp_path / "absent", 1, md5)["ok"]
    assert not a.verify_file(f, len(data), "bogus")["ok"]


def test_verified_subjects_requires_dataset_level_files(tmp_path):
    rep = tmp_path / "r.csv"
    rows = [{"study": "ds1", "subject": "", "key": "ds1/participants.tsv", "ok": "True"},
            {"study": "ds1", "subject": "sub-a", "key": "ds1/sub-a/anat/T1w", "ok": "True"},
            {"study": "ds1", "subject": "sub-b", "key": "ds1/sub-b/anat/T1w", "ok": "False"},
            {"study": "ds2", "subject": "", "key": "ds2/task-rest_bold.json", "ok": "False"},
            {"study": "ds2", "subject": "sub-c", "key": "ds2/sub-c/anat/T1w", "ok": "True"}]
    with open(rep, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    good, bad = a.verified_subjects(rep)
    assert good == [("ds1", "sub-a")]
    assert {(b["study"], b["subject"]) for b in bad} == {("ds1", "sub-b"), ("ds2", "sub-c")}


def test_safety():
    import pytest
    for p in (Path("/data1/test/readyneuro/raw/x"), Path("/data1/test/readyneuro/embeddings"), Path("/data1/test/readyneuro")):
        with pytest.raises(SystemExit):
            a.assert_safe(p)
    a.assert_safe(Path("/data1/test/readyneuro/ext1/build"))
