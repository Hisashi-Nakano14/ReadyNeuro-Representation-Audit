#!/usr/bin/env python
"""X4: synthetic simulation of the v2 causal design (validation, NOT calibration of thresholds).

Synthetic data only; no real data, no embeddings. Thresholds (I 0.60, N 0.50, O chance+0.05), tier rules and
controls are taken unchanged from scripts/b31_causal_lib.py.

Generation (whitened space, addendum v2 X4-1..X4-3):
  x_i = Sigma^(1/2) ( m_study(i) + y_i * (delta/2) * u + eps_i ),  y = +1 for F, -1 for M,  eps ~ N(0, I_1024)
  Sigma = Q diag(lambda) Q^T, lambda_j ∝ j^(-a) normalised to mean 1, Q = seeded random orthogonal (QR, diag(R) > 0);
  a = 0 -> Sigma = I. Study means: centred regular simplex (vertex norm gamma) in a seeded (S-1)-dim subspace.
  u = sqrt(rho) u_in + sqrt(1-rho) u_out (u_in in the study subspace, u_out orthogonal to it).
Simplifications allowed for the simulation (recorded): 20 controls of each kind (production 100); completeness
criterion 1 only (no permutation); C grid of 3 points logspace(-4, 4, 3); mathematically equivalent speed-ups
(whitening shared within a fold; L2-logistic fitted in the span of the standardised training rows).

Runs only in the foreground, in chunks (--max-seconds per call, <= 570), 8 worker processes x 1 thread,
with a hard cumulative budget of 60 minutes (calibration included) stored in the state directory.

  python scripts/b31_causal_design_simulation.py selftest
  python scripts/b31_causal_design_simulation.py calibrate --max-seconds 540
  python scripts/b31_causal_design_simulation.py timing
  python scripts/b31_causal_design_simulation.py run --replicates N --max-seconds 540
  python scripts/b31_causal_design_simulation.py report
"""

from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import json
import os
import sys
import time
import warnings
from pathlib import Path

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")

import numpy as np  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
import b31_causal_lib as cl  # noqa: E402

STATE = Path("/data1/test/readyneuro/simulation/b31_causal_design_sim_v1")
BUDGET_SECONDS = 3600
WORKERS = 8
P = 1024
CONFIGS = {"a": {"studies": 8, "per_sex": 5}, "b": {"studies": 12, "per_sex": 10}}
DELTA = {0.70: 1.0488010254, 0.90: 2.5631031311}
GAMMA_GRID = [2, 3, 4, 5, 6, 8, 10, 12, 16]
CAL_SEED, RUN_SEED = 314159, 271828
C3 = tuple(float(c) for c in np.logspace(-4, 4, 3))
N_CONTROLS = 20
FEMALE = +1
REQUIRED = [(cfg, 1, acc, rho) for cfg in ("a", "b") for acc in (0.70, 0.90) for rho in (0.0, 1.0)]
OPTIONAL_RHO_HALF = [(cfg, 1, acc, 0.5) for cfg in ("a", "b") for acc in (0.70, 0.90)]
OPTIONAL_A0 = [(cfg, 0, acc, rho) for cfg in ("a", "b") for acc in (0.70, 0.90) for rho in (0.0, 0.5, 1.0)]


# ----------------------------------------------------------------------------- budget
def budget() -> dict:
    path = STATE / "budget.json"
    return json.loads(path.read_text()) if path.exists() else {"used_seconds": 0.0, "events": []}


def charge(seconds: float, what: str) -> dict:
    STATE.mkdir(parents=True, exist_ok=True)
    b = budget()
    b["used_seconds"] += seconds
    b["events"].append({"what": what, "seconds": round(seconds, 1), "at": time.strftime("%Y-%m-%dT%H:%M:%S")})
    (STATE / "budget.json").write_text(json.dumps(b, indent=1))
    return b


# ----------------------------------------------------------------------------- generation
def orthogonal(rng, n):
    G = rng.standard_normal((n, n))
    Q, R = np.linalg.qr(G)
    return Q * np.sign(np.diag(R))


