# ext1 事前登録 v1

- 作成日: 2026-12-01
- 指示書: `artifacts/CC_instruction_ext1_prereg_and_acquisition_prep_v1.md`（sha256 `9aa66ab1…ad10`）
- 下の「事前登録の内容」は、指示書の該当の節をそのまま写したもの。数値と規則は変えていない。
- **この file は、新しい study の画像を取得する前に commit し、tag `ext1-prereg-freeze-v1` を打った。**

## 事前登録の内容

### A. 対象

- **study**：次の10個（学習に使われておらず、対象の一覧が固定された後に公開されたもの）。
  ds008579、ds008985、ds008765、ds004665、ds008919、ds009062、ds008557、ds008942、ds008844、ds008507
- ds007544 は使わない。ds008557 と同じ project で参加者が重なる可能性があり、公開日も一覧の固定の直後で境界上にあるため。
- **被験者**：各 study の適格者の全員。適格とは、binary sex が明確で、`rest_plain` の BOLD が1つ以上あり、T1w があること。model output を使った選択はしない。
- **前処理と選択の後**：凍結済みの run と clip の選択の規則（K = 18）を満たした被験者を「含めた被験者」とする。
- **study の維持**：含めた被験者に、女性が5人以上、男性が5人以上いる study だけを使う。
- **中止の規則**：維持された study が8未満なら、`EXT1 = STOP` として、解析に進まない。条件を緩めない。

### B. 入力

- 取得する raw は、`rest_plain` の run と T1w だけとする。ただし R3 の確認が通った場合に限る。
- 前処理は、ReadyNeuro の code（commit `23ddb77`）と、pilot で使った software（FreeSurfer 8.2.0、FSL mcflirt 2111.0、ANTs 2.6.5）で行う。code と規則は変えない。入力に置くファイルを限定することで、run を絞る。
- 限界として明記する：前処理は、公開されている入力を bit 単位では再現しない（pilot の判定は `PASS (functional)`）。

### C. 特徴

- pretrained：13 checkpoint の mean1024_K18
- random-init：5 seed（101、202、303、404、505）の mean1024_K18
- D2：b31 と同じ18特徴
- Q1：b31 と同じ定義の2つ。(i) 絶対座標の格子は、b31 で固定した範囲（x −77〜67、y −115〜77、z −49〜71）をそのまま使い、範囲の外の座標は端の cell に入れる。(ii) 相対座標

### D. fold と probe

- outer は 5-fold。study × sex の層ごとに、`SHA256(study_id|subject_id|sex|ext1-fold-v1)` の昇順で並べ、順に fold 0〜4 へ割り当てる。
- inner は、training 側で同じ方法（文字列は `ext1-inner-v1`）により 4-fold を作る。
- probe は b31 の primary と同じ（StandardScaler、同じ logistic regression、同じ C grid、選択の基準も同じ）。

### E. 仮説と判定

**H1（study の読みやすさ）**

- 指標：維持された study にわたる、OOF の balanced accuracy。
- 次の3つをすべて満たせば `H1 CONFIRMED`、そうでなければ `H1 NOT CONFIRMED`。
  - (a) 13 checkpoint のうち7以上で、pretrained − random-init の 5-seed 平均 >= 0.095238、かつ 5 seed 中 4 以上で pretrained の方が高い。
  - (b) 13 のうち7以上で、pretrained − D2 >= 0.095238。
  - (c) 13 のうち7以上で、pretrained − （Q1 の2つのうち高い方）>= 0.095238。

**H2（性別は、入力の統計を超えて読めない）**

- 方法：b31 の U5 と同じ（study を1つずつ除く交差検証、study で均等にした重心による最近傍の分類、あわせた balanced accuracy、study の中での sex の並べ替え 1,000 回）。
- 次の2つをすべて満たせば `H2 CONFIRMED`、そうでなければ `H2 NOT CONFIRMED`。
  - (a) D2 で、balanced accuracy >= 0.60、かつ p <= 0.05。
  - (b) 13 checkpoint のうち7以上で、pretrained − D2 < 0.05。

**非対称**

- `H1 CONFIRMED` かつ `H2 CONFIRMED` の場合に限り、`ASYMMETRY CONFIRMED` とする。

**H3（副次。確認の主張はしない）**

- 方法：b31 の U4 と同じ（未知の study での Manufacturer の識別、study 単位の並べ替え 1,000 回）。
- Manufacturer の文字列は、大文字にそろえたうえで、`SIEMENS` を含むものを Siemens、`PHILIPS` を含むものを Philips、`GE` で始まるものを GE とする。
- 特徴の組ごとに、p <= 0.05 なら `manufacturer decodable in unseen studies` とする。記述として報告する。

**記述として報告するもの**（判定には使わない）

- 13 checkpoint の値の一覧、scale ごとの seed 平均
- 少数例での識別（b31 の U2）、study が特徴のばらつきに占める割合（b31 の U1）
- Q1 の (i) と (ii) での性別の識別、pretrained での性別の識別

### F. 行わないこと

- causal-reliance の解析は行わない。
- scale に沿った傾向の検定は行わない。「scale の効果」「scale によって変化した」とは書かない。
- 上に書いていない解析を、結果を見た後に足さない。足す場合は、探索と明記して別に報告する。

### G. 記録

