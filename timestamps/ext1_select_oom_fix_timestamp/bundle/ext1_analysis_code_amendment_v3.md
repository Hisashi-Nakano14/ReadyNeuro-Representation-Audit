# ext1 解析の code の amendment v3：選択の段で page cache が memory を埋めた問題の修正

- 作成日: 2026-12-07（CC。指示書 `CC_instruction_ext1_select_oom_fix_v1.md`）
- 対象: `scripts/ext1_analysis_v2.py`（tag `ext1-analysis-code-freeze-v2`。**変更していない**）、無人の連鎖 `scripts/ext1_unattended_chain_v1.py`（tag `ext1-unattended-chain-v1`。**変更していない**）
- 修正版: `scripts/ext1_analysis_v3.py`、`scripts/ext1_unattended_chain_v2.py`。test `research_tests/test_ext1_analysis_v3.py`、`research_tests/test_ext1_v3_cache_release.py`、`research_tests/test_ext1_unattended_chain_v2.py`。run plan `artifacts/ext1_run_plan_v4.md`。経緯 `artifacts/ext1_incident_20261204_oom_v1.md`。新しい tag `ext1-analysis-code-freeze-v3`、`ext1-unattended-chain-v2`。既存の tag は動かしていない。
- **ext1 の embedding を作る前の修正です。** 抽出、特徴、解析は、まだ何も行っていません（2026-12-04 の停止は選択の途中で、選択の出力も作られていない）。
- **変えたのは memory の扱いだけです。** 選択の規則、特徴、fold、probe、判定、事前登録は変えていません。前処理の code と規則にも触れていません。

## 1. 原因

- 2026-12-04 00:31、連鎖が v2 の `select` を始め、00:50 に `systemd-oomd` がデスクトップの session ごと止めました（`artifacts/ext1_incident_20261204_oom_v1.md`）。
- 選択は、被験者ごとに shard を全部読みます（frozen の `b31_primary_v1.qc_subject` が、すべての run を decode して frame 数を数える）。読み込みは kernel の page cache を通り、v2 は読み終えた shard の cache を解放しません。
- ext1 の 648 個の shard は合計 **391 GB** で、memory（251 GB）より大きい。選択は毎秒約 124 MB で読み、19 分で約 143 GB を読んだ時点で、page cache が空きを使い切り（00:30 の 88.7 GB → 00:50 の 221.2 GB）、kernel の直接の回収と memory の圧力（10 秒平均 47.9%）が起き、`systemd-oomd`（`user@1001.service` を圧力 50%・20 秒で監視）が kill しました。
- **process 自体の memory（RSS）は増えていません**（2 節の実測で人数によらず約 3.5 GiB。sar でも、page cache を除く使用中の memory は PC 全体で約 12 GB のまま、swap も 0.74 GB のまま）。指示書の「251 GB と swap を使い切った」は、page cache を含めた見かけの値で、確保された memory と swap が尽きたのではありません。

### test と b31 での再現が見落とした理由

- b31 の 105 人の shard は 59 GB、pilot は 5 人で、どちらも memory より十分に小さく、cache が残っても空きがなくなりませんでした。見積もり（2〜4 GB）は process の RSS についてだけ考え、page cache を考えていませんでした。
- synthetic の test は小さなファイルしか読まず、cache の量を見ていません。memory の上限つきで走らせた実測もありませんでした（上限の cgroup は page cache も数えるので、上限つきで測っていれば、b31 でも scope の memory が 59 GB 近くまで増えることが見えたはず）。

## 2. 実測（D2。`scripts/ext1_select_memory_probe_v1.py`、出力 `/data1/test/readyneuro/ext1/diag/select_memory_v1/`）

- 条件: 上限つきの scope（`systemd-run --user --scope -p MemoryMax=32G -p MemorySwapMax=0`）、8 thread、測る shard の cache を先に解放（ファイルが cache にない状態）。被験者は ext1 の前処理済みの 648 人から、study ごとの順番で 1 人ずつ取る（5 ⊂ 10 ⊂ 20、9 study を含む）。`largest` は、648 個の shard の中で最も大きい run（`ds008765__YA034` の `func_them_6`、values 246 MB）を持つ被験者 1 人。

