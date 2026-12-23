# ext1 run plan v4（無人の連鎖 v2、段ごとの memory の上限つき）

- 作成日: 2026-12-07（CC。指示書 `CC_instruction_ext1_select_oom_fix_v1.md`）
- run plan v3（`artifacts/ext1_run_plan_v3.md`、連鎖 v1）を置き換える。v3 の文書は残す。
- 理由: 2026-12-04、連鎖 v1 の選択が、読んだ shard の page cache で memory を埋め、`systemd-oomd` がデスクトップの session ごと止めた（`artifacts/ext1_incident_20261204_oom_v1.md`）。修正は `artifacts/ext1_analysis_code_amendment_v3.md`。
- code: `scripts/ext1_analysis_v3.py`（tag `ext1-analysis-code-freeze-v3`）、連鎖 `scripts/ext1_unattended_chain_v2.py`（tag `ext1-unattended-chain-v2`）。解析の内容は v2 と同じ（b31 で bit 単位に確認）。
- GPU の判定: 2 基とも pilot と bit 単位で一致（`artifacts/ext1_results/gpu_decision.20261202T083438.json`）→ 2 基を使う（変更なし）。
- ds008942（33 人）は前処理で全員が除外された（データの性質。`artifacts/ext1_ds008942_preprocess_failure_v1.md`、規則 (ii)）。何も変えずに進む。連鎖の起動を待たせる作業はない。

## 起動（本人、1 回だけ）

```
tmux new-session -d -s ext1_chain_v2 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_unattended_chain_v2.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_chain_v2_console.log"
```

- 起動の前に、何を実行するかだけを見る（job も GPU も使わない）:
  `/home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_unattended_chain_v2.py --dry-run`
  → 1 行目が `start conditions (with the guard flag): OK` であること。
- 起動の条件（そろわなければ拒否して何もしない）: `--i-am-the-user-starting-a-long-job`、tag `ext1-prereg-freeze-v1` と `ext1-analysis-code-freeze-v3`、時刻の証明の検証の記録、GPU の判定、memory の上限つきの user scope が作れること、`ext1-chain-*` の scope と前の連鎖・解析の process が動いていないこと、同時に動く段の上限の合計が 180 GiB 以下、ほかの連鎖 v2 が lock を持っていないこと。
- `tmux` は、ターミナルから起動するとターミナルの scope の中で動く。各段の process はそれぞれ別の scope で動くので、段が上限を超えても、kill されるのはその段だけで、ターミナルとデスクトップは巻き込まない。
- `Linger`（2026-12-07 は `yes`）は起動のたびに状態のファイルに記録される。`no` なら、log に「デスクトップの session が終わると連鎖も止まる」と出る。

## 連鎖 v2 が最初にすること

1. 古い状態の扱い: `CHAIN_STATUS.json` が 12 月 4 日の `status: running` のまま。連鎖 v2 は、元のファイルの写しを `/data1/test/readyneuro/ext1/chain/CHAIN_STATUS.before_v2_recovery.<時刻>.json` に残し、結果のない段（選択）を `interrupted_attempts` に記録して、**選択を最初からやり直す**。書きかけの出力（選択の folder など）があれば時刻つきの名前に移す（2026-12-07 の時点ではない）。前処理の待機と記録の段は済んでいるので飛ばす。
2. ext1 の shard（648 個）の page cache を解放し（ファイルは変わらない）、前後の memory を記録する。

## 段（前の段が成功した場合だけ次へ）

| 段 | 内容 | memory の上限（scope、swap なし） | 上限の根拠（見積もり × 約 2） | 所要時間の見積もり |
|---|---|---|---|---|
| 0 | 前処理の待機・記録 | — | — | 済み（飛ばす） |
| 1 | 選択（v3 `select`） | 12 GiB | 実測 RSS 3.5 GiB、scope 4.6 GiB（＋読んでいる shard ≤ 1.6 GB）→ ≤ 6.2 GiB | **約 55 分**（391 GB を毎秒約 124 MB） |
| 2 | 抽出（v3 `extract --part=0` を GPU 0、`--part=1` を GPU 1、同時） | part ごとに 48 GiB（同時に 96 GiB） | host RSS の見積もり 8〜10 GiB（実測なし）＋ page cache（重み 1.2 GB × 9、出力 約 5 GB）→ ≤ 25 GiB | **約 8〜9 時間（3 時間超）** |
| 3 | 照合（v3 `verify`） | 24 GiB | RSS < 1 GiB ＋ 出力 約 10 GB の cache → ≤ 11 GiB | 約 15 分 |
| 4 | 特徴（v3 `features`） | 12 GiB | 実測 RSS 2.7〜3.6 GiB（ext1 の 20 人）、4.4 GiB（b31） → ≤ 6 GiB | 約 45 分 |
| 5 | 解析と判定（v3 `analyze`） | 8 GiB | 合成データで scope 0.9 GiB → ≤ 4 GiB | 30 分以下 |

- 全体: 起動から **約 10〜11.5 時間**。
- 進む条件は v1 と同じ: 選択 → `selection.json` があり `EXT1 = PROCEED`（`EXT1 = STOP` なら記録して終了）、抽出 → 両 part が rc 0 で `DONE`（失敗した part は 1 回だけ自動でやり直す。完了した model は飛ばされる）、照合 → report の `all_ok`、特徴 → `features_qc.json`、解析 → `ext1_results_v1.json`。
- **上限を超えた場合**: その段の process だけが kernel に kill され（journal に `oom-kill`）、連鎖は `status: stopped`、`stopped_at_stage`、`reason`（「… exceeded its memory limit of N GiB」）を記録して終わる。抽出の part は、上限を超えた場合はやり直さない（もう一方の part は、その model 群を終えるまで動いてから止まる）。
- 実行される command の全文（scope の部分を含む）は `--dry-run` で表示される。各段の scope の名前は `ext1-chain-<段>-<時刻>-<番号>`。

## 進み具合と完了の確認

- 完了: `/data1/test/readyneuro/ext1/CHAIN_COMPLETE.json` ができる（`labels` に H1、H2、ASYMMETRY。`EXT1 = STOP` ならその旨）。
- 状態: `/data1/test/readyneuro/ext1/CHAIN_STATUS.json`（段ごとの開始・終了、終了コード、scope の名前、上限、`killed_at_memory_limit`、`linger_at_start`、`interrupted_attempts`）。
- log: `/data1/test/readyneuro/ext1/logs/ext1_chain_v2.log`（連鎖）、`ext1_select_v2.log`（25 人ごとに進み具合と最大の RSS）、`ext1_extract_part0.log`、`ext1_extract_part1.log`（model ごとの start / end と、解放した shard の数と最大の RSS）、`ext1_verify_v2.log`、`ext1_features_v2.log`、`ext1_analyze_v2.log`。
- 動いている段の memory: `systemctl --user status 'ext1-chain-*'`（`Memory:` の行。cache を含む）。

## 途中で止まった場合

- `CHAIN_STATUS.json` の `stopped_at_stage` と `reason`、その段の log、`journalctl --user -u <scope の名前>.scope` を見る。
- 原因を取り除いてから、**同じ起動コマンドをもう一度**実行すると、済んだ段を飛ばして続ける。上限を超えた段は、`--limit=<段>=<GiB>` を付けて上限を上げて再開できる（例 `--limit=extract=64`。同時に動く段の合計 180 GiB 以下）。上げた値は状態のファイルに記録される。
- 連鎖は git の操作をせず、何も削除しない（失敗した試行の log と書きかけの出力は、時刻つきの名前に移す）。commit、tag、zip は、結果を受け取った後に CC が行う。
