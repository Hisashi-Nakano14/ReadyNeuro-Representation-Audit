#!/usr/bin/env python
"""EXT2 pilot v2, D4: K1 v2 (criteria v2, definitions v2 1-1 / 1-2) on SYNTHETIC shards. No real data; CPU; seconds.

The synthetic shards use the real shard layout read by fmrifm's ShardReader (schema 3: bundle members bold_idx /
bold_cortical_gm / bold_affine + json; one run with int8 values x scale). The "existing" shards carry synthetic age / sex
keys in the bundle json (as ext1's builder writes them), so that the 1-1 comparison removes them. The 1-1 comparison and
the rebuild rule are the build script's own (scripts/ext2_pilot_build_v2.py: compare_k1, rebuild_targets); K1 is
scripts/ext2_pilot_v2.py: k1_v2 (the function verify calls).

Cases (instruction D4):
  1  all 9 bitwise                                                        -> a
  2  2 mismatching: one rebuilt == new (b1), one rebuilt within 2F (b2)    -> b
  3a all 9 mismatching, the 3 rebuilt satisfy (b1)                        -> b
  3b all 9 mismatching, the 3 rebuilt satisfy (b2) only (value and patch differences of the rerun's size) -> b
  4a D > 2F for one rebuilt subject                                       -> c
  4b P_D > 2 P_F for one rebuilt subject, everything else satisfied (D = F = 0, Jaccard 0.996) -> c
  4b2 P_D > 2 P_F and Jaccard < 0.99 together                            -> c
  4c Jaccard < 0.99 for a mismatching subject that is NOT rebuilt         -> c
  4d F = 0 (rerun == existing) and D > 0                                  -> c
  5  a rebuilt subject's rerun shard is missing                           -> None (not computable)
  6  rebuild rule: keys given out of order -> ascending, first 3; fewer than 3 -> all
Run:  CUDA_VISIBLE_DEVICES= .venv/bin/python research_tests/ext2_k1_v2_test_v1.py  -> artifacts/ext2_k1_v2_test_v1.json
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import importlib.util  # noqa: E402
import io  # noqa: E402
import json  # noqa: E402
import shutil  # noqa: E402
import tarfile  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

import numpy as np  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "src"))
SCR = Path("/data1/test/readyneuro/ext2/scratch/k1_v2_test_v1")
OUT = REPO / "artifacts" / "ext2_k1_v2_test_v1.json"
KEYS = [f"dsT{i:02d}__01" for i in range(1, 10)]
SHAPE = (48, 48, 48)
SCALE = 0.05
T = 40


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


P2 = load("ext2_pilot_v2_t", REPO / "scripts" / "ext2_pilot_v2.py")
B2 = load("ext2_pilot_build_v2_t", REPO / "scripts" / "ext2_pilot_build_v2.py")


def base_masks():
    g = np.stack(np.meshgrid(*[np.arange(n) for n in SHAPE], indexing="ij"), -1).astype(np.float64)
    r = np.sqrt(((g - (np.array(SHAPE) - 1) / 2) ** 2).sum(-1))
    brain = r < 22.0
    cortical = brain & (r >= 15.0)
    return brain, cortical


def cells_of(cortical):
    """6^3 cells that pass the 10% threshold (the patches), as (i, j, k) cell indices."""
    c = cortical.reshape(SHAPE[0] // 6, 6, SHAPE[1] // 6, 6, SHAPE[2] // 6, 6).mean(axis=(1, 3, 5))
    return [tuple(x) for x in np.argwhere(c > 0.1)]


def write_shard(path: Path, key: str, seed: int, *, value_bump: int = 0, bump_seed: int = 0, drop_cells=(),
                labels: bool = False) -> None:
    brain, cortical = base_masks()
    cortical = cortical.copy()
    for (a, b, c) in drop_cells:                     # remove the cortical voxels of a cell -> the patch disappears
        cortical[a * 6:(a + 1) * 6, b * 6:(b + 1) * 6, c * 6:(c + 1) * 6] = False
    idx = np.flatnonzero(brain.ravel()).astype(np.int32)
    cort = cortical.ravel()[idx].astype(np.uint8)
    rng = np.random.default_rng(seed)
    values = rng.integers(-60, 60, size=(len(idx), T), dtype=np.int16)
    if value_bump:
        r2 = np.random.default_rng(bump_seed)
        sel = r2.choice(np.flatnonzero(cort), size=50, replace=False)
        values[sel, r2.integers(0, T, size=50)] += value_bump
    values = values.astype(np.int8)
    aff = np.diag([2.0, 2.0, 2.0, 1.0]).astype(np.float32)
    aff[:3, 3] = [-47.0, -47.0, -47.0]
    meta = {"kind": "bundle", "schema_version": 3, "bold_shape": list(SHAPE), "subject": key, "work_key": key,
            "space": "native", "split": "train", "accession": key.split("__")[0]}
    if labels:
        meta = {**{k: v for k, v in meta.items() if k != "accession"}}
        meta = dict(list(meta.items())[:7] + [("accession", key.split("__")[0]), ("age", 99.5), ("sex", "SYNTHETIC")])
    run = f"{key}__func_rest_0"
    members = [(f"{key}.bold_idx.npy", idx), (f"{key}.bold_cortical_gm.npy", cort), (f"{key}.bold_affine.npy", aff),
               (f"{key}.json", meta), (f"{run}.values.npy", values),
               (f"{run}.json", {"kind": "bold", "scale": SCALE, "tr": 1.0, "n_frames": T})]
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w") as tf:
        for name, obj in members:
            if isinstance(obj, dict):
                data = json.dumps(obj).encode()
            else:
                bio = io.BytesIO()
                np.save(bio, obj, allow_pickle=False)
                data = bio.getvalue()
            ti = tarfile.TarInfo(name)
            ti.size, ti.mtime = len(data), 0
            tf.addfile(ti, io.BytesIO(data))
    Path(str(path) + ".done").write_bytes(b"")


def run_case(name: str, spec: dict) -> dict:
    """spec: {key: {"new": kwargs, "rerun": kwargs or None}}; keys absent -> new == existing."""
    root = SCR / name
    if root.exists():
        shutil.rmtree(root)
    ex_d, new_d, rr_d = root / "existing", root / "new", root / "rerun"
    for i, k in enumerate(KEYS):
        write_shard(ex_d / f"{k}.tar", k, seed=100 + i, labels=True)
        write_shard(new_d / f"{k}.tar", k, seed=100 + i, **spec.get(k, {}).get("new", {}))
    res = [B2.compare_k1(new_d / f"{k}.tar", ex_d / f"{k}.tar", k) for k in KEYS]
    mism = sorted(r["key"] for r in res if not r["bitwise"])
    rebuild = B2.rebuild_targets(mism)
    for k in rebuild:
        rs = spec.get(k, {}).get("rerun", {})
        if rs is not None:
            write_shard(rr_d / f"{k}.tar", k, seed=100 + KEYS.index(k), **rs)
    k1 = {"n_bitwise": sum(r["bitwise"] for r in res), "n_subjects": len(res), "mismatching": mism,
          "rebuilt_with_unchanged_builder": rebuild, "subjects": res}
    return P2.k1_v2(k1, new_d, ex_d, rr_d)


def main() -> int:
    t0 = time.time()
    if SCR.exists():
        shutil.rmtree(SCR)
    _, cort = base_masks()
    cells = cells_of(cort)
    c0, c1, c2, c3 = cells[0], cells[5], cells[10], cells[15]
    many = cells[20:20 + max(3, int(0.03 * len(cells)))]
    bump = lambda s, v=1: {"value_bump": v, "bump_seed": s}  # noqa: E731
    cases = {
        "1_all_bitwise": ({}, "a"),
        "2_two_mismatching_b1_b2": ({KEYS[2]: {"new": bump(1), "rerun": bump(1)},
                                     KEYS[6]: {"new": bump(2), "rerun": bump(3)}}, "b"),
        "3a_all_mismatching_b1": ({k: {"new": bump(10 + i), "rerun": bump(10 + i)} for i, k in enumerate(KEYS)}, "b"),
        "3b_all_mismatching_b2": ({k: {"new": {**bump(20 + i), "drop_cells": [c0]}, "rerun": {**bump(40 + i), "drop_cells": [c1]}}
                                   for i, k in enumerate(KEYS)}, "b"),
        "4a_D_gt_2F": ({KEYS[0]: {"new": bump(1, 5), "rerun": bump(2, 1)}, KEYS[1]: {"new": bump(3), "rerun": bump(3)}}, "c"),
        "4b_PD_gt_2PF_only": ({KEYS[0]: {"new": {"drop_cells": [c0]}, "rerun": {}}}, "c"),
        "4b2_PD_gt_2PF_and_jaccard": ({KEYS[0]: {"new": {"drop_cells": [c0, c1, c2]}, "rerun": {"drop_cells": [c3]}}}, "c"),
        "4c_jaccard_not_rebuilt": ({**{k: {"new": bump(50 + i), "rerun": bump(50 + i)} for i, k in enumerate(KEYS[:3])},
                                    KEYS[5]: {"new": {"drop_cells": many}}}, "c"),
        "4d_F_zero": ({KEYS[0]: {"new": bump(1), "rerun": {}}}, "c"),
        "5_rerun_missing": ({KEYS[0]: {"new": bump(1), "rerun": None}}, None),
    }
    results, ok_all = {}, True
    for name, (spec, want) in cases.items():
        r = run_case(name, spec)
        ok = r["result"] == want
        ok_all &= ok
        results[name] = {"expected": want, "got": r["result"], "ok": ok, "mismatching": r["mismatching"],
                         "rebuilt": r.get("rebuilt"), "i": r.get("i_all_rebuilt_b1_or_b2"),
                         "ii": r.get("ii_all_mismatching_jaccard_ge_0.99"),
                         "per_subject": {k: {x: v.get(x) for x in ("rebuilt", "satisfied_by", "D", "F", "P_D", "P_F", "jaccard",
                                                                    "b1_new_vs_rerun_bitwise", "new_vs_rerun_max_abs", "error")}
                                         for k, v in r.get("per_subject", {}).items()},
                         "label_keys_removed": sorted({x for v in r["bitwise_1_1"].values()
                                                       for x in (v.get("bundle_json") or {}).get("label_keys_removed_from_existing", [])})}
        print(f"{'PASS' if ok else 'FAIL'} {name}: expected {want} got {r['result']}", flush=True)
    rule = {"out_of_order": B2.rebuild_targets(["dsT09__01", "dsT02__01", "dsT05__01", "dsT01__01"]),
            "two": B2.rebuild_targets(["dsT08__01", "dsT03__01"]), "none": B2.rebuild_targets([])}
    rule_ok = rule == {"out_of_order": ["dsT01__01", "dsT02__01", "dsT05__01"], "two": ["dsT03__01", "dsT08__01"], "none": []}
    print(f"{'PASS' if rule_ok else 'FAIL'} 6_rebuild_rule {rule}", flush=True)
    text = json.dumps(results)
    label_value_leak = "99.5" in text or "SYNTHETIC" in text
    out = {"created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "seconds": round(time.time() - t0, 1), "synthetic_only": True,
           "n_patches_per_synthetic_subject": len(cells), "cases": results, "rebuild_rule": {"got": rule, "ok": rule_ok},
           "label_value_in_results": label_value_leak, "all_ok": bool(ok_all and rule_ok and not label_value_leak)}
    OUT.write_text(json.dumps(out, indent=1, default=str))
    shutil.rmtree(SCR)
    print(f"all_ok={out['all_ok']} ({len(cells)} patches per subject) {out['seconds']} s -> {OUT}")
    return 0 if out["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
