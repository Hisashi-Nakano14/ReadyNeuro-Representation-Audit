#!/usr/bin/env python
"""Final pre-embedding freeze of the b31 primary v1 cohort: run rule, clip rule, immutable raw.

Metadata-only rule refinement, decided before any model output exists. No encoder, no inference.

Run rule v2 (replaces the plain lexicographic v1 rule):
  among a subject's stored ``rest_plain`` runs, take the first by
  (session key, BIDS run entity [lexicographic, unchanged from v1], filename), where session key is
    0. no session entity
    1. pure-digit session id      -> numeric ascending        (e.g. ses-824 < ses-3004)
    2. non-numeric id whose order is stated in study metadata  -> that order (SEMANTIC_SESSION_ORDER)
    3. any other non-numeric id   -> lexicographic
ds005405 (ketone / glucose days): pre- vs post-intervention runs are not identifiable from the
allowed metadata, so the study leaves the primary cohort and is kept as sensitivity-only.

Clip rule: candidate blocks start at 0, 16, 32, ...; M = n_frames // 16. For K <= M blocks the
k-th selected block (k = 0..K-1) is round_half_up(k * (M - 1) / (K - 1)), computed in exact integer
arithmetic as (2k(M-1) + (K-1)) // (2(K-1)). It is 0 for k = 0 and M-1 for k = K-1, strictly
increasing (spacing (M-1)/(K-1) >= 1), and depends only on (M, K). Frames [16b, 16b+16) per block;
end_frame is exclusive. Trailing frames beyond 16M are never used.

    uv run --no-sync python scripts/b31_primary_v1_freeze.py            # build + verify + chmod a-w
"""

from __future__ import annotations

import collections
import csv
import datetime as dt
import hashlib
import importlib.util
import json
import os
import stat
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
SHARDS = Path("/data1/test/readyneuro/raw/b31_primary_v1/shards")
CACHE = Path("/data1/test/readyneuro/sources/openneuro_sidecars")
BLOCK = 16
K_PRIMARY, K_SENS = 18, 16
EXCLUDED_FROM_PRIMARY = {
    "ds005405": ("pre-/post-intervention rest not uniquely identifiable: README states fasted scans immediately "
                 "before and after a ketone bolus (Day 1) or glucose bolus (Day 2), but no allowed source maps "
                 "run-1/run-2 to pre/post (sidecars lack AcquisitionTime/SeriesNumber, no scans.tsv, shard 'phase' "
                 "is the builder's sorted index)"),
}
# Order stated in study metadata. ds005405 README: ketone bolus on Day 1, glucose bolus on Day 2
# (session names bhb = D-beta-hydroxybutyrate, glc = glucose). Used only for the sensitivity record.
SEMANTIC_SESSION_ORDER = {"ds005405": ["ses-bhb", "ses-glc"]}
OUTPUTS = {
    "runs": ART / "b31_primary_v1_final_runs.csv",
    "clips": ART / "b31_primary_v1_final_clips.csv",
    "clips16": ART / "b31_primary_v1_final_clips_k16.csv",
    "checks": ART / "b31_primary_v1_freeze_checks.json",
    "summary": ART / "b31_primary_v1_freeze_summary.md",
}

_spec = importlib.util.spec_from_file_location("tca", REPO / "scripts/b31_task_control_audit.py")
tca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tca)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1 << 24):
            digest.update(block)
    return digest.hexdigest()


def session_key(study: str, session: str) -> tuple:
    if not session:
        return (0, 0, "")
    sid = session.removeprefix("ses-")
    if sid.isdigit():
        return (1, int(sid), session)
    order = SEMANTIC_SESSION_ORDER.get(study)
    if order and session in order:
        return (2, order.index(session), session)
    return (3, 0, session)


def run_rule_v2(study: str, runs: list[dict]) -> dict | None:
    eligible = [r for r in runs if r["rest_class"] == "rest_plain"]
    if not eligible:
        return None
    return min(eligible, key=lambda r: (session_key(study, r["session"]), r["bids_run"], r["bids_filename"]))


def run_rule_v2_numeric_runs(study: str, runs: list[dict]) -> dict | None:
    """Counterfactual only: v2 with pure-digit run entities compared numerically (not adopted)."""
    eligible = [r for r in runs if r["rest_class"] == "rest_plain"]
    if not eligible:
        return None
    run_key = lambda r: (0, int(r["bids_run"]), "") if r["bids_run"].isdigit() else (1, 0, r["bids_run"])
    return min(eligible, key=lambda r: (session_key(study, r["session"]), run_key(r), r["bids_filename"]))


