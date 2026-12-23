# ext1 事前登録の実装上の解釈 v1

- 作成日: 2026-12-01（**解析の code を書く前に commit した**）
- 基準: `artifacts/ext1_prereg_plan_v1.md`（tag `ext1-prereg-freeze-v1`）。この file は、事前登録の文言（と、その解釈の節 I1〜I7）だけでは実装が決まらない点を決めるものです。規則と閾値は変えていません。
- 事前登録と指示書（`CC_instruction_ext1_timestamp_and_analysis_code_v1.md`）の食い違いは、見つかりませんでした（9 を参照）。

## 1. 選択（A、I4）

- 前処理の出力（`/data1/test/readyneuro/ext1/build/shards/train/native/<key>.tar` で `.done` のあるもの）に、凍結済みの `qc_subject`（`scripts/b31_primary_v1.py`）、`run_rule_v2` と `even_blocks`（`scripts/b31_primary_v1_freeze.py`）を、Q5 と同じ `select_rows`（`scripts/b31_posthoc_q5_v1.py`）で当てる。
- `qc_subject` が必要とする run の一覧（run の label、source の path、`tr_acq`）は、rebuild manifest には ext1 の被験者がないので、前処理の driver が被験者ごとに残した work item（`build/work/<key>/results/subjects.json`）から作る。source の path は local の BIDS の file 名なので、`rest_class` と session・run の entity は b31 と同じ関数で決まる。
- 「含めた被験者」= `select_rows` が行を返した被験者（qc が valid、保存された `rest_plain` の run がある、M ≥ 18）。sex は事前登録の I1 の値（`artifacts/ext1_cohort_subjects_v1.csv`）。
- study の維持: 含めた被験者に F ≥ 5 かつ M ≥ 5 の study。中止: 維持された study が 8 未満なら `EXT1 = STOP`。以降の解析は、維持された study の含めた被験者だけで行う（被験者は (study, subject) の名前の順）。

## 2. 抽出（C）

- 凍結済みの抽出の経路をそのまま使う: `b31_extract_embeddings.main()` を、`b31_extract_13ckpt_v2` の `patch_pilot_module(ex, registry())` で 13 checkpoint に広げ、`frozen_plan`（ext1 の選択の CSV）、`SHARDS`（ext1 の shard）、`EMBED_ROOT`（ext1 の専用の tree）、`qa_clips` だけを差し替える（Q5 と同じ）。random-init は `b31_extract_13ckpt_v2.run_random_init`（seed を固定した初期化、重みを読まない）を、出力の root だけを差し替えて呼ぶ。
- 決定性の clip（`qa_clips`）: 凍結済みの関数は b31 の study を名指しするので、ext1 では「維持された study を accession の順に並べた最初の 3 つで、それぞれ名前の順で最初の含めた被験者の、K18 の clip_index 0」とする（Q5 の `new_qa_clips` と同じ考え方。ext1 には b31 の ranking がない）。
- GPU: 凍結済みの `gpu_info` は GPU 1 しか許さない。ext1 では同じ記録の形の関数で置き換え、`CUDA_VISIBLE_DEVICES` が `0` か `1` の 1 基だけを許す。`CUDA_DEVICE_ORDER=PCI_BUS_ID` を要求し、使った GPU の index、名前、UUID（torch と `nvidia-smi` の両方）を記録し、一致しなければ止める。
- random-init の重みが b31 と同じであることは、初期化の直後の encoder の state dict の sha256 が、b31 の `random_init.json` の値と一致することで確かめる（照合の項目）。
- 出力: pretrained は `/data1/test/readyneuro/embeddings/ext1_v1/<ckpt>/`、random-init は `/data1/test/readyneuro/embeddings/ext1_v1_random_init/seed<s>/readyneuro-747h/seed42/`。凍結済みの tree と重なる出力先は拒否する。
- subject level の mean1024_K18 は、凍結済みの集約と同じ `b31_probe_lib.aggregate_subject`（K18 の 18 clip の平均）で作る。

## 3. 照合

- checkpoint（と random-init の seed）ごとに: npz と qc.json がちょうど含めた被験者の数だけある、block と run key と patch の数と重みの sha256 が選択と一致、NaN と Inf がない、決定性の 3 clip が bit 単位で一致、重みの照合に問題がない、random-init の state dict の hash が b31 と同じ。すべての file の sha256 の manifest を保存する。抽出の log に Traceback、Error、FAILED がない。
- 判定は保存した report（json）の全文で行う。report は上書きせず、時刻つきの名前で残す。

## 4. 特徴（C）

