"""Tests for the ext1 analysis code v4 (amendment artifacts/ext1_analysis_code_amendment_v4.md). The v3 tests, unchanged
except for the module, the code tag and the validation folder; then the v4 tests: the copied _parse_bids_name is the
verbatim text of ReadyNeuro 23ddb77 and returns the same output as the original (called in the ReadyNeuro build venv,
which has nibabel) on every file name of the ext1 fetch manifest v2 and of the local mirror; study_manufacturers runs in
this venv (b31-probe) on a small synthetic mirror; nothing in v4 imports readyneuro; v4 differs from v3 only there.
No real embedding or feature is read; nothing is written outside tmp_path.

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_ext1_analysis_v4.py -q
"""

import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ext1_analysis_v4 as a  # noqa: E402

REAL_OUTPUTS = [a.RES, a.FEAT, a.EMB, a.EMB_RANDOM, a.GPU_CHECK_ROOT]
EXISTED = {p: p.exists() for p in REAL_OUTPUTS}


def _rows(n_studies=8, per_sex=6):
    return [{"study": f"ds{s:06d}", "subject": f"sub-{s}{x}{i}", "sex": x}
            for s in range(n_studies) for x in ("F", "M") for i in range(per_sex)]


# ----------------------------------------------------------------------------- retention / stop
def test_retention_and_stop():
    inc = [{"study": "A", "sex": "F"}] * 5 + [{"study": "A", "sex": "M"}] * 5 + \
          [{"study": "B", "sex": "F"}] * 5 + [{"study": "B", "sex": "M"}] * 4 + [{"study": "C", "sex": "F"}] * 9
    assert a.retained_studies(inc) == ["A"]
    assert a.stop_label(7) == "EXT1 = STOP" and a.stop_label(8) == "EXT1 = PROCEED"


# ----------------------------------------------------------------------------- folds
def test_folds_stratified_deterministic_and_inner_training_only():
    rows = _rows(per_sex=7)
    o1, o2 = a.outer_folds(rows), a.outer_folds(list(reversed(rows)))
    assert o1 == o2                                                    # deterministic, order-independent
    for st in {r["study"] for r in rows}:
        for sx in ("F", "M"):
            f = sorted(o1[(r["study"], r["subject"])] for r in rows if r["study"] == st and r["sex"] == sx)
            assert f == [0, 0, 1, 1, 2, 3, 4]                          # 7 per stratum -> balanced, i mod 5
    for k in range(5):
        inn = a.inner_folds(rows, o1, k)
        assert all(o1[key] != k for key in inn)                        # training side only
        assert len(inn) == sum(o1[(r["study"], r["subject"])] != k for r in rows)
        assert set(inn.values()) <= {0, 1, 2, 3}
    r0 = rows[0]
    exp = sorted([r for r in rows if r["study"] == r0["study"] and r["sex"] == r0["sex"]],
                 key=lambda r: a.h(f"{r['study']}|{r['subject']}|{r['sex']}|ext1-fold-v1"))
    assert o1[(exp[0]["study"], exp[0]["subject"])] == 0 and o1[(exp[5]["study"], exp[5]["subject"])] == 0


# ----------------------------------------------------------------------------- decision rules
def test_h1_branches():
    rnd = {s: 0.5 for s in (101, 202, 303, 404, 505)}
    pre = {f"c{i}": 0.7 for i in range(13)}
    r = a.h1_rule(pre, rnd, 0.5, 0.5, 0.55)
    assert r["counts"] == {"a": 13, "b": 13, "c": 13} and r["label"] == "H1 CONFIRMED"
    pre7 = {f"c{i}": (0.7 if i < 7 else 0.55) for i in range(13)}
    assert a.h1_rule(pre7, rnd, 0.5, 0.5, 0.5)["label"] == "H1 CONFIRMED"
    pre6 = {f"c{i}": (0.7 if i < 6 else 0.55) for i in range(13)}
    assert a.h1_rule(pre6, rnd, 0.5, 0.5, 0.5)["label"] == "H1 NOT CONFIRMED"
    # (a) needs >= 4 of 5 seeds below pretrained even if the mean difference is large
    rnd_bad = {101: 0.3, 202: 0.3, 303: 0.75, 404: 0.75, 505: 0.3}
    assert a.h1_rule(pre, rnd_bad, 0.5, 0.5, 0.5)["counts"]["a"] == 0
    # (b) / (c) each can fail alone
    assert a.h1_rule(pre, rnd, 0.65, 0.5, 0.5)["label"] == "H1 NOT CONFIRMED"
    assert a.h1_rule(pre, rnd, 0.5, 0.5, 0.65)["label"] == "H1 NOT CONFIRMED"
    # exact threshold counts as material
    assert a.h1_rule({"c": 0.5 + 0.095238}, rnd, 0.0, 0.0, 0.0)["per_checkpoint"]["c"]["a"]


