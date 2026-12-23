# EXT2 解析計画のための事実確認 v1（Q1〜Q10、追加の Q11）

- 指示書：`artifacts/CC_instruction_ext2_plan_facts_v1.md`。
- 追加の質問（Q11、密な baseline の定義）：作業の途中で本人から受けたもの。
- 作成：CC、2026-12-08。
- 方法：
  - 凍結済みの code と記録を読んだだけ。
  - 解析の code は書いていない。動かしてもいない。
  - ext1 と b31 の script を CLI として実行していない。
  - 画像は取得していない。
  - label を含む file（`participants.tsv`、`selection.json`、`ext1_results_v1.json`、`label_check_v1.json`）は開いていない。
- 行番号の書き方：
  - 「file:行」は、HEAD 55a45b0 の時点の行。
  - prereg は `artifacts/ext1_prereg_plan_v1.md`（tag ext1-prereg-freeze-v1）。
  - v4 は `scripts/ext1_analysis_v4.py`（tag ext1-analysis-code-freeze-v4）。
  - set3 は `scripts/b31_posthoc_set3_v1.py`。
  - lib は `scripts/b31_probe_lib.py`。
- 書き分け：
  - 記録や code から言えないことは「分からない」と書く。
  - CC の計算は「CC の計算」と明記した。

---

## Q1 D2 の 18 特徴

### 入力（clip）の作り方

`scripts/b31_run_posthoc_baselines.py:32–54`、`subjects_and_inputs`。v4 の `compute_features`（v4:711–744）は、これを `frozen_plan` と `SHARDS` だけ差し替えて使う。

1. `frames = bold_values[layout.bold_rows].T`（:46）。
   - `bold_rows` は、bundle の `bold_cortical_gm`（`src/fmrifm/pretrain_data.py:215`）。
   - つまり、皮質の灰白質の voxel だけ。
2. `standardize_frames`（`pretrain_data.py:164–172`）。frame ごとに、voxel の方向で z-score にする。
3. `layout.bold_grid.gather`（`pretrain_data.py:109–119`）で patch [N, 216] に並べる。
   - patch の中の、皮質でない voxel の位置は 0 で埋まる（`gathered = np.zeros(...)`、:117）。
4. ±3 で clip する（`configs/model.yaml:35` の `clip_value: 3.0`、`b31_run_posthoc_baselines.py:52`）。
5. 座標は `layout.bold_centers`。patch の中心の world mm（:48）。
6. K18 の 18 の block（16 frame）ごとに、[16, N, 216] を作る。

### 特徴の定義

- clip ごとの計算：`scripts/b31_baseline_lib.py:37–48` の `simple_stats_clip`。
- 被験者の値：18 の clip の算術平均（:51–52、`simple_stats_subject`）。
- 名前の一覧：`D2_FEATURES`（:15–17）。

| # | 名前 | 1 行の定義（clip の中） | 信号の値を使うか | 入力 |
|---|---|---|---|---|
| 1 | mean | 全要素 v（16 × N × 216。0 埋めを含む）の平均 | 使う | x |
| 2 | sd | v の SD（ddof 0） | 使う | x |
| 3 | median | v の中央値 | 使う | x |
| 4 | q05 | v の 5% 点 | 使う | x |
| 5 | q25 | v の 25% 点 | 使う | x |
| 6 | q75 | v の 75% 点 | 使う | x |
| 7 | q95 | v の 95% 点 | 使う | x |
| 8 | frac_le_-2.99 | v ≤ −2.99 の割合 | 使う | x |
| 9 | frac_ge_2.99 | v ≥ 2.99 の割合 | 使う | x |
| 10 | mean_abs_dt | 時間方向の差分（`np.diff(x, axis=0)`）の絶対値の平均 | 使う | x |
| 11 | sd_dt | 同じ差分の SD（ddof 0） | 使う | x |
| 12 | n_patches | patch の数 N（`coord.shape[0]`） | 使わない | coord |
| 13–15 | coord_mean_x/y/z | patch の中心の座標の、軸ごとの平均 | 使わない | coord |
| 16–18 | coord_sd_x/y/z | 同じく、軸ごとの SD（ddof 0） | 使わない | coord |

- 実装の行：`b31_baseline_lib.py:44–48`。
  - 分位点は :44 の `np.quantile(v, [0.05, 0.25, 0.5, 0.75, 0.95])`。
  - 差分は :45。

### patch の有無と位置だけで決まる特徴

- **7 個**：n_patches、coord_mean_x/y/z、coord_sd_x/y/z（#12〜18）。
- これらは `coord` だけから計算される（:47–48）。信号の値を読まない。

### あいまいな場合と理由

- **#1〜11 は信号の値を使うが、幾何にも依存する。**
  - v には、patch の中で皮質でない voxel の 0 埋めが含まれる（手順 3）。
  - 0 の割合は、patch ごとの皮質の voxel の割合で決まる。つまり、patch の幾何（皮質の mask と格子の重なり）で決まる。
  - たとえば mean、median、分位点は、0 の割合が増えると 0 に寄る。frac_le/ge は分母に 0 を含む。
  - 差分（#10、11）では、0 埋めの位置の差分は常に 0 になる。
  - したがって、#1〜11 は「信号だけ」とは言えず、幾何の寄与を分けられない。
  - どれだけ寄与するかは、code からは分からない。
- **frame ごとの標準化（手順 2）も、皮質の voxel の集合に依存する。** 標準化の母集団が、被験者の皮質の mask で変わるため。
- **affine にしたときの変化。** 剛体と affine で、#12〜18 の被験者の間の変動が変わる（pilot の K2 で、CV が 0.108 から 0.0082 に下がった。`artifacts/ext2_pilot_report_v1.md` の K2 の行）。

