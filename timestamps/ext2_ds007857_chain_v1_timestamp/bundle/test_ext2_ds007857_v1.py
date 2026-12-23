"""Unit tests for scripts/ext2_ds007857_fetch_v2.py and scripts/ext2_ds007857_chain_v1.py (instruction J8).
Synthetic only: no network, no real data, no label. Run with .venv (pytest), CPU, 1 thread."""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path.insert(0, str(REPO / "scripts"))
sys.dont_write_bytecode = True


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


F2 = _load("fetch_v2", REPO / "scripts" / "ext2_ds007857_fetch_v2.py")
DC = _load("ds_chain", REPO / "scripts" / "ext2_ds007857_chain_v1.py")


def _k(key, n=1000):
    return {"key": key, "bytes": n, "etag": "0" * 32, "last_modified": "2026-01-01T00:00:00Z"}


def _listing():
    d = "ds007857"
    ks = [f"{d}/participants.tsv", f"{d}/participants.json", f"{d}/dataset_description.json", f"{d}/task-rest_bold.json",
          f"{d}/task-motor_bold.json", f"{d}/derivatives/sub-01/func/sub-01_task-rest_bold.json",
          f"{d}/README"]
    # sub-01: T1w x2 (first sorted), rest + motor + short visual + unreadable auditory
    ks += [f"{d}/sub-01/anat/sub-01_T1w.nii.gz", f"{d}/sub-01/anat/sub-01_run-2_T1w.nii.gz",
           f"{d}/sub-01/func/sub-01_task-rest_bold.nii.gz", f"{d}/sub-01/func/sub-01_task-motor_bold.nii.gz",
           f"{d}/sub-01/func/sub-01_task-visual_bold.nii.gz", f"{d}/sub-01/func/sub-01_task-auditory_bold.nii.gz",
           f"{d}/sub-01/func/sub-01_task-rest_bold.json"]
    # sub-02: no T1w in anat; sub-03: no plain rest; sub-04: 25 usable runs (cap 20)
    ks += [f"{d}/sub-02/func/sub-02_task-rest_bold.nii.gz"]
    ks += [f"{d}/sub-03/anat/sub-03_T1w.nii.gz", f"{d}/sub-03/func/sub-03_task-motor_bold.nii.gz"]
    ks += [f"{d}/sub-04/anat/sub-04_T1w.nii.gz"] + [f"{d}/sub-04/func/sub-04_task-rest_run-{i:02d}_bold.nii.gz" for i in range(1, 26)]
    ks += [f"{d}/derivatives/sub-04/func/sub-04_task-rest_bold.nii.gz"]
    return [_k(k) for k in ks]


def _facts(keys):
    is_bids = {k["key"]: ("/derivatives/" not in k["key"].lower() and "/sourcedata/" not in k["key"].lower()) for k in keys}
    frames = {}
    for k in keys:
        n = k["key"]
        if re.search(r"_bold\.nii", n):
            frames[n] = 40 if "visual" in n else (None if "auditory" in n else 200)
    return {"is_bids": is_bids, "frames": frames}


def test_01_fetch_rule_builder_v2():
    keys = _listing()
    rows, runsel, s = F2.manifest_rows(keys, _facts(keys), 50, 20, with_frames=True)
    by = {r["key"]: r for r in rows}
    d = "ds007857"
    assert s["subjects_listed"] == 4 and s["subjects_fetched"] == 2 and s["no_t1w_in_anat"] == 1 and s["no_plain_rest"] == 1
    # sub-01: first sorted T1w, rest + motor (visual < 50 frames, auditory unreadable dropped), sidecars inherited
    assert f"{d}/sub-01/anat/sub-01_T1w.nii.gz" not in by or by[f"{d}/sub-01/anat/sub-01_T1w.nii.gz"]["role"] == "t1w"
    t1 = [r["key"] for r in rows if r["subject"] == "sub-01" and r["role"] == "t1w"]
    assert t1 == [sorted([f"{d}/sub-01/anat/sub-01_T1w.nii.gz", f"{d}/sub-01/anat/sub-01_run-2_T1w.nii.gz"])[0]]
    b1 = sorted(r["key"] for r in rows if r["subject"] == "sub-01" and r["role"] == "bold")
    assert b1 == [f"{d}/sub-01/func/sub-01_task-motor_bold.nii.gz", f"{d}/sub-01/func/sub-01_task-rest_bold.nii.gz"]
    sc = {r["key"] for r in rows if r["role"] == "bold_sidecar"}
    assert sc == {f"{d}/task-rest_bold.json", f"{d}/task-motor_bold.json", f"{d}/sub-01/func/sub-01_task-rest_bold.json"}
    # sub-04: 25 usable, the first 20 sorted; derivatives never
    b4 = sorted(r["key"] for r in rows if r["subject"] == "sub-04" and r["role"] == "bold")
    assert len(b4) == 20 and b4[-1].endswith("run-20_bold.nii.gz") and s["bold_beyond_cap"] == 5
    assert not any("/derivatives/" in r["key"] for r in rows)
    assert {f"{d}/participants.tsv", f"{d}/participants.json", f"{d}/dataset_description.json"} <= set(by)
    assert s["bold_unusable_lt_min_frames_or_unreadable"] == 2
    assert all(r["local_path"].startswith("/data1/test/readyneuro/ext2/ds007857/raw/openneuro.org/ds007857/") for r in rows)


