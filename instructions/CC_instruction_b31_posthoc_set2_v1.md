# CC 指示書：13 checkpoint の結果に対する post hoc の追加解析（set 2、v1）

- 作成日：2026-11-30
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 前提：`CC_instruction_b31_reextract_qc_and_status_v1.md` の E3 が終わり、tag `b31-reextract-equivalence-qc-v1` がある（判定が `PASS (bitwise)`）。**この tag がなければ、何も実行せずに報告して止める。**

## 0. 位置づけ

13 checkpoint の結果（tag `b31-decodability-13ckpt-results-v1`）を見た後に追加する解析である。技術報告を書く前に、結果の解釈を変えうる計算を済ませる。

- **すべて post hoc である。** 成果物の冒頭にそう明記する。
- 仕様と読み方は、この指示書で固定する。CC は変更しない。
- 解析は各1回。結果を見た後の仕様変更や再実行はしない。
- 凍結済みの結果、判定、規則は変更しない。
- 「scale の効果」「scale によって変化した」とは書かない。「公開 checkpoint の間で」と書く。

## 構成

| 記号 | 内容 | この指示書で行うこと |
|---|---|---|
| Q1 | 入力の空間統計の baseline | **仕様の案を作って止める**（実行しない） |
| Q2 | 非線形の probe と、random-init の別の集約 | 実行する |
| Q3 | 誤分類の構造 | 実行する |
| Q4 | scale の順に沿った傾向の、対応のある検定（探索） | 実行する |
| Q5 | holdout の拡張による独立な確認 | Q4 の結果が条件を満たす場合だけ、準備する（実行しない） |

## 予想時間

| 誰が | 内容 | 予想時間 |
|---|---|---|
| CC | 仕様の記録と freeze、Q2〜Q4 の実行、Q1 の仕様案、まとめ、zip | 60〜90分 |
| 本人 | この指示書ではなし | — |

- GPU は使わない。thread 数は8以下。
- Q2〜Q4 の計算の合計が1時間を超える見込みなら、超える分は実行せず、起動コマンドと見積もりを報告する。

## 禁止

- GPU を使う処理、download、embedding の抽出
- 凍結済みのファイル、既存の tag、既存の結果の変更
- この指示書にない解析、指標、probe の追加
- Q1 の実行、Q5 の実行
- push

test を実行する場合は、旧版の guard test 2件を `--deselect` で外す。test が実データの出力先にファイルを作らないことを確認する。

---

## S0. 仕様の記録と freeze

1. この指示書の全文を repo に保存する。
2. Q2〜Q5 の仕様と読み方を、`artifacts/b31_posthoc_set2_plan_v1.md` と `.yaml` に転記する。
3. commit し、local で tag `b31-posthoc-set2-freeze-v1` を打つ。**Q2〜Q4 は、この tag の後に実行する。**

---

## Q1. 入力の空間統計の baseline（仕様の案だけを作る）

### 目的

設計書の D2（18特徴、BAcc 0.267）は、入力に含まれる情報の弱い下限である。入力を粗い空間の格子で要約した特徴で同じ probe を回し、「encoder を使わなくても、入力の単純な空間統計から study がどこまで読めるか」を見る。

### CC が行うこと

仕様の案を `artifacts/b31_posthoc_spatial_baseline_spec_draft_v1.md` に書いて止める。**probe も、study ごとの集計も行わない。** 調べてよいのは、ラベルを使わない入力の構造（配列の shape、dtype、座標の次元と全体での範囲）だけである。

### 仕様の枠（この指示書で固定する。案はこの枠の中で具体化する）

- 使うのは、凍結済みの K = 18 clip の preprocessed input `x` と `coord` だけ（D2 と同じ入力）。encoder は使わない。
- 空間を、全被験者に共通の粗い格子に分ける。座標が3次元なら 6 × 6 × 6、2次元なら 12 × 12 とする。
- 格子の cell ごとに、次の3つを特徴とする。
  1. 時間方向の平均の、cell 内での平均
  2. 時間方向の SD の、cell 内での平均
  3. その cell に入る有効な patch の割合
- 空の cell は、3つとも 0 とする。
- 被験者内の集約は、18 clip の算術平均。
- 座標の扱いは、次の2通りだけを定義する。これ以外の variant は作らない。
  - (i) **絶対座標**：全被験者をあわせた座標の範囲で格子を固定する。撮像の幾何と信号の空間 pattern の両方を含む。
  - (ii) **正規化座標**：被験者ごとに、座標の範囲を [0, 1] に正規化してから格子に入れる。幾何を除いた空間 pattern を見る。
