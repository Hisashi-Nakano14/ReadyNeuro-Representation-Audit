# EXT2 ds007857 chain v1 の実行計画

- 作成日：2026-12-09（CC）。指示書 `CC_instruction_ext2_ds007857_chain_v1.md` の J7〜J9。
- script：`scripts/ext2_ds007857_chain_v1.py`（tag `ext2-ds007857-chain-v1`）。
- **起動は本人が行う。** 取得（`artifacts/ext2_ds007857_download_plan_v2.md`）が終わり、`FETCH_VERIFIED.json` ができてから起動する。主解析の chain と build が動いている間に起動してよい。その場合は、主解析の chain の完了を待ってから build を始める。

## 1. 起動の命令（指示書 6.2 と同一）

```
tmux new-session -d -s ext2_ds007857_chain_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_ds007857_chain_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_ds007857_chain_v1_console.log"
```

- guard の flag なしで実行すると、段、命令、GPU ごとのモデル、起動時の点検を表示する。何も書かない（2026-12-09 に確かめた）。
- 同じ命令で再開する。
  - 終わった段、終わった被験者、終わったモデルは飛ばす。
  - 中断した build はやり直す。作りかけの出力は `incomplete/` に移し、消さない。
- `DS007857_STOPPED.json` がある間は起動しない。原因を確かめてから、本人が名前を変える。

## 2. 起動時の点検（すべて ok でなければ起動しない）

- **tag**：`ext2-analysis-plan-v3`、`ext2-analysis-plan-v3-amend1`、`ext2-analysis-code-freeze-v1`、`ext2-ds007857-chain-v1`。
- **code の同一性**：
  - 凍結した解析と特徴量の code（23 file）が `ext2-analysis-code-freeze-v1` と同一。
  - 23 file とこの chain、build の 2 script（計 26 file）が `ext2-ds007857-chain-v1` と同一。
- **builder**：tag の commit、kernel の sha256（新、旧）、build の環境が ext1 の `subject_env()` と同じ。
- **ファイルの存在**：FreeSurfer license の file（中身は読まない）、shard の QC の参照 shard（R は ext1、A は pilot v2）。
- **重み**：24 モデルすべての sha256。
- **取得**：`FETCH_VERIFIED.json` があること。manifest の sha256 が一致し、すべての file が存在して大きさが一致すること。
- **主解析の入力（ext1 の側）**：R の 13 checkpoint の embedding、ext1 の selection、ext1 の D2。
- **環境と状態**：
  - GPU が 2 基。
  - `/data1` の空きが 250 GB 以上（4 章）。
  - 同じ chain の scope が動いていない。lock も取る。
  - `DS007857_STOPPED.json` がない。
  - ds の結果（`ext2_ds007857_results_v1.json` または `ds007857_stopped.json`）がまだない（1 回だけ実行）。
- 主解析の chain と build は、動いていてよい。読むのは、その状態の file（`CHAIN_COMPLETE.json`、`CHAIN_STOPPED.json`）だけ。

## 3. 段と時間の見込み

| 段 | 内容 | memory の上限 | 見込み |
|---|---|---:|---:|
| wait_main | 5 分ごとに主解析の `CHAIN_COMPLETE.json` を確かめる。`CHAIN_STOPPED.json` なら、その理由で止まる（始めない） | — | 主解析の終わりまで（2026-12-12 の 14〜18 時ごろ） |
| **build** | 取得した全員、R（rigid_regress）と A（affine）。8 並列、ext1 の環境（1 thread）。被験者ごとに scratch を消す | 180 GiB | **約 30〜38 時間** |
| build_check | level ごとの E1、A の E3 / E4 | 8 GiB | 1 分未満 |
| select | ext1 の凍結した選択を R と A に。E2（A）、E5、R と A の時間の選択の比較。両 level で適格な人を残す | 24 GiB | 約 0.2〜0.5 時間 |
| **extract** | 適格な人、R と A、各 24 モデル。GPU 2 基（GPU ごとに 12 モデル × 2 level） | 100 GiB | **約 13〜14 時間** |
| verify | 数、形、NaN / Inf | 24 GiB | 約 0.1 時間 |
| features | 凍結した特徴量の code（A：D2、Q1、GEO、DENSE、SCALE。R：DENSE）と、R の D2 / Q1 / GEO（ext1 の凍結した `compute_features`） | 32 GiB | 約 0.2〜0.5 時間 |
| analyze | 凍結した `analyze_ds007857`（label を読むのはここだけ） | 96 GiB | 約 0.1〜0.5 時間 |
| **合計（主解析の後）** | | | **約 44〜54 時間** |

