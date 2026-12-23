"""Synthetic tests for the ext1 analysis code (no real data, no writes outside tmp_path).

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_ext1_analysis.py -q
"""

import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ext1_analysis_v1 as a  # noqa: E402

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