- 0-padding の扱いは D2 と同じにする（`including deterministic padding`）。
- probe は primary と完全に同じ（frozen outer folds、frozen inner folds、StandardScaler、same logistic regression、same C grid、`b31-probe` の環境）。

### 読み方（この指示書で固定する）

variant ごと、13 checkpoint それぞれについて、

- pretrained BAcc − baseline BAcc < 0.095238 → `no material separation at this sample size`
- それ以上 → `spatial statistics below pretrained; not interpreted`

random-init の 5-seed 平均との比較：

- baseline BAcc − random-init 平均 >= 0.095238 → `spatial statistics above random-init`
- それ以外 → `not materially separated from random-init`

### 案に書くこと

- 入力の構造（座標の次元、範囲、patch の数の分布）
- 特徴の正確な定義と次元
- 枠の中で決めきれなかった点と、その選択肢（CC は選ばない）
- 計算時間の見積もり

本人が「Q1 を実行してよい」と伝えた後に、別の指示で freeze して実行する。

---

## Q2. 非線形の probe と、random-init の別の集約

### 目的

random-init の BAcc（0.621）が、「study の情報が少ない」ためなのか、「線形には読みにくいだけ」なのかを見分ける材料を得る。

### Q2a. 最近傍法（1-NN）

- 対象：13 の pretrained checkpoint と、random-init の 5 seed。representation は primary（mean1024_K18）。
- 手順：frozen outer folds を使う。fold ごとに、training 側で StandardScaler を fit し、標準化後の特徴の cosine 距離で、test の各被験者に最も近い training の被験者の study を予測とする。
- 調整する parameter はない。
- 指標：OOF の balanced accuracy、正解数。

読み方：

- random-init について、1-NN の 5-seed 平均 − 線形 probe の 5-seed 平均 >= 0.095238 → `random-init: study information more accessible to a nonlinear probe`
- それ以外 → `random-init: no material gain from the nonlinear probe`
- pretrained については、数値を報告するだけにする。

限界として書くこと：非線形の probe は1種類だけである。差が出なくても、非線形に読める情報がないとは言えない。

### Q2b. random-init の別の集約

- 対象：random-init の 5 seed。representation は、pilot の sensitivity と同じ3つ（K16、temporal4096、meansd2048）。
- 抽出済みの出力から作る。**再抽出はしない。** 作れない representation があれば、その旨を報告して、その representation は行わない。
- probe は primary と完全に同じ。
- representation ごとに、設計書の D4 の random-init の規則を、13 checkpoint のそれぞれに当てはめる（同じ representation どうしで比べる）。`materially above random-init baseline` の数を、13個中いくつかで報告する。

---

## Q3. 誤分類の構造

### 目的

study として読まれているものが、どの程度まで撮像条件なのかを、誤りの出方から見る。

### 手順

- 対象：13 checkpoint の primary の OOF 予測。pilot の2個は、凍結済みの OOF 予測を使う。
- 13 checkpoint の誤分類（真の study → 予測された study）をすべて集める。
- 誤りごとに、真の study と予測された study が次を共有するかを数える。D1 の結果（`artifacts/b31_baseline_d1_v2.json`）を使う。値が missing の項目は、その項目の集計から除く。
  - (a) signature の全項目
  - (b) Manufacturer
  - (c) RepetitionTime
  - (d) MagneticFieldStrength
- 項目ごとに、「共有していた誤りの割合（観測）」と、「予測が残りの20 study に一様に散らばる場合の割合（期待）」を出す。期待は、誤りごとに、真の study と同じ値を持つほかの study の割合を求めて平均する。
- あわせて次を数える。
  - 13 checkpoint のどれかで誤分類された被験者の数
  - 13 のうち7以上の checkpoint で誤分類された被験者の数と、その study

### 読み方

項目ごとに、

- 観測の割合 >= 期待の割合の2倍、かつ、共有していた誤りが5件以上 → `errors concentrated among studies sharing <項目>`
- それ以外 → `not concentrated`

検定は行わない。記述として報告する。

---

## Q4. scale の順に沿った傾向の、対応のある検定（探索）

### 位置づけ

13 checkpoint の結果を見て気づいた pattern（seed 平均の BAcc が、6つの scale を通じて一度も上がらなかった）を、同じデータで検定する。**pattern を見つけたデータでの検定なので、探索であり、確認ではない。** p 値はそのように表記する。目的は、Q5 に進むかどうかを決めることだけである。

### 手順

