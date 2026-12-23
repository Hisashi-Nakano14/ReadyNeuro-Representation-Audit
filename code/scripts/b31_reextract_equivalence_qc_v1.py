#!/usr/bin/env python
"""Re-extraction equivalence QC (v1; CC_instruction_b31_reextract_qc_and_status_v1.md). QC only, not an analysis.

extract  (USER-STARTED, GPU 1): re-extracts the two pilot checkpoints (readyneuro-747h/seed42, readyneuro-22373h/seed42)
         through exactly the path used for the 13-checkpoint extraction: the FROZEN pilot main()
         (scripts/b31_extract_embeddings.py) patched by the frozen wrapper's patch_pilot_module()/registry()/gpu_info()
         (scripts/b31_extract_13ckpt_v2.py). The only difference is the output root, which is the dedicated tree
         /data1/test/readyneuro/embeddings/b31_reextract_qc_v1/ (never b31_primary_v1/ or b31_posthoc_baseline_v1/).
         One process per checkpoint (as in the 13-checkpoint run); wall time per checkpoint is recorded in
         <out>/reextract_run.json. Resume: a checkpoint whose output holds extraction_run.json is skipped; an
         incomplete output is renamed to <dir>.incomplete_<timestamp> (never deleted) before it is repeated.

compare  (CC, no GPU): compares every saved array (clips/<shard>.npz: all keys; qa_tokens/*.npy) of the re-extraction
         with the frozen pilot embeddings (read only), for all 105 subjects. Fixed criterion:
           all arrays bit-identical (same dtype, shape and bytes)  -> RE-EXTRACTION EQUIVALENCE: PASS (bitwise)
           anything else (incl. a missing file or array)           -> RE-EXTRACTION EQUIVALENCE: NOT BITWISE
         For NOT BITWISE the number of differing arrays, the maximum absolute difference and the maximum relative
         difference (per array: max|new - frozen| / max|frozen|) are reported; no conclusion is drawn.
         Writes artifacts/b31_reextract_equivalence_qc_v1.json (refuses to overwrite: run once).

  # user, GPU 1 (both checkpoints, one process each):
  CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 OMP_NUM_THREADS=8 .venv/bin/python scripts/b31_reextract_equivalence_qc_v1.py \
      extract --i-am-the-user-starting-a-long-job
  # CC, no GPU:
  .venv/bin/python scripts/b31_reextract_equivalence_qc_v1.py compare
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
GUARD = "--i-am-the-user-starting-a-long-job"
FROZEN_ROOT = Path("/data1/test/readyneuro/embeddings/b31_primary_v1")
REEXTRACT_ROOT = Path("/data1/test/readyneuro/embeddings/b31_reextract_qc_v1")
FORBIDDEN_ROOTS = (FROZEN_ROOT, Path("/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1"))
CHECKPOINTS = ("readyneuro-747h/seed42", "readyneuro-22373h/seed42")
OUT_JSON = ART / "b31_reextract_equivalence_qc_v1.json"
PASS = "RE-EXTRACTION EQUIVALENCE: PASS (bitwise)"
NOT_BITWISE = "RE-EXTRACTION EQUIVALENCE: NOT BITWISE"


def _inside(path: Path, root: Path) -> bool:
    p, r = path.resolve(), root.resolve()
    return p == r or r in p.parents


def assert_safe_root(root: Path):
    for f in FORBIDDEN_ROOTS:
        if _inside(root, f) or _inside(f, root):
            sys.exit(f"refusing: re-extraction root {root} overlaps the frozen tree {f}")


# ----------------------------------------------------------------------------- compare (pure numpy; unit-tested)
def compare_array(new: np.ndarray, ref: np.ndarray) -> dict:
    same = new.dtype == ref.dtype and new.shape == ref.shape and new.tobytes() == ref.tobytes()
    out = {"bitwise_equal": bool(same), "dtype": [str(new.dtype), str(ref.dtype)], "shape": [list(new.shape), list(ref.shape)]}
    if not same and new.shape == ref.shape and new.size:
        a, b = new.astype(np.float64), ref.astype(np.float64)
        diff = np.abs(a - b)
        scale = float(np.max(np.abs(b)))
        out["n_elements_differing"] = int(np.count_nonzero(new != ref))
        out["max_abs_diff"] = float(np.nanmax(diff))
        out["max_rel_diff"] = float(np.nanmax(diff) / scale) if scale > 0 else float("inf")
    return out


def _arrays_in(path: Path) -> dict:
    if path.suffix == ".npz":
        with np.load(path) as z:
            return {k: z[k] for k in z.files}
    return {"array": np.load(path)}


def compare_trees(new_dir: Path, ref_dir: Path) -> dict:
    """Compare every saved array under clips/*.npz and qa_tokens/*.npy of one checkpoint."""
    files = []
    for sub, pattern in (("clips", "*.npz"), ("qa_tokens", "*.npy")):
        ref_files = {p.name for p in (ref_dir / sub).glob(pattern)}
        new_files = {p.name for p in (new_dir / sub).glob(pattern)}
        files += [(sub, n, n in new_files, n in ref_files) for n in sorted(ref_files | new_files)]
    res = {"files_compared": 0, "files_missing_in_new": [], "files_extra_in_new": [], "arrays_compared": 0,
           "arrays_equal": 0, "arrays_missing": [], "differing": []}
    for sub, name, in_new, in_ref in files:
        if not in_new:
            res["files_missing_in_new"].append(f"{sub}/{name}")
            continue
        if not in_ref:
            res["files_extra_in_new"].append(f"{sub}/{name}")
            continue
        res["files_compared"] += 1
        a, b = _arrays_in(new_dir / sub / name), _arrays_in(ref_dir / sub / name)
        for key in sorted(set(a) | set(b)):
            if key not in a or key not in b:
                res["arrays_missing"].append(f"{sub}/{name}:{key}")
                continue
            c = compare_array(a[key], b[key])
            res["arrays_compared"] += 1
            if c["bitwise_equal"]:
                res["arrays_equal"] += 1
            else:
                res["differing"].append({"array": f"{sub}/{name}:{key}", **c})
    res["all_bitwise"] = (res["arrays_compared"] > 0 and res["arrays_equal"] == res["arrays_compared"]
                          and not res["files_missing_in_new"] and not res["files_extra_in_new"] and not res["arrays_missing"])
    return res


def verdict(per_ckpt: dict) -> dict:
    ok = bool(per_ckpt) and all(r["all_bitwise"] for r in per_ckpt.values())
    diffs = [d for r in per_ckpt.values() for d in r["differing"]]
    out = {"verdict": PASS if ok else NOT_BITWISE,
           "files_compared": sum(r["files_compared"] for r in per_ckpt.values()),
           "arrays_compared": sum(r["arrays_compared"] for r in per_ckpt.values()),
           "arrays_equal": sum(r["arrays_equal"] for r in per_ckpt.values()),
           "arrays_differing": len(diffs),
           "files_missing_in_new": sum(len(r["files_missing_in_new"]) for r in per_ckpt.values()),
           "files_extra_in_new": sum(len(r["files_extra_in_new"]) for r in per_ckpt.values()),
           "arrays_missing": sum(len(r["arrays_missing"]) for r in per_ckpt.values())}
    if not ok:
        abs_d = [d["max_abs_diff"] for d in diffs if "max_abs_diff" in d]
        rel_d = [d["max_rel_diff"] for d in diffs if "max_rel_diff" in d]
        out["max_abs_diff"] = max(abs_d) if abs_d else None
        out["max_rel_diff"] = max(rel_d) if rel_d else None
        out["note"] = "NOT BITWISE: no conclusion is drawn; waiting for the user's decision"
    return out


def run_compare(new_root: Path = REEXTRACT_ROOT, ref_root: Path = FROZEN_ROOT, out_json: Path = OUT_JSON) -> int:
    if out_json.exists():
        sys.exit(f"{out_json} exists; compare is run once")
    per, timing = {}, {}
    for c in CHECKPOINTS:
        new_dir, ref_dir = new_root / c, ref_root / c
        if not (new_dir / "extraction_run.json").exists():
            sys.exit(f"refusing: {new_dir} has no extraction_run.json (re-extraction not complete)")
        per[c] = compare_trees(new_dir, ref_dir)
        new_meta = json.loads((new_dir / "extraction_run.json").read_text())
        ref_meta = json.loads((ref_dir / "extraction_run.json").read_text())
        wrap = new_dir / "reextract_run.json"
        timing[c] = {"pilot_runtime_seconds": ref_meta["runtime_seconds"], "pilot_started": ref_meta["started"],
                     "reextract_runtime_seconds": new_meta["runtime_seconds"], "reextract_started": new_meta["started"],
                     "reextract_wall_seconds": json.loads(wrap.read_text()).get("wall_seconds") if wrap.exists() else None,
                     "reextract_determinism_all_bitwise": all(d["bitwise_identical"] for d in new_meta["determinism"]),
                     "environment_pilot": ref_meta.get("environment"), "environment_reextract": new_meta.get("environment")}
    report = {"summary": verdict(per), "per_checkpoint": per, "timing": timing,
              "frozen_root_read_only": str(ref_root), "reextract_root": str(new_root),
              "criterion": "bitwise equality (dtype, shape, bytes) of every array in clips/*.npz and qa_tokens/*.npy",
              "created": dt.datetime.now().astimezone().isoformat()}
    out_json.write_text(json.dumps(report, indent=1, default=str))
    s = report["summary"]
    print(f"files compared {s['files_compared']}, arrays compared {s['arrays_compared']}, equal {s['arrays_equal']}, "
          f"differing {s['arrays_differing']}, missing files {s['files_missing_in_new']}, missing arrays {s['arrays_missing']}")
    if "max_abs_diff" in s:
        print(f"max abs diff {s['max_abs_diff']}, max rel diff {s['max_rel_diff']}")
    print(s["verdict"])
    return 0


# ----------------------------------------------------------------------------- extract (user, GPU 1)
def run_one(ckpt: str, root: Path = REEXTRACT_ROOT) -> dict:
    import b31_extract_13ckpt_v2 as wrap        # frozen wrapper (13-checkpoint extraction path)
    import b31_extract_embeddings as ex          # frozen pilot extraction

    assert_safe_root(root)
    out_dir = root / ckpt
    state = wrap.prepare_out_dir(out_dir)
    if state == "complete":
        return {"checkpoint": ckpt, "status": "skipped (complete)"}
    info = wrap.gpu_info()                       # exits unless CUDA_VISIBLE_DEVICES=1
    wrap.patch_pilot_module(ex, wrap.registry())
    ex.EMBED_ROOT = root                         # the only difference from the 13-checkpoint path
    assert ex.EMBED_ROOT / ckpt == out_dir and not any(_inside(out_dir, f) for f in FORBIDDEN_ROOTS)
    started = dt.datetime.now().astimezone().isoformat()
    t0 = time.time()
    rc = ex.main(["--checkpoint", ckpt])
    wall = time.time() - t0
    (out_dir / "reextract_run.json").write_text(json.dumps({"checkpoint": ckpt, "started": started, "wall_seconds": wall,
                                                            "prior_state": state, "return_code": rc, **info}, indent=1))
    return {"checkpoint": ckpt, "status": f"ran (rc={rc})", "prior_state": state, "wall_seconds": round(wall, 1)}


def run_extract(args) -> int:
    if not args.guard:
        sys.exit(f"refusing to run: GPU job; the user starts it with {GUARD}")
    assert_safe_root(REEXTRACT_ROOT)
    if args.checkpoint:                          # child process: exactly one checkpoint
        if args.checkpoint not in CHECKPOINTS:
            sys.exit(f"only the pilot checkpoints {CHECKPOINTS} are re-extracted")
        print(json.dumps(run_one(args.checkpoint), indent=1), flush=True)
        return 0
    rcs = {}
    for c in CHECKPOINTS:                        # one process per checkpoint, as in the 13-checkpoint run
        print(f"[reextract] {c} start {dt.datetime.now().astimezone().isoformat()}", flush=True)
        rcs[c] = subprocess.run([sys.executable, __file__, "extract", "--checkpoint", c, GUARD]).returncode
        print(f"[reextract] {c} end {dt.datetime.now().astimezone().isoformat()} rc={rcs[c]}", flush=True)
    print("[reextract] DONE" if all(v == 0 for v in rcs.values()) else f"[reextract] FAILED {rcs}", flush=True)
    return 0 if all(v == 0 for v in rcs.values()) else 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("mode", choices=["extract", "compare"])
    p.add_argument("--checkpoint")
    p.add_argument(GUARD, dest="guard", action="store_true")
    a = p.parse_args(argv)
    return run_extract(a) if a.mode == "extract" else run_compare()


if __name__ == "__main__":
    raise SystemExit(main())
