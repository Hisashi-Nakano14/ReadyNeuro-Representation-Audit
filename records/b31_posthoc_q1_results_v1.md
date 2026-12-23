# Q1：入力の空間統計の baseline — 結果（v1）

- 実行日: 2026-12-01
- **post hoc です。** 仕様は `b31_posthoc_q1_spec_v1.md` / `.yaml`（commit `d2ca686`、local の tag `b31-posthoc-q1-freeze-v1`）。tag の後に 1 回だけ実行しました。
- 機械可読の結果: `b31_posthoc_q1_results_v1.json`（OOF 予測を含む）。特徴: `/data1/test/readyneuro/baselines/b31_posthoc_q1_v1/`（`features_qc.json` を含む）。log: `b31_posthoc_q1_q4s_run_records/run_logs/` の `b31_posthoc_q1_features_v1.log` と `b31_posthoc_q1_probe_v1.log`（特徴の file の sha256 は同じ directory の `q1_feature_files_sha256.txt`）。
- 所要時間: 特徴の計算 305 秒（105 人 × 18 clip、2 variant）、probe 27.7 秒。GPU なし、8 thread。

## 1. 規則による判定

| variant | BAcc | macro-F1 | 正解数 | 13 checkpoint のラベル | random-init との比較 |
|---|---|---|---|---|---|
| (i) 絶対座標 | 0.1524 | 0.1339 | 16 / 105 | 13 個すべて `spatial statistics below pretrained; not interpreted` | `not materially separated from random-init` |
| (ii) 正規化座標 | 0.1429 | 0.1051 | 15 / 105 | 13 個すべて `spatial statistics below pretrained; not interpreted` | `not materially separated from random-init` |

- `no material separation at this sample size` の checkpoint は、どちらの variant でも 0 個です。
- pretrained との差（pretrained BAcc − baseline BAcc）: (i) 0.743〜0.790、(ii) 0.752〜0.800。
- random-init の 5-seed 平均は 0.6210 です。baseline − random-init は、(i) −0.469、(ii) −0.478 でした。読み方の規則は「差 >= 0.095238 → above、それ以外 → not materially separated」なので、baseline が random-init より低い場合も、規則どおり `not materially separated from random-init` です（数値を併記します）。
- chance は 1/21 = 0.048 です。

## 2. fold 別の値

| fold | (i) BAcc | (i) macro-F1 | (i) 正解数 | (i) C | (ii) BAcc | (ii) macro-F1 | (ii) 正解数 | (ii) C |
|---|---|---|---|---|---|---|---|---|
| 0 | 0.1429 | 0.1190 | 3 / 21 | 0.3594 | 0.1429 | 0.0698 | 3 / 21 | 0.0001 |
| 1 | 0.1429 | 0.0952 | 3 / 21 | 10000 | 0.1429 | 0.0754 | 3 / 21 | 0.000774 |
| 2 | 0.0952 | 0.0437 | 2 / 21 | 0.0001 | 0.0476 | 0.0238 | 1 / 21 | 0.0001 |
| 3 | 0.1429 | 0.0984 | 3 / 21 | 0.005995 | 0.1429 | 0.1190 | 3 / 21 | 10000 |
| 4 | 0.2381 | 0.2095 | 5 / 21 | 10000 | 0.2381 | 0.1460 | 5 / 21 | 10000 |

選ばれた C は fold の間で C grid の両端を含めて大きく変わりました（記述）。

## 3. 特徴の記述（ラベルを使わない QC）

- 105 人すべてで 18 clip。座標はすべて整数値（12 mm の格子の上）で、(i) の範囲の外の座標はありませんでした。
- 被験者あたりの空の cell（216 個中）: (i) 60〜108（中央値 79）、(ii) 42〜71（中央値 59）。
- 被験者の並びは、凍結済みの cohort の並びと一致しました。

## 4. 解釈の範囲

- `f1` は「frame の中での相対的な値の、空間の pattern」で、生の信号強度ではありません（仕様の 4）。
- 低い BAcc は、入力に study の情報がないことを意味しません（set 2 の読み方は一方向です）。この 648 次元の要約と、この probe では、study がほとんど読めなかったという記述にとどめます。

## 5. 逸脱と再実行

- 仕様からの逸脱: なし。
- 再実行: なし（特徴の計算 1 回、probe 1 回）。
