# EXT2 ds007857 の結果の記録 v1

- 作成：2026-12-21（CC）。指示書 `CC_instruction_ext2_results_recording_v1.md` の第2部。
- 手順：`artifacts/ext2_results_recording_plan_v1.md`（tag `ext2-results-recording-plan-v1`、DigiCert 2026-12-09 05:27:25 GMT）。
- 結果の file：`/data1/test/readyneuro/ext2/ds007857/chain_v1/analysis/ext2_ds007857_results_v1.json`。中身を変えずに `artifacts/ext2_ds007857_results/` に写した（sha256 は `artifacts/ext2_ds007857_results/ext2_ds007857_results_files_sha256.txt`）。
- 手順のとおり、ds007857 の結果は再現とは呼ばない。判定を付けない。主解析の結論を変えない。
- この報告の数値は、結果の file と chain の記録の値である。計算はやり直していない。表の数値は小数第 4 位までに丸めた。
- 表は、記録の値を並べるだけの script（`ext2_ds007857_results_report_tables_v1.py`、zip に同梱）で作った。
- 固定した `analyze_ds007857` は、被験者ごとの予測を file に書かない（結果の file は 1 つだけ）。CC は label の file（participants.tsv）を開いていない。

## 0. 確かめたこと（手順の「確かめること（ds007857）」）

| # | 項目 | 結果 | 根拠 |
|---|---|---|---|
| 1 | chain の各段が rc 0、OOM と oomd による停止 0 | 0 | 7 段すべて rc 0（内側も 0）。scope の memory.events は oom、oom_kill、oom_group_kill がすべて 0。2026-12-09 13:00〜12-13 22:00 の journal（685 行）に systemd-oomd と kernel の OOM の行は 0。build の scope だけ、memory.events の `max`（上限に達して回収した回数）が 2,289、memory の最大が上限の 180 GiB に等しい（6 章） |
| 2 | 299 人からの流れ、水準ごとの E1〜E5、両方で適格な人数と男女の数 | 2 章 | `build_check.json`、`select/{R,A}/select_eligibility.json`、`select/eligibility.json`、結果の file の `counts` |
| 3 | 「評価できない」「技術的に処理できなかった」に当たるか | どちらにも当たらない | `DS007857_COMPLETE.json`：result `evaluated`、not_evaluable_record null。`ds007857_stopped.json` と `DS007857_STOPPED.json` はない。解析に入った女性 172、男性 121（計画 5 の 30 人以上） |
| 4 | 解析が 1 回だけ動いた | 1 回 | chain の起動は 1 回（run `68fec0aa…`）。analyze の scope は 1 つ（`ext2-ds007857-analyze-20261213T213943783`）。`analysis/` は 1 つで、結果の file は 1 つ。解析の run の記録：code_sha256 `f395eb19…e256290`（固定した code と同じ）、seed 20261208、bootstrap の標本の sha256 `a6f022c8a081a475ab8ad81f93a44eedccbbea075af7008b9834c3670b8eaf45` |
| 5 | 主解析の結果の記録（tag `ext2-results-v1`）が先に済んでいる | 済んでいる | tag `ext2-results-v1` → commit `c46b7bf`（2026-12-21 07:52、DigiCert 2026-12-20 22:52:26 GMT）。ds の chain の analyze は、主解析の `CHAIN_COMPLETE.json`（2026-12-12 15:52）の後に動いた（wait_main の終わり 2026-12-12 15:53:05） |

あわせて、固定した解析と特徴量の code（23 file）が tag `ext2-analysis-code-freeze-v1` と同じこと、ds の chain の code（3 file）が tag `ext2-ds007857-chain-v1` と同じことを確かめた。

すべて確かめられたので、結果の記録に進んだ。

## 1. chain の状態

- 状態：`complete`、結果 `evaluated`。run id `68fec0aa0ad9401ba686c362294b7216`。起動は 1 回（2026-12-09T13:08:04+09:00）。
- 開始：2026-12-09T13:08:04+09:00。終了：2026-12-13T21:40:20+09:00。

