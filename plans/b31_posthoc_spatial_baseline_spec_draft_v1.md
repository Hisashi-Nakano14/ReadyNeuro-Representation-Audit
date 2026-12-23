# Q1：入力の空間統計の baseline — 仕様の案（v1、draft。実行しない）

- 作成日: 2026-11-30
- 根拠: `CC_instruction_b31_posthoc_set2_v1.md` の Q1。**post hoc です。**
- **これは案です。** probe も、study ごとの集計も行っていません。本人が「Q1 を実行してよい」と伝えた後に、別の指示で凍結してから実行します。
- 調べたのは、ラベルを使わない入力の構造だけです（`scripts/b31_posthoc_q1_input_structure_v1.py`、結果 `b31_posthoc_q1_input_structure_v1.json`。105 人の shard の bundle だけを読み、19 秒。study は集計に使っていません）。

## 1. 入力の構造（ラベルを使わない記述）

| 項目 | 値 |
|---|---|
| clip ごとの入力 `x` | shape `[16, N, 216]`、float32。16 frame、N patch、1 patch = 6 × 6 × 6 = 216 voxel。値は ±3 で clip |
| padding | 採用された patch の中の mask 外の voxel は 0（`PatchGrid.gather`）。D2 と同じく、この 0 を含めて扱う |
| patch の採用の閾値 | patch 内の有効な voxel の割合 > 0.10 |
| patch 内の有効な voxel の割合（全 76,792 patch） | 最小 0.102、5% 点 0.130、中央値 0.440、95% 点 0.708、最大 0.981 |
| `coord` | shape `[N, 3]`、float32、**3 次元**（world mm、patch の中心） |
| 座標の間隔 | 値は 12 mm 間隔の格子の上にある（例: x = −65、−53、…）。patch の 1 辺が 12 mm（6 voxel × 2 mm）にあたると読める |
| 全被験者をあわせた範囲 | x −77〜67（144 mm）、y −115〜77（192 mm）、z −49〜71（120 mm） |
| 被験者ごとの範囲の幅（中央値、最小〜最大） | x 132（108〜144）、y 168（144〜192）、z 108（96〜120） mm |
| 被験者ごとの patch の数 | 最小 551、5% 点 617、中央値 723、95% 点 870、最大 937（凍結済みの `cortical_patches` と 105 / 105 で一致） |

座標が 3 次元なので、指示書の枠により格子は **6 × 6 × 6 = 216 cell** です。

## 2. 特徴の定義（枠の中での具体化）

被験者ごと、clip ごとに次を計算します（`x` は D2 と同じ、凍結済みの K = 18 clip の前処理済みの入力）。

1. patch ごとの時間方向の平均 `μ_p` と SD `σ_p` を求める（詳細は 3 の未決定点）。
2. patch の中心 `coord_p` を、variant ごとの格子で 216 cell のどれかに割り当てる。
3. cell `g` ごとに次の 3 つ:
   - `f1[g]` = cell に入った patch の `μ_p` の平均
   - `f2[g]` = cell に入った patch の `σ_p` の平均
   - `f3[g]` = その cell に入る有効な patch の割合（定義は 3 の未決定点）
   - 空の cell は 3 つとも 0
4. 被験者内の集約は、18 clip の算術平均。

**次元**: 216 cell × 3 = **648 次元**（variant ごと）。

variant（この 2 つだけ）:

- **(i) 絶対座標**: 全被験者をあわせた範囲（上の表）で格子を固定する。cell の幅は x 24 mm、y 32 mm、z 20 mm。
- **(ii) 正規化座標**: 被験者ごとに、各軸の座標の範囲を [0, 1] に正規化してから、[0, 1] を 6 等分する。

probe は primary と完全に同じ（frozen outer folds、frozen inner folds、StandardScaler、同じ logistic regression、同じ C grid、`b31-probe` の環境）。

読み方（指示書で固定）: variant ごと、13 checkpoint それぞれについて、

- pretrained BAcc − baseline BAcc < 0.095238 → `no material separation at this sample size`、それ以上 → `spatial statistics below pretrained; not interpreted`
- baseline BAcc − random-init の 5-seed 平均 >= 0.095238 → `spatial statistics above random-init`、それ以外 → `not materially separated from random-init`

## 3. 枠の中で決めきれなかった点と選択肢（CC は選んでいません）

1. **`μ_p` と `σ_p` を計算する voxel**
   - (a) patch の 216 voxel すべて（padding の 0 を含む。D2 の「including deterministic padding」に字面どおり合わせる）
   - (b) patch 内の有効な voxel だけ（padding を除く）
   - (c) まず voxel ごとに時間方向の平均と SD を出し、それを patch 内で平均する（(a) と (b) のどちらの voxel 集合かも決める必要がある）
2. **時間方向の SD の ddof**: 0（D2 と同じ）または 1。
3. **`f3`「有効な patch の割合」の分母**
   - (a) cell に入った patch の数 / その被験者の patch の総数
   - (b) cell に入った patch の、patch 内の有効な voxel の割合の平均
   - (c) cell に入った patch の数 / その cell に入りうる patch の数の上限（cell の体積 / patch の体積）
4. **cell の境界の扱い**: 半開区間 `[a, b)`（最後の cell だけ閉区間）か、ほかの規則か。座標が 12 mm 間隔の格子の上にあるため、境界に乗る patch がありえます。
5. **格子と 12 mm の patch の格子のずれ**: (i) では、cell の幅（24 / 32 / 20 mm）が y と z で 12 mm の倍数ではないので、cell によって入りうる patch の数が異なります（2 個または 3 個など）。そのまま使うか、範囲を 12 mm の倍数に広げて揃えるか。
6. **正規化座標で範囲が 0 の軸**: 理論上は起こりえます（今回の 105 人では、どの軸も幅 96 mm 以上なので起きません）。起きた場合の扱い。
7. **(ii) の解釈**: 正規化すると、脳の大きさや撮像範囲の違い（幾何）は取り除かれますが、patch の数の違い（`f3`）は残ります。そのまま残すか。
8. **時間方向の平均の意味**: 入力は frame ごとに標準化されている（`standardize_frames`）ので、時間方向の平均は patch の間の相対的な値になります。これをそのまま使うことを確認する必要があります。

## 4. 計算時間の見積もり（GPU なし、8 thread）

| 段階 | 見積もり | 根拠 |
|---|---|---|
| 入力の読み込みと特徴の計算（105 人 × 18 clip、2 variant を同時に） | 約 7〜10 分 | D2 の特徴の計算（同じ入力を読む）が約 7 分 |
| probe（2 variant、648 次元、nested CV） | 約 2〜4 分 | primary の mean1024 の probe が 1 回あたり約 45 秒 |
| 判定（13 checkpoint × 2 variant） | 数秒 | |
| **合計** | **約 10〜15 分（1 時間以内）** | |
