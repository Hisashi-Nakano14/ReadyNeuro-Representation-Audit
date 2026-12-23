# b31 representation readout と study-decoding probe の事前登録（v1）

- 作成日: 2026-11-27
- 状態: **model の出力がまだ存在しない段階で固定**しました。このファイルを作る過程で、checkpoint の inference、embedding の抽出、classifier の学習、accuracy の計算は一切行っていません（embedding の出力ディレクトリが存在しないことを validator で確認済み）。
- 機械可読な定義の正本は `b31_representation_probe_config_v1.yaml` です。本書と config が食い違う場合は config を優先します。
- 前提: b31 は **subject-disjoint, study-overlapping holdout** として扱い、OOD とは呼びません。

## 0. model 出力がない状態の snapshot

| 項目 | 値 |
|---|---|
| branch | `research/readyneuro-domain-audit`（ローカルのみ。push していない） |
| snapshot の commit | `2512762d1b9298a8561e476471b5373a87bc787e` |
| tag | `b31-primary-v1-pre-model-freeze`（annotated、ローカル） |
| 含めたもの | `scripts/` の研究用スクリプト 6 本と `artifacts/` の 27 ファイル（metadata のみ、計 25 MB） |
| 含めないもの | raw tar、HF cache、embedding、checkpoint |
| upstream のソース | 変更なし（`main` との差分は `src/`、`tests/`、`configs/`、`README.md`、`TRAINING.md`、`pyproject.toml`、`uv.lock` のいずれも 0 件） |

既存の `b31_primary_v1_freeze_summary.md` には commit と tag を**書き込んでいません**。この段階の指示「既存の freeze 成果物を変更しない」を優先し、本書と config の `pre_model_snapshot` に記録しました。

## 1. Primary representation

- encoder の出力は 1 clip あたり `[T=4, N, D=1024]` です。forward はこれまでと同じ設定です（`eval()`、`torch.inference_mode()`、fp16 autocast、`compute_loss=False`、batch size 1、compile なし、`valid` はすべて True）。
- **clip vector（1024 次元）**: 有効な token（T × 有効な N）すべての算術平均、つまり有効な token 全体の global mean pooling です。padding の token は平均に含めません。
- **subject vector**: 事前に凍結した K = 18 個の clip vector の算術平均で、1 subject につき 1024 次元の vector が 1 つです。
- patch 数 N は classifier への入力になりません。N がいくつでも、vector の次元は固定です。
- 計算精度: pooling は float64 で累積し、float32 で保存します。

## 2. 感度分析用の representation（事前定義。結果を見て primary に昇格させることはしない）

| 名前 | clip vector の定義 | 次元 | K |
|---|---|---:|---:|
| A. `mean1024_K16` | primary と同じ global mean pooling | 1024 | 16（凍結済みの K = 16 clip） |
| B. `temporal4096` | 時間 token ごとに有効な N で平均し、`[4,1024]` を時間優先で flatten（index = t·1024 + d） | 4096 | 18 |
| C. `meansd2048` | 有効な `[4, N]` token 全体で、feature ごとの平均と SD（**ddof = 0**）を計算し `[mean, SD]` を連結 | 2048 | 18 |

subject vector は、いずれも K 個の clip vector の算術平均です（C は、clip ごとの mean と SD をそれぞれ平均したもの）。

## 3. Outer CV（固定）

- 5-fold です。study ごとに `SHA256("<study>|<subject>|b31-probe-fold-v1")` の昇順に並べ、順位 0..4 を fold ID とします。
- 各 fold は test 21 人（各 study から 1 人）と train 84 人です。
- `b31_probe_outer_folds_v1.csv`（105 行）は 1 回だけ生成しました。build スクリプトは、内容の異なるファイルへの上書きを拒否します。
- 全 checkpoint、全 representation、全感度分析で同じ fold を使います。

## 4. Primary classifier

