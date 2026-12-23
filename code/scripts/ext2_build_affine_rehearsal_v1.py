#!/usr/bin/env python
"""EXT2 affine production build v1, E5 rehearsal: scripts/ext2_build_affine_v1.py on SYNTHETIC data with fake imaging
tools (research_tests/ext2_synthetic_v1.py; lta_convert is the real FreeSurfer binary), CPU only, no label.

The guard flag is never used: each case runs the build's `_rehearsal_start` (start() with a rehearsal configuration whose
root is under /data1/test/readyneuro/ext2/scratch/; the same code path as the user's launch after the guard: scope probe,
lock, one memory-limited scope, the 8-way worker pool (2 here), per-subject build / shard QC / transforms / geometry QC /
done mark / scratch deletion, canary, stop conditions). Everything is written under
/data1/test/readyneuro/ext2/scratch/build_affine_rehearsal_v1 and deleted at the end; the record is
artifacts/ext2_build_affine_rehearsal_v1.json.

Set-up: 3 synthetic subjects; stand-in ext1 shards (unchanged builder, with synthetic age / sex keys as ext1's builder
writes them); stand-in pilot v2 affine shards built with the pilot's own build code (scripts/ext2_pilot_build_v2.py),
and one perturbed copy for the canary mismatch.
Cases: 1 normal end; 2 canary mismatch; 3 one failure then success (3a retry in the same run, 3b retry after a restart);
4 two failures (E1, never tried again); 5 kill and resume with the same command; 6 free space below the threshold;
7 failed subjects reaching the limit.

Run (CC, <= 8 threads, memory-limited scope; about 20-30 min):
  systemd-run --user --scope -p MemoryMax=48G -p MemorySwapMax=0 env CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=4 \
      /home/test/CortexMAE-ReadyNeuro/.venv/bin/python scripts/ext2_build_affine_rehearsal_v1.py
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import hashlib  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import subprocess  # noqa: E402
import tarfile  # noqa: E402
import time  # noqa: E402
import uuid  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path.insert(0, str(REPO / "scripts"))
import ext2_build_affine_v1 as A  # noqa: E402

SCR = A.SCRATCH_PARENT / "build_affine_rehearsal_v1"
OUT = REPO / "artifacts" / "ext2_build_affine_rehearsal_v1.json"
V2 = REPO / "scripts" / "ext2_pilot_build_v2.py"
S1, S2, S3 = "dsSYN01__01", "dsSYN02__01", "dsSYN03__01"
KEYS = [S1, S2, S3]
SYN_AGE, SYN_SEX = 41.987654, "SYNTHETICSEXVALUEXYZ"
log_lines: list[str] = []


def say(msg: str) -> None:
    log_lines.append(f"{A.now()} {msg}")
    print(f"[rehearsal] {msg}", flush=True)


def gpu_processes() -> str:
    r = subprocess.run(["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else f"nvidia-smi rc={r.returncode}"


def rn_env(extra=None) -> dict:
    e = {k: v for k, v in os.environ.items() if k not in ("AWS_PROFILE", "EXT2_FAKE_PERTURB", "EXT2_BUILD_RUN_ID")}
    e.update({"CUDA_VISIBLE_DEVICES": "", "PYTHONDONTWRITEBYTECODE": "1"})
    e.update(extra or {})
    return e


def write_list(p: Path, keys) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("".join(f"{k}\n" for k in keys))
    return p


def case_cfg(name: str, cohort, canary, **kw) -> dict:
    root = SCR / "cases" / name
    cfg = A.default_cfg()
    cf = write_list(SCR / "lists" / f"{name}_cohort.txt", cohort)
    cfg.update({
        "root": str(root), "config_path": str(root / "build_config.json"), "subjects_file": str(cf),
        "cohort_sha256": hashlib.sha256(cf.read_bytes()).hexdigest(), "n_cohort": len(cohort),
        "canary_file": str(write_list(SCR / "lists" / f"{name}_canary.txt", canary)),
        "canary_ref_dir": str(SCR / "pilot_ref" / "affine" / "shards" / "train" / A.AFFINE_SPACE),
        "raw_root": str(SCR / "raw"), "ext1_shards": str(SCR / "ext1_standin"),
        "ext1_preprocess_status": str(SCR / "fake_preprocess_status.csv"), "tools_bin": str(SCR / "fake_bin"),
        "procs": 2, "memory_max_gib": 24, "start_min_free_bytes": 10**9,
        "required_tags": ["ext2-processing-plan-v1", "ext2-builder-patch-v1"], "rehearsal": True})
    cfg.update(kw)
    root.mkdir(parents=True, exist_ok=True)
    p = SCR / "lists" / f"{name}_config.json"
    p.write_text(json.dumps(cfg, indent=1))
    return cfg


def launch(cfg: dict, log: Path, wait=True):
    """The same start() as the user's launch, via the rehearsal entry (no guard flag)."""
    p = SCR / "lists" / f"{Path(cfg['root']).name}_config.json"
    p.write_text(json.dumps(cfg, indent=1))
    log.parent.mkdir(parents=True, exist_ok=True)
    fh = open(log, "a")
    proc = subprocess.Popen([cfg["venv_python"], str(A.ME), "_rehearsal_start", "--config", str(p)], stdout=fh,
                            stderr=subprocess.STDOUT, env=rn_env(), cwd=str(REPO), start_new_session=True)
    if not wait:
        return proc, fh
    rc = proc.wait()
    fh.close()
    return rc