def test_02_fetch_plan_mode_upper_bound():
    keys = _listing()
    rows, _, s = F2.manifest_rows(keys, {"is_bids": _facts(keys)["is_bids"]}, 50, 20, with_frames=False)
    assert s["bold_unusable_lt_min_frames_or_unreadable"] == 0 and s["bold_chosen"] == 4 + 20


def test_03_fetch_without_flag_writes_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(F2, "listing", lambda: _listing())
    monkeypatch.setattr(F2, "builder_facts", lambda keys, with_frames: _facts(keys) if with_frames else {"is_bids": _facts(keys)["is_bids"]})
    called = []
    monkeypatch.setattr(F2, "fetch", lambda: called.append(1) or 0)
    existed = F2.ROOT.exists()
    assert F2.main([]) == 0
    assert not called and F2.ROOT.exists() == existed


def test_04_fetch_verified_only_if_all_ok(monkeypatch, tmp_path):
    import ext1_acquisition_v1 as acq
    raw = tmp_path / "raw"
    monkeypatch.setattr(F2, "REPORT", raw / "fetch_verification_v2.csv")
    monkeypatch.setattr(F2, "VERIFIED", raw / "FETCH_VERIFIED.json")
    monkeypatch.setattr(F2, "MANIFEST", tmp_path / "m.csv")
    (tmp_path / "m.csv").write_text("x\n")
    import hashlib
    data = b"hello"
    p = raw / "a.nii.gz"
    raw.mkdir(parents=True)
    p.write_bytes(data)
    rows = [{"key": "a", "subject": "sub-01", "bytes": str(len(data)), "etag": hashlib.md5(data).hexdigest(), "local_path": str(p)}]
    assert F2.verify(rows) == 0 and F2.VERIFIED.exists()
    v = json.loads(F2.VERIFIED.read_text())
    assert v["files"] == v["ok"] == 1 and v["manifest_sha256"] == hashlib.sha256(b"x\n").hexdigest()
    rows[0]["etag"] = "f" * 32
    assert F2.verify(rows) == 1 and not F2.VERIFIED.exists()
    assert acq.verify_file is not None


def test_05_parts_cover_24_models():
    cfg = DC.default_cfg()
    p = DC.parts(cfg)
    ms = DC.models(cfg)
    assert len(ms) == 24 and len(p[0]) == len(p[1]) == 12 and sorted(p[0] + p[1]) == sorted(ms)


def _build(tmp_path, final, n=20, **kw):
    cfg = {**DC.default_cfg(), "root": str(tmp_path / "chain"), "build_roots": {"R": str(tmp_path / "R"), "A": str(tmp_path / "A")}, **kw}
    (tmp_path / "chain").mkdir(parents=True)
    keys = [f"ds007857__{i:03d}" for i in range(n)]
    (tmp_path / "chain" / "subjects.txt").write_text("".join(k + "\n" for k in keys))
    b = DC.DsBuild(cfg)
    b.final = final
    b.free = lambda: 10**15
    return b, keys


def test_06_first8_rule(tmp_path):
    t = lambda i: f"2026-12-12T00:00:{i:02d}+09:00"  # noqa: E731
    final = {("A", f"ds007857__{i:03d}"): {"ended": t(i), "hit": i in (0, 2, 5), "how": "done"} for i in range(8)}
    final[("A", "ds007857__019")] = {"ended": t(30), "hit": True, "how": "done"}          # 9th finished: not counted
    b, _ = _build(tmp_path / "a", final)
    assert b.stop_reason() is None
    b.final[("A", "ds007857__007")]["hit"] = True                                         # 4 of the first 8
    assert "first 8 finished subjects of A: 4" in b.stop_reason()
    final_R = {("R", f"ds007857__{i:03d}"): {"ended": t(i), "hit": i < 3, "how": "E1" if i < 3 else "done"} for i in range(8)}
    b2, _ = _build(tmp_path / "r", final_R)
    assert b2.stop_reason() is None
    b2.final[("R", "ds007857__005")] = {"ended": t(5), "hit": True, "how": "E1"}
    assert "first 8 finished subjects of R: 4" in b2.stop_reason()