def generate(cfg: str, a: int, delta: float, rho: float, gamma: float, seed_seq):
    S, k = CONFIGS[cfg]["studies"], CONFIGS[cfg]["per_sex"]
    r_sigma, r_basis, r_u, r_noise = (np.random.default_rng(s) for s in seed_seq.spawn(4))
    if a == 0:
        sqrt_sigma = None
    else:
        lam = np.arange(1, P + 1, dtype=np.float64) ** (-a)
        lam /= lam.mean()
        Q = orthogonal(r_sigma, P)
        sqrt_sigma = (Q * np.sqrt(lam)) @ Q.T
    E = np.eye(S) - 1.0 / S                                          # centred simplex vertices in R^S
    Ub, _, _ = np.linalg.svd(E)
    V = E @ Ub[:, :S - 1]                                            # S x (S-1) coordinates
    V *= gamma / np.linalg.norm(V, axis=1, keepdims=True)
    B = orthogonal(r_basis, P)[:, :S]                               # S orthonormal columns
    basis, extra = B[:, :S - 1], B[:, S - 1]
    means = V @ basis.T                                             # S x P
    w = r_u.standard_normal(S - 1)
    u_in = basis @ (w / np.linalg.norm(w))
    u_out = extra                                                   # orthogonal to the study subspace
    u = np.sqrt(rho) * u_in + np.sqrt(1 - rho) * u_out
    X, studies, sexes, folds = [], [], [], []
    for s in range(S):
        for sex, yv in (("F", FEMALE), ("M", -FEMALE)):
            for r in range(k):
                X.append(means[s] + yv * (delta / 2) * u + r_noise.standard_normal(P))
                studies.append(f"st{s:02d}")
                sexes.append(sex)
                folds.append(r % 5)
    X = np.array(X)
    if sqrt_sigma is not None:
        X = X @ sqrt_sigma                                          # Sigma^(1/2) symmetric
    return X, studies, sexes, np.array(folds)


# ----------------------------------------------------------------------------- equivalent fast paths
def whitening(Xtr):
    mu = Xtr.mean(0)
    S = cl.ledoit_wolf(Xtr)
    sqrt, inv_sqrt, cond = cl._sym_sqrt_and_invsqrt(S)
    return mu, sqrt, inv_sqrt, cond


def leace_fast(Xtr, labels, wh, tol=1e-10):
    mu, sqrt, inv_sqrt, cond = wh
    classes = sorted(set(labels))
    Z = np.array([[1.0 if l == c else 0.0 for c in classes] for l in labels])
    Sxz = (Xtr - mu).T @ (Z - Z.mean(0)) / Xtr.shape[0]
    U, s, _ = np.linalg.svd(inv_sqrt @ Sxz, full_matrices=False)
    r = int((s > tol * max(s.max(), 1e-300)).sum())
    U = U[:, :r]
    return cl.AffineEraser(mu, sqrt @ (U @ U.T) @ inv_sqrt, r, cond)


def random_fast(Xtr, leace, wh, fold, index):
    mu, sqrt, inv_sqrt, cond = wh
    Wc = (Xtr - mu) @ inv_sqrt
    _, sv, Vt = np.linalg.svd(Wc, full_matrices=False)
    span = Vt[sv > 1e-10 * sv.max()].T
    rng = np.random.default_rng(np.random.SeedSequence([cl.SEEDS["random_control"], fold, index]))
    G = rng.standard_normal((span.shape[1], leace.rank))
    Q, R = np.linalg.qr(G)
    Q = Q * np.sign(np.diag(R))
    Bm = span @ Q
    A1 = sqrt @ (Bm @ Bm.T) @ inv_sqrt
    dl = np.sqrt(np.mean(np.sum(((Xtr - mu) @ leace.A.T) ** 2, axis=1)))
    dr = np.sqrt(np.mean(np.sum(((Xtr - mu) @ A1.T) ** 2, axis=1)))
    scale = float(dl / dr) if dr > 0 else 0.0
    return cl.AffineEraser(mu, scale * A1, leace.rank, cond), scale


class SpanLR:
    """StandardScaler + L2 LogisticRegression fitted in the span of the standardised training rows.
    Exactly the same optimum as the full-dimensional fit (representer theorem; intercept unpenalised)."""

    def __init__(self, C):
        self.C = C

    def fit(self, X, y):
        from sklearn.linear_model import LogisticRegression

        self.mean, self.std = X.mean(0), X.std(0)
        self.std[self.std == 0] = 1.0
        Xs = (X - self.mean) / self.std
        _, sv, Vt = np.linalg.svd(Xs, full_matrices=False)
        self.V = Vt[sv > 1e-10 * sv.max()].T
        self.lr = LogisticRegression(C=self.C, l1_ratio=0.0, solver="lbfgs", max_iter=10000, tol=1e-6,
                                     random_state=0).fit(Xs @ self.V, y)
        self.classes_ = self.lr.classes_
        return self

    def _t(self, X):
        return ((X - self.mean) / self.std) @ self.V

    def predict_proba(self, X):
        return self.lr.predict_proba(self._t(X))

    def predict(self, X):
        return self.lr.predict(self._t(X))


