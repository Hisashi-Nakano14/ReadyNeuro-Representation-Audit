# b31 causal-reliance の plan（v1、下書き。freeze の判断は本人の確認後）

- 作成日: 2026-11-27
- 機械可読版: `b31_causal_reliance_config_v1.yaml`
- コード: `scripts/b31_causal_lib.py`（synthetic test は `research_tests/test_b31_causal_design.py` で、23 件が PASS、torch 環境で追加の 4 件が PASS）
- **現状**: sex を男女同数にそろえた causal cohort が **NO-GO** なので（`b31_causal_sex_cohort_plan_v1.md`）、この plan は**現在の b31 では実行できません**。cohort が得られた場合に使う設計として用意しています。

## E. target

- v1 の target は sex だけです。age は使いません（欠損が多く、study による説明率が高いため）。age を使う場合は、別の version として凍結します。

## G. 答える問い（範囲の限定）

`frozen CortexMAE representation 上で学習した線形の sex predictor が、線形に識別できる study/provenance 成分にどの程度依存しているか`

- この問いは、**study と sex が設計上独立な cohort**（各 study で男女同数）についてのものです。この cohort では、predictor が study を近道として使う理由が設計上ありません。測っているのは「sex predictor の重みと study の部分空間の重なり」であり、study と sex が相関するデータで生じる shortcut への依存の大きさではありません。
- 依存が material でなかった場合に言えるのは「男女同数の cohort では依存が小さい」までです。「CortexMAE の表現は provenance に対して頑健である」とは言いません。
- CortexMAE 本体が study に因果的に依存している、scanner effect、site の因果効果、生物学的な因果効果、のいずれも主張しません。

## H. primary：fixed-head causal reliance

- 各 outer fold で、training subject だけを使い、(1) 元の Z で sex predictor `f_Y` を学習し、(2) 元の Z と study label で study eraser `E_study` を学習します。
- test では `f_Y(Z_test)` と `f_Y(E_study(Z_test))` を比べます。`f_Y` は**学習し直しません**。
- `f_Y` の仕様:
  - StandardScaler（outer training で fit）と L2 logistic regression
  - C の grid は primary の probe と同じ
  - C は inner CV の log loss が最小のものを選びます。inner CV の fold は残りの outer fold で、study × sex で層別されます。同点なら最小の C を選びます（設計判断 15、16）。
  - test subject は、scaler の fit にも C の選択にも使いません（test 済み）。
- erased representation で学習し直す解析は、Q の `recoverability after study-information erasure` として secondary に分けます。コード上も別の関数です（test 済み）。

## I. downstream predictor の floor gate

- OOF 予測で、pooled の balanced accuracy が 0.60 以上、**かつ** study ごとの balanced accuracy の単純平均が 0.60 以上であることを条件にします。
- 満たさない場合は `DOWNSTREAM SEX SIGNAL FLOOR = FAIL` とし、reliance の estimand は計算も解釈もしません。

## J. n < p での LEACE

- outer training subject だけを使い、中心化も training だけで行います。Σ_XX は Ledoit–Wolf、計算は float64、study label は one-hot です。test の study label は使いません。
- test には、training で fit した同じアフィン変換を適用するだけです。
- PCA で次元を選ぶことはしません。固有値の下限は `1e-8 ×（最大固有値）` です。数値上の rank と condition number を保存します。
- unit test 3 件はすべて PASS しました。
  1. n > p で経験共分散を使ったとき、参照実装（scipy の sqrtm と pinv）と一致する
  2. Ledoit–Wolf を使ったとき、fit したデータ上で、消去後の特徴と one-hot の交差共分散がほぼ 0（< 1e-8）になる
  3. 結果が決定的である

## K. cross-fitting

eraser の fit、predictor の fit、hyperparameter の選択は、すべて outer training の中だけで行います。test は outer の held-out subject だけです。test subject の study label を変えても結果が変わらないことを test で確認しました。

## L. Y で層別した pseudo-study control（primary control）

- outer training の中で、**sex の層ごとに** study label を置換し、同じ LEACE を fit します。
- 1 fold あたり 100 回で、seed は `SeedSequence([424242, fold, index])` から決まります。control の効果は 100 回の平均です。

## M. 変化量と rank をそろえた random control（secondary control）

- LEACE と同じ rank の部分空間を、白色化した training の行空間から Haar 分布で一様に選び、除去します。
- training subject での RMS の L2 移動量が LEACE と一致するように scale を決めます。1 fold あたり 100 回で、seed は 515151 です。
- **scale は上限なし**とし、scale が 1 を超えたものには flag を付けます。synthetic data（n = 84、p = 1024）では、scale はすべて 1 を超えました（中央値 2.09）。scale を 1 に抑えた版は記述用にだけ計算します（設計判断 14）。

## N. primary の estimand と判定規則

- `Delta_study = Loss(f_Y(E_study(Z)), Y) − Loss(f_Y(Z), Y)`（loss は log loss、test subject ごと）
- `Excess_reliance = Delta_study − mean(Delta_pseudo)`
- pooled の値と、study ごとの値の単純平均の両方を報告します。
- secondary として、BA の変化、正解 class の予測確率の変化、random control で調整した効果も報告します。
- **判定には符号を使わず、大きさで読みます**（男女同数の cohort では、Delta が正の方向に偏るため）。
  - `S0 = ln 2 − L0`（L0 は元の head の pooled OOF log loss）
  - `S0 <= 0` のとき → `LOG-LOSS SKILL = ABSENT`（数値は報告するが解釈しない）
  - pooled の `Excess/S0` が 0.50 以上、**かつ** study 平均の `Excess/S0` が 0.50 以上 → `material fixed-head reliance on the study component`
  - それ以外 → `no material reliance at this sample size`
  - random control で調整した効果にも同じ 0.50 の規則を当てはめ、結果が食い違う場合は `control-dependent` とします。
  - O が INCOMPLETE のとき、`material` は下限として報告し、`no material` は `inconclusive due to incomplete removal` とします。
  - R の CI は判定に使いません。
