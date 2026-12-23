# EXT2 pilot v1:準備の報告(第1部、A1〜A10)

- 作成日:2026-12-08。作成者:CC。
- 指示書:`artifacts/CC_instruction_ext2_pilot_v1.md`。
- branch:`research/readyneuro-domain-audit`。push はしていない。

## 1. 判定

**READY**。

- 起動前の点検は、tag `ext2-pilot-prep-v1` を除いてすべて ok だった(2026-12-08、guard なしで表示。何も書かない)。
- その tag は、この報告の commit に付けた。

## 2. 起動コマンドと予想時間

本人が実行する。指示書の 6 章と同じコマンドである。

```sh
tmux new-session -d -s ext2_pilot_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_pilot_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_pilot_v1_console.log"
```

- 進み具合:`cat /data1/test/readyneuro/ext2/pilot_v1/PILOT_STATUS.json`。
- 終わると `/data1/test/readyneuro/ext2/pilot_v1/PILOT_COMPLETE.json` ができる。

予想時間は約 2.3 時間である。内訳は `artifacts/ext2_pilot_run_plan_v1.md` の 2 章。

| 段 | 予想時間 |
|---|---|
| build(18 件、8 並列) | 約 125 分 |
| noise_floor(K1(a) が 9/9 なら) | 約 1 分 |
| select_affine、extract、features、verify | 合わせて約 12 分 |

- 剛体の再構築の一部が ext1 とビット一致しないと、noise floor の再構築が加わる。
- その場合の上限は約 4.1 時間である(長い被験者を 3 人まで、約 105 分)。

## 3. A4:剛体を仮定した処理の有無と対応

- **剛体を仮定した処理は見つからなかった。直した箇所はない。**
- 詳細は `artifacts/ext2_builder_patch_v1.md` の 2 章、tag `ext2-builder-patch-v1`。
- 読んだ箇所は 8 か所。
  1. LTA → FSL(`lta_convert`)。
  2. FSL → RAS(`fsl_to_ras`。nitransforms の `post @ inv(params) @ pre`)。
  3. 行列の合成。
  4. 逆行列。
  5. BOLD の再標本化。
  6. T1、mask、label の再標本化。
  7. 格子。
  8. voxel の大きさの記録。
- どれも一般の 4 × 4 で扱っている。回転だけを取り出す処理、転置で逆行列を作る処理はない。
- 単体 test T1〜T5 は PASS(合成データ、本物の `lta_convert`)。
  - 拡縮とせん断を含む行列(行列式 1.094)で、「LTA → FSL → 適用」が「LTA を直接適用」と一致した(12 例。行列の差の最大 2.0e-5)。
- 変更は、T1 → template の model の指定(既定は rigid のまま)、出力の space 名、変換の保存だけである。
- EPI → T1 は剛体のままにした。
- affine の出力の space 名は `MNI152NLin2009cAsym_affine` である。

## 4. A6:rehearsal(合成データ、CPU、GPU なし)

- script:`scripts/ext2_pilot_rehearsal_v1.py`。記録:`artifacts/ext2_pilot_rehearsal_v1.json`。
- 最終の通しで `all_ok = True`(631 秒)。出力は `/data1/test/readyneuro/ext2/scratch/pilot_rehearsal_v1` に置き、終わった後に消した。
- **build を含めて全段を通した。**
  - 合成の被験者 2 人に、偽の画像処理の道具を使った。`lta_convert` は本物である。
  - pilot の `start()` から入り、各段をそれぞれ memory を制限した scope で走らせた。
  - build、noise_floor、select_affine、extract(CPU)、features、verify のすべてで、result ok、`oom_kill` 0 だった。
- **K1(b) の経路を通した。**
  - 片方の被験者の「既存」shard に、偽の動きの小さなずれを入れた。
  - その被験者は K1(a) で不一致になり、変えていない builder で再構築された。
  - F = 1.054、D = 1.054 で、D ≤ 2F の経路が動いた。
- **止まって、再開する経路を通した。**
  - 存在しない model を 1 つ加えた。extract が失敗し、理由を書いて止まった(rc 2、`stopped_at_stage = extract`)。
  - 同じ `start()` で再開した。完了した model は「skipped (complete)」、features の出力は `.incomplete_<時刻>` へ移され、verify をやり直して complete になった。
  - 再開後の `pilot_metrics.json` は、時間の項目と K6 を除いて、1 回目と一致した。
- **K2 の式を確かめた。**
  - 行列式:偽の変換の値との差は affine 3.9e-8、剛体 2.2e-9。
  - 体積の比 V_out / (V_native · det) − 1:−0.0005 と +0.0003。
  - 重ね合わせの PNG(上が剛体、下が affine)を目で確かめた。affine の拡縮とせん断が見え、脳の輪郭と patch の枠が EPI に重なっていた。
- **label:**
  - 「既存」shard に、合成の目立つ値の age / sex を入れた。
  - pilot の root の json、csv、log、txt のどれにも、その値は出なかった。
  - metrics の json に age / sex という辞書の key もなかった。key の名前だけが、K1 の「既存側から外した key」の一覧に出る。これは定義どおり。
