# 13 checkpoint の decodability：実行計画（v2、freeze 版。CC は起動しない）

- 作成日: 2026-11-30
- 確定事項: `b31_decodability_13ckpt_freeze_amendment_v1.md`。v1 の run plan は変更せずに残しています。
- freeze の tag（`b31-decodability-13ckpt-freeze-v1`、`b31-posthoc-baseline-freeze-v1`）を打った commit から実行します。real data に触れる解析用の script は、これらの tag がないと実行を拒否します。
- 見積もりの根拠は pilot の実測値です。
  - 抽出: 1 checkpoint あたり 3,566〜3,720 秒、peak VRAM 1.47 GiB、出力 96 MB
  - probe: 1 checkpoint あたり 2.5〜2.9 分
  - permutation: 1 checkpoint あたり 531〜715 秒
  - download: 1.21 GB あたり 17.8 秒
- **GPU 1 だけを使います**（pilot で検証済みの経路）。GPU 2 基で並べて実行するコマンドは削除しました（amendment #45）。

## job の一覧

| job | 内容 | 所要時間 | 資源 | 区分 |
|---|---|---|---|---|
| J1 | 11 checkpoint の重みの download と照合（13.33 GB） | 約 3〜30 分 | ネットワーク | 1 時間以内 |
| J2 → J3 | 11 checkpoint の embedding 抽出（約 11 時間）に続けて random-init 5 seed（約 5 時間） | **約 16 時間** | GPU 1、VRAM 1.5 GiB、RAM 8 GB 未満（推定）、CPU 8 thread | **3 時間超** |
| J5 | D2（simple statistics of the actual preprocessed encoder input, including deterministic padding）の特徴抽出と probe | 約 1 時間 | CPU 8 thread、GPU なし | 1 時間前後 |
| J4 | J2 の出力の照合と集約（pretrained のみ、数分）に続けて、11 checkpoint の probe と permutation | **約 2.2〜2.7 時間** | CPU 8 thread、GPU なし | **1 時間超** |

保存容量は、embedding が約 1.06 GB、random-init が約 0.48 GB、重みが 13.33 GB です。`/data1` の空き（2,230 GB）は十分あります。

## 起動する順番と、同時に動かしてよい組み合わせ

1. **J1** を最初に実行し、全件 OK になるまで待ちます。
2. **J2 → J3** を起動します（GPU 1 で、1 つの tmux session の中で順に実行）。
3. **J5** は J2 → J3 と同時に動かしてかまいません（CPU だけを使い、raw は read-only で読むだけ。CPU は 64 コアあり、どちらも 8 thread）。
4. **J4** は **J2 が終わってから**起動します（J3 の実行中に始めてかまいません。J4 の最初の照合は pretrained の 11 checkpoint だけを対象にします）。
5. すべてが終わったら、本人が「job が終わった」と CC に伝えます（指示書の S3）。

## 起動コマンド（本人がターミナルで実行する）