- **3 時間を超える段：build（約 30〜38 時間）、extract（約 13〜14 時間）。**
- **終わる日時の目安：2026-12-14 の 10 時ごろ 〜 2026-12-15 の 0 時ごろ。**
  - 主解析の chain の終わり（`artifacts/ext2_chain_run_plan_v2.md` 3 章）に 44〜54 時間を足した。
  - 主解析が遅れれば、その分だけ遅れる。
- 見込みの根拠：
  - **build**
    - ext1 の本番の被験者ごとの秒を、選んだ BOLD の bytes と run の数で回帰した（648 人、R² 0.83：秒 ≈ 1293 ＋ 2280 × GB − 37 × run）。
    - ds007857 の一覧（被験者の中央値 0.197 GB、4 run）に当てると、1 人 1 level あたり約 1,590 秒、2 level の合計で約 476,000 秒 × 2。
    - それに今の build の比 1.007 を掛け、8 並列で割ると約 33 時間。
  - **extract**
    - ext1 の 1 モデル（648 人）の実測は 3,835 秒。A はその 1.33〜1.36 倍（pilot v2）。
    - 1 人あたりにすると、R は約 5.9 秒、A は約 7.9〜8.0 秒。
    - 適格な人を約 290〜299 人として、GPU ごとに 12 モデル × (R ＋ A)。
  - **select と features**
    - ext1 の実測（各約 50 分、shard 391 GB）を、ds の shard の量（R 約 39 GB、A 約 54 GB）に比例させた。
  - **analyze**
    - rehearsal（合成、70 人、bootstrap 5,000 回）の実測は約 10 秒。
    - 本番は約 290〜299 人で、特徴量の次元も同じなので、余裕を見て 0.1〜0.5 時間とした。
    - rehearsal の記録：`artifacts/ext2_ds007857_chain_rehearsal_v1.json`。

## 4. disk

- **必要な量（CC の見積もり）**

| 項目 | 量 | 根拠 |
|---|---:|---|
| shard の R | 約 39 GB | BOLD 58.9 GB × 0.66。ext1 の shard / 選んだ BOLD の bytes の比 |
| shard の A | 約 54 GB | R の約 1.38 倍（pilot v2） |
| embedding | 約 11 GB | 48 個 × 約 0.23 GB |
| 同時の scratch | 40 GB の余裕 | 8 人分。ext1 の最大は 1 人約 19 GB（BOLD 2.9 GB）。ds の 1 人は約 0.2 GB |
| 止まる線 | 100 GB | |
| **合計** | **約 250 GB** | 起動時と、build を始める前に確かめる |

- **主解析が終わった時点の空きの見込み：約 370 GB。**
  - 今の空き 946 GB から、主解析の build の残り（A の shard 約 477 GB）、主解析の embedding（約 15 GB）、ds の raw（約 62 GB）を引いた。
- build の間に空きが 100 GB を下回ったら、新しい build を始めずに止まる。

## 5. 止まる条件と、止まったときに見る file

