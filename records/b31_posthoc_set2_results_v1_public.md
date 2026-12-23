# Post hoc の追加解析 set 2：結果（v1）

- 作成日: 2026-11-30
- **すべて post hoc です。** 13 checkpoint の結果（tag `b31-decodability-13ckpt-results-v1`）を見た後に追加した解析です。
- **Q4 は探索です。** pattern を見つけたのと同じデータで検定しているので、p 値は確認的なものではありません。Q4 の目的は、Q5 に進むかどうかを決めることだけです。
- 仕様: `b31_posthoc_set2_plan_v1.md` / `.yaml`（tag `b31-posthoc-set2-freeze-v1`、commit `2a4377e`）。Q2〜Q4 はこの tag の後に各 1 回だけ実行しました。
- 前提: tag `b31-reextract-equivalence-qc-v1`（`RE-EXTRACTION EQUIVALENCE: PASS (bitwise)`）。
- 機械可読版: `b31_posthoc_set2_results_v1.json`（元の出力は `artifacts/b31_posthoc_set2/`）。
- 表現: 「公開 checkpoint の間で」と書き、「scale の効果」「scale によって変化した」とは書きません。causal reliance、scanner、site の効果とは解釈しません。

---

## 規則による判定

| 解析 | 判定 |
|---|---|
| Q2a（random-init の 1-NN） | `random-init: no material gain from the nonlinear probe` |
| Q2b mean1024_K16 | 13 個中 13 個が `materially above random-init baseline` |
| Q2b temporal4096_K18 | 13 個中 13 個が `materially above random-init baseline` |
| Q2b meansd2048_K18 | 13 個中 13 個が `materially above random-init baseline` |
| Q3 signature の全項目 | `not concentrated` |
| Q3 Manufacturer | `not concentrated` |
| Q3 RepetitionTime | `not concentrated` |
| Q3 MagneticFieldStrength | `not concentrated` |
| Q4 | `SCALE-TREND FOLLOW-UP = ELIGIBLE`（探索的な両側 p = 2.0 × 10⁻⁵ <= 0.10） |
| Q5 | ELIGIBLE のため準備だけを行いました（実行していません）。実行するかどうかは本人が決めます |
| Q1 | 仕様の案だけを作りました（実行していません） |

### Q2a. 最近傍法（1-NN、mean1024_K18）

random-init:

| seed | 1-NN の BAcc | 正解数 / 105 | （参考）線形 probe の BAcc |
|---|---|---|---|
| 101 | 0.5524 | 58 | 0.6381 |
| 202 | 0.5429 | 57 | 0.6286 |
| 303 | 0.5429 | 57 | 0.6667 |
| 404 | 0.4190 | 44 | 0.5810 |
| 505 | 0.4571 | 48 | 0.5905 |
| 5-seed 平均 | **0.5029** | | **0.6210** |

- 1-NN の平均 − 線形の平均 = −0.1181（閾値 0.095238 未満）→ **`random-init: no material gain from the nonlinear probe`**
- 限界: 非線形の probe は 1 種類だけです。差が出なくても、非線形に読める情報がないとは言えません。

pretrained（数値の報告だけ）:

| checkpoint | 1-NN の BAcc | 正解数 | checkpoint | 1-NN の BAcc | 正解数 |
|---|---|---|---|---|---|
| 747h/seed42 | 0.8857 | 93 | 5919h/seed43 | 0.9238 | 97 |
| 747h/seed43 | 0.9333 | 98 | 11837h/seed42 | 0.9143 | 96 |
| 1520h/seed42 | 0.9238 | 97 | 11837h/seed43 | 0.9238 | 97 |
| 1520h/seed43 | 0.9333 | 98 | 22373h/seed42 | 0.9143 | 96 |
| 2984h/seed42 | 0.9524 | 100 | 22373h/seed43 | 0.9238 | 97 |
| 2984h/seed43 | 0.9619 | 101 | 22373h/seed44 | 0.9143 | 96 |
| 5919h/seed42 | 0.9333 | 98 | | | |

### Q2b. random-init の別の集約（primary と同じ probe）

3 つの representation とも、抽出済みの出力（集約済みの `subject_level/`）から作れました（作れなかったもの: なし）。

