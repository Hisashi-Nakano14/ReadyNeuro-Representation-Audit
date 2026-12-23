"""Synthetic tests for the ext1 analysis code v3 (no real data, no writes outside tmp_path). The v2 tests, unchanged
except for the module and the code tag; the page-cache release itself is tested in test_ext1_v3_cache_release.py (.venv).

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_ext1_analysis_v3.py -q
"""

import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ext1_analysis_v3 as a  # noqa: E402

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


def test_v3_guard_requires_v3_code_tag():
    rec = "検証の結果 Verification: OK"
    assert a.CODE_TAG == "ext1-analysis-code-freeze-v3"
    assert a.guard_reasons({a.PREREG_TAG, "ext1-analysis-code-freeze-v1"}, rec)       # older tags alone are not enough
    assert a.guard_reasons({a.PREREG_TAG, "ext1-analysis-code-freeze-v2"}, rec)
    assert a.guard_reasons({a.PREREG_TAG, "ext1-analysis-code-freeze-v3"}, rec) == []


# ----------------------------------------------------------------------------- v3: memory handling (amendment v3)
def test_v3_extraction_runs_inside_the_cache_release(monkeypatch):
    seen, _ = _fake_run(monkeypatch, "1")
    assert seen["release_events"] == ["enter", "exit"]


def test_v3_validation_folder_is_new():
    assert a.VAL.name == "ext1_code_validation_v3"


def test_v3_changes_only_memory_handling_against_v2():
    """Every top-level function of v2 is in v3, and the ones v3 changes are exactly the listed ones."""
    import ast
    def funcs(path):
        tree = ast.parse(Path(path).read_text())
        return {n.name: ast.dump(n) for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
    v2, v3 = funcs(REPO / "scripts/ext1_analysis_v2.py"), funcs(REPO / "scripts/ext1_analysis_v3.py")
    assert set(v2) <= set(v3)
    changed = {k for k in v2 if v2[k] != v3[k]}
    assert changed == {"cmd_select", "run_model", "compute_features", "main"}
    assert set(v3) - set(v2) == {"release_file_cache", "ShardCacheRelease", "peak_rss_gib", "select_subjects",
                                 "cmd_validate_select_b31"}
