# Post-hoc descriptive decodability baselines の plan（v2、freeze 版）

- 作成日: 2026-11-30
- 機械可読版: `b31_decodability_posthoc_baseline_config_v2.yaml`
- 確定事項: `b31_decodability_13ckpt_freeze_amendment_v1.md`。v1 は変更せずに残しています。
- freeze: tag `b31-posthoc-baseline-freeze-v1`。tag の後に実行したのは D1 だけです。
- 位置づけ: 事前登録した decodability pilot の**結果を見た後に**追加した `post-hoc descriptive baselines` です。primary の結論を書き換えるものではありません。

## D1. metadata による acquisition の一意性（classifier は使わない）

- 21 の primary study について、(元の RepetitionTime、Manufacturer、ManufacturersModelName、MagneticFieldStrength) を signature とします。欠損は `missing` として残します。
- 報告するもの: 一意な signature を持つ study の数、1 つの signature を共有する最大の study 数、各 field の unique な値の数、欠損のパターン（記述だけ）。

## D2. simple statistics of the actual preprocessed encoder input, including deterministic padding

- encoder に実際に渡される、前処理済みの `x`（決まった規則による 0 埋めの部分を含む）と `coord` から、clip ごとに 18 特徴を計算し、subject ごとに K = 18 の平均をとります（定義は v1 と同じ）。
- **生理学的な signal statistics とは呼びません。** padding に由来する情報（patch の mask の形）を含むことが**限界**です。
- probe は primary と同じです。

## D3. random-init の CortexMAE

- seed は 101、202、303、404、505 です。初期化した直後の encoder の state_dict の sha256 を保存します。重みは読み込みません（architecture の config は readyneuro-747h/seed42 のもので、13 個とも同一です）。
- 抽出は seed ごとに pilot の経路を使います（`scripts/b31_extract_13ckpt_v2.py --random-init-seeds S`）。GPU 1 で、11 checkpoint の後に順に実行します。decode は共有しません。
- **出力先**: `/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init/seed<s>/`。pretrained の tree とは分け、log、QC、manifest もこの tree に置きます。凍結済みの `main()` の仕様により、ファイルは `seed<s>/readyneuro-747h/seed42/` の下に入ります（指定との違いとして報告済み）。

## D4. materiality（閾値は 10/105 = 0.095238 のまま）

- simple statistics（片側で読む）:
  - pretrained − simple < 0.095238 → `no material separation at this sample size`
  - それ以外 → `simple statistics below pretrained; not interpreted`
- random-init:
  - pretrained − 5 seed の平均 ≥ 0.095238、かつ 4 seed 以上で pretrained の方が高い → `materially above random-init baseline`
  - それ以外 → `not materially separated`
- **13 checkpoint のそれぞれに当てはめます。** このラベルは baseline との比較だけに使い、checkpoint 間の差には使いません。

## 限界

- D2 は padding に由来する情報を含みます。
- ds004169 の双子・兄弟姉妹は除外していません（既知の血縁関係）。
