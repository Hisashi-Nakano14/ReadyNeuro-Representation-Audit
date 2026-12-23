# CC 指示書：post hoc の追加解析（set 3、最終、v1）

- 作成日：2026-12-01
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 前提：`CC_instruction_b31_posthoc_q1_run_q5_prep_v1.md`（以下、Q1・Q5 の指示書）の A〜C が終わり、報告済みである。**終わっていなければ、この指示書には着手しない。**

## 0. 位置づけ

- 技術報告を書く前に、既存のデータでできる記述的な解析を、ここでまとめて行う。
- **本人の判断（2026-12-01）：set 3 と、Q1、Q5 をもって、この研究の解析の追加を終える。** これ以降、結果を見て解析を足さない。
- **この指示書の仕様と読み方は、本人が Q1 と Q5 の結果を見る前に書かれた。** その旨を plan に明記する。
- すべて post hoc の記述であり、事前登録した主要な結果（13 checkpoint の decodability と baseline）を置き換えない。
- 解析は各1回。結果を見た後の仕様変更や再実行はしない。
- 「scale の効果」「scale によって変化した」とは書かない。「公開 checkpoint の間で」と書く。causal reliance、scanner の効果、site の効果とは解釈しない。

### sex を使う解析について

以前の指示書では、sex と embedding の関係を見る計算を禁止していた。これは causal-reliance の設計を守るためだった。causal arm は `NO-GO_THIS_DESIGN / CLOSED` となったので、その理由はなくなった。U5 は、study の読みやすさと対比するための記述であり、causal-reliance ではない。

## 構成

| 記号 | 内容 | 実行の時期 |
|---|---|---|
| U1 | study が特徴のばらつきに占める割合 | 今 |
| U2 | 少数例での study の識別（最近傍の重心） | 今 |
| U3 | checkpoint の間の表現の類似度 | 今 |
| U4 | 未知の study での Manufacturer の識別 | 今 |
| U5a | 未知の study での sex の識別（b31 の105人） | 今 |
| U5b | 同じ解析を、Q5 の新しい被験者を加えて行う | Q5 の指示書の E が終わった後 |

## 予想時間

| 誰が | 内容 | 予想時間 |
|---|---|---|
| CC | 仕様の凍結、U1〜U5a の実行、まとめ、zip | 60〜90分 |
| CC | U5b（Q5 の E の後） | 10〜15分 |
| 本人 | この指示書ではなし | — |

- GPU は使わない。thread 数は8以下。本人が実行中の GPU の job には触れない。
- 計算の合計が1時間を超える見込みなら、超える分は実行せず、起動コマンドと見積もりを報告する。

## 禁止

- GPU を使う処理、download、embedding の抽出
- 凍結済みのファイル、既存の tag、既存の結果の変更
- tag の削除と移動（誤って打った場合は、新しい名前で打ち直して経緯を記録する）
- この指示書にない解析、指標、probe、variant の追加
- push

守ること：commit や tag の操作を、前の段の成否に関係なく次が動く書き方（`;` や `| tee … &&`）でつながない。test は、状態に依存して失敗する旧版を `--deselect` で外し、どれを外したかを報告する。test が実データの出力先にファイルを作らないことを確認する。

---

## 共通の定義

- **被験者**：b31 の105人。label は21 study。
- **特徴の組**：
  - pretrained：13 checkpoint の mean1024_K18
  - random-init：5 seed の mean1024_K18
  - D2：18特徴
  - Q1：(i) 絶対座標と (ii) 正規化座標の648特徴（Q1 の結果がある場合）
- **標準化**：学習側の被験者だけで StandardScaler を fit する。分散が 0 の特徴は 0 のままにする。
- **最近傍の重心による分類**：クラスごとに、学習側の被験者の（標準化後の）特徴の平均を重心とする。test の被験者は、cosine 類似度が最大の重心のクラスに分類する。調整する parameter はない。
- **scale ごとの値**：公開されている seed の算術平均。

---

## S0. 仕様の記録と凍結

1. この指示書の全文を repo に保存する。
2. U1〜U5 の仕様と読み方を `artifacts/b31_posthoc_set3_plan_v1.md` と `.yaml` に転記する。文言を具体化する必要がある点は、計算の前に plan に書く。
3. script と、synthetic data での test を作る（各 U について、既知の答えになる合成データで確かめる）。
4. commit し、local で tag `b31-posthoc-set3-freeze-v1` を打つ。**U1〜U5a は、この tag の後に実行する。**

---

## U1. study が特徴のばらつきに占める割合

### 目的

