# CC 指示書：ext1 の事前登録の凍結と、取得・前処理の起動の準備（v1）

- 作成日：2026-12-01
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 前提：tag `ext1-unseen-feasibility-v1`（`GO (A)`）と `ext1-pipeline-pilot-v1`（`PASS (functional)`）
- **最終報告も途中の説明も、すべて日本語で書く。**

## 0. 位置づけと時間の制約

- 学習に使われていない study での確認研究（ext1）を始める。b31 で事後に見つけた結果を、事前登録した仮説として確かめる。
- **本人は今日あと 2〜3 時間で帰宅する。帰宅前に、取得と前処理の job を本人が起動したい。** そのため、この指示書では「起動に必要なもの」だけを先に仕上げる。解析の code は、この指示書では作らない（次の指示で作る）。
- 順番を守る：**事前登録の凍結（tag）→ 新しい study のデータの取得**。凍結の前に、新しい study の画像を取得しない。
- b31 の解析は再実行しない。既存の結果、tag、凍結済みのファイルは変更しない。

## 予想時間

| 段階 | 誰が | 内容 | 予想時間 |
|---|---|---|---|
| R1 | CC | 事前登録の文書と config の作成、凍結 | 20〜30分 |
| R2 | CC | 対象の被験者の一覧と、取得するファイルの一覧 | 15〜20分 |
| R3 | CC | run ごとの処理の独立性の確認（b31 の1人、CPU） | 15〜20分 |
| R4 | CC | 取得と前処理の起動 script、dry-run、起動コマンドの報告 | 30〜40分 |
| 夜間 | 本人 | 取得（約 240 GB） | **1〜3時間（1時間超）** |
| 夜間 | 本人 | 前処理（約 700人、同時に 12 process まで） | **約 10〜40時間（3時間超）** |

R1〜R4 の合計は 1.5〜2 時間を目標とする。GPU は使わない。

## 禁止

- 凍結（R1 の tag）より前の、新しい study の画像の取得
- CC による、取得と前処理の本番の起動（本人がターミナルから起動する）
- embedding の抽出、probe、解析
- 前処理の code と規則の変更
- tag の削除と移動。誤って打った場合は、新しい名前で打ち直して経緯を記録する
- **下の事前登録の内容の変更。** あいまいな点は、凍結の前に解釈を決めて文書に書く
- push

守ること：commit や tag の操作を、前の段の成否に関係なく次が動く書き方でつながない。起動コマンドは、変数に頼らず path をすべて書いた1行にする。

---

# R1. 事前登録の凍結

次の内容を、そのまま `artifacts/ext1_prereg_plan_v1.md` と `.yaml` に書く。数値と規則は変えない。この指示書の全文も repo に保存する。commit し、local で tag **`ext1-prereg-freeze-v1`** を打つ。

## 事前登録の内容

### A. 対象

- **study**：次の10個（学習に使われておらず、対象の一覧が固定された後に公開されたもの）。
  ds008579、ds008985、ds008765、ds004665、ds008919、ds009062、ds008557、ds008942、ds008844、ds008507
- ds007544 は使わない。ds008557 と同じ project で参加者が重なる可能性があり、公開日も一覧の固定の直後で境界上にあるため。
- **被験者**：各 study の適格者の全員。適格とは、binary sex が明確で、`rest_plain` の BOLD が1つ以上あり、T1w があること。model output を使った選択はしない。
- **前処理と選択の後**：凍結済みの run と clip の選択の規則（K = 18）を満たした被験者を「含めた被験者」とする。
- **study の維持**：含めた被験者に、女性が5人以上、男性が5人以上いる study だけを使う。
- **中止の規則**：維持された study が8未満なら、`EXT1 = STOP` として、解析に進まない。条件を緩めない。

### B. 入力

