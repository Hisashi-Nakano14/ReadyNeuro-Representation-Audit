# b31 decodability pilot の結果への追補（v1）

**ここに書いた内容は、primary の結果を見た後に追加した post hoc の記述です。** 凍結済みの結果（tag `b31-probe-results-v1`）と既存の summary は変更していません。

- 計算は、commit 済みの OOF 予測（`b31_probe_oof_predictions_v1.csv`）を数え直しただけです。classifier の学習はし直していません。
- 生成スクリプト: `scripts/b31_posthoc_addendum.py`。数値は `b31_probe_results_addendum_v1.json` にあります。

## Exact McNemar（両側）

- b は「747h が正解で 22373h が不正解」の人数、c は「747h が不正解で 22373h が正解」の人数です。
- p は `p = min(1, 2 × Σ_{k=max(b,c)}^{n} C(n,k) 0.5^n)`（n = b + c）で計算しました。

| representation | 区分 | 正解数（747h / 22373h） | b | c | 両方正解 / 両方不正解 | exact McNemar の p |
|---|---|---|---:|---:|---|---:|
| mean1024_K18 | **primary** | 99 / 94 | **5** | **0** | 94 / 6 | **0.0625** |
| mean1024_K16 | 事前指定の sensitivity | 98 / 94 | 4 | 0 | 94 / 7 | 0.125 |
| temporal4096_K18 | 事前指定の sensitivity | 100 / 95 | 5 | 0 | 95 / 5 | 0.0625 |
| meansd2048_K18 | 事前指定の sensitivity | 96 / 94 | 4 | 2 | 92 / 7 | 0.6875 |

整合確認として、primary で b − c = 5（= 99 − 94）であることを確かめました。

## 結果の書き方

1. この結果は「**22373h では study/provenance decodability が低い方向を示した**」とだけ書きます。「有意に低下した」とは書きません。
   - primary で予測が食い違った 5 人は、すべて 747h が正解の側でした（b = 5、c = 0）。それでも exact McNemar の p は 0.0625 です。
2. 事前登録した bootstrap の 95% CI（[−0.0857, −0.0190]）は、**学習済み classifier の OOF 予測を固定したまま、subject を再標本化した CI** です。次の不確実性は含みません。
   - classifier を学習し直したときのばらつき
   - checkpoint の seed による違い
   - pretraining の確率的な変動
3. bootstrap は、事前登録と実装のとおり、**study で層化した paired subject bootstrap** です。各 study の中で 5 人を復元抽出し、両 checkpoint に同じ index を使いました（10,000 回、seed 271828、percentile 法）。
   - c = 0 なので、どの replicate でも Delta が正になることはありません（P(Delta > 0) = 0）。
   - CI が 0 を含まないことと McNemar の p = 0.0625 は、どちらもこの離散的な状況を別の方法で要約したものです。CI が 0 を含まないことを、検定で有意だった根拠にはしません。