---

## Q2 ext1 の性別の識別（H2）

ext1 は `s3.u5_run` を、凍結のまま呼んでいる（v4:849–853）。

### 手順

1. **対象**：`eligible = sex ∈ {F, M}`（set3:272）。u5_run は set3:271–296。
2. **held-out の単位**：study を 1 つずつ外す（LOSO）。
   - `loso_folds` が、eligible の被験者のいる study ごとに 1 fold を作る（set3:182–193）。
   - test は、その study の eligible の被験者。training は、ほかの study の eligible の被験者。
3. **標準化の範囲**：fold ごとに、training の行（ほかの study の eligible の被験者）だけで、平均 0、SD 1（ddof 0）にする（`fit_standardizer`、set3:59–69、適用は :187）。
   - training で一定の特徴（ptp = 0）は、すべての行で 0 にする（:62、:67）。
   - test の study は、training の平均と SD で変換する。test の study 自身の中心化はしない。
4. **重心**：`study_balanced=True`（set3:276）。
   - 性別 c の重心は、「training の study ごとの性別 c の平均」を、c がいる study の間で平均したもの（`centroid_weights`、set3:196–210、:206–209）。
   - 人数の多い study に偏らない重心になる。
5. **距離**：cosine の類似度。
   - test の行と重心を、それぞれ長さ 1 にして内積を取り、最大の性別を予測にする（`loso_predict`、set3:213–220。`unit_rows`、:72–73。`nearest_centroid`、:76–79 も同じ規則）。
   - 同点は classes の順の先（["F", "M"] の F）になる（`np.argmax`）。

### balanced accuracy の定義

- **判定に使う値は、あわせた（pooled）値。**
  - `balanced_accuracy_pooled` は、eligible の全被験者の予測を 1 つにまとめ、F と M の recall を平均したもの（set3:48–51、:277、:288）。
  - prereg:51 の「あわせた balanced accuracy」に当たる。
- study ごとの平均（`per_study_balanced_accuracy_mean`）も出力されるが、記述だけで、判定には使わない（set3:278–282、:290）。
  - 対象は、F と M がそれぞれ 2 人以上いる study だけ。

### p 値

- **並べ替え**：`within_study_perms`（set3:233–244）。
  - eligible の被験者の性別を、study の中だけで並べ替える。
  - 1,000 回、seed 41005（v4:97、v4:849）。
- **null の計算**：
  - fold と標準化は固定（X は変わらない）。
  - 並べ替えた性別で、重心と予測をやり直し、pooled の BA を計算する（set3:283–286）。
- **p の式**：`(1 + #{null ≥ 観測 − 1e-12}) / (1 + 1000)`（`perm_p`、set3:223–225）。
- 計算は特徴の組ごと（D2、Q1 の 2 つ、pretrained 13、random-init 5）。v4:850。

### H2 と非対称の決まり（prereg の原文）

- prereg:51：「方法：b31 の U5 と同じ（study を1つずつ除く交差検証、study で均等にした重心による最近傍の分類、あわせた balanced accuracy、study の中での sex の並べ替え 1,000 回）。」
- prereg:52：「次の2つをすべて満たせば `H2 CONFIRMED`、そうでなければ `H2 NOT CONFIRMED`。」
- prereg:53：「(a) D2 で、balanced accuracy >= 0.60、かつ p <= 0.05。」
- prereg:54：「(b) 13 checkpoint のうち7以上で、pretrained − D2 < 0.05。」
- prereg:58：「`H1 CONFIRMED` かつ `H2 CONFIRMED` の場合に限り、`ASYMMETRY CONFIRMED` とする。」

code の実装：

- h2_rule：v4:171–176。
  - (a) `d2_ba >= 0.60 − 1e-12 and d2_p <= 0.05 + 1e-12`。
  - (b) `b − d2_ba < 0.05` を数える。
- asymmetry：v4:179–180。

### 13 checkpoint のまとめ方

- **平均はしない。checkpoint ごとに判定して、数を数える。**
  - H2 (b)：13 のうち、`pretrained − D2 < 0.05` の数が 7 以上（v4:173–175）。
  - H2 (a)：D2 だけで決まる。checkpoint は関わらない。
  - H1 (a)〜(c) も同じく、13 のうちの数が 7 以上（v4:154–168）。
- scale ごとの seed 平均は、記述として出すだけ（v4:865–866、prereg:68）。

---

## Q3 U2（少数例）と U1

### U2：`fewshot_ext1`（v4:195–218）

prereg:117 は「U2 の m-shot は、test の fold k に対し、ほかの fold の被験者から study ごとに `study_id|subject_id|ext1-fewshot-v1` の hash の昇順で m 人（m = 1〜4）を使う」。

- **fold**：H1 と同じ ext1 の outer fold を使う（v4:864 で `outer` を渡す）。
  - 5-fold。study × sex の層ごとに作る。
- **study ごとの例の数**：m = 1、2、3、4（v4:864）。
- **選び方**：
  - test の fold k に対し、ほかの 4 つの fold の被験者から、study ごとに `sha256(study|subject|ext1-fewshot-v1)` の昇順で、先頭の m 人を取る（v4:207–210）。
  - 選びは決定的で、乱数を使わない。
- **分類**：
  1. 選んだ m × S 行だけで標準化する（`s3.fit_standardizer`、v4:212）。
  2. study ごとの単純な平均を重心にする（v4:214–215）。
  3. cosine の最近傍で予測する（`s3.nearest_centroid`、v4:216）。
