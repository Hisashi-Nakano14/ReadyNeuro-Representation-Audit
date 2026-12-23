# EXT2 処理計画 v1 の注記

- 作成日:2026-12-08。作成者:CC。
- 指示書:`artifacts/CC_instruction_ext2_build_affine_v1.md` の E2-3。
- 処理計画の本文:`artifacts/ext2_processing_plan_v1.md`。指示書の付録 A を、文言を変えずに写した。写した後、付録 A の code block と diff を取り、同じであることを確かめた。
  - sha256 は `e18fb7545aa4bdde6d11594d131759ecc76251588c17f34f4d3a0841b5eec378`。
- この注記は、計画の本文を変えない。本文の語を、実行のときにどう計算するかを書くだけ。
- label は読んでいない。

## 1. cohort の一覧

- file:`artifacts/ext2_cohort_648_ids_v1.txt`。648 行、1 行に 1 人。
  - sha256 は **`9c53ee49103433271e09c6b73fd8ce8f291c83169923876bd199c9c7ecc84344`**。
- 元:`artifacts/ext1_results/selection/final_runs.csv`。
  - sha256 は `fd081ddc065004d16eee3b235776a835760ab32feb6d81efa0d538a307d7d685`。
  - commit は `5db69df`（tag `ext1-results-v1`）。
  - ext1 の解析に入った 648 人の表で、cohort 名は `ext1`。
- 作り方:
  - `shard` の列（`<study>__<被験者の label>`、builder の work key）だけを読み、昇順に並べた。
  - 648 個で、重複はない。
  - どの行でも、`shard` は `study` と `subject` から作った名前と一致した。
- この表には label の列がない（列の名前だけを確かめた）。
- study ごとの人数：

  | study | 人数 |
  |---|---|
  | ds008579 | 229 |
  | ds008985 | 106 |
  | ds008765 | 75 |
  | ds004665 | 54 |
  | ds008919 | 52 |
  | ds009062 | 42 |
  | ds008557 | 40 |
  | ds008844 | 31 |
  | ds008507 | 19 |
  | 合計 | 648 |

- ext1 の raw と ext1 の shard（`.tar.done`）は、648 人すべてにある。
- pilot v2 の 9 人は、すべてこの一覧に含まれている。
- `ds004665__003` も含まれている。pilot の対象の選び方では、この被験者を避けた。避けた理由は、feasibility で label が端末に表示されたこと（`ext2_feasibility_report_v1.md` 327 行）で、処理の上の問題ではない。

## 2. ext1 の事前登録の、study の保持の規則（引用）

`artifacts/ext1_prereg_plan_v1.md`（tag `ext1-prereg-freeze-v1`）の「A. 対象」から引用する。

> - **前処理と選択の後**：凍結済みの run と clip の選択の規則（K = 18）を満たした被験者を「含めた被験者」とする。
> - **study の維持**：含めた被験者に、女性が5人以上、男性が5人以上いる study だけを使う。
> - **中止の規則**：維持された study が8未満なら、`EXT1 = STOP` として、解析に進まない。条件を緩めない。

- 計画の「study の保持は、ext1 の事前登録の規則をそのまま、対の cohort に当てはめる」は、上の「study の維持」の規則を、剛体と affine の両方で適格な被験者（対の cohort）に当てはめることと読む。
- 計画の「保持される study が 8 未満」の 8 は、上の中止の規則の 8 と同じ数である。
- この規則は label（性別）の人数を使う。数えるのは第2部の固定の後で、build の段階では数えない。

## 3. QC の量の計算の定義

pilot の定義 v2（`artifacts/ext2_pilot_metric_definitions_v2.md`、tag `ext2-pilot-criteria-v2`）と同じ式を使う。違いは、下に「違い」と書いたものだけ。

計算は被験者ごとに、build が終わった直後、scratch を消す前に行う。scratch は、builder の `raw/`、`bids/`、`raw/work/` のこと。結果は QC の記録（`<root>/qc/<key>.json`）に保存する。

### 3-1 行列式と特異値（E3）

