# EXT2 smoke v1 の実行計画

- 作成：2026-12-09(CC)。指示書 `CC_instruction_ext2_smoke_v1.md` の K5。
- script：`scripts/ext2_smoke_v1.py`
- 判定基準：`artifacts/ext2_smoke_criteria_v1.md`(tag `ext2-smoke-criteria-v1`、付録 A の写し)
- **起動は本人が行う。** ds007857 の取得が終わり(`raw/FETCH_VERIFIED.json` がある)、CC が READY と報告した後に実行する。
- smoke は label を読まない。`analyze` と `analyze_ds007857` は動かさない。smoke の出力は本番の解析に使わない。

## 1. 起動の命令(指示書 5 章と同一)

```sh
tmux new-session -d -s ext2_smoke_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_smoke_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_smoke_v1_console.log"
```

- guard の flag なしで実行すると、計画と起動時の点検を表示して終わる。何も書かない。

## 2. 起動時の点検(すべて ok でなければ起動しない)

- 出力先がすべて `smoke_v1/` の下にあり、本番の root(`build_affine_v1/`、`chain_v1/`、`ds007857/build_rigid/`、`ds007857/build_affine/`、`ds007857/chain_v1/`)と重ならない。
- tag：`ext2-chain-v1`、`ext2-ds007857-chain-v1`、`ext2-smoke-criteria-v1`、`ext2-smoke-prep-v1`。
- code がそれぞれの tag と同じ：主解析の chain と固定済みの code(23 file)、ds の chain(3 file)、smoke の script と基準。
- 入力：
  - canary の 9 人が本番の build で済んでいる。その A の shard がある。
  - pilot v2 の参照(canary の embedding、A の特徴量、幾何)がある。
  - 4 つのモデルの重みがある(sha256 は抽出のときに確かめられる)。
- GPU が 2 基見える。
- 本番と重ならない：
  - 主解析の chain が wait_build にいる(GPU の段が動いていない)。
  - 本番の build の残りが 24 人以上(smoke の間に主解析の chain が wait_build を出ない)。
  - ds007857 の chain が wait_main より先に進んでいない。
- `ext2-smoke-*` の scope が動いていない。`SMOKE_COMPLETE.json` がまだない(smoke は 1 回だけ)。
- `/data1` の空きが 300 GB 以上(ds の build の段そのものが、始める前に 250 GB を確かめる)。

`FETCH_VERIFIED.json` がない場合も起動はできる。そのときは A の部だけを動かし、B の部は「not run」と記録する。B の確認は not_evaluated になり、判定は SMOKE_INCOMPLETE になる。

## 3. 対象の被験者

- **A の部(9 人)**：canary の 9 人(`artifacts/ext2_pilot_subjects_v1.txt`)。
  - ds004665__1031、ds008507__12、ds008557__21、ds008579__20461、ds008765__YA005、ds008844__9045、ds008919__037、ds008985__9059、ds009062__027
- **B の部(2 人)**：取得の一覧(検証済みの manifest)で、BOLD の容量が中央の順位の 2 人。
  - 規則：BOLD の bytes の昇順(同じ値は key の昇順)に並べ、0 から数えて floor((n−1)/2) 番目とその次。n = 299 のとき、順位 150(中央)と 151。
  - 取得の途中の manifest(`metadata_v2/fetch_manifest_v2.csv`)から求めると、**ds007857__mindm428**(196,692,865 bytes、4 run、順位 150)と **ds007857__mindo356**(196,757,599 bytes、4 run、順位 151)。
  - 本番では、検証済みの manifest から同じ規則で選び直す(取得の manifest は同じ file なので、同じ 2 人になるはず)。
  - label は見ていない。

## 4. 段と時間の見込み

段は順番に動かし、同時には動かさない。どの段も、memory 32 GiB、swap なしの scope の中で動く。段は、それが必要とする段が成功したときだけ動く。A の部が失敗しても、B の部は動かす。

| 段 | 中身(呼ぶ関数) | 必要な段 | 見込み |
|---|---|---|---|
| A_prepare | 本番の build の 9 人の QC の記録、変換、manifest を写す(sha256 を記録)。9 人分の `BUILD_COMPLETE.json` を作る | — | 1 分未満 |
| A_build_check | `C.stage_build_check` ＋ 9 人の変換と QC の記録を読む | A_prepare | 1 分未満 |
| A_select | `C.stage_select_A` | A_build_check | 約 1 分 |
| A_extract_A | `C.stage_extract(cfg, "A")`、4 モデル(canary の比較を含む) | A_select | 約 5〜8 分 |
| A_extract_R_hcpya | `C.stage_extract(cfg, "R_hcpya")`、hcpya-native と hcpya-mni の seed 42 | A_prepare | 約 3〜5 分 |
| A_verify | `C.stage_verify` | 2 つの抽出 | 約 1〜2 分 |
| A_features | 固定済みの `ext2_features_v1.py run`(chain と同じく、その CLI で) | A_select | 約 2〜3 分 |
| B_prepare | `D.fetch_check`、2 人を選ぶ、`subjects.txt` | — | 1 分未満 |
| **B_build** | `D.stage_build`(本物の経路、2 並列) | B_prepare | **約 50〜65 分** |
| B_build_check | `D.stage_build_check` | B_build | 1 分未満 |
| B_select | `D.stage_select` | B_build_check | 1 分未満 |
| B_extract | `D.stage_extract`、4 モデル × R と A、GPU 2 基 | B_select | 約 5〜10 分 |
| B_verify | `D.stage_verify` | B_extract | 1 分未満 |
| B_features | `D.stage_features`(固定済みの特徴量の code ＋ R の D2 / Q1 / GEO) | B_select | 約 1 分 |
| judge | 付録 A の確認 A1〜A6、B1〜B5 → `SMOKE_COMPLETE.json` | — | 1 分未満 |
| **合計** | | | **約 1.2〜1.6 時間** |

