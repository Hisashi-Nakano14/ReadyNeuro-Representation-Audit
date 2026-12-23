#!/usr/bin/env python
"""Run the pre-registered b31 study-decoding pilot (plan v1) exactly as specified.

Source of truth: artifacts/b31_representation_probe_config_v1.yaml (sha256 checked before running)
and the frozen fold files. All model fitting goes through scripts/b31_probe_lib.py, whose sha256 is
pinned in that config. Nothing here may be changed after results are seen.

Stages: integrity checks (stop on any violation) -> primary (mean1024_K18, both checkpoints) ->
paired bootstrap of Delta_dec -> prespecified sensitivities -> permutation sanity check.

Descriptive verdict rule, fixed in this file BEFORE any result was computed:
  FAIL      any integrity/leakage check fails, or the permutation null is miscentred
            (mean permuted balanced accuracy outside chance +/- 0.02 for either checkpoint).
  NULL      for either checkpoint the observed primary balanced accuracy does not exceed the 95th
            percentile of its own permutation distribution.
  UNSTABLE  both exceed their nulls, but the sign of Delta_dec differs between the primary analysis
            and any of the three prespecified sensitivities (a zero Delta counts as a sign mismatch
            unless the primary Delta is also zero).
  PASS      both exceed their nulls and the sign of Delta_dec agrees across primary and all three
            sensitivities. PASS is a statement about study/provenance decodability and a consistent
            direction of the checkpoint difference; the primary 95% CI is reported as is, and a CI
            containing 0 is reported as an inconclusive contrast, not hidden.

    /data1/test/venvs/b31-probe/bin/python scripts/b31_run_probe.py
"""

from __future__ import annotations

import concurrent.futures as cf
import csv
import datetime as dt
import gzip
import hashlib
import json
import os
import subprocess
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
import b31_probe_lib as lib  # noqa: E402

EMBED = Path("/data1/test/readyneuro/embeddings/b31_primary_v1")
EXPECTED_CONFIG_SHA = "a2fdca4062b2fad3ac439629c9dff4ff7d75277ed057e5966e03366283dbbc7e"
CKPTS = ["readyneuro-747h/seed42", "readyneuro-22373h/seed42"]
PRIMARY = "mean1024_K18"
SENSITIVITIES = ["mean1024_K16", "temporal4096_K18", "meansd2048_K18"]
OUT = {
    "primary": ART / "b31_probe_results_primary_v1.json",
    "oof": ART / "b31_probe_oof_predictions_v1.csv",
    "sens": ART / "b31_probe_sensitivity_results_v1.json",
    "perm": ART / "b31_probe_permutation_results_v1.json",
    "boot": ART / "b31_probe_bootstrap_distributions_v1.npz",
    "log": ART / "b31_probe_run_log_v1.json",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 24):
            digest.update(block)
    return digest.hexdigest()


class Stop(RuntimeError):
    pass


def integrity(cfg) -> tuple[dict, list, list, dict, list]:
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok), detail))
        if not ok:
            raise Stop(f"integrity check failed: {name} [{detail}]")

    check("config sha256 == pre-registered", sha256_file(ART / "b31_representation_probe_config_v1.yaml")
          == EXPECTED_CONFIG_SHA)
    for key, name in (("probe_lib", "scripts/b31_probe_lib.py"), ("outer_folds", "artifacts/b31_probe_outer_folds_v1.csv"),
                      ("inner_folds", "artifacts/b31_probe_inner_folds_v1.csv"),
                      ("cohort_final_runs", "artifacts/b31_primary_v1_final_runs.csv"),
                      ("clips_k18", "artifacts/b31_primary_v1_final_clips.csv"),
                      ("clips_k16", "artifacts/b31_primary_v1_final_clips_k16.csv")):
        check(f"sha256 {key} == config", sha256_file(REPO / name) == cfg["freeze_hashes_sha256"][key])
    orders = {c: [tuple(r[1:3]) for r in csv.reader(open(EMBED / c / "subject_level/subject_order.csv"))][1:]
              for c in CKPTS}
    check("subject order identical across checkpoints", orders[CKPTS[0]] == orders[CKPTS[1]])
    keys = orders[CKPTS[0]]
    check("105 subjects, 21 studies x 5", len(keys) == 105 and len(set(keys)) == 105
          and all(sum(s == st for s, _ in keys) == 5 for st in {s for s, _ in keys}) and len({s for s, _ in keys}) == 21)
    fold_rows = list(csv.DictReader(open(ART / "b31_probe_outer_folds_v1.csv")))
    outer = {(r["study"], r["subject"]): int(r["outer_fold"]) for r in fold_rows}
    check("outer fold file covers exactly these subjects", set(outer) == set(keys))
    check("outer fold file == deterministic rule", outer == lib.outer_folds(keys))
    inner_rows = list(csv.DictReader(open(ART / "b31_probe_inner_folds_v1.csv")))
    check("inner fold file == rule", all(
        {(r["study"], r["subject"]): int(r["inner_fold"]) for r in inner_rows if int(r["outer_fold_held_out"]) == f}
        == lib.inner_folds(outer, f) for f in range(5)))
    manifest = {row["path"]: row["sha256"] for row in csv.DictReader(open(ART / "b31_embedding_manifest_v1.csv"))}
    data = {}
    for c in CKPTS:
        data[c] = {}
        for rep in [PRIMARY, *SENSITIVITIES]:
            path = EMBED / c / "subject_level" / f"{rep}.npy"
            check(f"{c} {rep}: sha256 == embedding manifest", sha256_file(path) == manifest[str(path)])
            arr = np.load(path)
            dim = int(rep.split("_")[0][-4:])
            check(f"{c} {rep}: shape (105, {dim}), finite", arr.shape == (105, dim) and np.isfinite(arr).all(), arr.shape)
            check(f"{c} {rep}: rows unique (row identity usable for leakage audit)",
                  len({row.tobytes() for row in arr}) == 105)
            data[c][rep] = arr
    return data, keys, [s for s, _ in keys], outer, checks