def jload(p: Path):
    return json.loads(p.read_text()) if p.exists() else None


def states(cfg) -> dict:
    d = Path(cfg["root"]) / "affine" / "state"
    return {p.stem: [{k: a.get(k) for k in ("n", "result", "step")} for a in json.loads(p.read_text())["attempts"]]
            for p in sorted(d.glob("*.json"))} if d.exists() else {}


def starts_in_log(cfg) -> list[tuple[str, str]]:
    p = Path(cfg["root"]) / "logs" / "build_affine_v1.log"
    out = []
    for line in (p.read_text().splitlines() if p.exists() else []):
        if ": attempt " in line and line.endswith(" start"):
            t, rest = line.split(" ", 1)
            out.append((t, rest))
    return out


def scratch_left(cfg) -> list[str]:
    lr = Path(cfg["root"]) / "affine"
    left = [str(p.relative_to(lr)) for p in (lr / "hold").glob("*")] if (lr / "hold").exists() else []
    left += [str(p.relative_to(lr)) for p in (lr / "work").glob("*/scratch")] if (lr / "work").exists() else []
    return left


def summary(cfg) -> dict:
    root = Path(cfg["root"])
    st = jload(root / "BUILD_STATUS.json") or {}
    return {"status": st.get("status"), "done": st.get("done"), "failed": st.get("failed"), "failed_E1": st.get("failed_E1"),
            "remaining": st.get("remaining"), "canary": st.get("canary"),
            "complete": jload(root / "BUILD_COMPLETE.json"), "aborted": jload(root / "BUILD_ABORTED.json"),
            "attempts": states(cfg), "scratch_left": scratch_left(cfg),
            "done_marks": sorted(p.stem for p in (root / "affine" / "done").glob("*.json")) if (root / "affine" / "done").exists() else []}


def add_label_keys(src: Path, dst: Path, key: str) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(src) as a, tarfile.open(dst, "w", format=a.format) as b:
        for m in a.getmembers():
            data = a.extractfile(m).read()
            if m.name == f"{key}.json":
                j, out = json.loads(data), {}
                for k, v in j.items():
                    out[k] = v
                    if k == "accession":
                        out["age"], out["sex"] = SYN_AGE, SYN_SEX
                data = json.dumps(out).encode()
                n = tarfile.TarInfo(m.name)
                for k in ("mtime", "mode", "uid", "gid", "uname", "gname", "type"):
                    setattr(n, k, getattr(m, k))
                n.size = len(data)
                m = n
            b.addfile(m, io.BytesIO(data))
    Path(str(dst) + ".done").write_bytes(b"")


def v2_cfg(root: Path) -> dict:
    """A configuration for the pilot's own build code (stand-in inputs)."""
    root.mkdir(parents=True, exist_ok=True)
    c = {"root": str(root), "config_path": str(root / "v2_config.json"), "subjects_file": str(SCR / "lists" / "all.txt"),
         "raw_root": str(SCR / "raw"), "readyneuro_new": A.default_cfg()["readyneuro_new"],
         "readyneuro_orig": A.default_cfg()["readyneuro_orig"], "rn_python": A.default_cfg()["rn_python"],
         "tools_bin": str(SCR / "fake_bin"), "templateflow": A.default_cfg()["templateflow"],
         "fs_license": A.default_cfg()["fs_license"]}
    Path(c["config_path"]).write_text(json.dumps(c, indent=1))
    rid = uuid.uuid4().hex
    (root / "PILOT_STATUS.json").write_text(json.dumps({"run_id": rid, "note": "rehearsal stand-in inputs"}))
    c["_rid"] = rid
    return c


