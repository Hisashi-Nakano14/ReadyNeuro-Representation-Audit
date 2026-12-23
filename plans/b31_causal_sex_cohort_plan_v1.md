# Sex を男女同数にそろえた causal cohort：metadata のみの feasibility（v1）

- 作成日: 2026-11-27
- 生成スクリプト: `scripts/b31_causal_sex_cohort_feasibility.py`
- 出力: subject 単位の表 `b31_causal_sex_cohort_feasibility_v1.csv`（208 行）と、集計 `b31_causal_sex_cohort_feasibility_v1.json`
- 規則は指示書 v2 の F のとおりで、集計の前に commit しました（`7019fca`）。raw の追加 download も model output も使っていません。

## 判定: `SEX-BALANCED CAUSAL COHORT = NO-GO`

| tier | 1 study に必要な人数 | eligible study 数 | 必要な study 数 | 満たすか | 採用した場合の人数 | eligible な study |
|---|---|---:|---:|---|---:|---|
| A+ | 女性 10・男性 10 | 2 | 12 | いいえ | 40 | ds004169, ds007522 |
| A | 女性 5・男性 5 | 3 | 8 | いいえ | 30 | ds004169, ds004856, ds007522 |
| B | 女性 4・男性 4 | 4 | 10 | いいえ | 32 | ds000201, ds004169, ds004856, ds007522 |

どの tier も規則を満たしません。指示書どおり、**条件はこれ以上緩めません**。fold の CSV も作りません。

## 候補の作り方と除外

対象は、21 の resting-state study に属する b31 held-out subject 208 人です。次の条件で絞り込みました。

1. b31 の holdout であること
2. plain rest の run が listed されていること
3. sex が binary（M / F）であること
4. known な training 側の person overlap がないこと（C2 で確認）
5. ds005405 ではないこと（21 study に含まれないので該当なし）

| 除外の理由（重複あり） | 人数 |
|---|---:|
| sex が unknown または binary でない | 32 |
| plain rest の run が listed されていない | 7 |
| known な training 側の person overlap（ds005713 の `sub-029fu`、`sub-080`） | 2 |
| **候補として残った人数** | **168** |

候補を 1 study あたり女性 5・男性 5 以上確保できるのは、ds004169（女性 19・男性 10）、ds007522（女性 18・男性 10）、ds004856（女性 11・男性 7）だけでした。残りの study は、どちらかの性が 4 人以下です。sex が分からない study（ds006148、ds007286）は 0 人です。

- 順位付け（全 tier で共通）: `SHA256(study_id|subject_id|sex|b31-causal-sex-v1)` の昇順。sex は正規化後の `F` / `M` を使います（設計判断 8）。
- その他の flag（双子・兄弟姉妹、同じ collection、study をまたいだ unknown など）は記録しただけで、除外には使っていません。

## 結論と次の選択肢（実行しない）

- **現在の b31（21 study）からは、causal v1 の cohort を作れません。** そのため、causal v1 は**現時点では実行できません**。
- causal-reliance の plan と config（`b31_causal_reliance_plan_v1.md` と `_config_v1.yaml`）、コード、synthetic test は、cohort に依存しない形で用意しました。
- cohort を得る方法（たとえば b31 以外の held-out の取り方や、別の dataset を使うこと）を検討する場合は、**別途事前に凍結**する必要があります。条件を緩めて作り直すことはしません。
