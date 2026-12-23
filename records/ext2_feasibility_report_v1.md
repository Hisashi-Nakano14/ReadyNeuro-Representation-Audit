# EXT2 feasibility 報告 v1（読解と棚卸しのみ）

- 作成日: 2026-12-08（CC）。指示書: `artifacts/CC_instruction_ext2_feasibility_v1.md`
- 判定の基準: `artifacts/ext2_feasibility_criteria_v1.md`（付録 A の書き写し。commit `2bfc041`、tag `ext2-feasibility-criteria-v1`、DigiCert の時刻 2026-12-08 01:12:57 GMT。T2 以降はこの後に始めた）
- 数値の全体: `artifacts/ext2_feasibility_report_v1.json`。作業の記録: `artifacts/ext2_feasibility/`
- **builder は変えず、動かしていない。解析はしていない。** label（性別、年齢、Manufacturer）を、embedding、幾何の統計、密な特徴量と結合した処理はない。
- 結果の向きは前提にしていない。

---

## 1. 判定の label と C1〜C4

**判定: `GO_TO_PILOT`**（経路 A で C1〜C4 がすべて「成立」）

label は CC が付けたものです。先へ進むかどうかは本人が決めます。

| 条件 | 経路 A（raw から作り直す） | 経路 B（中間生成物から） | 経路 C（既存の入力に後から変換） |
|---|---|---|---|
| C1 切り替え | **成立**。変えるのは `preprocess/openneuro.py` の 1 か所だけ: 133 行 `mri_synthmorph register -m rigid …`（関数 `rigid_register`、131–135 行）を、T1 → template の呼び出し（251 行、`_anat`）だけ `-m affine` にする。平均 EPI → T1（315 行、`_one_run`）は剛体のまま。道具は affine を持つ（`mri_synthmorph register --help` の `-m model … (joint, deform, affine, rigid)`、container に `synthmorph.affine.2.h5`）。ほかの段（N4、SynthSeg、mcflirt、合成と 1 回の再標本化、finalize、codec）は同じコード、同じ設定 | **不成立**。中間生成物が残っていない（C3 を参照）ので、手順を組めない | **不成立**。既存の shard は、z-score、TR の再標本化、int8 の量子化の後の値で、位置合わせ以外の段（finalize の値の処理、mask と被覆の判定）の順序と入力が変わる。builder の中に、この経路のコードはない（新しく書く必要がある） |
| C2 互換 | **成立**（読解の範囲）。shard は同じ finalizer（`finalize_pretrain.py`）と codec（`SCHEMA_VERSION = 3`）で作られ、schema は同じ。抽出の側で変えるのは、shard の場所（`b31_extract_embeddings.SHARDS`）と、新しい shard の上で選択の段をやり直した選択の表の場所だけ。抽出のコードは、patch の数を選択の表と照合する（`b31_extract_embeddings.py` 206 行）ので、選択の表は新しい shard から作る必要がある | — | 読解だけでは判断できない（作る shard の形しだい） |
| C3 元データ | **成立**。648 人の raw は、取得の記録（`fetch_verification_v2.csv`）の 9,314 file（T1w 648、BOLD 4,318、sidecar 4,322、dataset の metadata 26）がすべて存在し、大きさも 9,314 / 9,314 一致（597,698,100,493 byte）。hash は再計算していない（`artifacts/ext2_feasibility/raw_check_v1.json`） | **不成立**。builder は被験者ごとに scratch を消す（`driver.py` 373–374 行 `evict`）。648 人すべてで `build/work/<key>/scratch/` は空。残っているのは `results/subjects.json` だけ | 成立（648 人の shard と `.done` がすべてある。390,901,391,360 byte） |
| C4 容量 | **成立**。affine 1 水準の追加は約 0.40〜0.52 TB（shard 0.39 TB を基準に、脳の voxel の数が template の大きさに合わせて変わる分の幅 +0〜30% を見込む。embedding 8.8 GB、特徴量 7 MB を加える。作業中の scratch は被験者ごとに消える）。/data1 の空き 1,131,092,328,448 byte の 80% = 0.905 TB 以下 | — | 成立（約 0.4 TB） |

- C1〜C3 は、同じ経路（A）で成立しています。
- 根拠の file と行は、2 章と 9 章にも書きました。

---

## 2. 経路 A、B、C の比較

| | A: raw から作り直す | B: 中間生成物から位置合わせ以降 | C: 既存の shard に後から変換 |
|---|---|---|---|
| 可否 | 可 | **不可**（中間生成物なし） | 技術的には可。ただし基準の C1 を満たさない |
| 変えるコード | `preprocess/openneuro.py` の T1 → template の 1 か所（133 / 251 行）。加えて、被験者ごとの変換を保存する仕組み（scratch が消える前に写す。builder の変更か wrapper） | builder を段の途中から始められるようにする変更が要る。今の driver は raw の取得から始まる | 新しい script を全部書く: shard の T1 の層（template の格子の上、z-score 済みの int8）を template に affine で合わせ、BOLD の値、mask、seg を再標本化し、詰め直す |
| 補間の回数（BOLD の空間） | 1 回（今と同じ。動き、EPI → T1、T1 → template を合成して 1 回。`_one_run` 318–325 行） | 1 回 | **2 回**（既存の 1 回 + 後の変換） |
| 必要な元データ | raw（T1w、BOLD、sidecar）、template、道具 | 被験者ごとの moco、平均 EPI、T1 の brain、変換 | 既存の shard（T1 の層、BOLD、mask、seg） |
| 残っているか | **全部ある**（9,314 / 9,314、597.7 GB。道具は `/data1/test/readyneuro/tools/ext1/`） | **ない**（648 / 648 の scratch が空） | ある（648 / 648） |
| 対照 | 剛体の作り直しで、既存の shard との回帰の確認（pilot） | — | **「再補間だけ」の対照が要る**（同じ補間を幾何を変えない変換でかけたもの） |
| 危険 | 前処理が長い（約 50 時間、10 core。6 章）。SynthMorph の affine は ext1 で一度も使っていない（9 章）。被験者の除外（被覆、GM の数、patch の数）が剛体と変わりうる | — | 量子化された、z-score 済み、TR の再標本化の後の値を補間するので、剛体の条件と同じ処理の順序にならない。被覆の判定（`in_fov`）を作り直せない（raw の FOV の情報がない）。T1 の層が int8 で、位置合わせの精度が落ちる可能性 |

