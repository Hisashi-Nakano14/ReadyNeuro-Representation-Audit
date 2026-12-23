# post hoc set 3 plan v1（U1〜U5）

- 作成日: 2026-12-01
- 指示書: `artifacts/CC_instruction_b31_posthoc_set3_final_v1.md`（全文を保存。sha256 `e70aac4f…7c6f`）
- script: `scripts/b31_posthoc_set3_v1.py`、test: `research_tests/test_b31_posthoc_set3.py`
- 凍結 tag: `b31-posthoc-set3-freeze-v1`。U1〜U5a は、この tag の後に各 1 回だけ実行する。U5b は、さらに tag `b31-posthoc-q5-results-v1` の後に 1 回だけ実行する。

## 0. 位置づけ

- **すべて post hoc の記述です。** 事前登録した主要な結果（13 checkpoint の decodability と baseline）を置き換えません。
- **この指示書の仕様と読み方は、本人が Q1 と Q5 の結果を見る前に書かれました。**（記録として: この plan を CC が書いた時点では、Q1 は実行済みで、Q5 の新しい被験者の probe は未実行です。plan の具体化は、指示書の仕様を実データの結果を見ずに書き下したものだけです。）
- **本人の判断（2026-12-01）: set 3 と Q1、Q5 をもって、この研究の解析の追加を終えます。** これ以降、結果を見て解析を足しません。
- 解析は各 1 回です。結果を見た後に仕様を変えたり、再実行したりしません。
- 「scale の効果」「scale によって変化した」とは書きません。「公開 checkpoint の間で」と書きます。causal reliance、scanner の効果、site の効果とは解釈しません。
- sex を使う解析について: 以前の禁止は causal-reliance の設計を守るためでした。causal arm は `NO-GO_THIS_DESIGN / CLOSED` なので、その理由はなくなりました。U5 は study の読みやすさと対比するための記述で、causal-reliance ではありません。

## 1. 共通の定義

- 被験者: b31 の 105 人（`artifacts/b31_primary_v1_final_runs.csv` の primary、(study, subject) 順）。label は 21 study。outer fold は `artifacts/b31_probe_outer_folds_v1.csv`（1 study につき各 fold に 1 人）。
- 特徴の組（21 個）:
  - pretrained 13 個: `/data1/test/readyneuro/embeddings/b31_primary_v1/<ckpt>/subject_level/mean1024_K18.npy`
  - random-init 5 seed（101、202、303、404、505）: `/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed<s>/readyneuro-747h/seed42/subject_level/mean1024_K18.npy`
  - D2: `/data1/test/readyneuro/baselines/b31_primary_v1/simple_stats/subject_features.npy`（18 特徴）
  - Q1: `/data1/test/readyneuro/baselines/b31_posthoc_q1_v1/features_{absolute,normalized}.npy`（各 648 特徴。Q1 の結果があるので含める）
  - どれも、被験者の順序が凍結済みの cohort の順序と一致することを確かめてから使う。
- 標準化: 学習側の被験者だけで、特徴ごとに平均 0・SD 1（ddof 0）にする。
- 最近傍の重心による分類: クラスごとに、学習側の被験者の標準化後の特徴の平均を重心にする。test の被験者は、cosine 類似度が最大の重心のクラスに分類する。調整する parameter はない。
- scale ごとの値: 公開されている seed の算術平均。random-init の値: 5 seed の算術平均。
- balanced accuracy: y_true に現れるクラスにわたる recall の平均（sklearn の `balanced_accuracy_score` と同じ）。

### 計算の前に具体化した点

