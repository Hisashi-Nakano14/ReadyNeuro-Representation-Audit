# Q5 amendment v2：判定に study のまたがりの条件を加える

- 作成日: 2026-12-01
- 本人の判断（2026-12-01、抽出の起動の前）による追加です。**post hoc です。**
- **新しい被験者の embedding は、まだ作っていません**（`/data1/test/readyneuro/embeddings/b31_q5_holdout_extension_v1/` は存在しない）。新しい被験者について行ったのは、raw の取得と照合（amendment v1）、run と clip の選択（96 人、除外 0）だけです。model output は一切見ていません。
- 凍結済みの file（plan v2、`scripts/b31_posthoc_q5_v1.py`、amendment v1 など）は書き換えていません。既存の tag（`b31-posthoc-q5-freeze-v1` を含む）は動かしていません。
- 新しい tag: `b31-posthoc-q5-freeze-v2`。

## 1. 追加する条件

- **d_i が負の被験者が、3 つ以上の study にまたがっていること。**
- `d_i` は plan v2 の C1 と同じです（大きい側の 3 つの scale の `c_is` の平均 − 小さい側の 3 つの平均。有理数で正確に計算）。

## 2. 読み方（plan v2 の C1 に、この条件を加えたもの）

順に当てはめます。

1. `d_i ≠ 0` の被験者が 6 人未満 → `not replicated (too few informative subjects)`
2. 置換検定（両側 p <= 0.05、かつ向きが「scale が大きいほど低い」）と符号検定（両側 p <= 0.05、かつ `d_i` が負の被験者の方が多い）の、どちらかを満たさない → `not replicated`
3. 2 つの検定を満たし、`d_i` が負の被験者が 3 つ以上の study にまたがる → `ordered difference across public checkpoints replicated in independent holdout subjects`
4. 2 つの検定を満たしても、`d_i` が負の被験者が 3 つ未満の study にしかいない → `not replicated across studies (negative subjects from fewer than 3 studies)`

この条件は、判定を厳しくする方向にだけ働きます。

## 3. 理由

- 新しい被験者は study の間で偏っています（ds004169 24 人、ds007522 23 人に対し、1 人の study が 5 つ）。
- 同じ study の被験者は独立とみなせません。ds004169 には血縁者も含まれます。
- 1 つか 2 つの study に集まった被験者だけで 2 つの検定が満たされても、それを study をまたいだ再現とは呼ばないためです。

## 4. 報告に必ず含めるもの（追加）

- `d_i ≠ 0` の被験者の study ごとの内訳（study ごとの `d_i ≠ 0` の人数、負の人数、正の人数）。
- `d_i` が負の被験者がいる study の数。

## 5. 実装

- 新しい版の script `scripts/b31_posthoc_q5_v2.py`。
  - `probe` だけを v2 で行います。中身は v1 の probe と同じで、違いは (a) 2 の読み方（関数 `q5_reading_v2`）、(b) 4 の内訳（関数 `nonzero_by_study`）を結果の json に必ず書くこと、(c) tag `b31-posthoc-q5-freeze-v2` を要求すること、の 3 点だけです。
  - ほかの subcommand（`select`、`inputs-check`、`extract`、`compare-pilot`、`verify-new`）は、凍結済みの v1 をそのまま呼びます。抽出の起動コマンド（run plan v1 の 4。v1 の `extract --cohort new`）は変わりません。
  - **E の probe は v2 で行います**（`/data1/test/venvs/b31-probe/bin/python scripts/b31_posthoc_q5_v2.py probe`）。v1 の probe は使いません。
- test: `research_tests/test_b31_posthoc_q5_v2.py`（内訳、読み方のすべての分岐、v1 への委譲）。関連する test と合わせて 30 件すべて pass。
- 出力先は変わりません（`artifacts/b31_posthoc_q5_results_v1.json`、1 回だけ書く）。

## 6. 限界（変わらない部分）

- 検出力は高くありません。この条件で、さらに下がります。
- seed の数の制約は残るので、「pretraining scale による変化」とは書きません。
