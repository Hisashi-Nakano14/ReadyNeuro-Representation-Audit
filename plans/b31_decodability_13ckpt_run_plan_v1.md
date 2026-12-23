# 13 checkpoint の decodability：実行計画（v1。まだ何も起動していない）

- 作成日: 2026-11-30
- 前提:
  - tag `b31-decodability-13ckpt-freeze-v1`（A1）と `b31-posthoc-baseline-freeze-v1`（D）は、本人が「freeze してよい」と伝えた後に打ちます。
  - real data に触れる解析用の script は、これらの tag がないと実行を拒否します。
  - job の起動は、すべて本人がターミナルから行います（CC は起動しません）。
- 見積もりの根拠は pilot の実測値です。
  - 抽出: 747h が 3,720 秒、22373h が 3,566 秒（`extraction_run.json`）。peak VRAM は 1.47 GiB、1 checkpoint あたりの出力は 96 MB
  - probe: 1 checkpoint あたり 2.5〜2.9 分（`b31_probe_run_log_v1.json`）
  - permutation: 531〜715 秒
  - download: 22373h が 17.8 秒 / 1.21 GB
- dry-run（GPU を使わない）は全項目 PASS でした（`artifacts/test_logs/b31_13ckpt_extraction_dry_run_v1.json`）。確認したのは、frozen な入力の sha256、raw tar 105 本の sha256 と read-only であること、pilot の重みと出力、出力先、引数の解釈です。download が必要なのは 11 個で、`/data1` の空きは 2,230 GB です。

## 方針

- 抽出には pilot の経路をそのまま使います。`scripts/b31_extract_embeddings.py` の `main()` を、**変更しないまま** `scripts/b31_extract_13ckpt.py` から呼びます（wrapper が何をするかは設計判断 45 を参照）。decode を共有する方式にはしません。
- **1 プロセスで 1 checkpoint（または 1 seed）**だけを処理します（pilot と同じく、model の状態を分けるため）。
- **再開**: `extraction_run.json` がある出力は飛ばします。途中で止まった出力は `<dir>.incomplete_<時刻>` に移してから、やり直します（削除はしません）。
- raw は既存のもの（read-only）を使います。raw の追加取得はありません。

## 本人がターミナルから実行する job

| # | job | 所要時間（GPU 1 基 / 2 基） | GPU メモリ / RAM | 保存容量 | 区分 |
|---|---|---|---|---|---|
| J1 | 11 checkpoint の重みの download（13.33 GB） | 約 3〜30 分（実測の速度なら約 3.3 分。ネットワーク次第） | — / 小 | 13.33 GB（HF cache） | 1 時間以内 |
| J2 | 11 checkpoint の embedding 抽出 | **約 11 時間 / 約 5.5〜6 時間** | 1.5 GiB / 8 GB 未満（推定） | 約 1.06 GB | **3 時間超** |
| J3 | random-init 5 seed の抽出（D3） | **約 5 時間 / 約 3 時間** | 1.5 GiB / 8 GB 未満（推定） | 約 0.48 GB | **3 時間超（2 基でも 1 時間超）** |
| J4 | 11 checkpoint の probe と permutation（`probe`、1 個あたり約 12〜15 分） | 約 2.2〜2.7 時間（CPU 8 thread。GPU は使わない） | — / 4 GB 未満 | 数 MB | **1 時間超** |
| J5 | D2 の 18 特徴（decode 105 人 × 18 clip）と probe | 約 1 時間（CPU 8 thread） | — / 8 GB 未満 | 数 MB | 1 時間前後（本人が実行） |

`/data1` の空き（2,230 GB）は、すべての job の合計（約 15 GB）に対して十分です。

### 起動コマンド（**今回は実行しない**。freeze の後に本人が実行する）

