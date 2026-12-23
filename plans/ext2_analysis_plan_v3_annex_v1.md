# EXT2 解析計画 v3 の付属 v1

- 本文：`artifacts/ext2_analysis_plan_v3.md`。指示書 `CC_instruction_ext2_analysis_plan_freeze_v1.md` の付録 A を、文言を変えずに書き写したもの。
- この付属は、本文を変えない。本文の名指しするものを、code と file の上で特定し、あいまいな点の実装上の解釈を書く。
- 作成：CC、2026-12-08。指示書の F4。
- 行番号は、commit c895160（tag ext2-plan-facts-v1）の時点のもの。
- 略号：
  - v4 は `scripts/ext1_analysis_v4.py`（tag ext1-analysis-code-freeze-v4）。
  - set3 は `scripts/b31_posthoc_set3_v1.py`。
  - lib は `scripts/b31_probe_lib.py`。
  - facts は `artifacts/ext2_analysis_plan_facts_v1.md`（tag ext2-plan-facts-v1）。

---

## 1. GEO の 7 特徴量の、code の中の名前

- D2 の 18 列の名前と順は `D2_FEATURES`（`scripts/b31_baseline_lib.py:15–17`）。計算の順（同 :46–48）と同じ。
- D2 の出力（`compute_features` の `"D2"`、v4:743。ext1 の保存は `/data1/test/readyneuro/baselines/ext1_v1/D2.npy`）は、名前のない [被験者, 18] の配列。列の名前は `D2_FEATURES` の位置で決まる。
- 18 の名前はすべて異なる。GEO は、次の名前の列を、この順で取り出す。

| GEO の順 | 名前 | D2 の列の番号（0 から） |
|---|---|---|
| 1 | `n_patches` | 11 |
| 2 | `coord_mean_x` | 12 |
| 3 | `coord_mean_y` | 13 |
| 4 | `coord_mean_z` | 14 |
| 5 | `coord_sd_x` | 15 |
| 6 | `coord_sd_y` | 16 |
| 7 | `coord_sd_z` | 17 |

## 2. 13 checkpoint と random-init

### 13 checkpoint（EMB）

一覧の正本は `artifacts/b31_decodability_13ckpt_config_v2.yaml`（v4 は `s2.plan13()` で読む。`scripts/b31_posthoc_set2_v1.py:48–51`）。

| id | scale（時間） | weights sha256 |
|---|---:|---|
| readyneuro-747h/seed42 | 747 | `ad56e8fb751f12c2d696e8cc682d11f4ed0f84c8914ae7243a8aa3baf615b96e` |
| readyneuro-747h/seed43 | 747 | `b60b4435fbd8d136e841e9d2a5904031fb27dacd7c308649d67f4d641780d86a` |
| readyneuro-1520h/seed42 | 1520 | `85a445d28eb0ab26a859094079a1c5d0616fee42b4a1df608000b744b24ddfab` |
| readyneuro-1520h/seed43 | 1520 | `b8f6116fbfd957a8dbca9f1b69b4c3dafd3a3ec2f90393667e6b83e9a36af7d8` |
| readyneuro-2984h/seed42 | 2984 | `08a914c9036dc2383b723ced4c1d2b19ec17e3ab14d95da33af323dfbebd472d` |
| readyneuro-2984h/seed43 | 2984 | `3dc7e5f8704a2d96fbdb3d8bda52ca9f36290e7f58c0705690d191b9618f4986` |
| readyneuro-5919h/seed42 | 5919 | `4687cd00fe98c73cd113f99ce9ddc08638cbdf8a769223223412b12b12f898e7` |
| readyneuro-5919h/seed43 | 5919 | `ce5638a20709cabe47c879cffff2b8e36b881d3a3669b84630ac407afb47c423` |
| readyneuro-11837h/seed42 | 11837 | `b28d65e2e1ccc1952e759afcd0d5a088950f30bf24050ff68eb7bc36664f774e` |
| readyneuro-11837h/seed43 | 11837 | `1b0645295866811e8034accd6395c3184cc3b90ed5ef3852c53332f431817053` |
| readyneuro-22373h/seed42 | 22373 | `a8d0e57ea47cc0e5abd518075e76312111c0e972b098b0066e27eb86197b5588` |
| readyneuro-22373h/seed43 | 22373 | `38e6244b31f361b8fb51d7cae1702b24495ec5da851c253c612d07d2f85abb65` |
| readyneuro-22373h/seed44 | 22373 | `5a3fc45dc41dc55a824b59103caed7700cb4cb442700aac557a8b0a6618753f4` |