| 段 | 開始 | 終了 | 時間 | rc | memory の最大 | 上限 | oom_kill |
|---|---|---|---|---:|---:|---:|---:|
| wait_main | 2026-12-09T13:08:04+09:00 | 2026-12-12T15:53:05+09:00 | （待機） | — | — | — | — |
| build | 2026-12-12T15:53:05+09:00 | 2026-12-13T08:06:21+09:00 | 16 時間 13 分 16 秒 | 0 | 180.00 GiB | 180 GiB | 0 |
| build_check | 2026-12-13T08:06:21+09:00 | 2026-12-13T08:06:22+09:00 | 0 時間 0 分 0 秒 | 0 | 0.03 GiB | 8 GiB | 0 |
| select | 2026-12-13T08:06:22+09:00 | 2026-12-13T08:32:13+09:00 | 0 時間 25 分 51 秒 | 0 | 2.17 GiB | 24 GiB | 0 |
| extract | 2026-12-13T08:32:13+09:00 | 2026-12-13T20:54:13+09:00 | 12 時間 22 分 0 秒 | 0 | 21.80 GiB | 100 GiB | 0 |
| verify | 2026-12-13T20:54:13+09:00 | 2026-12-13T20:55:02+09:00 | 0 時間 0 分 49 秒 | 0 | 0.06 GiB | 24 GiB | 0 |
| features | 2026-12-13T20:55:02+09:00 | 2026-12-13T21:39:43+09:00 | 0 時間 44 分 41 秒 | 0 | 3.53 GiB | 32 GiB | 0 |
| analyze | 2026-12-13T21:39:43+09:00 | 2026-12-13T21:40:20+09:00 | 0 時間 0 分 37 秒 | 0 | 6.38 GiB | 96 GiB | 0 |

## 2. 被験者の流れ

- 取得して build の対象にした被験者：299 人。

| 水準 | build 済み | E1 | E2 | E3 | E4 | E5 | 不適格（和） | 適格 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| R | 296 | 3 | 0 | 0 | 0 | 2 | 5 | 294 |
| A | 296 | 3 | 0 | 0 | 0 | 2 | 5 | 294 |

- E1（R、A とも同じ 3 人）：ds007857__mindb232, ds007857__mindo107, ds007857__mindo418。
  - builder の記録：R と A の両方、2 回の試行の両方で、すべての run が coverage の関門（< 60%）で落ち（coverage 6.1〜7.4%）、`no usable runs (all dropped/coverage-rejected) -- shipping nothing` となった（各被験者の build の log）。
- E5（R、A とも同じ 2 人）：ds007857__mindo169（qc_subject: no stored plain-rest run）, ds007857__mindo227（qc_subject: no stored plain-rest run）。
- 両方の水準で適格：294 人（不適格 R 5 人、A 5 人、同じ 5 人）。R と A の時間方向の選択の違い：0 人。
- 解析に入った人数（結果の file の `counts`）：293 人、女性 172、男性 121。
  - 適格の 294 人との差 1 人は、固定した `analyze_ds007857` が、性別が F / M でない被験者を除く処理による（`ext2_analysis_v1.py` の 1079 行）。CC は label の file を開いていない。

## 3. 解析 1（外部での評価）

学習側は ext1 の対の cohort（648 人）。区間は ds007857 の被験者を性別の層の中で復元抽出する bootstrap（5,000 回、seed 20261208）。

| 族 | BA_R [95%] | BA_A [95%] | ΔBA [95%] | ρ [95%] | 分母 ≤ 0 の反復 |
|---|---|---|---|---|---:|
| GEO | 0.8156 [0.7692, 0.8595] | 0.5716 [0.5338, 0.6085] | -0.2440 [-0.3003, -0.1846] | 0.2268 [0.1063, 0.3571] | 0 |
| D2 | 0.8008 [0.7523, 0.8476] | 0.5145 [0.5029, 0.5291] | -0.2862 [-0.3338, -0.2365] | 0.0483 [0.0099, 0.0956] | 0 |
| EMB | 0.8353 [0.7967, 0.8722] | 0.6402 [0.6110, 0.6697] | -0.1951 [-0.2358, -0.1536] | 0.4181 [0.3331, 0.5087] | 0 |
| DENSE_12 | 0.8156 [0.7692, 0.8595] | 0.7022 [0.6484, 0.7549] | -0.1134 [-0.1818, -0.0468] | 0.6407 [0.4571, 0.8395] | 0 |