- データ：105人の、primary の OOF 予測の正誤。
- 被験者 i、scale s について、その scale の seed（2個または3個）にわたる正誤の平均 `c_is` を作る。
- 被験者ごとに、6つの scale の `c_is` に順位を付ける（同順位は平均順位）。
- 統計量：`L = Σ_s w_s × R_s`。`R_s` は scale s の順位の、被験者にわたる合計。`w_s` は pretraining の時間数の小さい順に 1〜6。
- p 値：置換検定。被験者ごとに、6つの scale のラベルを無作為に並べ替える。100,000回、seed 20261130。両側 p 値は、`|L − 平均|` が観測値以上になった割合とする（分子と分母に 1 を加える）。
- 報告するもの：`L` の観測値、向き（scale が大きいほど低いか、高いか）、両側 p 値、6つの scale の間で値が変わった被験者の数。

### Q5 に進むかどうかの規則（2026-11-30 に、Q4 を計算する前に固定）

- 両側 p > 0.10 → `SCALE-TREND FOLLOW-UP = NO-GO`。Q5 は行わず、傾向の件を閉じる。
- 両側 p <= 0.10 → `SCALE-TREND FOLLOW-UP = ELIGIBLE`。Q5 の準備をする。実行するかどうかは本人が決める。

結果を見て、この規則を変更しない。

---

## Q5. holdout の拡張による独立な確認（Q4 が ELIGIBLE の場合だけ準備する）

### 仕様（この指示書で固定する）

- **cohort**：21 study の holdout の適格者のうち、primary の105人に入っていない人すべて。適格の条件は、設計書の F の 1・2・4・5（b31 holdout、plain resting-state eligible、known training-person overlap がない、ds005405 を含めない）。性別は問わない。
- **probe**：13 checkpoint のそれぞれについて、primary の105人全員で学習する。C は、105人の中で frozen outer folds を交差検証として使って選び、105人全員で学習し直す。probe の種類、前処理、C grid は primary と同じ。
- **評価**：新しい被験者だけを test とする。交差検証は行わない。
- **指標**：新しい被験者が1人以上いる study にわたる balanced accuracy と、正解数。
- **確認的な解析**：Q4 と同じ統計量と置換検定を、新しい被験者だけに当てはめる（block は新しい被験者）。
- **読み方**：
  - 両側 p <= 0.05、かつ向きが「scale が大きいほど低い」→ `ordered difference across public checkpoints replicated in independent holdout subjects`
  - それ以外 → `not replicated`
- **限界として書くこと**：新しい被験者は study の間で人数が偏る。検出力は高くない。seed の数の制約（scale-claim gate）は残るので、「pretraining scale による変化」とは書かない。

### ELIGIBLE の場合に CC が準備するもの（実行しない）

- 新しい被験者の一覧（study、subject、file、size）。model output は使わず、既存の ranking と metadata だけで決める。
- raw の取得コマンド列と照合 script（本人がターミナルから実行する形。変数に頼らず、path をすべて書く）。
- 総容量、取得と抽出と probe の所要時間の見積もり（1時間超、3時間超を明示）。
- 抽出と probe の起動コマンドの案。
- 出力：`artifacts/b31_posthoc_q5_plan_v1.md` と一覧の csv

NO-GO の場合は、何も準備しない。

---

## S1. まとめ、commit、監査用 zip、報告

1. Q2〜Q4 の結果を `artifacts/b31_posthoc_set2_results_v1.md` と `.json` にまとめる。
   - 冒頭に、post hoc であることと、Q4 が探索であることを書く。
   - 規則による判定と、所見を分けて書く。
   - 仕様からの逸脱と、再実行の有無を書く。
2. commit し、local で tag `b31-posthoc-set2-results-v1` を打つ。
3. 監査用 zip を作る。
   - 名前：`b31_audit_posthoc_set2_v1_<実行日YYYYMMDD>.zip`
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
   - 以前の zip は消さずに残す。
4. 報告（日本語、簡潔に）：
   - Q2a：random-init と pretrained の 1-NN の BAcc、ラベル
   - Q2b：representation ごとの random-init の BAcc と、13個中いくつが `materially above` か
   - Q3：項目ごとの観測と期待の割合、ラベル。くり返し誤分類された被験者の数
   - Q4：`L`、向き、両側 p 値、`SCALE-TREND FOLLOW-UP` の判定
   - Q1：仕様の案の要点と、決めきれなかった点
   - Q5：ELIGIBLE の場合は、準備したものと見積もり
   - 逸脱と再実行の有無、commit、tag、監査用 zip の2つの場所と sha256
5. ここで止める。