経路は選んでいません。比較だけです。

---

## 3. P1〜P6 の正誤

| 番号 | F の前提 | 正誤 | 根拠 |
|---|---|---|---|
| P1 | builder の位置合わせは 6 自由度の剛体で、変換の種類を設定で切り替えられる可能性がある | **前半は正しい。後半は誤り。** 剛体（`mri_synthmorph register -m rigid`、回転と平行移動の 6 自由度）。変換の種類は config の key ではなく、コードに固定されている（`preprocess/openneuro.py` 133 行。`dataset_configs/openneuro.yaml` 27–28 行に「Grid geometry and N4 are FIXED in the from-raw kernel …, not config knobs.」）。ただし道具は `-m affine` を持つので、コードの 1 か所の変更で切り替えられる | `preprocess/openneuro.py` 1–33 行、131–135 行、251 行 |
| P2 | 任意の生データを MNI に標準化する処理は、公開コードに含まれていない。原論文の MNI 条件は、各データセットが配布する前処理済みデータを読んでいる | **正しい。** from-raw の kernel は `openneuro.py` だけで、剛体まで。MNI の core（`preprocess/hcp.py`、`fmriprep_dx.py`、`nsd.py`、`aabc_vendor.py`）は、配布元の MNI のデータと warp を読む（HCP: 配布の MNI の BOLD と `acpc_dc2standard` の warp。ABIDE、ADHD200、PPMI: fMRIPrep の MNI152NLin6Asym の出力。NSD: NSD 自身の warp）。`openneuro.yaml` 8–9 行に「An `mni` store means a nonlinear template warp, which raw BIDS (no shipped warp) cannot produce.」 | 2-9 を参照 |
| P3 | `hcpya-native` と `hcpya-mni` の重みが公開されている。所在と revision は未確認 | **正しい。** HF `medarc/CortexMAE-ReadyNeuro`、revision `42a31cfb053703cd5d20620699d79d6672ba14a4`（b31 と ext1 で固定したもの）に、`hcpya-native/seed42〜44`、`hcpya-mni/seed42〜44` がある（各 1,211,731,968 byte） | 5 章 |
| P4 | 既存の shards から、被験者ごとの平均画像を再構成できる | **正しい。** shard の run ごとの block に `mean.npy`（z-score の前の時間平均。平均 EPI）と `std.npy`（TR の再標本化の前の時間方向の SD）があり、bundle の `bold_idx`（脳の mask）、`bold_affine`、`bold_shape`（97 × 115 × 97）で、モデルの入力の 2 mm の格子に戻せる。3 人で確認 | `codec.py` 285–305 行、`value_preproc.py` 85–117 行、6 章 |
| P5 | 新しい study で Tier A を満たしたのは 11。10 を事前登録し、9 が残った。除外は ds008942（撮像範囲）と ds007544（ds008557 と同じ project） | **正しい。** ext1 feasibility の new の Tier A は 11。ds007544 は事前登録に入れなかった（`ext1_prereg_plan_v1.md` 14 行）。ds008942 は 33 人全員が被覆率 60% 未満（29.0〜45.4%）で前処理の出力が空（`ext1_ds008942_preprocess_failure_v1.md`） | 7 章 |
| P6 | 未使用で Tier A を満たす study は数個以下 | **正しい。** 未使用（b31、ext1、ds007544、pretraining のどれでもない）で Tier A を満たすのは 3（すべて older）。そのうち 2 は既使用の study と同じ研究室で別枠、候補は 1（ds007857、298 人）。new の未使用の Tier A は 0。今日の再抽出でも新しい study はない | 7 章 |

---

## 4. mask と patch の決まり方。affine で幾何の統計が定数になるか

### 4-1 処理段の一覧（raw の BIDS から shard まで。T2 の 2-1）

| 段 | 道具と version | 主な設定 | 入力 → 出力 | 中間生成物 |
|---|---|---|---|---|
| 0 取得 | driver の `_fetch`（ext1 は local の raw を scratch に複写） | — | raw の mirror → `scratch/<key>/raw/` | 消える |
| 1 N4 | ANTs 2.6.5 `N4BiasFieldCorrection` | `-d 3 -s 4` | T1w → `t1_n4.nii.gz` | 消える |
| 2 分割 | FreeSurfer 8.2.0 `mri_synthseg` | `--robust --cpu --threads 1` | → `seg.nii.gz`（aseg） | 消える |
| 3 再格子化と脳の切り出し | `mri_convert -rl <seg> -rt cubic -odt float`、`mri_mask` | | → `t1_1mm`、`t1_brain` | 消える |
| 4 T1 → template | `mri_synthmorph register -m rigid -j 1 -t <lta>`、`lta_convert --outfsl` | 剛体 6 自由度。target は template の brain | → `t1_to_mni.lta / .mat` | 消える |
| 5 動き補正 | FSL `mcflirt` 2111.0 | `-meanvol -mats` | BOLD → 平均 EPI、frame ごとの行列 | 消える |
| 6 EPI → T1 | `mri_synthmorph register -m rigid` | 剛体 | → `epi2t1_<i>.mat` | 消える |
| 7 合成と 1 回の再標本化 | nitransforms 25.1.0、scipy `map_coordinates`（order 1） | 変換を合成して 1 回 | raw BOLD → 2 mm の格子の `*_desc-preproc_bold.nii`（float32）と mask | 消える |
| 8 finalize | `finalize_pretrain.py` | 被覆 60%、GM 500 voxel、z-score、TR 1.0 s へ、int8 | → shard（`train/native/<key>.tar` + `.done`） | **shard だけが残る** |

