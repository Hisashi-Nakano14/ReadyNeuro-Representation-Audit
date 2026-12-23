# Q5：本人が実行する job の起動コマンド（run plan v1）

- 作成日: 2026-12-01
- 仕様: `b31_posthoc_q5_plan_v2.md`（tag `b31-posthoc-q5-freeze-v1`）。code: `scripts/b31_posthoc_q5_v1.py`。
- CC はこれらの job を起動しません。どのコマンドも、変数を使わず path をすべて書いた 1 行です。
- **順番を守ってください。** 1 が終わったら CC に伝え、CC の比較で `PASS (bitwise)` が出た場合に限り 2 以降に進みます（`NOT BITWISE` なら、新しい被験者の抽出は code が拒否します）。

## 順番と所要時間

| 順 | job | 誰が | 所要時間 | 区分 |
|---|---|---|---|---|
| 1 | 同等性の確認のための抽出（pilot の 105 人、747h/seed42、GPU 1） | 本人 | 約 10 分（11-30 の速さ）。pilot の速さなら約 1 時間 | 1 時間以内（最長で約 1 時間） |
| — | 1 の比較（`compare-pilot`） | CC | 約 1 分 | |
| 2 | 新しい被験者の raw の取得（45.27 GB）と照合 | 本人 | 取得 約 10〜40 分、照合 約 5〜15 分 | 1 時間以内 |
| 3 | 新しい被験者の run と clip の選択（CPU） | 本人 | 約 5〜10 分（pilot の 105 人で 412 秒） | 1 時間以内 |
| 4 | 新しい被験者の embedding 抽出（13 checkpoint、GPU 1） | 本人 | 約 1.8 時間（11-30 の速さ）〜約 12 時間（pilot の速さ） | **1 時間超。3 時間を超える可能性がある** |
| — | 照合、probe、検定、まとめ、zip（E） | CC | 約 30〜40 分 | |

## 1. 同等性の確認のための抽出（GPU 1）

```sh
tmux new-session -d -s b31_q5_equiv "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/b31_posthoc_q5_v1.py extract --cohort pilot-equiv --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/logs/b31_q5_extract_pilot_equiv_v1.log"
```

- 出力: `/data1/test/readyneuro/embeddings/b31_q5_pilot_equiv_v1/readyneuro-747h/seed42/`
- log: `/data1/test/readyneuro/logs/b31_q5_extract_pilot_equiv_v1.log`
- 完了の確認: log の最後に `[q5-extract] pilot-equiv DONE` が出て、出力に `extraction_run.json` があること。
- 再開: 同じコマンドをもう一度実行します（完了した checkpoint は飛ばされ、途中の出力は `.incomplete_<時刻>` に移されます。削除はしません）。
- 終わったら CC に伝えてください。CC が凍結済みの embedding と bit 単位で比べ、`artifacts/b31_posthoc_q5/pilot_equivalence_v1.json` に判定を書きます。

## 2. 新しい被験者の raw の取得と照合（`PASS (bitwise)` の場合に限る）

取得（anonymous HTTPS、認証情報なし。v1 で用意したもの）:

```sh
tmux new-session -d -s b31_q5_fetch "bash /home/test/CortexMAE-ReadyNeuro/artifacts/b31_posthoc_q5_fetch_commands_v1.sh 2>&1 | tee -a /data1/test/readyneuro/logs/b31_q5_fetch_v1.log"
```

- 保存先: `/data1/test/readyneuro/raw/b31_q5_holdout_extension_v1/shards/`
- 完了の確認: log の最後に `Q5 FETCH FINISHED` と `96` が出ること。
- 再開: 同じコマンドをもう一度実行します（完了した shard は飛ばされます）。

照合（CPU、読み取りのみ）:

```sh
cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/b31_posthoc_q5_prepare_v1.py verify 2>&1 | tee -a /data1/test/readyneuro/logs/b31_q5_verify_v1.log
```

- 完了の確認: 画面に `Q5 RAW VERIFY: PASS`。保存された report は `/data1/test/readyneuro/raw/b31_q5_holdout_extension_v1/q5_raw_verification_v1.csv` です（3 と 4 は、この report がすべて OK でなければ拒否します）。
- 失敗した shard があれば、取得のコマンドをもう一度実行してから照合をやり直してください。
- 照合のあと、raw を読み取り専用にする場合: `chmod a-w /data1/test/readyneuro/raw/b31_q5_holdout_extension_v1/shards/*.tar`

## 3. 新しい被験者の run と clip の選択（CPU）

```sh
cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES="" /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/b31_posthoc_q5_v1.py select --cohort new 2>&1 | tee -a /data1/test/readyneuro/logs/b31_q5_select_new_v1.log
```

- 出力: `artifacts/b31_posthoc_q5/new_subjects_selection/`（`final_runs.csv`、`final_clips_k18.csv`、`final_clips_k16.csv`、`excluded.csv`、`selection.json`）
- 完了の確認: 画面の最後に `n_included` と `n_excluded` が出ること。
- 再開: 出力は最後にまとめて書かれます。途中で止まった場合は、出力の directory がないことを確かめてから同じコマンドを実行します（directory があれば、選択は 1 回だけという規則により拒否されます）。
- 1 時間以内の CPU の処理なので、CC に任せることもできます。

## 4. 新しい被験者の embedding 抽出（13 checkpoint、GPU 1）

```sh
tmux new-session -d -s b31_q5_extract "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/b31_posthoc_q5_v1.py extract --cohort new --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/logs/b31_q5_extract_new_v1.log"
```

- 出力: `/data1/test/readyneuro/embeddings/b31_q5_holdout_extension_v1/<checkpoint>/`（13 個）
- log: `/data1/test/readyneuro/logs/b31_q5_extract_new_v1.log`（E の照合で、この log を読みます）
- 完了の確認: log の最後に `[q5-extract] new DONE` が出て、13 個の出力のすべてに `extraction_run.json` があること。
- 再開: 同じコマンドをもう一度実行します（完了した checkpoint は飛ばされ、途中の出力は `.incomplete_<時刻>` に移されます）。
- 所要時間: 1 checkpoint あたり、11-30 の速さで約 8 分（1 人約 5.2 秒 × 96 人）、pilot の速さで約 57 分（1 人約 35 秒）。13 個で約 1.8 時間〜約 12 時間です。
- 終わったら CC に「job が終わった」と伝えてください（E: 照合、probe、検定、まとめ、zip）。
