# 別の母集団についての metadata 集計（v1。採否の判定はしない）

- 作成日: 2026-11-30
- 記録上のラベル: **`Alternative causal cohort exploration: metadata-only GO / real analysis HOLD`**
- 生成スクリプト: `scripts/b31_alternative_pool_feasibility.py`
- 出力: study ごとの表 `b31_alternative_pool_feasibility_v1.csv`、集計 `b31_alternative_pool_feasibility_v1.json`、pretraining に含まれる study の一覧 `b31_pretraining_study_list_v1.csv`
- これは**設計のための情報で、結果ではありません**。採否の基準は、再設計する場合に v3 で別途固定します。model output は使っていません。画像も取得していません。

## 再設計する場合の優先順位

1. pretraining で使われていない、独立した resting-state の cohort
2. ReadyNeuro の前処理に載せられる外部の cohort
3. pretraining 側の被験者（最後の選択肢）

CC が今回集計したのは、ReadyNeuro の内側にある母集団（下の P1〜P3）だけです。外部の cohort の候補探しはしていません。

## 適格の条件と、sex の判定方法

- **適格の条件**: 設計書の F と同じです（plain rest の run が listed されている、binary sex が metadata で明確、known な person overlap がない、ds005405 ではない）。変えたのは母集団の定義だけです。
- **withdrawn な study は除外**しました（公開 bucket にないため）。
- **sex の判定**:
  - 21 study: これまでどおり、participants ファイルと、participants.json の Levels を使いました。
  - それ以外の study: OpenNeuro から `participants.tsv` / `participants.json` を取得しました（446 study を試し、532 ファイル、1.67 MB）。manifest の値を優先し、欠けていれば participants.tsv（と Levels）で補いました。participants.tsv が取得できなかった study は、manifest の値だけで判定しています。
- **known person overlap**: 確認済みなのは 21 study（v2 の C2）だけです。それ以外の study は**未確認**で、除外していません。

## B1-1. 母集団ごとの集計（報告の順は P3、P1、P2）

表の値は「適格な study の数 / 総人数（= 適格な study の数 × 2m）」です。m は 1 性別あたりの人数です。

| 母集団 | 定義 | study 数 | sex の metadata あり / なし | 適格な人数 | m=5 | **m=10** | **m=20** | m=40 |
|---|---|---:|---|---:|---|---|---|---|
| **P3** | ReadyNeuro の全 study の holdout（b31）の被験者 | 439 | 276 / 163 | 298 | 3 / 30 | **2 / 40** | **0 / 0** | 0 / 0 |
| **P1** | 21 study の、747h の pretraining 集合（b0）に含まれる被験者 | 21 | 18 / 3 | 128 | 3 / 30 | **1 / 20** | **0 / 0** | 0 / 0 |
| **P2** | ReadyNeuro の resting-state の全 study の、747h の集合に含まれる被験者 | 123 | 82 / 41 | 259 | 3 / 30 | **1 / 20** | **0 / 0** | 0 / 0 |

m = 5 以上で適格になる study は、どの母集団でも ds004169、ds007522、ds004856（P1・P2 では ds004169、ds004856、ds007522）です。m = 10 では、P3 が ds004169 と ds007522、P1・P2 が ds004169 だけです。

**注意点**:

- **P1 と P2 は、model が pretraining で見た被験者です**（nested なので、13 checkpoint すべてが学習で見ています）。未知の被験者についての主張には使えません。
- **人数が少ない構造上の理由**: 747h の集合（b0）も holdout（b31）も、それぞれ 1 batch（約 1,000 人）を約 450 study に分散させています。そのため、1 study あたりの人数がそもそも少なくなります。大きい scale の pretraining 側（b0 以外）は、P1・P2 の定義（13 checkpoint すべてが見た被験者）に当てはまらないので、含めていません。
- **sex の metadata が取得できなかった study**: P2 で 41、P3 で 163 です（manifest にも participants.tsv にも、判定できる値がない）。

## b31 の 21 study の holdout で、性別を問わず適格な人数

現在の 5 人より増やせる余地があるかを見るための表です。判断はしていません。

| study | 人数 | study | 人数 | study | 人数 |
|---|---:|---|---:|---|---:|
| ds000030 | 5 | ds003592 | 6 | ds005613 | 6 |
| ds000201 | 9 | ds004169 | 29 | ds005713 | 3（known overlap の 2 人を除く） |
| ds000221 | 8 | ds004718 | 5 | ds006148 | 10 |
| ds002785 | 8 | ds004856 | 18 | ds006303 | 6 |
| ds002790 | 5 | ds004884 | 5 | ds007286 | 18 |
| ds002843 | 6 | ds005237 | 8 | ds007522 | 28 |
| ds003346 | 5 | ds005270 | 6 | ds008162 | 5 |

合計は 199 人です。現在の primary は 105 人です。人数を増やす解析を行う場合は、別途凍結します（expanded-b31 sensitivity）。

## B1-2. pretraining に含まれる study の一覧（`b31_pretraining_study_list_v1.csv`）

- pretraining（b0〜b30）に含まれる study は **837** あり、そのうち 21 は withdrawn です。
- 列: accession、withdrawn、first-seen scale、747h と 22373h での training 被験者数、resting-state の label の有無、holdout（b31）の被験者数、primary の 21 study に含まれるか
- **rest の label がある study** は 237 です。label の規則で判定しており、label が rest に当てはまらない study は「no rest-labelled run（他の label の課題内容は不明）」としました。

## CC が決めたこと

| # | 決めたこと | 理由 | 他の選択肢 |
|---|---|---|---|
| B1-a | withdrawn な study は母集団から除外した | raw が公開されていないため | 含める（取得できない） |
| B1-b | 21 study 以外の study の participants ファイルを取得した（1.67 MB） | manifest だけでは sex がない study が多いため（P3 の 223 / 439） | manifest だけで集計する |
| B1-c | P2 の「resting-state の study」は、747h の集合に plain rest の被験者が 1 人以上いる study とした | 指示書の P2 の定義（P1 と同じ条件）に合わせたため | rest を含む study すべて（237） |
| B1-d | 21 study 以外の known person overlap は確認していない（除外もしていない） | C2 の確認範囲が 21 study だけだったため | 全 study で確認する |
