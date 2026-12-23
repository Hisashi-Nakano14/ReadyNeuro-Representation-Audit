# CC 指示書:EXT2 ds007857 の取得のやり直しと、処理の chain の準備 v1

- 作成日:2026-12-09
- repo:`~/CortexMAE-ReadyNeuro`
- branch:`research/readyneuro-domain-audit`(**local のみ。push しない**)
- 前提 tag:`ext2-analysis-plan-v3`、`ext2-analysis-plan-v3-amend1`、`ext2-analysis-code-freeze-v1`(a797f80)、`ext2-chain-v1`、`ext2-processing-plan-v1`
- 報告は日本語
- 構成:CC の準備 → **本人が取得(約 40〜50 分)と、chain の起動を行う**

---

## 1. 位置づけ

解析計画 v3 の 5 章は、ds007857 を「外部の単一 study での確認」として、主解析の結果にかかわらず必ず実行すると定めている。実行の順番は主解析の後。解析の関数(`analyze_ds007857`)は、すでに固定されている。

この指示書で行うこと。

1. 12/9 の確認で出た点の記録と、残りの確認。
2. ds007857 の取得の script を、ext1 の実際の規則(builder の規則、全 run)で作り直す。
3. ds007857 の処理の chain を作る。主解析の chain の完了を待って、自動で進む。
4. 合成データで test と rehearsal を行う。

固定済みの解析と特徴量の code(`ext2_analysis_v1.py`、`ext2_features_v1.py`)は変えない。変える必要が出たら、変えずに止めて報告する。

---

## 2. 決定事項

12/9 の確認の報告で求められた 3 つの判断と、関連する点。

| 項目 | 決定 |
|---|---|
| ds007857 の取得 | ext1 の取得の一覧 v2 と同じ規則(builder の規則)で作り直す。v1 の script と命令は使わない |
| 値が全員同じ列の 3 つの問題 | code は変えない。確認の script と結果を記録に残す。S5 については、R の EMB に定数の列がないことを確かめる(J3) |
| 見積もりを直した run plan | 新しい file(v2)として残す。chain の code は変えない |
| 失敗した scope(`tools/alloc.py`) | そのまま残す。記録を消さない |
| ds007857 の chain の始まり方 | 主解析の chain が**完了**したら自動で始まる。主解析の chain が**止まった**場合は始めない |

---

## 3. 予想時間

| 段階 | 担当 | 予想時間 | 備考 |
|---|---|---|---|
| J1〜J9 準備 | CC | 2〜3時間 | build が動いているので、資源を抑える |
| ds007857 の取得 | 本人 | 約 40〜50 分 | build の間に行ってよい |
| ds007857 の chain の起動 | 本人 | 数分 | 主解析の chain の完了まで待機する |
| **ds007857 の chain の本体** | 自動 | **約 60 時間(概算)** | **3時間超。** build が 298 人 × 2 水準、抽出が 24 モデル × 2 水準。CC が run plan で見積もる |

---

## 4. 禁止

1. push。既存 tag の移動と削除。既存の file の書き換え。
2. 動いている build と、主解析の chain に触ること。読むのは状態の file だけ。
3. **資源の上限**:CC が動かすものは、4 thread まで、memory 16 GiB まで。GPU を使わない。
4. 固定済みの解析と特徴量の code を変えること。
5. 実データで、chain、特徴量の code、解析の code を動かすこと。J3 の確認(列の分散を数えるだけ)は例外として行ってよい。
6. `--i-am-the-user-starting-a-long-job` の使用。
7. label を含む file を開くこと。label を含む行を表示しうる検索を避ける。
8. ext1 と b31 の script を CLI として実行すること。`--help` も不可。
9. 画像データの取得。取得は本人が行う。
10. v1 の取得の script(`ext2_ds007857_fetch_v1.py`)を実行すること、消すこと。
11. 計画 v3 と追補 1 にない解析を足すこと。
12. FreeSurfer license の内容を、repo、zip、報告に入れること。

---

## 5. 作業(CC、2〜3時間)

### J1 状態確認(3分)

`git status` が clean、branch、HEAD、前提 tag。`BUILD_STATUS.json`。主解析の chain が起動されていれば `CHAIN_STATUS.json`。`df -h /data1`。

### J2 12/9 の確認の記録(10分)

1. 値が全員同じ列の確認に使った script と結果を、scratchpad から `artifacts/ext2_zero_variance_check_v1/` に写す。
2. `artifacts/ext2_notes_20261209_v1.md` に、次を書く。
   - ds007857 の取得を T1w と rest だけにした誤りと、その原因。
   - `extract_A` の見積もりの誤り(12.8 時間 → 17.0〜17.4 時間)。
   - `tools/alloc.py` の scope についての、12/8 の報告の訂正。
   - 値が全員同じ列の 3 つの問題と、「code は変えない」という決定。

