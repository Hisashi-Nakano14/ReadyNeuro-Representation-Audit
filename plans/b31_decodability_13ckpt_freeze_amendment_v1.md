# 13 checkpoint の decodability：freeze の前に確定した事項（amendment v1）

- 作成日: 2026-11-30
- 根拠: `CC_instruction_b31_decodability_13ckpt_freeze_v2.md` の §1。この指示書を渡した時点で、本人が確定したものとします。
- 反映先（版番号を上げた新しいファイル。古い版は残しています）:
  - `b31_decodability_13ckpt_plan_v2.md`、`b31_decodability_13ckpt_config_v2.yaml`、`b31_decodability_13ckpt_run_plan_v2.md`
  - `b31_decodability_posthoc_baseline_plan_v2.md`、`b31_decodability_posthoc_baseline_config_v2.yaml`
  - `scripts/b31_extract_13ckpt_v2.py`、`scripts/b31_verify_13ckpt_outputs_v2.py`、`scripts/b31_decodability_13ckpt_v2.py`
  - test: `research_tests/test_b31_13ckpt_v2.py`、`research_tests/test_b31_13ckpt_wrapper_v2.py`

## 1.1 研究判断

- causal arm: `NO-GO_THIS_DESIGN / CLOSED`
- 現在の ReadyNeuro の中での、男女同数の別の causal cohort: `HOLD`（男女同数の cohort を組める母集団がなかった）
- 13 checkpoint の decodability（記述的な解析）: `GO`
- scale については `public checkpoint comparison` に限定します（scale-claim gate が未達のため）。「pretraining の scale によって変化する」という主張はしません。

## 1.2 13 checkpoint の統計

- 新しい bootstrap は行いません。
- permutation は primary（mean1024_K18）だけに行います。pilot と同じ生成規則と置換列を、13 checkpoint で共有します。sensitivity の representation には新しい permutation を行いません。
- scale ごとの記述値は、公開されている seed の算術平均です（747h は seed42 と seed43 の平均）。scale ごとの平均は、scale の傾向についての推論には使いません。
- known-person-disjoint sensitivity（ds005713 を除く 20 study × 5 人 = 100 人、凍結済みの primary と同じ fold と probe family）は、13 checkpoint すべてで行います。これは post-hoc の sensitivity であり、study をまたいだ person overlap をすべて排除できたとは主張しません。

## 1.3 checkpoint 間の差の読み方（準備段階の指示書から変更）

- 正の向きのラベル（`material variation …` / `no material variation …`）は**廃止**しました。plan、config、script、test から外しています。
- checkpoint 間の差に「significant」「material」という語を使いません。
- `D`（scale ごとの平均の最大 − 最小）と `r`（scale 内での seed 間の範囲の最大）は、記述値として報告します。
- 残す規則は 1 つだけです。`D < 0.095238` または `D <= r` の場合は `checkpoint differences not resolved at this sample size` と書き、checkpoint 間の差を強調しません。それ以外の場合はラベルを付けず、数値を記述するだけにします。

## 1.4 post-hoc baseline の materiality

- 設計書の D4 の規則をそのまま使います（閾値 0.095238 = 10/105）。
- このラベルは、事前に定義した baseline との比較（pretrained と simple-statistics、pretrained と random-init）だけに使い、checkpoint 間の差には使いません。
- D4 の規則は、13 checkpoint のそれぞれに当てはめます。

## 1.5 A 単独で論文にするかの事前規則（準備段階の (a)/(b) を廃止して置き換え）

- 13 checkpoint のうち `materially above random-init baseline` となるものが **7 未満**なら、`A-ALONE MANUSCRIPT = NO-GO` とします。
- それ以外の場合は `MANUSCRIPT CANDIDATE — requires scientific review` とします（自動的に論文化 GO にはしません）。
- この規則に使わないもの: simple-statistics baseline の結果、exposure と結果の関係、checkpoint 間の差。
- known-person-disjoint sensitivity が主要な解釈と明確に矛盾する場合は、自動的に論文化 GO にはしません。
- 結果を見た後で、この規則を変えることはしません。

## 1.6 設計判断

- **#19（D2 の 18 特徴）**: CC の判断を採用しました。encoder に実際に渡される前処理済みの入力について、0 埋めの部分も含めて計算します。文書では `simple statistics of the actual preprocessed encoder input, including deterministic padding` と書き、生理学的な signal statistics とは呼びません。padding に由来する情報を含むことは限界として書きます。18 特徴の定義は変えていません。
- **#5（ds004169 の双子・兄弟姉妹）**: 除外しません（凍結済みの cohort と fold を変えないため、また同一人物ではないため）。既知の血縁関係として限界に記録します。
- **#7・#44（known-person-disjoint）**: 1.2 のとおりです。
- **#45（GPU）**: 2 基での実行は採用しません。抽出は、pilot で検証済みの GPU 1 だけを使う経路で、checkpoint を順に処理します。GPU 0 への振り替え（wrapper での mapping）は削除しました（`b31_extract_13ckpt_v2.py` には GPU の選択肢がありません）。J2 が終わると J3 が続けて始まる起動コマンドにしました。凍結済みの main script は変更していません。
- **#43（random-init の出力先）**: pretrained の embedding とは分け、`/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed<s>/` の下に置きます。log、QC、manifest もこの tree の下に置きます。
  - **指定された path との違い（報告。変更はしていない）**: 凍結済みの pilot の `main()` は、出力先として「root / checkpoint 名」を作ります。そのため、実際のファイルは `.../random_init/seed<s>/readyneuro-747h/seed42/` の下に入ります（`readyneuro-747h/seed42` は architecture の config をとった元の checkpoint 名で、重みは読み込んでいません）。指定どおり `seed<s>/` の直下に置くには、凍結済みの main script を変更する必要があるため、変えていません。

## 1.7 test

- probe 環境（scikit-learn あり、torch なし）で skip される 2 件は、`test_b31_13ckpt_wrapper*.py`（抽出 wrapper の差し替え）と `test_b31_causal_design.py::test_random_init_state_dict_hash_deterministic_without_forward`（random-init の hash）です。どちらも safetensors / torch が必要なためで、torch のある `.venv` では PASS します。
- `.venv`（torch あり、scikit-learn なし）で skip される test は、すべて probe 環境で PASS します。
- 結果として、**どちらの環境でも skip されたままの test はありません**（未検証の経路はない）。
