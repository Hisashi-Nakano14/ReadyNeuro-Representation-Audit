"""Tests for EXT2 analysis / features v1 (instruction artifacts/CC_instruction_ext2_analysis_code_and_chain_v1.md, H5).
Synthetic data only (labels are synthetic); CPU; nothing is written outside tmp_path. Run (b31-probe venv, <= 4 threads,
<= 16 GiB):
  systemd-run --user --scope -p MemoryMax=16G -p MemorySwapMax=0 env OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 \
    MKL_NUM_THREADS=1 /data1/test/venvs/b31-probe/bin/python -m pytest -p no:cacheprovider \
    research_tests/test_ext2_analysis_v1.py -q
The numbered tests follow H5 items 1-19.
"""
import ast
import csv
import hashlib
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "research_tests"))
import ext2_analysis_v1 as A  # noqa: E402
import ext2_features_v1 as FE  # noqa: E402
import ext2_synthetic_world_v1 as W  # noqa: E402
import b31_posthoc_set3_v1 as s3  # noqa: E402
import ext1_analysis_v4 as e4  # noqa: E402

PROCS = 2


def _data(n_studies=6, per=8, d=10, sig=1.0, seed=0):
    rng = np.random.default_rng(seed)
    studies = np.array([f"ds{s:02d}" for s in range(n_studies) for _ in range(2 * per)], dtype=object)
    sex = np.array([("F" if i < per else "M") for _ in range(n_studies) for i in range(2 * per)], dtype=object)
    y = np.where(sex == "F", 1.0, -1.0)
    X = rng.normal(size=(len(sex), d))
    X[:, 0] += sig * y
    keys = [(st, f"sub-{st}{i:03d}") for i, st in enumerate(studies)]
    return X, studies, sex, keys


# ============================================================================= 1
def test_01_quantities_category_evaluability():
    assert A.rho(0.8, 0.9) == pytest.approx(0.75)
    assert A.rho(0.6, 0.5) is None and A.rho(0.6, 0.45) is None
    q = A.four(0.9, 0.7)
    assert q["dBA"] == pytest.approx(-0.2) and q["rho"] == pytest.approx(0.5)
    assert A.category(0.2, 0.0, 0.5) == "REMOVED"
    assert A.category(1 / 3, 0.0, 0.66) == "REMOVED"            # <= 1/3 and upper < 2/3
    assert A.category(0.2, 0.0, 2 / 3) == "PARTIAL"              # upper not < 2/3
    assert A.category(0.9, 0.4, 1.2) == "RETAINED"
    assert A.category(2 / 3, 0.34, 1.0) == "RETAINED"
    assert A.category(0.9, 1 / 3, 1.2) == "PARTIAL"              # lower not > 1/3
    assert A.category(0.5, 0.2, 0.8) == "PARTIAL"
    assert A.category(0.5, -math.inf, 0.8) is None
    assert A.evaluable(0.5501) and not A.evaluable(0.55)
    rng = np.random.default_rng(1)
    br, ba = 0.52 + 0.01 * rng.normal(size=200), 0.52 + 0.01 * rng.normal(size=200)
    j = A.judge(A.four(0.53, 0.52, br, ba))
    assert j["status"] == "not_evaluable" and j["note"] == A.NOT_EVALUABLE


# ============================================================================= 2
def test_02_nonpositive_denominators():
    rng = np.random.default_rng(0)
    br = 0.8 + 0.02 * rng.normal(size=1000)
    ba = 0.6 + 0.02 * rng.normal(size=1000)
    r = A.rho_interval(br, ba)
    assert r["n_denominator_le_0"] == 0 and r["finite"]
    br2 = br.copy()
    br2[:10] = 0.5                                             # 1% of reps: lower end stays finite (2.5% quantile)
    r2 = A.rho_interval(br2, ba)
    assert r2["n_denominator_le_0"] == 10 and r2["finite"]
    br3 = br.copy()
    br3[:30] = 0.45                                            # 3% -> both ends infinite
    r3 = A.rho_interval(br3, ba)
    assert r3["n_denominator_le_0"] == 30 and r3["ci"][0] == -math.inf and r3["ci"][1] == math.inf and not r3["finite"]
    # interpolation touching an infinity gives that infinity (not nan); finite arrays follow numpy.quantile
    x = np.array([-np.inf, 0.0, 1.0, 2.0])
    assert A.quantile_inf(x, 0.2) == -math.inf
    assert A.quantile_inf(np.array([0.0, 1.0, 2.0, np.inf]), 0.9) == math.inf
    assert A.quantile_inf(np.arange(10.0), 0.025) == float(np.quantile(np.arange(10.0), 0.025))
    q = A.four(0.8, 0.6, br3, ba)
    assert A.judge(q)["status"] == "not_evaluable"            # > 2.5% of reps with BA_R <= 0.5: BA_R lower end <= 0.5
    q["BA_R_ci"] = [0.56, 0.9]                                 # the branch itself: evaluable, an infinite end -> no rho
    assert A.judge(q)["status"] == "no_rho_interpretation" and A.judge(q)["note"] == A.NO_RHO and A.judge(q)["category"] is None


