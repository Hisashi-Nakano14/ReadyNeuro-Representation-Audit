# 凍結済みの decodability pilot の Methods 用の事実表（v1）

- 作成日: 2026-11-27
- 1 行に 1 つの事実を書き、根拠のファイルと位置を添えています。推測、解釈、評価は書いていません。根拠が見つからない項目は「不明」としています。
- path は repo `~/CortexMAE-ReadyNeuro` からの相対 path です。`/data1/...` で始まるものは絶対 path です。

## 1. データの取得元と version

| # | 事実 | 根拠（file : 位置） |
|---|---|---|
| 1.1 | pretraining corpus と b31 holdout は ReadyNeuro（`s3://openneuro/v1/openneuro-pretrain-shards-v6*`）。b31 = `openneuro-pretrain-shards-v6-b31/train/native/` | `src/fmrifm/config.py` : `HELD_OUT_URL`；`artifacts/pretraining_membership_summary.md` : §1 |
| 1.2 | shard の manifest は ReadyNeuro の `openneuro_rebuild_manifest.jsonl.gz`（git `23ddb77…`、`_meta.generated` 2026-08-17、30,720 records） | `artifacts/pretraining_membership_checks.json` : `sources` |
| 1.3 | b31 shard は `https://openneuro.sophont.med/v1/<key>` から匿名 HTTPS で取得した。サイズ、multipart ETag、local sha256 で検証済み | `artifacts/b31_primary_v1_acquisition_summary.md` : §2、§3；`artifacts/b31_primary_v1_freeze_checks.json` : `checks` |
| 1.4 | 各 study が使った OpenNeuro の snapshot は、manifest の規則（`sampled` より前の最新の snapshot）による推定。19 study は確定、ds004169 と ds007522 は曖昧 | `artifacts/b31_dataset_license_citation_table_v1.csv` : `snapshot_used_by_rule`、`snapshot_rule_status` |
| 1.5 | ReadyNeuro の builder が実際に読んだ OpenNeuro の version | 不明（URI に version がない。`openneuro_rebuild_manifest.jsonl.gz` の `_meta.version_inference`） |

## 2. b31 cohort の選択

| # | 事実 | 根拠 |
|---|---|---|
| 2.1 | 対象は b31 holdout（subject-disjoint, study-overlapping holdout） | `artifacts/b31_representation_probe_config_v1.yaml` : `b31_framing` |
| 2.2 | rest の判定規則（`rest_plain`、`rest_eyes_open`、`rest_eyes_closed`、`rest_modified`、`not_rest`）は正規表現で定義している | `scripts/b31_task_control_audit.py` : 45〜59 行（`REST_RULES`） |
| 2.3 | primary の候補は、rest_plain の subject が 5 人以上いる 22 study から、AHDC の 2 accession を除いたもの | `artifacts/b31_task_control_checks.json` : `cohorts.B_rest_ge5`；`artifacts/b31_task_control_summary.md` : §5 |
| 2.4 | eligible の条件は、listed された rest_plain の run が 1 本以上あること | `scripts/b31_primary_v1.py` : 14 行、122 行 |
| 2.5 | ranking は `sha256("<study>\|<subject>\|readyneuro-b31-primary-v1")` の昇順で、study ごとに上位 5 人 | `scripts/b31_primary_v1.py` : 55〜56 行；`artifacts/b31_primary_v1_subject_ranking.csv` |
| 2.6 | replacement は 0 件 | `artifacts/b31_primary_v1_replacement_log.csv`；`artifacts/b31_primary_v1_checks.json` : `replacements` |
| 2.7 | ds005405 は、投与の前後を識別できないので primary から除外した（sensitivity 専用） | `scripts/b31_primary_v1_freeze.py` : 44 行（`EXCLUDED_FROM_PRIMARY`）；`artifacts/b31_primary_v1_freeze_summary.md` : §2 |
| 2.8 | primary は 21 study × 5 人 = 105 人 | `artifacts/b31_primary_v1_final_runs.csv` : `cohort`；`artifacts/b31_primary_v1_freeze_checks.json` : `primary_subjects` |

## 3. 前処理