- 取得する raw は、`rest_plain` の run と T1w だけとする。ただし R3 の確認が通った場合に限る。
- 前処理は、ReadyNeuro の code（commit `23ddb77`）と、pilot で使った software（FreeSurfer 8.2.0、FSL mcflirt 2111.0、ANTs 2.6.5）で行う。code と規則は変えない。入力に置くファイルを限定することで、run を絞る。
- 限界として明記する：前処理は、公開されている入力を bit 単位では再現しない（pilot の判定は `PASS (functional)`）。

### C. 特徴

- pretrained：13 checkpoint の mean1024_K18
- random-init：5 seed（101、202、303、404、505）の mean1024_K18
- D2：b31 と同じ18特徴
- Q1：b31 と同じ定義の2つ。(i) 絶対座標の格子は、b31 で固定した範囲（x −77〜67、y −115〜77、z −49〜71）をそのまま使い、範囲の外の座標は端の cell に入れる。(ii) 相対座標

### D. fold と probe

- outer は 5-fold。study × sex の層ごとに、`SHA256(study_id|subject_id|sex|ext1-fold-v1)` の昇順で並べ、順に fold 0〜4 へ割り当てる。
- inner は、training 側で同じ方法（文字列は `ext1-inner-v1`）により 4-fold を作る。
- probe は b31 の primary と同じ（StandardScaler、同じ logistic regression、同じ C grid、選択の基準も同じ）。

### E. 仮説と判定

**H1（study の読みやすさ）**

- 指標：維持された study にわたる、OOF の balanced accuracy。
- 次の3つをすべて満たせば `H1 CONFIRMED`、そうでなければ `H1 NOT CONFIRMED`。
  - (a) 13 checkpoint のうち7以上で、pretrained − random-init の 5-seed 平均 >= 0.095238、かつ 5 seed 中 4 以上で pretrained の方が高い。
  - (b) 13 のうち7以上で、pretrained − D2 >= 0.095238。
  - (c) 13 のうち7以上で、pretrained − （Q1 の2つのうち高い方）>= 0.095238。

**H2（性別は、入力の統計を超えて読めない）**

- 方法：b31 の U5 と同じ（study を1つずつ除く交差検証、study で均等にした重心による最近傍の分類、あわせた balanced accuracy、study の中での sex の並べ替え 1,000 回）。
- 次の2つをすべて満たせば `H2 CONFIRMED`、そうでなければ `H2 NOT CONFIRMED`。
  - (a) D2 で、balanced accuracy >= 0.60、かつ p <= 0.05。
  - (b) 13 checkpoint のうち7以上で、pretrained − D2 < 0.05。

**非対称**

- `H1 CONFIRMED` かつ `H2 CONFIRMED` の場合に限り、`ASYMMETRY CONFIRMED` とする。

**H3（副次。確認の主張はしない）**

- 方法：b31 の U4 と同じ（未知の study での Manufacturer の識別、study 単位の並べ替え 1,000 回）。
- Manufacturer の文字列は、大文字にそろえたうえで、`SIEMENS` を含むものを Siemens、`PHILIPS` を含むものを Philips、`GE` で始まるものを GE とする。
- 特徴の組ごとに、p <= 0.05 なら `manufacturer decodable in unseen studies` とする。記述として報告する。

**記述として報告するもの**（判定には使わない）

- 13 checkpoint の値の一覧、scale ごとの seed 平均
- 少数例での識別（b31 の U2）、study が特徴のばらつきに占める割合（b31 の U1）
- Q1 の (i) と (ii) での性別の識別、pretrained での性別の識別

### F. 行わないこと

- causal-reliance の解析は行わない。
- scale に沿った傾向の検定は行わない。「scale の効果」「scale によって変化した」とは書かない。
- 上に書いていない解析を、結果を見た後に足さない。足す場合は、探索と明記して別に報告する。

### G. 記録

- 解析は各1回。結果を見た後の仕様変更や再実行はしない。
- 逸脱は、amendment として新しいファイルに記録し、新しい名前の tag を打つ。
- **embedding の抽出を始める前に、本人が、この事前登録を第三者の時刻が残る場所にも記録する。**

---