# ============================================================================= 3
def test_03_common_bootstrap_sample_and_parallel_independence():
    X, st, sx, keys = _data()
    X2 = X + np.random.default_rng(5).normal(size=X.shape)
    i1 = A.bootstrap_indices(keys, list(sx), 30, A.SEED_BOOT)
    i2 = A.bootstrap_indices(keys, list(sx), 30, A.SEED_BOOT)
    assert A.index_sha256(i1) == A.index_sha256(i2) and np.array_equal(i1, i2)
    assert A.index_sha256(A.bootstrap_indices(keys, list(sx), 30, 1)) != A.index_sha256(i1)
    # annex 5: one rng, strata (study, F before M), IDs ascending, integers(0, n_s, n_s) per stratum in order
    rng = np.random.default_rng(A.SEED_BOOT)
    strata = A.strata_order(keys, list(sx))
    assert [(keys[s[0]][0], sx[s[0]]) for s in strata] == sorted({(k[0], x) for k, x in zip(keys, sx)})
    first = np.concatenate([np.asarray(s)[rng.integers(0, len(s), size=len(s))] for s in strata])
    assert np.array_equal(first, i1[0])
    for b in range(30):                                        # stratum sizes preserved
        assert sorted(zip(st[i1[b]], sx[i1[b]])) == sorted(zip(st, sx)) or \
            {(a, c): list(zip(st[i1[b]], sx[i1[b]])).count((a, c)) for a, c in set(zip(st, sx))} == \
            {(a, c): list(zip(st, sx)).count((a, c)) for a, c in set(zip(st, sx))}
    tasks = [{"name": "GEO|R", "kind": "sex", "X": X}, {"name": "EMB|A", "kind": "sex", "X": X2},
             {"name": "AUC", "kind": "auc_all", "X": X[:, 0]}]
    B1 = A.run_tasks(tasks, i1, st, sx, {}, 1)
    B3 = A.run_tasks(tasks, i1, st, sx, {}, 3, chunk=4)
    assert np.array_equal(B1, B3)                              # bitwise, independent of the process count
    for b in (0, 7, 29):                                       # every family uses the same sample of the rep
        assert B1[b, 0] == A.sex_ba(X[i1[b]], st[i1[b]], sx[i1[b]])
        assert B1[b, 1] == A.sex_ba(X2[i1[b]], st[i1[b]], sx[i1[b]])
    sub = np.arange(len(st)) % 5 != 0                          # subset task (DENSE): the rep's sample, restricted
    Bs = A.run_tasks([{"name": "D", "kind": "sex", "X": X, "subset": "d"}], i1, st, sx, {"d": sub}, 1)
    j = i1[3][sub[i1[3]]]
    assert Bs[3, 0] == A.sex_ba(X[j], st[j], sx[j])


# ============================================================================= 4
def test_04_emb_mean_of_bas_before_rho():
    pts_R, pts_A = [0.8, 0.6], [0.7, 0.55]
    boots_R = [np.array([0.8, 0.9, 0.7]), np.array([0.6, 0.52, 0.7])]
    boots_A = [np.array([0.7, 0.6, 0.6]), np.array([0.55, 0.6, 0.5])]
    q = A.mean_four(pts_R, pts_A, boots_R, boots_A)
    assert q["BA_R"] == pytest.approx(0.7) and q["BA_A"] == pytest.approx(0.625)
    assert q["rho"] == pytest.approx((0.625 - 0.5) / (0.7 - 0.5))
    assert q["rho"] != pytest.approx(np.mean([A.rho(a, r) for a, r in zip(pts_A, pts_R)]))
    per_rep = (np.mean(boots_A, 0) - 0.5) / (np.mean(boots_R, 0) - 0.5)
    assert q["rho_ci"] == pytest.approx([float(np.quantile(per_rep, 0.025)), float(np.quantile(per_rep, 0.975))])


