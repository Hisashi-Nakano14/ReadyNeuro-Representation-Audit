# Downstream target の採否基準 v1（metadata だけで判定する選択ルール）

- 作成日: 2026-11-27
- 機械可読版の正本: `b31_downstream_target_acceptance_criteria_v1.yaml`

## 経緯の開示

- この基準は、2026-11-27 のユーザー指示をそのまま書き写したものです。
- ただし、feasibility audit（`b31_downstream_target_feasibility_v1.*`）の計算と結果の報告は、**この基準を書く前にすでに終わっていました**。そのため、本基準は audit の値を見ずに決めたものではありません。
- 閾値は 1 つも変更していません。
- 指示の中で決まっていなかったのは age の SD の ddof だけです。これを **ddof = 1**（標本 SD）に固定しました。ddof の選び方で判定が変わるかどうかは、判定結果のファイル（`b31_downstream_target_acceptance_result_v1.json`）に別途記録します。

## 対象

凍結済みの primary cohort（21 study / 105 subjects）。値は `b31_downstream_target_feasibility_v1.csv` の primary の行から取ります。

- sex: `sex_normalised` が M または F のものだけを有効とします。unknown、other、ambiguous、意味の記載がないコードは binary に変換しません。
- age: `age_years_continuous` のみを使います。年齢 bin、年齢 group、撮像時ではない別の出来事の時点の年齢は欠損として扱います。

## 共通の基準（すべて満たした場合に PASS）

1. 全体の欠損率（105 人中）が 10% 以下
2. eligible study では、target が欠損していない subject が 4 人以上
3. eligible study の中での欠損率が 20% 以下
4. eligible study が 21 中 12 以上
5. eligible study の欠損していない subject の合計が 50 人以上

## sex に追加する条件

各 eligible study で、両方の class が存在し、それぞれ 2 人以上いること（4 人なら 2:2、5 人なら 2:3 または 3:2）。

## age に追加する条件

- 年齢を連続値の年（years）として扱えること。bin しかない study は eligible にしません。
- 各 eligible study の中で、年齢の SD が 2.0 年以上であること。SD は欠損していない subject だけで、ddof = 1 で計算します。

## target の選び方

| 結果 | 決定 |
|---|---|
| sex と age がどちらも PASS | primary = sex、secondary = age |
| sex だけ PASS | primary = sex |
| age だけ PASS | primary = age |
| どちらも FAIL | 現在の 105 人の cohort では causal-reliance の target を採用しない。b31 cohort の拡大は自動では始めず、別途事前に凍結してから検討する |
