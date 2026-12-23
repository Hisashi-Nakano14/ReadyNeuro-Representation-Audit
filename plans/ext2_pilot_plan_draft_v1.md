# EXT2 pilot 計画の下書き v1（実行しない）

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext2_feasibility_v1.md` の T7）
- **これは下書きです。実行しません。** F が次の指示書で確定します。builder のコードは変えていません。下の「変える箇所」は案です。
- 根拠: `artifacts/ext2_feasibility_report_v1.md`（T2 の読解、T6 の見積もり）。

## 1. 目的

位置合わせの種類（剛体 = 現行、affine）だけを変えた入力を、少人数で作り、技術的に通るかを確かめる。性別などの label は使わない。結果の向き（幾何と embedding のどちらが残るか）は、この pilot では見ない。

## 2. 対象（6 人以下、3 study 以上）

### 2-1 第一候補: ext1 の pipeline pilot の 5 人（5 study）

| # | study | shard | 備考 |
|---|---|---|---|
| 1 | ds000030 | ds000030__11104 | run 8 |
| 2 | ds000201 | ds000201__9094 | run 10 |
| 3 | ds000221 | ds000221__010284 | run 1 |
| 4 | ds002785 | ds002785__0173 | run 6 |
| 5 | ds002790 | ds002790__0011 | run 4 |

- 選び方（label を見ない規則。2026-12-01 の pipeline pilot と同じ）: b31 の 21 study を ID 順に並べた先頭の 5 study で、それぞれ凍結済みの ranking（`rank_within_study`）が 1 の被験者。被験者の一覧は `artifacts/ext1_pipeline_pilot_criteria_v1.md` の 47–53 行の表。run の数は rebuild manifest の値。
- 利点: raw（3.40 GB、`/data1/test/readyneuro/ext1_pilot/raw/`）と、同じ環境（FreeSurfer 8.2.0、`fsl-mcflirt 2111.0`、ANTs 2.6.5）で作り直した剛体の shard（`/data1/test/readyneuro/ext1_pilot/build/shards/`）が残っている。剛体の回帰の確認の比較の相手がある。
- 注意: この 5 人は b31 の study（pretraining の corpus の study）の被験者で、ext1 の cohort ではない。

### 2-2 追加の案（F が決める）: ext1 の cohort から 1 人

- ext1 の raw（`/data1/test/readyneuro/ext1/raw/`）から作る経路を通すため。選び方: T4 と同じ規則で、ext1 の 9 study を ID 順に並べた最初の study（ds004665）の、被験者 ID 順の先頭（ds004665__003。run 1 つで前処理が約 5 分と短い）。
- 合計 6 人、6 study。

## 3. 水準

| 水準 | 作り方 | 出力先（案） |
|---|---|---|
| 剛体（回帰の確認） | 変更後のコードで、剛体のまま作り直す | `/data1/test/readyneuro/ext2/pilot/rigid/` |
| affine | T1 → template の 1 か所だけ `-m affine` にする | `/data1/test/readyneuro/ext2/pilot/affine/` |

- 変更の案（新しい版の前処理の file を作る。ReadyNeuro の clone の中の既存の file は書き換えない）:
  - `preprocess/openneuro.py` 251 行 `rigid_register(t1_brain, mni_brain, t1_lta, t1_mat)` の T1 → template の位置合わせだけを、`mri_synthmorph register -m affine` にする。315 行の平均 EPI → T1 は、同じ被験者の中なので剛体のまま。
  - 変換の種類は、環境変数か config の key で選ぶ（既定値は `rigid`）。剛体の水準は、既定値で、変更前と同じコマンド行になることを確かめる。
  - 出力は別の `pretrain_root` に置く。`SPACE = "native"`（53 行）と shard の `space: native` の扱いは F が決める（3-1 を参照）。
- 3-1 決めること: affine の shard の `space` の名前を `native` のままにするか、`affine` などに変えるか。変えると、driver の deliverable、`BidsLayout` の path、抽出の読み込みの path（`train/native/`）にも変更が及ぶ。変えない場合は、別の root に置き、記録で区別する。

## 4. 確認項目の案

| # | 項目 | 合否の基準の案 |
|---|---|---|
| 1 | 剛体の再現 | 第一の基準: 2026-12-01 の作り直しの shard と **bit 単位で一致**。一致しない場合の基準（pipeline pilot と同じ）: run の構成、patch の数と座標が bit 単位で一致、in-brain の voxel の違いが 1 人あたり 1 個以下、皮質の mask の Dice ≥ 0.9999、int8 の信号の一致 ≥ 99.8%、run ごとの相関 ≥ 0.99999 |
| 2 | affine の入力が抽出を通る | 6 人 × 2 checkpoint（readyneuro-747h/seed42、readyneuro-22373h/seed42）で、凍結済みの抽出の経路が error なしで終わり、出力が有限。決定性の clip が bit 単位で一致 |
| 3 | shard の schema が同じ | member の名前、dtype、`schema_version`（3）、bundle の key が剛体と同じ。違うのは値と、`bold_idx` の長さと patch の数だけ |
| 4 | 被験者ごとの変換が保存される | 前処理は scratch を被験者ごとに消すため、T1 → template の LTA と FSL の行列（`t1_to_mni.lta` / `.mat`）を、消す前に別の場所に写す仕組みが要る（builder の変更か wrapper。F が決める）。6 人すべてで、行列が保存され、12 自由度（剛体は行列式 ±1、affine は 1 でない）であること |
| 5 | D2 と Q1 の特徴量が計算できる | 凍結済みの D2、Q1 の関数が 6 人で通る。Q1 の絶対座標の範囲の外の patch の数を記録する（値は見ない） |
| 6 | T2 の 2-8 の経路をすべて通す | 報告の 9 章の一覧の各項目に、通ったことの記録（log の行）がある |
| 7 | label と結合しない | pilot の script が、participants.tsv と shard の meta の `sex`、`age` を読まない。出力に label の列がない |

## 5. 予想時間と、誰が起動するか

| 段 | 内容 | 予想時間 | 起動 |
|---|---|---|---|
| P0 | コードの変更（新しい版）と、合成データでの test | 1〜2 時間 | CC |
| P1 | 前処理: 6 人 × 2 水準（12 回）、6 worker | 約 1.5 時間（ext1 の pipeline pilot は 5 人で 41.8 分、1 人あたり peak 15〜19 GB。6 worker の合計 peak は約 100 GB） | **本人**（CPU を 6 core 使い、1 時間を超える） |
| P2 | 照合（項目 1、3、4） | 10 分 | CC |
| P3 | 抽出: 12 shard × 2 checkpoint、GPU 1 基 | 約 5 分（pipeline pilot は 5 人で 1 checkpoint あたり約 28 秒） | **本人**（GPU） |
| P4 | 特徴量（項目 5）と記録 | 10 分 | CC |

- P1 と P3 は、GPU、CPU を多く使う、1 時間を超える、のどれかに当たるので、本人が起動します。CC は、コマンドと、memory の上限つきの scope（例: `systemd-run --user --scope -p MemoryMax=… -p MemorySwapMax=0`）を書いて渡すだけにします。

## 6. この pilot で決めないこと

- 非線形の水準（SynthMorph の `-m joint` / `-m deform`）。変換が行列でなくなるため、前処理の合成と再標本化の経路（`resample_bold_to_file` の 1 frame ごとの 4×4 行列）を作り直す必要がある。
- 幾何の統計と密な baseline の定義（事前登録で決める）。
- 主 cohort の 648 人の作り直し。
