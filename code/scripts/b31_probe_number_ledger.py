#!/usr/bin/env python
"""X3: ledger of every number in artifacts/b31_probe_results_summary_v1.md, traced to the committed result files.

No refitting, no new model output. OOF-derived numbers are recomputed from b31_probe_oof_predictions_v1.csv;
bootstrap / permutation numbers are only compared with the stored result files. Each displayed string is also
checked to occur verbatim in the summary, so the ledger cannot silently drift from the text.
"""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
SUMMARY = (ART / "b31_probe_results_summary_v1.md").read_text()
PRIM = json.loads((ART / "b31_probe_results_primary_v1.json").read_text())
SENS = json.loads((ART / "b31_probe_sensitivity_results_v1.json").read_text())
PERM = json.loads((ART / "b31_probe_permutation_results_v1.json").read_text())
LOG = json.loads((ART / "b31_probe_run_log_v1.json").read_text())
OOF = list(csv.DictReader(open(ART / "b31_probe_oof_predictions_v1.csv")))
A, B = "readyneuro-747h/seed42", "readyneuro-22373h/seed42"


def oof_metrics(ckpt, rep, fold=None):
    from sklearn.metrics import accuracy_score, balanced_accuracy_score, f1_score

    rows = [r for r in OOF if r["checkpoint"] == ckpt and r["representation"] == rep
            and (fold is None or int(r["outer_fold"]) == fold)]
    t, p = [r["true_study"] for r in rows], [r["predicted_study"] for r in rows]
    return {"ba": balanced_accuracy_score(t, p), "f1": f1_score(t, p, average="macro", zero_division=0),
            "acc": accuracy_score(t, p), "correct": sum(a == b for a, b in zip(t, p)), "n": len(rows)}


def oof_c(ckpt, rep, fold):
    return {float(r["selected_C"]) for r in OOF if r["checkpoint"] == ckpt and r["representation"] == rep
            and int(r["outer_fold"]) == fold}


def tol(text):
    text = text.replace("−", "-").replace("+", "")
    if "e" in text.lower():
        mant, exp = text.lower().split("e")
        dec = len(mant.split(".")[1]) if "." in mant else 0
        return 0.5 * 10 ** (int(exp) - dec) * 1.0001
    dec = len(text.split(".")[1]) if "." in text else 0
    return 0.5 * 10 ** (-dec) * 1.0001


def num(text):
    return float(text.replace("−", "-").replace(",", "").replace("+", ""))