- 中間生成物の path と容量: 648 人すべてで `/data1/test/readyneuro/ext1/build/work/<key>/scratch/` は空（work 全体で 2.9 MB、`results/subjects.json` だけ）。

### 4-2 位置合わせ（2-2）

- 道具: SynthMorph（FreeSurfer 8.2.0 の container）。コマンド行: `mri_synthmorph register -m rigid -j 1 -t {out_lta} {moving} {fixed}` の後、`lta_convert --inlta {out_lta} --outfsl {out_mat} --src {moving} --trg {fixed}`（`preprocess/openneuro.py` 131–135 行）。
- 自由度: 6（剛体）。大きさは変わらない（コードの冒頭の説明「rotation and translation only, size-preserving」）。
- 動かす画像: T1w（N4 の後、SynthSeg の脳で切り出した `t1_brain`）を、template の brain（`desc="brain"`）に合わせる。平均 EPI は、同じ被験者の T1 の brain に剛体で合わせる（別の位置合わせ）。
- 目標: templateflow の **MNI152NLin2009cAsym**、1 mm（T1 の格子 193 × 229 × 193）。BOLD はその 2 倍の **2 mm の格子（97 × 115 × 97）**。LAS に向きを直す（`to_las`）。
- 被験者ごとの変換: **保存されていない**。scratch に書かれ、被験者ごとに消える。shard には変換がない（bundle にあるのは格子の affine だけ）。

### 4-3 切り替え（2-3）

- affine（12 自由度）: `preprocess/openneuro.py` 133 行の `-m rigid` を `-m affine` にする。ただしこの関数は 251 行（T1 → template）と 315 行（EPI → T1）の両方から呼ばれるので、関数に引数を足して、251 行の呼び出しだけを affine にする。`lta_convert --outfsl` と `fsl_to_ras`（nitransforms の FSL 形式の読み込み）は 12 自由度の行列を扱える。
- 同じ道具（SynthMorph）で:
  - 非線形: **可**（`-m deform` または `-m joint`。container に `synthmorph.deform.3.h5`、3.5 GB）。ただし変換が行列でなくなり、合成と再標本化（`resample_bold_to_file` は frame ごとの 4×4 の行列を前提とする）と、mask の移動（`label_grid`）を作り直す必要がある。`lta_convert --outfsl` は使えない。
  - 7 自由度（全体の拡縮だけ）、9 自由度: **SynthMorph にはない**（model は joint、deform、affine、rigid の 4 つ）。同じ環境の ANTs 2.6.5 の `antsRegistration` には `Similarity`（7 自由度）があるが、9 自由度はない。FSL の `flirt`（`-dof 7 / 9`）は導入されていない（`fsl-mcflirt` だけ）。

### 4-4 補間の回数（2-4）

- BOLD の空間: **1 回**。動き補正の frame ごとの行列、EPI → T1、T1 → template を合成し（`mni_to_mean = epi2t1 @ mni_to_t1`、frame ごとに動きの行列を掛ける。318、323 行）、raw の BOLD から 2 mm の格子へ 1 回だけ線形補間する（`resample_bold_to_file`、order 1）。mcflirt が作る補間済みの系列は、平均 EPI（位置合わせの目標）を作るためだけに使われる。
- BOLD の時間: finalize で、voxel ごとの z-score の後、TR が 1.0 s でない run は 3 次の補間で 1.0 s に再標本化（間引くときは anti-alias の filter）。
- T1: 2 回（`mri_convert -rl`（3 次）で SynthSeg の格子へ、続いて template の格子へ線形）。label（aseg）: 最近傍で template の 1 mm の格子へ。2 mm は `[::2]` の間引き（補間なし。格子が 2 倍で入れ子になっていることを assert で確かめている。264–268 行）。

### 4-5 mask と patch（2-5）

- 脳の mask: **被験者自身のデータから作る**。被験者の T1 の SynthSeg の label が 0 でない voxel を、T1 → template の変換で template の格子へ（最近傍）。BOLD の格子では、run ごとに「脳 ∩ その run の FOV（時間方向の |値| の最大が 0 より大きい voxel）」を作り、run の和集合を被験者の mask にする（`finalize_pretrain._union_func_masks`）。template の固定の mask は使っていない。
- 灰白質: aseg の label（GM は 18 種、皮質は 3 と 42）。
- patch: 皮質の灰白質の mask（`bold_cortical_gm`）を、2 mm の格子の index 0 から 6 × 6 × 6 voxel（12 mm）の cell に区切り、cell の中の皮質の voxel の割合が 0.1 を超える（216 のうち 22 以上）cell を patch にする（`src/fmrifm/pretrain_data.py` 122–147 行。`patch_valid_fraction_threshold: 0.1`）。格子は全員で同じ（97 × 115 × 97 を 102 × 120 × 102 に詰め、17 × 20 × 17 = 5,780 cell）。**どの cell が patch になるかが被験者で変わる。**
- patch の数が被験者で変わる理由: 剛体は大きさを保つので、皮質の体積と形（頭の大きさ、萎縮、皮質の厚さ）と、BOLD の FOV の被覆（`in_fov`）がそのまま patch の数に出る。ext1 の 648 人で 566〜941（四分位 688 / 736 / 788、変動係数 0.094。`final_runs.csv` の `cortical_patches`。label は使っていない）。
- 座標: patch の中心の voxel index を、bundle の `bold_affine` で world mm に直したもの（`world_coordinates`）。template の座標系（MNI152NLin2009cAsym、2 mm の格子の原点 (96, −132, −78)）。
  - D2 の座標の平均と SD（`b31_baseline_lib.py` 47–48 行）: 被験者の patch の中心の、軸ごとの平均と SD。剛体の後の、皮質の分布の重心と広がり（大きさは被験者のまま）。
  - Q1 の固定の範囲（x −77〜67、y −115〜77、z −49〜71 mm）: b31 の 105 人の patch の中心の範囲の和集合（`artifacts/b31_posthoc_spatial_baseline_spec_draft_v1.md` 18 行）。6 × 6 × 6 の cell に分け、cell ごとに patch の時間方向の平均と SD の平均、patch の数の割合を数える（`b31_posthoc_q1_v1.py`）。ext1 では、範囲の外の patch を端の cell に入れた（13 人に範囲外の patch があった。`features_qc.json`）。
