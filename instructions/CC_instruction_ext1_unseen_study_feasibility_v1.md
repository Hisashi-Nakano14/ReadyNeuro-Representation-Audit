# CC 指示書：学習に使われていない study での確認研究の成立可能性（metadata だけの監査、v1）

- 作成日：2026-12-01
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- **報告は日本語で行う。**

## 0. 位置づけ

- b31 の解析は終了している（set 3、Q1、Q5 をもって追加を終えた）。**既存の解析は再実行しない。既存の結果、tag、凍結済みのファイルは変更しない。**
- この指示書は、別の段階（外部の確認研究。以下 `ext1`）が成り立つかどうかを、**metadata と公開 code を読むだけで**調べる。
- 目的は、ReadyNeuro の pretraining に使われていない study から、十分な人数の cohort を組めるかを知ることである。組めれば、次の3つを1つの拡張研究にまとめられる。
  1. 未知の study での、study の読みやすさの再現
  2. 事後に見つけた結果（study と sex の非対称など）の、事前登録した確認
  3. 男女をそろえた cohort での、新しい causal-reliance の設計
- **この監査は、データの取得も解析も許可しない。** 結果を見て、本人が次を決める。

## 予想時間

| 誰が | 内容 | 予想時間 |
|---|---|---|
| CC | 基準の commit、catalog の調査、code の確認、集計、zip | 1.5〜3時間 |
| 本人 | この指示書ではなし | — |

GPU は使わない。計算はほとんどない。

## 禁止

- 画像（NIfTI など）の取得。model の重みの取得
- embedding の抽出、probe、既存の結果を使った新しい解析
- 既存の tag の移動と削除、凍結済みのファイルの変更
- **下の基準の変更。** 集計の結果を見て、基準、閾値、分類の規則を変えない
- push

取得してよいのは、metadata の小さいファイル（participants.tsv、dataset_description.json、sidecar の json、ファイルの一覧）と、公開されている code の repository だけとする。合計 500 MB を超える取得が必要なら、実行せずに報告する。

---

## S0. 基準を先に commit する

1. この指示書の全文を repo に保存する。
2. 下の「基準」を、そのまま `artifacts/ext1_unseen_feasibility_criteria_v1.md` と `.yaml` に書く。数値は変えない。
3. 指示にあいまいな点があれば、**集計を始める前に**解釈を決めて、同じファイルに書く。
4. commit する。**catalog の調査は、この commit の後に始める。**

---

## 基準（この指示書で固定する）

### 学習に使われた study

`artifacts/b31_pretraining_study_list_v1.csv` を正本とする。pretraining に使われた study に加えて、validation だけに使われた accession と、その後に OpenNeuro から取り下げられた study も「使われた study」に含める。

### 候補の study の条件

1. OpenNeuro の accession で、上の「使われた study」に含まれない。
2. ヒトの fMRI（BOLD）を含む。
3. resting-state の run がある（b31 の `rest_plain` の規則で、ファイル名と sidecar から判定できる範囲で判定する）。
4. participants の metadata に、binary sex が明示されている。
5. 取り下げられていない。利用条件が、再配布をしない研究利用を妨げない。
6. 「使われた study」と同じ参加者を含むと dataset の説明に書かれているものは除く。書かれていないものは `overlap unknown` として残す。

### 被験者の適格

sex が binary で明確であり、resting-state の BOLD が1つ以上ある被験者。ReadyNeuro の builder が解剖画像を必要とする場合は、それもあること。

run の長さが K = 18 の規則を満たすかどうかは、この監査では確かめない（画像の header が必要なため）。`duration unverified` と記録する。

### study の新旧の分類

- **new**：accession の番号が、「使われた study」の最大の番号より大きい。または、OpenNeuro での公開日が、corpus の作成日（公開 code や文書に記載がある場合）より後である。
- **older**：それ以外（corpus の作成時に存在していたが、含まれなかったもの）。含まれなかった理由が公開 code や文書から分かる場合は記録する。分からなければ `reason unknown` とする。

older の study は、品質や処理の失敗が理由で外された可能性がある。そのため、判定は new だけで行い、older は参考として別に数える。

### tier

