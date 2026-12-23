"""Synthetic tests for Q5 (plan v2). Reads only frozen CSVs; writes only to tmp_path.

    /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_posthoc_q5.py -q
"""

import csv
import shutil
import sys
import warnings
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_posthoc_q5_v1 as q5  # noqa: E402

FZ = q5._load("b31_freeze_t", REPO / "scripts/b31_primary_v1_freeze.py")


def test_plan_from_matches_frozen_plan(tmp_path):
    import b31_extract_embeddings as ex

    art = REPO / "artifacts"
    shutil.copy(art / "b31_primary_v1_final_runs.csv", tmp_path / "final_runs.csv")
    shutil.copy(art / "b31_primary_v1_final_clips.csv", tmp_path / "final_clips_k18.csv")
    shutil.copy(art / "b31_primary_v1_final_clips_k16.csv", tmp_path / "final_clips_k16.csv")
    assert q5.plan_from(tmp_path, "primary") == ex.frozen_plan()


def test_new_qa_clips_rule():
    runs = [{"study": s, "subject": f"sub-{i}", "shard": f"{s}__{i}", "rank_within_study": str(r)}
            for s, i, r in (("ds2", 1, 9), ("ds2", 2, 7), ("ds1", 3, 12), ("ds3", 4, 6), ("ds4", 5, 6))]
    k18 = {r["shard"]: [{"clip_index": "0", "block_index": str(10 + int(r["rank_within_study"]))}] for r in runs}
    assert q5.new_qa_clips(runs, k18) == [("ds1__3", 22), ("ds2__2", 17), ("ds3__4", 16)]


def _qc_runs(frames_rest=303, valid="yes"):
    qc = {"valid": valid, "invalid_reason": "" if valid == "yes" else "no stored plain-rest run",
          "cortical_patches": 700, "n_cortical_voxels": 70000}
    base = {"session": "", "bids_run": "", "tr_acq_manifest": 2.0, "json_tr": 1.0, "source_uri": "s3://x"}
    runs = [{**base, "run_key": "s__a__func_rest_2", "bids_filename": "b.nii.gz", "bids_task_label": "rest",
             "rest_class": "rest_plain", "stored_frames": frames_rest},
            {**base, "run_key": "s__a__func_rest_1", "bids_filename": "a.nii.gz", "bids_task_label": "rest",
             "rest_class": "rest_plain", "stored_frames": frames_rest, "session": "ses-2"},
            {**base, "run_key": "s__a__func_bart_0", "bids_filename": "c.nii.gz", "bids_task_label": "bart",
             "rest_class": "not_rest", "stored_frames": 999}]
    return qc, runs


def test_select_rows_applies_frozen_rules():
    subj = {"study": "dsX", "subject": "sub-a", "shard": "dsX__a", "ranking_sha256": "h", "rank_within_study": "6"}
    qc, runs = _qc_runs()
    row, c18, c16, reason = q5.select_rows(subj, qc, runs, "q5_new", FZ)
    assert reason == "" and row["run_key"] == "s__a__func_rest_2"           # no session < ses-2 (run rule v2)
    assert row["candidate_blocks_M"] == 18 and row["frames"] == 303
    assert [c["block_index"] for c in c18] == FZ.even_blocks(18, 18)
    assert [c["block_index"] for c in c16] == FZ.even_blocks(18, 16)
    assert all(c["end_frame"] - c["start_frame"] == 16 for c in c18 + c16)
    qc2, runs2 = _qc_runs(frames_rest=16 * 17 + 5)
    assert q5.select_rows(subj, qc2, runs2, "q5_new", FZ)[3] == "K=18 not feasible (M=17)"
    qc3, runs3 = _qc_runs(valid="no")
    assert q5.select_rows(subj, qc3, runs3, "q5_new", FZ)[0] is None


