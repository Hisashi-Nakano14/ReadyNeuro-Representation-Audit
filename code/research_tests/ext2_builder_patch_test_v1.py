#!/usr/bin/env python3
"""EXT2 pilot v1, A4: unit tests of the builder change (synthetic data only, CPU, about 3 minutes).

Run with the ReadyNeuro build venv (NOT pytest; the CortexMAE pytest suite is not run):
    /data1/test/readyneuro/tools/ext1/readyneuro_venv/bin/python research_tests/ext2_builder_patch_test_v1.py

Changed kernel:   /data1/test/readyneuro/sources/ReadyNeuro_ext2_v1/preprocess/openneuro.py (branch ext2-affine-v1)
Unchanged kernel: /data1/test/readyneuro/sources/ReadyNeuro/preprocess/openneuro.py (commit 23ddb77)

T1 LTA -> FSL -> apply == LTA applied directly, for scale + shear and rigid matrices, RAS->RAS and VOX->VOX LTAs, and
   three pairs of synthetic images with different voxel orders, flips, obliquity and voxel sizes. lta_convert is the
   real FreeSurfer 8.2.0 binary (the call the kernel makes); fsl_to_ras / resample are the changed kernel's functions.
T2 the SynthMorph / lta_convert command lines: unchanged kernel == changed kernel (default) == changed kernel (rigid
   given); affine differs only in "-m affine".
T3 the whole kernel (anat + run + finish) on a synthetic subject with fake tools (research_tests/ext2_synthetic_v1.py):
   unchanged kernel, changed kernel without the new cfg keys, and changed kernel with t1_to_template_model=rigid and a
   transform_dir give identical files (content; .gz compared decompressed) in the BIDS output and the work directory.
T4 affine: outputs are written under space MNI152NLin2009cAsym_affine, the sidecar claims that space only, the
   transforms are saved, and the saved template->T1 matrix equals the inverse of the (fake) T1->template affine.
T5 affine asked with a deliverable in another space is refused.
Writes artifacts/ext2_builder_patch_test_v1.json. Scratch: /data1/test/readyneuro/ext2/scratch/builder_patch_test_v1
(deleted at the end).
"""
from __future__ import annotations

import gzip
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "research_tests"))
import ext2_synthetic_v1 as syn  # noqa: E402

ORIG = Path("/data1/test/readyneuro/sources/ReadyNeuro")
NEW = Path("/data1/test/readyneuro/sources/ReadyNeuro_ext2_v1")
SCRATCH = Path("/data1/test/readyneuro/ext2/scratch/builder_patch_test_v1")
OUT = REPO / "artifacts" / "ext2_builder_patch_test_v1.json"
AFFINE_SPACE = "MNI152NLin2009cAsym_affine"
os.environ["TEMPLATEFLOW_HOME"] = "/data1/test/readyneuro/tools/ext1/templateflow"


