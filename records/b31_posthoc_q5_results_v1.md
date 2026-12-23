# Q5 の結果 v1：独立な holdout の被験者での再現の確認

- 実行日: 2026-12-01
- **post hoc です。** plan v2（C1）と amendment v2（study のまたがりの条件）による、Q5 の確認の解析です。事前登録した主要な結果を置き換えません。
- 仕様: `artifacts/b31_posthoc_q5_plan_v2.md`（tag `b31-posthoc-q5-freeze-v1`）、`artifacts/b31_posthoc_q5_amendment_v1.md`（raw の照合の修正）、`artifacts/b31_posthoc_q5_amendment_v2.md`（tag `b31-posthoc-q5-freeze-v2`）。
- probe は `scripts/b31_posthoc_q5_v2.py probe` で 1 回だけ実行しました（v1 の probe は使っていません）。
- 数値の全体: `artifacts/b31_posthoc_q5_results_v1.json`。log: `artifacts/b31_posthoc_q5/run_logs/b31_q5_verify_new_v1.log`、`b31_q5_probe_v2.log`。
- 「公開 checkpoint の間で」の記述です。scale の効果、causal reliance、scanner や site の効果とは解釈しません。

## 0. 判定

**`not replicated`**

置換検定と符号検定のどちらも満たしませんでした（読み方の 2 番目の段階）。amendment v2 の study のまたがりの条件は、2 つの検定を満たした場合にだけ使う条件なので、判定には関わりませんでした。なお、`d_i` が負の被験者がいる study は 2 個（3 個未満）でした。

## 1. 照合（E の 1）

- 本人の抽出の job（13 checkpoint、GPU 1）の完了後に、`scripts/b31_posthoc_q5_v1.py verify-new` を 1 回実行しました。既存の report はなかったので、複製はしていません。
- 判定は、保存された report（`artifacts/b31_posthoc_q5/new_extraction_verification_v1.json`）の全文で行いました: **66 / 66 checks OK、`all_ok: true`**。
  - 13 checkpoint のそれぞれで: npz と qc.json が、含めた新しい被験者の 96 人とちょうど一致する。block、run key、patch の数、checkpoint の sha256 が選択と一致する。NaN と Inf がない。決定性の 3 clip が bitwise で一致する。重みの照合に問題がない。
  - 抽出の log に Traceback、Error、FAILED がなく、`[q5-extract] new DONE` で終わる。
  - checkpoint ごとに 197 file の sha256 の manifest を report に記録しました。checkpoint ごとの抽出の時間は約 460 秒です。

## 2. 新しい被験者

- **96 人、14 study**（105 人の pilot とは重ならないことを probe の中で確かめました）。
- study ごとの人数: ds004169 24、ds007522 23、ds004856 13、ds007286 13、ds006148 5、ds000201 4、ds000221 3、ds002785 3、ds005237 3、ds002843 1、ds003592 1、ds005270 1、ds005613 1、ds006303 1。
- probe: 105 人で、凍結済みの outer fold の 5-fold CV により C を選び、105 人全員で fit し直して、新しい被験者の study を予測しました。balanced accuracy は、新しい被験者に現れる 14 study にわたる recall の平均です。

## 3. 13 checkpoint の balanced accuracy と正解数

| checkpoint | 選ばれた C | balanced accuracy | 正解数（/ 96） |
|---|---|---|---|
| 747h/seed42 | 166.8 | 0.9511 | 85 |
| 747h/seed43 | 0.005995 | 0.9542 | 86 |
| 1520h/seed42 | 0.0007743 | 0.9480 | 84 |
| 1520h/seed43 | 0.04642 | 0.9814 | 90 |
| 2984h/seed42 | 166.8 | 0.9576 | 89 |
| 2984h/seed43 | 2.783 | 0.9482 | 86 |
| 5919h/seed42 | 0.3594 | 0.9545 | 88 |
| 5919h/seed43 | 166.8 | 0.9783 | 89 |
| 11837h/seed42 | 166.8 | 0.9451 | 85 |
| 11837h/seed43 | 0.005995 | 0.9366 | 87 |
| 22373h/seed42 | 0.04642 | 0.9604 | 88 |
| 22373h/seed43 | 0.005995 | 0.9604 | 88 |
| 22373h/seed44 | 0.04642 | 0.9513 | 87 |

