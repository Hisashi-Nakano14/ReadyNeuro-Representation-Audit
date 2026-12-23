# EXT2 pilot の結果の報告 v1（第2部 B1〜B5）

- 作成日：2026-12-08。作成者：CC。
- 指示書：`artifacts/CC_instruction_ext2_pilot_v1.md` の第2部と 8 章。`artifacts/CC_instruction_ext2_pilot_prelaunch_fix_v1.md` の 6 章で読み替えた。
- 基準と定義：
  - 基準：`artifacts/ext2_pilot_criteria_v2.md`（tag `ext2-pilot-criteria-v2`、`0e3f593`）。
  - 定義：`artifacts/ext2_pilot_metric_definitions_v2.md`。
  - どちらも起動の後に変えていない。
- 出力先：`/data1/test/readyneuro/ext2/pilot_v2/`。
  - run_id は `75e8550b6827438a9b79781bb128d175`。
  - 起動は本人で、2026-12-08 13:20:55。完了は 15:35:47。
- 判定の元：`verify/pilot_metrics.json`。sha256 は `artifacts/ext2_pilot_report_v1.json` の `source_metrics_sha256` にある。
  - CC は計算をやり直していない。
  - この file の値を、基準 v2 の閾値に当てはめただけ。
- 機械で読める形：`artifacts/ext2_pilot_report_v1.json`。
- label（性別、年齢、Manufacturer）は読んでいない。`participants.tsv` は開いていない。
- 本番に進むかどうかの判断は含めない。

## B1 完了の確認

- `PILOT_COMPLETE.json` があることを確かめた。
- 7 段すべてが `ok`。
  - build_rigid_regress と build_affine：同じ scope で、7,489 秒。
  - noise_floor：21 秒。
  - select_affine：53 秒。
  - extract：360 秒。
  - features：99 秒。
  - verify：69 秒。
- すべての scope で、return code は 0、`oom_kill` は 0。
- console log の最後の行は `COMPLETE`。

## 1. 判定の label と K1〜K6

**PILOT_PASS**（K1〜K6 がすべて成立）。

- CC の判定は、script が出した判定（`evaluation_by_script`）と一致した。
- 計算できなかった条件はない。

| 条件 | 判定 | 数値と根拠 |
|---|---|---|
| K1 剛体の再現 | **成立（(a)）** | 9/9 人が bitwise に一致（定義 1-1）。不一致は 0 人で、作り直しは 0 人 |
| K2 (a) 行列式 0.5〜2.0 | 成立 | 9 人の det(T) は 1.1149〜1.5434 |
| K2 (b) 体積の整合 ±5% | 成立 | \|V_out / (V_native × det) − 1\| の最大は 3.5 × 10⁻⁴ |
| K2 (c) Dice(affine) ≥ Dice(rigid) − 0.02 | 成立 | 差（affine − rigid）は −0.0013〜+0.0177。最小は ds008507__12 |
| K2 (d) CV(affine) < CV(rigid) | 成立 | V_out の CV は affine 0.00817、rigid 0.10802 |
| K2 | **成立** | 9 人すべてで (a)(b)(c)、かつ (d) |
| K3 (a) schema | 成立 | 9/9。schema 3、space `MNI152NLin2009cAsym_affine`、bold_shape [97, 115, 97]、member の接尾辞は ext1 と同じ、label の key はない |
| K3 (b) select | 成立 | 9 人が含まれ、除外は 0 |
| K3 (c) 抽出 4 モデル | 成立 | 22373h/seed42、random-init seed101、hcpya-native/seed42、hcpya-mni/seed42 のすべてで、9/9 が完了。形も合い、値は有限 |
| K3 (d) 埋め込みの一致（K1 (a) なので判定に使う） | 成立 | rigid_regress の shard から 22373h/seed42 で抽出した 9/9 人の埋め込みが、ext1 の既存の埋め込みと bitwise に一致（許容差 0） |
| K3 | **成立** | |
| K4 | **成立** | affine の 9 人で、D2、Q1_absolute、Q1_normalized が有限。密な baseline の候補（54 配列）が有限。変換（`t1_to_mni.lta`、`.mat`）は 9/9 人で保存されている |
| K5 | **成立** | coverage < 0.60 の被験者は 0/9。affine の最小は 0.9031（ds004665__1031） |
| K6 (a) memory | 成立 | 全 6 scope（verify を含む）で oom_kill = 0、rc = 0。journal に systemd-oomd の kill はない（journal は読めた） |
| K6 (b) 容量 | 成立 | C = 548.1 GB ≤ 0.8 × 空き 938.8 GB = 751.0 GB（C は空きの 58.4%） |
| K6 | **成立** | |