- **affine にしたとき、これらは被験者の間で定数になるか: ならない。** コードから言えること:
  - 格子と、patch の候補の cell の位置（world mm）は、剛体でも affine でも全員で同じ。
  - affine は、脳の全体の大きさと線形の形（拡縮とずれ）を template に合わせるので、patch の数、座標の平均と SD、Q1 の f3 の被験者の間の変動は、剛体より小さくなると予想される。
  - しかし、残る変動の源がコードの中にある: (1) 皮質の mask は被験者自身の SynthSeg から作る（萎縮や皮質の厚さ、線形では合わない折り畳みの形の違いが残る）。(2) mask は FOV の被覆（`in_fov`）と run の和集合で決まる。(3) 0.1 の閾値で cell を数える離散化。(4) 位置合わせの誤差。
  - どれだけ小さくなるかは、コードからは言えない。pilot で測る（label と結合せずに）。

### 4-6 被覆の判定（2-6）

- 被覆率 = |run の FOV ∩ 解剖の脳| / |解剖の脳|（2 mm の格子。`finalize_pretrain._coverage_ok`、`min_func_coverage: 0.60`）。分子と分母の両方が同じ変換で template の格子に移る。線形の変換は体積を一様に |det| 倍するので、比はほぼ変わらない（違いは格子の離散化と、格子の端での切れだけ）。
- したがって、affine にしても 60% の基準による除外はほぼ同じと予想される。ds008942（29〜45%）は affine でも除外される見込み。

### 4-7 公開コードの MNI と、評価時の plugin（2-9）

- 任意の生データを MNI に標準化する処理は、**公開コードにない**（3 章の P2）。
- 評価時に前処理を選ぶ plugin（`src/brainmarks/datasets/*_readyneuro.py`、`_base.py` の `VolumeClipDataset`、`_valid_spaces = ("native", "mni")`）は、前処理をしない。`eval_root` の下の `func.<space>.arrow/<split>/` と `anat.<space>.arrow/<split>/` の、**作り済みの store のどちらを読むか**を切り替えるだけ（`eval_store.py` 51–56 行）。`native` の store は from-raw の剛体の core、`mni` の store は配布元の MNI のデータを読む vendor の core で作られる。

---

## 5. `hcpya` の重み

| | hcpya-native | hcpya-mni |
|---|---|---|
| HF の repo | `medarc/CortexMAE-ReadyNeuro` | 同じ |
| revision | `42a31cfb053703cd5d20620699d79d6672ba14a4`（b31、ext1 で固定したもの。**含まれる**） | 同じ |
| file | `hcpya-native/seed{42,43,44}/model.safetensors` と `config.yaml` | `hcpya-mni/seed{42,43,44}/…` |
| 容量 | 各 1,211,731,968 byte（seed42 の sha256 `4f8d8d3f…a8457`） | 各 1,211,731,968 byte（seed42 の sha256 `3cc3b645…de0`） |
| 取得 | seed42 の 2 個（合計 2.42 GB、上限 10 GB 以内）を `/data1/test/readyneuro/ext2/hf_cache/` に取得 | 同じ |
| 照合 | sha256 が MANIFEST と tree の LFS の oid に一致、`config.yaml` の git blob が tree に一致、metadata `artifact: fmrifm-encoder`、`step: 200000`、196 tensor | 同じ |
| strict の読み込み（CPU） | **可**（`fmrifm.checkpoint.load_weights`、`model.encoder.load_state_dict(…, strict=True)`） | **可** |
| 合成入力 1 個の forward（CPU、4 thread） | 5.7 秒。出力 [4, 650, 1024]、有限 | 5.6 秒。同じ |

- config の比較: `config.yaml` は、hcpya-native、hcpya-mni、13 checkpoint（6 個の seed42 を確認）で **byte 単位で同一**（sha256 `9cc3102a…`）。architecture（ViT-L、dim 1024、24 層、16 head）、patch size 6、temporal patch 4、入力の形（16 frame × N patch × 216 voxel）、正規化（`clip_value 3.0`、`clip_frames 16`、`patch_valid_fraction_threshold 0.1`）、座標（world mm の patch の中心に回転の位置符号、`pos_max_wavelength 640`）は同じ。違うのは重みと学習のデータだけ。
- `hcpya-mni` の学習の入力（model card 37–39 行と `preprocess/hcp.py`）:
  - 元データ: HCP の minimal preprocessing の MNI のデータ（配布元の FNIRT による**非線形**の標準化）。
  - 座標系と格子: FSL の **MNI152NLin6Asym**、1 mm の格子 182 × 218 × 182（原点 (90, −126, −72)）、BOLD は 2 mm の格子 91 × 109 × 91（`iso_ref`）。native の 2009cAsym の格子（97 × 115 × 97）とは別。
  - BOLD: 配布の MNI の BOLD を 2 mm の格子へ線形で再標本化。
  - mask: 被験者の acpc の T1 の SynthSeg を、配布の `acpc_dc2standard` の warp（非線形）で MNI に移したもの（最近傍）。皮質の灰白質の label 3、42。
  - `hcpya-native` は、HCP の raw（`T1w_MPR1` と unprocessed の BOLD）を、OpenNeuro と同じ from-raw の kernel（剛体、2009cAsym）で作ったもの（`dataset_configs/hcp_ya-native.yaml`）。