| 条件 | 段 | 見る file |
|---|---|---|
| 主解析の chain が止まった（`CHAIN_STOPPED.json`） | wait_main | `DS007857_STOPPED.json`（主解析の止まった段と理由を写してある） |
| ある level で、最初に終わった 8 人のうち 4 人以上が E1（A は E1、E3、E4 のどれか） | build | `build_stop.json`（`first_check`）、`build_rigid/` または `build_affine/` の `state/`、`qc/` |
| E1 の被験者（どちらかの level）が 60 人に達した | build | `build_stop.json`（`E1`）、`build_status.csv` |
| `/data1` の空きが 100 GB 未満（build の前は 250 GB 未満） | build | `build_stop.json` |
| 数、QC の旗の食い違い | build_check | `build_check.json` |
| 選択の記録の不備 / 適格な人が 0 | select | `select/eligibility.json`、`select/R`・`select/A` の `select_eligibility.json` |
| モデルの失敗 | extract | `extract_stop.json`、`logs/extract.log` |
| 埋め込みの不備 | verify | `verify/embedding_verification.json` |
| SCALE と build の QC の食い違い | features | `features/A/scale_check.json`、`logs/features.log` |
| 主解析の結果の file（`chain_v1/analysis/ext2_results_v1.json`）、paired cohort がない | analyze の前 | `DS007857_STOPPED.json` |
| 解析の失敗 / 結果がすでにある | analyze | `logs/analyze.log` |

- 止まった場合、running の build は終わるまで待ち、新しい build は始めない。
- CC は止まった run を再起動しない。
- **「評価できない」**（ds の F または M が 30 人未満）は、止まる条件ではない。
  - 凍結した関数が `analysis/ds007857_stopped.json` を書き、chain は `DS007857_COMPLETE.json`（`result: 評価できない`）を書いて完了する。

## 6. 進み具合の見方

```
cat /data1/test/readyneuro/ext2/ds007857/chain_v1/DS007857_STATUS.json
```

| 項目 | 内容 |
|---|---|
| `current_stage` | 今の段 |
| `status` | running / stopped / complete |
| `build_progress` | level ごとの done、E1、残り、動いている数、空き |
| `extract_progress` | GPU ごとの最後のモデル |

- 終わったら `DS007857_COMPLETE.json` または `DS007857_STOPPED.json` を見る。
- 結果は `chain_v1/analysis/ext2_ds007857_results_v1.json`、または `ds007857_stopped.json`（評価できない）。
- 記録の場所：
  - 段ごとの log：`chain_v1/logs/<段>.log`
  - scope の memory：`chain_v1/scopes/*.json`
  - build の被験者ごとの log：`build_rigid/rigid_regress/logs/<key>.log`、`build_affine/affine/logs/<key>.log`

## 7. 解釈と、CC が決めたこと

1. **build の並べ方**
   - 被験者を BOLD の bytes の大きい順に並べ、各被験者の R、A の順の 2 つの job とした。
   - 8 job を同時に動かす（2 level で合わせて 8。処理計画 v1 の 8 並列）。
2. **最初の 8 人の確認は level ごと**
   - 「終わった」は done（QC まで済み）または E1（2 回失敗）。終わった時刻の順に、その level の最初の 8 人を見る。
   - A の当たりは E1、E3、E4。R は E1 だけ（E3 / E4 は A の QC）。
3. **E1 の 60 人**
   - どちらかの level で E1 になった被験者を、重ねずに数える。1 回目の失敗（やり直し待ち）は数えない。
4. **shard の QC**
   - 本番の build の QC と同じ確認をした：schema 3、space、patch の数、run の key、label の key がないこと。A は template の格子 [97, 115, 97]。
   - member の名前の接尾辞は、決まった参照の shard（R は ext1 の `ds004665__1031`、A は pilot v2 の同じ被験者）と比べた。参照の shard の JSON は読まない。
   - ds007857 には同じ key の ext1 の shard がないため。接尾辞の集合は被験者によらず同じであることを確かめた（ext1 の 25 個、pilot の 9 個）。
5. **E2 は A だけ**
   - E2 は、template 空間の被覆率（A の幾何 QC）で決まる。R には定義がない（ext1 の R と同じ）。
   - R は E1 と E5。
   - 適格 ＝ 両 level で E1〜E5 のどれにも当たらない人（主解析の paired と同じ考え方）。
6. **R の D2 / Q1 / GEO**
   - ext1 の R は保存した配列を使ったが、ds007857 にはない。
   - そこで、それを作った凍結の `ext1_analysis_v4.compute_features` を、ds の R の shard と R の選択（適格な人）に当てた。
