# EXT2 pilot：判定基準の量の定義 v2

- 改訂日: 2026-12-08（CC。指示書 `CC_instruction_ext2_pilot_prelaunch_fix_v1.md` の D2-2。pilot の起動の前）。v1（`ext2_pilot_metric_definitions_v1.md`）は残す。変えたのは 0-1 の `ROOT` と 1-2（K1 (b)）だけ。ほかは v1 と同じ。
- 対象の基準: `artifacts/ext2_pilot_criteria_v2.md`（付録 A の書き写し）。**閾値は変えていない。** ここでは、付録 A の量を、何をどう数えるかだけを具体化する。
- この文書は、pilot の起動より前に commit する（tag `ext2-pilot-criteria-v2`）。起動の後に変えない。builder の変更（A4、tag `ext2-builder-patch-v1`）はこの改訂の前に終わっている（v1 の基準の時刻の後）。v2 の改訂はデータを見る前に行った（pilot は未起動）。
- pilot は label を使わない。以下のどの量も、性別、年齢、Manufacturer を読まず、結合しない。

## 0. 共通の取り決め

### 0-1 場所と名前

| 名前 | 中身 |
|---|---|
| `ROOT` | `/data1/test/readyneuro/ext2/pilot_v2/` |
| `rigid_regress` | 変更後の builder に `rigid` を指定して作った出力（`ROOT/rigid_regress/`） |
| `affine` | 変更後の builder に `affine` を指定して作った出力（`ROOT/affine/`） |
| `noise_floor` | 変更前の builder（ReadyNeuro commit `23ddb77`、`/data1/test/readyneuro/sources/ReadyNeuro`、変更しない）で作り直した出力（`ROOT/noise_floor/`） |
| `existing` | ext1 の既存の shard（`/data1/test/readyneuro/ext1/build/shards/train/native/<key>.tar`）。読むだけ |
| 保存した scratch | 各水準の `ROOT/<水準>/scratch_kept/<key>/`（builder の `raw/`、`bids/`、`raw/work/` をそのまま残したもの） |
| 変換の保存先 | 各水準の `ROOT/<水準>/transforms/<key>/` |
| 出力の空間 | rigid: space `native`。affine: space `MNI152NLin2009cAsym_affine`（決定の記録） |

`<key>` は `<study>__<subject の sub- を除いたもの>`（ext1 と同じ）。

### 0-2 label を読まない取り決め

- pilot の builder の入力（work item）の `meta` は `{"accession": <study>}` だけにする。`participants.tsv` を開かない。したがって pilot の shard の bundle の json には `age`、`sex` の key がない。
- ext1 の既存の shard の bundle の json には、ext1 の builder が `participants.tsv` から入れた `age`、`sex` の key がある。比べるときは、この 2 つの key をメモリの上で取り除いてから比べる（1-1）。値は表示せず、保存しない。

### 0-3 選んだ run

被験者ごとの「選んだ run」`r*` は、ext1 の選択の表 `artifacts/ext1_results/selection/final_runs.csv`（label の列はない）の `run_key` の run とする。`run_key` の最後の `_` の後の整数が、builder の run の番号 `i` である（例 `…__func_rest_1` → `i = 1`）。

## 1. K1 剛体の再現

### 1-1 bitwise の一致（K1 (a)）

`rigid_regress` の shard と `existing` の shard（同じ `<key>`）を、Python の `tarfile` で読み、次のすべてが成り立つとき「bitwise に一致」とする。

1. tar の member の名前の並びが同じ（順序を含む）。
2. bundle の json（member 名 `<key>.json`）以外のすべての member で、中身の byte 列が同じ。
3. bundle の json: 両方を JSON として読み、`existing` 側から key `age`、`sex`（あれば）を取り除き、`rigid_regress` 側にこの 2 つの key がないことを確かめた上で、残りの dict が等しく、key の順序も等しい。

（tar の header の時刻、所有者は builder が 0 と空にしているので、比べる対象にしない。tar の file 全体の sha256 は、bundle の json の違いのため一致しない。記録はする。）

### 1-2 一致しない場合（K1 (b)、v2）