- HF の repo は `medarc/CortexMAE-ReadyNeuro`、revision `42a31cfb053703cd5d20620699d79d6672ba14a4`（ext1 の抽出の log と同じ）。
- 表現：`mean1024` を、K18 の 18 block で算術平均する（`lib.aggregate_subject`、lib:62–67。ext1 は v4:779–788）。
- ext1 の記録の名前（`ext1_results_v1.json` の `H2.per_feature_set` の key）は、上の id と同じ。

### random-init（RAND）

- seed：101、202、303、404、505（v4:89 `SEEDS`）。
- 構造：`readyneuro-747h/seed42` の config（v4:88 `ARCH`）。
- 確認：初期化の直後の encoder の state dict の sha256 が、b31 と同じ seed のものと一致すること（v4:685–687 の検査）。

## 3. HCPYA の 6 モデル

- 出典：`artifacts/ext2_hcpya_weights_record_v1.md:27–34`、`artifacts/ext2_hcpya_weights_v1.json`。
- 置き場所の root：`/data1/test/readyneuro/ext2/hf_cache/models--medarc--CortexMAE-ReadyNeuro/snapshots/42a31cfb053703cd5d20620699d79d6672ba14a4/`。
- 6 つの `config.yaml` は、byte で同じ（record :36）。

| モデル | path（root からの相対） | weights sha256 |
|---|---|---|
| hcpya-native/seed42 | `hcpya-native/seed42/model.safetensors` | `4f8d8d3fcf34d9493b2002f01666d209477223eebf97f36e844a452fad3a8457` |
| hcpya-native/seed43 | `hcpya-native/seed43/model.safetensors` | `1c3962718e8b40f26e1de00cc68a16616f0a8a6de7ee3e82f70765c0334e8cfc` |
| hcpya-native/seed44 | `hcpya-native/seed44/model.safetensors` | `799bd55ed0a6820bd164f5e83f6d37dd4cb0f98259cc897b9333cf44398f647d` |
| hcpya-mni/seed42 | `hcpya-mni/seed42/model.safetensors` | `3cc3b645ae7ad5fa74702c6f30ed3090a0b639b92f3167a62776cb4467115de0` |
| hcpya-mni/seed43 | `hcpya-mni/seed43/model.safetensors` | `232d14f8bd34268dc0aa47ca335e6afe374b4879d33e36c004b24293526dfa77` |
| hcpya-mni/seed44 | `hcpya-mni/seed44/model.safetensors` | `10c1045d8bbb2c190437915cd63a0b3f99c12f536f72bee7286b9281fdd20a61` |

## 4. 計画が名指しする関数の file と行