## 2. K1 の内訳（v2）

- **(a) で成立した。** (b1)、(b2) は使っていない。
- bitwise に合った人数は 9/9（`noise_floor/k1_bitwise.json`）。
  - 1-1 の 3 つの条件が、9 人すべてで成り立った。member の名前の並びが同じ。bundle の json 以外の中身が同じ。既存側から age と sex の key を除いた後の bundle の json が、key の順序まで含めて同じ。
  - tar の file 全体の sha256 は、定義 1-1 に書いたとおり、bundle の json の違いのため一致しない。両方の値は記録してある。
- 一致しない被験者がいないので、作り直しはしていない。noise floor も作っていない。
- 被験者ごとの D、F、P_D、P_F、Jaccard 係数は、定義により計算の対象がない（`K1.per_subject` は空）。
- 補足：rigid_regress の build も、変更後の builder（`ReadyNeuro_ext2_v1`、kernel sha `efbb9a32…`）で `t1_to_template_model: rigid` を指定して作った。9 人すべての build 記録に、ext1 と同じ thread と device の環境（各 thread 数が 1、`CUDA_VISIBLE_DEVICES=""`）が残っている。

## 3. K2：9 人それぞれの値

| 被験者 | det(T) | 体積の比 − 1 | Dice rigid | Dice affine | 差 | coverage rigid | coverage affine |
|---|---|---|---|---|---|---|---|
| ds004665__1031 | 1.1149 | +2.16e-05 | 0.8857 | 0.8861 | +0.0004 | 0.9032 | 0.9031 |
| ds008507__12 | 1.3375 | −4.51e-06 | 0.8293 | 0.8280 | −0.0013 | 0.9770 | 0.9770 |
| ds008557__21 | 1.5434 | +2.52e-05 | 0.9050 | 0.9051 | +0.0001 | 0.9999 | 0.9999 |
| ds008579__20461 | 1.3724 | −1.53e-04 | 0.9342 | 0.9341 | −0.0001 | 0.9964 | 0.9964 |
| ds008765__YA005 | 1.5124 | +8.75e-06 | 0.9120 | 0.9296 | +0.0177 | 1.0000 | 1.0000 |
| ds008844__9045 | 1.2522 | −6.32e-05 | 0.9096 | 0.9095 | −0.0001 | 0.9779 | 0.9779 |
| ds008919__037 | 1.1814 | +3.53e-04 | 0.9163 | 0.9164 | +0.0001 | 0.9891 | 0.9889 |
| ds008985__9059 | 1.3141 | −9.91e-05 | 0.7239 | 0.7249 | +0.0010 | 0.9976 | 0.9975 |
| ds009062__027 | 1.4624 | −1.79e-04 | 0.8528 | 0.8542 | +0.0014 | 1.0000 | 0.9999 |

- LTA から読んだ行列式（照合のためだけで、判定には使わない）は、9 人すべてで det(T) と 1 × 10⁻⁶ の桁で一致した。
- 剛体の det（T1 → template）は 9 人すべてで 1.0000（差は 1 × 10⁻⁶ 未満）。
- 出力の空間の脳 mask の体積：
  - affine は 2,017,221〜2,067,928 mm³。
  - 剛体は 1,321,134〜1,812,139 mm³。