- **3 時間を超える段はない。** 一番長いのは B_build。
- 見込みの根拠：
  - **B_build**
    - ext1 の回帰(秒 ≈ 1293 ＋ 2280 × GB − 37 × run、R² 0.83)に、2 人の値(0.197 GB、4 run)を当てると、1 人 1 level あたり約 1,594 秒。今の build の比 1.007 を掛けて約 1,605 秒。
    - 2 並列で R と A を 2 人分(4 job)なので、2 巡で約 54 分。shard の QC と幾何の QC を足して約 55〜60 分。回帰のばらつきを見て 50〜65 分とした。
  - **A の部**：pilot v2 の実測(同じ 9 人、同じ 4 モデル)から。
    - select 53 秒、抽出 359 秒、特徴量 99 秒、verify 69 秒。
    - smoke の特徴量は R の DENSE と SCALE も作るので、少し長い。
  - **B の抽出**：モデルの読み込みが主(1 モデル 1 level あたり 1 分前後)。2 人なので、計算そのものは短い。
- memory：
  - pilot v2 の最大は、抽出 5.0 GiB、select 3.7 GiB、特徴量 3.9 GiB、verify 8.5 GiB。
  - 本番の build の 1 人の子 process の RSS は、9〜18.5 GiB(中央値 14.6 GiB)。run が少なく BOLD の小さい被験者ほど小さい(1 run の被験者で約 9 GiB)。
  - ds007857 の 2 人(4 run、0.2 GB)を 2 並列で build すると、合わせて 20〜30 GiB の見込み。上限 32 GiB に収まる見込みだが、余裕は大きくない。
  - page cache は上限に達しても回収されるので、kill の原因にはならない。kill が起きた場合は、scope の記録(`oom_kill`)と B1 の数値に残る。

## 5. 出力(すべて `/data1/test/readyneuro/ext2/smoke_v1/` の下)

| path | 中身 |
|---|---|
| `SMOKE_STATUS.json` | 段ごとの状態(result、秒、rc、memory の最大、oom_kill) |
| `SMOKE_COMPLETE.json` | 付録 A の確認ごとの結果(pass / fail / not_evaluated)と根拠の数値、段の時間、B の 2 人 |
| `smoke_config.json` | 2 つの chain の設定(default_cfg から、対象と出力先とモデルだけを変えたもの) |
| `start_checks.json` | 起動時の点検 |
| `logs/<段>.log`、`logs/smoke.log` | 段ごとの log |
| `scopes/` | scope ごとの memory の記録 |
| `A/build_view/` | 本番の build の 9 人の写し(QC の記録、変換、manifest)と `BUILD_COMPLETE.json` |
| `A/chain/` | 主解析の chain の出力(build_check、select_A、embeddings、canary、verify、features) |
| `B/build_rigid/`、`B/build_affine/` | ds の 2 人の build(shard、変換、QC、build の log) |
| `B/chain/` | ds の chain の出力(build_check、select、embeddings、verify、features) |

- 本番の出力先には何も書かない。本番の build の出力は読むだけ(写すのは QC の記録、変換、manifest。shard は元の場所で読む)。
- console は `/data1/test/readyneuro/ext2/logs/ext2_smoke_v1_console.log`(tee)。
- 中断した smoke をやり直すと、前の `smoke_v1/` は `smoke_v1.incomplete_<時刻>` に移され、最初から動く。`SMOKE_COMPLETE.json` があれば起動を拒む。

## 6. 進み具合と、終わったときの見え方

```sh
cat /data1/test/readyneuro/ext2/smoke_v1/SMOKE_STATUS.json
tail -f /data1/test/readyneuro/ext2/logs/ext2_smoke_v1_console.log
```

- 動いている間：`SMOKE_STATUS.json` の `status` は `running`、`current_stage` に今の段が出る。
- 終わると：
  - `SMOKE_STATUS.json` の `status` が `complete` になる。
  - `SMOKE_COMPLETE.json` ができる。
  - console の最後の行は `[ext2-smoke] COMPLETE -> .../SMOKE_COMPLETE.json`。tmux の session は閉じる。