1. **分散が 0 の特徴**: fit に使う被験者の中で値がすべて同じ（ptp = 0）特徴とする。標準化では、その特徴を学習側と test 側の両方で 0 にする。U1 では除く（除いた数を記録する）。
2. **cosine の同点**: クラス名の辞書順で最初のクラスにする（`argmax`）。
3. **置換の表**: 各 U の置換（U1 1,000 回 seed 31001、U4 seed 31004、U5a seed 31005、U5b seed 31006）は、seed から 1 つの表を作り、すべての特徴の組に同じ表を使う。p 値は (1 + 観測値以上の数) / (1 + 1,000)。
4. **U1**: 105 人全員で標準化する（学習と test の区別がない記述）。`SS_total` は標準化後の各被験者の、全体の平均（0）からの距離の 2 乗の合計。置換は、105 人の study の label を無作為に並べ替える（study ごとの人数は保たれる）。
5. **U2**: test の fold を k とするとき、学習に使う fold は `(k+1) mod 5, …, (k+m) mod 5`。標準化は、その学習側の被験者（21 × m 人）だけで fit する。m = 1 では、重心はその 1 人の特徴そのものになる。「1-shot で materially above」の判定は、凍結済みの `b31_baseline_lib.judge_random_init`（pretrained − random-init の 5 seed の平均 >= 10/105、かつ 5 seed 中 4 以上で pretrained − seed > 0）を、m = 1 の balanced accuracy に当てはめる。
6. **U3**: 105 × 1024 の特徴を列ごとに中心化する（標準化しない）。debiased linear CKA は、K = XXᵀ、L = YYᵀ に対する Song ら（2012）の不偏 HSIC 推定量を使い、`HSIC_u(K,L) / sqrt(HSIC_u(K,K)·HSIC_u(L,L))`。通常の linear CKA は `tr(KL) / sqrt(tr(KK)·tr(LL))`（中心化した K、L）。平均は対角を除いた組でとる。「同じ scale で seed が違う組」と「scale の順位の差 d の組」は pretrained どうしの組だけで定義する（6 つの scale の順位）。
7. **U4 の Manufacturer**: D1（`artifacts/b31_baseline_d1_v2.json` の `signatures` の 2 番目の値）の文字列を、そのまま使う。表記の統一はしない。このため `GE MEDICAL SYSTEMS`（ds000201）と `GE`（ds006303）は別の値で、どちらも 1 study しかないので対象から外れる。missing の 3 study も外れる。対象は Siemens 11 study と Philips 5 study の 16 study、2 クラス（実データの計算の前に、D1 の値から数えた）。
8. **U4 の交差検証**: 対象の study の 1 つを test にし、残りの対象の 15 study の被験者で標準化の fit と重心の計算をする（重心は被験者の平均）。置換は、対象の 16 study の Manufacturer の label を study 単位で並べ替える（クラスごとの study の数は保たれる）。
9. **U5 の sex**: `artifacts/b31_downstream_target_feasibility_v1.csv` の `sex_normalised` が `F` か `M` の人を「binary sex が明確」とする（target acceptance の主解析と同じ値。この列は `b31_causal_sex_cohort_feasibility_v1.csv` の `sex` と 208 人すべてで一致する）。ID の先頭の 0 で照合した 5 人も含める（target acceptance の主解析と同じ）。105 人では F 49、M 42、不明 14（19 study）。
10. **U5 の交差検証**: sex が明確な被験者がいる study を 1 つずつ test にする。標準化は、残りの study の sex が明確な被験者で fit する。重心は、study ごとにその性の被験者の平均を出し、その性の被験者がいる study にわたって単純平均したもの。test の study の sex が不明な被験者は予測しない。置換は、sex が明確な被験者の sex を、study の中だけで並べ替える（study ごとの男女の人数は保たれる。test の study も含めて並べ替え、交差検証全体をやり直す）。study ごとの balanced accuracy の平均は、男女がそれぞれ 2 人以上いる study について、観測値だけで計算する。
11. **U5b の新しい被験者の特徴**: Q5 の probe（`scripts/b31_posthoc_q5_v2.py`）と同じ方法で作る。K18 の 18 clip（clip_index 順）の `mean1024` を `b31_probe_lib.aggregate_subject` で平均する。新しい被験者の抽出の照合の report が all OK であることと、105 人と重ならないことを確かめる。sex は 9 と同じ file から取る。
12. 読み方の閾値は `p <= 0.05`、U5 の balanced accuracy は `>= 0.60`（浮動小数の許容 1e-12）。