| representation | seed 101 | 202 | 303 | 404 | 505 | 平均 | `materially above` | pretrained − 平均（13 個の範囲） |
|---|---|---|---|---|---|---|---|---|
| mean1024_K16 | 0.6286 | 0.6381 | 0.6476 | 0.6286 | 0.6095 | 0.6305 | **13 / 13** | 0.2648〜0.3124 |
| temporal4096_K18 | 0.6571 | 0.6667 | 0.6381 | 0.5810 | 0.5905 | 0.6267 | **13 / 13** | 0.2590〜0.3257 |
| meansd2048_K18 | 0.7143 | 0.7143 | 0.6762 | 0.6667 | 0.6476 | 0.6838 | **13 / 13** | 0.2114〜0.2781 |

13 個とも、5 seed すべてで pretrained の方が高い値でした。

### Q3. 誤分類の構造（13 checkpoint の primary の OOF 予測）

- 誤り: 112 件（checkpoint ごとに数える）。
- 値は D1 の signature（各 study の最初の 1 人の値）です。5 人の間で値が異なる study が 5 つある（ds004884、ds006303、ds007286、ds007522、ds008162）という D1 の限界を引き継ぎます。

| 項目 | 集計に含めた誤り | missing で除いた誤り | 共有していた誤り | 観測の割合 | 期待の割合 | 観測 / 期待 | 判定 |
|---|---|---|---|---|---|---|---|
| signature の全項目 | 46 | 66 | 0 | 0.000 | 0.000 | — | `not concentrated` |
| Manufacturer | 61 | 51 | 58 | 0.951 | 0.507 | 1.87 | `not concentrated` |
| RepetitionTime | 112 | 0 | 38 | 0.339 | 0.195 | 1.74 | `not concentrated` |
| MagneticFieldStrength | 59 | 53 | 59 | 1.000 | 0.933 | 1.07 | `not concentrated` |

- 13 checkpoint のどれかで誤分類された被験者: **13 人**。
- 13 のうち 7 以上の checkpoint で誤分類された被験者: **10 人**
  - （個人ごとの列挙は、公開版では省いた。原本の SHA-256 は EXCLUDED.tsv にある）
- 誤分類された checkpoint の数の分布: 0 回 92 人、1 回 3 人、7 回 2 人、8 回 1 人、11 回 2 人、13 回 5 人。
- 検定は行っていません（記述）。

### Q4. scale の順に沿った傾向の、対応のある検定（探索）

| 項目 | 値 |
|---|---|
| `L` の観測値 | 7,648.5 |
| 置換の下での期待値（厳密値） | 7,717.5（置換分布の経験平均 7,717.54、SD 17.15） |
| 向き | **scale が大きいほど低い** |
| 両側 p（探索的、置換 100,000 回、seed 20261130） | **2.0 × 10⁻⁵**（= 1 / 100,001。観測値以上に偏った置換は 0 回） |
| 6 つの scale の間で `c_is` が変わった被験者 | **105 人中 8 人** |
| 順位の合計 `R_s`（747h → 22373h） | 377.5、375.5、366.0、365.0、364.0、357.0 |
| scale ごとの平均正解率 | 0.9429、0.9381、0.9143、0.9095、0.9095、0.9016 |

- 規則: p > 0.10 → NO-GO、p <= 0.10 → ELIGIBLE（Q4 の計算の前に固定）→ **`SCALE-TREND FOLLOW-UP = ELIGIBLE`**。
- ELIGIBLE は Q5 の準備をするという意味だけで、傾向が確認されたという意味ではありません。

### Q5（準備だけ。`b31_posthoc_q5_plan_v1.md`）

- 新しい被験者: 96 人、14 study、45.27 GB（一覧 `b31_posthoc_q5_new_subjects_v1.csv`。model output は使わず、既存の metadata と ranking だけで決めた）。
- raw の取得コマンド列（`b31_posthoc_q5_fetch_commands_v1.sh`）と照合 script（`scripts/b31_posthoc_q5_prepare_v1.py verify`）を用意しました。
- run と clip の選択、抽出、probe の code はまだありません（別の指示で作り、凍結する必要があります）。
- 見積もり: 取得 約 10〜40 分、照合 約 5〜15 分、run と clip の選択 約 10 分、抽出 約 1.8 時間（11-30 の速さ。**1 時間超**）〜約 12 時間（pilot の速さ。**3 時間超**）、probe と置換検定 約 10〜20 分。