# ============================================================================= 5
def test_05_leave_one_study_out(monkeypatch):
    X, st, sx, _ = _data(n_studies=4, per=6)
    rec = A.loso_38((X, X), ([X, X], [X, X]), st, sx, sorted(set(st)), {"GEO": 1.0, "EMB": 1.0})
    assert set(rec["per_study_removed"]) == set(st)
    assert all(v["rho_GEO"] == pytest.approx(1.0) for v in rec["per_study_removed"].values())
    assert rec["caveat"] == {"GEO": None, "EMB": None}
    assert all(v["sign"] == "0" for v in rec["per_study_BA_change"]["EMB"].values())
    # band crossing: one removal moves rho_EMB from "between" to <= 1/3 -> caveat (GEO unchanged -> none)
    vals = {"ds00": 0.5, "ds01": 0.3, "ds02": 0.5, "ds03": 0.6}

    def fake(geoRA, embRA, studies, sex, mask=None):
        gone = sorted(set(studies) - set(studies[mask]))[0]
        return {"GEO": 0.9, "EMB": vals[gone]}
    monkeypatch.setattr(A, "rho_pair", fake)
    rec2 = A.loso_38((X, X), ([X], [X]), st, sx, sorted(set(st)), {"GEO": 0.95, "EMB": 0.5})
    assert rec2["crosses_band"] == {"GEO": False, "EMB": True}
    assert rec2["caveat"] == {"GEO": None, "EMB": A.CAVEAT_LOSO}
    assert rec2["rho_range"]["EMB"] == [0.3, 0.6]
    assert A.band(None) == "undefined" and A.band(1 / 3) == "le_1/3" and A.band(2 / 3) == "ge_2/3"


# ============================================================================= 6
def test_06_degradation_flag():
    f = A.flag_37([0.9] * 13, [0.75] * 13, "PARTIAL")
    assert f["drop_gt_0.10"] and f["caveat"] == A.CAVEAT_FLAG
    assert A.flag_37([0.9] * 13, [0.75] * 13, "REMOVED")["caveat"] == A.CAVEAT_FLAG
    assert A.flag_37([0.9] * 13, [0.75] * 13, "RETAINED")["caveat"] is None
    assert A.flag_37([0.9] * 13, [0.85] * 13, "PARTIAL")["caveat"] is None
    assert A.flag_37([0.5] * 13, [0.4] * 13, "PARTIAL")["drop_gt_0.10"] is False      # exactly 0.10: not "over"
    assert A.flag_37([0.8, 0.6], [0.5, 0.6], "PARTIAL")["U2_m1_EMB_mean_R"] == pytest.approx(0.7)


# ============================================================================= 7
def test_07_time_selection_sensitivity():
    X, st, sx, _ = _data()
    Y = X + np.random.default_rng(3).normal(size=X.shape) * 0.5
    r0 = A.sel_39(np.zeros(len(st), bool), (X, Y), ([X], [Y]), st, sx)
    assert r0 == {"n_differ": 0}
    m = np.zeros(len(st), bool)
    m[[0, 17, 40]] = True
    r1 = A.sel_39(m, (X, Y), ([X], [Y]), st, sx)
    exp = A.rho_pair((X, Y), ([X], [Y]), st, sx, ~m)
    assert r1["n_differ"] == 3 and r1["rho_GEO_without"] == exp["GEO"] and r1["rho_EMB_without"] == exp["EMB"]