- **作り直す被験者**: 1-1 で一致しなかった被験者を `<key>` の昇順に並べ、先頭の 3 人（3 人未満なら全員）。変更前の builder（`noise_floor`）で、同じ入力（0-2 の work item）、同じ設定、同じ thread 数と device（ext1 の本番と同じ: 1 process 1 thread、CPU）で作り直す。
- **patch**: shard の bundle から fmrifm の `build_sampler(configs/model.yaml).build_layout(bundle)` で作る patch。patch は `bold_centers`（中心の world mm 座標）で識別する。
- **P(x, existing)**: x と `existing` の patch の集合の対称差の大きさ（片方にだけある patch の数）。`P_D = P(rigid_regress, existing)`、`P_F = P(noise_floor, existing)`。
- **Jaccard(x, existing)** = |共通の patch| / |和集合の patch|。
- **値の最大絶対差 `M(x, y)`**: run の key の集合が同じで、各 run の frame の数が同じとき、すべての run と frame について、x と y の共通の patch の上で、`ShardReader.decode_sample` の `bold_values`（float）を `layout.bold_grid.gather` で patch に集めた値（`bold_rows` の voxel。patch の中で mask の外の位置は 0。frame ごとの標準化と ±3 の切り詰めの前）の、要素ごとの差の絶対値の最大。run の key の集合か frame の数が違う場合は「定義できない」。
- `D = M(rigid_regress, existing)`、`F = M(noise_floor, existing)`。**同じ被験者の値で比べる**（被験者をまたいだ最大は取らない）。
- (b1): `rigid_regress` と `noise_floor` の shard が 1-1 の意味で bitwise に一致（どちらにも label の key はないので、取り除くものはない）。
- (b2): D と F が定義でき、`D ≤ 2F` かつ `P_D ≤ 2 × P_F`。`F = 0` なら `D = 0`、`P_F = 0` なら `P_D = 0` でなければ満たさない。
- (i): 作り直した被験者の全員が (b1) か (b2) を満たす。(ii): 一致しなかった被験者の全員で `Jaccard(rigid_regress, existing) ≥ 0.99`。(i) と (ii) をどちらも満たせば K1 (b) が成立。満たさなければ (c)。
- 作り直した被験者の結果が欠ける（作り直しの失敗など）場合、K1 は「計算できず」（`PILOT_INCOMPLETE`）。
- 報告: 作り直した被験者ごとの (b1)/(b2) のどちらで満たしたか、D、F、P_D、P_F、Jaccard、「変更後 対 変更前の再実行」の bitwise の一致と `M(rigid_regress, noise_floor)`。作り直さなかった被験者の D と P_D と Jaccard は報告のみ。

## 2. K2 affine の幾何

各被験者の、保存した scratch と変換を使う。計算は、変更後の builder の関数（`fsl_to_ras`、`template_grid`、`to_las`、`iso_grid`、`resample`）を import して、builder と同じ環境（ReadyNeuro の venv）で行う。

### 2-1 行列式（K2 (a)）

- `M` = builder が合成に使った template → T1 の RAS 対 RAS の行列（`mni_to_t1`。builder が `transforms/<key>/mni_to_t1_ras.txt` に保存したもの）。
- T1 → MNI の affine は `T = M⁻¹`。**行列式** `det(T) = det(T[:3, :3]) = 1 / det(M[:3, :3])`。
- 成立の条件: `0.5 ≤ det(T) ≤ 2.0`（付録 A のとおり）。
- 照合のため、LTA（`t1_to_mni.lta`）から読んだ行列式も報告する（判定には使わない）。

### 2-2 体積の整合（K2 (b)）

- `V_out` = 出力の空間の脳 mask（`bids/sub-<label>/anat/sub-<label>_space-<space>_desc-brain_mask.nii.gz`。template の 1 mm の格子）の 0 でない voxel の数 × voxel の体積（`|det(affine[:3, :3])|`、mm³）。
- `V_native` = native の脳 mask（SynthSeg の出力 `raw/work/seg.nii.gz` の 0 でない voxel。被験者自身の 1 mm の格子）の数 × voxel の体積（mm³）。
- 成立の条件: `|V_out / (V_native × det(T)) − 1| ≤ 0.05`。