- 抽出の経路（3-5）: model class は変えない。変える箇所は、(1) checkpoint の registry（id、hf_repo、hf_revision、file、sha256、step）に 2 つを足した新しい版の設定（今の registry は `artifacts/b31_decodability_13ckpt_config_v2.yaml`。凍結済みなので新しい file にする）、(2) 重みの場所 `b31_extract_embeddings.HF_CACHE`（今は `/data1/test/cache/huggingface`）を ext2 の cache に向けるか、同じ cache に置く、の 2 つ。`verify_checkpoint` は固定の tree（`tree_42a31cfb.json`）を見るので、hcpya の entry もそのまま照合できる。`--checkpoint` の choices は、既存の wrapper（`b31_extract_13ckpt_v2.patch_pilot_module`）が外している。
- 注意（model card 174–176 行）: hcpya の model は、HCP-YA の Task21 の probe の学習の run を含むデータで学習されている。HCP-YA の利用条件（WU-Minn HCP Open Access Data Use Terms）が付く。

---

## 6. 密な baseline

- **作れる。** 4-1（P4）のとおり、shard の run ごとの `mean.npy`、`std.npy`（float16 と scale）と bundle の `bold_idx`、`bold_shape` から、モデルの入力の 2 mm の格子（97 × 115 × 97）の上に、平均画像と時間方向の SD の画像を戻せる。値のある voxel は脳の mask（皮質だけではない）。
- Q1 との違い（4-2。Q1 の定義は `scripts/b31_posthoc_q1_v1.py` 47–108 行）:

| | Q1（648 特徴） | 密な baseline |
|---|---|---|
| 元の値 | encoder に渡す入力（voxel ごとの z-score の後、frame ごとに標準化、±3 で clip）。生の信号の強さは残らない（spec の f1 の説明「not raw signal intensity」） | z-score の前の、生の強さの時間平均（平均 EPI）と、時間方向の SD |
| 場所 | 皮質の灰白質の patch（12 mm の cell、22 voxel 以上）だけ | 脳の mask の全体 |
| 格子 | patch の中心の world mm を、固定の範囲（144 × 192 × 120 mm）の 6³ の cell に割り当て | 2 mm の格子を粗くした 6³、12³、24³（候補。定義は事前登録で決める） |
| 値 | cell ごとに、patch の時間方向の平均と SD の平均、patch の数の割合 | cell ごとの平均画像と SD の画像の値（と脳の voxel の割合など。未定） |
| clip | 16 frame の clip ごと（K = 18）に計算して平均 | run（または被験者）ごと |

- 計時（4-3）: 対象は ext1 の 9 study を ID 順に並べた最初、5 番目、最後の study（ds004665、ds008765、ds009062）の、被験者 ID 順の先頭の 1 人ずつ（ds004665__003、ds008765__OA001、ds009062__002）。
  - shard から読んだのは、bundle の 2 つの小さい member と、run ごとの `mean.npy`、`std.npy`（1.2〜7.8 MB）だけ。大きな `values.npy` は読んでいない。
  - 再構成と、3 つの格子への縮小（2 つの変種 × 2 つの画像）: 1 人あたり **0.10〜0.12 秒**、3 人で 0.34 秒。peak の memory **0.08 GiB**。CPU は 4 thread。
  - 縮小の定義は計時のための仮のもの（軸ごとに `floor(i·n/dim)` の cell、脳の voxel の平均と脳の割合）。事前登録の定義ではない。
  - 出力は `/data1/test/readyneuro/ext2/scratch/` に置き、計時の後に消した（`artifacts/ext2_feasibility/dense_baseline_timing_v1.json`）。label は読んでいない。
- affine の後（4-4）: 同じ finalizer と codec で作られる shard には同じ `mean`、`std` の member があるので、同じコードで作れる（読解の範囲）。格子も同じ。
- 648 人分の見積もり（4-5）: 時間は約 1〜2 分（1 人 0.1 秒 + tar の header の走査。冷えた cache での seek を見込んでも 10 分以内）。読む量は約 3 GB。出力は格子と変種の数しだいで、約 0.2〜0.4 GB。

---

## 7. 未使用 study

### 7-1 定義（変えていない）

- Tier A の定義: tag `ext1-unseen-feasibility-v1` の `artifacts/ext1_unseen_feasibility_criteria_v1.md`「Tier A：適格な女性が5人以上、かつ適格な男性が5人以上いる study」。適格は「sex が binary で明確であり、resting-state の BOLD が1つ以上ある被験者。…解剖画像…もあること」（I6: rest_plain の BOLD、`anat/*_T1w.nii*`）。
- pretraining に使われた study の一覧の出所: 「`artifacts/b31_pretraining_study_list_v1.csv` を正本とする」（837 accession、取り下げられた 21 を含む）に、ReadyNeuro の `manifests/corpus_manifest.tsv`（commit `23ddb77`）の validation だけの accession（`ds003445`）を加えた 838（解釈 I1）。

### 7-2 既知の候補とその後の扱い（P5 の確認）

| study | ext1 feasibility | その後 |
|---|---|---|
| ds008579、ds008985、ds008765、ds004665、ds008919、ds009062、ds008557、ds008844、ds008507 | new、Tier A | 事前登録し、解析に使った（9 study、648 人） |
| ds008942 | new、Tier A+ | 事前登録したが、33 人全員が被覆率 60% 未満（29.0〜45.4%）で前処理の出力が空 |
| ds007544 | new、Tier A+ | 事前登録に入れなかった。ds008557 と同じ project（Naturalistic Social Mind）で参加者が重なる可能性、公開日が一覧の固定の直後（`ext1_prereg_plan_v1.md` 14 行） |
| ds007857、ds006212、ds004645 | older、Tier A（参考） | 判定に使わなかった（older は判定に使わない規則） |

P5 は正しい。

### 7-3 今日の時点の再抽出（5-3）

