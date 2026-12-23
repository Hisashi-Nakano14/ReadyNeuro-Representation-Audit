# ext1：学習に使われていない study での確認研究の成立可能性　結果 v1（metadata だけの監査）

- 実行日: 2026-12-01
- 基準: `artifacts/ext1_unseen_feasibility_criteria_v1.md` / `.yaml`（catalog の調査の前に commit `ce66089`）。script: `scripts/ext1_unseen_feasibility_v1.py`（実行の前に commit `e995288`）。
- 数値の全体: `artifacts/ext1_unseen_feasibility_result_v1.json`、study ごと: `artifacts/ext1_unseen_candidate_studies_v1.csv`、取得の記録: `artifacts/ext1_unseen_feasibility/`。
- **画像、model の重みは取得していません。** embedding の抽出、probe、既存の結果を使った解析は行っていません。取得は metadata の小さい file と公開 code だけで、合計 **126.0 MB**（GraphQL 3.0 MB、S3 の一覧 122.2 MB、participants 0.33 MB、dataset_description 0.06 MB、sidecar 0.37 MB）。
- この監査は、データの取得も解析も許可しません。次の段階は本人が決めます。

## 1. 判定

**`EXT1 FEASIBILITY = GO (A)`**

- new の study で、Tier A+ は **10**（判定の 1 の閾値 12 に届かない）、Tier A は **11**（判定の 2 の閾値 8 以上）。
- 注記（基準のとおり）: `GO (A)` は、再現と確認の解析には足りますが、causal-reliance の設計には人数が少ない可能性があります（以前の simulation）。causal arm を行うかどうかは、この判定とは別に決めます。

## 2. 条件ごとに残った study の数

| 段階 | study の数 |
|---|---|
| OpenNeuro の catalog の公開の dataset（GraphQL で取得できたもの） | 1,958（API が報告する数は 1,965。7 つは metadata を取得できなかった。6 の 1） |
| 条件 1: 「使われた study」（838）に含まれない | 1,142 |
| 条件 2: ヒトの fMRI（catalog の summary） | 252 |
| 条件 2 の確認: file の一覧に `*_bold.nii*` がある | 194 |
| 条件 3: rest_plain の BOLD がある（file 名の task の label） | 58 |
| 条件 4: binary sex が明確な被験者が 1 人以上 | 38 |
| 条件 5: 取り下げられていない、利用条件 | 38（除外 0。License は CC0 36、未記載 2） |
| 条件 6: 「使われた study」と同じ参加者という記載がない | 38（除外 0。すべて `overlap unknown`） |

38 の内訳: new 15、older 23。

## 3. Tier A+ と Tier A の study の数と総人数

| | Tier A+ の study（人数） | Tier A の study（A+ を含む。人数） | 適格な被験者が 10 人以上の study（男女を問わない。参考） |
|---|---|---|---|
| **new** | **10**（703 人） | **11**（722 人） | 13 |
| older（参考） | 2（319 人） | 3（334 人） | 4 |
| new + older | 12（1,022 人） | 14（1,056 人） | 17 |

（人数は、適格な女性と男性の合計。）

### Tier を満たす study