- **繰り返し**：なし。m ごと、fold ごとに 1 回。
- **seed**：なし。
- **指標**：5 fold の予測を全被験者であわせ、`s3.balanced_accuracy(labels, pred)` を出す（v4:864）。
  - labels は study。21 ではなく、ext1 の維持した study の数のクラス。
  - 値は、study ごとの recall の平均（set3:48–51）。
- **注意**：b31 の `s3.few_shot`（set3:111）は使っていない。ext1 は v4 の `fewshot_ext1` を使う。

### U1：`s3.r2_study`（set3:83–103）

- 全被験者で特徴を標準化し、一定の特徴は落とす（:85–86）。
- R² は、study の間の平方和を全平方和で割った値（特徴の全体で合計）。:90–97。
- 調整済みの R² と、構造がないときの期待値 (S−1)/(N−1) も出す（:98–99）。
- 並べ替え：被験者の study の label を 1,000 回並べ替える（seed 41001、v4:861–862）。null の平均と 95% 点を出す（:100–102）。
- 判定には使わない記述（prereg:69）。

---

## Q4 H1 の study の probe

### probe

lib.nested_cv（lib:147–180）を凍結のまま使う（v4 `probe_ba` 800–814）。

- **pipeline**：`StandardScaler` と `LogisticRegression` の pipeline（lib:106–117）。
  - LogisticRegression の設定：L2（`l1_ratio=0`）、`lbfgs`、多クラス、`max_iter=10000`、`tol=1e-6`、class_weight なし、`random_state=0`。
  - scaler は、各段の training の行だけで fit される（pipeline の中）。
- **C の候補と選び方**：
  - C grid は `logspace(-4, 4, 10)`（lib:32）。
  - inner の BA の平均が最大の C を選ぶ。同点（1e-12 以内）は小さい C にする（lib:120–123）。
- **ラベル**：study。

### fold

- **outer**：v4 の `outer_folds`（v4:107–116）。
  - study × sex の層ごとに、`sha256(study|subject|sex|ext1-fold-v1)` の昇順に並べる。
  - 並びの位置 i に、fold = i mod 5 を割り当てる（prereg:35）。
- **inner**：v4 の `inner_folds`（v4:118–127）。
  - outer の training 側だけで、同じ層ごとに `...|ext1-inner-v1` の昇順に並べ、i mod 4 にする。
  - `lib.inner_folds` は、呼び出しの間だけ差し替えられる（v4:803–809、:817–821）。
- b31 の `lib.outer_folds`（lib:80–91。1 study に 5 人ちょうどを要求する）は、ext1 では使っていない。

### 指標

- **pooled の値**：分析した全被験者の OOF の予測を 1 つにまとめた、`sklearn.balanced_accuracy_score`（lib:126–133、v4:811）。
  - 値は、study ごとの recall の平均。
  - prereg:43 の「維持された study にわたる、OOF の balanced accuracy」に当たる。

### fold は被験者の一覧に結びつくか

- **結びつく。**
  - fold は、層（study × sex）の中での hash の順位で決まる（v4:113–115）。
  - そのため、同じ層の被験者が増減すると、その層の中で後ろの被験者の fold がずれる。
  - ほかの層には影響しない。
- **性別の label も使う。** fold の層が study × sex なので、H1（study の probe）の fold も性別の label に依存する。

### 対になる cohort が 648 人より少ない場合の扱い

code から言える選択肢は 2 つ。どちらにするかは、事前登録で決めることで、CC は決めない。

1. **同じ規則で、fold を作り直す。**
   - `outer_folds(rows)` に、対になる cohort の行を渡せばよい（v4:107）。
   - 決定的で、同じ hash の文字列を使う。
   - ext1 の 648 人の fold とは、欠けた被験者のいる層で違ってくる。
2. **ext1 の fold を、そのまま部分集合に使う。**
   - `lib.nested_cv` は、keys を覆う outer の dict であれば受け付ける（lib:147–162）。
   - inner は v4 の `inner_folds` が、training 側で作り直す（v4:817–821）。
   - fold の大きさは、少し不揃いになる。

あわせて、ext1 の維持の規則にも注意がある。

- study ごとに F 5 人以上、M 5 人以上が要る（v4:130–134、`F_MIN = M_MIN = 5`、v4:98）。
- 維持した study が 8 未満なら STOP（v4:137、`MIN_STUDIES = 8`、v4:99）。
- 被験者が欠けると、ある study がこの条件を割る可能性がある。その扱いも事前登録の事項。

---

## Q5 Q1 の (i) と (ii)

- **共通の部分**（`scripts/b31_posthoc_q1_v1.py`）：
  - **patch の値**（`patch_values`、:47–52）：
    - mu_p は、voxel ごとの時間平均を 216 voxel で平均したもの。
    - sigma_p は、voxel ごとの時間方向の SD（ddof 0）を 216 voxel で平均したもの。
    - どちらも、0 埋めの voxel を含む（Q1 の幾何の依存と同じ）。
  - **cell の特徴**（`cell_features`、:85–93）：
    - f1 は、cell の mu の平均（216）。
    - f2 は、cell の sigma の平均（216）。
    - f3 は、cell の patch の数を N で割った値（216）。
    - あわせて 648 特徴。patch のない cell は 0。
  - **cell の番号**：`flat_cells` = ix·36 + iy·6 + iz（:81–82）。
  - **被験者の値**：18 の clip の平均（`subject_features`、:106–109）。
- **(i) 絶対座標**（`cells_absolute`、:60–66）：
  - 固定の範囲は `ABS_LO = [−77, −115, −49]`、`ABS_HI = [67, 77, 71]`（mm、:37–38）。
  - 各軸を 6 等分する（幅 24、32、20 mm）。
  - 半開区間で、最大値は最後の cell に入れる（:55–57）。
