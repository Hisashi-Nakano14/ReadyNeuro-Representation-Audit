# EXT2 chain v1 の実行計画

- 指示書：`artifacts/CC_instruction_ext2_analysis_code_and_chain_v1.md`（H6、H9）。
- 計画：`artifacts/ext2_analysis_plan_v3.md`（tag `ext2-analysis-plan-v3`）、付属 `artifacts/ext2_analysis_plan_v3_annex_v1.md`、追補 1 `artifacts/ext2_analysis_plan_v3_amendment1.md`（tag `ext2-analysis-plan-v3-amend1`）。処理計画 v1（tag `ext2-processing-plan-v1`）。
- code：`scripts/ext2_chain_v1.py`、`scripts/ext2_features_v1.py`、`scripts/ext2_analysis_v1.py`（tag `ext2-analysis-code-freeze-v1`、`ext2-chain-v1`）。
- **起動は本人が行う。** CC は起動しない。

## 1. 起動の命令（指示書 6 章と同じ）

```
tmux new-session -d -s ext2_chain_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_chain_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_chain_v1_console.log"
```

- build が動いている間に起動してよい。chain は `BUILD_COMPLETE.json` ができるまで、5 分ごとに見て待つ（その間は sleep だけで、CPU も memory もほとんど使わない）。
- guard flag なしで起動すると、計画と起動時の点検を表示して終わる。何も書かない。
- 抽出の命令の dry-run（読むだけ。GPU を使わない。何も書かない）：`.venv/bin/python scripts/ext2_chain_v1.py _dryrun-extract`。

## 2. 起動時の点検（読むだけ。1 つでも外れると始めない）

- tag 4 つ：`ext2-analysis-plan-v3`、`ext2-analysis-plan-v3-amend1`、`ext2-analysis-code-freeze-v1`、`ext2-chain-v1`。
- code が tag `ext2-chain-v1` の commit と同じこと：chain、特徴量、解析の 3 つと、import する ext1 / b31 / pilot の file、計画と追補、`configs/model.yaml`、`src/fmrifm`（`git diff --name-only ext2-chain-v1 -- <files>` が空で、すべて追跡されていること）。
- 重みの 19 file（13 checkpoint と HCPYA の 6）が置き場所にあり、sha256 が付属 file の値と同じこと（起動時に全部を hash する。約 1〜2 分）。random-init は `readyneuro-747h/seed42` の config を使う。
- R の embedding（13 + random-init 5）が 648 人分あること。ext1 の select、特徴量、結果の記録（fold と 3.10 の値）があること。
- cohort の一覧の sha256、canary の 9 人。
- GPU が 2 つ見えること。/data1 の空きが 60 GB 以上（必要な量は約 20 GB。下の 5 章）。
- 他の ext2 chain の scope が動いていないこと。`CHAIN_STOPPED.json` がないこと。chain の lock を取れること。
- memory を制限した user scope を作れること。

## 3. 段と、資源と、時間の見積もり

各段（wait_build を除く）は、memory を制限した user scope の中で動く（`systemd-run --user --scope -p MemoryMax=<GiB> -p MemorySwapMax=0`）。段は 1 つずつ順に動く。

| 段 | 内容 | label | MemoryMax | thread / 並列 | 見積もり |
|---|---|---|---:|---|---:|
| wait_build | 5 分ごとに `BUILD_COMPLETE.json` を見る。`BUILD_ABORTED.json` なら理由を書いて止まる | 読まない | （scope なし） | sleep | build の終わりまで |
| build_check | 数、build の canary、E1（`failed_list`）、E3 / E4（QC を再計算して照合）。不適格 33 人以上で止まる | 読まない | 8 GiB | 1 | 1 分未満 |
| select_A | ext1 の凍結済みの select を A の shard に。E2（選ばれた run の coverage < 0.60）、E5。R と A の時間方向の選択の比較。E1〜E5 の合計 33 人以上で止まる | 読まない | 24 GiB | 8 thread | 約 50 分（ext1 の select の実測） |
| extract_A | 24 モデル（13 + random-init 5 + HCPYA 6）。GPU 2 つ、ext1 の 2 分割（GPU ごとに 1 process、モデルを順に。GPU の中の並列なし）。canary のモデル 4 つを GPU 0 で最初に。各 canary のモデルの後に、pilot の 9 人を pilot v2 の file と bitwise で比べる。違えば両方の GPU を止める | 読まない | 100 GiB | GPU ごとに 1 process | **約 12.8 時間**（GPU ごとに 12 モデル × 約 64 分。ext1 の実測 3,828〜3,852 秒 / モデル / 648 人） |
| extract_R_hcpya | HCPYA の 6 モデルを、ext1 の 648 人の R の入力に | 読まない | 100 GiB | GPU ごとに 1 process | **約 3.2 時間**（GPU ごとに 3 モデル） |
| verify | 30 モデルの全 file の数、形、NaN / Inf、clip の QC。canary の 4 つの記録 | 読まない | 24 GiB | 8 thread | 約 10 分 |
| features | A の D2 / Q1（ext1 の凍結済みの関数）、GEO、DENSE（R と A、n = 6 / 12 / 24）、SCALE（build の QC と照合。違えば止まる） | 読まない | 32 GiB | 8 thread | 約 1 時間（ext1 の features の実測 50 分 + DENSE） |
| analyze | 計画 v3 の 3 章、4 章、追補 1 | **読む**（ここだけ） | 96 GiB | 40 process × 1 thread | 約 50 分 |