- Dice が低い被験者は、剛体でも affine でも低い（ds008985__9059 は 0.72）。affine で下がってはいない。

## 4. 報告のみの量（B3）

### patch 数

| 被験者 | 剛体（ext1） | affine |
|---|---|---|
| ds004665__1031 | 900 | 980 |
| ds008507__12 | 758 | 969 |
| ds008557__21 | 658 | 979 |
| ds008579__20461 | 741 | 970 |
| ds008765__YA005 | 673 | 964 |
| ds008844__9045 | 810 | 968 |
| ds008919__037 | 803 | 942 |
| ds008985__9059 | 743 | 946 |
| ds009062__027 | 703 | 966 |

- 変動係数は、剛体 0.1000、affine 0.0135。
- 被験者の間の SD は、剛体 75.4、affine 13.1。

### 座標の平均と SD の特徴量（D2）

値は mm。

| 量 | 剛体 範囲 | affine 範囲 | 被験者の間の SD 剛体 → affine |
|---|---|---|---|
| 平均 x | −0.41〜0.60 | −0.61〜0.36 | 0.339 → 0.302 |
| 平均 y | −18.47〜−15.96 | −18.68〜−16.63 | 0.874 → 0.666 |
| 平均 z | 14.93〜16.81 | 15.26〜17.22 | 0.598 → 0.675 |
| SD x | 33.43〜38.76 | 37.52〜38.53 | 1.509 → 0.353 |
| SD y | 35.74〜46.81 | 43.08〜44.96 | 3.149 → 0.645 |
| SD z | 25.00〜27.90 | 30.17〜31.98 | 0.957 → 0.622 |

SD の特徴量の CV は、次のように変わった。

- x：0.042 → 0.009
- y：0.077 → 0.015
- z：0.036 → 0.020

### select の時間方向の選択

**9 人すべてで剛体と同じだった。** 次の 4 つが一致した。

- 選ばれた run
- frame 数
- 候補の block の数 M
- K18 と K16 の block の選択

### coverage

3 章の表のとおり。

- 選んだ run の coverage の、剛体と affine の差は、最大で 0.00015。
- ほかの run の coverage は、`pilot_metrics.json` の `K5.coverage_all_runs_affine` と `K5.coverage_all_runs_rigid` にある（zip に入っている）。

### 行列式（affine、T1 → MNI）の一覧

| 被験者 | det |
|---|---|
| ds004665__1031 | 1.1149 |
| ds008507__12 | 1.3375 |
| ds008557__21 | 1.5434 |
| ds008579__20461 | 1.3724 |
| ds008765__YA005 | 1.5124 |
| ds008844__9045 | 1.2522 |
| ds008919__037 | 1.1814 |
| ds008985__9059 | 1.3141 |
| ds009062__027 | 1.4624 |

- 中央値は 1.3375。
- 9 人すべてで 1 より大きい。T1 を template の大きさに合わせるため、拡大している。

### Q1 の範囲の外の patch の数

報告のみで、K4 の判定は「有限」だけ。

- 剛体（既存）：[0, 0, 0, 0, 0, 0, 1, 0, 0]
- affine：[0, 10, 6, 15, 8, 15, 13, 7, 1]
- 被験者の順序は、上の表と同じ。

### 時間の実測（build、1 人あたり）

- rigid_regress は、9 人の合計で 27,708 秒。ext1 の同じ 9 人の合計は 27,761 秒で、比は 0.998。
- affine は、9 人の合計で 27,938 秒。比は 1.006。
- 1 人の最短は 298 秒（ds004665__1031）、最長は 6,182 秒（ds008507__12）。いずれも rigid_regress の値。
- 2 水準を 8 並列で並べた build の段の経過時間は、7,489 秒（2.08 h）。

### memory の実測

- 子 process の RSS の最大は、rigid_regress 16.03 GiB（ds008557__21）、affine 16.03 GiB。
- build の scope（MemoryMax 180 GiB、swap 0）について：
  - `memory.peak` は 193,273,528,320 B で、上限ちょうど。
  - `memory.events` は max = 1,242、oom = 0、oom_kill = 0。
  - 上限に 1,242 回当たり、そのたびに回収されて（page cache と考えられる）、OOM なしに終わった。