- **(ii) 相対座標**（`cells_normalized`、:69–78）：
  - 被験者ごと、軸ごとに、`floor(6 · (v − min) / (max − min))` で cell を決める。
  - 範囲が 0 の軸は 0 にする。最大値は最後の cell に入れる。
- **範囲の外の扱い**：
  - 凍結の b31 の (i) は、範囲の外の座標があると停止する（`raise ValueError`、:63–64）。
  - ext1 は、事前登録（prereg:31、:120）のとおり、範囲の外の座標を端の cell に入れる。
    - 実装は v4 の `clip_to_abs_range`（v4:221–227）。座標を `np.clip(c, ABS_LO, ABS_HI)` で切り詰めてから、凍結の `cells_absolute` を呼ぶ（v4:724–728）。
    - 範囲の外の patch の数は、被験者ごとに `features_qc.json` に記録される（v4:764–765）。
  - 切り詰めるのは、cell の割り当てだけ。f1〜f3 の値そのもの（mu、sigma）は変わらない。
  - (ii) は被験者自身の範囲なので、範囲の外は起きない。
- **affine の pilot での範囲の外の patch の数**：
  - affine：9 人で [0, 10, 6, 15, 8, 15, 13, 7, 1]。
  - 剛体：[0, 0, 0, 0, 0, 0, 1, 0, 0]。
  - 出典は `artifacts/ext2_pilot_report_v1.md` の「Q1 の範囲の外の patch の数」。
  - affine では範囲の外が増える。端の cell への切り詰めが、ext1 より多く起きる。

---

## Q6 select が決めるもの、affine で変わりうるもの

### select の手順

v4 `select_subjects`（v4:350–385）は、被験者ごとに次の順に進む。

1. **shard の有無**（v4:372–374、:403）：`.tar.done` があり、manifest にある被験者だけを対象にする。
2. **`qc_subject`**（`scripts/b31_primary_v1.py:260–347`）。無効の理由は、次の 4 つ（:336–346）。
   - shard が読めない。
   - plain rest の run がない（`rest_class` は task の label から決まる）。
   - 選んだ run に 16 frame の clip が 1 つもない。
   - 皮質の patch の数が `min_patches` 未満。
     - `min_patches` = context 96 + target 32 = 128（`configs/model.yaml:24–25`、v4:363）。
     - patch の数は `len(layout.bold_grid)`（:285）。
3. **run の選択**（`run_rule_v2`、`scripts/b31_primary_v1_freeze.py:86–90`）：
   - `rest_class == "rest_plain"` の run のうち、(session の順、BIDS の run、file 名) の最小を選ぶ。
   - session の順は `session_key`（:75–83）。
4. **frame の数**：選んだ run に保存されている frame の数（`stored_frames`。`b31_posthoc_q5_v1.py:143`）。
5. **block の数**：M = frames // 16（:144）。M < 18 なら除外する（:145–146）。
6. **K18 と K16 の block**：`even_blocks(M, K)`（`b31_primary_v1_freeze.py:102–107`）。
   - 0〜M−1 を等間隔に K 個取る。
   - start = b · 16、end = b · 16 + 16（`b31_posthoc_q5_v1.py:156–160`）。
7. **記録される幾何の量**：`cortical_patches` と `n_cortical_voxels`（:153）。

### affine の入力で変わりうるもの（code を読んだ範囲）

- **変わりうる。**
  - `cortical_patches`（記録の値）。
  - patch が 128 未満で無効になる可能性。
    - ext1 の 648 人の最小は 566（`artifacts/ext2_feasibility_report_v1.md:101`）なので、離れている。
    - affine では未測定。pilot の 9 人は全員有効。
  - shard が読めないこと（build の失敗）。
  - **builder の被覆の規則**（`min_func_coverage: 0.60`、feasibility report:114）。
    - これで shard に入る run が変わると、run の選択が間接に変わる。
    - pilot では、選んだ run の被覆の、剛体と affine の差は最大 0.00015（pilot report の coverage の節）。
- **変わらない**（code の上で、空間の変換に依存しない）：
  - `rest_class`。task の label から決まる。
  - session と run の順。
  - `stored_frames`。時間方向の処理だけで決まる。
  - したがって、M と、K18、K16 の block も変わらない。
  - ただし、上の「入る run が変わる」場合は除く。
- **pilot の実測**：9 人すべてで、次が剛体と同じだった（pilot report の「select の時間方向の選択」の節）。
  - 選ばれた run
  - frame の数
  - M
  - K18 と K16 の block
- **648 人で全員同じになるかは、分からない。** build の後の select で分かる。

---

## Q7 抽出の時間と GPU

### ext1 の実測

| 項目 | 値 | 出典 |
|---|---|---|
| model の数 | 18（13 checkpoint + random-init 5）を GPU 2 基で 9 個ずつ。各 GPU で 1 model ずつ順に処理 | v4:566（`i % 2 == part`）、log |
| 1 model あたり（648 人、GPU 1 基） | `runtime_seconds` 3,822.0〜3,848.5 秒（約 64 分）。1 人あたり約 5.9 秒 | `artifacts/ext1_results/chain_records/logs/ext1_extract_part0.log` と `part1.log`（各 model の JSON の `runtime_seconds`） |
| 全体の wall-clock | 2026-12-07 09:41:13 → 19:17:26（約 9.6 時間、GPU 2 基） | `chain/CHAIN_STATUS.before_v3.20261208T084446.json` の extract |
| GPU の memory | `peak_vram_gib` 1.4715（18 model すべて同じ） | 同じ log |
| host の memory | peak RSS 5.15〜5.16 GiB / process | 同じ log の `peak_rss` |
| GPU | RTX PRO 6000 Blackwell Max-Q × 2、各 97,887 MiB | `nvidia-smi`（照会だけ） |

