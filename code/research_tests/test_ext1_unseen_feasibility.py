"""Synthetic tests for the ext1 metadata audit (pure functions only; no network, no files written).

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_ext1_unseen_feasibility.py -q
"""

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import ext1_unseen_feasibility_v1 as e  # noqa: E402


def test_rest_plain_rule_matches_b31():
    for ok in ("rest", "Rest", "resting", "restingstate", "boldrest", "rest1", "restAP", "restpa"):
        assert e.is_rest_plain(ok)
    for no in ("resteyesopen", "restpre", "movie", "", "restingstateeyesclosed"):
        assert not e.is_rest_plain(no)
    assert e.task_label("ds1/sub-1/func/sub-1_task-rest_run-1_bold.nii.gz") == "rest"


def test_subject_files_and_bids_filter():
    keys = [("ds1/sub-1/anat/sub-1_T1w.nii.gz", 10), ("ds1/sub-1/func/sub-1_task-rest_bold.nii.gz", 100),
            ("ds1/sub-1/func/sub-1_task-nback_bold.nii.gz", 50), ("ds1/sub-2/ses-1/func/sub-2_ses-1_task-rest_bold.nii", 7),
            ("ds1/sub-3/anat/sub-3_mod-T1w_defacemask.nii.gz", 1), ("ds1/derivatives/sub-1/anat/sub-1_T1w.nii.gz", 9),
            ("ds1/sub-1/func/sub-1_task-rest_bold.json", 1)]
    f = e.subject_files(keys)
    assert f["sub-1"]["t1"] and f["sub-1"]["rest"] and len(f["sub-1"]["bold"]) == 2 and f["sub-1"]["bytes_t1_rest"] == 110
    assert f["sub-2"]["rest"] and not f["sub-2"]["t1"]
    assert not f["sub-3"]["t1"]                                         # deface mask is not a T1w


def test_sex_species_fmri_new():
    assert e.norm_sex("Female", None) == "F" and e.norm_sex("m", None) == "M" and e.norm_sex("1", None) is None
    assert e.norm_sex("1", {"1": "male"}) == "M" and e.norm_sex("n/a", None) is None
    assert e.is_human(None) and e.is_human("Homo sapiens") and not e.is_human("Phantom Human") and not e.is_human("Mouse")
    assert e.is_fmri_catalog({"secondaryModalities": ["MRI_Functional"]})
    assert e.is_fmri_catalog({"modalities": ["mri"], "tasks": ["rest"]}) and not e.is_fmri_catalog({"modalities": ["eeg"], "tasks": ["x"]})
    assert e.is_new("ds008163", None) and not e.is_new("ds008162", None)
    assert e.is_new("ds005000", "2026-07-17T00:00:00Z") and not e.is_new("ds005000", "2026-07-16T23:00:00Z")


def test_tiers_and_decision():
    assert e.tiers(10, 10) == {"A_plus": True, "A": True} and e.tiers(9, 30) == {"A_plus": False, "A": True}
    assert e.tiers(4, 5) == {"A_plus": False, "A": False}
    z = {"A_plus": 0, "A": 0}
    assert e.decide({"A_plus": 12, "A": 12}, z) == "EXT1 FEASIBILITY = GO (A+)"
    assert e.decide({"A_plus": 11, "A": 8}, z) == "EXT1 FEASIBILITY = GO (A)"
    assert e.decide({"A_plus": 3, "A": 7}, {"A_plus": 5, "A": 8}).startswith("EXT1 FEASIBILITY = CONDITIONAL")
    assert e.decide({"A_plus": 3, "A": 7}, {"A_plus": 5, "A": 7}) == "EXT1 FEASIBILITY = NO-GO"


def test_pilot_embedding_verdicts():
    import ext1_pipeline_pilot_v1 as p
    ok = {"bitwise": False, "nearest_is_self": True, "self_cos_gt_same_study_max": True}
    assert p.embedding_verdict([{**ok, "bitwise": True}] * 10) == "EMBEDDING: BITWISE"
    assert p.embedding_verdict([ok] * 9 + [{**ok, "bitwise": True}]) == "EMBEDDING: FUNCTIONALLY EQUIVALENT"
    assert p.embedding_verdict([ok] * 9 + [{**ok, "nearest_is_self": False}]) == "EMBEDDING: NOT EQUIVALENT"
    assert p.embedding_verdict([ok] * 9 + [{**ok, "self_cos_gt_same_study_max": False}]) == "EMBEDDING: NOT EQUIVALENT"
    assert p.overall("EMBEDDING: BITWISE") == "EXT1 PIPELINE = PASS (bitwise)"
    assert p.overall("EMBEDDING: FUNCTIONALLY EQUIVALENT") == "EXT1 PIPELINE = PASS (functional)"
    assert p.overall("EMBEDDING: NOT EQUIVALENT") == "EXT1 PIPELINE = FAIL"