- 定義 v2 の 2-1 と同じ。
  - `M` は、builder が保存した template → T1 の RAS 対 RAS の行列（`transforms/<key>/mni_to_t1_ras.txt`）。
  - `T = M⁻¹`、`det(T) = 1 / det(M[:3, :3])`。
  - E3 の不適格は、`det(T) < 0.5` または `det(T) > 2.0`。
- **違い(追加)**:`T[:3, :3]` の特異値 3 つを、大きい順に記録する。
  - `numpy.linalg.svd` で、`T[:3, :3] = inv(M[:3, :3])` から計算する。
- 照合のため、LTA から読んだ行列式も記録する（定義 v2 と同じで、判定には使わない）。

### 3-2 体積の整合（E4）

- 定義 v2 の 2-2 と同じ。
  - `V_out` は、出力の空間の脳 mask の 0 でない voxel の数 × voxel の体積。
  - `V_native` は、SynthSeg の `raw/work/seg.nii.gz` の 0 でない voxel の数 × voxel の体積。
  - 比のずれは `V_out / (V_native × det(T)) − 1`。
- E4 の不適格は、`|比のずれ| > 0.05`。

### 3-3 coverage（E2）

- 式は定義 v2 の 5 と同じ（builder の `finalize_pretrain._coverage_ok` と同じ式）：
  `|run の func の脳 mask ≠ 0 かつ func の aseg ≠ 0| / |func の aseg ≠ 0|`
- **違い**:定義 v2 は、選んだ run `r*` の値で判定した。build の時点では、select はまだ行われていないので、`r*` は決まっていない。
  - そのため QC の記録には、build した**すべての run**の coverage を書く。
  - 各 run が shard に入ったかどうか（`in_shard`）も書く。
- E2 の判定は、select（E5）の後に、affine の select が選んだ run の coverage が 0.60 未満かどうかで行う。
  - これは次の指示書の段で、ext1 と同じ基準である。
  - builder の finalize は、coverage が 0.60 未満の run をもともと shard から落とす。すべての run が落ちると shard ができず、build の失敗（E1）になる。

### 3-4 patch 数

- select の `cortical_patches` と同じ。fmrifm の `build_sampler(configs/model.yaml).build_layout(bundle)` の `len(layout.bold_grid)` で、`scripts/b31_primary_v1.py` 287 行と同じ式。
- shard の bundle から計算する。run には依存しない。
- 記録だけで、判定には使わない。

### 3-5 Dice（記録だけ）

- 式は定義 v2 の 2-3 と同じ。Otsu の閾値 `τ` で信号の mask を作り、T1 由来の `seg_bold ≠ 0` と比べる。
- **違い**:`r*` が決まっていないので、すべての run について計算する。
- 除外には使わない（計画のとおり）。

### 3-6 build の時間と、process の最大 memory

- 時間は、被験者 1 人の build（driver の実行）の経過秒。
- memory は、build の子 process の最大 RSS（`getrusage(RUSAGE_CHILDREN).ru_maxrss`。pilot の build 記録と同じ）。
- 記録だけ。

### 3-7 canary の bitwise の一致

- 本番で作った affine の shard と、pilot v2 の affine の shard（`/data1/test/readyneuro/ext2/pilot_v2/affine/shards/train/MNI152NLin2009cAsym_affine/<key>.tar`）を比べる。
- 比べ方は定義 v2 の 1-1 と同じ。次の 3 つがすべて成り立てば一致とする。
  1. member の名前の並びが同じ。
  2. bundle の json 以外の member の byte 列が同じ。
  3. bundle の json が key の順序まで等しい。
- 両方とも label の key を持たないので、取り除く key はない。key があれば不一致とする。
- file 全体の sha256 も記録する。

## 4. 不適格（E1〜E5）を数える時点

| 規則 | 数える時点 |
|---|---|
| E1 | この build の段。同じ設定での再試行は 1 回まで。2 回失敗したら E1 |
| E3、E4 | この build の段。QC の記録から数える |
| E2、E5 | 次の指示書の select の段 |

- 止める規則の「33 人以上」は、E1〜E5 をあわせた人数である。
- build の script は、build の失敗が 33 人に達した時点で、新しい build を始めずに止まる（指示書 E4）。