| accession | 区分 | 公開日 | tier | 適格 F | 適格 M | 年齢 | snapshot の容量 | 適格者の T1w + rest の容量 | 注意 |
|---|---|---|---|---|---|---|---|---|---|
| ds008579 GRMPY | new | 2026-08-07 | A+ | 139 | 90 | 12.6–30.9 | 170.9 GB | 93.3 GB | |
| ds008985 Stroop and Go/No-Go | new | 2026-10-26 | A+ | 58 | 48 | 18–32 | 144.7 GB | 39.4 GB | |
| ds008765 Taxonomic and Thematic Semantic | new | 2026-09-02 | A+ | 38 | 37 | 21–70 | 169.9 GB | 20.5 GB | |
| ds004665 MTL structure and function | new（公開日による） | 2026-08-12 | A+ | 32 | 22 | 18–83 | 4.0 GB | 1.7 GB | |
| ds008919 TPIL chronic low back pain | new | 2026-10-13 | A+ | 28 | 24 | 20–73 | 29.2 GB | 24.4 GB | 患者と対照 |
| ds009062 Wanglab_vmPFC | new | 2026-11-03 | A+ | 26 | 16 | 18–30 | 70.7 GB | 10.0 GB | |
| ds007544 Naturalistic Social Mind | new（公開日による） | 2026-08-01 | A+ | 20 | 21 | 12–33 | 28.4 GB | 5.9 GB | ds008557 と参加者が重なる可能性 |
| ds008557 Naturalistic Social Mind | new | 2026-09-05 | A+ | 20 | 20 | 19–33 | 26.3 GB | 4.2 GB | ds007544 を参照している |
| ds008942 hippocampal vascular MRI | new | 2026-10-21 | A+ | 19 | 14 | 21–85 | 33.1 GB | 16.9 GB | |
| ds008844 morphological learning | new | 2026-11-15 | A+ | 20 | 11 | 記載なし | 40.6 GB | 5.2 GB | |
| ds008507 RetinoMaps | new | 2026-09-04 | A | 10 | 9 | 19–54 | 55.1 GB | 18.8 GB | |
| ds007857 MiND | older | 2026-06-05 | A+ | 174 | 122 | 65–87 | 90.5 GB | 23.6 GB | reason unknown |
| ds006212 microvascular pulsatility | older | 2025-08-16 | A+ | 12 | 11 | 19–72 | 36.6 GB | 20.4 GB | reason unknown |
| ds004645 resting-state spectral | older | 2023-07-21 | A | 8 | 7 | 22–42 | 45.8 GB | 16.9 GB | reason unknown |

- Tier を満たす 14 の study は、どれも rest の sidecar に Manufacturer と RepetitionTime があります（`ext1_unseen_candidate_studies_v1.csv` に、機種と磁場強度を含めて記録）。
- 所見（判定とは別）: ds007544 と ds008557 が同じ参加者だった場合でも、片方を除くと new の Tier A は 10 で、判定の 2（8 以上）は変わりません。

## 4. raw の容量の見積もり（Tier を満たす study の合計）

| | snapshot の全体 | 適格な被験者の T1w と rest_plain の BOLD だけ |
|---|---|---|
| new の 11 study | 約 773 GB | 約 240 GB |
| older の 3 study | 約 173 GB | 約 61 GB |

## 5. 公開 code の確認の要点（`artifacts/ext1_pipeline_feasibility_v1.md`）

- ReadyNeuro（`SophontAI/ReadyNeuro`、`23ddb77`、code は MIT、corpus は CC0）の driver は、work key の一覧（`subjects`）を与えると、その被験者だけで b31 と同じ形式の shard を作れる作りになっています。
- 必要なもの: 被験者ごとの T1w と BOLD（50 frame 以上）。FreeSurfer（SynthSeg、SynthMorph。license が必要）、FSL（mcflirt）、ANTs（N4）。**GPU は不要**。1 被験者 1 core、peak の memory は 14.5 GB、約 340 s + 50 s / run + 0.3 s / frame（rest の run 1 つなら約 8 分）。
- 注意: builder は task を区別せずに最大 20 run を選ぶので、rest だけの shard にするには規則を変える必要があります。外部の software の version は文書にも shard にも書かれていません。公開の shard との bit 単位の同等性は確かめていません（案だけ書きました）。
- corpus の作成日は 2026-07-16（archive の一覧の固定日）。study ごとに含める・外す規則はなく、seed で shuffle した被験者のうち、T1w と使える BOLD がある最初の 32,000 人です。

## 6. 限界と、判断せずに残した点

