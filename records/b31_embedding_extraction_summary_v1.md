# b31 primary v1: embedding の抽出（first scientific pilot）

- 作成日: 2026-11-27
- 根拠: `b31_representation_probe_config_v1.yaml`（事前登録。git tag `b31-representation-probe-plan-v1`、config の sha256 `a2fdca40…`）
- **classifier の学習、accuracy / balanced accuracy / macro-F1、permutation、bootstrap はいずれも実行していません。** study label を計算に使った集計もしていません。study と subject の ID は、行の識別子として持たせているだけです。
- 前提: b31 は **subject-disjoint, study-overlapping holdout** として扱います。

## 判定: `EMBEDDING EXTRACTION FREEZE = YES`

technical QC は 16 件すべて PASS です（`b31_embedding_extraction_checks_v1.json`）。

## 1. Checkpoint の検証（事前登録 config と照合）

| 項目 | readyneuro-747h/seed42（既存の cache） | readyneuro-22373h/seed42（今回取得） |
|---|---|---|
| 取得元 | `medarc/CortexMAE-ReadyNeuro` の revision `42a31cfb…` | 同じ repo と revision から `hf_hub_download` で取得（17.8 秒） |
| `model.safetensors` の sha256 | `ad56e8fb…`。事前登録値と固定 tree の LFS oid の両方に一致 | `a8d0e57e…`。事前登録値と固定 tree の LFS oid の両方に一致 |
| `config.yaml` | sha256 `9cc3102a…`。git blob `52a681bc…` は固定 tree と一致 | sha256 `9cc3102a…`（747h と同一）。blob は固定 tree と一致 |
| metadata | `artifact=fmrifm-encoder`、tensor 196 個 | 同じ |
| step | 200000（事前登録値と一致） | 200000（事前登録値と一致） |
| 抽出後の再照合 | sha256 は不変 | sha256 は不変 |

`config.yaml` の sha256 は事前登録 config に入っていなかったため、固定 revision の HF tree に記録された git blob ID と照合しました。

## 2〜3. Cohort と inference

- **対象**: primary の 21 study / 105 subjects だけです。ds005405（sensitivity 専用）は処理していません。
- **run と clip**: 凍結済みの `final_runs.csv`、`final_clips.csv`（K=18）、`final_clips_k16.csv`（K=16）だけを source of truth にしました。frame 数と cortical patch 数も、凍結時の値と一致することを subject ごとに確認しています。
- **forward**: 各 subject について、K=18 の block と K=16 の block の**和集合**を、1 block ずつ forward しました（batch size 1）。
  - K=16 の 1,680 block のうち 692 個（91 subjects 分）は K=18 の block に含まれていません。そのため、事前登録 plan の「和集合を forward する」に従い、同じ実行の中で処理しました。K=16 のために encoder を別途もう一度動かしてはいません。
  - batch size が 1 なので、K=18 の出力は K=16 の block を一緒に処理しても影響を受けません。
- **設定**: `CUDA_VISIBLE_DEVICES=1`、`model.eval()`、`torch.inference_mode()`、fp16 autocast、compile なし、`torch.set_num_threads(8)`、`OMP_NUM_THREADS=8`
- 747h と 22373h は**別のコマンド・別のプロセス**で、747h、22373h の順に実行しました。

| | 747h | 22373h |
|---|---:|---:|
| 処理した subject 数 | 105 | 105 |
| K=18 の clip 数 | 1,890 | 1,890 |
| K=16 の clip 数 | 1,680 | 1,680 |
| forward の回数（和集合） | 2,582 | 2,582 |
| missing / failed | 0 / 0 | 0 / 0 |
| 実行時間 | 3,720 s（62 分） | 3,566 s（59 分） |
| peak VRAM（allocated） | 1.47 GiB | 1.47 GiB |

実行時間の大半は CPU 側の shard の decode です（subject あたりの中央値は 32 秒で、GPU の forward はごく短時間）。

## 4〜5. 保存した representation と QC

- **保存したもの**（subject ごと、`clips/<shard>.npz`）: `block_index`、`start_frame`、`end_frame`、`in_K18`、`in_K16`、`mean1024 [B,1024]`、`temporal4096 [B,4096]`、`meansd2048 [B,2048]`（ddof=0）。いずれも float32 で、pooling は float64 で累積しました（`scripts/b31_probe_lib.pool_clip`）。
- **clip ごとの QC**（`clips/<shard>.qc.json`）: 出力の shape `[4, N, 1024]`、dtype（float16 の autocast 出力）、NaN / Inf の数、mean / std / min / max、有効 patch 数 N、入力 clip の sha256、block と frame の範囲、checkpoint の sha256。
- **full token**: 事前登録した QA 用の 3 clip だけを保存しました。ds000030、ds000201、ds000221 の各 study で ranking 1 位の subject の、K=18 の clip_index 0 です（ranking は事前に決めた hash によるもので、embedding の値は見ていません）。保存先は `qa_tokens/` で、解析には使いません。
- **subject ごとの確認**: 全員が K=18 の 18 clip と K=16 の 16 clip を持ち、それぞれに 1024 / 4096 / 2048 次元の float32 vector があります。run key、patch 数、frame 範囲、checkpoint の sha256 も一致しました。
- **NaN / Inf**: 両 checkpoint とも、token と pooled vector のいずれにも 0 件です。