def standin_builds(jobs) -> dict:
    """jobs: [(v2cfg, level, key, perturb)] -> run the pilot's build-one, 3 at a time."""
    rc, pending = {}, list(jobs)
    running = []
    while pending or running:
        while pending and len(running) < 3:
            c, level, key, pert = pending.pop(0)
            env = rn_env({"PATH": f"{c['tools_bin']}:/usr/local/bin:/usr/bin:/bin", "TEMPLATEFLOW_HOME": c["templateflow"],
                          "FS_LICENSE": c["fs_license"], "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
                          "MKL_NUM_THREADS": "1", "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS": "1", "EXT2_PILOT_RUN_ID": c["_rid"]})
            if pert:
                env["EXT2_FAKE_PERTURB"] = pert
            fh = open(SCR / "logs" / f"standin_{Path(c['root']).name}_{level}_{key}.log", "a")
            builder = c["readyneuro_orig"] if level == "noise_floor" else c["readyneuro_new"]
            running.append(((Path(c["root"]).name, level, key), fh, subprocess.Popen(
                [c["rn_python"], str(V2), "build-one", "--config", c["config_path"], "--level", level, "--key", key],
                stdout=fh, stderr=subprocess.STDOUT, env=env, cwd=builder)))
        time.sleep(2)
        for item in list(running):
            tag, fh, p = item
            if p.poll() is not None:
                rc["/".join(tag)] = p.returncode
                fh.close()
                running.remove(item)
    return rc


def env_only_path_differs(checks) -> bool:
    """The rehearsal puts the fake tools first on PATH, so the build-environment check differs from ext1's in PATH only
    (expected); every thread / device key and TEMPLATEFLOW_HOME / FS_LICENSE must still be equal."""
    for n, ok, d in checks:
        if n.startswith("build env"):
            return ok or set(json.loads(d)) == {"PATH"}
    return False


def label_value_hits(root: Path) -> list[str]:
    hits = []
    for f in root.rglob("*"):
        if f.is_file() and f.suffix in (".json", ".csv", ".log", ".txt", ".jsonl"):
            t = f.read_text(errors="replace")
            if str(SYN_AGE) in t or SYN_SEX in t:
                hits.append(str(f.relative_to(root)))
    return hits


def kill_tree(proc, unit: str | None) -> dict:
    """A machine crash in miniature: SIGKILL to the launcher's session and to every process of the build scope."""
    out = {}
    try:
        os.killpg(proc.pid, signal.SIGKILL)
        out["killpg"] = "ok"
    except ProcessLookupError:
        out["killpg"] = "no process"
    if unit:
        r = subprocess.run(["systemctl", "--user", "kill", "--signal=KILL", f"{unit}.scope"], capture_output=True, text=True)
        out["scope_kill_rc"] = r.returncode
        time.sleep(3)
        r = subprocess.run(["systemctl", "--user", "is-active", f"{unit}.scope"], capture_output=True, text=True)
        out["scope_after"] = r.stdout.strip()
    return out