| code | 人数 | shard（GB） | 読んだ量（GB） | 終了時に cache に残った shard（GB） | 最大の RSS（GiB） | scope の最大（GiB、cache を含む） | 所要時間（秒） | 1 人あたり（秒） |
|---|---|---|---|---|---|---|---|---|
| v2 | 5 | 3.03 | 3.03 | **3.03** | 3.46 | 6.04 | 25.3 | 5.1 |
| v2 | 10 | 5.53 | 5.53 | **5.53** | 3.47 | 6.34 | 44.7 | 4.5 |
| v2 | 20 | 11.44 | 11.44 | **11.44** | 3.46 | 11.92 | 91.5 | 4.6 |
| v3 | 5 | 3.03 | 3.03 | 0.00 | 3.49 | 4.65 | 25.3 | 5.1 |
| v3 | 10 | 5.53 | 5.53 | 0.00 | 3.46 | 4.62 | 44.6 | 4.5 |
| v3 | 20 | 11.44 | 11.44 | 0.00 | 3.46 | 4.62 | 90.7 | 4.5 |
| v3 | largest 1 | 1.55 | 1.55 | 0.00 | 3.53 | 7.20 * | 13.8 | 13.8 |

\* `largest` の scope の値は、648 個の tar の header を読んで最大の run を探した分の cache（2.4 GiB）を含む。

- 速さは、shard の量に比例して毎秒 120〜126 MB。
- **648 人での見積もり**: 読む量 391 GB → 所要時間 約 53 分（391 GB ÷ 124 MB/s）。最大の RSS 約 3.5 GiB（最大の run の被験者を含めて測った）。v2 の scope の memory（cache を含む）は、読んだ量だけ増えて 391 GB に達しようとする → 251 GB の memory を超える。v3 は 4.6 GiB ＋ 読んでいる 1 つの shard の分（最大 1.55 GB）で、**約 6.2 GiB 以下**。
- **12 月 4 日との整合**: 19 分（1,154 秒）× 124 MB/s ≈ 143 GB。12 月 7 日に cache に残っていた shard（選択の順で最初の 342 人分の全部と ds008765 の 37.9 GB。合計 約 143 GB）と、sar の page cache の増え方（133 GB）に合います。process の RSS は 3.5 GiB 程度で、sar の「page cache を除く使用中 約 12 GB」と矛盾しません。

## 3. 修正（`scripts/ext1_analysis_v3.py`。v2 の写しに、次の変更だけを加えた）

1. `release_file_cache(path)`: `posix_fadvise(POSIX_FADV_DONTNEED)` で、ファイルの clean な page cache を捨てる。ファイルと、後で読む内容は変わらない（次に読むときは disk から読む）。
2. `ShardCacheRelease`（context manager）: 有効な間、`ShardReader.sample_stream(url)` を呼ぶたびに、**その前に読んだ shard の cache を解放**してから、元の `sample_stream` を**そのまま**呼ぶ。抜けるときに残りを解放し、元の method に戻す（例外のときも）。cache に残るのは、いま読んでいる 1 つの shard だけになる。samples は元のものと同一。
3. 使う場所: 選択（`select_subjects`）、抽出（`run_model` の中で凍結済みの wrapper を呼ぶ間）、特徴（`compute_features` の中で凍結済みの generator を回す間）。3 つとも凍結済みの関数を変えずに呼ぶ。
4. 選択の loop を `select_subjects()` に切り出した（v2 と同じ呼び出しを同じ順で。b31 の確認で同じ code を通すため）。25 人ごとに進み具合と最大の RSS を log に出す（出力のファイルは v2 と同じ）。
5. 新しい subcommand `validate-select-b31`（b31 の 105 人で、選択と入力を凍結済みの記録と比べる。書くのは `artifacts/ext1_code_validation_v3/` だけ）。
6. 抽出の guard が要求する code の tag を `ext1-analysis-code-freeze-v3` に変えた。b31 での確認の出力先を `artifacts/ext1_code_validation_v3/` にした。
- v2 から変わった top-level の関数は `cmd_select`、`run_model`、`compute_features`、`main` だけで、新しいのは上の 5 つ（test `test_v3_changes_only_memory_handling_against_v2` が AST で確かめる）。

## 4. 結果が変わらないことの証拠（D3 の検証）

