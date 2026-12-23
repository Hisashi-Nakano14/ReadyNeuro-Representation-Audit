"""EXT2 smoke v1 (K4): the orchestrator and the checks on synthetic outputs (CPU, no GPU, no real data, no label).

The stages are replaced by writers of synthetic outputs in the chains' formats (Smoke.run_scoped is patched); the
real orchestrator (skip rules, B not run without the fetch) and the real judge write SMOKE_STATUS.json and
SMOKE_COMPLETE.json. The ext1 selection rows of the 9 canary subjects (label-free) are the selection template.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path.insert(0, str(REPO / "scripts"))
import b31_posthoc_q5_v1 as q5  # noqa: E402
import ext2_chain_v1 as C  # noqa: E402
import ext2_ds007857_chain_v1 as DS  # noqa: E402
import ext2_smoke_v1 as S  # noqa: E402

CANARY = [k for k in (REPO / "artifacts" / "ext2_pilot_subjects_v1.txt").read_text().split() if k]
B_KEYS = ["ds007857__mindo356", "ds007857__mindm428"]


# ----------------------------------------------------------------------------- synthetic world
def read_rows(p):
    return list(csv.DictReader(open(p)))


def ext1_rows(keys):
    sel = REPO / "artifacts" / "ext1_results" / "selection"
    runs = [r for r in read_rows(sel / "final_runs.csv") if r["shard"] in keys]
    c18 = [c for c in read_rows(sel / "final_clips_k18.csv") if c["shard"] in keys]
    c16 = [c for c in read_rows(sel / "final_clips_k16.csv") if c["shard"] in keys]
    return runs, c18, c16


def write_sel(d: Path, runs, c18, c16):
    d.mkdir(parents=True, exist_ok=True)
    q5.write_csv(d / "final_runs.csv", runs, q5.RUN_COLUMNS)
    q5.write_csv(d / "final_clips_k18.csv", c18, q5.CLIP_COLUMNS)
    q5.write_csv(d / "final_clips_k16.csv", c16, q5.CLIP_COLUMNS)


def ds_rows(keys):
    """Two ext1 rows relabelled as the ds subjects (rest_plain), for the B selection."""
    runs, c18, c16 = ext1_rows(CANARY[:2])
    m = dict(zip(CANARY[:2], keys))
    out = []
    for rows in (runs, c18, c16):
        new = []
        for r in rows:
            r = dict(r)
            k = m[r["shard"]]
            r.update({"study": "ds007857", "subject": "sub-" + k.split("__")[1], "shard": k,
                      "run_key": f"{k}__func_rest_0"})
            new.append(r)
        out.append(new)
    return out


def write_emb(d: Path, plan, bad=False):
    runs, k18, k16 = plan
    (d / "clips").mkdir(parents=True, exist_ok=True)
    for r in runs:
        sh = r["shard"]
        blocks = sorted({int(c["block_index"]) for c in k18[sh]} | {int(c["block_index"]) for c in k16[sh]})
        m = np.ones((len(blocks), 1024), np.float32)
        if bad:
            m[0, 0] = np.nan
        np.savez(d / "clips" / f"{sh}.npz", block_index=np.asarray(blocks), mean1024=m, temporal4096=np.tile(m, (1, 4)),
                 meansd2048=np.tile(m, (1, 2)))
        (d / "clips" / f"{sh}.qc.json").write_text(json.dumps({"clips": [{"n_nan": 0, "n_inf": 0, "pooled_finite": True}]}))
    (d / "extraction_run.json").write_text("{}")


def write_features(fd: Path, order, scale, d2=None, with_r_d2=False, r_keys=None):
    A, R = fd / "A", fd / "R"
    for d in (A, R):
        d.mkdir(parents=True, exist_ok=True)
    n = len(order)
    with open(A / "subject_order.csv", "w", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerows([("study", "subject"), *[(k.split("__")[0], "sub-" + k.split("__")[1]) for k in order]])
    d2 = d2 if d2 is not None else {k: np.arange(n * 3, dtype=float).reshape(n, 3) + i for i, k in enumerate(S.D2_Q1)}
    for k, v in d2.items():
        np.save(A / f"{k}.npy", v)
    np.save(A / "GEO.npy", np.ones((n, 7)))
    np.save(A / "scale.npy", scale)
    for nn in S.DENSE_N:
        np.save(A / f"dense_n{nn}.npy", np.ones((n, 3 * nn ** 3), np.float32))
        np.save(R / f"dense_n{nn}.npy", np.ones((len(r_keys or order), 3 * nn ** 3), np.float32))
    for d in (A, R):
        (d / "dense_missing.json").write_text(json.dumps({"missing": [], "detail": []}))
    (A / "scale_check.json").write_text(json.dumps({"n": n, "n_mismatch": 0, "max_abs_diff_SCALE1": 0.0, "max_abs_diff_SCALE3": 0.0}))
    (fd / "FEATURES_DONE.json").write_text("{}")
    if with_r_d2:
        r = fd / "R_D2"
        r.mkdir(parents=True, exist_ok=True)
        for k in S.D2_Q1:
            np.save(r / f"{k}.npy", np.ones((n, 3)))
        np.save(r / "GEO.npy", np.ones((n, 7)))
        (r / "R_D2_DONE.json").write_text("{}")
    return d2


class World:
    """Synthetic outputs for each stage; `faults` makes chosen stages fail or write bad outputs."""

    def __init__(self, tmp: Path, faults=()):
        self.tmp, self.faults = tmp, set(faults)
        self.root = tmp / "smoke_v1"
        sc = S.smoke_cfg(self.root, "rid-test")
        sc["use_scope"] = False
        ext1 = tmp / "ext1_sel"
        runs, c18, c16 = ext1_rows(CANARY)
        write_sel(ext1, runs, c18, c16)
        sc["A"]["ext1_sel"] = str(ext1)
        pf = tmp / "pilot_features"
        self.scale = np.column_stack([np.log(np.linspace(1.1, 1.5, 9)), np.zeros((9, 3))])
        pilot_d2 = write_features(pf.parent / "pilot_tmp", CANARY, self.scale)
        pf.mkdir(parents=True)
        for k, v in pilot_d2.items():
            np.save(pf / f"{k}.npy", v)
        (pf / "subject_order.csv").write_text((pf.parent / "pilot_tmp" / "A" / "subject_order.csv").read_text())
        geo = {"levels": {"affine": {k: {"det_T1_to_template": float(math.exp(self.scale[i, 0]))} for i, k in enumerate(CANARY)}}}
        (tmp / "geometry.json").write_text(json.dumps(geo))
        sc["refs"] = {"pilot_features_A": str(pf), "pilot_geometry": str(tmp / "geometry.json")}
        self.pilot_d2 = pilot_d2
        self.sc = sc
        p = S.paths(self.root)
        p["root"].mkdir(parents=True)
        C.write_json(p["config"], sc)

    def stage(self, name) -> int:
        a, b = self.sc["A"], self.sc["B"]
        A, B = Path(a["root"]), Path(b["root"])
        if name in self.faults and name != "B_prepare":
            return 1
        if name == "A_prepare":
            C.write_json(A / "smoke_A_prepare.json", {"all_identical": True, "n_files": 63, "files": {}})
        elif name == "A_build_check":
            C.write_json(A / "build_check.json", {"n_done": 9, "counts": {"E1": 0, "E3": 0, "E4": 0, "union": 0}, "problems": []})
            C.write_json(A / "smoke_A1_read.json", {"all_ok": True, "subjects": {k: {"ok": True} for k in CANARY}})
        elif name == "A_select":
            runs, c18, c16 = ext1_rows(CANARY)
            if "A_K16_differs" in self.faults:
                c16 = [dict(c, block_index=str(int(c["block_index"]) + 1)) if c["shard"] == CANARY[0] else c for c in c16]
            write_sel(Path(a["A_sel"]), runs, c18, c16)
            C.write_json(Path(a["A_sel"]) / "select_eligibility.json", {"counts": {"E1": 0, "E2": 0, "E5": 0, "union": 0}})
            C.write_json(Path(a["A_sel"]) / "select_compare.json", {"n_differ": 0, "detail": {}})
        elif name == "A_extract_A":
            for kind, ident in C.CANARY_MODELS:
                bit = not ("A_canary_mismatch" in self.faults and ident == "hcpya-mni/seed42")
                C.write_json(A / "canary" / f"{kind}_{ident.replace('/', '_')}.json",
                             {"all_bitwise": bit, "subjects": {k: {"bitwise": bit} for k in CANARY}})
            if "A_canary_mismatch" in self.faults:
                return 1
        elif name == "A_extract_R_hcpya":
            plan, _ = C.plan_for(a, "R_hcpya")
            for h in a["hcpya"]:
                write_emb(C.emb_dir(a, "R_hcpya", "ckpt", h), plan)
        elif name == "A_verify":
            C.write_json(A / "verify" / "embedding_verification.json",
                         {"all_ok": True, "canary": {f"c{i}": True for i in range(4)}, "models": {f"m{i}": {"ok": True} for i in range(6)}})
        elif name == "A_features":
            d2 = dict(self.pilot_d2)
            if "A_D2_off" in self.faults:
                d2["D2"] = d2["D2"] + 1e-10
            write_features(Path(a["features_dir"]), CANARY, self.scale, d2)
        elif name == "B_prepare":
            if "B_prepare" in self.faults:
                C.write_json(B / "smoke_B_not_run.json", {"reason": "fetch not verified"})
                return S.RC_FETCH_MISSING
            B.mkdir(parents=True, exist_ok=True)
            DS.keys_file(b).write_text("".join(k + "\n" for k in B_KEYS))
            C.write_json(B / "subjects_order.json", {"subjects": [{"key": k} for k in B_KEYS]})
        elif name == "B_build":
            nouse = "B_no_usable_runs" in self.faults
            for lv in DS.LEVEL_DIR:
                lr = DS.lroot(b, lv)
                for i, k in enumerate(B_KEYS):
                    (lr / "logs").mkdir(parents=True, exist_ok=True)
                    (lr / "logs" / f"{k}.log").write_text(
                        "WARNING ... fMRI coverage 31.0% < 60% ... REJECTING the run\nno usable runs\n" if nouse and i == 0 else "ok\n")
                    if nouse and i == 0:
                        continue
                    C.write_json(lr / "done" / f"{k}.json", {})
                    C.write_json(lr / "qc" / f"{k}.shard.json", {"ok": True, "n_patches": 100, "run_keys": [f"{k}__func_rest_0"]})
                    (lr / "transforms" / k).mkdir(parents=True, exist_ok=True)
                    for f in DS.TRANSFORM_FILES:
                        (lr / "transforms" / k / f).write_text("x")
                    q = {"geometry": {"det_T1_to_template": 3.0 if "B_det" in self.faults else 1.2, "volume_ratio_minus_1": 0.01}}
                    C.write_json(lr / "qc" / f"{k}.json", q)
                    C.write_json(lr / "build_records" / f"{k}.attempt1.json",
                                 {"status": "ok", "kernel_sha256": b["build"]["expected_kernel_sha256"]["new"]})
            C.write_json(B / "build_complete.json", {"levels": {lv: {"done": 2 - nouse, "failed_E1": int(nouse)} for lv in DS.LEVEL_DIR}})
            if nouse:
                return 2
        elif name == "B_build_check":
            C.write_json(B / "build_check.json", {"problems": []})
        elif name == "B_select":
            runs, c18, c16 = ds_rows(B_KEYS)
            for lv in ("R", "A"):
                write_sel(B / "select" / lv, runs, c18, c16)
            (B / "select" / "eligible_keys.txt").write_text("".join(k + "\n" for k in B_KEYS))
            C.write_json(B / "select" / "eligibility.json", {"n_subjects": 2, "n_eligible": 2, "ineligible_R": [], "ineligible_A": [],
                                                              "time_selection_n_differ": 0})
        elif name == "B_extract":
            for lv in ("R", "A"):
                plan = DS.plan_ds(b, lv)
                for kind, ident in DS.models(b):
                    write_emb(DS.emb_dir(b, lv, kind, ident), plan, bad="B_nan" in self.faults and lv == "A")
        elif name == "B_verify":
            C.write_json(B / "verify" / "embedding_verification.json", {"all_ok": "B_nan" not in self.faults, "models": {}})
            if "B_nan" in self.faults:
                return 1
        elif name == "B_features":
            write_features(B / "features", B_KEYS, np.zeros((2, 4)), with_r_d2=True)
        elif name == "judge":
            return S.run_stage_body("judge", self.sc)
        return 0

    def run(self, monkeypatch):
        def fake(smoke, stage, kind):
            smoke.mark(stage, started=S.now(), result="running")
            rc = self.stage(stage)
            return {"rc": 0, "inner": rc, "peak": "1", "oom": 0, "seconds": 0.0, "log": ""}
        monkeypatch.setattr(S.Smoke, "run_scoped", fake)
        rc = S.Smoke(self.sc).run()
        p = S.paths(self.root)
        return rc, json.loads(p["status"].read_text()), (json.loads(p["complete"].read_text()) if p["complete"].exists() else None)


def results(comp):
    return {k: v["result"] for k, v in comp["checks"].items()}


# ----------------------------------------------------------------------------- tests
def test_01_all_pass(tmp_path, monkeypatch):
    rc, st, comp = World(tmp_path).run(monkeypatch)
    assert rc == 0 and st["status"] == "complete"
    assert set(results(comp).values()) == {"pass"}, comp["checks"]
    assert comp["counts"] == {"pass": 11, "fail": 0, "not_evaluated": 0}
    assert comp["checks"]["A6"]["numbers"]["det_from_SCALE1_rel_diff_vs_pilot_max"] < 1e-12


def test_02_A_failure_does_not_stop_B(tmp_path, monkeypatch):
    rc, st, comp = World(tmp_path, faults={"A_canary_mismatch"}).run(monkeypatch)
    r = results(comp)
    assert st["stages"]["A_extract_A"]["result"] == "failed"
    assert st["stages"]["A_verify"]["result"] == "skipped"
    assert st["stages"]["A_features"]["result"] == "ok"            # needs only A_select
    assert r["A3"] == "fail" and r["A5"] == "not_evaluated" and r["A6"] == "pass"
    assert all(st["stages"][n]["result"] == "ok" for n in ("B_build", "B_select", "B_extract", "B_verify", "B_features"))
    assert all(r[k] == "pass" for k in ("B1", "B2", "B3", "B4", "B5"))
    bad = comp["checks"]["A3"]["numbers"]["ckpt_hcpya-mni_seed42.json"]
    assert bad == {"all_bitwise": False, "n_bitwise": 0, "n": 9}


def test_03_no_fetch_B_not_run(tmp_path, monkeypatch):
    rc, st, comp = World(tmp_path, faults={"B_prepare"}).run(monkeypatch)
    r = results(comp)
    assert all(st["stages"][n]["result"] == "not run" for n in ("B_prepare", "B_build", "B_features"))
    assert all(r[k] == "pass" for k in ("A1", "A2", "A3", "A4", "A5", "A6"))
    assert all(r[k] == "not_evaluated" for k in ("B1", "B2", "B3", "B4", "B5"))
    assert comp["B_not_run"]["reason"] == "fetch not verified"


def test_04_build_failure_from_the_data_is_marked(tmp_path, monkeypatch):
    rc, st, comp = World(tmp_path, faults={"B_no_usable_runs"}).run(monkeypatch)
    r = results(comp)
    assert st["stages"]["B_build"]["result"] == "failed"
    assert all(st["stages"][n]["result"] == "skipped" for n in ("B_build_check", "B_select", "B_extract", "B_verify", "B_features"))
    assert r["B1"] == "fail" and "subject's data" in comp["checks"]["B1"]["reason"]
    cov = comp["checks"]["B1"]["numbers"]["per_level_subject"][f"R:{B_KEYS[0]}"]["coverage"]
    assert cov == {"runs_rejected_for_coverage": 1, "no_usable_runs": 1}
    assert r["B3"] == r["B4"] == r["B5"] == "not_evaluated"
    assert r["B2"] == "fail"                                         # one of the 2 has no A QC record


@pytest.mark.parametrize("fault,check", [("A_K16_differs", "A2"), ("A_D2_off", "A6"), ("B_det", "B2"), ("B_nan", "B4")])
def test_05_single_check_fails(tmp_path, monkeypatch, fault, check):
    rc, st, comp = World(tmp_path, faults={fault}).run(monkeypatch)
    r = results(comp)
    assert r[check] == "fail", comp["checks"][check]
    others = {k: v for k, v in r.items() if k != check and not (fault == "B_nan" and k == "B5")}
    assert set(others.values()) == {"pass"}, others


def test_06_pick_two():
    subs = [{"key": f"k{i}", "bold_bytes": b} for i, b in enumerate([5, 1, 3, 3, 9])]
    two, rule = S.pick_two(subs)
    assert rule["positions_0based_ascending"] == [2, 3] and rule["n"] == 5
    assert [d["key"] for d in two] == ["k0", "k3"]                 # ascending k1 k2 k3 k0 k4 -> k3, k0; queue order: bytes desc
    two, rule = S.pick_two(subs[:4])                                # ascending k1 k2 k3 k0 -> k2, k3 (tie 3: key ascending)
    assert rule["ranks_1based_ascending"] == [2, 3] and [d["key"] for d in two] == ["k2", "k3"]


def test_07_output_roots_guard():
    ok, _ = S.outputs_safe(S.smoke_cfg(S.ROOT, "r"))
    assert ok
    ok, why = S.outputs_safe(S.smoke_cfg(S.EXT2 / "chain_v1" / "smoke", "r"))
    assert not ok and "production" in why
    sc = S.smoke_cfg(S.ROOT, "r")
    sc["B"]["build_roots"]["A"] = str(S.EXT2 / "ds007857" / "build_affine")
    assert not S.outputs_safe(sc)[0]


def test_08_configs_change_only_subjects_roots_models():
    sc = S.smoke_cfg(S.ROOT, "r")
    a0, b0 = C.default_cfg(), DS.default_cfg()
    da = {k for k in a0 if a0[k] != sc["A"][k]}
    db = {k for k in b0 if b0[k] != sc["B"][k]}
    assert da == {"root", "config_path", "build_root", "A_sel", "features_dir", "cohort_ids", "n_cohort", "cohort_sha256",
                  "ckpts", "random_seeds", "hcpya"}
    assert db == {"root", "config_path", "build_roots", "procs", "ckpts", "random_seeds", "hcpya"}
    assert sc["A"]["A_shards"] == a0["A_shards"] and sc["B"]["procs"] == 2
    assert C.models_A(sc["A"]) == list(C.CANARY_MODELS) and len(DS.models(sc["B"])) == 4


def test_09_no_flag_writes_nothing(tmp_path, capsys):
    root = tmp_path / "smoke_v1"
    assert S.main_launch([], root=root) == 0
    assert not root.exists()
    assert "nothing was written" in capsys.readouterr().out


def test_10_stage_refuses_outside_the_smoke(tmp_path, monkeypatch):
    p = tmp_path / "c.json"
    p.write_text(json.dumps({"run_id": "abc"}))
    monkeypatch.setenv("EXT2_CHAIN_RUN_ID", "other")
    with pytest.raises(SystemExit):
        S.main(["_stage", "judge", "--config", str(p)])


def _fake_production(tmp: Path, e3_key=None) -> Path:
    """A production build tree for the 9 canary subjects, in the production layout (synthetic values)."""
    prod = tmp / "build_affine_v1"
    aff = prod / "affine"
    for k in CANARY:
        det = 3.0 if k == e3_key else 1.2
        C.write_json(aff / "done" / f"{k}.json", {"key": k})
        C.write_json(aff / "qc" / f"{k}.json", {"geometry": {"det_T1_to_template": det, "volume_ratio_minus_1": 0.01},
                                               "flags": {"E3_det_out_of_range": k == e3_key, "E4_volume_mismatch": False}})
        t = aff / "transforms" / k
        t.mkdir(parents=True)
        M = np.diag([1 / det ** (1 / 3)] * 3 + [1.0])
        np.savetxt(t / "mni_to_t1_ras.txt", M)
        np.savetxt(t / "t1_to_mni.mat", np.linalg.inv(M))
        (t / "t1_to_mni.lta").write_text("type = 1\n")
        C.write_json(aff / "work" / k / "results" / "subjects.json", {"items": []})
        sd = aff / "shards" / "train" / C.AFFINE_SPACE
        sd.mkdir(parents=True, exist_ok=True)
        (sd / f"{k}.tar").write_bytes(b"")
        (sd / f"{k}.tar.done").write_text("")
    C.write_json(prod / "BUILD_STATUS.json", {"canary": {"state": "passed", "checked": "9/9"}})
    return prod


@pytest.mark.parametrize("e3", [None, CANARY[3]])
def test_11_A_prepare_and_build_check_real_bodies(tmp_path, monkeypatch, e3):
    prod = _fake_production(tmp_path, e3)
    sc = S.smoke_cfg(tmp_path / "smoke_v1", "rid")
    sc["production_build"] = str(prod)
    sc["A"]["A_shards"] = str(prod / "affine" / "shards" / "train" / C.AFFINE_SPACE)
    assert S.run_stage_body("A_prepare", sc) == 0
    prep = json.loads((Path(sc["A"]["root"]) / "smoke_A_prepare.json").read_text())
    assert prep["all_identical"] and prep["n_files"] == 9 * 6
    comp = json.loads((Path(sc["A"]["build_root"]) / "BUILD_COMPLETE.json").read_text())
    assert comp["qc_flags"]["E3_det_out_of_range"] == ([e3] if e3 else []) and comp["canary"]["state"] == "passed"
    assert json.loads((Path(sc["A"]["root"]) / "CHAIN_STATUS.json").read_text())["run_id"] == "rid"
    assert S.run_stage_body("A_build_check", sc) == 0                # the main chain's stage_build_check, unchanged
    bc = json.loads((Path(sc["A"]["root"]) / "build_check.json").read_text())
    assert bc["n_done"] == 9 and bc["problems"] == [] and bc["counts"]["E3"] == (1 if e3 else 0)
    rd = json.loads((Path(sc["A"]["root"]) / "smoke_A1_read.json").read_text())
    assert rd["all_ok"]
    assert not any(Path(r).resolve().is_relative_to(prod.resolve()) for r in S.output_roots(sc))
    # the production tree was only read
    assert sorted(p.name for p in (prod / "affine").iterdir()) == ["done", "qc", "shards", "transforms", "work"]


def test_12_B_prepare_real_body(tmp_path):
    raw = tmp_path / "raw"
    rows = []
    for i, (sub, b) in enumerate([("s1", 50), ("s2", 10), ("s3", 30), ("s4", 30), ("s5", 70)]):
        for role, size in (("t1w", 5), ("bold", b)):
            f = raw / sub / f"{role}.nii.gz"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(b"x" * size)
            rows.append({"study": "ds007857", "subject": f"sub-{sub}", "role": role, "key": f"{sub}/{role}", "bytes": size,
                         "etag": "", "etag_kind": "", "last_modified": "", "local_path": str(f)})
    man = tmp_path / "fetch_manifest_v2.csv"
    with open(man, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    sc = S.smoke_cfg(tmp_path / "smoke_v1", "rid")
    sc["B"]["fetch_verified"] = str(raw / "FETCH_VERIFIED.json")
    assert S.run_stage_body("B_prepare", sc) == S.RC_FETCH_MISSING
    assert (Path(sc["B"]["root"]) / "smoke_B_not_run.json").exists() and not DS.keys_file(sc["B"]).exists()
    C.write_json(raw / "FETCH_VERIFIED.json", {"verified": "t", "files": len(rows), "ok": len(rows), "bytes": 1, "subjects": 5,
                                               "manifest": str(man), "manifest_sha256": C.sha256_file(man)})
    assert S.run_stage_body("B_prepare", sc) == 0
    # ascending: s2(10) s3(30) s4(30) s1(50) s5(70); n=5 -> positions 2, 3 -> s4, s1; queue order: bytes descending
    assert DS.keys_file(sc["B"]).read_text().split() == ["ds007857__s1", "ds007857__s4"]
    assert json.loads(DS.status_path(sc["B"]).read_text())["run_id"] == "rid"