- **GPU:**
  - 全工程を `CUDA_VISIBLE_DEVICES=""` で走らせた。
  - extract の 5 回すべてで `torch.cuda.is_initialized() = False` だった。
  - 前後の `nvidia-smi` に、自分の process はなかった。
- 合成では K2 = False になった。2 人に同じ偽の affine をかけたので、体積のばらつきが減らないためである。式の不具合ではない。
- **build の dry-run(実の設定):**
  - 18 件の work item とコマンド行を作った。何も書かない。raw の header と sidecar だけを読み、`participants.tsv` は開いていない。
  - meta は `{"accession"}` だけ。run の並びは 9/9 で ext1 の shard と一致した。
  - 記録は `artifacts/ext2_pilot_dryrun_v1.json`。コマンド行は run plan の 3 章に載せた。
- 1 回目の通しは `all_ok = False` だった。原因は rehearsal 側の点検の不備の 2 点である(8 章を参照)。pilot の code を 2 点直してから、最終の通しをやり直した。

## 5. A7:hcpya の重みと model card

- 記録:`artifacts/ext2_hcpya_weights_record_v1.md`、`artifacts/ext2_hcpya_weights_v1.json`。
- seed43 と seed44 を、revision `42a31cfb` から取得した。
- 6 個すべてで、次が成り立った。
  - sha256 が MANIFEST の値と、tree の LFS oid の両方に一致する。
  - config の blob が tree と一致する。
  - tensor が 196 個、step が 200000。
  - CPU で strict load できる。
- 6 個の `config.yaml` は同一である。
- 解析で seed43/44 を使うかどうかは、事前登録で決める。

model card の引用(固定した revision の README):

- 学習データの表:
  > | `hcpya-native/` | HCP-YA, 880 participants | native | 1,482 | 42, 43, 44 | 3 |
  > | `hcpya-mni/` | HCP-YA, 880 participants | MNI (HCP minimal preprocessing) | 1,482 | 42, 43, 44 | 3 |
- 学習の条件:
  > All 19 runs use one recipe (`configs/model.yaml`). Only the corpus and the seed differ.
- 対になっているか:card の記述の範囲では対である。参加者の数、時間、seed、recipe が同じで、違うのは準備だけである。ただし「同じ run の集合」とは明記されていない。
- `hcpya-mni` の前処理:
  > The `hcpya-mni` runs are the exception. They use the HCP minimally preprocessed volumes, which are nonlinearly normalized to MNI space.
- 論文と違う前処理の入力について:
  > The models expect the paper's preparation: a 2 mm grid, 1 s frames and patches from a cortical grey-matter mask. Other preparations are untested.

  評価については次の記述がある。
  > Appendix Table 6 covers all eight folders on both MNI-normalized and native-space benchmark scans.

  affine で MNI に合わせた入力についての記述はない。

## 6. A8:見積もり

詳細は `artifacts/ext2_pilot_estimates_v1.md` と `.json`。

ext1 の前処理の実績:

| 量 | 値 |
|---|---|
| 並列数 | **12**(log の 3 行目。status の csv でも 50.2 時間のうち 37.8 時間が同時 12 件) |
| wall-clock | 50.2 時間 |
| 1 人あたり(648 人) | 中央値 45.2 分、平均 52.1 分、最大 106.0 分 |
| process の時間 | 成功 562.8 時間、失敗 30.3 時間 |
| peak RSS | ext1 の本番では記録がない。ext1 の pipeline pilot の値:process 15.2 GB、被験者 13.6〜19.2 GB |

本番(affine、648 人)の前処理:

| 並列数 | 時間 | memory |
|---|---|---|
| 8 | 約 71 時間(affine が 20% 遅ければ 86 時間) | 154 GB |
| 12 | 約 48 時間(同じく 57 時間) | 230 GB / 251 GB で余裕がない |

- affine と ext1 の時間の比は、pilot が測る。

ds007857 の容量(取得していない):

- raw:91.0 GB(T1w と rest だけなら 23.7 GB)。
- shard、2 水準:116〜133 GB。
- affine 648 人の shard(391〜508 GB)と embedding(8.8 GB)と合わせて、606〜741 GB になる。
- 現在の `/data1` の空きの 80% は 895 GB で、その内に収まる。
- pilot が残す scratch(約 180〜230 GB)を残したままにすると、80% は 711〜751 GB に下がり、上限側で超える可能性がある。

## 7. 作ったもの