## 2. U1. study が特徴のばらつきに占める割合

- `R2_study = SS_between / SS_total`、`R2_adj = 1 − (1 − R2_study)(N − 1)/(N − S)`（N = 105、S = 21）。
- 構造がない場合の期待値 `(S − 1)/(N − 1) = 20/104`。
- 参照: study の label の並べ替え 1,000 回（seed 31001）の平均と 95% 点。
- 報告: 13 checkpoint の値、scale ごとの値、random-init の平均、D2 と Q1 の値。ラベルは付けない。

## 3. U2. 少数例での study の識別

- m = 1、2、3、4。最近傍の重心で test の fold の study を予測する。OOF の balanced accuracy と正解数。
- 特徴の組: 21 個すべて。
- 読み方: m = 1 について、D4 の random-init の規則を 13 checkpoint のそれぞれに当てはめ、`materially above random-init at 1-shot` の数を 13 個中いくつかで報告する。それ以外は数値の記述だけ。

## 4. U3. checkpoint の間の表現の類似度

- pretrained 13 個と random-init 5 seed の 18 × 18 の debiased linear CKA（主）と linear CKA（副）。
- 平均: 同じ scale で seed が違う組、scale の順位の差 1〜5 の組、pretrained と random-init の組、random-init どうしの組。ラベルは付けない。

## 5. U4. 未知の study での Manufacturer の識別

- 1 の 7、8 のとおり。指標: すべての test の予測をあわせた balanced accuracy、accuracy、Manufacturer ごとの recall、対象の study の数とクラスの数。参照: 1,000 回、seed 31004。
- 読み方: p <= 0.05 → `manufacturer decodable in unseen studies`、それ以外 → `not shown at this sample size`。pretrained は 13 個中、random-init は 5 個中いくつかで報告する。**多重比較の補正はしない（記述が目的）。**
- 限界: Manufacturer は study 単位の値で、D1 と同じく各 study の最初の 1 人の値。被験者の間で撮像条件が違う study が 5 つある。対象の study の数が少ない。

## 6. U5. 未知の study での sex の識別

- U5a: 105 人のうち sex が明確な人。特徴の組 21 個。参照 1,000 回、seed 31005。
- U5b: 105 人と Q5 の新しい被験者をあわせたもののうち sex が明確な人。特徴の組は pretrained の 13 個だけ。参照 1,000 回、seed 31006。Q5 の抽出が行われなかった場合は行わない。
- 指標: あわせた balanced accuracy、男女がそれぞれ 2 人以上いる study の balanced accuracy の単純平均、p 値。
- 読み方: p <= 0.05 かつ、あわせた balanced accuracy >= 0.60 → `sex decodable across studies`、それ以外 → `sex not decodable across studies at this sample size`。study の decodability との対比は、数値を並べて記述するだけにする。
- 限界: 人数が少なく、study の間で男女比が偏っている。識別できなかった場合でも、表現に sex の情報がないとは言えない。105 人の cohort は causal-reliance の target としては不適格と判定されている（target acceptance）。この解析はその判定を変えない。

## 7. 出力

- `artifacts/b31_posthoc_set3/u1_v1.json`、`u2_v1.json`、`u3_v1.json`、`u4_v1.json`、`u5a_v1.json`（各 1 回だけ書く）
- `artifacts/b31_posthoc_set3_results_v1.json`（上の 5 つをまとめたもの）と `.md`
- `artifacts/b31_posthoc_set3_u5b_results_v1.json` と `.md`（U5b）
- 実行のコマンド（CPU、8 thread 以下、GPU なし）:
  `env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= /data1/test/venvs/b31-probe/bin/python scripts/b31_posthoc_set3_v1.py {u1|u2|u3|u4|u5a|summary|u5b}`
