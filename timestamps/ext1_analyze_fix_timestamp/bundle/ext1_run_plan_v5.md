# ext1 run plan v5（連鎖 v3：解析の段だけをやり直す）

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext1_analyze_fix_v1.md`）
- run plan v4（`artifacts/ext1_run_plan_v4.md`、連鎖 v2）を置き換える。v4 の文書は残す。
- 理由: 2026-12-07、連鎖 v2 は選択、抽出、照合、特徴の計算まで正常に終えた（648人、9 study、照合 114/114）が、解析の段が 20:10:20 に `ModuleNotFoundError: No module named 'nibabel'` で止まった。修正は `artifacts/ext1_analysis_code_amendment_v4.md`。
- code: `scripts/ext1_analysis_v4.py`（tag `ext1-analysis-code-freeze-v4`。v3 から変えたのは、解析の段の BIDS のファイル名の解析の関数の import だけで、解析の内容は同じ）、連鎖 `scripts/ext1_unattended_chain_v3.py`（tag `ext1-unattended-chain-v3`）。
- 本人の判断（2026-12-08）: (1) 修正は A（code だけ。解析の環境 `b31-probe` には何も入れない）。(2) 12月7日の解析は「結果のない失敗した試行」として記録し、事前登録 G の「各1回」の1回には数えない。やり直しの1回を解析の実行とする。(3) やり直しの前に、解析の段の全体を合成の特徴で通しで予行する（済み。amendment v4 の 6）。

## 起動（本人、1 回だけ）

```
tmux new-session -d -s ext1_chain_v3 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_unattended_chain_v3.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_chain_v3_console.log"
```

- 起動の前に、何を実行するかだけを見る（job は動かない）:
  `/home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_unattended_chain_v3.py --dry-run`
  → 1 行目が `start conditions (with the guard flag): OK`、選択・抽出・照合・特徴が `[skip: ok in status]`、解析だけが `[RUNS]` であること。
- 起動の条件（v2 と同じものに、次を加えて変えたもの。そろわなければ拒否して何もしない）: tag は `ext1-analysis-code-freeze-v4`（v3 の代わり）、`CHAIN_STATUS.json` で選択・抽出・照合・特徴が `ok`、解析の段に結果がない（`ext1_results_v1.json` がない）、連鎖 v2 と v3 のどちらの lock も持たれていない。

## 連鎖 v3 がすること

1. 連鎖 v2 の解析の失敗した試行を移す: `CHAIN_STATUS.json` の解析の記録（開始 20:07:45、終了 20:10:20、rc 1）と停止の記録（`stopped_at_stage`、`reason`）を `failed_attempts` に移し、「結果のない失敗した試行」の注記を付ける。元の状態のファイルの写しを `/data1/test/readyneuro/ext1/chain/CHAIN_STATUS.before_v3.<時刻>.json` に残す。log `ext1_analyze_v2.log` はそのまま残る。
2. 状態のファイルに `code_versions` を記録する: 選択・抽出・照合・特徴は「連鎖 v2、code v3（tag `ext1-analysis-code-freeze-v3`）、2026-12-07。出力をそのまま使う」、解析は「連鎖 v3、code v4」。
3. shard の page cache を解放する（v2 と同じ）。
4. 選択・抽出・照合・特徴は飛ばす（実行しない）。
5. **解析だけ**を実行する: v4 `analyze`（b31-probe の環境）、自分の scope の中で、memory の上限 **8 GiB**、swap なし。

| 段 | 内容 | memory の上限 | 根拠 | 所要時間の見積もり |
|---|---|---|---|---|
| 1〜4 | 選択、抽出、照合、特徴 | — | 2026-12-07 に済み（飛ばす） | — |
| 5 | 解析と判定（v4 `analyze`） | 8 GiB | 合成の特徴での予行（同じ経路、同じ上限）: amendment v4 の 6 | **約 3 分**（予行 151 秒。余裕を見て 10 分以内。memory は予行で最大 0.91 GiB） |

- 進む条件は v2 と同じ（`ext1_results_v1.json` が書かれ、rc 0）。
- 上限を超えた場合は、解析の process だけが kill され、連鎖は `status: stopped` と理由を記録して終わる。

## 進み具合と完了の確認

- 完了: `/data1/test/readyneuro/ext1/CHAIN_COMPLETE.json` ができる（`labels` に H1、H2、ASYMMETRY）。
- 状態: `/data1/test/readyneuro/ext1/CHAIN_STATUS.json`（`chain_version: v3`、`code_versions`、`failed_attempts`、段の記録）。
- log: `/data1/test/readyneuro/ext1/logs/ext1_chain_v3.log`（連鎖）、`ext1_analyze_v3.log`（解析）、`ext1_chain_v3_console.log`（画面の出力）。
- 動いている段の memory: `systemctl --user status 'ext1-chain-analyze-*'`。

## 途中で止まった場合

- `CHAIN_STATUS.json` の `stopped_at_stage` と `reason`、`ext1_analyze_v3.log`、`journalctl --user -u <scope の名前>.scope` を見る。
- 原因を取り除いてから、**同じ起動コマンドをもう一度**実行する。上限を超えた場合は `--limit=analyze=<GiB>` を付ける（例 `--limit=analyze=16`）。失敗した試行は `failed_attempts` に加わる。
- 連鎖は git の操作をせず、何も削除しない。commit、tag、zip は、結果を受け取った後に CC が行う（指示書 G）。
