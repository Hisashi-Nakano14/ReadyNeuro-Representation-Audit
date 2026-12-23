# ds007857 解析 1 の剛体の水準で、GEO と DENSE_12 の値が一致した件の確認 v1

- 作成：2026-12-21（CC）。指示書 `CC_instruction_ext2_paper_bundle_v1.md` の第 1 部。
- 読むだけの確認である。結果の file も code も変えていない。解析も、既存の script も、実行も import もしていない。
- 使ったもの：
  - 結果の file `ext2_ds007857_results_v1.json`（sha256 `412c862d…a77fd`）
  - code `scripts/ext2_analysis_v1.py` と `scripts/b31_baseline_lib.py`。どちらも tag `ext2-analysis-code-freeze-v1` から変わっていないことを `git diff` で確認した。
  - 特徴量の file の npy の header と sha256（値は読んでいない）
- label の file と被験者ごとの予測の file は開いていない。

## 判定

**配列は別で、値が一致している**

- e と f で、GEO と DENSE_12 が別の file の別の配列を読むことを確かめた。
- 一致しているのは、BA_R の点推定と区間の上端である。区間の下端は、file の桁では違う（a）。
- c は、族ごとの bootstrap の値が記録されていないので数えられない。

## a. 解析 1、剛体（R）の水準の GEO と DENSE_12（file の桁のまま）

| 量 | GEO | DENSE_12 | 完全に同じか |
|---|---|---|---|
| BA_R | 0.8156111858543148 | 0.8156111858543148 | 同じ |
| BA_R の区間の下端 | 0.7692437055544878 | 0.7692322938689218 | **違う**（差は小数第 5 位から） |
| BA_R の区間の上端 | 0.8595281568325965 | 0.8595281568325965 | 同じ |

参考：A の水準では、BA_A は GEO 0.5715933115510282、DENSE_12 0.7022150682298673 で違う。

## b. 感度・特異度、正解数などの集計

結果の file の `analysis1.<族>` にある key は次の 10 個だけである：BA_R、BA_A、dBA、rho、BA_R_ci、BA_A_ci、dBA_ci、rho_ci、n_denominator_le_0、rho_ci_finite。

感度、特異度、正解数の集計はない。比べられるものはない。

## c. bootstrap の標本の、族ごとの値

- 結果の file にあるのは、bootstrap の標本（添字）の sha256（`run.bootstrap_sha256`）だけである。
- 族ごとの 5,000 回の BA は、file に保存されていない（code の 1134〜1136 行で計算し、1136 行で区間にした後は残していない）。
- そのため、同じ値の回数は数えられない。記録なし。

## d. 解析 1、剛体のほかの DENSE の族

ds007857 の解析 1 の族は、GEO、D2、EMB、DENSE_12 の 4 つだけである（code の 1116 行、計画 5）。DENSE-INT、DENSE-OCC、n = 6、n = 24 は記録されていない。

記録されている BA_R は次のとおり。

| 族 | BA_R | BA_R の区間 |
|---|---|---|
| GEO | 0.8156111858543148 | [0.7692437055544878, 0.8595281568325965] |
| D2 | 0.8007639823178936 | [0.7522505045166251, 0.8475879300403613] |
| EMB | 0.8352522213515869 | [0.7967314068067239, 0.8722119450317125] |
| DENSE_12 | 0.8156111858543148 | [0.7692322938689218, 0.8595281568325965] |

GEO と点推定が同じなのは DENSE_12 だけである。

## e. 族ごとに特徴量を選ぶ code の経路（`scripts/ext2_analysis_v1.py`）