accuracy は 0.9 付近で頭打ちになり、1人単位でしか動かない。連続的な量で、study による構造の強さを checkpoint ごとに記述する。

### 手順

- 特徴の組ごとに、105人の特徴を、特徴ごとに平均 0・SD 1（ddof=0）に標準化する（学習と test の区別がない記述なので、105人全員で行う）。分散が 0 の特徴は除く。
- `R2_study = SS_between / SS_total` を計算する。
  - `SS_total`：各被験者の、全体の平均からの距離の2乗の合計
  - `SS_between`：各 study の平均の、全体の平均からの距離の2乗に、その study の人数を掛けた合計
- 補正した値も出す：`R2_adj = 1 − (1 − R2_study) × (N − 1) / (N − S)`（N = 105、S = 21）。
- 構造がない場合の `R2_study` の期待値 `(S − 1) / (N − 1)` を並べて示す。
- 参照として、study の label を無作為に並べ替えたときの `R2_study` の分布（1,000回、seed 31001）の平均と 95% 点を、特徴の組ごとに出す。

### 報告

13 checkpoint の値、scale ごとの値、random-init の平均、D2 と Q1 の値。ラベルは付けない。

---

## U2. 少数例での study の識別

### 目的

study の識別が、何人分の例で成り立つかを見る。1人だけの例でも当たるなら、study の情報は表現の中で非常に取り出しやすい位置にある。頭打ちになりにくいので、checkpoint の間の違いも見やすい。

### 手順

- m = 1、2、3、4 について、frozen outer folds を使う。test の fold を k とするとき、学習に使うのは fold `(k+1) mod 5` から `(k+m) mod 5` までの被験者（1 study あたり m 人）。
- 共通の定義の「最近傍の重心による分類」で、test の fold の study を予測する。
- 指標：OOF の balanced accuracy と正解数。
- 特徴の組：pretrained の13個、random-init の5 seed、D2、Q1 の2つ。

### 読み方

m = 1 について、設計書の D4 の random-init の規則（pretrained − random-init の 5-seed 平均 >= 0.095238、かつ 5 seed 中 4 以上で同じ向き）を、13 checkpoint のそれぞれに当てはめる。`materially above random-init at 1-shot` の数を、13個中いくつかで報告する。それ以外は数値の記述だけにする。

---

## U3. checkpoint の間の表現の類似度

### 目的

checkpoint の系列の構造を記述する。同じ scale の seed どうし、隣の scale どうしが、離れた scale どうしより似ているかを見る。Q4 の置換検定の仮定（6つの scale は入れ替えても同じ）がどの程度成り立つかの材料にもなる。

### 手順

- 105人 × 1024次元の特徴（中心化する。標準化はしない）について、linear CKA を、pretrained の13個と random-init の5 seed のすべての組で計算する。
- 推定量は、偏りを補正した HSIC にもとづくもの（debiased linear CKA）を主とし、通常の linear CKA を副として並べる。
- test：同じ行列どうしで 1、直交変換と一様な拡大で不変、独立な乱数どうしで debiased の値がほぼ 0。

### 報告

18 × 18 の行列と、次の平均。ラベルは付けない。

- 同じ scale で seed が違う組
- scale の順位の差が 1、2、3、4、5 の組
- pretrained と random-init の組
- random-init どうしの組

---

## U4. 未知の study での Manufacturer の識別

### 目的

study として読まれているものが、その study に固有の特徴なのか、装置のメーカーのように study をまたいで共通する性質なのかを見る。学習に使っていない study について Manufacturer を当てられるなら、後者が含まれる。

### 手順

- 目的変数：D1（`artifacts/b31_baseline_d1_v2.json`）の study 単位の Manufacturer。
- 対象の study：Manufacturer が missing でなく、かつ同じ Manufacturer の study が対象の中に2つ以上あるもの。
- **study を1つずつ除く交差検証**：対象の study を1つ test にし、残りの対象の study の被験者で学習する。「最近傍の重心による分類」を使う（クラスは Manufacturer）。
- 指標：すべての test の予測をあわせた、Manufacturer にわたる balanced accuracy。あわせて accuracy と、Manufacturer ごとの recall、対象の study の数とクラスの数。
- 参照：study 単位で Manufacturer の label を並べ替える（クラスごとの study の数は保つ）。1,000回、seed 31004。観測値以上になった割合を p 値とする（分子と分母に 1 を加える）。
- 特徴の組：pretrained の13個、random-init の5 seed、D2、Q1 の2つ。

### 読み方

特徴の組ごとに、

- p <= 0.05 → `manufacturer decodable in unseen studies`
- それ以外 → `not shown at this sample size`

