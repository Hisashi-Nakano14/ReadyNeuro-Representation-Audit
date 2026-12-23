# b31 primary pilot cohort v1: raw の取得と QC

- 作成日: 2026-11-27
- 生成スクリプト: `scripts/b31_primary_v1.py`（`rank` → `plan` → `fetch` → `report`）
- チェック: 10 件すべて PASS（`b31_primary_v1_checks.json`）
- この段階では embedding の抽出、checkpoint の inference、classifier の学習、統計解析のいずれも行っていません。
- 前提: b31 は **subject-disjoint, study-overlapping holdout** として扱います。

## 判定: `RAW COHORT FREEZE = YES`

- 最終 cohort は 22 study × 5 subject = **110 subjects** で、replacement は **0 件**です。
- 110 shard すべてについて次の 2 点を確認しました。
  - サイズ: local、remote（Content-Length）、manifest の bytes の 3 つが一致しました。
  - ETag: multipart ETag（S3 方式。part サイズ 8 MiB が 26 件、50 MiB が 84 件）を手元で再計算し、一致しました。

  published な sha256 は存在しないので、local の sha256 を記録しました。
- 凍結するのは **shard（subject）単位**です。run の選択規則には報告事項が 2 件あります（§5）。規則を変える場合でも、shard にはすべての run が含まれているので、再 download は不要です。

## 1. Subject 選択（download 前に凍結）

- **eligible**: 22 primary study の b31 shard のうち、manifest に `rest_plain`（task-control audit の規則）の run が 1 本以上 listed されているもの。206 subjects が該当しました。
- **ranking**: `sha256("<study_id>|<subject_id>|readyneuro-b31-primary-v1")` の昇順。`subject_id` は manifest に記録された BIDS の subject ディレクトリ名（例: `sub-0087`）です。size、run の長さ、scanner、model はいずれも ranking に使っていません。
- **出力**: `b31_primary_v1_subject_ranking.csv`（b31 の 213 subjects すべて。eligible かどうかと順位付き）。ranking は download を始める前に書き出しました（ファイルの時刻 09:07。download は 09:07〜09:17）。
- **補充の余地がない study**: 8 study は eligible がちょうど 5 人で、無効な subject が出ても補充できませんでした（ds000030、ds002790、ds003346、ds004718、ds004884、ds005405、ds005713、ds008162）。今回は無効な subject が出なかったので、問題になっていません。

## 2. Public アクセスの確認

| 経路 | 結果 |
|---|---|
| 文書化された手順: `aws --profile openneuro-public`（setup script が public な read-only key を profile に書き込む） | **使わず**。ご指示（認証情報を作らない）に従いました。setup script は読んだだけで、実行していません。 |
| R2 の S3 API に署名なしでアクセス（`--no-sign-request` 相当） | HTTP 400 で拒否されます。 |
| **`https://openneuro.sophont.med/v1/<key>` に匿名 HTTPS**（プロジェクト自身のドメイン） | HTTP 200 で、サイズは manifest と一致しました。**README には書かれていない経路**です。今回はこれを使いました。 |

- shard の場所: `openneuro-pretrain-shards-v6-b31/train/native/<shard>.tar`
- download 前の HEAD 確認: eligible の 206 件すべてが 200 で、サイズの不一致は 0 件でした（`b31_primary_v1_download_manifest.csv`）。
- download の予定量: 初期の 110 件で 62,699,939,840 B（62.70 GB）。replacement をすべて使った場合の上限は 107.97 GB です。

## 3. Storage

- 保存先: `/data1/test/readyneuro/raw/b31_primary_v1/shards/`。新規に作成したディレクトリで、作成元を示す marker ファイル `.created_by_b31_primary_v1` を置いています。
- download 前の `/data1` の空き容量は 2,294.5 GB で、予定量の 2 倍以上ありました。10 TB の外付け HDD は使っていません。
- **実際の download 量**: 62,699,939,840 B（58.4 GiB）で、110 件とも 1 回目の試行で成功しました。所要時間は約 10 分（4 並列）です。
- **ディスク使用量**: 62,699,939,866 B（marker を含む）。`.part` ファイルは残っていません。
- download 中は `<shard>.tar.part` に書き、サイズを確認してから `<shard>.tar` へ rename しました。
- 既存の raw データ、checkpoint、repo のファイル、前回までの成果物 13 ファイルは、どれも変更していません。成果物の sha256 は、ranking 前と report 後で同一でした。