| 行 | 内容 |
|---|---|
| 1089 | `gcol = geo_columns()`。80〜82 行で `b31_baseline_lib.D2_FEATURES` の中の `GEO_NAMES` の位置を引く。7 列で、D2 の 18 列のうち `n_patches` と `coord_mean_x/y/z`、`coord_sd_x/y/z`（`b31_baseline_lib.py` 16〜18 行の並びで 11〜17 番目） |
| 1095〜1096 | `d2tr, d2ds = load_feature(cfg["train_feat_R"], "D2", …), load_feature(cfg["ds_feat_R"], "D2", …)`、`X[("GEO", "R")] = (d2tr[:, gcol], d2ds[:, gcol])` |
| 1106〜1111 | `dense_run` が真のとき、`X[("DENSE_12", "R")] = (load_feature(cfg["train_dense_R"], "dense_n12", …), load_feature(cfg["ds_dense_R"], "dense_n12", …))` |
| 522〜526 | `load_feature` は `<dir>/<name>.npy` を開き、`subject_order.csv` の並びから被験者の行を取る。既定値や代わりの file に落ちる経路はない（file がなければ例外で止まる） |
| 1116、1123、1128 | 族の名前 `f` に対し、`names = [f]`、`xtr, xte = X[(n, lv)]`。GEO は key `("GEO", lv)`、DENSE_12 は key `("DENSE_12", lv)` を読む。key は別で、一方が他方に置き換わる代入はない |
| 1114、1134〜1136 | bootstrap の添字 `idx` は 1 回だけ作られ、すべての族と水準で同じものを使う。識別（`ds_analysis1`、995〜1005 行）は学習側を固定した最近傍で、乱数を使わない |

`analysis_config.json` の path：

| key | path |
|---|---|
| train_feat_R | `/data1/test/readyneuro/baselines/ext1_v1` |
| ds_feat_R | `/data1/test/readyneuro/ext2/ds007857/chain_v1/features/R_D2` |
| train_dense_R | `/data1/test/readyneuro/ext2/chain_v1/features/R` |
| ds_dense_R | `/data1/test/readyneuro/ext2/ds007857/chain_v1/features/R` |

DENSE の欠けは、学習側も評価側も 0 だった（どちらの `dense_missing.json` も `missing: []`）。そのため、DENSE_12 は GEO と同じ被験者（学習 648、評価 293）で計算されている。

読んだ結論：
- DENSE_12 の剛体が、GEO や別の配列に置き換わる経路はない。
- 添字が共通で、識別が決定的である。そのため、2 つの族で予測がすべての被験者で同じなら、5,000 回の BA もすべて同じになり、区間も同じになる。
- 区間の下端が違う（a）ことは、少なくとも 1 人で予測が違うことを示す。点推定の一致は、全員での F と M の正解の数の組が同じ値の BA を与えたことによる。

## f. 解析 1 が読む剛体の特徴量の file

shape と dtype は npy の header から読んだ。sha256 は file 全体の値である。

| 側 | 族 | file | shape | dtype | sha256 |
|---|---|---|---|---|---|
| 学習（ext1） | GEO（D2 の 7 列） | `/data1/test/readyneuro/baselines/ext1_v1/D2.npy` | (648, 18) → 使うのは (648, 7) | float64 | `027888a71de3d06307c862b5309d0552c9a806c9dd2f9b84080dd0baea97d8a3` |
| 学習（ext1） | DENSE_12 | `/data1/test/readyneuro/ext2/chain_v1/features/R/dense_n12.npy` | (648, 5184) | float32 | `81e27d14cc309a9f8fb507e8b06f4ee876a35d5605b344a24a146321d9fed3ff` |
| 評価（ds007857） | GEO（D2 の 7 列） | `/data1/test/readyneuro/ext2/ds007857/chain_v1/features/R_D2/D2.npy` | (294, 18) → 使うのは 293 行 × 7 列 | float64 | `a5fb20be2f85f25a77e365210835fa250f214e6602898e6c5b9c082ccde0d206` |
| 評価（ds007857） | DENSE_12 | `/data1/test/readyneuro/ext2/ds007857/chain_v1/features/R/dense_n12.npy` | (294, 5184) → 使うのは 293 行 | float32 | `0f0a212dd99f4fbf1b2affa5fa443c7fc197a2fd5fa09cd1c5bd73735cb752e3` |

- 同じ dir の `features/R_D2/GEO.npy`（(294, 7)、sha256 `cf9b2d29…102723d`）は、解析 1 では読まれない。解析は D2.npy の列を使う。
- 学習側の 2 つの dir の `subject_order.csv` は同じ（648 行）。評価側の 2 つの dir の `subject_order.csv` も同じ（294 行）。
- 評価側で 294 行から 293 行を取る選び方は label に依存する（1079 行）。そのため、使った部分の配列の sha256 は作っていない。
