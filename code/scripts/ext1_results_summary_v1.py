#!/usr/bin/env python
"""ext1 results summary v1 (instruction CC_instruction_ext1_results_recording_v1.md, R2). No analysis is rerun.

Copies the SAVED numbers that R2 lists from artifacts/ext1_results/ext1_results_v1.json and the selection
(artifacts/ext1_results/selection/), with differences computed from those saved numbers only (pretrained - random-init
mean, - D2, - max(Q1), sex: pretrained - D2). Writes artifacts/ext1_results_summary_v1.json (refuses to overwrite) and
prints markdown tables for artifacts/ext1_results_summary_v1.md. Standard library only.
"""

import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RES = REPO / "artifacts" / "ext1_results"
OUT = REPO / "artifacts" / "ext1_results_summary_v1.json"
SEEDS = ("101", "202", "303", "404", "505")
MATERIAL = 0.095238


def main() -> int:
    if OUT.exists():
        sys.exit(f"{OUT} exists")
    r = json.loads((RES / "ext1_results_v1.json").read_text())
    sel = json.loads((RES / "selection" / "selection.json").read_text())
    excl = list(csv.DictReader(open(RES / "selection" / "excluded.csv")))
    lab = json.loads((RES / "label_check_v1.json").read_text())
    ck = list(r["H1"]["per_checkpoint"])
    ba = {k: v["balanced_accuracy"] for k, v in r["H1"]["balanced_accuracy"].items()}
    rnd = {s: ba[f"random_init/seed{s}"] for s in SEEDS}
    rmean = r["H1"]["random_init_mean"]
    q1max = max(ba["Q1_absolute"], ba["Q1_normalized"])
    h1 = {c: {"balanced_accuracy": ba[c], "minus_random_init_mean": ba[c] - rmean,
              "n_seeds_lower_than_pretrained": sum(ba[c] - x > 0 for x in rnd.values()),
              "minus_D2": ba[c] - ba["D2"], "minus_Q1_max": ba[c] - q1max, **r["H1"]["per_checkpoint"][c]} for c in ck}
    s2 = r["H2"]["per_feature_set"]
    d2 = s2["D2"]["balanced_accuracy_pooled"]
    h2 = {c: {"balanced_accuracy_pooled": s2[c]["balanced_accuracy_pooled"], "p_permutation": s2[c]["p_permutation"],
              "minus_D2": s2[c]["balanced_accuracy_pooled"] - d2, "b": r["H2"]["b_per_checkpoint"][c]} for c in ck}
    others = [k for k in s2 if k not in ck]
    h3 = r["H3"]
    out = {
        "source": "artifacts/ext1_results/ext1_results_v1.json (saved by chain v3, code ext1-analysis-code-freeze-v4, "
                  f"created {r['created']})",
        "1_decision": {"H1": r["H1"]["label"], "H2": r["H2"]["label"], "ASYMMETRY": r["ASYMMETRY"],
                       "rule": "artifacts/ext1_prereg_plan_v1.md E (tag ext1-prereg-freeze-v1)",
                       "label_check_from_saved_numbers": lab["all_ok"]},
        "2_cohort": {"n_cohort_eligible": sel["n_cohort"], "n_included": sel["n_included"], "n_excluded": sel["n_excluded"],
                     "n_retained_studies": sel["n_retained"], "retained_studies": sel["retained_studies"],
                     "n_analysed": r["n_subjects"], "subjects_per_study_sex": r["subjects_per_study_sex"],
                     "excluded_by_study_and_reason": {f"{e['study']}: {e['reason']}": sum(1 for x in excl if (x['study'], x['reason']) == (e['study'], e['reason'])) for e in excl},
                     "not_in_cohort_by_preregistration": "ds007544 (preregistration A: possible participant overlap with ds008557, publication date at the boundary)",
                     "ds008942": "33 eligible subjects; all rejected by the builder's coverage rule (fMRI covers < 60% of the anatomical brain; 7T hippocampal slab, 33.6 mm in z): artifacts/ext1_ds008942_preprocess_failure_v1.md"},
        "3_H1": {"per_checkpoint": h1, "random_init": rnd, "random_init_mean": rmean, "D2": ba["D2"],
                 "Q1_absolute": ba["Q1_absolute"], "Q1_normalized": ba["Q1_normalized"], "Q1_max": q1max,
                 "threshold": MATERIAL, "counts_of_13": r["H1"]["counts"]},
        "4_H2": {"D2_balanced_accuracy": d2, "D2_p": s2["D2"]["p_permutation"], "a": r["H2"]["a"],
                 "per_checkpoint": h2, "b_count_of_13": r["H2"]["b_count"], "n_permutations": 1000, "seed": r["H2"]["seed"]},
        "5_H3_and_descriptive": {
            "H3_manufacturer_by_study": h3["manufacturer_by_study"], "H3_targets": h3["targets"],
            "H3_per_feature_set": {k: {"balanced_accuracy": v["balanced_accuracy"], "p_permutation": v["p_permutation"],
                                       "manufacturer_decodable_in_unseen_studies (p <= 0.05)": v["p_permutation"] <= 0.05,
                                       "n_studies": v["n_studies"], "n_subjects": v["n_subjects"]} for k, v in h3["per_feature_set"].items()},
            "pretrained_13_values": {c: ba[c] for c in ck},
            "seed_mean_per_scale_hours": r["H1"]["scale_seed_mean_pretrained"],
            "U2_fewshot_balanced_accuracy": r["descriptive"]["U2_fewshot_balanced_accuracy"],
            "U1_R2_study": {k: {"R2_study": v["R2_study"], "R2_adj": v["R2_adj"], "expected_no_structure": v["expected_no_structure"]}
                            for k, v in r["descriptive"]["U1"].items()},
            "sex_Q1_and_others": {k: {"balanced_accuracy_pooled": s2[k]["balanced_accuracy_pooled"], "p_permutation": s2[k]["p_permutation"]} for k in others}},
    }
    OUT.write_text(json.dumps(out, indent=1))
    f = lambda x: f"{x:.4f}"  # noqa: E731
    print("| checkpoint | BA | − random-init mean | seeds lower (of 5) | (a) | − D2 | (b) | − max(Q1) | (c) |")
    print("|---|---|---|---|---|---|---|---|---|")
    for c, v in h1.items():
        print(f"| {c} | {f(v['balanced_accuracy'])} | {v['minus_random_init_mean']:+.4f} | {v['n_seeds_lower_than_pretrained']} | {'○' if v['a'] else '×'} | "
              f"{v['minus_D2']:+.4f} | {'○' if v['b'] else '×'} | {v['minus_Q1_max']:+.4f} | {'○' if v['c'] else '×'} |")
    print()
    print("| checkpoint | sex BA | p | − D2 | (b) |")
    print("|---|---|---|---|---|")
    for c, v in h2.items():
        print(f"| {c} | {f(v['balanced_accuracy_pooled'])} | {v['p_permutation']:.3f} | {v['minus_D2']:+.4f} | {'○' if v['b'] else '×'} |")
    for k in others:
        print(f"| {k} | {f(s2[k]['balanced_accuracy_pooled'])} | {s2[k]['p_permutation']:.3f} | | |")
    print()
    print("| feature set | H3 BA | p | U1 R2_study | U2 m=1 | m=2 | m=3 | m=4 |")
    print("|---|---|---|---|---|---|---|---|")
    for k, v in h3["per_feature_set"].items():
        u2 = r["descriptive"]["U2_fewshot_balanced_accuracy"][k]
        print(f"| {k} | {f(v['balanced_accuracy'])} | {v['p_permutation']:.3f} | {f(r['descriptive']['U1'][k]['R2_study'])} | "
              + " | ".join(f(u2[m]) for m in ("1", "2", "3", "4")) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
