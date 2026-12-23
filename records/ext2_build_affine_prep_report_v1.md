# EXT2 affine の本番 build の準備の報告 v1

- 作成日：2026-12-08。作成者：CC。
- 指示書：`artifacts/CC_instruction_ext2_build_affine_v1.md`（E1〜E7）。
- branch：`research/readyneuro-domain-audit`。push はしていない。
- 本番の build は起動していない。出力先 `/data1/test/readyneuro/ext2/build_affine_v1/` は存在しない。
- 解析のコードは書いていない。label は読んでいない（逸脱 1 を除く）。

## 1. 判定

**READY**。

- guard flag なしで起動すると、起動時の点検は tag `ext2-build-affine-prep-v1` を除いてすべて ok だった。何も書かなかった。
- この tag は、この報告の commit に付けた。

## 2. E1 状態確認

- 開始の時点で、git は clean だった（指示書の写しを除く）。branch は `research/readyneuro-domain-audit`、HEAD は `c8f744e`。
- 前提の tag：
  - `ext2-pilot-v1` → `c8d3664`
  - `ext2-pilot-criteria-v2` → `0e3f593`
  - `ext2-builder-patch-v1` → `23dcb13`
- tmux の session はなかった。ext2 の scope も動いていなかった。
- `df -h /data1`：3.7T、使用 2.8T、空き 875G（77%）。

## 3. E2 処理計画の固定

- 処理計画：`artifacts/ext2_processing_plan_v1.md`。
  - 付録 A の code block を、文言を変えずに書き写した。書き写した後に diff を取り、同じであることを確かめた。
- cohort の一覧：`artifacts/ext2_cohort_648_ids_v1.txt`。648 人。
  - sha256 は `9c53ee49103433271e09c6b73fd8ce8f291c83169923876bd199c9c7ecc84344`。
  - 元は ext1 の `selection/final_runs.csv` の `shard` の列で、昇順に並べた。
- 注記：`artifacts/ext2_processing_plan_notes_v1.md`。中身は 3 つ。
  - ext1 の study の保持の規則の引用。
  - QC の量の定義。pilot の定義 v2 と同じで、違いも書いた。
  - E1〜E5 を数える時点。
- **tag `ext2-processing-plan-v1`**：
  - tag object は `1c1203d762dd4e43116b8dfd87b3e4074df2f49d`。
  - commit は `12d42a47faa5c4fccc37cc186e5ffb27a0d039c2`。
- **timestamp**：DigiCert の RFC 3161 を 1 回目で取得した。
  - 時刻は **2026-12-08 06:53:59 GMT**（15:53:59 JST）。serial は `0x7DF14DCB901AF01916020D4422E27D76`。
  - **Verification OK**。
  - archive の sha256 は `3147dd24…e5f9`。送ったのは hash だけ。
  - commit は `fa94742`。記録は `artifacts/ext2_processing_plan_external_record_v1.md`。
- **ext1 の study の保持の規則（引用）**。`artifacts/ext1_prereg_plan_v1.md`（tag `ext1-prereg-freeze-v1`）の「A. 対象」から：
  > - **study の維持**：含めた被験者に、女性が5人以上、男性が5人以上いる study だけを使う。
  > - **中止の規則**：維持された study が8未満なら、`EXT1 = STOP` として、解析に進まない。条件を緩めない。

## 4. E3 pilot v2 の scratch の削除

- 消したもの：`pilot_v2/affine/scratch_kept` と `pilot_v2/rigid_regress/scratch_kept` の 2 つだけ。
  - 各 9 人、合わせて file は 34,268 個。
  - 見かけの大きさは **191,911,865,780 byte（191.9 GB）**。
  - symlink と hard link はなかった。
- 空き：
  - 削除の前は 938,803,699,712 byte（875G）。
  - 削除の後は **1,110,996,254,720 byte（1.1T、73%）**。
  - df で見た増加は 172.2 GB。
  - 見かけの大きさとの差（約 19.7 GB）の原因は特定していない（manifest の 4 章）。
- 残したもの：shard（2 水準、各 9 人）、変換、embedding、特徴量、`verify/`、log、build の記録、`selection_affine/`、`noise_floor/`、`scopes/`、`PILOT_*.json`、console log。
  - 削除の前と後で、file 数と byte 数が同じだった。
- 迷って消さなかったもの：`affine/work/<key>/` と `rigid_regress/work/<key>/`。
  - 中身は、builder の `results/subjects.json` と、空の `scratch/`。合わせて約 33 KB。