def test_h2_and_asymmetry_branches():
    pre = {f"c{i}": 0.70 for i in range(13)}
    assert a.h2_rule(0.68, 0.001, pre)["label"] == "H2 CONFIRMED"
    assert a.h2_rule(0.59, 0.001, pre)["label"] == "H2 NOT CONFIRMED"           # (a) BA
    assert a.h2_rule(0.68, 0.2, pre)["label"] == "H2 NOT CONFIRMED"             # (a) p
    pre_far = {f"c{i}": (0.80 if i < 7 else 0.70) for i in range(13)}
    assert a.h2_rule(0.68, 0.001, pre_far)["label"] == "H2 NOT CONFIRMED"       # (b) only 6 within 0.05
    assert a.asymmetry("H1 CONFIRMED", "H2 CONFIRMED") == "ASYMMETRY CONFIRMED"
    for x, y in (("H1 CONFIRMED", "H2 NOT CONFIRMED"), ("H1 NOT CONFIRMED", "H2 CONFIRMED"), ("H1 NOT CONFIRMED", "H2 NOT CONFIRMED")):
        assert a.asymmetry(x, y) == "ASYMMETRY NOT CONFIRMED"


def test_manufacturer_normalisation():
    assert a.normalize_manufacturer("Siemens Healthineers") == "Siemens"
    assert a.normalize_manufacturer("SIEMENS") == "Siemens"
    assert a.normalize_manufacturer("Philips Medical Systems") == "Philips"
    assert a.normalize_manufacturer("GE MEDICAL SYSTEMS") == "GE" and a.normalize_manufacturer("ge") == "GE"
    assert a.normalize_manufacturer("Canon") is None and a.normalize_manufacturer(None) is None
    assert a.normalize_manufacturer(" GE ") == "GE"


def test_guard_requires_all_three():
    ok_rec = "**検証の結果: 2 つ** Verification: OK"
    both = {a.PREREG_TAG, a.CODE_TAG}
    assert a.guard_reasons(both, ok_rec) == []
    assert a.guard_reasons({a.CODE_TAG}, ok_rec)
    assert a.guard_reasons({a.PREREG_TAG}, ok_rec)
    assert a.guard_reasons(both, None) and a.guard_reasons(both, "検証の結果: failed")


def test_extract_refuses_without_guard_conditions(monkeypatch):
    monkeypatch.setattr(a, "tags", lambda: {a.PREREG_TAG})
    with pytest.raises(SystemExit) as e:
        a.cmd_extract(["--part=0", a.GUARD])
    assert "refusing" in str(e.value)


def test_clip_to_abs_range():
    c, n = a.clip_to_abs_range(np.array([[-200.0, 0.0, 0.0], [0.0, 0.0, 0.0], [67.0, 77.0, 71.0]]))
    assert n == 1 and c[0, 0] == -77.0 and np.array_equal(c[1:], [[0, 0, 0], [67, 77, 71]])


# ----------------------------------------------------------------------------- known answers + no leakage
def _synthetic(signal_study: float, signal_sex: float, seed=0, n_studies=8, per_sex=6, p=24):
    rng = np.random.default_rng(seed)
    rows = _rows(n_studies, per_sex)
    sdir = rng.normal(size=(n_studies, p)) * signal_study
    xdir = rng.normal(size=p) * signal_sex
    X = np.stack([sdir[int(r["study"][2:])] + (xdir if r["sex"] == "F" else -xdir) + rng.normal(size=p) for r in rows])
    keys = [(r["study"], r["subject"]) for r in rows]
    return X, keys, [k[0] for k in keys], rows


