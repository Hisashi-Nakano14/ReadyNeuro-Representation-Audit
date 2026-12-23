#!/usr/bin/env python
"""EXT2 smoke v1: the label-free stages of both chains, end to end, on a few real subjects (no analyze, no label).

Instruction: artifacts/CC_instruction_ext2_smoke_v1.md (K3). Criteria: artifacts/ext2_smoke_criteria_v1.md (tag
ext2-smoke-criteria-v1). Plan: artifacts/ext2_smoke_run_plan_v1.md.

Both chains' stage functions are imported and called unchanged (ext2_chain_v1 as C, ext2_ds007857_chain_v1 as D);
only the subjects and the output roots differ (their configurations are the chains' default_cfg() with those keys
changed). Everything is written under /data1/test/readyneuro/ext2/smoke_v1/; the production roots are only read.

  A  the main chain, canary 9 (artifacts/ext2_pilot_subjects_v1.txt), inputs read from the production build
     (build_affine_v1/): its per-subject QC, transforms and manifests are copied into a read-only view
     (smoke_v1/A/build_view/, with a BUILD_COMPLETE.json for these 9, the production build not being complete); the
     A shards are read where the production build wrote them.
     A_prepare -> A_build_check (C.stage_build_check + reading every transform) -> A_select (C.stage_select_A) ->
     A_extract_A (C.stage_extract "A"; 4 models; canary comparison with pilot v2) -> A_extract_R_hcpya
     (C.stage_extract "R_hcpya"; 2 models) -> A_verify (C.stage_verify) -> A_features (ext2_features_v1.py run).
  B  the ds007857 chain, 2 subjects of the verified fetch (BOLD bytes at the middle ranks; ties by key), the real build
     path (D.stage_build: ext2_build_affine_v1 build-one / geometry QC through load_build_module), 2 in parallel.
     B_prepare -> B_build -> B_build_check -> B_select -> B_extract (4 models, R and A) -> B_verify -> B_features.
     Not started without raw/FETCH_VERIFIED.json.
  judge  the checks of the criteria (A1-A6, B1-B5) -> SMOKE_COMPLETE.json (CC writes the label from it).

Stages run one after the other, each in a systemd scope (MemoryMax 32 GiB, no swap); a stage runs only if the stages
it needs succeeded; a failure in A does not stop B. Progress: smoke_v1/SMOKE_STATUS.json.

Without the guard flag: the plan and the start checks are printed; nothing is written.
The user starts it:  ext2_smoke_v1.py --i-am-the-user-starting-a-long-job
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import datetime as dt  # noqa: E402
import fcntl  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
ME = REPO / "scripts" / "ext2_smoke_v1.py"
sys.path.insert(0, str(REPO / "scripts"))
import ext2_chain_v1 as C  # noqa: E402  (stdlib-only at import)

GUARD = "--i-am-the-user-starting-a-long-job"
EXT2 = Path("/data1/test/readyneuro/ext2")
ROOT = EXT2 / "smoke_v1"
PRODUCTION = [EXT2 / "build_affine_v1", EXT2 / "chain_v1", EXT2 / "ds007857" / "build_rigid",
              EXT2 / "ds007857" / "build_affine", EXT2 / "ds007857" / "chain_v1"]
LIMIT_GIB = 32
MODELS = {"ckpts": ["readyneuro-22373h/seed42"], "random_seeds": ["101"], "hcpya": ["hcpya-native/seed42", "hcpya-mni/seed42"]}
PILOT = EXT2 / "pilot_v2"
REFS = {"pilot_features_A": str(PILOT / "features" / "affine"), "pilot_geometry": str(PILOT / "verify" / "geometry_metrics.json")}
TAGS = {"main_chain": "ext2-chain-v1", "ds_chain": "ext2-ds007857-chain-v1", "criteria": "ext2-smoke-criteria-v1",
        "smoke": "ext2-smoke-prep-v1"}
D2_Q1 = ("D2", "Q1_absolute", "Q1_normalized")
D2_Q1_TOL, DET_REL_TOL = 1e-12, 1e-6
DENSE_N = (6, 12, 24)
STAGES = [  # name, part, needs (must be ok), environment
    ("A_prepare", "A", [], "cpu"),
    ("A_build_check", "A", ["A_prepare"], "cpu"),
    ("A_select", "A", ["A_build_check"], "cpu"),
    ("A_extract_A", "A", ["A_select"], "gpu"),
    ("A_extract_R_hcpya", "A", ["A_prepare"], "gpu"),
    ("A_verify", "A", ["A_extract_A", "A_extract_R_hcpya"], "cpu"),
    ("A_features", "A", ["A_select"], "cpu"),
    ("B_prepare", "B", [], "cpu"),
    ("B_build", "B", ["B_prepare"], "one"),
    ("B_build_check", "B", ["B_build"], "cpu"),
    ("B_select", "B", ["B_build_check"], "cpu"),
    ("B_extract", "B", ["B_select"], "gpu"),
    ("B_verify", "B", ["B_extract"], "cpu"),
    ("B_features", "B", ["B_select"], "cpu"),
    ("judge", None, [], "cpu"),
]
RC_FETCH_MISSING = 4
HOURS = {"A_prepare": "< 1 min", "A_build_check": "< 1 min", "A_select": "about 1 min", "A_extract_A": "about 5-8 min",
         "A_extract_R_hcpya": "about 3-5 min", "A_verify": "about 1-2 min", "A_features": "about 2-3 min",
         "B_prepare": "< 1 min", "B_build": "about 50-65 min", "B_build_check": "< 1 min", "B_select": "< 1 min",
         "B_extract": "about 5-10 min", "B_verify": "< 1 min", "B_features": "about 1 min", "judge": "< 1 min"}


def D():
    import ext2_ds007857_chain_v1 as ds
    return ds


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%dT%H%M%S")


def jl(p):
    return json.loads(Path(p).read_text()) if Path(p).exists() else None


write_json = C.write_json


# ============================================================================= configuration
def paths(root: Path) -> dict:
    root = Path(root)
    return {"root": root, "A_root": root / "A" / "chain", "A_view": root / "A" / "build_view",
            "B_root": root / "B" / "chain", "B_build_R": root / "B" / "build_rigid", "B_build_A": root / "B" / "build_affine",
            "logs": root / "logs", "scopes": root / "scopes", "status": root / "SMOKE_STATUS.json",
            "complete": root / "SMOKE_COMPLETE.json", "config": root / "smoke_config.json", "lock": root / "smoke.lock"}


def cfg_A(root: Path) -> dict:
    """The main chain's default_cfg(): subjects (the 9 canary subjects) and output roots changed; models: the 4."""
    p, c = paths(root), C.default_cfg()
    canary = c["canary_file"]
    c.update({"root": str(p["A_root"]), "config_path": str(p["A_root"] / "chain_config.json"),
              "build_root": str(p["A_view"]), "A_sel": str(p["A_root"] / "select_A"),
              "features_dir": str(p["A_root"] / "features"), "cohort_ids": canary, "n_cohort": 9,
              "cohort_sha256": C.sha256_file(Path(canary)), "code_tag": TAGS["main_chain"], **MODELS})
    # c["A_shards"] stays the production build's shard directory (read only)
    return c


