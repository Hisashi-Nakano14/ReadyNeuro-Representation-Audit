# ext1：学習に使われていない study での確認研究の成立可能性　基準 v1

- 作成日: 2026-12-01
- 指示書: `artifacts/CC_instruction_ext1_unseen_study_feasibility_v1.md`（sha256 `5e563de4…cdc8c`）
- 下の「基準」は指示書の該当の節をそのまま写したもの。数値は変えていない。
- **この file は、catalog の調査を始める前に commit した。** 集計の結果を見て、基準、閾値、分類の規則を変えない。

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

## 解釈（集計を始める前に決めたもの。catalog の調査の前に commit する）

この節は、上の基準のあいまいな点について、catalog を見る前に決めた解釈です。基準の数値と判定の規則は変えていません。

### I1. 「使われた study」

- 正本は `artifacts/b31_pretraining_study_list_v1.csv`（837 accession。取り下げられた 21 を含む）。
- これに、validation だけに使われた accession を加える。ReadyNeuro の `manifests/corpus_manifest.tsv`（commit `23ddb7754cbd902ff382baeac67f09e6c8b9d4e8`、838 accession）で `train_subjects` が 0 の accession がそれにあたる。事前に確かめたところ、正本にない accession は `ds003445` の 1 つだけ。
- 「使われた study」= 838 accession（取り下げられた 21 を含む）。その最大の番号は `ds008162`。

### I2. corpus の作成日

- `openneuro_rebuild_manifest.jsonl.gz` の `_meta.index_frozen` = **2026-07-16**（OpenNeuro の archive の一覧を固定した日）。BUILDING.md にも「July 2026 listing」とある。これを corpus の作成日とする。

### I3. 公開日と new / older

- 公開日は、OpenNeuro の GraphQL API の dataset の `publishDate` とする。値がない場合は、最も古い snapshot の作成日とする。どちらもない場合は `publication date unknown` とし、番号の条件だけで分類する。
- new = 番号が `ds008162` より大きい、または公開日が 2026-07-16 より後。older = それ以外。
- older の「含まれなかった理由」は、公開 code（`src/readyneuro/openneuro.py`）の規則から、metadata で確かめられるものだけを書く:
  - `declared non-human`（OpenNeuro の `metadata.species` が human の allowlist にない。builder の `filter_species` と同じ規則）
  - `no subject with both T1w and BOLD in the file listing`（builder は `anat/*_T1w` と `func/*_bold` の両方を要求する）
  - それ以外（run の長さ 50 frame 未満、T1 の FOV、読み出しの制限、seed を固定した抽出が届かなかった、など。いずれも metadata だけでは確かめられない）→ `reason unknown`

### I4. 条件 2（ヒトの fMRI）

- catalog（GraphQL の最新 snapshot の summary）で、`dataTypes` に `func` を含むか、`secondaryModalities` に `MRI_Functional` を含むものを fMRI とする。species は builder と同じ allowlist（未記載はヒトとみなす）。
- file の一覧の段階で `*_bold.nii*` が 1 つもない study は、条件 2 で落ちたものとして数え直す。

### I5. 条件 3（resting-state の run）

- b31 の `rest_plain` の規則（`scripts/b31_task_control_audit.py` の `REST_RULES`。`^(bold)?rest(ing)?(state)?(\d+|ap|pa)?$`、大文字小文字を区別しない）を、BOLD の file 名の BIDS の `task-` の label に当てはめる。eyes open / closed、pre / post などの別の class は含めない。
- file 名の task の label だけで判定する。sidecar の `TaskName` は、file 名の判定を変えるためには使わない（sidecar をすべての run について取得しないため）。
- 取得の量を抑えるため、catalog の summary の task の一覧に同じ規則を当てはめて予備の選別をする。この予備の選別の妥当性は、「使われた study」について、summary の task の一覧による判定と、rebuild manifest の run の URI の task の label による判定を比べて確かめる。manifest で rest_plain がある study を summary が 1 つでも見落とした場合は、予備の選別を使わず、fMRI の候補のすべてについて file の一覧を取得する（500 MB の上限の範囲で）。
- 最終の判定は、file の一覧（`s3://openneuro.org/<accession>/sub-*/` の匿名の一覧。derivatives と sourcedata は除く。builder の `_is_bids_file` と同じ）で行う。

### I6. 条件 4（binary sex）と被験者の適格

- `participants.tsv`（と `participants.json` の `Levels`）を使う。列は `sex` または `gender`（大文字小文字を区別しない）。値の正規化は b31 の規則（`scripts/b31_target_feasibility_audit.py` の `norm_sex`: m / male / f / female。数値などの code は `participants.json` の `Levels` に記載がある場合だけ）と同じ。
- 条件 4 を満たす study: binary sex が明確な被験者が 1 人以上いる。
- 被験者の適格: (a) binary sex が明確、(b) rest_plain の BOLD が 1 つ以上、(c) `anat/*_T1w.nii*` が 1 つ以上（builder の要求）。session は区別せず、被験者単位で数える。participants.tsv にあっても file のない被験者、file があっても participants.tsv にない被験者は適格としない。
- run の長さは確かめない（`duration unverified`）。

### I7. 条件 5（取り下げと利用条件）

- 取り下げ: OpenNeuro の catalog で公開されていない、または公開の bucket で一覧できないものは除く。
- 利用条件: `dataset_description.json` の `License` を記録する。OpenNeuro は公開の条件として CC0 を求めている（ReadyNeuro の DATA_LICENSE.md）。`License` が、再配布をしない研究利用を明示的に禁じている場合だけ除く。CC0、PDDL、CC-BY 系、未記載は、どれも除かない（未記載は「未記載」と記録する）。

### I8. 条件 6（同じ参加者）

- `dataset_description.json` の全文と、OpenNeuro の catalog の README の本文（GraphQL で得られる。dataset の説明の一部とみなす）を読む。
- 「使われた study」の accession の番号、または「same participants / same subjects / subset of / overlap」などの語を含む箇所を機械的に抜き出し、CC がその箇所を読んで分類する: 「使われた study」と同じ参加者を含むと明記されている → 除く。それ以外 → `overlap unknown` として残す。抜き出した箇所と分類は CSV に書く。

### I9. tier と判定の数え方

- Tier A の数には Tier A+ の study も含める（10 人以上は 5 人以上を満たすため）。
- 判定の 3（CONDITIONAL）は、new と older をあわせた数で 1 または 2 を満たす場合。
- 「総人数」は、tier を満たす study の適格な女性と男性の人数の合計。

### I10. 取得の上限と記録

- 取得するのは、GraphQL の応答、S3 の一覧の応答、`participants.tsv`、`participants.json`、`dataset_description.json`、rest の BOLD の sidecar の json（候補の study ごとに 1 つ、と dataset の階層の `task-*_bold.json`）だけ。画像と重みは取得しない。
- 取得の合計 byte を記録し、500 MB に近づいた（450 MB を超えた）時点で止めて報告する。
- 匿名の HTTPS だけを使う。AWS の profile は使わない。

### I11. raw の容量の見積もり

- 2 つを記録する: (a) catalog の最新 snapshot の `size`（dataset 全体）、(b) file の一覧での、適格な被験者の T1w と rest_plain の BOLD（`.nii` / `.nii.gz`）の合計。