| 項目 | 結果 |
|---|---|
| b31 の 105 人：v3 の選択（run 105 行、K18 1,890 行、K16 1,680 行）と `qc_subject` の出力が凍結済みの記録と一致 | **一致**（差 0。`artifacts/ext1_code_validation_v3/select_b31_v1.json`） |
| b31 の 105 人：抽出に入る入力 `x`（全 2,582 block）が、凍結済みの pilot の抽出の `input_sha256` と bit 単位で一致 | **2,582 / 2,582** |
| b31 の 105 人：`coord` と K=18 の `x` が、凍結済みの D2 の入力の経路（cache の解放なし）と bit 単位で一致 | **105 / 105**、**105 / 105** |
| ext1 の 20 人：v2 と v3 の選択の出力（4 つの CSV と `selection.json`（作成時刻を除く））が bit 単位で一致 | **一致**（5 人、10 人でも一致） |
| ext1 の 5、10、20 人：v3 の最大の memory が人数によらずほぼ一定 | RSS 3.46〜3.49 GiB、scope 4.62〜4.65 GiB |
| 既存の test と b31 での再現（`EXT1 CODE VALIDATION`）のやり直し | **すべて通った**（下の 4.1） |

### 4.1 既存の test と EXT1 CODE VALIDATION（v3 でやり直し、2026-12-07）

- test（すべて pass）: `test_ext1_analysis.py` 12、`test_ext1_analysis_v2.py` 18、**`test_ext1_analysis_v3.py` 21**（v2 の 18 件を v3 に移したもの + 新しい 3 件：抽出が cache の解放の中で動くこと、検証の出力先、v2 からの変更が memory の扱いの関数だけであること）、**`test_ext1_v3_cache_release.py` 7**（.venv。本物の `ShardReader` と合成の tar で：samples が解放の有無で同一、前の shard が次を開くときに解放され残りは抜けるときに解放、例外でも元に戻る、remote の url は解放しない、`select_subjects` が v2 と同じ loop で解放の中で `qc_subject` を呼ぶ、特徴の generator が解放の中で回る）、`test_ext1_unattended_chain.py` 17、**`test_ext1_unattended_chain_v2.py` 28**、`test_ext1_acquisition.py` 3、`test_ext1_unseen_feasibility.py` 5。
- b31 での再現（`artifacts/ext1_code_validation_v3/`、すべて上限 32 GiB・swap なしの scope の中）:

| 項目 | 結果 | 所要時間 / 最大の RSS |
|---|---|---|
| 選択と入力（`validate-select-b31`、上の 4 の 3 行） | **PASS** | 18 分 17 秒 / 4.56 GiB |
| D2 の特徴（105 人）bit 単位 | **一致** | 8 分 5 秒 / 4.35 GiB（特徴の段、cache の解放 105 / 105） |
| Q1 absolute、Q1 normalized bit 単位、被験者の順序 | **一致** | 同上 |
| sex の識別（21 の特徴の組、U5a、seed 31005） | **すべて一致** | 1 分 5 秒 / 0.14 GiB |
| study の probe 747h（BA 0.9429、99 正解）、22373h（0.8952、94 正解） | **一致** | 同上 |

- 判定: **EXT1 CODE VALIDATION (v3): PASS**（`artifacts/ext1_code_validation_v3/validation_summary_v3.json`）。

## 5. ほかの段の memory（D3.5。`scripts/ext1_stage_memory_probe_v1.py`、出力 `/data1/test/readyneuro/ext1/diag/stage_memory_v1/`）

| 段 | shard を読むか | 根拠 | 648 人での最大の見積もり | 時間の見積もり |
|---|---|---|---|---|
| 選択 | 全部（391 GB） | 2 節の実測 | RSS 3.5 GiB、scope 6.2 GiB 以下 | 約 53 分 |
| 抽出（part ごと） | 選んだ run まで（model ごとに読み直す） | **host の memory の実測は pilot と GPU の確認の記録にない**（記録は時間 5 人 28 秒と VRAM 1.47 GiB だけ）。GPU の job は起動できないので測っていない。見積もり: shard の decode は選択と同じ（最大の run で 3.5 GiB）＋ torch / CUDA の host 側と重み（1.2 GB）で RSS 8〜10 GiB。ほかに page cache: 重み 1.2 GB × 9 model、出力 約 5 GB（b31 の出力 92 MB / 105 人 / model から） | 約 25 GiB 以下（cache を含む） | 9 model × 約 650 人 × 4.8〜5.6 秒 ≈ **約 8〜9 時間** |
| 照合 | 読まない（出力を 1 file ずつ） | code を読んだ（保持するのは sha256 の文字列と検査の結果だけ）。出力 約 10 GB が cache に入る | 約 11 GiB 以下（cache を含む） | 約 15 分 |
| 特徴 | 選んだ run まで | ext1 の 5、10、20 人で実測（scope の cache は 0）：RSS 2.66、2.74、3.55 GiB、1 人 4.1 秒。RSS は人数ではなく、含まれる最大の run で決まる（b31 の 105 人で 4.35 GiB） | 約 6 GiB 以下 | 約 45 分 |
| 解析と判定 | 読まない | 合成データ（648 人、9 study、21 の特徴の組：1024 次元 × 18、18 次元、648 次元 × 2）で v3 の関数を実測：H1 の probe 8 本を 8 process で同時、H2、H3、U1（置換 50 回）、U2 → scope の最大 0.89 GiB。study の分かれ方を強くしても弱くしても同じ | 約 4 GiB 以下（実データの読み込みの余裕を含む） | 計算は合成で約 5 分（置換 1,000 回に換算）。読み込みを含めて 30 分以下 |

