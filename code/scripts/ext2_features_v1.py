#!/usr/bin/env python
"""EXT2 features v1 (.venv: numpy, fmrifm; no label is read anywhere in this file).

Plan: artifacts/ext2_analysis_plan_v3.md 2.3 + annex 6.1, 6.3, 6.4 + amendment 1-2.
Instruction: artifacts/CC_instruction_ext2_analysis_code_and_chain_v1.md (H4).

  A  D2 and Q1 through ext1's frozen compute_features (A shards, A selection); GEO = the 7 D2 columns of annex 1;
     DENSE n = 6 / 12 / 24; SCALE1 / SCALE3 from <build>/affine/transforms/<key>/mni_to_t1_ras.txt, checked against
     the build QC (det_T1_to_template, singular_values_T1_to_template); a mismatch stops the stage.
  R  DENSE n = 6 / 12 / 24 from ext1's shards with ext1's selection (D2, Q1, GEO of R are ext1's saved arrays).
DENSE layout per subject: [INT mean (n^3), INT sd (n^3), OCC (n^3)], cell index i*n^2 + j*n + k (pilot coarse()).
A subject whose selected run has no mean / std member gets a NaN row and is listed in dense_missing.json (amendment
1-2: excluded from the DENSE analyses only; no stop).
Run by the chain only:  ext2_features_v1.py run --config <chain_config.json>
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import csv  # noqa: E402
import datetime as dt  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import tarfile  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path.insert(0, str(REPO / "scripts"))

DENSE_N = (6, 12, 24)
GEO_NAMES = ("n_patches", "coord_mean_x", "coord_mean_y", "coord_mean_z", "coord_sd_x", "coord_sd_y", "coord_sd_z")
SCALE_TOL = 1e-9


def now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%dT%H%M%S")


# ============================================================================= DENSE
class MissingMember(Exception):
    pass


def coarse(img, brain, n):
    """The pilot's reference implementation (scripts/ext2_pilot_v2.py:588-599, tag ext2-pilot-prep-v2), imported."""
    import ext2_pilot_v2 as pv2
    return pv2.coarse(img, brain, n)


def dense_subject(shard: Path, key: str, run_key: str, ns=DENSE_N) -> dict:
    """{n: float32 [3 n^3]} for the selected run: (a) of the mean image, (a) of the SD image, (b)."""
    import numpy as np
    with tarfile.open(shard, "r:") as t:
        mem = {m.name: m for m in t.getmembers()}

        def npy(name):
            if name not in mem:
                raise MissingMember(name)
            return np.load(io.BytesIO(t.extractfile(mem[name]).read()), allow_pickle=False)
        shape = tuple(json.loads(t.extractfile(mem[f"{key}.json"]).read())["bold_shape"])
        idx = npy(f"{key}.bold_idx.npy")
        meta = json.loads(t.extractfile(mem[f"{run_key}.json"]).read())
        mu = npy(f"{run_key}.mean.npy").astype(np.float32) * np.float32(meta["mean_scale"])
        sd = npy(f"{run_key}.std.npy").astype(np.float32) * np.float32(meta["std_scale"])
    n_vox = int(np.prod(shape))
    brain = np.zeros(n_vox, bool)
    brain[idx] = True
    brain = brain.reshape(shape)
    imgs = {}
    for name, vals in (("mean", mu), ("sd", sd)):
        d = np.zeros(n_vox, np.float32)
        d[idx] = vals
        imgs[name] = d.reshape(shape)
    out = {}
    for n in ns:
        cm, cs = coarse(imgs["mean"], brain, n), coarse(imgs["sd"], brain, n)   # rows: (a), (b)
        out[n] = np.concatenate([cm[0], cs[0], cm[1]]).astype(np.float32)
    return out


