#!/usr/bin/env python
"""Validate the frozen b31 probe plan against the files it names. Metadata only; no model, no embedding.

    /data1/test/venvs/b31-probe/bin/python scripts/b31_probe_plan_validate.py
"""

from __future__ import annotations

import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b31_probe_lib as lib  # noqa: E402

ART = lib.REPO / "artifacts"
EMBED_ROOT = Path("/data1/test/readyneuro/embeddings/b31_primary_v1")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    cfg = yaml.safe_load((ART / "b31_representation_probe_config_v1.yaml").read_text())
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok), detail))

    files = {"cohort_final_runs": "b31_primary_v1_final_runs.csv", "clips_k18": "b31_primary_v1_final_clips.csv",
             "clips_k16": "b31_primary_v1_final_clips_k16.csv", "freeze_checks": "b31_primary_v1_freeze_checks.json",
             "outer_folds": "b31_probe_outer_folds_v1.csv", "inner_folds": "b31_probe_inner_folds_v1.csv"}
    for key, name in files.items():
        check(f"sha256 {key} matches config", sha256(ART / name) == cfg["freeze_hashes_sha256"][key])
    check("sha256 probe_lib matches config",
          sha256(lib.REPO / "scripts/b31_probe_lib.py") == cfg["freeze_hashes_sha256"]["probe_lib"])
    tag = cfg["pre_model_snapshot"]["git_tag"]
    commit = subprocess.run(["git", "-C", str(lib.REPO), "rev-parse", f"{tag}^{{commit}}"], capture_output=True,
                            text=True).stdout.strip()
    check("pre-model tag resolves to recorded commit", commit == cfg["pre_model_snapshot"]["git_commit"], commit)

    runs = [r for r in csv.DictReader(open(ART / files["cohort_final_runs"])) if r["cohort"] == "primary"]
    keys = [(r["study"], r["subject"]) for r in runs]
    check("primary cohort 21 x 5 = 105", len(keys) == 105 and len({s for s, _ in keys}) == 21)
    outer_rows = list(csv.DictReader(open(ART / files["outer_folds"])))
    regenerated = lib.outer_folds(keys)
    check("outer fold file == deterministic rule", {(r["study"], r["subject"]): int(r["outer_fold"]) for r in outer_rows}
          == regenerated)
    check("outer folds: 21 test (1/study) + 84 train each",
          all(sorted(s for (s, _), f in regenerated.items() if f == k) == sorted({s for s, _ in keys}) for k in range(5)))
    inner_rows = list(csv.DictReader(open(ART / files["inner_folds"])))
    ok = True
    for k in range(5):
        expect = lib.inner_folds(regenerated, k)
        got = {(r["study"], r["subject"]): int(r["inner_fold"]) for r in inner_rows if int(r["outer_fold_held_out"]) == k}
        ok &= expect == got and all(len({s for (s, _), j in got.items() if j == i}) == 21 for i in range(4))
    check("inner fold file == rule; each inner fold 1 subject/study", ok)
    for k, name in ((18, files["clips_k18"]), (16, files["clips_k16"])):
        frames = {r["shard"]: int(r["frames"]) for r in csv.DictReader(open(ART / files["cohort_final_runs"]))}
        clips = {}
        for c in csv.DictReader(open(ART / name)):
            clips.setdefault(c["shard"], []).append((int(c["clip_index"]), int(c["start_frame"]), int(c["end_frame"])))
        check(f"K={k} clip file == frozen clip rule", all([(s, e) for _, s, e in sorted(v)] == lib.clip_frames(frames[sh], k)
                                                       for sh, v in clips.items()) and len(clips) == 110)
    check("C grid == logspace(-4,4,10)", [round(c, 12) for c in cfg["classifier"]["C_grid"]] ==
          [round(c, 12) for c in lib.C_GRID])
    check("representation dims 1024/4096/2048", [cfg["representations"]["primary"]["dim"]] +
          [r["dim"] for r in cfg["representations"]["sensitivity"]] == [1024, 1024, 4096, 2048])
    check("no embedding output exists yet (model-output-free)", not EMBED_ROOT.exists(), str(EMBED_ROOT))
    failed = [c for c in checks if not c[1]]
    for n, ok_, d in checks:
        print(("PASS " if ok_ else "FAIL ") + n + (f"  [{d}]" if d and not ok_ else ""))
    print(f"{len(checks)} checks, {len(failed)} failed")
    out = ART / "b31_representation_probe_validation_v1.json"
    out.write_text(json.dumps({"checks": checks, "config_sha256": sha256(ART / "b31_representation_probe_config_v1.yaml")},
                              indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
