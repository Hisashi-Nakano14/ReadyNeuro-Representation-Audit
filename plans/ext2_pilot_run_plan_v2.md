# EXT2 pilot v2: run plan

- Created 2026-12-08 by CC (instruction `artifacts/CC_instruction_ext2_pilot_prelaunch_fix_v1.md`, D5).
  - This replaces `artifacts/ext2_pilot_run_plan_v1.md`, which is kept.
  - **Do not use the v1 command.**
  - **The user starts the run.** CC does not start it, restart it, or work around a stop.
- Criteria: `artifacts/ext2_pilot_criteria_v2.md` and `artifacts/ext2_pilot_metric_definitions_v2.md` (tag `ext2-pilot-criteria-v2`; DigiCert 2026-12-08 03:51:05 GMT). Only K1 differs from v1.
- Builder change: `artifacts/ext2_builder_patch_v1.md` (tag `ext2-builder-patch-v1`, unchanged).
- Scripts:
  - `scripts/ext2_pilot_v2.py` (orchestrator; `.venv`).
  - `scripts/ext2_pilot_build_v2.py` (builder side; ReadyNeuro build venv).
  - The v1 scripts are kept but not used.
- Tests:
  - `artifacts/ext2_k1_v2_test_v1.json` (K1 v2 cases on synthetic shards).
  - `artifacts/ext2_pilot_rehearsal_v2.json` (all stages, synthetic).
  - `artifacts/ext2_builder_patch_test_v1_rerun_prelaunch_fix_v1.json` (A4 T1–T5 at the current HEAD).

What changed from v1 (stages, times, memory limits and threads are otherwise the same):

| item | v1 | v2 |
|---|---|---|
| root | `/data1/test/readyneuro/ext2/pilot_v1/` | `/data1/test/readyneuro/ext2/pilot_v2/` |
| console log | `ext2_pilot_v1_console.log` | `ext2_pilot_v2_console.log` |
| required tags | criteria-v1, builder-patch-v1, prep-v1 | criteria-v2, builder-patch-v1, prep-v2 |
| start check | — | the per-build environment equals ext1's `subject_env()`: `CUDA_VISIBLE_DEVICES=""` (CPU), OMP / OPENBLAS / MKL / ITK threads = 1, PATH, TEMPLATEFLOW_HOME, FS_LICENSE |
| noise floor | rebuild ≤ 3 mismatching (sorted by key) | same rule, written as `rebuild_targets()`: the mismatching subjects in ascending key order, the first 3 (all if fewer) |
| K1 in verify | one F over the rebuilt subjects; patch sets must be equal | each rebuilt subject must satisfy (b1) new == rerun bitwise, or (b2) D ≤ 2F and P_D ≤ 2 P_F. Every mismatching subject must have Jaccard ≥ 0.99. The new-vs-rerun bitwise result and maximum difference are recorded, and D and P_D of subjects not rebuilt are reported |
| build record | — | also the thread / device environment each build ran with |

## 1. Launch command (identical to the instruction, section 6)

```sh
tmux new-session -d -s ext2_pilot_v2 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_pilot_v2.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_pilot_v2_console.log"
```

- Without `--i-am-the-user-starting-a-long-job` the script prints this plan and its start checks and exits. In that mode it writes no file and no log, so it is safe to run first to see the checks.
- At the start, the script refuses to run unless all of these hold:
  - The tags `ext2-pilot-criteria-v2`, `ext2-builder-patch-v1` and `ext2-pilot-prep-v2` exist.
  - The changed builder is at commit `30808f3`, and both kernels have the recorded sha256.
  - All 9 ext1 shards, raw directories and the 4 weight files are present.
  - `/data1` has at least 400 GB free.
  - GPU 0 is visible with less than 8 GiB in use.
  - No `ext2-pilot-*` scope is running.
  - The per-build environment (threads, device, tools) equals ext1's `subject_env()`.
  - A memory-limited user scope can be created.
  - No other pilot process holds `<root>/pilot.lock`.
- Root: `/data1/test/readyneuro/ext2/pilot_v2/` (created by the run).

## 2. Stages, expected time, memory limit

Each stage runs in its own user scope:

```
systemd-run --user --scope -p MemoryMax=<limit> -p MemorySwapMax=0
```

A small wrapper inside the scope records the scope's `memory.peak`, `memory.max` and `memory.events` (including `oom_kill`) to `<root>/scopes/<unit>.json`. The two build levels run together in one scope.