def dense_features(runs: list[dict], shards_dir: Path, release=None, ns=DENSE_N):
    """runs: the selection's run rows (one per subject, sorted). Returns order, {n: [N, 3n^3]}, missing list."""
    import numpy as np
    order, rows, missing = [], {n: [] for n in ns}, []
    t0 = time.time()
    for i, r in enumerate(runs, 1):
        path = Path(shards_dir) / f"{r['shard']}.tar"
        order.append((r["study"], r["subject"]))
        try:
            v = dense_subject(path, r["shard"], r["run_key"], ns)
        except MissingMember as exc:
            missing.append({"shard": r["shard"], "run_key": r["run_key"], "missing_member": str(exc)})
            v = {n: np.full(3 * n ** 3, np.nan, np.float32) for n in ns}
        for n in ns:
            rows[n].append(v[n])
        if release is not None:
            release(path)
        if i % 50 == 0 or i == len(runs):
            print(f"[features] dense {i}/{len(runs)} {time.time() - t0:.0f}s missing={len(missing)}", flush=True)
    return order, {n: np.stack(rows[n]) for n in ns}, missing


# ============================================================================= SCALE
def scale_from_matrix(M):
    """annex 6.4: L = inv(M[:3, :3]); SCALE1 = ln det L = -ln det M3; SCALE3 = ln singular values of L, descending."""
    import numpy as np
    M3 = np.asarray(M, np.float64)[:3, :3]
    s1 = -float(np.log(np.linalg.det(M3)))
    sv = sorted((float(x) for x in np.linalg.svd(np.linalg.inv(M3), compute_uv=False)), reverse=True)
    return s1, [float(np.log(x)) for x in sv]


def scale_check(s1, s3, geometry: dict) -> dict:
    import math
    d1 = abs(s1 - math.log(geometry["det_T1_to_template"]))
    d3 = max(abs(a - math.log(b)) for a, b in zip(s3, geometry["singular_values_T1_to_template"]))
    return {"abs_diff_SCALE1": d1, "max_abs_diff_SCALE3": d3, "ok": bool(d1 <= SCALE_TOL and d3 <= SCALE_TOL)}


def scale_features(shards: list[str], transforms_root: Path, qc_root: Path):
    import numpy as np
    out, checks = [], {}
    for k in shards:
        M = np.loadtxt(Path(transforms_root) / k / "mni_to_t1_ras.txt")
        s1, s3 = scale_from_matrix(M)
        g = json.loads((Path(qc_root) / f"{k}.json").read_text())["geometry"]
        checks[k] = scale_check(s1, s3, g)
        out.append([s1, *s3])
    return np.asarray(out, np.float64), checks