def head_fast(Xtr, ytr, inner, grid=C3):
    from sklearn.metrics import log_loss

    scores = {}
    for c in grid:
        losses = []
        for j in sorted(set(inner)):
            tr, va = inner != j, inner == j
            m = SpanLR(c).fit(Xtr[tr], ytr[tr])
            losses.append(log_loss(ytr[va], m.predict_proba(Xtr[va]), labels=m.classes_))
        scores[c] = float(np.mean(losses))
    c_best = cl.select_c_logloss(scores)
    return SpanLR(c_best).fit(Xtr, ytr), c_best


def probe_fast(F, studies, folds, grid=C3):
    from sklearn.metrics import balanced_accuracy_score

    F, studies = np.asarray(F), np.asarray(studies)
    preds = np.empty(len(studies), dtype=object)
    for f in sorted(set(folds)):
        tr, te = np.where(folds != f)[0], np.where(folds == f)[0]
        inner = folds[tr]
        best, best_c = -1, None
        for c in grid:
            accs = []
            for j in sorted(set(inner)):
                a_, b_ = tr[inner != j], tr[inner == j]
                accs.append(balanced_accuracy_score(studies[b_], SpanLR(c).fit(F[a_], studies[a_]).predict(F[b_])))
            if np.mean(accs) > best + 1e-12:
                best, best_c = float(np.mean(accs)), c
        preds[te] = SpanLR(best_c).fit(F[tr], studies[tr]).predict(F[te])
    return float(balanced_accuracy_score(studies, list(preds)))


def logloss_rows(model, X, y):
    p = model.predict_proba(X)
    col = {c: i for i, c in enumerate(model.classes_)}
    return -np.log(np.clip(p[np.arange(len(y)), [col[v] for v in y]], 1e-15, 1.0))


# ----------------------------------------------------------------------------- one replicate
def replicate(args):
    from threadpoolctl import threadpool_limits

    cfg, a, acc, rho, gamma, seed_entropy = args
    with threadpool_limits(1), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        t0 = time.time()
        X, studies, sexes, folds = generate(cfg, a, DELTA[acc], rho, gamma, np.random.SeedSequence(seed_entropy))
        studies_a, sexes_a = np.array(studies, dtype=object), np.array(sexes, dtype=object)
        n = len(studies)
        base, d_study, d_pseudo, d_random = np.empty(n), np.empty(n), np.empty(n), np.empty(n)
        pred = np.empty(n, dtype=object)
        erased_oof = np.empty_like(X)
        scales = []
        for f in range(5):
            tr, te = np.where(folds != f)[0], np.where(folds == f)[0]
            wh = whitening(X[tr])
            er = leace_fast(X[tr], list(studies_a[tr]), wh)
            head, _ = head_fast(X[tr], sexes_a[tr], folds[tr])
            b = logloss_rows(head, X[te], sexes_a[te])
            base[te] = b
            pred[te] = head.predict(X[te])
            d_study[te] = logloss_rows(head, er(X[te]), sexes_a[te]) - b
            erased_oof[te] = er(X[te])
            dp, dr = [], []
            for i in range(N_CONTROLS):
                pe = leace_fast(X[tr], cl.pseudo_study_labels(studies_a[tr], sexes_a[tr], f, i), wh)
                dp.append(logloss_rows(head, pe(X[te]), sexes_a[te]) - b)
                rc, sc = random_fast(X[tr], er, wh, f, i)
                dr.append(logloss_rows(head, rc(X[te]), sexes_a[te]) - b)
                scales.append(sc)
            d_pseudo[te], d_random[te] = np.mean(dp, axis=0), np.mean(dr, axis=0)
        floor = cl.floor_gate(list(sexes_a), list(pred), studies)
        ex, ra = d_study - d_pseudo, d_study - d_random
        per_study = lambda v: float(np.mean([v[studies_a == s].mean() for s in sorted(set(studies))]))
        ba_before = probe_fast(X, studies_a, folds)
        ba_after = probe_fast(erased_oof, studies_a, folds)
        n_studies = CONFIGS[cfg]["studies"]
        completeness = "COMPLETE" if ba_after <= 1 / n_studies + cl.COMPLETENESS_MARGIN else "REMOVAL COMPLETENESS = INCOMPLETE"
        L0 = float(base.mean())
        judge = cl.judge_reliance(L0, float(ex.mean()), per_study(ex), float(ra.mean()), per_study(ra), completeness)
        S0 = judge["S0"]
        mat_pseudo = S0 > 0 and ex.mean() / S0 >= cl.MATERIAL_FRACTION and per_study(ex) / S0 >= cl.MATERIAL_FRACTION
        mat_random = S0 > 0 and ra.mean() / S0 >= cl.MATERIAL_FRACTION and per_study(ra) / S0 >= cl.MATERIAL_FRACTION
        return {"config": cfg, "a": a, "acc": acc, "rho": rho, "gamma": gamma, "seed": list(seed_entropy),
                "floor_pass": floor["result"] == "PASS", "pooled_ba_sex": floor["pooled_ba"],
                "mean_study_ba_sex": floor["mean_study_ba"], "L0": L0, "S0": S0,
                "excess_pooled": float(ex.mean()), "excess_study_mean": per_study(ex),
                "random_adj_pooled": float(ra.mean()), "random_adj_study_mean": per_study(ra),
                "ratio_excess_S0": float(ex.mean() / S0) if S0 > 0 else None,
                "material_pseudo": bool(mat_pseudo), "material_random": bool(mat_random),
                "verdict": judge["verdict"], "completeness": completeness,
                "study_ba_before": ba_before, "study_ba_after": ba_after,
                "random_scale_median": float(np.median(scales)), "seconds": time.time() - t0}


