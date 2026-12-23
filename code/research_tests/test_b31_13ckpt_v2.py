"""v2 (amendment v1) synthetic / metadata-only tests for the 13-checkpoint analysis (no real embeddings, no model).

    OMP_NUM_THREADS=8 /data1/test/venvs/b31-probe/bin/python -m pytest research_tests/test_b31_13ckpt_v2.py -q
"""

import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
ART = REPO / "artifacts"
pytest.importorskip("sklearn")
pytest.importorskip("scipy")
import b31_decodability_13ckpt_v2 as d13  # noqa: E402
import b31_probe_lib as lib  # noqa: E402
import b31_baseline_lib as bl  # noqa: E402

SCALES = {"s747a": 747, "s747b": 747, "s1520a": 1520, "s1520b": 1520, "s2984a": 2984, "s2984b": 2984,
          "s5919a": 5919, "s5919b": 5919, "s11837a": 11837, "s11837b": 11837, "s22373a": 22373, "s22373b": 22373, "s22373c": 22373}


# ------------------------------------------------------------------ amendment 1.3: only the "not resolved" guard
NR = "checkpoint differences not resolved at this sample size"


def test_no_positive_label_when_D_large_and_above_seed_range():
    ba = {k: 0.80 for k in SCALES}
    ba.update({"s22373a": 0.95, "s22373b": 0.95, "s22373c": 0.95})
    out = d13.summarize_scales(ba, SCALES)
    assert abs(out["D"] - 0.15) < 1e-12 and out["r"] == 0.0
    assert out["label"] is None and "material" not in json.dumps(out)


def test_not_resolved_when_seed_range_reaches_D():
    ba = {k: 0.80 for k in SCALES}
    ba.update({"s22373a": 0.95, "s22373b": 0.95, "s22373c": 0.95, "s747a": 0.60, "s747b": 1.00})
    out = d13.summarize_scales(ba, SCALES)
    assert out["r"] >= out["D"] and out["label"] == NR


def test_not_resolved_when_D_below_threshold_and_boundary():
    ba = {k: 0.90 for k in SCALES}
    ba.update({"s747a": 0.81, "s747b": 0.81})
    assert d13.summarize_scales(ba, SCALES)["label"] == NR
    ba.update({"s747a": 0.90 - 10 / 105, "s747b": 0.90 - 10 / 105})       # D exactly 10/105 and r = 0 -> no label
    assert d13.summarize_scales(ba, SCALES)["label"] is None


def test_spearman_descriptive_only():
    ba = {k: SCALES[k] / 1e5 for k in SCALES}
    out = d13.summarize_scales(ba, SCALES)
    assert out["spearman_scale_rank_vs_m_s_descriptive"] == pytest.approx(1.0) and "not used for inference" in out["spearman_note"]


def test_v1_positive_labels_absent_from_v2_files():
    for f in (REPO / "scripts/b31_decodability_13ckpt_v2.py", ART / "b31_decodability_13ckpt_config_v2.yaml"):
        text = f.read_text()
        assert "material variation across public checkpoints" not in text


# ------------------------------------------------------------------ D4 and the A-alone manuscript rule (amendment 1.4, 1.5)
def test_d4_rules():
    assert bl.judge_random_init(0.94, [0.5] * 5) == "materially above random-init baseline"
    assert bl.judge_random_init(0.94, [0.5, 0.5, 0.5, 0.96, 0.97]) == "not materially separated"
    assert bl.judge_simple_stats(0.94, 0.90) == "no material separation at this sample size"
    assert bl.judge_simple_stats(0.94, 0.70) == "simple statistics below pretrained; not interpreted"


def test_manuscript_rule_branches():
    above, no = "materially above random-init baseline", "not materially separated"
    six = {f"c{i}": (above if i < 6 else no) for i in range(13)}
    seven = {f"c{i}": (above if i < 7 else no) for i in range(13)}
    assert d13.manuscript_rule(six)["decision"] == "A-ALONE MANUSCRIPT = NO-GO"
    r = d13.manuscript_rule(seven)
    assert r["decision"] == "MANUSCRIPT CANDIDATE — requires scientific review" and r["automatic_go"] is False
    assert d13.manuscript_rule({"c0": above})["decision"].startswith("not evaluable")