# ============================================================================= stage
def write_order(path: Path, order) -> None:
    with open(path, "w", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerows([("study", "subject"), *order])


def fresh(d: Path) -> Path:
    if d.exists():
        dest = d.with_name(f"{d.name}.incomplete_{stamp()}")
        shutil.move(str(d), str(dest))
        print(f"[features] previous partial output moved to {dest}", flush=True)
    d.mkdir(parents=True)
    return d


def run(cfg: dict) -> int:
    import numpy as np

    import b31_baseline_lib as bl
    import b31_posthoc_q5_v1 as q5
    import ext1_analysis_v4 as e4

    gcol = [bl.D2_FEATURES.index(n) for n in GEO_NAMES]
    root = Path(cfg["features_dir"])
    done = root / "FEATURES_DONE.json"
    if done.exists():
        print(f"[features] already done: {done}", flush=True)
        return 0
    cohort = set(k for k in Path(cfg["cohort_ids"]).read_text().split() if k)
    t0 = time.time()
    rec = {"started": now()}

    # ---- A
    a = fresh(root / "A")
    plan_A = q5.plan_from(Path(cfg["A_sel"]), "ext1")
    sd_A = Path(cfg["A_shards"])
    order, f = e4.compute_features(plan_A, sd_A)
    if [(r["study"], r["subject"]) for r in plan_A[0]] != order:
        sys.exit("features: compute_features order differs from the selection order")
    for k in ("D2", "Q1_absolute", "Q1_normalized"):
        np.save(a / f"{k}.npy", f[k])
    np.save(a / "GEO.npy", f["D2"][:, gcol])
    write_order(a / "subject_order.csv", order)
    o2, dense, miss = dense_features(plan_A[0], sd_A, e4.release_file_cache)
    if o2 != order:
        sys.exit("features: dense order differs")
    for n in DENSE_N:
        np.save(a / f"dense_n{n}.npy", dense[n])
    (a / "dense_missing.json").write_text(json.dumps({"missing": [m["shard"] for m in miss], "detail": miss}, indent=1))
    shards = [r["shard"] for r in plan_A[0]]
    scale, checks = scale_features(shards, Path(cfg["build_root"]) / "affine" / "transforms",
                                   Path(cfg["build_root"]) / "affine" / "qc")
    np.save(a / "scale.npy", scale)
    bad = {k: v for k, v in checks.items() if not v["ok"]}
    (a / "scale_check.json").write_text(json.dumps({"tolerance": SCALE_TOL, "n": len(checks), "n_mismatch": len(bad),
                                                    "mismatch": bad,
                                                    "max_abs_diff_SCALE1": max(v["abs_diff_SCALE1"] for v in checks.values()),
                                                    "max_abs_diff_SCALE3": max(v["max_abs_diff_SCALE3"] for v in checks.values())},
                                                   indent=1))
    oor = f["patches_out_of_abs_range"]
    qc_A = {"n_subjects": len(order), "patches_out_of_abs_range": oor, "subjects_with_out_of_range": int(sum(x > 0 for x in oor)),
            "patches_out_of_abs_range_total": int(sum(oor)),
            "finite": {k: bool(np.isfinite(f[k]).all()) for k in ("D2", "Q1_absolute", "Q1_normalized")},
            "dense_missing": len(miss), "dense_finite_non_missing": bool(all(np.isfinite(dense[n][~np.isnan(dense[n]).all(1)]).all()
                                                                            for n in DENSE_N)),
            "scale_mismatch": len(bad)}
    (a / "features_qc.json").write_text(json.dumps(qc_A, indent=1))
    if bad:
        print(f"[features] STOP: SCALE differs from the build QC for {len(bad)} subjects: {sorted(bad)[:10]}", flush=True)
        return 3
    print(f"[features] A done ({time.time() - t0:.0f}s): {len(order)} subjects, dense missing {len(miss)}", flush=True)

    # ---- R (DENSE only; ext1 shards, ext1 selection restricted to the 648)
    r_dir = fresh(root / "R")
    runs_R = [r for r in q5.plan_from(Path(cfg["ext1_sel"]), "ext1")[0] if r["shard"] in cohort]
    if len(runs_R) != len(cohort):
        sys.exit(f"features: ext1 selection has {len(runs_R)} of the {len(cohort)} cohort subjects")
    order_R, dense_R, miss_R = dense_features(runs_R, Path(cfg["ext1_shards"]), e4.release_file_cache)
    for n in DENSE_N:
        np.save(r_dir / f"dense_n{n}.npy", dense_R[n])
    write_order(r_dir / "subject_order.csv", order_R)
    (r_dir / "dense_missing.json").write_text(json.dumps({"missing": [m["shard"] for m in miss_R], "detail": miss_R}, indent=1))
    (r_dir / "features_qc.json").write_text(json.dumps({"n_subjects": len(order_R), "dense_missing": len(miss_R)}, indent=1))
    rec.update({"ended": now(), "seconds": round(time.time() - t0, 1), "A": qc_A | {"patches_out_of_abs_range": None},
                "R": {"n_subjects": len(order_R), "dense_missing": len(miss_R)}})
    done.write_text(json.dumps(rec, indent=1))
    print(f"[features] DONE ({time.time() - t0:.0f}s) -> {root}", flush=True)
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) >= 3 and argv[0] == "run" and argv[1] == "--config":
        return run(json.loads(Path(argv[2]).read_text()))
    print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