- 同じコード（`scripts/ext1_unseen_feasibility_v1.py`、凍結のまま import）を、cache と出力の場所だけ変えて、2026-12-08 に実行した（`scripts/ext2_unused_inventory_v1.py`。出力 `artifacts/ext2_feasibility/catalog_rerun_v1/`、cache `/data1/test/readyneuro/sources/ext2_catalog_v1/`）。取得は metadata だけで合計 127.0 MB（GraphQL 2.1 MB、S3 の一覧 123.4 MB、participants 0.33 MB、dataset_description 0.06 MB + pretraining の study の 830 個 0.8 MB、sidecar 0.37 MB）。
- catalog の公開の dataset: 1,965（API の報告は 1,972）。条件ごとの数は ext1 のときと同じ: 条件 1 の後 1,142 → … → 条件 3（rest）58 → 条件 4〜6 は 38。
- **新しく現れた study はない。** 条件 4 を満たす 38 study は、2026-12-01 と同じ accession。license と、重なりの語の箇所も同じ（ds007857 の DOI の version が v1.0.3 → v1.0.4 に変わっただけ）。ext1 のときの読み（license と重なりによる除外 0、注記 6 件）をそのまま使った。
- Tier の数: new は Tier A+ 10（703 人）、Tier A 11（722 人）で 12-01 と同じ。older は Tier A 3（336 人。12-01 は 334 人。ds007857 の適格者が F 174 → 175、M 122 → 123）。判定の再計算は `EXT1 FEASIBILITY = GO (A)` で変わらない（参考。ext1 の判定は変えない）。

### 7-4 除外と別枠（5-4）

- 除外: b31 の 21 study（Tier の表には現れない。どれも pretraining の study）、ext1 で事前登録した 10 study（ds008942 を含む）、ds007544、pretraining に使われた study（条件 1 で除かれている）。
- 同じ project、研究室、被験者の重なりの疑い（別枠。数に入れない）:
  - 著者の照合: Tier を満たす未使用の 3 study の `dataset_description.json` の Authors を、ext1 の 10 study と ds007544、pretraining の 838 study（830 の記述を取得できた。8 は取得できず）の Authors と比べた（`artifacts/ext2_feasibility/catalog_rerun_v1/author_overlap_check_v1.json`）。名前の一致を CC が読んで判断した。
  - **ds006212**（VASO、7T）: 著者の 5 人（Danny JJ Wang、Fanhua Guo、Chenyang Zhao、Kay Jann、Xingfeng Shao）が、ext1 の ds008942（VASO、7T、被覆率で全員除外）と同じ。→ 別枠。
  - **ds004645**（7T）: Laura D. Lewis の研究室。同じ研究室の study（ds004478、ds004493、ds005533、ds005194、ds007761、ds007847。共著者 Beverly Setzer、Daniel Gomez を含む）が pretraining に使われている。→ 別枠。
  - ds007857: 一致は ds004725 の「Rebecca Polk」だけで、ds007857 の Thad A. Polk とは別人と判断。→ 候補。
  - ほかの姓の一致（Wang、Zhao、Guo、Lewis-Peacock など）は、名前の全体が違うため、偶然と判断した。

### 7-5 表と区分（5-5、5-6）

表: `artifacts/ext2_unused_study_inventory_v1.tsv`（14 行。Tier A を満たし、条件 1〜6 を通った study。区分 候補 1、別枠 2、除外 11）。

| study | 公開日 | 適格 F | 適格 M | 年齢 | 機種、磁場、TR | 区分 | 理由 |
|---|---|---|---|---|---|---|---|
| ds007857 MiND | 2026-06-05（older） | 175 | 123 | 65–87 | GE、3T、2.0 s | **候補** | 未使用。older（corpus の固定日の時点で存在したが含まれなかった。理由は不明。品質や処理の失敗で外された可能性がある） |
| ds006212 | 2025-08-16（older） | 12 | 11 | 19–72 | Siemens、7T、TR 0.048 s | 別枠 | ds008942 と同じ研究室。7T、slab の可能性 |
| ds004645 | 2023-07-21（older） | 8 | 7 | 22–42 | Siemens、7T、TR 0.227 s | 別枠 | pretraining の study と同じ研究室。7T |

- **区分: R-C**（候補 1 study、298 人。R-B の「2 study 以上」に届かない）。new の study だけで数えると候補は 0。
- 付録 A のとおり、R-C なら再現の cohort は置かない。主 cohort は ext1 の 648 人。
- 人数は性別の label のある適格者だけを数えた。label は数えただけで、ほかの値と結合していない。

---

## 8. 費用

### 8-1 ext1 の実測（6-1）

| 段 | 記録 | wall-clock | 単位あたり |
|---|---|---|---|
| 前処理（build） | `build/preprocess_status.csv`（681 人 × 最大 2 回）、`PREPROCESS_COMPLETE.json` | 2026-12-01 22:18 → 12-04 00:27、**約 50.2 時間**（10 process） | 成功した 648 人の合計 562.8 core 時間、1 人あたり中央値 45.2 分、平均 52.1 分、最大 106 分（study で 5 分〜104 分。run の数による）。失敗の 33 人 × 2 回で 30.3 core 時間 |
| select | `CHAIN_STATUS.json` | 50 分（08:51:09 → 09:41:13） | 648 人の shard（391 GB）を読む |
| extract | 同上、`ext1_run.json` × 18 | **9.6 時間**（09:41 → 19:17、GPU 2 基） | 1 model（648 人）あたり 3,826〜3,852 秒（約 64 分、GPU 1 基）。1 人 × 1 checkpoint あたり 5.9 秒 |
| verify | 同上 | 25 秒 | |
| features（D2、Q1） | 同上 | 50 分（19:17:51 → 20:07:45） | shard を全部読む。peak RSS 3.69 GiB |
| analyze | 同上 | 3 分 16 秒 | 21 の特徴の組 |

### 8-2 容量（6-2）

