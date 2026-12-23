# CC 指示書：Q1 の実行と、Q5 の準備（v1）

- 作成日：2026-12-01
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 起点：commit `200d736`（tag `b31-posthoc-set2-results-v1`）
- 前提：`CC_instruction_b31_posthoc_set2_v1.md`（以下、set 2 の指示書）の報告を受けたもの

## 0. 本人の判断

1. **Q1 を実行する。** 仕様の案の未決定の8点を、下の A1 のとおり確定する。
2. **Q5 を実行する方向で準備する。** ただし、新しいデータに触れる前に、判定を厳しくする修正を入れる（C1）。
3. **tag の打ち直しは容認する。** 直前に作った誤りの tag で、その下では何も計算されておらず、経緯が記録されているため。**今後は、誤った tag を削除せず、新しい名前（`-v2` など）で打ち直す。**

すべて post hoc である。解析は各1回。結果を見た後の仕様変更や再実行はしない。凍結済みの結果、判定、規則は変更しない。

## 予想時間

| 段階 | 誰が | 内容 | 予想時間 |
|---|---|---|---|
| A | CC | Q1 の凍結と実行 | 20〜30分 |
| B | CC | Q4 の補足（符号検定、探索） | 5分 |
| C | CC | Q5 の修正の記録、code と test、GPU を使わない同等性の確認、凍結、起動コマンド | 90〜150分 |
| D | 本人 | 同等性の確認のための抽出（pilot の105人、747h/seed42、GPU 1） | 約10分。最長で約1時間 |
| D | 本人 | 新しい被験者の raw の取得（45.27 GB） | 約10〜40分 |
| D | 本人 | 新しい被験者の入力の作成（必要な場合） | CC が見積もる |
| D | 本人 | 新しい被験者の embedding 抽出（13 checkpoint、GPU 1） | **約1.8時間〜最長約12時間（1時間超。3時間を超える可能性がある）** |
| E | CC | 照合、probe、検定、まとめ、zip | 30〜40分 |

## 禁止

- CC による GPU の処理、download、job の起動
- 凍結済みのファイル、既存の tag、既存の結果と embedding の変更
- **tag の削除と移動。** 誤って打った場合は、削除せずに新しい名前で打ち直し、経緯を記録する
- この指示書にない解析、指標、probe の追加
- push

守ること：

- 起動コマンドは、変数に頼らず path をすべて書いた1行にする。
- 1つのコマンドの中で、前の段の成否に関係なく次の段が動く書き方（`;` でつなぐ、`| tee … &&` でつなぐ）を、commit や tag の操作に使わない。
- test を実行する場合は、状態に依存して失敗する旧版の test を `--deselect` で外し、どれを外したかを報告する。test が実データの出力先にファイルを作らないことを確認する。

---

# A. Q1：入力の空間統計の baseline

## A1. 未決定の8点の確定

`artifacts/b31_posthoc_spatial_baseline_spec_draft_v1.md` の 3 の番号に対応する。

1. **`μ_p` と `σ_p` を計算する voxel**：(c) を採る。voxel ごとに、16 frame にわたる時間方向の平均と SD を出し、それを patch の 216 voxel すべて（padding の 0 を含む）で平均する。set 2 の指示書の枠（padding の扱いは D2 と同じ）に合わせる。
2. **時間方向の SD の ddof**：0（D2 と同じ）。
3. **`f3` の分母**：(a) を採る。cell に入った patch の数 / その被験者の patch の総数。cell にわたる合計は 1 になる。
4. **cell の境界**：半開区間 `[a, b)` とし、最後の cell だけ閉区間とする。番号は `floor((v − 最小) / 幅)` で求め、最大値は最後の cell に入れる。
5. **格子と 12 mm の格子のずれ**：そのまま使う。範囲を広げて揃えることはしない。cell ごとに入りうる patch の数が違うが、格子は全被験者に共通なので、study の間の比較を歪めない。
6. **正規化座標で範囲が 0 の軸**：その軸の正規化後の値を 0 とする（すべて最初の cell に入る）。
7. **(ii) の `f3`**：そのまま残す。(ii) の `f3` は、正規化した箱の中での patch の分布を表すと記述する。
8. **時間方向の平均の意味**：そのまま使う。入力が frame ごとに標準化されているので、`f1` は「frame の中での相対的な値の、空間の pattern」を表すと記述する。生の信号強度とは呼ばない。

そのほか：