- **モデル**: L2 正則化の multinomial logistic regression です。scikit-learn 1.9.1 で次のように指定します。
  `Pipeline([StandardScaler(with_mean=True, with_std=True), LogisticRegression(C, l1_ratio=0.0, solver="lbfgs", max_iter=10000, tol=1e-6, fit_intercept=True, class_weight=None, random_state=0)])`
  - sklearn 1.8 以降は `penalty` が非推奨で、`l1_ratio = 0` が純粋な L2 です。
  - クラスが 3 以上の場合、lbfgs は multinomial loss を最適化します（`multi_class` 引数は削除済み）。
- **scaler**: Pipeline に入っているので、各 fit（outer と inner のどちらでも）の training 行だけで fit されます。test には、その training で fit した scaler を適用するだけです。
- **inner CV**: 4-fold です。outer の training 内で、各 study の 4 人を outer の hash 順のまま並べ、順位 0..3 を inner fold とします（= 残り 4 つの outer fold）。各 inner の validation fold には各 study から 1 人ずつ入ります。`b31_probe_inner_folds_v1.csv` に保存しており、全 checkpoint で共通です。
- **C の grid**: `numpy.logspace(-4, 4, 10)`（1e-4、1e-3.111、…、1e4）
- **C の選択**: 4 つの inner fold での balanced accuracy の平均が最大の C です。差が 1e-12 以内で並んだ場合は、**最も小さい C**（正則化が最も強い）を選びます。選んだ C で outer の training 84 人全体に refit します。
- class_weight は使いません（21 クラスとも 5 人ずつで完全に balanced なため）。
- ConvergenceWarning は記録します。結果を見てから max_iter を変えることはしません。
- CPU スレッドは 8 以下です（`OMP_NUM_THREADS` などを 8 に設定）。

## 5. Metrics

- **primary**: subject 単位の **balanced accuracy**。105 人分の out-of-fold 予測をまとめて計算します。各クラスが 5 人ずつなので、balanced accuracy は accuracy と一致します。
- **secondary**: macro-F1（`zero_division=0`）、通常の accuracy。fold ごとの値も報告します。
- **chance**: 1/21 = 0.047619…
- **OOF の記録**（subject ごと）: study、subject、fold、正解の study、予測した study、21 クラスの確率、選ばれた C。

## 6. 両端の比較（最初の scientific pilot）

- **checkpoint**: `readyneuro-747h/seed42`（sha256 `ad56e8fb…`）と `readyneuro-22373h/seed42`（sha256 `a8d0e57e…`）。どちらも HF revision `42a31cfb…`、step 200000 です。22373h はまだ download していないので、download 時に sha256 を照合します。
- 両者で subject、clip、fold、representation の規則、classifier の family と grid は同一です。
- **primary contrast**: `Delta_dec = BA(22373h) − BA(747h)`（BA = balanced accuracy）
- **CI**: paired で study 層化の subject bootstrap です。各 replicate で、各 study 内の 5 人を復元抽出し、同じ index を両方の checkpoint に使います。予測は固定の OOF 予測です。**10,000 replicates、seed 271828**、percentile 法の 95% CI で、`P(Delta > 0)` も併せて報告します。
- pilot なので、p 値だけで GO / NO-GO を決めません。点推定、CI、study ごとの表を見て判断します。
- 限界: この bootstrap は、fit 済みの probe を固定したまま行います（training のばらつきは再標本化しません）。

## 7. Chance の sanity check（仕様のみ。まだ実行しない）

- subject 単位で、**各 outer fold の中で独立に** study の label を置換します。こうすると、すべての outer fold と inner fold に各クラス 1 人ずつ、全体で各クラス 5 人という構成が保たれます。
- 置換した label で nested CV 全体を実行し直します。primary representation について、各 checkpoint で **200 回**、seed は 314159 です。
- fold ごと・置換ごとの class count を保存します。期待値は balanced accuracy が 1/21 前後に分布することです。

## 8. Embedding の保存方針

