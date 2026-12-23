# 13 checkpoint の study decodability：解析仕様（v2、freeze 版）

- 作成日: 2026-11-30
- **位置づけ**: pilot（2 checkpoint）の結果を見た後に計画した拡張解析です。**追加する 11 checkpoint の結果を見る前に**仕様を固定します。
- 機械可読版: `b31_decodability_13ckpt_config_v2.yaml`
- 確定事項: `b31_decodability_13ckpt_freeze_amendment_v1.md`。v1（`_plan_v1.md` と `_config_v1.yaml`）は変更せずに残しています。
- freeze: tag `b31-decodability-13ckpt-freeze-v1`
- 研究判断:
  - causal arm は `NO-GO_THIS_DESIGN / CLOSED`
  - ReadyNeuro の中で男女同数の別 cohort を組む案は `HOLD`
  - 13 checkpoint の decodability（記述的な解析）は `GO`
- 前提: b31 は **subject-disjoint, study-overlapping holdout** として扱います。scale については `public checkpoint comparison` に限定し、「pretraining の scale によって変化する」とは主張しません。

## 仕様（v1 から変わらない部分）

- **checkpoint**: ReadyNeuro の 13 個（6 scale。seed は 747h〜11837h が各 2 個、22373h が 3 個）
- **pilot の 2 つ**: 既存の embedding と凍結済みの結果（tag `b31-probe-results-v1`）をそのまま使い、抽出も計算もやり直しません。
- **cohort**: b31 の同じ 105 人（21 study × 5 人）、21 study のラベル
- **representation**: primary は mean1024_K18、sensitivity は mean1024_K16、temporal4096_K18、meansd2048_K18
- **抽出**: pilot の `main()` を変更しないまま呼びます（`scripts/b31_extract_13ckpt_v2.py`）。**GPU 1 だけを使い、checkpoint を順に**処理します。decode の共有はしません。
- **probe**: pilot と完全に同じです（凍結済みの fold、StandardScaler、同じ logistic regression、同じ C の grid、audited nested CV）。
- **指標**: balanced accuracy（主）、macro-F1、accuracy、fold ごとの値、正解数。OOF 予測を保存します。
- **実行は各 checkpoint 1 回だけ**です。結果を見た後に仕様を変えたり、やり直したりはしません。

## 統計（amendment 1.2）

- 新しい bootstrap は行いません。
- permutation は primary だけに行い、pilot と同じ置換列（200 回、seed 314159）を 13 checkpoint で共有します。sensitivity には行いません。
- scale ごとの記述値は seed の算術平均です。これは scale の傾向についての推論には使いません。

## 要約と読み方（amendment 1.3。v1 のラベルは廃止）

- `m_s`（scale ごとの seed の平均）、`r_s`、`r`（`r_s` の最大）、`D`（`m_s` の最大 − 最小）を、**記述値として**報告します。
- 残す規則は 1 つだけです。`D < 0.095238` または `D <= r` の場合は `checkpoint differences not resolved at this sample size` と書き、checkpoint 間の差を強調しません。それ以外の場合はラベルを付けず、数値だけを書きます。
- checkpoint 間の差には「significant」「material」という語を使いません。
- 記述として出すもの:
  - 13 個の BA、`m_s`、`r_s`、`D`、`r`
  - scale の順位と `m_s` の Spearman 相関（記述だけ。scale の傾向についての推論には使わない）
  - exposure の表を並べて示す（model 化はしない）
  - sensitivity の 3 つでも同じ要約
- **表現の制限**: 「scale の効果」「scale によって変化した」とは書かず、「公開 checkpoint の間で」と書きます。causal reliance、scanner の効果、site の効果とは解釈しません。

## post-hoc baseline（amendment 1.4）

- 設計書の D4 の規則を 13 checkpoint のそれぞれに当てはめます（閾値 0.095238）。
- この materiality のラベルは、baseline との比較（pretrained と simple-statistics、pretrained と random-init）だけに使い、checkpoint 間の差には使いません。
- 詳細は `b31_decodability_posthoc_baseline_plan_v2.md` にあります。

## A 単独で論文にするかの事前規則（amendment 1.5。v1 の (a)/(b) は廃止）

- `materially above random-init baseline` となる checkpoint が **13 個中 7 未満**なら、`A-ALONE MANUSCRIPT = NO-GO` とします。
- それ以外の場合は `MANUSCRIPT CANDIDATE — requires scientific review` とします（自動的に GO にはしません）。
- この規則に使わないもの: simple-statistics の結果、exposure と結果の関係、checkpoint 間の差。
- known-person-disjoint sensitivity が主要な解釈と明確に矛盾する場合は、自動的に GO にはしません。
- 結果を見た後で、この規則を変えることはしません。

## known-person-disjoint sensitivity（amendment 1.2）

- ds005713 を除いた 20 study × 5 人 = 100 人で、凍結済みの fold から ds005713 の行を除いたものを使います。primary の representation だけで、permutation はしません。**13 checkpoint すべて**で行います。
- これは post-hoc の sensitivity であり、study をまたいだ person overlap をすべて排除できたとは主張しません。

## 限界（amendment 1.6）

- ds004169 には双子・兄弟姉妹がいます（`family_id`）。血縁者は除外していません（既知の血縁関係）。
- D2 の特徴は、前処理済みの encoder 入力の、決まった規則による 0 埋め（padding）を含んでいます。
