#!/usr/bin/env python3
"""EXT2 pilot v1 (A4 tests, A6 rehearsal): synthetic raw BIDS subjects, LTA read/write, and FAKE command-line tools
that stand in for N4 / SynthSeg / mri_convert / mri_mask / SynthMorph / mcflirt on SYNTHETIC data only.

Run with the ReadyNeuro build venv (nibabel, numpy, scipy). No real image is read or written here.

The fake tools are deterministic. They let the unchanged driver and the (changed and unchanged) from-raw kernel run end
to end on synthetic data, so that the kernel's own code (file naming, transform composition, the single BOLD resample,
the finalizer) is exercised without FreeSurfer. `lta_convert` is NOT faked: the real FreeSurfer 8.2.0 binary (container
wrapper in /data1/test/readyneuro/tools/ext1/bin) converts the fake LTAs, as in the real pipeline.

    python ext2_synthetic_v1.py <tool name> <args...>      # dispatch used by the fake bin directory
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import numpy as np

TOOLS_BIN = Path("/data1/test/readyneuro/tools/ext1/bin")
FAKE_TOOLS = ("N4BiasFieldCorrection", "mri_synthseg", "mri_convert", "mri_mask", "mri_synthmorph", "mcflirt")


# ----------------------------------------------------------------------------- geometry helpers
def rot(axis: int, deg: float) -> np.ndarray:
    a = np.deg2rad(deg)
    c, s = np.cos(a), np.sin(a)
    r = np.eye(4)
    i, j = [k for k in range(3) if k != axis]
    r[i, i], r[i, j], r[j, i], r[j, j] = c, -s, s, c
    return r


def trans(t) -> np.ndarray:
    m = np.eye(4)
    m[:3, 3] = t
    return m


def make_affine(shape, zooms, perm=(0, 1, 2), flips=(1, 1, 1), rotation=None) -> np.ndarray:
    """A voxel->RAS affine whose voxel axes are a permutation / flip of RAS, scaled by zooms, optionally rotated,
    and centred so that the volume centre sits at the world origin."""
    a = np.zeros((4, 4))
    for vox_axis, (ras_axis, f) in enumerate(zip(perm, flips)):
        a[ras_axis, vox_axis] = f * zooms[vox_axis]
    a[3, 3] = 1.0
    if rotation is not None:
        a = rotation @ a
    centre = a @ np.r_[(np.asarray(shape[:3]) - 1) / 2.0, 1.0]
    a[:3, 3] -= centre[:3]
    return a


def world_grid(shape, affine) -> np.ndarray:
    ijk = np.stack(np.meshgrid(*[np.arange(n) for n in shape[:3]], indexing="ij"), -1).reshape(-1, 3)
    return (affine[:3, :3] @ ijk.T + affine[:3, 3:4]).T.reshape(*shape[:3], 3)


def phantom_labels(world: np.ndarray, radii=(60.0, 75.0, 55.0), centre=(0.0, 0.0, 0.0)) -> np.ndarray:
    """aseg-like labels on world coordinates: WM 2/41, cortex 3/42 (outer shell), thalamus 10/49, 0 outside."""
    p = (world - np.asarray(centre)) / np.asarray(radii)
    r = np.sqrt((p ** 2).sum(-1))
    right = world[..., 0] - centre[0] > 0
    lab = np.zeros(world.shape[:3], np.int32)
    lab[(r < 1.0)] = np.where(right, 42, 3)[(r < 1.0)]
    lab[(r < 0.78)] = np.where(right, 41, 2)[(r < 0.78)]
    for sx, val in ((20.0, 49), (-20.0, 10)):
        th = np.sqrt(((world - np.asarray(centre) - np.array([sx, -5.0, 5.0])) ** 2).sum(-1)) < 10.0
        lab[th] = val
    return lab


def phantom_intensity(world: np.ndarray, rng, radii=(60.0, 75.0, 55.0), centre=(0.0, 0.0, 0.0)) -> np.ndarray:
    lab = phantom_labels(world, radii, centre)
    head = np.sqrt((((world - np.asarray(centre)) / (np.asarray(radii) + 12.0)) ** 2).sum(-1)) < 1.0
    img = np.where(head, 0.25, 0.0)
    img = np.where(np.isin(lab, (3, 42)), 0.65, img)
    img = np.where(np.isin(lab, (2, 41)), 1.0, img)
    img = np.where(np.isin(lab, (10, 49)), 0.8, img)
    img = img + 0.02 * np.sin(world[..., 0] / 7.0) * np.cos(world[..., 1] / 9.0)
    return (1000.0 * img + rng.normal(0.0, 5.0, img.shape) * head).astype(np.float32)


# ----------------------------------------------------------------------------- synthetic raw BIDS
def make_subject_raw(raw_root: Path, ds: str, sub: str, seed: int, n_frames: int = 170, tr: float = 2.0,
                     t1_shape=(150, 176, 150), t1_zooms=(1.0, 1.0, 1.1), bold_shape=(42, 50, 38),
                     bold_zooms=(3.5, 3.5, 4.0), scale=1.0) -> dict:
    """A synthetic subject in the bucket layout used by ext1 (raw_root/openneuro.org/<ds>/sub-<sub>/...).
    T1: sagittal-like PIR voxel order with 1.1 mm slices; BOLD: RAS-like with a 10 degree tilt. `scale` stretches the
    phantom brain (so an affine registration has something to undo)."""
    import nibabel as nib

    rng = np.random.default_rng(seed)
    base = raw_root / "openneuro.org" / ds / f"sub-{sub}"
    (base / "anat").mkdir(parents=True, exist_ok=True)
    (base / "func").mkdir(parents=True, exist_ok=True)
    radii = tuple(r * scale for r in (60.0, 75.0, 55.0))
    t1_aff = make_affine(t1_shape, t1_zooms, perm=(1, 2, 0), flips=(-1, -1, 1))
    t1 = phantom_intensity(world_grid(t1_shape, t1_aff), rng, radii)
    t1_path = base / "anat" / f"sub-{sub}_T1w.nii.gz"
    t1_img = nib.Nifti1Image(t1, t1_aff)
    t1_img.header["descrip"] = f"scale={scale:g}".encode()
    nib.save(t1_img, t1_path)
    b_aff = make_affine(bold_shape, bold_zooms, rotation=rot(0, 10.0))
    w = world_grid(bold_shape, b_aff)
    lab = phantom_labels(w, radii)
    basei = phantom_intensity(w, rng, radii) * 0.5 + 200.0 * (lab > 0)
    t = np.arange(n_frames)
    sig = (np.sin(2 * np.pi * 0.03 * t)[None, None, None, :] * (np.isin(lab, (3, 42)))[..., None] * 8.0)
    bold = basei[..., None] + sig + rng.normal(0.0, 4.0, bold_shape + (n_frames,)) * (basei[..., None] > 0)
    b_path = base / "func" / f"sub-{sub}_task-rest_run-1_bold.nii.gz"
    img = nib.Nifti1Image(bold.astype(np.float32), b_aff)
    img.header.set_zooms(tuple(bold_zooms) + (tr,))
    nib.save(img, b_path)
    (base / "func" / f"sub-{sub}_task-rest_run-1_bold.json").write_text(json.dumps({"RepetitionTime": tr}))
    return {"t1": t1_path, "bold": b_path, "tr": tr}


# ----------------------------------------------------------------------------- LTA files
def _vol_info(img, path: str) -> list[str]:
    aff = np.asarray(img.affine, float)
    z = np.sqrt((aff[:3, :3] ** 2).sum(0))
    cos = aff[:3, :3] / z
    c = aff @ np.r_[np.asarray(img.shape[:3]) / 2.0, 1.0]
    f = lambda v: " ".join(f"{x:.15e}" for x in v)  # noqa: E731
    return ["valid = 1  # volume info valid", f"filename = {path}", "volume = " + " ".join(str(int(n)) for n in img.shape[:3]),
            f"voxelsize = {f(z)}", f"xras   = {f(cos[:, 0])}", f"yras   = {f(cos[:, 1])}", f"zras   = {f(cos[:, 2])}",
            f"cras   = {f(c[:3])}"]


def write_lta(path: Path, ras_src_to_dst: np.ndarray, src_path: str, dst_path: str, kind: str = "ras") -> None:
    """LTA mapping src RAS -> dst RAS (kind "ras", type 1) or the same as voxel -> voxel (kind "vox", type 0)."""
    import nibabel as nib

    src, dst = nib.load(src_path), nib.load(dst_path)
    m = np.asarray(ras_src_to_dst, float)
    if kind == "vox":
        m = np.linalg.inv(dst.affine) @ m @ src.affine
        head = ["type      = 0 # LINEAR_VOX_TO_VOX"]
    else:
        head = ["type      = 1 # LINEAR_RAS_TO_RAS"]
    lines = [f"# transform file {path}", "# created by ext2_synthetic_v1 (synthetic test data)"] + head + [
        "nxforms   = 1", "mean      = 0.0000 0.0000 0.0000", "sigma     = 1.0000", "1 4 4"]
    lines += [" ".join(f"{x:.15e}" for x in row) for row in m]
    lines += ["src volume info"] + _vol_info(src, src_path) + ["dst volume info"] + _vol_info(dst, dst_path)
    lines += ["subject unknown", "fscale 0.100000"]
    Path(path).write_text("\n".join(lines) + "\n")


def read_lta_ras(path: Path, src_path: str, dst_path: str) -> np.ndarray:
    """The src RAS -> dst RAS matrix of an LTA (type 0 converted with the NIfTI affines of src / dst)."""
    import nibabel as nib

    lines = Path(path).read_text().splitlines()
    typ = next(int(l.split("=")[1].split("#")[0]) for l in lines if l.strip().startswith("type"))
    i = next(k for k, l in enumerate(lines) if l.strip() == "1 4 4")
    m = np.array([[float(x) for x in lines[i + 1 + r].split()] for r in range(4)])
    if typ == 0:
        src, dst = nib.load(src_path), nib.load(dst_path)
        m = dst.affine @ m @ np.linalg.inv(src.affine)
    elif typ != 1:
        raise ValueError(f"LTA type {typ} not handled")
    return m


# ----------------------------------------------------------------------------- the fake transforms
RIGID_T1 = trans([2.0, -3.0, 1.5]) @ rot(2, 6.0) @ rot(0, -3.0)
AFFINE_T1 = (trans([1.0, -2.0, 2.5]) @ rot(2, 4.0) @
             np.array([[1.12, 0.06, 0.0, 0.0], [0.0, 0.93, 0.04, 0.0], [0.03, 0.0, 1.05, 0.0], [0, 0, 0, 1.0]]))
RIGID_EPI = trans([-1.0, 1.5, -2.0]) @ rot(1, 2.0)


def fake_transform(model: str, moving: str) -> np.ndarray:
    if "mean_reg" in Path(moving).name:            # mean EPI -> T1 (always rigid in the kernel)
        return RIGID_EPI
    return AFFINE_T1 if model == "affine" else RIGID_T1


# ----------------------------------------------------------------------------- the fake tools
def _arg(argv, flag):
    return argv[argv.index(flag) + 1]


def tool(name: str, argv: list[str]) -> int:
    import nibabel as nib

    if name == "N4BiasFieldCorrection":
        img = nib.load(_arg(argv, "-i"))
        out = nib.Nifti1Image(np.asarray(img.dataobj, np.float32), img.affine)
        out.header["descrip"] = img.header["descrip"]          # carries the phantom scale to the fake SynthSeg
        nib.save(out, _arg(argv, "-o"))
    elif name == "mri_synthseg":
        img = nib.load(_arg(argv, "--i"))
        lab = phantom_labels(world_grid(img.shape, img.affine), radii=_radii_from(img))
        nib.save(nib.Nifti1Image(lab, img.affine), _arg(argv, "--o"))
    elif name == "mri_convert":                      # mri_convert -rl SEG -rt cubic -odt float IN OUT
        seg = nib.load(_arg(argv, "-rl"))
        src = nib.load(argv[-2])
        if tuple(seg.shape[:3]) != tuple(src.shape[:3]) or not np.allclose(seg.affine, src.affine):
            raise SystemExit("fake mri_convert: grids differ (the fake SynthSeg writes on the input grid)")
        nib.save(nib.Nifti1Image(np.asarray(src.dataobj, np.float32), seg.affine), argv[-1])
    elif name == "mri_mask":                         # mri_mask IN MASK OUT
        a, m = nib.load(argv[0]), nib.load(argv[1])
        nib.save(nib.Nifti1Image(np.asarray(a.dataobj, np.float32) * (np.asarray(m.dataobj) != 0), a.affine), argv[2])
    elif name == "mri_synthmorph":                   # mri_synthmorph register -m MODEL -j 1 -t LTA MOV FIX
        assert argv[0] == "register"
        model, out, mov, fix = _arg(argv, "-m"), _arg(argv, "-t"), argv[-2], argv[-1]
        write_lta(Path(out), fake_transform(model, mov), mov, fix, kind="ras")
    elif name == "mcflirt":                          # mcflirt -in B -out O -meanvol -mats
        b, out = nib.load(_arg(argv, "-in")), _arg(argv, "-out")
        data = np.asarray(b.dataobj, np.float32)
        nib.save(nib.Nifti1Image(data.mean(axis=3).astype(np.float32), b.affine), f"{out}_mean_reg.nii.gz")
        d = Path(f"{out}.mat")
        d.mkdir(exist_ok=True)
        # EXT2 rehearsal only: EXT2_FAKE_PERTURB=<text> shifts the motion matrices of inputs whose path contains <text>
        # (a stand-in for a non-deterministic difference, to exercise the K1 (b) noise-floor path)
        pert = os.environ.get("EXT2_FAKE_PERTURB", "")
        shift = 0.05 if pert and pert in _arg(argv, "-in") else 0.0
        for t in range(data.shape[3]):
            m = np.eye(4)
            m[:3, 3] = [0.02 * np.sin(t / 5.0) + shift, -0.015 * t / max(1, data.shape[3]), 0.01 * np.cos(t / 7.0)]
            (d / f"MAT_{t:04d}").write_text("\n".join("  ".join(f"{x:.6f}" for x in row) for row in m) + "\n")
    else:
        raise SystemExit(f"no fake for {name}")
    return 0


def _radii_from(img) -> tuple:
    """The phantom size the synthetic T1 was drawn with (stored as a header description; default 1.0)."""
    desc = bytes(img.header.get("descrip", b"")).decode(errors="ignore").replace("\x00", " ") if hasattr(img, "header") else ""
    scale = float(desc.split("scale=")[1].split()[0]) if "scale=" in desc else 1.0
    return tuple(r * scale for r in (60.0, 75.0, 55.0))


def install_fake_bin(bin_dir: Path, python: str = sys.executable) -> Path:
    """A directory with one executable per faked tool, plus lta_convert linked to the real container wrapper."""
    bin_dir.mkdir(parents=True, exist_ok=True)
    me = Path(__file__).resolve()
    for t in FAKE_TOOLS:
        p = bin_dir / t
        p.write_text(f'#!/bin/bash\nexec "{python}" -I "{me}" {t} "$@"\n')
        p.chmod(0o755)
    link = bin_dir / "lta_convert"
    if not link.exists():
        link.symlink_to(TOOLS_BIN / "lta_convert")
    return bin_dir


def fake_env(bin_dir: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k != "AWS_PROFILE"}
    env.update({"PATH": f"{bin_dir}:/usr/local/bin:/usr/bin:/bin",
                "TEMPLATEFLOW_HOME": "/data1/test/readyneuro/tools/ext1/templateflow",
                "FS_LICENSE": "/data1/test/readyneuro/tools/ext1/freesurfer_license.txt", "CUDA_VISIBLE_DEVICES": "",
                "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1",
                "ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS": "1"})
    return env


if __name__ == "__main__":
    raise SystemExit(tool(sys.argv[1], sys.argv[2:]))