def audited_nested_cv(X, keys, labels, outer):
    """lib.nested_cv with every fit's training rows recorded and checked against the outer test fold."""
    fits = []
    original = lib.make_pipeline

    def spy(c, random_state=0, **kw):
        pipe = original(c, random_state, **kw)
        fit = pipe.fit

        def recording_fit(Xf, yf):
            fits.append({row.tobytes() for row in np.asarray(Xf, dtype=np.float64)})
            return fit(Xf, yf)
        pipe.fit = recording_fit
        return pipe

    lib.make_pipeline = spy
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            records, chosen = lib.nested_cv(X, keys, labels, outer)
    finally:
        lib.make_pipeline = original
    rows = {k: np.asarray(X[i], dtype=np.float64).tobytes() for i, k in enumerate(keys)}
    per_fold = len(lib.C_GRID) * lib.N_INNER + 1
    audit = {"n_fits": len(fits), "expected_fits": 5 * per_fold}
    ok = len(fits) == 5 * per_fold
    for f in range(5):
        test_rows = {rows[k] for k, v in outer.items() if v == f}
        train_rows = {rows[k] for k, v in outer.items() if v != f}
        block = fits[f * per_fold:(f + 1) * per_fold]
        ok &= all(fr.isdisjoint(test_rows) for fr in block)              # test never in any fit (scaler/C selection)
        ok &= all(len(fr) == 63 for fr in block[:-1]) and block[-1] == train_rows  # inner fits 63, refit = all 84
        ok &= f in chosen and chosen[f]["C"] in lib.C_GRID
    audit["ok"] = bool(ok)
    conv = [str(w.message) for w in caught if "converge" in str(w.message).lower()]
    audit["convergence_warnings"] = len(conv)
    return records, chosen, audit


def summarise(records, chosen):
    y_true = [r.true for r in records]
    y_pred = [r.pred for r in records]
    per_fold = {f: lib.metrics([r.true for r in records if r.fold == f], [r.pred for r in records if r.fold == f])
                for f in range(5)}
    return {"pooled": lib.metrics(y_true, y_pred),
            "per_fold_balanced_accuracy": {f: m["balanced_accuracy"] for f, m in per_fold.items()},
            "per_fold": per_fold,
            "selected_C": {f: chosen[f]["C"] for f in range(5)},
            "inner_mean_balanced_accuracy": {f: chosen[f]["inner_mean_balanced_accuracy"] for f in range(5)},
            "n_subjects": len(records)}


def bootstrap_with_distribution(true, pa, pb, study_of, n_boot, seed):
    """lib.paired_bootstrap (official summary) + the identical replicate loop to keep the distribution."""
    from sklearn.metrics import balanced_accuracy_score

    official = lib.paired_bootstrap(true, pa, pb, study_of, n_boot, seed)
    rng = np.random.default_rng(seed)
    studies = sorted(set(study_of.values()))
    members = {s: sorted(k for k in study_of if study_of[k] == s) for s in studies}
    deltas = np.empty(n_boot)
    for r in range(n_boot):
        sample = [m[i] for s in studies for m in [members[s]] for i in rng.integers(0, len(m), len(m))]
        yt = [true[k] for k in sample]
        deltas[r] = (balanced_accuracy_score(yt, [pb[k] for k in sample]) - balanced_accuracy_score(yt, [pa[k] for k in sample]))
    reproduced = [float(np.percentile(deltas, 2.5)), float(np.percentile(deltas, 97.5))]
    if reproduced != official["ci95"] or float((deltas > 0).mean()) != official["p_delta_gt_0"]:
        raise Stop("bootstrap distribution does not reproduce lib.paired_bootstrap")
    return official, deltas