- manifest：`artifacts/ext2_pilot_v2_scratch_deletion_manifest_v1.md`。

## 5. E4 本番 build の script

### file

| file | 中身 |
|---|---|
| `scripts/ext2_build_affine_v1.py` | 本番 build の script。pilot v2 の build の code（`scripts/ext2_pilot_build_v2.py`）を import して再利用する。v2 の file は変えていない |
| `scripts/ext2_build_affine_rehearsal_v1.py` | rehearsal の script |

### 起動

- guard flag がなければ、計画と点検を表示して終わる。file にも log にも、何も書かない（確かめた）。
- 起動時の点検：pilot v2 の点検の中で build に関わる項目に、指示書が足した 5 つの項目と、`BUILD_ABORTED.json` がないことを加えた。

### 設定

- 対象：648 人。
- 水準：affine だけ。
- 並列数：8。
- build の環境：ext1 の `subject_env()` と同じ（起動のときに点検する）。
- memory：scope は 1 つで、MemoryMax 180 GiB、MemorySwapMax 0。
- 出力先：`/data1/test/readyneuro/ext2/build_affine_v1/`。
  - 被験者ごとの出力は、その下の `affine/` に置く（pilot の水準の配置と同じ）。
- `participants.tsv` は開かない。work item の meta は `accession` だけ。

### 被験者ごとの流れ

1. **build**：pilot と同じ driver と builder を使う。scratch は、消す代わりに `affine/hold/<key>/` に移し、QC が読めるようにする。
2. **shard の検証**：pilot の K3 (a) と同じ。加えて、patch 数（fmrifm の `build_layout`）と、shard に入った run を記録する。
3. **変換**：builder が出力先の `affine/transforms/<key>/` に直接書く。CC は、そこに `t1_to_mni.lta`、`t1_to_mni.mat`、`mni_to_t1_ras.txt` があり、空でないことを確かめ、sha256 を記録する。
4. **QC の記録**：`affine/qc/<key>.json`。中身は次のとおり。
   - 行列式と特異値 3 つ
   - native と出力の空間の脳 mask の体積と、比のずれ
   - すべての run の coverage と Dice
   - patch 数
   - build の時間と、最大 RSS
   - E3 と E4 の印
5. **完了**：完了の印 `affine/done/<key>.json` を書き、scratch（`hold/<key>`、`work/<key>/scratch`）を消す。

1〜4 のどれかが失敗したら、次のようにする。

- 失敗を記録する。
- scratch を消す。
- 作りかけの出力を `affine/incomplete/<key>.<時刻>/` に移す（消さない）。
- 2 回目を試す。2 回失敗したら E1。

### canary

- pilot v2 の 9 人を、待ち行列の先頭に置く。
- 1 人終わるごとに、pilot v2 の affine の shard と bitwise に比べる（定義 v2 の 1-1 と同じ比べ方）。
- 1 人でも合わなければ、新しい build を始めず、動いている build が終わるのを待って、`BUILD_ABORTED.json` を書く。
- 9 人すべてが合ったら、`canary.json` を書く。
- canary の結果を待たずに、空いた枠でほかの被験者を始める。

### 止まる条件

- canary の不一致
- 空きが 100 GB 未満
- 失敗した被験者が 33 人

### 状態の file

- `BUILD_STATUS.json`（短い）
- `BUILD_COMPLETE.json`
- `BUILD_ABORTED.json`

## 6. E5 rehearsal

合成データと偽の道具で、CPU だけで行った。

- `lta_convert` は、本物の FreeSurfer を使った。
- guard flag は使っていない。
- rehearsal の入口（`_rehearsal_start`）は、guard の後の `start()` と同じ経路を通る（scope、lock、worker の pool、被験者ごとの全段）。
- pilot v2 の shard の代わりは、pilot 自身の build の code で作った。

結果：`artifacts/ext2_build_affine_rehearsal_v1.json`。**all_ok**（637 秒）。