# ------------------------------------------------------------------ pilot: read, never recompute
def test_pilot_results_are_read_not_recomputed(monkeypatch):
    def forbidden(*a, **k):
        raise AssertionError("nested CV must not be called for pilot checkpoints")

    monkeypatch.setattr(lib, "nested_cv", forbidden)
    out = d13.load_pilot_frozen()
    prim = json.loads((ART / "b31_probe_results_primary_v1.json").read_text())
    for c in d13.PILOT:
        assert out[c][d13.PRIMARY] == prim["checkpoints"][c]["pooled"]["balanced_accuracy"]
    assert out["readyneuro-747h/seed42"][d13.PRIMARY] == pytest.approx(99 / 105)
    assert out["readyneuro-22373h/seed42"][d13.PRIMARY] == pytest.approx(94 / 105)


# ------------------------------------------------------------------ folds, labels, seeds identical to the pilot
def test_cohort_folds_and_labels_match_pilot():
    keys, labels, outer = d13.cohort()
    pilot_order = [tuple(r[1:3]) for r in csv.reader(open("/data1/test/readyneuro/embeddings/b31_primary_v1/readyneuro-747h/seed42/subject_level/subject_order.csv"))][1:]
    assert keys == pilot_order and len(keys) == 105 and len(set(labels)) == 21
    assert outer == lib.outer_folds(keys)
    oof = [r for r in csv.DictReader(open(ART / "b31_probe_oof_predictions_v1.csv")) if r["representation"] == "mean1024_K18"]
    assert all(int(r["outer_fold"]) == outer[(r["study"], r["subject"])] and r["true_study"] == r["study"] for r in oof)


def test_permutation_sequence_deterministic_and_pilot_identical():
    keys, labels, outer = d13.cohort()
    a = d13.pilot_permutations(keys, labels, outer, n=5)
    b = d13.pilot_permutations(keys, labels, outer, n=5)
    rng = np.random.default_rng(314159)                     # literal copy of the pilot runner's generation
    c = [lib.permute_labels(keys, labels, outer, rng) for _ in range(5)]
    assert a == b == c


def test_kp_disjoint_cohort():
    keys, labels, outer = d13.cohort()
    idx, k2, l2, o2 = d13.kp_disjoint(keys, labels, outer)
    assert len(k2) == 100 and "ds005713" not in set(l2) and len(set(l2)) == 20
    for f in range(5):
        assert sorted(s for (s, _), v in o2.items() if v == f) == sorted(set(l2))


# ------------------------------------------------------------------ probe integration on synthetic data (pilot code path)
def test_probe_code_path_on_synthetic_data():
    import b31_run_probe as rp

    keys, labels, outer = d13.cohort()
    rng = np.random.default_rng(0)
    centers = {s: rng.normal(size=16) * 3 for s in set(labels)}
    X = np.stack([centers[s] + rng.normal(size=16) for s in labels])
    records, chosen, audit = rp.audited_nested_cv(X, keys, labels, outer)
    assert audit["ok"] and len(records) == 105 and set(chosen) == set(range(5))


def test_guards_refuse_without_flags():
    py = sys.executable
    for cmd in (["scripts/b31_extract_13ckpt_v2.py", "--checkpoints", "readyneuro-1520h/seed42"],
                ["scripts/b31_download_13ckpt_weights.py"],
                ["scripts/b31_decodability_13ckpt_v2.py", "summarize"],
                ["scripts/b31_decodability_13ckpt_v2.py", "probe", "--checkpoint", "readyneuro-1520h/seed42"]):
        r = subprocess.run([py, *cmd], cwd=REPO, capture_output=True, text=True)
        assert r.returncode != 0 and "refusing" in (r.stdout + r.stderr)


def test_random_init_paths_v2():
    import b31_verify_13ckpt_outputs_v2 as v

    assert str(d13.RANDOM_ROOT) == str(v.RANDOM_ROOT) == "/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init"
    assert not str(d13.RANDOM_ROOT).startswith(str(d13.EMBED) + "/")


def test_existing_tracked_artifacts_unchanged():
    out = subprocess.run(["git", "-C", str(REPO), "status", "--porcelain", "--untracked-files=no"],
                         capture_output=True, text=True).stdout.strip()
    assert out == "", out
