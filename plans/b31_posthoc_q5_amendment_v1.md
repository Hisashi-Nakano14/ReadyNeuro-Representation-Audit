# Q5 amendment v1：raw の照合の合否判定の不具合と修正

- 作成日: 2026-12-01
- 対象: `scripts/b31_posthoc_q5_prepare_v1.py` の `verify`（commit `20e7956`。tag `b31-posthoc-set2-results-v1` と `b31-posthoc-q5-freeze-v1` に含まれる。**変更していない**）
- 本人の判断: 2026-12-01、選択肢 1（新しい script で照合をやり直す）。条件: ETag の合格条件は primary の取得の照合が受け入れたものと完全に同じにし、それより広げない。既存の tag は動かさず、削除しない。
- **新しい被験者の embedding を作る前の修正です。** この時点で、新しい被験者については raw の取得と照合だけが行われており、run と clip の選択、入力の作成、抽出、probe はいずれも行っていません。修正は、plan v2 の解析の仕様（C1、probe、検定、読み方）には関係しません。

## 1. 不具合の内容

- 96 個の shard の取得の後（2026-12-01）、`verify` を 1 回実行したところ、`Q5 RAW VERIFY: FAIL`（0 / 96 shards OK）でした。
- 保存された report（`/data1/test/readyneuro/raw/b31_q5_holdout_extension_v1/q5_raw_verification_v1.csv`）の全文では、96 個すべてで、存在する、size が manifest と一致、ETag の照合が `multipart match`（50 MiB の part 70 個、8 MiB の part 26 個）、`.part` が残っていない、でした。sha256 も 96 個すべて記録されていました。
- つまり、データの照合はすべて通っていたのに、合否の列 `ok` だけがすべて False でした。

## 2. 原因

- `verify_rows` の合否の条件が `str(etag_check).endswith("match")` でした。
- ETag の照合に使う関数（primary の取得と同じ `b31_primary_v1.multipart_etag_ok`）は、multipart の ETag で一致した場合に `multipart match (part 8 MiB)` のように、part の大きさを括弧つきで後ろに付けた文字列を返します。この文字列は `match` で終わらないので、一致していても常に False になりました。
- primary の取得の照合（`scripts/b31_primary_v1_freeze.py`）は、`str(etag_check).startswith("multipart match")` で判定していました。v1 の条件は、この判定と一致していませんでした。

## 3. test が見落とした理由

- `research_tests/test_b31_posthoc_set2.py::test_q5_verify_rows` は、ETag の関数の代わりに `lambda p, e, s: "md5 match"` を渡していました。この代用の文字列は `match` で終わるので、条件の誤りが表に出ませんでした。
- 実際の関数が返す文字列（`multipart match (part … MiB)`）での test がなかったことが原因です。

## 4. 修正

- 新しい script `scripts/b31_posthoc_q5_raw_verify_v2.py` を作りました（v1 の script は変更していません）。
  - 測定は v1 と同じです。同じ shard の一覧、同じ `verify_rows`（size、`multipart_etag_ok` による ETag、sha256、`.part` の有無）を呼びます。
  - 合否の条件だけを、`size_ok` かつ `str(etag_check).startswith("multipart match")` かつ `.part` なし、に変えました。ETag の条件は primary の取得の照合が受け入れたものと完全に同じで、それより広げていません（v1 が受け入れていた `md5 match` は、primary と同じく受け入れません。今回の 96 個の ETag はすべて multipart です）。
  - report は同じ場所（`q5_raw_verification_v1.csv`。凍結済みの Q5 の code がこの path を読むため）に書きます。書く前に、既存の report を時刻つきの名前で複製します（削除しない）。列 `ok_criterion` に v2 の条件を記録します。
- test: `research_tests/test_b31_posthoc_q5_raw_verify_v2.py`。実際の `multipart_etag_ok` で multipart の ETag を照合し、size の不一致、`.part` の残り、ETag の不一致、file がない場合を確かめます。関数が返しうるすべての文字列について、合格は `multipart match …` だけであることを確かめます。
- commit してから 1 回だけ実行します。結果は 5 に追記します。
- 凍結済みの file と既存の tag は、変更も移動も削除もしていません。

## 5. 結果（2026-12-01 09:48、1 回だけ実行）

- `Q5 RAW VERIFY (v2): PASS`、96 / 96 shards OK（保存された report の全文で確認）。
- 96 個すべてで、存在する、size が一致、ETag が `multipart match`（50 MiB の part 70 個、8 MiB の part 26 個）、`.part` なし。
- sha256 は、v1 の実行で記録された値と 96 / 96 一致しました。
- v1 の実行の report は `q5_raw_verification_v1.20261201T094807.csv` として残しています。
- log: `artifacts/b31_posthoc_q5/run_logs/b31_q5_verify_v1.log`（v1）、`b31_q5_verify_v2.log`（v2）。
- この後、plan v2 の 3.1 のとおり新しい被験者の run と clip の選択を 1 回だけ実行しました（96 人すべてが含まれ、除外は 0 人）。