| 計画の語 | 関数 | file:行 |
|---|---|---|
| H2 の関数（3.1） | `u5_run` | set3:271–296 |
| 　同、LOSO の fold と標準化 | `loso_folds`、`fit_standardizer` | set3:182–193、59–69 |
| 　同、study で均等な重心 | `centroid_weights(study_balanced=True)` | set3:196–210 |
| 　同、cosine の最近傍 | `loso_predict`、`unit_rows` | set3:213–220、72–73 |
| 　同、BA（あわせた値） | `balanced_accuracy` | set3:48–51 |
| study の probe（S2、S7） | `probe_ba`、`_probe_job` | v4:800–814、817–821 |
| 　同、入れ子の交差検証 | `nested_cv`、`make_pipeline`、`select_c`、`C_GRID`、`metrics` | lib:147–180、106–117、120–123、32、126–133 |
| U2（3.7、S2、S7） | `fewshot_ext1` | v4:195–218 |
| U1（S7） | `r2_study` | set3:83–103 |
| D2、Q1 の計算 | `compute_features` | v4:711–744 |
| 　同、D2 | `simple_stats_clip`、`simple_stats_subject` | `scripts/b31_baseline_lib.py:37–48`、51–52 |
| 　同、Q1 | `patch_values` 〜 `subject_features` | `scripts/b31_posthoc_q1_v1.py:47–109` |
| 　同、範囲の外を端の cell へ | `clip_to_abs_range` | v4:221–227（`compute_features` の中で 724–728） |
| 　同、clip の入力 | `subjects_and_inputs` | `scripts/b31_run_posthoc_baselines.py:32–54` |
| fold | `outer_folds`、`inner_folds` | v4:107–116、118–127 |
| study の保持 | `retained_studies`、`stop_label` | v4:130–134、137–138 |
| select | `select_subjects` | v4:350–385 |
| 　同、規則 | `select_rows`、`qc_subject`、`run_rule_v2`、`even_blocks` | `scripts/b31_posthoc_q5_v1.py:136–162`、`scripts/b31_primary_v1.py:260–347`、`scripts/b31_primary_v1_freeze.py:86–90`、102–107 |
| DENSE の参照の実装（pilot） | `coarse`、`dense_candidates` | `scripts/ext2_pilot_v2.py:588–597`、600–632 |
| SCALE の元の変換 | `TRANSFORM_FILES`、行列式の QC | `scripts/ext2_build_affine_v1.py:62`、301、534 |

## 5. bootstrap の層の並びの順（3.3）

本文が定めない、乱数の使い方の順をここで定める。

1. **乱数**：`rng = numpy.random.default_rng(20261208)` を 1 つだけ作る。主解析の 5,000 回すべてに、この 1 つの流れを順に使う。
2. **層の順**：対の cohort（study の保持の後）の (study, sex) の組を、文字列の昇順に並べる。
   - study は ID の昇順。
   - 同じ study の中では `"F"` が先、`"M"` が後。
3. **層の中の順**：被験者を、subject の ID の文字列の昇順に並べる。
4. **1 回の反復**：層の順に、各層について `rng.integers(0, n_層, size=n_層)` を 1 回引き、その番号の被験者を取る。全層の分を、層の順につないだものが、その反復の標本（重複を含む）。
5. 反復 1 の全層、反復 2 の全層、…、反復 5,000 の全層の順に引く。
6. **共通の使用**：この 5,000 個の標本（番号の列）を、最初に一度だけ作る。R と A、GEO、EMB の 13 checkpoint、および 4 章の副次で bootstrap の区間を出すすべての族に、同じ標本を使う。
7. **ds007857 の解析 1**：別に `numpy.random.default_rng(20261208)` を作る。層は `"F"`、`"M"` の順。層の中は subject の ID の昇順。手順 4〜5 と同じ。

## 6. F2 の整合の確認で書いた解釈

### 6.1 GEO を名前で取り出す（F2 の 1）

- 1 章のとおり、`D2_FEATURES` の位置で取り出す。D2 を計算し直さない。
- R は、ext1 が保存した D2（`/data1/test/readyneuro/baselines/ext1_v1/D2.npy` と `subject_order.csv`）から取り出す。
- A は、A の shard に `compute_features` を当てた D2 から取り出す。
- 座標は 18 の clip で同じ（`layout.bold_centers`、`b31_run_posthoc_baselines.py:48`）なので、clip の平均は 1 つの clip の値と同じ。

### 6.2 `u5_run` を、重複のある標本で呼ぶ（F2 の 2）