def test_balanced_accuracy_over_14_present_studies():
    from sklearn.metrics import balanced_accuracy_score

    rng = np.random.default_rng(0)
    studies = [f"ds{i:02d}" for i in range(21)]
    present = studies[:14]
    y = [present[i % 14] for i in range(96)]
    pred = [y[i] if rng.random() < 0.8 else studies[rng.integers(21)] for i in range(96)]
    manual = np.mean([np.mean([p == s for t, p in zip(y, pred) if t == s]) for s in present])
    assert q5.ba_present_studies(y, pred) == pytest.approx(manual)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        assert q5.ba_present_studies(y, pred) == pytest.approx(balanced_accuracy_score(y, pred))
    assert q5.ba_present_studies(["a", "a", "b"], ["a", "c", "c"]) == pytest.approx(0.25)


def test_reading_branches():
    ok_sign = {"n_nonzero": 8, "n_negative": 8, "n_positive": 0, "p_two_sided": 0.0078}
    assert q5.q5_reading(0.01, "lower with larger scale", ok_sign) == q5.REPLICATED
    assert q5.q5_reading(0.06, "lower with larger scale", ok_sign) == "not replicated"
    assert q5.q5_reading(0.01, "higher with larger scale", ok_sign) == "not replicated"
    bad_sign = {"n_nonzero": 10, "n_negative": 7, "n_positive": 3, "p_two_sided": 0.34}
    assert q5.q5_reading(0.01, "lower with larger scale", bad_sign) == "not replicated"
    pos_sign = {"n_nonzero": 8, "n_negative": 0, "n_positive": 8, "p_two_sided": 0.0078}
    assert q5.q5_reading(0.01, "lower with larger scale", pos_sign) == "not replicated"
    few = {"n_nonzero": 5, "n_negative": 5, "n_positive": 0, "p_two_sided": 0.0625}
    assert q5.q5_reading(0.001, "lower with larger scale", few) == "not replicated (too few informative subjects)"
    six = {"n_nonzero": 6, "n_negative": 6, "n_positive": 0, "p_two_sided": 2 / 64}
    assert q5.q5_reading(0.001, "lower with larger scale", six) == q5.REPLICATED


def test_new_subjects_do_not_overlap_primary():
    prim = [(r["study"], r["subject"]) for r in csv.DictReader(open(REPO / "artifacts/b31_primary_v1_final_runs.csv"))
            if r["cohort"] == "primary"]
    new = [(r["study"], r["subject"]) for r in csv.DictReader(open(q5.NEW_LIST))]
    q5.assert_disjoint(prim, new)
    assert len(new) == 96 and len({s for s, _ in new}) == 14
    with pytest.raises(ValueError):
        q5.assert_disjoint(prim, new + [prim[0]])


def test_select_c_outer_uses_frozen_folds_and_tie_rule():
    import b31_probe_lib as lib
    from sklearn.metrics import balanced_accuracy_score

    rng = np.random.default_rng(1)
    y = np.array([f"s{i % 3}" for i in range(30)])
    X = rng.normal(size=(30, 4)) + np.array([{"s0": 0, "s1": 3, "s2": 6}[v] for v in y])[:, None]
    fold = np.arange(30) % 5
    grid = (0.01, 1.0)
    c, scores = q5.select_c_outer(X, y, fold, c_grid=grid)
    manual = {cc: np.mean([balanced_accuracy_score(y[fold == f], lib.make_pipeline(cc).fit(X[fold != f], y[fold != f])
                                                   .predict(X[fold == f])) for f in range(5)]) for cc in grid}
    assert scores == pytest.approx(manual) and c == lib.select_c(manual)


def test_output_roots_and_guards(tmp_path):
    for root in (q5.PILOT_EQUIV_ROOT, q5.NEW_ROOT):
        q5.assert_safe_root(root)
    for bad in q5.FORBIDDEN_ROOTS:
        with pytest.raises(SystemExit):
            q5.assert_safe_root(bad / "readyneuro-747h/seed42")
    with pytest.raises(SystemExit):
        q5.main(["extract", "--cohort", "new"])                  # no guard flag: refuses before anything
    with pytest.raises(SystemExit):
        q5.main(["select"])
