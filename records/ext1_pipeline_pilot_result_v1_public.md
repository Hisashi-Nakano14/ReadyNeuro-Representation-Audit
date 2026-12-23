# ext1 pipeline pilot の結果 v1：前処理を自分で実行して、公開されている入力と同じになるか

- 実行日: 2026-12-01
- 基準: `artifacts/ext1_pipeline_pilot_criteria_v1.md`（commit `e7e377d`。software の導入と raw の取得の前に commit）。数値の全体: `artifacts/ext1_pipeline_pilot_result_v1.json`。
- 対象: b31 の primary の 5 人（ds000030 sub-11104、ds000201 sub-9094、ds000221 sub-010284、ds002785 sub-0173、ds002790 sub-0011。21 study を accession の順に並べた先頭の 5 study の、凍結済みの ranking が 1 の被験者）。
- 新しい study（ext1 の候補）のデータには触れていません。b31 の解析は再実行していません。既存の結果、tag、凍結済みの file は変更していません。

## 1. 判定

**`EXT1 PIPELINE = PASS (functional)`**

- 入力（shard）: `SHARD: NOT BITWISE`
- embedding: `EMBEDDING: FUNCTIONALLY EQUIVALENT`（5 人 × 2 checkpoint のすべてで、bit 単位では一致しないが、基準の 2 つの条件を満たした）
- **ext1 では、「前処理は公開されているものと bit 単位では一致しない」ことを限界として明記します**（基準 (3)）。

## 2. 被験者ごと、checkpoint ごとの cosine 類似度（mean1024_K18、凍結済みの 105 人と比較）

| checkpoint | 被験者 | 本人の凍結済みとの cosine | 最も近い相手（105 人の中） | 同じ study のほかの 4 人との最大 | 本人と bit 単位で一致 | 絶対差の最大 |
|---|---|---|---|---|---|---|
| 747h/seed42 | ds000030 sub-11104 | 0.999999995 | 本人 | 0.9300 | いいえ | 9.9e-05 |
| 747h/seed42 | ds000201 sub-9094 | 0.999999999 | 本人 | 0.8786 | いいえ | 5.3e-05 |
| 747h/seed42 | ds000221 sub-010284 | 0.999999985 | 本人 | 0.8857 | いいえ | 1.8e-04 |
| 747h/seed42 | ds002785 sub-0173 | 0.999999975 | 本人 | 0.9359 | いいえ | 3.0e-04 |
| 747h/seed42 | ds002790 sub-0011 | 0.999999995 | 本人 | 0.8884 | いいえ | 1.3e-04 |
| 22373h/seed42 | ds000030 sub-11104 | 0.999999997 | 本人 | 0.9644 | いいえ | 1.0e-04 |
| 22373h/seed42 | ds000201 sub-9094 | 1.000000000（1 − cos = 3.6e-10） | 本人 | 0.9350 | いいえ | 3.4e-05 |
| 22373h/seed42 | ds000221 sub-010284 | 0.999999979 | 本人 | 0.9650 | いいえ | 3.1e-04 |
| 22373h/seed42 | ds002785 sub-0173 | 0.999999987 | 本人 | 0.9674 | いいえ | 1.6e-04 |
| 22373h/seed42 | ds002790 sub-0011 | 0.999999997 | 本人 | 0.9410 | いいえ | 6.4e-05 |

- 本人との cosine の 1 からの差は、10 組すべてで 2.5e-08 以下でした。同じ study のほかの被験者との最大（0.88–0.97）を大きく上回っています。
- 抽出: 本人が GPU 1 で、凍結済みの抽出の経路をそのまま使って実行（`scripts/ext1_pipeline_pilot_v1.py extract`。出力は `/data1/test/readyneuro/embeddings/ext1_pipeline_pilot_v1/`）。log は `[ext1-pilot-extract] DONE` で終わり、error なし。決定性の 3 clip は 2 checkpoint とも bit 単位で一致、重みの照合に問題なし。1 checkpoint あたり約 28 秒（5 人）。
- embedding は、凍結済みの集約と同じ関数（`b31_probe_lib.aggregate_subject`、K18 の 18 clip の平均）で作りました。

## 3. 入力の比較の要点（`artifacts/ext1_pipeline_pilot_shard_comparison_v1.md`）

- run の構成、patch の数（794、551、720、906、600）と座標（grid と world）は、5 人すべてで bit 単位で一致。
- 信号（int8）は、共通の voxel × frame の 99.88–99.97% が同じ値。run ごとの相関はすべて 0.9999987 以上。違いの多くは 1 で、ごく一部の要素に大きな差（最大 158）。
- 皮質の mask の Dice は 0.99996–1.00000。in-brain の voxel は、2 人で 1 つずつ違う（ds002785 は数が同じで 1 voxel が入れ替わり、ds002790 は作り直しの方が 1 つ少ない）。ほかの 3 人は index まで一致。
- 凍結済みの run と clip の選択を作り直した入力に当てると、5 人すべてで、選ばれた run と K18、K16 の clip は凍結済みと同じ（違いは 3 人の皮質の voxel の数の ±1）。

## 4. 導入した software と version（`artifacts/ext1_pipeline_environment_v1.md`）

