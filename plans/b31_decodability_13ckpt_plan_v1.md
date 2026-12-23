# 13 checkpoint の study decodability：解析仕様（v1、freeze 前の下書き）

- 作成日: 2026-11-30
- **位置づけ**: pilot（2 checkpoint）の結果を見た後に計画した拡張解析です。**追加する 11 checkpoint の結果を見る前に**仕様を固定します。
- 機械可読版: `b31_decodability_13ckpt_config_v1.yaml`
- tag `b31-decodability-13ckpt-freeze-v1` は、本人が「freeze してよい」と伝えた後にだけ打ちます。それまでは何も実行しません。
- 前提: b31 は **subject-disjoint, study-overlapping holdout** として扱います。scale-claim gate は未達なので（747h の seed が 2）、表現は「**公開 checkpoint の間の比較**」にとどめます。

## 仕様（指示書 v2 で固定。CC は変更しない）

- **checkpoint**: `b31_checkpoint_inventory_v1.csv` にある ReadyNeuro の 13 個すべて（6 scale。seed は 747h〜11837h が各 2 個、22373h が 3 個）。sha256、revision、file size は config にあります。
- **pilot の 2 つ**（readyneuro-747h/seed42、readyneuro-22373h/seed42）: 既存の embedding と凍結済みの結果（tag `b31-probe-results-v1`）をそのまま使います。抽出も計算もやり直しません。
- **cohort**: 同じ b31 の 105 人（21 study × 5 人）、同じ 21 study のラベル。
- **入力と representation**: pilot と同じ clip の規則（K = 18。sensitivity には K = 16 も使う）。primary は mean1024_K18、sensitivity は mean1024_K16、temporal4096_K18、meansd2048_K18。
- **抽出**: pilot とまったく同じ経路です（`scripts/b31_extract_embeddings.py` の `main()` を、変更しないまま `scripts/b31_extract_13ckpt.py` から呼びます）。decode を共有する方式にはしません。
- **probe**: pilot と完全に同じです（凍結済みの outer / inner fold、StandardScaler、同じ logistic regression、同じ C の grid）。`b31_probe_lib.py` と、pilot の runner（`b31_run_probe.py`）の audited nested CV をそのまま呼びます。
- **指標**: balanced accuracy（主）、macro-F1、accuracy、fold ごとの値、正解数。OOF 予測を保存します。
- **permutation**: pilot と同じ方法と回数です（primary だけ、200 回、seed 314159、pilot と同じ置換の列）。
- **実行は各 checkpoint 1 回だけ**です。結果を見た後に仕様を変えたり、やり直したりはしません。

## 要約と読み方（指示書 v2 で固定）

- `m_s`: scale s での、seed の平均の balanced accuracy
- `r_s`: scale s の中での、seed 間の範囲（最大 − 最小）。`r` はその最大値
- `D`: `m_s` の最大 − 最小
- 閾値は 10 人分 = 0.095238 です。
  - `D >= 0.095238` かつ `D > r` → `material variation across public checkpoints`
  - それ以外 → `no material variation across public checkpoints at this sample size`
- 記述として報告するもの:
  - 13 個の BA の一覧と、scale ごとの `m_s`、`r_s`
  - scale の順位と `m_s` の Spearman 相関（記述だけ。p 値では判定しない）
  - study ごとの exposure（`b31_study_exposure_by_checkpoint_v1.csv`）を並べて示す。exposure と結果の関係を model にすることはしない
  - sensitivity の 3 つの representation についても同じ要約
- **表現の制限**: 「scale の効果」「scale によって変化した」とは書かず、「公開 checkpoint の間で」と書きます。causal reliance、scanner の効果、site の効果とは解釈しません。

## 論文化の判断規則【要確認：実行前に本人が確定する】

提案値は次のとおりです。

- 論文化に進むのは、次のどちらかを満たす場合です。
  - (a) 13 checkpoint の解析が `material variation across public checkpoints`
  - (b) pilot の 2 checkpoint がどちらも `materially above random-init baseline`（設計書の D4 の規則）
- どちらも満たさない場合は、単独の論文にはせず、記録として保存します。
- 判断に**使わないもの**:
  - simple-statistics baseline の結果（D4 で「pretrained を下回る場合は解釈しない」と決めているため）
  - exposure と結果の関係（解析を事前に決めていないため）

## あわせて行う解析（config に記載）

- **known-person-disjoint sensitivity**: ds005713 を除いた 20 study × 5 人。凍結済みの fold から ds005713 の行を除くだけで、chance は 1/20 です。primary の representation だけで、permutation はしません。**13 checkpoint すべてで行う**ことにしました（CC の判断。本人の確認が必要です）。
- **post-hoc baseline**（設計書の D1〜D4）: 比べるのは pilot の 2 checkpoint です。random-init の抽出は、seed ごとに pilot の経路で行います（decode は共有しない。設計判断 21 を置き換え）。

## 仕様に書けなかった点、あいまいだった点（CC が決めたことを含む）

1. **13 checkpoint の bootstrap**: 指示書に指定がないので、行いません。pilot の paired bootstrap は、pilot の対比（22373h と 747h）にだけ残ります。
2. **sensitivity の permutation**: pilot では primary だけだったので、13 checkpoint でも primary だけにしました。
3. **sensitivity の要約**: 「同じ要約」を、`m_s`、`r_s`、`D` に加えて同じ閾値によるラベルまで含むものと解釈しました（記述として扱います）。
4. **747h の `m_s`**: 凍結済みの seed42 と、新しい seed43 の平均になります（22373h では seed42 と新しい seed43、seed44 の平均）。
5. **known-person-disjoint sensitivity を 13 checkpoint すべてで行うか、pilot の 2 つだけにするか**は、指示書の 0.3 からは確定できませんでした。13 すべてを提案します（本人の確認が必要です）。
6. **Spearman 相関**の入力は、scale の順位（1〜6）と `m_s` の 6 点です。同じ値がある場合は平均順位を使います。
7. **論文化の判断規則**の (a) と (b) は、どちらも【要確認】です。
