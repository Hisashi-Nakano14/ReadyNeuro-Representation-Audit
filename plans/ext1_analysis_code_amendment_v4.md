# ext1 解析の code の amendment v4（解析の段の import の修正）

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext1_analyze_fix_v1.md`）
- 対象: `scripts/ext1_analysis_v4.py`（新。tag `ext1-analysis-code-freeze-v4`）、`scripts/ext1_unattended_chain_v3.py`（新。tag `ext1-unattended-chain-v3`）。v3 の code（`ext1_analysis_v3.py`）、連鎖 v2、事前登録は変えていない。
- **解析の内容（fold、probe、H1・H2・H3 の計算、記述、判定の規則と閾値）は変えていない。** 変えたのは、H3 の Manufacturer の取得で使う、BIDS のファイル名を解析する関数の入手の仕方（import → 一字一句の写し）だけ。

## 1. 12月7日の解析の経緯

- 連鎖 v2（本人が 2026-12-07 08:51 に起動）は、選択（09:41、648人、9 study、`EXT1 = PROCEED`）、抽出（GPU 2基、19:17、やり直しなし）、照合（114 / 114、`all_ok=True`）、特徴（20:07、648人）を正常に終えた。
- 解析の段: **開始 2026-12-07 20:07:45、失敗 20:10:20**（scope `ext1-chain-analyze-20261207T200745-6`、上限 8 GiB、memory の上限による kill なし。journal では CPU 時間 42分18秒）。rc 1。連鎖は `status: stopped`、`stopped_at_stage: analyze`、`reason: analyze failed (rc=1)` を記録して止まった。
- error の全文（`/data1/test/readyneuro/ext1/logs/ext1_analyze_v2.log`、15 行、sha256 `cd2b8854…74e5`）:

```
=== 2026-12-07T20:07:45+09:00 systemd-run --user --scope --quiet --unit=ext1-chain-analyze-20261207T200745-6 -p MemoryMax=8G -p MemorySwapMax=0 --description=ext1-chain-v2 env OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES= /data1/test/venvs/b31-probe/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v3.py analyze
Traceback (most recent call last):
  File "/home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v3.py", line 1067, in <module>
    raise SystemExit(main())
                     ~~~~^^
  File "/home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v3.py", line 1060, in main
    table[cmd]()
    ~~~~~~~~~~^^
  File "/home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v3.py", line 843, in cmd_analyze
    man = study_manufacturers(keys)
  File "/home/test/CortexMAE-ReadyNeuro/scripts/ext1_analysis_v3.py", line 876, in study_manufacturers
    from readyneuro.openneuro import _parse_bids_name
  File "/data1/test/readyneuro/sources/ReadyNeuro/src/readyneuro/openneuro.py", line 23, in <module>
    import nibabel as nib