- ほかの段の peak は次のとおり。
  - noise_floor：1.6 GB
  - select：4.0 GB
  - extract：5.3 GB
  - features：4.2 GB
  - verify：9.1 GB

### 容量の実測

- shard の平均は、rigid_regress 589 MB、affine 813 MB。
- affine の 9 人の shard の合計は 7.32 GB で、ext1 の同じ 9 人は 5.30 GB（1.38 倍）。
- 変換は 1 人あたり約 17 KB。
- pilot は scratch を残す設定。残した scratch は 1 人あたり平均 10.66 GB で、pilot_v2 全体で約 192 GB（rigid_regress 95 GB、affine 97 GB）。
- verify の時点の /data1 の空きは 938.8 GB で、この 192 GB を使った後の値。

### 648 人への外挿

ext1 の 648 人の合計 2,026,119 秒に、9 人の時間の比を掛けた。

| 水準 | 8 並列 | 12 並列（ext1 と同じ並列数） |
|---|---|---|
| rigid_regress | 70.2 h | 46.8 h |
| affine | 70.8 h | 47.2 h |

容量（affine 1 水準）は、合計 C = 548.1 GB。内訳は次のとおり。

- S（shard）：539.3 GB
- X（変換）：0.011 GB
- E（埋め込み）：8.8 GB

### feasibility の「初めて通る経路」12 か所

**12/12 が通った。** 通らなかったものはない。

| # | 経路 | 通った根拠 |
|---|---|---|
| 1 | SynthMorph の affine の model | affine の 9/9 人の build が `ok`。build 記録の `t1_to_template_model: affine` |
| 2 | 切り替えのための新しい引数 | rigid と affine の両方が同じ builder で `ok`。rigid 側は ext1 と bitwise に一致（K1 (a)） |
| 3 | `lta_convert --outfsl`（拡縮を含む LTA） | 変換が 9/9 人で保存された。LTA の行列式が det(T) と一致し、type は 1 |
| 4 | `fsl_to_ras` に 12 自由度の行列 | affine の shard ができた。K2 (c) の Dice の計算もこの関数で通った |
| 5 | label の最近傍の再標本化（拡縮つき） | `seg_bold` が K2 (c) と K5 で使えた（9/9） |
| 6 | T1 の再標本化（拡縮つき） | build が `ok`。重ね合わせ画像ができた |
| 7 | 合成と BOLD の再標本化（拡縮つき） | affine の shard が schema の検証（K3 (a)）を通った。値は有限 |
| 8 | 被験者ごとの変換の保存 | K4 の transforms 9/9 |
| 9 | `SPACE` の名前 | shard の space は `MNI152NLin2009cAsym_affine`。抽出（K3 (c)）が通った |
| 10 | affine の shard で select をやり直す | K3 (b) は 9 人が含まれ、除外は 0。選択は剛体と同じ |
| 11 | Q1 の範囲の外の patch を端の cell に入れる | affine の 8/9 人で範囲外の patch があり、この経路を通った。値は有限 |
| 12 | 前処理を memory の上限つきの scope で動かす | build の scope が rc = 0、oom_kill = 0 で終わった（上限に当たり、回収された） |

## 5. 本番の見積もり

数字だけを示す。どれを採るかは本人が決める。

- **前処理の時間（affine、648 人）**：8 並列で約 70.8 h、12 並列で約 47.2 h。
  - ext1 は実際に 12 並列で 50.2 h かかった。
  - rigid_regress も作り直す場合は、それぞれ同じくらいの時間がさらにかかる。
- **memory の上限と並列数の案**：
  - **案 1**：8 並列、MemoryMax 180 GiB。この pilot で、OOM なしに終わった構成（約 71 h）。
  - **案 2**：12 並列（ext1 と同じ）。子の RSS の最大 16.03 GiB × 12 で、最悪 192 GiB になる。上限は 180 GiB より上に設定する必要がある（例：220 GiB。機械の RAM は 251 GiB）。この構成は pilot では確かめていない。