def cfg_B(root: Path) -> dict:
    """The ds007857 chain's default_cfg(): subjects (2) and output roots changed; models: the 4; build 2 in parallel."""
    p, c = paths(root), D().default_cfg()
    c.update({"root": str(p["B_root"]), "config_path": str(p["B_root"] / "ds_chain_config.json"),
              "build_roots": {"R": str(p["B_build_R"]), "A": str(p["B_build_A"])}, "procs": 2, **MODELS})
    return c


def smoke_cfg(root: Path, run_id: str) -> dict:
    p = paths(root)
    return {"created": now(), "run_id": run_id, "root": str(p["root"]), "A": cfg_A(root), "B": cfg_B(root),
            "production_build": C.default_cfg()["build_root"], "refs": REFS, "limit_gib": LIMIT_GIB,
            "criteria": "artifacts/ext2_smoke_criteria_v1.md", "use_scope": True}


def output_roots(sc: dict) -> list[str]:
    a, b = sc["A"], sc["B"]
    return [a["root"], a["build_root"], a["A_sel"], a["features_dir"], b["root"], *b["build_roots"].values()]


def outputs_safe(sc: dict) -> tuple[bool, str]:
    """Every output root under the smoke root; the smoke root neither inside nor around a production root."""
    root = Path(sc["root"]).resolve()
    bad = [r for r in output_roots(sc) if not Path(r).resolve().is_relative_to(root)]
    for prod in PRODUCTION:
        pr = prod.resolve()
        if root.is_relative_to(pr) or pr.is_relative_to(root):
            bad.append(f"smoke root vs production {prod}")
    return not bad, ", ".join(map(str, bad))


# ============================================================================= B subjects
def subjects_from_manifest(manifest: Path) -> list[dict]:
    """As ext2_ds007857_chain_v1.fetched_subjects, from a manifest path (the plan, before FETCH_VERIFIED exists)."""
    subs = {}
    for r in csv.DictReader(open(manifest)):
        if r["subject"] and r["role"] in ("t1w", "bold"):
            d = subs.setdefault(r["subject"], {"key": f"ds007857__{r['subject'].removeprefix('sub-')}", "bold_bytes": 0})
            if r["role"] == "bold":
                d["bold_bytes"] += int(r["bytes"])
    return sorted(subs.values(), key=lambda d: (-d["bold_bytes"], d["key"]))


def pick_two(subs: list[dict]) -> tuple[list[dict], dict]:
    """BOLD bytes ascending, ties by key ascending; the 0-based positions floor((n-1)/2) and floor((n-1)/2)+1 (the median
    rank and the next). Returned in the chain's queue order (BOLD bytes descending, then key)."""
    asc = sorted(subs, key=lambda d: (d["bold_bytes"], d["key"]))
    n = len(asc)
    i = (n - 1) // 2
    two = asc[i:i + 2]
    rule = {"n": n, "positions_0based_ascending": [i, i + 1], "ranks_1based_ascending": [i + 1, i + 2],
            "rule": "BOLD bytes ascending (ties: key ascending); floor((n-1)/2) and the next"}
    return sorted(two, key=lambda d: (-d["bold_bytes"], d["key"])), rule


# ============================================================================= stage bodies (inside the scope)
def a_prepare(sc: dict) -> int:
    """The read-only view of the production build for the 9 canary subjects (copies, sha256 recorded), a
    BUILD_COMPLETE.json for these 9 (failed_list empty, the production canary record, QC flags from their QC), and the
    status file the main chain's sub-stages check (run id)."""
    a = sc["A"]
    prod = Path(sc["production_build"]) / "affine"
    view = Path(a["build_root"]) / "affine"
    keys = [k for k in Path(a["cohort_ids"]).read_text().split() if k]
    rec, missing = {"created": now(), "production": str(prod), "subjects": keys, "files": {}}, []
    for k in keys:
        if not (prod / "done" / f"{k}.json").exists():
            missing.append(k)
    if missing:
        rec["missing_in_production"] = missing
        write_json(Path(a["root"]) / "smoke_A_prepare.json", rec)
        print(f"[A_prepare] STOP: not done in the production build: {missing}", flush=True)
        return 3
    flags = {"E3_det_out_of_range": [], "E4_volume_mismatch": []}
    for k in keys:
        pairs = [(prod / "done" / f"{k}.json", view / "done" / f"{k}.json"), (prod / "qc" / f"{k}.json", view / "qc" / f"{k}.json"),
                 (prod / "work" / k / "results" / "subjects.json", view / "work" / k / "results" / "subjects.json")]
        pairs += [(f, view / "transforms" / k / f.name) for f in sorted((prod / "transforms" / k).iterdir()) if f.is_file()]
        for src, dst in pairs:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            s, d = C.sha256_file(src), C.sha256_file(dst)
            rec["files"][str(dst)] = {"source": str(src), "sha256": d, "identical": s == d}
        q = json.loads((view / "qc" / f"{k}.json").read_text())
        for f in flags:
            if q["flags"][f]:
                flags[f].append(k)
    bs = jl(Path(sc["production_build"]) / "BUILD_STATUS.json") or {}
    write_json(Path(a["build_root"]) / "BUILD_COMPLETE.json", {
        "completed": now(), "smoke": "view of the production build for the 9 canary subjects (not the production record)",
        "failed_list": [], "canary": bs.get("canary"), "qc_flags": flags})
    write_json(Path(a["root"]) / "CHAIN_STATUS.json", {"run_id": sc["run_id"], "status": "smoke", "smoke": str(ME)})
    write_json(Path(a["config_path"]), a)
    rec["all_identical"] = all(v["identical"] for v in rec["files"].values())
    rec["n_files"] = len(rec["files"])
    write_json(Path(a["root"]) / "smoke_A_prepare.json", rec)
    print(f"[A_prepare] {len(keys)} subjects, {rec['n_files']} files copied, identical {rec['all_identical']}", flush=True)
    return 0 if rec["all_identical"] else 1