### Q1（仕様の案だけ。`b31_posthoc_spatial_baseline_spec_draft_v1.md`）

- 座標は 3 次元（world mm、12 mm 間隔の格子の上）→ 6 × 6 × 6 = 216 cell、3 特徴で 648 次元。patch の数は 1 人 551〜937。
- 決めきれなかった点（CC は選んでいません）: patch の時間方向の平均と SD を padding の 0 を含めて計算するか、SD の ddof、「有効な patch の割合」の分母、cell の境界、6 × 6 × 6 の格子と 12 mm の patch の格子のずれ、正規化座標で範囲が 0 の軸、正規化座標での patch の数の扱い、frame ごとの標準化の後の時間平均の意味。
- 計算時間の見積もり: 約 10〜15 分。

---

## 所見（規則による判定とは分けて記載）

1. **Q4 の情報は 8 人から来ています。** 105 人のうち 92 人は 13 checkpoint すべてで正解、5 人はすべてで誤りで、この 97 人は検定に寄与しません。p 値は、この 8 人の正誤がそろって同じ向きに並んだことを反映しています。
2. **Q2a**: pretrained の 1-NN（0.886〜0.962）は、線形 probe（0.895〜0.943）と同じ範囲にありました。random-init の 1-NN（0.419〜0.552）は、線形 probe（0.581〜0.667）より低い値でした。
3. **Q3**: Manufacturer（観測 / 期待 1.87）と RepetitionTime（1.74）は、観測の割合が期待を上回りましたが、規則の 2 倍には届きませんでした。Manufacturer と MagneticFieldStrength は、誤りの約半数が missing で集計から外れています。signature の全項目を共有する誤りは 0 件でした。
4. **Q3**: くり返し誤分類された 10 人のうち 5 人は、13 checkpoint すべてで誤分類されました。
5. **Q2b**: random-init の BAcc は meansd2048_K18 で最も高く（平均 0.684）、ほかの 2 つ（0.627〜0.631）と primary（0.621）は近い値でした。

---

## 仕様からの逸脱と再実行

- **freeze の tag の打ち直し**: CC の操作の誤りで、tag `b31-posthoc-set2-freeze-v1` が 2 回、plan を含まない commit `aa0bf75`（E3 の commit）に打たれました（16:13 と 16:15 頃）。原因は、1 つのコマンドの中で前の段（yaml の構文の確認、`git add`）が失敗しても、次の行の tag の操作が実行される書き方をしていたことです。どちらも直前に CC が作った tag なので削除し、plan の commit `2a4377e` に打ち直しました（16:14:20）。**Q2〜Q4 の計算は、すべて正しい tag の後（16:15:55 以降）に行いました。** 既存のほかの tag は動かしていません。経緯は plan の末尾にも記録しました。
- **指示書の文言の具体化**: 実装に必要な細部（1-NN の同順位、Q3 の missing の扱いと期待の分母、Q4 の「平均」を厳密な期待値とすること、順位の向き、置換の実装）を、計算の前に plan に書いて凍結しました。
- **Q5 の一覧の作成**: `scripts/b31_posthoc_q5_prepare_v1.py list`（metadata のみ）は、その script を commit する前に 1 回実行しました（16:17 頃。script は commit `20e7956`）。出力は metadata から決まり、model output は使っていません。
- **Q1 の入力の構造**: ラベルを使わない構造の確認を 1 回実行しました（16:53、19 秒）。probe と study ごとの集計はしていません。
- **再実行はありません。** Q2a、Q2b、Q3、Q4 は各 1 回です。
- 計算時間: Q2b が 37 分（16:16〜16:53）、Q2a / Q3 / Q4 は合わせて数秒で、合計は 1 時間以内でした。
- test: `research_tests/test_b31_posthoc_set2.py`（synthetic、7 件 passed）。実データの出力先にファイルは作られていません。
- GPU、download、embedding の抽出は行っていません。凍結済みのファイル、既存の結果は変更していません。