- 計算は float64 で行う。
- clip ごとに特徴を計算し、18 clip の算術平均を被験者の特徴とする。
- (i) の格子の範囲は、仕様の案の表の値（x −77〜67、y −115〜77、z −49〜71）で固定する。
- 特徴の保存先は、D2 と重ならない新しい directory とする。

## A2. 手順

1. 確定した仕様を `artifacts/b31_posthoc_q1_spec_v1.md` と `.yaml` に書く。仕様の案は変更せずに残す。
2. script と、synthetic data での test を作る。
   - 境界に乗る座標、空の cell、`f3` の合計が 1、範囲が 0 の軸、(i) と (ii) の違い
   - probe に primary と同じ fold と label が渡ること
3. commit し、local で tag `b31-posthoc-q1-freeze-v1` を打つ。
4. tag の後に、Q1 を1回だけ実行する（GPU なし、8 thread 以内、約10〜15分）。
5. set 2 の指示書で固定した読み方を、variant ごと、13 checkpoint のそれぞれに当てはめる。
6. 結果を `artifacts/b31_posthoc_q1_results_v1.md` と `.json` に書く。
   - variant ごとの BAcc、macro-F1、正解数、fold 別の値
   - 13 checkpoint それぞれのラベルと、random-init との比較のラベル
   - 仕様からの逸脱と再実行の有無

---

# B. Q4 の補足：被験者単位の符号検定（探索）

Q4 の置換検定は、「6つの scale は入れ替えても同じ」と仮定している。checkpoint は入れ子で学習されているので、隣の scale どうしが似やすく、この仮定は疑わしい。p 値が小さく出すぎている可能性がある。そこで、この仮定に頼らない検定を、既存の105人について補足として計算する。

- **探索であり、判定には使わない。** Q4 の結果と `SCALE-TREND FOLLOW-UP = ELIGIBLE` の判定は変更しない。
- 被験者 i について、`d_i` = 大きい側の3つの scale（5919h、11837h、22373h）の `c_is` の平均 − 小さい側の3つの scale（747h、1520h、2984h）の `c_is` の平均。`c_is` は Q4 と同じ（scale の中の seed にわたる正誤の平均）。
- `d_i ≠ 0` の被験者だけを数える。負の数、正の数、両側の正確な符号検定（二項、確率 0.5）の p 値を報告する。
- 出力：`artifacts/b31_posthoc_q4_supplement_v1.md` と `.json`

---

# C. Q5 の準備

## C1. 判定を厳しくする修正（新しいデータに触れる前に固定する）

set 2 の plan で凍結した Q5 の仕様は、そのまま残す。次を加える。

- **追加する検定**：B と同じ被験者単位の符号検定を、新しい被験者について行う。
- **読み方の変更**：次の両方を満たした場合に限り、`ordered difference across public checkpoints replicated in independent holdout subjects` とする。
  1. 元の基準：Q4 と同じ置換検定で両側 p <= 0.05、かつ向きが「scale が大きいほど低い」
  2. 追加の基準：符号検定で両側 p <= 0.05、かつ `d_i` が負の被験者の方が多い
- どちらかを満たさなければ `not replicated` とする。
- `d_i ≠ 0` の被験者が6人未満の場合、符号検定は p <= 0.05 に届かない。その場合は `not replicated (too few informative subjects)` と書く。
- **理由**：入れ子の checkpoint では置換検定の仮定が疑わしいため。基準を厳しくする変更であり、新しい被験者のデータを取得する前に固定する。
- seed の数の制約は残る。「pretraining scale による変化」とは書かない。

## C2. code

新しい被験者（96人、14 study）について、pilot と同じ規則で入力を作り、embedding を抽出し、probe を当てる code を作る。

- run と clip の選択、前処理、K = 18 の規則は、pilot と同じ関数をそのまま呼ぶ。新しい実装をしない。呼べない部分があれば、作らずに報告して止まる。
- 抽出は、13 checkpoint の抽出と同じ経路で、凍結済みの pilot の main() を呼ぶ。出力先は専用の tree とし、凍結済みの tree と重なる出力先は拒否する。
- probe：13 checkpoint のそれぞれについて、primary の105人全員で学習する。C は、105人の中で frozen outer folds を交差検証として使い、primary の inner CV と同じ基準で選ぶ。そのうえで105人全員で学習し直し、新しい被験者を予測する。probe の種類、前処理、C grid は primary と同じ。
- 検定と読み方：set 2 の plan の Q5 と、C1。
- 新しい被験者の一覧は、set 2 で作った一覧を使う。model output を見て変更しない。

