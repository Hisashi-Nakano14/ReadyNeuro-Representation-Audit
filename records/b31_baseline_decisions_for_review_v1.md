# baseline、known-person-disjoint sensitivity、13 checkpoint の解析に関わる設計判断の確認表（v1）

- 作成日: 2026-11-30
- 対象: `b31_cc_design_decisions_v1.md` の 41 件と、今回（13 checkpoint の準備）新たに決めた 4 件
- 「確認」の列: **要** = 本人の確認が必要、**推奨** = 確認してほしい、**不要** = 確認は不要

## post-hoc baseline（設計書の D1〜D4）

| # | 決めた内容 | 他の選択肢 | 結果に与えうる影響 | 確認 |
|---|---|---|---|---|
| 19 | D2 の 18 特徴は、encoder に入力するときの `x` で計算する（皮質外の voxel を 0 で埋めた部分も含む） | 皮質内の voxel だけで計算する | 0 の割合が patch の形（study による mask の違い）を反映するので、simple-statistics の BA が上がる可能性がある。D4 は片側で読む規則なので、下回る場合の解釈には影響しない | **要** |
| 20 | D3 では、`torch.manual_seed`、`numpy.random.seed`、`random.seed` を設定してから `build_model` を呼び、encoder の state_dict の sha256 を保存する | seed の設定の仕方を変える | seed ごとの重みが変わる。5 seed の平均で判定するので、影響は小さい | 不要 |
| 21 | ~~D3 は decode を 1 回だけ行い、5 seed に続けて流す~~ → **今回の指示（A3）で置き換え**: seed ごとに pilot と同じ抽出経路を使う（新しい判断 45） | decode を共有する | 計算時間だけが変わり、結果は同じ（同じ入力と同じ forward） | 不要 |
| 25 | random-init の hash のテストは、小さな config を build するだけで行う（forward はしない） | 本番の config で build する | テストの範囲だけの話で、結果には影響しない | 不要 |
| 42（今回） | D3 の random-init には、architecture の config として readyneuro-747h/seed42 の `config.yaml` を使う（13 checkpoint の config.yaml はすべて同一。sha256 は `9cc3102a…`） | 他の checkpoint の config を使う | なし（同一のため） | 不要 |
| 43（今回） | D3 の出力先は `embeddings/b31_primary_v1/random-init/seed<s>/readyneuro-747h/seed42/`（pilot の script が checkpoint 名を path に使うため）。重みを読み込んでいないことは `random_init.json` に記録する | path を変える（pilot の script の変更が必要） | path が紛らわしいだけで、結果には影響しない | 推奨 |

## known-person-disjoint sensitivity（設計書の C）

| # | 決めた内容 | 他の選択肢 | 結果に与えうる影響 | 確認 |
|---|---|---|---|---|
| 4 | ds005713 の同一人物の判定は、README の命名規則（`NNN` と `NNNfu`）だけを根拠にする。2 桁の label と 3 桁の label は別人とする | 数字が一致すれば同一人物の候補とする | 除外する人数（今は 2 人）が変わる | 不要 |
| 5 | ds004169 の双子・兄弟姉妹は除外しない（flag だけを付ける） | 血縁者も除外する | 除外すると、ds004169 の b31 subject（多くに training 側の血縁者がいる）が大きく減る | **要** |
| 7 | replacement ができないので、ds005713 を除いた 20 study × 5 人で行う。fold は凍結済みのものから ds005713 の行を除くだけ | ds005713 を 3 人で残す | chance が 1/21 から 1/20 に変わる。primary と直接は比べられない | **要** |
| 44（今回） | known-person-disjoint sensitivity は、13 checkpoint すべてで行う（primary の representation だけ、permutation はしない） | pilot の 2 checkpoint だけで行う | 計算は数分で済む。報告する量が増える | **要** |

## 13 checkpoint の解析に影響するもの

| # | 決めた内容 | 他の選択肢 | 結果に与えうる影響 | 確認 |
|---|---|---|---|---|
| 36 | checkpoint の目録から HCP-YA の ablation を除き、13 個にした | 含める（19 個） | 比べる対象の範囲が変わる | 不要（指示書で 13 個と指定） |
| 37 | exposure の表には、EST（現行の loader を前提にした推定）を載せる | 「不明」と書く | 表示だけで、判定には使わない | 不要 |
| 38 | 時間数には、byte からの推定（±25%）を使う | 空欄にする | 表示だけ | 不要 |
| 45（今回） | 抽出は、pilot の `b31_extract_embeddings.main()` を**変更しないまま**呼ぶ。wrapper では、(i) config の checkpoint 一覧を 13 個に差し替え、(ii) argparse の choices の制限を外し、(iii) GPU 0 を使う場合は、CUDA を初期化した後で guard の環境変数を "1" に合わせ、実際の GPU は `wrapper_run.json` に記録する | pilot の script をコピーして書き換える | 抽出のコードは同一。(iii) によって、`extraction_run.json` の `CUDA_VISIBLE_DEVICES` は guard の値（"1"）になるので、実際の GPU は `wrapper_run.json` で確認する必要がある | **要**（2 基で実行する場合） |
| 46（今回） | pilot の permutation と同じ置換の列（`default_rng(314159)` で 200 回）を、13 checkpoint すべてに使う | checkpoint ごとに別の seed を使う | checkpoint 間で null の比較がしやすくなる。判定（observed と null の比較）には影響しない | 不要 |

## causal arm だけに関わるもの（件数だけ）

| 範囲 | 件数 |
|---|---:|
| 設計判断 8〜18、22（F、J、M、H、O など） | 12 |
| simulation（29〜35） | 7 |
| その他（1〜3、6、23、24、26〜28、39〜41。手続き、環境、記録に関するもの） | 13 |

**本人の確認が必要なもの（まとめ）**: 19（D2 で 0 埋めの部分を含める）、5（血縁者を除外しない）、7（20 × 5）、44（kp-disjoint を 13 checkpoint で行う）、45（2 基で実行する場合の GPU guard の扱い）。確認を推奨するのは 43（random-init の出力 path）です。
