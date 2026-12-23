# CC 指示書:EXT2 解析の code と chain の準備(追補 1 の固定を含む)v1

- 作成日:2026-12-08
- repo:`~/CortexMAE-ReadyNeuro`
- branch:`research/readyneuro-domain-audit`(**local のみ。push しない**)
- 前提 tag:`ext2-analysis-plan-v3`(3d01e87)、`ext2-processing-plan-v1`、`ext2-plan-facts-v1`、`ext2-pilot-v1`
- 報告は日本語
- 構成:CC の準備 → **本人が chain を起動(build の完了を待って自動で進む)**

---

## 1. 位置づけ

affine の本番 build が動いている。終わるのは 12/11(金)の夕方の見込み。解析計画 v3 は固定済み。

この指示書で行うこと。

1. 解析計画 v3 の追補 1 を固定する。固定の報告で CC が挙げた 2 点への答え。
2. 解析の code と、特徴量の code を書く。合成データで test する。
3. build の完了を待って自動で進む chain を書く。合成データで端から端まで通す。
4. test と rehearsal がすべて通ったら、code を固定する。
5. ds007857 の取得の準備をする。

label と、特徴量や embedding を結合する計算は、chain の最後の段(`analyze`)でだけ行う。CC は実データで解析を動かさない。

ds007857 の処理の chain(build、select、抽出)は、次の指示書で扱う。ds007857 の解析の関数は、この指示書で書いて固定する。計画が「解析の内容と code は、主解析の前に固定する」と定めているため。

---

## 2. 決定事項

| 項目 | 決定 |
|---|---|
| SCALE1 の 1 次元の分類 | 本文どおりに実装し、性質を併記する。加えて、識別器によらない量(AUC)を追補 1 で足す |
| mean と std の member がない被験者 | DENSE を使う解析からだけ除く。止まらない。追補 1 で定める |
| 抽出の方式 | ext1 の 2 part の方式のまま。並行の方式に変えない |
| ds007857 | 取得の準備と、解析の関数まで。処理の chain は次の指示書 |

---

## 3. 予想時間

| 段階 | 担当 | 予想時間 | 備考 |
|---|---|---|---|
| H1〜H9 準備 | CC | 3〜5時間 | build が動いているので、資源を抑える(4 章の 3) |
| chain の起動 | 本人 | 数分 | build の完了まで待機する。待機中は資源を使わない |
| **chain の本体(build の完了の後)** | 自動 | **約 24〜26 時間** | **3時間超。** 抽出が約 20.5 時間、select と特徴量が各約 1 時間、解析が 1〜2 時間。CC が run plan で見積もり直す |
| ds007857 の取得 | 本人 | 約 1 時間 | 91 GB。build の間に行ってよい |

---

## 4. 禁止

1. push。既存 tag の移動と削除。既存の file の書き換え。
2. 動いている build に触ること。読むのは `BUILD_STATUS.json` だけ。
3. **資源の上限**:CC が動かす test と rehearsal は、4 thread まで、memory 16 GiB まで。GPU を使わない。build が 8 process と最大 180 GiB を使っている。
4. 実データで、解析の code、特徴量の code、chain を動かすこと。guard flag なしでの起動(何も書かない)はよい。
5. `--i-am-the-user-starting-a-long-job` の使用。
6. label を含む file を開くこと。test と rehearsal の label は、合成のものだけを使う。
7. ext1 と b31 の script を CLI として実行すること。`--help` も不可。関数を import して使うことはよい。
8. 計画 v3 と追補 1 にない解析を足すこと。計画の定義を変えること。
9. 付録 A と付録 B の文言を変えること。
10. 画像データの取得。ds007857 の取得は本人が行う。
11. FreeSurfer license の内容を、repo、zip、報告に入れること。

---

## 5. 作業(CC、3〜5時間)

### H1 状態確認(3分)

`git status` が clean、branch、HEAD、前提 tag。`BUILD_STATUS.json` を読む。`df -h /data1`。

### H2 追補 1 の固定(10分)

**H3 以降より先に行う。**

1. 付録 A の本文を、文言を変えずに `artifacts/ext2_analysis_plan_v3_amendment1.md` に書く。
2. commit する。tag `ext2-analysis-plan-v3-amend1`。
3. DigiCert で RFC 3161 timestamp を付ける。再試行は 1 回まで。FreeTSA は使わない。

### H3 解析の code(60〜90分)

`scripts/ext2_analysis_v1.py` を作る。

