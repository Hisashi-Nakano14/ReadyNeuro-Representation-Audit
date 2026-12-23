# CC 指示書:EXT2 週末の無人運転の前の、実データでの通し確認(smoke、label を使わない)v1

- 作成日:2026-12-09
- repo:`~/CortexMAE-ReadyNeuro`
- branch:`research/readyneuro-domain-audit`(**local のみ。push しない**)
- 前提 tag:`ext2-analysis-code-freeze-v1`、`ext2-chain-v1`、`ext2-ds007857-chain-v1`(ae2a045)
- 報告は日本語
- 構成:**第1部**(CC の準備)→ **本人が起動(1〜1.5 時間)** → **第2部**(CC の判定)

---

## 1. 位置づけ

2 つの chain は、金曜の夕方から週末にかけて無人で動く。その中に、実データで一度も動かしていない経路が残っている。

- 主解析の chain:固定済みの特徴量の code を、実データの shard と変換に当てる経路。SCALE と build の QC の行列式の照合を含む。chain の段としての select、抽出、verify。
- ds007857 の chain:本物の build の経路(`load_build_module` から `cmd_build_one` まで)。剛体の水準を、本番の build の関数で作る経路。初めて扱う study のデータ。

ext1 では、こういう経路で 3 回止まった。週末に止まると、月曜まで誰も気づかない。金曜までに、少人数の実データで、label を使わない段を端から端まで通しておく。

**通すのは、label を読まない段だけ。** `analyze` と `analyze_ds007857` は動かさない。分類、相関、検定を行わない。

問題が見つかった場合、CC は直さずに報告する。直し方は F が次の指示書で決める。

---

## 2. 予想時間

| 段階 | 担当 | 予想時間 | 備考 |
|---|---|---|---|
| 第1部 準備(K1〜K5) | CC | 40〜60分 | |
| smoke の実行 | **本人** | **1〜1.5 時間** | builder と GPU を使う。CC が run plan で見積もり直す |
| 第2部 判定(L1〜L3) | CC | 15〜20分 | |

3時間を超える計算はない。

---

## 3. 禁止

1. push。既存 tag の移動と削除。既存の file の書き換え。固定済みの code と、2 つの chain の code を変えること。
2. 動いている build、待機中の主解析の chain、ds007857 の取得に触ること。
3. **本番の出力先に書くこと。** `build_affine_v1/`、`chain_v1/`、`ds007857/build_rigid/`、`ds007857/build_affine/`、`ds007857/chain_v1/` に、何も書かない。smoke の出力は `smoke_v1/` だけに置く。
4. 実データに対する builder の実行と、GPU を使う処理。本人が起動する。
5. `--i-am-the-user-starting-a-long-job` の使用。
6. label を含む file を開くこと。`analyze` と `analyze_ds007857` を動かすこと。
7. ext1 と b31 の script を CLI として実行すること。`--help` も不可。
8. CC が動かす test は、4 thread まで、memory 16 GiB まで。
9. 付録 A の文言を変えること。
10. 問題を見つけたときに、code を直すこと。

---

## 4. 第1部:準備(CC、40〜60分)

### K1 状態確認と記録(10分)

1. `git status` が clean、前提 tag。`BUILD_STATUS.json`、`CHAIN_STATUS.json`、ds007857 の取得の状態。
2. `artifacts/ext2_notes_20261209_v2.md` に、12/9 の 2 回目の確認の内容を書く。
   - ds007857 の R での coverage の扱い。builder の run ごとの関門として当たること。全部の run が落ちた被験者は E1 になること。ext1 と同じであること。
   - 前の報告の「E2 は A だけに定義がある」と、`select_eligibility.json` の注記の文言が不正確だったこと。動きは変わらないので、code は直さないこと。
   - A の明示の E2 は、構造上ほぼ当たらないこと。被覆の低さは、E1 か、R と A で選ばれる run の違いとして現れること。
   - 並列の bug の原因と、主解析の chain と固定済みの code には同じ問題がないこと。

### K2 判定基準の固定(5分)

