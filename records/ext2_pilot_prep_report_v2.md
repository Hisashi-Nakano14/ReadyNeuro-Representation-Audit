# EXT2 pilot:起動前の修正(K1 の基準の穴)の報告 v2

- 作成日:2026-12-08。作成者:CC。
- 指示書:`artifacts/CC_instruction_ext2_pilot_prelaunch_fix_v1.md`。
- branch:`research/readyneuro-domain-audit`。push はしていない。
- pilot は v1 も v2 も起動していない。`/data1/test/readyneuro/ext2/pilot_v1/` も `pilot_v2/` も存在しない。データは何も見ていない。

## 1. 判定

**READY**。

- v2 の起動前の点検は、tag `ext2-pilot-prep-v2` を除いてすべて ok だった。guard なしで表示したので、何も書いていない。
- 新しく加えた点検「build の環境が ext1 の `subject_env()` と同じ」も ok だった。
- tag `ext2-pilot-prep-v2` は、この報告の commit に付けた。

## 2. D1 の 3 項目

1. **tag と時刻の証明**
   - `ext2-pilot-criteria-v1`:tag object `0fead2a`、commit `e0b0b39`。DigiCert の時刻の証明は成功している(2026-12-08 02:11:30 GMT、Verification OK)。
   - `ext2-builder-patch-v1`:tag object `394a1a0`、commit `23dcb13`。
2. **v1 の定義での、bitwise に一致しない被験者が 4 人以上のときの扱い**
   - 基準 v1(付録 A の文)には書かれていない。
   - 定義 v1 の 1-2 には次の文がある(引用)。
     > 一致しなかった**すべての**被験者で、patch の集合が等しく、`D(rigid_regress, existing) ≤ 2 × F` のとき、K1 (b) が成立。`F = 0` の場合、`D(rigid_regress, existing) = 0` でなければ成立しない。一致しなかった被験者が 4 人以上いても、`F` は最初の 3 人で作る。
   - つまり v1 でも判定はできる。ただし、作り直さなかった被験者は、作り直した 3 人から作った 1 つの F と比べられていた。被験者ごとの比較ではなかった。
   - 「変更後 対 変更前の再実行」の直接の比較もなかった。
3. **build の thread 数と device**
   - process あたり 1 thread(`OMP_NUM_THREADS`、`OPENBLAS_NUM_THREADS`、`MKL_NUM_THREADS`、`ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS` がすべて 1)。
   - device は CPU だけ(`CUDA_VISIBLE_DEVICES=""`)。
   - 前処理の kernel も、SynthSeg に `--threads 1 --cpu`、SynthMorph に `-j 1` を渡している。
   - **ext1 の本番(`scripts/ext1_acquisition_v1.py` の `subject_env()`)と同じ。** PATH、TEMPLATEFLOW_HOME、FS_LICENSE も同じ。
   - 違うのは並列数だけ。ext1 は 12、pilot は 8 のまま(指示どおり)。

## 3. v1 から変えた点

| 項目 | 内容 |
|---|---|
| 基準 | `artifacts/ext2_pilot_criteria_v2.md`。v1 の全文を写し、K1 を付録 A の文にそのまま置き換えた。冒頭に改訂日と理由を書いた。diff で、K1 と見出し以外は v1 と同じことを確かめた |
| 定義 | `artifacts/ext2_pilot_metric_definitions_v2.md`。変えたのは ROOT(`pilot_v2`)と 1-2(K1 (b))。P は patch の集合の対称差の数。Jaccard を定義した。D と F は共通の patch の上での値の最大絶対差で、値は fmrifm の `bold_grid.gather` で patch に集めた run の値(frame ごとの標準化と切り詰めの前)。(b1)、(b2)、(i)、(ii)、計算できない場合、報告する量も定義した |
| tag と時刻 | `ext2-pilot-criteria-v2` → `0e3f593`。DigiCert 2026-12-08 03:51:05 GMT、Verification OK、1 回目で取得(`bee4727`。`artifacts/ext2_pilot_criteria_external_record_v2.md`) |
| `scripts/ext2_pilot_v2.py` | v1 の写し。root は `pilot_v2`、builder 側は `ext2_pilot_build_v2.py`、必要な tag は criteria-v2 と prep-v2。build の環境を ext1 の `subject_env()` と比べる点検を加えた(読み込むだけで、実行はしない)。verify の K1 は `k1_v2()`(被験者ごとの D、F、P_D、P_F、Jaccard、(b1)/(b2)、「変更後 対 変更前の再実行」の bitwise の一致と最大絶対差、作り直さなかった被験者の D と P_D) |
| `scripts/ext2_pilot_build_v2.py` | v1 の写し。作り直しの規則を関数 `rebuild_targets()` にした(key の昇順で先頭の 3 人、3 人未満なら全員。規則そのものは v1 と同じ)。build の記録に、実際の thread と device の環境を残す |
| 変えていないもの | K2〜K6、判定の label、段、memory の上限、並列数(8)、builder(`30808f3`)、v1 の file と tag |