- **合計**：build の後、約 **19 時間**。3 時間を超える段は extract_A（約 12.8 時間）と extract_R_hcpya（約 3.2 時間）。待つ段（wait_build）は build の残りの時間。
- **終わる日時の目安**：build は 2026-12-08 16:29 に起動、72〜74 時間の見込み（`artifacts/ext2_build_affine_run_plan_v1.md`）→ 2026-12-11 16:30〜18:30。chain はその約 19 時間後、**2026-12-12 の 12 時〜14 時ごろ**。
  - 注（2026-12-08 20:04 に `BUILD_STATUS.json` だけを読んだ）：build は 17 / 648 人が終わり、失敗 0、canary 9/9 passed、空き 1,007 GB。起動から 3.5 時間で 17 人（約 4.9 人 / 時間。17:37 からの 2.35 時間では 10 人、約 4.3 人 / 時間）は、計画の平均（約 9 人 / 時間）より遅い。このままの速さなら、build の終わりは 2026-12-14 の 5 時〜24 時ごろ、chain の終わりはその約 19 時間後（2026-12-15 の 0 時〜19 時ごろ）になる。始まって間もない数で、study の順番（今は ds008507 の 8 人）に左右されるので、確かではない。chain は build の終わりを待つので、起動の時期は変わらない。
- analyze の見積もりの根拠：
  - 1 回の `u5_run` の時間を、実際の大きさ（620 人、17 study、1 thread）の合成の data で測った。7〜18 次元 9 ms、1024 次元 110 ms、1728 次元 169 ms、5184 次元 481 ms、残差化つき 1024 次元 243 ms。
  - bootstrap は 1 反復あたり約 10.5 CPU 秒。5,000 回で約 14.6 CPU 時間、40 process で約 22 分。
  - study の probe（62 個）、U1、U2、3.8、S4 の ridge をあわせて、約 15〜20 分。
- **analyze の並列と memory**：40 process（fork）、各 1 thread（`threadpool_limits(1)`）。bootstrap は 25 反復ずつに分けて配り、結果を反復の番号の位置に戻す。結果は process の数によらない（test 3 で、1 process と 3 process の結果が bitwise で同じことを確かめた）。親の data は 2〜3 GB、process ごとの一時の memory は 100〜200 MB と見込み、上限を 96 GiB とした（build の後で、他の大きな仕事がない前提）。

## 4. 記録と止まり方

- 根：`/data1/test/readyneuro/ext2/chain_v1/`。
- `CHAIN_STATUS.json`（短い。段ごとの結果、開始、終了、秒、memory の peak、OOM）、`logs/<段>.log`、`logs/ext2_chain_v1.log`、`scopes/*.json`（scope ごとの memory.peak / memory.events）。
- 完了：`CHAIN_COMPLETE.json`。結果：`analysis/ext2_results_v1.json`、`analysis/ext2_results_summary_v1.md`。監査用の個人ごとの予測と label：`analysis/ext2_predictions_audit_v1.json`（zip に入れない）。bootstrap の標本：`analysis/bootstrap_indices.npy`（sha256 は結果に記録）。
- 止まる場合：`CHAIN_STOPPED.json` に段と理由（と、その時点の数の記録）を書いて止まる。これがある間は、chain は始まらない（本人が名前を変えると再開できる）。
  - build が `BUILD_ABORTED.json` で終わった。
  - build_check：数が合わない、build の canary が passed でない、QC の flag が再計算と合わない、E1 / E3 / E4 が 33 人以上。
  - select_A：E1〜E5 が 33 人以上、選ばれた run の coverage の記録がない。
  - extract：あるモデルの抽出の失敗、canary の不一致（両方の GPU の process を止める。次のモデルは始めない）。
  - verify：file の欠け、形、NaN / Inf、canary の記録の欠け。
  - features：SCALE が build の QC と 1e-9 を超えて違う。
  - analyze：3.10 の不一致（1e-12 超）、不適格 33 人以上、保持される study が 8 未満。識別の結果は書かない。数だけを `analysis/analysis_stopped.json` に書く。
