# CC 指示書：ext1 — 不在中に、選択から判定までを無人で進める連鎖の準備（v1）

- 作成日：2026-12-02
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 前提：tag `ext1-prereg-freeze-v1`、`ext1-analysis-code-freeze-v2`。GPU の確認は2基とも合格（`artifacts/ext1_results/gpu_decision.*.json`）。前処理の job（`tmux` の `ext1_preprocess`）が実行中である。
- **最終報告も途中の説明も、すべて日本語で書く。**

## 0. 位置づけ

- 本人は明日から数日間不在になる。前処理が終わるのは明日の見込みで、その後の手順（選択、embedding の抽出、照合、特徴の計算、解析と判定）を、不在の間に進めたい。
- **方法**：前処理の完了を待ってから、手順を順に実行する「連鎖の script」を CC が今日作る。**起動は、本人が今日、ターミナルから1回だけ行う。** CC は起動しない。
- CC が数日間見張って起動する方法は採らない。session が続く保証がなく、GPU の job を起動するのは本人、という決まりにも合わないため。
- 解析の内容は変えない。連鎖の script は、凍結済みの v2 の code（`scripts/ext1_analysis_v2.py`）の command を、run plan v2 に書かれた順に呼ぶだけとする。

## 予想時間

| 誰が | 内容 | 予想時間 |
|---|---|---|
| CC | 連鎖の script、test、記録、起動コマンドの報告 | 40〜60分 |
| 本人 | 連鎖の起動（1回） | 1分 |
| 無人 | 前処理の残り | **約24〜30時間（3時間超）** |
| 無人 | 選択 | 約40分 |
| 無人 | embedding の抽出（GPU 2基） | **約8時間（3時間超）** |
| 無人 | 照合、特徴、解析と判定 | 約1.5〜2時間 |

## 禁止

- **CC による連鎖の起動、GPU の job の起動。** 試す目的でも `--i-am-the-user-starting-a-long-job` を付けない。test では、実際の command の代わりに、何もしない代用の command を使う。
- 実行中の前処理への干渉
- 凍結済みのファイルの変更、解析の内容の変更、事前登録の変更
- tag の削除と移動。誤って打った場合は、新しい名前で打ち直して経緯を記録する
- push

---

## C1. 連鎖の script の仕様

新しいファイルとして作る（例：`scripts/ext1_unattended_chain_v1.py`）。

### 起動の条件（そろわなければ拒否する）

- `--i-am-the-user-starting-a-long-job` がある。
- `ext1-prereg-freeze-v1` と `ext1-analysis-code-freeze-v2` の tag がある。
- 時刻の証明の記録（`artifacts/ext1_prereg_external_record_v1.md`）がある。
- GPU の判定の report があり、使う GPU が決まっている。

### 手順（前の段が成功した場合だけ、次へ進む）

1. **前処理の完了を待つ。** `/data1/test/readyneuro/ext1/build/PREPROCESS_COMPLETE.json` ができるまで、5分おきに確認する。最長 96 時間。前処理の job には触れない。
2. **前処理の結果を記録する。** 成功した人数、失敗した人数と理由の一覧。失敗した被験者がいても、成功した被験者で先へ進む（事前登録では、選択の規則を満たした被験者だけを使う）。
3. **選択。** `EXT1 = STOP` なら、その旨を記録して終了する。
4. **embedding の抽出。** GPU の判定に従う。2基を使う場合は、2つの part を同時に動かし、両方の完了を待つ。失敗した part は、1回だけ自動でやり直す（完了した model は飛ばされる）。それでも失敗したら、記録して終了する。
5. **照合。** 保存された report の `all_ok` が真でなければ、記録して終了する。
6. **特徴の計算。**
7. **解析と判定。** probe、H2、H3、記述、判定を、各1回実行する。結果のファイルがすでにある段は、再実行しない。

### 守ること

- 各段は、凍結済みの v2 の command をそのまま呼ぶ。計算を書き直さない。
- 段ごとに、開始と終了の時刻、終了コード、log の場所を、状態のファイル（`/data1/test/readyneuro/ext1/CHAIN_STATUS.json`）に書く。すべて終わったら `CHAIN_COMPLETE.json` を作る。途中で終了した場合は、どの段で、なぜ止まったかを書く。
- **git の操作をしない。** commit、tag、zip は、本人が戻ってから行う。
- 何も削除しない。
- 途中で止まった後に同じコマンドで起動し直すと、済んだ段を飛ばして続きから進む。
- log は `/data1/test/readyneuro/ext1/logs/ext1_chain_v1.log` に書く。
- 同時に使う CPU と memory を、段ごとに見積もって記録する。

## C2. test

- 代用の command を使って、段の順序、成功と失敗の分岐、やり直し、途中からの再開、`EXT1 = STOP` での終了、照合が通らない場合の終了を確かめる。
- 起動の条件のどれが欠けても、拒否することを確かめる。
- 実データの出力先にファイルを作らないことを確かめる。
- 何を実行するかだけを表示する dry-run を付け、表示される command が run plan v2 のものと一致することを確かめる。

## C3. 記録

- run plan の新しい版（`artifacts/ext1_run_plan_v3.md`）に、連鎖の手順を書く。
- note を書く：無人の連鎖に変えた理由（本人の不在）、段の間に人の確認が入らないこと、進むかどうかの判定はすべて自動であること、解析の内容は変わらないこと。
- commit して、新しい名前の tag を打つ。既存の tag は動かさない。
- 監査用 zip を作る（名前：`ext1_audit_unattended_chain_v1_<実行日YYYYMMDD>.zip`）。`artifacts/audit/` と `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に置き、sha256 の一致を確認して、目録に追記する。

## C4. 報告

- **連鎖の起動コマンド**（`tmux` の中で動く、path をすべて書いた1行）
- 段ごとの所要時間の見積もりと、全体が終わる時刻の見込み
- 戻ってから状態を確認する方法（どのファイルを見ればよいか）
- 途中で止まっていた場合の再開の方法
- test の結果
- 前処理の現在の進み具合（log を読むだけで確認する）

ここで止まる。