ModuleNotFoundError: No module named 'nibabel'
```

## 2. 「結果のない失敗した試行」としての扱い

- 本人の判断（2026-12-08）: 12月7日の解析は「結果のない失敗した試行」として記録し、事前登録 G の「各1回」の1回には数えない。やり直しの1回を、解析の実行とする。
- H1（13 checkpoint、random-init 5 seed、D2、Q1 の probe）と H2（性別、1,000 回の並べ替え）は、`cmd_analyze` の中で、H3 の前に memory の中で計算された。**保存も表示もされていない**。根拠:
  - `cmd_analyze` は、すべての段を計算した後の最後に、`write_once` で `ext1_results_v1.json` を書き、その後に初めて判定を表示する（v3 の 813〜869 行）。途中で値を書いたり表示したりする行はない。
  - `artifacts/ext1_results/ext1_results_v1.json` も `CHAIN_COMPLETE.json` も存在しない（2026-12-07 20:17 と 2026-12-08 に確認）。
  - 解析の log は上の 15 行（command の行と traceback）だけ。連鎖の log（`ext1_chain_v2.log`）と画面の出力（`ext1_chain_v2_console.log`）は段の開始・終了と rc だけ。
- **したがって、結果の値は誰も見ていない**。CC も、この amendment の作業の中で実データの embedding と特徴を読んでいない（予行は合成の特徴。6）。

## 3. 原因と、見落とした理由

- 原因: `study_manufacturers`（H3 の study ごとの Manufacturer）が、BIDS のファイル名を解析する小さな関数 `_parse_bids_name` を得るために `readyneuro.openneuro` を import した。この module は先頭で `nibabel` を import し、さらに `readyneuro.io` を通じて `s3fs` を import する。解析の環境（`/data1/test/venvs/b31-probe`）には、どちらも入っていない。関数そのものは正規表現と文字列の分割だけで、どちらの package も使わない。
- この箇所は v1（2026-12-01）から同じで、v2、v3 は変えていない。
- 見落とした理由:
  - **test**: `research_tests/test_ext1_analysis*.py` は、判定の規則、fold、probe、Manufacturer の正規化（`normalize_manufacturer`）を合成データで調べたが、`study_manufacturers` を呼ぶ test はなかった。
  - **b31 での再現の確認**（`validate-features`、`validate-probe-sex`、`validate-select-b31`）は、特徴、性別の識別、study の probe、選択を b31 で確かめたもので、`cmd_analyze` の全体と H3 の Manufacturer の取得は通っていない。
  - **memory の測定**（2026-12-07、`scripts/ext1_stage_memory_probe_v1.py analyze-synthetic`）は、解析の段の計算（H1 の probe、H2、H3 の `u4_run`、U1、U2）を合成データで動かしたが、H3 の対象は合成の対応表で与え、`study_manufacturers` を呼んでいない。`cmd_analyze` そのものも通していない。
  - pipeline pilot（`ext1-pipeline-pilot-v1`）は抽出までで、解析の段は動かしていない。
  - 共通の原因は、`cmd_analyze` を入口から出口まで、本番と同じ環境で一度も通していなかったこと。今回の予行（6）はこれを埋める。

## 4. 修正の内容（v3 → v4）

- `study_manufacturers` から次の 2 行を除いた（ほかの行は変えていない）:
  ```
  sys.path.insert(0, "/data1/test/readyneuro/sources/ReadyNeuro/src")
  from readyneuro.openneuro import _parse_bids_name
  ```
- 代わりに、`_parse_bids_name` と、それが使う正規表現 `_ENTITY` を、ReadyNeuro の code から**一字一句そのまま**写した（`study_manufacturers` の下）。
  - 出所: repository `https://github.com/SophontAI/ReadyNeuro`、ファイル `src/readyneuro/openneuro.py`、commit `23ddb7754cbd902ff382baeac67f09e6c8b9d4e8`（前処理で使った commit と同じ）、501〜515 行（15 行。sha256 `4670fe5be07ffab2f7408acb7c79f54b0370b839b20f73482c138de02fc9f688`）。手元の `/data1/test/readyneuro/sources/ReadyNeuro` は、この commit で変更なし（`git diff` が空）。
  - 写した関数の上に、出所と license を comment で書いた。
- 帳簿上の変更: `CODE_TAG = "ext1-analysis-code-freeze-v4"`（結果のファイルの `code_tag` と抽出の guard が参照する）、b31 での確認の書き出し先 `VAL = artifacts/ext1_code_validation_v4`（v3 の記録を上書きしないため）、`import re`（写した正規表現が使う）、冒頭の説明。
- 変えたのはこれだけであることを test で確かめた（`test_v4_changes_only_the_parser_import_against_v3`: 関数と class は `study_manufacturers` 以外 v3 と同一で、新しいのは `_parse_bids_name` だけ。module の代入は `CODE_TAG`、`VAL` だけが違い、新しいのは `_ENTITY` だけ。import は `re` が増えただけ。`study_manufacturers` の本体は、v3 の 2 行を除けば同一）。H1、H2 の保存の順序などは変えていない。

### license

- ReadyNeuro の code の license は **MIT**（`LICENSE`、`pyproject.toml` の `license = "MIT"`、README の「Code: MIT」）。MIT は、著作権表示と許諾表示を含めることを条件に、複製、改変、再配布を許す。写すことに問題はない。写した箇所の comment に著作権表示を書き、許諾表示の全文を下に残す。

