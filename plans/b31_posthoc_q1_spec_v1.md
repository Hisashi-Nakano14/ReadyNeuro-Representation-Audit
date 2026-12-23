# Q1：入力の空間統計の baseline — 確定した仕様（v1）

- 作成日: 2026-12-01
- 根拠: `CC_instruction_b31_posthoc_q1_run_q5_prep_v1.md` の A（本人の判断で、仕様の案の未決定の 8 点を確定）。**post hoc です。**
- 仕様の案 `b31_posthoc_spatial_baseline_spec_draft_v1.md` は変更せずに残しています。この文書は、その案に A1 の決定を当てはめたものです。
- 凍結: commit してから local の tag `b31-posthoc-q1-freeze-v1` を打ち、その後に 1 回だけ実行します。結果を見た後の変更や再実行はしません。
- 機械可読の版: `b31_posthoc_q1_spec_v1.yaml`。code: `scripts/b31_posthoc_q1_v1.py`。test: `research_tests/test_b31_posthoc_q1.py`。

## 1. 入力

- 105 人の primary の被験者、凍結済みの K = 18 の clip（`b31_primary_v1_final_clips.csv`）。
- 1 clip の入力は D2 と同じで、encoder に渡す前処理済みの `x`（`[16, N, 216]`、float32、frame ごとに標準化、±3 で clip、patch の中の mask 外の voxel は 0）と `coord`（`[N, 3]`、world mm、patch の中心）です。
- 入力は、凍結済みの D2 の generator（`scripts/b31_run_posthoc_baselines.py` の `subjects_and_inputs()`）でそのまま作ります。新しい実装はしません。
- 計算はすべて float64 で行います。

## 2. 特徴（clip ごと）

1. **patch ごとの時間方向の値**（決定 1、2）: voxel ごとに 16 frame にわたる平均と SD（ddof = 0）を求め、それを patch の 216 voxel すべて（padding の 0 を含む）で平均します。それぞれを `μ_p`、`σ_p` とします。
2. **cell への割り当て**（決定 4）: 各軸で `floor((v − 最小) / 幅)` を cell の番号にします。区間は半開区間 `[a, b)` で、最大値だけは最後の cell（番号 5）に入れます。3 軸の番号 `(ix, iy, iz)` から、cell の通し番号を `g = 36·ix + 6·iy + iz`（0〜215）とします。
   - **(i) 絶対座標**: 範囲は x −77〜67、y −115〜77、z −49〜71 mm で固定し、幅は x 24、y 32、z 20 mm です（決定 5: 12 mm の格子とのずれは、そのまま使います）。範囲の外の座標があれば、計算を止めます。
   - **(ii) 正規化座標**: 被験者ごと、軸ごとに、その被験者の座標の最小と最大で `[0, 1]` に正規化し、`[0, 1]` を 6 等分します。計算は `floor(6·(v − 最小) / (最大 − 最小))` で、これは `floor(u / (1/6))` と数学的に同じです（整数どうしの比なので、浮動小数点の丸めで境界をまたぐことはありません）。範囲が 0 の軸は、正規化後の値を 0 とします（すべて最初の cell。決定 6）。
3. **cell ごとの 3 つの値**:
   - `f1[g]` = cell に入った patch の `μ_p` の平均
   - `f2[g]` = cell に入った patch の `σ_p` の平均
   - `f3[g]` = cell に入った patch の数 / その被験者の patch の総数（決定 3。216 cell にわたる合計は 1）
   - 空の cell は 3 つとも 0
4. 特徴の並びは `[f1(216), f2(216), f3(216)]` の 648 次元です。

## 3. 被験者の特徴

- 18 clip の特徴の算術平均です（float64）。variant ごとに `[105, 648]` になります。
- 保存先: `/data1/test/readyneuro/baselines/b31_posthoc_q1_v1/`（D2 の `b31_primary_v1/simple_stats/` とは別の directory。すでにあれば止めます）。

## 4. 解釈の記述（決定 7、8）

- `f1` は「frame の中での相対的な値の、空間の pattern」です。入力は frame ごとに標準化されているので、生の信号強度とは呼びません。
- (ii) の `f3` は、正規化した箱の中での patch の分布を表します。正規化では脳の大きさと撮像範囲の違いは取り除かれますが、patch の分布は残ります。

## 5. probe

- primary と完全に同じです。凍結済みの `scripts/b31_probe_lib.py` の `nested_cv`（frozen outer folds `b31_probe_outer_folds_v1.csv`、frozen inner folds、StandardScaler、同じ logistic regression、同じ C grid）と `metrics` を、`b31-probe` の環境で使います。
- label は study です。被験者の並びは凍結済みの cohort の並び（study、subject の順）で、D2 の generator の並びと一致することを確認してから使います。

## 6. 読み方（set 2 の指示書で固定済み）

variant ごと、13 checkpoint それぞれについて（pretrained の BAcc は `artifacts/b31_13ckpt/summary_v1.json` の `mean1024_K18`）:

- pretrained BAcc − baseline BAcc < 0.095238 → `no material separation at this sample size`。それ以上 → `spatial statistics below pretrained; not interpreted`
- baseline BAcc − random-init の 5-seed 平均 >= 0.095238 → `spatial statistics above random-init`。それ以外 → `not materially separated from random-init`（random-init は `artifacts/b31_13ckpt/baseline_random_init_v1.json`）

閾値の比較では、set 2 と同じく `1e-12` の許容を入れます（BAcc は 1/105 の倍数で、差がちょうど 10/105 のときに浮動小数点の誤差で判定が変わらないようにするため）。

## 7. 報告

`artifacts/b31_posthoc_q1_results_v1.md` と `.json` に、variant ごとの BAcc、macro-F1、正解数、fold 別の値、選ばれた C、13 checkpoint それぞれのラベル、random-init との比較のラベル、仕様からの逸脱と再実行の有無を書きます。

## 8. 計算時間の見積もり

特徴の計算は約 7〜10 分（D2 と同じ入力を読む）、probe は 2 variant で約 2〜4 分、合計で約 10〜15 分です（GPU なし、8 thread 以内）。
