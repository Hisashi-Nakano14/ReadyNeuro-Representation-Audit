# EXT2 builder の変更 v1（A4）

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext2_pilot_v1.md` の A4）
- 判定基準の固定（tag `ext2-pilot-criteria-v1`、DigiCert 2026-12-08 02:11:30 GMT）の後に行った。

## 1. どこを変えたか

- **変更前の builder は変えていない。** `/data1/test/readyneuro/sources/ReadyNeuro`（ext1 が使った checkout、commit `23ddb77`、detached）はそのまま。`preprocess/openneuro.py` の sha256 `fe16ba0f…cacc`（変更前後で同じことを確認）。noise floor の段はこれを使う。
- 変更は、その複製 `/data1/test/readyneuro/sources/ReadyNeuro_ext2_v1`（`git clone --no-hardlinks`、branch `ext2-affine-v1`、`23ddb77` から 1 commit: `30808f39c433790f678a596236b33842b9c1fbf5`）。local のみ、push しない。
- 変えた file は `preprocess/openneuro.py` だけ（79 行追加、26 行削除）。diff は `artifacts/ext2_builder_patch_v1.diff`（sha256 `928d3cf2…1a1f`）。変更後の file の sha256 `efbb9a32…5355`。

| 変更 | 行（変更後） | 内容 |
|---|---|---|
| space の名前 | 58–59 | `AFFINE_SPACE = "MNI152NLin2009cAsym_affine"`、`T1_MODEL_SPACES = {"rigid": "native", "affine": AFFINE_SPACE}` |
| 133 行（変更前）の `-m rigid` を引数に | 137–143 | `rigid_register(..., model="rigid")`。`-m {model}`。既定は `rigid`。`rigid`、`affine` 以外は例外 |
| T1 → MNI の呼び出し（251 行、変更前） | 276 | `rigid_register(t1_brain, mni_brain, t1_lta, t1_mat, model=t1_model)`。ここだけに model を渡す |
| EPI → T1 の呼び出し（315 行、変更前） | 345 | **変えていない**（剛体のまま） |
| 出力の file 名と sidecar の space | `_anat`、`_one_run`、`_finish` | 定数 `SPACE` の代わりに、引数 `space`（既定 `SPACE` = `native`）。affine では `MNI152NLin2009cAsym_affine` |
| cfg からの読み取り | 406 行 `_registration_settings` | cfg の key `t1_to_template_model`（なければ `rigid`）と `transform_dir`（なければ保存しない）。affine を指定したのに、work item の deliverable の space が `MNI152NLin2009cAsym_affine` でない場合は例外（affine の出力が native の store に入ることを防ぐ） |
| 変換の保存 | 236 行 `_save_transforms`、`_anat` と `_one_run` から呼ぶ | `transform_dir/<key>/` に、`t1_to_mni.lta`（SynthMorph の出力）、`t1_to_mni.mat`（FSL 形式）、`mni_to_t1_ras.txt`（合成に使った template → T1 の RAS の行列）、`t1_to_mni.json`、run ごとに `epi2t1_XX.lta`、`epi2t1_XX.mat`、`mni_to_mean_run-XX_ras.txt`（合成した template → 平均 EPI の行列）、`run-XX.json` |

- **引数を渡さないときの動作は変更前と同じ**（T2、T3 で確認）。cfg の 2 つの key がない場合、コマンド行、file 名、sidecar、出力の中身は変更前と同じ。
- 出力の場所: shard の path は finalizer が space から作る（`{pretrain_root}/train/{space}/{key}.tar`）ので、affine の shard は `train/MNI152NLin2009cAsym_affine/` に入り、剛体の shard と同じ directory には書かない。pilot はさらに別の root（`/data1/test/readyneuro/ext2/pilot_v1/affine/`）を使う。
- driver、finalizer、codec、`wrappers.py`、設定 file は変えていない。

## 2. 拡縮を含む行列の扱い（剛体を仮定した処理の確認）

1 か所ずつ読んだ。**剛体を仮定した処理は見つからなかった。** したがって、直した箇所はない。

| # | 処理 | 場所 | 読んだ内容 | 結論 |
|---|---|---|---|---|
| 1 | LTA → FSL | 142 行 `lta_convert --inlta … --outfsl … --src … --trg …` | FreeSurfer の変換。12 自由度の LTA をそのまま FSL の 4 × 4 にする（型 RAS→RAS と VOX→VOX の両方を T1 で確認） | 問題なし |
| 2 | FSL → RAS（`fsl_to_ras`） | 128 行。nitransforms 25.1.0 `io/fsl.py` `FSLLinearTransform.to_ras`（81–104 行）と `_fsl_aff_adapt`（211–224 行） | `post @ inv(params) @ pre`。`.T` と `swapaxes` は保存の並びを戻すためのもので、逆行列は `numpy.linalg.inv`。voxel の大きさは moving と reference の両方の affine から取る（`voxel_sizes`）。flip も両方で扱う | 問題なし |
| 3 | 行列の合成 | 348 行 `mni_to_mean = fsl_to_ras(epi_mat, …) @ mni_to_t1`、358 行 `per_volume = [… @ mni_to_mean]` | 一般の 4 × 4 の積。回転と並進の取り出しはない | 問題なし |
| 4 | 逆行列 | 193 行 `inv_moving = np.linalg.inv(bold.affine)`、nitransforms の `Affine._inverse`（`numpy.linalg.inv`） | 転置による逆行列はない | 問題なし |
| 5 | BOLD の再標本化 | `resample_bold_to_file`（165–210 行、変更なし） | `coords = (inv_moving @ per_volume[t]) @ world` を `map_coordinates` に渡す。行列の種類に依存しない | 問題なし |
| 6 | T1、mask、label の再標本化 | `resample`（132 行、nitransforms `apply`）、`label_grid`（order 0） | `Affine.map` は行列をそのまま点に掛ける | 問題なし |
| 7 | 格子 | `iso_grid`、`to_las`、2 倍の入れ子の assert | template の格子だけで決まり、変換に依存しない | 問題なし |
| 8 | voxel の大きさの記録 | `_finish` の `t1_native_mm`、`_one_run` の `native_mm` | raw の header から。変換に依存しない | 問題なし |

注: affine では、出力の格子の上での脳の体積が template に合わせて変わる（意図した変化）。`MIN_PLAUSIBLE_BRAIN_VOXELS`（SynthSeg の出力、native の格子で数える）は変換の前の判定なので影響しない。

## 3. 単体 test（合成データ、CPU、50.7 秒）

`research_tests/ext2_builder_patch_test_v1.py`（ReadyNeuro の venv で実行。pytest は使わない）。結果 `artifacts/ext2_builder_patch_test_v1.json`。合成データと偽の道具は `research_tests/ext2_synthetic_v1.py`（N4、SynthSeg、`mri_convert`、`mri_mask`、SynthMorph、mcflirt の代わり。**`lta_convert` は本物**（FreeSurfer 8.2.0 の container））。実データは読んでいない。

| test | 内容 | 結果 |
|---|---|---|
| T1 | 「LTA → FSL（本物の `lta_convert`）→ `fsl_to_ras` → `resample`」と「LTA を直接適用」が合う。拡縮とせん断を含む行列（行列式 1.094）と剛体、LTA の型 RAS→RAS と VOX→VOX、向きと voxel の大きさが違う 3 組の画像（PIR 1×1×1.1 mm → LAS 1 mm、斜めの RAS 2.5×3×3.5 mm → LPS 1.5 mm、LAS 1 mm → PIR 2 mm）の 12 例 | **PASS**。行列の差の最大 2.0e-5、画像の差の最大 0.0087（値の最大 約 1,000 に対して） |
| T2 | SynthMorph と `lta_convert` のコマンド行: 変更前 = 変更後（既定）= 変更後（rigid を指定）。affine は `-m affine` だけが違う | **PASS** |
| T3 | 合成の被験者（偽の道具）で、kernel 全体（anat、run、finish）の出力: 変更前、変更後（新しい key なし）、変更後（rigid と transform_dir を指定）が同じ（BIDS と work の 44 file。`.gz` は展開して比べた）。transform_dir を指定したときだけ変換が保存される | **PASS** |
| T4 | affine: 出力が space `MNI152NLin2009cAsym_affine` の名前で書かれ、sidecar の space がそれだけ、変換が保存され、保存した template → T1 の行列が、偽の T1 → template の affine の逆行列と合う | **PASS**（差の最大 1.1e-5、行列式 1.0938 = 偽の affine 1.0938） |
| T5 | affine を指定し、deliverable が native の場合は止まる | **PASS** |

## 4. 限界

- 本物の SynthMorph の affine（重み `synthmorph.affine.2.h5`）は、この段階では動かしていない（実データで builder を動かさない）。その出力の LTA の型と値は pilot で初めて確かめる。
- T3 は偽の道具での一致で、本物の道具での剛体の再現は pilot の K1 で確かめる。