- **code を変えずに呼べる。**
  - `u5_run(X, studies, sex, perms)` は、配列の行だけを使い、被験者の ID を見ない（set3:271–296）。
  - 同じ被験者の重複は、同じ study に入る。このため、LOSO で同じ被験者が学習側と評価側に分かれることはない。
  - 重複は、標準化、重心、BA のすべてで重みとして数えられる。bootstrap の意図どおり。
- **bootstrap では `perms=[]`（空）で呼ぶ。**
  - そのとき `p_permutation` は 1.0、`null_mean` は nan（numpy の RuntimeWarning）になる。どちらも使わない。
  - 使うのは `balanced_accuracy_pooled` だけ。
- 主解析の点推定でも、本文は p 値を求めていないので、`perms=[]` で呼んでよい。

### 6.3 DENSE（F2 の 3）

- **計算できる。** shard の情報だけで足りる。
  - 平均画像：run の member `mean.npy` × `mean_scale`。値は z-score の前の時間平均（平均 EPI）。
  - SD の画像：`std.npy` × `std_scale`。値は TR の再標本化の前の時間方向の SD。
  - 出典：builder の `codec.py:297–304`、`value_preproc.py:85–94`（平均は :90、SD は :94）（`/data1/test/readyneuro/sources/ReadyNeuro_ext2_v1/src/readyneuro/tools/`）。
- **「脳の voxel」の mask**：bundle の `bold_idx`。
  - 被験者に 1 つの mask で、すべての run で共通（value_preproc.py:92–93 の注記「the func mask stays the full structural mask, so a subject's every run shares one voxel order」）。
  - 作り方は facts の Q11 と、`artifacts/ext2_feasibility_report_v1.md` 4-5 節による。
- **run の平均**：select は被験者ごとに run を 1 つだけ選ぶ（`run_rule_v2`）。
  - そのため、本文の「run ごとに計算し、run の間で平均する」は、選ばれた 1 つの run の値になる。
- **(b) の性質**：(b)（脳の voxel の割合）は、mask が被験者に 1 つなので、run によらない。
- **FOV の外の voxel**：mask の中にあって、その run の FOV の外にある voxel も、(a) の平均に入れる（保存されている値のまま）。除かない。
- **cell の並び**：本文の「後ろの軸が先に進む順」は、番号 `i·n² + j·n + k`（`ext2_pilot_v2.py:589` と同じ）。
- **member がない場合**：`mean`、`std` の member は、codec では省略可能（codec.py:297–304）。
  - 確かめたのは、pilot の affine 9 人、剛体 9 人と、計時の 3 人だけ。
  - 本文は、member がない被験者の扱いを定めていない。
  - 実装は、member がない被験者があれば、黙って除かずに止まり、報告する。

### 6.4 SCALE（F2 の 4）

- **計算できる。**
  - build は、被験者ごとに `<root>/affine/transforms/<key>/` に `t1_to_mni.lta`、`t1_to_mni.mat`、`mni_to_t1_ras.txt` を保存する（`scripts/ext2_build_affine_v1.py:21`、62）。
- **使う行列**：`M = mni_to_t1_ras.txt`（4×4。template → T1 の、world mm（RAS）の間の行列）。
  - T1 → template の線形部分は `L = inv(M[:3, :3])`。
  - build の QC の行列式（`det_T1_to_template = 1 / det(M[:3, :3])`、`ext2_build_affine_v1.py:301`）と同じ量。
  - E3 で行列式は 0.5〜2.0 に限られる（:534）。このため正で、対数が取れる。
- **SCALE1** = `ln det(L)` = `−ln det(M[:3, :3])`。
- **SCALE3** = `L` の特異値 3 つの自然対数を、大きい順に並べたもの。
- **行列式の妥当性**：pilot では、この行列式と、出力と native の脳 mask の体積の比が、3.5e-4 以内で一致した（pilot report の K2）。

### 6.5 ext1 の fold を部分集合に使う（F2 の 5）

