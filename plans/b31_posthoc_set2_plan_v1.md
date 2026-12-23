# Post hoc の追加解析 set 2 の plan（v1、freeze 版）

- 作成日: 2026-11-30
- 根拠: `CC_instruction_b31_posthoc_set2_v1.md`（全文の写しを `artifacts/` に保存）
- 機械可読版: `b31_posthoc_set2_plan_v1.yaml`
- freeze: local tag `b31-posthoc-set2-freeze-v1`。**Q2〜Q4 はこの tag の後に、各 1 回だけ実行します。**
- 前提: tag `b31-reextract-equivalence-qc-v1`（`RE-EXTRACTION EQUIVALENCE: PASS (bitwise)`）がある。

## 位置づけ

- **すべて post hoc です。** 13 checkpoint の結果（tag `b31-decodability-13ckpt-results-v1`）を見た後に追加する解析です。
- 仕様と読み方は指示書で固定されたもので、CC は変更しません。結果を見た後の仕様変更や再実行はしません。
- 凍結済みの結果、判定、規則は変更しません。
- 「scale の効果」「scale によって変化した」とは書かず、「公開 checkpoint の間で」と書きます。
- 閾値 0.095238 = 10/105。
- GPU は使いません。thread は 8 以下。probe は `b31-probe` 環境（scikit-learn 1.9.1）で、凍結済みの `scripts/b31_probe_lib.py` をそのまま使います。

## 指示書の文言の具体化（計算の前に固定）

指示書の範囲内で、実装に必要な細部を次のように決めました。いずれも結果を見る前の決定です。

1. **Q2a の距離と同順位**: 標準化（outer fold ごとに training 側で fit した StandardScaler）後の特徴を L2 正規化し、cosine 類似度が最大の training の被験者を最近傍とします。類似度が同じ候補が複数あれば、training 側の並び（凍結済みの cohort の順）で最初のものを選びます。
2. **Q2a の線形 probe の 5-seed 平均**: D3 の既存の値（`artifacts/b31_13ckpt/baseline_random_init_v1.json`、5 seed の平均 0.620952）を使い、再計算しません。
3. **Q2b の pretrained の BAcc**: 同じ representation の 13 checkpoint の値を、`artifacts/b31_13ckpt/summary_v1.json`（pilot の 2 個は凍結済みの sensitivity の結果、ほかは各 `result.json`）から読みます。規則は凍結済みの `b31_baseline_lib.judge_random_init` をそのまま使います。
4. **Q3 の missing の扱い**: (b)〜(d) では、真の study か予測された study のどちらかの値が `missing` の誤りを、その項目の集計から除きます。(a) では、4 項目のどれかが `missing` の study が関わる誤りを除き、4 項目がすべて一致する場合を「共有」とします。期待の割合は、誤りごとに「真の study 以外の 20 study のうち、その項目の値が missing でない study」に対する「真の study と同じ値を持つ study」の割合を求め、集計に含めた誤りにわたって平均します。値は D1 の `signatures`（各 study の最初の 1 人の値。D1 の限界を引き継ぎます）を使い、文字列として比べます。
5. **Q3 の誤りの数え方**: 13 checkpoint の primary の OOF 予測で、真の study ≠ 予測の study となったものを、checkpoint ごとに別の誤りとして数えます（同じ被験者が複数の checkpoint で誤れば、その数だけ数えます）。
6. **Q4 の「平均」**: 置換の下での `L` の期待値（厳密値）= 3.5 × 105 × (1+2+…+6) = 7,717.5 を使います。置換分布の経験平均も記述として報告します。浮動小数の比較には 1e-9 の許容を入れます（`|L_perm − 平均| >= |L_obs − 平均| − 1e-9`）。
7. **Q4 の順位の向き**: 被験者ごとに、`c_is` が大きいほど順位が大きくなるように付けます（`scipy.stats.rankdata`、同順位は平均順位）。`L` が平均より小さければ「scale が大きいほど低い」、大きければ「scale が大きいほど高い」とします。
8. **Q4 の置換の実装**: `numpy.random.default_rng(20261130)` で、置換ごと・被験者ごとに 6 つのラベルの無作為な並べ替えを作ります（一様乱数の argsort）。

