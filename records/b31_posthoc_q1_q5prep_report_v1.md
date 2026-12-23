# 報告：Q1 の実行、Q4 の補足、Q5 の準備（A〜C）— v1

- 作成日: 2026-12-01
- 指示書: `CC_instruction_b31_posthoc_q1_run_q5_prep_v1.md`（この directory に複製）
- 起点: commit `200d736`（tag `b31-posthoc-set2-results-v1`）。branch `research/readyneuro-domain-audit`、local のみ（push していない）。
- **すべて post hoc です。** 各解析は 1 回だけ実行し、結果を見た後の仕様の変更や再実行はしていません。凍結済みの結果、判定、規則、file、tag は変更していません。GPU の処理、download、job の起動はしていません。

## A. Q1：入力の空間統計の baseline

- 仕様: `b31_posthoc_q1_spec_v1.md` / `.yaml`（本人が決めた 8 点を反映。仕様の案は変更せずに残した）。tag `b31-posthoc-q1-freeze-v1`（`d2ca686`）の後に 1 回だけ実行。
- 結果: `b31_posthoc_q1_results_v1.md` / `.json`

| variant | BAcc | macro-F1 | 正解数 | `no material separation` | `below pretrained; not interpreted` | random-init との比較 |
|---|---|---|---|---|---|---|
| (i) 絶対座標 | 0.1524 | 0.1339 | 16 / 105 | 0 / 13 | 13 / 13 | `not materially separated from random-init`（差 −0.469） |
| (ii) 正規化座標 | 0.1429 | 0.1051 | 15 / 105 | 0 / 13 | 13 / 13 | `not materially separated from random-init`（差 −0.478） |

- baseline は random-init の 5-seed 平均（0.621）より低いですが、読み方の規則（差 >= 0.095238 だけが `above`）により、ラベルは `not materially separated from random-init` です。
- 所要時間: 特徴 305 秒、probe 28 秒。

## B. Q4 の補足：被験者単位の符号検定（探索。判定には使わない）

- 結果: `b31_posthoc_q4_supplement_v1.md` / `.json`
- `d_i ≠ 0` は 8 人（Q4 で正誤が scale の間で変わった 8 人と同じ）。負 8、正 0。正確な両側 p = 0.0078（探索）。
- Q4 の結果と `SCALE-TREND FOLLOW-UP = ELIGIBLE` は変更していません。

## C. Q5 の準備

### C1 と plan

- `b31_posthoc_q5_plan_v2.md` / `.yaml`（v1 と set 2 の Q5 の仕様は変更せずに残した）。C1（置換検定と符号検定の両方を満たした場合だけ `replicated`、`d_i ≠ 0` が 6 人未満なら `not replicated (too few informative subjects)`）を、新しい被験者のデータに触れる前に固定しました。
- plan v2 で、実行に必要な細部も固定しました: 新しい被験者の除外（`qc_subject` が invalid、または選んだ run で K = 18 が取れない人。理由を記録）、新しい被験者の決定性の確認に使う clip、C の選択（frozen outer folds の 5 fold、平均 BAcc、同点は最小の C）、balanced accuracy の定義（含まれた study の recall の平均）、置換検定の seed（Q4 と同じ 20261130）。

### code と test

- `scripts/b31_posthoc_q5_v1.py`: `select`、`inputs-check`、`extract`（本人、GPU 1）、`compare-pilot`、`verify-new`、`probe`。
  - run と clip の選択は `qc_subject`、`run_rule_v2`、`even_blocks` をそのまま呼び、抽出は凍結済みの pilot の `main()` を凍結済みの wrapper の関数で呼びます（差し替えは `frozen_plan`、`SHARDS`、`EMBED_ROOT`、新しい被験者の `qa_clips` だけ）。新しい実装はしていません。呼べない部分はありませんでした。
  - 凍結済みの tree と重なる出力先を拒否します。同等性の判定が `PASS (bitwise)` でなければ、新しい被験者の抽出を拒否します。raw の照合の report がすべて OK でなければ、選択と抽出を拒否します。