| file | 内容 |
|---|---|
| `artifacts/CC_instruction_ext2_pilot_v1.md` | 指示書の写し |
| `artifacts/ext2_user_decisions_20261208_v1.md` | 決定の記録 |
| `artifacts/ext2_pilot_criteria_v1.md` | 判定基準(付録 A のとおり) |
| `artifacts/ext2_pilot_metric_definitions_v1.md` | 定義 |
| `artifacts/ext2_pilot_criteria_timestamp/` | 時刻の証明 |
| `artifacts/ext2_pilot_criteria_external_record_v1.md` | 外部の記録 |
| `artifacts/ext2_pilot_subjects_v1.txt`、`scripts/ext2_pilot_subjects_v1.py` | 対象 9 人 |
| `artifacts/ext2_builder_patch_v1.diff`、`.md` | builder の変更の diff と説明(clone `ReadyNeuro_ext2_v1`、commit `30808f3`) |
| `research_tests/ext2_synthetic_v1.py`、`research_tests/ext2_builder_patch_test_v1.py`、`artifacts/ext2_builder_patch_test_v1.json` | 単体 test |
| `scripts/ext2_pilot_v1.py` | 起動の script(本人が起動する) |
| `scripts/ext2_pilot_build_v1.py` | builder 側の script |
| `scripts/ext2_pilot_rehearsal_v1.py`、`artifacts/ext2_pilot_rehearsal_v1.json` | rehearsal |
| `artifacts/ext2_pilot_dryrun_v1.json` | 実の設定での dry-run |
| `scripts/ext2_hcpya_weights_fetch_v1.py`、`artifacts/ext2_hcpya_weights_v1.json`、`artifacts/ext2_hcpya_weights_record_v1.md` | hcpya の重み |
| `scripts/ext2_pilot_estimates_v1.py`、`artifacts/ext2_pilot_estimates_v1.json`、`.md` | 見積もり |
| `artifacts/ext2_pilot_run_plan_v1.md` | run plan |

## 8. 指示からの逸脱と注記

1. **A6 で build の段も合成データで通した。** 指示は「build は dry-run まで」だった。
   - 偽の道具と合成データでの実行で、実データは使っていない。
   - 範囲を広げただけで、禁止事項には当たらないと判断した。
   - dry-run も指示どおり行った。
2. **rehearsal を 2 回通した。** 1 回目は `all_ok = False` だった。原因は rehearsal 側の点検の不備の 2 点である。
   - (a) label の点検が、key の名前(定義どおりに残る)まで数えていた。
   - (b) 1 回目と 2 回目の metrics の比較が、所要時間の項目まで比べていた。
   - 1 回目の後に、pilot の code を 2 点直した。
     - 本番の時間の外挿の並列数を 10 から 12 に直した。ext1 の並列数に合わせるため。
     - `build_affine` の log の文言を、同じ scope で作ったことを示すものにした。
   - 最終の通しは直した後の code で行った。記録は最終の通しのものだけである。1 回目の記録は上書きした。
3. **ext1 の前処理の並列数の訂正。**
   - feasibility の報告(`artifacts/ext2_feasibility_report_v1.md` の 252 行と 265 行)と CC のメモでは 10 だった。実際は 12 である(log と status の csv)。
   - feasibility の報告は tag `ext2-feasibility-v1` で固定しているので、書き換えていない。訂正は見積もりの記録(A8)に書いた。
4. `research_tests/ext2_synthetic_v1.py` を、tag `ext2-builder-patch-v1` の後に変えた。
   - 偽の mcflirt に、環境変数 `EXT2_FAKE_PERTURB` のときだけ働く、動きのずれを足した。
   - 変数がないときの動作は変わらない。そのため、A4 の test は再実行していない。
5. hcpya の重みは、認証なしで Hugging Face から取得した(A7 の指示どおり。送った情報は file 名と revision だけ)。
6. FreeSurfer の license は、path として環境変数に渡しただけである。中身は読んでおらず、repo、zip、報告に入れていない。

## 9. ここで止まる

起動は本人が行う。CC は第 2 部(B1〜B5)を、本人から pilot が終わったと聞いた後に行う。

## 10. commit、tag、zip

- 準備の commit:`13e95c38da88063a18b536a5b0524d63e7aca678`。
  - tag `ext2-pilot-prep-v1` は注釈付きで、この commit を指す。
  - この節は、その後の commit で埋めた。
- 先に付けた tag:
  - `ext2-pilot-criteria-v1` → `e0b0b39`(時刻の証明 `bb21ffa`。DigiCert 2026-12-08 02:11:30 GMT)。
  - `ext2-builder-patch-v1` → `23dcb13`。
- builder の clone:`/data1/test/readyneuro/sources/ReadyNeuro_ext2_v1`、branch `ext2-affine-v1`、commit `30808f39c433790f678a596236b33842b9c1fbf5`。
  - 変えていない builder `/data1/test/readyneuro/sources/ReadyNeuro`(`23ddb77`)には触れていない。
- zip:`artifacts/audit/ext2_audit_pilot_prep_v1_20261208.zip`(2026-12-08 11:59、42 件、264,774 byte)。
  - sha256 `df335df9f0354d7e1324b5f901c0a7f806a27bbbdac9ff0c3be7712334495e10`。
  - 中の各 file の sha256 は `SHA256SUMS.txt` にある。
  - license、raw、shard、重みは入れていない。
- 写し:`~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/ext2_audit_pilot_prep_v1_20261208.zip`。
  - sha256 が一致することを確かめた。
  - 索引 `README_b31_audit_index.md` に 24 行目を足した。
- push はしていない。
