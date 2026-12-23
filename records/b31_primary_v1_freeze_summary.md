# b31 primary v1: embedding 前の最終 freeze（raw / run / clip）

- 作成日: 2026-11-27
- 生成スクリプト: `scripts/b31_primary_v1_freeze.py`
- チェック: 20 件すべて PASS（`b31_primary_v1_freeze_checks.json`）
- 実行ログ: `/data1/test/readyneuro/freeze_b31_primary_v1.log`
- 今回の規則変更は、**model の出力がまだ存在しない段階で、metadata だけに基づいて行ったもの**です。embedding の抽出、checkpoint の inference、classifier の学習は行っていません。
- 前提: b31 は **subject-disjoint, study-overlapping holdout** として扱います。

## 判定: `RAW + RUN + CLIP FREEZE = YES`

| 項目 | 結果 |
|---|---|
| primary の study 数 / subject 数 | **21 study / 105 subjects**（ds005405 を primary から除外） |
| sensitivity 専用 | ds005405 の 5 subjects（shard は保持） |
| K = 18 の clip 総数 | **primary 1,890**（105 × 18）。sensitivity 専用は 90 |
| K = 16 の clip 総数（感度分析） | **primary 1,680**（105 × 16）。sensitivity 専用は 80 |
| ds004884 で run / session が変わった数 | **1**（sub-M2072: ses-3004 → ses-824） |
| raw の checksum | 110 tar すべてで、sha256 の再計算値が download 時の記録と一致。サイズ（local = remote = 記録）と ETag（multipart の再計算一致）も確認済み |
| read-only | 110 tar すべて `0444`。ディレクトリは `0775` のまま書き込み可能。chmod の前後で sha256 は同一 |
| 既存の成果物 | 22 ファイルとも、実行の開始時・chmod の前・終了時で sha256 が同一 |
| `.part` | 0 件 |

## 1. Session 選択規則 v2（natural ordering）

subject ごとに、保存されている `rest_plain` の run のうち、次の順で最初のものを選びます。

1. **session の順**:
   - session がない run を最初にする
   - 純粋な数値の session ID は**数値として昇順**
   - 数値でない ID で、study の metadata に順序が明記されているものはその順
   - それ以外の数値でない ID は辞書順
2. **BIDS の run 番号**: v1 と同じ辞書順（変更なし）
3. **filename**: 最後の tie-break

結果:

- **ds004884**: 純粋な数値の session ID として扱いました。変わったのは **1 人だけ**です。
  - sub-M2072 は `ses-3004` / run 9 から `ses-824` / run 19 になりました。run key は `func_rest_1` → `func_rest_10`、frame 数は 361、candidate block の数 M は 22 です。
  - ds004884 でほかに複数 session を持つ subject（sub-M2199: 671 / 714 / 760 / 950）は、辞書順でも数値順でも同じ結果でした。
- **ほかの 20 study**: 1 人も変わっていません。session ID が `ses-1/2`、`ses-01/02`、`ses-wave1-3`、`ses-scan1/2`、`ses-S001/S002` などで、辞書順と数値順が一致するためです。
- 参考として、BIDS の run 番号も数値順にした場合を試算しましたが、変わる subject は 0 人でした。そのため v1 の辞書順のままにしています。

## 2. ds005405 の監査: 判定 **B**（primary から除外し、sensitivity として保持）

使ってよい情報源（shard 内の metadata、OpenNeuro の README、sidecar、filename や run label）で確認した内容は次のとおりです。

| 区別したいもの | 特定できるか | 根拠 |
|---|---|---|
| ketone の日 / glucose の日 | **できる（名前と README による）** | README:「before (Days 1 & 2) and following the administration of either a ketone bolus (Day 1) or a glucose bolus (Day 2)」。D-βHb のケトン（`ses-bhb`）とグルコース（`ses-glc`）に対応します。 |
| 投与前の rest / 投与後の rest | **できない** | 各 session に `task-rest_run-1` と `run-2` がありますが、どちらが投与前かを示す情報がありません。<br>・sidecar に `AcquisitionTime`、`SeriesNumber`、`SeriesDescription`、`ProtocolName` がない（20 本すべて確認）<br>・`scans.tsv` がない（S3 の listing で確認）<br>・README に run と前後の対応が書かれていない<br>・shard の json の `phase`（0–3）は builder が URI を並べた順の index で、意味を持たない |

- 「run-1 が投与前」というのは BIDS の慣例からの推測にすぎず、metadata で一意に決まりません。そのためご指定の B に従い、**ds005405 を primary の study-decoding cohort から除外**しました。
- download した 5 shard（sub-035 / 037 / 056 / 093 / 132）は削除していません。`final_runs.csv` では `cohort = sensitivity_only` とし、除外理由も記録しています。
- sensitivity 用には、run 選択規則 v2（metadata に明記された日の順: Day 1 の `ses-bhb`）に従って `ses-bhb` の run-1 を記録しました。**投与前かどうかは未検証**で、flag を付けています。
- 選択には performance も embedding も一切使っていません。

## 3. Clip 規則（凍結）