def study_ba_only(args):
    from threadpoolctl import threadpool_limits

    cfg, a, gamma, seed_entropy = args
    with threadpool_limits(1), warnings.catch_warnings():
        warnings.simplefilter("ignore")
        X, studies, _, folds = generate(cfg, a, 0.0, 0.0, gamma, np.random.SeedSequence(seed_entropy))
        return probe_fast(X, np.array(studies, dtype=object), folds)


# ----------------------------------------------------------------------------- commands
def cmd_selftest(args):
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import StandardScaler

    rng = np.random.default_rng(0)
    X = rng.standard_normal((60, 200)) + np.repeat(rng.standard_normal((6, 200)), 10, axis=0)
    st = [f"s{i // 10}" for i in range(60)]
    wh = whitening(X)
    a = leace_fast(X, st, wh)
    b = cl.fit_leace(X, st)
    assert np.allclose(a(X), b(X), atol=1e-9)
    rf, sf = random_fast(X, b, wh, 1, 2)
    rl, sl = cl.random_control(X, b, 1, 2)
    assert np.allclose(rf(X), rl(X), atol=1e-9) and abs(sf - sl) < 1e-9
    y = np.array(["F", "M"] * 30)
    full = Pipeline([("s", StandardScaler()), ("c", LogisticRegression(C=0.1, l1_ratio=0.0, max_iter=10000, tol=1e-10))]).fit(X, y)
    span = SpanLR(0.1)
    span.lr = None
    span = SpanLR(0.1).fit(X, y)
    pf, ps = full.predict_proba(X), span.predict_proba(X)
    diff = float(np.abs(pf - ps).max())
    assert diff < 1e-4, diff
    out = {"leace_fast_vs_lib": "allclose 1e-9", "random_fast_vs_lib": "allclose 1e-9",
           "span_lr_vs_full_lr_max_prob_diff": diff}
    STATE.mkdir(parents=True, exist_ok=True)
    (STATE / "selftest.json").write_text(json.dumps(out, indent=1))
    print(out)


def remaining(max_seconds):
    left = BUDGET_SECONDS - budget()["used_seconds"]
    return min(max_seconds, left)