| | byte | 出所 |
|---|---|---|
| /data1 の空き | 1,131,092,328,448（1.13 TB、使用 72%） | `df -B1`（2026-12-08） |
| ext1 の raw（648 人分の記録） | 597,698,100,493 | `fetch_verification_v2.csv`（9,314 file。stat で一致を確認） |
| ext1 の shard | 390,901,391,360 | `du -sb`（1 回） |
| ext1 の embedding | 6,342,291,035 + 2,439,309,503（random-init） | `du -sb`（各 1 回） |
| ext1 の特徴量 | 6,827,338 | `du -sb`（1 回） |

### 8-3 見積もり（6-3）

★ = 3 時間を超える段。経路 B は不可なので載せない。

| 構成 | 経路 | 追加の容量 | 前処理 | 抽出（GPU 2 基） | 特徴量と解析 |
|---|---|---|---|---|---|
| S1 affine、648 人、13 ckpt + random-init 5 | A | 約 0.40〜0.52 TB（shard 0.39〜0.51 TB、embedding 8.8 GB）。作業中の scratch は被験者ごとに消える（10 並列で数十〜約 250 GB の一時） | ★ 約 50 時間（10 process。ext1 の実測。affine の SynthMorph は剛体と同程度と仮定。未測定） | ★ 約 9.6 時間（18 model） | select 約 50 分、features 約 50 分、密な baseline 約 2 分、analyze 数分 |
| S1 | C | 約 0.4 TB | ★（推定）変換の推定（SynthMorph affine、1 人数分）+ 391 GB の読み書き。数時間〜十数時間。未測定。新しいコードが要る | ★ 約 9.6 時間 | 同上 + 再補間だけの対照の分 |
| S2 affine と非線形 | A | 約 0.8〜1.05 TB（2 水準分）。**/data1 の空きの 80%（0.905 TB）を超える可能性** | ★ affine 約 50 時間 + 非線形（SynthMorph `-m joint` を CPU で。時間と memory は未測定。deform の重みは 3.5 GB）。加えて合成と再標本化のコードの作り直し | ★ 約 19 時間（36 model） | 2 倍 |
| S3 affine、648 人、checkpoint を減らす | A | 約 0.40〜0.51 TB | ★ 約 50 時間（checkpoint の数によらない） | 1 checkpoint あたり約 64 分（GPU 1 基）。例: 1 ckpt + random-init 5 = 6 model → GPU 2 基で約 3.2 時間（★）。2 ckpt + 5 = 7 model → 約 4.3 時間（★） | 同上 |

- 3 時間を超える段: 前処理（すべての構成）、抽出（S1、S2、S3 の例）。どれも本人の起動。
- 前処理の memory: ext1 の pipeline pilot で 1 process の peak 15.2 GB（`mri_synthseg`）、1 人の合計の peak 13.6〜19.2 GB。10 並列で最大約 190 GB（RAM 251 GB）。

### 8-4 memory（6-4）

- 2026-12-04 の停止は、select の段が 391 GB の shard を読み、page cache が RAM を埋めて memory の圧迫が続き、`systemd-oomd` がデスクトップの session を止めたもの（`artifacts/ext1_incident_20261204_oom_v1.md`）。
- 対策は 2 つ: (1) 解析のコード v3 以降の `ShardCacheRelease`（`ext1_analysis_v4.py` 294–328 行。`ShardReader.sample_stream` を包み、読んだ shard の page cache を `posix_fadvise(DONTNEED)` で手放す）。(2) 連鎖 v2 / v3 の、段ごとの `systemd-run --user --scope -p MemoryMax=… -p MemorySwapMax=0`。
- **select、extract、features には、そのまま使える。** `ShardCacheRelease` は shard の path に依存しない（`ShardReader.sample_stream(url)` の url を記録して手放す）ので、`SHARDS` を affine の shard に向けても効く。
- **前処理（builder）には、(1) が効かない。** builder は raw を scratch に複写し（`shutil.copyfile`、648 人で 598 GB）、BIDS の中間の file を書き、shard を書く。page cache を手放すコードはなく、builder の変更はこの段階では禁止。使えるのは (2) の scope（cgroup の中で page cache が回収される）だけ。ext1 の前処理（12-01〜12-04、10 process、scope なし）は止まらずに終わったが、memory の圧迫は測っていない。pilot で、scope の中での前処理の memory（`memory.peak`、`memory.events`）を測ることを勧める。

---

## 9. 初めて通る経路（affine にしたとき、ext1 の本番で一度も実行されなかったもの）

ext1 では、本番で初めて通る経路で止まった例がある（2026-12-01 の pipeline pilot の起動 2 回（host の `FS_LICENSE`、wrapper が環境変数を渡さず `lta_convert` で停止）、2026-12-04 の select（page cache）、2026-12-07 の analyze（import））。指示書の「3 回」がどれを指すかは、CC は特定していない。

