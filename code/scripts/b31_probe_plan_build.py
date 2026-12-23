#!/usr/bin/env python
"""Generate the pre-registered outer/inner folds and the machine-readable probe config (once).

Reads only frozen metadata artifacts; never touches checkpoints, raw shards or embeddings.
Refuses to overwrite an existing fold file whose content would differ.

    /data1/test/venvs/b31-probe/bin/python scripts/b31_probe_plan_build.py
"""

from __future__ import annotations

import csv
import hashlib
import io
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b31_probe_lib as lib  # noqa: E402

REPO = lib.REPO
ART = REPO / "artifacts"
OUTER_CSV = ART / "b31_probe_outer_folds_v1.csv"
INNER_CSV = ART / "b31_probe_inner_folds_v1.csv"
CONFIG = ART / "b31_representation_probe_config_v1.yaml"
SNAPSHOT_TAG = "b31-primary-v1-pre-model-freeze"
HF_MANIFEST = Path("/data1/test/readyneuro/sources/hf_model_card/MANIFEST_42a31cfb.tsv")
CHECKPOINTS = ["readyneuro-747h/seed42", "readyneuro-22373h/seed42"]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO), *args], check=True, capture_output=True, text=True).stdout.strip()


def write_once(path: Path, rows: list[dict]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    text = buffer.getvalue()
    if path.exists():
        if path.read_text() != text:
            sys.exit(f"{path} exists with different content; folds are generated once and never regenerated")
        return "unchanged"
    path.write_text(text)
    return "written"


def main() -> int:
    runs = list(csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")))
    primary = [r for r in runs if r["cohort"] == "primary"]
    keys = [(r["study"], r["subject"]) for r in primary]
    outer = lib.outer_folds(keys)
    outer_rows = [{"study": s, "subject": sub, "shard": r["shard"],
                   "fold_hash_input": f"{s}|{sub}|{lib.OUTER_SALT}", "fold_sha256": lib.subject_hash(s, sub),
                   "outer_fold": outer[(s, sub)]}
                  for r in sorted(primary, key=lambda r: (r["study"], outer[(r["study"], r["subject"])]))
                  for s, sub in [(r["study"], r["subject"])]]
    inner_rows = []
    for f in range(lib.N_OUTER):
        inner = lib.inner_folds(outer, f)
        for (s, sub), j in sorted(inner.items(), key=lambda kv: (kv[0][0], kv[1])):
            inner_rows.append({"outer_fold_held_out": f, "study": s, "subject": sub,
                               "outer_fold_of_subject": outer[(s, sub)], "inner_fold": j})
    status = {"outer": write_once(OUTER_CSV, outer_rows), "inner": write_once(INNER_CSV, inner_rows)}

    manifest = {r["folder"]: r for r in csv.DictReader(open(HF_MANIFEST), delimiter="\t")}
    snapshot_commit = git("rev-parse", f"{SNAPSHOT_TAG}^{{commit}}")
    config = {
        "plan_id": "b31-representation-probe-v1",
        "status": "pre-registered before any checkpoint inference, embedding or accuracy on this cohort",
        "b31_framing": "subject-disjoint, study-overlapping holdout (not OOD)",
        "pre_model_snapshot": {"git_tag": SNAPSHOT_TAG, "git_commit": snapshot_commit,
                               "branch": "research/readyneuro-domain-audit", "pushed": False},
        "freeze_hashes_sha256": {
            "cohort_final_runs": sha256(ART / "b31_primary_v1_final_runs.csv"),
            "clips_k18": sha256(ART / "b31_primary_v1_final_clips.csv"),
            "clips_k16": sha256(ART / "b31_primary_v1_final_clips_k16.csv"),
            "freeze_checks": sha256(ART / "b31_primary_v1_freeze_checks.json"),
            "outer_folds": sha256(OUTER_CSV),
            "inner_folds": sha256(INNER_CSV),
            "probe_lib": sha256(REPO / "scripts/b31_probe_lib.py"),
        },
        "cohort": {"name": "b31_primary_v1", "selector": "final_runs.csv cohort == primary",
                   "n_studies": len({s for s, _ in keys}), "subjects_per_study": 5, "n_subjects": len(keys),
                   "sensitivity_only_excluded": sorted({r["study"] for r in runs if r["cohort"] != "primary"}),
                   "label": "study accession"},
        "checkpoints": [{
            "id": c, "hf_repo": "medarc/CortexMAE-ReadyNeuro",
            "hf_revision": "42a31cfb053703cd5d20620699d79d6672ba14a4",
            "file": f"{c}/model.safetensors", "sha256": manifest[c]["sha256"], "training_run": manifest[c]["run"],
            "step": int(manifest[c]["step"]),
        } for c in CHECKPOINTS],
        "forward": {
            "code": "fmrifm.model.build_model + fmrifm.checkpoint.load_weights (strict, encoder only)",
            "input": "ShardReader.decode_sample -> build_sampler(configs/model.yaml).build_layout -> "
                     "standardize_frames(whole selected run) -> PatchGrid.gather -> clip +/-3 -> frames [start, end)",
            "valid_mask": "all True (single subject, no padding); padding tokens would be excluded from every pool",
            "mode": "model.eval(); torch.inference_mode(); torch.autocast(cuda, float16); compute_loss=False",
            "batch_size": 1, "torch_compile": False, "device": "single GPU (CUDA_VISIBLE_DEVICES=1)",
            "blocks_forwarded": "union of K=18 and K=16 block indices per subject, each forwarded independently",
        },
        "clips": {"rule": "frozen in b31_primary_v1_freeze.py (even_blocks)", "block_frames": lib.BLOCK,
                  "K_primary": 18, "K_sensitivity": 16,
                  "block_index_formula": "b_k = (2k(M-1) + (K-1)) // (2(K-1)), M = n_frames // 16"},
        "representations": {
            "primary": {"name": "mean1024", "clip": "mean over all valid [T=4, N] tokens", "dim": 1024, "K": 18,
                        "subject": "arithmetic mean of K clip vectors"},
            "sensitivity": [
                {"name": "mean1024_K16", "clip": "as primary", "dim": 1024, "K": 16},
                {"name": "temporal4096", "clip": "mean over valid N per time token; [4,1024] flattened time-major "
                                                 "(index t*1024+d)", "dim": 4096, "K": 18},
                {"name": "meansd2048", "clip": "[mean, SD] over all valid [T, N] tokens per feature, SD ddof=0",
                 "dim": 2048, "K": 18, "sd_ddof": 0},
            ],
            "pooling_precision": "float64 accumulate, float32 storage",
            "rule": "sensitivity representations are never promoted to primary on the basis of results",
            "patch_count_N": "never an input feature; every vector has fixed dimension regardless of N",
        },
        "folds": {"outer": {"k": 5, "rule": "within study sort sha256('<study>|<subject>|b31-probe-fold-v1') "
                                            "ascending; position = fold", "file": OUTER_CSV.name,
                            "per_fold": "test 21 (1 per study), train 84"},
                  "inner": {"k": 4, "rule": "training subjects keep outer hash order within study; position 0..3 "
                                            "= inner fold (inner fold j = j-th remaining outer fold)",
                            "file": INNER_CSV.name, "per_fold": "validation 21 (1 per study), train 63"},
                  "shared_across": "all checkpoints, representations and sensitivities"},
        "classifier": {
            "family": "L2-regularised multinomial logistic regression",
            "sklearn_version": __import__("sklearn").__version__,
            "estimator": "Pipeline([StandardScaler(with_mean=True, with_std=True), LogisticRegression(C, "
                         "l1_ratio=0.0, solver='lbfgs', max_iter=10000, tol=1e-6, fit_intercept=True, "
                         "class_weight=None, random_state=0)])",
            "multiclass": "lbfgs minimises the multinomial loss for >= 3 classes (sklearn >= 1.8; multi_class "
                          "parameter removed)",
            "scaler": "feature-wise StandardScaler fitted on the training rows of each (outer or inner) fit only",
            "C_grid": [float(c) for c in lib.C_GRID], "C_grid_rule": "numpy.logspace(-4, 4, 10)",
            "selection": "mean over 4 inner folds of balanced accuracy; ties within 1e-12 -> smallest C",
            "refit": "chosen C refitted on all 84 outer-training subjects",
            "convergence": "ConvergenceWarnings are recorded; max_iter is never changed after results",
            "random_state": 0,
        },
        "metrics": {"primary": "balanced_accuracy on the 105 pooled out-of-fold subject predictions",
                    "secondary": ["macro_f1 (zero_division=0)", "accuracy"], "chance_accuracy": lib.CHANCE,
                    "per_fold_reported": True,
                    "oof_record": ["study", "subject", "fold", "true_study", "predicted_study",
                                   "class_probabilities[21]", "chosen_C"]},
        "endpoint_comparison": {
            "checkpoints": CHECKPOINTS,
            "contrast": "Delta_dec = balanced_accuracy(22373h) - balanced_accuracy(747h)",
            "identical": ["subjects", "clips", "folds", "representation", "classifier family and grid"],
            "bootstrap": {"type": "paired, study-stratified subject bootstrap of fixed OOF predictions",
                          "resample": "within each study 5 subjects with replacement; same indices for both checkpoints",
                          "n_boot": 10000, "seed": 271828, "ci": "percentile 2.5/97.5",
                          "also_report": "P(Delta > 0) over replicates"},
            "decision": "pilot: no GO/NO-GO from a p-value alone; report point estimate, CI and per-study table",
            "limitation": "bootstrap fixes the fitted probes (does not resample training variability)",
        },
        "permutation_sanity": {
            "unit": "subject", "scheme": "independent label permutation within each outer fold (keeps 1 subject "
                                         "per class in every outer and inner fold; 5 per class overall)",
            "pipeline": "full nested CV re-run on permuted labels", "n_permutations": 200, "seed": 314159,
            "applies_to": "primary representation, each endpoint checkpoint", "save": "class counts per fold per permutation",
            "expected": "balanced accuracy centred on 1/21",
        },
        "embedding_storage": {
            "root": "/data1/test/readyneuro/embeddings/b31_primary_v1/<checkpoint>/",
            "per_subject_file": "<shard>.npz: block_index[B], mean1024[B,1024], temporal4096[B,4096], "
                                "meansd2048[B,2048] (float32) + <shard>.qc.json (N patches, frames, dtype, NaN/Inf, "
                                "min/max/mean/std, checkpoint sha256, git commit)",
            "full_tokens": "not stored, except QA: clip_index 0 of K=18 for the rank-1 primary subject of "
                           "ds000030, ds000201, ds000221 (saved under qa_tokens/, never used in analysis)",
            "aggregation": "separate step: subject vectors from stored clip vectors and the frozen clip CSVs",
        },
        "compute": {"cpu_threads_max": 8, "env": {"OMP_NUM_THREADS": 8, "OPENBLAS_NUM_THREADS": 8,
                                                  "MKL_NUM_THREADS": 8}},
        "seeds": {"classifier_random_state": 0, "bootstrap": 271828, "permutation": 314159,
                  "fold_salt": lib.OUTER_SALT},
        "software": {"probe_env": "/data1/test/venvs/b31-probe (numpy, scikit-learn, pyyaml, pytest)",
                     "numpy": __import__("numpy").__version__, "python": sys.version.split()[0]},
    }
    text = "# Machine-readable pre-registration. Do not edit after model outputs exist.\n" + \
           yaml.safe_dump(config, sort_keys=False, allow_unicode=True, width=110)
    if CONFIG.exists() and CONFIG.read_text() != text:
        sys.exit(f"{CONFIG} exists with different content; refusing to overwrite")
    CONFIG.write_text(text)
    print(status, CONFIG.name, sha256(CONFIG))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
