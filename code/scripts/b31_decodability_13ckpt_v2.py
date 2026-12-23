#!/usr/bin/env python
"""v2 (amendment v1): 13-checkpoint decodability analysis, post-hoc baselines and known-person-disjoint sensitivity.

Changes from v1 (amendment 1.3-1.6): positive labels for checkpoint differences removed; only the
"checkpoint differences not resolved at this sample size" guard remains; D4 applied to each of the 13 checkpoints;
A-alone manuscript rule (>= 7 of 13 materially above random-init -> candidate for scientific review, else NO-GO);
random-init features read from /data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/.

Spec: artifacts/b31_decodability_13ckpt_config_v2.yaml (A1) and artifacts/b31_decodability_posthoc_baseline_config_v2.yaml.
All probe fitting goes through the pilot's code (scripts/b31_run_probe.py: audited_nested_cv / summarise /
_perm_worker, which call scripts/b31_probe_lib.py). Pilot checkpoints are read from the frozen result files only.

Real-data subcommands refuse to run unless the freeze tag exists (b31-decodability-13ckpt-freeze-v1 for probe /
summarize / kp-disjoint; b31-posthoc-baseline-freeze-v1 for baseline-*). Long ones also need the user flag.

  probe --checkpoint ID          primary + 3 sensitivities + 200 permutations for one ADDED checkpoint (~13 min, 8 CPU)
  summarize                      m_s, r_s, r, D, labels, Spearman (descriptive) for all 13 (seconds)
  kp-disjoint                    20 studies x 5 (ds005713 removed), primary representation, all 13 (minutes)
  baseline-d1 | baseline-d2 | baseline-probe --source {d2,random-init} | baseline-judge
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import json
import subprocess
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
OUT = ART / "b31_13ckpt"
sys.path.insert(0, str(REPO / "scripts"))
import b31_probe_lib as lib  # noqa: E402

EMBED = Path("/data1/test/readyneuro/embeddings/b31_primary_v1")
PILOT = ("readyneuro-747h/seed42", "readyneuro-22373h/seed42")
PRIMARY, SENS = "mean1024_K18", ["mean1024_K16", "temporal4096_K18", "meansd2048_K18"]
MATERIAL = 10 / 105
GUARD = "--i-am-the-user-starting-a-long-job"
TAG_13 = "b31-decodability-13ckpt-freeze-v1"
TAG_BASE = "b31-posthoc-baseline-freeze-v1"
RANDOM_ROOT = Path("/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init")
NOT_RESOLVED = "checkpoint differences not resolved at this sample size"
MANUSCRIPT_MIN_ABOVE_RANDOM = 7


# ----------------------------------------------------------------------------- shared definitions
def plan():
    import yaml

    return yaml.safe_load((ART / "b31_decodability_13ckpt_config_v2.yaml").read_text())


def cohort():
    """keys sorted by (study, subject) == the pilot subject order; labels = study; frozen outer folds."""
    rows = sorted((r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"),
                  key=lambda r: (r["study"], r["subject"]))
    keys = [(r["study"], r["subject"]) for r in rows]
    outer = {(r["study"], r["subject"]): int(r["outer_fold"]) for r in csv.DictReader(open(ART / "b31_probe_outer_folds_v1.csv"))}
    return keys, [s for s, _ in keys], outer


def pilot_permutations(keys, labels, outer, n=200, seed=314159):
    """The exact pilot permutation sequence (b31_run_probe.py: default_rng(seed); permute_labels n times)."""
    rng = np.random.default_rng(seed)
    return [lib.permute_labels(keys, labels, outer, rng) for _ in range(n)]


def kp_disjoint(keys, labels, outer, drop="ds005713"):
    idx = [i for i, k in enumerate(keys) if k[0] != drop]
    return idx, [keys[i] for i in idx], [labels[i] for i in idx], {k: v for k, v in outer.items() if k[0] != drop}


def load_pilot_frozen() -> dict:
    """Read the frozen pilot results; nothing is recomputed."""
    prim = json.loads((ART / "b31_probe_results_primary_v1.json").read_text())
    sens = json.loads((ART / "b31_probe_sensitivity_results_v1.json").read_text())
    perm = json.loads((ART / "b31_probe_permutation_results_v1.json").read_text())
    out = {}
    for c in PILOT:
        out[c] = {PRIMARY: prim["checkpoints"][c]["pooled"]["balanced_accuracy"],
                  **{r: sens["analyses"][r]["checkpoints"][c]["pooled"]["balanced_accuracy"] for r in SENS},
                  "permutation": {k: perm["checkpoints"][c][k] for k in ("null_mean", "null_p95", "exceedance_count_ge_observed")},
                  "source": "frozen pilot result files (tag b31-probe-results-v1)"}
    return out


def summarize_scales(ba: dict, scale_of: dict) -> dict:
    """Amendment 1.3: D and r are descriptive; the only label is the 'not resolved' guard (no positive label)."""
    by = {}
    for c, v in ba.items():
        by.setdefault(scale_of[c], []).append(v)
    scales = sorted(by)
    m = {s: float(np.mean(by[s])) for s in scales}
    r_s = {s: float(max(by[s]) - min(by[s])) for s in scales}
    r = max(r_s.values())
    D = max(m.values()) - min(m.values())
    guard = NOT_RESOLVED if (D < MATERIAL - 1e-12 or D <= r) else None
    from scipy.stats import spearmanr

    rho = spearmanr(list(range(len(scales))), [m[s] for s in scales]).statistic if len(scales) > 2 else None
    return {"m_s": m, "r_s": r_s, "r": r, "D": D, "threshold": MATERIAL, "label": guard,
            "label_note": "no label (numbers only)" if guard is None else "do not emphasise checkpoint differences",
            "spearman_scale_rank_vs_m_s_descriptive": None if rho is None else float(rho),
            "spearman_note": "descriptive only; not used for inference about scale trends", "n_checkpoints": len(ba)}


def manuscript_rule(d4_random_labels: dict, kp_clear_contradiction: bool | None = None) -> dict:
    """Amendment 1.5. d4_random_labels: {checkpoint: D4 random-init label} for the 13 checkpoints."""
    n_above = sum(v == "materially above random-init baseline" for v in d4_random_labels.values())
    if len(d4_random_labels) != 13:
        return {"decision": "not evaluable (need 13 checkpoints)", "n_above": n_above}
    if n_above < MANUSCRIPT_MIN_ABOVE_RANDOM:
        decision = "A-ALONE MANUSCRIPT = NO-GO"
    else:
        decision = "MANUSCRIPT CANDIDATE — requires scientific review"
    return {"decision": decision, "n_above_random_init": n_above, "of": 13, "min_required": MANUSCRIPT_MIN_ABOVE_RANDOM,
            "automatic_go": False, "known_person_disjoint_clear_contradiction": kp_clear_contradiction,
            "note": "never automatic GO; a clear known-person-disjoint contradiction also blocks automatic GO",
            "not_used": ["simple-statistics result", "exposure-result relation", "checkpoint differences"]}


def require_tag(tag: str):
    out = subprocess.run(["git", "-C", str(REPO), "tag", "-l", tag], capture_output=True, text=True).stdout.strip()
    if out != tag:
        sys.exit(f"refusing to run on real data: freeze tag {tag} does not exist (the user must say 'freeze OK' first)")


# ----------------------------------------------------------------------------- real-data subcommands
def cmd_probe(args):
    require_tag(TAG_13)
    if not args.guard:
        sys.exit(f"refusing: ~13 min CPU job per checkpoint; the user starts it with {GUARD}")
    import b31_run_probe as rp
    from threadpoolctl import threadpool_limits

    ckpt = args.checkpoint
    ids = {c["id"] for c in plan()["checkpoints"]}
    if ckpt not in ids or ckpt in PILOT:
        sys.exit("probe is run once per ADDED checkpoint; pilot results are frozen")
    target = OUT / ckpt.replace("/", "__")
    if (target / "result.json").exists():
        sys.exit(f"{target} already has a result; each checkpoint is run once")
    target.mkdir(parents=True, exist_ok=True)
    keys, labels, outer = cohort()
    order = [tuple(r[1:3]) for r in csv.reader(open(EMBED / ckpt / "subject_level/subject_order.csv"))][1:]
    if order != keys:
        sys.exit("subject order differs from the frozen cohort order")
    result = {"checkpoint": ckpt, "representations": {}}
    oof_rows = []
    with threadpool_limits(8):
        for rep in [PRIMARY, *SENS]:
            X = np.load(EMBED / ckpt / "subject_level" / f"{rep}.npy")
            records, chosen, audit = rp.audited_nested_cv(X, keys, labels, outer)
            if not audit["ok"]:
                sys.exit(f"leakage audit failed for {rep}")
            result["representations"][rep] = rp.summarise(records, chosen) | {"leakage_audit": audit}
            oof_rows += [{"checkpoint": ckpt, "representation": rep, "study": r.study, "subject": r.subject,
                          "outer_fold": r.fold, "true_study": r.true, "predicted_study": r.pred, "selected_C": r.chosen_c,
                          **{f"p_{s}": r.proba[s] for s in sorted(set(labels))}} for r in records]
    perms = pilot_permutations(keys, labels, outer)
    X = np.load(EMBED / ckpt / "subject_level" / f"{PRIMARY}.npy")
    with cf.ProcessPoolExecutor(8) as pool:
        dist = list(pool.map(rp._perm_worker, [(X, keys, p, outer) for p in perms], chunksize=5))
    obs = result["representations"][PRIMARY]["pooled"]["balanced_accuracy"]
    result["permutation"] = {"n": len(perms), "seed": 314159, "distribution": dist, "null_mean": float(np.mean(dist)),
                             "null_p95": float(np.percentile(dist, 95)), "exceedance_count_ge_observed": int(sum(d >= obs for d in dist))}
    with open(target / "oof_predictions.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(oof_rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(oof_rows)
    (target / "result.json").write_text(json.dumps(result, indent=1, default=str))


def collect_ba(rep: str) -> dict:
    ba = {c: v[rep] for c, v in load_pilot_frozen().items()}
    for c in plan()["checkpoints"]:
        if c["id"] in PILOT:
            continue
        f = OUT / c["id"].replace("/", "__") / "result.json"
        if f.exists():
            ba[c["id"]] = json.loads(f.read_text())["representations"][rep]["pooled"]["balanced_accuracy"]
    return ba


def cmd_summarize(args):
    require_tag(TAG_13)
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = plan()
    scale_of = {c["id"]: c["scale_hours"] for c in cfg["checkpoints"]}
    out = {"wording": "comparison among public checkpoints (no scale claim)"}
    for rep in [PRIMARY, *SENS]:
        ba = collect_ba(rep)
        out[rep] = {"balanced_accuracy": ba, **(summarize_scales(ba, scale_of) if len(ba) == 13 else
                                                {"incomplete": f"{len(ba)} of 13 checkpoints available"})}
    out["exposure_table"] = "artifacts/b31_study_exposure_by_checkpoint_v1.csv (shown alongside; not modelled)"
    (OUT / "summary_v1.json").write_text(json.dumps(out, indent=1))


def cmd_kp_disjoint(args):
    require_tag(TAG_13)
    OUT.mkdir(parents=True, exist_ok=True)
    import b31_run_probe as rp

    keys, labels, outer = cohort()
    idx, k2, l2, o2 = kp_disjoint(keys, labels, outer)
    res = {}
    for c in plan()["checkpoints"]:
        f = EMBED / c["id"] / "subject_level" / f"{PRIMARY}.npy"
        if not f.exists():
            continue
        X = np.load(f)[idx]
        records, chosen = lib.nested_cv(X, k2, l2, o2)
        res[c["id"]] = lib.metrics([r.true for r in records], [r.pred for r in records])
    (OUT / "known_person_disjoint_v1.json").write_text(json.dumps({"cohort": "20 studies x 5", "chance": 1 / 20, "results": res}, indent=1))


def cmd_baseline(args):
    require_tag(TAG_BASE)
    OUT.mkdir(parents=True, exist_ok=True)
    runner = [sys.executable, str(REPO / "scripts/b31_run_posthoc_baselines.py")]
    if args.cmd == "baseline-d1":
        subprocess.run(runner + ["d1", GUARD], check=True)
    elif args.cmd == "baseline-d2":
        if not args.guard:
            sys.exit(f"refusing: ~1 h CPU job; the user starts it with {GUARD}")
        subprocess.run(runner + ["d2", GUARD], check=True)
    elif args.cmd == "baseline-probe":
        import b31_baseline_lib as bl

        keys, labels, outer = cohort()
        out = {}
        for s in bl.RANDOM_INIT_SEEDS:
            f = RANDOM_ROOT / f"seed{s}" / "readyneuro-747h/seed42" / "subject_level" / f"{PRIMARY}.npy"
            records, chosen = lib.nested_cv(np.load(f), keys, labels, outer)
            out[s] = lib.metrics([r.true for r in records], [r.pred for r in records])
        (OUT / "baseline_random_init_v1.json").write_text(json.dumps(out, indent=1))
    elif args.cmd == "baseline-judge":
        import b31_baseline_lib as bl

        ba = collect_ba(PRIMARY)                       # pilot two from frozen files, others from their result.json
        ri = json.loads((OUT / "baseline_random_init_v1.json").read_text())
        d2 = json.loads((ART / "b31_baseline_d2_v1.json").read_text())["metrics"]["balanced_accuracy"]
        random_bas = [ri[str(s)]["balanced_accuracy"] for s in bl.RANDOM_INIT_SEEDS]
        per = {c: {"pretrained_ba": v, "random_init": bl.judge_random_init(v, random_bas),
                   "simple_stats": bl.judge_simple_stats(v, d2)} for c, v in sorted(ba.items())}
        out = {"d4_per_checkpoint": per, "random_init_bas": random_bas, "simple_stats_ba": d2,
               "scope": "baseline comparisons only; never used for checkpoint differences",
               "manuscript_rule": manuscript_rule({c: p["random_init"] for c, p in per.items()})}
        (OUT / "baseline_judgement_v1.json").write_text(json.dumps(out, indent=1))


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("cmd", choices=["probe", "summarize", "kp-disjoint", "baseline-d1", "baseline-d2", "baseline-probe",
                                   "baseline-judge"])
    p.add_argument("--checkpoint")
    p.add_argument(GUARD, dest="guard", action="store_true")
    a = p.parse_args(argv)
    if a.cmd == "probe":
        cmd_probe(a)
    elif a.cmd == "summarize":
        cmd_summarize(a)
    elif a.cmd == "kp-disjoint":
        cmd_kp_disjoint(a)
    else:
        cmd_baseline(a)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
