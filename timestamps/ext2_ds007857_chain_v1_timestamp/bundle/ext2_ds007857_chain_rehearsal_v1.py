#!/usr/bin/env python
"""EXT2 ds007857 chain v1 rehearsal (instruction artifacts/CC_instruction_ext2_ds007857_chain_v1.md, J8). SYNTHETIC only.

Under /data1/test/readyneuro/ext2/scratch/ds007857_chain_rehearsal_v1/ (deleted afterwards):
  main/   the training side: the main chain rehearsal's synthetic world (scripts/ext2_chain_rehearsal_v1.make_world) and one
          run of the main chain itself on it (scripts/ext2_chain_v1.py `_rehearsal ... start`), so that the ds analysis
          reads a paired cohort, selections, features and embeddings made by the main chain's own code.
  <case>/ a synthetic ds007857: raw files (small stand-ins) with a fetch v2 manifest and FETCH_VERIFIED.json, a SYNTHETIC
          participants.tsv, reference shards; the ds chain runs unchanged through `_rehearsal <config> start` (no guard
          flag) with the fake build (synthetic shards, transforms, results manifest, geometry; faults injected) and the
          fake extraction (ext2_chain_v1.fake_extract) - both honoured only under the scratch - and the real build
          orchestration, shard QC, build check, selection, verification, features and analyze_ds007857.
Resources: every stage in a memory-limited scope (<= 6 GiB, one at a time), <= 2 processes / threads per stage.
Run:  .venv/bin/python scripts/ext2_ds007857_chain_rehearsal_v1.py   -> artifacts/ext2_ds007857_chain_rehearsal_v1.json
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import datetime as dt  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path[:0] = [str(REPO / "scripts"), str(REPO / "research_tests")]
SCR = Path("/data1/test/readyneuro/ext2/scratch/ds007857_chain_rehearsal_v1")
OUT = REPO / "artifacts" / "ext2_ds007857_chain_rehearsal_v1.json"
PY, PROBE = str(REPO / ".venv" / "bin" / "python"), "/data1/test/venvs/b31-probe/bin/python"
DSCHAIN = REPO / "scripts" / "ext2_ds007857_chain_v1.py"
THREADS = {"OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "2", "MKL_NUM_THREADS": "2", "CUDA_VISIBLE_DEVICES": ""}
DS = "ds007857"


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def rnd(key: str, salt: str) -> float:
    return int(hashlib.sha256(f"{key}|{salt}".encode()).hexdigest()[:8], 16) / 2**32 - 0.5


def jl(p: Path):
    return json.loads(Path(p).read_text()) if Path(p).exists() else None


def ds_scopes():
    r = subprocess.run(["systemctl", "--user", "list-units", "--type=scope", "--state=running", "--plain", "--no-legend",
                        "ext2-ds007857-*"], capture_output=True, text=True)
    return [ln.split()[0] for ln in r.stdout.splitlines() if ln.strip()]


# ============================================================================= training side (main chain, synthetic)
def main_world() -> dict:
    import ext2_chain_rehearsal_v1 as MR
    MR.SCR = SCR / "main"
    cfgM = MR.make_world("m")
    rc = MR.launch(cfgM, "m")
    r = Path(cfgM["root"])
    ok = rc == 0 and (r / "CHAIN_COMPLETE.json").exists() and (r / "analysis" / "ext2_results_v1.json").exists() \
        and (r / "analysis" / "paired_cohort_keys.txt").exists()
    if not ok:
        raise SystemExit(f"main chain rehearsal did not complete (rc={rc}); see {SCR / 'main'}")
    return cfgM


# ============================================================================= a synthetic ds007857
def ds_world(case: str, cfgM: dict, *, n=72, sexes=None, faults=None, sleep=0.0, main_root=None, fetch=True) -> dict:
    import ext2_ds007857_chain_v1 as DC
    import ext2_synthetic_world_v1 as W

    root = SCR / case
    if root.exists():
        shutil.rmtree(root)
    raw = root / "raw"
    mirror = raw / "openneuro.org" / DS
    labs = [f"{i:03d}" for i in range(n)]
    sexes = sexes or ["F" if i % 2 == 0 else "M" for i in range(n)]
    mirror.mkdir(parents=True)
    (mirror / "participants.tsv").write_text("participant_id\tsex\n" + "".join(f"sub-{l}\t{x}\n" for l, x in zip(labs, sexes)))  # SYNTHETIC
    rows = [("", "dataset_metadata", f"{DS}/participants.tsv")]
    for i, l in enumerate(labs):
        rows += [(f"sub-{l}", "t1w", f"{DS}/sub-{l}/anat/sub-{l}_T1w.nii.gz"),
                 (f"sub-{l}", "bold", f"{DS}/sub-{l}/func/sub-{l}_task-rest_bold.nii.gz")]
    man = []
    for j, (sub, role, key) in enumerate(rows):
        p = raw / "openneuro.org" / key
        if not p.exists():
            p.parent.mkdir(parents=True, exist_ok=True)
            size = 3000 - int(key.split("sub-")[1][:3]) if role == "bold" else 100 + j
            p.write_bytes(b"\0" * size)
        data = p.read_bytes()
        man.append({"study": DS, "subject": sub, "role": role, "key": key, "bytes": len(data), "etag": hashlib.md5(data).hexdigest(),
                    "etag_kind": "md5", "last_modified": "2026-01-01T00:00:00.000Z", "local_path": str(p)})
    md = root / "metadata_v2"
    md.mkdir()
    with open(md / "fetch_manifest_v2.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(man[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(man)
    if fetch:
        (raw / "FETCH_VERIFIED.json").write_text(json.dumps({
            "verified": now(), "files": len(man), "ok": len(man), "bytes": sum(m["bytes"] for m in man), "subjects": n,
            "manifest": str(md / "fetch_manifest_v2.csv"),
            "manifest_sha256": hashlib.sha256((md / "fetch_manifest_v2.csv").read_bytes()).hexdigest()}))
    params = {}
    for l, x in zip(labs, sexes):
        k = f"{DS}__{l}"
        params[k] = {"size": 1.0 + (0.05 if x == "M" else -0.03) + 0.03 * rnd(k, "size"),
                     "level": 100.0 + (3.0 if x == "F" else 0.0) + 2.0 * rnd(k, "level"),
                     "sizeA": 1.0 + 0.06 * rnd(k, "sizeA"), "shift": [3.0 * rnd(k, f"shiftA{a}") for a in "xyz"],
                     "seed": int(1e6 * (rnd(k, "seed") + 0.5))}
    ref = {"R": root / "ref" / "R" / f"{DS}__ref.tar", "A": root / "ref" / "A" / f"{DS}__ref.tar"}
    W.write_shard(ref["R"], f"{DS}__ref", space="native")
    W.write_shard(ref["A"], f"{DS}__ref", space=DC.SPACE["A"])
    mroot = Path(cfgM["root"])
    mr = Path(main_root) if main_root else mroot
    cfg = DC.default_cfg()
    croot = root / "chain_v1"
    cfg.update({
        "root": str(croot), "config_path": str(croot / "ds_chain_config.json"), "rehearsal": True, "fake_extract": True,
        "raw_root": str(raw), "fetch_verified": str(raw / "FETCH_VERIFIED.json"),
        "participants_tsv": str(mirror / "participants.tsv"), "participants_json": str(mirror / "participants.json"),
        "build_roots": {"R": str(root / "build_rigid"), "A": str(root / "build_affine")},
        "main_root": str(mr), "main_results": str(mr / "analysis" / "ext2_results_v1.json"),
        "paired_keys": str(mroot / "analysis" / "paired_cohort_keys.txt"),
        "train_sel_A": str(mroot / "select_A"), "train_feat_A": str(mroot / "features" / "A"),
        "train_dense_R": str(mroot / "features" / "R"), "train_dense_A": str(mroot / "features" / "A"),
        "train_emb_A": str(mroot / "embeddings" / "A"),
        "ext1_sel": cfgM["ext1_sel"], "ext1_feat": cfgM["ext1_feat"], "ext1_emb": cfgM["ext1_emb"], "labels_csv": cfgM["labels_csv"],
        "procs": 2, "qc_ref_shards": {k: str(v) for k, v in ref.items()}, "affine_bold_shape": [48, 54, 48],
        "need_free_bytes": 10**9, "device": "cpu", "cpu_threads": 2, "wait_seconds": 2, "poll_seconds": 1,
        "limits_gib": {"build": 6, "build_check": 2, "select": 4, "extract": 6, "verify": 4, "features": 4, "analyze": 6},
        "required_tags": ["ext2-analysis-plan-v3", "ext2-analysis-plan-v3-amend1", "ext2-analysis-code-freeze-v1"],
        "code_tag": None, "weights_sha256": cfgM["weights_sha256"],
        "hf_cache_main": cfgM["hf_cache_main"], "hf_cache_hcpya": cfgM["hf_cache_hcpya"],
        "rehearsal_fake_build": True, "rehearsal_subject_params": params, "rehearsal_ds_faults": faults or {},
        "rehearsal_build_sleep": sleep})
    return cfg


def launch(cfg, case, wait=True):
    cp = SCR / case / "ds_chain_cfg.json"
    cp.write_text(json.dumps(cfg))
    log = open(SCR / case / "chain_console.log", "a")
    p = subprocess.Popen([PY, str(DSCHAIN), "_rehearsal", str(cp), "start"], stdout=log, stderr=subprocess.STDOUT,
                         cwd=str(REPO), env={**os.environ, **THREADS}, start_new_session=True)
    return p.wait() if wait else p


def summary(cfg) -> dict:
    r = Path(cfg["root"])
    st = jl(r / "DS007857_STATUS.json") or {}
    res = jl(r / "analysis" / "ext2_ds007857_results_v1.json")
    out = {"complete": jl(r / "DS007857_COMPLETE.json") is not None, "stopped": jl(r / "DS007857_STOPPED.json"),
           "stage_seconds": {s: v.get("seconds") for s, v in st.get("stages", {}).items()},
           "stage_peak_bytes": {s: v.get("memory_peak_bytes") for s, v in st.get("stages", {}).items()},
           "build_progress": st.get("build_progress"), "eligibility": jl(r / "select" / "eligibility.json"),
           "verify_all_ok": (jl(r / "verify" / "embedding_verification.json") or {}).get("all_ok"),
           "result": (jl(r / "DS007857_COMPLETE.json") or {}).get("result"), "launches": len(st.get("launches", []))}
    if out["eligibility"]:
        out["eligibility"] = {k: out["eligibility"][k] for k in ("n_subjects", "n_eligible", "ineligible_R", "ineligible_A",
                                                                  "per_level", "time_selection_n_differ")}
    if res:
        out["analysis"] = {"counts": res["counts"], "dense_run": res["dense_run"], "families_1": sorted(res["analysis1"]),
                           "families_2": sorted(res["analysis2"]),
                           "EMB_1": {k: res["analysis1"]["EMB"].get(k) for k in ("BA_R", "BA_A", "rho", "status") if k in res["analysis1"]["EMB"]},
                           "seconds": res["run"]["seconds"]}
    return out


def done_count(cfg, lv):
    import ext2_ds007857_chain_v1 as DC
    d = DC.lroot(cfg, lv) / "done"
    return len(list(d.glob("*.json"))) if d.exists() else 0


def kill_tree(p):
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    for u in ds_scopes():
        subprocess.run(["systemctl", "--user", "kill", "-s", "SIGKILL", u], capture_output=True)
    p.wait()
    time.sleep(2)


# ============================================================================= cases
def main() -> int:
    t0 = time.time()
    keep = "--keep" in sys.argv
    only = set(sys.argv[sys.argv.index("--cases") + 1].split(",")) if "--cases" in sys.argv else None
    want = lambda c: only is None or c in only  # noqa: E731
    reuse = "--reuse-main" in sys.argv and (SCR / "main" / "m" / "chain" / "CHAIN_COMPLETE.json").exists()
    if SCR.exists():
        for d in SCR.iterdir():
            if not (reuse and d.name == "main"):
                shutil.rmtree(d) if d.is_dir() else d.unlink()
    SCR.mkdir(parents=True, exist_ok=True)
    rec = {"created": now(), "scratch": str(SCR), "cases": {}, "main_world_reused": reuse}
    C = rec["cases"]
    tm = time.time()
    cfgM = json.loads((SCR / "main" / "m" / "world" / "chain_cfg.json").read_text()) if reuse else main_world()
    rec["main_chain_rehearsal_seconds"] = round(time.time() - tm)
    keys = lambda n: [f"{DS}__{i:03d}" for i in range(n)]  # noqa: E731
    print(f"main world ready ({rec['main_chain_rehearsal_seconds']} s)", flush=True)

    if want("1"):
        # 1 normal end: A E3 at queue position 20, A E2 (selected-run coverage 0.5) at 30, one transient R failure at 12
        k = keys(72)
        cfg1 = ds_world("c1", cfgM, faults={k[20]: {"level": "A", "kind": "E3"}, k[30]: {"level": "A", "kind": "E2"},
                                             k[12]: {"level": "R", "kind": "fail", "attempts": [1]}})
        rc = launch(cfg1, "c1")
        s1 = summary(cfg1)
        s1["rc"] = rc
        st12 = jl(Path(cfg1["build_roots"]["R"]) / "rigid_regress" / "state" / f"{k[12]}.json")
        s1["transient_failure_attempts"] = [a["result"] for a in st12["attempts"]] if st12 else None
        left = [str(p) for lv in ("R", "A") for p in (Path(cfg1["build_roots"][lv]) / ("rigid_regress" if lv == "R" else "affine")).glob("hold/*")]
        s1["scratch_left"] = left
        e = s1.get("eligibility") or {}
        s1["pass"] = bool(rc == 0 and s1["complete"] and s1["result"] == "evaluated" and s1["verify_all_ok"]
                          and e.get("n_eligible") == 70 and e.get("ineligible_A") == sorted([k[20], k[30]])
                          and s1["transient_failure_attempts"] == ["failed", "ok"] and not left
                          and s1.get("analysis", {}).get("counts", {}).get("n") == 70
                          and set(s1["analysis"]["families_2"]) >= {"GEO", "D2", "EMB", "SCALE1", "SCALE3"})
        C["1_normal"] = s1
        print("case 1", json.dumps(s1)[:1500], flush=True)

    if want("8"):
        # 8 analyze refuses when the results file exists (the frozen command directly; then the chain again)
        a = Path(cfg1["root"]) / "analysis" / "ext2_ds007857_results_v1.json"
        h0 = hashlib.sha256(a.read_bytes()).hexdigest() if a.exists() else None
        r = subprocess.run([PROBE, str(REPO / "scripts" / "ext2_analysis_v1.py"), "analyze-ds007857", "--config",
                            str(Path(cfg1["root"]) / "analysis_config.json")], capture_output=True, text=True,
                           env={**os.environ, **THREADS, "OMP_NUM_THREADS": "1"})
        rc2 = launch(cfg1, "c1")
        tail = (SCR / "c1" / "chain_console.log").read_text().splitlines()[-1:]
        C["8_analyze_refuses"] = {"analyze_rc": r.returncode, "message": r.stdout.strip()[-200:],
                                  "results_unchanged": a.exists() and hashlib.sha256(a.read_bytes()).hexdigest() == h0,
                                  "chain_again_rc": rc2, "chain_again_message": tail[0][-300:] if tail else ""}
        C["8_analyze_refuses"]["pass"] = bool(r.returncode == 4 and C["8_analyze_refuses"]["results_unchanged"] and rc2 == 2
                                              and "no ds results yet" in C["8_analyze_refuses"]["chain_again_message"])
        print("case 8", C["8_analyze_refuses"], flush=True)

    if want("2"):
        # 2 the main chain stopped -> the ds chain does not start building (and refuses to start again)
        fake = SCR / "main_stopped"
        fake.mkdir()
        (fake / "CHAIN_STOPPED.json").write_text(json.dumps({"stopped": now(), "stage": "extract_A", "reason": "rehearsal: synthetic stop"}))
        cfg = ds_world("c2", cfgM, n=20, main_root=fake)
        rc = launch(cfg, "c2")
        st = jl(Path(cfg["root"]) / "DS007857_STOPPED.json")
        rc_again = launch(cfg, "c2")
        built = any(Path(cfg["build_roots"][lv]).exists() for lv in ("R", "A"))
        C["2_main_stopped"] = {"rc": rc, "stopped": st, "relaunch_rc": rc_again, "build_root_created": built,
                               "pass": bool(rc == 2 and st and st["stage"] == "wait_main" and "synthetic stop" in st["reason"]
                                            and rc_again == 2 and not built)}
        print("case 2", C["2_main_stopped"], flush=True)

    if want("3"):
        # 3 no FETCH_VERIFIED.json -> refuses to start; nothing written
        cfg = ds_world("c3", cfgM, n=20, fetch=False)
        rc = launch(cfg, "c3")
        msg = (SCR / "c3" / "chain_console.log").read_text()
        C["3_no_fetch_verified"] = {"rc": rc, "root_created": Path(cfg["root"]).exists(), "message": msg.strip()[-300:]}
        C["3_no_fetch_verified"]["pass"] = bool(rc == 2 and not Path(cfg["root"]).exists() and "FETCH_VERIFIED.json" in msg)
        print("case 3", C["3_no_fetch_verified"], flush=True)

    if want("4"):
        # 4 first-8 check: E3 (A) for 4 of the first subjects -> stop, no new build
        k = keys(40)
        cfg = ds_world("c4", cfgM, n=40, faults={k[i]: {"level": "A", "kind": "E3"} for i in (0, 1, 2, 3)})
        rc = launch(cfg, "c4")
        st = jl(Path(cfg["root"]) / "DS007857_STOPPED.json")
        bs = jl(Path(cfg["root"]) / "build_stop.json")
        C["4_first8_stop"] = {"rc": rc, "stage": st and st["stage"], "reason": st and st["reason"][-300:],
                              "done": {lv: done_count(cfg, lv) for lv in ("R", "A")}, "first_check": bs and bs["first_check"]}
        C["4_first8_stop"]["pass"] = bool(rc == 2 and st and st["stage"] == "build" and "first 8 finished subjects of A: 4" in st["reason"]
                                          and C["4_first8_stop"]["done"]["A"] < 40 and not Path(cfg["root"], "select").exists())
        print("case 4", C["4_first8_stop"], flush=True)

    if want("5"):
        # 5 E1 reaches 60 (R fails twice for 60 subjects after the first 8) -> stop
        k = keys(72)
        cfg = ds_world("c5", cfgM, n=72, faults={k[i]: {"level": "R", "kind": "fail", "attempts": [1, 2]} for i in range(8, 68)})
        rc = launch(cfg, "c5")
        st = jl(Path(cfg["root"]) / "DS007857_STOPPED.json")
        bs = jl(Path(cfg["root"]) / "build_stop.json")
        C["5_e1_60_stop"] = {"rc": rc, "stage": st and st["stage"], "reason": st and st["reason"][-200:],
                             "n_E1": bs and len(bs["E1"]), "progress": bs and bs["progress"]}
        C["5_e1_60_stop"]["pass"] = bool(rc == 2 and st and st["stage"] == "build" and "E1 subjects reached 60" in st["reason"]
                                         and bs and len(bs["E1"]) == 60 and not Path(cfg["root"], "select").exists())
        print("case 5", C["5_e1_60_stop"], flush=True)

    if want("6"):
        # 6 kill during the build and during the extraction; the same command resumes; completes
        cfg = ds_world("c6", cfgM, n=64, sleep=0.5)
        root = Path(cfg["root"])
        kills = []
        for phase in ("build", "extract"):
            p = launch(cfg, "c6", wait=False)
            t_k = time.time()
            while time.time() - t_k < 3600 and p.poll() is None:
                s = jl(root / "DS007857_STATUS.json") or {}
                n_emb = len(list((root / "embeddings").glob("*/*/extraction_run.json"))) + \
                    len(list((root / "embeddings").glob("*/*/*/extraction_run.json"))) if (root / "embeddings").exists() else 0
                if phase == "build" and s.get("current_stage") == "build" and done_count(cfg, "R") >= 6:
                    kills.append({"phase": "build", "done_R": done_count(cfg, "R"), "done_A": done_count(cfg, "A"), "time": now()})
                    kill_tree(p)
                    break
                if phase == "extract" and s.get("current_stage") == "extract" and n_emb >= 6:
                    kills.append({"phase": "extract", "models_complete": n_emb, "time": now()})
                    kill_tree(p)
                    break
                time.sleep(0.5)
        left = ds_scopes()
        rc = launch(cfg, "c6")
        s6 = summary(cfg)
        interrupted = sum(1 for lv in ("R", "A") for f in (DC_lroot(cfg, lv) / "state").glob("*.json")
                          for a_ in json.loads(f.read_text())["attempts"] if a_["result"] == "interrupted")
        moved = sorted(str(x.relative_to(root.parent)) for x in root.parent.rglob("*.incomplete_*"))
        s6.update({"kills": kills, "scopes_left_after_kills": left, "rc_after_resume": rc, "interrupted_attempts": interrupted,
                   "incomplete_moved_aside": moved[:10]})
        s6["pass"] = bool(len(kills) == 2 and rc == 0 and s6["complete"] and s6["launches"] == 3 and not left
                          and s6["verify_all_ok"] and s6.get("analysis") is not None)
        C["6_kill_resume"] = s6
        print("case 6", json.dumps(s6)[:1500], flush=True)

    if want("7"):
        # 7 評価できない (F < 30): the frozen function's record; the chain completes
        cfg = ds_world("c7", cfgM, n=40)
        rc = launch(cfg, "c7")
        s7 = summary(cfg)
        s7["rc"] = rc
        s7["stopped_record"] = jl(Path(cfg["root"]) / "analysis" / "ds007857_stopped.json")
        s7["pass"] = bool(rc == 0 and s7["complete"] and s7["result"] == "評価できない" and s7["stopped_record"]
                          and s7["stopped_record"]["result"] == "評価できない"
                          and not (Path(cfg["root"]) / "analysis" / "ext2_ds007857_results_v1.json").exists())
        s7["stopped_record"] = {k: s7["stopped_record"][k] for k in ("counts", "result", "rule")} if s7["stopped_record"] else None
        C["7_not_evaluable"] = s7
        print("case 7", json.dumps(s7)[:1200], flush=True)

    if want("9"):
        # 9 the main results file missing -> stop before analyze
        fake = SCR / "main_no_results"
        fake.mkdir()
        (fake / "CHAIN_COMPLETE.json").write_text(json.dumps({"completed": now(), "note": "rehearsal: no results file"}))
        cfg = ds_world("c9", cfgM, n=40, main_root=fake)
        rc = launch(cfg, "c9")
        st = jl(Path(cfg["root"]) / "DS007857_STOPPED.json")
        stt = jl(Path(cfg["root"]) / "DS007857_STATUS.json") or {}
        C["9_main_results_missing"] = {"rc": rc, "stage": st and st["stage"], "reason": st and st["reason"],
                                       "features_ok": stt.get("stages", {}).get("features", {}).get("result"),
                                       "analysis_dir": (Path(cfg["root"]) / "analysis").exists()}
        C["9_main_results_missing"]["pass"] = bool(rc == 2 and st and st["stage"] == "analyze" and "main results file is missing" in st["reason"]
                                                   and C["9_main_results_missing"]["features_ok"] == "ok"
                                                   and not C["9_main_results_missing"]["analysis_dir"])
        print("case 9", C["9_main_results_missing"], flush=True)

    rec["all_pass"] = all(v.get("pass") for v in C.values())
    rec["seconds"] = round(time.time() - t0)
    rec["scopes_running_at_end"] = ds_scopes()
    OUT.write_text(json.dumps(rec, indent=1, default=str, ensure_ascii=False))
    print(f"all_pass={rec['all_pass']} ({rec['seconds']} s) -> {OUT}", flush=True)
    if not keep:
        shutil.rmtree(SCR)
        print(f"scratch deleted: {SCR}", flush=True)
    return 0 if rec["all_pass"] else 1


def DC_lroot(cfg, lv):
    import ext2_ds007857_chain_v1 as DC
    return DC.lroot(cfg, lv)


if __name__ == "__main__":
    sys.exit(main())