- すべての分岐を synthetic test で確認しました。

## O. removal completeness gate（v2 の方法）

1. 各 fold で、その fold を含まずに fit した eraser で消去し、**out-of-fold で消去した特徴**を作ります。
2. その特徴を全 fold 分まとめ、新しい linear study probe を同じ fold 構造で交差検証します。eraser は fit し直しません。C は probe の training 側で選びます（設計判断 17）。
3. 次の両方を満たせば COMPLETE、満たさなければ `REMOVAL COMPLETENESS = INCOMPLETE` です。
   - held-out の study BAcc が `1/n_studies + 0.05` 以下
   - permutation null（100 回、seed 626262、fold × sex の層の中で置換、特徴は固定）の 95 パーセンタイル以下
- 陽性対照（synthetic）:
  - 消去していない特徴 → INCOMPLETE
  - study の差の一部の rank だけを消去 → INCOMPLETE
  - n ≫ p で消去が効く場合 → COMPLETE
- 元の方法（消去後の outer training で probe を fit する方法）は、同じ synthetic data で BA 0.1667（chance と同じ）を返しました。この方法を使わない根拠として記録しています（`artifacts/b31_synthetic_naive_completeness_record_v1.txt`）。
- **限界**: probe の training 側の特徴を作った eraser は、probe の test 側の subject を fit に含んでいます。そのため、残っている study 情報を過小に見積もる可能性があります。

## P. off-manifold の QC（記述のみ）

L2 移動量、相対 L2 移動量、消去前後のノルム、Mahalanobis 距離（training の Ledoit–Wolf 共分散に対して）、最近傍距離を記録し、study LEACE、pseudo-study control、random control の分布で比べます。除外の閾値は設けません。

## Q. recoverability after erasure

secondary だけです。fixed-head の結論を置き換えません。

## R. CI

study cluster bootstrap（10,000 回、seed 161803）による、条件付きの記述的な CI です。pretrained の seed、eraser の fit し直し、学習パイプライン全体の不確実性は含みません。study 数が少ない場合（20 未満が目安）は CI が狭くなりやすいので、記述としてだけ報告し、判定には使いません。

## S. checkpoint

最初の pilot は 747h/seed42 と 22373h/seed42 だけです。6 scale や複数 seed への拡張は、この pilot の後に別途凍結します。

## U. 長時間ジョブの方針（今回はどれも実行しない）

| 本番の script | 推定所要時間 | CPU / GPU / RAM | 出力先 / log の出力先 | 再開 | 失敗したとき |
|---|---|---|---|---|---|
| `scripts/b31_run_posthoc_baselines.py d1` | 1 分未満 | CPU 1 | `artifacts/b31_baseline_d1_v1.json` / 標準出力 | 全体をやり直す | もう一度実行する |
| `scripts/b31_run_posthoc_baselines.py d2` | 約 1 時間（**1 時間を超える可能性あり**） | CPU 8、RAM 16 GB 未満 | `/data1/test/readyneuro/baselines/b31_primary_v1/simple_stats/` / `logs/` | subject ごとに skip | 同じコマンドで再開 |
| `scripts/b31_run_posthoc_baselines.py d3` | **1〜1.5 時間（1 時間超）** | GPU 1 基（約 8 GB）、CPU 8 | `/data1/test/readyneuro/embeddings/b31_primary_v1/random-init/` / `logs/` | subject ごとに skip | 同じコマンドで再開 |
| `scripts/b31_run_causal_reliance.py`（cohort が得られた場合。例: Tier A+ で 240 人程度） | LEACE と control（5 fold × 201 回 × 2 checkpoint）で約 20 分、completeness（probe の CV を 101 回 × 2）で約 2〜3 時間。合計で**1 時間超、3 時間に近い** | CPU 8、RAM 8 GB 程度 | `/data1/test/readyneuro/causal/b31_v1/` / `logs/` | fold・checkpoint 単位で skip | 同じコマンドで再開 |

各 script は、`--i-am-the-user-starting-a-long-job` を付けない限り実行を拒否します。causal の runner は、さらに cohort の decision が NO-GO の間は拒否します。

本人が後日、ターミナルから実行するコマンド（**今回は実行しない**）:

```sh
mkdir -p /data1/test/readyneuro/logs
tmux new-session -d -s b31_baselines \
 'cd /home/test/CortexMAE-ReadyNeuro && export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES=1 && \
  for step in d1 d2 d3; do .venv/bin/python scripts/b31_run_posthoc_baselines.py $step --i-am-the-user-starting-a-long-job \
   2>&1 | tee -a /data1/test/readyneuro/logs/b31_baselines_$(date +%Y%m%d).log; done'
# 確認: tmux attach -t b31_baselines   （Ctrl-b d で detach）
# 終了: tmux has-session -t b31_baselines 2>/dev/null || echo finished
```

probe の部分（scikit-learn）は、runner から `/data1/test/venvs/b31-probe/bin/python` の別プロセスとして呼び出します。causal の runner は、cohort が決まり、config を凍結した後にだけ、同じ形で実行します。
