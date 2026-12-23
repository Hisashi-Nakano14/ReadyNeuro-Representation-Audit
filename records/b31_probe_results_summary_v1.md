# b31 study-decoding pilot v1：結果（事前登録どおり）

- 作成日: 2026-11-27
- 解析仕様: `b31_representation_probe_plan_v1.md` と `b31_representation_probe_config_v1.yaml`（sha256 `a2fdca40…`、git tag `b31-representation-probe-plan-v1`）
- 実行スクリプト: `scripts/b31_run_probe.py`（実行前に commit `47d9420` で固定。判定ルールもこの commit に含まれる）
- 実行は 1 回だけです。所要 1,735 秒、scikit-learn 1.9.1。
- 結果を見た後に、pooling、fold、C の grid、classifier、metric は**一切変更していません**。
- 前提: b31 は **subject-disjoint, study-overlapping holdout** として扱います。ここで言えるのは **study/provenance decodability** だけです。causal reliance、OOD での劣化、scanner effect、site effect とは呼びません。

## 判定: `PRIMARY DECODABILITY PILOT = PASS`

判定ルールは、結果が出る前に `b31_run_probe.py` の docstring に書いて固定しました。

| 判定の要素 | 結果 |
|---|---|
| integrity と leakage | 36 チェックすべて PASS。8 回の nested CV それぞれ 205 fit すべてで、outer の test 行はどの fit にも含まれない（scaler と C の選択を含む）。refit は 84 行ちょうど |
| permutation null の中心 | 747h は 0.0439、22373h は 0.0455。どちらも chance 0.0476 ± 0.02 の範囲内 |
| chance を超えるか | 両 checkpoint とも、observed が自分の permutation null の 95 パーセンタイル（0.0857）を大きく上回る |
| Delta_dec の符号の一致 | primary と 3 つの sensitivity で、すべて負 |

PASS は「両 checkpoint で study/provenance decodability が chance を大きく上回り、checkpoint 間の差の向きが primary と sensitivity で一致した」ことを記述的に示すだけです。スケーリングの効果を主張するものではありません。

## 1. Primary（mean1024_K18、21 study × 5 subjects、105 人）

| checkpoint | balanced accuracy | macro-F1 | accuracy | 正解数 |
|---|---:|---:|---:|---:|
| readyneuro-747h/seed42 | **0.9429** | 0.9425 | 0.9429 | 99 / 105 |
| readyneuro-22373h/seed42 | **0.8952** | 0.8946 | 0.8952 | 94 / 105 |

- chance accuracy は 1/21 = 0.0476 です。
- 各クラスが 5 人ずつなので、balanced accuracy と accuracy は同じ値になります。

**outer fold ごとの balanced accuracy**（各 fold は 21 人）

| checkpoint | fold 0 | fold 1 | fold 2 | fold 3 | fold 4 |
|---|---:|---:|---:|---:|---:|
| 747h | 0.952 | 0.952 | 0.905 | 0.952 | 0.952 |
| 22373h | 0.905 | 0.952 | 0.857 | 0.810 | 0.952 |

**選ばれた C**（outer fold 0〜4）

| checkpoint | 選ばれた C |
|---|---|
| 747h | 5.99e-3、1.29e3、4.64e-2、2.15e1、4.64e-2 |
| 22373h | 1e-4、5.99e-3、5.99e-3、5.99e-3、2.78 |

C は fold ごとに 1e-4〜1.3e3 と大きくばらつきます。inner CV の balanced accuracy が C に対して平坦なためと考えられます。事前登録どおり、同点なら最小の C を選んでいます。ConvergenceWarning は全 fit で 0 件でした。

**Primary contrast**

- Delta_dec = BA(22373h) − BA(747h) = **−0.0476**（正解数で −5/105）
- paired、study 層化の subject bootstrap（10,000 replicates、seed 271828、percentile 法）による **95% CI は [−0.0857, −0.0190]**
- 正の Delta が出た replicate の割合は 0.000
- この bootstrap は、fit 済みの probe を固定したまま行っています。probe を学習し直したときのばらつきは含みません。

## 2. 事前指定の sensitivity（primary には昇格させない）

| representation | 747h の BA | 22373h の BA | Delta_dec | 95% CI | P(Delta > 0) |
|---|---:|---:|---:|---|---:|
| mean1024_K16 | 0.9333 | 0.8952 | −0.0381 | [−0.0667, −0.0095] | 0.000 |
| temporal4096_K18 | 0.9524 | 0.9048 | −0.0476 | [−0.0857, −0.0190] | 0.000 |
| meansd2048_K18 | 0.9143 | 0.8952 | −0.0190 | [−0.0571, +0.0190] | 0.130 |

