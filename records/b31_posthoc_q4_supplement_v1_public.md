# Q4 の補足：被験者単位の符号検定（探索）— v1

- 実行日: 2026-12-01
- 根拠: `CC_instruction_b31_posthoc_q1_run_q5_prep_v1.md` の B。**探索で、判定には使いません。** Q4 の結果と `SCALE-TREND FOLLOW-UP = ELIGIBLE` の判定は変更しません。
- code: `scripts/b31_posthoc_q4_supplement_v1.py`（commit `70d384c`。実行の前に commit）。test: `research_tests/test_b31_posthoc_q4_supplement.py`。結果: `b31_posthoc_q4_supplement_v1.json`。log: `b31_posthoc_q1_q4s_run_records/run_logs/b31_posthoc_q4_supplement_v1.log`。

## 目的

Q4 の置換検定は「6 つの scale は入れ替えても同じ」と仮定しています。checkpoint は入れ子で学習されているので、この仮定は疑わしく、p 値が小さく出すぎている可能性があります。この補足は、その仮定に頼らない検定です。

## 定義

- `c_is`: Q4 と同じ（被験者 i、scale s の seed にわたる正誤の平均。105 人の primary の OOF 予測）。
- `d_i` = 大きい側の 3 つの scale（5919、11837、22373 h）の `c_is` の平均 − 小さい側の 3 つ（747、1520、2984 h）の平均。有理数で正確に計算しました。
- `d_i ≠ 0` の被験者だけを数え、二項（確率 0.5）の正確な両側検定を行いました。

## 結果

| 項目 | 値 |
|---|---|
| `d_i ≠ 0` の人数 | 8（残りの 97 人は `d_i = 0`） |
| 負（大きい側の scale で正解が少ない） | 8 |
| 正 | 0 |
| 両側 p（正確な符号検定、探索） | 0.0078（= 2 / 256） |

`d_i ≠ 0` の 8 人の値（個人ごとの列挙は、公開版では省いた。原本の SHA-256 は EXCLUDED.tsv にある）。

## 読み方の範囲

- Q4 と同じデータで pattern を見つけた後の検定なので、探索です。
- 情報があるのは 8 人だけで、Q4 の「6 つの scale の間で値が変わった 8 人」と同じ集団です。
- 「pretraining scale による変化」とは書きません（seed の数の制約）。

## 逸脱と再実行

なし（1 回だけ実行）。
