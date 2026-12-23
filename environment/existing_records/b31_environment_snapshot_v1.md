# 解析環境の記録（v1）

- 作成日: 2026-11-27
- 全体（package の完全な一覧を含む）は `b31_environment_snapshot_v1.json` にあります。
- 生成スクリプト: `scripts/b31_environment_snapshot.py`

## pilot の時点の記録との差分

比較の基準: `/data1/test/readyneuro/pilot/pilot_v1_rerun/provenance.json`

- python、torch、torch の CUDA build、cuDNN、driver、kernel、numpy、webdataset、safetensors、einops、huggingface_hub の **どれにも差分はありません**。
- pilot の後に新しく追加したもの: probe 用の環境 `/data1/test/venvs/b31-probe`（repo の `.venv` とは別。scikit-learn などを入れている）

## 現在の値

| 項目 | 値 |
|---|---|
| OS | Ubuntu 24.04.4 LTS、kernel 6.8.0-138-generic、x86_64 |
| GPU | NVIDIA RTX PRO 6000 Blackwell Max-Q × 2（各 97,887 MiB）、driver 610.57.04 |
| repo の環境（`.venv`） | Python 3.14.8、torch 2.11.0+cu128（CUDA 12.8、cuDNN 91900）、uv 0.13.0、98 packages |
| probe の環境 | Python 3.14.8、numpy 2.5.5、scikit-learn 1.9.1、scipy 1.18.1、13 packages |
| repo | branch `research/readyneuro-domain-audit`。HEAD は JSON を参照。upstream の基点は `main` = `822468e` |
| 外部 repo | ReadyNeuro `23ddb7754cbd902ff382baeac67f09e6c8b9d4e8`（manifest のみを利用。コードは実行していない） |
| checkpoint | `readyneuro-747h/seed42`（sha256 `ad56e8fb…`）と `readyneuro-22373h/seed42`（sha256 `a8d0e57e…`）。どちらも `medarc/CortexMAE-ReadyNeuro` の revision `42a31cfb…`、step 200000 |
| dataset | b31 shard: `https://openneuro.sophont.med/v1/openneuro-pretrain-shards-v6-b31/train/native/`（匿名 HTTPS。サイズ、multipart ETag、local sha256 で検証済み）<br>HF dataset `medarc/ReadyNeuro` の revision `3f56867e…`（pilot の shard のみ）<br>OpenNeuro の metadata（匿名 HTTPS。version の指定なし） |