# R2. 対象の被験者と、取得するファイルの一覧

1. `artifacts/ext1_unseen_candidate_studies_v1.csv` と、取得済みの metadata から、A の条件で被験者の一覧を作る。
2. 被験者ごとに、取得する `rest_plain` の BOLD、その sidecar、T1w のファイルと size を一覧にする。画像はまだ取得しない。
3. 出力：`artifacts/ext1_cohort_subjects_v1.csv`、`artifacts/ext1_fetch_manifest_v1.csv`
4. study ごとの人数（女性、男性）、総容量、dataset の version を報告する。

R2 は、R1 の tag の後に行う。

# R3. run ごとの処理の独立性の確認

目的：`rest_plain` の run と T1w だけを入力にして作った結果が、すべての run を入力にして作った結果と、その run について同じになることを確かめる。

1. 対象：pilot の被験者 `ds000030 / sub-11104`（すべての run で作り直したものがある）。
2. T1w と `rest_plain` の run だけを置いた入力から、同じ code と software で入力を作る。出力先は専用の directory にする。
3. `rest_plain` の run について、pilot で作り直したものと比べる。
   - その run の信号、平均、SD、scale、および mask、patch の数、座標が、すべて bit 単位で一致 → `RUN INDEPENDENCE: PASS`
   - それ以外 → `RUN INDEPENDENCE: FAIL`。違いを報告して**止まる**。本人が、すべての run を取得するかどうかを決める。
4. 出力：`artifacts/ext1_run_independence_check_v1.md` と `.json`

# R4. 取得と前処理の起動の準備

本人が帰宅前に1回だけ起動し、夜間に無人で進む形にする。

## 取得の script

- `artifacts/ext1_fetch_manifest_v1.csv` のファイルを、専用の directory に取得する。
- 完了したファイルは飛ばす。途中のファイルは取り直す。
- 通信の失敗に備えて、失敗したファイルだけを自動で取り直す（最大5巡）。
- 取得の後に、size と checksum を照合し、report を保存する。**照合の合否は、取得元が返す値の形式を実際に確かめたうえで判定する**（以前、ETag の文字列の形式を取り違えて、全件を不合格と誤判定したため）。

## 前処理の script

- **被験者単位で進める。** 必要なファイルがすべて照合を通った被験者だけを処理する。通らなかった被験者は飛ばして一覧にする（1つの失敗で全体を止めない）。
- 同時に動かす process は 12 まで。1 process あたり 1 thread。
- 完了した被験者は飛ばす。途中で止まった出力は、時刻つきの名前に移してからやり直す。
- 被験者ごとに、成否、所要時間、error の内容を記録する。失敗した被験者は、自動では1回だけやり直す。
- 出力先は専用の directory とする。公開されている入力や、凍結済みの tree と重なる出力先は拒否する。
- `ext1-prereg-freeze-v1` の tag がなければ、起動を拒否する。
- `--i-am-the-user-starting-a-long-job` がなければ、起動を拒否する。

## 起動コマンド

- **取得 → 照合 → 前処理が、1回の起動で順に進む**形にする。照合を通った被験者がいれば、前処理に進む。
- `tmux` の中で動く、path をすべて書いた1行にする。
- log の場所、進み具合の確認方法、完了の確認方法、途中で止まった場合の再開方法を書く。

## dry-run

GPU も画像の取得も伴わない dry-run で、一覧の読み込み、出力先、拒否の条件、並列の設定を確かめる。

## 報告

commit し、次を報告して止まる。

- R1：tag と commit
- R2：study ごとの人数、総容量
- R3：判定
- R4：**起動コマンド**、所要時間の見積もり（1時間超、3時間超を明示）、必要な disk の容量、同時に使う memory の見積もり
- 判断せずに残した点

監査用 zip（名前：`ext1_audit_prereg_freeze_v1_<実行日YYYYMMDD>.zip`）を `artifacts/audit/` と `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に置き、sha256 の一致を確認して、目録に追記する。