- **Tier A+**：適格な女性が10人以上、かつ適格な男性が10人以上いる study。
- **Tier A**：適格な女性が5人以上、かつ適格な男性が5人以上いる study。

### 判定（上から順に、機械的に当てはめる）

new の study だけで数える。

1. Tier A+ の study が12以上 → `EXT1 FEASIBILITY = GO (A+)`
2. Tier A の study が8以上 → `EXT1 FEASIBILITY = GO (A)`
3. new だけでは 1 も 2 も満たさないが、older を加えると満たす → `EXT1 FEASIBILITY = CONDITIONAL (depends on older studies not included in the corpus)`
4. どれも満たさない → `EXT1 FEASIBILITY = NO-GO`

注記：

- `GO (A)` は、再現と確認の解析には足りるが、causal-reliance の設計には人数が少ない可能性がある（以前の simulation の結果）。causal arm を行うかどうかは、この判定とは別に決める。
- NO-GO の場合は、現在の監査の結果だけで執筆する。条件を緩めて救済しない。

---

## S1. 公開 code の確認（実行しない）

ReadyNeuro の corpus を作る code が公開されているかを確認し、読む。前処理は実行しない。

確認して `artifacts/ext1_pipeline_feasibility_v1.md` に書くこと：

- repository の場所、commit、license
- 新しい OpenNeuro の study を入力にして、同じ形式の入力（shard）を作れるか。作れない部分があれば、何が足りないか
- 必要な入力（BOLD、解剖画像、そのほか）と、依存する外部の software と version
- 1被験者あたりの計算時間と資源の目安（文書に記載がある場合）。GPU が要るか
- corpus の作成日と、study を含める・外す規則（記載がある場合）
- 同等性を確かめる方法の案：b31 の holdout の被験者1人について、OpenNeuro の raw から同じ shard を作り直し、公開されている shard と bit 単位で比べる。**案を書くだけで、実行しない。**
- 分からなかった点

## S2. catalog の調査と集計

1. OpenNeuro の catalog から、fMRI を含む study の一覧を得る。
2. 「使われた study」を除く。
3. 候補の条件を順に当てはめる。条件ごとに、残った study の数を記録する。
4. 候補の study ごとに、次を `artifacts/ext1_unseen_candidate_studies_v1.csv` に書く。
   - accession、名前、公開日、new か older か（older の場合は含まれなかった理由）
   - 被験者の総数、sex が明確な人数、適格な女性と男性の人数
   - 年齢の範囲（記載がある場合）
   - 解剖画像の有無
   - sidecar に Manufacturer、機種、磁場強度、RepetitionTime があるか
   - license、overlap についての記載、そのほかの注意点
   - raw の容量の見積もり
5. 取得できなかった metadata があれば、study ごとに理由を記録する。推測で埋めない。

## S3. 判定とまとめ

1. 基準を機械的に当てはめ、`artifacts/ext1_unseen_feasibility_result_v1.json` と `.md` に書く。
   - new だけ、および new と older をあわせた場合の、Tier A+ と Tier A の study の数と総人数
   - 判定
   - Tier を満たす study の一覧
   - 参考：男女の人数を問わず、適格な被験者が10人以上いる study の数
2. 限界を書く（run の長さを確かめていないこと、overlap が不明な study があること、older の study が外された理由が不明な場合があること）。
3. commit する。tag は、local で `ext1-unseen-feasibility-v1` を打つ。既存の tag は動かさない。誤って打った場合は削除せず、新しい名前で打ち直す。
4. 監査用 zip を作る。
   - 名前：`ext1_audit_unseen_feasibility_v1_<実行日YYYYMMDD>.zip`
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` にも置き、2つの sha256 が一致することを確認する。** このフォルダがなければ `~/Desktop/` に置き、その旨を報告する。
5. 報告（日本語、簡潔に）：
   - 判定
   - 条件ごとに残った study の数
   - new と older それぞれの、Tier A+ と Tier A の study の数と総人数
   - 公開 code の確認の要点（同じ入力を作れるか、必要な資源、分からなかった点）
   - raw の容量の見積もり（Tier を満たす study の合計）
   - 限界と、判断せずに残した点
   - commit、tag、監査用 zip の2つの場所と sha256
6. ここで止める。データの取得、前処理、解析は始めない。
