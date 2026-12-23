#!/usr/bin/env python
"""Production skeleton for the post-hoc descriptive decodability baselines (D1-D3). USER-STARTED ONLY.

Not executed by Claude Code. Refuses to run without --i-am-the-user-starting-a-long-job.
Spec: artifacts/b31_decodability_posthoc_baseline_config_v1.yaml (must be frozen before real use).

  d1     metadata acquisition signatures (no classifier)
  d2     18 simple statistics per subject from frozen K=18 inputs, then the primary probe
  d3     random-init encoders (seeds 101..505): one decode per subject, forwarded through all 5 encoders
  probe  run the pre-registered probe on a [105, F] feature file (call with the probe venv python)
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))
OUT_D2 = Path("/data1/test/readyneuro/baselines/b31_primary_v1/simple_stats")
OUT_D3 = Path("/data1/test/readyneuro/embeddings/b31_primary_v1/random-init")
PROBE_PY = "/data1/test/venvs/b31-probe/bin/python"
GUARD = "--i-am-the-user-starting-a-long-job"


def subjects_and_inputs():
    """Yield (run_row, [(x_np [16,N,216], coord [N,3]) for the K=18 blocks]) from the frozen CSVs."""
    import numpy as np

    from b31_extract_embeddings import SHARDS, frozen_plan
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import ShardReader, build_sampler, standardize_frames

    cfg = parse_config(["--config", str(REPO / "configs/model.yaml")])
    sampler, limit, reader = build_sampler(cfg), cfg.preproc.clip_value, ShardReader()
    runs, k18, _ = frozen_plan()
    for run in runs:
        stream = iter(reader.sample_stream(str(SHARDS / f"{run['shard']}.tar")))
        layout = sampler.build_layout(reader.decode_sample(next(stream)))
        bold = next(d for d in map(reader.decode_sample, stream) if d["__key__"] == run["run_key"])
        frames = bold["bold_values"][layout.bold_rows].T.astype(np.float32)
        patches = layout.bold_grid.gather(standardize_frames(frames))
        coord = layout.bold_centers.astype(np.float32)
        clips = []
        for c in k18[run["shard"]]:
            s, e = int(c["start_frame"]), int(c["end_frame"])
            clips.append((np.clip(patches[s:e], -limit, limit).astype(np.float32), coord))
        yield run, clips


def cmd_d1(args):
    import importlib.util

    import b31_baseline_lib as bl

    spec = importlib.util.spec_from_file_location("tca", REPO / "scripts/b31_task_control_audit.py")
    tca = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tca)
    cache = Path("/data1/test/readyneuro/sources/openneuro_sidecars")
    runs = [r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"]
    meta = {}
    for r in runs:                      # one representative (rank-1) subject per study; record all values seen
        sc, _ = tca.resolve_sidecar(cache, tca.sidecar_keys(r["source_uri"], r["task_label"]), False)
        sc = sc or {}
        meta.setdefault(r["study"], []).append({"RepetitionTime": r["original_tr_s"] or None,
                                                "Manufacturer": sc.get("Manufacturer"),
                                                "ManufacturersModelName": sc.get("ManufacturersModelName"),
                                                "MagneticFieldStrength": sc.get("MagneticFieldStrength")})
    study_meta = {s: v[0] for s, v in meta.items()}
    out = bl.acquisition_signatures(study_meta) | {"within_study_variation": {
        s: len({json.dumps(x, sort_keys=True) for x in v}) for s, v in meta.items()}}
    (ART / "b31_baseline_d1_v1.json").write_text(json.dumps(out, indent=1))


def cmd_d2(args):
    import numpy as np

    import b31_baseline_lib as bl

    OUT_D2.mkdir(parents=True, exist_ok=True)
    rows = []
    for run, clips in subjects_and_inputs():
        path = OUT_D2 / f"{run['shard']}.npy"
        if not path.exists():
            np.save(path, bl.simple_stats_subject(clips))
        rows.append((run["study"], run["subject"], str(path)))
    feats = np.stack([np.load(p) for _, _, p in rows])
    np.save(OUT_D2 / "subject_features.npy", feats)
    with open(OUT_D2 / "subject_order.csv", "w", newline="") as h:
        csv.writer(h).writerows([("study", "subject", "file"), *rows])
    subprocess.run([PROBE_PY, __file__, "probe", "--features", str(OUT_D2 / "subject_features.npy"),
                    "--order", str(OUT_D2 / "subject_order.csv"), "--out", str(ART / "b31_baseline_d2_v1.json"), GUARD],
                   check=True)


def cmd_d3(args):
    import numpy as np
    import torch

    import b31_baseline_lib as bl
    import b31_probe_lib as lib
    from b31_extract_embeddings import load_config, verify_checkpoint
    from fmrifm.config import parse_config

    if os.environ.get("CUDA_VISIBLE_DEVICES") != "1":
        sys.exit("run with CUDA_VISIBLE_DEVICES=1")
    ver = verify_checkpoint(load_config(), "readyneuro-747h/seed42")       # architecture config only
    cfg = parse_config(["--config", ver["config_path"]])
    models, hashes = {}, {}
    for seed in bl.RANDOM_INIT_SEEDS:
        m, h = bl.build_random_init_encoder(cfg, seed)
        models[seed], hashes[seed] = m.to("cuda").eval(), h
        (OUT_D3 / f"seed{seed}").mkdir(parents=True, exist_ok=True)
    (OUT_D3 / "state_dict_sha256.json").write_text(json.dumps(hashes, indent=1))
    for run, clips in subjects_and_inputs():
        for seed, model in models.items():
            path = OUT_D3 / f"seed{seed}" / f"{run['shard']}.npy"
            if path.exists():
                continue
            vecs = []
            for x_np, coord_np in clips:
                x = torch.from_numpy(x_np[None]).cuda()
                coord = torch.from_numpy(coord_np[None]).cuda()
                valid = torch.ones(coord.shape[:2], dtype=torch.bool, device="cuda")
                with torch.inference_mode(), torch.autocast("cuda", dtype=torch.float16):
                    tok = model(x.float(), coord.float(), valid=valid, compute_loss=False)[0]
                vecs.append(lib.pool_clip(tok.float().cpu().numpy())["mean1024"])
            np.save(path, lib.aggregate_subject(np.stack(vecs)))
    for seed in bl.RANDOM_INIT_SEEDS:
        d = OUT_D3 / f"seed{seed}"
        order = [r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"]
        order.sort(key=lambda r: (r["study"], r["subject"]))
        feats = np.stack([np.load(d / f"{r['shard']}.npy") for r in order])
        np.save(d / "subject_features.npy", feats)
        with open(d / "subject_order.csv", "w", newline="") as h:
            csv.writer(h).writerows([("study", "subject", "file"), *[(r["study"], r["subject"], "") for r in order]])
        subprocess.run([PROBE_PY, __file__, "probe", "--features", str(d / "subject_features.npy"),
                        "--order", str(d / "subject_order.csv"), "--out", str(ART / f"b31_baseline_d3_seed{seed}_v1.json"),
                        GUARD], check=True)


def cmd_probe(args):
    import numpy as np

    import b31_probe_lib as lib

    X = np.load(args.features)
    order = [tuple(r[:2]) for r in csv.reader(open(args.order))][1:]
    outer = {(r["study"], r["subject"]): int(r["outer_fold"]) for r in csv.DictReader(open(ART / "b31_probe_outer_folds_v1.csv"))}
    records, chosen = lib.nested_cv(X, order, [s for s, _ in order], outer)
    res = lib.metrics([r.true for r in records], [r.pred for r in records])
    Path(args.out).write_text(json.dumps({"metrics": res, "selected_C": {f: c["C"] for f, c in chosen.items()},
                                          "oof": [r.__dict__ for r in records]}, indent=1, default=str))


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("step", choices=["d1", "d2", "d3", "probe"])
    parser.add_argument("--features")
    parser.add_argument("--order")
    parser.add_argument("--out")
    parser.add_argument(GUARD, dest="guard", action="store_true")
    args = parser.parse_args(argv)
    if not args.guard:
        sys.exit(f"refusing to run: production job; the user starts it with {GUARD}")
    {"d1": cmd_d1, "d2": cmd_d2, "d3": cmd_d3, "probe": cmd_probe}[args.step](args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
