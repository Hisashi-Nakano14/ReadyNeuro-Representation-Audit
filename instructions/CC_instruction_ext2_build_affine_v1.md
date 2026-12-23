# CC 指示書:EXT2 affine の本番 build の準備(処理計画の固定を含む)v1

- 作成日:2026-12-08
- repo:`~/CortexMAE-ReadyNeuro`
- branch:`research/readyneuro-domain-audit`(**local のみ。push しない**)
- 前提 tag:`ext2-pilot-v1`(c8d3664)、`ext2-pilot-criteria-v2`、`ext2-builder-patch-v1`(builder は 30808f3)
- 報告は日本語
- 構成:CC の準備 → **本人が起動(約 71 時間)**

---

## 1. 位置づけ

pilot v2 の判定は PILOT_PASS。本人が本番に進むと決めた。

事前登録を 2 部に分ける。

| 部 | 内容 | 固定する時点 |
|---|---|---|
| 第1部:処理計画 | 水準、対象、処理の条件、除外の規則、止める規則 | **この指示書。affine の build より前** |
| 第2部:解析計画 | 仮説、指標、判定の規則、副次の解析 | 次の指示書。label を特徴量や embedding と結合する計算より前 |

build は label を読まない。作るのは入力(shard)と、label を使わない QC の記録だけ。そのため、第1部を固定すれば build を始められる。第2部が固定されるまで、解析のコードは書かず、動かさない。

この指示書で CC が行うのは、第1部の固定、pilot の scratch の削除、本番 build の script の準備まで。起動は本人。

---

## 2. 決定事項

本人がこの指示書を渡した時点で、承認済みとして扱う。

| 項目 | 決定 |
|---|---|
| 本番 | 進む。affine の 1 水準、ext1 の 648 人 |
| 並列数 | 8。pilot v2 で確かめた設定をそのまま使う |
| memory | 上限 180 GiB、swap なし。pilot v2 と同じ |
| scratch | 本番では被験者ごとに消す。変換と QC の記録は残す |
| pilot v2 の scratch(約 192 GB) | 消す。shard、変換、embedding、特徴量、verify、log は残す |
| 事前登録 | 2 部に分ける。第1部はこの指示書の付録 A |
| ds007857、hcpya、密な baseline の扱い | 第2部で決める |

---

## 3. 予想時間

| 段階 | 担当 | 予想時間 | 備考 |
|---|---|---|---|
| E1〜E7 準備 | CC | 2〜2.5時間 | 実データで builder を動かさない |
| **affine の build(648 人、8 並列)** | **本人** | **約 71 時間** | **3時間超。** pilot の実測からの外挿は 70.8 時間 |

build が終わった後の段(select、抽出、特徴量、解析)は、次の指示書で扱う。抽出も 3 時間を超える見込み。

---

## 4. 禁止

1. push。既存 tag の移動と削除。v1、v2 の file の書き換え。
2. 実データに対する builder の実行。GPU を使う処理。CPU を全開にする処理。1時間を超える処理。
3. `--i-am-the-user-starting-a-long-job` の使用。テストでも使わない。
4. ext1 と b31 の script を CLI として実行すること。`--help` も不可。
5. label を含む file を開くこと。
6. **解析のコードを書くこと、動かすこと。** affine の入力からの特徴量の計算、embedding の抽出、分類。第2部が固定されるまで行わない。
7. E3 で指定したもの以外の削除。ext1 の raw、shards、log、pilot v2 の shard、変換、embedding、特徴量、verify、log を消さない。
8. 付録 A の文言を変えること。
9. build が止まったとき、CC が再起動すること。
10. FreeSurfer license の内容を、repo、zip、報告に入れること。

---

## 5. 作業(CC、2〜2.5時間)

### E1 状態確認(5分)

`git status` が clean、branch、HEAD、前提 tag。動いている tmux session と scope(あっても止めない)。`df -h /data1`。

### E2 処理計画の固定(15分)

**E3 以降より先に行う。**

1. 付録 A の本文を、文言を変えずに `artifacts/ext2_processing_plan_v1.md` に書く。
2. ext1 の最終 cohort(648 人)の ID の一覧を `artifacts/ext2_cohort_648_ids_v1.txt` に書き、sha256 を記録する。label を読まない。
3. `artifacts/ext2_processing_plan_notes_v1.md` に、次を書く。計画の本文は変えない。
   - ext1 の事前登録の、study の保持の規則。該当箇所を引用する。
   - QC の量の計算の定義。pilot の定義 v2 と同じものを使う。違う点があれば書く。
4. commit する。tag `ext2-processing-plan-v1`。
5. DigiCert で RFC 3161 timestamp を付ける。再試行は 1 回まで。FreeTSA は使わない。

### E3 pilot v2 の scratch の削除(10分)