**原則**
- 計画 v3、付属の file、追補 1 のとおりに実装する。
- ext1 の凍結済みの関数は、import して使う。写して変えない。
- label を読むのは、`analyze` の入口だけ。ほかの関数は、label の file の path を受け取らない。
- bootstrap の 5,000 個の標本は、最初に一度作って保存し、sha256 を記録する。
- **実データでは 1 回だけ。** 結果の file があれば、起動を拒否する。
- 出力は、付録 B の項目。`ext2_results_v1.json` と、要約の md。
- 要約の md は、数値を機械的に埋める。解釈の文は、計画 3.6 の表の該当する行の文を、そのまま出す。CC が文章を足さない。

**`analyze` の流れ**
1. 適格の判定。E1〜E5 を水準ごとに数える。対の cohort を作る。
2. 止める規則。不適格が 33 人以上なら止まる。study の保持(女性 5 人以上、男性 5 人以上)を当てはめ、8 study 未満なら止まる。
3. 一致の確認(計画 3.10)。差が 1e-12 を超えたら止まる。
4. 主解析(計画 3.1〜3.9)。
5. 副次の解析(S1〜S9、追補 1)。
6. 結果を書く。

止まるときは、理由と、そこまでに数えた人数を書く。識別の結果は書かない。

**ds007857 の解析**
計画 5 章の解析 1 と解析 2 の関数を、同じ file に入れる。入口は別にする(`analyze_ds007857`)。実行は後の chain で行う。

### H4 特徴量の code(30〜40分)

`scripts/ext2_features_v1.py` を作る。label を読まない。

- A の D2 と Q1:ext1 の `compute_features` を、凍結のまま使う。
- GEO:D2 の列 11〜17。
- DENSE:R と A。n = 6、12、24。DENSE-OCC、DENSE-INT、DENSE。定義は計画 2.3 と、付属の file の解釈。
- SCALE:`mni_to_t1_ras.txt` から。定義は付属の file の解釈。build の QC の行列式と一致することを確かめ、一致しない被験者がいれば止まって報告する。
- Q1 の、範囲の外に出た patch の数。
- mean と std の member がない被験者の一覧。追補 1 のとおり、止まらずに記録する。

### H5 test(40〜60分)

合成データ、CPU、4 thread まで。

1. ρ、ΔBA、区分、評価できるかの確認。既知の値で。
2. 分母が 0 以下の反復。−∞ と +∞ の扱い、回数の報告、端が有限でない場合。
3. bootstrap の標本が、R と A、すべての族で共通であること。同じ seed で同じ sha256 になること。
4. EMB。反復ごとに 13 個の BA を出し、平均してから ρ を作ること。
5. study を 1 つ除く感度分析と、但し書き。
6. 表現の大きな劣化の flag。下がる場合と、下がらない場合。
7. 時間方向の選択が違う被験者の、感度分析。
8. 一致の確認。一致する場合と、止まる場合。
9. 止める規則。33 人と、8 study。
10. S5。残差化を挟まない場合に、`u5_run` と同じ値になること。
11. S4。ridge の強さの選び方と、同点の場合。
12. S3。AUC が既知の値になること。1 次元の分類の性質。
13. DENSE。合成の shard から、cell の値、並びの順、member がない被験者の扱い。
14. SCALE。合成の行列から。
15. fold の部分集合。outer と inner。
16. ds007857 の解析 1 と解析 2。分割の seed。「評価できない」になる場合。
17. 答えが分かっている合成データ 2 種。
    - R にだけ、性別と関係する幾何を入れ、A で消す。ρ が 0 の近くになる。
    - R と A の両方に残す。ρ が 1 の近くになる。
18. 結果の file があるときの、再実行の拒否。
19. label を読む関数が `analyze` と `analyze_ds007857` の入口だけであること。code の検査で確かめる。

### H6 chain(40〜60分)

`scripts/ext2_chain_v1.py` を作る。6 章のコマンドで、そのまま動くようにする。ext1 の chain v3 の方法(memory を制限した scope、page cache の解放、再開、状態の file)を使う。

**起動の規則**
- guard flag がなければ、計画を標準出力に出して終了する。何も書かない。

**待機**
- `build_affine_v1/BUILD_COMPLETE.json` を 5 分おきに確かめる。
- `BUILD_ABORTED.json` が出たら、理由を書いて止まる。
- 待機中は、CPU、memory、GPU をほとんど使わない。

**段**

| 段 | 内容 | label |
|---|---|---|
| `build_check` | 完了と失敗の人数。canary の記録。QC から E1、E3、E4 を数える。33 人以上なら止まる | 読まない |
| `select_A` | A の入力で select をやり直す。E2 と E5 を数える。時間方向の選択を R と比べる | 読まない |
| `extract_A` | A の適格な被験者。24 モデル(13 checkpoint、random-init 5、HCPYA 6)。GPU 2 基、ext1 の 2 part の方式 | 読まない |
| `extract_R_hcpya` | R の 648 人。HCPYA の 6 モデル | 読まない |
| `verify` | ext1 と同じ検証。件数、形、NaN と Inf | 読まない |
| `features` | H4 の code | 読まない |
| `analyze` | H3 の code | **読む** |