```
MIT License

Copyright (c) 2026 Sophont AI

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

### 同じ出力を返すことの証拠（`research_tests/test_ext1_analysis_v4.py`）

- `test_v4_copy_is_verbatim_from_readyneuro_23ddb77`: v4 の写しの 15 行が、`git show 23ddb77:src/readyneuro/openneuro.py` の 501〜515 行と文字単位で同一（sha256 も一致）。
- `test_v4_parse_bids_name_same_output_as_original_on_every_name`: 元の関数を、`nibabel` のある ReadyNeuro の build の環境（`/data1/test/readyneuro/tools/ext1/readyneuro_venv`。`readyneuro` は 23ddb77 の source を読む）で呼び、v4 の写しと出力を比べた。対象は **10,590 個の名前**（ext1 の取得の一覧 v2 `artifacts/ext1_fetch_manifest_v2.csv` の 9,415 行のすべてのファイル名と directory 名、`study_manufacturers` が作る `.nii.gz → .json` の名前、local の mirror のすべての名前、境界の例 14 個）。**違いは 0**（`None` を返す名前と返さない名前の両方を含む）。
- `test_v4_study_manufacturers_runs_in_this_venv`: `study_manufacturers` を、b31-probe の環境で、合成の小さな mirror（run、被験者、dataset の階層の sidecar、別の task の sidecar）に対して最後まで呼び、BIDS の継承どおりの値を返すこと、`nibabel` が読み込まれないことを確かめた。
- `test_v4_does_not_import_readyneuro`: v4 のどこにも `readyneuro` の import がない。

## 5. 解析の段の import の点検（指示書 F2）

- `scripts/ext1_analyze_import_audit_v1.py` を、解析の環境（`/data1/test/venvs/b31-probe/bin/python`、python 3.14.8）で実行した。`cmd_analyze` からの呼び出しの graph を、v4 の中と、呼ばれる local の module（`b31_posthoc_q5_v1`、`b31_posthoc_set2_v1`、`b31_posthoc_set3_v1`、`b31_probe_lib`）にわたって辿り（42 関数）、関数の中の import を含むすべての import 文（250、うち解析の段で実行されうるもの 66）を実際に import した。
- 結果（`artifacts/ext1_analyze_fix_records/import_audit_v1.json`）: **解析の段で実行されうる import の失敗は 0**。`from X import a` の名前もすべて存在する。
- 失敗するのは、解析の段では呼ばれない関数の中の `torch`、`fmrifm`、`safetensors` だけ（抽出、選択、特徴の関数。これらは `.venv` で動く）。
- 点検の道具そのものの確認: 同じ script を v3 に当てると（`--target=ext1_analysis_v3`、v3 が実行時に足す path を含めて）、12月7日に止まった箇所（`study_manufacturers`、876 行、`readyneuro.openneuro`）を、解析の段の失敗としてただ 1 つ報告する（`import_audit_v1.ext1_analysis_v3.json`）。

## 6. 通しの予行（合成の特徴）

- 道具: `scripts/ext1_analyze_rehearsal_v1.py`（`make-inputs` → `run` → `check`、決定性の確認に `run --repeat` → `compare`）。
- **入力**:
  - 実際のものをそのまま使った: 選択（`artifacts/ext1_results/selection/`。含めた被験者 648人、維持された 9 study、run、K18 の clip）、cohort の表（sex）、fold（解析の code が計算する）、Manufacturer の取得のための ext1 の metadata（raw の mirror の `*_bold.json`）、照合の report（`cmd_analyze` が `all_ok` を読む。写しを予行の場所に置いた）。
  - **合成に差し替えた**（seed 20261208 の乱数。形、dtype、ファイルの配置は本物と同じ）: 13 checkpoint と random-init 5 seed の clip の embedding（shard ごとの `clips/<shard>.npz`、`block_index`、`start_frame`、`end_frame`、`in_K18`、`in_K16`、`mean1024` [K18 ∪ K16 の block 数, 1024] float32。18 model × 648 = 11,664 file）、D2（648 × 18）、Q1_absolute と Q1_normalized（648 × 648）、`subject_order.csv`（`keys` と違う順に並べ、番号の対応を通す）。**実データの embedding と特徴は読んでいない。** 合成の入力の置き場所: `/data1/test/readyneuro/ext1/diag/analyze_rehearsal_v1/synthetic_inputs/`（1.2 GB、`SYNTHETIC_INPUTS_MANIFEST.json`）。
- **経路**: 連鎖と同じ環境（`/data1/test/venvs/b31-probe/bin/python`）、同じ環境変数（`OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 CUDA_VISIBLE_DEVICES=`）、同じ memory の上限の仕組み（`systemd-run --user --scope -p MemoryMax=8G -p MemorySwapMax=0`。上限は解析の段と同じ 8 GiB）。`ext1_analysis_v4` を import し、入力と出力の場所（`EMB`、`EMB_RANDOM`、`FEAT`、`RES`）だけを差し替えて、本番と同じ入口 `ext1_analysis_v4.main(["analyze"])` を呼んだ。その後の code（fold、H1 の 8 process の probe、H2、H3 と `study_manufacturers`、U1、U2、判定、`write_once`、判定の表示）は本番と同じものが動いた。本番との違いは、`ext1_analysis_v4` が `__main__` としてではなく import されて動くことだけ（H1 の process pool が `__main__` から動くことは、12月7日の失敗した試行が H1 と H2 を終えてから H3 で止まったことで確かめられている）。
- **出力**: 予行専用の場所 `/data1/test/readyneuro/ext1/diag/analyze_rehearsal_v1/SYNTHETIC_results/`。結果のファイルは `ext1_results_v1.SYNTHETIC_REHEARSAL.json` に名前を変えた（写しは `artifacts/ext1_analyze_fix_records/rehearsal_v1_outputs/`）。本番の結果の場所（`artifacts/ext1_results/`）には何も書いていない（前後の一覧が同じこと、`ext1_results_v1.json` がないことを予行の中で確かめた）。
- **結果**（`artifacts/ext1_analyze_fix_records/rehearsal_v1.json`）:
  - H1、H2、H3、記述（U1、U2）、判定のすべての段が error なく通り、結果のファイルが書かれた（rc 0）。
  - 結果のファイルに、`CC_instruction_ext1_results_recording_v1.md` の R2 が必要とする項目がすべて入っている（21 項目の確認がすべて OK: 判定の 3 つのラベル、人数、study、study ごとの男女、13 checkpoint・5 seed・D2・Q1 の 2 つの balanced accuracy、random-init の平均、条件 (a)(b)(c) の数、D2 の性別の balanced accuracy と p、13 checkpoint の性別の値、H2 の (a) と (b) の数、H3 の study ごとの Manufacturer・対象・特徴の組ごとの値と p と読み、scale ごとの平均、U1、U2、Q1 と pretrained の性別、`code_tag` が v4）。除外の内訳は、結果のファイルではなく選択の `selection.json` と `excluded.csv` から書く（あることを確認）。
  - **所要時間 151 秒**（`cmd_analyze` の中の計算 147 秒）、**scope の最大の memory 0.91 GiB**（上限 8 GiB。`memory.events` の `max`、`oom`、`oom_kill` はすべて 0）。本番の見積もりを、約 3 分（余裕を見て 10 分以内）、memory ≤ 1 GiB に更新する（12月7日の失敗した試行も、H3 に入るまで 2 分 35 秒だった）。
  - 合成の値による判定のラベル（判定の段が通ることの確認にすぎず、意味はない）: H1 NOT CONFIRMED、H2 NOT CONFIRMED、ASYMMETRY NOT CONFIRMED。
  - H3 の Manufacturer（実際の metadata。model の出力ではない）: Siemens 6 study（ds004665、ds008507、ds008557、ds008579、ds008765、ds009062）、Philips 2 study（ds008844、ds008919）、ds008985 は `UIH`（United Imaging）で、事前登録 E の 3 つのどれにも当たらないため対象外（I6 の規則どおり）。対象は 8 study、2 class。

## 7. 解析の内容は変わらないこと、やり直しても同じ値になること

- v4 の解析の段の code は、`study_manufacturers` が関数を得る方法を除いて v3 と同一（4 の test）。写した関数は、すべての実際のファイル名で元と同じ出力を返す（4）。したがって、同じ入力に対して v3 が計算するはずだった値と同じ値を計算する。
- 入力（選択、抽出の出力、特徴）は、2026-12-07 に連鎖 v2 が code v3 で作ったものを、そのまま使う（連鎖 v3 は、選択、抽出、照合、特徴を実行しない）。v4 で変えたのは解析の段の import だけなので、それらを作り直す理由はない。
- H1 と H2 は、乱数の seed を固定した、決定的な計算である（code 上の根拠）:
  - fold: 外側・内側とも `SHA256(study|subject|sex|ext1-fold-v1 / ext1-inner-v1)` の順で割り当て（`outer_folds`、`inner_folds`）。乱数を使わない。
  - H1 の probe: `b31_probe_lib.make_pipeline`（StandardScaler と `LogisticRegression(solver="lbfgs", random_state=0)`）。lbfgs は乱数を使わず、`random_state` も固定。8 つの process は特徴の組ごとに独立に計算し、結果は名前で集める（並ぶ順に依らない）。各 process は `threadpool_limits(1)` で 1 thread（BLAS の和の順序が変わらない）。
  - H2: 並べ替えは `within_study_perms(..., N_PERM=1000, seed=41005)`（`numpy.random.default_rng(41005)`）。分類は study で均等にした重心の最近傍（乱数なし）。
  - H3（seed 41004）、U1（seed 41001）、U2（hash の順）も同じく決定的。
- 実際に確かめた: 予行を同じ合成の入力で 2 回実行し、結果のファイルを比べた。2 回の結果のファイルは、実行の時刻の欄（`seconds`、`created`）を除いて、すべての値が同一だった（違い 0。`artifacts/ext1_analyze_fix_records/rehearsal_repeat_compare_v1.json`。2 回目の scope の最大 0.91 GiB、150.5 秒）。

## 8. 連鎖 v3（`scripts/ext1_unattended_chain_v3.py`）

- v2 からの変更:
  - 解析の code の path を v4 に、要求する tag を `ext1-analysis-code-freeze-v4` にした。
  - 解析の段だけを実行する: `CHAIN_STATUS.json` で選択、抽出、照合、特徴が `ok` でなければ起動を拒否する（v3 はこれらを実行しない）。解析の段にすでに結果があれば拒否する。
  - 状態のファイルに `code_versions` を記録する（選択、抽出、照合、特徴: 連鎖 v2、code v3、2026-12-07、出力をそのまま使う／解析: 連鎖 v3、code v4）。
  - 連鎖 v2 の解析の失敗した試行（段の記録と停止の記録）を `failed_attempts` に移し、「結果のない失敗した試行」の注記を付ける。元の状態のファイルの写しを `chain/CHAIN_STATUS.before_v3.<時刻>.json` に残す。
  - 帳簿: `chain_version: v3`、log の名前（`ext1_chain_v3.log`、`ext1_analyze_v3.log`。v2 の log はそのまま残る）、scope の説明 `ext1-chain-v3`、lock は `chain_v3.lock` に加えて `chain_v2.lock` も取る（v2 と v3 は同時に動けない）、前の process の確認に連鎖 v2 と解析 v4 を加えた、`--dry-run` に段ごとの「飛ばす／実行する」を表示。
- memory の上限の仕組み（段ごとの scope、`MemoryMax`、`MemorySwapMax=0`、上限は解析 8 GiB）、状態の記録、二重起動の防止、`--limit=` は v2 と同じ。
- test: `research_tests/test_ext1_unattended_chain_v3.py`（16 個、代用の command）。解析だけが v4 で動き完了すること、失敗した試行が移されること、v4 の tag がなければ拒否すること、前の段が `ok` でなければ拒否すること（4 段それぞれ）、結果があれば拒否すること、どちらの lock が持たれていても拒否すること、再び失敗した場合の停止と再開、上限による kill の記録、上限の変更、command に v3 の code が残っていないこと、v2 からの変更が上に挙げた関数だけであること、実際の出力に触れないこと。
- `--dry-run`（実際の状態に対して）: tag を打つ前に実行した（`artifacts/ext1_analyze_fix_records/chain_v3_dryrun_before_tag.txt`）。起動の条件で欠けていたのは `tag ext1-analysis-code-freeze-v4 missing` だけで、選択・抽出・照合・特徴は `[skip: ok in status]`、解析だけが `[RUNS]`（scope の上限 8 GiB、b31-probe、`ext1_analysis_v4.py analyze`）。表示された command に v3 の code は残っていない。dry-run は状態のファイルを変えない（sha256 が前後で同じ `b0ee29a1…1517`）。tag の後の dry-run は `artifacts/ext1_analyze_fix_records/chain_v3_dryrun_after_tag.txt` に残す。

## 9. 既存の検証のやり直し（指示書 F5）

- **既存の test をすべてやり直した**（`artifacts/ext1_analyze_fix_records/tests_v4_rerun.log`。各 file に書かれた環境で、memory の上限 16 GiB の scope の中）:
  - ext1 の test はすべて通った: `test_ext1_analysis.py` 12、`_v2` 18、`_v3` 21、**`_v4` 25（新）**、`test_ext1_unattended_chain.py` 17、`_v2` 28（本物の scope を使う 2 つを含む）、**`_v3` 16（新）**、`test_ext1_v3_cache_release.py` 7、`test_ext1_unseen_feasibility.py` 5、`test_ext1_acquisition.py` 3。
  - b31 の test: 16 file のうち 12 file が通った（`test_b31_causal_design.py` は 23 passed、1 skipped）。失敗は 4 file の 5 件で、すべて、tag と重みがまだなかった時点の前提で書かれた古い test（10 を参照）。v4 とは関係しない。
- **b31 での再現の確認（`EXT1 CODE VALIDATION`）を v4 の code でやり直した**（`artifacts/ext1_code_validation_v4/`、`validation_summary_v4.json`）: **`EXT1 CODE VALIDATION (v4): PASS`**。
  - 選択（run と clip の CSV、`qc_subject` の状態）が凍結済みの b31 と同一。入力 x が 2,582 block すべてで bit 単位で同一、coord が 105人で bit 単位で同一（`validate-select-b31`、.venv、1,149 秒、最大 RSS 4.57 GiB）。
  - D2、Q1_absolute、Q1_normalized が 105人で bit 単位で同一、被験者の順が同一（`validate-features`、.venv）。
  - 性別の pooled の balanced accuracy が 21 の特徴の組で同一（U5a、seed 31005）、study の probe（747h、22373h）の balanced accuracy と正解数が同一（`validate-probe-sex`、b31-probe）。
- すべて通ったので、凍結した（11）。

## 10. 記録しておくこと（作業の中で起きたこと）

- F5 で既存の test をすべてやり直したとき、追跡されている 2 つのファイルが書き直された。
  - `artifacts/b31_13ckpt/summary_v1.json`: `test_b31_13ckpt.py::test_guards_refuse_without_flags` と `test_b31_13ckpt_v2.py` の同名の test が、凍結済みの b31 の script の `summarize` を実際に動かした。これらの test は、tag と重みがまだなかった時点（2026-11-29〜30）の「guard が拒否する」ことを前提に書かれており、tag と重みがそろった今は guard が通るため。
  - `artifacts/b31_synthetic_naive_completeness_record_v1.txt`: `test_b31_causal_design.py::test_completeness_gate_complete_when_erasure_works_and_naive_method_is_chance` は、test 自身が合成データの記録としてこのファイルを書く（設計どおりの動作）。
  - 2 つのファイルは、最後には commit の内容と byte 単位で同一だった（`git hash-object` が HEAD の blob と一致。`git status` に変更なし）。`summary_v1.json` は、v1 の script が一時的に違う内容を書き、続く v2 の test の script が commit と同じ内容を書き戻した。ほかに書かれたファイルはない（2026-12-08 08:05 以降に変わったファイルを、repository と `/data1/test/readyneuro` で確認）。
  - これらの test の失敗（5 件）は、v4 とは関係のない、前提が古くなったことによるもの。test は凍結済みの記録なので変えていない。以後、この 3 つのファイルの test は、書き込みのおそれがあるため、やり直さない。
- `test_ext1_acquisition.py` は、file に書かれた環境（ReadyNeuro の build の環境）に pytest がないため、b31-probe の pytest で実行した（3 passed。tmp_path だけを使う test）。

## 11. 凍結と記録

- commit と tag: `ext1-analysis-code-freeze-v4`、`ext1-unattended-chain-v3`（local。push しない。既存の tag は動かしていない）。
- 時刻の証明: amendment v4 と新しい code の一式の archive の sha256 に、RFC 3161 の時刻認証を付ける（`artifacts/ext1_analyze_fix_external_record_v1.md`）。
- 監査用 zip: `ext1_audit_analyze_fix_v1_<実行日>.zip`（`artifacts/audit/` と `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/`）。

## 12. 事前登録からの逸脱と amendment の一覧への追加（結果のまとめ R2 に入れるもの）

- 2026-12-07 の解析の失敗した試行（結果なし。H1、H2 は memory の中だけで計算され、保存も表示もされていない）。解析の内容は変えていない。
- amendment v4（解析の code v4。`_parse_bids_name` の import を一字一句の写しに替えた）。解析の内容は変えていない。
- 連鎖 v2 から v3 への変更（解析の段だけを実行する）。解析の内容は変えていない。
- 抽出の出力と特徴は v3 の code で作り、解析は v4 の code で行った（v4 は解析の段の import だけを変えたため、作り直していない）。