def a_build_check(sc: dict) -> int:
    """C.stage_build_check, then every transform and QC record of the 9 read (A1)."""
    import numpy as np
    a = sc["A"]
    rc = C.stage_build_check(a)
    view = Path(a["build_root"]) / "affine"
    keys = [k for k in Path(a["cohort_ids"]).read_text().split() if k]
    per = {}
    for k in keys:
        r = {}
        try:
            t = view / "transforms" / k
            M = np.loadtxt(t / "mni_to_t1_ras.txt")
            X = np.loadtxt(t / "t1_to_mni.mat")
            lta = (t / "t1_to_mni.lta").read_text()
            g = json.loads((view / "qc" / f"{k}.json").read_text())["geometry"]
            r = {"mni_to_t1_ras_shape": list(M.shape), "mat_shape": list(X.shape), "lta_bytes": len(lta),
                 "finite": bool(np.isfinite(M).all() and np.isfinite(X).all()), "det_T1_to_template": g["det_T1_to_template"],
                 "volume_ratio_minus_1": g["volume_ratio_minus_1"]}
            r["ok"] = r["mni_to_t1_ras_shape"] == [4, 4] and r["mat_shape"] == [4, 4] and r["lta_bytes"] > 0 and r["finite"]
        except Exception as exc:  # noqa: BLE001 -- recorded
            r = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
        per[k] = r
    ok = all(v["ok"] for v in per.values())
    write_json(Path(a["root"]) / "smoke_A1_read.json", {"created": now(), "all_ok": ok, "subjects": per})
    print(f"[A_build_check] stage rc={rc}; transforms and QC read for {sum(v['ok'] for v in per.values())}/{len(per)}", flush=True)
    return rc if rc != 0 else (0 if ok else 1)


def b_prepare(sc: dict) -> int:
    ds, b = D(), sc["B"]
    ok, msg = ds.fetch_check(b)
    root = Path(b["root"])
    root.mkdir(parents=True, exist_ok=True)
    if not ok:
        write_json(root / "smoke_B_not_run.json", {"created": now(), "reason": f"fetch not verified: {msg}"})
        print(f"[B_prepare] B is not run: {msg}", flush=True)
        return RC_FETCH_MISSING
    subs = ds.fetched_subjects(b)
    two, rule = pick_two(subs)
    ds.keys_file(b).write_text("".join(f"{d['key']}\n" for d in two))
    write_json(root / "subjects_order.json", {"created": now(), "rule_smoke": rule,
                                              "rule_queue": "BOLD bytes descending, then key", "subjects": two})
    write_json(ds.status_path(b), {"run_id": sc["run_id"], "status": "smoke", "smoke": str(ME)})
    write_json(Path(b["config_path"]), b)
    print(f"[B_prepare] fetch: {msg}; subjects {[d['key'] for d in two]} ({rule['ranks_1based_ascending']} of {rule['n']})",
          flush=True)
    return 0


def run_stage_body(name: str, sc: dict) -> int:
    a, b = sc["A"], sc["B"]
    if name == "A_prepare":
        return a_prepare(sc)
    if name == "A_build_check":
        return a_build_check(sc)
    if name == "A_select":
        return C.stage_select_A(a)
    if name == "A_extract_A":
        return C.stage_extract(a, "A")
    if name == "A_extract_R_hcpya":
        return C.stage_extract(a, "R_hcpya")
    if name == "A_verify":
        return C.stage_verify(a)
    if name == "A_features":                       # as the chain: the frozen features code, its own CLI
        return subprocess.run([sys.executable, str(REPO / "scripts" / "ext2_features_v1.py"), "run", "--config",
                               a["config_path"]]).returncode
    if name == "B_prepare":
        return b_prepare(sc)
    ds = D()
    if name in ("B_build", "B_build_check", "B_select", "B_extract", "B_verify", "B_features"):
        ds.check_cfg(b)
        fn = {"B_build": ds.stage_build, "B_build_check": ds.stage_build_check, "B_select": ds.stage_select,
              "B_extract": ds.stage_extract, "B_verify": ds.stage_verify, "B_features": ds.stage_features}[name]
        return fn(b)
    if name == "judge":
        out = judge(sc)
        write_json(paths(Path(sc["root"]))["complete"], out)
        print(f"[judge] -> {paths(Path(sc['root']))['complete']}: "
              + ", ".join(f"{k} {v['result']}" for k, v in out["checks"].items()), flush=True)
        return 0
    sys.exit(f"unknown stage {name}")


# ============================================================================= judge (A1-A6, B1-B5)
def _chk(result, numbers=None, reason=""):
    return {"result": result, "numbers": numbers or {}, "reason": reason}


def _stage_ok(st, name) -> bool:
    return st.get("stages", {}).get(name, {}).get("result") == "ok"


def _not_run(st, names) -> str | None:
    for n in names:
        r = st.get("stages", {}).get(n, {}).get("result")
        if r != "ok":
            return f"stage {n}: {r or 'not run'}"
    return None


def _finite_arrays(d: Path, names) -> dict:
    import numpy as np
    out = {}
    for n in names:
        p = d / f"{n}.npy"
        if not p.exists():
            out[n] = "missing"
            continue
        x = np.load(p)
        out[n] = {"shape": list(x.shape), "finite": bool(np.isfinite(x).all())}
    return out


def _all_finite(fa: dict) -> bool:
    return all(isinstance(v, dict) and v["finite"] for v in fa.values())