## 4. D4:test と rehearsal

すべて合成データで、CPU だけで行った。GPU は使っていない。

- **K1 v2 の test**:`research_tests/ext2_k1_v2_test_v1.py` → `artifacts/ext2_k1_v2_test_v1.json`。**11/11 PASS**、9.2 秒。
  - 合成の shard は本物の shard の形式で、9 人、1 人 248 patch。「既存」の shard には合成の age/sex を入れた。
  - 1 回目の通しでは、4b が Jaccard でも不成立になっていて、P の条件だけを確かめたことにならなかった。そのため、P だけで不成立になる場合(4b)と、P と Jaccard の両方で不成立になる場合(4b2)の 2 つに分けた。

  | 場合 | 期待 | 結果 |
  |---|---|---|
  | 1 9 人すべて bitwise に一致 | a | a |
  | 2 2 人が不一致(1 人は b1、1 人は b2) | b | b |
  | 3a 9 人すべてが不一致、作り直した 3 人が b1 | b | b |
  | 3b 9 人すべてが不一致、作り直した 3 人が b2 だけで成立(値の差と patch の差 1 つ、Jaccard 0.996) | b | b |
  | 4a D > 2F | c | c |
  | 4b P_D > 2 × P_F だけで不成立(D = F = 0、Jaccard 0.996) | c | c |
  | 4b2 P_D > 2 × P_F、かつ Jaccard < 0.99 | c | c |
  | 4c 作り直していない不一致の被験者で Jaccard 0.972 | c | c |
  | 4d F = 0(再実行が既存と一致)、D > 0 | c | c |
  | 5 作り直した shard がない | 計算できず | 計算できず |
  | 6 作り直す被験者の規則(順不同の入力、2 人、0 人) | 昇順で先頭の 3 人 | 一致 |

- **全段の rehearsal**:`scripts/ext2_pilot_rehearsal_v2.py` → `artifacts/ext2_pilot_rehearsal_v2.json`。**all_ok**(627 秒)。
  - v2 の script で、build、noise_floor、select、extract、features、verify の全段を通した。
  - K1 は (b) で成立した。乱した被験者を作り直し、(b1)「変更後 = 変更前の再実行」が bitwise に一致した。D = F = 0.963、P_D = P_F = 0。
  - 止めて再開する経路も通した。
  - 行列式は、偽の変換の値と一致した。
  - label の値は、どの出力にも現れなかった。
  - CUDA は初期化されなかった。
  - scratch は消した。
- **A4 の単体 test(T1〜T5)を今の HEAD(`bee4727`)で再実行した**:5/5 PASS(50.5 秒)。
  - 結果は `artifacts/ext2_builder_patch_test_v1_rerun_prelaunch_fix_v1.json`。v1 の file を書き換えないよう、別名にした。
  - v1 の結果と、時間の項目を除いて完全に一致した。**準備の報告 v1 の逸脱 4 は閉じた。**
- **dry-run(実の設定、v2 の script)**:`artifacts/ext2_pilot_dryrun_v2.json`。v1 の dry-run と、root と script の名前を除いて同じだった。何も書いていない。`participants.tsv` は開いていない。

## 5. 起動コマンドと予想時間

起動は本人が行う。指示書の 5 章と同じコマンドである。**v1 のコマンドは使わない。**

```sh
tmux new-session -d -s ext2_pilot_v2 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_pilot_v2.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_pilot_v2_console.log"
```

- 進み具合:`cat /data1/test/readyneuro/ext2/pilot_v2/PILOT_STATUS.json`。
- 終わると `/data1/test/readyneuro/ext2/pilot_v2/PILOT_COMPLETE.json` ができる。
- 予想時間:約 2.3 時間。
  - build 約 125 分、そのほかの段は合わせて約 13 分。
  - noise floor の作り直しが入ると、最大で約 4.1 時間(3 時間を超える)。
  - K1 (b) の計算が入ると、verify は最大で約 10 分になる。
- 詳細(段ごとの時間、memory の上限、止まったときに見る file)は `artifacts/ext2_pilot_run_plan_v2.md`。

