# ext1 R3：run ごとの処理の独立性の確認 v1

- 実行日: 2026-12-01
- 対象: pilot の被験者 `ds000030 / sub-11104`（pilot ですべての run を入力にして作り直した shard がある）。
- 方法: T1w と `rest_plain` の run（`sub-11104_task-rest_bold.nii.gz`）とその sidecar（run の階層と dataset の階層の `task-rest_bold.json`）、`participants.tsv` だけを置いた入力から、pilot と同じ code（ReadyNeuro `23ddb77`）と software（FreeSurfer 8.2.0、FSL mcflirt 2111.0、ANTs 2.6.5）で shard を作りました。work item は、builder 自身の関数を限定した local の file に当てて作りました（`scripts/ext1_acquisition_v1.py` の `build_item`。T1、TR = 2.0、participants の metadata は pilot の discover と同じ）。出力は `/data1/test/readyneuro/ext1_r3/build/`。所要時間 6.4 分、peak の memory 14.5 GB。
- 比較: その rest の run について、pilot の shard（`func_rest_4`）と、今回の shard（`func_rest_0`。入力の中での順番が 0 になる）を比べました。数値の全体: `artifacts/ext1_run_independence_check_v1.json`。

## 判定

**`RUN INDEPENDENCE: FAIL`**（指示書の R3 の 3 にしたがい、ここで止まります。すべての run を取得するかどうかは本人が決めます）

## 違い

| 項目 | すべての run（pilot） | rest と T1w だけ | bit 単位で一致 |
|---|---|---|---|
| T1 の値、T1 の mask（idx、gm、cortical_gm、seg）、affine | — | — | **一致**（すべて） |
| 被験者の `.json` | — | — | 一致 |
| patch の数と座標（grid、world） | 794 | 794 | **一致** |
| BOLD の in-brain の voxel（`bold_idx`） | 200,000 | 199,958 | 不一致（rest だけの方が 42 少ない。rest だけの voxel はすべて、すべての run の voxel に含まれる） |
| BOLD の皮質の mask（`bold_cortical_gm`） | 77,746 voxel | 77,746 voxel | 共通の voxel の上で同一（Dice 1.0）。配列としては長さが違うので不一致 |
| `bold_gm`、`bold_seg` | — | — | 共通の voxel の上で同一。配列としては不一致 |
| rest の run の平均（`mean`）、SD（`std`） | — | — | 共通の voxel の上で同一。配列としては長さが違うので不一致 |
| rest の run の信号（int8 の `values`） | — | — | 共通の voxel × frame の 99.92% が同じ値、違いは最大 1、相関 0.9999997 |
| rest の run の `scale` | 0.02688167 | 0.02688238 | 不一致 |

## 解釈（記述）

- BOLD の in-brain の mask は、被験者のすべての run から作られています。ほかの task の run の視野にだけ入る voxel（この被験者では 42）が、すべての run を入力にしたときだけ mask に入ります。
- そのため、rest の run の配列の長さと、run の量子化の `scale` がわずかに変わり、int8 の値の約 0.08% が 1 だけ変わります。平均と SD は、共通の voxel の上では同じです。
- 皮質の mask と patch の数と座標は同じなので、model に入る patch の位置は変わりません。変わるのは、上の量子化の差と、in-brain の voxel の集合です。
- 基準（その run の信号、平均、SD、scale、mask、patch の数と座標がすべて bit 単位で一致）は満たしません。

## 本人が決めること

1. **すべての run を取得する**（事前登録の B の「R3 が通った場合に限る」の条件のとおり、限定しない）。被験者ごとに builder の規則（最大 20 run）での BOLD の合計は約 609 GB、T1w は約 6 GB（file の一覧からの見積もり）。rest と T1w だけの manifest（233 GB）の file は、そのまま含まれます。
2. rest と T1w だけで進める。この場合は、R3 が通っていないので、事前登録からの逸脱として amendment を書き、新しい tag を打つ必要があります。
