# ext1 run plan v3（無人の連鎖）

- 作成日: 2026-12-02
- run plan v2（`artifacts/ext1_run_plan_v2.md`）の手順 1〜6 を、本人の不在の間に無人で進めるため、1 回の起動で順に実行する連鎖の script（`scripts/ext1_unattended_chain_v1.py`）にした。理由と性質は `artifacts/ext1_unattended_chain_note_v1.md`。
- 連鎖は、凍結済みの v2 の code（`scripts/ext1_analysis_v2.py`、tag `ext1-analysis-code-freeze-v2`）の command を、run plan v2 に書かれたとおりの文字列で呼ぶだけで、解析の内容は変わらない。下の「v2 の手順」は、連鎖が各段で実行する内容の説明として、そのまま残す。
- GPU の判定: 2 基とも pilot と bit 単位で一致（`artifacts/ext1_results/gpu_decision.20261202T083438.json`）→ 2 基を使う。

## 連鎖の起動（本人、1 回だけ）

```
tmux new-session -d -s ext1_chain "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_unattended_chain_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_chain_v1_console.log"
```

- 起動の条件（そろわなければ拒否）: `--i-am-the-user-starting-a-long-job`、tag `ext1-prereg-freeze-v1` と `ext1-analysis-code-freeze-v2`、時刻の証明の検証の記録、GPU の判定の report（抽出を許す判定であること）。
- 何を実行するかだけを見る（GPU も job も使わない）: `/home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_unattended_chain_v1.py --dry-run`

## 連鎖の段（前の段が成功した場合だけ次へ）

| 段 | 内容 | 進む条件（自動） | 時間の見積もり | 同時に使う CPU と memory |
|---|---|---|---|---|
| 1 | `PREPROCESS_COMPLETE.json` を 5 分おきに待つ（最長 96 時間）。前処理の job には触れない | marker ができる | 前処理の残り（2026-12-02 08:40 で 200 / 681 人、1 人 約 2,500〜2,800 秒、12 並列）**約 29〜30 時間** | なし |
| 2 | 前処理の結果を記録（成功、失敗と理由、照合を通らなかった被験者）→ `/data1/test/readyneuro/ext1/chain/preprocess_summary.json` | 常に進む（失敗した被験者は除いて先へ） | 1 分未満 | 1 core |
| 3 | 選択（v2 `select`） | `selection.json` があり、`EXT1 = PROCEED`。**`EXT1 = STOP` なら、記録して終了** | 約 40 分 | 8 thread、2〜4 GB |
| 4 | 抽出（v2 `extract --part=0` を GPU 0、`--part=1` を GPU 1、同時） | 両方の part が rc 0 で `DONE`。失敗した part は 1 回だけ自動でやり直す（完了した model は飛ばされる）。2 回目も失敗 → 記録して終了 | **約 8 時間** | part ごとに GPU 1 基、8 thread、6〜10 GB |
| 5 | 照合（v2 `verify`） | 保存された report の `all_ok` が真。偽 → 記録して終了 | 約 15 分 | 8 thread、約 2 GB |
| 6 | 特徴（v2 `features`） | `features_qc.json` ができる | 約 35 分 | 8 thread、2〜4 GB |
| 7 | 解析と判定（v2 `analyze`） | `ext1_results_v1.json` ができる | 約 30〜60 分 | 8 process × 1 thread + 1 process（8 thread）、約 8 GB |

- 全体: 起動から **約 39〜41 時間**。前処理が見込みどおりなら、2026-12-03 の昼過ぎに選択が始まり、**2026-12-04 の 0〜2 時ごろ**にすべて終わる見込み（前処理の速さしだいで前後する）。
- 各段は、結果のファイルがすでにあれば実行しない（各 1 回）。

## 状態の確認（戻ってから）

- `/data1/test/readyneuro/ext1/CHAIN_COMPLETE.json`: すべて終われば作られる（`labels` に H1、H2、ASYMMETRY。`EXT1 = STOP` の場合はその旨）。
- `/data1/test/readyneuro/ext1/CHAIN_STATUS.json`: 段ごとの開始・終了の時刻、終了コード、log の場所、資源の見積もり、抽出の試行の記録。途中で止まった場合は `status: stopped`、`stopped_at_stage`、`reason`。
- log: `/data1/test/readyneuro/ext1/logs/ext1_chain_v1.log`（連鎖）、`ext1_select_v1.log`、`ext1_extract_part0.log`、`ext1_extract_part1.log`、`ext1_verify_v1.log`、`ext1_features_v1.log`、`ext1_analyze_v1.log`。失敗した抽出の試行の log は、`logs/chain_failed_attempts/` に移して残す（削除しない）。
- 結果: `artifacts/ext1_results/`（選択、照合の report、`ext1_results_v1.json`）。

## 途中で止まっていた場合