## 6. Determinism

QA 用の 3 clip を、それぞれ同じプロセスの最後に同じ入力でもう一度 forward し、最初の出力と比べました。

| checkpoint | ds000030__11104 の block 0 | ds000201__9094 の block 0 | ds000221__010284 の block 0 |
|---|---|---|---|
| 747h | ビット単位で一致（最大差 0.0） | 一致（0.0） | 一致（0.0） |
| 22373h | 一致（0.0） | 一致（0.0） | 一致（0.0） |

## 7. Blind technical QC（study label を使わない、checkpoint ごとの全体要約）

| | 747h | 22373h |
|---|---|---|
| clip vector `mean1024`（2,582 個）の mean / std / min / max | −0.0030 / 0.294 / −5.96 / 5.30 | −0.0064 / 0.279 / −6.55 / 4.43 |
| `temporal4096` の std | 0.330 | 0.323 |
| `meansd2048` の mean / std | 0.313 / 0.381 | 0.314 / 0.380 |
| token の値の範囲（全 clip） | −8.26〜8.47 | −9.63〜8.03 |
| ディスク使用量 | 96.0 MB | 96.0 MB |

study ごとの分布、PCA / t-SNE / UMAP、cluster のプロットは作成していません。

## 8. Subject 単位の集約

保存先は `<checkpoint>/subject_level/` です。行の順序は (study, subject) の辞書順で固定し、対応表を `subject_order.csv` に保存しました。

| ファイル | shape | 747h の sha256 | 22373h の sha256 |
|---|---|---|---|
| `mean1024_K18.npy`（primary） | 105 × 1024 | `1af8202b…` | `fadbe0d9…` |
| `temporal4096_K18.npy` | 105 × 4096 | `e4c29996…` | `7c5005d6…` |
| `meansd2048_K18.npy` | 105 × 2048 | `2b53cf31…` | `8153861d…` |
| `mean1024_K16.npy`（感度分析） | 105 × 1024 | `859bf6e6…` | `baa7fffa…` |

いずれも、保存済みの clip vector から、凍結済みの clip ID（K=18 は clip_index 0..17、K=16 は 0..15）の行を選んで算術平均したものです（`b31_probe_lib.aggregate_subject`）。

## 9. Integrity

- 全生成物 438 ファイルの sha256 を記録しました（`artifacts/b31_embedding_manifest_v1.csv`）。
- primary の raw tar 105 本について sha256 を再計算し、freeze 時の記録と一致しました。110 本はすべて read-only のままです。
- checkpoint の sha256 は抽出の前後で同じでした。
- git で管理している既存のスクリプトと成果物に変更はありません（変更のあるファイルは 0 件）。embedding は git に追加していません。
- embedding の全体のディスク使用量は 191,915,804 B（約 183 MiB）で、保存先は `/data1/test/readyneuro/embeddings/b31_primary_v1/{readyneuro-747h,readyneuro-22373h}/seed42/` です。

## 未解決事項

1. K=16 の block のうち 692 個は K=18 に含まれておらず、同じ実行の中で forward しました（事前登録どおり）。
2. determinism の確認は同じプロセス内での再実行です。プロセスをまたいだ再現性は確認していません。
3. RMSNorm が fp16 の入力で fused kernel を使えない、という UserWarning が出ます。Brainmarks の EvalWrapper を使う場合も同じ条件なので、この warning は避けられません。
4. 実行時間の大半は shard の decode です。今後、checkpoint を増やすなら、前処理済みの入力を cache すれば短縮できます（今回は実施していません）。
5. 新しく作ったスクリプトと成果物（下記）は、まだ git に commit していません。

## 成果物（新規）

- `artifacts/b31_embedding_extraction_summary_v1.md`（本書）
- `artifacts/b31_embedding_extraction_checks_v1.json`（16 チェック、checkpoint ごとの要約、実行環境）
- `artifacts/b31_embedding_manifest_v1.csv`（438 ファイルのパス、サイズ、sha256）
- `scripts/b31_extract_embeddings.py`（1 checkpoint を 1 プロセスで処理する抽出スクリプト。`--verify-only` で照合だけを実行）
- `scripts/b31_aggregate_embeddings.py`（blind QC、subject 単位の集約、manifest の作成）
- 各 checkpoint の `extraction_run.json`（照合結果、実行時間、VRAM、determinism、環境、git commit `09ab6bb`）
- 実行ログ: `/data1/test/readyneuro/extract_b31_primary_v1.log`
