# ds007857 の取得計画 v2

- 作成日：2026-12-09（CC）。指示書 `CC_instruction_ext2_ds007857_chain_v1.md` の J6。
- script：`scripts/ext2_ds007857_fetch_v2.py`。**取得は本人が行う。**

## 0. v1 を使わないこと

- **v1 の命令（`ext2_ds007857_download_plan_v1.md` の命令、`scripts/ext2_ds007857_fetch_v1.py`）は実行しないこと。**
- v1 は T1w と rest だけを取る規則（ext1 の取得の一覧 v1）で、計画 v3 の 5 章（処理計画 v1 と同じ処理）と合わない（`artifacts/ext2_notes_20261209_v1.md` 1 章）。
- v1 の script は消さずに残す（tag `ext2-analysis-code-freeze-v1` の記録の一部）。

## 1. 取得の命令（指示書 6.1 と同一）

```
tmux new-session -d -s ext2_ds007857_fetch_v2 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_ds007857_fetch_v2.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_ds007857_fetch_v2.log"
```

- 進み具合：`tail -5 /data1/test/readyneuro/ext2/logs/ext2_ds007857_fetch_v2.log`
- 終わり：`cat /data1/test/readyneuro/ext2/ds007857/raw/FETCH_VERIFIED.json`（すべての file が合格したときだけ作られる）
- 合格しない file があった場合（`NOT ALL VERIFIED`）は、同じ命令をもう一度実行する。大きさの合う file は取り直さず、足りない file だけを取ってから、すべてを確かめ直す。
- guard の flag なしで実行すると、bucket の一覧（metadata だけ）を取り、規則に合う file の一覧と大きさを表示する。何も書かない。
  - 2026-12-09 の表示：`artifacts/ext2_ds007857_fetch_v2_plan_print_v1.txt`
  - 実行後、`/data1/test/readyneuro/ext2/ds007857` が作られていないことを確かめた。

## 2. 規則（ext1 の取得の一覧 v2 ＝ builder の規則）

- **被験者**：`anat/` に T1w があり、plain rest の BOLD が 1 つ以上ある `sub-*`。ext1 の cohort の基準から参加者の表の条件だけを除いたもので、v1 と同じ。
- **被験者ごとの file**（`ext1_acquisition_v1.cmd_cohort_v2` と同じ手順。builder の関数は ReadyNeuro の venv で呼ぶ）：
  1. raw BIDS の `*_bold.nii*` を key の順に並べる。`derivatives/` と `sourcedata/` は除く（`_is_bids_file`）。
  2. 50 frame 未満の run と、header を読めない run を除く。header は builder の `bold_frames`（8 KB の ranged read）で読む。
  3. 先頭から 20 個まで残す（`max_runs_per_subject`）。50 と 20 は builder の `dataset_configs/openneuro.yaml` の値。
  4. builder の T1w：raw BIDS の `*_T1w.nii*` を並べた最初の 1 つ。
  5. 残した BOLD に BIDS の継承で当てはまる `*_bold.json` をすべて取る。
- **dataset**：`participants.tsv`、`participants.json`、`dataset_description.json`。
  - `participants.tsv` は file として写すだけで、この script も chain も中身を開かない。
  - 開くのは、凍結した `analyze_ds007857` の入口（label を読む唯一の場所）だけ。
- 取得先：`/data1/test/readyneuro/ext2/ds007857/raw/openneuro.org/ds007857/`（ext1 と同じ mirror の配置）。
- 方法は ext1 と同じ（関数は `ext1_acquisition_v1` から変えずに import する）：
  - 匿名の S3 HTTPS、8 thread。
  - 失敗した file は最大 5 回まで取り直す。
  - すべての file の大きさと ETag を確かめる（`verify_file`）。単一 part の ETag は MD5 と比べ、multipart は標準の part の大きさで再現できるかを見る。

## 3. 量と時間（2026-12-09 の一覧、frame の条件を当てる前の上限）

| 項目 | 値 |
|---|---:|
| bucket の key | 12,657 |
| 被験者（一覧）/ 取得 | 302 / **299**（`anat/` に T1w がない 2、plain rest がない 1） |
| BOLD（run） | **1,192**（rest 299、motor 299、visual 299、auditory 295）。20 を超える被験者はいない |
| file の数 | **2,686**（T1w 299、BOLD 1,192、sidecar と dataset の file） |
| 大きさ | **61.74 GB**（BOLD 58.86 GB、T1w 2.88 GB） |
| ETag | すべて単一 part の MD5（2,686） |

- 50 frame 未満の run は、本番の実行で header を読んでから除く。数と大きさは上の値以下になる。
- v1（T1w と rest だけ）は約 24 GB だった。
- **時間の見込み：約 40〜50 分。**
  - 取得：61.7 GB ÷ 28 MB/s（ext1 の取得の実測）≈ 37 分
  - header の読み取り：1,192 件、16 thread で約 1〜3 分
  - MD5 の確認：61.7 GB で数分
- 空き：取得の前に `/data1` の空きが「取る量 ＋ 60 GB」以上あることを確かめる。2026-12-09 の空きは 946 GB。

## 4. 記録（repo の外）

- `/data1/test/readyneuro/ext2/ds007857/metadata_v2/`：`listing.json`、`snapshot.json`、`fetch_manifest_v2.csv`、`run_selection_v2.csv`（run ごとの frame、使えるか、選んだか）、`manifest_summary.json`
- `/data1/test/readyneuro/ext2/ds007857/raw/fetch_verification_v2.csv`（file ごとの大きさと ETag の結果）
- `/data1/test/readyneuro/ext2/ds007857/raw/FETCH_VERIFIED.json`
  - 中身：file の数、合格の数、bytes、被験者の数、manifest とその sha256、確認の時刻。
  - ds007857 の chain は、この file がないと起動しない。起動時に manifest の sha256 と、file ごとの存在と大きさを確かめる。

## 5. 取得の後

- ds007857 の chain（`artifacts/ext2_ds007857_chain_run_plan_v1.md`）は本人が起動する。
- 主解析の chain が完了（`CHAIN_COMPLETE.json`）するまで待ち、そこで build を始める。