付録 A の本文を、文言を変えずに `artifacts/ext2_smoke_criteria_v1.md` に書く。commit する。tag `ext2-smoke-criteria-v1`。timestamp は付けなくてよい。

### K3 smoke の script(20〜30分)

`scripts/ext2_smoke_v1.py` を作る。5 章のコマンドで、そのまま動くようにする。

**原則**
- 2 つの chain と同じ関数を、import して呼ぶ。写して変えない。
- 対象の被験者と、出力先だけを変える。chain の code を変えないと対象や出力先を変えられない箇所があれば、準備を止めて報告する。
- 出力先は `/data1/test/readyneuro/ext2/smoke_v1/`。
- guard flag がなければ、計画を標準出力に出して終了する。何も書かない。
- `participants.tsv` を開かない。

**A の部:主解析の chain の、label を読まない段**
- 対象:canary の 9 人。入力は、本番の build の出力(`build_affine_v1/`)を読むだけ。
- 段:`build_check` に当たる QC の読み取り → `select_A` → `extract_A`(4 モデル)→ `verify` → `features`。
- 4 モデル:22373h の seed 42、random-init の seed 101、`hcpya-native` の seed 42、`hcpya-mni` の seed 42。
- `extract_R_hcpya` に当たる経路も通す。R の 9 人、`hcpya-native` の seed 42 と `hcpya-mni` の seed 42。
- `features` は、固定済みの `ext2_features_v1.py` を使う。A の D2、Q1、GEO、DENSE(n = 6、12、24)、SCALE。R の DENSE。

**B の部:ds007857 の chain の、label を読まない段**
- `FETCH_VERIFIED.json` がなければ、B の部は起動しない。
- 対象:2 人。取得の一覧で、BOLD の容量が中央の順位の 2 人(同順位は ID の昇順)。label を見ない。
- 段:`build`(R と A、本物の経路)→ `build_check` → `select`(R と A)→ `extract`(4 モデル、R と A)→ `verify` → `features`(R と A)。
- build は 2 並列。builder、環境は本番と同じ。scratch は被験者ごとに消す。

**資源**
- 段は順番に動かす。同時に動かさない。
- どの段も、memory を制限した scope の中で動かす。上限は 32 GiB、swap なし。本番の build(上限 180 GiB)が動いているため。
- GPU は、chain と同じ使い方をする。

**出力**
- `SMOKE_STATUS.json`:段ごとの状態。
- `SMOKE_COMPLETE.json`:付録 A の確認ごとの結果と、根拠の数値。
- 失敗した段があっても、ほかの部は続ける(A の部が失敗しても、B の部を動かす)。

### K4 test(5〜10分)

合成データで、script の流れを通す。CPU、4 thread まで。確認ごとの合否が `SMOKE_COMPLETE.json` に正しく書かれること。失敗した段があっても、ほかの部が動くこと。

### K5 run plan・commit・報告(5〜10分)

1. `artifacts/ext2_smoke_run_plan_v1.md` を書く。起動コマンド、段ごとの予想時間、終わったときの見え方。
2. commit する。tag `ext2-smoke-prep-v1`。
3. 報告する。READY か。対象の被験者。予想時間。起動コマンドが 5 章と同じであること。逸脱。

**ここで止まる。起動は本人が行う。**

---

## 5. 本人の起動(1〜1.5 時間)

ds007857 の取得が終わり(`FETCH_VERIFIED.json` がある)、CC が READY と報告した後に実行する。

```sh
tmux new-session -d -s ext2_smoke_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_smoke_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_smoke_v1_console.log"
```

進み具合の確認:

```sh
cat /data1/test/readyneuro/ext2/smoke_v1/SMOKE_STATUS.json
```

終わると `/data1/test/readyneuro/ext2/smoke_v1/SMOKE_COMPLETE.json` ができる。

---

## 6. 第2部:判定(CC、15〜20分)

本人が「smoke が終わった」と伝えた後に始める。

### L1 判定

