# Q5：holdout の拡張による独立な確認の準備（v1。実行しない）

- 作成日: 2026-11-30
- 根拠: `CC_instruction_b31_posthoc_set2_v1.md` の Q5。Q4 の結果が `SCALE-TREND FOLLOW-UP = ELIGIBLE`（探索的な両側 p = 2.0 × 10⁻⁵）だったため、規則に従って準備しました。
- **post hoc です。実行するかどうかは本人が決めます。** CC は download、抽出、probe のいずれも行っていません。
- 仕様は `b31_posthoc_set2_plan_v1.md` の Q5（tag `b31-posthoc-set2-freeze-v1`）のとおりで、ここでは変更していません。

## 1. 新しい被験者の一覧（`b31_posthoc_q5_new_subjects_v1.csv`）

- 作り方: model output は使わず、既存の metadata と ranking だけで決めました（`scripts/b31_posthoc_q5_prepare_v1.py list`）。
  - 適格の条件（設計書の F の 1・2・4・5）: b31 holdout、plain resting-state が listed、known training-person overlap がない（C2 で `known` のものを含めて除外）、ds005405 ではない。性別は問わない。
  - 出典: `b31_causal_sex_cohort_feasibility_v1.csv`（208 人の条件の判定）、`b31_primary_v1_subject_ranking.csv`（既存の ranking）、`b31_primary_v1_download_manifest.csv`（download 前の HEAD 確認の url、size、ETag）。
  - primary の 105 人に入っている人を除きました。
- **96 人、14 study、45,270,405,120 B（45.27 GB）**。1 shard は 102〜1,773 MB（中央値 234 MB）。現在ローカルにある shard は 0 件です。

| study | 人数 | study | 人数 |
|---|---|---|---|
| ds000201 | 4 | ds005237 | 3 |
| ds000221 | 3 | ds005270 | 1 |
| ds002785 | 3 | ds005613 | 1 |
| ds002843 | 1 | ds006148 | 5 |
| ds003592 | 1 | ds006303 | 1 |
| ds004169 | 24 | ds007286 | 13 |
| ds004856 | 13 | ds007522 | 23 |

- 新しい被験者がいない study（7 個）: ds000030、ds002790、ds003346、ds004718、ds004884、ds005713、ds008162。
- metadata 上の sex: F 50、M 28、unknown 18（使いません。記録のみ）。既知の flag（双子・兄弟姉妹など）がある人: 30（自動では除外しない）。
- 人数は study の間で大きく偏ります（ds004169 24、ds007522 23 に対し、1 人の study が 5 つ）。

## 2. raw の取得と照合（本人がターミナルで実行する）

### 2.1 取得

`artifacts/b31_posthoc_q5_fetch_commands_v1.sh` に、96 shard の取得コマンドを 1 行ずつ書きました（変数を使わず、path をすべて書いています。anonymous HTTPS、認証情報なし）。

```sh
tmux new-session -d -s b31_q5_fetch "bash /home/test/CortexMAE-ReadyNeuro/artifacts/b31_posthoc_q5_fetch_commands_v1.sh 2>&1 | tee -a /data1/test/readyneuro/logs/b31_q5_fetch_v1.log"
```

- 保存先: `/data1/test/readyneuro/raw/b31_q5_holdout_extension_v1/shards/`（凍結済みの `raw/b31_primary_v1/` とは別の tree）
- 完了の確認: log の最後に `Q5 FETCH FINISHED` と `96` が出ること。
- 再開: 同じコマンドをもう一度実行します（完了した shard は飛ばされます）。
- `/data1` の空き容量は約 2.1 TB で、45.27 GB に対して十分です。

### 2.2 照合（CPU、読み取りのみ）

```sh
cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/b31_posthoc_q5_prepare_v1.py verify 2>&1 | tee -a /data1/test/readyneuro/logs/b31_q5_verify_v1.log
```