scale ごとの seed の平均: 747h 0.9526、1520h 0.9647、2984h 0.9529、5919h 0.9664、11837h 0.9409、22373h 0.9574。

## 4. 置換検定（被験者内の順序の傾向）

- `L` の観測値 7075.0、帰無の平均（正確な値）7056.0。
- 向き: **`higher with larger scale`**（大きい scale ほど正解が多い側。plan v2 が求める「scale が大きいほど低い」とは逆）
- 両側 p = **0.4465**（100,000 回、seed 20261130、batch 10,000）
- scale の間で正誤が変わった被験者: 14 人

## 5. 符号検定

- `d_i ≠ 0` の被験者: **11 人**（`d_i = 0` は 85 人）
- 負 **4 人**、正 **7 人**
- 両側 p = **0.5488**

### `d_i ≠ 0` の被験者の study ごとの内訳（amendment v2 で必須）

| study | `d_i ≠ 0` | 負 | 正 |
|---|---|---|---|
| ds000201 | 1 | 0 | 1 |
| ds005237 | 1 | 1 | 0 |
| ds007522 | 9 | 3 | 6 |

- `d_i` が負の被験者がいる study の数: **2**
- `d_i ≠ 0` の 11 人のうち 9 人が ds007522 の被験者です。個々の `d_i` は json の `sign_test.nonzero` にあります。

## 6. 読み方の当てはめ（plan v2 の C1 + amendment v2）

1. `d_i ≠ 0` の被験者が 6 人未満か → 11 人なので、該当しない
2. 置換検定（p <= 0.05 かつ「scale が大きいほど低い」）→ **満たさない**（p = 0.4465、向きは逆）。符号検定（p <= 0.05 かつ負が多い）→ **満たさない**（p = 0.5488、負 4 < 正 7）。→ **`not replicated`**
3、4（study のまたがりの条件）→ 2 で決まったので使わない

## 7. 限界

- **study の間の人数の偏り**: 新しい被験者の 49% が 2 つの study（ds004169 24 人、ds007522 23 人）に集まり、5 つの study は 1 人だけです。同じ study の被験者は独立とみなせません（ds004169 には血縁者も含まれます）。`d_i ≠ 0` の被験者も 1 つの study（ds007522）に偏っています。
- **検出力**: 正解率が高く（約 95%）、96 人のうち 85 人は 13 checkpoint の間で `d_i = 0` でした。検定に寄与する被験者は 11 人だけで、検出力は低いです。再現されなかったことは、checkpoint の間に違いがないことを意味しません。
- **seed の数**: 公開されている seed は scale ごとに 2〜3 個です。このため「pretraining scale による変化」とは書きません。
- **exposure**: 公開 checkpoint の学習データは scale とともに増え、study ごとの exposure（学習に含まれた量）も scale とともに増えます。checkpoint の間の違いを、データの量そのものの違いとは区別できません。
- post hoc の解析です。plan v2 と amendment v2 は、新しい被験者の embedding を作る前に固定しました。

## 8. 逸脱と再実行

- 逸脱: amendment v1（raw の照合の合否判定の不具合の修正。embedding を作る前）と amendment v2（判定を厳しくする方向の条件の追加。embedding を作る前）のほかには、ありません。どちらも記録済みで、tag を新しい名前で打っています（既存の tag は動かしていません）。
- 再実行: なし。照合（`verify-new`）と probe（v2）を各 1 回実行しました。