### 入力が 1.38 倍のときの見込み（pilot の実測から）

- **pilot の抽出の実測**（`/data1/test/readyneuro/ext2/pilot_v2/logs/extract.log`）：同じ 9 人、1 model ずつ順に。
  - 剛体（rigid_regress、22373h/seed42）：52.2 秒（1 人あたり 5.8 秒）。
  - affine（22373h/seed42）：69.6 秒。
  - affine（random:101）：70.9 秒。
  - affine（hcpya-native/seed42）：69.7 秒。
  - affine（hcpya-mni/seed42）：70.0 秒。
  - VRAM は 1.47〜1.48 GiB。
- **比**：affine / 剛体 = 1.33〜1.36。
  - shard の大きさの比 1.38（pilot report の容量の節）に近い。
- **CC の観察（測定ではない）**：
  - 抽出は、model ごとに 648 人の shard を全部読む。
  - 時間の比が shard の大きさの比に近いので、時間は GPU の計算より、shard の読み込みと展開に支配されている可能性がある。
  - 確かめてはいない。
- **CC の計算**：affine の 1 model（648 人）≈ 3,835 秒 × 1.33〜1.36 ≈ 5,100〜5,210 秒（約 1.42〜1.45 時間）。

### 1 つの GPU で複数の model を並べられるか（code から）

- **code の上では、禁止も実装もされていない。**
  - v4 の `cmd_extract` は、part を 0 と 1 に限っている（v4:563–564）。
  - part の中では、model を 1 つずつ子 process で順に動かす（v4:566–571）。
  - 1 GPU で 2 process 以上にするには、この分け方を変える必要がある（小さい変更）。
  - GPU の検査（v4 `gpu_info`、:442–）は、GPU の同一性（index、UUID、PCI）を確かめるだけ。ほかの process がいないことは確かめていない。
- **memory の上では入る**：1 process は VRAM 1.47 GiB、host 5.2 GiB。
- **分からないこと**：
  - 並べたときに速くなるか。上の観察のとおり、読み込みが律速なら、あまり速くならない可能性がある。測っていない。
  - 並べたときに、bitwise の決定性（GPU の同等性の確認は 1 GPU に 1 process で行った。`artifacts/ext1_results/gpu_equivalence*.json`）が保たれるか。

### model の数と合計の見積もり（CC の計算。GPU 2 基、各 GPU で順に、ext1 と同じ動かし方）

| 対象 | model | GPU 時間の合計 | GPU 2 基の wall-clock |
|---|---|---|---|
| A：affine 648 人 × 24（13 + random-init 5 + hcpya 6） | 24 | 24 × 5,100〜5,210 秒 ≈ 34.1〜34.7 時間 | 約 17.0〜17.4 時間 |
| R：剛体（ext1 の既存の shard）648 人 × hcpya 6 | 6 | 6 × 3,835 秒 ≈ 6.4 時間 | 約 3.2 時間 |
| 合計 | 30 | 約 40.5〜41.1 時間 | **約 20.2〜20.6 時間** |

前提と注意：

- R は「ext1 の剛体の shard」と読んだ。指示書の「R」が別の水準を指す場合は、この行は当たらない。
- hcpya の 6 個（native と mni の seed 42〜44）の重みは取得済み（`artifacts/ext2_hcpya_weights_record_v1.md:15`、:29–34）。
- pilot の 9 人は、648 人の平均を代表するとは限らない。
  - 9 人の剛体の 1 人あたり 5.8 秒は、ext1 の 648 人の平均 5.9 秒に近い。
- 埋め込みの容量（ext1 の実測の 1 人 × 1 model あたり 0.753 MB から、CC の計算）：
  - A は 11.7 GB。
  - R は 2.9 GB。
  - pilot の K6 の E（8.8 GB、18 model）を超える分（hcpya の 2 水準分）は約 5.9 GB。K6 の C（548.1 GB）には入っていない。

---

## Q8 ext1 analysis v4 と chain v3 の、流用できる code

v4 は path を module の定数として持つ（v4:68–94）。このため、関数の多くはそのまま import でき、`cmd_*` は path を変える必要がある。