| # | 経路 | file と行 | 内容 |
|---|---|---|---|
| 1 | SynthMorph の affine の model | `preprocess/openneuro.py` 133 行（変更後） | `-m affine`、重み `synthmorph.affine.2.h5`。ext1 は rigid の model だけ |
| 2 | 切り替えのための新しい引数 | `rigid_register`（131–135 行）と 251 行の呼び出し | 新しいコード |
| 3 | `lta_convert --outfsl` に拡縮と shear を含む LTA | 134 行 | ext1 は剛体の LTA だけ |
| 4 | `fsl_to_ras`（nitransforms の FSL の行列の読み込み）に 12 自由度の行列 | 122–123 行、呼び出し 256、291、318 行 | 同上 |
| 5 | label の最近傍の再標本化（拡縮つき） | `label_grid` 138–139 行、257 行 | 拡縮で label の境界が変わる |
| 6 | T1 の再標本化（拡縮つき） | 271 行 | |
| 7 | 合成と BOLD の 1 回の再標本化（拡縮つきの行列） | 318、323、325 行、`resample_bold_to_file` 165–210 行 | 関数は ext1 で通っているが、剛体でない行列は初めて。`in_fov` の値が変わる |
| 8 | 被験者ごとの変換の保存 | `driver.py` 373–374 行 `evict` の前 | 新しいコード（builder の変更か wrapper） |
| 9 | `SPACE` の名前（変える場合） | `preprocess/openneuro.py` 53 行、`finalize_pretrain` の `space`、driver の deliverable、抽出の path `train/native/` | 変えれば新しい経路。変えないなら別の root に置き、記録で区別 |
| 10 | 選択の段を affine の shard でやり直す | `ext1_analysis_v4.py` `select_subjects`（350 行〜）、`b31_extract_embeddings.py` 206 行の patch の数の照合 | コードは通っているが、patch の数が変わる。`qc_subject` の最小の patch の数（96 + 32 = 128）や run の選択が剛体と変わる可能性。648 人を同じに保つ規則が要る |
| 11 | Q1 の範囲の外の patch の端への割り当て | `ext1_analysis_v4.py` 221–228 行 `clip_to_abs_range` | ext1 で 13 人が通った経路だが、affine で範囲外の数が変わる |
| 12 | 前処理を memory の上限つきの scope の中で動かす | （実行の方法） | ext1 の前処理は scope なし |

非線形の場合は、さらに: 変換が行列でない合成と再標本化（`resample_bold_to_file` の前提が崩れる）、`lta_convert --outfsl` が使えない、mask の warp（`preprocess/hcp.py` の `DenseFieldTransform` の経路が参考になる）。

---

## 10. 本人に判断を求める点

1. **pilot に進むか。**判定は `GO_TO_PILOT`（経路 A）。
2. 経路の選択。B は不可。A は前処理が約 50 時間。C は新しいコードと「再補間だけ」の対照が要る。
3. 非線形の水準を主設計に残すか。SynthMorph で可能だが、コードの作り直しが大きく、容量（S2）が /data1 の空きの 80% を超える可能性がある。
4. 7 自由度、9 自由度を加えるか。SynthMorph にはない。ANTs の `Similarity`（7 自由度）は同じ環境にある。9 自由度は道具がない（FSL `flirt` を導入する必要がある）。
5. affine の shard の `space` の名前（`native` のままにするか）。
6. affine で被験者の除外（被覆、GM の数、patch の数）が変わった場合に、648 人をどう保つか（剛体の選択を固定して使うか、affine で選択をやり直すか）。
7. 前処理の memory の対策。builder を変えずに scope だけで動かすか、page cache を手放すための wrapper を足すか。
8. pilot の対象に ext1 の cohort の 1 人を加えるか（`artifacts/ext2_pilot_plan_draft_v1.md` の 2-2）。
9. hcpya の比較（副次）で、seed 43、44 も取得するか（各 1.21 GB）。
10. 未使用 study は R-C（候補は ds007857 の 1 study だけ）。付録 A のとおり再現の cohort は置かない。ds007857 を参考として扱うかどうか。

---

## 11. commit、tag、zip、timestamp

| 種類 | 値 |
|---|---|
| commit（判定基準） | `2bfc041`（付録 A の書き写しと指示の写し） |
| commit（時刻認証の記録） | `2bbcdf1` |
| commit（ext1 の結果の後の記録、T8） | `8d6a46b` |
| commit（feasibility 一式、T9） | `4f7875f`（`4f7875f41c2c5ad2262c6bfcffeb817d3197375b`） |
| tag | `ext2-feasibility-criteria-v1` → `2bfc041`、`ext1-postresult-notes-v1` → `8d6a46b`、`ext2-feasibility-v1` → `4f7875f` |
| 時刻認証 | DigiCert RFC 3161、2026-12-08 01:12:57 GMT、serial `0x23B4A19D4E53CFD657C6C5214CB345F2`、`Verification: OK`。対象は bundle の tar（sha256 `38ab9a9a…9553`）。FreeTSA は指示により使っていない（ext1 での拒否の記録は `ext1_postresult_notes_v1.md` の 3 節） |
| zip | `ext2_audit_feasibility_v1_20261208.zip`（240,885 byte、sha256 `984c3cd81d12806e69e9939824bc7cbd9a5118b3c27c6413db6d8718eb59ee05`、`SHA256SUMS` 48 行）。`artifacts/audit/`（git の管理外、これまでの zip と同じ扱い）と `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に置き、両方の sha256 が一致することを確認した。索引 `README_b31_audit_index.md` に 23 行目を追加した |
| push | していない（local のみ） |

注: zip に入っている本報告は `4f7875f` の版で、この節は「（T9 の後に記入）」のままである。この節の記入は、後の小さな commit で行った（tag は動かしていない）。判定と数値は変えていない。

---

## 12. 指示からの逸脱

1. **ext1 の chain の log への 1 行の追記。** 10:13:58 に、chain v3 の script の引数の確認のつもりで `python3 scripts/ext1_unattended_chain_v3.py --help` を実行した。この script は `--help` を処理せず、起動を拒否して、`/data1/test/readyneuro/ext1/logs/ext1_chain_v3.log` の末尾に「refusing: --i-am-the-user-starting-a-long-job missing; …」の 1 行を追記した。連鎖、GPU、解析は何も起動していない。`CHAIN_STATUS.json`、`CHAIN_COMPLETE.json`、`chain/` の file は変わっていない（更新時刻 2026-12-08 08:48:02 のまま）。commit 済みの写し `artifacts/ext1_results/chain_records/logs/ext1_chain_v3.log`（sha256 `9ecfce9c…cd85`）は、追記の前の部分と byte 単位で一致する。追記された行は、削除が禁止なので残した。以後、ext1 の chain と解析の script は実行していない。
2. **1 人分の label の表示。** P4 の確認で、shard の bundle の json を表示したとき、1 人（ds004665__003）の年齢と性別が端末に表示された。保存、ほかの値との結合、集計はしていない。以後は、label の key を読まない、または表示しないようにした。