7. **抽出**
   - 24 モデルを交互に 2 つに分け、GPU ごとに 12 モデルとした。各モデルは R、A の順。
   - ds には pilot の参照がないので、抽出の canary はない。
   - 解析が使うのは 13 checkpoint。random-init の 5 つと HCPYA の 6 つは、指示のとおり抽出と確認だけを行う。
8. **build の環境と code**
   - 本番の `ext2_build_affine_v1.py` の build-one と幾何 QC を、level ごとに読み込んで使う（module の `LEVEL` だけを level に合わせる）。
   - R の builder の設定は pilot v2 の `rigid_regress`（K1 で ext1 と bitwise 一致）と同じ。
9. **再開の扱い**
   - kill で中断した build の試行は「interrupted」と記録し、失敗の回数には数えない（本番の build と同じ）。

## 8. test と rehearsal（J8）

- **unit test**：`research_tests/test_ext2_ds007857_v1.py`、**12/12 pass**（記録 `artifacts/ext2_ds007857_tests_v1.txt`）。
  - 取得 v2 の規則：frame の条件、20 の上限、sidecar の継承、derivatives の除外、最初の T1w。
  - flag なしでは何も書かないこと。`FETCH_VERIFIED.json` は全部合格のときだけ書かれること。
  - 24 モデルの分け方。最初の 8 人の規則（R と A）。E1 の 60 人。空きの止まり。
  - rehearsal の hook が scratch の外で拒まれること。
  - 解析の config が、凍結した `analyze_ds007857` の読む key をすべて持つこと。
- **rehearsal**：`scripts/ext2_ds007857_chain_rehearsal_v1.py`。合成だけ、CPU、各段 2 process / 2 thread まで、scope は 6 GiB まで、全体は 16 GiB の scope。
  - **9/9 pass**（`artifacts/ext2_ds007857_chain_rehearsal_v1.json`、console は `_console.log`）。2,550 秒。
  - scratch は終わってから消した。
  - 訓練の側は、主解析の chain の rehearsal の合成の世界を作り、主解析の chain そのものを 1 回走らせて作った（1,334 秒）。

| # | 場合 | 結果 |
|---|---|---|
| 1 | 正常に終わる（72 人。A の E3 が 1 人、E2 が 1 人、R の 1 回目の失敗が 1 人） | 完了、evaluated。適格 70 人（F 34 / M 36）。やり直した人は failed→ok。scratch の残り 0 |
| 2 | 主解析の chain が止まった | wait_main で止まり、理由を写した。build の root は作られない。再起動も拒否 |
| 3 | `FETCH_VERIFIED.json` がない | 起動を拒否。何も作らない |
| 4 | 最初の 8 人の確認（A の E3 が先頭の 4 人） | build で止まった（A の done 4、R の done 5）。select は始まらない |
| 5 | E1 が 60 人に達する | build で止まった（R の E1 60、残り 4）。select は始まらない |
| 6 | build 中と抽出中の 2 回 kill し、同じ命令で再開 | 完了（launch 3 回、interrupted 2、scope の残り 0） |
| 7 | 評価できない（F 20 / M 20） | 凍結した関数の記録（評価できない、F < 30 or M < 30）を書き、完了 |
| 8 | 結果の file がある | 凍結の analyze は rc 4 で拒否し、結果は不変。chain も起動を拒否 |
| 9 | 主解析の結果の file がない | features まで済ませ、analyze の前で止まった。analysis は作られない |

- rehearsal の中だけの代わり（本番では使わない。root が scratch の下にないと拒否する）：
  - build-one と幾何 QC は、合成の shard、変換、manifest、幾何を書く代わりのもの。
  - 抽出は `ext2_chain_v1.fake_extract`。
- 本番と同じ code を通るもの：
  - build の並べ方、並列、やり直し、止まりの判定、shard の QC（fmrifm で読む）、変換の確認。
  - build_check、select（凍結の `select_subjects`）、verify。
  - 特徴量（凍結の code と `compute_features`）、`analyze_ds007857`（凍結）。
- 本番の build-one と幾何 QC（`ext2_build_affine_v1.py` の関数）は、今動いている本番の build で使われている code そのもので、変えていない。
