#!/usr/bin/env python
"""EXT2 chain v1 rehearsal (instruction artifacts/CC_instruction_ext2_analysis_code_and_chain_v1.md, H7). SYNTHETIC only.

A synthetic world per case under /data1/test/readyneuro/ext2/scratch/chain_rehearsal_v1/<case>/ (deleted afterwards):
108 subjects (9 studies x 6 F / 6 M, synthetic labels), R shards (native-like) and A shards (a fake affine build root
with BUILD_COMPLETE.json, QC records, transforms, done marks, work manifests), ext1-like inputs made by the frozen code
(select_subjects on the R shards, compute_features, an ext1-like record from u5_run), fake extraction (the chain's
fake_extract, honoured only under the scratch parent), and the 9-subject canary reference made the way the pilot made
it (select on the 9 alone, then the same extraction). The chain itself (scripts/ext2_chain_v1.py) runs unchanged through
its `_rehearsal <config> start` entry (no guard flag), with real select / verify / features / analyze stages.
Resources: every stage in a memory-limited scope (<= 6 GiB, one stage at a time), <= 2 threads / processes per stage.
Run:  .venv/bin/python scripts/ext2_chain_rehearsal_v1.py   -> artifacts/ext2_chain_rehearsal_v1.json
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
SCR = Path("/data1/test/readyneuro/ext2/scratch/chain_rehearsal_v1")
OUT = REPO / "artifacts" / "ext2_chain_rehearsal_v1.json"
PY, PROBE = str(REPO / ".venv" / "bin" / "python"), "/data1/test/venvs/b31-probe/bin/python"
CHAIN = REPO / "scripts" / "ext2_chain_v1.py"
REV = "42a31cfb053703cd5d20620699d79d6672ba14a4"
N_STUDIES, N_F, N_M = 9, 6, 6
THREADS = {"OMP_NUM_THREADS": "2", "OPENBLAS_NUM_THREADS": "2", "MKL_NUM_THREADS": "2", "CUDA_VISIBLE_DEVICES": ""}


def now():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def subjects():
    return [(f"dsR{s:02d}", f"{s:02d}{i:02d}", "F" if i < N_F else "M") for s in range(N_STUDIES) for i in range(N_F + N_M)]


def rnd(key: str, salt: str) -> float:
    return int(hashlib.sha256(f"{key}|{salt}".encode()).hexdigest()[:8], 16) / 2**32 - 0.5


def manifest_item(st, lab):
    return {"key": f"{st}__{lab}", "sources": {"runs": [{"run": "func_rest_0", "tr_acq": 2.0,
                                                          "uri": f"https://s3.amazonaws.com/openneuro.org/{st}/sub-{lab}/func/sub-{lab}_task-rest_bold.nii.gz"}]}}


# ============================================================================= world
def make_world(case: str, *, E1=(), E3=(), E4=(), missing=(), differs=(), canary_break=None, aborted=False,
               short=()) -> dict:
    """Returns the chain config of the case. E1/E3/E4: shard keys; missing: A shards without the std member; differs:
    A shards with 320 frames (other K18 blocks); short: A shards with 200 frames (K = 18 not feasible -> E5)."""
    import numpy as np

    import b31_posthoc_q5_v1 as q5
    import ext1_analysis_v4 as e4
    import ext2_chain_v1 as C
    import ext2_synthetic_world_v1 as W

    root = SCR / case
    if root.exists():
        shutil.rmtree(root)
    w = root / "world"
    subs = subjects()
    keys = [f"{s}__{l}" for s, l, _ in subs]
    canary = [f"dsR{s:02d}__{s:02d}00" for s in range(N_STUDIES)]
    (w / "cohort_ids.txt").parent.mkdir(parents=True)
    (w / "cohort_ids.txt").write_text("".join(f"{k}\n" for k in keys))
    (w / "canary.txt").write_text("".join(f"{k}\n" for k in canary))
    with open(w / "labels.csv", "w", newline="") as fh:                          # SYNTHETIC labels
        wr = csv.writer(fh, lineterminator="\n")
        wr.writerow(["study", "subject", "sex", "n_rest_plain", "t1_builder_choice", "eligible"])
        for s, l, x in subs:
            wr.writerow([s, f"sub-{l}", x, 1, "", "True"])
    # R shards (size and mean level carry the synthetic sex); A shards (size normalised, sex-free size/position jitter so GEO varies; mean level kept)
    Rsh, b = w / "ext1" / "shards", w / "build"
    Ash = b / "affine" / "shards" / "train" / C.AFFINE_SPACE
    for (s, l, x), k in zip(subs, keys):
        size = 1.0 + (0.05 if x == "M" else -0.03) + 0.03 * rnd(k, "size")
        level = 100.0 + (3.0 if x == "F" else 0.0) + 2.0 * rnd(k, "level")
        W.write_shard(Rsh / f"{k}.tar", k, size=size, mean_level=level, seed=int(1e6 * (rnd(k, "seed") + 0.5)))
        if k in E1:
            continue
        fr = 320 if k in differs else (200 if k in short else 300)
        W.write_shard(Ash / f"{k}.tar", k, size=1.0 + 0.06 * rnd(k, "sizeA"), mean_level=level, frames=(fr,),
                      center_shift=tuple(3.0 * rnd(k, f"shiftA{a}") for a in "xyz"),
                      seed=int(1e6 * (rnd(k, "seedA") + 0.5)), omit=("std",) if k in missing else (), space=C.AFFINE_SPACE)
        (b / "affine" / "work" / k / "results").mkdir(parents=True)
        (b / "affine" / "work" / k / "results" / "subjects.json").write_text(json.dumps({"items": [manifest_item(s, l)]}))
        M = np.eye(4)
        M[:3, :3] = np.diag([size * (1 + 0.01 * rnd(k, "ax")), size, size * (1 - 0.01 * rnd(k, "az"))])
        if k in E3:
            M[:3, :3] = np.diag([0.7, 0.7, 0.7])                                 # det(T1 -> template) = 2.9
        (b / "affine" / "transforms" / k).mkdir(parents=True)
        np.savetxt(b / "affine" / "transforms" / k / "mni_to_t1_ras.txt", M)
        det = float(1.0 / np.linalg.det(M[:3, :3]))
        sv = sorted((float(v) for v in np.linalg.svd(np.linalg.inv(M[:3, :3]), compute_uv=False)), reverse=True)
        vr = 0.08 if k in E4 else 0.01 * rnd(k, "vr")
        g = {"det_T1_to_template": det, "singular_values_T1_to_template": sv, "volume_ratio_minus_1": vr,
             "runs": {"00": {"coverage": 0.9 + 0.05 * rnd(k, "cov")}}}
        (b / "affine" / "qc").mkdir(parents=True, exist_ok=True)
        (b / "affine" / "qc" / f"{k}.json").write_text(json.dumps({"geometry": g, "flags": {
            "E3_det_out_of_range": not (0.5 <= det <= 2.0), "E4_volume_mismatch": abs(vr) > 0.05}}))
        (b / "affine" / "done").mkdir(parents=True, exist_ok=True)
        (b / "affine" / "done" / f"{k}.json").write_text(json.dumps({"key": k}))
    flags = {"E3_det_out_of_range": sorted(E3), "E4_volume_mismatch": sorted(E4)}
    if aborted:
        (b / "BUILD_ABORTED.json").write_text(json.dumps({"reason": "rehearsal: canary mismatch (synthetic)"}))
    else:
        (b / "BUILD_COMPLETE.json").write_text(json.dumps({"failed_list": [{"key": k, "attempts": []} for k in sorted(E1)],
                                                           "qc_flags": flags, "canary": {"state": "passed"}}))
    # ext1-like inputs through the frozen code
    man_R = {k: {"runs": manifest_item(s, l)["sources"]["runs"], "shard": k} for (s, l, _), k in zip(subs, keys)}
    bases = [{"study": s, "subject": f"sub-{l}", "shard": k, "ranking_sha256": e4.h(f"{s}|sub-{l}|ext1"), "rank_within_study": ""}
             for (s, l, _), k in zip(subs, keys)]
    rows, c18, c16, exc, _ = e4.select_subjects(bases, man_R, Rsh, "ext1")
    assert not exc, exc
    sel = w / "ext1" / "selection"
    sel.mkdir(parents=True)
    q5.write_csv(sel / "final_runs.csv", rows, q5.RUN_COLUMNS)
    q5.write_csv(sel / "final_clips_k18.csv", c18, q5.CLIP_COLUMNS)
    q5.write_csv(sel / "final_clips_k16.csv", c16, q5.CLIP_COLUMNS)
    plan_R = q5.plan_from(sel, "ext1")
    order, f = e4.compute_features(plan_R, Rsh)
    feat = w / "ext1" / "features"
    feat.mkdir(parents=True)
    for n in ("D2", "Q1_absolute", "Q1_normalized"):
        np.save(feat / f"{n}.npy", f[n])
    with open(feat / "subject_order.csv", "w", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerows([("study", "subject"), *order])
    # fake HF caches with 2 small weight files (exercises the hashing line)
    ws = {}
    for cache, ident in (("main", "readyneuro-22373h/seed42"), ("hcpya", "hcpya-native/seed42")):
        p = w / f"hf_{cache}" / "models--medarc--CortexMAE-ReadyNeuro" / "snapshots" / REV / ident / "model.safetensors"
        p.parent.mkdir(parents=True)
        p.write_bytes(f"rehearsal {ident}".encode())
        ws[f"{cache}:{ident}"] = hashlib.sha256(p.read_bytes()).hexdigest()
    base = C.default_cfg()
    croot = root / "chain"
    cfg = {**base, "root": str(croot), "config_path": str(croot / "chain_config.json"), "rehearsal": True, "fake_extract": True,
           "build_root": str(b), "A_shards": str(Ash), "A_sel": str(croot / "select_A"), "features_dir": str(croot / "features"),
           "cohort_ids": str(w / "cohort_ids.txt"), "cohort_sha256": None, "n_cohort": len(keys),
           "canary_file": str(w / "canary.txt"), "canary_ref": str(w / "pilot_ref"), "ext1_shards": str(Rsh),
           "ext1_sel": str(sel), "ext1_results": str(w / "ext1" / "ext1_results.json"), "labels_csv": str(w / "labels.csv"),
           "ext1_emb": str(w / "ext1" / "emb"), "ext1_emb_random": str(w / "ext1" / "emb_random"), "ext1_feat": str(feat),
           "hf_cache_main": str(w / "hf_main"), "hf_cache_hcpya": str(w / "hf_hcpya"), "device": "cpu", "cpu_threads": 2,
           "analyze_processes": 2, "n_boot": 30, "wait_seconds": 2, "poll_seconds": 1, "min_free_bytes": 10**9,
           "limits_gib": {"build_check": 2, "select_A": 4, "extract_A": 6, "extract_R_hcpya": 6, "verify": 4, "features": 4,
                          "analyze": 6},
           "required_tags": ["ext2-analysis-plan-v3", "ext2-analysis-plan-v3-amend1"], "code_tag": None, "weights_sha256": ws}
    # R embeddings (13 + 5) with the same fake extraction, on the R plan
    for kind, ident in [("ckpt", c) for c in cfg["ckpts"]] + [("random", s) for s in cfg["random_seeds"]]:
        out = (Path(cfg["ext1_emb"]) / ident) if kind == "ckpt" else (Path(cfg["ext1_emb_random"]) / f"seed{ident}" / C.ARCH)
        C.fake_extract(cfg, "R_hcpya", kind, ident, plan_R, out)
    # canary reference: the 9 alone through select, then the same extraction (as the pilot)
    man_A = {k: {"runs": manifest_item(k.split("__")[0], k.split("__")[1])["sources"]["runs"], "shard": k} for k in canary}
    b9 = [x for x in bases if x["shard"] in canary]
    r9, a9, b9_, _, _ = e4.select_subjects(b9, man_A, Ash, "ext1")
    k18_9, k16_9 = {}, {}
    for c in a9:
        k18_9.setdefault(c["shard"], []).append(c)
    for c in b9_:
        k16_9.setdefault(c["shard"], []).append(c)
    plan9 = (sorted(r9, key=lambda r: (r["study"], r["subject"])), k18_9, k16_9)
    for kind, ident in C.CANARY_MODELS:
        out = (w / "pilot_ref" / "affine" / ident) if kind == "ckpt" else (w / "pilot_ref" / "affine_random_init" / f"seed{ident}" / C.ARCH)
        C.fake_extract(cfg, "A", kind, ident, plan9, out)
    if canary_break:
        kind, ident = canary_break
        d = (w / "pilot_ref" / "affine_random_init" / f"seed{ident}" / C.ARCH) if kind == "random" else (w / "pilot_ref" / "affine" / ident)
        z = d / "clips" / f"{canary[3]}.npz"
        with np.load(z) as a:
            arrs = {n: a[n].copy() for n in a.files}
        arrs["mean1024"][0, 0] = np.nextafter(arrs["mean1024"][0, 0], np.float32(np.inf))   # one ulp
        np.savez(z, **arrs)
    # ext1-like record: u5_run on the synthetic R arrays (b31-probe venv; synthetic labels)
    code = (
        "import sys,json;sys.dont_write_bytecode=True;sys.path.insert(0,'/home/test/CortexMAE-ReadyNeuro/scripts')\n"
        "import numpy as np, csv, ext2_analysis_v1 as A\nfrom pathlib import Path\ncfg=json.loads(open(sys.argv[1]).read())\n"
        "keys=sorted(A.key_of(k) for k in Path(cfg['cohort_ids']).read_text().split())\n"
        "sx={(r['study'],r['subject']):r['sex'] for r in csv.DictReader(open(cfg['labels_csv']))}\n"
        "st=np.array([k[0] for k in keys],dtype=object);s=np.array([sx[k] for k in keys],dtype=object)\n"
        "_,k18,_=A.plan_from(Path(cfg['ext1_sel']))\n"
        "rec={'D2':{'balanced_accuracy_pooled':A.sex_ba(A.load_feature(Path(cfg['ext1_feat']),'D2',keys),st,s)}}\n"
        "for c in cfg['ckpts']: rec[c]={'balanced_accuracy_pooled':A.sex_ba(A.load_emb(Path(cfg['ext1_emb'])/c,keys,k18),st,s)}\n"
        "open(cfg['ext1_results'],'w').write(json.dumps({'H2':{'per_feature_set':rec}}))\n")
    (w / "cfg.json").write_text(json.dumps(cfg))
    r = subprocess.run([PROBE, "-c", code, str(w / "cfg.json")], env={**os.environ, **THREADS}, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-2000:]
    return cfg


# ============================================================================= running the chain
def launch(cfg, case, mode="start", wait=True):
    cp = SCR / case / "world" / "chain_cfg.json"
    cp.write_text(json.dumps(cfg))
    log = open(SCR / case / f"chain_console_{mode}.log", "a")
    p = subprocess.Popen([PY, str(CHAIN), "_rehearsal", str(cp), mode], stdout=log, stderr=subprocess.STDOUT,
                         cwd=str(REPO), env={**os.environ, **THREADS}, start_new_session=True)
    if not wait:
        return p
    return p.wait()


def jl(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


def chain_scopes():
    r = subprocess.run(["systemctl", "--user", "list-units", "--type=scope", "--state=running", "--plain", "--no-legend",
                        "ext2-chain-*"], capture_output=True, text=True)
    return [ln.split()[0] for ln in r.stdout.splitlines() if ln.strip()]


def results(cfg):
    r = Path(cfg["root"]) / "analysis"
    return jl(r / "ext2_results_v1.json"), jl(r / "analysis_stopped.json")


def case_normal(name, **world):
    t0 = time.time()
    cfg = make_world(name, **world)
    t1 = time.time()
    rc = launch(cfg, name)
    root = Path(cfg["root"])
    res, stop = results(cfg)
    comp = jl(root / "CHAIN_COMPLETE.json")
    ver = jl(root / "verify" / "embedding_verification.json")
    out = {"rc": rc, "complete": comp is not None, "stopped": jl(root / "CHAIN_STOPPED.json"), "analysis_stopped": stop,
           "world_seconds": round(t1 - t0), "chain_seconds": round(time.time() - t1),
           "stage_seconds": {s: v.get("seconds") for s, v in (jl(root / "CHAIN_STATUS.json") or {}).get("stages", {}).items()},
           "stage_peak_bytes": {s: v.get("memory_peak_bytes") for s, v in (jl(root / "CHAIN_STATUS.json") or {}).get("stages", {}).items()},
           "verify_all_ok": ver and ver["all_ok"], "canary": ver and ver["canary"]}
    if res:
        out.update({"check_3_10_ok": all(v["ok"] for v in res["check_3_10"].values()), "n_paired": res["cohort"]["n_paired"],
                    "GEO": {k: res["main"]["GEO"][k] for k in ("BA_R", "BA_A", "rho", "status")},
                    "EMB": {k: res["main"]["EMB"][k] for k in ("BA_R", "BA_A", "rho", "status")},
                    "row": res["main"]["interpretation_row"]["key"], "n_differ_3_9": res["main"]["time_selection_3_9"]["n_differ"],
                    "dense": {"run": res["secondary"]["S2"]["run"], "excluded": res["secondary"]["S2"]["n_excluded_missing_member"]},
                    "eligibility": res["cohort"]["eligibility"], "summary_md": (root / "analysis" / "ext2_results_summary_v1.md").exists()})
    return cfg, out


def main() -> int:
    t0 = time.time()
    SCR.mkdir(parents=True, exist_ok=True)
    rec = {"created": now(), "scratch": str(SCR), "cases": {}}
    keys = [f"{s}__{l}" for s, l, _ in subjects()]
    C = rec["cases"]

    # 1 normal completion (3 subjects with other K18 blocks -> 3.9; 1 E3, 1 E4 -> excluded)
    cfg1, C["1_normal"] = case_normal("c1", differs=keys[5:8], E3=[keys[20]], E4=[keys[31]])
    c1 = C["1_normal"]
    c1["pass"] = bool(c1["rc"] == 0 and c1["complete"] and c1.get("check_3_10_ok") and c1["verify_all_ok"]
                      and c1.get("n_differ_3_9") == 3 and c1.get("n_paired") == 106 and c1.get("summary_md"))
    print("case 1", c1, flush=True)

    # 8 analyze refuses when results exist (stage command directly; then the chain again)
    a = Path(cfg1["root"]) / "analysis" / "ext2_results_v1.json"
    h0 = hashlib.sha256(a.read_bytes()).hexdigest()
    r = subprocess.run([PROBE, str(REPO / "scripts" / "ext2_analysis_v1.py"), "analyze", "--config",
                        str(Path(cfg1["root"]) / "analysis_config.json")], capture_output=True, text=True,
                       env={**os.environ, **THREADS, "OMP_NUM_THREADS": "1"})
    rc2 = launch(cfg1, "c1", mode="start")
    C["8_analyze_refuses"] = {"analyze_rc": r.returncode, "message": r.stdout.strip()[-200:], "results_unchanged":
                              hashlib.sha256(a.read_bytes()).hexdigest() == h0, "chain_again_rc": rc2,
                              "chain_note": (jl(Path(cfg1["root"]) / "CHAIN_STATUS.json") or {})["stages"]["analyze"].get("note")}
    C["8_analyze_refuses"]["pass"] = bool(r.returncode == 4 and C["8_analyze_refuses"]["results_unchanged"] and rc2 == 0)
    print("case 8", C["8_analyze_refuses"], flush=True)

    # 2 BUILD_ABORTED stop (+ refusal while CHAIN_STOPPED.json exists)
    cfg = make_world("c2", aborted=True)
    rc = launch(cfg, "c2")
    st = jl(Path(cfg["root"]) / "CHAIN_STOPPED.json")
    rc_again = launch(cfg, "c2")
    C["2_build_aborted"] = {"rc": rc, "stopped": st, "relaunch_rc": rc_again,
                            "pass": bool(rc == 2 and st and st["stage"] == "wait_build" and "rehearsal" in st["reason"] and rc_again == 2)}
    print("case 2", C["2_build_aborted"], flush=True)

    # 3 extraction canary mismatch (random-init 101, one subject, one ulp)
    cfg = make_world("c3", canary_break=("random", "101"))
    rc = launch(cfg, "c3")
    root = Path(cfg["root"])
    st, es = jl(root / "CHAIN_STOPPED.json"), jl(root / "extract_stop.json")
    started_after = [m for m in ("hcpya-native/seed42", "hcpya-mni/seed42") if (root / "embeddings" / "A" / m).exists()]
    C["3_canary_mismatch"] = {"rc": rc, "stage": st and st["stage"], "extract_stop": es, "part0_models_after_mismatch": started_after,
                              "canary_files": sorted(p.name for p in (root / "canary").glob("*.json"))}
    C["3_canary_mismatch"]["pass"] = bool(rc == 2 and st and st["stage"] == "extract_A" and es and "canary mismatch random:101" in es["reason"]
                                          and not started_after and not (root / "analysis").exists())
    print("case 3", C["3_canary_mismatch"], flush=True)

    # 5 >= 33 ineligible stop (E1 11, E3 11, E4 11)
    cfg = make_world("c5", E1=keys[:11], E3=keys[11:22], E4=keys[22:33])
    rc = launch(cfg, "c5")
    st = jl(Path(cfg["root"]) / "CHAIN_STOPPED.json")
    bc = jl(Path(cfg["root"]) / "build_check.json")
    C["5_ineligible_33"] = {"rc": rc, "stage": st and st["stage"], "counts": bc and bc["counts"],
                            "pass": bool(rc == 2 and st["stage"] == "build_check" and bc["counts"]["union"] == 33)}
    print("case 5", C["5_ineligible_33"], flush=True)

    # 4 3.10 match-check stop (record perturbed by 1e-9): reuse a copy of case 1's chain outputs up to features
    w4 = SCR / "c4"
    if w4.exists():
        shutil.rmtree(w4)
    shutil.copytree(SCR / "c1", w4, symlinks=True)
    cfg4 = json.loads(json.dumps(cfg1).replace(str(SCR / "c1"), str(w4)))
    r4 = jl(Path(cfg4["ext1_results"]))
    r4["H2"]["per_feature_set"]["D2"]["balanced_accuracy_pooled"] += 1e-9
    Path(cfg4["ext1_results"]).write_text(json.dumps(r4))
    shutil.move(str(Path(cfg4["root"]) / "analysis"), str(Path(cfg4["root"]) / "analysis.from_case1"))
    stt = jl(Path(cfg4["root"]) / "CHAIN_STATUS.json")
    stt["stages"].pop("analyze")
    (Path(cfg4["root"]) / "CHAIN_STATUS.json").write_text(json.dumps(stt))
    (Path(cfg4["root"]) / "CHAIN_COMPLETE.json").rename(Path(cfg4["root"]) / "CHAIN_COMPLETE.from_case1.json")
    rc = launch(cfg4, "c4")
    st = jl(Path(cfg4["root"]) / "CHAIN_STOPPED.json")
    res, stop = results(cfg4)
    C["4_match_check"] = {"rc": rc, "stage": st and st["stage"], "analysis_stopped_rule": stop and stop["rule"],
                          "D2": stop and stop["check_3_10"]["D2"], "results_written": res is not None,
                          "note": "case 1's chain outputs copied; only the record and the analyze stage reset"}
    C["4_match_check"]["pass"] = bool(rc == 2 and st["stage"] == "analyze" and stop and stop["rule"].startswith("3.10") and res is None)
    print("case 4", C["4_match_check"], flush=True)

    # 6 fewer than 8 retained studies: 2 studies lose 2 women each (E5 through select: 200 frames, K = 18 not feasible)
    # (index 0 of each study is a canary subject; an excluded canary subject stops extraction, so they are not used here)
    cfg6, C["6_studies_lt_8"] = case_normal("c6", short=[keys[1], keys[2], keys[13], keys[14]])
    c6 = C["6_studies_lt_8"]
    c6["pass"] = bool(c6["rc"] == 2 and c6["analysis_stopped"] and c6["analysis_stopped"]["rule"] == "retained studies < 8"
                      and c6["analysis_stopped"]["n_retained"] == 7 and c6["stopped"]["stage"] == "analyze"
                      and c6["analysis_stopped"]["eligibility"]["A_counts"]["E5"] == 4)
    print("case 6", c6, flush=True)

    # 7 kill during extract_A, then the same command again
    cfg = make_world("c7")
    root = Path(cfg["root"])
    p = launch(cfg, "c7", wait=False)
    killed_at, t_k = None, time.time()
    while time.time() - t_k < 1800:
        s = jl(root / "CHAIN_STATUS.json") or {}
        done_models = list((root / "embeddings" / "A").glob("*/*/extraction_run.json")) if (root / "embeddings" / "A").exists() else []
        if s.get("current_stage") == "extract_A" and len(done_models) >= 2:
            killed_at = {"stage": "extract_A", "models_complete": len(done_models), "time": now()}
            os.killpg(p.pid, signal.SIGKILL)
            for u in chain_scopes():
                subprocess.run(["systemctl", "--user", "kill", "-s", "SIGKILL", u], capture_output=True)
            break
        if p.poll() is not None:
            break
        time.sleep(0.5)
    p.wait()
    time.sleep(2)
    left = chain_scopes()
    rc = launch(cfg, "c7")
    res, _ = results(cfg)
    stt = jl(root / "CHAIN_STATUS.json")
    C["7_kill_resume"] = {"killed_at": killed_at, "scopes_left_after_kill": left, "rc_after_resume": rc,
                          "complete": (root / "CHAIN_COMPLETE.json").exists(), "launches": len(stt.get("launches", [])),
                          "incomplete_dirs_moved_aside": sorted(str(x.relative_to(root)) for x in root.rglob("*.incomplete_*")),
                          "check_3_10_ok": res and all(v["ok"] for v in res["check_3_10"].values())}
    C["7_kill_resume"]["pass"] = bool(killed_at and rc == 0 and C["7_kill_resume"]["complete"] and res and not left
                                      and C["7_kill_resume"]["launches"] == 2)
    print("case 7", C["7_kill_resume"], flush=True)

    # 9 missing mean/std members: excluded from DENSE only, the run completes
    cfg9, C["9_missing_members"] = case_normal("c9", missing=keys[40:43])
    c9 = C["9_missing_members"]
    feat_m = jl(Path(cfg9["root"]) / "features" / "A" / "dense_missing.json")
    c9["dense_missing_listed"] = feat_m and feat_m["missing"]
    c9["pass"] = bool(c9["rc"] == 0 and c9["complete"] and c9.get("dense") == {"run": True, "excluded": 3}
                      and c9["dense_missing_listed"] == keys[40:43])
    print("case 9", c9, flush=True)

    rec["all_pass"] = all(v.get("pass") for v in C.values())
    rec["seconds"] = round(time.time() - t0)
    rec["scopes_running_at_end"] = chain_scopes()
    OUT.write_text(json.dumps(rec, indent=1, default=str))
    print(f"all_pass={rec['all_pass']} ({rec['seconds']} s) -> {OUT}", flush=True)
    return 0 if rec["all_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