| # | 事実 | 根拠 |
|---|---|---|
| 3.1 | shard の値は int8 × scale を float16 に decode する | `src/fmrifm/pretrain_data.py` : 302 行（`decode_sample`） |
| 3.2 | 皮質灰白質の mask を 6×6×6 の patch に分け、皮質が 10% を超える patch だけを残す | `configs/model.yaml` : 10 行（`patch_size: 6`）、36 行（`patch_valid_fraction_threshold: 0.1`）；`src/fmrifm/pretrain_data.py` : 122 行 |
| 3.3 | patch の中心は、affine による world mm 座標 | `src/fmrifm/pretrain_data.py` : 150 行（`world_coordinates`）、213 行（`build_layout`） |
| 3.4 | frame ごとに皮質 voxel 全体で z-score（選んだ run 全体に適用）し、±3 で clip | `src/fmrifm/pretrain_data.py` : 164 行；`configs/model.yaml` : 35 行（`clip_value: 3.0`）；`artifacts/b31_representation_probe_config_v1.yaml` : `forward.input` |
| 3.5 | voxel ごとの run 内 z-score と 1 秒への resample は ReadyNeuro 側の処理で、resample 後の TR は 1.0 s | `README.md`（Stream samples の節）；`artifacts/b31_primary_v1_final_runs.csv` : `resampled_tr_s` |
| 3.6 | ReadyNeuro の前処理パイプラインの細部（rigid alignment など） | 不明（この解析では読んでいない。原典は ReadyNeuro の `preprocess/openneuro.py`） |

## 4. clip の規則と K

| # | 事実 | 根拠 |
|---|---|---|
| 4.1 | run の選び方は v2：rest_plain の run のうち、(session のキー、BIDS の run、filename) が最初のもの。数値の session は数値順 | `scripts/b31_primary_v1_freeze.py` : 74 行（`session_key`）；`artifacts/b31_primary_v1_freeze_summary.md` : §1 |
| 4.2 | v1 から v2 で変わったのは 1 人（ds004884 の sub-M2072：ses-3004 → ses-824） | `artifacts/b31_primary_v1_freeze_checks.json` : `run_changes_v1_to_v2` |
| 4.3 | 候補 block は 16 frame、M = floor(n_frames/16)、`b_k = (2k(M−1)+(K−1)) // (2(K−1))` | `scripts/b31_primary_v1_freeze.py` : 102 行（`even_blocks`） |
| 4.4 | K は primary 18、sensitivity 16 | `scripts/b31_primary_v1_freeze.py` : 43 行 |
| 4.5 | 凍結した clip の一覧 | `artifacts/b31_primary_v1_final_clips.csv`（K18）、`artifacts/b31_primary_v1_final_clips_k16.csv`（K16） |

## 5. Representation

| # | 事実 | 根拠 |
|---|---|---|
| 5.1 | encoder の出力は clip ごとに `[4, N, 1024]` | `src/fmrifm/encoder.py` : `Encoder.forward` の docstring |
| 5.2 | mean1024 は、有効な token 全体（T と有効な N）の平均 | `scripts/b31_probe_lib.py` : 44 行（`pool_clip`）；`artifacts/b31_representation_probe_config_v1.yaml` : `representations.primary` |
| 5.3 | temporal4096 は、時間 token ごとに N で平均し、時間優先で flatten したもの | 同上 : `representations.sensitivity[1]` |
| 5.4 | meansd2048 は、[mean, SD]（ddof=0）を有効な token 全体で計算したもの | 同上 : `representations.sensitivity[2]` |
| 5.5 | subject の表現は、K 個の clip vector の算術平均（K18 は primary、K16 は sensitivity） | `scripts/b31_probe_lib.py` : 62 行（`aggregate_subject`） |
| 5.6 | forward は eval、inference_mode、fp16 autocast、batch 1、compile なし、valid はすべて True | `artifacts/b31_representation_probe_config_v1.yaml` : `forward` |

## 6. Checkpoint

| # | 事実 | 根拠 |
|---|---|---|
| 6.1 | readyneuro-747h/seed42、sha256 `ad56e8fb…`、step 200000 | `artifacts/b31_representation_probe_config_v1.yaml` : `checkpoints[0]` |
| 6.2 | readyneuro-22373h/seed42、sha256 `a8d0e57e…`、step 200000 | 同上 : `checkpoints[1]` |
| 6.3 | 取得元は `medarc/CortexMAE-ReadyNeuro`、revision `42a31cfb…`。抽出の前後で sha256 を照合した | `artifacts/b31_embedding_extraction_checks_v1.json` : `checks` |

