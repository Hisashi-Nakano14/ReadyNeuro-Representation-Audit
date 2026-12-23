# CC 指示書：ext1 — 解析の段の修正（amendment v4）、通しの予行、再開、結果の記録（v1）

- 作成日：2026-12-08
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 前提の tag：`ext1-prereg-freeze-v1`、`ext1-analysis-code-freeze-v3`、`ext1-unattended-chain-v2`
- **報告も途中の説明も、すべて日本語で書く。英語で書かない。**

## 0. 経緯と、本人の判断

- 連鎖 v2 は 2026-12-07 に、選択、抽出、照合、特徴の計算まで正常に終えた（648人、9 study、照合 114/114）。
- 解析の段は 20:10 に `ModuleNotFoundError: No module named 'nibabel'` で止まった。H3 の Manufacturer の取得（`study_manufacturers`）が `readyneuro.openneuro` を import し、解析の環境（`/data1/test/venvs/b31-probe`）に `nibabel` がなかったためである。
- H1 と H2 は memory の中で計算されたが、保存も表示もされていない。結果のファイルは存在せず、結果の値は誰も見ていない。

**本人の判断（2026-12-08）**

1. **修正は A とする。** code だけを直す。解析の環境（`b31-probe`）には何も入れない。
2. **12月7日の解析は「結果のない失敗した試行」として記録する。** 事前登録 G の「各1回」の1回には数えない。やり直しの1回を、解析の実行とする。
3. **やり直しの前に、解析の段の全体を、合成の特徴で通しで予行する。** 実行の途中で初めて通る箇所が残らないようにするためである（今回の不具合は、どの test も `study_manufacturers` を呼んでいなかったために見つからなかった）。

## 予想時間

| 段階 | 誰が | 内容 | 予想時間 |
|---|---|---|---|
| F | CC | 修正、test、通しの予行、連鎖 v3、凍結、zip、起動コマンドの報告 | 60〜90分 |
| 起動 | 本人 | 連鎖 v3 の起動（1回） | 1分 |
| 無人 | — | 解析と判定（CPU、8 thread） | 30分以内 |
| G | CC | 完了の確認と、結果の記録 | 40〜60分 |

GPU は使わない。1本あたり1時間を超える計算が必要になったら、実行せずに起動コマンドと見積もりを報告する。

## 禁止

- **実データの embedding と特徴を使った解析の実行。** CC が動かしてよいのは、合成の特徴を使う予行と test だけである。
- **結果の値を見ること。** 連鎖 v3 が結果のファイルを書くまで、実データの結果は存在しない。途中の値を表示したり保存したりする code を足さない。
- 連鎖の起動。試す目的でも `--i-am-the-user-starting-a-long-job` を付けない。
- 解析の内容の変更（fold、probe、H1・H2・H3 の計算、記述、判定の規則と閾値）。事前登録の変更。
- 凍結済みのファイルの書き換え。直す場合は、版を上げた新しいファイルを作る。
- `b31-probe` の環境への package の追加と更新。
- tag の削除と移動（誤って打った場合は、新しい名前で打ち直して経緯を記録する）。何かを削除すること。push。

CC が動かす処理は、memory の上限つき（16 GiB 以下、swap なし）で動かす。thread 数は 8 以下。

---

# F. 修正と予行

## F1. 修正（A）

1. 新しいファイル（例：`scripts/ext1_analysis_v4.py`）を作る。v3 は変えない。
2. `_parse_bids_name` を、ReadyNeuro の code（commit `23ddb77`）から一字一句そのまま写す。`readyneuro.openneuro` の import をやめる。
3. 写した関数の近くに、出所（repository、ファイル、commit）と license を comment で書く。ReadyNeuro の code の license を確認し、写すことに問題がないかを amendment に書く。問題がある場合は、写さずに報告して止まる。
4. 変えるのはこの1点だけとする。H1、H2 の保存の順序など、ほかの箇所は変えない。
5. test を足す：写した関数が、元の関数と、ext1 の取得の一覧（v2）にあるすべてのファイル名で同じ出力を返すこと（元の関数は、`nibabel` のある環境で呼ぶ）。

## F2. 解析の段の import の点検

`b31-probe` の環境で、解析の段が通る code の import を、すべて確かめる。`cmd_analyze` から呼ばれる関数の中の遅延 import（関数の中の import）も含める。入っていない module に依存する箇所が、ほかに残っていないことを報告する。

## F3. 通しの予行（合成の特徴）

解析の段を、最初から最後まで、実際と同じ経路で1回通す。

- **入力**：
  - cohort の表（648人、study、sex）と fold は、実際のものを使う。
  - Manufacturer の取得は、実際の ext1 の metadata を読む（model の出力ではない）。
  - embedding（13 checkpoint と random-init の 5 seed）、D2、Q1 は、**同じ形の合成データ**に差し替える（seed を固定した乱数。実データの embedding と特徴は読まない）。