def test_known_answer_h1_direction():
    Xs, keys, labels, rows = _synthetic(3.0, 0.0)
    Xn, _, _, _ = _synthetic(0.0, 0.0, seed=1)
    outer = a.outer_folds(rows)
    inner = lambda o, f: a.inner_folds(rows, outer, f)
    ba_s = a.probe_ba(Xs, keys, labels, outer, inner)["balanced_accuracy"]
    ba_n = a.probe_ba(Xn, keys, labels, outer, inner)["balanced_accuracy"]
    rnd = {s: ba_n for s in (101, 202, 303, 404, 505)}
    assert ba_s > 0.9 and ba_n < 0.35
    assert a.h1_rule({f"c{i}": ba_s for i in range(13)}, rnd, ba_n, ba_n, ba_n)["label"] == "H1 CONFIRMED"
    assert a.h1_rule({f"c{i}": ba_n for i in range(13)}, rnd, ba_n, ba_n, ba_n)["label"] == "H1 NOT CONFIRMED"


def test_known_answer_h2_direction():
    import b31_posthoc_set3_v1 as s3
    Xd, keys, labels, rows = _synthetic(2.0, 1.5)
    Xz, _, _, _ = _synthetic(2.0, 0.0, seed=2)
    st = np.array(labels, dtype=object)
    sx = np.array([r["sex"] for r in rows], dtype=object)
    perms = s3.within_study_perms(st, np.isin(sx, ["F", "M"]), 99, 5)
    d2_sig = s3.u5_run(Xd, st, sx, perms)
    d2_none = s3.u5_run(Xz, st, sx, perms)
    assert d2_sig["balanced_accuracy_pooled"] >= 0.9 and d2_sig["p_permutation"] <= 0.05
    pre_same = {f"c{i}": d2_sig["balanced_accuracy_pooled"] for i in range(13)}
    assert a.h2_rule(d2_sig["balanced_accuracy_pooled"], d2_sig["p_permutation"], pre_same)["label"] == "H2 CONFIRMED"
    assert a.h2_rule(d2_none["balanced_accuracy_pooled"], d2_none["p_permutation"], pre_same)["label"] == "H2 NOT CONFIRMED"


def test_no_leakage_probe_and_fewshot():
    X, keys, labels, rows = _synthetic(1.0, 0.0, seed=3)
    outer = a.outer_folds(rows)
    inner = lambda o, f: a.inner_folds(rows, outer, f)
    k = 2
    fold_k = [i for i, key in enumerate(keys) if outer[key] == k]
    i, j = fold_k[0], fold_k[1]
    X2 = X.copy()
    X2[j] = X2[j] * 50 + 100                                           # change another TEST subject of the same fold
    p1 = {tuple(r[:2]): r[4] for r in a.probe_ba(X, keys, labels, outer, inner)["oof"]}
    p2 = {tuple(r[:2]): r[4] for r in a.probe_ba(X2, keys, labels, outer, inner)["oof"]}
    assert p1[keys[i]] == p2[keys[i]]                                  # scaler / C / model never saw subject j
    for m in (1, 3):
        f1 = a.fewshot_ext1(X, keys, labels, outer, m)
        f2 = a.fewshot_ext1(X2, keys, labels, outer, m)
        assert f1[i] == f2[i]                                          # standardiser / centroids exclude the test fold


def test_no_writes_to_real_outputs(tmp_path):
    p = a.write_once(tmp_path / "x.json", {"a": 1})
    with pytest.raises(SystemExit):
        a.write_once(p, {"a": 2})
    r = a.save_report(tmp_path / "rep", {"x": 1})
    assert r.exists() and (tmp_path / "rep.latest").read_text().strip() == r.name
    for q in REAL_OUTPUTS:
        assert q.exists() == EXISTED[q]
    with pytest.raises(SystemExit):
        a.assert_safe(Path("/data1/test/readyneuro/embeddings/b31_primary_v1/x"))
    a.assert_safe(a.EMB)


# ----------------------------------------------------------------------------- v2: GPU binding (amendment v1)
def test_frozen_pilot_main_still_has_its_own_gpu_guard():
    src = (REPO / "scripts" / "b31_extract_embeddings.py").read_text()
    assert 'if os.environ.get("CUDA_VISIBLE_DEVICES") != "1":' in src      # the check v1 missed


def test_gpu_decision_rule():
    assert a.gpu_decision(True, True) == "use both GPUs (0 and 1)"
    assert a.gpu_decision(True, False) == "use GPU 0 only"
    assert a.gpu_decision(False, True) == "use GPU 1 only"
    assert a.gpu_decision(False, False).startswith("no extraction")
    assert a.gpu_decision(None, True).startswith("incomplete") and a.gpu_decision(True, None).startswith("incomplete")