| 項目 | そのまま import | 小さい変更（何を） | 新しく書く |
|---|---|---|---|
| 性別の識別（H2） | `s3.u5_run`、`s3.within_study_perms`、`s3.perm_p`（set3:233–296）。v4 `h2_rule`（:171–176） | 特徴の組を読む `ext1_feature_sets`（v4:770–797）。path（SEL、EMB、EMB_RANDOM、FEAT、v4:77–82）、model の一覧（hcpya、水準）、`_plan` の selection の場所 | 剛体と affine の差など、ext2 の比較の規則（事前登録しだい） |
| study の識別（H1） | `probe_ba`、`_probe_job`、`outer_folds`、`inner_folds`（v4:107–127、800–821）。`lib.nested_cv`、`lib.metrics`。`h1_rule`（:154–168）は、13 + random 5 + D2 + Q1 の同じ形なら使える | 対になる cohort を作る部分（Q4）。`cmd_analyze`（v4:824–882）の出力の path と、1 回だけの保護 | ext2 の判定の規則 |
| U1 | `s3.r2_study`（set3:83–107） | seed と path | — |
| U2 | `fewshot_ext1`（v4:195–218） | — | — |
| D2 | `bl.simple_stats_subject`。v4 `compute_features(plan, shards_dir)`（v4:711–744）は引数で shard を受ける。pilot v2 はこれをそのまま呼んだ（`scripts/ext2_pilot_v2.py:647`） | `cmd_features`（v4:747–767）の path（FEAT、SEL、SHARDS） | — |
| Q1 | 同上（edge の切り詰めは `compute_features` の中、v4:721–728） | 同上 | — |
| select | v4 `select_subjects(bases, manifest, shards_dir, cohort, available)`（v4:350–385）。引数で shard を受ける | `cmd_select`（v4:388–）の path。manifest の読み先 `ext1_manifest`（v4:341–347）は WORK = ext1 の build に固定（v4:74） | — |
| 抽出 | `run_model` の中身（b31 の `b31_extract_embeddings` を、SHARDS と HF_CACHE を差し替えて使う）。pilot v2 の `stage_extract_one`（`ext2_pilot_v2.py:521–570`）が差し替えの例 | v4 `cmd_extract`（:549–574）の model の一覧（`models()`、v4:437–439 は 13 + 5 に固定）と 2 part の分け方。出力の root | — |
| 検証 | v4 `cmd_verify`（:637–702）の検査の中身 | path と model の一覧。pilot v2 の `embedding_check`（`ext2_pilot_v2.py:850–`）が affine の例 | — |
| 密な baseline | pilot v2 の `dense_candidates`、`coarse`（`ext2_pilot_v2.py:588–632`） | 定義を事前登録で変えるなら、変える | 定義によって |
| 連鎖（chain v3） | `scripts/ext1_unattended_chain_v3.py` の scope と memory の枠組み（`scope_prefix` :144、`LIMITS_GIB` :76、`release_cache` :196 など） | v3 は analyze だけを走らせる（`DONE_BEFORE`、:68）。段の一覧と、v4 への command（:123–137）を、ext2 の段に合わせる。select、extract、verify、features の段は chain v2 にある | — |

---

## Q9 ds007857（取得していない。表と公開の metadata から）

### 出典

- 候補の表：`artifacts/ext2_feasibility/catalog_rerun_v1/ext1_unseen_candidate_studies_v1.csv`（ds007857 の行。性別の列は読んでいない）。
- S3 の file 一覧の cache：`/data1/test/readyneuro/sources/ext2_catalog_v1/listing/ds007857.json`。
  - feasibility の日に取得済みの metadata。今回は新たに取得していない。
  - 同じ場所の `participants.tsv` は開いていない。
- 容量の見積もり：`artifacts/ext2_pilot_estimates_v1.md:45–75`。

### BOLD の run と大きさ

- **被験者**：
  - subject の folder 302。
  - rest を持つ被験者 300、T1w を持つ被験者 300。
  - 適格 298。
  - license は CC0。
- **BOLD の run**（file 一覧からの CC の集計）：
  - 1,196 個。すべて `ses-placebo`。
  - task 別：rest 300、visual 300、motor 299、auditory 297。
  - 被験者あたりの数：4 個が 295 人、3 個が 4 人、2 個が 2 人。
  - rest は、どの被験者も 1 個。
- **BOLD の大きさ**：
  - 合計 59.05 GB。
  - 1 file の中央値 45.9 MB。
  - rest だけなら 18.2 GB。
- **T1w**：585 file、5.66 GB。session が複数ある。builder は、名前の順の最初の T1w を 1 つ使う（`scripts/ext1_acquisition_v1.py:607`）。
- **snapshot の大きさ**：
  - 91.0 GB（候補の表の `snapshot_size_bytes`）。
  - T1w と rest だけなら 23.7 GB。
- **合わない点（分からない）**：
  - 一覧の全 file の合計は 211.0 GB で、snapshot の 91.0 GB と合わない。
  - 一覧に、snapshot の外の file（ほかの version など）が含まれている可能性がある。確かめていない。
- **run の長さ**（frame の数）は分からない。候補の表の `duration` は `duration unverified`。
- **builder の動き**：
  - builder は、task の run を最大 `max_runs_per_subject` まで取る（`scripts/ext1_acquisition_v1.py:390`、:618–645）。
  - 長さの足りない run は落とす（`min_frames`、:390）。
  - ds007857 で何個の run が残るかは、分からない。

### 前処理の時間（298 人 × 2 水準、8 並列）

**CC の計算。実測ではない。**

ext1 の実測は次のとおり（`artifacts/ext2_feasibility_report_v1.md` 8-1）。

- 成功した 648 人で 562.8 core 時間（1 process に 1 thread）。
- 1 人あたり平均 52.1 分、中央値 45.2 分。
- study で 5〜104 分（run の数で変わる）。
- ext1 の BOLD は 4,318 run、raw は 597.7 GB。

ds007857 は、ext1 と比べて run の数が少なく（4.0 対 6.7 / 人）、1 run が小さい（中央値 45.9 MB 対 ext1 の平均 約 138 MB。後者は T1 を含む上限）。

| 物差し | 1 水準 | 2 水準（affine / 剛体 = 1.006。pilot） | 8 並列の wall-clock |
|---|---|---|---|
| 1 人あたり（52.1 分 × 298） | 258.8 core 時間 | 519 core 時間 | 約 65 時間 |
| 1 run あたり（562.8 / 4,318 × 1,188 run） | 154.8 core 時間 | 311 core 時間 | 約 39 時間 |
| raw の 1 GB あたり（0.942 × 64.3 GB） | 60.5 core 時間 | 121 core 時間 | 約 15 時間 |