def main() -> int:
    rows = []

    def add(item, displayed, file_value, source, locator, recomputed=None, context=None):
        ok_text = (context or displayed) in SUMMARY
        t = tol(displayed)
        file_ok = abs(num(displayed) - file_value) <= t if file_value is not None else None
        rec_ok = abs(num(displayed) - recomputed) <= t if recomputed is not None else None
        rows.append({"item": item, "displayed_in_summary": displayed, "string_found_in_summary": ok_text,
                     "result_file": source, "locator": locator,
                     "file_value": "" if file_value is None else repr(file_value),
                     "recomputable_from_oof": "yes" if recomputed is not None else "no",
                     "recomputed_value": "" if recomputed is None else repr(recomputed),
                     "match_file": "" if file_ok is None else ("yes" if file_ok else "NO"),
                     "match_recomputed": "" if rec_ok is None else ("yes" if rec_ok else "NO"),
                     "status": "MATCH" if ok_text and file_ok is not False and rec_ok is not False else "MISMATCH"})

    P = PRIM["checkpoints"]
    for ck, tag in ((A, "747h"), (B, "22373h")):
        m = oof_metrics(ck, "mean1024_K18")
        pooled = P[ck]["pooled"]
        disp = {"747h": ("0.9429", "0.9425", "0.9429", "99"), "22373h": ("0.8952", "0.8946", "0.8952", "94")}[tag]
        add(f"primary {tag} balanced accuracy", disp[0], pooled["balanced_accuracy"], "b31_probe_results_primary_v1.json",
            f"checkpoints['{ck}'].pooled.balanced_accuracy", m["ba"], f"**{disp[0]}**")
        add(f"primary {tag} macro-F1", disp[1], pooled["macro_f1"], "b31_probe_results_primary_v1.json",
            f"checkpoints['{ck}'].pooled.macro_f1", m["f1"])
        add(f"primary {tag} accuracy", disp[2], pooled["accuracy"], "b31_probe_results_primary_v1.json",
            f"checkpoints['{ck}'].pooled.accuracy", m["acc"])
        add(f"primary {tag} correct count", disp[3], pooled["accuracy"] * 105, "b31_probe_results_primary_v1.json",
            f"round(accuracy*105) for {ck}", m["correct"], f"{disp[3]} / 105")
        folds = {"747h": ["0.952", "0.952", "0.905", "0.952", "0.952"],
                 "22373h": ["0.905", "0.952", "0.857", "0.810", "0.952"]}[tag]
        for f, d in enumerate(folds):
            add(f"primary {tag} fold {f} balanced accuracy", d, P[ck]["per_fold_balanced_accuracy"][str(f)],
                "b31_probe_results_primary_v1.json", f"checkpoints['{ck}'].per_fold_balanced_accuracy['{f}']",
                oof_metrics(ck, "mean1024_K18", f)["ba"])
        cs = {"747h": ["5.99e-3", "1.29e3", "4.64e-2", "2.15e1", "4.64e-2"],
              "22373h": ["1e-4", "5.99e-3", "5.99e-3", "5.99e-3", "2.78"]}[tag]
        for f, d in enumerate(cs):
            oc = oof_c(ck, "mean1024_K18", f)
            add(f"primary {tag} selected C fold {f}", d, P[ck]["selected_C"][str(f)], "b31_probe_results_primary_v1.json",
                f"checkpoints['{ck}'].selected_C['{f}']", oc.pop() if len(oc) == 1 else None)
    add("chance accuracy", "0.0476", PRIM["chance_accuracy"], "b31_probe_results_primary_v1.json", "chance_accuracy", 1 / 21,
        "1/21 = 0.0476")
    d_rec = oof_metrics(B, "mean1024_K18")["ba"] - oof_metrics(A, "mean1024_K18")["ba"]
    add("primary Delta_dec", "−0.0476", PRIM["Delta_dec"], "b31_probe_results_primary_v1.json", "Delta_dec", d_rec,
        "**−0.0476**")
    add("primary Delta in subjects", "−5", d_rec * 105, "b31_probe_results_primary_v1.json", "Delta_dec*105", d_rec * 105,
        "−5/105")
    lo, hi = PRIM["bootstrap"]["ci95"]
    add("primary bootstrap CI lower", "−0.0857", lo, "b31_probe_results_primary_v1.json", "bootstrap.ci95[0]")
    add("primary bootstrap CI upper", "−0.0190", hi, "b31_probe_results_primary_v1.json", "bootstrap.ci95[1]")
    add("primary P(Delta>0)", "0.000", PRIM["bootstrap"]["p_delta_gt_0"], "b31_probe_results_primary_v1.json",
        "bootstrap.p_delta_gt_0", None, "割合は 0.000")
    add("bootstrap replicates", "10,000", PRIM["bootstrap"]["n_boot"], "b31_probe_results_primary_v1.json", "bootstrap.n_boot")
    add("bootstrap seed", "271828", PRIM["bootstrap"]["seed"], "b31_probe_results_primary_v1.json", "bootstrap.seed")
    sens_disp = {"mean1024_K16": ("0.9333", "0.8952", "−0.0381", "−0.0667", "−0.0095", "0.000"),
                 "temporal4096_K18": ("0.9524", "0.9048", "−0.0476", "−0.0857", "−0.0190", "0.000"),
                 "meansd2048_K18": ("0.9143", "0.8952", "−0.0190", "−0.0571", "+0.0190", "0.130")}
    for rep, d in sens_disp.items():
        S = SENS["analyses"][rep]
        ma, mb = oof_metrics(A, rep), oof_metrics(B, rep)
        line = next(l for l in SUMMARY.splitlines() if l.startswith(f"| {rep}"))
        add(f"sensitivity {rep} 747h BA", d[0], S["checkpoints"][A]["pooled"]["balanced_accuracy"],
            "b31_probe_sensitivity_results_v1.json", f"analyses.{rep}.checkpoints['{A}'].pooled.balanced_accuracy", ma["ba"], line)
        add(f"sensitivity {rep} 22373h BA", d[1], S["checkpoints"][B]["pooled"]["balanced_accuracy"],
            "b31_probe_sensitivity_results_v1.json", f"analyses.{rep}.checkpoints['{B}'].pooled.balanced_accuracy", mb["ba"], line)
        add(f"sensitivity {rep} Delta_dec", d[2], S["Delta_dec"], "b31_probe_sensitivity_results_v1.json",
            f"analyses.{rep}.Delta_dec", mb["ba"] - ma["ba"], line)
        add(f"sensitivity {rep} CI lower", d[3], S["bootstrap"]["ci95"][0], "b31_probe_sensitivity_results_v1.json",
            f"analyses.{rep}.bootstrap.ci95[0]", None, line)
        add(f"sensitivity {rep} CI upper", d[4], S["bootstrap"]["ci95"][1], "b31_probe_sensitivity_results_v1.json",
            f"analyses.{rep}.bootstrap.ci95[1]", None, line)
        add(f"sensitivity {rep} P(Delta>0)", d[5], S["bootstrap"]["p_delta_gt_0"], "b31_probe_sensitivity_results_v1.json",
            f"analyses.{rep}.bootstrap.p_delta_gt_0", None, line)
    perm_disp = {A: ("747h", "0.9429", "0.0439", "0.0256", "0.0857", "0.1238", "0.0050"),
                 B: ("22373h", "0.8952", "0.0455", "0.0254", "0.0857", "0.1429", "0.0050")}
    for ck, d in perm_disp.items():
        Q = PERM["checkpoints"][ck]
        line = next(l for l in SUMMARY.splitlines() if l.startswith(f"| {d[0]} |") and "/ 200" in l)
        add(f"permutation {d[0]} observed BA", d[1], Q["observed_balanced_accuracy"], "b31_probe_permutation_results_v1.json",
            f"checkpoints['{ck}'].observed_balanced_accuracy", oof_metrics(ck, "mean1024_K18")["ba"], line)
        add(f"permutation {d[0]} null mean", d[2], Q["null_mean"], "b31_probe_permutation_results_v1.json",
            f"checkpoints['{ck}'].null_mean", None, line)
        add(f"permutation {d[0]} null SD", d[3], Q["null_sd"], "b31_probe_permutation_results_v1.json",
            f"checkpoints['{ck}'].null_sd", None, line)
        add(f"permutation {d[0]} null p95", d[4], Q["null_p95"], "b31_probe_permutation_results_v1.json",
            f"checkpoints['{ck}'].null_p95", None, line)
        add(f"permutation {d[0]} null max", d[5], Q["null_max"], "b31_probe_permutation_results_v1.json",
            f"checkpoints['{ck}'].null_max", None, line)
        add(f"permutation {d[0]} exceedance", "0", Q["exceedance_count_ge_observed"], "b31_probe_permutation_results_v1.json",
            f"checkpoints['{ck}'].exceedance_count_ge_observed", None, line)
        add(f"permutation {d[0]} (count+1)/(n+1)", d[6], Q["empirical_p_(count+1)/(n+1)"],
            "b31_probe_permutation_results_v1.json", f"checkpoints['{ck}'].empirical_p_(count+1)/(n+1)", None, line)
    add("permutations per checkpoint", "200", PERM["n_permutations"], "b31_probe_permutation_results_v1.json", "n_permutations")
    add("permutation class-count checks ok", "200", PERM["class_count_checks"]["n_ok"], "b31_probe_permutation_results_v1.json",
        "class_count_checks.n_ok", None, "200 回すべて")
    add("integrity checks", "36", len(LOG["integrity_checks"]), "b31_probe_run_log_v1.json", "len(integrity_checks)", None,
        "36 チェック")
    add("fits per nested CV", "205", next(iter(LOG["leakage_audits"].values()))["n_fits"], "b31_probe_run_log_v1.json",
        "leakage_audits[*].n_fits", None, "205 fit")
    add("run seconds", "1,735", LOG["seconds"], "b31_probe_run_log_v1.json", "seconds", None, "1,735 秒")
    add("convergence warnings", "0", sum(a["convergence_warnings"] for a in LOG["leakage_audits"].values()),
        "b31_probe_run_log_v1.json", "sum(leakage_audits[*].convergence_warnings)", None, "全 fit で 0 件")
    add("OOF rows", "840", len(OOF), "b31_probe_oof_predictions_v1.csv", "row count", len(OOF), "840 行")
    for ck, d in ((A, "0.0439"), (B, "0.0455")):
        add(f"verdict null centre {ck}", d, PERM["checkpoints"][ck]["null_mean"], "b31_probe_permutation_results_v1.json",
            f"checkpoints['{ck}'].null_mean (verdict table)", None, f"{'747h' if ck == A else '22373h'} は {d}")

    with open(ART / "b31_probe_results_number_ledger_v1.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    bad = [r for r in rows if r["status"] != "MATCH"]
    print(f"{len(rows)} numbers; {len(bad)} mismatches")
    for r in bad:
        print(r)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