- test（synthetic、実データの出力先には何も作らない）:
  - `test_b31_posthoc_q1.py` 8 件、`test_b31_posthoc_q4_supplement.py` 2 件、`test_b31_posthoc_q5.py` 8 件、`test_b31_posthoc_set2.py` 7 件、合わせて **25 件すべて pass**。
  - 旧版の test は実行していないので、`--deselect` で外したものはありません。test の前後で `/data1/test/readyneuro/embeddings/`、`baselines/`、`raw/` に新しい directory ができていないことを確認しました。

### GPU を使わない同等性の確認（C3 の 1）

結果: `b31_posthoc_q5/pilot_equivalence_cpu_v1.json`、`b31_posthoc_q5/pilot_equiv_selection/selection.json`

| 確認 | 結果 |
|---|---|
| run の CSV（105 行、共通の 21 列） | 凍結済みと完全に一致（違いは 0 か所） |
| clip の CSV | K = 18 は 1,890 行、K = 16 は 1,680 行で、どちらも完全に一致 |
| `qc_subject` の出力と凍結済みの `b31_primary_v1_state.json` | 105 人すべて一致 |
| forward する全 block の `x` の sha256 と、凍結済みの pilot の抽出の記録（`input_sha256`） | **2,582 / 2,582 が bit 単位で一致** |
| `coord` と凍結済みの入力の経路 | **105 / 105 が bit 単位で一致** |
| 判定 | `cpu_check_pass: true` |

- `coord` には凍結済みの記録がないため、比較対象は凍結済みの経路（凍結済みの CSV で動かした D2 の generator）の出力です。
- 所要時間: 選択 412 秒、入力の確認 610 秒（いずれも 1 時間以内なので CC が実行）。
- **最終の判定（`PASS (bitwise)` / `NOT BITWISE`）は、本人の GPU の抽出（C3 の 2）を CC が比べた後に出ます。** まだ出ていません。

### 凍結

- tag `b31-posthoc-q5-freeze-v1`（`89bfddd`。plan v2、code、test、GPU を使わない確認の結果、run plan を含む）。

## 本人が実行する job（`b31_posthoc_q5_run_plan_v1.md` に、全コマンド、log の場所、完了の確認、再開の方法）

| 順 | job | 所要時間 |
|---|---|---|
| 1 | 同等性の確認のための抽出（pilot の 105 人、747h/seed42、GPU 1）→ 終わったら CC に伝える | 約 10 分。最長で約 1 時間 |
| 2 | （`PASS (bitwise)` の場合に限り）raw の取得と照合 | 取得 約 10〜40 分、照合 約 5〜15 分 |
| 3 | 新しい被験者の run と clip の選択（CPU） | 約 5〜10 分 |
| 4 | 新しい被験者の embedding 抽出（13 checkpoint、GPU 1） | **約 1.8 時間〜約 12 時間（1 時間超。3 時間を超える可能性がある）** |

## 逸脱と再実行

- 仕様からの逸脱: なし。
- 再実行: なし（Q1 の特徴と probe、B、選択、入力の確認、いずれも 1 回）。
- tag の誤り: なし。commit と tag は別々の操作にし、tag の前に commit を確認しました。
- 指示書の文言の具体化（計算の前に plan に記録）: Q1 の境界の計算式（(ii) は `floor(6·(v − 最小)/(最大 − 最小))`）と閾値の許容 `1e-12`、B の `d_i` の正確な有理数の計算、Q5 の除外の規則と決定性の clip と seed など。

## commit と tag

| commit | 内容 | tag |
|---|---|---|
| `d2ca686` | Q1 の仕様、code、test（実行の前） | `b31-posthoc-q1-freeze-v1` |
| `70d384c` | B の code と test（実行の前） | |
| `25efd3a` | Q1 の結果と B の結果 | |
| `c41ef87` | Q5 の plan v2、code、test（確認の前） | |
| `89bfddd` | GPU を使わない同等性の確認の結果、run plan | `b31-posthoc-q5-freeze-v1` |
| この報告の commit | 報告、指示書の複製 | |