- **幅は約 15〜65 時間。実際の値は分からない。**
  - 1 人あたりの物差しは、ds007857 の小さい run には大きすぎる見込み。
  - byte の物差しは、T1 の処理（SynthSeg など）の、被験者ごとの固定の時間を落とすので、小さすぎる見込み。
  - 確かめるには、数人の実測が要る。
- **memory**：pilot では、8 並列の build の scope が MemoryMax 180 GiB に 1,242 回当たった（OOM は 0）。pilot report の memory の節。

### 取得の方法と時間

- **ext1 の方法**（`scripts/ext1_acquisition_v1.py`）：
  - `cohort` の段で、S3 の一覧（ETag 付き）と GraphQL から manifest を作る。
  - `fetch` の段で、`https://s3.amazonaws.com/openneuro.org`（:44）から HTTPS で、8 thread で取得する（:334）。
  - 失敗した file は、最大 5 回まで取り直す（`MAX_ROUNDS`、:47）。
  - 最後に、大きさと ETag で確かめる（:346–349）。
  - 起動には `--i-am-the-user-starting-a-long-job` が要る（:312–313）。
- **ds007857 に同じ方法を使えるか**：使える。ただし小さい変更が要る。
  - cohort、manifest、ROOT（:31–37）が ext1 に固定されている。
- **ext1 の取得の時間**（`/data1/test/readyneuro/ext1/logs/ext1_fetch_v1.log`、`FETCH_COMPLETE.json`）：
  - v1 は 3,517 file、233.3 GB。
  - 開始の時刻は log にない（15:55:59 には走っていた）。
  - 確認の完了は 18:19:30。約 2.4 時間で、約 100 GB/h。
  - v2（9,415 file）は 22:18:15 に完了。開始の時刻は記録にない。
- **CC の計算**：
  - BOLD と T1 の約 65 GB なら約 0.7 時間。
  - snapshot の全体 91 GB なら約 0.9 時間。
  - 回線の速さしだいで、分からない。

### 容量の合計と、空きとの比較

**CC の計算。**

| 項目 | GB | 根拠 |
|---|---|---|
| raw | 91.0（上限。BOLD と T1w だけなら約 65） | 候補の表、file 一覧 |
| shard、2 水準 | 約 138（剛体 57.9 + affine 57.9 × 1.38） | `ext2_pilot_estimates_v1.md:52–57` の剛体 57.9 GB に、pilot の実測の比 1.38 を掛けた。記録の見積もり（比 1.0〜1.3）は 115.8〜133.2 |
| 埋め込み | 約 10.8（298 人 × 24 model × 2 水準 × 0.753 MB）。model の数は事前登録しだい | ext1 の実測から |
| 合計（残るもの） | **約 240** | |
| build の一時の scratch | 本番の build は被験者ごとに消す。8 並列で、同時に約 85（pilot で残した 1 人あたり平均 10.66 GB × 8）。最大は分からない | pilot report の容量の節 |

空きとの比較：

- **build の開始時の空き** 1,111.0 GB − affine 648 人の C 548.1 GB = **562.9 GB**。
- **今の空き**（2026-12-08 16:45、build の途中）は 1,087.8 GB。
  - ここから C を引くと 539.7 GB。
  - build の進行分を二重に引くので、控えめの値。
- **pilot の K6 と同じ「空きの 80%」の物差し**：
  - 0.8 × 1,111.0 − 548.1 = 340.7 GB。
  - ds007857 の約 240 GB に、一時の約 85 GB を足すと約 325 GB で、ぎりぎり収まる。
- 上の Q7 の、C に入っていない hcpya の埋め込み（約 5.9 GB）は含めていない。

---

## Q10 BUILD_STATUS（`/data1/test/readyneuro/ext2/build_affine_v1/BUILD_STATUS.json` だけを読んだ。16:45 の時点）

- status：`running`。run_id は `ecd670b39877458fa6df1f2f9d517bfe`。
- 開始：2026-12-08T16:29:50+09:00。
- **done 0、failed 0、failed_E1 0、remaining 648**。
- running（8）：
  - ds008507__12
  - ds008557__21
  - ds008579__20461
  - ds008765__YA005
  - ds008844__9045
  - ds008919__037
  - ds008985__9059
  - ds009062__027
- **canary**：state `pending`、checked 0/9、mismatch なし、canary_E1 なし。
  - canary の 9 人目（ds004665__1031）は、まだ running にない。8 並列の枠を待っていると読める。
- `updated` は開始の時刻のまま（16:29:50）。
  - 被験者が 1 人終わるときに書き換わる。pilot で最も短い running の被験者でも、剛体で 1,065 秒かかった。
  - したがって、16:45 の時点で書き換わっていないのは、記録と矛盾しない。
- free_gb：1111.0（開始の時点の値）。
- tmux の session、scope、`build_affine_v1/` の中のほかの file には触れていない。

---

## Q11（追加）pilot v2 の「密な baseline の候補」の実装の定義

**code**：`scripts/ext2_pilot_v2.py`。

- `coarse`：588–597 行。
- `dense_candidates`：600–632 行。
- `stage_features` から呼ぶ部分：647–655 行。

これは、feasibility の計時の関数（`scripts/ext2_dense_baseline_timing_v1.py:4–6`。「定義は事前登録で決める。計時のための仮のもの」）と同じ縮小。

### 格子の取り方

- **何を等分するか**：
  - BOLD の 2 mm の配列そのもの（`bold_shape` = 97 × 115 × 97）。
  - その voxel の index を、軸ごとに n 等分する（n = 6、12、24）。