- 保存先: `/data1/test/readyneuro/embeddings/b31_primary_v1/<checkpoint>/<shard>.npz`
  - 中身: `block_index[B]`、`mean1024[B,1024]`、`temporal4096[B,4096]`、`meansd2048[B,2048]`（いずれも float32）
  - QC 用に `<shard>.qc.json` も保存します（N、frame 数、dtype、NaN / Inf、min / max / mean / std、checkpoint の sha256、git commit）。
- forward は、subject ごとに K = 18 と K = 16 の block の和集合を、1 block ずつ独立に行います。
- 見積もり: checkpoint あたり約 100 MB（block 約 30 個 × 28 KB × 105 人程度）
- full token の `[4,N,1024]` は恒久保存しません。例外は QA 用で、ds000030、ds000201、ds000221 の rank 1 の subject について K = 18 の clip_index 0 だけを `qa_tokens/` に保存します。解析には使いません。
- subject への集約は別の step で行い、保存した clip vector と凍結済みの clip CSV から再現できるようにします。

## 9. 事前登録の成果物と hash

`b31_representation_probe_config_v1.yaml` の `freeze_hashes_sha256` に記録しています。

| 対象 | sha256 |
|---|---|
| cohort（`b31_primary_v1_final_runs.csv`） | `55e6c847…` |
| K = 18 の clip（`final_clips.csv`） | `7e82f399…` |
| K = 16 の clip | `363bdca2…` |
| freeze checks | `9e72499c…` |
| outer folds | `bac1c2db…` |
| inner folds | `3ead2dff…` |
| probe ライブラリ（`scripts/b31_probe_lib.py`） | `914e3648…` |
| config 自体 | `a2fdca40…` |

関連するコード:

- `scripts/b31_probe_lib.py`: pooling、subject への集約、fold、Pipeline、C の選択、nested CV、metrics、paired bootstrap、permutation。clip の規則は freeze スクリプトの `even_blocks` をそのまま import しています。
- `scripts/b31_probe_plan_build.py`: fold と config の生成（1 回だけ。内容の異なる上書きは拒否）。
- `scripts/b31_probe_plan_validate.py`: 17 チェックすべて PASS。結果は `b31_representation_probe_validation_v1.json` です。
- `research_tests/test_b31_probe_plan.py`: 17 テストすべて PASS（synthetic data と凍結済みの metadata のみを使用）。repo 本体の `tests/` には何も追加していません。
- probe 用の環境: `/data1/test/venvs/b31-probe`（Python 3.14.8、numpy 2.5.5、scikit-learn 1.9.1、scipy 1.18.1、pyyaml 6.0.4、pytest 9.2.0）。repo の `.venv` とは別です。

## 10. Validation（synthetic data のみ）

| 確認したこと | テスト |
|---|---|
| subject の leakage がない（outer の test は inner CV に入らない。outer の refit 5 回はいずれもその fold の行を含まない。inner の fit 60 回はいずれも、ちょうど 2 つの fold を除外している） | `test_inner_folds_*`、`test_nested_cv_no_leakage_and_records` |
| outer の各 fold に各 study 1 人、inner の各 fold に各 study 1 人 | `test_outer_folds_*`、`test_inner_folds_*`、validator |
| scaler は train だけで fit される（test を変換しても `mean_` が変わらない） | `test_scaler_is_fit_on_training_rows_only` |
| pooling の次元が 1024 / 4096 / 2048 で、padding を除外し、時間優先で並び、ddof = 0 | `test_pooling_*`、`test_dimension_does_not_depend_on_patch_count` |
| fold が決定的（入力の順序を変えても同じ） | `test_outer_folds_one_subject_per_study_and_deterministic` |
| 同点の tie-break で最小の C を選ぶ | `test_select_c_tie_breaks_to_smallest` |
| K = 18 / K = 16 の clip 定義が凍結済みの clip CSV と一致（110 人） | `test_clip_rule_matches_frozen_clip_files`、validator |
| permutation 後も各 fold に各クラス 1 人。bootstrap は paired で決定的 | `test_permutation_*`、`test_bootstrap_*` |

## 判定: `REPRESENTATION + PROBE PLAN FREEZE = YES`

checkpoint の inference と accuracy の計算には、まだ進んでいません。