## C3. 同等性の確認（新しい code の経路が、pilot と同じ出力になること）

新しい被験者に当てる前に、同じ code の経路を pilot の105人に当てて確かめる。

1. **GPU を使わない確認（CC が実行する）**：pilot の105人について、新しい code で作った run と clip の選択、および前処理済みの入力（`x` と `coord`）が、凍結済みのものと bit 単位で一致する。1時間を超える見込みなら、実行せずに起動コマンドを報告する。
2. **GPU を使う確認（本人が実行する）**：新しい code の経路で、pilot の105人の `readyneuro-747h/seed42` の embedding を専用の場所に抽出する。CC が、凍結済みの embedding と bit 単位で比べる。

判定：

- 両方とも bit 単位で一致 → `NEW-SUBJECT PIPELINE EQUIVALENCE: PASS (bitwise)`
- 1つでも一致しない → `NOT BITWISE`。新しい被験者の抽出には進まず、報告して止まる。

## C4. test と凍結

1. synthetic data での test を付ける（符号検定、読み方の分岐、新しい被験者の study が14しかない場合の balanced accuracy、105人と新しい被験者が重ならないこと）。
2. 修正と仕様を `artifacts/b31_posthoc_q5_plan_v2.md` と `.yaml` に書く。v1 は残す。
3. C3 の1（GPU を使わない確認）を実行し、結果を記録する。
4. commit し、local で tag `b31-posthoc-q5-freeze-v1` を打つ。
5. 起動コマンドを `artifacts/b31_posthoc_q5_run_plan_v1.md` に書く。
   - job ごとに、所要時間（1時間超、3時間超を明示）、log の場所、完了の確認方法、再開の方法
   - 起動の順番

## C5. A〜C の報告

監査用 zip を作り、報告して止まる。

- zip の名前：`b31_audit_posthoc_q1_q5prep_v1_<実行日YYYYMMDD>.zip`
- 保存先：`artifacts/audit/`
- **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**

報告の内容：

- Q1：variant ごとの BAcc とラベルの内訳（13個中いくつが `no material separation` か、random-init との比較）
- B：`d_i ≠ 0` の人数、負と正の数、p 値
- C：作った code、test の結果、GPU を使わない同等性の確認の結果、tag
- **本人が実行する job の起動コマンド**と、順番、所要時間
- 逸脱と再実行の有無、commit、tag、zip の2つの場所と sha256

---

# D. 本人が実行する job

CC は起動しない。順番は次のとおり。

1. 同等性の確認のための抽出（C3 の2）。終わったら CC に伝え、CC が比較する。
2. **`PASS (bitwise)` の場合に限り**、新しい被験者の raw の取得と照合。
3. 新しい被験者の入力の作成（1時間を超える場合）。
4. 新しい被験者の embedding 抽出（13 checkpoint、GPU 1）。

---

# E. job の完了後に CC が行うこと

本人が「job が終わった」と伝えた後に行う。

1. 照合：新しい被験者の出力がそろっていること、file 数、sha256、manifest、NaN がないこと、log に error がないこと。照合 script の画面の表示では判定せず、保存された report の全文で判定する。既存の report は、上書きする前に時刻つきの名前で複製する。問題があれば、解析に進まずに報告して止まる。
2. probe、検定、読み方の当てはめを、各1回実行する。
3. 結果を `artifacts/b31_posthoc_q5_results_v1.md` と `.json` に書く。
   - 新しい被験者の人数と study ごとの内訳
   - 13 checkpoint の balanced accuracy と正解数、scale ごとの seed 平均
   - 置換検定：`L`、向き、両側 p 値
   - 符号検定：`d_i ≠ 0` の人数、負と正の数、両側 p 値
   - C1 の読み方による判定
   - 限界（study の間の人数の偏り、検出力、seed の数、study ごとの exposure が scale とともに増えること）
   - 逸脱と再実行の有無
4. commit し、local で tag `b31-posthoc-q5-results-v1` を打つ。
5. 監査用 zip を作る（名前：`b31_audit_posthoc_q5_results_v1_<実行日YYYYMMDD>.zip`。`artifacts/audit/` と `~/Desktop/` の2か所。sha256 の一致を確認する）。
6. 報告して止まる。
