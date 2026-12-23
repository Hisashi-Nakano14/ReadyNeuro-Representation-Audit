"""Synthetic inputs for scripts/ext2_analysis_v1.analyze (tests H5 and rehearsal H7). Every label here is synthetic.

world(root, ...) writes, under root, files with the same names and layout that the chain gives the analysis:
cohort ids, a synthetic label csv (ext1 columns), the R (ext1-like) and A selections, embeddings (npz, mean1024 rows per
block), features (D2, Q1, GEO, DENSE n = 6/12/24, SCALE), the build-check / select records and an ext1-like result record
whose BAs are computed with the frozen u5_run on the synthetic R arrays (so the 3.10 check matches unless perturbed).
Returns the analysis config dict. No real file is read except the plan and the amendment (text).
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

CKPTS = ["readyneuro-747h/seed42", "readyneuro-22373h/seed42", "readyneuro-11837h/seed42"]
SEEDS = [101, 202]
HCP = ["hcpya-native/seed42", "hcpya-mni/seed42"]
ARCH = "readyneuro-747h/seed42"
RUN_COLUMNS = ["study", "subject", "shard", "cohort", "ranking_sha256", "rank_within_study", "run_key", "session",
               "bids_run", "bids_filename", "source_uri", "task_label", "rest_class", "original_tr_s", "resampled_tr_s",
               "frames", "candidate_blocks_M", "k18_ok", "k16_ok", "cortical_patches", "n_cortical_voxels"]


def keys_of(n_studies, n_f, n_m):
    out = []
    for s in range(n_studies):
        for i in range(n_f + n_m):
            out.append((f"dsS{s:02d}", f"sub-{s:02d}{i:03d}", "F" if i < n_f else "M"))
    return out


def write_selection(d: Path, subs, blocks_of=None, frames_of=None):
    import b31_posthoc_q5_v1 as q5
    d.mkdir(parents=True, exist_ok=True)
    runs, c18, c16 = [], [], []
    for st, sub, _ in subs:
        sh = f"{st}__{sub.removeprefix('sub-')}"
        fr = (frames_of or {}).get(sh, 300)
        m = fr // 16
        runs.append({"study": st, "subject": sub, "shard": sh, "cohort": "ext1", "run_key": f"{sh}__func_rest_0",
                     "frames": fr, "candidate_blocks_M": m, "k18_ok": "yes", "k16_ok": "yes"})
        b18 = (blocks_of or {}).get(sh) or [(2 * i * (m - 1) + 17) // 34 for i in range(18)]
        b16 = [(2 * i * (m - 1) + 15) // 30 for i in range(16)]
        for name, bl, k in ((c18, b18, 18), (c16, b16, 16)):
            for i, b in enumerate(bl):
                name.append({"study": st, "subject": sub, "shard": sh, "cohort": "ext1", "run_key": f"{sh}__func_rest_0",
                             "K": k, "clip_index": i, "block_index": b, "candidate_blocks_M": m})
    q5.write_csv(d / "final_runs.csv", runs, q5.RUN_COLUMNS)
    q5.write_csv(d / "final_clips_k18.csv", c18, q5.CLIP_COLUMNS)
    q5.write_csv(d / "final_clips_k16.csv", c16, q5.CLIP_COLUMNS)


def write_emb(d: Path, subs, X, sel_dir: Path):
    """X: [N, D] subject-level target; each K18 block row = X + small noise with mean exactly X over the 18 blocks."""
    import b31_posthoc_q5_v1 as q5
    _, k18, k16 = q5.plan_from(sel_dir, "ext1")
    (d / "clips").mkdir(parents=True, exist_ok=True)
    for (st, sub, _), x in zip(subs, X):
        sh = f"{st}__{sub.removeprefix('sub-')}"
        b18 = [int(c["block_index"]) for c in k18[sh]]
        blocks = sorted(set(b18) | {int(c["block_index"]) for c in k16[sh]})
        rows = np.tile(x, (len(blocks), 1)).astype(np.float32)
        np.savez(d / "clips" / f"{sh}.npz", block_index=np.asarray(blocks), mean1024=rows)
    (d / "extraction_run.json").write_text("{}")


def write_feat(d: Path, subs, arrays: dict):
    d.mkdir(parents=True, exist_ok=True)
    for k, v in arrays.items():
        np.save(d / f"{k}.npy", v)
    with open(d / "subject_order.csv", "w", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerows([("study", "subject"), *[(s, u) for s, u, _ in subs]])


def world(root: Path, *, n_studies=9, n_f=6, n_m=6, dim=12, seed=0, geo_sig=(1.5, 0.0), emb_sig=(1.5, 1.5), d2_sig=1.0,
          dense_sig=(1.0, 1.0), scale_sig=1.0, E=None, differs=(), dense_missing=(), perturb_record=0.0,
          n_boot=40, processes=2) -> dict:
    """geo_sig / emb_sig / dense_sig: (R, A) sex effect sizes; E: {"E1": [...], ...} ineligible shards."""
    import b31_baseline_lib as bl
    import ext2_analysis_v1 as A

    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    subs = keys_of(n_studies, n_f, n_m)
    N = len(subs)
    y = np.array([1.0 if s == "F" else -1.0 for _, _, s in subs])
    st_eff = {f"dsS{s:02d}": rng.normal(size=64) for s in range(n_studies)}
    stv = np.stack([st_eff[s] for s, _, _ in subs])
    shards = [f"{s}__{u.removeprefix('sub-')}" for s, u, _ in subs]
    (root / "cohort_ids.txt").write_text("".join(f"{k}\n" for k in shards))
    with open(root / "labels.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["study", "subject", "sex", "n_rest_plain", "t1_builder_choice", "eligible"])
        for s, u, x in subs:
            w.writerow([s, u, x, 1, "", "True"])
    # selections: A differs for the listed subjects (other K18 blocks)
    write_selection(root / "sel_R", subs)
    write_selection(root / "sel_A", subs, blocks_of={k: list(range(18)) for k in differs})

    def feat(d, sig, base=None):
        X = rng.normal(size=(N, d)) + 0.5 * stv[:, :d] if base is None else base.copy()
        X[:, 0] += sig * y
        return X
    gcol = A.geo_columns()
    D2R = feat(18, 0.0)
    D2R[:, gcol[0]] += geo_sig[0] * y
    D2R[:, 0] += d2_sig * y
    D2A = D2R + 0.05 * rng.normal(size=D2R.shape)
    D2A[:, gcol[0]] += (geo_sig[1] - geo_sig[0]) * y
    if geo_sig[1] == 0.0:
        D2A[:, gcol] = rng.normal(size=(N, len(gcol))) + 0.5 * stv[:, :len(gcol)]
    assert len(bl.D2_FEATURES) == 18
    Q = {q: (feat(8, 0.3), feat(8, 0.3)) for q in ("Q1_absolute", "Q1_normalized")}
    write_feat(root / "feat_R", subs, {"D2": D2R, "Q1_absolute": Q["Q1_absolute"][0], "Q1_normalized": Q["Q1_normalized"][0]})
    scale = np.column_stack([0.1 * scale_sig * y + 0.05 * rng.normal(size=N), rng.normal(size=(N, 3)) * 0.05])
    dense = {}
    for lv, sig in (("R", dense_sig[0]), ("A", dense_sig[1])):
        dense[lv] = {}
        for n in A.DENSE_N:
            Xd = rng.normal(size=(N, 3 * n ** 3)).astype(np.float32)
            Xd[:, :4] += sig * y[:, None]
            for k in dense_missing:
                Xd[shards.index(k)] = np.nan
            dense[lv][f"dense_n{n}"] = Xd
    write_feat(root / "feat_A", subs, {"D2": D2A, "GEO": D2A[:, gcol], "Q1_absolute": Q["Q1_absolute"][1],
                                       "Q1_normalized": Q["Q1_normalized"][1], "scale": scale, **dense["A"]})
    write_feat(root / "dense_R", subs, dense["R"])
    for d in ("feat_A", "dense_R"):
        (root / d / "dense_missing.json").write_text(json.dumps({"missing": list(dense_missing)}))
    (root / "feat_A" / "features_qc.json").write_text(json.dumps({"patches_out_of_abs_range": [0] * N}))
    # embeddings
    emb_R = {}
    for lv, sig, base in (("R", emb_sig[0], "emb_R"), ("A", emb_sig[1], "emb_A")):
        for c in CKPTS + HCP:
            X = feat(dim, sig)
            if lv == "R":
                emb_R[c] = X
            out = root / ("emb_R_hcpya" if (lv == "R" and c in HCP) else base) / c
            write_emb(out, subs, X, root / f"sel_{lv}")
        for s in SEEDS:
            write_emb(root / f"{base}_random" / f"seed{s}" / ARCH, subs, feat(dim, 0.2), root / f"sel_{lv}")
    # ext1-like record (computed on the synthetic R arrays, as loaded by the analysis)
    st = np.array([s for s, _, _ in subs], dtype=object)
    sx = np.array([x for _, _, x in subs], dtype=object)
    _, k18, _ = A.plan_from(root / "sel_R")
    keys = [(s, u) for s, u, _ in subs]
    rec = {"D2": {"balanced_accuracy_pooled": A.sex_ba(D2R, st, sx) + perturb_record}}
    for c in CKPTS:
        rec[c] = {"balanced_accuracy_pooled": A.sex_ba(A.load_emb(root / "emb_R" / c, keys, k18), st, sx)}
    (root / "ext1_results.json").write_text(json.dumps({"H2": {"per_feature_set": rec}}))
    E = {"E1": [], "E2": [], "E3": [], "E4": [], "E5": [], **(E or {})}
    (root / "build_check.json").write_text(json.dumps({k: E[k] for k in ("E1", "E3", "E4")}))
    (root / "select_eligibility.json").write_text(json.dumps({k: E[k] for k in ("E2", "E5")}))
    (root / "select_compare.json").write_text(json.dumps({"differs": list(differs)}))
    return {"results_dir": str(root / "results"), "plan_file": str(REPO / "artifacts" / "ext2_analysis_plan_v3.md"),
            "amend_file": str(REPO / "artifacts" / "ext2_analysis_plan_v3_amendment1.md"),
            "cohort_ids": str(root / "cohort_ids.txt"), "cohort_sha256": None, "labels_csv": str(root / "labels.csv"),
            "build_check": str(root / "build_check.json"), "select_eligibility": str(root / "select_eligibility.json"),
            "select_compare": str(root / "select_compare.json"), "ext1_sel": str(root / "sel_R"), "A_sel": str(root / "sel_A"),
            "ext1_results": str(root / "ext1_results.json"), "ext1_feat": str(root / "feat_R"), "A_feat": str(root / "feat_A"),
            "R_dense": str(root / "dense_R"), "A_dense": str(root / "feat_A"), "ext1_emb": str(root / "emb_R"),
            "A_emb": str(root / "emb_A"), "ext1_emb_random": str(root / "emb_R_random"),
            "A_emb_random": str(root / "emb_A_random"), "R_emb_hcpya": str(root / "emb_R_hcpya"), "random_arch": ARCH,
            "ckpts": CKPTS, "random_seeds": SEEDS, "hcpya": HCP, "n_boot": n_boot, "processes": processes,
            "code_commit": "synthetic"}


# ============================================================================= synthetic shards (real layout, schema 3)
def brain_masks(shape, radius, shell, size=1.0, center_shift=(0.0, 0.0, 0.0)):
    g = np.stack(np.meshgrid(*[np.arange(n) for n in shape], indexing="ij"), -1).astype(np.float64)
    c = (np.array(shape) - 1) / 2 + np.asarray(center_shift)
    r = np.sqrt(((g - c) ** 2).sum(-1)) / size
    brain = r < radius
    return brain, brain & (r >= radius - shell)


def write_shard(path: Path, key: str, *, shape=(48, 54, 48), frames=(300,), seed=0, size=1.0, center_shift=(0, 0, 0),
                mean_level=100.0, sd_level=5.0, omit=(), task="rest", space="native") -> list[str]:
    """One subject shard: bundle (bold_idx, bold_cortical_gm, bold_affine, json) then per run values / json / mean / std.
    omit: member suffixes to leave out of every run (e.g. ("std",)). Returns the run labels."""
    import io
    import tarfile
    brain, cortical = brain_masks(shape, 20.0, 6.0, size, center_shift)
    idx = np.flatnonzero(brain.ravel()).astype(np.int32)
    cort = cortical.ravel()[idx].astype(np.uint8)
    rng = np.random.default_rng(seed)
    aff = np.diag([2.0, 2.0, 2.0, 1.0]).astype(np.float32)
    aff[:3, 3] = [-(shape[0] - 1), -(shape[1] - 1), -(shape[2] - 1)]
    meta = {"kind": "bundle", "schema_version": 3, "bold_shape": list(shape), "subject": key, "work_key": key,
            "space": space, "split": "train", "accession": key.split("__")[0]}
    members = [(f"{key}.bold_idx.npy", idx), (f"{key}.bold_cortical_gm.npy", cort), (f"{key}.bold_affine.npy", aff),
               (f"{key}.json", meta)]
    labels = []
    for i, T in enumerate(frames):
        lab = f"func_{task}_{i}"
        labels.append(lab)
        run = f"{key}__{lab}"
        vals = rng.integers(-60, 60, size=(len(idx), T), dtype=np.int16).astype(np.int8)
        mu = (mean_level + rng.normal(size=len(idx))).astype(np.float16)
        sd = (sd_level + 0.1 * rng.normal(size=len(idx))).astype(np.float16)
        rj = {"kind": "bold", "scale": 0.05, "tr": 1.0, "n_frames": T, "task": task, "phase": "", "nyquist_tr": 1.0,
              "mean_scale": 1.0, "std_scale": 1.0}
        members += [(f"{run}.values.npy", vals), (f"{run}.json", rj)]
        if "mean" not in omit:
            members.append((f"{run}.mean.npy", mu))
        if "std" not in omit:
            members.append((f"{run}.std.npy", sd))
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
    return labels