## Q1. 入力の空間統計の baseline（仕様の案だけ。実行しない）

指示書の枠のとおり、案を `artifacts/b31_posthoc_spatial_baseline_spec_draft_v1.md` に書きます。probe も study ごとの集計も行いません。調べるのは、ラベルを使わない入力の構造（配列の shape、dtype、座標の次元と全体での範囲、patch の数の分布）だけです。

## Q2. 非線形の probe と、random-init の別の集約

### Q2a. 最近傍法（1-NN）

- 対象: 13 の pretrained checkpoint と、random-init の 5 seed。representation は mean1024_K18。
- frozen outer folds を使い、fold ごとに training 側で StandardScaler を fit し、標準化後の特徴の cosine 距離で最も近い training の被験者の study を予測とします。調整する parameter はありません。
- 指標: OOF の balanced accuracy、正解数。
- 読み方:
  - random-init について、1-NN の 5-seed 平均 − 線形 probe の 5-seed 平均 >= 0.095238 → `random-init: study information more accessible to a nonlinear probe`
  - それ以外 → `random-init: no material gain from the nonlinear probe`
  - pretrained は数値の報告だけ。
- 限界: 非線形の probe は 1 種類だけです。差が出なくても、非線形に読める情報がないとは言えません。

### Q2b. random-init の別の集約

- 対象: random-init の 5 seed。representation は K16（mean1024_K16）、temporal4096_K18、meansd2048_K18。
- 抽出済みの出力（集約済みの `subject_level/`）から作ります。再抽出はしません。作れない representation があれば報告し、その representation は行いません。
- probe は primary と完全に同じ（`b31_probe_lib.nested_cv`）。
- representation ごとに、D4 の random-init の規則を 13 checkpoint のそれぞれに当てはめ（同じ representation どうし）、`materially above random-init baseline` の数を 13 個中いくつかで報告します。

## Q3. 誤分類の構造

- 対象: 13 checkpoint の primary の OOF 予測（pilot の 2 個は凍結済みの `b31_probe_oof_predictions_v1.csv` の primary）。
- 誤りごとに、真の study と予測された study が (a) signature の全項目、(b) Manufacturer、(c) RepetitionTime、(d) MagneticFieldStrength を共有するかを数えます（D1 の結果を使う。missing の扱いは上の 4）。
- 項目ごとに、共有していた誤りの割合（観測）と、予測が残りの 20 study に一様に散らばる場合の割合（期待）を出します。
- あわせて、13 checkpoint のどれかで誤分類された被験者の数と、13 のうち 7 以上の checkpoint で誤分類された被験者の数とその study を数えます。
- 読み方（検定はしない。記述）:
  - 観測の割合 >= 期待の割合の 2 倍、かつ共有していた誤りが 5 件以上 → `errors concentrated among studies sharing <項目>`
  - それ以外 → `not concentrated`

## Q4. scale の順に沿った傾向の、対応のある検定（探索）