### 2-3 Dice（K2 (c)）

- 選んだ run `r*`（0-3）の、mcflirt の平均 EPI `E` = `raw/work/moco{i:02d}_mean_reg.nii.gz`。
- 合成の変換 `G = fsl_to_ras(raw/work/epi2t1_{i:02d}.mat, E, struct) @ M`（builder の `_one_run` の `mni_to_mean` と同じ式。`struct` = `raw/work/t1_1mm.nii.gz`）。
- `E` を、出力の 2 mm の格子（`iso_grid(to_las(template 1 mm T1), 2.0)`、97 × 115 × 97）の**すべての voxel** に、`resample(G, E, grid, order=1)`（nitransforms の既定。格子の外は 0）で移したものを `R` とする。
- **信号の mask** `S = R > τ`。`τ` は `E` の 0 より大きい voxel の値に対する Otsu の閾値（範囲 [min, max] を 256 等分した histogram で、クラス間分散を最大にする区切り。区切りは bin の上端）。`τ` は水準ごとに、その水準の `E` から計算する。
- **T1 由来の脳 mask** `B = raw/work/seg_bold.nii.gz ≠ 0`（出力の 2 mm の格子の aseg。FOV に依存しない）。
- `Dice = 2 |S ∩ B| / (|S| + |B|)`。
- 成立の条件: `Dice(affine) ≥ Dice(rigid_regress) − 0.02`（同じ被験者）。

### 2-4 体積の変動係数（K2 (d)）

- 9 人の `V_out` の変動係数 `CV = SD（ddof = 1）/ 平均`。
- 成立の条件: `CV(affine) < CV(rigid_regress)`。

K2 は、9 人すべてで (a)(b)(c) を満たし、(d) を満たすとき成立（付録 A）。被験者が 9 人に満たない場合（build の失敗など）は「計算できず」。

## 3. K3 経路

### 3-1 schema の検証（K3 (a)）

affine の 9 人の shard それぞれで、次のすべて:

1. `.tar.done` がある。
2. fmrifm の `ShardReader.sample_stream` で全 sample を読み、`decode_sample` が例外なく終わる（この関数が shard の `schema_version` を `SHARD_SCHEMA_VERSION` と照合する）。
3. 最初の sample が bundle で、bundle の json の `schema_version` が ext1 の shard と同じ（3）、`space` が `MNI152NLin2009cAsym_affine`、`bold_shape` が `[97, 115, 97]`。
4. member の名前の接尾辞の集合（bundle と run の block それぞれ）が、ext1 の shard と同じ。

### 3-2 select（K3 (b)）

`select_affine` の段が、ext1 の選択のコード（`ext1_analysis_v4.select_subjects`、凍結の `qc_subject` と `select_rows`、cohort 名 `ext1`、順位の hash は ext1 と同じ式）を、affine の shard の上で例外なく終え、選択の表（runs、K18、K16、除外）を書く。

### 3-3 抽出（K3 (c)）

4 つのモデル（`readyneuro-22373h/seed42`、random-init の seed 101、`hcpya-native/seed42`、`hcpya-mni/seed42`）のそれぞれで、affine の 9 人すべてについて:

1. 抽出の出力 `clips/<key>.npz` と `clips/<key>.qc.json` がある（select で除外された被験者は「終わっていない」と数える）。
2. 出力の形: npz の key の集合が ext1 の埋め込み（`readyneuro-22373h/seed42`）と同じで、`mean1024`、`temporal4096`、`meansd2048` の列の数がそれぞれ 1024、4096、2048、行の数がその被験者の K18 ∪ K16 の block の数。各 clip の `output_shape` が `[4, その被験者の patch の数, 1024]`。
3. すべての clip で `n_nan = 0`、`n_inf = 0`、`pooled_finite = true`、npz のすべての配列が有限。

### 3-4 埋め込みの一致（K3 (d)）