- **cell の番号**：`floor(i · n / d)`（d はその軸の長さ）。最後の cell を超えないように `min(…, n−1)` で抑える（:590）。
- **範囲**：
  - 配列の全体（脳の外を含む）。脳の範囲や、mm の固定の範囲ではない。
  - 割り切れないので、cell の幅は不揃いになる（CC の計算）：
    - n = 6 は、97 の軸が 16 か 17 voxel、115 の軸が 19 か 20 voxel。
    - n = 12 は、8 か 9 と、9 か 10。
    - n = 24 は、4 か 5 と、4 か 5。
- **座標系**：
  - 配列の index の空間。
  - world mm への変換（`bold_affine`）は使っていない。
  - その格子は、template（MNI152NLin2009cAsym）の 2 mm の格子（`artifacts/ext2_feasibility_report_v1.md:81`、:103。原点 (96, −132, −78)）。

### cell の値の出し方

- **元の画像**：選ばれた run（selection の `run_key`）の、次の 2 つ（:620–621）。
  - `mean.npy × mean_scale`：z-score の前の時間平均。平均 EPI。
  - `std.npy × std_scale`：TR の再標本化の前の、時間方向の SD。
  - 2 つの member の意味は、feasibility report:52（`codec.py` 285–305、`value_preproc.py` 85–117）による。
- **値を戻す voxel**：
  - bundle の `bold_idx`（脳の mask。皮質だけではない）の位置に、値を戻す（:623–629）。
  - それ以外の voxel は 0。
- **縮小**（`coarse`、:591–597）。各 cell について：
  - 1 行目：脳の voxel（`bold_idx`）だけの、値の平均。
  - 2 行目：cell の全 voxel のうち、脳の voxel の割合（`cnt / tot`）。
- **画像の数**：mean の画像と sd の画像の、それぞれに 3 つの n。
- **patch は使っていない。** 値は voxel から取る。
- **clip で分けない。** run の全体の時間平均と SD を使う。

### patch がない cell の扱い

- この候補には patch の概念がない。
- **脳の voxel がない cell は、平均 0、割合 0**（:594–596。`mean = np.zeros`、`nz = cnt > 0` の cell だけ割る）。

### 配列の形と並び

- **1 つの配列**：float32、形 [2, n³]（:597）。
  - 行 0 は脳の voxel の平均。行 1 は脳の割合。
- **cell の並び**：`i · n² + j · n + k`（:589）。i、j、k は、配列の軸 0、1、2 の cell の番号。
- **key**：`{shard}__{mean|sd}_{n}`（:631）。
  - 例：`ds008507__12__mean_6`、`ds008507__12__sd_24`。
- **被験者あたり**：6 個の配列（2 画像 × 3 つの n）。
  - pilot の 9 人で 54 個（`features_qc.json` の `dense_n_arrays`、:659）。
  - 被験者と key の順は、`np.savez` に渡した dict の順（selection の run の順。:654–655）。
- **重複**：mean と sd の配列の 2 行目（脳の割合）は、同じ被験者で同じ値。
- **保存先**：`<pilot root>/features/<level>/dense_candidates.npz`（:653–655）。
  - level は `affine` と `rigid_existing`（ext1 の既存の剛体の shard）。

### 剛体と affine で、格子の範囲は同じか

- **配列の大きさは同じ。**
  - affine は、pilot の K3 で `bold_shape == [97, 115, 97]` を 9 人で確かめた（`ext2_pilot_v2.py:844`）。
  - 剛体（ext1 の shard）は、計時の 3 人で [97, 115, 97] だった（`artifacts/ext2_feasibility/dense_baseline_timing_v1.json`）。
  - 縮小は配列の index だけで決まる。このため、大きさが同じなら、cell の voxel の範囲は 2 水準で同じになる。
- **builder は、両方の水準で同じ template の格子を使う。**
  - `scripts/ext2_pilot_build_v2.py:534` の `kern.template_grid()`。
  - 違いは、T1 → template の変換の型だけ（:93–96）。
- **world mm の範囲が同じかは、記録で確かめていない。**
  - 2 水準の `bold_affine` が同じであることは、K3 の検査に入っていない（:828–845）。
  - したがって、「同じ」と言えるのは index の範囲まで。mm の範囲は分からない（code の上では同じ template の格子なので、同じはず）。
- **意味の違い**：
  - 剛体の shard では、頭の大きさが被験者のまま。同じ cell でも、被験者ごとに解剖の違う場所を含む。
  - affine では、大きさと線形の形を template に合わせた後の場所になる。

---

## 逸脱と注意

1. **追加の質問（Q11）**：作業の途中で本人から受け、同じ file に加えた。指示書の Q1〜Q10 の範囲の外。
2. **label の集計の表示**：
   - ds007857 の記録を探す grep で、CC が以前に書いた報告の行が画面に出た（`artifacts/ext2_feasibility_report_v1.md:195`、:213、`artifacts/ext1_unseen_feasibility_result_v1.md:56`）。
   - これらの行には、study ごとの適格者の F と M の人数（集計）が書かれている。
   - label の file そのものは開いていない。この回答には、その人数を書いていない（適格の合計 298 だけ）。
3. **`nvidia-smi` の照会**：GPU の名前と memory の量を、1 回だけ照会した。読むだけで、GPU は使っていない。
4. **ds007857 の file 一覧**：feasibility の日に取得済みの cache を読んで、run の数と大きさを数えた。新たな取得はしていない。
5. **pilot v2 の記録**（`/data1/test/readyneuro/ext2/pilot_v2/` の `logs/extract.log`、`pilot_config.json`）を読んだ。`build_affine_v1/` の中は、`BUILD_STATUS.json` だけを読んだ。
6. **実行した script**：Python で開いたのは、JSON と CSV の読み出しと、数の計算だけ。ext1 と b31 の script は、CLI としても import としても動かしていない。