- 再開：同じ命令で再開する。終わった段は飛ばす。抽出は、終わったモデルを凍結済みの code が飛ばし、途中のモデルの出力は `.incomplete_<時刻>` に移す（消さない）。select と features の途中の出力も移す。analyze は一度だけ：結果があれば実行しない。止まった記録（`analysis_stopped.json`）があれば chain を止める。

## 5. disk

- 書く量：A の embedding 24 モデル × 約 0.47 GB ＝ 約 11 GB、R の HCPYA 6 × 0.47 ＝ 約 3 GB、select / 特徴量 / 解析 1 GB 未満。合計 約 15〜20 GB。
- 点検の下限は 60 GB（起動時と、build の終わりの時点）。今の空きは約 1,050 GB。build が使う分（計画で約 400 GB）を引いても足りる。

## 6. 抽出の命令（production、dry-run で確かめたもの）

- 凍結の後（tag `ext2-chain-v1` = commit `a797f80`）に、`.venv/bin/python scripts/ext2_chain_v1.py _dryrun-extract` を 1 回動かした（2026-12-08 20:05 ごろ JST、memory 8 GiB の scope、GPU を見せない）。**30 の job すべてで、重みの sha256 が ok、出力の場所はまだない。`dry-run: 0 problem(s); nothing was written`。** 全文：`artifacts/ext2_chain_dryrun_extract_v1.txt`。
- 段の命令（chain が `systemd-run --user --scope -p MemoryMax=100G -p MemorySwapMax=0` の中で、2 つを同時に起動する。各 part は自分の session で動き、片方が止まると chain がもう片方も止める）：

```
[A part 0] CUDA_VISIBLE_DEVICES=0 CUDA_DEVICE_ORDER=PCI_BUS_ID OMP_NUM_THREADS=8 .venv/bin/python scripts/ext2_chain_v1.py _stage extract-part --config /data1/test/readyneuro/ext2/chain_v1/chain_config.json --level A --part 0
[A part 1] CUDA_VISIBLE_DEVICES=1 ... --level A --part 1
[R_hcpya part 0] CUDA_VISIBLE_DEVICES=0 ... --level R_hcpya --part 0
[R_hcpya part 1] CUDA_VISIBLE_DEVICES=1 ... --level R_hcpya --part 1
```

- 各 part は、モデルを 1 つずつ順に `_stage extract-one --level <A|R_hcpya> --model <ckpt:名前/seed | random:seed>` で動かす（中身は pilot v2 と ext1 v4 の凍結済みの抽出の関数と同じ行）。順番：

| part | GPU | モデル（順に） |
|---|---|---|
| A 0 | 0 | **22373h/seed42、random 101、hcpya-native/seed42、hcpya-mni/seed42**（canary の 4 つ。各モデルの後に、pilot の 9 人を pilot v2 と bitwise で比べる）、2984h/seed43、5919h/seed43、11837h/seed43、22373h/seed44、random 303、random 505、hcpya-native/seed44、hcpya-mni/seed44 |
| A 1 | 1 | 747h/seed42、747h/seed43、1520h/seed42、1520h/seed43、2984h/seed42、5919h/seed42、11837h/seed42、22373h/seed43、random 202、random 404、hcpya-native/seed43、hcpya-mni/seed43 |
| R_hcpya 0 | 0 | hcpya-native/seed42、hcpya-mni/seed42、hcpya-mni/seed44 |
| R_hcpya 1 | 1 | hcpya-native/seed43、hcpya-native/seed44、hcpya-mni/seed43 |

