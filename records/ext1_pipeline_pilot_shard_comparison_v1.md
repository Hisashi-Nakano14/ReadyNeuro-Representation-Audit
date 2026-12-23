# ext1 pipeline pilot P4：作り直した入力と、公開されている入力の比較 v1

- 実行日: 2026-12-01
- 基準: `artifacts/ext1_pipeline_pilot_criteria_v1.md`（commit `e7e377d`）の判定の基準 (1)。数値の全体: `artifacts/ext1_pipeline_pilot_shard_comparison_v1.json`。比較は 1 回だけ実行しました。
- 作り直した入力: ReadyNeuro `23ddb77` の builder を規則を変えずに実行（FreeSurfer 8.2.0、FSL mcflirt 2111.0、ANTs 2.6.5。`artifacts/ext1_pipeline_environment_v1.md`）。出力は `/data1/test/readyneuro/ext1_pilot/build/shards/train/native/`。
- 公開されている入力: `/data1/test/readyneuro/raw/b31_primary_v1/shards/`（b31 の解析に使った shard）。

## 判定

**`SHARD: NOT BITWISE`**（5 人のすべてで、bit 単位では一致しませんでした）

## 被験者ごとの要点

| 被験者 | tar の member（一致 / 全体） | run の数 | patch の数（公開 / 作り直し） | patch の座標 | in-brain の voxel（公開 / 作り直し） | 皮質の mask の Dice（BOLD / T1） | run の信号の相関（最小） | 値が完全に同じ要素の割合 | 信号の絶対差の最大値（int8） |
|---|---|---|---|---|---|---|---|---|---|
| ds000030 sub-11104 | 4 / 44 | 8 | 794 / 794 | 一致（grid と world の両方） | 200,000 / 200,000（index も一致） | 0.99999 / 0.99999 | 0.9999989 | 99.89–99.95% | 106（8 run 中 5 run は 1） |
| ds000201 sub-9094 | 8 / 52 | 10 | 551 / 551 | 一致 | 139,753 / 139,753（一致） | 1.00000 / 1.00000 | 0.9999987 | 99.88–99.97% | 136（10 run 中 2 run は 1） |
| ds000221 sub-010284 | 4 / 16 | 1 | 720 / 720 | 一致 | 188,948 / 188,948（一致） | 0.99999 / 1.00000 | 0.9999996 | 99.89% | 1 |
| ds002785 sub-0173 | 3 / 36 | 6 | 906 / 906 | 一致 | 214,435 / 214,435（共通 214,434） | 0.99996 / 0.99998 | 0.9999990 | 99.90–99.91% | 158 |
| ds002790 sub-0011 | 3 / 28 | 4 | 600 / 600 | 一致 | 154,973 / 154,972（共通 154,972） | 0.99999 / 0.99999 | 0.9999994 | 99.91–99.95% | 139（4 run 中 2 run は 1） |

- **run の構成は 5 人すべてで一致しました**（tar の member の名前の集合が同じ。どの member も、片方にしかないものはない）。builder の discover が選ぶ T1 と run の一覧は、rebuild manifest の source の URI と、順序まで同じでした（`artifacts/ext1_pipeline_pilot/discover_vs_manifest.json`）。
- **patch の数と座標は 5 人すべてで bit 単位で一致しました**（凍結済みの `sampler.build_layout` による。voxel の座標の中心と world の mm の中心の両方）。
- 一致した member: 被験者の `.json`、`bold_affine`、`t1_affine` は 5 人すべてで一致。`bold_idx` は 3 人で一致。ds000201 では BOLD の mask と seg、`t1_idx` も一致。
- 一致しなかった member: T1 の値と mask と seg、各 run の `values`（int8）、`mean`、`std`、run の `.json`（`scale` の値、ds002785 と ds002790 では `mean_scale` も）。
- 信号（int8 の値）: 共通の voxel × frame の 99.88–99.97% が完全に同じ値でした。違う値の多くは差が 1 ですが、run によっては、ごく一部の要素に大きな差（最大 158）があります。run ごとの相関はすべて 0.9999987 以上でした。
- T1 の値（共通の voxel）: 絶対差の最大は 1–25、相関は 0.9999996 以上。

## 限界

- 公開の入力を作ったときの software の version は記録されていません。FreeSurfer は 8.0 以降であることだけが code から分かり、この pilot では 8.2.0 を使いました。FSL と ANTs の version は不明で、導入の時点の最新を使いました。bit 単位で一致しなかった原因が version の違いかどうかは、この比較では区別できません。
- OpenNeuro の dataset の version: 5 つの dataset はどれも、公開の入力が作られた日（manifest の `sampled` 2026-08-02）より後に snapshot が作られていません（`artifacts/ext1_pipeline_pilot/dataset_versions_v1.json`）。取得した raw の file の ETag は、P3 の後にも 34 / 34 が P2 の時点と同じでした。ただし、公開の入力が当時どの version から作られたかの記録はありません。
- 5 人だけの比較です。

## 次の段階

判定の基準 (2)（embedding の比較）と (3)（総合の判定）は、本人が embedding を抽出した後（P5、P6）に当てはめます。凍結済みの run と clip の選択を作り直した入力に当てた結果は、5 人すべてで選ばれた run と K18、K16 の clip が凍結済みのものと同じでした（`artifacts/ext1_pipeline_pilot/selection/selection.json`。違いは 3 人の `n_cortical_voxels` の ±1 だけ）。