## 7. Probe

| # | 事実 | 根拠 |
|---|---|---|
| 7.1 | 前処理は StandardScaler、model は LogisticRegression（l1_ratio=0、lbfgs、max_iter 10000、tol 1e-6、random_state 0、class_weight なし） | `scripts/b31_probe_lib.py` : 106 行（`make_pipeline`） |
| 7.2 | C の grid は logspace(−4, 4, 10)。inner の balanced accuracy で選び、同点なら最小の C | `scripts/b31_probe_lib.py` : 32 行、120 行 |
| 7.3 | outer は 5-fold。study ごとに `sha256(study\|subject\|b31-probe-fold-v1)` の順で fold 0..4 | `scripts/b31_probe_lib.py` : 30 行、80 行；`artifacts/b31_probe_outer_folds_v1.csv` |
| 7.4 | inner は 4-fold（残りの outer fold） | `scripts/b31_probe_lib.py` : 94 行；`artifacts/b31_probe_inner_folds_v1.csv` |
| 7.5 | primary の指標は、105 人分の pooled OOF の balanced accuracy | `artifacts/b31_representation_probe_config_v1.yaml` : `metrics` |

## 8. 統計

| # | 事実 | 根拠 |
|---|---|---|
| 8.1 | bootstrap は、study で層化した paired subject bootstrap（各 study の中で 5 人を復元抽出、2 checkpoint で同じ index）、10,000 回、seed 271828、percentile 法 | `scripts/b31_probe_lib.py` : 183 行；config : 147〜148 行 |
| 8.2 | permutation は、outer fold の中で subject 単位に label を置換し、nested CV をやり直す。200 回、seed 314159、2 checkpoint で同じ置換列 | `scripts/b31_probe_lib.py` : 207 行；config : 158〜159 行；`artifacts/b31_probe_permutation_results_v1.json` |
| 8.3 | 判定ルール（PASS / NULL / UNSTABLE / FAIL）は、実行前に commit した runner の docstring に書いてある | `scripts/b31_run_probe.py` : 先頭の docstring；git commit `47d9420` |

## 9. Software

| # | 事実 | 根拠 |
|---|---|---|
| 9.1 | Python 3.14.8、torch 2.11.0+cu128、CUDA 12.8、cuDNN 91900、driver 610.57.04、GPU は RTX PRO 6000 Blackwell Max-Q | `artifacts/b31_environment_snapshot_v1.json` |
| 9.2 | probe の環境は numpy 2.5.5、scikit-learn 1.9.1、scipy 1.18.1 | 同上 : `probe_env` |

## 10. 事前登録からの逸脱

| # | 事実 | 根拠 |
|---|---|---|
| 10.1 | 解析は 1 回だけ実行した。config と lib の sha256 は事前登録時と一致している | `artifacts/b31_probe_run_log_v1.json` : `integrity_checks` |
| 10.2 | 事前登録した pooling、fold、C の grid、classifier、metric は変更していない（記録されている逸脱は 0 件） | `artifacts/b31_probe_results_summary_v1.md` : 冒頭；`artifacts/b31_representation_probe_config_v1.yaml` |
| 10.3 | bootstrap の分布を保存するために、`lib.paired_bootstrap` と同じ loop を再実行し、結果の一致を確認した | `scripts/b31_run_probe.py` : `bootstrap_with_distribution` |

## 11. post hoc として追加した項目

| # | 項目 | 位置づけ | 根拠 |
|---|---|---|---|
| 11.1 | A2 の exact McNemar | primary の結果を見た後に追加した post hoc の記述 | `artifacts/b31_probe_results_addendum_v1.md` |
| 11.2 | post-hoc descriptive baselines（D1〜D4） | 結果を見た後に追加した記述用の補助。未実行 | `artifacts/b31_decodability_posthoc_baseline_plan_v1.md` |
| 11.3 | known-person-disjoint sensitivity（20 study × 5 人） | post hoc の sensitivity。未実行 | `artifacts/b31_known_person_overlap_sensitivity_plan_v1.md` |
| 11.4 | target acceptance（sex FAIL、age FAIL） | post-hoc target acceptance rule。閾値は提示されたまま | `artifacts/b31_target_feasibility_closeout_v1.md` |