- **経路**：連鎖が使うのと同じ環境（`b31-probe`）、同じ環境変数、同じ memory の上限の仕組みの中で、`analyze` と同じ関数を通す。差し替えは入力の読み込みだけとし、その後の code は本番と同じものが動くこと。
- **出力**：予行専用の場所に書く。本番の結果の場所（`artifacts/ext1_results/`）には書かない。出力のファイル名には、合成であることが分かる名前を付ける。
- **確かめること**：
  - H1、H2、H3、記述、判定のすべての段が error なく通り、結果のファイルが書かれる。
  - 結果のファイルに、`CC_instruction_ext1_results_recording_v1.md` の R2 が必要とする項目がすべて入っている。
  - 所要時間と最大の memory（本番の見積もりを更新する）。
- 予行で error が出た場合は、原因を報告する。解析の内容に関わらない不具合（import、path、ファイルの書き出しなど）は、F1 と同じ方針で直して、予行をやり直す。**解析の内容に関わる場合は、直さずに止まって報告する。**

## F4. 連鎖 v3

1. 新しいファイル（例：`scripts/ext1_unattended_chain_v3.py`）を作る。v2 は残す。
2. 変えるのは、解析の code の path（v4）と、要求する tag（`ext1-analysis-code-freeze-v4`）だけとする。memory の上限の仕組み、状態の記録、二重起動の防止は v2 と同じ。
3. 済んだ段（選択、抽出、照合、特徴）は飛ばし、解析だけを実行する。抽出の出力と特徴は、v3 の code で作ったものをそのまま使う（v4 は解析の段の import だけを変えるため）。その旨を状態のファイルに記録する。
4. `--dry-run` で、実行されるのが解析の段だけであることを確かめる。
5. test（代用の command）：済んだ段を飛ばすこと、解析だけが動くこと、v4 の tag がなければ拒否すること。

## F5. 既存の検証のやり直し

- 既存の test をすべてやり直す。
- b31 での再現の確認（`EXT1 CODE VALIDATION`）を、v4 の code でやり直す。
- すべて通った場合だけ、F6 で凍結する。

## F6. 記録と凍結

1. amendment：`artifacts/ext1_analysis_code_amendment_v4.md`
   - 12月7日の解析の経緯（開始 20:07:45、失敗 20:10:20、error の全文）
   - 「結果のない失敗した試行」として扱うこと。H1 と H2 は memory の中で計算されたが、保存も表示もされておらず、誰も値を見ていないこと
   - 原因と、test・memory の測定・合成データでの確認が見落とした理由
   - 修正の内容（写した関数、出所、license）と、同じ出力を返すことの証拠
   - 通しの予行の内容と結果
   - 解析の内容は変わらないこと。H1 と H2 は seed を固定した計算なので、やり直しても同じ値になること（code 上の根拠を書く）
2. run plan の新しい版（`artifacts/ext1_run_plan_v5.md`）
3. commit して、新しい tag を打つ：`ext1-analysis-code-freeze-v4`、`ext1-unattended-chain-v3`。既存の tag は動かさない。
4. amendment と新しい code の一式の hash に、これまでと同じ方法（RFC 3161）で時刻の証明を付ける。取得できなければ、理由を報告して先へ進む。
5. 監査用 zip を作る。
   - 名前：`ext1_audit_analyze_fix_v1_<実行日YYYYMMDD>.zip`
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` にも置き、2つの sha256 が一致することを確認して、目録に追記する。**

## F7. 報告して止まる

- 修正の内容と、test・予行・b31 での再現の結果
- F2 の点検の結果
- **本人が実行する起動コマンド**（`tmux` の中で動く、path をすべて書いた1行）、所要時間、完了の確認方法
- 判断せずに残した点
- commit、tag、監査用 zip の2つの場所と sha256

**起動コマンドを報告したら、G の待機を始める。**

---

# G. 完了の確認と、結果の記録

## G1. 待機

- 2分おきに、`/data1/test/readyneuro/ext1/CHAIN_COMPLETE.json` の有無と、`CHAIN_STATUS.json` の `status` を確認する。最長 3 時間。
- 確認は、ファイルを読むことと `tmux has-session` だけで行う。`pgrep` は使わない。loop には上限の回数を付け、終わったら残さない。
- 連鎖 v3 がまだ起動されていない間も、同じように待つ。

## G2. 完了した場合

`CC_instruction_ext1_results_recording_v1.md`（本人が 2026-12-07 に渡した指示書。`~/Downloads/` にある）の R1 から R4 を、書かれているとおりに行う。次の点だけを加える。

- R2 の「逸脱と amendment の一覧」に、次を加える：2026-12-07 の解析の失敗した試行、amendment v4、連鎖 v2 から v3 への変更、抽出の出力と特徴は v3 の code で作り、解析は v4 の code で行ったこと。
- R3 の「了承の記録」に、この指示書の 0 の、本人の判断3点（2026-12-08）を加える。
- 監査用 zip の名前は、`ext1_audit_results_v1_<実行日YYYYMMDD>.zip` のままとする。

## G3. 止まっていた場合

起動し直さない。何も直さない。止まった段、理由、log の error の部分を報告して止まる。**結果のファイルが一部でも書かれていた場合は、中身を開かずに、ファイルの名前と時刻だけを報告する。**