- guard flag なしの表示（読むだけ、何も書かない）も凍結の後に動かした：起動時の点検は **全部 `[ok]`**（tag 4 つ、code が `ext2-chain-v1` と同じ（23 file）、重み 19、R の embedding 18 × 648、ext1 の file、cohort の sha256、canary 9 人、GPU 2、空き 1,038 GB、他の scope なし、`CHAIN_STOPPED.json` なし、python 2 つ）。全文：`artifacts/ext2_chain_plan_print_v1.txt`。
  - 注：この表示の中の起動の命令は、docstring の行の継ぎ目のために、`python` の後に空白が余分に入って見える。**写すときは 1 章の命令を使う。**

## 7. rehearsal

- `scripts/ext2_chain_rehearsal_v1.py`。合成の world（9 study × 女 6 / 男 6 ＝ 108 人。label は合成）を scratch（`/data1/test/readyneuro/ext2/scratch/chain_rehearsal_v1/`）に作り、**本物の chain の code**（`_rehearsal <cfg> start`。guard flag は使わない）を、本物の段、本物の scope、本物の select / 特徴量 / 解析で動かした。偽物にしたのは、凍結済みの抽出の呼び出し（`run_checkpoint` / `run_random_init` の 1 行）と GPU の情報だけ（その行は 6 章の dry-run で確かめた）。CPU、2 thread、driver の scope 4 GiB、段の scope 2〜6 GiB、n_boot 30、analyze 2 process。
- 結果：**9 件すべて pass**（2026-12-08 18:43〜19:59 JST、4,550 秒）。記録：`artifacts/ext2_chain_rehearsal_v1.json`。終わった後、scratch は消した。

| # | 場面 | 確かめたこと | 結果 |
|---|---|---|---|
| 1 | 正常（不適格 E3 1 人、E4 1 人、時間の選択が R と A で違う 3 人） | 全段が完了。paired 106、3.9 の対象 3 人、3.10 ok、DENSE あり、要約 md あり。GEO = REMOVED、EMB = RETAINED（合成の設計どおり）。段の秒：select 10、extract_A 26、R_hcpya 7、verify 9、features 66、analyze 1,182 | pass |
| 8 | 解析の 2 回目 | analyze を直接もう一度 → rc 4、結果は変わらない。chain をもう一度 → rc 0（終わった段を飛ばす） | pass |
| 2 | build が `BUILD_ABORTED.json` で終わる | wait_build で止まる（rc 2）。もう一度起動しても止まる | pass |
| 3 | 抽出の canary の不一致（random 101、1 人、1 ulp） | extract_A で止まる。その後のモデルは始まらない | pass |
| 5 | 不適格 33 人（E1 11、E3 11、E4 11） | build_check で止まる | pass |
| 4 | 3.10 の不一致（ext1 の記録を 1e-9 ずらす） | analyze で止まる。結果は書かない | pass |
| 6 | 保持される study が 8 未満（2 study で女性 2 人ずつが E5） | E5 = 4、保持 7 study → analyze で止まる（`analysis_stopped.json` に数だけ） | pass |
| 7 | extract_A の最中に chain を SIGKILL → 同じ命令で再開 | 残った scope なし。再開で完了。3.10 ok | pass |
| 9 | 3 人の shard に std の member がない | DENSE から 3 人を除き（5% 以下）、完了 | pass |

- rehearsal の途中で直したこと（どれも合成の world の作り方。chain、特徴量、解析の code は変えていない）：
  - 1 回目：1 study 5 / 5 人では、case 1 の不適格 1 人で study が 8 未満になった → 6 / 6 人に。
  - 2 回目：A の合成の shard が全員同じ大きさと位置で、GEO の 7 列が全員で同じ値になり、凍結済みの b31 の U1（`r2_study`）が 0 で割った → A の shard に、性別と無関係な大きさと位置の揺れを入れた（実データの GEO は pilot v2 で人ごとに違うことを確かめてある）。
  - 3 回目：case 6 で短くした人に canary の人（各 study の 1 人目）が入っていて、canary の照合で止まった（chain としては正しい止まり方）→ canary でない人に変えた。最後の 4 回目を、凍結した code で最初から最後まで動かした。

## 8. 本人の作業

1. （任意）ds007857 の取得：`artifacts/ext2_ds007857_download_plan_v1.md` の 4 章の命令。build の最中でよい。
2. 1 章の命令で chain を起動する。build の最中でよい。
3. 終わったら `CHAIN_COMPLETE.json` または `CHAIN_STOPPED.json` を見る。止まった場合は、CC が再起動することはない。