- macro-F1、accuracy、fold ごとの値、選ばれた C は `b31_probe_sensitivity_results_v1.json` にあります。
- 3 つとも向きは primary と同じ（22373h の方が低い）です。meansd2048 だけ CI が 0 をまたいでいます。

## 3. Permutation による sanity check（主な結論には使わない）

- 方法: primary の representation について、各 outer fold の中で subject 単位に label を置換しました。各 checkpoint で 200 回、seed は 314159 で、両 checkpoint に同じ置換列を使っています。置換のたびに nested CV を最初からやり直しました。
- class count の確認: 200 回すべてで、全体で各クラス 5 人、各 outer fold で 21 クラスがそろっていました。真の label と同一になった置換は 0 回です。

| checkpoint | observed BA | null の平均（SD） | null の 95 パーセンタイル | null の最大値 | observed 以上だった回数 | (count+1)/(n+1) |
|---|---:|---:|---:|---:|---:|---:|
| 747h | 0.9429 | 0.0439（0.0256） | 0.0857 | 0.1238 | 0 / 200 | 0.0050 |
| 22373h | 0.8952 | 0.0455（0.0254） | 0.0857 | 0.1429 | 0 / 200 | 0.0050 |

null は chance の周りに分布しており、pipeline に偏りは見られません。p 値は、置換回数（200 回）で決まる下限の値です。

## 4. 解釈の範囲

- 両方の checkpoint の frozen encoder から、平均 pooling した subject の表現だけで、21 study をほぼ識別できました（BA 0.90〜0.94）。これは **study/provenance decodability が高い**ことを示します。
- この pilot（seed42 の両端 2 checkpoint、105 人）では、**22373h の方が 747h より decodability がわずかに低い**結果でした（primary の差は −4.8 ポイントで、CI は 0 を含まない）。ただし、次の点に注意が必要です。
  - 差は正解数で 5 人分です。
  - seed は 1 つずつしか見ていません。
  - bootstrap は probe の学習のばらつきを含みません。
  - C の選択が fold ごとに不安定です。
  - b31 の study は training に含まれており、study ごとの exposure は scale によって変わります（共変量として未調整）。
- そのため、「scaling によって provenance 情報が減る」という一般化はまだできません。causal reliance、scanner、site、OOD といった解釈もしていません。
- study ごとの事後的な探索や、PCA / t-SNE / UMAP は行っていません。

## 5. 確認した checksum（解析は再実行していない）

- 結果ファイル 5 つ（primary、OOF、sensitivity、permutation、bootstrap の分布）の sha256 は、すべて実行ログ `b31_probe_run_log_v1.json` の `output_sha256` と一致しました。
- embedding の manifest に載っている 438 ファイルは、すべて sha256 が一致しました。
- checkpoint 2 つの sha256 は、事前登録値と一致しました。
- raw tar 110 本は、sha256 が freeze 時の記録と一致し、すべて read-only のままです。`.part` ファイルは 0 件です。
- config（`a2fdca40…`）と `b31_probe_lib.py`（`914e3648…`）は、事前登録時のまま変わっていません。git で管理しているファイルにも変更はありません。

## 成果物

| ファイル | 内容 |
|---|---|
| `artifacts/b31_probe_results_primary_v1.json` | primary の結果（`13779cdb…`） |
| `artifacts/b31_probe_oof_predictions_v1.csv` | OOF 予測（`d46c7d78…`）。2 checkpoint × 4 representation × 105 人 = 840 行。正解の study、予測した study、21 クラスの確率、outer fold、選ばれた C を含む |
| `artifacts/b31_probe_sensitivity_results_v1.json` | sensitivity の結果（`f3974764…`） |
| `artifacts/b31_probe_permutation_results_v1.json` | permutation の結果（`b2666ae5…`） |
| `artifacts/b31_probe_bootstrap_distributions_v1.npz` | bootstrap の Delta の分布、4 つの representation 分（`03888356…`） |
| `artifacts/b31_probe_run_log_v1.json` | 実行ログ。integrity チェック、leakage 監査、判定の入力、出力ファイルの sha256 |
| `artifacts/b31_probe_results_summary_v1.md` | 本書 |