| software | version | 入手元 |
|---|---|---|
| FreeSurfer | 8.2.0（container） | `docker://freesurfer/freesurfer:8.2.0`（digest `sha256:5648104c…`） |
| FSL mcflirt | 2111.0 | FSL の公式の conda channel |
| ANTs N4 | 2.6.5 | conda-forge |
| python | 3.14.8（nibabel 5.4.2、nitransforms 25.1.0、templateflow 25.1.2） | ReadyNeuro `23ddb77` の `uv.lock` |
| ReadyNeuro | `23ddb7754cbd902ff382baeac67f09e6c8b9d4e8`（規則を変えずに使用） | GitHub |

## 5. 1 人あたりの所要時間と memory、ext1 全体の見積もり

**pilot の実測（5 人、5 core で並行）**

- 前処理: wall time 41.8 分（5 人の完了は開始から 19–42 分）。1 人あたりの CPU 時間は、少なくとも約 17 core 分（外部の tool の分だけ）、多くて約 42 core 分。5 人の run の数は平均 5.8（1–10）。
- memory: 1 process の peak 15.2 GB（SynthSeg）、1 人の peak 13.6–19.2 GB。
- raw: 5 人で 3.40 GB（1 人あたり約 0.7 GB。builder は task の run も含めて最大 20 run を取得する）。
- embedding の抽出: 1 checkpoint × 5 人で約 28 秒（1 人あたり約 5.5 秒）。

**ext1 全体（約 720 人。ext1 の監査の new の Tier A の 722 人）の見積もり**

| 段階 | 見積もり | 目安 |
|---|---|---|
| 前処理（CPU） | 720 人 × 17–42 core 分 = **約 200–500 core 時間**。この計算機の memory（251 GB）では同時に約 12 人（1 人 約 19 GB まで）が上限で、12 並列で **約 17–42 時間**、5 並列なら約 41–100 時間 | **3 時間超** |
| raw の取得 | ext1 の監査の見積もり: 適格者の T1w と rest だけで約 240 GB、builder の規則（task の run も含む）では snapshot の全体（約 773 GB）に近づく可能性。100 MB/s で 1–2 時間以上 | 1 時間超 |
| embedding の抽出（GPU 1） | 720 人 × 5.5 秒 = 1 checkpoint あたり約 1.1 時間。13 checkpoint で **約 14 時間**、2 checkpoint なら約 2.2 時間 | **3 時間超**（13 checkpoint の場合） |

- この見積もりは、pilot の 5 人の run の数と長さにもとづきます。ext1 の study の run の数と長さは study によって違うので、実際の時間はこれより短くも長くもなりえます。

## 6. 限界

- 5 人だけの確認です。b31 の 21 study のうち 5 study だけで、ほかの study（scanner や取得条件の違う study）では違う結果になる可能性があります。
- 公開の入力を作ったときの FreeSurfer、FSL、ANTs の version は記録されていません。この pilot は FreeSurfer 8.2.0（code から 8.0 以降と分かる）と、導入の時点の最新の FSL と ANTs を使いました。bit 単位で一致しなかった原因は特定していません。
- OpenNeuro の dataset の version: 5 つの dataset はどれも、公開の入力が作られた日（manifest の `sampled` 2026-08-02）より後に snapshot が作られておらず、取得した file の ETag は P3 の前後で同じでした。ただし、公開の入力が当時どの version から作られたかの記録はないので、raw が当時と同じだとは断定できません。
- 「機能的に同等」は、基準の 2 つの条件（最も近い相手が本人、同じ study のほかの被験者より本人に近い）を満たしたという意味です。b31 の解析の結果（probe の正誤など）が作り直した入力でも同じになるかは、確かめていません（この指示書の範囲外）。

## 7. corpus の作成日：以前の報告の 2026-07-16 と、今回の 2026-08-02 の違い

2 つの日付は、ReadyNeuro の rebuild manifest（`openneuro_rebuild_manifest.jsonl.gz`）に記録された、別の時点を指しています。どちらも記録のとおりで、矛盾ではありません。

| 日付 | manifest での名前 | 何の日か |
|---|---|---|
| **2026-07-16** | `_meta.index_frozen` | OpenNeuro の archive の一覧（どの accession にどの被験者がいるか）を固定した日。この一覧から seed で被験者を抽出したので、**この日より後に公開された study は、corpus に入りえません**。 |
| **2026-08-02** | 各 record の `sampled`（と `uploaded`） | 個々の被験者の file の URI を列挙し、shard を作った日。record ごとに違い、corpus 全体では `sampled` が 2026-07-22〜08-02、`uploaded` が 07-23〜08-02。**b31（held-out の batch）の 980 record は、すべて 08-02**（最後に作られた batch）。 |

- ext1 の監査（新旧の分類）では、「corpus の作成時に存在していたか」を問うので、一覧を固定した **07-16** を使いました（基準の解釈 I2）。
- 今回の pilot では、「公開の入力を作ったときの raw の version」を問うので、b31 の 5 人の file が実際に読まれた **08-02**（`sampled`）を基準に、それより後の snapshot がないかを確かめました。
- 影響の確認（記述のみ。判定は変えない）: ext1 の監査で Tier を満たす study のうち、公開日が 07-16 と 08-02 の間にあるのは ds007544（2026-08-01、Tier A+）だけです。この study は一覧の固定の後に公開されたので corpus には入りえず、new の分類は正しいと考えます。仮に 08-02 を境にして older に移しても、new の Tier A は 11 から 10 になるだけで、`GO (A)`（8 以上）は変わりません。
- 以前の ext1 の報告で「corpus の作成日は 2026-07-16」と書いたのは、より正確には「archive の一覧の固定日」です。shard の作成は 07-22〜08-02 に行われました。