def contrast(results, data_keys, rep):
    a, b = results[CKPTS[0]][rep]["records"], results[CKPTS[1]][rep]["records"]
    true = {(r.study, r.subject): r.true for r in a}
    pa = {(r.study, r.subject): r.pred for r in a}
    pb = {(r.study, r.subject): r.pred for r in b}
    study_of = {k: k[0] for k in true}
    boot = cfg_global["endpoint_comparison"]["bootstrap"]
    return bootstrap_with_distribution(true, pa, pb, study_of, int(boot["n_boot"]), int(boot["seed"]))


def _perm_worker(args):
    from threadpoolctl import threadpool_limits

    X, keys, labels, outer = args
    with threadpool_limits(1), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        records, _ = lib.nested_cv(X, keys, labels, outer)
    return lib.metrics([r.true for r in records], [r.pred for r in records])["balanced_accuracy"]


cfg_global = None


def main() -> int:
    global cfg_global
    t0 = time.time()
    cfg = yaml.safe_load((ART / "b31_representation_probe_config_v1.yaml").read_text())
    cfg_global = cfg
    for path in OUT.values():
        if path.exists():
            sys.exit(f"{path} exists; results are produced once")
    log = {"started": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(),
           "git_commit": subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True,
                                        text=True).stdout.strip(),
           "script_sha256": sha256_file(Path(__file__)), "sklearn": __import__("sklearn").__version__,
           "numpy": np.__version__}
    from threadpoolctl import threadpool_limits

    try:
        data, keys, labels, outer, checks = integrity(cfg)
    except Stop as error:
        OUT["log"].write_text(json.dumps(log | {"stopped": str(error)}, indent=1))
        print(error)
        return 1
    log["integrity_checks"] = checks
    print(f"[probe] integrity: {len(checks)} checks passed", flush=True)

    results = {c: {} for c in CKPTS}
    audits = {}
    with threadpool_limits(int(cfg["compute"]["cpu_threads_max"])):
        for rep in [PRIMARY, *SENSITIVITIES]:
            for c in CKPTS:
                ts = time.time()
                records, chosen, audit = audited_nested_cv(data[c][rep], keys, labels, outer)
                if not audit["ok"] or len(records) != 105:
                    OUT["log"].write_text(json.dumps(log | {"stopped": f"leakage audit failed {c} {rep}", "audit": audit},
                                                     indent=1, default=str))
                    print("leakage audit failed", c, rep, audit)
                    return 1
                results[c][rep] = {"records": records, "summary": summarise(records, chosen), "audit": audit,
                                   "seconds": time.time() - ts}
                audits[f"{c}|{rep}"] = audit
                print(f"[probe] {rep} {c}: done in {time.time() - ts:.1f}s", flush=True)
        boots = {rep: contrast(results, keys, rep) for rep in [PRIMARY, *SENSITIVITIES]}

    # ---- outputs: primary, OOF, sensitivity ----
    classes = sorted(set(labels))
    with open(OUT["oof"], "w", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(["checkpoint", "representation", "analysis", "study", "subject", "outer_fold", "true_study",
                         "predicted_study", "correct", "selected_C", *[f"p_{s}" for s in classes]])
        for rep in [PRIMARY, *SENSITIVITIES]:
            for c in CKPTS:
                for r in sorted(results[c][rep]["records"], key=lambda r: (r.study, r.subject)):
                    writer.writerow([c, rep, "primary" if rep == PRIMARY else "prespecified_sensitivity", r.study,
                                     r.subject, r.fold, r.true, r.pred, int(r.true == r.pred), r.chosen_c,
                                     *[f"{r.proba[s]:.10g}" for s in classes]])

    def block(rep):
        official, deltas = boots[rep]
        return {"representation": rep,
                "checkpoints": {c: results[c][rep]["summary"] | {"leakage_audit": results[c][rep]["audit"]} for c in CKPTS},
                "Delta_dec": official["delta"], "bootstrap": official | {"distribution_file": OUT["boot"].name}}

    chance = lib.CHANCE
    primary = {"label": "PRIMARY (pre-registered)", "cohort": "21 studies x 5 subjects", "chance_accuracy": chance,
               "fold_files": {"outer": cfg["freeze_hashes_sha256"]["outer_folds"],
                              "inner": cfg["freeze_hashes_sha256"]["inner_folds"]}, **block(PRIMARY)}
    OUT["primary"].write_text(json.dumps(primary, indent=1, default=str))
    sens = {"label": "PRESPECIFIED SENSITIVITY (never promoted to primary)",
            "analyses": {rep: block(rep) for rep in SENSITIVITIES}}
    OUT["sens"].write_text(json.dumps(sens, indent=1, default=str))
    np.savez_compressed(OUT["boot"], **{f"delta_{rep}": boots[rep][1] for rep in [PRIMARY, *SENSITIVITIES]})
    print(json.dumps({c: primary["checkpoints"][c]["pooled"] for c in CKPTS} | {"Delta_dec": primary["Delta_dec"],
                     "ci95": primary["bootstrap"]["ci95"]}, indent=1), flush=True)

    # ---- permutation sanity (primary representation) ----
    pcfg = cfg["permutation_sanity"]
    n_perm, seed = int(pcfg["n_permutations"]), int(pcfg["seed"])
    perm_out = {"label": "PERMUTATION SANITY CHECK (not the primary conclusion)", "representation": PRIMARY,
                "n_permutations": n_perm, "seed": seed,
                "scheme": pcfg["scheme"], "same_permutations_for_both_checkpoints": True, "checkpoints": {}}
    rng = np.random.default_rng(seed)
    perms = [lib.permute_labels(keys, labels, outer, rng) for _ in range(n_perm)]
    count_checks = []
    for p in perms:
        overall = sorted(np.unique(p, return_counts=True)[1].tolist())
        per_fold = [len({p[i] for i, k in enumerate(keys) if outer[k] == f}) for f in range(5)]
        count_checks.append(overall == [5] * 21 and per_fold == [21] * 5)
    perm_out["class_count_checks"] = {"all_ok": all(count_checks), "n_ok": int(sum(count_checks)),
                                      "rule": "overall 5 per class; each outer fold 21 distinct labels"}
    perm_out["n_permutations_identical_to_true_labels"] = int(sum(p == labels for p in perms))
    workers = int(cfg["compute"]["cpu_threads_max"])
    for c in CKPTS:
        ts = time.time()
        X = data[c][PRIMARY]
        with cf.ProcessPoolExecutor(max_workers=workers) as pool:
            dist = list(pool.map(_perm_worker, [(X, keys, p, outer) for p in perms], chunksize=5))
        observed = results[c][PRIMARY]["summary"]["pooled"]["balanced_accuracy"]
        dist = np.array(dist)
        exceed = int((dist >= observed).sum())
        perm_out["checkpoints"][c] = {
            "observed_balanced_accuracy": observed, "distribution": dist.tolist(),
            "null_mean": float(dist.mean()), "null_sd": float(dist.std()), "null_p95": float(np.percentile(dist, 95)),
            "null_max": float(dist.max()), "exceedance_count_ge_observed": exceed,
            "empirical_p_(count+1)/(n+1)": (exceed + 1) / (n_perm + 1), "seconds": time.time() - ts}
        print(f"[probe] permutations {c}: {time.time() - ts:.0f}s, null mean {dist.mean():.4f}", flush=True)
    OUT["perm"].write_text(json.dumps(perm_out, indent=1, default=str))

    # ---- descriptive verdict (rule fixed in the module docstring) ----
    sign = lambda d: (d > 0) - (d < 0)
    nulls_ok = all(abs(perm_out["checkpoints"][c]["null_mean"] - chance) <= 0.02 for c in CKPTS)
    above = {c: perm_out["checkpoints"][c]["observed_balanced_accuracy"] > perm_out["checkpoints"][c]["null_p95"] for c in CKPTS}
    signs = {rep: sign(boots[rep][0]["delta"]) for rep in [PRIMARY, *SENSITIVITIES]}
    if not (nulls_ok and perm_out["class_count_checks"]["all_ok"]):
        verdict = "FAIL"
    elif not all(above.values()):
        verdict = "NULL"
    elif len(set(signs.values())) > 1:
        verdict = "UNSTABLE"
    else:
        verdict = "PASS"
    log |= {"finished": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(), "seconds": time.time() - t0,
            "leakage_audits": audits, "verdict": verdict,
            "verdict_inputs": {"null_centred": nulls_ok, "above_null_p95": above, "delta_signs": signs,
                               "primary_ci95": boots[PRIMARY][0]["ci95"]},
            "output_sha256": {k: sha256_file(p) for k, p in OUT.items() if p.exists() and k != "log"}}
    OUT["log"].write_text(json.dumps(log, indent=1, default=str))
    print("VERDICT", verdict, json.dumps(log["verdict_inputs"], default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
