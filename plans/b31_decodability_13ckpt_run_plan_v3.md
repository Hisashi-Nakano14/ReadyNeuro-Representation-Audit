# 13 checkpoint の decodability：実行計画（v3。CC は起動しない）

- 作成日: 2026-11-30
- v2 から変わった点（`CC_instruction_b31_d1_fix_v1.md` の F7）:
  1. 実行の順番を **J3 → J2** に変えました。random-init の経路は、まだ一度も実際の forward を通っていないので、先に走らせて問題を早く見つけるためです。解析の内容と結果には影響しません。
  2. 起動前の確認方法を、freeze の tag と HEAD の差分を見る方式に改めました。
  3. J3 の完了後に random-init の QC（`scripts/b31_randominit_qc_v1.py`）を実行します。**この QC が PASS しない限り、D3 の probe には進みません**（S3 の照合にも加えます）。
- v2 の run plan は変更せずに残しています。
- 見積もりの根拠は pilot の実測値です（抽出は 1 checkpoint あたり 3,566〜3,720 秒、probe は 2.5〜2.9 分、permutation は 531〜715 秒）。GPU は 1 だけを使います。

## 起動前の確認（`git describe --tags --exact-match HEAD` の代わり）

HEAD には tag が付いていないので、freeze の tag からの差分が、許可されたファイルだけであることを確認します。

```sh
cd /home/test/CortexMAE-ReadyNeuro
git tag --list 'b31-*freeze*' --format='%(refname:short) %(objectname:short) -> %(*objectname:short)'
ALLOWED="artifacts/test_logs/b31_baseline_d1_attempt_v1.log
scripts/b31_baseline_d1_v2.py
artifacts/b31_baseline_d1_v2.json
artifacts/b31_posthoc_baseline_freeze_amendment_v2.md
artifacts/b31_decodability_13ckpt_run_plan_v3.md
scripts/b31_randominit_qc_v1.py
research_tests/test_b31_d1_fix_and_randominit_qc.py
research_tests/test_b31_13ckpt_guards_v3.py
artifacts/test_logs/b31_d1_fix_tests_probe_env.log
artifacts/test_logs/b31_d1_fix_tests_torch_env.log
artifacts/CC_instruction_b31_d1_fix_v1.md"
git diff --name-only b31-decodability-13ckpt-freeze-v1 HEAD | grep -v -x -F -f <(printf '%s\n' "$ALLOWED") && echo "STOP: unexpected changes" || echo "OK: only allowed files differ from the freeze tag"
git status --porcelain --untracked-files=no      # 何も出ないこと
```

- 許可したファイルは、指示書が挙げた 5 種類（D1 の log、D1 の修正、amendment、run plan、QC の script）です。これに加えて、F2 の test とその log、F5 の D1 の結果、指示書の写しも、F1〜F8 の作業で新しく作ったファイルなので許可しています。
- J1〜J5 が使うファイル（`b31_extract_13ckpt_v2.py`、`b31_decodability_13ckpt_v2.py`、`b31_verify_13ckpt_outputs_v2.py`、`b31_download_13ckpt_weights.py`、`b31_run_posthoc_baselines.py`、`b31_baseline_lib.py`、`b31_probe_lib.py`、`b31_run_probe.py`、`b31_extract_embeddings.py`、config の v2）は、freeze の tag と同一です。

## job と順番

| 順番 | job | 所要時間 | 資源 | 区分 |
|---|---|---|---|---|
| 1 | J1：11 checkpoint の重みの download と照合（13.33 GB） | 約 3〜30 分 | ネットワーク | 1 時間以内 |
| 2 | **J3 → J2**：random-init 5 seed（約 5 時間）に続けて、11 checkpoint の embedding 抽出（約 11 時間） | **約 16 時間** | GPU 1、VRAM 1.5 GiB、CPU 8 thread | **3 時間超** |
| 2 と同時 | J5：D2 の特徴抽出と probe | 約 1 時間 | CPU 8 thread | 1 時間前後 |
| 3 | J4：J2 の照合と集約（pretrained のみ）に続けて、11 checkpoint の probe と permutation | **約 2.2〜2.7 時間** | CPU 8 thread | **1 時間超** |
| J3 の完了後（いつでも可） | random-init の QC（GPU なし。13 個の pretrained の重みを CPU で読む） | 約 5〜10 分 | CPU、RAM 約 3 GB | 1 時間以内 |

- J5 は J3 → J2 と同時に動かしてかまいません。
- J4 は J2 の完了後に起動します（J3 → J2 の順なので、全体の最後になります）。
- random-init の QC は、J3 が終われば実行できます。J2 の実行中でもかまいません。

## 起動コマンド（本人がターミナルで実行する）