pretrained は13個中いくつか、random-init は5個中いくつかで報告する。多重比較の補正はしない（記述が目的）。その旨を明記する。

### 限界として書くこと

- Manufacturer は study 単位の値で、D1 と同じく各 study の最初の1人の値である。被験者の間で撮像条件が違う study が5つある。
- 対象の study の数が少ない。

---

## U5. 未知の study での sex の識別

### 目的

study の読みやすさを、生物学的な属性の読みやすさと対比する。

### U5a（今、実行する）

- 被験者：b31 の105人のうち、metadata で binary sex が明確な人。
- 対象の study：sex が明確な被験者が1人以上いる study。
- **study を1つずつ除く交差検証**で、「最近傍の重心による分類」を使う（クラスは sex）。学習側の重心は、study ごとにその性の被験者の平均を出し、それを study にわたって単純平均したものとする（人数の多い study に引かれないようにする）。
- 指標：
  - すべての test の予測をあわせた balanced accuracy
  - 男女がそれぞれ2人以上いる study について、study ごとの balanced accuracy の単純平均
- 参照：study の中で sex の label を並べ替える。1,000回、seed 31005。あわせた balanced accuracy が観測値以上になった割合を p 値とする（分子と分母に 1 を加える）。
- 特徴の組：pretrained の13個、random-init の5 seed、D2、Q1 の2つ。

### U5b（Q5 の指示書の E が終わった後に実行する）

- 被験者：b31 の105人と、Q5 の新しい被験者をあわせたもののうち、binary sex が明確な人。
- 特徴の組：pretrained の13個だけ（新しい被験者には、random-init、D2、Q1 の特徴がないため）。
- 手順、指標、参照は U5a と同じ（seed 31006）。
- Q5 の抽出が行われなかった場合は、U5b は行わない。

### 読み方（U5a と U5b に共通）

特徴の組ごとに、

- p <= 0.05、かつ、あわせた balanced accuracy >= 0.60 → `sex decodable across studies`
- それ以外 → `sex not decodable across studies at this sample size`

study の decodability との対比は、数値を並べて記述するだけにする。

### 限界として書くこと

- 人数が少なく、study の間で男女比が偏っている。
- 識別できなかった場合でも、表現に sex の情報がないとは言えない。
- 105人の cohort は、causal-reliance の target としては不適格と判定されている（target acceptance）。この解析はその判定を変えない。

---

## S1. まとめ、commit、監査用 zip、報告

1. U1〜U5a の結果を `artifacts/b31_posthoc_set3_results_v1.md` と `.json` にまとめる。
   - 冒頭に、post hoc の記述であること、仕様が Q1 と Q5 の結果を本人が見る前に書かれたこと、set 3 をもって解析の追加を終えることを書く。
   - 規則による判定と、所見を分けて書く。
   - 仕様からの逸脱と、再実行の有無を書く。
2. commit し、local で tag `b31-posthoc-set3-results-v1` を打つ。
3. 監査用 zip を作る。
   - 名前：`b31_audit_posthoc_set3_v1_<実行日YYYYMMDD>.zip`
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
   - 以前の zip は消さずに残す。
4. 報告（日本語、簡潔に）：
   - U1：scale ごとの `R2_study` と `R2_adj`、random-init、D2、Q1 の値、構造がない場合の期待値
   - U2：m ごとの balanced accuracy（scale ごと、random-init、D2、Q1）、1-shot で `materially above` の数
   - U3：類似度の平均（同じ scale、順位の差ごと、pretrained と random-init、random-init どうし）
   - U4：対象の study とクラスの数、balanced accuracy、ラベルの内訳
   - U5a：対象の人数と study の数、balanced accuracy、ラベルの内訳
   - 逸脱と再実行の有無、commit、tag、監査用 zip の2つの場所と sha256
5. ここで止める。

## S2. U5b（Q5 の E の後）

本人が「U5b を実行して」と伝えた後に行う。

1. Q5 の結果の tag（`b31-posthoc-q5-results-v1`）があることを確認する。なければ実行しない。
2. U5b を1回実行し、`artifacts/b31_posthoc_set3_u5b_results_v1.md` と `.json` に書く。
3. commit し、local で tag `b31-posthoc-set3-u5b-results-v1` を打つ。
4. 監査用 zip を作る（名前：`b31_audit_posthoc_set3_u5b_v1_<実行日YYYYMMDD>.zip`。`artifacts/audit/` と `~/Desktop/` の2か所。sha256 の一致を確認する）。
5. 報告して止める。