**抽出の canary**
pilot v2 には、A の 9 人について、4 モデル(22373h の seed 42、random-init の seed 101、`hcpya-native` の seed 42、`hcpya-mni` の seed 42)の embedding がある。この 4 モデルの抽出が終わるたびに、9 人の embedding を bitwise に比べる。合わなければ止まる。

**終わりと停止**
- 全部終われば `CHAIN_COMPLETE.json`。
- 止まれば `CHAIN_STOPPED.json` に、段と理由を書く。
- `CHAIN_STOPPED.json` がある間は、同じコマンドでも起動しない。
- 状態は `CHAIN_STATUS.json`。短く保つ。
- 出力先は `/data1/test/readyneuro/ext2/chain_v1/`。

**起動時の点検**
- tag:`ext2-analysis-plan-v3`、`ext2-analysis-plan-v3-amend1`、`ext2-analysis-code-freeze-v1`、`ext2-chain-v1`。
- 解析と特徴量の code が、tag の commit のものと同じ。
- 24 モデルの重みがあり、sha256 が記録と合う。
- R の embedding(13 checkpoint と random-init 5)と、ext1 の fold がある。
- GPU が 2 基見える。
- `/data1` の空き。必要な量は CC が見積もって決める。
- ほかの ext2 の chain が動いていない。build の scope は動いていてよい。

**資源**
- `analyze` の bootstrap は、CPU を多く使ってよい。並列数と memory の上限は CC が決め、run plan に書く。
- 並列にしても、結果が並列数によらず同じになること。test で確かめる。

### H7 rehearsal(30〜40分)

合成データで、chain を端から端まで通す。rehearsal 用の root を使い、build の完了の印は偽のものを置く。

- 抽出は、合成の embedding を出す偽の実装に差し替える。本番のコマンド行の組み立ては、dry-run で確かめ、run plan に載せる。
- `features` と `analyze` は、本物の code を使う。
- import を含め、本番で初めて通る行を残さない。
- 資源は、4 thread まで、memory 16 GiB まで。

通す場合:
1. 正常に終わる。
2. `BUILD_ABORTED.json` が出て止まる。
3. 抽出の canary が合わずに止まる。
4. 一致の確認が合わずに止まる。
5. 不適格が 33 人以上で止まる。
6. 保持される study が 8 未満で止まる。
7. 途中で kill して、同じコマンドで再開する。
8. 結果の file があるときに、`analyze` が起動を拒否する。
9. mean と std の member がない被験者がいても、止まらずに進む。

rehearsal の出力は `/data1/test/readyneuro/ext2/scratch/` に置き、終わったら消す。

### H8 ds007857 の取得の準備(15分)

- 取得のコマンドと、照合の script を作る。方法は ext1 と同じ(S3 からの HTTPS、8 thread)。
- 取得先は `/data1/test/readyneuro/ext2/ds007857/raw/`。
- `participants.tsv` は取得に含めるが、開かない。
- コマンド、予想時間、照合の方法を `artifacts/ext2_ds007857_download_plan_v1.md` に書く。
- 取得は本人が行う。CC は取得しない。

### H9 code の固定・run plan・zip・報告(20分)

**H5 の test と H7 の rehearsal が、すべて通った場合だけ固定する。** 通らないものがあれば、固定せずに報告して止まる。