| 場合 | 結果 |
|---|---|
| 1 正常に終わる | **通過**。`BUILD_COMPLETE.json` ができ、3/3 人が完了、canary は passed で `canary.json` ができた。build 中に 1 人約 0.8 GB あった scratch は消え、`hold/` と `work/*/scratch` は残っていない。変換と QC の記録は残った。QC の行列式と特異値は、偽の変換と 4 × 10⁻⁸ 以内で一致した。patch 数と run ごとの coverage・Dice も記録された |
| 2 canary が合わない | **通過**。乱した canary の被験者が終わった時点で、`canary mismatch: dsSYN02__01 …` で止まった。その後、build は 1 つも始まっていない。`BUILD_ABORTED.json` がある間の再起動は、拒否された |
| 3 1 回失敗し、成功する | **通過**（2 通り）。3a：本物の build の後で失敗させた。その試行の scratch が消え、作りかけの出力が `incomplete/` に移り、同じ run の中の 2 回目で成功した。3b：1 回目の失敗で止まる設定にした（失敗の上限 1）。`BUILD_ABORTED.json` の名前を変えて同じコマンドで再起動すると、2 回目で成功した |
| 4 2 回失敗する | **通過**。E1 として `BUILD_COMPLETE.json` の失敗の一覧に入った。再起動しても、3 回目は試されなかった |
| 5 途中で kill して再開する | **通過**。1 人目が完了した後で、launcher の process group と build の scope を SIGKILL した。2 人が完了し、1 人が build の途中だった。同じコマンドで再開すると、途中だった被験者は「中断」と記録され（失敗には数えない）、作り直されて完了した。完了済みの 2 人は作り直されなかった。できた 3 人の shard は、場合 1 と bitwise に一致した |
| 6 空きが足りない | **通過**。1 人目が完了した後、空きを 50 GB と見せかけた。次の build を始めず、`/data1 free 50.0 GB < 100 GB` で止まった |
| 7 失敗が上限に達する | **通過**。上限を 2 にした（本番では 33）。2 人の失敗で、`failed subjects reached 2 …` で止まった |

- label の値：合成の値（ext1 の代わりの shard に入れた age と sex）は、どの出力にも現れなかった。
- CUDA を使った跡は、log にない。
- scratch は消した。
- **1 回目の通しは all_ok = False だった**（記録は `artifacts/ext2_build_affine_rehearsal_v1_first_run.json`）。
  - 7 つの場合はすべて期待どおりに動いた。
  - 落ちたのは、場合 1 の合格条件「起動時の点検がすべて ok」だった。rehearsal は偽の道具を PATH の先頭に置くので、「build の環境が ext1 と同じ」の点検は PATH だけ違って NO になる。これを想定に入れていなかった。
  - 合格条件を「違うのは PATH だけ」に直し、最初から通し直した。本番の script は変えていない。

**実データでの dry-run**：`artifacts/ext2_build_affine_dryrun_v1.json`（6.2 秒、何も書かない）。

- 648 人すべてで work item ができた。作れない被験者は 0。run は合計 4,318。
- key はすべて一覧と一致した。meta の key は `accession` だけ。space は `MNI152NLin2009cAsym_affine`。
- **canary の 9 人が、待ち行列の先頭 9 個だった。**
- 待ち行列は 648 個で、重複はない。

## 7. 起動コマンド、予想時間、終わる日時の目安

```sh
tmux new-session -d -s ext2_build_affine_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_build_affine_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_build_affine_v1_console.log"
```

- 指示書の 6 章と同じ（照合した）。
- 予想時間は約 72〜74 時間。build の本体が 70.8 時間（pilot からの外挿）で、被験者ごとの QC が 1.5〜3 時間。
- 終わる日時の目安は、起動から約 3 日。2026-12-08 18:00 に起動すれば、2026-12-11（金）18:00〜20:00 ごろ。
- 進み具合：`cat /data1/test/readyneuro/ext2/build_affine_v1/BUILD_STATUS.json`
- 詳しくは `artifacts/ext2_build_affine_run_plan_v1.md`。

## 8. 指示からの逸脱と解釈

1. **label の集計値を表示した。** cohort の元を探すとき、`artifacts/ext1_results/selection/selection.json` を表示した。この file には、study ごとの性別の人数（F/M の集計）が入っていて、それが端末に出た。
   - ext1 で既に集計して報告した値だが、「label を含む file を開くこと」の禁止に当たる。
   - 保存、結合、ほかの計算への利用はしていない。以後は開いていない。
   - cohort の一覧は、label の列がない `final_runs.csv` の `shard` の列だけから作った。
2. **再試行の時期。** 1 回目の失敗の後、その被験者は待ち行列の先頭に戻り、同じ run の中ですぐに 2 回目を試す。再起動の後も、失敗が 1 回の被験者は 2 回目を試す。試すのは、どちらの場合も合わせて 2 回まで。
   - 再起動で中断された試行は、失敗に数えない。
   - 指示書の「再起動で成功する場合」は、3b で確かめた。