- **容量**：affine 1 水準で 548.1 GB。verify の時点の空き 938.8 GB の 58%。
  - 本番では scratch を残さないことが前提。残すと、1 人 10.66 GB × 648 で約 6.9 TB になる。
  - pilot_v2 の scratch（約 192 GB）を残すか消すかは、本人の判断。CC は消していない。

## 6. 重ね合わせ画像の path

いずれも上段が剛体、下段が affine。見え方の確認は本人が目で行う。

- `/data1/test/readyneuro/ext2/pilot_v2/verify/overlays/ds004665__1031_rigid_top_affine_bottom.png`
- `/data1/test/readyneuro/ext2/pilot_v2/verify/overlays/ds008507__12_rigid_top_affine_bottom.png`
- `/data1/test/readyneuro/ext2/pilot_v2/verify/overlays/ds008557__21_rigid_top_affine_bottom.png`
- `/data1/test/readyneuro/ext2/pilot_v2/verify/overlays/ds008579__20461_rigid_top_affine_bottom.png`
- `/data1/test/readyneuro/ext2/pilot_v2/verify/overlays/ds008765__YA005_rigid_top_affine_bottom.png`
- `/data1/test/readyneuro/ext2/pilot_v2/verify/overlays/ds008844__9045_rigid_top_affine_bottom.png`
- `/data1/test/readyneuro/ext2/pilot_v2/verify/overlays/ds008919__037_rigid_top_affine_bottom.png`
- `/data1/test/readyneuro/ext2/pilot_v2/verify/overlays/ds008985__9059_rigid_top_affine_bottom.png`
- `/data1/test/readyneuro/ext2/pilot_v2/verify/overlays/ds009062__027_rigid_top_affine_bottom.png`

zip にも同じ 9 枚が入っている。

## 7. 止まった箇所、やり直した箇所

- pilot は止まらなかった。やり直した段もない。
- CC の B1 は 2 回行った。
  - 1 回目は 2026-12-08 13:19。pilot の起動（13:20:55）の前だったので、`pilot_v2/` がなかった。CC はそれを報告して止まった。何も書いていない。
  - 2 回目は 15:39 で、完了を確かめた。

## 8. commit、tag、zip、timestamp

- commit：`c8d3664fe6500fa6eac74bb21df309889af1b405`（報告の md と json）。
  - tag `ext2-pilot-v1`（注釈付き、tag object `7080f11`）。
  - この節は、その後の commit で埋めた。
- zip：`artifacts/audit/ext2_audit_pilot_results_v1_20261208.zip`
  - 2026-12-08 15:43 作成、24 件、558,285 byte。
  - sha256 `b120c673fddbbdae7cb1ec783107e7b76eb803f7f7d6a7878f004d67fbb0d438`。
  - 中の各 file の sha256 は `SHA256SUMS.txt` にある。
  - shard、埋め込み、重み、license は入れていない。
- 写し：`~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/`。
  - sha256 の一致を確かめた。
  - 索引に 26 行目を足した。
- timestamp：結果については取っていない（B5 の手順にない）。
  - 判定基準 v2 の時刻の証明は、起動の前に取ってある。DigiCert 2026-12-08 03:51:05 GMT、Verification OK、commit `bee4727`。
- push はしていない。

## 9. 指示からの逸脱

1. 重ね合わせ画像を 1 枚（ds008985__9059）だけ開いて、描画されていることを確かめた。見え方の評価はしていない。
2. zip には、B5 の一覧に加えて、判定の根拠の json を入れた。`verify/geometry_metrics.json`、`noise_floor/k1_bitwise.json`、`scopes/*.json` の 3 種類。
3. ほかに、指示からの逸脱はない。基準、定義、閾値、比較の方法は変えていない。計算はやり直していない。push はしていない。