1. commit する。tag `ext2-analysis-code-freeze-v1`(解析と特徴量の code)、tag `ext2-chain-v1`。
2. code の固定の commit に、DigiCert で timestamp を付ける。
3. `artifacts/ext2_chain_run_plan_v1.md` を書く。起動コマンド、段ごとの予想時間と合計、終わる日時の目安、進み具合の見方、止まったときに見る file、機械が再起動した場合の手順。
4. `artifacts/audit/ext2_audit_analysis_code_v1_YYYYMMDD.zip` を作る。追補 1、code、test と rehearsal の記録、run plan、取得の計画、`git log` と tag の一覧、sha256。license、raw、shards、重みは入れない。
5. `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に写す。sha256 の一致を確かめる。索引に 1 行を足す。
6. 報告する(7 章)。

**ここで止まる。chain の起動と、ds007857 の取得は、本人が行う。**

---

## 6. 本人の起動

CC が READY と報告した後に、本人がターミナルから実行する。build が動いている間に起動してよい。build の完了を待って、自動で進む。

```sh
tmux new-session -d -s ext2_chain_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_chain_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_chain_v1_console.log"
```

進み具合の確認:

```sh
cat /data1/test/readyneuro/ext2/chain_v1/CHAIN_STATUS.json
```

- 終わると `/data1/test/readyneuro/ext2/chain_v1/CHAIN_COMPLETE.json` ができる。
- 止まると `/data1/test/readyneuro/ext2/chain_v1/CHAIN_STOPPED.json` ができる。

ds007857 の取得のコマンドは、CC の報告と `artifacts/ext2_ds007857_download_plan_v1.md` に出る。

---

## 7. 最終報告の項目

1. READY か、そうでないか。
2. 追補 1 の tag の hash と、timestamp の成否。
3. code の固定の tag の hash と、timestamp の成否。
4. H5 の test の 19 項目の結果。
5. H7 の rehearsal の 9 つの場合の結果。
6. chain の段ごとの予想時間と合計。3時間を超える段。終わる日時の目安。
7. chain の起動コマンド(6 章のものと同じであること)。
8. ds007857 の取得のコマンドと、予想時間。
9. 実装で置いた解釈。計画の文だけでは決まらなかった点。
10. build の進み具合と、canary の状態。
11. 指示からの逸脱。なければ「なし」。

---

## 付録 A:`artifacts/ext2_analysis_plan_v3_amendment1.md` の本文

以下を、文言を変えずに書き写す。

```markdown
# EXT2 解析計画 v3 追補 1

- 固定日:2026-12-08
- 追補の時点で、v3 の 0 章の「見ていないもの」は、まだ何も見ていない。
  label と、特徴量や embedding を結合する計算は、まだ行っていない。
  解析の code も、まだ書いていない。
- v3 の本文は変えない。次の 2 点を足す。
- どちらも、v3 の固定の確認の中で、実装の前に見つかった点である。

## 追補 1-1 S3 に、識別器によらない量を足す

理由
SCALE1 は 1 次元である。3.1 の識別(学習側での標準化と、cosine の最近傍)は、
1 次元では、学習側の平均を閾値にした分類になる。2 つの重心が同じ符号になると、
全員が同じ性別と予測され、BA は 0.5 になる。この場合の 0.5 は、大きさと性別の
関係が弱いことを意味しない。

足す量
SCALE1 の、性別に対する AUC。女性の値が男性の値より大きい確率として定義する。
(a) 全被験者での AUC。
(b) study ごとの AUC の、被験者数で重みを付けた平均。
区間は、3.3 と同じ bootstrap の標本での、2.5% 点と 97.5% 点とする。

ds007857 の解析でも、SCALE1 について (a) を出す。

v3 の S3 の BA は、そのまま報告する。上の性質を併記する。

## 追補 1-2 DENSE に必要な情報がない被験者

shard に、平均画像または SD の画像がない被験者は、DENSE を使う解析(S2 と、
ds007857 の DENSE)からだけ除く。人数を報告する。

その人数が、対の cohort の 5% を超えた場合、DENSE を使う解析を行わず、
その事実を報告する。

主解析と、ほかの副次の解析は、この被験者を含めて行う。
```

---

## 付録 B:結果の記録の項目

`ext2_results_v1.json` と要約の md に、次を入れる。項目は、結果を見る前に固定する。足さない。削らない。

**実行の情報**
- run の ID、日時。
- 計画と追補の tag。code の tag と commit。
- bootstrap の seed と、標本の sha256。

**cohort**
- 648 人からの内訳。E1〜E5 の人数。水準ごと。
- 対の cohort の人数。study ごとの人数と、男女の数。
- 保持された study。止める規則の判定。

**一致の確認**
- ext1 の記録の値、計算した値、差。

**主解析**(GEO と EMB のそれぞれ)
- BA_R、BA_A、ΔBA、ρ。それぞれの 95% 区間。
- 分母が 0 以下になった反復の回数。
- 評価できるかの判定。区分。
- 解釈の表の、該当する行の文。
- flag:U2 の R と A の値、差、但し書きの有無。
- study を 1 つ除く感度分析:それぞれの ρ、帯、但し書きの有無。
- study ごとの BA の、R から A への変化と符号。
- 時間方向の選択が違う被験者の人数。その被験者を除いた ρ。

**副次**
- S1〜S9 について、計画に書いた量。
- 追補 1-1 の AUC。1 次元の分類の性質の注記。
- 追補 1-2 で、DENSE から除いた人数。

**要約の md に書かないもの**
- 被験者ごとの予測と label。監査用に、別の file に保存する。zip には入れない。
- 計画の表にない解釈の文。
```
