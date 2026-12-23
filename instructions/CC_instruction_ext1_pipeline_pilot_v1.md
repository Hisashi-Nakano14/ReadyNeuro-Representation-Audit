# CC 指示書：ext1 の技術的な確認 — 前処理を自分で実行して、公開されている入力と同じになるか（v1）

- 作成日：2026-12-01
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 前提：tag `ext1-unseen-feasibility-v1`（判定は `EXT1 FEASIBILITY = GO (A)`）
- **最終報告も途中の説明も、すべて日本語で書く。**

## 0. 位置づけ

- 学習に使われていない study で確認研究（ext1）を行うには、ReadyNeuro の前処理を、新しい raw データに自分で当てる必要がある。
- 前処理が使う外部の software（FreeSurfer、FSL、ANTs）の version は、どこにも記録されていない。自分で作った入力が、公開されている入力と同じになるとは限らない。
- そこで、**すでに解析済みの b31 の被験者 5人**について、OpenNeuro の raw から入力を作り直し、公開されている入力、および凍結済みの embedding と比べる。
- **新しい study のデータには一切触れない。** b31 の解析は再実行しない。既存の結果、tag、凍結済みのファイルは変更しない。
- この確認の結果を見て、本人が ext1 に進むかどうかを決める。

## 予想時間

| 段階 | 誰が | 内容 | 予想時間 |
|---|---|---|---|
| P0 | CC | 基準の commit、被験者の決定 | 10分 |
| P1 | CC | software の導入の調査と導入（管理者権限なし） | 1〜3時間 |
| P1 | 本人 | FreeSurfer の license の取得（必要な場合） | 数分（登録のみ） |
| P2 | CC | 5人分の raw の取得 | 10〜30分 |
| P3 | CC | 5人分の入力の作成（CPU、5 core 以内） | 約40〜60分 |
| P4 | CC | 公開されている入力との比較 | 10分 |
| P5 | 本人 | 作り直した入力からの embedding 抽出（GPU 1、2 checkpoint、5人） | 数分 |
| P6 | CC | 凍結済みの embedding との比較、判定、zip | 15分 |

- 1時間を超える計算が必要になった場合（P3 が見積もりを超える場合など）は、実行せずに起動コマンドと見積もりを報告する。
- GPU の処理は CC が実行しない。

## 禁止

- 新しい study（ext1 の候補）のデータの取得と処理
- b31 の解析の再実行、既存の結果・tag・凍結済みのファイルの変更
- 前処理の規則の変更（下の「守ること」を参照）
- 管理者権限が必要な操作。必要になったら、実行せずに報告する
- tag の削除と移動。誤って打った場合は、新しい名前で打ち直して経緯を記録する
- **下の基準の変更**
- push

取得してよいもの：software（合計 40 GB まで）、5人分の raw（合計 20 GB まで）。超える場合は、実行せずに報告する。

## 守ること

- ReadyNeuro の前処理の code は、commit を固定して、**規則を変えずに**使う。run を最大 20 個まで選ぶ規則も、そのままにする（公開されている入力と同じ条件にするため）。resting-state だけを選ぶのは、その後の、凍結済みの選択の規則で行う。
- 導入した software の名前、version、入手元、checksum を、すべて記録する。
- OpenNeuro の dataset の version（snapshot）を記録する。公開されている入力が作られたときの version は分からないので、その点を限界として書く。
- commit や tag の操作を、前の段の成否に関係なく次が動く書き方でつながない。起動コマンドは、変数に頼らず path をすべて書いた1行にする。

---

## P0. 基準を先に commit する

1. この指示書の全文を repo に保存する。
2. 下の「被験者の決め方」と「判定の基準」を `artifacts/ext1_pipeline_pilot_criteria_v1.md` に書く。
3. 被験者の決め方を当てはめ、5人を決めて記録する。
4. commit する。**software の導入と raw の取得は、この commit の後に始める。**

### 被験者の決め方

- b31 の primary の105人から選ぶ（凍結済みの embedding がある人）。
- 21 study を accession の順に並べ、OpenNeuro で現在も取得できる study を、先頭から5つ使う。
- 各 study で、凍結済みの ranking で最初の被験者を使う。
- model output は見ない。

### 判定の基準

**(1) 入力の比較**：作り直した入力と、公開されている入力を、5人について比べる。