def cmd_calibrate(args):
    path = STATE / "calibration.json"
    cal = json.loads(path.read_text()) if path.exists() else {"grid": GAMMA_GRID, "calibration_seed": CAL_SEED,
                                                               "replicates": 5, "rows": [], "selected_gamma": None}
    if cal["selected_gamma"] is not None or cal.get("exhausted"):
        print("calibration already finished:", cal["selected_gamma"])
        return
    t0 = time.time()
    combos = [(cfg, a) for cfg in ("a", "b") for a in (0, 1)]
    done = {r["gamma"] for r in cal["rows"]}
    with cf.ProcessPoolExecutor(WORKERS) as pool:
        for gamma in GAMMA_GRID:
            if gamma in done:
                continue
            if time.time() - t0 > remaining(args.max_seconds):
                break
            jobs = [(cfg, a, gamma, [CAL_SEED, ci, rep]) for ci, (cfg, a) in enumerate(combos) for rep in range(5)]
            bas = list(pool.map(study_ba_only, jobs))
            row = {"gamma": gamma}
            ok = True
            for ci, (cfg, a) in enumerate(combos):
                m = float(np.mean(bas[ci * 5:(ci + 1) * 5]))
                row[f"config_{cfg}_a{a}_mean_ba"] = m
                ok &= m >= 0.90
            row["all_ge_0.90"] = ok
            cal["rows"].append(row)
            path.write_text(json.dumps(cal, indent=1))
            print(row, flush=True)
            if ok:
                cal["selected_gamma"] = gamma
                break
        else:
            cal["exhausted"] = True
    path.write_text(json.dumps(cal, indent=1))
    b = charge(time.time() - t0, "calibration")
    print("selected gamma:", cal["selected_gamma"], "budget used s:", round(b["used_seconds"]))


def gamma_or_stop():
    cal = json.loads((STATE / "calibration.json").read_text())
    if cal["selected_gamma"] is None:
        sys.exit("no gamma selected by calibration; production simulation is not run (addendum X4-3)")
    return cal["selected_gamma"]


def scenario_list():
    return REQUIRED + OPTIONAL_RHO_HALF + OPTIONAL_A0


def scenario_id(sc):
    return scenario_list().index(sc)