- `CHAIN_STATUS.json` の `stopped_at_stage` と `reason`、その段の log を見て原因を確かめる。
- 原因を取り除いた後、**同じ起動コマンドをもう一度**実行すると、済んだ段を飛ばして、止まった段から続ける。抽出の段から続ける場合、前の連鎖の失敗した part の log は `logs/chain_failed_attempts/` に移される。
- 連鎖は git の操作をしない。commit、tag、zip は、戻ってから行う。

---

# （参考）v2 の手順（連鎖が各段で実行する内容）

- 作成日: 2026-12-01
- code: `scripts/ext1_analysis_v2.py`（tag `ext1-analysis-code-freeze-v2`。amendment: `artifacts/ext1_analysis_code_amendment_v1.md`。v1 の run plan と note は変更せずに残す）。事前登録: `artifacts/ext1_prereg_plan_v1.md`（tag `ext1-prereg-freeze-v1`）。実装の解釈: `artifacts/ext1_prereg_interpretations_v1.md`。
- **抽出（3、4）は、次の 3 つがそろわないと起動を拒否します**: tag `ext1-prereg-freeze-v1`、tag `ext1-analysis-code-freeze-v2`、時刻の証明の検証の記録（`artifacts/ext1_prereg_external_record_v1.md`）。どれも 2026-12-02 にそろいました（v2 の tag）。
- 見積もりの根拠: Q5 の新しい被験者 96 人（選択 310 秒、抽出 1 checkpoint 464 秒 = 1 人 4.8 秒）、b31 の Q1 の特徴（105 人 305 秒）、pilot。ext1 の解析の対象は、選択の後の維持された study の含めた被験者で、最大 681 人（以下、約 650 人として見積もる）。
- 各段は 1 回だけ実行します。結果を見て設定を変えません。

## 0. 前処理の完了の確認（CC、log を読むだけ）

- `/data1/test/readyneuro/ext1/build/PREPROCESS_COMPLETE.json` があり、`/data1/test/readyneuro/ext1/logs/ext1_preprocess_v1.log` が `[ext1-preprocess] DONE` で終わる。
- `preprocess_status.csv`、`not_verified_subjects.csv` で、失敗した被験者と照合を通らなかった被験者を確かめる。

## 1. 選択（CC、CPU、約 40 分）

```
cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py select 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_select_v1.log
```
- 出力: `artifacts/ext1_results/selection/`（`final_runs.csv`、`final_clips_k18.csv`、`final_clips_k16.csv`、`excluded.csv`、`selection.json`）。
- 完了の確認: `selection.json` の `stop_rule`。**`EXT1 = STOP`（維持された study が 8 未満）なら、ここで終わり。解析に進まない。**
- 再開: 1 回だけ実行する設計（出力があれば拒否）。途中で止まった場合は、`selection/` を時刻つきの名前に移してから再実行し、経緯を記録する。

## 2. GPU の間の同等性の確認（本人が 2 基で実行、CC が比べる。各数分）

理由: b31 と pilot の抽出で使った GPU は、物理的な識別子（UUID、PCI bus）で確かめていない（`artifacts/ext1_run_plan_note_gpu_check_v1.md`）。そこで、並び順を固定した（`CUDA_DEVICE_ORDER=PCI_BUS_ID`）GPU 0 と GPU 1 の両方で、pilot の 5 人 × 2 checkpoint を抽出し、それぞれを pilot の結果と bit 単位で比べる。出力は物理的な GPU ごとの folder（`/data1/test/readyneuro/embeddings/ext1_gpu_check_v2/gpu0/`、`gpu1/`）に分かれるので、folder の名前を変える必要はない。2 つは順に実行しても、同時に実行してもよい。

2a（GPU 0）:
```
tmux new-session -d -s ext1_gpu_check_g0 "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py gpu-check --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_gpu_check_gpu0_v2.log"
```
2b（GPU 1）:
```
tmux new-session -d -s ext1_gpu_check_g1 "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py gpu-check --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_gpu_check_gpu1_v2.log"
```
- 完了: 各 log が `[ext1-gpu-check] DONE` で終わる。再開: 同じコマンドをもう一度（完了した checkpoint は飛ばす）。

2c（CC、CPU、各 1 分）: 比較と判定
```
cd /home/test/CortexMAE-ReadyNeuro && /data1/test/venvs/b31-probe/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py gpu-check-compare --gpu=0
cd /home/test/CortexMAE-ReadyNeuro && /data1/test/venvs/b31-probe/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py gpu-check-compare --gpu=1
cd /home/test/CortexMAE-ReadyNeuro && /data1/test/venvs/b31-probe/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py gpu-check-decide
```
- report: `artifacts/ext1_results/gpu_equivalence_gpu0.<時刻>.json`、`gpu_equivalence_gpu1.<時刻>.json`、`gpu_decision.<時刻>.json`（上書きしない）。各 report は、10 file（clip の npz の全配列）が pilot と bit 単位で一致するか（`all_bitwise`）と、使った GPU の index、名前、UUID、PCI bus、起動の時の値、抽出の後の UUID を記録する。
- **判定の規則**（`gpu-check-decide`。v1 の判定と note v1 の判定を置き換える）:

