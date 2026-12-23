# Post-hoc descriptive decodability baselines の plan（v1、下書き、未実行）

- 作成日: 2026-11-27
- 機械可読版: `b31_decodability_posthoc_baseline_config_v1.yaml`
- 状態: 下書きです。freeze を示す tag は打っていません。real data では何も実行していません。
- 位置づけ: 事前登録した decodability pilot（BA 0.943 / 0.895）の**結果を見た後に**追加する、`post-hoc descriptive baselines` です。primary の結論を書き換えるためのものではありません。study decodability が「入力データそのもの」「architecture」「pretraining」のどこから来ているのかを解釈するための補助です。

## D1. metadata だけで acquisition の一意性を見る（classifier は使わない）

- 21 の primary study について、(元の RepetitionTime、Manufacturer、ManufacturersModelName、MagneticFieldStrength) の組を study ごとの signature とします。
- 欠損は `missing` として残し、推測で埋めません。
- 報告するのは、完全に一意な signature を持つ study の数、1 つの signature を共有する最大の study 数、各 field 単独の unique な値の数、欠損のパターンです（記述だけ）。
- 関数: `b31_baseline_lib.acquisition_signatures`

## D2. 前処理済みの入力から作る 18 個の単純統計量

- 学習済みの encoder は使いません。凍結済みの K = 18 clip の `x`（encoder に入力する形のまま。皮質外の voxel を 0 で埋めた部分も含む。設計判断 19）と `coord` から、clip ごとに 18 個の特徴を計算し、subject ごとに 18 clip の算術平均をとります。
- probe は primary とまったく同じです（凍結済みの outer / inner fold、StandardScaler、同じ logistic regression、同じ C の grid、balanced accuracy）。
- 関数: `b31_baseline_lib.simple_stats_clip` と `simple_stats_subject`

## D3. random-init の CortexMAE

- 重みを読み込まず、同じ architecture を random init で作ります。seed は 101、202、303、404、505 です。
- 初期化した直後の encoder の state_dict の sha256 を保存します（`state_dict_sha256`）。
- 入力、K = 18、global mean1024 pooling、subject への集約、probe は、primary と同一です。
- 本番では、各 subject の入力を 1 回だけ decode し、5 つの seed の encoder に続けて通します（設計判断 21）。

## D4. 解釈の閾値（結果を見る前に固定）

- material difference の閾値は **10/105 = 0.095238** です（subject 10 人分）。
- **simple statistics（片側で読む）**: 18 個の特徴は、入力に含まれる情報の下限にすぎません。
  - pretrained の BA − simple の BA < 0.095238 のとき: `no material separation at this sample size`
  - 0.095238 以上のとき: `simple statistics below pretrained; not interpreted`（pretraining の寄与とは解釈しない）
- **random-init**:
  - pretrained の BA − 5 seed の平均 BA ≥ 0.095238、かつ 5 seed 中 4 seed 以上で pretrained の方が高いとき: `materially above random-init baseline`
  - それ以外: `not materially separated`
- exact paired McNemar は補助として出してよいことにしますが、上の materiality rule に代わるものではありません。
- 関数: `b31_baseline_lib.judge_simple_stats` と `judge_random_init`（どちらも synthetic test 済み）

## 実行する場合の目安（U。今回は実行しない）

| 本番の処理 | 推定所要時間 | CPU / GPU / RAM | 出力先 | 再開 |
|---|---|---|---|---|
| D1 | 1 分未満 | CPU 1 | `artifacts/b31_baseline_d1_v1.json` | 全体をやり直す |
| D2（105 人 × 18 clip の decode と特徴計算、probe 2 回） | 約 1 時間（decode がボトルネック。pilot の抽出の実績は 1 checkpoint あたり約 60 分）、**1 時間を超える可能性あり** | CPU 8 thread、RAM 16 GB 未満、GPU なし | `/data1/test/readyneuro/baselines/b31_primary_v1/simple_stats/` | subject ごとの npz を skip して再開 |
| D3（5 seed、入力の decode 1 回、GPU forward 105 × 18 × 5 回、probe 5 回 × 2） | **約 1〜1.5 時間（1 時間超）** | GPU 1 基（VRAM 約 8 GB）、CPU 8 thread | `/data1/test/readyneuro/embeddings/b31_primary_v1/random-init/seed{101..505}/` | subject ごとの npz を skip して再開 |

log の出力先は `/data1/test/readyneuro/logs/` です。`tmux` のコマンドは `b31_causal_reliance_plan_v1.md` の U にまとめて載せています。