| stage | what | expected time | MemoryMax | basis of the limit |
|---|---|---|---:|---|
| build (rigid_regress + affine) | 9 subjects × 2 levels = 18 builds, 8 in parallel (1 thread each), longest first, ReadyNeuro build venv, CPU | **about 125 min** (simulated makespan 124 min with ext1's per-subject times; about 150 min if affine is 20% slower). The two longest subjects take about 101–103 min each | 180 GiB | ext1 pipeline pilot: one subject peaks at 13.6–19.2 GB (SynthSeg 15.2 GB per process). 8 × 19.2 GB = 154 GB (143 GiB) plus page cache. The machine has 251 GB; about 13 GB is in use by the desktop, so about 58 GB is left for the system |
| noise_floor | K1(a): compares the 9 rigid_regress shards with ext1's. If any differ, the first 3 mismatching subjects in ascending key order (all if fewer) are rebuilt with the unchanged builder (same threads and device as ext1), 3 in parallel | **about 1 min** if all 9 are bitwise identical. **Up to about 105 min** if a long subject must be rebuilt | 72 GiB | 3 × 19.2 GB = 58 GB (54 GiB) plus margin |
| select_affine | ext1's frozen selection (`ext1_analysis_v4.select_subjects`, cohort ext1, ext1 ranking hash) on the 9 affine shards | about 1 min | 12 GiB | 9 shards are streamed one at a time; their page cache is released |
| extract | GPU 0, fp16 autocast, the frozen extraction. Affine: 22373h seed42, random-init 101, hcpya-native seed42, hcpya-mni seed42. rigid_regress: 22373h seed42 | about 6 min | 48 GiB | Host memory is the model (1.2 GB) plus one shard at a time. The limit is generous |
| features | D2, Q1 (frozen generator) and dense-baseline candidates (6³/12³/24³ means and SDs). Computed for the affine shards and the existing ext1 rigid shards of the same 9 | about 2 min | 12 GiB | One shard at a time |
| verify | geometry (K2, K5, overlays) and K1 (v2)–K6 → `verify/pilot_metrics.json` | about 3 min; up to about 10 min if K1 (b) must be computed (patch-level comparisons of up to 9 + 6 shard pairs) | 24 GiB | The geometry reads the kept scratch images (3D) one subject at a time. K1(b) decodes two shards at once |
| **total** | | **about 2.3 h** if all 9 rigid_regress shards are bitwise identical to ext1's. **Up to about 4.1 h** if long subjects must be rebuilt for the noise floor | | |

Concurrency and threads:
- Builds use 8 processes × 1 thread (`OMP/OPENBLAS/MKL/ITK` = 1), with `CUDA_VISIBLE_DEVICES=""`.
- select, features and verify use 8 threads, with `CUDA_VISIBLE_DEVICES=""`.
- extract uses `CUDA_VISIBLE_DEVICES=0`, `CUDA_DEVICE_ORDER=PCI_BUS_ID` and `HF_HUB_OFFLINE=1`.

Disk:
- The kept scratch of 18 builds is about 180–230 GB (A3).
- Shards are about 10 GB.
- The noise floor, if it runs, adds up to about 30 GB.
- `/data1` free now: 1.12 TB.

## 3. Build command lines (dry run on the real configuration, 2026-12-08)

`scripts/ext2_pilot_build_v2.py dry-run` was run on the real configuration. It writes nothing, reads raw headers and sidecars only, and never opens `participants.tsv`.

The output is `artifacts/ext2_pilot_dryrun_v2.json`. It is identical to the v1 dry-run (`artifacts/ext2_pilot_dryrun_v1.json`) except for the root and script names.
- All 9 work items have meta `{"accession": <study>}` only.
- Each item's run list equals the run list stored in that subject's ext1 shard (9/9).

Per build (the build stage starts one of these per subject and level):

```
/data1/test/readyneuro/tools/ext1/readyneuro_venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_pilot_build_v2.py build-one --config /data1/test/readyneuro/ext2/pilot_v2/pilot_config.json --level <rigid_regress|affine|noise_floor> --key <key>
```

The kernel's registration commands:

| level | builder | deliverable space | T1 → template | mean EPI → T1 |
|---|---|---|---|---|
| rigid_regress | ReadyNeuro_ext2_v1 (30808f3) | native | `mri_synthmorph register -m rigid -j 1 -t <work>/t1_to_mni.lta <work>/t1_brain.nii.gz <template brain>` | `mri_synthmorph register -m rigid -j 1 -t <work>/epi2t1_00.lta <work>/moco00_mean_reg.nii.gz <work>/t1_brain.nii.gz` |
| affine | ReadyNeuro_ext2_v1 (30808f3) | MNI152NLin2009cAsym_affine | `mri_synthmorph register -m affine -j 1 -t <work>/t1_to_mni.lta <work>/t1_brain.nii.gz <template brain>` | same as above (rigid) |
| noise_floor | ReadyNeuro (23ddb77, unchanged) | native | `mri_synthmorph register -m rigid ...` (as rigid_regress) | same |

Each registration is followed by `lta_convert --inlta <lta> --outfsl <mat> --src <moving> --trg <fixed>`.

Builder configuration overrides (per subject):
- `results_dir` = `<root>/<level>/work/<key>/results`.
- `scratch` = `<root>/<level>/work/<key>/scratch`.
- `pretrain_root` = `<root>/<level>/shards`.
- `workers` = 1, `stage_ahead` = 1, `batch_workers` = 1, `download_workers` = 2.
- `spaces` = [the level's space].
- rigid_regress and affine also set `t1_to_template_model` (rigid / affine) and `transform_dir` = `<root>/<level>/transforms`.

Pilot subjects (n runs; acquisition TRs):

| subject | runs | TRs |
|---|---:|---|
| ds004665__1031 | 1 | 2.0 |
| ds008507__12 | 11 | 0.8, 1.2 |
| ds008557__21 | 9 | 2.0 |
| ds008579__20461 | 3 | 0.5, 3.0 |
| ds008765__YA005 | 8 | 2.0 |
| ds008844__9045 | 10 | 2.0 |
| ds008919__037 | 1 | 1.075 |
| ds008985__9059 | 16 | 2.0 |
| ds009062__027 | 7 | 2.0 |

## 4. Watching progress

```sh
cat /data1/test/readyneuro/ext2/pilot_v2/PILOT_STATUS.json          # status, current_stage, per-stage result / times / memory peak
cat /data1/test/readyneuro/ext2/pilot_v2/BUILD_PROGRESS.json        # during the builds: done / running / failed
cat /data1/test/readyneuro/ext2/pilot_v2/build_status.csv           # one line per finished build (seconds, error)
tail -f /data1/test/readyneuro/ext2/logs/ext2_pilot_v2_console.log  # console
tmux attach -t ext2_pilot_v2                                        # (Ctrl-b d to leave it running)
```

## 5. When it ends

- `/data1/test/readyneuro/ext2/pilot_v2/PILOT_COMPLETE.json` appears. It lists each stage's result, times and memory peak, and every scope with its `oom_kill`.
- `PILOT_STATUS.json` shows `"status": "complete"`.
- The metrics are in `/data1/test/readyneuro/ext2/pilot_v2/verify/pilot_metrics.json`.
- The overlays are in `verify/overlays/<key>_rigid_top_affine_bottom.png`.
- The user then tells CC that the pilot has finished, and CC does Part 2 (B1–B5).

## 6. When it stops

`PILOT_STATUS.json` shows:
- `"status": "stopped"`.
- `"stopped_at_stage"`.
- `"reason"`: the return codes, the stage log, and the error lines from its tail.

Files to look at:

| file | contents |
|---|---|
| `<root>/PILOT_STATUS.json` | where and why it stopped |
| `<root>/logs/<stage>.log` | the stage's own output (traceback) |
| `<root>/logs/ext2_pilot_v2.log` | the orchestrator's log |
| `<root>/scopes/<unit>.json` | the scope's `memory.peak` / `memory.max` / `memory.events` (`oom_kill` > 0 means the memory limit was hit) |
| `<root>/build_status.csv`, `<root>/BUILD_PROGRESS.json` | which builds failed |
| `<root>/<level>/logs/<key>.log`, `<root>/<level>/build_records/<key>.json` | one build's log and record |
| `/data1/test/readyneuro/ext2/logs/ext2_pilot_v2_console.log` | everything printed |

- Partial outputs are never deleted. The same launch command resumes the run:
  - Finished stages and finished subjects are skipped.
  - Incomplete outputs are moved aside with a time stamp (`.incomplete_<time>`).
- Per the instruction (section 4), CC does not restart or work around a stop. CC reports the stage and the reason, and stops.
