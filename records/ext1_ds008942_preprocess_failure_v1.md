# ext1：ds008942 の前処理の失敗（33 人全員）の原因 v1

- 作成日: 2026-12-07（CC。指示書 `CC_instruction_ext1_select_oom_fix_v1.md` の D5）。調べ方は読み取りだけです。
- 扱いの規則は、本人が 2026-12-07 に、原因を見る前に決めたもの（指示書 D5 の (i)〜(iii)）です。

## 1. 人数

| | 人数 |
|---|---|
| 対象（cohort で eligible） | 33（cohort の表の ds008942 の行は 35、うち 2 人は eligible でない） |
| 前処理が成功 | 0 |
| 前処理が失敗（自動のやり直し 1 回の後も） | 33 |
| 取得の照合の不合格 | 0 |

## 2. 失敗の内容と段階（被験者ごとの log `/data1/test/readyneuro/ext1/build/logs/ds008942__*.log`）

- 33 人とも、前処理の最後の段（`readyneuro.builder.finalize`）で、同じ理由で止まっています。例（sub-02）：

```
readyneuro.builder.finalize: ds008942__02/native: func gm=27735 brain=58485 -> ship
readyneuro.builder.finalize: ds008942__02/native run func_rest_0: fMRI coverage 39.3% < 60% of the anatomical brain (likely bad registration) -- REJECTING the run
readyneuro.builder.finalize: ds008942__02/native: no usable runs (all dropped/coverage-rejected) -- shipping nothing
readyneuro.builder.driver: ds008942__02 produced no deliverable (None) -- no .done, resume rebuilds it
```

- 位置合わせなどの前の段は終わっており、最後に「fMRI が解剖画像の脳の 60% 以上を覆っていること」という builder の規則で、唯一の rest の run が除かれ、出力が空になりました。やり直し（2 回目）も同じ値で同じ結果です。
- 33 人の被覆率: 最小 29.0%、中央値 36.9%、最大 45.4%（全員 60% 未満）。

## 3. データの性質

- ds008942 は「Distinct spatial organization of human hippocampal perfusion and microvascular pulsatility across age」（7T、Siemens）。
- rest の BOLD は 33 人とも同じ形：160 × 160 × **28 slice**、voxel 1.2 mm 等方、つまり z 方向の範囲は **33.6 mm** だけです（海馬を狙った slab の撮像。TR 0.04 s、sequence `nih5k3d1_896`）。T1w は 320 × 320 × 224（0.7 mm）。
- 撮像の範囲がもともと脳の一部しか覆っていないので、被覆率が 60% に届かないのは、位置合わせの失敗ではなく、データの性質です。

## 4. 取得の漏れの確認（取得の一覧 v2 と、OpenNeuro の一覧と、builder が使うファイル）

| ファイル（被験者ごと） | OpenNeuro にある数 | 取得の一覧 v2 | 取得・照合 |
|---|---|---|---|
| `anat/*_T1w.nii.gz` | 35 | 33（eligible の人） | 33 / 33 OK |
| `func/*_task-rest_run-01_bold.nii.gz` | 33 | 33 | 33 / 33 OK |
| `func/*_task-rest_run-01_bold.json` | 33 | 33 | 33 / 33 OK |
| `dataset_description.json`、`participants.tsv` | 1 ずつ | 1 ずつ | OK |
| `anat/*_T1w.json` | 35 | なし | 取得していない |
| `func/*_task-rest_run-01_cbv.nii.gz` / `.json` | 33 ずつ | なし | 取得していない |

（OpenNeuro の一覧は `/data1/test/readyneuro/sources/ext1_catalog_v1/listing/ds008942.json`、照合は `/data1/test/readyneuro/ext1/fetch_verification_v2.csv` の ds008942 の 101 行がすべて `ok=True`。）

- 取得していないのは、T1w の sidecar の json と、CBV（灌流の別の撮像）だけです。builder は T1w の画像と rest の BOLD とその json を使い、位置合わせまで進んでいるので、必要なファイルは揃っていました。CBV は BOLD ではなく、取ってきても rest の BOLD の範囲（33.6 mm）は変わりません。rest の BOLD は 1 人 1 run しかなく、ほかに取れる run もありません。

## 5. 規則のどれに当たるか

- **(ii) データ側の性質が原因**（規則を変えない builder では処理できない）に当たります。
- 扱い: 事前登録のとおり、失敗した 33 人を除いて進みます。何も変えません。ds008942 は選択の段で「no preprocessed shard」として除外の一覧に入り、study として残りません（残る study の数は、選択の結果で決まる）。
- 取得のやり直しや前処理のやり直しのコマンドは要りません。連鎖は、この件を待たずに起動できます。