- K1 が (a) で成立した場合: `rigid_regress` の shard から `readyneuro-22373h/seed42` で抽出した `clips/<key>.npz` と、ext1 の既存の埋め込み（`/data1/test/readyneuro/embeddings/ext1_v1/readyneuro-22373h/seed42/clips/<key>.npz`）で、すべての配列が dtype を含めて `numpy.array_equal`（bitwise）。ext1 の GPU の確認（`artifacts/ext1_results/gpu_decision.*.json`）で確認した許容差は bitwise なので、許容差は 0 とする。抽出は ext1 と同じ物理 GPU（0。ext1 の `ext1_run.json` の `physical_gpu_index`）、同じ抽出の計画（ext1 の選択の表の 9 人分の行）で行う。
- K1 が (b) の場合: 同じ比較の最大絶対差を報告するだけ。

K3 は (a)〜(c) と、K1 が (a) の場合の (d) をすべて満たすとき成立。

## 4. K4 特徴量と変換

affine の 9 人で、次のすべて:

1. D2 と Q1（absolute と normalized）: ext1 の特徴量の関数（`ext1_analysis_v4.compute_features`。凍結の `simple_stats_subject`、`subject_features`、範囲外の patch は端の cell）を、affine の選択と shard で計算し、すべての値が有限。
2. 密な baseline の候補: 選んだ run（affine の選択の表の run）の shard の `mean.npy`、`std.npy`（scale を掛ける）を bundle の `bold_idx` で 2 mm の格子に戻した平均画像と SD の画像を、6³、12³、24³ の格子に置いたもの（各軸 `floor(i·n/dim)` の cell、cell の中の脳の voxel の平均と、脳の voxel の割合。feasibility の計時の関数と同じ）。すべての値が有限。**これは計算できることの確認だけで、事前登録の定義ではない。**
3. 変換: `transforms/<key>/` に `t1_to_mni.lta` と `t1_to_mni.mat` がある（大きさ > 0）。

既存の剛体の 9 人（ext1 の shard と選択）でも 1、2 を計算する（比べるため。判定には使わない）。

## 5. K5 除外

- 被験者の **coverage** = 選んだ run `r*`（0-3）の、builder の finalize と同じ式: `|run の func の脳 mask（bids の run-{i:02d} の desc-brain_mask）≠ 0 かつ func の aseg ≠ 0| / |func の aseg ≠ 0|`（`finalize_pretrain._coverage_ok` と同じ）。
- affine で `coverage < 0.60`、または `r*` の run が affine の build で作られていない被験者を「満たさない」と数える。
- 成立の条件: 満たさない被験者が 9 人のうち 1 人以下。
- ほかの run の coverage と、rigid_regress の coverage も報告する（判定には使わない）。

## 6. K6 資源

### 6-1 memory（K6 (a)）

- 各段の command は、`systemd-run --user --scope -p MemoryMax=… -p MemorySwapMax=0` の scope の中で動かす。scope の中の小さな wrapper が、command の終了の後に、自分の cgroup の `memory.peak` と `memory.events` を記録する。
- 成立の条件: すべての段の scope で `memory.events` の `oom_kill = 0`、どの段の command も signal 9 で終わっていない、かつ pilot の開始から verify までの system の journal に、`systemd-oomd` が process を kill した記録がない（journal が読めない場合は、その旨を記録し、前の 2 つだけで判定する）。

### 6-2 容量（K6 (b)）

- 648 人への外挿 `C = S + X + E`:
  - `S` = ext1 の 648 人の shard の合計（verify の時点の `.tar` の大きさの合計）× (affine の 9 人の shard の合計 / 同じ 9 人の ext1 の shard の合計)。
  - `X` = affine の 9 人の `transforms/<key>/` の大きさの平均 × 648。
  - `E` = ext1 の埋め込み（`embeddings/ext1_v1` と `embeddings/ext1_v1_random_init`）の verify の時点の合計（1 水準の抽出を 18 モデルで行う場合の目安）。
- `/data1` の空き = verify の時点の `df` の利用可能な byte。
- 成立の条件: `C ≤ 0.8 × 空き`。

## 7. 判定の label

付録 A のとおり（`PILOT_PASS`、`PILOT_FAIL`、`PILOT_INCOMPLETE`）。pilot が完走しなかった場合、または上のどれかの量が計算できなかった場合は `PILOT_INCOMPLETE`。