def judge(sc: dict) -> dict:
    p = paths(Path(sc["root"]))
    st = jl(p["status"]) or {}
    checks = {}
    for name, fn in (("A1", j_a1), ("A2", j_a2), ("A3", j_a3), ("A4", j_a4), ("A5", j_a5), ("A6", j_a6),
                     ("B1", j_b1), ("B2", j_b2), ("B3", j_b3), ("B4", j_b4), ("B5", j_b5)):
        try:
            checks[name] = fn(sc, st)
        except Exception as exc:  # noqa: BLE001 -- a check that cannot be evaluated is recorded as such
            checks[name] = _chk("not_evaluated", reason=f"{type(exc).__name__}: {exc}"[:500])
    stages = {n: {k: v for k, v in st.get("stages", {}).get(n, {}).items()
                  if k in ("result", "seconds", "return_code", "inner_return_code", "memory_peak_bytes", "oom_kill", "reason",
                           "started", "ended")} for n, _, _, _ in STAGES if n != "judge"}
    return {"created": now(), "run_id": sc["run_id"], "criteria": sc["criteria"],
            "label_rule": "SMOKE_PASS: all pass; SMOKE_FAIL: any fail; SMOKE_INCOMPLETE: not completed or any not_evaluated "
                          "(the label is written by CC)",
            "checks": checks, "counts": {r: sum(1 for v in checks.values() if v["result"] == r)
                                         for r in ("pass", "fail", "not_evaluated")},
            "stages": stages, "B_subjects": jl(Path(sc["B"]["root"]) / "subjects_order.json"),
            "B_not_run": jl(Path(sc["B"]["root"]) / "smoke_B_not_run.json")}


def j_a1(sc, st):
    a = sc["A"]
    why = _not_run(st, ["A_prepare"])
    if why:
        return _chk("not_evaluated", reason=why)
    prep = jl(Path(a["root"]) / "smoke_A_prepare.json")
    bc = jl(Path(a["root"]) / "build_check.json")
    rd = jl(Path(a["root"]) / "smoke_A1_read.json")
    if bc is None or rd is None:
        return _chk("not_evaluated", reason=_not_run(st, ["A_build_check"]) or "build_check.json / smoke_A1_read.json missing")
    n = {"n_done": bc["n_done"], "counts": bc["counts"], "problems": bc["problems"], "copies_identical": prep["all_identical"],
         "n_files_copied": prep["n_files"], "transforms_read_ok": sum(v["ok"] for v in rd["subjects"].values()),
         "stage": st["stages"]["A_build_check"].get("result")}
    ok = (bc["n_done"] == 9 and not bc["problems"] and bc["counts"]["E1"] == bc["counts"]["E3"] == bc["counts"]["E4"] == 0
          and prep["all_identical"] and rd["all_ok"] and _stage_ok(st, "A_build_check"))
    return _chk("pass" if ok else "fail", n)


def j_a2(sc, st):
    import b31_posthoc_q5_v1 as q5
    a = sc["A"]
    why = _not_run(st, ["A_select"])
    sel = Path(a["A_sel"])
    if why and not (sel / "final_runs.csv").exists():
        return _chk("not_evaluated", reason=why)
    keys = [k for k in Path(a["cohort_ids"]).read_text().split() if k]
    el = jl(sel / "select_eligibility.json")
    cmp_ = jl(sel / "select_compare.json")
    runs_A, k18_A, k16_A = q5.plan_from(sel, "ext1")
    runs_R, k18_R, k16_R = q5.plan_from(Path(a["ext1_sel"]), "ext1")
    bR = {r["shard"]: r for r in runs_R}
    k16_diff = [k for k in keys if [int(c["block_index"]) for c in k16_A.get(k, [])] != [int(c["block_index"]) for c in k16_R.get(k, [])]]
    sel_keys = sorted(r["shard"] for r in runs_A)
    n = {"n_selected": len(runs_A), "all_9_selected": sel_keys == sorted(keys), "counts": el["counts"] if el else None,
         "n_differ_run_frames_K18": cmp_["n_differ"] if cmp_ else None, "detail": cmp_["detail"] if cmp_ else None,
         "n_differ_K16": len(k16_diff), "K16_differ": k16_diff,
         "frames": {r["shard"]: [int(r["frames"]), int(bR[r["shard"]]["frames"])] for r in runs_A if r["shard"] in bR}}
    ok = (not why and n["all_9_selected"] and cmp_ is not None and cmp_["n_differ"] == 0 and not k16_diff)
    return _chk("pass" if ok else "fail", n, why or "")


def j_a3(sc, st):
    a = sc["A"]
    cdir = Path(a["root"]) / "canary"
    exp = [f"{kind}_{ident.replace('/', '_')}.json" for kind, ident in C.CANARY_MODELS]
    got = {f: jl(cdir / f) for f in exp}
    if all(v is None for v in got.values()):
        return _chk("not_evaluated", reason=_not_run(st, ["A_extract_A"]) or "no canary record")
    n = {f: (None if v is None else {"all_bitwise": v["all_bitwise"],
                                     "n_bitwise": sum(1 for s in v["subjects"].values() if s["bitwise"]),
                                     "n": len(v["subjects"])}) for f, v in got.items()}
    ok = all(v is not None and v["all_bitwise"] and len(v["subjects"]) == 9 for v in got.values()) and _stage_ok(st, "A_extract_A")
    return _chk("pass" if ok else "fail", n, _not_run(st, ["A_extract_A"]) or "")


def j_a4(sc, st):
    a = sc["A"]
    why = _not_run(st, ["A_extract_R_hcpya"])
    plan, _ = C.plan_for(a, "R_hcpya")
    res = {h: C.check_model_dir(C.emb_dir(a, "R_hcpya", "ckpt", h), plan) for h in a["hcpya"]}
    if why and not any(v["complete"] for v in res.values()):
        return _chk("not_evaluated", reason=why)
    n = {h: {k: v[k] for k in ("complete", "n_expected", "n_bad", "bad")} for h, v in res.items()}
    ok = not why and all(v["ok"] and v["n_expected"] == 9 for v in res.values())
    return _chk("pass" if ok else "fail", n, why or "")