```sh
cd /home/test/CortexMAE-ReadyNeuro
L=/data1/test/readyneuro/logs; RL=/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/logs; mkdir -p $L $RL
E="OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8"
CK="readyneuro-747h/seed43 readyneuro-1520h/seed42 readyneuro-1520h/seed43 readyneuro-2984h/seed42 readyneuro-2984h/seed43 readyneuro-5919h/seed42 readyneuro-5919h/seed43 readyneuro-11837h/seed42 readyneuro-11837h/seed43 readyneuro-22373h/seed43 readyneuro-22373h/seed44"

# J1: 重みの download と照合（何度実行してもよい）
tmux new-session -d -s b31_j1 "cd $PWD && .venv/bin/python scripts/b31_download_13ckpt_weights.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_download.log"

# J3 -> J2: GPU 1 のみ。random-init の 5 seed を順に処理し、続けて 11 checkpoint を処理（1 個 1 プロセス）
tmux new-session -d -s b31_j3j2 "cd $PWD && for s in 101 202 303 404 505; do env $E CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 .venv/bin/python scripts/b31_extract_13ckpt_v2.py --random-init-seeds \$s --i-am-the-user-starting-a-long-job 2>&1 | tee -a $RL/b31_randominit_extract.log; done; for c in $CK; do env $E CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 .venv/bin/python scripts/b31_extract_13ckpt_v2.py --checkpoints \$c --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_extract.log; done"

# J5: D2（CPU のみ。J3 -> J2 と同時に動かしてよい）
tmux new-session -d -s b31_j5 "cd $PWD && env $E .venv/bin/python scripts/b31_decodability_13ckpt_v2.py baseline-d2 --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_baseline_d2.log"

# random-init の QC（J3 の完了後。GPU なし）
CUDA_VISIBLE_DEVICES="" .venv/bin/python scripts/b31_randominit_qc_v1.py 2>&1 | tee -a $RL/b31_randominit_qc.log

# J4: J2 の完了後。pretrained の照合と集約に続けて、11 checkpoint の probe と permutation
tmux new-session -d -s b31_j4 "cd $PWD && .venv/bin/python scripts/b31_verify_13ckpt_outputs_v2.py --pretrained-only 2>&1 | tee -a $L/b31_13ckpt_verify.log && for c in $CK; do env $E /data1/test/venvs/b31-probe/bin/python scripts/b31_decodability_13ckpt_v2.py probe --checkpoint \$c --i-am-the-user-starting-a-long-job 2>&1 | tee -a $L/b31_13ckpt_probe.log; done"
```

## J3 を起動した直後に確認すること

- **最初の 5〜10 分**: `tail -f $RL/b31_randominit_extract.log` で、`[extract] readyneuro-747h/seed42 10/105 subjects` という行が出ることを確認します。表示される名前は architecture の config をとった元の checkpoint 名で、重みは読み込んでいません。あわせて、`/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed101/readyneuro-747h/seed42/clips/` に `.npz` が増えていくことを確認します。`/data1/test/readyneuro/embeddings/b31_primary_v1/` の下には、何も新しく作られないはずです。
- **最初の seed が終わった後（約 1 時間）**: `seed101/readyneuro-747h/seed42/random_init.json` が書かれ、`"weights_loaded": false` になっていることを確認します（`grep weights_loaded .../seed101/readyneuro-747h/seed42/random_init.json`）。
- **注意（F7 の 4 との違い）**: `random_init.json` は、凍結済みの wrapper（v2）が**各 seed の抽出が終わった時点で**書き出します。そのため「起動直後」には存在しません。これを早めるには、J3 が使う wrapper を変更する必要があるので、変更していません。起動直後に確認できるのは、上の log の行と出力先です。

## 完了の確認

- **J1**: log の最後に 11 行すべて `OK` と出ること。
- **J3**: 5 seed とも、`random_init/seed<s>/readyneuro-747h/seed42/` に `extraction_run.json` と `random_init.json`（`weights_loaded: false`）があること。そのうえで random-init の QC が `RANDOM-INIT QC: PASS` を返すこと。
- **J2**: 11 個の `embeddings/b31_primary_v1/<checkpoint>/extraction_run.json` があること。`.venv/bin/python scripts/b31_extract_13ckpt_v2.py --dry-run` の「to extract」が空になること。
- **J5**: `artifacts/b31_baseline_d2_v1.json` ができていること。
- **J4**: `artifacts/b31_13ckpt/<checkpoint>/result.json` が 11 個あること。
- どの log にも `Traceback`、`FAIL`、`refusing` が出ていないこと。

## 途中で止まった場合の再開

- **J1、J3 → J2、J5**: 同じコマンドをもう一度実行します。完了したものは飛ばされ、途中で止まった抽出の出力は `<dir>.incomplete_<時刻>` に移してからやり直されます。
- **J4**: `result.json` がある checkpoint は拒否されます。止まった checkpoint だけを指定して、もう一度実行します。
- **random-init の QC**: 何度実行してもかまいません（結果を上書きするだけで、解析ではありません）。

## S3（本人が「job が終わった」と伝えた後に CC が行うこと）

freeze の指示書の S3 のとおりです。照合には random-init の QC を加え、PASS しなければ D3 の probe には進みません。D1 の結果は、すでに `artifacts/b31_baseline_d1_v2.json` にあります。