def _fake_run(monkeypatch, launch: str):
    """run_model with the GPU and the frozen extraction replaced by recorders (no torch, no GPU, no writes)."""
    import types
    seen = {}
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", launch)
    info = {"physical_gpu_index": int(launch), "nvidia_smi_uuid": f"GPU-{launch}", "torch_uuid": f"GPU-{launch}",
            "pci_bus_id": "x", "cuda_visible_devices_at_launch": launch}
    monkeypatch.setattr(a, "gpu_info", lambda: dict(info))
    monkeypatch.setattr(a, "post_run_uuid", lambda: f"GPU-{launch}")
    monkeypatch.setattr(a, "_plan", lambda *x: ([], {}, {}))
    wrap = types.ModuleType("b31_extract_13ckpt_v2")
    ex = types.ModuleType("b31_extract_embeddings")

    def run_checkpoint(ck):
        seen["env_at_frozen_main"] = __import__("os").environ["CUDA_VISIBLE_DEVICES"]
        seen["recorded_info"] = wrap.gpu_info()
        seen["roots"] = (wrap.EMBED_ROOT, ex.EMBED_ROOT)
        return {"checkpoint": ck, "status": "fake"}
    wrap.run_checkpoint = run_checkpoint
    monkeypatch.setitem(sys.modules, "b31_extract_13ckpt_v2", wrap)
    monkeypatch.setitem(sys.modules, "b31_extract_embeddings", ex)
    monkeypatch.setattr(a, "ShardCacheRelease", _RecordingRelease)
    _RecordingRelease.events.clear()
    res = a.run_model("ckpt", "readyneuro-747h/seed42", "gpu-check")
    seen["release_events"] = list(_RecordingRelease.events)
    return seen, res


class _RecordingRelease:
    """Stand-in for ShardCacheRelease (v3) in the b31-probe venv: records enter/exit only."""
    events: list = []
    n_released = n_streamed = 0

    def __enter__(self):
        self.events.append("enter")
        return self

    def __exit__(self, *exc):
        self.events.append("exit")
        return False


def test_gpu0_binding_presents_1_to_frozen_guard_and_records_both(monkeypatch):
    seen, res = _fake_run(monkeypatch, "0")
    assert seen["env_at_frozen_main"] == "1"                                   # frozen main's check passes
    r = seen["recorded_info"]
    assert r["physical_gpu_index"] == 0 and r["cuda_visible_devices_at_launch"] == "0"
    assert r["cuda_visible_devices_presented_to_frozen_guard"] == "1" and "physical GPU" in r["note"]
    assert seen["roots"][0] == a.GPU_CHECK_ROOT / "gpu0" == seen["roots"][1]    # per-GPU check tree
    assert res["status"] == "fake"


def test_gpu1_binding_unchanged_and_tree_per_gpu(monkeypatch):
    seen, _ = _fake_run(monkeypatch, "1")
    assert seen["env_at_frozen_main"] == "1" and seen["recorded_info"]["physical_gpu_index"] == 1
    assert seen["roots"][0] == a.GPU_CHECK_ROOT / "gpu1"


def test_gpu_changed_during_run_stops(monkeypatch):
    import types
    monkeypatch.setenv("CUDA_VISIBLE_DEVICES", "0")
    monkeypatch.setattr(a, "gpu_info", lambda: {"physical_gpu_index": 0, "torch_uuid": "GPU-A", "nvidia_smi_uuid": "GPU-A"})
    monkeypatch.setattr(a, "post_run_uuid", lambda: "GPU-B")
    monkeypatch.setattr(a, "_plan", lambda *x: ([], {}, {}))
    wrap, ex = types.ModuleType("w"), types.ModuleType("e")
    wrap.run_checkpoint = lambda ck: {"status": "fake"}
    monkeypatch.setitem(sys.modules, "b31_extract_13ckpt_v2", wrap)
    monkeypatch.setitem(sys.modules, "b31_extract_embeddings", ex)
    monkeypatch.setattr(a, "ShardCacheRelease", _RecordingRelease)
    with pytest.raises(SystemExit):
        a.run_model("ckpt", "readyneuro-747h/seed42", "gpu-check")


def test_v4_guard_requires_v4_code_tag():
    rec = "検証の結果 Verification: OK"
    assert a.CODE_TAG == "ext1-analysis-code-freeze-v4"
    assert a.guard_reasons({a.PREREG_TAG, "ext1-analysis-code-freeze-v1"}, rec)       # older tags alone are not enough
    assert a.guard_reasons({a.PREREG_TAG, "ext1-analysis-code-freeze-v2"}, rec)
    assert a.guard_reasons({a.PREREG_TAG, "ext1-analysis-code-freeze-v3"}, rec)
    assert a.guard_reasons({a.PREREG_TAG, "ext1-analysis-code-freeze-v4"}, rec) == []