def even_blocks(m: int, k: int) -> list[int]:
    if k < 1 or m < k:
        raise ValueError(f"need 1 <= K <= M, got K={k}, M={m}")
    if k == 1:
        return [0]
    return [(2 * i * (m - 1) + (k - 1)) // (2 * (k - 1)) for i in range(k)]


def main() -> int:
    own = {p.name for p in OUTPUTS.values()}
    protected_before = {p.name: sha256_file(p) for p in sorted(ART.iterdir()) if p.is_file() and p.name not in own}
    checks: list[tuple[str, bool, object]] = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok), detail))

    state = json.loads((ART / "b31_primary_v1_state.json").read_text())
    selected = list(csv.DictReader(open(ART / "b31_primary_v1_selected_subjects.csv")))
    check("input cohort has 110 subjects", len(selected) == 110, len(selected))

    # ---------------- clip rule self-test ----------------
    selftest = []
    for m in range(1, 200):
        for k in (1, 2, 3, 16, 18):
            if k > m:
                continue
            idx = even_blocks(m, k)
            ok = (len(idx) == k and len(set(idx)) == k and idx == sorted(idx) and idx[0] == 0
                  and (k == 1 or idx[-1] == m - 1) and idx == even_blocks(m, k))
            # Never more than 0.5 block from the ideal fractional position.
            ok &= all(abs(b - (i * (m - 1) / (k - 1) if k > 1 else 0)) <= 0.5 + 1e-9 for i, b in enumerate(idx))
            selftest.append(ok)
    check("even_blocks: exact K, unique, sorted, endpoints, <=0.5 block from ideal, deterministic (M<200)",
          all(selftest), f"{len(selftest)} cases")

    # ---------------- run rule v2 ----------------
    run_rows, clip_rows, clip16_rows, changes, counterfactual = [], [], [], [], []
    for s in selected:
        subj = state["subjects"][s["shard"]]
        study = s["study_id"]
        chosen = run_rule_v2(study, subj["runs"])
        alt = run_rule_v2_numeric_runs(study, subj["runs"])
        if alt["run_key"] != chosen["run_key"]:
            counterfactual.append((s["shard"], chosen["run_key"], alt["run_key"]))
        changed = chosen["run_key"] != s["selected_run_key"]
        if changed:
            prev = next(r for r in subj["runs"] if r["run_key"] == s["selected_run_key"])
            changes.append({"study": study, "subject": s["subject_id"], "v1_run": s["selected_run_key"],
                            "v1_session": prev["session"], "v2_run": chosen["run_key"], "v2_session": chosen["session"]})
        sidecar, source = tca.resolve_sidecar(CACHE, tca.sidecar_keys(chosen["source_uri"], chosen["bids_task_label"]),
                                              False)
        sidecar = sidecar or {}
        frames = int(chosen["stored_frames"])
        m = frames // BLOCK
        primary = study not in EXCLUDED_FROM_PRIMARY
        sessions = sorted({r["session"] for r in subj["runs"] if r["session"]}, key=lambda x: session_key(study, x))
        flags = [f for f in (
            "multi_session_study" if s["study_multi_session"] == "yes" else "",
            "subject_has_multiple_sessions" if len(sessions) > 1 else "",
            f"nonordinal_session_labels:{s['study_nonordinal_session_labels_flag']}" if s["study_nonordinal_session_labels_flag"] else "",
            "intervention_sessions(ketone/glucose)" if study == "ds005405" else "",
            "session_changed_by_v2_rule" if changed else "",
            s["known_sibling_collection_flag"],
            "scanner_unknown" if not (sidecar.get("Manufacturer") or sidecar.get("ManufacturersModelName")) else "",
            "eyes_condition_unknown" if study != "ds000221" else "eyes_open_per_sidecar",
        ) if f]
        run_rows.append({
            "study": study, "subject": s["subject_id"], "shard": s["shard"],
            "cohort": "primary" if primary else "sensitivity_only",
            "exclusion_reason": EXCLUDED_FROM_PRIMARY.get(study, ""),
            "ranking_sha256": s["ranking_sha256"], "rank_within_study": s["rank_within_study"],
            "run_key": chosen["run_key"], "session": chosen["session"], "bids_run": chosen["bids_run"],
            "bids_filename": chosen["bids_filename"], "source_uri": chosen["source_uri"],
            "task_label": chosen["bids_task_label"], "rest_class": chosen["rest_class"],
            "TaskName": sidecar.get("TaskName"), "subject_sessions_with_any_run": ";".join(sessions),
            "original_tr_s": chosen["tr_acq_manifest"], "sidecar_tr_s": sidecar.get("RepetitionTime"),
            "resampled_tr_s": chosen["json_tr"], "frames": frames, "candidate_blocks_M": m,
            "k18_ok": "yes" if m >= K_PRIMARY else "no", "k16_ok": "yes" if m >= K_SENS else "no",
            "cortical_patches": s["cortical_patches"], "n_cortical_voxels": s["n_cortical_voxels"],
            "scanner_manufacturer": sidecar.get("Manufacturer"), "scanner_model": sidecar.get("ManufacturersModelName"),
            "field_strength": sidecar.get("MagneticFieldStrength"),
            "v1_run_key": s["selected_run_key"], "run_changed_v1_to_v2": "yes" if changed else "no",
            "flags": ";".join(flags),
            "shard_sha256": state["downloads"][s["shard"]]["sha256_local"],
        })
        for k, rows in ((K_PRIMARY, clip_rows), (K_SENS, clip16_rows)):
            if m < k:
                continue
            for i, b in enumerate(even_blocks(m, k)):
                rows.append({"study": study, "subject": s["subject_id"], "shard": s["shard"],
                             "cohort": run_rows[-1]["cohort"], "run_key": chosen["run_key"], "K": k,
                             "clip_index": i, "block_index": b, "candidate_blocks_M": m,
                             "start_frame": b * BLOCK, "end_frame": b * BLOCK + BLOCK,
                             "end_frame_inclusive": b * BLOCK + BLOCK - 1})

    for path, rows in ((OUTPUTS["runs"], run_rows), (OUTPUTS["clips"], clip_rows), (OUTPUTS["clips16"], clip16_rows)):
        with open(path, "w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    prim = [r for r in run_rows if r["cohort"] == "primary"]
    per_study = collections.Counter(r["study"] for r in prim)
    check("primary: 21 studies x 5 subjects", len(per_study) == 21 and set(per_study.values()) == {5}, dict(per_study))
    check("every final run is rest_plain", all(r["rest_class"] == "rest_plain" for r in run_rows))
    check("K=18 feasible for all 110 subjects", all(r["k18_ok"] == "yes" for r in run_rows),
          min(r["candidate_blocks_M"] for r in run_rows))
    check("K=16 feasible for all 110 subjects", all(r["k16_ok"] == "yes" for r in run_rows))
    for k, rows in ((K_PRIMARY, clip_rows), (K_SENS, clip16_rows)):
        by = collections.defaultdict(list)
        for c in rows:
            by[c["shard"]].append(c)
        check(f"K={k}: exactly K unique in-range blocks per subject, clip_index 0..K-1",
              len(by) == 110 and all(
                  sorted(c["clip_index"] for c in cs) == list(range(k))
                  and len({c["block_index"] for c in cs}) == k
                  and all(0 <= c["block_index"] < c["candidate_blocks_M"] and c["end_frame"] <= int(
                      next(r for r in run_rows if r["shard"] == sh)["frames"]) for c in cs)
                  for sh, cs in by.items()))
    d4884 = [c for c in changes if c["study"] == "ds004884"]
    check("ds004884 sub-M2072 now uses ses-824", any(c["subject"] == "sub-M2072" and c["v2_session"] == "ses-824"
                                                    for c in d4884), d4884)
    check("only ds004884 runs changed between v1 and v2", all(c["study"] == "ds004884" for c in changes), changes)

    # ---------------- immutable raw freeze ----------------
    tars = sorted(SHARDS.glob("*.tar"))
    parts = sorted(SHARDS.glob("*.part"))
    expected = {s["shard"] for s in selected}
    check("110 tar files present and exactly the cohort", {p.stem for p in tars} == expected, len(tars))
    check("no .part files", not parts, [p.name for p in parts])
    recorded = {sh: state["downloads"][sh] for sh in expected}
    pre_hash = {p.stem: sha256_file(p) for p in tars}
    check("sha256 (recomputed) == sha256 recorded at download, all 110",
          all(pre_hash[sh] == recorded[sh]["sha256_local"] for sh in expected))
    check("local size == remote size == recorded, all 110",
          all((SHARDS / f"{sh}.tar").stat().st_size == recorded[sh]["local_bytes"] == recorded[sh]["remote_bytes"]
              for sh in expected))
    check("ETag verified at download (multipart match), all 110",
          all(str(recorded[sh].get("etag_check", "")).startswith("multipart match") for sh in expected),
          collections.Counter(str(recorded[sh].get("etag_check")) for sh in expected))
    protected_mid = {p.name: sha256_file(p) for p in sorted(ART.iterdir()) if p.is_file() and p.name not in own}
    check("existing artifacts unchanged before chmod", protected_before == protected_mid)

    failed_so_far = [c for c in checks if not c[1]]
    if failed_so_far:
        print("refusing to chmod: checks failed", failed_so_far)
    else:
        for p in tars:
            mode = p.stat().st_mode
            p.chmod(mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))
    post_hash = {p.stem: sha256_file(p) for p in tars}
    check("all 110 tars read-only (no write bit for u/g/o)",
          all(not (p.stat().st_mode & (stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH)) for p in tars))
    check("shard directory still writable", os.access(SHARDS, os.W_OK) and os.access(SHARDS.parent, os.W_OK))
    check("sha256 unchanged after chmod", pre_hash == post_hash)
    protected_after = {p.name: sha256_file(p) for p in sorted(ART.iterdir()) if p.is_file() and p.name not in own}
    check("existing artifacts unchanged at end", protected_before == protected_after, len(protected_before))

    clips_by_cohort = collections.Counter((c["cohort"], c["K"]) for c in clip_rows + clip16_rows)
    payload = {
        "generated": dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        "repo_commit": os.popen(f"git -C {REPO} rev-parse HEAD").read().strip(),
        "rule_refinement": "metadata-only, before any embedding/model output exists",
        "run_rule_v2": "first rest_plain run by (session key [none < numeric < metadata-stated order < "
                       "lexicographic], BIDS run entity lexicographic, filename)",
        "semantic_session_order": SEMANTIC_SESSION_ORDER,
        "excluded_from_primary": EXCLUDED_FROM_PRIMARY,
        "clip_rule": "blocks at 16*b; b_k = (2k(M-1) + (K-1)) // (2(K-1)), k=0..K-1 (round half up of k(M-1)/(K-1)); "
                     "end_frame exclusive",
        "K_primary": K_PRIMARY, "K_sensitivity": K_SENS,
        "checks": [(n, ok, d) for n, ok, d in checks],
        "run_changes_v1_to_v2": changes,
        "counterfactual_numeric_run_entity_changes": counterfactual,
        "primary_studies": len(per_study), "primary_subjects": len(prim),
        "sensitivity_only_subjects": len(run_rows) - len(prim),
        "clip_counts": {f"{c}_K{k}": n for (c, k), n in sorted(clips_by_cohort.items())},
        "frames_primary": {"min": min(int(r["frames"]) for r in prim), "max": max(int(r["frames"]) for r in prim)},
        "M_primary": {"min": min(r["candidate_blocks_M"] for r in prim), "max": max(r["candidate_blocks_M"] for r in prim)},
        "raw": {"tars": len(tars), "bytes": sum(p.stat().st_size for p in tars),
                "modes": collections.Counter(oct(p.stat().st_mode & 0o777) for p in tars),
                "dir_mode": oct(SHARDS.stat().st_mode & 0o777)},
        "shard_sha256": post_hash,
        "protected_sha256": protected_before,
    }
    OUTPUTS["checks"].write_text(json.dumps(payload, indent=1, default=str))
    failed = [c for c in checks if not c[1]]
    print(f"{len(checks)} checks, {len(failed)} failed")
    for n, ok, d in checks:
        print(("PASS " if ok else "FAIL ") + n + (f"  [{d}]" if (not ok) or isinstance(d, (int, str)) and d != "" else ""))
    print(json.dumps({k: payload[k] for k in ("run_changes_v1_to_v2", "counterfactual_numeric_run_entity_changes",
                                              "primary_studies", "primary_subjects", "sensitivity_only_subjects",
                                              "clip_counts", "frames_primary", "M_primary", "raw")}, indent=1,
                     default=str))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