- **pattern を見つけたデータでの検定なので、探索であり、確認ではありません。** p 値はそのように表記します。目的は、Q5 に進むかどうかを決めることだけです。
- データ: 105 人の primary の OOF 予測の正誤。
- `c_is`: 被験者 i、scale s について、その scale の seed（2 個または 3 個）にわたる正誤の平均。
- 被験者ごとに 6 つの scale の `c_is` に順位を付けます（同順位は平均順位）。
- 統計量: `L = Σ_s w_s × R_s`（`R_s` は scale s の順位の被験者にわたる合計、`w_s` は pretraining の時間数の小さい順に 1〜6）。
- p 値: 置換検定。被験者ごとに 6 つの scale のラベルを無作為に並べ替えます。100,000 回、seed 20261130。両側 p 値は `|L − 平均|` が観測値以上になった割合（分子と分母に 1 を加える）。
- 報告: `L` の観測値、向き、両側 p 値、6 つの scale の間で値が変わった被験者の数。
- **Q5 に進むかどうかの規則（2026-11-30 に、Q4 を計算する前に固定）**:
  - 両側 p > 0.10 → `SCALE-TREND FOLLOW-UP = NO-GO`。Q5 は行わず、傾向の件を閉じる。
  - 両側 p <= 0.10 → `SCALE-TREND FOLLOW-UP = ELIGIBLE`。Q5 の準備をする。実行するかどうかは本人が決める。
  - 結果を見て、この規則を変更しません。

## Q5. holdout の拡張による独立な確認（Q4 が ELIGIBLE の場合だけ準備する。実行しない）

- cohort: 21 study の holdout の適格者のうち、primary の 105 人に入っていない人すべて。適格の条件は設計書の F の 1・2・4・5（b31 holdout、plain resting-state eligible、known training-person overlap がない、ds005405 を含めない）。性別は問わない。
- probe: 13 checkpoint のそれぞれについて、primary の 105 人全員で学習。C は 105 人の中で frozen outer folds を交差検証として使って選び、105 人全員で学習し直す。probe の種類、前処理、C grid は primary と同じ。
- 評価: 新しい被験者だけを test とする。交差検証は行わない。
- 指標: 新しい被験者が 1 人以上いる study にわたる balanced accuracy と、正解数。
- 確認的な解析: Q4 と同じ統計量と置換検定を、新しい被験者だけに当てはめる（block は新しい被験者）。
- 読み方:
  - 両側 p <= 0.05、かつ向きが「scale が大きいほど低い」→ `ordered difference across public checkpoints replicated in independent holdout subjects`
  - それ以外 → `not replicated`
- 限界: 新しい被験者は study の間で人数が偏る。検出力は高くない。seed の数の制約（scale-claim gate）は残るので、「pretraining scale による変化」とは書かない。
- ELIGIBLE の場合に準備するもの（実行しない）: 新しい被験者の一覧（study、subject、file、size。model output は使わず、既存の ranking と metadata だけで決める）、raw の取得コマンド列と照合 script（path をすべて書く）、総容量と所要時間の見積もり（1 時間超、3 時間超を明示）、抽出と probe の起動コマンドの案。出力は `artifacts/b31_posthoc_q5_plan_v1.md` と一覧の csv。
- NO-GO の場合は、何も準備しません。

## 出力

- `artifacts/b31_posthoc_set2_results_v1.md` と `.json`（冒頭に post hoc であることと、Q4 が探索であることを書く。規則による判定と所見を分ける。逸脱と再実行の有無を書く）
- tag `b31-posthoc-set2-results-v1`、監査用 zip `b31_audit_posthoc_set2_v1_<YYYYMMDD>.zip`（`artifacts/audit/` と `~/Desktop/`）

## 記録: freeze の tag の打ち直し（2026-11-30 16:13〜）

- 最初の commit の操作で、yaml の構文の確認が失敗したのに、同じコマンドの次の行が実行され、tag `b31-posthoc-set2-freeze-v1` が plan を含まない commit `aa0bf75`（E3 の commit）に打たれました（16:13:25）。
- この時点で Q2〜Q4 の計算は一度も行っていません。
- 同じ種類の誤りがもう一度起きました（`git add` が失敗したのに次の行が実行され、tag が再び `aa0bf75` に打たれた。16:15 頃）。
- どちらも CC の操作の誤りで直前に作った tag なので、この tag だけを削除し、yaml の構文を直した plan の commit に打ち直しました。以後は、1 つの操作ごとに結果を確認してから次に進めています。既存の tag はほかに動かしていません。