# ============================================================================= 8
def test_08_match_check(tmp_path):
    m = A.match_check({"D2": (0.771245, 0.771245), "x": (0.5, 0.5 + 1e-12), "y": (0.5, 0.5 + 2e-12)})
    assert m["D2"]["ok"] and m["x"]["ok"] and not m["y"]["ok"]
    cfg = W.world(tmp_path / "w", perturb_record=1e-9, n_boot=5, processes=1)
    assert A.analyze(cfg) == 3
    stop = json.loads((tmp_path / "w" / "results" / "analysis_stopped.json").read_text())
    assert stop["rule"].startswith("3.10") and not stop["check_3_10"]["D2"]["ok"]
    assert not (tmp_path / "w" / "results" / "ext2_results_v1.json").exists()
    assert "main" not in stop and "secondary" not in stop


# ============================================================================= 9
def test_09_stop_rules(tmp_path):
    keys = [f"dsS{s:02d}__{s:02d}{i:03d}" for s in range(9) for i in range(12)]
    cfg = W.world(tmp_path / "a", E={"E1": keys[:11], "E3": keys[11:22], "E5": keys[22:33]}, n_boot=5, processes=1)
    assert A.analyze(cfg) == 3
    stop = json.loads((tmp_path / "a" / "results" / "analysis_stopped.json").read_text())
    assert stop["rule"].startswith("E1-E5") and stop["eligibility"]["n_ineligible"] == 33
    assert "main" not in stop and "check_3_10" not in stop
    el = A.eligibility([A.key_of(k) for k in keys], {"E1": keys[:16], "E3": keys[10:20], "E4": []},
                       {"E2": keys[20:32], "E5": []})
    assert el["n_ineligible"] == 32 and not el["stop"]                       # union, 32 < 33
    # < 8 retained studies: 2 studies lose a woman (F 5 -> 4 with n_f = 5)
    keys2 = [f"dsS{s:02d}__{s:02d}{i:03d}" for s in range(9) for i in range(10)]
    cfg2 = W.world(tmp_path / "b", n_f=5, n_m=5, E={"E5": [keys2[0], keys2[10]]}, n_boot=5, processes=1)
    assert A.analyze(cfg2) == 3
    stop2 = json.loads((tmp_path / "b" / "results" / "analysis_stopped.json").read_text())
    assert stop2["rule"] == "retained studies < 8" and stop2["n_retained"] == 7
    assert "check_3_10" not in stop2 and "main" not in stop2


# ============================================================================= 10
def test_10_s5_without_residualisation_equals_u5():
    X, st, sx, _ = _data(d=20, sig=0.6)
    assert A.sex_ba_resid(X, None, st, sx) == s3.u5_run(X, st, sx, [])["balanced_accuracy_pooled"]
    Z = np.random.default_rng(2).normal(size=(len(st), 3))
    v = A.sex_ba_resid(X, Z, st, sx)
    assert 0.0 <= v <= 1.0
    # the only sex-carrying column, given as Z, is regressed out: the signal is gone
    Xs, st2, sx2, _ = _data(d=6, sig=0.0, seed=4)
    r2 = np.random.default_rng(9)
    Zs = np.where(sx2 == "F", 3.0, -3.0)[:, None] + 0.3 * r2.normal(size=(len(sx2), 1))
    Xs[:, 0] = Zs[:, 0] + r2.normal(size=len(sx2))           # column = Z + noise independent of sex
    assert A.sex_ba_resid(Xs, None, st2, sx2) > 0.85
    assert A.sex_ba_resid(Xs, Zs, st2, sx2) < 0.7


# ============================================================================= 11
def test_11_ridge_alpha_selection_and_ties():
    assert A.RIDGE_ALPHAS == (0.01, 0.1, 1.0, 10.0, 100.0, 1000.0, 10000.0)
    rng = np.random.default_rng(0)
    st = np.array([f"s{i % 5}" for i in range(100)], dtype=object)
    X = rng.normal(size=(100, 5))
    a, mse = A.ridge_choose_alpha(X, X @ np.array([1.0, 2, 0, 0, -1]), st)
    assert a == 0.01 and mse[0.01] == min(mse.values())               # noiseless linear: weakest penalty
    a2, mse2 = A.ridge_choose_alpha(np.zeros((100, 5)), rng.normal(size=100), st)
    assert len(set(round(v, 12) for v in mse2.values())) == 1 and a2 == 10000.0   # all tied -> the largest
    r = A.ridge_loso(X, X @ np.array([1.0, 2, 0, 0, -1]), st)
    assert r["pearson_all"] > 0.99 and set(r["alpha_by_held_out_study"]) == set(st)
    assert r["pearson_study_weighted"] > 0.99


