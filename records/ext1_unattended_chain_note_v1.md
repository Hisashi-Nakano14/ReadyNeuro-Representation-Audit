# ext1 note：無人の連鎖に変えた理由と性質 v1

- 作成日: 2026-12-02
- 対象: run plan v2 → v3（`artifacts/ext1_run_plan_v3.md`）。script `scripts/ext1_unattended_chain_v1.py`、test `research_tests/test_ext1_unattended_chain.py`。
- 事前登録（`ext1-prereg-freeze-v1`）と、解析の code（`ext1-analysis-code-freeze-v2`）は変えていない。

## 1. 理由

- 本人が 2026-12-03 から数日間不在になる。前処理は 2026-12-03 に終わる見込みで、その後の手順（選択、抽出、照合、特徴、解析と判定）を、不在の間に進めるため。
- CC が数日間見張って各段を起動する方法は採らない。session が続く保証がなく、GPU の job を起動するのは本人という決まりにも合わないため。**連鎖の起動は、本人がターミナルから 1 回だけ行う。** CC は起動しない。

## 2. 性質

- **段の間に人の確認は入らない。** 進むかどうかの判定は、すべて自動である: 前処理の完了の marker、選択の `stop_rule`（`EXT1 = STOP` なら終了）、抽出の各 part の終了コードと log の `DONE`、照合の report の `all_ok`、特徴と解析の結果のファイルの有無。どれかが満たされなければ、その段で止まり、理由を `CHAIN_STATUS.json` に書く。
- 失敗した抽出の part は、1 回だけ自動でやり直す。凍結済みの v2 の照合は、抽出の log（`logs/ext1_extract_part*.log`）に `FAILED` などがないことを確かめるので、やり直しの前に、失敗した試行の log を `logs/chain_failed_attempts/` に移す（削除しない）。移した場所は `CHAIN_STATUS.json` の抽出の試行の記録に残る。照合は、やり直しで成功した試行の log と、出力のすべての file（数、sha256、NaN、決定性、重み、random-init の hash、GPU の記録）で判定される。
- 前処理で失敗した被験者（自動の 1 回のやり直しの後も失敗）と、取得の照合を通らなかった被験者は、記録したうえで除き、先へ進む。事前登録では、選択の規則を満たした被験者だけを使う。
- **解析の内容は変わらない。** 連鎖は、凍結済みの v2 の command を、run plan v2 に書かれたとおりの文字列で呼ぶだけである（test で、連鎖の command が run plan v2 の文字列と一致することを確かめた）。各段は 1 回だけ実行し、結果のファイルがあれば実行しない。
- 連鎖は git の操作をしない。何も削除しない。commit、tag、監査用 zip、結果の md は、本人が戻ってから行う。
- 同じコマンドで起動し直すと、済んだ段を飛ばして続きから進む。

## 3. 限界

- 途中で想定外の止まり方をした場合、本人が戻るまで先へ進まない（安全側）。
- 抽出の 2 回目の失敗、照合の不合格、前処理が 96 時間以内に終わらない場合も、同じく止まる。

## 4. 記録

- 2026-12-02 08:43:03、CC が起動の条件の確認のため、guard の flag なしで連鎖の script を呼び、拒否されました（起動していない）。そのとき連鎖の log `/data1/test/readyneuro/ext1/logs/ext1_chain_v1.log` に、`refusing: --i-am-the-user-starting-a-long-job missing` の 1 行が書かれています。消さずに残します。本人の起動の後の行は、この行の後に続きます。