- 確認内容: size が manifest の bytes と一致、ETag の照合（primary の取得と同じ関数）、sha256 の記録、`.part` が残っていないこと。
- 結果: `/data1/test/readyneuro/raw/b31_q5_holdout_extension_v1/q5_raw_verification_v1.csv`、画面に `Q5 RAW VERIFY: PASS` / `FAIL`。
- 照合のあと、raw を読み取り専用にする場合: `chmod a-w /data1/test/readyneuro/raw/b31_q5_holdout_extension_v1/shards/*.tar`

## 3. 抽出と probe の起動コマンドの案（まだ実行できない）

次の 2 つは、**まだ code がありません**。実行する場合は、別の指示で code を作り、凍結してから行う必要があります。

1. **run と clip の選択（CPU）**: 凍結済みの `scripts/b31_primary_v1_freeze.py` と同じ規則（run の規則 v2、session の自然な順序、K = 18 の等間隔の 16 frame block、K16 も同じ）を新しい 96 人に当てはめ、`b31_q5_final_runs_v1.csv` と clip の CSV を作る。frame 数が足りず K = 18 が取れない人が出る可能性がありますが、raw を取得するまで分かりません。
2. **抽出（GPU 1、本人が起動）**: 凍結済みの pilot の `main()` を、13 checkpoint の抽出と同じ wrapper の経路で呼び、入力の CSV を新しい 96 人のものに差し替え、出力先を専用の tree（例: `/data1/test/readyneuro/embeddings/b31_q5_holdout_extension_v1/<checkpoint>/`）にする。起動コマンドの形（案）:

```sh
tmux new-session -d -s b31_q5_extract "cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES=1 HF_HUB_OFFLINE=1 /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/b31_q5_extract_v1.py --all-13 --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/logs/b31_q5_extract_v1.log"
```

3. **probe と確認的な解析（CPU、8 thread 以下）**: 13 checkpoint のそれぞれで、105 人の中で frozen outer folds を交差検証として C を選び、105 人全員で学習し直し、新しい被験者だけを予測する。指標は、新しい被験者が 1 人以上いる study にわたる balanced accuracy と正解数。Q4 と同じ統計量と置換検定（100,000 回）を新しい被験者だけに当てはめる。起動コマンドの形（案）:

```sh
cd /home/test/CortexMAE-ReadyNeuro && env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 /data1/test/venvs/b31-probe/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/b31_q5_probe_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/logs/b31_q5_probe_v1.log
```

（`b31_q5_extract_v1.py` と `b31_q5_probe_v1.py` は名前の案で、まだ存在しません。）

## 4. 所要時間の見積もり

| 段階 | 見積もり | 区分 | 根拠 |
|---|---|---|---|
| raw の取得（45.27 GB） | 約 10〜40 分 | 1 時間以内 | primary の 62.70 GB が 4 並列で約 10 分。上のコマンドは 1 本ずつ取得するので、それより遅くなる可能性がある |
| 照合（sha256 と ETag、45 GB） | 約 5〜15 分 | 1 時間以内 | |
| run と clip の選択 | 約 10 分 | 1 時間以内 | primary の freeze と同程度 |
| 抽出（96 人 × 13 checkpoint） | 11-30 の速さなら約 1.8 時間（1 人約 5 秒 × 96 × 13）。pilot の速さなら約 12 時間 | **1 時間超**（pilot の速さなら **3 時間超**） | 1 人あたりの秒数の実測（再抽出の QC の記録） |
| probe と置換検定 | 約 10〜20 分 | 1 時間以内 | C の選択（5 fold × 10 C）を 13 回、予測、置換 100,000 回 |

## 5. 読み方と限界（仕様からの転記）

- 両側 p <= 0.05、かつ向きが「scale が大きいほど低い」→ `ordered difference across public checkpoints replicated in independent holdout subjects`。それ以外 → `not replicated`。
- 新しい被験者は study の間で人数が偏ります（上の表）。検出力は高くありません。
- seed の数の制約（scale-claim gate）は残るので、「pretraining scale による変化」とは書きません。
- Q4 で値が scale の間で変わったのは 105 人中 8 人だけでした。新しい被験者でも、変わる人が少なければ検定の情報は限られます（記述）。