- **そのまま使える。**
- **outer**：ext1 が分析した 648 人の行で `outer_folds`（v4:107–116）を作る。ext1 と同じ割り当てで、`ext1_results_v1.json` の `oof_predictions` の fold の列にも記録がある。
  - その dict を、対の cohort の key で引いて使う。
  - `lib.nested_cv` は、key を引くだけなので、余分な key を含む dict を受け付ける（lib:147–162）。
- **inner**：本文の「fold を作り直さない」を、inner にも当てる。
  - `inner_folds(rows648, outer648, f)`（v4:118–127）を 648 人の行で作り、対の cohort の key で引く。
  - 対の cohort の行で作り直すことはしない。
- **study の保持**：処理計画 v1（`artifacts/ext2_processing_plan_v1.md:55`）で落ちる study があれば、その被験者を除く。fold の割り当ては変えない。

### 6.6 U2 を A の特徴量で呼ぶ（F2 の 6）

- **そのまま呼べる。**
  - `fewshot_ext1(X_A, keys, labels, outer648, m)`（v4:195–218）。
  - `outer` は 6.5 の 648 人の dict を使う。
- labels は study。3.7 は m = 1。S2 は m = 1 と 4。

### 6.7 ext1 の記録と 3.10 の一致の確認（F2 の 7）

- `artifacts/ext1_results/ext1_results_v1.json` の `H2.per_feature_set[<名前>].balanced_accuracy_pooled` に、D2 と 13 checkpoint の値がある。
- 本文の 0 章の値と一致する。
  - D2 は 0.771245。
  - 13 checkpoint は 0.778368（22373h/seed44）〜 0.805395（11837h/seed42）。
- **「一致」の解釈**：差の絶対値が 1e-12 以下（ext1 の `TOL`、v4:95）。
  - 同じ入力、同じ関数、決定的な計算なので、同じ値になるはず。

### 6.8 そのほか（F2 の 8）

- **SCALE1 の 1 次元での cosine（S3、5 章の解析 2）**：
  - 1 次元では、標準化の後の値と重心の cosine は ±1 になる。分類は「標準化の後の値の符号と、符号が同じ重心の性別」になる。
  - 実質の閾値は、学習側の平均（重心の中点ではない）。
  - 2 つの重心が同じ符号なら、全員が同じ性別（classes の順の先、`"F"`）になり、BA は 0.5 になる。
  - 本文の手順のとおりに実装する。この性質は、結果を読むときに併記する。
- **S4 の ridge**：
  - 強さの候補は [0.01, 0.1, 1, 10, 100, 1000, 10000]。
  - 実装は sklearn の `Ridge`（切片あり）。`StandardScaler` は学習側で当てる。
  - 平均二乗誤差：学習側の中で study を 1 つずつ外し、外した study の予測をすべてつないだ全体で計算する。
  - 同点は、強い方（大きい値）を選ぶ（ext1 の `select_c` と同じ向き）。
  - 目的の量 SCALE1 は、A の build の値を R と A の両方で使う。
- **3.3 の分位点**：`numpy.quantile` の既定（`method="linear"`）。
  - ρ で、分母が 0 以下の反復は、下限の計算では −∞、上限の計算では +∞ に置く。
  - 補間に無限大の値が関わる場合、その端を無限大とする（nan にしない）。
- **S5 の「fold の中で」**：`u5_run` の LOSO の fold（study を 1 つずつ外す）。
- **5 章の除外**：
  - ds007857 の R にも、E1（build の失敗）、E2（coverage）、E5（select の規則）を当てる。
  - E3 と E4 は、本文のとおり A だけに当てる。
- **5 章の解析 1 の学習側**：
  - ext1 の対の cohort の全被験者で、`fit_standardizer` と `centroid_weights(study_balanced=True)` を作る（set3 の関数）。
  - ds007857 の全員を、cosine の最近傍で分類する。
- **5 章の解析 2 の重心**：単一の study なので、性別ごとの単純な平均（`centroid_weights(study_balanced=False)` と同じ）。