def j_a5(sc, st):
    a = sc["A"]
    v = jl(Path(a["root"]) / "verify" / "embedding_verification.json")
    if v is None:
        return _chk("not_evaluated", reason=_not_run(st, ["A_verify"]) or "no verification record")
    n = {"all_ok": v["all_ok"], "canary": v["canary"], "models_ok": sum(m["ok"] for m in v["models"].values()),
         "models": len(v["models"])}
    return _chk("pass" if v["all_ok"] and _stage_ok(st, "A_verify") else "fail", n)


def _order_keys(csv_path: Path) -> list[str]:
    rows = list(csv.DictReader(open(csv_path)))
    return [f"{r['study']}__{r['subject'].removeprefix('sub-')}" for r in rows]


def j_a6(sc, st):
    import numpy as np
    a = sc["A"]
    fd = Path(a["features_dir"])
    why = _not_run(st, ["A_features"])
    if not (fd / "A" / "subject_order.csv").exists():
        return _chk("not_evaluated", reason=why or "no A features")
    A, R = fd / "A", fd / "R"
    order = _order_keys(A / "subject_order.csv")
    pf = Path(sc["refs"]["pilot_features_A"])
    porder = _order_keys(pf / "subject_order.csv")
    idx = [porder.index(k) for k in order]
    diffs = {}
    for k in D2_Q1:
        x, y = np.load(A / f"{k}.npy"), np.load(pf / f"{k}.npy")[idx]
        diffs[k] = float(np.max(np.abs(x - y))) if x.shape == y.shape else f"shape {list(x.shape)} vs {list(y.shape)}"
    fa_A = _finite_arrays(A, ["GEO", "scale"] + [f"dense_n{n}" for n in DENSE_N])
    fa_R = _finite_arrays(R, [f"dense_n{n}" for n in DENSE_N]) if R.exists() else {"R": "missing"}
    miss_A = (jl(A / "dense_missing.json") or {}).get("missing")
    miss_R = (jl(R / "dense_missing.json") or {}).get("missing")
    sc_chk = jl(A / "scale_check.json")
    geo = jl(sc["refs"]["pilot_geometry"])["levels"]["affine"]
    scale = np.load(A / "scale.npy")
    det_rel = {k: abs(math.exp(float(scale[i, 0])) - geo[k]["det_T1_to_template"]) / geo[k]["det_T1_to_template"]
               for i, k in enumerate(order)}
    n = {"order": order, "max_abs_diff_vs_pilot": diffs, "finite_A": fa_A, "finite_R": fa_R, "dense_missing_A": miss_A,
         "dense_missing_R": miss_R, "scale_check": {k: sc_chk[k] for k in ("n", "n_mismatch", "max_abs_diff_SCALE1",
                                                                         "max_abs_diff_SCALE3")} if sc_chk else None,
         "det_from_SCALE1_rel_diff_vs_pilot_max": max(det_rel.values()), "det_rel_diff": det_rel,
         "features_done": (fd / "FEATURES_DONE.json").exists()}
    ok = (not why and n["features_done"] and len(order) == 9
          and all(isinstance(v, float) and v <= D2_Q1_TOL for v in diffs.values())
          and _all_finite(fa_A) and _all_finite(fa_R) and miss_A == [] and miss_R == []
          and sc_chk is not None and sc_chk["n_mismatch"] == 0 and max(det_rel.values()) <= DET_REL_TOL)
    return _chk("pass" if ok else "fail", n, why or "")


def _b_keys(sc) -> list[str]:
    f = D().keys_file(sc["B"])
    return [k for k in f.read_text().split() if k] if f.exists() else []


def _coverage_lines(log: Path) -> dict:
    if not log.exists():
        return {"log": "missing"}
    txt = log.read_text(errors="replace")
    return {"runs_rejected_for_coverage": txt.count("REJECTING the run"), "no_usable_runs": txt.count("no usable runs")}


def j_b1(sc, st):
    ds, b = D(), sc["B"]
    why = _not_run(st, ["B_prepare"])
    if why:
        return _chk("not_evaluated", reason=why)
    keys = _b_keys(sc)
    comp = jl(Path(b["root"]) / "build_complete.json")
    per, ok = {}, _stage_ok(st, "B_build") and comp is not None and len(keys) == 2
    for lv in ds.LEVEL_DIR:
        lr = ds.lroot(b, lv)
        for k in keys:
            sh = jl(lr / "qc" / f"{k}.shard.json") or {}
            tdir = lr / "transforms" / k
            recs = sorted((lr / "build_records").glob(f"{k}.attempt*.json")) if (lr / "build_records").exists() else []
            br = jl(recs[-1]) if recs else {}
            r = {"done": (lr / "done" / f"{k}.json").exists(), "shard_qc_ok": bool(sh.get("ok")),
                 "n_patches": sh.get("n_patches"), "run_keys": sh.get("run_keys"), "bold_shape": sh.get("bold_shape"),
                 "transforms": all((tdir / f).exists() and (tdir / f).stat().st_size > 0 for f in ds.TRANSFORM_FILES),
                 "qc_record": (lr / "qc" / f"{k}.json").exists(), "attempts": len(recs),
                 "build_status": br.get("status"), "kernel_sha256_ok": br.get("kernel_sha256") == b["build"]["expected_kernel_sha256"]["new"],
                 "space": br.get("space"), "seconds": br.get("seconds"), "max_child_rss_gib": br.get("max_child_rss_gib"),
                 "coverage": _coverage_lines(lr / "logs" / f"{k}.log")}
            r["ok"] = all(r[x] for x in ("done", "shard_qc_ok", "transforms", "qc_record", "kernel_sha256_ok")) and r["build_status"] == "ok"
            ok = ok and r["ok"]
            per[f"{lv}:{k}"] = r
    n = {"subjects": keys, "per_level_subject": per,
         "build_complete": {lv: {x: comp["levels"][lv][x] for x in ("done", "failed_E1")} for lv in ds.LEVEL_DIR} if comp else None,
         "build_stop": jl(Path(b["root"]) / "build_stop.json")}
    data_note = ""
    if not ok and any(v["coverage"].get("no_usable_runs") for v in per.values()):
        data_note = "a subject had no usable run (all runs rejected by the builder's coverage gate): the subject's data"
    return _chk("pass" if ok else "fail", n, "; ".join(x for x in (_not_run(st, ["B_build"]), data_note) if x))