### J3 R の EMB に定数の列がないことの確認(5分)

S5(残差化)は、学習側で値が一定の列があると、丸め誤差を拡大する。実データで起きないことを確かめる。

- 対象:ext1 の R の embedding。13 checkpoint と、random-init の 5 seed。表現は mean1024_K18。648 人。
- 数えるもの:列ごとに、最大と最小の差が 0 の列の数。あわせて、列ごとの分散の最小値。
- label を読まない。分類も相関も計算しない。
- 結果を `artifacts/ext2_notes_20261209_v1.md` に足す。

13 checkpoint のどれかに定数の列があった場合は、報告の先頭に書く。作業は続ける。

### J4 build の終了の見込み(10分)

- ext1 の本番の前処理の記録にある、被験者ごとの build の時間を使う。
- まだ終わっていない被験者について、その時間を足し合わせる。
- ext1 は 12 並列、今回は 8 並列。これまでに終わった被験者で、ext1 の時間と今回の時間の比を出し、補正に使う。pilot v2 の 9 人の比とも比べる。
- 残りの時間と、終了の日時の見込みを、幅をつけて出す。
- 結果を `artifacts/ext2_notes_20261209_v1.md` に足す。

### J5 主解析の chain の run plan v2(5分)

`artifacts/ext2_chain_run_plan_v2.md` を作る。段ごとの見積もりを直す。J4 の見込みを使って、chain の終わる日時の目安を書く。chain の code と起動コマンドは変えない。

### J6 ds007857 の取得の script v2(20〜30分)

`scripts/ext2_ds007857_fetch_v2.py` と、`artifacts/ext2_ds007857_download_plan_v2.md` を作る。

**規則**
- ext1 の `cmd_cohort_v2` と同じ規則を、ds007857 に当てる。
  - `*_bold.nii*` を並べ替える。frame が 50 未満の run を除く。先頭から 20 個まで。
  - builder が使う T1w(並べ替えた先頭の `*_T1w.nii*`)。
  - 該当する `*_bold.json`。
- `participants.tsv` は取得に含めるが、開かない。
- 取得先は `/data1/test/readyneuro/ext2/ds007857/raw/`。
- 取得の後の照合。件数とサイズ。ext1 で直した方法(ETag の扱い)を使う。照合が通ったら、印の file(`FETCH_VERIFIED.json`)を書く。
- guard flag がなければ、一覧と容量を標準出力に出して終了する。何も書かない。

**plan v2 に書くこと**
- 取得する file の数と容量。予想時間。
- 6 章の命令と同じであること。
- v1 の命令を実行しないこと。

### J7 ds007857 の処理の chain(50〜70分)

`scripts/ext2_ds007857_chain_v1.py` を作る。6 章のコマンドで、そのまま動くようにする。主解析の chain と、本番 build の code を再利用する。

**起動の規則**
- guard flag がなければ、計画を標準出力に出して終了する。何も書かない。
- `FETCH_VERIFIED.json` がなければ、起動しない。

**待機**
- `chain_v1/CHAIN_COMPLETE.json` を 5 分おきに確かめる。できたら進む。
- `chain_v1/CHAIN_STOPPED.json` が出たら、始めずに、理由を書いて止まる。
- 待機中は、CPU、memory、GPU をほとんど使わない。

**段**

| 段 | 内容 | label |
|---|---|---|
| `build` | 取得した全員。R(剛体)と A(affine)の 2 水準。8 並列。builder、環境、memory の上限は、処理計画 v1 と同じ。scratch は被験者ごとに消す。変換と QC の記録を残す | 読まない |
| `build_check` | 水準ごとに、E1、E3、E4 を数える(E3 と E4 は A だけ) | 読まない |
| `select` | R と A。E2 と E5 を数える。時間方向の選択を R と A で比べる | 読まない |
| `extract` | R と A の適格な被験者。24 モデル。GPU 2 基、ext1 の 2 part の方式 | 読まない |
| `verify` | 件数、形、NaN と Inf | 読まない |
| `features` | 固定済みの特徴量の code。R と A。D2、Q1、GEO、DENSE、SCALE | 読まない |
| `analyze` | 固定済みの `analyze_ds007857`。計画 v3 の 5 章と、追補 1 | **読む** |

**途中で止まる条件**(label を使わない、運用上の安全弁)
- build で、最初に終わった 8 人のうち 4 人以上が E1、E3、E4 のどれかに当たった。
- build の失敗(E1)が 60 人に達した。
- `/data1` の空きが 100 GB を下回った。
- どの場合も、新しい build を始めず、理由を書いて止まる。計画 5 章の「技術的に処理できなかった場合」として報告する材料にする。