# ============================================================================= 12
def test_12_auc_and_one_dimensional_property():
    assert A.auc_f_gt_m([3, 4, 1, 2], ["F", "F", "M", "M"]) == 1.0
    assert A.auc_f_gt_m([1, 1], ["F", "M"]) == 0.5
    rng = np.random.default_rng(0)
    x = rng.integers(0, 5, size=40).astype(float)
    sx = np.array(["F", "M"] * 20, dtype=object)
    f, m = x[sx == "F"], x[sx == "M"]
    brute = np.mean([(a > b) + 0.5 * (a == b) for a in f for b in m])
    assert A.auc_f_gt_m(x, sx) == pytest.approx(brute)
    st = np.array(["a"] * 10 + ["b"] * 30, dtype=object)
    w = (10 * A.auc_f_gt_m(x[:10], sx[:10]) + 30 * A.auc_f_gt_m(x[10:], sx[10:])) / 40
    assert A.auc_study_weighted(x, sx, st) == pytest.approx(w)
    assert A.auc_f_gt_m([1.0], ["F"]) is None
    # 1-D cosine: two centroids with the same sign -> everyone gets the first class ("F")
    pred = s3.nearest_centroid(np.array([[0.5], [0.2]]), ["F", "M"], np.array([[1.0], [-2.0], [0.3]]))
    assert list(pred) == ["F", "F", "F"]
    note = A.amendment_property_note((REPO / "artifacts" / "ext2_analysis_plan_v3_amendment1.md").read_text())
    assert note and note in (REPO / "artifacts" / "ext2_analysis_plan_v3_amendment1.md").read_text()


