# post-hoc baseline の freeze：D1 の修正の記録（amendment v2）

- 作成日: 2026-11-30
- 根拠: `CC_instruction_b31_d1_fix_v1.md`
- freeze の commit は `8f1eb6a` です（tag `b31-posthoc-baseline-freeze-v1` と `b31-decodability-13ckpt-freeze-v1`。どちらも動かしていません）。この修正には、新しい tag `b31-posthoc-baseline-freeze-v2` を打ちます。

## 経緯

- freeze の tag の後、指示どおり D1（metadata による acquisition の signature の集計。classifier は使わない）を 1 回実行したところ、JSON への書き出しで **TypeError** になりました（`artifacts/test_logs/b31_baseline_d1_attempt_v1.log`、commit `15e4168`）。
- **出力ファイルは作られておらず、D1 の結果は誰も見ていません。** `json.dumps` が書き込みの前に失敗したため、ファイルはできていません。

## 原因

凍結済みの `scripts/b31_baseline_lib.py` の `acquisition_signatures`（32 行目）が、`missing_pattern` を `dict(Counter(tuple(...)))` として返しており、key が bool の tuple になっていました。JSON の key には tuple を使えません。

## 修正の内容

- **凍結済みのファイルは書き換えていません**（`b31_baseline_lib.py` と `b31_run_posthoc_baselines.py`）。
- D1 だけが使う新しいファイル **`scripts/b31_baseline_d1_v2.py`** を作りました。
  - metadata の集め方は、凍結済みの runner の `cmd_d1` と一行ずつ同じです。
  - signature の計算は、凍結済みの `acquisition_signatures` をそのまま呼びます。
  - 変えたのは `missing_pattern` の key を文字列（例: `RepetitionTime=present|Manufacturer=present|ManufacturersModelName=missing|MagneticFieldStrength=present`）に変換する部分だけで、集計の内容は変わりません。
  - 出力先は `artifacts/b31_baseline_d1_v2.json` です。tag `b31-posthoc-baseline-freeze-v2` がなければ実行を拒否し、出力がすでにある場合も拒否します（1 回だけ実行するため）。
- 凍結済みの `b31_decodability_13ckpt_v2.py baseline-d1` は、壊れた runner を呼ぶので、**使いません**（D1 には `b31_baseline_d1_v2.py` を使います）。

## test が見落とした理由

`research_tests/test_b31_causal_design.py::test_acquisition_signatures_keep_missing` は、戻り値の中身を確認していましたが、JSON に書き出していませんでした。今回追加した `research_tests/test_b31_d1_fix_and_randominit_qc.py` では、次の 3 点を確認しています。

- 凍結済みの関数の出力が JSON にできないこと（不具合の再現）
- 修正後の出力が JSON に書き出せて、読み戻すと一致すること
- 実際の metadata の集計が JSON にできること（ファイルは書かない）

## 影響の範囲

- 影響するのは **D1 だけ**です。
- D2、D3、D4 と J1〜J5 が使うファイルは、freeze の tag と同一です。test `test_job_files_identical_to_freeze_tag` で、次の 13 ファイルについて git の差分が 0 であることを確認しています。
  - `b31_baseline_lib.py`、`b31_probe_lib.py`、`b31_run_probe.py`、`b31_run_posthoc_baselines.py`、`b31_decodability_13ckpt_v2.py`、`b31_extract_13ckpt_v2.py`、`b31_verify_13ckpt_outputs_v2.py`、`b31_download_13ckpt_weights.py`、`b31_extract_embeddings.py`、`b31_task_control_audit.py`、`b31_primary_v1_freeze.py`、config の v2（2 つ）

## 今回の作業中に起きたこと（報告）

- test をやり直したところ、凍結済みの test にある guard の確認（`test_b31_13ckpt.py::test_guards_refuse_without_flags`、`test_b31_13ckpt_v2.py::test_guards_refuse_without_flags`）が失敗しました。これらは「freeze の tag がまだない」前提で書かれていたため、tag ができた今は `summarize` が拒否されず、**実際に実行されました**。
- その結果、`artifacts/b31_13ckpt/summary_v1.json` が作られました。中身は、凍結済みの pilot 2 checkpoint の BA（既知の値）と「2 of 13 checkpoints available」だけで、新しい情報はありません。**意図しない出力なので削除しました**（ディレクトリも削除）。
- 凍結済みの test ファイルは書き換えず、freeze の後でも安全な guard の確認を新しいファイル `research_tests/test_b31_13ckpt_guards_v3.py` として作りました（`summarize` を起動せず、tag の確認は in-process で行います）。test を実行するときは、旧版の 2 件を `--deselect` で除外します。

## random-init の QC（F6）

- `scripts/b31_randominit_qc_v1.py` を新しく作りました。凍結済みの照合 script は変更していません。
- J3 の完了後に GPU を使わずに実行し、PASS しない限り D3 の probe には進みません。
- 確認する内容: 各 seed の初期化時の hash が 13 個の pretrained の hash のどれとも違うこと、5 seed の hash が互いに違うこと、`weights_loaded` が false であること、pilot の embedding と一致しないこと、manifest に random-init であることと seed が明記されていること。