**`analyze` の前提**
- 主解析の結果の file がある。なければ、理由を書いて止まる。
- ds007857 の結果の file がすでにあれば、起動を拒否する。
- 「評価できない」(両方の水準で適格な被験者が、女性 30 人、男性 30 人に満たない)の判定は、固定済みの関数に任せる。

**終わりと停止**
- 全部終われば `DS007857_COMPLETE.json`。止まれば `DS007857_STOPPED.json`。
- 状態は `DS007857_STATUS.json`。短く保つ。
- 出力先は `/data1/test/readyneuro/ext2/ds007857/`(`raw/`、`build_rigid/`、`build_affine/`、`chain_v1/`)。

**起動時の点検**
- tag:計画 v3、追補 1、code の固定、`ext2-ds007857-chain-v1`。
- 固定済みの code が、tag の commit のものと同じ。
- 24 モデルの重みと sha256。
- `FETCH_VERIFIED.json`。
- `/data1` の空き。必要な量は CC が見積もって決める。
- 同じ chain がすでに動いていない。主解析の chain と build は、動いていてよい(待機するため)。

### J8 test と rehearsal(30〜40分)

合成データ、CPU、4 thread まで、memory 16 GiB まで。抽出と build は、主解析の rehearsal と同じ方法で偽の実装に差し替える。`features` と `analyze` は、固定済みの本物の code を使う。

通す場合:
1. 正常に終わる。
2. 主解析の chain が止まっていて、始めずに止まる。
3. `FETCH_VERIFIED.json` がなくて、起動しない。
4. 最初の 8 人の点検で止まる。
5. 失敗が 60 人に達して止まる。
6. 途中で kill して、同じコマンドで再開する。
7. 「評価できない」になって、その報告を書いて完了する。
8. 結果の file があるときに、`analyze` が起動を拒否する。
9. 主解析の結果の file がなくて、`analyze` の前で止まる。

rehearsal の出力は `/data1/test/readyneuro/ext2/scratch/` に置き、終わったら消す。

### J9 run plan・commit・tag・zip・報告(20分)

**J8 がすべて通った場合だけ、tag を付ける。**

1. `artifacts/ext2_ds007857_chain_run_plan_v1.md` を書く。起動コマンド、段ごとの予想時間と合計、進み具合の見方、止まったときに見る file。
2. commit する。tag `ext2-ds007857-chain-v1`。DigiCert で timestamp を付ける。
3. `artifacts/audit/ext2_audit_ds007857_chain_v1_YYYYMMDD.zip` を作る。notes、値が全員同じ列の確認の記録、run plan v2、取得の plan v2、script、test と rehearsal の記録、run plan、`git log` と tag の一覧、sha256。license、raw、shards、重みは入れない。
4. `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に写す。sha256 の一致を確かめる。索引に 1 行を足す。
5. 報告する(7 章)。

**ここで止まる。取得と、chain の起動は、本人が行う。**

---

## 6. 本人の操作

### 6.1 ds007857 の取得(約 40〜50 分)

CC が READY と報告した後に実行する。build の間に行ってよい。

```sh
tmux new-session -d -s ext2_ds007857_fetch_v2 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_ds007857_fetch_v2.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_ds007857_fetch_v2.log"
```

終わると `/data1/test/readyneuro/ext2/ds007857/raw/FETCH_VERIFIED.json` ができる。

### 6.2 ds007857 の chain の起動

`FETCH_VERIFIED.json` ができた後に実行する。主解析の chain の完了を待って、自動で進む。

```sh
tmux new-session -d -s ext2_ds007857_chain_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_ds007857_chain_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_ds007857_chain_v1_console.log"
```

進み具合の確認:

```sh
cat /data1/test/readyneuro/ext2/ds007857/chain_v1/DS007857_STATUS.json
```

---

## 7. 最終報告の項目

1. READY か、そうでないか。
2. J3 の結果。13 checkpoint と random-init の、定数の列の数。
3. J4 の結果。build の終了の見込みと、その根拠。
4. 主解析の chain の、直した見積もりと、終わる日時の目安。
5. ds007857 の取得。file の数、容量、予想時間。命令が 6.1 と同じであること。
6. ds007857 の chain。段ごとの予想時間と合計。3時間を超える段。命令が 6.2 と同じであること。
7. J8 の 9 つの場合の結果。
8. tag の hash と、timestamp の成否。zip の sha256。
9. 実装で置いた解釈。
10. build の進み具合。主解析の chain の状態。
11. 指示からの逸脱。なければ「なし」。
