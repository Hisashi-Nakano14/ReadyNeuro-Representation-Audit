#!/usr/bin/env python
"""EXT2 pilot v2, D4 rehearsal (copy of scripts/ext2_pilot_rehearsal_v1.py pointed at the v2 scripts): the whole pilot
(scripts/ext2_pilot_v2.py + scripts/ext2_pilot_build_v2.py, every stage) on SYNTHETIC data, CPU only.

No real image, no label and no GPU is used. The guard flag of the pilot is never used: the rehearsal calls the pilot's
start() with its own configuration (device "cpu", 2 synthetic subjects, fake imaging tools from
research_tests/ext2_synthetic_v1.py; lta_convert is the real FreeSurfer binary). Everything is written under
/data1/test/readyneuro/ext2/scratch/pilot_rehearsal_v2 and deleted at the end; the record is
artifacts/ext2_pilot_rehearsal_v2.json. In step 3 the perturbed subject is rebuilt and K1 v2 goes through (b1).

  1  synthetic raw for dsSYN01__01 and dsSYN02__01 (BIDS bucket layout as ext1's raw mirror; no participants.tsv)
  2  stand-ins for the ext1 inputs: "existing" shards built with the UNCHANGED builder (dsSYN02 with a small fake
     motion perturbation, so that K1 (a) fails for it and the noise-floor path runs), with synthetic age / sex keys
     added to the bundle json as ext1's builder adds them; ext1-style selection (frozen code), a status csv, and the
     "existing" 22373h embeddings extracted on the CPU
  3  the pilot: start() -> all stages in their memory-limited scopes (build, noise_floor, select_affine, extract,
     features, verify)
  4  stop and resume: one unknown model is added -> extract fails -> the pilot stops with a reason; the same start()
     without it resumes (finished models are skipped, the features output is moved aside, verify is redone)
  5  checks on the outputs (K2 determinants against the fake transforms, overlays, no CUDA initialised, no GPU process)

Run (CC, <= 8 threads, in a memory-limited scope; about 30-40 min):
  systemd-run --user --scope -p MemoryMax=48G -p MemorySwapMax=0 env CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=8 \
      /home/test/CortexMAE-ReadyNeuro/.venv/bin/python scripts/ext2_pilot_rehearsal_v2.py
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tarfile  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path.insert(0, str(REPO / "scripts"))
import ext2_pilot_v2 as P  # noqa: E402

SCR = Path("/data1/test/readyneuro/ext2/scratch/pilot_rehearsal_v2")
OUT = REPO / "artifacts" / "ext2_pilot_rehearsal_v2.json"
SYN = REPO / "research_tests" / "ext2_synthetic_v1.py"
KEYS = ["dsSYN01__01", "dsSYN02__01"]
PERTURBED = "dsSYN02"
SYN_AGE, SYN_SEX = 37.123456, "SYNTHETICSEXVALUE"
TIMING_KEYS = {"seconds", "created", "wall_seconds", "ended", "started"}
log_lines: list[str] = []


def say(msg: str) -> None:
    line = f"{P.now()} {msg}"
    log_lines.append(line)
    print(f"[rehearsal] {msg}", flush=True)


def gpu_processes() -> str:
    r = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else f"nvidia-smi rc={r.returncode}"


def rehearsal_cfg(root: Path, base: dict) -> dict:
    cfg = P.default_cfg()
    cfg.update({
        "root": str(root), "config_path": str(root / "pilot_config.json"), "subjects_file": str(SCR / "subjects.txt"),
        "raw_root": str(SCR / "raw"), "ext1_shards": str(SCR / "pre" / "rigid_regress" / "shards" / "train" / "native"),
        "ext1_sel": str(SCR / "fake_ext1_selection"), "ext1_preprocess_status": str(SCR / "fake_preprocess_status.csv"),
        "ext1_emb_22373h": str(SCR / "pre" / "embeddings" / "rigid_regress" / "readyneuro-22373h" / "seed42"),
        "ext1_emb_dirs": [str(SCR / "pre" / "embeddings")], "tools_bin": str(SCR / "fake_bin"),
        "device": "cpu", "procs": 2, "noise_procs": 1, "min_free_bytes": 10**9,
        "limits_gib": {"build": 24, "noise_floor": 16, "select_affine": 8, "extract": 24, "features": 8, "verify": 12},
        "rehearsal": True})
    cfg.update(base)
    return cfg


def rn_env(extra: dict | None = None) -> dict:
    e = {k: v for k, v in os.environ.items() if k not in ("AWS_PROFILE", "EXT2_FAKE_PERTURB")}
    e.update({"CUDA_VISIBLE_DEVICES": "", "PYTHONDONTWRITEBYTECODE": "1"})
    e.update(extra or {})
    return e


def run(cmd: list[str], env: dict, log: Path) -> int:
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "a") as fh:
        fh.write(f"=== {P.now()} {' '.join(cmd)}\n")
        fh.flush()
        return subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=str(REPO)).returncode


def fake_status(root: Path) -> str:
    """A PILOT_STATUS.json with a run id (the children's guard), for the stand-in builds / extraction of step 2."""
    root.mkdir(parents=True, exist_ok=True)
    rid = uuid.uuid4().hex
    (root / "PILOT_STATUS.json").write_text(json.dumps({"run_id": rid, "note": "rehearsal stand-in inputs"}))
    return rid


def add_label_keys(src: Path, dst: Path, key: str) -> None:
    """Copy a shard, inserting SYNTHETIC "age" / "sex" after "accession" in the bundle json (where ext1's builder puts
    them); every other member keeps its bytes and header."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(src) as a, tarfile.open(dst, "w", format=a.format) as b:
        for m in a.getmembers():
            data = a.extractfile(m).read()
            if m.name == f"{key}.json":
                j = json.loads(data)
                out = {}
                for k, v in j.items():
                    out[k] = v
                    if k == "accession":
                        out["age"], out["sex"] = SYN_AGE, SYN_SEX   # synthetic, distinctive (searched for in step 5)
                data = json.dumps(out).encode()
                m = _copy_info(m, len(data))
            b.addfile(m, io.BytesIO(data))
    Path(str(dst) + ".done").write_bytes(b"")


def _copy_info(m: tarfile.TarInfo, size: int) -> tarfile.TarInfo:
    n = tarfile.TarInfo(m.name)
    for k in ("mtime", "mode", "uid", "gid", "uname", "gname", "type"):
        setattr(n, k, getattr(m, k))
    n.size = size
    return n


def select_existing(cfg: dict) -> dict:
    """ext1's selection (frozen code, same call as the pilot's select_affine) on the stand-in existing shards."""
    import b31_posthoc_q5_v1 as q5
    import ext1_analysis_v4 as e4
    sd = Path(cfg["ext1_shards"])
    manifest = {}
    for p in sorted((SCR / "pre" / "noise_floor" / "work").glob("*/results/subjects.json")):
        for it in json.loads(p.read_text())["items"]:
            manifest[it["key"]] = {"runs": it["sources"]["runs"], "shard": it["key"]}
    bases = [{"study": k.split("__")[0], "subject": f"sub-{k.split('__', 1)[1]}", "shard": k,
              "ranking_sha256": e4.h(f"{k.split('__')[0]}|sub-{k.split('__', 1)[1]}|ext1"), "rank_within_study": ""}
             for k in sorted(KEYS)]
    rows, c18, c16, excluded, _ = e4.select_subjects(bases, manifest, sd, "ext1", available=None)
    out = Path(cfg["ext1_sel"])
    out.mkdir(parents=True, exist_ok=True)
    q5.write_csv(out / "final_runs.csv", rows, q5.RUN_COLUMNS)
    q5.write_csv(out / "final_clips_k18.csv", c18, q5.CLIP_COLUMNS)
    q5.write_csv(out / "final_clips_k16.csv", c16, q5.CLIP_COLUMNS)
    return {"included": [r["shard"] for r in rows], "excluded": [(e["shard"], e["reason"]) for e in excluded],
            "patches": {r["shard"]: r["cortical_patches"] for r in rows}, "frames": {r["shard"]: r["frames"] for r in rows}}


def main() -> int:
    t_all = time.time()
    if os.environ.get("CUDA_VISIBLE_DEVICES", None) != "":
        sys.exit("run with CUDA_VISIBLE_DEVICES= (no GPU visible)")
    if SCR.exists():
        shutil.rmtree(SCR)
    SCR.mkdir(parents=True)
    rec = {"created": P.now(), "synthetic_only": True, "guard_flag_used": False, "scratch": str(SCR),
           "gpu_processes_before": gpu_processes(), "steps": {}}
    base = P.default_cfg()
    rn = base["rn_python"]

    # ---- 1 synthetic raw + fake tools
    t0 = time.time()
    setup = (f"import sys; sys.path.insert(0, {str(REPO / 'research_tests')!r}); import ext2_synthetic_v1 as s; "
             f"from pathlib import Path; R = Path({str(SCR / 'raw')!r}); "
             f"s.make_subject_raw(R, 'dsSYN01', '01', seed=21, n_frames=170, tr=2.0, scale=0.80); "
             f"s.make_subject_raw(R, 'dsSYN02', '01', seed=22, n_frames=170, tr=2.0, scale=0.86); "
             f"s.install_fake_bin(Path({str(SCR / 'fake_bin')!r}), python={rn!r})")
    rc = run([rn, "-c", setup], rn_env(), SCR / "logs" / "setup.log")
    (SCR / "subjects.txt").write_text("\n".join(KEYS) + "\n")
    with open(SCR / "fake_preprocess_status.csv", "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["time", "attempt", "study", "subject", "key", "status", "seconds", "error"])
        for i, k in enumerate(KEYS):
            w.writerow([P.now(), 1, k.split("__")[0], f"sub-{k.split('__')[1]}", k, "ok", 100.0 * (i + 1), ""])
    rec["steps"]["1_synthetic_raw"] = {"rc": rc, "seconds": round(time.time() - t0, 1)}
    say(f"1 synthetic raw rc={rc}")
    if rc:
        return finish(rec, t_all, False)

    # ---- 2 stand-in ext1 inputs
    t0 = time.time()
    pre = rehearsal_cfg(SCR / "pre", {})
    pre["config_path"] = str(SCR / "pre" / "pre_config.json")
    rid = fake_status(SCR / "pre")
    Path(pre["config_path"]).write_text(json.dumps(pre, indent=1))
    benv = {**rn_env(), "PATH": f"{pre['tools_bin']}:/usr/local/bin:/usr/bin:/bin", "TEMPLATEFLOW_HOME": pre["templateflow"],
            "FS_LICENSE": pre["fs_license"], "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
            "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS": "1", "EXT2_PILOT_RUN_ID": rid, "EXT2_FAKE_PERTURB": PERTURBED}
    procs = []
    for k in KEYS:
        log = SCR / "logs" / f"pre_build_{k}.log"
        fh = open(log, "a")
        procs.append((k, fh, subprocess.Popen([rn, str(P.BUILD_SCRIPT), "build-one", "--config", pre["config_path"], "--level",
                                               "noise_floor", "--key", k], stdout=fh, stderr=subprocess.STDOUT, env=benv,
                                              cwd=pre["readyneuro_orig"])))
    pre_rc = {}
    for k, fh, p in procs:
        pre_rc[k] = p.wait()
        fh.close()
    say(f"2 stand-in existing shards (unchanged builder) rc={pre_rc}")
    if any(pre_rc.values()):
        rec["steps"]["2_stand_in_inputs"] = {"build_rc": pre_rc}
        return finish(rec, t_all, False)
    for k in KEYS:
        add_label_keys(SCR / "pre" / "noise_floor" / "shards" / "train" / "native" / f"{k}.tar",
                       Path(pre["ext1_shards"]) / f"{k}.tar", k)
    sel = select_existing(pre)
    say(f"2 stand-in selection {sel}")
    xenv = rn_env({"EXT2_PILOT_RUN_ID": rid, "HF_HUB_OFFLINE": "1", "OMP_NUM_THREADS": "8", "OPENBLAS_NUM_THREADS": "8",
                   "MKL_NUM_THREADS": "8"})
    xrc = run([pre["venv_python"], str(P.ME), "_stage", "extract-one", "--config", pre["config_path"], "--level",
               "rigid_regress", "--model", "ckpt:readyneuro-22373h/seed42"], xenv, SCR / "logs" / "pre_extract.log")
    rec["steps"]["2_stand_in_inputs"] = {"build_rc": pre_rc, "selection": sel, "extract_rc": xrc,
                                         "label_keys_added_to_stand_in_existing": ["age", "sex"],
                                         "perturbed_subject": PERTURBED, "seconds": round(time.time() - t0, 1)}
    say(f"2 stand-in existing embeddings rc={xrc}")
    if xrc or len(sel["included"]) != len(KEYS):
        return finish(rec, t_all, False)

    # ---- 3 the pilot, every stage
    t0 = time.time()
    cfg = rehearsal_cfg(SCR / "root", {})
    checks = P.read_only_checks(cfg)
    rec["steps"]["3_read_only_checks_on_rehearsal_cfg"] = [list(c) for c in checks]
    rc = P.start(cfg, checks)
    st = json.loads((SCR / "root" / "PILOT_STATUS.json").read_text())
    rec["steps"]["3_pilot"] = {"rc": rc, "status": st.get("status"), "seconds": round(time.time() - t0, 1),
                               "stages": {s: {k: st["stages"].get(s, {}).get(k) for k in
                                              ("result", "seconds", "memory_limit_gib", "memory_peak_bytes", "oom_kill",
                                               "scope_unit", "command")} for s in P.STAGES},
                               "complete_file": (SCR / "root" / "PILOT_COMPLETE.json").exists(),
                               "gpu_processes_after": gpu_processes()}
    say(f"3 pilot rc={rc} status={st.get('status')} {st.get('reason', '')}")
    if rc:
        rec["steps"]["3_pilot"]["reason"] = st.get("reason")
        return finish(rec, t_all, False)
    m1 = json.loads((SCR / "root" / "verify" / "pilot_metrics.json").read_text())
    shutil.copy(SCR / "root" / "verify" / "pilot_metrics.json", SCR / "root" / "verify" / "pilot_metrics.first_run.json")

    # ---- 4 stop and resume
    t0 = time.time()
    bad = rehearsal_cfg(SCR / "root", {})
    bad["models"] = {**bad["models"], "affine": bad["models"]["affine"] + [["ckpt", "readyneuro-nonexistent/seed0"]]}
    stp = json.loads((SCR / "root" / "PILOT_STATUS.json").read_text())
    for s in ("extract", "features", "verify"):
        stp["stages"][s]["result"] = "reset by the rehearsal"
    (SCR / "root" / "PILOT_STATUS.json").write_text(json.dumps(stp, indent=1))
    (SCR / "root" / "PILOT_COMPLETE.json").rename(SCR / "root" / "PILOT_COMPLETE.first.json")
    rc_bad = P.start(bad, [])
    st_bad = json.loads((SCR / "root" / "PILOT_STATUS.json").read_text())
    rc_res = P.start(cfg, [])
    st_res = json.loads((SCR / "root" / "PILOT_STATUS.json").read_text())
    ext_log = (SCR / "root" / "logs" / "extract.log").read_text(errors="replace")
    rec["steps"]["4_stop_and_resume"] = {
        "stop_rc": rc_bad, "stop_status": st_bad.get("status"), "stopped_at_stage": st_bad.get("stopped_at_stage"),
        "stop_reason": st_bad.get("reason"), "resume_rc": rc_res, "resume_status": st_res.get("status"),
        "launches": len(st_res.get("launches", [])),
        "skipped_complete_lines_in_extract_log": ext_log.count("skipped (complete)"),
        "features_moved_aside": sorted(p.name for p in (SCR / "root").glob("features.incomplete_*")),
        "complete_file": (SCR / "root" / "PILOT_COMPLETE.json").exists(), "seconds": round(time.time() - t0, 1)}
    say(f"4 stop rc={rc_bad} at {st_bad.get('stopped_at_stage')}; resume rc={rc_res} {st_res.get('status')}")

    # ---- 5 checks on the outputs
    import numpy as np
    sys.path.insert(0, str(REPO / "research_tests"))
    m = json.loads((SCR / "root" / "verify" / "pilot_metrics.json").read_text())
    det_fake = {"affine": float(np.linalg.det(np.array([[1.12, 0.06, 0.0], [0.0, 0.93, 0.04], [0.03, 0.0, 1.05]]))),
                "rigid": 1.0}
    k2 = m["K2"]["per_subject"]
    det_err = {k: {"affine": abs(k2[k]["det_T1_to_template"] - det_fake["affine"]),
                   "rigid": abs(m["K2"]["rigid_det_T1_to_template"][k] - det_fake["rigid"])} for k in KEYS}
    runs = {}
    for p in sorted((SCR / "root" / "embeddings").rglob("ext2_run.json")):
        r = json.loads(p.read_text())
        runs[str(p.parent.relative_to(SCR / "root" / "embeddings"))] = {"cuda_initialized_in_rehearsal": r.get("cuda_initialized_in_rehearsal"),
                                                                         "result": r.get("result"), "wall_seconds": r.get("wall_seconds")}
    overlays = m["report_only"]["overlays"]
    checks5 = {
        "all_stages_ok": all(st_res["stages"].get(s, {}).get("result") == "ok" for s in P.STAGES),
        "metrics_differences_vs_first_run_excluding_timing_and_K6": diff_paths(
            {k: v for k, v in m1.items() if k not in ("K6",)}, {k: v for k, v in m.items() if k not in ("K6",)}),
        "det_T1_to_template_error_vs_fake_transform": det_err,
        "det_ok": all(v["affine"] < 1e-3 and v["rigid"] < 1e-3 for v in det_err.values()),
        "no_cuda_initialised": all(v["cuda_initialized_in_rehearsal"] is False for v in runs.values()) and bool(runs),
        "overlays_written": [Path(o).name for o in overlays], "overlays_are_png": all(Path(o).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n" for o in overlays),
        "label_value_hits_in_outputs": label_value_hits(SCR / "root"),
        "label_keys_as_dict_keys_in_metrics": dict_key_hits(m, ("age", "sex")),
        "gpu_processes_after": gpu_processes()}
    rec["steps"]["5_checks"] = checks5
    rec["extract_runs"] = runs
    rec["pilot_metrics_synthetic"] = m
    rec["k1_bitwise_synthetic"] = json.loads((SCR / "root" / "noise_floor" / "k1_bitwise.json").read_text())
    rec["scopes"] = [json.loads(p.read_text()) for p in sorted((SCR / "root" / "scopes").glob("*.json"))]
    ok = (rec["steps"]["3_pilot"]["rc"] == 0 and rc_bad == 2 and st_bad.get("stopped_at_stage") == "extract" and rc_res == 0
          and checks5["all_stages_ok"] and checks5["det_ok"] and checks5["no_cuda_initialised"] and len(overlays) == len(KEYS)
          and checks5["overlays_are_png"] and not checks5["label_value_hits_in_outputs"]
          and not checks5["label_keys_as_dict_keys_in_metrics"]
          and not checks5["metrics_differences_vs_first_run_excluding_timing_and_K6"])
    keep = Path("/tmp/claude-1001/s/425011097999/scratchpad/ext2_rehearsal_v2_overlays")
    keep.mkdir(parents=True, exist_ok=True)
    for o in overlays:
        shutil.copy(o, keep / Path(o).name)
    return finish(rec, t_all, ok)


def diff_paths(a, b, p="") -> list[str]:
    """Paths where two JSON values differ, ignoring timing fields."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k in TIMING_KEYS:
                continue
            out += diff_paths(a.get(k), b.get(k), f"{p}/{k}") if k in a and k in b else [f"{p}/{k} (only in one)"]
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [x for i, (u, v) in enumerate(zip(a, b)) for x in diff_paths(u, v, f"{p}[{i}]")]
    return [] if a == b else [p]


