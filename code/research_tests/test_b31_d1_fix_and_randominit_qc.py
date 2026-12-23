"""Tests for the D1 JSON fix and the random-init QC (synthetic data only; no real embeddings, no GPU).

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_d1_fix_and_randominit_qc.py -q
"""

import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_baseline_d1_v2 as d1  # noqa: E402
import b31_baseline_lib as bl  # noqa: E402
import b31_randominit_qc_v1 as qc  # noqa: E402


def synthetic_meta():
    return {"a": {"RepetitionTime": 2.0, "Manufacturer": "X", "ManufacturersModelName": None, "MagneticFieldStrength": 3},
            "b": {"RepetitionTime": 2.0, "Manufacturer": "X", "ManufacturersModelName": None, "MagneticFieldStrength": 3},
            "c": {"RepetitionTime": 1.0, "Manufacturer": None, "ManufacturersModelName": "Z", "MagneticFieldStrength": 3}}


# ------------------------------------------------------------------ D1
def test_frozen_d1_output_is_not_json_serialisable():
    with pytest.raises(TypeError):
        json.dumps(bl.acquisition_signatures(synthetic_meta()))       # the bug that stopped the post-freeze run


def test_d1_v2_json_roundtrip_and_unchanged_aggregation():
    raw = bl.acquisition_signatures(synthetic_meta())
    fixed = d1.jsonable_d1(raw)
    back = json.loads(json.dumps(fixed))
    assert back == fixed
    for k in ("signatures", "n_unique_signature_studies", "max_studies_sharing_signature", "per_field_unique_count"):
        assert fixed[k] == raw[k]
    assert sorted(fixed["missing_pattern"].values()) == sorted(raw["missing_pattern"].values())
    assert fixed["missing_pattern"]["RepetitionTime=present|Manufacturer=present|ManufacturersModelName=missing|MagneticFieldStrength=present"] == 2
    assert fixed["missing_pattern"]["RepetitionTime=present|Manufacturer=missing|ManufacturersModelName=present|MagneticFieldStrength=present"] == 1


def test_d1_v2_real_metadata_collection_serialises_without_writing():
    out = d1.run_d1()                                                  # metadata only; nothing is written
    assert json.loads(json.dumps(out)) == out and len(out["signatures"]) == 21


# ------------------------------------------------------------------ random-init QC
PRE = {f"ckpt{i}": f"{i:064x}" for i in range(13)}


def meta(h, loaded=False):
    return {"encoder_state_dict_sha256_at_init": h, "weights_loaded": loaded}


def test_qc_records_pass():
    rm = {s: meta(f"{s:064x}") for s in qc.SEEDS}
    assert all(ok for _, ok, _ in qc.check_records(rm, PRE))


def test_qc_records_fail_on_pretrained_hash_duplicate_seed_and_loaded_weights():
    rm = {s: meta(f"{s:064x}") for s in qc.SEEDS}
    rm[101] = meta(PRE["ckpt3"])
    assert not dict((n, ok) for n, ok, _ in qc.check_records(rm, PRE))["1. no seed hash equals any pretrained hash"]
    rm = {s: meta("f" * 64) for s in qc.SEEDS}
    assert not dict((n, ok) for n, ok, _ in qc.check_records(rm, PRE))["2. seed hashes pairwise different"]
    rm = {s: meta(f"{s:064x}", loaded=(s == 505)) for s in qc.SEEDS}
    assert not dict((n, ok) for n, ok, _ in qc.check_records(rm, PRE))["3. weights_loaded is false for every seed"]


def test_qc_embedding_comparison(tmp_path):
    rng = np.random.default_rng(0)
    pil = rng.normal(size=(4, 1024)).astype(np.float32)
    np.savez(tmp_path / "pilot.npz", block_index=np.arange(4), mean1024=pil)
    np.savez(tmp_path / "rand.npz", block_index=np.arange(4), mean1024=rng.normal(size=(4, 1024)).astype(np.float32))
    np.savez(tmp_path / "copy.npz", block_index=np.arange(4), mean1024=pil)
    assert qc.compare_embeddings([(tmp_path / "rand.npz", tmp_path / "pilot.npz")])["ok"]
    bad = qc.compare_embeddings([(tmp_path / "copy.npz", tmp_path / "pilot.npz")])
    assert not bad["ok"] and bad["identical"] == 4


def test_qc_manifest(tmp_path):
    for s in qc.SEEDS:
        d = tmp_path / f"seed{s}" / qc.ARCH / "clips"
        d.mkdir(parents=True)
        (d / "x.npz").write_bytes(b"x")
    rows = qc.annotated_manifest(tmp_path)
    assert qc.check_manifest(rows)[1] and all(r["kind"] == "random-init" for r in rows)
    rows[0]["kind"] = "pretrained"
    assert not qc.check_manifest(rows)[1]


# ------------------------------------------------------------------ frozen files used by D2-D4 / J1-J5 unchanged
FROZEN_FOR_JOBS = ["scripts/b31_baseline_lib.py", "scripts/b31_probe_lib.py", "scripts/b31_run_probe.py",
                   "scripts/b31_run_posthoc_baselines.py", "scripts/b31_decodability_13ckpt_v2.py",
                   "scripts/b31_extract_13ckpt_v2.py", "scripts/b31_verify_13ckpt_outputs_v2.py",
                   "scripts/b31_download_13ckpt_weights.py", "scripts/b31_extract_embeddings.py",
                   "scripts/b31_task_control_audit.py", "scripts/b31_primary_v1_freeze.py",
                   "artifacts/b31_decodability_13ckpt_config_v2.yaml", "artifacts/b31_decodability_posthoc_baseline_config_v2.yaml"]


def test_job_files_identical_to_freeze_tag():
    out = subprocess.run(["git", "-C", str(REPO), "diff", "--name-only", "b31-decodability-13ckpt-freeze-v1", "--", *FROZEN_FOR_JOBS],
                         capture_output=True, text=True)
    assert out.returncode == 0 and out.stdout.strip() == ""
    unstaged = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--", *FROZEN_FOR_JOBS],
                              capture_output=True, text=True).stdout.strip()
    assert unstaged == ""