## 4. Subject と run の QC（repo の `ShardReader`、`build_sampler` を使用。encoder は使っていない）

- 110 shard すべてが正常に読めました。各 shard の bundle について、`subject` が shard 名と一致すること、schema 3、`space=native`、`split=train`（b31 は `train/` 配下に保存されているため）を確認しました。
- 保存されている run は計 702 本で、すべて manifest に listed されたものでした（listed なのに保存されていない run は 0 本）。
- shard の json の `task` は、全 run で BIDS の task label と一致しました。
- 保存された TR はすべて 1.0 s（1 s に resample 済み）で、元の TR は 0.662〜3.0 s です。
- 各 run の `n_frames` は、実際の `values.npy` の frame 数と一致しました。
- **cortical patch 数**（6×6×6 voxel の patch で、皮質の割合が 10% を超えるもの）: 最小 551、5% 点 621、中央値 724、95% 点 866、最大 937。110 人全員が loader の条件（128 patch 以上）を満たしています。
- 出力: `b31_primary_v1_run_qc.csv`（run 単位。eligible かどうか、規則で選ばれたかどうか、session、BIDS の run 番号、frame 数、clip 数）と `b31_primary_v1_selected_subjects.csv`。

## 5. Run 選択規則とその報告事項

規則: 保存されている `rest_plain` の run のうち、(session, BIDS の run 番号, filename) の**辞書順**で最初のもの。110 人すべてにこの規則をそのまま適用し、変更はしていません。

| study | 報告事項 | 状態 |
|---|---|---|
| ds004884 | session label が数値で、ゼロ埋めされていません（`ses-261`、`ses-3004`、`ses-824` など）。辞書順は数値順と一致しません。1 人（`sub-M2072`）で、辞書順では `ses-3004` / run 9 が選ばれますが、数値順なら `ses-824` / run 19 になります。session label の意味（日付か通し番号か）は unknown です。 | **規則のまま。ご判断が必要** |
| ds005405 | session が `ses-bhb` / `ses-glc` で、介入を示唆します（意味は未確認）。辞書順のため、**5 人全員が `ses-bhb`** になります（全員が両方の session に rest を持っています）。 | **規則のまま。flag を付与。ご判断が必要** |
| ds000221 | ses-01 に rest がない subject がいるため、選ばれた session は ses-01 が 3 人、ses-02 が 2 人に分かれます。 | flag |
| ds007522 | ses-01 が 4 人、ses-02 が 1 人。 | flag |
| ds005237 | session も run 番号もなく、label の違い（`restAP` / `restPA`）だけなので filename で決まり、全員が `restAP`（phase encoding 方向 AP）になります。 | 一貫している |
| ds006148 | TaskName が `rfMRI_Harm_InvPE-On` と `-Off` で subject によって異なります（phase encoding の反転の有無）。 | flag |

## 6. Replacement

なし（`b31_primary_v1_replacement_log.csv` はヘッダーのみ）。初期候補の 110 人がすべて有効でした。shard の破損、plain rest run がない、clip が 0 本、patch が 128 未満、のいずれにも該当しませんでした。

## 7. Clip availability（最終の 110 人、選択された run）

| 指標 | 最小 | 5% 点 | 中央値 | 95% 点 | 最大 |
|---|---:|---:|---:|---:|---:|
| frame 数（= 秒） | 303 | 307 | 480 | 703 | 919 |
| 重複しない 16-frame clip 数 | **18** | 19 | 29.5 | 43 | 57 |
| （参考）全 plain-rest run の clip 合計 | 18 | 19 | 37 | 228 | 285 |

K（全 subject で使う clip 数）ごとに、K 本以上の clip を持つ subject 数:

| K | 5 | 10 | 15 | 16 | 18 | 20 | 25 | 30 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 該当 subject 数 | 110 | 110 | 110 | 110 | **110** | 96 | 73 | 55 |

study ごとの最小 clip 数は 18（ds000030）〜57（ds000221）です。

**推奨: K = 18**（primary）。110 人全員で使える最大値です。

- 感度分析の候補は K = 16 で、全員に 2 clip 以上の余裕があります。
- K を大きくして（例: 20 や 30）subject を除外すると、短い run の study（ds000030、ds004169、ds004856 など）が抜けるため、推奨しません。
- clip をどこから取るか（先頭から K 本、または run 全体から等間隔に K 本）も、embedding を抽出する前に事前登録する必要があります。今回は決めていません。ds000030 は 18 clip しかないので、K = 18 ではどちらの方式でも run 全体を使います。

## 8. Session / acquisition の flag（除外条件ではなく、感度分析用）

`b31_primary_v1_selected_subjects.csv` の列に記録しています。

- **multi-session の study**（10）: ds000201, ds000221, ds002843, ds003592, ds004856, ds004884, ds005405, ds006148, ds006303, ds007522
- **介入を示唆する session 名**: ds005405（`ses-bhb` / `ses-glc`）。列 `study_nonordinal_session_labels_flag` は、ordinal ではない session label を規則で抽出したものです。
- **元の TR**: 0.662 / 0.75 / 0.8 / 0.802 / 1.0 / 1.008 / 1.4 / 1.65・1.85 / 2.0 / 2.1 / 2.5 / 3.0 s（列 `tr_acq_original`）
- **scanner**: sidecar から取得できた範囲で記録しています。ds000030、ds003592、ds004718、ds005405 は記載がありません。1 つの study 内で機種が混在するのは ds004884（TrioTim / Prisma_fit）、ds006303（DISCOVERY_MR750 / Signa_HDxt）、ds007522（Vida / Prisma Fit / Skyra）です。ds007286（Prisma / Prisma_fit）と ds008162（MAGNETOM Prisma / Prisma）は、同じ機種の表記ゆれの可能性があります。
- **同じ collection**: ds002785 と ds002790（AOMIC）。AHDC の 2 accession は除外済みです。

## 未解決事項

1. run 選択規則の扱い（§5）。ds004884 の辞書順と数値順の食い違い（1 人）と、ds005405 で全員が `ses-bhb` になること。どちらも規則のままにしてあり、変更するかどうかはご判断ください。
2. clip をどこから取るか（先頭から / 等間隔）と K の最終値を、事前登録する必要があります。
3. 開眼・閉眼の条件は、引き続き unknown です（記載は ds000221 の eyes open のみ）。
4. published な checksum がありません（multipart ETag で代わりに検証済み）。
5. 使ったアクセス経路は README に載っていない HTTPS ホストです。同じ bucket の内容であることは、サイズと ETag の一致で確認しています。
6. 凍結の補強として、shard ファイルを読み取り専用（`chmod a-w`）にすることを提案します（未実施）。

## 成果物（新規）

- `artifacts/b31_primary_v1_subject_ranking.csv`
- `artifacts/b31_primary_v1_selected_subjects.csv`
- `artifacts/b31_primary_v1_run_qc.csv`
- `artifacts/b31_primary_v1_acquisition_summary.md`（本書）
- `artifacts/b31_primary_v1_checks.json`
- `artifacts/b31_primary_v1_download_manifest.csv`（download 前の HEAD 結果。206 shard 分）
- `artifacts/b31_primary_v1_replacement_log.csv`
- `artifacts/b31_primary_v1_state.json`（download ログ、local sha256、ETag の検証結果、subject ごとの QC 状態）
- `artifacts/b31_primary_v1_protected_sha256_before.json`（ranking 前の、既存成果物の sha256）
- `scripts/b31_primary_v1.py`（新規・untracked）。repo の commit は `822468e6f9d60a7e41f0d20629fc8a59eee2b85a` です。
- 実行ログ: `/data1/test/readyneuro/fetch_b31_primary_v1.log`