- 同じ問題（読んだ shard の cache が残る）は、**抽出と特徴にもありました**（どちらも shard を読む）。抽出は 18 model が shard を読み直すので、読む量は選択より多い。同じ方針（`ShardCacheRelease`）で直しました（3 節の 3）。照合と解析は shard を読みません。
- 抽出の速さ: v2 でも、391 GB の shard は memory に収まらないので、model の間で cache が再利用されることはほとんどなかった（順に読む量が cache より大きいと、古いものから追い出される）。cache の解放で抽出が遅くなることはないと考えます。

## 6. 書きかけの出力（D3.6）

- 12 月 4 日の選択の書きかけの出力はありません（`artifacts/ext1_results/selection/` は作られていない）。連鎖 v2 は、それでも念のため、終わっていない段の書きかけの出力（選択の folder、特徴の folder）があれば、時刻つきの名前に移してから始めます（test あり）。
- 2026-12-07 の測定の出力は、本番と別の場所（`/data1/test/readyneuro/ext1/diag/`）だけに書きました。測定で ext1 の 20 人の選択（run と clip の選択）と特徴の配列の形を見ましたが、特徴の値は保存しておらず、embedding と解析の結果は作っていません。

## 7. 連鎖 v2

- `scripts/ext1_unattended_chain_v2.py`（v1 は残す）。各段を `systemd-run --user --scope -p MemoryMax=<上限> -p MemorySwapMax=0` の中で動かし、上限を超えた段の process だけが kernel に kill され、連鎖は `stopped` と理由を記録して終わる（抽出の part も、上限を超えた場合はやり直さない）。詳細と段ごとの上限は run plan v4。
- 害のない test: 上限 1 GiB の scope の中で 2 GiB を確保する script は kill され（終了コード 137 / -9、journal に `oom-kill`）、呼び出した側は生きていて失敗を検出した。512 MiB では正常に終わった（2026-12-07、`research_tests/test_ext1_unattended_chain_v2.py` の 2 つの test でも、連鎖を通して同じことを確かめる）。
- 段ごとの上限（GiB、swap なし）: 選択 12、抽出 48（part ごと。2 part 同時で 96）、照合 24、特徴 12、解析 8。5 節の見積もり（page cache を含む）の約 2 倍。同時に動く段の合計の最大は 96 GiB（≤ 180）。抽出の host の memory は実測がないので、上限を超えた場合は、その part だけが止まり、連鎖は `stopped` で終わる（再開のときに `--limit=extract=<GiB>` で上げられる）。
- 古い状態: `CHAIN_STATUS.json` の `status: running`（12 月 4 日のまま）を、v2 は「中断」と扱い、結果のない段（選択）を最初からやり直す。前処理の待機と記録の段は済んだものとして飛ばす。元の状態のファイルは写しを `/data1/test/readyneuro/ext1/chain/` に残す。
- 2026-12-07 の時点の `Linger` は `yes`（`loginctl show-user test -p Linger`）。連鎖は起動のたびに記録する。

## 8. 判断せずに残した点

- 抽出の host の memory は測っていない（GPU の job は起動しないため）。上限 48 GiB は見積もりからで、初めの model の数人で確かめられるのは本人の起動の後です。
- 12 月 4 日の kill で、圧力が 50% を超えた正確な値と、oomd がどの unit を選んだ理由は、system 側の oomd の log（権限がない）がないので確認していません。sar の 10 秒平均の最大 47.86% は、00:50:20 の時点の値です。
