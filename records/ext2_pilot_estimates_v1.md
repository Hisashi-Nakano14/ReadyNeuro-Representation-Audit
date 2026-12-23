# EXT2 pilot v1, A8: estimates

- Created 2026-12-08 by CC (instruction A8).
- Numbers come from `scripts/ext2_pilot_estimates_v1.py` → `artifacts/ext2_pilot_estimates_v1.json`.
- The inputs are file sizes, ext1's status csv and logs. No image was read and nothing was fetched.
- These are estimates before the pilot. The pilot measures:
  - The time ratio affine / ext1 (verify → `report_only.extrapolation`).
  - The memory per build (`build_records/<key>.json`, `max_child_rss_gib`; scope `memory.peak`).
  - The shard size ratio affine / rigid (K6(b)).

## 1. ext1 preprocessing actuals

| quantity | value | source |
|---|---|---|
| parallel processes | **12** × 1 thread | `/data1/test/readyneuro/ext1/logs/ext1_preprocess_v1.log`, line 3 |
| concurrency in the status csv | 12 builds at once for 37.8 h of the 50.2 h | status csv (start = end − seconds) |
| wall-clock | **50.2 h** (2026-12-01 22:18 → 2026-12-04 00:27, including the automatic retry of 33 subjects) | `preprocess_status.csv` |
| rows | 714 (648 ok, 66 failed: 33 subjects × 2 attempts) | same |
| process time, ok | 562.8 h | same |
| process time, failed | 30.3 h | same |
| per subject (648 ok), minutes | median **45.2**, mean 52.1, p90 102.1, min 4.9, max 106.0 | same |
| packing efficiency | 0.985 = (562.8 + 30.3) / 12 / 50.2 | — |
| peak RSS per process | **not recorded in the full ext1 run.** ext1 pipeline pilot: one process peaks at 15.2 GB (SynthSeg); one subject peaks at 13.6–19.2 GB | `artifacts/ext1_pipeline_pilot_result_v1.md` line 57 |

**Correction.** The process count was **12**, not 10.
- The EXT2 feasibility report (`artifacts/ext2_feasibility_report_v1.md`, lines 252 and 265) says "10 process". So did CC's working notes.
- The log shows a first start with 10 processes (line 1). It was replaced about 1 minute later by a start with 12 (line 3).
- Only the 12-process start continued: its 5-minute wait lines follow. The status csv agrees: mostly 12 builds at once, and 593.1 h / 12 = 49.4 h ≈ 50.2 h wall.
- The feasibility report is frozen (tag `ext2-feasibility-v1`) and is not edited. This record carries the correction.

## 2. Production: affine, 648 subjects

Formula: hours = (sum of ext1 seconds of the 648) × r / P / 0.985.
- r is the affine time divided by the ext1 time. The pilot measures r; until then it is assumed to be 1.0 or 1.2.
- P is the number of parallel processes.

| parallel P | r = 1.0 | r = 1.2 | memory (19.2 GB per subject at its peak) |
|---:|---:|---:|---|
| 8 | **71.4 h** (about 3.0 days) | 85.7 h | 154 GB of 251 GB |
| 12 (ext1's count) | **47.6 h** (about 2.0 days) | 57.1 h | 230 GB of 251 GB: no margin if several subjects peak at once |

- ext1's per-subject times were measured with 12 in parallel. With 8, each build may be faster (less contention). With r = 1.0 the 8-parallel figure is therefore on the long side.
- The failures of ext1 (30.3 h) are not counted, because the 648 are the subjects that succeeded.

## 3. ds007857: capacity only (not fetched)

ds007857 raw (feasibility candidate table `artifacts/ext2_feasibility/catalog_rerun_v1/ext1_unseen_candidate_studies_v1.csv`):
- Full snapshot: **91.0 GB**. The builder rule takes all task runs, up to 20, so it approaches the snapshot.
- T1w + rest only: 23.7 GB.
- 300 subjects with a T1w.

ds007857 shards for 2 levels (rigid + affine):

| method | rigid | 2 levels (affine / rigid = 1.0–1.3) |
|---|---:|---:|
| raw × ext1's shard/raw ratio (390.9 / 614.6 = 0.636) | 57.9 GB | **115.8–133.2 GB** |
| upper bound: ext1's shard per subject (0.603 GB) × 300 | 181.0 GB | 361.9–416.2 GB |

The raw-ratio method is the estimate. ds007857 has much less raw per subject than ext1 (0.30 GB vs 0.90 GB), so the per-subject method overstates it.

Total and comparison with `/data1`:

| item | bytes |
|---|---:|
| affine 648 shards (ext1 390.9 GB × 1.0–1.3) | 390.9–508.2 GB |
| embeddings (as ext1: 13 checkpoints + 5 random-init) | 8.8 GB |
| ds007857 raw | 91.0 GB |
| ds007857 shards, 2 levels | 115.8–133.2 GB |
| **total** | **606.5–741.2 GB** (upper bound with the per-subject method: 1,024 GB) |
| `/data1` free now (2026-12-08 11:39) | 1,118.3 GB → **80% = 894.7 GB** |
| after the pilot's kept scratch (about 180–230 GB, if it is kept) | 80% = 710.7–750.7 GB |

- Now: the estimate (606.5–741.2 GB) is within 80% of the free space.
- If the pilot's kept scratch stays on disk, the upper end of the estimate (741.2 GB) can exceed 80% of the free space.
- The per-subject upper bound exceeds it in both cases.
- Transient scratch during production builds (feasibility: "tens to about 250 GB" with 10 in parallel) comes on top. The production plan needs a decision on the pilot's kept scratch (not decided here).