```sh
cd /home/test/CortexMAE-ReadyNeuro && mkdir -p /data1/test/readyneuro/logs
L=/data1/test/readyneuro/logs; E="OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8"

# J1: 重みの download と照合（何度実行してもよい。取得済みのものは照合だけ）
tmux new-session -d -s b31_dl "cd $PWD && .venv/bin/python scripts/b31_download_13ckpt_weights.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_download.log"

# J2（GPU 1 基）: 11 checkpoint を順に、1 checkpoint 1 プロセスで処理
CK="readyneuro-747h/seed43 readyneuro-1520h/seed42 readyneuro-1520h/seed43 readyneuro-2984h/seed42 readyneuro-2984h/seed43 readyneuro-5919h/seed42 readyneuro-5919h/seed43 readyneuro-11837h/seed42 readyneuro-11837h/seed43 readyneuro-22373h/seed43 readyneuro-22373h/seed44"
tmux new-session -d -s b31_ex1 "cd $PWD && for c in $CK; do env $E HF_HUB_OFFLINE=1 .venv/bin/python scripts/b31_extract_13ckpt.py --checkpoints \$c --gpu 1 --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_extract_gpu1.log; done"

# J2（GPU 2 基）: 上の代わりに 6 個と 5 個に分けて実行
A="readyneuro-747h/seed43 readyneuro-1520h/seed42 readyneuro-1520h/seed43 readyneuro-2984h/seed42 readyneuro-2984h/seed43 readyneuro-5919h/seed42"
B="readyneuro-5919h/seed43 readyneuro-11837h/seed42 readyneuro-11837h/seed43 readyneuro-22373h/seed43 readyneuro-22373h/seed44"
tmux new-session -d -s b31_ex_g0 "cd $PWD && for c in $A; do env $E HF_HUB_OFFLINE=1 .venv/bin/python scripts/b31_extract_13ckpt.py --checkpoints \$c --gpu 0 --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_extract_gpu0.log; done"
tmux new-session -d -s b31_ex_g1 "cd $PWD && for c in $B; do env $E HF_HUB_OFFLINE=1 .venv/bin/python scripts/b31_extract_13ckpt.py --checkpoints \$c --gpu 1 --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_extract_gpu1.log; done"

# J3: random-init（GPU 1 基なら 5 seed を順に。2 基なら 101 202 303 と 404 505 に分ける）
tmux new-session -d -s b31_ri "cd $PWD && for s in 101 202 303 404 505; do env $E HF_HUB_OFFLINE=1 .venv/bin/python scripts/b31_extract_13ckpt.py --random-init-seeds \$s --gpu 1 --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_randominit_extract.log; done"

# 照合と subject 単位の集約（GPU なし、数分。J2 と J3 の後に実行）
.venv/bin/python scripts/b31_verify_13ckpt_outputs.py 2>&1 | tee -a $L/b31_13ckpt_verify.log

# J4: probe と permutation（11 個を順に、各 1 回だけ）
tmux new-session -d -s b31_probe "cd $PWD && for c in $CK; do env $E /data1/test/venvs/b31-probe/bin/python scripts/b31_decodability_13ckpt.py probe --checkpoint \$c --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_probe.log; done"

# J5: D2（18 特徴と probe）
tmux new-session -d -s b31_d2 "cd $PWD && env $E .venv/bin/python scripts/b31_decodability_13ckpt.py baseline-d2 --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_baseline_d2.log"
```

- **進み具合の確認**: `tmux attach -t <session>`（Ctrl-b d で detach）、`tail -f $L/<log>`
- **完了の確認**:
  - 各 checkpoint の出力ディレクトリに `extraction_run.json` があること
  - `python scripts/b31_extract_13ckpt.py --dry-run` の「to extract」が空になること
  - `b31_verify_13ckpt_outputs.py` が全項目 ok を返すこと
- **出力先**:
  - embedding: `/data1/test/readyneuro/embeddings/b31_primary_v1/<checkpoint>/`、random-init は `.../random-init/seed<s>/readyneuro-747h/seed42/`
  - 解析結果: `artifacts/b31_13ckpt/`
  - manifest: `artifacts/b31_13ckpt_embedding_manifest_v1.csv`
- **失敗したとき**: 同じコマンドをもう一度実行します。完了したものは飛ばされ、途中のものは `.incomplete_*` に移してからやり直します。

## CC が実行できる job（freeze の後。1 時間以内で、GPU を使わない）

| job | コマンド | 所要時間 |
|---|---|---|
| 照合と集約（J2 と J3 の後） | `.venv/bin/python scripts/b31_verify_13ckpt_outputs.py` | 数分 |
| A1 の要約 | `/data1/test/venvs/b31-probe/bin/python scripts/b31_decodability_13ckpt.py summarize` | 数秒 |
| known-person-disjoint sensitivity（13 checkpoint） | `... b31_decodability_13ckpt.py kp-disjoint` | 約 3〜4 分 |
| D1 | `... b31_decodability_13ckpt.py baseline-d1` | 1 分未満 |
| D3 の probe（5 seed） | `... b31_decodability_13ckpt.py baseline-probe` | 約 1〜2 分 |
| D4 の判定 | `... b31_decodability_13ckpt.py baseline-judge` | 数秒 |

## 1 時間を超える job / 3 時間を超える job

- **3 時間超**: J2（GPU 1 基で約 11 時間、2 基で約 5.5〜6 時間）、J3（GPU 1 基で約 5 時間）
- **1 時間超**: J3（2 基で約 3 時間）、J4（約 2.2〜2.7 時間）
- **約 1 時間**: J5