1. **catalog の取得**: API の報告する 1,965 のうち 7（ds005401、ds005592、ds006528、ds006595、ds006668、ds006671、ds008958）は、snapshot の取得が 404 で、metadata を得られませんでした。どれも「使われた study」ではありません。推測では埋めていません。file の一覧に `sub-*` の file がない study が 3 つありました（ds002144、ds005899、ds009109）。
2. **run の長さは確かめていません**（`duration unverified`）。K = 18 の規則を満たさない被験者がいる可能性があります。builder の 50 frame、FOV、coverage の条件も確かめていません。
3. **overlap**: 38 の study はすべて `overlap unknown` です。「使われた study」と同じ参加者という記載は見つかりませんでしたが、記載がないことは重ならないことを意味しません（名前だけで参照している場合は、機械的な抜き出しでは拾えません）。候補どうしの重なり: ds004068 と ds004386（同じ 48 人と明記。どちらも Tier なし）、ds007544 と ds008557（同じ project。重なりは明記なし）。
4. **older の理由**: 条件をすべて満たした older の 23 の study のうち、13 は file の一覧に T1w と BOLD の両方を持つ被験者がいません（`no subject with both T1w and BOLD in the file listing`。builder の要件を満たさないため含まれなかったと考えられ、適格者も 0）。残りの 10（Tier を満たす ds007857、ds006212、ds004645 を含む）は `reason unknown` です（run の長さ、FOV、読み出しの制限、seed による抽出が届かなかった、などは、固定の一覧 `openneuro_index.json` が公開されていないため確かめられない）。older の study は、品質や処理の失敗で外された可能性があるので、判定には使っていません。
5. **species**: 条件 2 は、基準の解釈（I4）のとおり builder の規則（未記載はヒト）で判定しました。そのため、名前や README からヒト以外とわかる study（マウス: ds001529、ds001653、ds001720、ds001725、ds001890、ds002154、ds009028 など。ラット: ds003520。マカク: ds001875）が条件 2 以降に残りました。マウスとラットの study は T1w がなく、マカクの study は sex の記載がなく、どれも適格者は 0 で、tier には影響しません。
6. **rest の判定**: file 名の task の label だけで判定しました。`task-rest` 以外の label で rest を取った study（例: eyes open / closed の label）は含まれていません。
7. **同じ名前の dataset**: ds008813 と ds009107 は同じ名前（PSYCH-REST）です。ds009107 は sex の記載がなく、ds008813 は適格な女性が 0 で、どちらも tier を満たしません。

## 7. 基準からの逸脱

- **D1（条件 2 の実装）**: 基準の解釈 I4 は、catalog の summary の `dataTypes` に `func` を含むこと、または `secondaryModalities` に `MRI_Functional` を含むこと、としていました。API（version 5.13.0）には `dataTypes` の field がなく、値は小文字（`mri_functional`）でした。そこで、`secondaryModalities` に `mri_functional` を含む（大文字小文字を区別しない）、または `modalities` に `mri` があり task の一覧が空でない、としました。API の schema を見た後、集計の前に決めました。判定を緩める方向の変更で、file の一覧（`*_bold.nii*` の有無）で確かめ直しています。
- **予備の選別は使いませんでした**: 基準のとおり、「使われた study」で summary の task の一覧による判定を確かめたところ、rebuild manifest で rest_plain がある 229 の study のうち 26 を見落としたため、条件 2 を満たす 252 の study すべての一覧を取得しました。
- 集計の結果を見た後に、基準、閾値、分類の規則は変えていません。条件 5 と 6 のために、集計の前に、License と抜き出した箇所だけを出す `review` を実行しました（人数と tier は出していません）。
- **集計の再実行（1 回）**: 最初の集計（`tabulate`）では、code の誤りで、older の study の「含まれなかった理由」がすべて `reason unknown` になっていました。基準の解釈 I3 は、T1w と BOLD の両方を持つ被験者がいない場合は、その理由を書くと決めています。code を直し、最初の出力を `artifacts/ext1_unseen_feasibility/superseded/` に時刻つきで残してから、取得済みの metadata だけで集計をもう 1 回実行しました（新しい取得はなし）。CSV で変わったのは `older_reason` の列（24 行）だけで、結果の json（条件ごとの数、tier、判定）は最初の集計と完全に同じでした。
