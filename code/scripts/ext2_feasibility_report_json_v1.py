#!/usr/bin/env python3
"""EXT2 feasibility v1, T9-1: assemble artifacts/ext2_feasibility_report_v1.json from the work records in
artifacts/ext2_feasibility/ (no new computation, no label read)."""
import json
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
W = REPO / "artifacts" / "ext2_feasibility"


def load(name):
    p = W / name
    return json.loads(p.read_text()) if p.exists() else None


raw = load("raw_check_v1.json")
hcp = load("hcpya_weights_check_v1.json")
dense = load("dense_baseline_timing_v1.json")
inv = load("catalog_rerun_v1/inventory_summary_v1.json")
h3 = load("ext1_h3_min_p_v1.json")
FREE = 1_131_092_328_448
report = {
    "instruction": "artifacts/CC_instruction_ext2_feasibility_v1.md",
    "criteria": {"file": "artifacts/ext2_feasibility_criteria_v1.md", "commit": "2bfc0411f42344e7afb3e5802e5e47fa1b2a0602",
                 "tag": "ext2-feasibility-criteria-v1", "timestamp": {"tsa": "DigiCert", "time_gmt": "2026-12-08T01:12:57Z",
                                                                      "verification": "OK", "bundle_sha256": "38ab9a9a12fb8ff9bda4d715992631e8200e8fede29267c2fce84544116e9553"}},
    "decision_label": "GO_TO_PILOT",
    "decision_route": "A",
    "conditions": {
        "A": {"C1": "成立", "C2": "成立", "C3": "成立", "C4": "成立"},
        "B": {"C1": "不成立", "C2": None, "C3": "不成立", "C4": None},
        "C": {"C1": "不成立", "C2": "読解だけでは判断できない", "C3": "成立", "C4": "成立"},
    },
    "C1_switch": {"file": "preprocess/openneuro.py", "function": "rigid_register (lines 131-135)", "line": 133,
                  "call_to_change": "line 251 (_anat, T1 -> template)", "call_kept_rigid": "line 315 (_one_run, mean EPI -> T1)",
                  "parameter": "mri_synthmorph register -m rigid -> -m affine", "readyneuro_commit": "23ddb7754cbd902ff382baeac67f09e6c8b9d4e8"},
    "C3_raw": raw and {k: raw[k] for k in ("n_included_subjects", "files_checked", "files_by_role", "bytes_recorded", "bytes_on_disk",
                                           "hash_recomputed", "shards_tar_and_done_present", "shard_bytes_648")} | {
        "n_missing": len(raw["missing"]), "n_size_mismatch": len(raw["size_mismatch"]),
        "builder_scratch_nonempty_subjects": len(raw["builder_scratch_nonempty_subjects"])},
    "C4_capacity": {"data1_free_bytes": FREE, "limit_80pct_bytes": int(FREE * 0.8),
                    "affine_one_level_estimate_bytes": [400_000_000_000, 520_000_000_000]},
    "assumptions_P": {"P1": "前半は正しい（6 自由度の剛体）。後半は誤り（config では切り替えられない。コードの 1 か所）",
                      "P2": "正しい", "P3": "正しい", "P4": "正しい", "P5": "正しい",
                      "P6": None},
    "interpolation_bold_spatial": {"A": 1, "B": 1, "C": 2},
    "hcpya_weights": hcp,
    "dense_baseline_timing": dense,
    "unused_studies": inv,
    "ext1_h3_min_p": h3,
    "costs_ext1_measured": {
        "preprocess": {"wall_hours": 50.2, "processes": 10, "core_hours_648_ok": 562.8, "median_min_per_subject": 45.2,
                       "mean_min_per_subject": 52.1, "max_min_per_subject": 106.0, "failed_33x2_core_hours": 30.3},
        "select_min": 50.1, "extract": {"wall_hours_2gpu": 9.6, "seconds_per_model_648": [3826, 3852], "models": 18,
                                        "seconds_per_subject_per_checkpoint": 5.9},
        "verify_s": 25, "features_min": 49.9, "analyze_s": 196},
    "capacity_bytes": {"data1_free": FREE, "ext1_raw_648": 597_698_100_493, "ext1_shards": 390_901_391_360,
                       "ext1_embeddings": 6_342_291_035, "ext1_embeddings_random_init": 2_439_309_503,
                       "ext1_features": 6_827_338},
    "over_3h_stages": ["preprocess (all configurations)", "extract S1 (9.6 h)", "extract S2 (~19 h)",
                       "extract S3 examples (6 models 3.2 h, 7 models 4.3 h)", "route C transform+rewrite (estimate)"],
    "first_time_paths": "artifacts/ext2_feasibility_report_v1.md section 9 (12 items)",
    "deviations": ["one 'refusing' line appended to /data1/test/readyneuro/ext1/logs/ext1_chain_v3.log by a --help call "
                   "(10:13:58; nothing started; committed copy matches the prefix; line kept, deletion forbidden)",
                   "one subject's age and sex printed to the terminal while checking P4 (not saved, not joined)"],
}
if inv:
    n = inv["candidates_total"]
    report["assumptions_P"]["P6"] = f"候補 {len(inv['candidates'])} study（{n} 人）、区分 {inv['class_appendix_A']}"
(REPO / "artifacts" / "ext2_feasibility_report_v1.json").write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str))
print("written", report["decision_label"], report["assumptions_P"]["P6"])
