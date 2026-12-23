# Scale・seed 拡張の計算量の見積もり（v1、実行しない）

- 作成日: 2026-11-27
- 見積もりの根拠は、pilot の実測値です（`b31_embedding_extraction_checks_v1.json` と `extraction_run.json`、`b31_probe_run_log_v1.json`、`b31_probe_permutation_results_v1.json`）。
- 拡張するかどうかは、v2 の S のとおり、pilot の後に別途凍結して決めます。

## checkpoint の数

ReadyNeuro の scaling 系列は **6 scale、計 13 checkpoint** です（747h、1520h、2984h、5919h、11837h はそれぞれ seed 2 個、22373h は 3 個）。HCP-YA の ablation 6 個は含めていません。取得済みは 2 個で、未取得の 11 個は約 13.3 GB（1.21 GB × 11）です。

## 1 checkpoint あたりの embedding 抽出（pilot の実測）

| cohort | 1 checkpoint の抽出時間 | 保存容量 | 根拠 |
|---|---|---|---|
| b31 pilot（105 人、K18 ∪ K16 で 2,582 forward） | **59〜62 分**（subject あたりの中央値 32 秒。時間の大半は CPU での shard の decode。peak VRAM は 1.47 GiB） | 約 96 MB | 実測 |
| causal cohort（F は NO-GO なので、Tier A の最小構成 8 study × 10 人 = 80 人で試算） | 約 46 分（105 人の時間を人数に比例させて換算） | 約 73 MB | 換算。ほかに raw の追加 download が必要（平均 0.57 GB/人 × 未取得の人数） |

## 全 checkpoint の合計

| 処理 | GPU 1 基 | GPU 2 基（2 プロセスを並列） | 分類 |
|---|---|---|---|
| 13 checkpoint の抽出（105 人） | 約 13 時間 | 約 6.6 時間（CPU の decode と I/O が飽和しない場合） | **3 時間超** |
| 13 checkpoint の抽出（80 人の試算） | 約 10 時間 | 約 5 時間 | **3 時間超** |
| （参考）decode を 1 回だけ行い、13 checkpoint に続けて流す方式 | 約 1.5〜2 時間（decode 約 1 時間 + GPU の forward） | — | **1 時間超**（実装の変更が必要。現在の script にはない） |
| probe（primary と sensitivity 3 種、1 checkpoint あたり実測約 2.5 分） | 13 × 2.5 分 ≈ 32 分 | — | 1 時間以内 |
| permutation（200 回、1 checkpoint あたり実測 9〜12 分） | 13 × 約 10.5 分 ≈ 2.3 時間 | — | **1 時間超** |
| causal-reliance（cohort が得られた場合。checkpoint 2 個で約 2.5〜3 時間という addendum v2 の見積もりを流用） | 13 checkpoint で約 16〜20 時間 | 並列化すれば約 8〜10 時間 | **3 時間超** |
| bootstrap（固定した予測の再標本化） | 数分 | — | 1 時間以内 |

- 3 時間を超える工程: 13 checkpoint 分の抽出（decode を checkpoint ごとにやり直す現在の方式）と、13 checkpoint 分の causal-reliance。
- 1 時間を超える工程: permutation（13 checkpoint 分）と、decode を共有する方式の抽出。
- これらの長時間ジョブは、すべて本人がターミナルから `tmux` で実行します（CC からは起動しません）。