def load_kernel(root: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, root / "preprocess" / "openneuro.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def lta_convert(lta: Path, mat: Path, src: Path, dst: Path, env: dict) -> None:
    r = subprocess.run(["lta_convert", "--inlta", str(lta), "--outfsl", str(mat), "--src", str(src), "--trg", str(dst)],
                       capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError(f"lta_convert failed: {r.stderr[-800:]}")


def direct_apply(a_src_to_dst: np.ndarray, src_img, dst_img) -> np.ndarray:
    from scipy.ndimage import map_coordinates
    w = syn.world_grid(dst_img.shape, dst_img.affine).reshape(-1, 3)
    ws = (np.linalg.inv(a_src_to_dst) @ np.c_[w, np.ones(len(w))].T)
    vs = (np.linalg.inv(src_img.affine) @ ws)[:3]
    vals = map_coordinates(np.asarray(src_img.dataobj, np.float32), vs, order=1, mode="constant", cval=0.0)
    return vals.reshape(dst_img.shape[:3])


# ----------------------------------------------------------------------------- T1
def t1_lta_fsl(new, env) -> dict:
    import nibabel as nib

    d = SCRATCH / "t1"
    d.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    pairs = {
        "PIR_1x1x1.1_to_LAS_1mm": (((60, 72, 60), (1.0, 1.0, 1.1), (1, 2, 0), (-1, -1, 1), None),
                                   ((64, 76, 62), (1.0, 1.0, 1.0), (0, 1, 2), (-1, 1, 1), None)),
        "oblique_RAS_2.5x3x3.5_to_LPS_1.5mm": (((40, 36, 30), (2.5, 3.0, 3.5), (0, 1, 2), (1, 1, 1), syn.rot(0, 10.0) @ syn.rot(2, -7.0)),
                                               ((70, 80, 60), (1.5, 1.5, 1.5), (0, 1, 2), (-1, -1, 1), None)),
        "LAS_1mm_to_PIR_2mm": (((66, 78, 60), (1.0, 1.0, 1.0), (0, 1, 2), (-1, 1, 1), None),
                               ((40, 46, 40), (2.0, 2.0, 2.0), (1, 2, 0), (-1, -1, 1), None)),
    }
    mats = {"affine_scale_shear": syn.AFFINE_T1, "rigid": syn.RIGID_T1}
    cases = []
    for pname, (s, t) in pairs.items():
        imgs = {}
        for role, (shape, zooms, perm, flips, rotm) in (("src", s), ("dst", t)):
            aff = syn.make_affine(shape, zooms, perm=perm, flips=flips, rotation=rotm)
            data = syn.phantom_intensity(syn.world_grid(shape, aff), rng, radii=(30.0, 36.0, 28.0))
            p = d / f"{pname}_{role}.nii.gz"
            nib.save(nib.Nifti1Image(data, aff), p)
            imgs[role] = p
        src_img, dst_img = nib.load(imgs["src"]), nib.load(imgs["dst"])
        for mname, a in mats.items():
            for kind in ("ras", "vox"):
                lta, mat = d / f"{pname}_{mname}_{kind}.lta", d / f"{pname}_{mname}_{kind}.mat"
                syn.write_lta(lta, a, str(imgs["src"]), str(imgs["dst"]), kind=kind)
                lta_convert(lta, mat, imgs["src"], imgs["dst"], env)
                m_kernel = new.fsl_to_ras(mat, src_img, dst_img)            # dst RAS -> src RAS, as the kernel uses it
                a_lta = syn.read_lta_ras(lta, str(imgs["src"]), str(imgs["dst"]))
                mat_err = float(np.abs(m_kernel - np.linalg.inv(a_lta)).max())
                via_kernel = np.asarray(new.resample(m_kernel, src_img, dst_img, 1).dataobj, np.float64)
                direct = direct_apply(a_lta, src_img, dst_img).astype(np.float64)
                img_err = float(np.abs(via_kernel - direct).max())
                scale = float(np.abs(np.asarray(src_img.dataobj)).max())
                ok = mat_err <= 1e-3 and img_err <= 1e-3 * scale and float(np.abs(direct).max()) > 0.1 * scale
                cases.append({"pair": pname, "matrix": mname, "lta_type": kind, "det_linear": float(np.linalg.det(a[:3, :3])),
                              "max_abs_matrix_error": mat_err, "max_abs_image_error": img_err,
                              "image_error_tolerance": 1e-3 * scale, "ok": ok})
    return {"name": "T1 LTA->FSL->apply equals LTA applied directly", "ok": all(c["ok"] for c in cases), "cases": cases,
            "tolerances": "matrix: max |fsl_to_ras(mat) - inv(LTA RAS matrix)| <= 1e-3; image: max |difference| <= 1e-3 x max|src|"}


# ----------------------------------------------------------------------------- T2
def t2_commands(orig, new) -> dict:
    def capture(mod, **kw):
        got = []
        saved = mod.run
        mod.run = lambda block: got.append(block)
        try:
            mod.rigid_register(Path("/x/moving.nii.gz"), "/x/fixed.nii.gz", Path("/x/out.lta"), Path("/x/out.mat"), **kw)
        finally:
            mod.run = saved
        return got[0]
    o, n0, nr, na = capture(orig), capture(new), capture(new, model="rigid"), capture(new, model="affine")
    ok = o == n0 == nr and na == o.replace("-m rigid", "-m affine") and na != o
    return {"name": "T2 command lines", "ok": ok, "unchanged": o.strip().splitlines(), "affine": na.strip().splitlines()}


# ----------------------------------------------------------------------------- T3-T5
def content_hashes(root: Path, skip: Path | None = None) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or (skip is not None and skip in p.parents):
            continue
        data = p.read_bytes()
        if p.name.endswith(".gz"):
            data = gzip.decompress(data)
        out[str(p.relative_to(root))] = hashlib.sha256(data).hexdigest()
    return out


def run_kernel(root: Path, case: Path, raw_src: dict, cfg: dict, deliverable_space: str, env: dict):
    if case.exists():
        shutil.rmtree(case)
    raw = case / "raw"
    raw.mkdir(parents=True)
    shutil.copyfile(raw_src["t1"], raw / "T1w.nii.gz")
    shutil.copyfile(raw_src["bold"], raw / "run-00_bold.nii.gz")
    item = {"key": "dsSYN01__01", "deliverables": [{"kind": "pretrain_tar", "space": deliverable_space, "split": "train"}],
            "sources": {"t1": {"name": "T1w.nii.gz", "uri": "synthetic"},
                        "runs": [{"idx": 0, "run": "func_rest_0", "name": "run-00_bold.nii.gz", "uri": "synthetic",
                                  "tr_acq": raw_src["tr"]}],
                        "meta": {"accession": "dsSYN01"}}}
    (case / "item.json").write_text(json.dumps(item))
    (case / "cfg.json").write_text(json.dumps(cfg))
    t0 = time.time()
    r = subprocess.run([sys.executable, str(root / "preprocess" / "openneuro.py"), str(raw), str(case / "bids"),
                        "--item", str(case / "item.json"), "--cfg", str(case / "cfg.json")],
                       capture_output=True, text=True, env=env)
    return r, round(time.time() - t0, 1)


def t3_t5_kernel(env) -> list[dict]:
    raw_root = SCRATCH / "raw"
    src = syn.make_subject_raw(raw_root, "dsSYN01", "01", seed=11, n_frames=20, scale=1.08)
    case = SCRATCH / "case"
    variants = {"unchanged_kernel": (ORIG, {}), "changed_kernel_no_new_keys": (NEW, {}),
                "changed_kernel_rigid_given_transform_dir": (NEW, {"t1_to_template_model": "rigid",
                                                                   "transform_dir": str(SCRATCH / "transforms_rigid")})}
    hashes, runs = {}, {}
    for name, (root, cfg) in variants.items():
        r, secs = run_kernel(root, case, src, cfg, "native", env)
        runs[name] = {"return_code": r.returncode, "seconds": secs, "stderr_tail": r.stderr[-600:] if r.returncode else ""}
        hashes[name] = content_hashes(case, skip=None) if r.returncode == 0 else {}
        for k in ("item.json", "cfg.json"):
            hashes[name].pop(k, None)
    ref = hashes["unchanged_kernel"]
    same = {n: (h == ref) for n, h in hashes.items()}
    tdir = SCRATCH / "transforms_rigid" / "dsSYN01__01"
    t3 = {"name": "T3 rigid: unchanged kernel == changed kernel (no keys / rigid given)",
          "ok": all(v["return_code"] == 0 for v in runs.values()) and all(same.values()) and len(ref) > 10
          and (tdir / "t1_to_mni.lta").exists() and (tdir / "mni_to_t1_ras.txt").exists()
          and not (SCRATCH / "transforms_none").exists(),
          "runs": runs, "n_files_compared": len(ref), "identical_to_unchanged": same,
          "files_compared": sorted(ref), "transforms_saved_when_asked": sorted(p.name for p in tdir.iterdir()) if tdir.exists() else []}

    # T4 affine
    tdir_a = SCRATCH / "transforms_affine"
    r, secs = run_kernel(NEW, case, src, {"t1_to_template_model": "affine", "transform_dir": str(tdir_a)}, AFFINE_SPACE, env)
    files = sorted(str(p.relative_to(case)) for p in case.rglob("*") if p.is_file())
    bids_files = [f for f in files if f.startswith("bids/")]
    named = [f for f in bids_files if "_space-" in f]
    sidecar = json.loads((case / "bids" / "sub-dsSYN0101" / "sub-dsSYN0101_desc-fmridata.json").read_text()) if r.returncode == 0 else {}
    d = tdir_a / "dsSYN01__01"
    m = np.loadtxt(d / "mni_to_t1_ras.txt") if (d / "mni_to_t1_ras.txt").exists() else np.full((4, 4), np.nan)
    err = float(np.abs(m - np.linalg.inv(syn.AFFINE_T1)).max())
    det_t = float(1.0 / np.linalg.det(m[:3, :3])) if np.isfinite(m).all() else None
    in_fov = None
    if r.returncode == 0:
        import nibabel as nib
        bm = case / "bids" / "sub-dsSYN0101" / "func" / f"sub-dsSYN0101_run-00_space-{AFFINE_SPACE}_desc-brain_mask.nii.gz"
        in_fov = int((np.asarray(nib.load(bm).dataobj) != 0).sum())
    t4 = {"name": "T4 affine: own space name, transforms saved, saved matrix = inverse of the T1->template affine",
          "ok": r.returncode == 0 and len(named) >= 9 and all(f"_space-{AFFINE_SPACE}_" in f for f in named)
          and sidecar.get("spaces") == [AFFINE_SPACE] and err <= 1e-3 and (in_fov or 0) > 1000
          and all((d / n).exists() for n in ("t1_to_mni.lta", "t1_to_mni.mat", "mni_to_t1_ras.txt", "t1_to_mni.json",
                                             "epi2t1_00.lta", "epi2t1_00.mat", "mni_to_mean_run-00_ras.txt", "run-00.json")),
          "return_code": r.returncode, "seconds": secs, "stderr_tail": r.stderr[-600:] if r.returncode else "",
          "space_named_files": named, "sidecar_spaces": sidecar.get("spaces"),
          "max_abs_error_saved_vs_inverse_fake_affine": err, "det_T1_to_template": det_t,
          "det_fake_affine": float(np.linalg.det(syn.AFFINE_T1[:3, :3])), "func_brain_mask_voxels_in_fov": in_fov,
          "transforms_saved": sorted(p.name for p in d.iterdir()) if d.exists() else []}

    # T5 refusal
    r5, _ = run_kernel(NEW, case, src, {"t1_to_template_model": "affine"}, "native", env)
    t5 = {"name": "T5 affine with a native deliverable is refused", "ok": r5.returncode != 0 and "deliverables ask for" in r5.stderr,
          "return_code": r5.returncode, "stderr_last_line": (r5.stderr.strip().splitlines() or [""])[-1][:300]}
    return [t3, t4, t5]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> int:
    t0 = time.time()
    if SCRATCH.exists():
        shutil.rmtree(SCRATCH)
    SCRATCH.mkdir(parents=True)
    bin_dir = syn.install_fake_bin(SCRATCH / "fake_bin")
    env = syn.fake_env(bin_dir)
    os.environ["PATH"] = env["PATH"]                     # lta_convert for T1
    orig, new = load_kernel(ORIG, "kernel_unchanged"), load_kernel(NEW, "kernel_changed")
    results = [t1_lta_fsl(new, env), t2_commands(orig, new)] + t3_t5_kernel(env)
    out = {"created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "seconds": round(time.time() - t0, 1),
           "all_ok": all(r["ok"] for r in results),
           "kernels": {"unchanged": {"path": str(ORIG / "preprocess/openneuro.py"), "sha256": sha(ORIG / "preprocess/openneuro.py")},
                       "changed": {"path": str(NEW / "preprocess/openneuro.py"), "sha256": sha(NEW / "preprocess/openneuro.py")}},
           "python": sys.version.split()[0], "synthetic_only": True, "tests": results}
    OUT.write_text(json.dumps(out, indent=1))
    shutil.rmtree(SCRATCH)
    for r in results:
        print(f"{'PASS' if r['ok'] else 'FAIL'}  {r['name']}")
    print(f"all_ok={out['all_ok']}  {out['seconds']} s  -> {OUT}")
    return 0 if out["all_ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