def j_b2(sc, st):
    ds, b = D(), sc["B"]
    keys = _b_keys(sc)
    lr = ds.lroot(b, "A")
    per = {}
    for k in keys:
        q = jl(lr / "qc" / f"{k}.json")
        if q is None:
            per[k] = None
            continue
        g = q["geometry"]
        per[k] = {"det_T1_to_template": g["det_T1_to_template"], "volume_ratio_minus_1": g["volume_ratio_minus_1"],
                  "ok": 0.5 <= g["det_T1_to_template"] <= 2.0 and abs(g["volume_ratio_minus_1"]) <= 0.05}
    if not keys or all(v is None for v in per.values()):
        return _chk("not_evaluated", reason=_not_run(st, ["B_prepare", "B_build"]) or "no A QC record")
    ok = len(per) == 2 and all(v is not None and v["ok"] for v in per.values())
    return _chk("pass" if ok else "fail", per)


def j_b3(sc, st):
    b = sc["B"]
    why = _not_run(st, ["B_select"])
    sel = Path(b["root"]) / "select"
    if why and not sel.exists():
        return _chk("not_evaluated", reason=why)
    n, ok = {}, not why
    for lv in ("R", "A"):
        f = sel / lv / "final_runs.csv"
        rows = list(csv.DictReader(open(f))) if f.exists() else []
        n[lv] = {"n_selected": len(rows), "runs": {r["shard"]: {"run_key": r["run_key"], "task_label": r["task_label"],
                                                                "rest_class": r["rest_class"], "frames": r["frames"]} for r in rows}}
        ok = ok and len(rows) > 0 and all(r["rest_class"] == "rest_plain" for r in rows)
    el = jl(sel / "eligibility.json")
    n["eligibility"] = {k: el[k] for k in ("n_subjects", "n_eligible", "ineligible_R", "ineligible_A", "time_selection_n_differ")} if el else None
    return _chk("pass" if ok else "fail", n, why or "")


def j_b4(sc, st):
    ds, b = D(), sc["B"]
    why = _not_run(st, ["B_extract"])
    if not (Path(b["root"]) / "select" / "eligible_keys.txt").exists():
        return _chk("not_evaluated", reason=why or "no eligible_keys.txt")
    res = {}
    for lv in ("R", "A"):
        plan = ds.plan_ds(b, lv)
        for kind, ident in ds.models(b):
            res[f"{lv}:{kind}:{ident}"] = C.check_model_dir(ds.emb_dir(b, lv, kind, ident), plan)
    if why and not any(v["complete"] for v in res.values()):
        return _chk("not_evaluated", reason=why)
    n = {k: {x: v[x] for x in ("complete", "n_expected", "n_bad", "bad")} for k, v in res.items()}
    ok = not why and len(res) == 8 and all(v["ok"] and v["n_expected"] > 0 for v in res.values())
    return _chk("pass" if ok else "fail", n, why or "")


def j_b5(sc, st):
    b = sc["B"]
    root = Path(b["root"])
    v = jl(root / "verify" / "embedding_verification.json")
    fd = root / "features"
    if v is None and not fd.exists():
        return _chk("not_evaluated", reason=_not_run(st, ["B_verify", "B_features"]) or "no record")
    fa = {"A": _finite_arrays(fd / "A", list(D2_Q1) + ["GEO", "scale"] + [f"dense_n{n}" for n in DENSE_N]),
          "R": _finite_arrays(fd / "R", [f"dense_n{n}" for n in DENSE_N]),
          "R_D2": _finite_arrays(fd / "R_D2", list(D2_Q1) + ["GEO"])}
    n = {"verify_all_ok": v["all_ok"] if v else None, "features_done": (fd / "FEATURES_DONE.json").exists(),
         "R_D2_done": (fd / "R_D2" / "R_D2_DONE.json").exists(), "finite": fa,
         "dense_missing_A": (jl(fd / "A" / "dense_missing.json") or {}).get("missing"),
         "dense_missing_R": (jl(fd / "R" / "dense_missing.json") or {}).get("missing"),
         "scale_mismatch": (jl(fd / "A" / "scale_check.json") or {}).get("n_mismatch")}
    ok = (_stage_ok(st, "B_verify") and _stage_ok(st, "B_features") and n["verify_all_ok"] and n["features_done"]
          and n["R_D2_done"] and all(_all_finite(x) for x in fa.values()) and n["dense_missing_A"] == []
          and n["dense_missing_R"] == [] and n["scale_mismatch"] == 0)
    return _chk("pass" if ok else "fail", n, _not_run(st, ["B_verify", "B_features"]) or "")


# ============================================================================= orchestrator
def cgroup_dir() -> Path | None:
    return C.cgroup_dir()


def cmd_scoped(argv) -> int:
    """Inside the scope: run the stage, log its output, record the scope's memory (as ext2_chain_v1.cmd_scoped)."""
    rec_path, log = Path(argv[argv.index("--record") + 1]), Path(argv[argv.index("--log") + 1])
    cmd = argv[argv.index("--") + 1:]
    log.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    with open(log, "a") as fh:
        fh.write(f"=== {now()} {' '.join(cmd)}\n")
        fh.flush()
        rc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT).returncode
    cg = cgroup_dir()
    rec = {"command": cmd, "return_code": rc, "seconds": round(time.time() - t0, 1), "ended": now(), "cgroup": str(cg)}
    if cg is not None:
        for name in ("memory.peak", "memory.max", "memory.swap.max"):
            try:
                rec[name] = (cg / name).read_text().strip()
            except OSError:
                rec[name] = None
        try:
            rec["memory.events"] = {ln.split()[0]: int(ln.split()[1]) for ln in (cg / "memory.events").read_text().splitlines()}
        except OSError:
            rec["memory.events"] = None
    write_json(rec_path, rec)
    return rc