1. `/data1/test/readyneuro/ext2/pilot_v2/` の中の、前処理の作業 file(scratch)の directory を一覧にする。path と容量。
2. 一覧を `artifacts/ext2_pilot_v2_scratch_deletion_manifest_v1.md` に書く。
3. 一覧にある directory だけを消す。
4. 消す前と後の `df -h /data1` を記録する。
5. 残っていることを確かめる:pilot v2 の shard(剛体と affine、各 9 人)、変換、embedding、特徴量、`verify/`、log、`PILOT_*.json`。

scratch かどうか判断に迷う directory は、消さずに報告する。

### E4 本番 build の script(40〜60分)

`scripts/ext2_build_affine_v1.py` を作る。6 章のコマンドで、そのまま動くようにする。pilot v2 の build の code を再利用する。v2 の file は書き換えない。

**起動の規則**
- guard flag がなければ、計画を標準出力に出して終了する。file にも log にも、何も書かない。

**設定**
- 対象:`ext2_cohort_648_ids_v1.txt` の 648 人。
- 水準:affine だけ。
- 8 並列。build の環境は ext1 の `subject_env()` と同じ。起動時に点検する。
- memory を制限した scope。`MemoryMax` 180 GiB、`MemorySwapMax=0`。
- 出力先:`/data1/test/readyneuro/ext2/build_affine_v1/`。
- `participants.tsv` を開かない。

**被験者ごとの流れ**
1. build する。
2. shard の schema を検証する。
3. 変換(LTA と、FSL 形式の行列)を、出力先に写す。
4. QC の記録を書く(下の表)。
5. 1〜4 がすべて済んだら、完了の印を書き、scratch を消す。

1〜4 のどれかが失敗したら、その被験者を失敗として記録し、scratch を消して次に進む。

**QC の記録(被験者ごと、label を使わない)**

| 量 | 用途 |
|---|---|
| affine の線形部分の行列式と、特異値 3 つ | E3。第2部でも使う |
| native の脳 mask の体積、出力の空間での脳 mask の体積、比のずれ | E4 |
| coverage | E2 |
| patch 数 | 記録 |
| BOLD の信号の mask と T1 由来の脳 mask の Dice | 記録のみ |
| build の時間、process の最大 memory | 記録 |

**canary**
- pilot v2 の 9 人を、最初に build の待ち行列に入れる。
- 1 人終わるごとに、pilot v2 の affine の shard と bitwise に比べる。
- 1 人でも合わなければ、新しい build を始めない。動いている build が終わるのを待ち、`BUILD_ABORTED.json` に理由を書いて止まる。
- 9 人すべてが合ったら、その記録を `canary.json` に書く。
- canary の結果を待たずに、空いた枠でほかの被験者の build を始めてよい。

**再開**
- 同じコマンドで起動し直すと、完了の印がある被験者を飛ばす。
- 失敗した被験者は、もう 1 回だけ試す。2 回失敗したら E1 として記録し、それ以上試さない。

**止まる条件**
- canary の不一致。
- `/data1` の空きが 100 GB を下回った。新しい build を始めず、理由を書いて止まる。
- 失敗した被験者が 33 人に達した。新しい build を始めず、理由を書いて止まる。

**状態の file**
- `BUILD_STATUS.json`:完了、失敗、実行中、残りの人数。canary の状態。開始の時刻。短く保つ。
- `BUILD_COMPLETE.json`:648 人の処理が終わったとき。完了と失敗の人数、失敗の一覧。
- `BUILD_ABORTED.json`:止まる条件に当たったとき。

**起動時の点検**
pilot v2 と同じ項目に、次を足す。
- tag `ext2-processing-plan-v1` がある。
- cohort の一覧の sha256 が、記録と合う。
- 648 人の raw がある。
- pilot v2 の affine の shard が 9 人分ある(canary 用)。
- `/data1` の空きが 700 GB 以上。

### E5 rehearsal(30〜40分)

合成データと偽の道具で、本番の設定の経路を通す。import を含め、本番で初めて通る行を残さない。

1. 正常に終わる場合。scratch が消え、変換と QC の記録が残る。
2. canary が合わない場合。`BUILD_ABORTED.json` で止まる。
3. 被験者が 1 回失敗し、再起動で成功する場合。
4. 被験者が 2 回失敗する場合。
5. 途中で kill して、同じコマンドで再開する場合。
6. 空きが足りなくて止まる場合。
7. 失敗が 33 人に達して止まる場合。

実データでの dry-run:648 人の work item を作り、canary の 9 人が先頭にあることを確かめる。

rehearsal の出力は `/data1/test/readyneuro/ext2/scratch/` に置き、終わったら消す。

### E6 run plan(10分)

`artifacts/ext2_build_affine_run_plan_v1.md` に書く。

- 起動コマンド(6 章のものと同じであること)。
- 予想時間と、終わる日時の目安。
- 進み具合の見方。終わったとき、止まったときの見え方。
- 機械が再起動した場合の手順(同じコマンドで起動し直す)。

### E7 commit・tag・zip・報告(15分)

