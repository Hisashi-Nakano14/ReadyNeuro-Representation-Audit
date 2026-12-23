# Q5：holdout の拡張による独立な確認 — plan v2

- 作成日: 2026-12-01
- 根拠: `CC_instruction_b31_posthoc_q1_run_q5_prep_v1.md` の C。**post hoc です。**
- v1（`b31_posthoc_q5_plan_v1.md`）と、set 2 の plan で凍結した Q5 の仕様（tag `b31-posthoc-set2-freeze-v1`）は変更せずに残しています。v2 は、それに C1 の修正（判定を厳しくする）と、実行に必要な細部を加えたものです。
- **新しい被験者のデータ（raw、入力、embedding）には、まだ一切触れていません。** v2 は、それより前に local の tag `b31-posthoc-q5-freeze-v1` で凍結します。
- 機械可読の版: `b31_posthoc_q5_plan_v2.yaml`。code: `scripts/b31_posthoc_q5_v1.py`。test: `research_tests/test_b31_posthoc_q5.py`。起動コマンド: `b31_posthoc_q5_run_plan_v1.md`。

## 1. 変更しない部分（set 2 の plan の Q5 から転記）

- cohort: 21 study の holdout の適格者のうち、primary の 105 人に入っていない人すべて（設計書の F の 1・2・4・5）。一覧は set 2 で作った `b31_posthoc_q5_new_subjects_v1.csv`（96 人、14 study）をそのまま使い、model output を見て変更しません。
- probe: 13 checkpoint のそれぞれについて、primary の 105 人全員で学習します。C は 105 人の中で frozen outer folds を交差検証として使って選び、105 人全員で学習し直します。probe の種類、前処理、C grid は primary と同じです。
- 評価: 新しい被験者だけを test とし、交差検証は行いません。
- 指標: 新しい被験者が 1 人以上いる study にわたる balanced accuracy と、正解数。
- 置換検定: Q4 と同じ統計量と置換検定を、新しい被験者だけに当てはめます。
- seed の数の制約（scale-claim gate）は残るので、「pretraining scale による変化」とは書きません。

## 2. C1：判定を厳しくする修正

- **追加する検定**: Q4 の補足（`b31_posthoc_q4_supplement_v1`）と同じ、被験者単位の符号検定を新しい被験者について行います。`d_i` = 大きい側の 3 つの scale（5919、11837、22373 h）の `c_is` の平均 − 小さい側の 3 つ（747、1520、2984 h）の平均。`d_i ≠ 0` の被験者だけを数え、二項（確率 0.5）の正確な両側検定を行います。`d_i` は有理数で正確に計算します（`d_i = 0` の判定に浮動小数点の誤差が入らないようにするため）。
- **読み方**: 次の両方を満たした場合に限り `ordered difference across public checkpoints replicated in independent holdout subjects` とします。
  1. 置換検定で両側 p <= 0.05、かつ向きが「scale が大きいほど低い」
  2. 符号検定で両側 p <= 0.05、かつ `d_i` が負の被験者の方が多い
- どちらかを満たさなければ `not replicated` とします。
- `d_i ≠ 0` の被験者が 6 人未満の場合は、置換検定の結果によらず `not replicated (too few informative subjects)` と書きます（符号検定が p <= 0.05 に届かないため）。
- **理由**: checkpoint は入れ子で学習されているので、置換検定の「6 つの scale は入れ替えても同じ」という仮定が疑わしいためです。基準を厳しくする変更で、新しい被験者のデータを取得する前に固定します。

## 3. 実行に必要な細部（新しいデータに触れる前に固定）

### 3.1 入力の作成（run と clip の選択）

- pilot と同じ関数を、そのまま呼びます: `qc_subject`（`b31_primary_v1.py`。raw の場所だけを新しい tree に向ける）、`run_rule_v2` と `even_blocks`（`b31_primary_v1_freeze.py`）。新しい実装はしていません。
- 適格の判定も pilot と同じです。`qc_subject` が invalid とした人（shard が読めない、plain rest の run が保存されていない、16 frame の clip がない、patch の数が loader の下限未満）と、選ばれた run で K = 18 が取れない人（M < 18。pilot では全員が取れることを freeze で確認していた条件）は除外し、理由を `excluded.csv` に記録します。除外は raw の構造だけで決まり、model output は使いません。
- 出力: `artifacts/b31_posthoc_q5/new_subjects_selection/`（`final_runs.csv`、`final_clips_k18.csv`、`final_clips_k16.csv`、`excluded.csv`、`selection.json`）。raw の照合の report（`q5_raw_verification_v1.csv`）がすべて OK でなければ、選択を拒否します。

### 3.2 抽出