def main() -> int:
    t_all = time.time()
    if os.environ.get("CUDA_VISIBLE_DEVICES", None) != "":
        sys.exit("run with CUDA_VISIBLE_DEVICES= (no GPU visible)")
    if SCR.exists():
        shutil.rmtree(SCR)
    (SCR / "logs").mkdir(parents=True)
    rec = {"created": A.now(), "synthetic_only": True, "guard_flag_used": False, "scratch": str(SCR),
           "gpu_processes_before": gpu_processes(), "setup": {}, "cases": {}}
    base = A.default_cfg()
    rn = base["rn_python"]

    # ---- set-up: synthetic raw, fake tools, stand-in inputs
    t0 = time.time()
    setup = (f"import sys; sys.path.insert(0, {str(REPO / 'research_tests')!r}); import ext2_synthetic_v1 as s; "
             f"from pathlib import Path; R = Path({str(SCR / 'raw')!r}); "
             f"s.make_subject_raw(R, 'dsSYN01', '01', seed=31, n_frames=170, tr=2.0, scale=0.80); "
             f"s.make_subject_raw(R, 'dsSYN02', '01', seed=32, n_frames=170, tr=2.0, scale=0.86); "
             f"s.make_subject_raw(R, 'dsSYN03', '01', seed=33, n_frames=170, tr=2.0, scale=0.92); "
             f"s.install_fake_bin(Path({str(SCR / 'fake_bin')!r}), python={rn!r})")
    r = subprocess.run([rn, "-c", setup], env=rn_env(), cwd=str(REPO), capture_output=True, text=True)
    write_list(SCR / "lists" / "all.txt", KEYS)
    with open(SCR / "fake_preprocess_status.csv", "w", newline="") as f:      # S2 longest, then S1, then S3
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["time", "attempt", "study", "subject", "key", "status", "seconds", "error"])
        for k, s in ((S1, 200.0), (S2, 300.0), (S3, 100.0)):
            w.writerow([A.now(), 1, k.split("__")[0], f"sub-{k.split('__')[1]}", k, "ok", s, ""])
    ext1c, refc, perc = v2_cfg(SCR / "standin_ext1"), v2_cfg(SCR / "pilot_ref"), v2_cfg(SCR / "pilot_ref_perturbed")
    jobs = ([(ext1c, "noise_floor", k, None) for k in KEYS] + [(refc, "affine", k, None) for k in (S1, S2)]
            + [(perc, "affine", S2, "dsSYN02")])
    brc = standin_builds(jobs)
    for k in KEYS:
        add_label_keys(SCR / "standin_ext1" / "noise_floor" / "shards" / "train" / "native" / f"{k}.tar",
                       SCR / "ext1_standin" / f"{k}.tar", k)
    pdir = SCR / "pilot_ref_mixed" / "affine" / "shards" / "train" / A.AFFINE_SPACE     # S1 as built, S2 perturbed
    pdir.mkdir(parents=True)
    rdir = SCR / "pilot_ref" / "affine" / "shards" / "train" / A.AFFINE_SPACE
    for src in (rdir / f"{S1}.tar", rdir / f"{S1}.tar.done",
                SCR / "pilot_ref_perturbed" / "affine" / "shards" / "train" / A.AFFINE_SPACE / f"{S2}.tar",
                SCR / "pilot_ref_perturbed" / "affine" / "shards" / "train" / A.AFFINE_SPACE / f"{S2}.tar.done"):
        shutil.copy(src, pdir / src.name)
    rec["setup"] = {"synthetic_raw_rc": r.returncode, "standin_build_rc": brc, "seconds": round(time.time() - t0, 1),
                    "perturbed_ref_differs": A.B.sha256_file(rdir / f"{S2}.tar") != A.B.sha256_file(pdir / f"{S2}.tar")}
    say(f"set-up {rec['setup']}")
    if r.returncode or any(brc.values()):
        rec["setup"]["stderr"] = r.stderr[-2000:]
        return finish(rec, t_all, False)

    import numpy as np
    sys.path.insert(0, str(REPO / "research_tests"))
    import ext2_synthetic_v1 as syn
    fake3 = syn.AFFINE_T1[:3, :3]
    det_fake, sv_fake = float(np.linalg.det(fake3)), sorted(np.linalg.svd(fake3, compute_uv=False).tolist(), reverse=True)
    oks = {}

    # ---- case 1: normal end
    t0 = time.time()
    c1 = case_cfg("1_normal", KEYS, [S1, S2])
    checks = A.read_only_checks(c1)
    rc = launch(c1, SCR / "logs" / "case1.log")
    s = summary(c1)
    lr = Path(c1["root"]) / "affine"
    qc = {k: jload(lr / "qc" / f"{k}.json") for k in KEYS}
    brecs = {k: jload(lr / "build_records" / f"{k}.attempt1.json") for k in KEYS}
    det_err = {k: abs(q["geometry"]["det_T1_to_template"] - det_fake) for k, q in qc.items() if q}
    sv_err = {k: max(abs(a - b) for a, b in zip(q["geometry"]["singular_values_T1_to_template"], sv_fake)) for k, q in qc.items() if q}
    c1chk = {
        "rc": rc, "complete": bool(s["complete"]), "done": s["done"], "canary": s["canary"],
        "canary_json": jload(Path(c1["root"]) / "canary.json") is not None,
        "canary_file_sha_equal": {k: (jload(lr / "state" / f"{k}.json") or {}).get("canary", {}).get("file_sha256_equal") for k in (S1, S2)},
        "scratch_existed_during_build": {k: (b or {}).get("bytes", {}).get("scratch", 0) for k, b in brecs.items()},
        "scratch_left": s["scratch_left"],
        "transforms": {k: sorted(p.name for p in (lr / "transforms" / k).iterdir()) for k in KEYS},
        "qc_fields": {k: sorted(q) for k, q in qc.items() if q},
        "qc_geometry_example": qc[S3]["geometry"] if qc[S3] else None,
        "qc_n_patches": {k: q["shard"].get("n_patches") for k, q in qc.items() if q},
        "qc_runs_in_shard": {k: {i: v.get("in_shard") for i, v in q["geometry"]["runs"].items()} for k, q in qc.items() if q},
        "qc_build_seconds_and_rss": {k: [q["build"]["seconds"], q["build"]["max_child_rss_gib"]] for k, q in qc.items() if q},
        "det_error_vs_fake": det_err, "singular_value_error_vs_fake": sv_err,
        "start_checks": [list(c) for c in checks],
        "scope_record": [jload(p) for p in sorted((Path(c1["root"]) / "scopes").glob("*.json"))],
        "seconds": round(time.time() - t0, 1)}
    oks["1"] = (rc == 0 and c1chk["complete"] and s["done"] == 3 and s["canary"]["state"] == "passed" and c1chk["canary_json"]
                and all(v > 0 for v in c1chk["scratch_existed_during_build"].values()) and not s["scratch_left"]
                and all(set(A.TRANSFORM_FILES) <= set(v) for v in c1chk["transforms"].values())
                and all(v < 1e-3 for v in det_err.values()) and all(v < 1e-3 for v in sv_err.values()) and len(det_err) == 3
                and all(v for v in c1chk["qc_n_patches"].values())
                and all(ok for n, ok, d in checks if not n.startswith("build env"))
                and env_only_path_differs(checks))
    rec["cases"]["1_normal"] = {"ok": oks["1"], "checks": c1chk, "summary": s}
    say(f"case 1 ok={oks['1']} rc={rc} {s['status']} done={s['done']} canary={s['canary']['state']} scratch_left={s['scratch_left']}")

    # ---- case 2: canary mismatch (1 in parallel; the perturbed canary subject is first in the queue)
    t0 = time.time()
    c2 = case_cfg("2_canary_mismatch", KEYS, [S1, S2], procs=1, canary_ref_dir=str(pdir))
    rc = launch(c2, SCR / "logs" / "case2.log")
    s = summary(c2)
    rc_again = launch(c2, SCR / "logs" / "case2_relaunch.log")
    rel_log = (SCR / "logs" / "case2_relaunch.log").read_text()
    starts = starts_in_log(c2)
    oks["2"] = (rc == 2 and s["aborted"] is not None and "canary mismatch" in s["aborted"]["reason"] and S2 in s["aborted"]["reason"]
                and s["complete"] is None and [x[1].split(":")[0] for x in starts] == [S2] and rc_again == 2
                and "refusing" in rel_log and not s["scratch_left"])
    rec["cases"]["2_canary_mismatch"] = {"ok": oks["2"], "rc": rc, "summary": s, "builds_started": starts,
                                         "relaunch_rc": rc_again, "relaunch_output": rel_log[-400:],
                                         "seconds": round(time.time() - t0, 1)}
    say(f"case 2 ok={oks['2']} rc={rc} reason={(s['aborted'] or {}).get('reason')}")

    # ---- case 3a: one failure (after a real build: scratch and a partial shard exist), retried in the same run
    t0 = time.time()
    c3 = case_cfg("3a_fail_once_retry", [S1, S3], [S1], rehearsal_faults={S3: {"when": "post", "attempts": [1]}})
    rc = launch(c3, SCR / "logs" / "case3a.log")
    s = summary(c3)
    st3 = jload(Path(c3["root"]) / "affine" / "state" / f"{S3}.json")
    inc = sorted(p.name for p in (Path(c3["root"]) / "affine" / "incomplete").glob("*")) if (Path(c3["root"]) / "affine" / "incomplete").exists() else []
    oks["3a"] = (rc == 0 and s["complete"] is not None and s["done"] == 2 and s["attempts"].get(S3) == [
        {"n": 1, "result": "failed", "step": "build"}, {"n": 2, "result": "ok", "step": None}]
        and bool(st3["attempts"][0].get("scratch_deleted")) and bool(st3["attempts"][0].get("moved_aside")) and not s["scratch_left"])
    rec["cases"]["3a_fail_once_retry_same_run"] = {"ok": oks["3a"], "rc": rc, "summary": s,
                                                   "first_attempt": st3["attempts"][0] if st3 else None,
                                                   "incomplete_dirs": inc, "seconds": round(time.time() - t0, 1)}
    say(f"case 3a ok={oks['3a']} attempts={s['attempts'].get(S3)}")

    # ---- case 3b: one failure, the run stops (fail limit 1), the user restarts with the same command -> success
    t0 = time.time()
    c3b = case_cfg("3b_fail_once_restart", [S1, S3], [S1], procs=1, fail_limit=1,
                   rehearsal_faults={S3: {"when": "pre", "attempts": [1]}})
    rc1 = launch(c3b, SCR / "logs" / "case3b_run1.log")
    s1 = summary(c3b)
    ab = Path(c3b["root"]) / "BUILD_ABORTED.json"
    if ab.exists():
        ab.rename(ab.with_name("BUILD_ABORTED.renamed_by_rehearsal.json"))
    c3b["fail_limit"] = 33
    rc2 = launch(c3b, SCR / "logs" / "case3b_run2.log")
    s2 = summary(c3b)
    oks["3b"] = (rc1 == 2 and s1["attempts"].get(S3) == [{"n": 1, "result": "failed", "step": "build"}] and rc2 == 0
                 and s2["complete"] is not None and s2["attempts"].get(S3) == [{"n": 1, "result": "failed", "step": "build"},
                                                                               {"n": 2, "result": "ok", "step": None}]
                 and s2["attempts"].get(S1) == [{"n": 1, "result": "ok", "step": None}])
    rec["cases"]["3b_fail_once_restart"] = {"ok": oks["3b"], "run1_rc": rc1, "run1": s1, "run2_rc": rc2, "run2": s2,
                                            "seconds": round(time.time() - t0, 1)}
    say(f"case 3b ok={oks['3b']} run1 {s1['status']} run2 {s2['status']} attempts={s2['attempts'].get(S3)}")

    # ---- case 4: two failures -> E1; never tried again (also not after a restart)
    t0 = time.time()
    c4 = case_cfg("4_fail_twice", [S3], [], rehearsal_faults={S3: {"when": "pre", "attempts": [1, 2, 3]}})
    rc = launch(c4, SCR / "logs" / "case4.log")
    s = summary(c4)
    cp = Path(c4["root"]) / "BUILD_COMPLETE.json"
    cp.rename(cp.with_name("BUILD_COMPLETE.first.json"))
    rc2 = launch(c4, SCR / "logs" / "case4_restart.log")
    s2 = summary(c4)
    oks["4"] = (rc == 0 and s["complete"] is not None and s["complete"]["failed_E1"] == 1
                and s["complete"]["failed_list"][0]["key"] == S3 and len(s["attempts"][S3]) == 2 and rc2 == 0
                and len(s2["attempts"][S3]) == 2 and s2["complete"]["failed_E1"] == 1)
    rec["cases"]["4_fail_twice_E1"] = {"ok": oks["4"], "rc": rc, "summary": s, "restart_rc": rc2,
                                       "attempts_after_restart": s2["attempts"], "seconds": round(time.time() - t0, 1)}
    say(f"case 4 ok={oks['4']} E1={s['complete']['failed_E1'] if s['complete'] else None} attempts={s2['attempts'].get(S3)}")

    # ---- case 5: kill in the middle, resume with the same command
    t0 = time.time()
    c5 = case_cfg("5_kill_resume", KEYS, [S1, S2])
    proc, fh = launch(c5, SCR / "logs" / "case5_run1.log", wait=False)
    done_dir = Path(c5["root"]) / "affine" / "done"
    t_wait = time.time()
    while time.time() - t_wait < 900 and not (done_dir.exists() and any(done_dir.glob("*.json"))):
        time.sleep(2)
    time.sleep(5)                                       # the other subject is in the middle of its build
    unit = (jload(Path(c5["root"]) / "BUILD_STATUS.json") or {}).get("scope_unit")
    k = kill_tree(proc, unit)
    proc.wait()
    fh.close()
    s1 = summary(c5)
    done_before = list(s1["done_marks"])
    rc2 = launch(c5, SCR / "logs" / "case5_run2.log")
    s2 = summary(c5)
    same_as_case1 = {x: A.B.sha256_file(Path(c5["root"]) / "affine" / "shards" / "train" / A.AFFINE_SPACE / f"{x}.tar")
                     == A.B.sha256_file(Path(c1["root"]) / "affine" / "shards" / "train" / A.AFFINE_SPACE / f"{x}.tar") for x in KEYS}
    interrupted = {x: [a["result"] for a in v] for x, v in s2["attempts"].items()}
    oks["5"] = (bool(done_before) and len(done_before) < 3 and s1["complete"] is None and s1["aborted"] is None
                and any(a and a[-1]["result"] == "running" for a in s1["attempts"].values()) and rc2 == 0
                and s2["complete"] is not None and s2["done"] == 3
                and all(len(s2["attempts"][x]) == 1 for x in done_before)
                and any("interrupted" in v for v in interrupted.values()) and all(same_as_case1.values())
                and not s2["scratch_left"])
    rec["cases"]["5_kill_resume"] = {"ok": oks["5"], "kill": k, "after_kill": s1, "done_before_kill": done_before,
                                     "resume_rc": rc2, "after_resume": s2, "attempt_results": interrupted,
                                     "shards_bitwise_equal_to_case1": same_as_case1, "seconds": round(time.time() - t0, 1)}
    say(f"case 5 ok={oks['5']} done_before={done_before} resume={s2['status']} attempts={interrupted}")

    # ---- case 6: free space below the threshold (simulated after the first subject is done)
    t0 = time.time()
    c6 = case_cfg("6_free_space", KEYS, [S1], procs=1, rehearsal_fake_free={"after_done": 1, "bytes": 50 * 10**9})
    rc = launch(c6, SCR / "logs" / "case6.log")
    s = summary(c6)
    starts = starts_in_log(c6)
    oks["6"] = (rc == 2 and s["aborted"] is not None and "free" in s["aborted"]["reason"] and s["done"] == 1
                and len(starts) == 1 and s["complete"] is None)
    rec["cases"]["6_free_space"] = {"ok": oks["6"], "rc": rc, "summary": s, "builds_started": starts,
                                    "seconds": round(time.time() - t0, 1)}
    say(f"case 6 ok={oks['6']} reason={(s['aborted'] or {}).get('reason')}")

    # ---- case 7: failed subjects reach the limit (limit 2 here; 33 in production)
    t0 = time.time()
    c7 = case_cfg("7_fail_limit", [S2, S3], [], procs=1, fail_limit=2,
                  rehearsal_faults={S2: {"when": "pre", "attempts": [1, 2]}, S3: {"when": "pre", "attempts": [1, 2]}})
    rc = launch(c7, SCR / "logs" / "case7.log")
    s = summary(c7)
    oks["7"] = (rc == 2 and s["aborted"] is not None and "failed subjects reached" in s["aborted"]["reason"]
                and s["complete"] is None and s["done"] == 0)
    rec["cases"]["7_fail_limit"] = {"ok": oks["7"], "rc": rc, "summary": s, "seconds": round(time.time() - t0, 1)}
    say(f"case 7 ok={oks['7']} reason={(s['aborted'] or {}).get('reason')}")

    # ---- whole-run checks
    hits = label_value_hits(SCR / "cases")
    cuda = [str(p.relative_to(SCR)) for p in (SCR / "cases").rglob("*.log") if "cuda" in p.read_text(errors="replace").lower()
            and "CUDA_VISIBLE_DEVICES" not in p.read_text(errors="replace")]
    rec["whole_run"] = {"label_value_hits_in_case_outputs": hits, "logs_mentioning_cuda": cuda,
                        "gpu_processes_after": gpu_processes(), "case_ok": oks}
    ok = all(oks.values()) and len(oks) == 8 and not hits
    return finish(rec, t_all, ok)


def finish(rec: dict, t_all: float, ok: bool) -> int:
    rec["all_ok"] = bool(ok)
    rec["seconds_total"] = round(time.time() - t_all, 1)
    rec["log"] = log_lines
    tails = {}
    for p in sorted(SCR.rglob("*.log")):
        if "cases" in p.parts and p.name == "build_affine_v1.log" or p.parent == SCR / "logs":
            tails[str(p.relative_to(SCR))] = p.read_text(errors="replace").splitlines()[-15:]
    rec["log_tails"] = tails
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
