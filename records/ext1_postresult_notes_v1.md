# ext1 の結果の後の記録 v1

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext2_feasibility_v1.md` の T8）
- **判定は変えない。** H1 NOT CONFIRMED、H2 CONFIRMED、ASYMMETRY NOT CONFIRMED、H3 は p ≤ 0.05 なし（tag `ext1-results-v1`、commit `5db69df`）のまま。この file は記録を足すだけです。新しい解析はしていません（下の 2 の計算は、study の Manufacturer の割り当てと乱数の seed だけを使い、特徴量も embedding も使っていません）。

## 1. H1 の基準 (a) の閾値の由来

- 閾値 0.095238（= 10/105）は、b31 の値（`scripts/b31_baseline_lib.py` 14 行 `MATERIAL = 10 / 105`。105 人の b31 の cohort の 10 人分）を、F の提案でそのまま ext1 に持ち込んだものです。事前登録 `artifacts/ext1_prereg_plan_v1.md` 45 行:「(a) 13 checkpoint のうち7以上で、pretrained − random-init の 5-seed 平均 >= 0.095238、かつ 5 seed 中 4 以上で pretrained の方が高い。」凍結コード `scripts/ext1_analysis_v4.py` 95 行 `MATERIAL, … = 0.095238, …`、154–170 行 `h1_rule`（`a = (b - rmean >= MATERIAL - TOL) and …`）。
- ext1 では、random-init の 5 seed の平均が `artifacts/ext1_results/ext1_results_v1.json` の `H1.random_init_mean` = **0.9093916329176082** でした。balanced accuracy の上限は 1 なので、pretrained − random-init の平均の差の上限は 1 − 0.90939 = **0.09061** で、閾値 0.095238 に届く余地がありませんでした（同じ json の `H1.counts` = `{"a": 0, "b": 13, "c": 13}`）。
- これは F の設計の誤りです。閾値を、random-init の値で決まる到達可能な上限と照らし合わせていませんでした。**判定（H1 NOT CONFIRMED）は変えません。**
- 同じ事実（差の上限 0.0906）は、結果のまとめ `artifacts/ext1_results_summary_v1.md` の 166 行にも書かれています。この file は、閾値の由来と、設計の誤りであることを足します。

## 2. H3 の検出力

- 検定の定義（凍結コード）:
  - `scripts/ext1_analysis_v4.py` 853–859 行: Manufacturer が 2 study 以上で同じものだけを対象にし（`targets`）、`s3.u4_study_perms(len(targets), N_PERM, SEED_H3)`（N_PERM 1000、SEED_H3 41004）で study の label を並べ替える。
  - `scripts/b31_posthoc_set3_v1.py` 246–268 行 `u4_run`: 並べ替えた label で同じ leave-one-study-out の予測をやり直し、balanced accuracy の null 分布を作る。
  - 同 223–225 行 `perm_p`: **片側**。p = (1 + #{null ≥ 観測 − 1e-12}) / (1 + 1000)。
- ext1 の対象: Siemens 6 study、Philips 2 study（`targets`。ds008985 の UIH は 1 study だけなので対象外）。label の並べ方は 8!/(6!·2!) = **28 通り**。
- 到達できる最小の p:
  - 厳密な並べ替え検定なら、観測の並べ方が 28 通りの中で単独で最大のとき **1/28 ≈ 0.0357**。2 番目に小さい値は 2/28 ≈ 0.0714 で、0.05 を超えます。
  - 実際に使った 1000 回の並べ替え（seed 41004）では、観測と同じ並べ方が 32 回出ます（観測と同じ並べ方の null は、観測と同じ値になり、必ず数えられる）。したがって、到達できる最小の p は (1 + 32)/1001 = **0.0330** です。
  - どちらでも、p ≤ 0.05 になるのは、観測の並べ方の balanced accuracy が、ほかの 27 通りのすべてより真に大きいときだけです。
- 読み: H3 は、この study の数では「情報なし」と読みます。p ≤ 0.05 がなかったこと（21 の特徴の p は 0.340〜0.942）は、Manufacturer の情報がないことを示しません。**判定は変えません。**
- 計算: `scripts/ext2_ext1_h3_min_p_v1.py`（出力 `artifacts/ext2_feasibility/ext1_h3_min_p_v1.json`）。使ったのは `ext1_results_v1.json` の `H3.targets`（study ごとの Manufacturer）と seed だけです。

## 3. FreeTSA

- FreeTSA への再試行はしません。ext1 の各段の RFC 3161 の時刻の証明は、DigiCert の時刻認証（どれも `Verification: OK`）で足ります。FreeTSA が拒否した記録（`Error during serial number generation.`）は、各 `*_timestamp/` の directory に残してあります。
