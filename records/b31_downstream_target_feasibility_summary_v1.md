# b31 downstream target feasibility（age / sex、metadata のみ）v1

- 作成日: 2026-11-27
- 生成スクリプト: `scripts/b31_target_feasibility_audit.py`。行単位の表は `b31_downstream_target_feasibility_v1.csv`（同じ 21 study の b31 subject 208 人分。primary の 105 人には印付き）、集計と checks は `b31_downstream_target_feasibility_checks_v1.json` にあります。
- 新しい inference、embedding の読み出し、classifier、LEACE はいずれも実行していません。raw fMRI の追加 download もしていません。
- 前提: b31 は **subject-disjoint, study-overlapping holdout** として扱います。

## 判定: `DOWNSTREAM TARGET FEASIBILITY = PARTIAL`

| | 判定 | 要点 |
|---|---|---|
| **sex** | **primary 候補（条件付きで成立）** | 105 人中 91 人で判明。19/21 study で、study 内に両方の class がいる。study と target がほぼ一致することもない。ただし study あたり 5 人で、4:1 の偏りが多い |
| **age** | **secondary 候補（弱い）** | 連続年齢があるのは 105 人中 76 人、16 study。study だけで年齢の分散の 71% が説明される（η² = 0.71）。study 内の SD の中央値は 5.0 年 |

PARTIAL とした理由は 2 つです。

1. 105 人の cohort では、sex を判定できる subject が 91 人と少なく、study 内の変動も小さいため、reliance を推定するには検出力が限られます。
2. age は study と強く交絡しているため、study 成分を消去したときの効果を、age そのものへの reliance と区別しにくくなります。

同じ 21 study の b31 subject 全員（208 人）まで広げると、sex は 176 人、age は 137 人になります。そのためには、追加で約 47.7 GB の raw の download と embedding の抽出が必要です。

## 1. データソースと正規化のルール（性能を見る前に固定）

- **データソース**:
  1. ReadyNeuro の shard manifest にある `age` と `sex`（corpus が取り込んだ値）
  2. primary shard 内の bundle JSON。105 人全員で manifest と完全に一致しました。
  3. OpenNeuro の `participants.tsv`、`participants.json`、`participants.xlsx`（21 study 分、匿名 HTTPS、計 0.7 MB）。どれも OpenNeuro の現時点の版で、corpus を作った時点の snapshot と同じとは限りません。
- **subject ID の照合**: 基本は完全一致です。label が数字だけで、違いが先頭のゼロの有無だけの場合（例: ds006303 の `sub-23971` と `sub-023971`）は、一対一に対応するときに限って照合し、flag を付けました（6 人）。照合できなかったのは 2 人です（ds005713 の `sub-029fu` と `sub-037fu`。xlsx に follow-up の行がない）。
- **sex の正規化**: m / male → M、f / female → F（大文字小文字は区別しない）。数字のコードは `participants.json` の Levels に記載があるものだけ変換しました（ds003346: 1 = men、2 = women）。それ以外（o、other、n/a、記載のないコード）は unknown のまま推測していません。`gender` という列名だった ds000030 と ds000221 は、列名ごと記録しています。
- **age の正規化**: 「撮像時の年齢（年）」と確認できたものだけを連続値として扱います。
  - ReadyNeuro の age
  - `participants` の `age` 列（Units が years）
  - ds004856 の `AgeMRI_W{k}`（選ばれた session `ses-wave{k}` に合わせる）

  次のものは連続年齢として**扱いません**。
  - ds000201 の `AgeGroup`（Young 20–30 / Old 65–75）
  - ds000221 の `age (5-year bins)`
  - ds004884 の `age_at_stroke`（撮像時ではない）

## 2. Age（primary 105 人）

| study | n | 連続年齢あり | 種類 | min / median / max | study 内 SD |
|---|---:|---:|---|---|---:|
| ds000030 | 5 | 5 | 年 | 21 / 23 / 33 | 4.6 |
| ds000201 | 5 | 0 | **group の bin** | — | — |
| ds000221 | 5 | 0 | **5 歳刻みの bin** | — | — |
| ds002785 | 5 | 4 | 年（0.25 年単位） | 20.5 / 22.5 / 22.8 | 0.9 |
| ds002790 | 5 | 5 | 年（0.25 年単位） | 20.0 / 22.2 / 22.8 | 1.1 |
| ds002843 | 5 | 5 | 年 | 18 / 24 / 33 | 5.3 |
| ds003346 | 5 | 4 | 年 | 25 / 26 / 35 | 4.1 |
| ds003592 | 5 | 5 | 年 | 20 / 21 / 74 | 20.8 |
| ds004169 | 5 | 5 | 年（切り捨て、session 1 時点） | 12 / 19 / 26 | 4.7 |
| ds004718 | 5 | 5 | 年 | 66 / 67 / 69 | 1.2 |
| ds004856 | 5 | 5 | 年（wave に対応） | 23 / 63 / 72 | 20.0 |
| ds004884 | 5 | 0 | **脳卒中時の年齢** | — | — |
| ds005237 | 5 | 5 | 年 | 18.7 / 43.2 / 58.2 | 14.6 |
| ds005270 | 5 | 5 | 年 | 34 / 54 / 81 | 16.7 |
| ds005613 | 5 | 5 | 年 | 19.7 / 22.1 / 29.4 | 3.5 |
| ds005713 | 5 | 3 | 年（xlsx。baseline の行） | 48 / 55 / 61 | 5.3 |
| ds006148 | 5 | 0 | 欠損 | — | — |
| ds006303 | 5 | 5 | 年（session の記載なし） | 10 / 12 / 15 | 1.9 |
| ds007286 | 5 | 0 | 欠損 | — | — |
| ds007522 | 5 | 5 | 年 | 54 / 60 / 77 | 7.7 |
| ds008162 | 5 | 5 | 年 | 23.8 / 31.9 / 65.5 | 14.5 |