- run の構成、patch の数、座標、信号の配列が、すべて bit 単位で一致 → `SHARD: BITWISE`
- それ以外 → `SHARD: NOT BITWISE`。次を報告する：一致しなかった項目、信号の絶対差の最大値、run ごとの相関、皮質の mask の重なり（Dice）、patch の数と座標の違い。

**(2) embedding の比較**：作り直した入力から、凍結済みの選択と抽出の経路で、`readyneuro-747h/seed42` と `readyneuro-22373h/seed42` の embedding（mean1024_K18）を作り、凍結済みのものと比べる。

- 5人 × 2 checkpoint のすべてが bit 単位で一致 → `EMBEDDING: BITWISE`
- それ以外は、次の両方を満たせば `EMBEDDING: FUNCTIONALLY EQUIVALENT` とする。
  - 5人 × 2 checkpoint のすべてで、作り直した embedding に cosine 類似度で最も近い凍結済みの embedding（105人の中）が、本人のものである。
  - 5人 × 2 checkpoint のすべてで、作り直した embedding と本人の凍結済みの embedding の cosine 類似度が、その本人と同じ study のほかの被験者との類似度の最大値を上回る。
- どちらも満たさない → `EMBEDDING: NOT EQUIVALENT`

**(3) 総合の判定**

- `EMBEDDING: BITWISE` → `EXT1 PIPELINE = PASS (bitwise)`
- `EMBEDDING: FUNCTIONALLY EQUIVALENT` → `EXT1 PIPELINE = PASS (functional)`。ext1 では、「前処理は公開されているものと bit 単位では一致しない」ことを限界として明記する。
- `EMBEDDING: NOT EQUIVALENT` → `EXT1 PIPELINE = FAIL`。ext1 には進まない。software の version を開発者に問い合わせるかどうかは、本人が決める。

結果を見て、基準を変えない。

---

## P1. software の導入

1. 前処理の code が必要とする software と、指定されている version（あれば）を、code と文書から調べる。
2. 管理者権限なしで導入できるかを調べる（利用者の領域への導入、または権限なしで使える container）。
3. license の取得など、本人の操作が必要なものがあれば、**導入の前に**その手順を報告して止まる。
4. 導入できたら、名前、version、入手元、checksum、導入先、使った容量を `artifacts/ext1_pipeline_environment_v1.md` に書く。
5. 導入できない場合は、理由と、考えられる対処（管理者への依頼など）を報告して止まる。

## P2. raw の取得

5人分の、前処理に必要なファイルだけを取得する。取得先は、既存の raw とは別の、専用の directory にする。file の一覧、size、checksum、dataset の version を記録する。

## P3. 入力の作成

前処理を、規則を変えずに5人に当てる。出力先は専用の directory にする。公開されている入力や、凍結済みの tree と重なる出力先は使わない。1人あたりの所要時間と peak memory を記録する。

## P4. 入力の比較

判定の基準 (1) を当てはめ、`artifacts/ext1_pipeline_pilot_shard_comparison_v1.md` と `.json` に書く。

## P5. embedding の抽出（本人が実行する）

1. 作り直した入力に、凍結済みの run と clip の選択の規則を当てる（CPU。CC が実行してよい）。
2. embedding 抽出の起動コマンドを報告して止まる。凍結済みの抽出の経路をそのまま使い、出力先は専用の directory にする。GPU 1 だけを使う。

## P6. embedding の比較と判定

本人が「抽出が終わった」と伝えた後に行う。

1. 判定の基準 (2) と (3) を当てはめる。
2. 結果を `artifacts/ext1_pipeline_pilot_result_v1.md` と `.json` に書く。
   - 判定
   - 被験者ごと、checkpoint ごとの cosine 類似度と、最も近い相手
   - 入力の比較の要点
   - 導入した software と version
   - 1人あたりの所要時間と memory。これにもとづく、ext1 全体（約 720人）の所要時間の見積もり（1時間超、3時間超を明示）
   - 限界（5人だけであること、dataset の version が当時と同じとは限らないこと）
3. commit し、local で tag `ext1-pipeline-pilot-v1` を打つ。
4. 監査用 zip を作る。
   - 名前：`ext1_audit_pipeline_pilot_v1_<実行日YYYYMMDD>.zip`
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` にも置き、2つの sha256 が一致することを確認する。** 目録にも追記する。
5. 報告して止まる。