- 解析は各1回。結果を見た後の仕様変更や再実行はしない。
- 逸脱は、amendment として新しいファイルに記録し、新しい名前の tag を打つ。
- **embedding の抽出を始める前に、本人が、この事前登録を第三者の時刻が残る場所にも記録する。**


---

## 解釈（凍結の前に決めたもの。上の内容は変えていない）

### I1. 適格と被験者の一覧
- 定義は ext1 の監査（tag `ext1-unseen-feasibility-v1`）と同じ: binary sex は `participants.tsv` の `sex` / `gender` 列を b31 の `norm_sex` で正規化（`participants.json` の `Levels` の code を含む）。`rest_plain` は BOLD の file 名の `task-` の label に b31 の規則を当てる。T1w は `anat/` の `*_T1w.nii*`。derivatives と sourcedata は除く。
- 一覧は R2 で、10 study の file の一覧を取り直し（ETag を含む）、同じ規則で作る。監査の時点との違いは記録する。

### I2. 取得するファイル（B）
- 被験者ごとに: `rest_plain` の BOLD のすべて、各 BOLD に適用されうる `*_bold.json`（run の階層、および session・被験者・dataset の階層の、BIDS の継承の対象になる `*_bold.json`）、builder が選ぶ T1w（被験者の `*_T1w.nii*` を並べた最初の 1 つ）。dataset ごとに `participants.tsv`、`participants.json`、`dataset_description.json`。
- R3 が `RUN INDEPENDENCE: FAIL` の場合は、この限定をしない（本人が決める）。

### I3. 入力を限定したときの builder の当てはめ（B）
- ReadyNeuro の code（`23ddb77`）は変えない。builder の discover は公開の bucket を直接読むので、取得した local のファイルに builder 自身の関数（`readyneuro.openneuro` の `bold_frames`、`is_wholebrain_t1`、`run_tr`、`participants_meta`、`_task_of`、`discover._staged_name`）を、`subject_files` と同じ順序と規則（BOLD を名前で並べる → 50 frame 未満を除く → 最大 20 → `func_<task>_<順番>` の名前 → T1 の FOV が 100 mm 未満なら作らない）で当て、work item を作って driver に渡す。順番は、限定した BOLD の中での順番。
- 1 被験者ずつ driver を起動し（同時に 12 まで、1 process 1 thread）、出力は専用の directory。

### I4. 含めた被験者と study の維持（A）
- 「含めた被験者」: 前処理の後、凍結済みの `qc_subject`（`scripts/b31_primary_v1.py`）、`run_rule_v2`、`even_blocks`（`scripts/b31_primary_v1_freeze.py`）を変えずに当て、K = 18 を満たした被験者。
- study の維持の判定は、含めた被験者の sex（I1 の値）で数える。

### I5. fold（D）
- `subject_id` は `sub-` を付けた BIDS の名前（b31 と同じ）。`sex` は `F` / `M`。SHA256 は UTF-8 の文字列 `study_id|subject_id|sex|ext1-fold-v1` の 16 進の小文字。
- study × sex の層ごとに、hash の昇順に並べ、0 番目から順に fold `i mod 5` に割り当てる。
- inner: outer の各 fold の training 側で、層ごとに `study_id|subject_id|sex|ext1-inner-v1` の hash の昇順に `i mod 4` を割り当てる。
- probe の C の選択は b31 の primary と同じ（inner の平均の balanced accuracy が最大、同点は小さい C）。

### I6. 判定の細部（E）
- 閾値は書かれた数値（0.095238、0.60、0.05、0.05）をそのまま使う。浮動小数の許容は 1e-12（b31 と同じ）。
- H1 (a) の「pretrained の方が高い」は、pretrained − その seed > 0（厳密）。
- H1 の balanced accuracy は、維持された study の含めた被験者だけで probe を作り、維持された study にわたって計算する。H2、H3 と記述の解析も、維持された study の含めた被験者で行う。
- H2 の並べ替え: study の中で sex を 1,000 回並べ替える。seed は 41005。p は (1 + 観測値以上の数) / (1 + 1,000)。(b) は、あわせた balanced accuracy で比べる。
- H3: Manufacturer は study 単位とし、study の最初の含めた被験者（subject の名前の順）の rest の BOLD の sidecar（BIDS の継承を含む）の値に、E の正規化を当てる。値がないか、3 つのどれにもならない study は対象外。同じ値の study が対象の中に 2 つ以上あるクラスだけを使う（b31 の U4 と同じ）。並べ替えの seed は 41004。
- 記述（U1、U2）: U1 の並べ替えは seed 41001、1,000 回。U2 の m-shot は、test の fold k に対し、ほかの fold の被験者から study ごとに `study_id|subject_id|ext1-fewshot-v1` の hash の昇順で m 人（m = 1〜4）を使う。

### I7. 特徴（C）
- 抽出と特徴の計算の code は次の指示書で作る。定義は b31 の凍結済みの code（`scripts/b31_extract_embeddings.py`、`scripts/b31_run_posthoc_baselines.py`、`scripts/b31_posthoc_q1_v1.py`）と同じにする。random-init は b31 と同じ 5 seed の重み（state dict の hash を確かめる）。Q1 (i) の範囲の外の座標は、端の cell に入れる（C のとおり）。
