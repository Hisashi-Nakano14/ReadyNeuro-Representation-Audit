# 105 人 cohort の target feasibility の close-out（v1）

- 作成日: 2026-11-27
- 機械可読版: `b31_target_feasibility_closeout_v1.json`

## 結論

凍結済みの primary cohort（21 study × 5 人 = 105 人）について、次のとおり close します。

| 項目 | 判定 |
|---|---|
| sex | **FAIL**（全体の欠損率 13.3%、eligible study 9、eligible subjects 44） |
| age | **FAIL**（全体の欠損率 27.6%。eligible study 12、eligible subjects 59 は基準を満たす） |
| causal-reliance の target | **採用しない** |

## 判定ルールの位置づけ

この判定に使った acceptance criteria（`b31_downstream_target_acceptance_criteria_v1.*`）は、feasibility audit の結果を報告した**後に**ユーザーから示され、固定されたものです。したがって「事前登録」や「結果を見る前に固定」とは記載しません。正確には次のとおりです。

`post-hoc target acceptance rule, applied without changing the prespecified numeric thresholds after they were supplied`

数値の閾値は、示されたまま一切変更していません。指示の中で決まっていなかった age の SD の ddof は、1 に固定しました。ddof = 0 にしても判定は変わりません。

## 補足

- age が FAIL になったのは、全体の欠損率だけが理由です。この cohort では、基準を変えて判定し直すことはしません。
- この判定は、前回の推奨（`b31_downstream_target_feasibility_summary_v1.md` の「primary は sex、secondary は age」）を置き換えます。
- 既存の artifact は変更していません。
