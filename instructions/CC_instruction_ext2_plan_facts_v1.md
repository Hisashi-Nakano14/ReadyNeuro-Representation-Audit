# CC 指示書:EXT2 解析計画の固定に必要な事実の確認(読むだけ)v1

- 作成日:2026-12-08
- repo:`~/CortexMAE-ReadyNeuro`
- branch:`research/readyneuro-domain-audit`(**local のみ。push しない**)
- 前提 tag:`ext2-build-affine-prep-v1`、`ext2-processing-plan-v1`
- 報告は日本語

---

## 1. 位置づけ

affine の本番 build(`ext2_build_affine_v1`)が動いている。終わるのは 12/11(金)の夕方の見込み。

その間に、解析計画(事前登録の第2部)を固定する。固定する文に、定義を正確に書くため、凍結済みの code と記録から事実を確認する。

この指示書は、読んで答えるだけ。解析計画は F が書く。CC は書かない。

---

## 2. 予想時間

| 作業 | 担当 | 予想時間 |
|---|---|---|
| Q1〜Q10 の確認と記録 | CC | 20〜30分 |
| commit・zip・報告 | CC | 10分 |

本人がターミナルから実行するものはない。

---

## 3. 禁止

1. push。既存 tag の移動と削除。既存の file の書き換え。
2. **動いている build に触ること。** tmux の session、scope を止めない。`build_affine_v1/` の中に書かない。読むのは `BUILD_STATUS.json` だけ。
3. CPU や memory を多く使う処理。build が 8 process と最大 180 GiB を使っている。
4. label を含む file を開くこと。`participants.tsv`、`selection.json` など。
5. 解析のコードを書くこと、動かすこと。解析計画を書くこと。
6. ext1 と b31 の script を CLI として実行すること。`--help` も不可。読むこと、関数を import して合成データで動かすことはよい。
7. `--i-am-the-user-starting-a-long-job` の使用。
8. 画像データの取得。

---

## 4. 確認する項目

答えは、凍結済みの code と記録の、file と行を添えて書く。推測で埋めない。分からない項目は「分からない」と書く。

### Q1 D2 の 18 特徴量

18 個それぞれについて、表にする。

| 列 | 内容 |
|---|---|
| 名前 | code の中の名前 |
| 定義 | 1 行 |
| 信号の値を使うか | はい / いいえ |
| 入力 | patch の有無、座標、信号の値、時間の長さ、など |

「信号の値を使わず、patch の有無と位置だけで決まる」特徴量はどれか。判断に迷うものは、迷う理由を書く。

### Q2 ext1 の性別の識別(H2)

- 手順を、順に書く。標準化の有無と、その範囲(学習側だけか)。centroid の作り方。距離。外す単位。
- balanced accuracy の定義。全員をまとめて 1 つ出すのか、study ごとに出して平均するのか。
- p 値の出し方。
- H2 と ASYMMETRY の判定の規則。事前登録の文を引用する。
- 13 checkpoint の値を、どうまとめていたか。

### Q3 ext1 の少数例での study の識別(U2)と U1

- U2 の手順。study あたりの例の数、例の選び方、反復の回数、seed、指標。
- U1 の手順を 1〜2 行で。

### Q4 ext1 の study の識別(H1 の量)

probe、fold、指標。fold は被験者の一覧に結び付いているか。対の cohort が 648 人より少なくなった場合、fold をどう扱えるか。

### Q5 Q1 の定義

- (i) と (ii) のそれぞれの定義。
- 固定の範囲の外に出た patch を、どう扱っているか。捨てるのか、端の cell に寄せるのか。

### Q6 select が決めるもの

- run、frame、K18 と K16 の block の選び方。
- affine の入力でやり直したとき、変わりうるもの。pilot では 9 人とも剛体と同じだった。

### Q7 抽出の時間と GPU

- ext1 の実測。1 モデル、648 人あたりの時間。GPU の memory の使用量。
- affine の入力は 1.38 倍。時間と memory がどう変わる見込みか。pilot の抽出の実測があれば使う。
- 1 基の GPU で、複数のモデルの抽出を並行できるか。code から言える範囲で。
- 抽出するモデルの数。A の 648 人に 24 モデル(13 + random-init 5 + hcpya 6)、R の 648 人に hcpya の 6 モデル。全体の時間の見積もり。

### Q8 再利用できる code

ext1 の解析の code(v4)と chain(v3)のうち、次を分けて一覧にする。

- そのまま import して使える関数。
- 少し変えれば使えるもの。何を変えるか。
- 新しく書く必要があるもの。

対象は、性別の識別、study の識別、U1、U2、特徴量(D2、Q1)、select、抽出、検証。

### Q9 ds007857

取得しない。feasibility の表と、公開されている metadata から答える。

- bold の run の数。被験者あたりの容量。
- 前処理の時間の見積もり。298 人 × 2 水準(剛体と affine)、8 並列。
- 取得の方法。ext1 と同じでよいか。取得にかかる時間の見込み。
- 取得、前処理(2 水準)、抽出までを足した容量。今の空きと、affine の 648 人分(約 548 GB)を引いた残りに入るか。

### Q10 build の進み具合

`BUILD_STATUS.json` を読む。完了、失敗、残りの人数。canary の状態。

---

## 5. 記録と報告

1. 答えを `artifacts/ext2_analysis_plan_facts_v1.md` に書く。
2. commit する。tag `ext2-plan-facts-v1`。
3. `artifacts/audit/ext2_audit_plan_facts_v1_YYYYMMDD.zip` を作る。答えの file、`git log` と tag の一覧、sha256。
4. `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に写す。sha256 の一致を確かめる。索引に 1 行を足す。
5. Q1〜Q10 の答えを、報告として出す。指示からの逸脱があれば書く。

**ここで止まる。解析計画と解析のコードには手をつけない。**