def cmd_timing(args):
    gamma = gamma_or_stop()
    sc = REQUIRED[1]                     # config a, a=1, acc 0.70, rho 1.0
    t0 = time.time()
    with cf.ProcessPoolExecutor(5) as pool:
        res = list(pool.map(replicate, [(*sc, gamma, [RUN_SEED, 900 + scenario_id(sc), r]) for r in range(5)]))
    sc_b = REQUIRED[5]                   # config b, a=1, acc 0.70, rho 1.0
    with cf.ProcessPoolExecutor(5) as pool:
        res_b = list(pool.map(replicate, [(*sc_b, gamma, [RUN_SEED, 900 + scenario_id(sc_b), r]) for r in range(5)]))
    wall = time.time() - t0
    b = charge(wall, "timing (1 scenario x 5 replicates for each configuration; not part of the results)")
    out = {"config_a_seconds_per_replicate": [r["seconds"] for r in res],
           "config_b_seconds_per_replicate": [r["seconds"] for r in res_b], "wall_seconds": wall,
           "budget_used_seconds": b["used_seconds"]}
    (STATE / "timing.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


def cmd_run(args):
    gamma = gamma_or_stop()
    results_path = STATE / "results.jsonl"
    done = set()
    if results_path.exists():
        for line in results_path.read_text().splitlines():
            r = json.loads(line)
            done.add((r["config"], r["a"], r["acc"], r["rho"], r["seed"][2]))
    plan = [(sc, rep) for sc in scenario_list()[:args.scenarios] for rep in range(args.replicates)
            if (sc[0], sc[1], sc[2], sc[3], rep) not in done]
    t0 = time.time()
    limit = remaining(args.max_seconds)
    if limit <= 0:
        sys.exit("60-minute budget exhausted")
    finished = 0
    with cf.ProcessPoolExecutor(WORKERS) as pool, open(results_path, "a") as out:
        futures = {}
        it = iter(plan)
        for _ in range(WORKERS):
            nxt = next(it, None)
            if nxt is None:
                break
            sc, rep = nxt
            futures[pool.submit(replicate, (*sc, gamma, [RUN_SEED, scenario_id(sc), rep]))] = nxt
        while futures:
            doneset, _ = cf.wait(futures, timeout=5, return_when=cf.FIRST_COMPLETED)
            for fut in doneset:
                futures.pop(fut)
                out.write(json.dumps(fut.result()) + "\n")
                out.flush()
                finished += 1
                if time.time() - t0 < limit - 60:
                    nxt = next(it, None)
                    if nxt is not None:
                        sc, rep = nxt
                        futures[pool.submit(replicate, (*sc, gamma, [RUN_SEED, scenario_id(sc), rep]))] = nxt
    b = charge(time.time() - t0, f"run chunk ({finished} replicates)")
    print(f"finished {finished} replicates this chunk; remaining in plan {len(plan) - finished}; "
          f"budget used {b['used_seconds']:.0f}s / {BUDGET_SECONDS}")


def cmd_report(args):
    rows = [json.loads(l) for l in (STATE / "results.jsonl").read_text().splitlines()] if (STATE / "results.jsonl").exists() else []
    cal = json.loads((STATE / "calibration.json").read_text())
    groups = {}
    for r in rows:
        groups.setdefault((r["config"], r["a"], r["acc"], r["rho"]), []).append(r)
    out = []
    for key in scenario_list():
        rs = groups.get(key, [])
        if not rs:
            continue
        passed = [r for r in rs if r["floor_pass"]]
        skilled = [r for r in passed if r["S0"] > 0]
        ratios = [r["ratio_excess_S0"] for r in skilled if r["ratio_excess_S0"] is not None]
        evaluable = len(passed) >= 10
        frac = lambda cond: (f"{np.mean([cond(r) for r in skilled]):.3f}" if evaluable and skilled else "not evaluable")
        out.append({"config": key[0], "a": key[1], "ideal_accuracy": key[2], "rho": key[3], "replicates": len(rs),
                    "floor_pass_n": len(passed), "floor_pass_rate": round(len(passed) / len(rs), 3),
                    "skill_absent_rate": round(np.mean([r["S0"] <= 0 for r in rs]), 3),
                    "material_pseudo_rate": frac(lambda r: r["material_pseudo"]),
                    "material_random_rate": frac(lambda r: r["material_random"]),
                    "control_dependent_rate": frac(lambda r: r["verdict"].startswith("control-dependent")),
                    "excess_over_S0_median": f"{np.median(ratios):.3f}" if ratios else "",
                    "excess_over_S0_p05": f"{np.percentile(ratios, 5):.3f}" if ratios else "",
                    "excess_over_S0_p95": f"{np.percentile(ratios, 95):.3f}" if ratios else "",
                    "incomplete_rate": round(np.mean([r["completeness"] != "COMPLETE" for r in rs]), 3),
                    "study_ba_before_mean": round(np.mean([r["study_ba_before"] for r in rs]), 3),
                    "study_ba_after_mean": round(np.mean([r["study_ba_after"] for r in rs]), 3),
                    "sex_pooled_ba_mean": round(np.mean([r["pooled_ba_sex"] for r in rs]), 3),
                    "random_scale_median": round(np.median([r["random_scale_median"] for r in rs]), 3)})
    if out:
        with open(ART / "b31_causal_design_simulation_v1.csv", "w", newline="") as h:
            w = csv.DictWriter(h, fieldnames=list(out[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(out)
    with open(ART / "b31_causal_design_simulation_calibration_v1.csv", "w", newline="") as h:
        fields = ["gamma", "config_a_a0_mean_ba", "config_a_a1_mean_ba", "config_b_a0_mean_ba", "config_b_a1_mean_ba",
                  "all_ge_0.90", "selected", "calibration_seed", "replicates_per_combination"]
        w = csv.DictWriter(h, fieldnames=fields, lineterminator="\n")
        w.writeheader()
        for r in cal["rows"]:
            w.writerow({**r, "selected": r["gamma"] == cal["selected_gamma"], "calibration_seed": cal["calibration_seed"],
                        "replicates_per_combination": cal["replicates"]})
    print(json.dumps(out, indent=1))
    print("budget:", json.dumps(budget(), indent=1))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("cmd", choices=["selftest", "calibrate", "timing", "run", "report"])
    parser.add_argument("--max-seconds", type=float, default=540)
    parser.add_argument("--replicates", type=int, default=30)
    parser.add_argument("--scenarios", type=int, default=len(REQUIRED))
    args = parser.parse_args(argv)
    if args.max_seconds > 570:
        sys.exit("--max-seconds must be <= 570 (foreground chunks only)")
    {"selftest": cmd_selftest, "calibrate": cmd_calibrate, "timing": cmd_timing, "run": cmd_run,
     "report": cmd_report}[args.cmd](args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