- 失敗した段があっても最後まで動き、`SMOKE_COMPLETE.json` に、どの確認が fail / not_evaluated かが書かれる。
- 終わったら CC に「smoke が終わった」と伝える(第 2 部：CC が判定の label を付ける)。

## 7. 解釈と、CC が決めたこと

1. **本番の build の読み方(A の部)**
   - 主解析の chain の `stage_build_check` は、`BUILD_COMPLETE.json` と、cohort の全員の done を読む。本番の build はまだ終わっていない。
   - そこで、9 人の QC の記録、変換、manifest(`work/<key>/results/subjects.json`)を `A/build_view/` に写した。あわせて、9 人分の `BUILD_COMPLETE.json` を作った。
     - `failed_list` は空。
     - `canary` は本番の `BUILD_STATUS.json` の記録。
     - `qc_flags` は 9 人の QC の記録の flag。
   - chain の関数は、そのまま view を `build_root` として読む。shard は本番の場所で読む(写さない)。
   - `stage_build_check` は、E3 と E4 を幾何から計算し直し、QC の flag と比べる。
2. **設定**：2 つの chain の `default_cfg()` から、次の key だけを変えた。test 08 で確かめてある。
   - 主解析：root、config_path、build_root、A_sel、features_dir、cohort_ids(canary の 9 人)、n_cohort、cohort_sha256、モデルの一覧
   - ds：root、config_path、build_roots、procs(2)、モデルの一覧
3. **モデルの一覧**：ckpts ＝ 22373h の seed 42、random_seeds ＝ 101、hcpya ＝ native と mni の seed 42。
   - 主解析の chain は、4 つとも canary のモデルなので、GPU 0 の part に並ぶ(本番と同じ規則)。
   - ds の chain は、交互に分けて GPU 2 基を使う(本番と同じ規則)。
4. **chain の段の呼び方**
   - smoke の各段は、chain の関数を import して呼ぶ。
   - 抽出の part と各モデルは、chain の関数が本番と同じく自分の `_stage` で起動する。そのため、smoke は chain の状態 file(`A/chain/CHAIN_STATUS.json`、`B/chain/DS007857_STATUS.json`)に smoke の run id を書き、環境変数にも同じ値を入れる。
5. **A2 の K16**：主解析の chain の `select_compare` は、run、frame、K18 を比べる。K16 の block は、judge が R(ext1 の選択)と A で比べる。
6. **A4**：judge が、chain の `check_model_dir`(形、NaN と Inf、QC の記録)を R の 9 人に当てる。
7. **A6 の行列式**：SCALE1 ＝ −ln det(M3) ＝ ln(det_T1_to_template)。exp(SCALE1) を、pilot v2 の `geometry_metrics.json` の affine の `det_T1_to_template` と比べる。
8. **B3 の rest**：選ばれた run の `rest_class` が `rest_plain`(ext1 の選択の規則の分類)であること。
9. **B の不通過の原因の区別**：
   - B1 に、被験者と level ごとに、builder の log の「REJECTING the run」と「no usable runs」の数を書く。
   - 全部の run が落ちた場合は、「その被験者のデータが原因」と添える。
10. **判定の label**：judge は確認ごとの結果だけを書く。label(SMOKE_PASS / FAIL / INCOMPLETE)は、CC が第 2 部で付ける。

## 8. test(K4)

`research_tests/test_ext2_smoke_v1.py`、16/16 pass(記録 `artifacts/ext2_smoke_tests_v1.txt`)。合成のデータ、CPU、4 thread、16 GiB の scope。

- **流れ**(段を合成の出力を書くものに置き換え、本物の orchestrator と judge で `SMOKE_STATUS.json` と `SMOKE_COMPLETE.json` を書く)：
  - 全部 pass。
  - A の抽出が失敗しても、B の部は動く。features は動き、verify は skipped、A5 は not_evaluated。
  - 取得が検証されていなければ、B は not run、B の確認は not_evaluated。
  - build で全部の run が落ちた被験者は、B1 が fail で、データが原因と書かれる。
  - 確認ひとつだけの不通過(K16 の違い、D2 の 1e-10 の差、行列式 3.0、embedding の NaN)が、その確認だけを fail にする。
- **本物の段の中身**：
  - 合成の本番 tree に対して、A_prepare と A_build_check を走らせた。主解析の chain の `stage_build_check` は変えていない。E3 の被験者がいる場合といない場合を確かめた。
  - 合成の取得の記録に対して、B_prepare を走らせた。検証されていなければ not run。2 人の選び方と順も確かめた。
- **その他**：
  - 2 人の選び方(同じ値の場合を含む)。
  - 出力先の guard。
  - 設定で変えた key。
  - flag なしでは何も書かないこと。
  - smoke の外からの `_stage` の拒否。
