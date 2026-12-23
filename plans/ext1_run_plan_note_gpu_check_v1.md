# ext1 run plan からの逸脱の note：GPU の間の同等性の確認を 2 基で行う v1

- 作成日: 2026-12-02
- 対象: `artifacts/ext1_run_plan_v1.md`（tag `ext1-analysis-code-freeze-v1`）の「2. GPU の間の同等性の確認」
- 本人の判断（2026-12-02）による。**code は変えていない**（`scripts/ext1_analysis_v1.py` は tag `ext1-analysis-code-freeze-v1` の版のまま）。事前登録（`ext1-prereg-freeze-v1`）の解析の内容には関係しない。
- 新しい tag: `ext1-run-plan-note-gpu-check-v1`。既存の tag は動かしていない。

## 1. 理由

- b31 と pilot の抽出は、`CUDA_VISIBLE_DEVICES=1` で、CUDA の既定の並び順のもとで実行した。記録には GPU の名前しかなく（`physical_gpu_index: 1` は並び順を固定しない設定のもとでの値）、**どの物理的な GPU を使ったかを、UUID や PCI bus のような物理的な識別子では確かめていない**。この計算機の 2 基は同じ型（NVIDIA RTX PRO 6000 Blackwell Max-Q Workstation Edition）である。
- run plan の元の手順（GPU 0 だけで確認し、一致すれば 2 基を使う）では、pilot の GPU が物理的にどちらだったかが分からないため、GPU 0 での確認だけでは、もう 1 基を確かめたことにならない可能性がある。
- そこで、並び順を固定した（`CUDA_DEVICE_ORDER=PCI_BUS_ID`）GPU 0 と GPU 1 の両方で確認を実行し、それぞれを pilot の結果と比べる。

## 2. 手順（code は変えない）

code の性質: 確認の出力先 `/data1/test/readyneuro/embeddings/ext1_gpu0_check_v1/` は GPU によらず同じで、完了した出力があると次の起動は飛ばされる。比較（`gpu-check-compare`）はいつもその folder を読み、report を時刻つきの名前で保存し、使った GPU の index、名前、UUID、PCI bus を記録する。そのため、2 回の確認の間に出力の folder の名前を変える。

1. GPU 0 で確認する（本人）:
```
tmux new-session -d -s ext1_gpu_check_g0 "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py gpu-check --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_gpu_check_gpu0_v1.log"
```
2. log が `[ext1-gpu-check] DONE` で終わった後に比べる（CPU）:
```
cd /home/test/CortexMAE-ReadyNeuro && /data1/test/venvs/b31-probe/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py gpu-check-compare
```
3. GPU 0 の出力の folder の名前を変える（削除しない）:
```
mv /data1/test/readyneuro/embeddings/ext1_gpu0_check_v1 /data1/test/readyneuro/embeddings/ext1_gpu0_check_v1__pci_gpu0
```
4. GPU 1 で確認する（本人）:
```
tmux new-session -d -s ext1_gpu_check_g1 "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v1.py gpu-check --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_gpu_check_gpu1_v1.log"
```
5. DONE の後に、2 と同じコマンドでもう一度比べる。

- folder の名前の「gpu0」は名前にすぎない。実際に使った GPU は、各出力の `ext1_run.json` と、各 report の `<checkpoint>_gpu`（index、名前、UUID、PCI bus）で確かめる。2 つの report のうち、それぞれがどの物理的な GPU の確認かを、この記録で対応づける。
- 確認の対象は pilot の 5 人 × 2 checkpoint（`readyneuro-747h/seed42`、`readyneuro-22373h/seed42`）。比べるのは clip の npz の全配列（10 file）で、bit 単位。

## 3. 判定の規則（run plan の 2 の判定を、これに置き換える）

各 report の `all_bitwise`（10 file すべてが pilot と bit 単位で一致）で判定する。各 report の `decision` の行は 1 回の確認だけから書かれるので、判定には使わない。

| GPU 0（bus の順序）の report | GPU 1（bus の順序）の report | 判定 |
|---|---|---|
| 一致 | 一致 | **2 基を使う**（run plan の 3a と 3b を同時に） |
| 一致 | 不一致 | **GPU 0 だけを使う**（3a と 3b の両方を `CUDA_VISIBLE_DEVICES=0` で順に） |
| 不一致 | 一致 | **GPU 1 だけを使う**（3a と 3b の両方を `CUDA_VISIBLE_DEVICES=1` で順に） |
| 不一致 | 不一致 | **抽出に進まず、報告する** |

- 抽出の起動のコマンドは、run plan の 3a、3b のとおり（`CUDA_DEVICE_ORDER=PCI_BUS_ID` を含む）。1 基だけを使う場合は、両方の part をその GPU で順に実行する（完了した model は飛ばされる）。所要時間は 1 基で約 16 時間。
- 判定の結果と、2 つの report の名前は、抽出の前に記録する。