`SMOKE_COMPLETE.json` を読み、付録 A の確認ごとに、通過か不通過かを書く。計算をやり直さない。

### L2 不通過があった場合

- 止まった段、エラーの全文、原因の見立て、直すとしたらどの file のどこか。
- **直さない。** 固定済みの code に関わる場合は、そのことを明記する。

### L3 報告・zip

1. `artifacts/ext2_smoke_report_v1.md` を書く。
2. commit する。tag `ext2-smoke-v1`。
3. `artifacts/audit/ext2_audit_smoke_v1_YYYYMMDD.zip` を作る。notes v2、基準、script、run plan、報告、`SMOKE_COMPLETE.json`、console log、sha256。license、raw、shards、重みは入れない。
4. `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に写す。sha256 の一致を確かめる。索引に 1 行を足す。
5. 報告する。
   - 判定の label。
   - 確認ごとの結果と数値。
   - 不通過があれば、L2 の内容。
   - 実測の時間。本番の見積もり(select、抽出、特徴量)を直す必要があるか。
   - build、主解析の chain の状態。
   - 逸脱。

**ここで止まる。ds007857 の chain の起動は、本人が行う。**

---

## 付録 A:`artifacts/ext2_smoke_criteria_v1.md` の本文

以下を、文言を変えずに書き写す。

```markdown
# EXT2 smoke 判定基準 v1

- 固定日:2026-12-09
- 目的:週末の無人運転の前に、実データで動かしたことのない経路を通す。
- smoke は label を読まない。分類、相関、検定を行わない。
  analyze と analyze_ds007857 は動かさない。
- smoke の出力は、本番の解析に使わない。本番の chain は、すべてを最初から作る。

## A の部:主解析の chain の経路(canary の 9 人)

A1 QC の読み取り
本番の build が書いた QC の記録と変換を、9 人すべてで読める。E1、E3、E4 に
当たる被験者がいない。

A2 select
9 人すべてが選ばれる。run、frame の数、K18 と K16 の block が、R と同じ。

A3 抽出
4 つのモデルの A の embedding が、9 人すべてで、pilot v2 の embedding と
bitwise に一致する。

A4 R の HCPYA の抽出
R の 9 人について、hcpya-native の seed 42 と hcpya-mni の seed 42 の抽出が終わる。
形が正しく、NaN と Inf がない。

A5 verify
chain の verify が通る。

A6 特徴量
固定済みの特徴量の code が、9 人すべてで終わる。
- A の D2 と Q1 が、pilot v2 の値と一致する(差が 1e-12 以下)。
- GEO、DENSE(n = 6、12、24。OCC、INT、全体)、SCALE に、NaN と Inf がない。
- 平均画像と SD の画像の member が、R と A の 9 人すべてにある。
- SCALE と build の QC の行列式の照合が、code の中の基準で通る。
- SCALE1 から戻した行列式が、pilot v2 の行列式と一致する(相対の差が 1e-6 以下)。

## B の部:ds007857 の chain の経路(2 人)

B1 build
2 人について、R と A の build が、本物の経路で終わる。shard の検証が通る。
変換と QC の記録がある。

B2 A の幾何
2 人とも、行列式が 0.5 以上 2.0 以下。体積の整合が 5% 以内。

B3 select
R と A の select が終わる。選ばれた run が rest の run である。

B4 抽出
4 つのモデルの抽出が、R と A の 2 人で終わる。形が正しく、NaN と Inf がない。

B5 verify と特徴量
verify が通る。固定済みの特徴量の code が、R と A で終わる。NaN と Inf がない。

## 判定の label

- SMOKE_PASS:A1〜A6 と B1〜B5 がすべて通過。
- SMOKE_FAIL:どれかが不通過。
- SMOKE_INCOMPLETE:完走しなかった。または、確認できなかった項目がある。

B の部の不通過のうち、対象の 2 人のデータそのものに原因がある場合
(例:その被験者の全 run が coverage の基準を満たさない)は、その旨を書く。
経路の誤りとは区別する。

label は CC が付ける。不通過があっても、CC は code を直さない。
```