# ----------------------------------------------------------------------------- v3: memory handling (amendment v3)
def test_v3_extraction_runs_inside_the_cache_release(monkeypatch):
    seen, _ = _fake_run(monkeypatch, "1")
    assert seen["release_events"] == ["enter", "exit"]


def test_v4_validation_folder_is_new():
    assert a.VAL.name == "ext1_code_validation_v4"


# ----------------------------------------------------------------------------- v4 (amendment v4)
RN_SRC = Path("/data1/test/readyneuro/sources/ReadyNeuro")
RN_PY = "/data1/test/readyneuro/tools/ext1/readyneuro_venv/bin/python"      # ReadyNeuro build venv (has nibabel)
RN_COMMIT = "23ddb7754cbd902ff382baeac67f09e6c8b9d4e8"
COPY_SHA256 = "4670fe5be07ffab2f7408acb7c79f54b0370b839b20f73482c138de02fc9f688"


def _copied_block() -> str:
    lines = (REPO / "scripts/ext1_analysis_v4.py").read_text().splitlines(keepends=True)
    i = next(k for k, ln in enumerate(lines) if ln.startswith("_ENTITY = re.compile("))
    j = next(k for k, ln in enumerate(lines) if ln.startswith("# ---- end of the verbatim copy"))
    return "".join(lines[i:j])


def test_v4_copy_is_verbatim_from_readyneuro_23ddb77():
    import hashlib
    import subprocess
    orig = subprocess.run(["git", "-C", str(RN_SRC), "show", f"{RN_COMMIT}:src/readyneuro/openneuro.py"],
                          capture_output=True, text=True, check=True).stdout.splitlines(keepends=True)
    block = "".join(orig[500:515])                                             # lines 501-515
    assert block.startswith("_ENTITY = re.compile(") and "return ents, parts[-1]" in block
    assert hashlib.sha256(block.encode()).hexdigest() == COPY_SHA256
    assert _copied_block() == block


def _all_names() -> list[str]:
    import csv
    names = set()
    for r in csv.DictReader(open(REPO / "artifacts/ext1_fetch_manifest_v2.csv")):
        parts = r["key"].split("/")
        names.update(parts)                                                    # every file and directory name
        base = parts[-1]
        names.add(base.replace(".nii.gz", ".json").replace(".nii", ".json"))  # as study_manufacturers builds it
    mirror = Path("/data1/test/readyneuro/ext1/raw/openneuro.org")
    for p in mirror.rglob("*"):
        names.add(p.name)
    names.update(["", "_", "__", "bold.json", "sub-01_bold.json", "sub-01__bold.json", "sub-01_task-rest_run-01_bold.json",
                  "sub-01_task-rest_acq-mb8_dir-AP_run-1_echo-2_bold.json", "sub-01_task-re_st_bold.json", "sub-01-x_bold.json",
                  "Sub-AB12_task-Rest_bold.nii.gz", "sub-01_task-rest_bold", "sub-é_bold.json", "sub-01_task-rest_bold.json\n"])
    return sorted(names)


def test_v4_parse_bids_name_same_output_as_original_on_every_name():
    import json
    import subprocess
    names = _all_names()
    assert len(names) > 9000                                                   # 9,415 manifest rows + mirror + edge cases
    code = ("import json,sys,readyneuro.openneuro as o\n"
            "assert o.__file__.startswith('/data1/test/readyneuro/sources/ReadyNeuro/src/'), o.__file__\n"
            "print(json.dumps([o._parse_bids_name(n) for n in json.load(sys.stdin)]))")
    r = subprocess.run([RN_PY, "-c", code], input=json.dumps(names), capture_output=True, text=True, check=True)
    original = json.loads(r.stdout)
    mine = json.loads(json.dumps([a._parse_bids_name(n) for n in names]))
    assert len(original) == len(names)
    diff = [(n, x, y) for n, x, y in zip(names, original, mine) if x != y]
    assert diff == []
    assert sum(x is not None for x in original) > 1000 and sum(x is None for x in original) > 0    # both branches