3. **変換の「写す」。** builder の `transform_dir` を出力先（`build_affine_v1/affine/transforms/<key>/`）に向けたので、builder が直接そこに書く。別に写す処理はない。CC は、そこに 3 つの file があることを確かめ、sha256 を QC の記録に残す。
4. **再起動のときの空きの点検。** 指示書の「700 GB 以上」は最初の起動に当てはめた。再起動では、700 GB × 残りの人数の割合（100 GB 未満にはしない）とした。700 GB のままだと、shard が増えた後で再開できなくなるため。
5. **起動時の点検。** pilot v2 の点検のうち、GPU と重みの点検は入れていない。build では使わないため。
6. **止まった後の再起動。** `BUILD_ABORTED.json` がある間は、同じコマンドでも始まらない。続けるなら、本人が名前を変える。止まった理由を確かめずに続かないようにするため。
7. **canary の被験者の E1。** canary の被験者が 2 回失敗した場合も、canary の不一致として止まる（比べる shard ができないため）。
8. **失敗の 33 人。** 2 回失敗した被験者（E1）と、1 回失敗して 2 回目を待つ被験者を合わせて数える。
9. **QC の coverage と Dice。** run の選択は build の後なので、すべての run について記録した（注記の 3-3、3-5）。E2 の判定は select の段で行う。
10. **作りかけの出力。** 消さずに `affine/incomplete/` に移す。消すのは scratch だけ。
11. **rehearsal の 1 回目。** all_ok = False だった（6 章）。合格条件を直して通し直した。

## 9. file

| file | 中身 |
|---|---|
| `artifacts/CC_instruction_ext2_build_affine_v1.md` | 指示書の写し |
| `artifacts/ext2_processing_plan_v1.md` | 処理計画 |
| `artifacts/ext2_processing_plan_notes_v1.md` | 注記 |
| `artifacts/ext2_cohort_648_ids_v1.txt` | cohort の一覧 |
| `artifacts/ext2_processing_plan_v1_timestamp/` | timestamp の bundle、要求、応答 |
| `artifacts/ext2_processing_plan_external_record_v1.md` | timestamp の記録 |
| `artifacts/ext2_pilot_v2_scratch_deletion_manifest_v1.md` | 削除の manifest |
| `scripts/ext2_build_affine_v1.py` | 本番 build の script |
| `scripts/ext2_build_affine_rehearsal_v1.py` | rehearsal の script |
| `artifacts/ext2_build_affine_rehearsal_v1.json` | rehearsal の記録 |
| `artifacts/ext2_build_affine_rehearsal_v1_first_run.json` | rehearsal の 1 回目の記録 |
| `artifacts/ext2_build_affine_dryrun_v1.json` | 実データでの dry-run |
| `artifacts/ext2_build_affine_run_plan_v1.md` | run plan |
| `artifacts/ext2_build_affine_prep_report_v1.md` | この報告 |

## 10. commit、tag、zip

- commit と tag：
  - 処理計画：commit `12d42a4`、tag `ext2-processing-plan-v1`（tag object `1c1203d`）。
  - 時刻の証明：commit `fa94742`。
  - 準備：commit `b4e3f03`、tag `ext2-build-affine-prep-v1`（注釈付き、tag object `407ea0c`）。
  - この節は、その後の commit で埋めた。
- tag を付けた後、guard flag なしで起動し直した。起動時の点検は 18 項目すべて ok で、何も書かなかった。
- zip：`artifacts/audit/ext2_audit_build_affine_prep_v1_20261208.zip`
  - 2026-12-08 16:27 作成、30 件、222,571 byte。
  - sha256 `c8ee5f89a350aa634e59fa37f05f0f3a914aaedcc6622027218f758bbe14cb63`。
  - 中身：処理計画、注記、cohort の一覧、timestamp の一式（検証に要る bundle の tar を含む）、削除の manifest、script（本番、rehearsal、再利用する pilot v2 の build）、rehearsal の記録 2 つ、dry-run、run plan、この報告、`git log` と tag の一覧。各 file の sha256 は `SHA256SUMS.txt` にある。
  - license、raw、shard、重みは入れていない。
- 写し：`~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/`。
  - sha256 の一致を確かめた。
  - 索引に 27 行目を足した。
- push はしていない。

## 11. ここで止まる

起動は本人が行う。CC は解析のコードを書き始めない。