- 全体: 76 / 105 人（16 study）。範囲は 10〜81 歳です。**η²（study による年齢分散の説明率）= 0.71**（b31 全体では 0.80）。
- 年齢がほぼ study だけで決まってしまう study: ds002785 と ds002790（SD 約 1 年、20〜23 歳）、ds004718（66〜69 歳）、ds006303（10〜15 歳）。study 内で年齢差がある程度大きいのは、ds003592、ds004856、ds005237、ds005270、ds008162 です。
- **105 人の cohort での評価**: 回帰の target としては一応成立しますが、study と強く交絡しているため弱いです。b31 全体（137 人）に広げても η² が 0.80 と上がり、交絡は解消しません。
- 指摘事項: ds007522 の primary 外の 4 人で、manifest の age と participants の age が 1〜7 歳ずれています（session 別の年齢か baseline の年齢かの違いと推測されますが、未確認）。primary の 5 人では一致しています。

## 3. Sex

| | primary 105 人 | 同じ 21 study の b31 全体 208 人 |
|---|---|---|
| 判明 | **91**（F 49 / M 42）、unknown 14 | 176（F 102 / M 74）、unknown 32 |
| 判明した subject がいる study | 19 / 21 | 19 / 21 |
| study 内に両方の class がいる | **19 / 19** | 19 / 19 |
| 全員 unknown の study | ds006148、ds007286（metadata にない） | 同じ |

- primary の study ごとの内訳（多い方:少ない方）は、3:2 が 8 study、4:1 が 8 study です。残りは ds002785（F3:M1、unknown 1）、ds003346（2:2、unknown 1）、ds005713（M2:F1、unknown 2）です。
- unknown の内訳: ds002785 の 1 人と ds003346 の 1 人（n/a）、ds005713 の follow-up の 2 人（照合できず）、ds006148 と ds007286 の全員。
- manifest と participants ファイルの両方に値がある subject で、sex が食い違った例は 0 件でした。

## 4. Target 選択の基準（metadata のみ）

| 基準 | sex | age |
|---|---|---|
| A. 多くの study にまたがる | 19 / 21 | 16 / 21 |
| B. 欠損が少ない | 13%（14 / 105） | 28%（29 / 105） |
| C. study 内に十分な変動がある | 19 study すべてで両 class がいるが、各 5 人、4:1 が多い | study 内 SD の中央値 5 年。ほぼ一定の study が 4 つ |
| D. study ID と target がほぼ一致しない | 一致しない（どの study も単一の class ではない） | **かなり交絡している（η² = 0.71）** |
| E. subject レベルで意味のある target | 生物学的 sex（自己申告を含む） | 撮像時の年齢 |

**推奨**: primary target は **sex**、secondary target は **age**（連続値、16 study。交絡しているという注記つき）。

## 5. 新たに見つかった問題（凍結済みの結果は変更していない）

- **ds005713 の同一人物問題**: README に「follow-up MRI data … stored in folders labeled sub-000fu」と明記されており、`sub-XXX` と `sub-XXXfu` は同じ患者です。primary の ds005713 の 5 人のうち 2 人が、別の label で training に入っています。
  - `sub-080`（b31）の follow-up `sub-080fu` は b29 にあります（22373h だけが学習に使用）。
  - `sub-029fu`（b31）の baseline `sub-029` は b4 にあります（5919h、11837h、22373h が学習に使用）。
- この 2 人は、22373h にとって **person レベルの held-out ではありません**。747h（b0 のみで学習）にとっては held-out です。
- 凍結済みの decoding pilot（tag `b31-probe-results-v1`）にも、この 2 人が含まれています。もし影響があるとすれば 22373h 側を有利にする方向で、観察された Delta の符号（22373h の方が低い）の説明にはなりません。ただし、今後の解析では除外または感度分析が必要です。
- 同様のパターン（数字の後ろに英字の接尾辞が付いた label）は、21 study の中では ds005713 だけでした。

## 6. 推奨（次の段階に向けて。実行はしない）

- **105 人の cohort で pilot を行う場合**: sex を primary、age を secondary にします。ds006148 と ds007286 は Y が欠損していますが、study の消去（LEACE）の学習には使えます。ds005713 の 2 人は、感度分析で除外します。
- **検出力を上げる場合**: 同じ 21 study の b31 全員（208 人、追加約 47.7 GB、embedding の抽出は 2 checkpoint で数時間）に広げます。fold を作り直すことになるので、新しい事前登録が必要です。download と抽出はユーザーが端末から実行します。

## 成果物

- `artifacts/b31_downstream_target_feasibility_v1.csv`
- `artifacts/b31_downstream_target_feasibility_summary_v1.md`（本書）
- `artifacts/b31_downstream_target_feasibility_checks_v1.json`
- `artifacts/b31_causal_reliance_design_draft_v1.md`
- `scripts/b31_target_feasibility_audit.py`
- 取得した metadata: `/data1/test/readyneuro/sources/openneuro_sidecars/_participants_21/`