# ============================================================================= 13
def _brute_dense(mean_img, sd_img, brain, n):
    out = []
    for img in (mean_img, sd_img):
        a = np.zeros(n ** 3)
        for c in range(n ** 3):
            i, j, k = c // (n * n), (c // n) % n, c % n
            sel = [np.where(np.minimum((np.arange(d) * n) // d, n - 1) == t)[0] for d, t in zip(img.shape, (i, j, k))]
            block = np.ix_(*sel)
            b = brain[block]
            a[c] = img[block][b].mean() if b.any() else 0.0
        out.append(a)
    occ = np.zeros(n ** 3)
    for c in range(n ** 3):
        i, j, k = c // (n * n), (c // n) % n, c % n
        sel = [np.where(np.minimum((np.arange(d) * n) // d, n - 1) == t)[0] for d, t in zip(brain.shape, (i, j, k))]
        occ[c] = brain[np.ix_(*sel)].mean()
    return np.concatenate([out[0], out[1], occ])


def test_13_dense_from_synthetic_shard(tmp_path):
    import io
    import tarfile
    shape = (25, 27, 23)                                      # not divisible by n: uneven cells
    p = tmp_path / "s" / "dsX__01.tar"
    lab = W.write_shard(p, "dsX__01", shape=shape, frames=(20,), seed=3, size=0.5)[0]
    run_key = f"dsX__01__{lab}"
    with tarfile.open(p) as t:
        ld = lambda n: np.load(io.BytesIO(t.extractfile(n).read()))  # noqa: E731
        idx, mu, sd = ld("dsX__01.bold_idx.npy"), ld(f"{run_key}.mean.npy"), ld(f"{run_key}.std.npy")
    brain = np.zeros(np.prod(shape), bool)
    brain[idx] = True
    mimg, simg = np.zeros(np.prod(shape), np.float32), np.zeros(np.prod(shape), np.float32)
    mimg[idx], simg[idx] = mu.astype(np.float32), sd.astype(np.float32)
    v = FE.dense_subject(p, "dsX__01", run_key, ns=(3, 6))
    for n in (3, 6):
        exp = _brute_dense(mimg.reshape(shape), simg.reshape(shape), brain.reshape(shape), n)
        assert v[n].shape == (3 * n ** 3,) and v[n].dtype == np.float32
        assert np.allclose(v[n], exp, rtol=1e-5, atol=1e-4)
    assert np.any(v[6][2 * 216:] == 0) and np.any(v[6][:216] == 0)   # cells outside the brain: (a) = 0, (b) = 0
    # order i*n^2 + j*n + k: the cell (0, 0, 1) is index 1
    assert v[6][2 * 216 + 1] == pytest.approx(_brute_dense(mimg.reshape(shape), simg.reshape(shape),
                                                           brain.reshape(shape), 6)[2 * 216 + 1])
    # a missing std member -> NaN row, listed, no stop
    q = tmp_path / "s" / "dsX__02.tar"
    lab2 = W.write_shard(q, "dsX__02", shape=shape, frames=(20,), seed=4, size=0.5, omit=("std",))[0]
    runs = [{"study": "dsX", "subject": "sub-01", "shard": "dsX__01", "run_key": run_key},
            {"study": "dsX", "subject": "sub-02", "shard": "dsX__02", "run_key": f"dsX__02__{lab2}"}]
    order, dense, miss = FE.dense_features(runs, tmp_path / "s", ns=(3,))
    assert order == [("dsX", "sub-01"), ("dsX", "sub-02")]
    assert np.isnan(dense[3][1]).all() and np.isfinite(dense[3][0]).all()
    assert [m["shard"] for m in miss] == ["dsX__02"] and miss[0]["missing_member"].endswith(".std.npy")


# ============================================================================= 14
def test_14_scale_from_synthetic_matrices(tmp_path):
    rng = np.random.default_rng(0)
    Q, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    M = np.eye(4)
    M[:3, :3] = Q @ np.diag([1.25, 0.9, 1.1])
    M[:3, 3] = [1.0, -2.0, 3.0]
    s1, s3_ = FE.scale_from_matrix(M)
    assert s1 == pytest.approx(-math.log(abs(np.linalg.det(M[:3, :3]))))
    assert s3_ == pytest.approx(sorted(np.log(1 / np.array([1.25, 0.9, 1.1])), reverse=True))
    assert s3_ == sorted(s3_, reverse=True) and sum(s3_) == pytest.approx(s1)
    geo = {"det_T1_to_template": float(1.0 / np.linalg.det(M[:3, :3])),       # as the build QC writes it
           "singular_values_T1_to_template": sorted((float(x) for x in np.linalg.svd(np.linalg.inv(M[:3, :3]),
                                                                                       compute_uv=False)), reverse=True)}
    assert FE.scale_check(s1, s3_, geo)["ok"]
    bad = dict(geo, det_T1_to_template=geo["det_T1_to_template"] * (1 + 1e-6))
    assert not FE.scale_check(s1, s3_, bad)["ok"]
    for k, mat in (("dsA__1", M), ("dsA__2", np.diag([0.8, 0.8, 0.8, 1.0]))):
        (tmp_path / "t" / k).mkdir(parents=True)
        np.savetxt(tmp_path / "t" / k / "mni_to_t1_ras.txt", mat)
        (tmp_path / "q").mkdir(exist_ok=True)
        g = {"det_T1_to_template": float(1.0 / np.linalg.det(mat[:3, :3])),
             "singular_values_T1_to_template": sorted((float(x) for x in np.linalg.svd(np.linalg.inv(mat[:3, :3]),
                                                                                         compute_uv=False)), reverse=True)}
        (tmp_path / "q" / f"{k}.json").write_text(json.dumps({"geometry": g}))
    arr, checks = FE.scale_features(["dsA__1", "dsA__2"], tmp_path / "t", tmp_path / "q")
    assert arr.shape == (2, 4) and all(c["ok"] for c in checks.values())
    assert arr[1, 0] == pytest.approx(-3 * math.log(0.8)) and np.allclose(arr[1, 1:], -math.log(0.8))


# ============================================================================= 15
def test_15_ext1_folds_on_a_subset():
    rows = [{"study": f"s{s}", "subject": f"sub-{s}{i:02d}", "sex": "F" if i % 2 else "M"} for s in range(8) for i in range(14)]
    outer = e4.outer_folds(rows)
    sub = [r for i, r in enumerate(rows) if i % 7 != 3]                        # the paired cohort: some removed
    assert {(r["study"], r["subject"]): outer[(r["study"], r["subject"])] for r in sub} == \
        {k: v for k, v in outer.items() if k in {(r["study"], r["subject"]) for r in sub}}
    assert e4.outer_folds(sub) != {k: outer[k] for k in e4.outer_folds(sub)}  # recomputing would differ
    inner_full = e4.inner_folds(rows, outer, 2)
    keys = [(r["study"], r["subject"]) for r in sub]
    X = np.random.default_rng(0).normal(size=(len(keys), 6))
    X[:, 0] += np.array([int(k[0][1:]) for k in keys])
    seen = {}

    def inner_fn(o, f):
        d = e4.inner_folds(rows, outer, f)
        seen[f] = d
        return d
    r = e4.probe_ba(X, keys, [k[0] for k in keys], outer, inner_fn=inner_fn)
    assert seen[2] == inner_full
    assert all(row[2] == outer[(row[0], row[1])] for row in r["oof"])
    assert r["n"] == len(keys)


# ============================================================================= 16
def test_16_ds007857_splits_and_not_evaluable(tmp_path):
    from sklearn.model_selection import StratifiedKFold
    sx = np.array(["F"] * 33 + ["M"] * 31, dtype=object)
    sp = A.ds_splits(sx)
    assert len(sp) == 20
    for r in (0, 7, 19):
        exp = [te.tolist() for _, te in StratifiedKFold(5, shuffle=True, random_state=20261208 + r).split(np.zeros(64), sx)]
        assert sp[r] == exp
    assert sp[0] != sp[1]
    assert A.ds_evaluable(["F"] * 30 + ["M"] * 30) and not A.ds_evaluable(["F"] * 29 + ["M"] * 40)
    rng = np.random.default_rng(0)
    X = rng.normal(size=(64, 5))
    X[:, 0] += np.where(sx == "F", 1.5, -1.5)
    a2 = A.ds_analysis2(X, sx)
    assert len(a2) == 20 and np.mean(a2) > 0.8 and a2 == A.ds_analysis2(X, sx)
    Xtr, sttr, sxtr = _data(n_studies=4, per=10, d=5, sig=1.5)[:3]
    pred = A.ds_analysis1(Xtr, sttr, sxtr, X, None)
    assert set(pred) <= {"F", "M"} and len(pred) == 64
    b1, b2 = A.ds_bootstrap([f"sub-{i:02d}" for i in range(64)], list(sx), 5), \
        A.ds_bootstrap([f"sub-{i:02d}" for i in range(64)], list(sx), 5)
    assert np.array_equal(b1, b2)
    # analyze_ds007857: fewer than 30 per sex -> "評価できない", before any feature is read
    (tmp_path / "p").mkdir()
    with open(tmp_path / "p" / "participants.tsv", "w") as fh:
        fh.write("participant_id\tsex\n" + "".join(f"sub-{i:02d}\t{'F' if i < 20 else 'M'}\n" for i in range(45)))
    (tmp_path / "p" / "elig.txt").write_text("".join(f"ds007857__{i:02d}\n" for i in range(45)))
    (tmp_path / "labels.csv").write_text("study,subject,sex,n_rest_plain,t1_builder_choice,eligible\n")
    cfg = {"results_dir": str(tmp_path / "r"), "participants_tsv": str(tmp_path / "p" / "participants.tsv"),
           "participants_json": None, "labels_csv": str(tmp_path / "labels.csv"), "ds_eligible": str(tmp_path / "p" / "elig.txt")}
    assert A.analyze_ds007857(cfg) == 3
    st = json.loads((tmp_path / "r" / "ds007857_stopped.json").read_text())
    assert st["result"] == "評価できない" and st["counts"] == {"F": 20, "M": 25, "n": 45}


# ============================================================================= 17 / 18
@pytest.fixture(scope="module")
def known(tmp_path_factory):
    root = tmp_path_factory.mktemp("known")
    out = {}
    for name, geo, emb in (("removed", (2.0, 0.0), (2.0, 0.0)), ("kept", (2.0, 2.0), (2.0, 2.0))):
        cfg = W.world(root / name, geo_sig=geo, emb_sig=emb, n_boot=30, processes=PROCS, seed=7)
        assert A.analyze(cfg) == 0
        out[name] = (cfg, json.loads((root / name / "results" / "ext2_results_v1.json").read_text()))
    return out


def test_17_known_answer_datasets(known):
    _, r0 = known["removed"]
    _, r1 = known["kept"]
    assert r0["main"]["GEO"]["BA_R"] > 0.8 and abs(r0["main"]["GEO"]["rho"]) < 0.3
    assert abs(r0["main"]["EMB"]["rho"]) < 0.3 and r0["main"]["GEO"]["status"] == "REMOVED"
    assert abs(r1["main"]["GEO"]["rho"] - 1) < 0.2 and r1["main"]["GEO"]["status"] == "RETAINED"
    assert abs(r1["main"]["EMB"]["rho"] - 1) < 0.2
    assert r0["main"]["interpretation_row"]["key"] == "REMOVED|REMOVED"
    assert r1["main"]["interpretation_row"]["key"] == "GEO_PARTIAL_OR_RETAINED"
    rows = A.table_rows((REPO / "artifacts" / "ext2_analysis_plan_v3.md").read_text())
    assert r1["main"]["interpretation_row"]["text"] == rows["GEO_PARTIAL_OR_RETAINED"]
    assert r1["main"]["interpretation_row"]["text"] in (REPO / "artifacts" / "ext2_analysis_plan_v3.md").read_text()
    md = Path(known["kept"][0]["results_dir"], "ext2_results_summary_v1.md").read_text()
    assert rows["GEO_PARTIAL_OR_RETAINED"] in md and "sub-" not in md        # no per-subject line in the summary
    assert r1["run"]["bootstrap_sha256"] == A.index_sha256(np.load(Path(known["kept"][0]["results_dir"], "bootstrap_indices.npy")))


def test_18_rerun_refused(known):
    cfg, _ = known["kept"]
    p = Path(cfg["results_dir"], "ext2_results_v1.json")
    before = hashlib.sha256(p.read_bytes()).hexdigest()
    assert A.analyze(cfg) == 4
    assert hashlib.sha256(p.read_bytes()).hexdigest() == before
    cfg2 = dict(cfg, results_dir=str(Path(cfg["results_dir"]).parent / "results_stopped"))
    Path(cfg2["results_dir"]).mkdir()
    Path(cfg2["results_dir"], "analysis_stopped.json").write_text("{}")
    assert A.analyze(cfg2) == 4 and not Path(cfg2["results_dir"], "ext2_results_v1.json").exists()
    d = Path(cfg["results_dir"]).parent / "ds"
    d.mkdir()
    (d / "ext2_ds007857_results_v1.json").write_text("{}")
    assert A.analyze_ds007857({"results_dir": str(d)}) == 4
    prod = dict(cfg, results_dir=A.PROD_ROOT + "/analysis_would_be_here", n_boot=30)
    assert A.analyze(prod) == 2 and not Path(prod["results_dir"]).exists()


# ============================================================================= 19
def _functions_using(tree, names):
    out = set()
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        for node in ast.walk(fn):
            if isinstance(node, ast.Name) and node.id in names:
                out.add(fn.name)
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value in names:
                out.add(fn.name)
    return out


def test_19_only_the_entries_read_labels():
    src = (REPO / "scripts" / "ext2_analysis_v1.py").read_text()
    tree = ast.parse(src)
    assert _functions_using(tree, {"_labels_ext1"}) == {"analyze", "analyze_ds007857"}
    assert _functions_using(tree, {"_ds_labels"}) == {"analyze_ds007857"}
    assert _functions_using(tree, {"labels_csv"}) == {"_labels_ext1", "analyze", "analyze_ds007857"}
    assert _functions_using(tree, {"participants_tsv", "participants_json"}) == {"_ds_labels", "analyze_ds007857"}
    # the label readers are only called with those cfg values, and only one place opens a csv with a "sex" column
    for f in ("ext2_features_v1.py",):
        t = (REPO / "scripts" / f).read_text()
        assert "labels" not in t and "participants" not in t and "cohort_subjects" not in t and '"sex"' not in t
    ch = REPO / "scripts" / "ext2_chain_v1.py"
    if ch.exists():
        t = ast.parse(ch.read_text())
        assert _functions_using(t, {"labels_csv"}) <= {"default_cfg", "analysis_config"}
        assert "ext1_cohort_subjects_v1.csv" not in "".join(
            ast.get_source_segment(ch.read_text(), n) or "" for n in ast.walk(t)
            if isinstance(n, ast.FunctionDef) and n.name not in ("default_cfg",))