| GPU 0（bus の順序） | GPU 1（bus の順序） | 判定 |
|---|---|---|
| pilot と bit 単位で一致 | 一致 | **2 基を使う**（3a と 3b を同時に） |
| 一致 | 不一致 | **GPU 0 だけを使う**（3a と 3b の両方を `CUDA_VISIBLE_DEVICES=0` で順に） |
| 不一致 | 一致 | **GPU 1 だけを使う**（3a と 3b の両方を `CUDA_VISIBLE_DEVICES=1` で順に） |
| 不一致 | 不一致 | **抽出に進まない**（報告する） |

- 判定の結果と 2 つの report の名前を、抽出の前に記録する。
- 本人が 2026-12-02 に v1 の code のまま GPU 1 で実行した確認（出力 `/data1/test/readyneuro/embeddings/ext1_gpu0_check_v1/`）は、参考の記録として残し、判定には使わない。

## 3. 抽出（本人、GPU、**3 時間超**）

18 の model（13 checkpoint と random-init の 5 seed）を半分ずつ（part 0 は偶数番目、part 1 は奇数番目）。1 model あたり約 650 人 × 4.8 秒 ≈ **約 52 分**。

- 2 基を使う場合: 9 model ずつ並行して **約 8 時間**。
- 1 基だけの場合（2c の判定で一致した GPU）: 18 model で **約 16 時間**。両方の part を、その GPU の `CUDA_VISIBLE_DEVICES` で順に実行する。

3a（GPU 0、part 0）:
```
tmux new-session -d -s ext1_extract_p0 "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py extract --part=0 --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_extract_part0.log"
```
3b（GPU 1、part 1）:
```
tmux new-session -d -s ext1_extract_p1 "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py extract --part=1 --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_extract_part1.log"
```
- 出力: pretrained は `/data1/test/readyneuro/embeddings/ext1_v1/<checkpoint>/`、random-init は `/data1/test/readyneuro/embeddings/ext1_v1_random_init/seed<s>/readyneuro-747h/seed42/`。合計 約 10 GB。
- 使った GPU は、各出力の `ext1_run.json` と `wrapper_run.json`（または `random_init.json`）に、index、名前、UUID、PCI bus とともに記録されます。
- 進み具合: `tail -3 /data1/test/readyneuro/ext1/logs/ext1_extract_part0.log`（part1 も同様）。model ごとに start と end の行。
- 完了: 2 つの log がそれぞれ `[ext1-extract] part N DONE` で終わる。
- 再開: 同じコマンドをもう一度。完了した model は飛ばし、途中の出力は `.incomplete_<時刻>` に移してからやり直します。

## 4. 照合（CC、CPU、約 15 分）

```
cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py verify
```
- report: `artifacts/ext1_results/extraction_verification.<時刻>.json`（上書きしない。最新の名前は `extraction_verification.latest`）。判定は report の全文の `all_ok` と各 check で行う。
- 項目: file 数（npz と qc.json）、block と run key と patch の数と重みの sha256、NaN、決定性の 3 clip、重みの照合、random-init の state dict の hash が b31 と同じ、GPU の記録、log。全 file の sha256 の manifest。
- `all_ok` でなければ、5 以降に進まない（5、6 の code も拒否する）。

## 5. 特徴（CC、CPU、約 35 分）

```
cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py features 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_features_v1.log
```
- 出力: `/data1/test/readyneuro/baselines/ext1_v1/`（D2、Q1 の 2 つ、範囲の外の patch の数の記録）。

## 6. probe、H2、H3、記述、判定（CC、CPU、約 30〜60 分）

```
cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= /data1/test/venvs/b31-probe/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v2.py analyze 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_analyze_v1.log
```
- H1 の 21 の study の probe は、8 process で並列に回します（1 process 1 thread）。CPU 8 core、memory は 1 process あたり 1 GB 未満（650 × 1024 の行列）。
- H2（seed 41005）、H3（seed 41004）、U1（seed 41001）、U2 は、主 process で順に。
- 出力: `artifacts/ext1_results/ext1_results_v1.json`（1 回だけ書く）。`H1`、`H2`、`ASYMMETRY` のラベル。
- その後、CC が結果の md、commit、tag、監査用 zip を作る（次の指示書）。

## 全体の所要時間（前処理の後）

| 段 | 誰 | 時間 |
|---|---|---|
| 1 選択 | CC | 約 40 分 |
| 2 GPU の確認（2 基） | 本人 + CC | 各数分 |
| 3 抽出 | 本人 | **約 8 時間（2 基）／約 16 時間（1 基）。3 時間超** |
| 4 照合 | CC | 約 15 分 |
| 5 特徴 | CC | 約 35 分 |
| 6 解析 | CC | 約 30〜60 分 |
| 合計 | | **約 10〜18 時間（3 時間超）** |