def test_07_e1_limit_counts_subjects_over_levels(tmp_path):
    t = "2026-12-12T00:00:00+09:00"
    final = {}
    for i in range(70):
        final[("R", f"ds007857__{i:03d}")] = {"ended": f"2026-12-12T01:{i // 60:02d}:{i % 60:02d}+09:00", "hit": i >= 10,
                                              "how": "E1" if i >= 10 else "done"}
    final.update({("A", f"ds007857__{i:03d}"): {"ended": t, "hit": True, "how": "E1"} for i in range(10, 69)})
    b, _ = _build(tmp_path, final, n=80, first_hits=99)
    assert b.stop_reason().startswith("E1 subjects reached 60")
    del b.final[("R", "ds007857__069")]
    assert b.stop_reason() is None                                                        # 59 distinct subjects


def test_08_free_stop(tmp_path):
    b, _ = _build(tmp_path, {})
    b.free = lambda: 99 * 10**9
    assert b.stop_reason().startswith("/data1 free 99.0 GB < 100 GB")


def test_09_rehearsal_hooks_only_under_scratch(tmp_path):
    cfg = DC.default_cfg()
    assert not DC.rehearsal(cfg)
    with pytest.raises(SystemExit):
        DC.check_cfg({**cfg, "rehearsal_fake_build": True})
    with pytest.raises(SystemExit):
        DC.check_cfg({**cfg, "fake_extract": True})
    s = "/data1/test/readyneuro/ext2/scratch/x"
    ok = {**cfg, "rehearsal": True, "root": f"{s}/chain", "build_roots": {"R": f"{s}/R", "A": f"{s}/A"}, "fake_extract": True}
    assert DC.rehearsal(ok)
    DC.check_cfg(ok)
    half = {**ok, "build_roots": {"R": f"{s}/R", "A": "/data1/test/readyneuro/ext2/ds007857/build_affine"}}
    assert not DC.rehearsal(half)


def test_10_analysis_config_has_every_key_the_frozen_function_reads(tmp_path):
    src = (REPO / "scripts" / "ext2_analysis_v1.py").read_text()
    body = src[src.index("def analyze_ds007857"):src.index("# ============================================================================= CLI")]
    want = set(re.findall(r'cfg\["([A-Za-z_]+)"\]', body)) | set(re.findall(r"cfg\.get\(\"([A-Za-z_]+)\"", body))
    want |= {f"{p}_{lv}" for p in ("train_sel", "ds_sel", "train_feat", "ds_feat", "train_emb", "ds_emb", "ds_dense", "train_dense")
             for lv in ("R", "A")}
    want = {w for w in want if not w.endswith("_")}
    got = DC.analysis_config({**DC.default_cfg(), "code_tag": None})
    assert want <= set(got), want - set(got)


def test_11_fetched_subjects_order(tmp_path):
    man = tmp_path / "m.csv"
    rows = [("sub-01", "t1w", 5), ("sub-01", "bold", 10), ("sub-02", "t1w", 5), ("sub-02", "bold", 30), ("sub-02", "bold", 1),
            ("", "dataset_metadata", 3), ("sub-03", "t1w", 5), ("sub-01", "bold_sidecar", 99)]
    man.write_text("subject,role,bytes\n" + "".join(f"{s},{r},{b}\n" for s, r, b in rows))
    fv = tmp_path / "FETCH_VERIFIED.json"
    fv.write_text(json.dumps({"manifest": str(man)}))
    subs = DC.fetched_subjects({"fetch_verified": str(fv)})
    assert [d["key"] for d in subs] == ["ds007857__02", "ds007857__01", "ds007857__03"]
    assert [d["bold_bytes"] for d in subs] == [31, 10, 0]


def test_12_no_flag_launch_writes_nothing(monkeypatch, tmp_path):
    cfg = {**DC.default_cfg(), "root": str(tmp_path / "chain")}
    monkeypatch.setattr(DC, "read_only_checks", lambda c, hash_weights=True: [("x", True, "")])
    monkeypatch.setattr(DC, "print_plan", lambda c, ch: None)
    assert DC.main_launch([], cfg) == 0 and not (tmp_path / "chain").exists()
