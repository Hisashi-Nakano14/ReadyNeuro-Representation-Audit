# ext1 run plan v1（前処理の完了の後の手順）

- 作成日: 2026-12-01
- code: `scripts/ext1_analysis_v1.py`（tag `ext1-analysis-code-freeze-v1`）。事前登録: `artifacts/ext1_prereg_plan_v1.md`（tag `ext1-prereg-freeze-v1`）。実装の解釈: `artifacts/ext1_prereg_interpretations_v1.md`。
- **抽出（3、4）は、次の 3 つがそろわないと起動を拒否します**: tag `ext1-prereg-freeze-v1`、tag `ext1-analysis-code-freeze-v1`、時刻の証明の検証の記録（`artifacts/ext1_prereg_external_record_v1.md`）。どれも 2026-12-01 にそろいました。
- 見積もりの根拠: Q5 の新しい被験者 96 人（選択 310 秒、抽出 1 checkpoint 464 秒 = 1 人 4.8 秒）、b31 の Q1 の特徴（105 人 305 秒）、pilot。ext1 の解析の対象は、選択の後の維持された study の含めた被験者で、最大 681 人（以下、約 650 人として見積もる）。
- 各段は 1 回だけ実行します。結果を見て設定を変えません。

## 0. 前処理の完了の確認（CC、log を読むだけ）

- `/data1/test/readyneuro/ext1/build/PREPROCESS_COMPLETE.json` があり、`/data1/test/readyneuro/ext1/logs/ext1_preprocess_v1.log` が `[ext1-preprocess] DONE` で終わる。
- `preprocess_status.csv`、`not_verified_subjects.csv` で、失敗した被験者と照合を通らなかった被験者を確かめる。

## 1. 選択（CC、CPU、約 40 分）

```
cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py select 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_select_v1.log
```
- 出力: `artifacts/ext1_results/selection/`（`final_runs.csv`、`final_clips_k18.csv`、`final_clips_k16.csv`、`excluded.csv`、`selection.json`）。
- 完了の確認: `selection.json` の `stop_rule`。**`EXT1 = STOP`（維持された study が 8 未満）なら、ここで終わり。解析に進まない。**
- 再開: 1 回だけ実行する設計（出力があれば拒否）。途中で止まった場合は、`selection/` を時刻つきの名前に移してから再実行し、経緯を記録する。

## 2. GPU の間の同等性の確認（本人、GPU 0、数分）

pilot の 5 人 × 2 checkpoint を GPU 0 で抽出し、pilot の結果（GPU 1）と bit 単位で比べます。

```
tmux new-session -d -s ext1_gpu_check "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py gpu-check --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_gpu_check_v1.log"
```
比較（CC、CPU、1 分）:
```
cd /home/test/CortexMAE-ReadyNeuro && /data1/test/venvs/b31-probe/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py gpu-check-compare
```
- 出力: `/data1/test/readyneuro/embeddings/ext1_gpu0_check_v1/`、report `artifacts/ext1_results/gpu_equivalence.<時刻>.json`。
- 判定: 10 file すべて bit 単位で一致 → GPU 0 と 1 の両方を使う（3a と 3b を同時に）。一致しない → GPU 1 だけを使う（3b の後に、3a のコマンドの `CUDA_VISIBLE_DEVICES=0` を `1` にして実行）。

## 3. 抽出（本人、GPU、**3 時間超**）

18 の model（13 checkpoint と random-init の 5 seed）を半分ずつ（part 0 は偶数番目、part 1 は奇数番目）。1 model あたり約 650 人 × 4.8 秒 ≈ **約 52 分**。

- 2 基を使う場合: 9 model ずつ並行して **約 8 時間**。
- GPU 1 だけの場合: 18 model で **約 16 時間**。

3a（GPU 0、part 0）:
```
tmux new-session -d -s ext1_extract_p0 "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py extract --part=0 --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_extract_part0.log"
```
3b（GPU 1、part 1）:
```
tmux new-session -d -s ext1_extract_p1 "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py extract --part=1 --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_extract_part1.log"
```
- 出力: pretrained は `/data1/test/readyneuro/embeddings/ext1_v1/<checkpoint>/`、random-init は `/data1/test/readyneuro/embeddings/ext1_v1_random_init/seed<s>/readyneuro-747h/seed42/`。合計 約 10 GB。
- 使った GPU は、各出力の `ext1_run.json` と `wrapper_run.json`（または `random_init.json`）に、index、名前、UUID、PCI bus とともに記録されます。
- 進み具合: `tail -3 /data1/test/readyneuro/ext1/logs/ext1_extract_part0.log`（part1 も同様）。model ごとに start と end の行。
- 完了: 2 つの log がそれぞれ `[ext1-extract] part N DONE` で終わる。
- 再開: 同じコマンドをもう一度。完了した model は飛ばし、途中の出力は `.incomplete_<時刻>` に移してからやり直します。

## 4. 照合（CC、CPU、約 15 分）

```
cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py verify
```
- report: `artifacts/ext1_results/extraction_verification.<時刻>.json`（上書きしない。最新の名前は `extraction_verification.latest`）。判定は report の全文の `all_ok` と各 check で行う。
- 項目: file 数（npz と qc.json）、block と run key と patch の数と重みの sha256、NaN、決定性の 3 clip、重みの照合、random-init の state dict の hash が b31 と同じ、GPU の記録、log。全 file の sha256 の manifest。
- `all_ok` でなければ、5 以降に進まない（5、6 の code も拒否する）。

## 5. 特徴（CC、CPU、約 35 分）

```
cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py features 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_features_v1.log
```
- 出力: `/data1/test/readyneuro/baselines/ext1_v1/`（D2、Q1 の 2 つ、範囲の外の patch の数の記録）。

## 6. probe、H2、H3、記述、判定（CC、CPU、約 30〜60 分）

```
cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= /data1/test/venvs/b31-probe/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py analyze 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_analyze_v1.log
```
- H1 の 21 の study の probe は、8 process で並列に回します（1 process 1 thread）。CPU 8 core、memory は 1 process あたり 1 GB 未満（650 × 1024 の行列）。
- H2（seed 41005）、H3（seed 41004）、U1（seed 41001）、U2 は、主 process で順に。
- 出力: `artifacts/ext1_results/ext1_results_v1.json`（1 回だけ書く）。`H1`、`H2`、`ASYMMETRY` のラベル。
- その後、CC が結果の md、commit、tag、監査用 zip を作る（次の指示書）。

## 全体の所要時間（前処理の後）

| 段 | 誰 | 時間 |
|---|---|---|
| 1 選択 | CC | 約 40 分 |
| 2 GPU の確認 | 本人 + CC | 数分 |
| 3 抽出 | 本人 | **約 8 時間（2 基）／約 16 時間（1 基）。3 時間超** |
| 4 照合 | CC | 約 15 分 |
| 5 特徴 | CC | 約 35 分 |
| 6 解析 | CC | 約 30〜60 分 |
| 合計 | | **約 10〜18 時間（3 時間超）** |