- 13 checkpoint の抽出と同じ経路です。凍結済みの pilot の `main()` を、凍結済みの wrapper（`b31_extract_13ckpt_v2.py`）の `patch_pilot_module`、`registry`、`gpu_info`、`prepare_out_dir` で呼びます。差し替えるのは、`frozen_plan`（3.1 の CSV を読む）、`SHARDS`（新しい raw の tree）、`EMBED_ROOT` の 3 つと、新しい被験者では決定性の確認に使う clip（`qa_clips`）だけです。
- 決定性の確認の clip（新しい被験者）: 含まれた新しい被験者の study を並べた最初の 3 つで、それぞれ元の ranking の順位が最も小さい人の、K = 18 の clip_index 0。
- 出力先: `/data1/test/readyneuro/embeddings/b31_q5_holdout_extension_v1/<checkpoint>/`。凍結済みの tree（`b31_primary_v1/`、`b31_posthoc_baseline_v1/`、`b31_reextract_qc_v1/`）と重なる出力先は拒否します。
- 1 checkpoint ごとに 1 process（13 checkpoint の抽出と同じ）。

### 3.3 同等性の確認（C3）

1. **GPU を使わない確認（CC）**: pilot の 105 人に 3.1 の code を当て、(a) run と clip の CSV が凍結済みのもの（共通の列）と一致、(b) `qc_subject` の出力が凍結済みの `b31_primary_v1_state.json` と一致、(c) 新しい経路で作った、forward する全 block の `x` の sha256 が、凍結済みの pilot の抽出の記録（`qc.json` の `input_sha256`）と一致、(d) `coord` が凍結済みの入力の経路（D2 の generator を凍結済みの CSV で動かしたもの）と bit 単位で一致、を確認します。`coord` には凍結済みの記録がないため、(d) の比較対象は凍結済みの経路の出力です。
2. **GPU を使う確認（本人）**: 3.2 の経路で、pilot の 105 人の `readyneuro-747h/seed42` を `/data1/test/readyneuro/embeddings/b31_q5_pilot_equiv_v1/` に抽出し、CC が凍結済みの embedding（`clips/*.npz` のすべての配列と `qa_tokens/*.npy`）と bit 単位で比べます。
- 判定: 両方とも bit 単位で一致 → `NEW-SUBJECT PIPELINE EQUIVALENCE: PASS (bitwise)`。1 つでも一致しない → `NOT BITWISE`。新しい被験者の抽出には進まず、報告して止まります（code は、判定の file が PASS でなければ新しい被験者の抽出を拒否します）。

### 3.4 probe と検定

- 特徴: primary の主解析と同じ `mean1024_K18` の被験者ベクトル。primary の 105 人は凍結済みの `subject_level/mean1024_K18.npy`（並びを確認）、新しい被験者は K = 18 の clip の `mean1024` を clip_index の順に `b31_probe_lib.aggregate_subject` で平均します（`b31_aggregate_embeddings.py` と同じ）。
- C の選択: 105 人を frozen outer folds の 5 fold で交差検証し、fold ごとの balanced accuracy の平均が最大の C（同点は最も小さい C。`b31_probe_lib.select_c`）。学習し直しは `b31_probe_lib.make_pipeline(C)`（random_state 0）。
- balanced accuracy: 含まれた新しい被験者の study ごとの recall の平均。予測は 21 study のどれにもなりえます。
- 置換検定: `c_is`、被験者内の平均順位、`L = Σ w_s R_s`（`w_s` = 1〜6）、正確な平均 3.5 × n × 21、100,000 回、seed 20261130、batch 10,000、両側 p = (|L_perm − 平均| >= |L_obs − 平均| − 1e-9 の数 + 1) / (100,000 + 1)。Q4 と同じ関数を使います。
- 報告: 13 checkpoint の balanced accuracy と正解数、scale ごとの seed 平均、`L`、向き、両側 p、6 つの scale の間で値が変わった被験者の数、符号検定（`d_i ≠ 0` の人数、負と正の数、両側 p）、C1 の判定。

### 3.5 job の後の照合（E1）

- 13 checkpoint のそれぞれで、`extraction_run.json` があること、`npz` と `qc.json` が含まれた新しい被験者とちょうど一致すること、block、run key、patch の数、checkpoint の sha256 が選択と一致すること、NaN と Inf がないこと、決定性の clip が bit 単位で一致すること、重みの照合に問題がないこと。全 file の sha256 の manifest。log に Traceback、Error、FAILED がなく、最後に DONE があること。
- 判定は保存された report（`artifacts/b31_posthoc_q5/new_extraction_verification_v1.json`）の全文で行います。既存の report は、上書きする前に時刻つきの名前で複製します。問題があれば解析に進みません。

## 4. 限界（結果のまとめに書く）

- 新しい被験者の人数は study の間で大きく偏ります（ds004169 24 人、ds007522 23 人に対し、1 人の study が 5 つ）。
- 検出力は高くありません。Q4 で正誤が scale の間で変わったのは 105 人中 8 人だけでした。
- seed の数は scale ごとに 2〜3 個です。
- study ごとの exposure が、scale とともに増えます。