## 4. 解析 2（study の中での評価）

性別で層別した 5 分割の交差検証を 20 回（seed 20261208 + r）。4 つの量は 20 回の平均から作られている。

| 族 | R の平均 | R の SD | A の平均 | A の SD | BA_R | BA_A | ΔBA | ρ |
|---|---|---|---|---|---|---|---|---|
| GEO | 0.8194 | 0.0035 | 0.6245 | 0.0129 | 0.8194 | 0.6245 | -0.1950 | 0.3897 |
| D2 | 0.8164 | 0.0077 | 0.7734 | 0.0059 | 0.8164 | 0.7734 | -0.0430 | 0.8641 |
| EMB | 0.8336 | 0.0041 | 0.7855 | 0.0049 | 0.8336 | 0.7855 | -0.0481 | 0.8558 |
| DENSE_12 | 0.7922 | 0.0050 | 0.6350 | 0.0051 | 0.7922 | 0.6350 | -0.1572 | 0.4619 |

| 族（A の水準の SCALE） | 20 回の平均 | SD |
|---|---|---|
| SCALE1 | 0.8223 | 0.0035 |
| SCALE3 | 0.8323 | 0.0032 |

20 回それぞれの BA は、結果の file の `analysis2.<族>.<水準>.per_rep` にある。

## 5. 追補 1 の AUC

- SCALE1 の AUC（全員）：0.8926（file の値 0.8925619834710744）。結果の file に区間はない。
- 追補 1-1 の注記（結果の file の文のまま）：

```
SCALE1 は 1 次元である。3.1 の識別(学習側での標準化と、cosine の最近傍)は、
1 次元では、学習側の平均を閾値にした分類になる。2 つの重心が同じ符号になると、
全員が同じ性別と予測され、BA は 0.5 になる。この場合の 0.5 は、大きさと性別の
関係が弱いことを意味しない。
```

## 6. 実行上の記録

- 分母が 0 以下になった bootstrap の反復：解析 1 の 4 つの族すべてで 0。
- DENSE：実行した（`dense_run` true）。除いた人数 0（A、R とも dense_missing 0）。
- Q1 の範囲の外に出た patch：A は計 1,504 個、280 人（`features/A/features_qc.json`）。R（ext1 の固定の compute_features で作った R の D2 / Q1 / GEO）は計 28 個（`features/R_D2/R_D2_DONE.json`）。
- build：
  - 各水準 299 人のうち 296 人が済み、E1 3 人（2 章）。
  - E1 でない被験者のうち、各水準 3 人で一部の run が coverage の関門で落ちた（落ちた run の行は各水準で計 5）。残りの run で build は済んだ。
  - build の scope（上限 180 GiB、swap なし）：memory の最大 193,273,528,320 bytes（= 上限）、memory.events の `max` 2,289、`oom` 0、`oom_kill` 0。build の段は rc 0 で終わった。
- code が出した警告：
  - 解析（`analyze.log`）、特徴量、select、verify、build_check、chain の log には、警告とエラーはない。
  - 抽出の log に、torch の `UserWarning: Mismatch dtype between input and weight (input c10::Half, weight float)` が 48 行ある。同じ警告は主解析、b31、pilot v2 の抽出の log にもある。
- 時間：解析 36.7 秒（結果の file）。verify は 48 / 48 の model の出力が ok。

## 7. tag、timestamp、zip

- tag：`ext2-ds007857-results-v1`（この報告を含む commit）。
- DigiCert の RFC 3161 timestamp と zip（`ext2_audit_ds007857_results_v1_20261221.zip`）の sha256 は、この commit の後に作る。記録は `artifacts/ext2_ds007857_results_external_record_v1.md` と、Desktop の索引に書く。

## 8. 手順からの逸脱

なし。