- D2: 凍結済みの `b31_run_posthoc_baselines.subjects_and_inputs()`（`b31_extract_embeddings` の `frozen_plan` と `SHARDS` を ext1 に差し替える）と `b31_baseline_lib.simple_stats_subject`。
- Q1: 同じ入力に凍結済みの `b31_posthoc_q1_v1.subject_features`。(i) の絶対座標は、凍結済みの `cells_absolute` が範囲の外で止まるので、**範囲の外の座標を範囲の端の値に置き換えてから**凍結済みの `cells_absolute` を呼ぶ（端の cell に入る）。範囲の中の座標では、凍結済みの関数と同じ結果になる。範囲の外だった patch の数を被験者ごとに記録する。

## 5. fold と probe（D、I5）

- outer、inner は事前登録の I5 のとおり。
- probe は凍結済みの `b31_probe_lib.nested_cv` を変えずに呼ぶ。`nested_cv` の内部で使う inner の fold の関数（`lib.inner_folds`）だけを、ext1 の inner の規則の関数に、その呼び出しの間だけ差し替える。b31 の確認（B3）では差し替えない。
- 指標は、OOF の予測に対する `lib.metrics` の balanced accuracy（y_true に現れる study にわたる recall の平均）。

## 6. 判定（E）

- H1 (a): checkpoint ごとに、pretrained − random-init の 5 seed の平均 ≥ 0.095238 − 1e-12、かつ pretrained − seed > 0 の seed が 4 以上。これを満たす checkpoint が 7 以上。
- H1 (b): pretrained − D2 ≥ 0.095238 − 1e-12 の checkpoint が 7 以上。(c): pretrained − max(Q1 絶対、Q1 正規化) ≥ 0.095238 − 1e-12 の checkpoint が 7 以上。3 つすべてで `H1 CONFIRMED`。
- H2: set 3 の `u5_run`（`scripts/b31_posthoc_set3_v1.py`）を変えずに呼ぶ。並べ替えの表は seed 41005 から 1 つ作り、すべての特徴の組に使う。(a) D2 のあわせた BA ≥ 0.60 − 1e-12 かつ p ≤ 0.05 + 1e-12。(b) pretrained − D2 < 0.05 の checkpoint が 7 以上（あわせた BA で比べる）。両方で `H2 CONFIRMED`。
- `ASYMMETRY CONFIRMED` は H1 と H2 の両方が CONFIRMED のときだけ。そうでなければ `ASYMMETRY NOT CONFIRMED`。
- H3: set 3 の `u4_run` を変えずに呼ぶ（seed 41004）。study の Manufacturer は、事前登録の I6 のとおり、study の最初の含めた被験者の、選択された rest の run に BIDS の継承で適用される `*_bold.json`（近い階層が優先、同じ階層では entity の多いものが優先）の `Manufacturer` に、E の正規化を当てたもの。
- 記述: U1 は set 3 の `r2_study`（seed 41001）。U2 の m-shot は事前登録の I6 の規則で新しく書く（b31 の U2 は 1 study 1 fold 1 人の fold を前提にしているため）。重心と標準化は set 3 の関数を使う。
- 結果を見て変えられる設定（閾値、seed、特徴の組）を、引数として持たせない。

## 7. b31 での確認（B3）の比べ方

- D2、Q1: b31 の凍結済みの選択と shard から新しい code の経路で計算し、凍結済みの `subject_features.npy`、`features_{absolute,normalized}.npy` と、dtype、shape、値を bit 単位で比べる。
- sex: b31 の 105 人と U5a と同じ入力・seed（31005）で、新しい code の H2 の経路のあわせた BA を、`artifacts/b31_posthoc_set3/u5a_v1.json` の値と、21 の特徴の組すべてで比べる（完全一致）。
- study の probe: b31 の凍結済みの outer fold と inner fold（差し替えなし）で、新しい code の H1 の経路の balanced accuracy と正解数を、`artifacts/b31_probe_results_primary_v1.json` の 2 checkpoint の値（0.9428571428571428、99 人。0.8952380952380953、94 人）と比べる（完全一致）。

## 8. 出力

- 解析の結果は `artifacts/ext1_results/`（各 1 回だけ書く）。b31 での確認の結果は `artifacts/ext1_code_validation/`。

## 9. 指示書との照合

- 指示書の B1〜B4 の各項目は、事前登録と矛盾しませんでした。指示書の「GPU を 2 基とも使える形にする」と「GPU の間の同等性の確認」は、事前登録に書かれていない実行の方法で、解析の内容を変えないものとして扱います。