1. commit する。tag `ext2-build-affine-prep-v1`。
2. `artifacts/audit/ext2_audit_build_affine_prep_v1_YYYYMMDD.zip` を作る。処理計画、notes、cohort の一覧、削除の manifest、script、rehearsal の記録、run plan、`git log` と tag の一覧、sha256。license、raw、shards、重みは入れない。
3. `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に写す。sha256 の一致を確かめる。索引に 1 行を足す。
4. 報告する。
   - READY か、そうでないか。
   - 処理計画の tag の hash と、timestamp の成否。
   - ext1 の study の保持の規則(引用)。
   - 削除した scratch の容量と、削除の後の空き。
   - rehearsal の 7 つの場合の結果。
   - 起動コマンド、予想時間、終わる日時の目安。
   - 指示からの逸脱。

**ここで止まる。起動は本人が行う。解析のコードを書き始めない。**

---

## 6. 本人の起動(約 71 時間)

CC が READY と報告した後に、本人がターミナルから実行する。

```sh
tmux new-session -d -s ext2_build_affine_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_build_affine_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_build_affine_v1_console.log"
```

進み具合の確認:

```sh
cat /data1/test/readyneuro/ext2/build_affine_v1/BUILD_STATUS.json
```

- 終わると `/data1/test/readyneuro/ext2/build_affine_v1/BUILD_COMPLETE.json` ができる。
- 止まると `/data1/test/readyneuro/ext2/build_affine_v1/BUILD_ABORTED.json` ができる。
- 機械が再起動した場合は、同じコマンドで起動し直す。済んだ被験者は飛ばされる。

---

## 付録 A:`artifacts/ext2_processing_plan_v1.md` の本文

以下を、文言を変えずに書き写す。

```markdown
# EXT2 処理計画 v1(事前登録の第1部)

- 固定日:2026-12-08
- この計画は、affine の入力を作る前に固定した。
- 第1部は、データの処理と除外の規則だけを定める。仮説、指標、判定の規則は、
  第2部(解析計画)で定める。
- 第2部は、label を特徴量や embedding と結合する計算より前に固定する。
  それまで、解析のコードを実データに対して動かさない。
- pilot v2(9 人、label を使わない技術確認)の結果は、この計画より前に見ている。
  pilot では、性別、年齢、Manufacturer を読んでいない。

## 研究の問い

native 空間のモデルから読める性別の信号は、脳の大きさと形(入力の幾何)から
来ているのか。

## 水準

- 剛体:ext1 の既存の入力と embedding をそのまま使う。作り直さない。
- affine:T1→template の位置合わせだけを、SynthMorph の affine に変える。
  EPI→T1 は剛体のまま。space 名は MNI152NLin2009cAsym_affine。
  builder は tag ext2-builder-patch-v1 のもの。
- 非線形、7 自由度、9 自由度の水準は作らない。

## 対象

ext1 の最終 cohort の 648 人(9 study)。一覧の file と sha256 を記録する。
被験者を足さない。

## 処理の条件

- 8 並列。build の環境は ext1 の本番と同じ(1 process 1 thread、CPU)。
- memory の上限は 180 GiB、swap なし。pilot v2 と同じ。
- 被験者ごとに、変換(LTA と、FSL 形式の行列)と、QC の記録を保存する。
- 処理は label を読まない。

## 被験者の除外(label を使わない)

次のどれかに当たる被験者を、affine の水準で不適格とする。

E1 build が失敗した。同じ設定での再試行は 1 回まで。
E2 coverage が 0.60 未満。ext1 と同じ基準。
E3 T1→template の affine の、線形部分の行列式が 0.5 未満、または 2.0 を超える。
E4 出力の空間での脳 mask の体積が、native の脳 mask の体積に行列式を掛けた値と、
   5% を超えてずれる。
E5 affine の入力で、select が ext1 と同じ規則で除外する。

BOLD と T1 の mask の重なり(Dice)は記録するが、除外には使わない。

## 解析 cohort

- 剛体と affine の両方で適格な被験者だけを使う(対の cohort)。
- 不適格になった被験者を、別の被験者で補わない。
- 不適格な被験者は、両方の水準から外す。
- study の保持は、ext1 の事前登録の規則をそのまま、対の cohort に当てはめる。
- ext1 の判定と数値は、648 人のまま動かさない。

## 止める規則

- E1〜E5 による不適格が 33 人以上(648 人の 5% 超)になった場合、解析に進まず、
  原因を調べる。
- 保持される study が 8 未満になった場合、確認的な解析を行わない。記述だけにする。

## canary

pilot v2 の 9 人を最初に作り、pilot v2 の affine の shard と bitwise に一致する
ことを確かめる。1 人でも一致しなければ、新しい build を始めずに止める。

## この段階で行わないこと

- label を読むこと。
- affine の入力からの特徴量の計算、embedding の抽出、分類。
- 第2部の固定より前の、解析のコードの実データでの実行。
```
