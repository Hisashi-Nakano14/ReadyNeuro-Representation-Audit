# CC 指示書：13 checkpoint の decodability の確定事項と freeze（v2）

- 作成日：2026-11-30
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 起点：commit `6c597cb`
- 前提：`CC_instruction_b31_decodability_13ckpt_prep_v2.md`（以下、準備の指示書）の報告を受けたもの
- 以下、`CC_instruction_b31_nextstage_causal_design_v2.md` を「設計書」と呼ぶ
- **この v2 は freeze の指示書 v1 を置き換える。** v1 は使わない。

**この指示書を渡した時点で、本人が 1 の事項を確定したものとする。**

## 予想時間

| 段階 | 誰が | 内容 | 予想時間 |
|---|---|---|---|
| S1 | CC | 確定事項の記録と反映、test、freeze の tag、D1 | 40〜60分 |
| S2 | 本人 | J1：重みの download（13.33 GB） | 約3〜30分 |
| S2 | 本人 | J2 → J3：embedding 抽出（11個）と random-init（5 seed）を GPU 1基で順に実行 | **約16時間（3時間超）** |
| S2 | 本人 | J5：D2 の特徴抽出と probe（CPU のみ） | 約1時間 |
| S2 | 本人 | J4：probe と permutation（11個、CPU のみ） | **約2.2〜2.7時間（1時間超）** |
| S3 | CC | 照合、集約、要約、判定、zip | 30〜40分 |

S1 の中で、CC は GPU を使う処理、download、J1〜J5 を実行しない。

---

## 1. 確定事項

### 1.1 研究判断

- causal arm：`NO-GO_THIS_DESIGN / CLOSED`
- 現在の ReadyNeuro の中での alternative sex-balanced causal cohort：`HOLD`（均衡した cohort を組める母集団がなかった）
- 13-checkpoint decodability descriptive arm：`GO`
- scale については、固定済みの scale-claim gate を満たさないため、`public checkpoint comparison` に限定する。「pretraining scale によって変化する」という主張はしない。

### 1.2 13 checkpoint の統計

- 新しい bootstrap は行わない。
- permutation は primary（mean1024_K18）だけに行う。pilot と同じ生成規則と置換列を、13 checkpoint で共有する。
- sensitivity の representation には、新しい permutation を行わない。
- 747h の scale 単位の記述値は、seed42 と seed43 の平均とする。ほかの scale も、公開されている seed の算術平均を記述値として出してよい。
- scale 平均は、scale の傾向についての推論には使わない。
- known-person-disjoint sensitivity（ds005713 を除く 20 study × 5人 = 100人、凍結済みの primary と同じ fold / probe family）は、13 checkpoint すべてで行う。これは post-hoc の known-person-disjoint sensitivity であり、すべての cross-study person overlap を排除できたとは主張しない。

### 1.3 checkpoint 間の差の読み方（準備の指示書から変更）

- **正の向きのラベルを廃止する。** 準備の指示書で定めた `material variation across public checkpoints` と `no material variation across public checkpoints at this sample size` は使わない。plan、config、script、test から外す。
- checkpoint 間の差に、「significant」「material」という語を使わない。
- `D`（scale 平均の最大 − 最小）と `r`（scale 内の seed 間の範囲の最大）は、記述値として報告する。
- **過大な読みを防ぐための規則を1つだけ残す。** `D < 0.095238`、または `D <= r` の場合は、`checkpoint differences not resolved at this sample size` と書き、checkpoint 間の差を強調しない。それ以外の場合はラベルを付けず、数値の記述だけにする。

### 1.4 post-hoc baseline の materiality

- 設計書の D4 の規則をそのまま使う。閾値 0.095238（= 10/105）は変更しない。
- この materiality のラベルは、事前に定義した baseline との比較（pretrained 対 simple-statistics、pretrained 対 random-init）だけに使う。checkpoint 間の差には流用しない。
- D4 の規則は、13 checkpoint のそれぞれに当てはめる。

### 1.5 A 単独での論文化についての事前規則

準備の指示書の (a)/(b) の規則は廃止し、次に置き換える。

- **13 checkpoint のうち、`materially above random-init baseline` となるものが7未満の場合、`A-ALONE MANUSCRIPT = NO-GO` とする。**
- それ以外の場合は、`MANUSCRIPT CANDIDATE — requires scientific review` とする。自動的に論文化 GO とはしない。
- 次のものは、この規則に使わない：simple-statistics baseline の結果、exposure と結果の関係、checkpoint 間の差。
- known-person-disjoint sensitivity が主要な解釈と明確に矛盾する場合は、自動的に論文化 GO とはしない。
- 結果を見て、この規則を変更しない。

### 1.6 設計判断

- **#19（D2 の18特徴）：CC の判断を採用する。** signal statistics と temporal statistics は、encoder へ実際に渡される preprocessed input に含まれる 0-padding も含めて計算する。
  - 文書では `simple statistics of the actual preprocessed encoder input, including deterministic padding` と明記する。
  - 生理学的な signal statistics とは呼ばない。
  - padding に由来する情報を含むことを、限界として書く。
  - 18特徴の定義（N と coord の統計を含む）は変更しない。