def test_v4_does_not_import_readyneuro():
    import ast
    tree = ast.parse((REPO / "scripts/ext1_analysis_v4.py").read_text())
    mods = [n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)] + \
           [al.name for n in ast.walk(tree) if isinstance(n, ast.Import) for al in n.names]
    assert not [m for m in mods if m and m.startswith("readyneuro")]
    assert "readyneuro.openneuro" not in sys.modules or True                   # (other tests may not import it either)
    assert "nibabel" not in sys.modules


def test_v4_study_manufacturers_runs_in_this_venv(tmp_path, monkeypatch):
    """The function that stopped the 2026-12-07 run, called end to end on a synthetic mirror (BIDS inheritance)."""
    import csv
    import json
    mirror, sel = tmp_path / "openneuro.org", tmp_path / "selection"
    sel.mkdir()
    rows = []
    for st, subs, where, man in [("ds000001", ["sub-01", "sub-02"], "run", "Siemens Healthineers"),
                                 ("ds000002", ["sub-01"], "dataset", "GE MEDICAL SYSTEMS"),
                                 ("ds000003", ["sub-03", "sub-02"], "subject", "Philips"),
                                 ("ds000004", ["sub-01"], "none", None)]:
        for s in subs:
            func = mirror / st / s / "func"
            func.mkdir(parents=True)
            name = f"{s}_task-rest_run-01_bold.nii.gz"
            (func / name).write_bytes(b"")
            if where == "run":
                (func / f"{s}_task-rest_run-01_bold.json").write_text(json.dumps({"Manufacturer": man}))
            elif where == "subject":
                (mirror / st / s / f"{s}_task-rest_bold.json").write_text(json.dumps({"Manufacturer": man}))
            rows.append({"study": st, "subject": s, "source_uri": str(func / name)})
        if where == "dataset":
            (mirror / st / "task-rest_bold.json").write_text(json.dumps({"Manufacturer": man}))
        (mirror / st / "task-other_bold.json").write_text(json.dumps({"Manufacturer": "Toshiba"}))   # other task: not applicable
    with open(sel / "final_runs.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["study", "subject", "source_uri"])
        w.writeheader()
        w.writerows(rows)
    monkeypatch.setattr(a, "SEL", sel)
    monkeypatch.setattr(a, "MIRROR", mirror)
    keys = [(r["study"], r["subject"]) for r in rows]
    out = a.study_manufacturers(keys)
    assert out == {"ds000001": "Siemens", "ds000002": "GE", "ds000003": "Philips", "ds000004": None}
    assert "nibabel" not in sys.modules


def test_v4_changes_only_the_parser_import_against_v3():
    """Top-level functions and classes: identical to v3 except study_manufacturers; the only new one is _parse_bids_name.
    Module-level assignments: only CODE_TAG and VAL differ, plus the new _ENTITY. Imports: plus `re`."""
    import ast

    def parts(path):
        tree = ast.parse(Path(path).read_text())
        f = {n.name: ast.dump(n) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        asg = {ast.unparse(n.targets[0]): ast.dump(n.value) for n in tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1}
        imp = sorted(ast.unparse(n) for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom)))
        return f, asg, imp
    f3, a3, i3 = parts(REPO / "scripts/ext1_analysis_v3.py")
    f4, a4, i4 = parts(REPO / "scripts/ext1_analysis_v4.py")
    assert {k for k in f3 if f3[k] != f4.get(k)} == {"study_manufacturers"}
    assert set(f4) - set(f3) == {"_parse_bids_name"}
    assert {k for k in a3 if a3[k] != a4.get(k)} == {"CODE_TAG", "VAL"} and set(a4) - set(a3) == {"_ENTITY"}
    assert sorted(set(i4) - set(i3)) == ["import re"] and set(i3) <= set(i4)
    # study_manufacturers: the same body once v3's two import lines are removed
    def body(path, drop_imports):
        fn = next(n for n in ast.parse(Path(path).read_text()).body if isinstance(n, ast.FunctionDef) and n.name == "study_manufacturers")
        stmts = fn.body[1:]                                                    # without the docstring
        if drop_imports:
            assert ast.unparse(stmts[0]) == "sys.path.insert(0, '/data1/test/readyneuro/sources/ReadyNeuro/src')"
            assert ast.unparse(stmts[1]) == "from readyneuro.openneuro import _parse_bids_name"
            stmts = stmts[2:]
        return [ast.dump(s) for s in stmts]
    assert body(REPO / "scripts/ext1_analysis_v3.py", True) == body(REPO / "scripts/ext1_analysis_v4.py", False)