```sh
cd /home/test/CortexMAE-ReadyNeuro
git describe --tags --exact-match HEAD 2>/dev/null || git tag --points-at HEAD   # freeze の tag が HEAD を指しているか確認
L=/data1/test/readyneuro/logs; RL=/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/logs; mkdir -p $L $RL
E="OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8"
CK="readyneuro-747h/seed43 readyneuro-1520h/seed42 readyneuro-1520h/seed43 readyneuro-2984h/seed42 readyneuro-2984h/seed43 readyneuro-5919h/seed42 readyneuro-5919h/seed43 readyneuro-11837h/seed42 readyneuro-11837h/seed43 readyneuro-22373h/seed43 readyneuro-22373h/seed44"

# J1: 重みの download と照合（何度実行してもよい）
tmux new-session -d -s b31_j1 "cd $PWD && .venv/bin/python scripts/b31_download_13ckpt_weights.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_download.log"

# J2 -> J3: GPU 1 のみ。11 checkpoint を 1 個 1 プロセスで順に処理し、続けて random-init の 5 seed
tmux new-session -d -s b31_j2j3 "cd $PWD && for c in $CK; do env $E CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 .venv/bin/python scripts/b31_extract_13ckpt_v2.py --checkpoints \$c --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_extract.log; done; for s in 101 202 303 404 505; do env $E CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 .venv/bin/python scripts/b31_extract_13ckpt_v2.py --random-init-seeds \$s --i-am-the-user-starting-a-long-job 2>&1 | tee -a $RL/b31_randominit_extract.log; done"

# J5: D2（CPU のみ。J2 -> J3 と同時に動かしてよい）
tmux new-session -d -s b31_j5 "cd $PWD && env $E .venv/bin/python scripts/b31_decodability_13ckpt_v2.py baseline-d2 --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_baseline_d2.log"

# J4: J2 の完了後。pretrained の照合と集約（数分）に続けて、11 checkpoint の probe と permutation
tmux new-session -d -s b31_j4 "cd $PWD && .venv/bin/python scripts/b31_verify_13ckpt_outputs_v2.py --pretrained-only 2>&1 | tee -a $L/b31_13ckpt_verify.log && for c in $CK; do env $E /data1/test/venvs/b31-probe/bin/python scripts/b31_decodability_13ckpt_v2.py probe --checkpoint \$c --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_probe.log; done"
```

## 完了の確認

- **J1**: log の最後に、11 行すべて `OK` と出ること。`artifacts/test_logs/b31_13ckpt_weights_verification_v1.json` に、`"ok": false` の行がないこと。
- **J2**: 11 個の `/data1/test/readyneuro/embeddings/b31_primary_v1/<checkpoint>/extraction_run.json` があること。`.venv/bin/python scripts/b31_extract_13ckpt_v2.py --dry-run` の「to extract」が空になること。
- **J3**: `/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed<s>/readyneuro-747h/seed42/` に、`extraction_run.json` と `random_init.json`（`"weights_loaded": false`）が 5 seed 分あること。
- **J5**: `artifacts/b31_baseline_d2_v1.json` ができていること。
- **J4**: `artifacts/b31_13ckpt/<checkpoint>/result.json` が 11 個あること（各 checkpoint 1 回だけ）。
- どの log にも `Traceback`、`FAIL`、`refusing` が出ていないこと（`grep -E "Traceback|FAIL|refusing" $L/*.log $RL/*.log`）。

## 途中で止まった場合の再開

- **J1**: 同じコマンドをもう一度実行します（取得済みのものは照合だけ）。
- **J2 → J3**: 同じコマンドをもう一度実行します。`extraction_run.json` がある checkpoint や seed は飛ばされ、途中で止まった出力は `<dir>.incomplete_<時刻>` に移してからやり直されます（削除はされません）。
- **J5**: もう一度実行します。subject ごとの特徴ファイルがあれば飛ばされます。
- **J4**: すでに `result.json` がある checkpoint は拒否されます（各 1 回のため）。止まった checkpoint だけを `--checkpoint` で指定して、もう一度実行します。その際、途中までの出力ディレクトリ（`result.json` がないもの）は残っていてもかまいません。

## CC が S3 で行うこと（本人が「job が終わった」と伝えた後。いずれも 1 時間以内で、GPU を使わない）

照合（`b31_verify_13ckpt_outputs_v2.py`、random-init を含む全件）、集約、known-person-disjoint sensitivity、D3 の probe、D4 の判定（13 checkpoint）、13 checkpoint の要約、規則の当てはめ、結果の summary、commit、tag `b31-decodability-13ckpt-results-v1`、監査用 zip。

## test の状況（amendment 1.7）

- probe 環境で skip される 2 件（抽出 wrapper の test と random-init の hash の test）は、torch の `.venv` で PASS します。
- どちらの環境でも skip されたままの test はありません。
- ただし、**GPU を使う本番の経路（wrapper から pilot の `main()` を呼んで実際に forward する部分）は、GPU を使わない test では確認できません**。pilot の 2 checkpoint で検証済みの `main()` を変更せずに呼んでいる、という点が担保になっています。