- **#5（ds004169 の双子・兄弟姉妹）：除外しない。** 凍結済みの primary の cohort と fold を変更しないため、また同一人物ではないため。既知の relatedness として限界に記録する。この理由で、新しい除外や fold の変更は行わない。
- **#7・#44（known-person-disjoint）：** 1.2 のとおり。
- **#45（GPU）：2基での実行は採用しない。** embedding 抽出は、pilot で検証済みの GPU1 単独の経路で、checkpoint を順に処理する。GPU0 への wrapper mapping は、今回の本番実行には使わない。凍結済みの main script は変更しない。
  - J2 が終わったら J3 が続けて始まる形の起動コマンドに改める。
  - 2基に振り分ける起動コマンドは run plan から外す。
- **#43（random-init の出力先）：** pretrained の embedding と分離し、次を使う。log、QC、manifest もこの tree の下に置く。pretrained の embedding の tree に random-init を混在させない。CC の案と path が違う場合は、変更せずに報告する。

  ```
  /data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed101/
  /data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed202/
  /data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed303/
  /data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed404/
  /data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed505/
  ```

### 1.7 test

- skip された2件の test について、内容と skip の理由を報告する。
- torch のある環境でも skip のまま残る test があれば、その経路が未検証であることを run plan に書く。

---

## 2. S1：記録、反映、test、freeze

1. 1 の確定事項を、新しい短い amendment の artifact に記録する。
   - `artifacts/b31_decodability_13ckpt_freeze_amendment_v1.md`
2. 確定事項を、plan、config、script、run plan に反映する。変更したファイルは版番号を上げた新しいファイルにし、古い版は残す。
3. 変更は 1 に書かれた範囲に限る。それ以外の変更が必要になったら、変更せずに報告して止める。
4. すべての test と、GPU を使わない dry-run をやり直す。
5. **新しい commit を作る。** 現在の `6c597cb` に直接 freeze の tag を打たない。
6. **次の条件をすべて満たす場合に限り、その commit に local で tag を打つ。**
   - test がすべて PASS（skip は 1.7 のとおり報告済み）
   - 変更が 1 の範囲に限られている
   - 既存の凍結済み artifact と tag が変わっていない

   tag：
   - `b31-decodability-13ckpt-freeze-v1`
   - `b31-posthoc-baseline-freeze-v1`
7. tag、commit、`git status` を確認する。push しない。
8. tag の後、**D1（metadata の集計。classifier を使わない）だけを実行する。**
9. 監査用 zip を作る。
   - 名前：`b31_audit_decodability_13ckpt_freeze_v2_<実行日YYYYMMDD>.zip`
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
   - 以前の zip は消さずに残す。
10. 報告して止める。報告には次を含める。
    - 反映した変更の一覧、commit、tag、`git status`
    - 1.6 の #43 と 1.7 の確認結果
    - D1 の結果
    - **本人が実行する job の最終的な起動コマンド**（J1、J2 → J3、J4、J5）。freeze 後の commit と tag に整合していることを確認する
    - job ごとの所要時間、完了の確認方法、途中で止まった場合の再開方法
    - job を起動する順番と、同時に動かしてよい組合せ

---

## 3. S2：本人が実行する job

CC は起動しない。

- J1：重みの download
- J2 → J3：embedding 抽出（11個）に続けて random-init（5 seed）。GPU1 単独。約16時間
- J5：D2 の特徴抽出と probe（CPU のみ）
- J4：probe と permutation（11個、CPU のみ）。J2 の完了後

---

## 4. S3：job の完了後に CC が行うこと

本人が「job が終わった」と伝えた後に行う。それまでは何もしない。

1. 照合：file 数、sha256、manifest、NaN や欠損がないこと、log に error がないこと。問題があれば、解析に進まずに報告して止める。
2. 1時間以内で GPU を使わない job を実行する：集約、known-person-disjoint sensitivity、D3 の probe、D4 の判定、13 checkpoint の要約。
3. 凍結した規則を機械的に当てはめる。
   - 13 checkpoint：`D` と `r` を報告し、1.3 の条件に当たる場合は `checkpoint differences not resolved at this sample size` と書く
   - D4：13 checkpoint のそれぞれについて、simple-statistics と random-init のラベル
   - 1.5 の規則：`A-ALONE MANUSCRIPT = NO-GO` か、`MANUSCRIPT CANDIDATE — requires scientific review` か
   - known-person-disjoint sensitivity が、主要な結果と同じ向きかどうか
4. 結果を `artifacts/b31_decodability_13ckpt_results_summary_v1.md` にまとめる。
   - 「scale の効果」「scale によって変化した」とは書かない。「公開 checkpoint の間で」と書く。
   - causal reliance、scanner の効果、site の効果とは解釈しない。
   - 規則にない解釈や、追加の解析はしない。気づいた点は「所見」として分けて書く。
5. 解析は各1回。結果を見た後の仕様変更や再実行はしない。やむを得ず再実行した場合は、理由を記録する。
6. commit し、tag `b31-decodability-13ckpt-results-v1` を打つ。
7. 監査用 zip を作る。
   - 名前：`b31_audit_decodability_13ckpt_results_v1_<実行日YYYYMMDD>.zip`
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
8. 報告して止める。