def dict_key_hits(o, names, p="") -> list[str]:
    if isinstance(o, dict):
        return [f"{p}/{k}" for k in o if k in names] + [x for k, v in o.items() for x in dict_key_hits(v, names, f"{p}/{k}")]
    if isinstance(o, list):
        return [x for i, v in enumerate(o) for x in dict_key_hits(v, names, f"{p}[{i}]")]
    return []


def label_value_hits(root: Path) -> list[str]:
    """Every json / csv / log / txt file of the pilot root that contains one of the synthetic label values."""
    hits = []
    for f in root.rglob("*"):
        if f.is_file() and f.suffix in (".json", ".csv", ".log", ".txt"):
            t = f.read_text(errors="replace")
            if str(SYN_AGE) in t or SYN_SEX in t:
                hits.append(str(f.relative_to(root)))
    return hits


def finish(rec: dict, t_all: float, ok: bool) -> int:
    rec["all_ok"] = bool(ok)
    rec["seconds_total"] = round(time.time() - t_all, 1)
    rec["log"] = log_lines
    logs = {}
    for p in sorted(SCR.rglob("*.log")):
        txt = p.read_text(errors="replace").splitlines()
        logs[str(p.relative_to(SCR))] = txt[-25:]
    rec["log_tails"] = logs
    OUT.write_text(json.dumps(rec, indent=1, default=str))
    say(f"all_ok={ok} -> {OUT}")
    if ok and os.environ.get("EXT2_REHEARSAL_KEEP") != "1":
        shutil.rmtree(SCR)
        say(f"scratch deleted: {SCR}")
    else:
        say(f"scratch KEPT for inspection: {SCR}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