- 候補 block は start = 0, 16, 32, … で、M = floor(n_frames / 16) 個です。
- K 個の block の index は、k = 0..K−1 について `b_k = round_half_up(k·(M−1)/(K−1))` です。浮動小数点を使わず、整数演算 `(2k(M−1) + (K−1)) // (2(K−1))` で計算します。
- 性質:
  - 個数はちょうど K 個で、重複はなく、昇順です。
  - 先頭は block 0、末尾は block M−1 です。
  - 間隔 (M−1)/(K−1) が 1 以上なので、四捨五入しても重複しません。
  - 理想的な位置からのずれは 0.5 block 以内です。
  - index は (M, K) だけで決まります。checkpoint や model の出力には依存しません。
- **丸め**: ちょうど半分のときは切り上げます。
- **frame 範囲**: `[16b, 16b+16)` で、`end_frame` は exclusive です（inclusive の値も別の列に記録）。16M より後ろの端数の frame は使いません。
- 自己テスト: M < 200、K ∈ {1, 2, 3, 16, 18} の 960 通りで上記の性質を確認しました。
- 例（K = 18）:
  - M = 18 → 0..17（全 block）
  - M = 22 → 0,1,2,4,5,6,7,9,10,11,12,14,15,16,17,19,20,21
  - M = 57 → 0,3,7,10,…,53,56
- **K = 18 は 110 人全員で成り立つことを再確認しました**（M の最小値は 18。v2 で変わった M2072 は M = 22）。K = 16 も全員で成り立ちます。

## 4. 最終 cohort の定義ファイル

- `artifacts/b31_primary_v1_final_runs.csv`（110 行。`cohort` 列は primary が 105、sensitivity_only が 5）
  - 列: study、subject、shard、cohort、除外理由、ranking hash、run key、session、BIDS の run 番号、filename、source URI、task label、TaskName、元の TR、sidecar の TR、resample 後の TR（1.0）、frame 数、M、K18 / K16 が成り立つか、cortical patch 数、scanner、v1 の run key、v1 から v2 で変わったか、flags、shard の sha256
- `artifacts/b31_primary_v1_final_clips.csv`（K = 18。110 × 18 = 1,980 行。primary は 1,890）
  - 列: study、subject、shard、cohort、run_key、K、clip_index 0..17、block_index、M、start_frame、end_frame（exclusive）、end_frame_inclusive
- `artifacts/b31_primary_v1_final_clips_k16.csv`（K = 16 の感度分析用、別ファイル。1,760 行。primary は 1,680）

`flags` 列の内容: multi_session_study、subject_has_multiple_sessions、nonordinal_session_labels、intervention_sessions（ds005405）、session_changed_by_v2_rule、AOMIC の same-collection、scanner_unknown、eyes_condition_unknown / eyes_open_per_sidecar。これらは除外条件ではなく、感度分析用です。

## 5. Immutable raw freeze

`/data1/test/readyneuro/raw/b31_primary_v1/shards/` の 110 tar（62,699,939,840 B）について、次の順で処理しました。

1. sha256 を再計算し、download 時の記録と照合（110/110 一致）
2. サイズの一致を確認（local = remote = 記録）
3. ETag の再計算結果を確認（記録済みの値が 110/110 で一致）
4. `.part` が 0 件であることを確認
5. 既存の成果物が変わっていないことを確認
6. **tar ファイルだけ** `chmod a-w` で `0444` にしました（ディレクトリは `0775` のまま）
7. chmod の後にもう一度 sha256 を計算し、110/110 で変化がないことを確認

## 未解決の metadata 事項（primary には影響せず、flag で記録）

1. 開眼・閉眼の条件: 記載があるのは ds000221（eyes open）だけで、他の 20 study は unknown です。
2. 選ばれた session が subject ごとに違う study: ds000221（ses-01 が 3 人、ses-02 が 2 人）、ds007522（4 人と 1 人）。
3. ds004884 の session ID（数値）の意味（発症後の日数か通し番号か）は unknown です。数値順は「metadata に基づく自然な順序」として採用しました。
4. scanner の情報がない study: ds000030、ds003592、ds004718（primary 内）。
5. AOMIC（ds002785 / ds002790）は同じ collection です（flag あり）。
6. ds005405 の投与前後は特定できず、sensitivity 専用にしました。
7. published な checksum がありません。代わりに multipart ETag と local の sha256 で検証しています。
8. 使ったアクセス経路は README に載っていない HTTPS ホストです（前段の報告のとおり）。

## 成果物（新規）

- `artifacts/b31_primary_v1_final_runs.csv`
- `artifacts/b31_primary_v1_final_clips.csv`
- `artifacts/b31_primary_v1_final_clips_k16.csv`
- `artifacts/b31_primary_v1_freeze_summary.md`（本書）
- `artifacts/b31_primary_v1_freeze_checks.json`（規則の文言、チェック結果、v1 から v2 の変更、shard の sha256、既存成果物の sha256）
- `scripts/b31_primary_v1_freeze.py`（新規・untracked。既存の repo ソースは変更なし）。repo の commit は `822468e6f9d60a7e41f0d20629fc8a59eee2b85a` です。
- 取得した metadata: ds005405 の README、CHANGES、dataset_description、participants.tsv と、1 subject 分の S3 listing（いずれも匿名 HTTPS。保存先は `/data1/test/readyneuro/sources/openneuro_sidecars/ds005405/_freeze_audit/`）
