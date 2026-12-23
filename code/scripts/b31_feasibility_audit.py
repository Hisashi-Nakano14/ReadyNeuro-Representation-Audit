#!/usr/bin/env python
"""Pre-download feasibility of a b31 study-decoding evaluation across the readyneuro-* scales.

Metadata only. Reads the previous audit's shard table (read-only) for membership, and the
ReadyNeuro shard manifest for runs, TRs and byte sizes. b31 is treated throughout as a
**subject-disjoint, study-overlapping holdout**, not as out-of-distribution data.

Exposure is reported two ways and never mixed:
* list exposure (primary)  -- shards / unique subjects / listed runs in the training URL list;
* sampler exposure (ESTIMATE) -- what the current loader would draw in 200k x 128 clips if it
  picks shards uniformly with replacement (``PretrainData._sample_segment``). Not observed.

    uv run --no-sync python scripts/b31_feasibility_audit.py
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import gzip
import hashlib
import json
import math
import re
import statistics
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCALES = ["747h", "1520h", "2984h", "5919h", "11837h", "22373h"]
CLAIMED_HOURS = dict(zip(SCALES, [747, 1520, 2984, 5919, 11837, 22373]))
TRAIN_CLIPS = 200_000 * 128
CLIP_FRAMES = 16
VOXELS = 183_000  # make_openneuro_hours_urls.py byte -> hours rule
STABLE_TIERS = [("exact", 0.0), ("le10pct", 0.10), ("le25pct", 0.25), ("le50pct", 0.50)]
DECODE_TIERS = [2, 3, 5, 10, 20]
OPEN_LICENSES = {"CC0", "PDDL", "other: pd"}
PRIMARY_MIN_SUBJECTS = 5


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def task_of(run_label: str) -> str:
    """``func_<task>_<i>`` -> ``<task>`` (the internal label the shard member names use)."""
    return re.sub(r"_\d+$", "", run_label.removeprefix("func_"))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sources", type=Path, default=Path("/data1/test/readyneuro/sources"))
    parser.add_argument("--audit", type=Path, default=REPO / "artifacts/pretraining_membership_audit.csv")
    parser.add_argument("--out", type=Path, default=REPO / "artifacts")
    args = parser.parse_args(argv)

    manifest_path = args.sources / "ReadyNeuro/manifests/openneuro_rebuild_manifest.jsonl.gz"
    outputs = {
        "feasibility": args.out / "b31_evaluation_feasibility.csv",
        "trajectories": args.out / "b31_exposure_trajectories.csv",
        "checks": args.out / "b31_evaluation_feasibility_checks.json",
    }
    previous = sorted(args.out.glob("pretraining_membership_*"))
    previous_hashes = {p.name: sha256(p) for p in previous}

    checks: list[tuple[str, bool, str]] = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok), str(detail)))

    audit = list(csv.DictReader(open(args.audit)))
    with gzip.open(manifest_path, "rt") as handle:
        handle.readline()
        manifest = {(r["batch"], r["shard"]): r for r in map(json.loads, handle)}
    check("audit rows == manifest records", len(audit) == len(manifest), f"{len(audit)} vs {len(manifest)}")
    check("every audit row resolves to a manifest record",
          all((r["batch"], r["shard"]) in manifest for r in audit))

    by_study = collections.defaultdict(list)
    for row in audit:
        by_study[row["accession"]].append(row)

    def subjects(rows):
        return {r["subject_dir"] for r in rows}

    def runs(rows):
        return sum(int(r["n_runs_listed"]) for r in rows)

    def est_hours(rows):
        return sum(int(r["manifest_bytes"]) for r in rows) / VOXELS / 3600

    # Corpus totals per scale, for shares and sampler estimates.
    totals = {}
    for s in SCALES:
        members = [r for r in audit if r[f"train_{s}"] == "yes"]
        totals[s] = dict(
            shards=len(members),
            subjects=len({(r["accession"], r["subject_dir"]) for r in members}),
            runs=runs(members),
            est_hours=est_hours(members),
        )
    # Expected draws of each listed shard (uniform shard resampling; clips per pass from claimed hours).
    lam = {s: TRAIN_CLIPS / (CLAIMED_HOURS[s] * 3600 / CLIP_FRAMES) for s in SCALES}

    # Byte-hours estimator calibrated on the HF subset (sidecar-measured hours, training shards only).
    hf = [r for r in audit if r["in_hf_subset"] == "yes" and float(r["hf_subset_hours"] or 0) > 0]
    ratios = [float(r["byte_estimated_hours"]) / float(r["hf_subset_hours"]) for r in hf]
    q = statistics.quantiles(ratios, n=20)
    calibration = dict(n=len(ratios), median=statistics.median(ratios), p5=q[0], p95=q[-1],
                       min=min(ratios), max=max(ratios),
                       pooled=sum(float(r["byte_estimated_hours"]) for r in hf)
                       / sum(float(r["hf_subset_hours"]) for r in hf))

    feas_rows, traj_rows = [], []
    for acc in sorted(by_study):
        rows = by_study[acc]
        held = [r for r in rows if r["batch"] == "b31"]
        if not held:
            continue
        held_runs = [run for r in held for run in manifest[(r["batch"], r["shard"])]["runs"]]
        train_runs_all = [run for r in rows if r["batch"] != "b31"
                          for run in manifest[(r["batch"], r["shard"])]["runs"]]
        traj = {}
        for s in SCALES:
            members = [r for r in rows if r[f"train_{s}"] == "yes"]
            n_sub = len(subjects(members))
            h = est_hours(members)
            traj[s] = dict(shards=len(members), subjects=n_sub, runs=runs(members), est_hours=h)
            traj_rows.append({
                "accession": acc,
                "scale": s,
                "train_shards": len(members),
                "train_unique_subjects": n_sub,
                "train_runs_listed": runs(members),
                "train_byte_est_hours": round(h, 3),
                "share_of_corpus_subjects": round(n_sub / totals[s]["subjects"], 6),
                "share_of_corpus_byte_est_hours": round(h / totals[s]["est_hours"], 6),
                "EST_sampler_expected_draws_per_listed_shard": round(lam[s], 3),
                "EST_sampler_expected_shards_drawn_at_least_once": round(len(members) * (1 - math.exp(-lam[s])), 3),
                "EST_sampler_expected_clip_draws_of_study": round(TRAIN_CLIPS * h / totals[s]["est_hours"]),
                "basis": "list exposure from training URL list (primary); EST_* = model-based estimate under "
                         "current loader (uniform shard resampling), not observed",
            })
        first = traj["747h"]["subjects"]
        last = traj["22373h"]["subjects"]
        in_all = all(traj[s]["subjects"] > 0 for s in SCALES)
        growth = (last / first - 1) if first else None
        plateau = next((s for s in SCALES if traj[s]["subjects"] == last), None) if in_all else None
        max_step_growth = (max(traj[b]["subjects"] / traj[a]["subjects"] - 1 for a, b in zip(SCALES, SCALES[1:]))
                           if in_all else None)
        stable_tier = "not_in_all_scales"
        if in_all:
            stable_tier = next((name for name, limit in STABLE_TIERS if growth <= limit + 1e-12), "none")
        share_ratio = ((last / totals["22373h"]["subjects"]) / (first / totals["747h"]["subjects"])
                       if first else None)
        hours_share_ratio = ((traj["22373h"]["est_hours"] / totals["22373h"]["est_hours"])
                             / (traj["747h"]["est_hours"] / totals["747h"]["est_hours"]) if first else None)
        info = rows[0]
        public = info["study_withdrawn"] == "no"
        n_held = len(subjects(held))
        primary = (public and in_all and not info["eval_overlap"] and info["study_license"] in OPEN_LICENSES
                   and n_held >= PRIMARY_MIN_SUBJECTS)
        feas_rows.append({
            "accession": acc,
            "study_withdrawn": info["study_withdrawn"],
            "study_license": info["study_license"],
            "eval_overlap": info["eval_overlap"],
            "b31_shards": len(held),
            "b31_unique_subjects": n_held,
            "b31_runs_listed": len(held_runs),
            "b31_runs_per_subject_min": min(int(r["n_runs_listed"]) for r in held),
            "b31_byte_est_hours": round(est_hours(held), 3),
            "b31_manifest_bytes": sum(int(r["manifest_bytes"]) for r in held),
            "b31_tr_acq_values": ";".join(sorted({f"{run['tr_acq']:g}" for run in held_runs if run.get("tr_acq")})),
            "b31_tasks": ";".join(sorted({task_of(run["run"]) for run in held_runs})),
            "train_tr_acq_values_all_batches": ";".join(sorted({f"{run['tr_acq']:g}" for run in train_runs_all
                                                                  if run.get("tr_acq")})),
            "study_in_all_scales_747h_to_22373h": "yes" if in_all else "no",
            "study_first_seen_scale": info["study_first_seen_scale"],
            **{f"train_subjects_{s}": traj[s]["subjects"] for s in SCALES},
            "train_subject_growth_22373h_vs_747h": round(growth, 4) if growth is not None else "",
            "train_subject_fold_22373h_vs_747h": round(last / first, 3) if first else "",
            "max_adjacent_scale_growth": round(max_step_growth, 4) if max_step_growth is not None else "",
            "subject_count_plateau_scale": plateau or "",
            "stable_exposure_tier": stable_tier,
            "subject_share_ratio_22373h_vs_747h": round(share_ratio, 4) if share_ratio else "",
            "byte_hours_share_ratio_22373h_vs_747h": round(hours_share_ratio, 4) if hours_share_ratio else "",
            **{f"decodable_ge{k}": "yes" if n_held >= k else "no" for k in DECODE_TIERS},
            "recommended_primary_decoding_set": "yes" if primary else "no",
            "evidence": "membership: pretraining_membership_audit.csv (train_<scale>); b31 runs/TR/tasks: "
                        "openneuro_rebuild_manifest.jsonl.gz listed runs (stored runs may be fewer)",
        })

    # ---------------- derived summaries ----------------
    public_rows = [r for r in feas_rows if r["study_withdrawn"] == "no"]
    allscale_public = [r for r in public_rows if r["study_in_all_scales_747h_to_22373h"] == "yes"]

    def count_tiers(rs):
        return {f">={k}": sum(r["b31_unique_subjects"] >= k for r in rs) for k in DECODE_TIERS}

    def subj_sum(rs, cap=None):
        return sum(min(r["b31_unique_subjects"], cap) if cap else r["b31_unique_subjects"] for r in rs)

    tiers = {
        "all_b31_studies": count_tiers(feas_rows),
        "public": count_tiers(public_rows),
        "public_in_all_scales": count_tiers(allscale_public),
        "public_in_all_scales_open_license_no_eval_overlap": count_tiers(
            [r for r in allscale_public if r["study_license"] in OPEN_LICENSES and not r["eval_overlap"]]),
    }
    stable_counts = {name: sum(r["stable_exposure_tier"] in [n for n, _ in STABLE_TIERS[: i + 1]]
                               for r in allscale_public)
                     for i, (name, _) in enumerate(STABLE_TIERS)}
    folds = sorted(r["train_subject_fold_22373h_vs_747h"] for r in allscale_public)
    plateau_counts = collections.Counter(r["subject_count_plateau_scale"] for r in allscale_public)
    corpus_fold = totals["22373h"]["subjects"] / totals["747h"]["subjects"]
    primary_rows = [r for r in feas_rows if r["recommended_primary_decoding_set"] == "yes"]
    ge5_public_all = [r for r in allscale_public if r["b31_unique_subjects"] >= PRIMARY_MIN_SUBJECTS]
    ge5_excluded = [(r["accession"], r["study_license"], r["eval_overlap"]) for r in ge5_public_all
                    if r not in primary_rows]
    share_ratios_primary = sorted(r["subject_share_ratio_22373h_vs_747h"] for r in primary_rows)
    folds_primary = sorted(r["train_subject_fold_22373h_vs_747h"] for r in primary_rows)
    # Growth tertiles within the primary set (relative to the corpus-wide fold).
    t1, t2 = statistics.quantiles(folds_primary, n=3)
    for r in feas_rows:
        f = r["train_subject_fold_22373h_vs_747h"]
        r["growth_tertile_within_primary"] = ("" if r not in primary_rows else
                                              "low" if f <= t1 else "mid" if f <= t2 else "high")
    # Heuristic only: primary studies sharing non-rest task labels may come from one project/site,
    # which a study-ID decoder could not separate for reasons unrelated to pretraining.
    rest = {"rest", "restingstate"}
    for r in feas_rows:
        r["possible_sibling_studies_HEURISTIC"] = ""
    for a in primary_rows:
        for b in primary_rows:
            if a is b:
                continue
            ta = set(a["b31_tasks"].lower().split(";")) - rest
            tb = set(b["b31_tasks"].lower().split(";")) - rest
            if ta and tb and len(ta & tb) / len(ta | tb) >= 0.3:
                a["possible_sibling_studies_HEURISTIC"] = ";".join(
                    filter(None, [a["possible_sibling_studies_HEURISTIC"],
                                  f"{b['accession']}(shared tasks {'/'.join(sorted(ta & tb))})"]))
    tr_single = sum(len(r["b31_tr_acq_values"].split(";")) == 1 for r in primary_rows)
    tr_values_primary = collections.Counter(r["b31_tr_acq_values"] for r in primary_rows)

    check("every public b31 study in all scales grows monotonically",
          all(all(r[f"train_subjects_{b}"] >= r[f"train_subjects_{a}"] for a, b in zip(SCALES, SCALES[1:]))
              for r in allscale_public))
    check("previous audit artifacts unchanged by this script",
          all(sha256(args.out / n) == h for n, h in previous_hashes.items()), list(previous_hashes))

    # ---------------- write ----------------
    with open(outputs["feasibility"], "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(feas_rows[0]))
        writer.writeheader()
        writer.writerows(feas_rows)
    with open(outputs["trajectories"], "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(traj_rows[0]))
        writer.writeheader()
        writer.writerows(traj_rows)
    check("previous audit artifacts unchanged after writing",
          all(sha256(args.out / n) == h for n, h in previous_hashes.items()))

    payload = dict(
        generated=dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        inputs={"audit_csv": [str(args.audit), sha256(args.audit)],
                "manifest": [str(manifest_path), sha256(manifest_path)]},
        previous_artifact_sha256=previous_hashes,
        checks=checks,
        corpus_totals=totals, corpus_subject_fold_22373h_vs_747h=corpus_fold,
        sampler_expected_draws_per_listed_shard_EST=lam,
        byte_hours_calibration_vs_hf_sidecar=calibration,
        n_b31_studies=len(feas_rows), n_public=len(public_rows), n_public_all_scales=len(allscale_public),
        decoding_tiers=tiers,
        subjects_in_public_all_scales_by_min=dict(
            {f">={k}": subj_sum([r for r in allscale_public if r["b31_unique_subjects"] >= k]) for k in DECODE_TIERS}),
        stable_exposure_counts_public_all_scales=stable_counts,
        min_fold_public_all_scales=folds[0], fold_quantiles=statistics.quantiles(folds, n=10),
        plateau_scale_counts=plateau_counts,
        primary=dict(n=len(primary_rows), accessions=[r["accession"] for r in primary_rows],
                     subjects=subj_sum(primary_rows), subjects_cap5=subj_sum(primary_rows, 5),
                     bytes_all_b31=sum(r["b31_manifest_bytes"] for r in primary_rows),
                     excluded_from_ge5=ge5_excluded,
                     fold_min=folds_primary[0], fold_max=folds_primary[-1], fold_tertile_cuts=[t1, t2],
                     share_ratio_min=share_ratios_primary[0], share_ratio_max=share_ratios_primary[-1],
                     share_ratio_median=statistics.median(share_ratios_primary),
                     single_tr=tr_single, tr_values=tr_values_primary),
    )
    outputs["checks"].write_text(json.dumps(payload, indent=1, default=str))
    failed = [c for c in checks if not c[1]]
    print(f"{len(checks)} checks, {len(failed)} failed")
    for c in checks:
        print(("PASS " if c[1] else "FAIL ") + c[0] + (f" [{c[2]}]" if c[2] else ""))
    print(json.dumps({k: v for k, v in payload.items() if k not in ("checks", "previous_artifact_sha256")},
                     indent=1, default=str))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