## 6. 指示からの逸脱と注記

1. **D1-2 の結果は、指示書の前提と一部違う。**
   - 指示書は「4 人以上のときの扱いを定めていない」としている。基準の本文にはたしかにないが、定義 v1 の 1-2 には扱いが書かれていた(引用は 2 章)。
   - ただし、作り直さなかった被験者を被験者ごとに比べる仕組みがない点と、直接の比較がない点は、指示書の指摘どおりである。
   - 修正は指示どおり v2 として行った。
2. **builder 側の script も v2 として新しく作った**(`ext2_pilot_build_v2.py`)。
   - 指示書が名を挙げたのは `ext2_pilot_v2.py` だけだが、「script も v2 として新しく作る。v1 の script は書き換えない」に従った。
   - 変えたのは、規則の関数化と環境の記録だけ。
3. **D4 で、K1 の test に加えて、全段の rehearsal も v2 の script で行った**(合成データ、約 10 分)。
4. 定義 v2 の「値」の解釈は CC が決めた。
   - 「共通の patch の上での値」を、fmrifm の `gather` で patch に集めた run の値とした。
   - patch の中で mask の外の位置は 0 とし、frame ごとの標準化の前の値を使う。
   - 定義の文書に書き、tag と時刻の証明の前に固定した。
5. 定義 v2 の注記の文(「builder の変更より前に commit する」)を、commit の前に直した。builder の変更はすでに終わっていたため、事実に合わせた。tag を付けた後には変えていない。
6. `ext2_pilot_v2.py` には、v1 の関数 `decode_pairs` が使われないまま残っている。v1 の写しから余計な変更をしないためで、動作には影響しない。

## 7. 作ったもの

| file | 内容 |
|---|---|
| `artifacts/CC_instruction_ext2_pilot_prelaunch_fix_v1.md` | 指示書の写し |
| `artifacts/ext2_pilot_criteria_v2.md` | 基準 v2 |
| `artifacts/ext2_pilot_metric_definitions_v2.md` | 定義 v2 |
| `artifacts/ext2_pilot_criteria_v2_timestamp/`、`artifacts/ext2_pilot_criteria_external_record_v2.md` | 時刻の証明 |
| `scripts/ext2_pilot_v2.py`、`scripts/ext2_pilot_build_v2.py` | pilot の script v2 |
| `research_tests/ext2_k1_v2_test_v1.py`、`artifacts/ext2_k1_v2_test_v1.json` | K1 v2 の test |
| `scripts/ext2_pilot_rehearsal_v2.py`、`artifacts/ext2_pilot_rehearsal_v2.json` | rehearsal v2 |
| `artifacts/ext2_builder_patch_test_v1_rerun_prelaunch_fix_v1.json` | A4 の test の再実行 |
| `artifacts/ext2_pilot_dryrun_v2.json` | dry-run v2 |
| `artifacts/ext2_pilot_run_plan_v2.md` | run plan v2 |
| `artifacts/ext2_pilot_prep_report_v2.md` | この報告 |

## 8. ここで止まる

起動は本人が行う。第 2 部(B1〜B5)は、pilot 指示書 v1 の第 2 部を、指示書 6 章の読み替えに従って行う。その作業は、本人から pilot が終わったと聞いた後に行う。

## 9. commit、tag、zip

- commit と tag:
  - 基準 v2:commit `0e3f593f4ebd38aef5bdf2ca0f0613b6b05dc9bd`。tag `ext2-pilot-criteria-v2`(tag object `8056703`)。
  - 時刻の証明:commit `bee4727`。
  - 準備 v2:commit `01f701a`。tag `ext2-pilot-prep-v2`(注釈付き、tag object `b635c3f`)。
  - この節は、その後の commit で埋めた。
- v1 の file と tag(`ext2-pilot-criteria-v1`、`ext2-builder-patch-v1`、`ext2-pilot-prep-v1`)は変えていない。
- zip:`artifacts/audit/ext2_audit_pilot_prep_v2_20261208.zip`
  - 2026-12-08 13:07 作成、32 件、239,009 byte。
  - sha256 `a3ae7d0ed7f61ff0103a8523651dbf9f64af19c7c947458946e7eeef6c6d4385`。
  - 中の各 file の sha256 は `SHA256SUMS.txt` にある。
  - license、raw、shard、重みは入れていない。
- 写し:`~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/`。
  - sha256 の一致を確かめた。
  - 索引に 25 行目を足した。
- push はしていない。
