#!/usr/bin/env python
"""Q5 v2 (amendment artifacts/b31_posthoc_q5_amendment_v2.md): adds a study-spread condition to the Q5 reading.

Everything except `probe` is the frozen v1 code (scripts/b31_posthoc_q5_v1.py, unchanged) and is delegated to it:
select, inputs-check, extract, compare-pilot, verify-new behave exactly as in v1. The extraction already planned
(v1 `extract --cohort new`) is therefore unaffected.

`probe` here is v1's probe with two changes only:
  * reading (C1 + amendment v2): replicated only if the permutation criterion AND the sign-test criterion hold AND the
    subjects with d_i < 0 come from >= 3 studies; if both tests hold but the negative subjects come from fewer than
    3 studies -> "not replicated across studies (negative subjects from fewer than 3 studies)". Fewer than 6
    informative subjects -> "not replicated (too few informative subjects)" as in v2 of the plan.
  * the per-study breakdown of the subjects with d_i != 0 (n non-zero, negative, positive) is always written.
It requires the tag b31-posthoc-q5-freeze-v2. Use THIS script for the probe (not v1's probe).

  /data1/test/venvs/b31-probe/bin/python scripts/b31_posthoc_q5_v2.py probe
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import b31_posthoc_q5_v1 as v1  # noqa: E402

FREEZE_TAG = "b31-posthoc-q5-freeze-v2"
MIN_STUDIES = 3
REPLICATED = v1.REPLICATED
NOT_ACROSS = "not replicated across studies (negative subjects from fewer than 3 studies)"


# ----------------------------------------------------------------------------- pure (unit-tested)
def nonzero_by_study(keys, d) -> dict:
    """{study: {"n_nonzero", "n_negative", "n_positive"}} over subjects with d_i != 0 (studies without any omitted)."""
    out = {}
    for (study, _), x in zip(keys, d):
        if x == 0:
            continue
        s = out.setdefault(study, {"n_nonzero": 0, "n_negative": 0, "n_positive": 0})
        s["n_nonzero"] += 1
        s["n_negative" if x < 0 else "n_positive"] += 1
    return dict(sorted(out.items()))


def q5_reading_v2(perm_p: float, direction: str, sign: dict, n_negative_studies: int) -> str:
    if sign["n_nonzero"] < 6:
        return "not replicated (too few informative subjects)"
    perm_ok = perm_p <= 0.05 and direction == "lower with larger scale"
    sign_ok = sign["p_two_sided"] <= 0.05 and sign["n_negative"] > sign["n_positive"]
    if not (perm_ok and sign_ok):
        return "not replicated"
    return REPLICATED if n_negative_studies >= MIN_STUDIES else NOT_ACROSS


# ----------------------------------------------------------------------------- probe (CPU, b31-probe venv)
def cmd_probe():
    import numpy as np
    from threadpoolctl import threadpool_limits

    import b31_posthoc_q4_supplement_v1 as sup
    import b31_posthoc_set2_v1 as s2
    import b31_probe_lib as lib

    tag = subprocess.run(["git", "-C", str(REPO), "tag", "-l", FREEZE_TAG], capture_output=True, text=True).stdout.strip()
    if tag != FREEZE_TAG:
        sys.exit(f"refusing: freeze tag {FREEZE_TAG} does not exist")
    if v1.RESULTS_JSON.exists():
        sys.exit(f"{v1.RESULTS_JSON} exists; run once")
    ver = json.loads(v1.NEW_VERIFY_JSON.read_text())
    if not ver["all_ok"]:
        sys.exit("refusing: the saved new-extraction verification report is not all OK")
    keys, labels, outer = s2.cohort()
    fold_of = [outer[k] for k in keys]
    runs, k18, _ = v1.plan_from(v1.SEL_DIRS["new"], v1.COHORT_LABEL["new"])
    new_keys = [(r["study"], r["subject"]) for r in runs]
    v1.assert_disjoint(keys, new_keys)
    y_new = [s for s, _ in new_keys]
    cfg = s2.plan13()
    t0 = time.time()
    per_ckpt, correct = {}, {}
    with threadpool_limits(8):
        for c in cfg:
            ck = c["id"]
            sub = v1.FROZEN_EMBED / ck / "subject_level"
            s2.check_order(sub, keys)
            X = np.load(sub / "mean1024_K18.npy")
            Xn = []
            for r in runs:
                with np.load(v1.NEW_ROOT / ck / "clips" / f"{r['shard']}.npz") as z:
                    row_of = {int(b): i for i, b in enumerate(z["block_index"])}
                    rows18 = [row_of[int(x["block_index"])] for x in k18[r["shard"]]]   # clip_index order 0..17
                    Xn.append(lib.aggregate_subject(z["mean1024"][rows18]))
            Xn = np.stack(Xn)
            c_best, scores = v1.select_c_outer(X, labels, fold_of)
            model = lib.make_pipeline(c_best).fit(np.asarray(X, dtype=np.float64), np.asarray(labels))
            pred = [str(p) for p in model.predict(np.asarray(Xn, dtype=np.float64))]
            correct[ck] = {k: p == t for k, p, t in zip(new_keys, pred, y_new)}
            per_ckpt[ck] = {"scale_hours": c["scale_hours"], "selected_C": c_best, "cv_mean_balanced_accuracy": scores,
                            "balanced_accuracy": v1.ba_present_studies(y_new, pred),
                            "n_correct": int(sum(correct[ck].values())), "n": len(pred),
                            "predictions": [{"study": k[0], "subject": k[1], "pred": p} for k, p in zip(new_keys, pred)]}
            print(f"[q5-probe] {ck} C={c_best:.4g} BA={per_ckpt[ck]['balanced_accuracy']:.4f} "
                  f"correct={per_ckpt[ck]['n_correct']}/{len(pred)}", flush=True)
    scales = sorted({c["scale_hours"] for c in cfg})
    cmat = np.array([[float(np.mean([correct[c["id"]][k] for c in cfg if c["scale_hours"] == s])) for s in scales]
                     for k in new_keys])
    L, ranks = s2.trend_statistic(cmat)
    mean = 3.5 * len(new_keys) * sum(range(1, len(scales) + 1))
    null = s2.permutation_null(ranks, v1.Q5_N, v1.Q5_SEED, v1.Q5_BATCH)
    p = s2.two_sided_p(L, null, mean)
    direction = "lower with larger scale" if L < mean else ("higher with larger scale" if L > mean else "none")
    cs = sup.scale_correctness(correct, cfg, new_keys)
    d = [sup.split_difference(cs[k]) for k in new_keys]
    sign = sup.sign_test(d)
    by_study = nonzero_by_study(new_keys, d)
    n_neg_studies = sum(1 for v in by_study.values() if v["n_negative"] > 0)
    per_study = {}
    for s, _ in new_keys:
        per_study[s] = per_study.get(s, 0) + 1
    res = {"status": "post hoc; confirmatory analysis of Q5 under plan v2 (C1) + amendment v2 (study spread)",
           "freeze_tag": FREEZE_TAG, "script": "scripts/b31_posthoc_q5_v2.py",
           "n_new_subjects": len(new_keys), "n_studies": len(per_study), "subjects_per_study": per_study,
           "per_checkpoint": per_ckpt,
           "scale_seed_mean_balanced_accuracy": {str(s): float(np.mean([per_ckpt[c["id"]]["balanced_accuracy"] for c in cfg
                                                                        if c["scale_hours"] == s])) for s in scales},
           "permutation": {"L_observed": L, "null_mean_exact": mean, "direction": direction, "p_two_sided": p,
                           "n_permutations": v1.Q5_N, "seed": v1.Q5_SEED, "batch": v1.Q5_BATCH,
                           "n_subjects_varying_across_scales": int(np.sum(np.ptp(cmat, axis=1) > 0))},
           "sign_test": sign | {"nonzero": [{"study": k[0], "subject": k[1], "d": str(x)} for k, x in zip(new_keys, d) if x != 0]},
           "nonzero_by_study": by_study, "n_studies_with_negative_subjects": n_neg_studies,
           "study_spread_condition": f"subjects with d_i < 0 from >= {MIN_STUDIES} studies",
           "reading": q5_reading_v2(p, direction, sign, n_neg_studies), "seconds": round(time.time() - t0, 1)}
    v1.RESULTS_JSON.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({"permutation": res["permutation"], "sign_test": sign, "nonzero_by_study": by_study,
                      "n_studies_with_negative_subjects": n_neg_studies, "reading": res["reading"]}, indent=1, default=str))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["probe"]:
        cmd_probe()
        return 0
    return v1.main(argv)                 # every other subcommand: frozen v1, unchanged


if __name__ == "__main__":
    raise SystemExit(main())