def stage_env(sc: dict, kind: str) -> dict:
    e = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
    e.update({"EXT2_CHAIN_RUN_ID": sc["run_id"], "EXT2_DS_CHAIN_RUN_ID": sc["run_id"], "PYTHONDONTWRITEBYTECODE": "1"})
    th = str(sc["A"]["cpu_threads"])
    if kind == "cpu":
        e.update({"OMP_NUM_THREADS": th, "OPENBLAS_NUM_THREADS": th, "MKL_NUM_THREADS": th, "CUDA_VISIBLE_DEVICES": ""})
    elif kind == "one":
        e.update({"OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "CUDA_VISIBLE_DEVICES": ""})
    elif kind == "gpu":
        e.update({"HF_HUB_OFFLINE": "1"})
    return e


class Smoke:
    def __init__(self, sc: dict):
        self.sc, self.p = sc, paths(Path(sc["root"]))
        self.state = jl(self.p["status"]) or {"stages": {}}

    def log(self, msg):
        self.p["logs"].mkdir(parents=True, exist_ok=True)
        with open(self.p["logs"] / "smoke.log", "a") as f:
            f.write(f"{now()} {msg}\n")
        print(f"[ext2-smoke] {msg}", flush=True)

    def save(self):
        self.state["updated"] = now()
        write_json(self.p["status"], self.state)

    def mark(self, stage, **kw):
        self.state["stages"].setdefault(stage, {}).update(kw)
        self.state["current_stage"] = stage
        self.save()

    def run_scoped(self, stage: str, kind: str) -> dict:
        unit = f"ext2-smoke-{stage.replace('_', '-').lower()}-{stamp()}"
        rec, log = self.p["scopes"] / f"{unit}.json", self.p["logs"] / f"{stage}.log"
        py = self.sc["A"]["venv_python"]
        inner = [py, str(ME), "_scoped", "--record", str(rec), "--log", str(log), "--",
                 py, str(ME), "_stage", stage, "--config", str(self.p["config"])]
        full = (["systemd-run", "--user", "--scope", "--quiet", f"--unit={unit}", "-p", f"MemoryMax={self.sc['limit_gib']}G",
                 "-p", "MemorySwapMax=0", "--description=ext2-smoke-v1"] if self.sc.get("use_scope", True) else []) + inner
        self.mark(stage, started=now(), scope_unit=unit, memory_limit_gib=self.sc["limit_gib"], log=str(log), result="running")
        self.log(f"{stage}: start (scope {unit}, MemoryMax {self.sc['limit_gib']} GiB, no swap); log {log}")
        t0 = time.time()
        rc = subprocess.run(full, env=stage_env(self.sc, kind), cwd=str(REPO)).returncode
        r = jl(rec) or {"return_code": rc, "note": "no scope record"}
        oom = (r.get("memory.events") or {}).get("oom_kill", 0)
        return {"rc": rc, "inner": r.get("return_code"), "peak": r.get("memory.peak"), "oom": oom,
                "seconds": round(time.time() - t0, 1), "log": str(log)}

    def run(self) -> int:
        self.state.update({"run_id": self.sc["run_id"], "status": "running", "started": now(), "pid": os.getpid(),
                           "stage_order": [s[0] for s in STAGES]})
        self.save()
        self.log(f"start: run {self.sc['run_id']}; root {self.p['root']}")
        b_not_run = None
        for name, part, needs, kind in STAGES:
            if part == "B" and b_not_run:
                self.mark(name, result="not run", reason=b_not_run)
                continue
            bad = [n for n in needs if self.state["stages"].get(n, {}).get("result") != "ok"]
            if bad:
                self.mark(name, result="skipped", reason=f"needs {bad}")
                self.log(f"{name}: skipped (needs {bad})")
                continue
            res = self.run_scoped(name, kind)
            if name == "B_prepare" and res["inner"] == RC_FETCH_MISSING:
                b_not_run = "FETCH_VERIFIED.json missing or not valid: the B part is not run"
                self.mark(name, result="not run", reason=b_not_run, ended=now(), seconds=res["seconds"])
                self.log(f"{name}: {b_not_run}")
                continue
            ok = res["rc"] == 0 and res["inner"] == 0
            self.mark(name, ended=now(), seconds=res["seconds"], return_code=res["rc"], inner_return_code=res["inner"],
                      memory_peak_bytes=res["peak"], oom_kill=res["oom"], result="ok" if ok else "failed")
            self.log(f"{name}: {'ok' if ok else 'FAILED'} rc={res['rc']} inner={res['inner']} peak={res['peak']} "
                     f"oom_kill={res['oom']} {round(res['seconds'])}s")
        self.state.update({"status": "complete", "completed": now(), "current_stage": None})
        self.save()
        done = self.p["complete"].exists()
        self.log(f"COMPLETE -> {self.p['complete']}" if done else "ended without SMOKE_COMPLETE.json (judge failed)")
        return 0 if done else 1


# ============================================================================= start checks, plan, launch
def running_smoke_scopes() -> list[str]:
    r = subprocess.run(["systemctl", "--user", "list-units", "--type=scope", "--state=running", "--plain", "--no-legend",
                        "ext2-smoke-*"], capture_output=True, text=True)
    return [ln.split()[0] for ln in r.stdout.splitlines() if ln.strip()]


def start_checks(sc: dict) -> list[tuple[str, bool, str]]:
    out = []
    ok, d = outputs_safe(sc)
    out.append(("every output root under smoke_v1/; no production root involved", ok, d))
    tags = C.git_tags()
    for what, t in TAGS.items():
        out.append((f"tag {t}", t in tags, ""))
    files = {TAGS["main_chain"]: C.FROZEN_FILES, TAGS["ds_chain"]: D().OWN_FILES,
             TAGS["smoke"]: ["scripts/ext2_smoke_v1.py", "artifacts/ext2_smoke_criteria_v1.md"]}
    for t, fs in files.items():
        ok, d = C.code_identical(t, fs) if t in tags else (False, "tag missing")
        out.append((f"code identical to {t} ({len(fs)} files)", ok, d))
    prod = Path(sc["production_build"]) / "affine"
    keys = [k for k in Path(sc["A"]["cohort_ids"]).read_text().split() if k]
    nd = [k for k in keys if not (prod / "done" / f"{k}.json").exists()]
    out.append(("canary 9 done in the production build", not nd, ",".join(nd)))
    out.append(("A shards of the 9 present (production, read only)",
                all(Path(sc["A"]["A_shards"], f"{k}.tar.done").exists() for k in keys), ""))
    out.append(("pilot v2 references (canary embeddings, A features, geometry)",
                Path(sc["A"]["canary_ref"]).is_dir() and Path(REFS["pilot_features_A"], "D2.npy").exists()
                and Path(REFS["pilot_geometry"]).exists(), ""))
    for key in [f"main:{c}" for c in MODELS["ckpts"]] + [f"main:{C.ARCH}"] + [f"hcpya:{h}" for h in MODELS["hcpya"]]:
        out.append((f"weights {key} present (sha256 checked by the extraction)", C.weight_path(sc["A"], key).exists(), ""))
    q = subprocess.run(["nvidia-smi", "--query-gpu=index,name", "--format=csv,noheader"], capture_output=True, text=True)
    n_gpu = len([ln for ln in q.stdout.splitlines() if ln.strip()])
    out.append(("2 GPUs visible", q.returncode == 0 and n_gpu >= 2, str(n_gpu)))
    mc = jl(Path(C.default_cfg()["root"]) / "CHAIN_STATUS.json") or {}
    out.append(("main chain not past wait_build (no GPU stage running)",
                mc.get("status") != "running" or mc.get("current_stage") == "wait_build", f"{mc.get('status')} {mc.get('current_stage')}"))
    bs = jl(Path(sc["production_build"]) / "BUILD_STATUS.json") or {}
    rem = bs.get("remaining")
    out.append(("production build: >= 24 subjects remaining (the main chain does not leave wait_build during the smoke)",
                bs.get("status") == "running" and rem is not None and rem >= 24, f"{bs.get('status')} remaining {rem}"))
    dsr = jl(D().status_path(D().default_cfg())) or {}
    out.append(("ds007857 chain not past wait_main", dsr.get("status") != "running" or dsr.get("current_stage") in (None, "wait_main"),
                f"{dsr.get('status')} {dsr.get('current_stage')}"))
    busy = running_smoke_scopes()
    out.append(("no ext2-smoke scope running", not busy, ",".join(busy)))
    out.append(("no SMOKE_COMPLETE.json yet (the smoke runs once)", not paths(Path(sc["root"]))["complete"].exists(), ""))
    free = shutil.disk_usage("/data1").free
    out.append(("/data1 free >= 300 GB (the ds build stage itself needs 250 GB)", free >= 300e9, f"{free / 1e9:.0f} GB"))
    for p in (sc["A"]["venv_python"], sc["B"]["build"]["rn_python"]):
        out.append((f"python {p}", Path(p).exists(), ""))
    return out


def b_plan(sc: dict) -> tuple[str, list[dict] | None, dict | None]:
    ds, b = D(), sc["B"]
    ok, msg = ds.fetch_check(b)
    if ok:
        two, rule = pick_two(ds.fetched_subjects(b))
        return f"FETCH_VERIFIED ok ({msg})", two, rule
    man = EXT2 / "ds007857" / "metadata_v2" / "fetch_manifest_v2.csv"
    if man.exists():
        two, rule = pick_two(subjects_from_manifest(man))
        return f"NOT VERIFIED ({msg}); B is not run unless verified. Provisional from {man}:", two, rule
    return f"NOT VERIFIED ({msg}); B is not run unless verified", None, None


def print_plan(sc: dict, checks) -> None:
    print(__doc__)
    a = sc["A"]
    print(f"smoke root: {sc['root']}  (MemoryMax {sc['limit_gib']} GiB per stage, no swap)")
    print(f"A subjects (9): {' '.join(k for k in Path(a['cohort_ids']).read_text().split() if k)}")
    print(f"A input: {sc['production_build']} (read; copied into {a['build_root']}); shards {a['A_shards']} (read)")
    msg, two, rule = b_plan(sc)
    print(f"B: {msg}")
    if two:
        print(f"   subjects: {[(d['key'], d['bold_bytes']) for d in two]}; ranks {rule['ranks_1based_ascending']} of {rule['n']} "
              f"({rule['rule']})")
    print(f"models: {MODELS}")
    print("stages (one after the other):")
    for name, part, needs, kind in STAGES:
        print(f"  {name:18s} env {kind:3s} needs {needs}  ~ {HOURS[name]}")
    print("start checks:")
    for n, ok, d in checks:
        print(f"  [{'ok' if ok else 'NO'}] {n} {d}")
    print(f"\nnot started; nothing was written. The user starts it with {GUARD}")


def main_launch(argv, root: Path = ROOT, start: bool | None = None) -> int:
    run_id = uuid.uuid4().hex
    sc = smoke_cfg(root, run_id)
    go = (GUARD in argv) if start is None else start
    checks = start_checks(sc) if start is None else []
    if not go:
        print_plan(sc, checks)
        return 0
    bad = [(n, d) for n, ok, d in checks if not ok]
    if bad:
        print(f"[ext2-smoke] refusing to start: {bad}", flush=True)
        return 2
    p = paths(root)
    if p["root"].exists():
        try:
            fh = open(p["lock"], "a")
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(fh, fcntl.LOCK_UN)
            fh.close()
        except OSError:
            print(f"[ext2-smoke] refusing: another smoke holds {p['lock']}", flush=True)
            return 2
        if p["complete"].exists():
            print(f"[ext2-smoke] refusing: {p['complete']} exists (the smoke runs once)", flush=True)
            return 2
        dest = p["root"].with_name(f"{p['root'].name}.incomplete_{stamp()}")
        shutil.move(str(p["root"]), str(dest))
        print(f"[ext2-smoke] previous partial smoke moved to {dest}", flush=True)
    p["root"].mkdir(parents=True)
    lock = open(p["lock"], "a")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    write_json(p["config"], sc)
    for k in ("A", "B"):
        Path(sc[k]["root"]).mkdir(parents=True, exist_ok=True)
    write_json(Path(sc["A"]["config_path"]), sc["A"])
    write_json(Path(sc["B"]["config_path"]), sc["B"])
    write_json(p["root"] / "start_checks.json", {"created": now(), "checks": checks})
    return Smoke(sc).run()


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["_scoped"]:
        return cmd_scoped(argv[1:])
    if argv[:1] == ["_stage"]:
        sc = json.loads(Path(argv[argv.index("--config") + 1]).read_text())
        if os.environ.get("EXT2_CHAIN_RUN_ID") != sc["run_id"]:
            sys.exit("refusing: started outside the smoke (run id)")
        return run_stage_body(argv[1], sc)
    return main_launch(argv)


if __name__ == "__main__":
    raise SystemExit(main())
