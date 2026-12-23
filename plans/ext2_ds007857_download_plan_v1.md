# EXT2 ds007857 の取得の計画 v1

- 指示書：`artifacts/CC_instruction_ext2_analysis_code_and_chain_v1.md` の H8。
- 計画 v3 の 5 章（ds007857）の処理のための、生データの取得だけを定める。処理（build）と解析の chain は次の指示書で作る。
- **取得は本人が行う。** CC は取得しない。CC は `participants.tsv` を開かない。

## 1. 方法

ext1 と同じ方法（`scripts/ext1_acquisition_v1.py` の関数を、変えずに import して使う）。

- S3 の HTTPS、認証なし（`https://s3.amazonaws.com/openneuro.org`）。
- 一覧：`s3_list`（ListObjectsV2）で `ds007857/` の最上位と、各 `sub-*/` の下を取る。
- 取得：`_download`、8 thread。失敗した file は、30 秒おいて次の回に取り直す（最大 5 回）。途中の file（`.part`）は最初から取り直す。
- 確認：`verify_file`。大きさが一致し、かつ ETag（単一の MD5、または標準の part の大きさで再現できる multipart）が一致するものだけを OK とする。sha256 も記録する。
- snapshot：OpenNeuro の GraphQL で `latestSnapshot`（tag、created、hexsha）を記録する（失敗しても止めない。記録に残す）。

## 2. 取る file

ext1 の規則（`cmd_cohort`）と同じ。ただし、参加者の表による絞り込みはしない（表の中身を読まないため）。

- dataset の file：`participants.tsv`、`participants.json`、`dataset_description.json`。
  - `participants.tsv` は file として写すだけ。script はその中身を読まない。
- 被験者ごと（`anat/` に T1w があり、plain-rest の BOLD が 1 つ以上ある被験者）：
  - 最初の T1w（key の昇順）。
  - plain-rest の BOLD のすべて（判定は `ext1_unseen_feasibility_v1.is_rest_plain(task_label(key))`）。
  - その BOLD に当たる `bold.json`（BIDS の継承。名前の解析は `ext1_analysis_v4._parse_bids_name`、ReadyNeuro の逐語の写し）。
- 同じ key は 1 度だけ取る。
- 合成の一覧で規則を確かめた（T1w と rest の被験者だけを取る。継承の sidecar を拾う。T1w のない被験者と rest のない被験者は取らない）。

## 3. 置き場所

- 生データ：`/data1/test/readyneuro/ext2/ds007857/raw/openneuro.org/ds007857/`（ext1 の mirror と同じ形）。
- 記録（repo の外）：
  - `/data1/test/readyneuro/ext2/ds007857/metadata/listing.json`
  - `/data1/test/readyneuro/ext2/ds007857/metadata/snapshot.json`
  - `/data1/test/readyneuro/ext2/ds007857/metadata/fetch_manifest_v1.csv`
  - `/data1/test/readyneuro/ext2/ds007857/metadata/manifest_summary.json`
  - `/data1/test/readyneuro/ext2/ds007857/fetch_verification_v1.csv`
  - `/data1/test/readyneuro/ext2/ds007857/FETCH_COMPLETE.json`
- 空きの確認：/data1 の空きが 60 GB 未満なら始めない。

## 4. 命令（本人が実行する）

```
mkdir -p /data1/test/readyneuro/ext2/logs
/home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_ds007857_fetch_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_ds007857_fetch_v1.log
```

- flag なしで起動すると、計画を表示して終わる（network に触れず、何も書かない）。
- `FETCH_COMPLETE.json` があれば、取り直さずに終わる。
- 確認だけをやり直す場合（network なし）：`.../ext2_ds007857_fetch_v1.py verify`。
- build の最中に実行してよい（network と disk の書き込みだけで、CPU はほとんど使わない）。chain の抽出（GPU）とも重ならない。

## 5. 時間の見積もり

- 大きさ：約 24 GB（T1w と rest。feasibility の一覧で 23.7 GB、2026-12-08 の再抽出の値。snapshot 全体は 91.0 GB）。被験者は T1w のある 300 人。
- 速度：ext1 の取得は 233.3 GB を約 2 時間 20 分（約 28 MB/s、8 thread）。
- 見積もり：取得 約 15 分、確認（MD5 と sha256）約 2 分。一覧の取得を含めて **約 20〜30 分**。

## 6. 完了の確認

- `FETCH_COMPLETE.json` の `ok` が `files` と同じであること。
- `fetch_verification_v1.csv` の全行で `ok` が True であること。
- `manifest_summary.json` に、一覧の被験者数、取った被験者数、除いた理由ごとの人数（T1w なし、rest なし）、file 数、byte 数、snapshot がある。
- 次の指示書で、この記録を repo の artifact に写し、build と解析の chain を作る。

## 7. 実行しないこと

- CC は取得しない。`--i-am-the-user-starting-a-long-job` を使わない。
- CC は `participants.tsv` を開かない。性別による絞り込みは取得の段で行わない。
