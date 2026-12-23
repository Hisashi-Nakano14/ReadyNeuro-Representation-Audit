# DEVIATIONS_INDEX：逸脱・訂正・再実行・事故の一覧（b31 / ext1 / EXT2）

- 作成：2026-12-21（CC）。指示書 `CC_instruction_ext2_paper_bundle_v1.md` 3.4。
- 作り方：既存の md の記録を、CC の sub-agent が読み、表の草稿を作った。草稿とは別の CC の sub-agent が、77 行のすべてについて、出どころの file と章を開き、行の内容がそこに書かれていることを確かめた（列「照合」。済 = 確かめた、未 = 確かめられなかった）。CC も一部の行を照らし合わせた。
- 出どころの path は repo の `artifacts/` の下。bundle の中では `key_files/reports/`、`key_files/plans/`、`key_files/records/` の下の同じ名前の file。
- 「種類」の欄は、草稿を作るときに付けた分類であり、記録そのものの言葉ではない場合がある。
- 対象: `/home/test/CortexMAE-ReadyNeuro/artifacts/` の最上位にある `b31_*.md`、`ext1_*.md`、`ext2_*.md`。`CC_instruction_*.md` は出どころに含めていない。
- `*/bundle/` と `*_timestamp/` の下にある写しは、内容が重複するので一覧に入れていない。
- 日付は記録に書かれた日付、それがなければ記録の作成日。

| # | 日付 | 区分 | 種類 | 内容 | 出どころ | 照合 | 備考 |
|---|---|---|---|---|---|---|---|
| 1 | 2026-11-27 | b31 | 記録なし | 事前登録した pooling、fold、C の grid、classifier、metric は変更していない（記録されている逸脱は 0 件） | `b31_methods_fact_sheet_v1.md`「10. 事前登録からの逸脱」10.2 | 済 |  |
| 2 | 2026-11-27 | b31 | 再実行 | bootstrap の分布を保存するために、`lib.paired_bootstrap` と同じ loop を再実行し、結果の一致を確認した | `b31_methods_fact_sheet_v1.md`「10. 事前登録からの逸脱」10.3 | 済 |  |
| 3 | 2026-11-27 | b31 | 事故 | CC が前のターンで起動した待機ループ（`pgrep -f` が自分自身に一致し続け、終わらない状態）を停止した | `b31_cc_design_decisions_v1.md` 表の #1 | 済 |  |
| 4 | 2026-11-30 | b31 | 訂正 | 準備段階の指示書から変更した（正の向きのラベルを廃止、A 単独の論文化の規則 (a)/(b) を廃止して置き換え）。版を上げた新しい file に反映し、古い版は残した | `b31_decodability_13ckpt_freeze_amendment_v1.md`「1.3」「1.5」 | 済 |  |
| 5 | 2026-11-30 | b31 | 事故 | freeze の tag の後に D1 を 1 回実行したところ、JSON の書き出しで TypeError になった（出力 file はなく、D1 の結果は誰も見ていない） | `b31_posthoc_baseline_freeze_amendment_v2.md`「経緯」「原因」 | 済 |  |
| 6 | 2026-11-30 | b31 | 訂正 | D1 専用の新しい file `scripts/b31_baseline_d1_v2.py`（`missing_pattern` の key を文字列にする）と新しい tag `b31-posthoc-baseline-freeze-v2` を作った。凍結済みの `baseline-d1` は使わない | `b31_posthoc_baseline_freeze_amendment_v2.md`「修正の内容」 | 済 |  |
| 7 | 2026-11-30 | b31 | 事故 | test をやり直した際、凍結済みの test の guard の確認が失敗し、`summarize` が実際に実行されて `summary_v1.json` ができた。意図しない出力として削除した | `b31_posthoc_baseline_freeze_amendment_v2.md`「今回の作業中に起きたこと（報告）」 | 済 |  |
| 8 | 2026-11-30 | b31 | 逸脱 | 実行の順番を J3 → J2 に変えた（run plan v3 で事前に決めた変更） | `b31_decodability_13ckpt_results_summary_v1.md`「8.2 その他」、`b31_decodability_13ckpt_run_plan_v3.md` 冒頭 | 済 |  |
| 9 | 2026-11-30 | b31 | 再実行 | 照合 script の `--pretrained-only` を本人が 2 回実行し（12:43、12:47）、2 回目で 1 回目の check ごとの記録が上書きされた。その後、読み取り専用で照合し直し、11 個すべて ok だった（12:50、15:27） | `b31_decodability_13ckpt_results_summary_v1.md`「8.1 照合の経緯」 | 済 |  |
| 10 | 2026-11-30 | b31 | 逸脱 | J4 は、run plan v3 のコマンドから照合の部分を除いて起動した | `b31_decodability_13ckpt_results_summary_v1.md`「8.1 照合の経緯」 | 済 |  |
| 11 | 2026-11-30 | b31 | 記録なし | 解析の再実行なし（probe、permutation、D2〜D4、要約、known-person-disjoint は各 1 回）。仕様、閾値、規則の変更なし | `b31_decodability_13ckpt_results_summary_v1.md`「8.2 その他」 | 済 |  |
| 12 | 2026-11-30 | b31 | 訂正 | CC の操作の誤りで、tag `b31-posthoc-set2-freeze-v1` が 2 回、plan を含まない commit `aa0bf75` に打たれた。削除して `2a4377e` に打ち直した（Q2〜Q4 の計算は正しい tag の後） | `b31_posthoc_set2_results_v1.md`「仕様からの逸脱と再実行」、`b31_posthoc_set2_plan_v1.md`「記録: freeze の tag の打ち直し」 | 済 |  |
| 13 | 2026-11-30 | b31 | 逸脱 | 指示書の文言の具体化（1-NN の同順位、Q3 の missing と期待の分母、Q4 の期待値、順位の向き、置換の実装）を、計算の前に plan に書いて凍結した | `b31_posthoc_set2_results_v1.md`「仕様からの逸脱と再実行」 | 済 |  |
| 14 | 2026-11-30 | b31 | 逸脱 | `scripts/b31_posthoc_q5_prepare_v1.py list`（metadata のみ）を、その script を commit する前に 1 回実行した（16:17 頃） | `b31_posthoc_set2_results_v1.md`「仕様からの逸脱と再実行」 | 済 |  |
| 15 | 2026-11-30 | b31 | 逸脱 | Q1 の入力の構造について、ラベルを使わない確認を 1 回実行した（16:53）。probe と study ごとの集計はしていない | `b31_posthoc_set2_results_v1.md`「仕様からの逸脱と再実行」 | 済 |  |
| 16 | 2026-11-30 | b31 | 記録なし | 再実行なし（Q2a、Q2b、Q3、Q4 は各 1 回） | `b31_posthoc_set2_results_v1.md`「仕様からの逸脱と再実行」 | 済 |  |
| 17 | 2026-12-01 | b31 | 訂正 | Q5 の raw の照合の合否の条件（`endswith("match")`）の不具合で FAIL（0 / 96）になった。合否の条件だけを直した新しい script `b31_posthoc_q5_raw_verify_v2.py` を作った（embedding を作る前） | `b31_posthoc_q5_amendment_v1.md`「1. 不具合の内容」「4. 修正」、`b31_posthoc_q5_results_v1.md`「8. 逸脱と再実行」 | 済 |  |
| 18 | 2026-12-01 | b31 | 再実行 | 照合を v2 で 1 回やり直し、PASS（96 / 96）だった（09:48）。v1 の report は時刻つきの名前で残した | `b31_posthoc_q5_amendment_v1.md`「5. 結果」 | 済 |  |
| 19 | 2026-12-01 | b31 | 逸脱 | 判定に「d_i が負の被験者が 3 つ以上の study にまたがる」条件を加えた（判定を厳しくする方向、embedding を作る前）。新しい tag `b31-posthoc-q5-freeze-v2` | `b31_posthoc_q5_amendment_v2.md`「1. 追加する条件」、`b31_posthoc_q5_results_v1.md`「8. 逸脱と再実行」 | 済 |  |
| 20 | 2026-12-01 | b31 | 記録なし | 再実行なし（`verify-new` と probe v2 を各 1 回） | `b31_posthoc_q5_results_v1.md`「8. 逸脱と再実行」 | 済 |  |
| 21 | 2026-12-01 | b31 | 記録なし | 仕様からの逸脱なし、再実行なし、tag の誤りなし | `b31_posthoc_q1_q5prep_report_v1.md`「逸脱と再実行」 | 済 |  |
| 22 | 2026-12-01 | b31 | 記録なし | 仕様からの逸脱なし、再実行なし | `b31_posthoc_q1_results_v1.md`「5. 逸脱と再実行」 | 済 |  |
| 23 | 2026-12-01 | b31 | 記録なし | なし（1 回だけ実行） | `b31_posthoc_q4_supplement_v1.md`「逸脱と再実行」 | 済 |  |
| 24 | 2026-12-01 | b31 | 記録なし | 逸脱なし、再実行なし | `b31_posthoc_set3_results_v1.md`「5. 仕様からの逸脱と再実行」 | 済 |  |
| 25 | 2026-12-01 | b31 | 記録なし | 逸脱なし、再実行なし | `b31_posthoc_set3_u5b_results_v1.md`「6. 仕様からの逸脱と再実行」 | 済 |  |
| 26 | 2026-12-01 | ext1 | 逸脱 | 条件 2 の実装を、API の実際（`dataTypes` の field がなく、値が小文字）に合わせて変えた（判定を緩める方向、集計の前） | `ext1_unseen_feasibility_result_v1.md`「7. 基準からの逸脱」D1 | 済 |  |
| 27 | 2026-12-01 | ext1 | 逸脱 | 予備の選別は使わず（26 study の見落としがあったため）、条件 2 を満たす 252 の study すべての一覧を取得した | `ext1_unseen_feasibility_result_v1.md`「7. 基準からの逸脱」 | 済 |  |
| 28 | 2026-12-01 | ext1 | 再実行 | 集計（`tabulate`）を 1 回やり直した。code の誤りで older の理由がすべて `reason unknown` だったため。最初の出力は `superseded/` に残し、変わったのは `older_reason` の列（24 行）だけ | `ext1_unseen_feasibility_result_v1.md`「7. 基準からの逸脱」 | 済 |  |
| 29 | 2026-12-01 | ext1 | 再実行 | pipeline pilot の入力の作成は 3 回起動した。最初の 2 回は環境の設定の誤り（license の環境変数の未設定、FreeSurfer の wrapper の `--cleanenv`）で、shard は 1 つも作られていない | `ext1_pipeline_environment_v1.md`「6. P2 と P3 の記録」P3 | 済 |  |
| 30 | 2026-12-01 | ext1 | 逸脱 | R3 が `RUN INDEPENDENCE: FAIL` だったので、事前登録 B のとおり取得を限定せず、すべての run を取得した（本人の判断。amendment ではない） | `ext1_results_summary_v1.md`「6. 事前登録からの逸脱と amendment の一覧」、`ext1_acquisition_decision_v1.md` | 済 |  |
| 31 | 2026-12-02 | ext1 | 逸脱 | GPU の間の同等性の確認を、`CUDA_DEVICE_ORDER=PCI_BUS_ID` のもとで GPU 0 と GPU 1 の両方で行い、run plan の判定の規則を置き換えた（code は変えていない） | `ext1_run_plan_note_gpu_check_v1.md`（全体） | 済 |  |
| 32 | 2026-12-02 | ext1 | 事故 | GPU 0 で `gpu-check` を起動したところ、凍結済みの `main()` の GPU の確認で `rc=1` になった（出力の folder は作られていない） | `ext1_analysis_code_amendment_v1.md`「1. 不具合の内容」 | 済 |  |
| 33 | 2026-12-02 | ext1 | 訂正 | 解析の code v2（amendment v1）で抽出の GPU の扱いを直し、b31 での再現の確認をやり直した（すべて一致）。新しい tag `ext1-analysis-code-freeze-v2` | `ext1_analysis_code_amendment_v1.md`「4. 修正」「5. test と b31 での再現の確認（やり直し）」、`ext1_results_summary_v1.md`「6.」 | 済 |  |
| 34 | 2026-12-04 | ext1 | 事故 | 00:50:41、連鎖 v1 の選択の途中で、systemd-oomd がターミナルの scope と利用者の service 一式を kill した（page cache の増加。選択の出力はなく、失ったのは待ち時間だけ） | `ext1_incident_20261204_oom_v1.md`（全体）、`ext1_results_summary_v1.md`「6.」 | 済 |  |
| 35 | 2026-12-07 | ext1 | 事故 | ds008942 の 33 人全員が、前処理の最後の段（fMRI の被覆率 60% 未満）で失敗した（自動のやり直し 1 回の後も）。規則 (ii) に当たり、事前登録のとおり除いて進む | `ext1_ds008942_preprocess_failure_v1.md`（全体） | 済 |  |
| 36 | 2026-12-07 | ext1 | 訂正 | 解析の code v3（amendment v3）と連鎖 v2：選択、抽出、特徴の段で読んだ shard の page cache を解放し、段ごとに memory の上限を付けた。run plan v4 が v3 を置き換えた | `ext1_analysis_code_amendment_v3.md` 冒頭、`ext1_run_plan_v4.md` 冒頭、`ext1_results_summary_v1.md`「6.」 | 済 |  |
| 37 | 2026-12-07 | ext1 | 訂正 | OOM の修正の指示書の前提（process の memory を使い切った）は事実と違っていた。停止の仕組みの正しい経緯は incident の記録にある | `ext1_user_approvals_20261207_v1.md`「1. 2026-12-07 の了承」 | 済 |  |
| 38 | 2026-12-07 | ext1 | 再実行 | 連鎖 v2 で、選択を最初からやり直した | `ext1_results_summary_v1.md`「6.」 | 済 |  |
| 39 | 2026-12-07 | ext1 | 逸脱 | memory の測定のために、ext1 の 20 人の選択（run と clip）と特徴の配列の形を見た（特徴の値は保存せず、embedding と解析の結果は作っていない） | `ext1_results_summary_v1.md`「6.」 | 済 |  |
| 40 | 2026-12-07 | ext1 | 事故 | 連鎖 v2 の解析の段が `ModuleNotFoundError: No module named 'nibabel'` で止まった（20:07:45〜20:10:20、rc 1、`stopped_at_stage: analyze`）。H1、H2 は保存も表示もされていない。本人の判断（2026-12-08）で「結果のない失敗した試行」とし、「各1回」には数えない | `ext1_analysis_code_amendment_v4.md`「1. 12月7日の解析の経緯」、`ext1_run_plan_v5.md` 冒頭、`ext1_results_summary_v1.md`「6.」 | 済 |  |
| 41 | 2026-12-08 | ext1 | 訂正 | 解析の code v4（amendment v4）：`_parse_bids_name` を、`readyneuro.openneuro` の import から ReadyNeuro 23ddb77 の一字一句の写しに替えた（解析の内容は変えていない） | `ext1_analysis_code_amendment_v4.md`「12. 事前登録からの逸脱と amendment の一覧への追加」、`ext1_results_summary_v1.md`「6.」 | 済 |  |
| 42 | 2026-12-08 | ext1 | 再実行 | 連鎖 v3 で解析の段だけをやり直した。失敗した試行は `failed_attempts` に記録し、やり直しの 1 回を解析の実行とした | `ext1_run_plan_v5.md` 冒頭、`ext1_results_summary_v1.md`「6.」 | 済 |  |
| 43 | 2026-12-08 | ext1 | 逸脱 | 抽出の出力と特徴は v3 の code（連鎖 v2）で作り、解析は v4 の code（連鎖 v3）で行った（作り直していない） | `ext1_results_summary_v1.md`「6.」、`ext1_analysis_code_amendment_v4.md`「12.」 | 済 |  |
| 44 | 2026-12-08 | ext1 | 逸脱 | 合成の特徴での予行で、H3 の入力である study ごとの Manufacturer（実際の metadata）を見た | `ext1_results_summary_v1.md`「6.」 | 済 |  |
| 45 | 2026-12-08 | ext1 | 記録なし | 抽出のやり直し：なし（part 0、part 1 とも 1 回目で rc 0） | `ext1_results_summary_v1.md`「6.」 | 済 |  |
| 46 | 2026-12-08 | ext1 | 訂正 | H1 の基準 (a) の閾値 0.095238 を、random-init の値で決まる到達可能な上限（0.0906）と照らし合わせていなかった（「F の設計の誤り」）。判定は変えない | `ext1_postresult_notes_v1.md`「1. H1 の基準 (a) の閾値の由来」 | 済 |  |
| 47 | 2026-12-08 | EXT2 | 逸脱 | `ext1_unattended_chain_v3.py --help` を実行し、起動を拒否する 1 行が ext1 の連鎖 v3 の log に追記された（何も起動していない） | `ext2_feasibility_report_v1.md`「12. 指示からの逸脱」1 | 済 |  |
| 48 | 2026-12-08 | EXT2 | 逸脱 | P4 の確認で shard の bundle の json を表示した際、1 人の年齢と性別が端末に出た（保存、結合、集計はしていない） | `ext2_feasibility_report_v1.md`「12. 指示からの逸脱」2 | 済 |  |
| 49 | 2026-12-08 | EXT2 | 逸脱 | A6 で、build の段も合成データで通した（指示は dry-run まで） | `ext2_pilot_prep_report_v1.md`「8. 指示からの逸脱と注記」1 | 済 |  |
| 50 | 2026-12-08 | EXT2 | 再実行 | rehearsal を 2 回通した（1 回目は `all_ok = False`、rehearsal 側の点検の不備 2 点）。間に pilot の code を 2 点直し、1 回目の記録は上書きした | `ext2_pilot_prep_report_v1.md`「8. 指示からの逸脱と注記」2 | 済 |  |
| 51 | 2026-12-08 | EXT2 | 訂正 | ext1 の前処理の並列数を 10 から 12 に訂正した（feasibility の報告は tag で固定のため書き換えず、見積もりの記録に書いた） | `ext2_pilot_prep_report_v1.md`「8. 指示からの逸脱と注記」3 | 済 |  |
| 52 | 2026-12-08 | EXT2 | 逸脱 | `research_tests/ext2_synthetic_v1.py` を tag `ext2-builder-patch-v1` の後に変えた。A4 の test は再実行していない | `ext2_pilot_prep_report_v1.md`「8. 指示からの逸脱と注記」4 | 済 |  |
| 53 | 2026-12-08 | EXT2 | 訂正 | 起動前の修正：K1 の基準の穴（4 人以上一致しない場合の扱い、「変更後 対 変更前の再実行」の直接の比較がない）を直し、基準、定義、script を v2 にした（pilot は未起動） | `ext2_pilot_prep_report_v2.md` 冒頭・「3. v1 から変えた点」、`ext2_pilot_criteria_v2.md` 冒頭 | 済 |  |
| 54 | 2026-12-08 | EXT2 | 逸脱 | v1 のコマンドは使わない（v1 の script は残すが使わない） | `ext2_pilot_prep_report_v2.md`「5. 起動コマンドと予想時間」、`ext2_pilot_run_plan_v2.md` 冒頭 | 済 |  |
| 55 | 2026-12-08 | EXT2 | 再実行 | A4 の単体 test（T1〜T5）を HEAD `bee4727` で再実行し、5/5 PASS。準備の報告 v1 の逸脱 4 は閉じた | `ext2_pilot_prep_report_v2.md`「4. D4:test と rehearsal」 | 済 |  |
| 56 | 2026-12-08 | EXT2 | 逸脱 | D1-2 の結果は、指示書の前提と一部違う（定義 v1 の 1-2 に扱いが書かれていた）。修正は指示どおり v2 として行った | `ext2_pilot_prep_report_v2.md`「6. 指示からの逸脱と注記」1 | 済 |  |
| 57 | 2026-12-08 | EXT2 | 逸脱 | builder 側の script も v2 として新しく作った（`ext2_pilot_build_v2.py`） | `ext2_pilot_prep_report_v2.md`「6. 指示からの逸脱と注記」2 | 済 |  |
| 58 | 2026-12-08 | EXT2 | 逸脱 | D4 で、K1 の test に加えて、全段の rehearsal も v2 の script で行った | `ext2_pilot_prep_report_v2.md`「6. 指示からの逸脱と注記」3 | 済 |  |
| 59 | 2026-12-08 | EXT2 | 逸脱 | 定義 v2 の「値」の解釈を CC が決め、定義の文書に書いて tag と時刻の証明の前に固定した | `ext2_pilot_prep_report_v2.md`「6. 指示からの逸脱と注記」4 | 済 |  |
| 60 | 2026-12-08 | EXT2 | 訂正 | 定義 v2 の注記の文（「builder の変更より前に commit する」）を、commit の前に事実に合わせて直した | `ext2_pilot_prep_report_v2.md`「6. 指示からの逸脱と注記」5 | 済 |  |
| 61 | 2026-12-08 | EXT2 | 逸脱 | 重ね合わせ画像を 1 枚（ds008985__9059）だけ開き、描画されていることを確かめた（見え方の評価はしていない） | `ext2_pilot_report_v1.md`「9. 指示からの逸脱」1 | 済 |  |
| 62 | 2026-12-08 | EXT2 | 逸脱 | zip に、B5 の一覧に加えて判定の根拠の json 3 種類を入れた | `ext2_pilot_report_v1.md`「9. 指示からの逸脱」2 | 済 |  |
| 63 | 2026-12-08 | EXT2 | 逸脱 | cohort の元を探す際に `selection.json` を表示し、study ごとの性別の人数の集計が端末に出た（保存、結合、利用はしていない） | `ext2_build_affine_prep_report_v1.md`「8. 指示からの逸脱と解釈」1 | 済 |  |
| 64 | 2026-12-08 | EXT2 | 逸脱 | 指示の解釈 9 件を記録した（再試行の時期、変換の写し方、再起動のときの空きの点検、起動時の点検、止まった後の再起動、canary の E1、失敗の 33 人、QC の coverage と Dice、作りかけの出力） | `ext2_build_affine_prep_report_v1.md`「8. 指示からの逸脱と解釈」2〜10 | 済 |  |
| 65 | 2026-12-08 | EXT2 | 再実行 | rehearsal の 1 回目が `all_ok = False` だったので、合格条件を直して通し直した | `ext2_build_affine_prep_report_v1.md`「8. 指示からの逸脱と解釈」11 | 済 |  |
| 66 | 2026-12-08 | EXT2 | 逸脱 | 追加の質問（Q11）を作業の途中で本人から受け、同じ file に加えた（指示書の Q1〜Q10 の範囲外） | `ext2_analysis_plan_facts_v1.md`「逸脱と注意」1 | 済 |  |
| 67 | 2026-12-08 | EXT2 | 逸脱 | grep で以前の報告の行が画面に出て、study ごとの適格者の F と M の人数（集計）が表示された（label の file は開いていない） | `ext2_analysis_plan_facts_v1.md`「逸脱と注意」2 | 済 |  |
| 68 | 2026-12-08 | EXT2 | 逸脱 | 注意として記録：`nvidia-smi` の照会 1 回、取得済みの cache の読み取り、pilot v2 の記録の読み取り、実行した script の範囲 | `ext2_analysis_plan_facts_v1.md`「逸脱と注意」3〜6 | 済 |  |
| 69 | 2026-12-09 | EXT2 | 訂正 | ds007857 の取得の script v1 が T1w と `rest_plain` だけを取っていた誤り（ext1 の取得の一覧 v1 の規則を写した）。v1 は実行せず、v2 の規則で作り直した | `ext2_notes_20261209_v1.md`「1.」、`ext2_ds007857_download_plan_v2.md`「0. v1 を使わないこと」 | 済 |  |
| 70 | 2026-12-09 | EXT2 | 訂正 | `extract_A` の見積もりの誤り（剛体の shard の実測を使った）。約 12.8 時間を約 17.0〜17.4 時間に、build の後の合計を約 19 時間から約 23〜25 時間に直した（code と起動の命令は変えていない） | `ext2_notes_20261209_v1.md`「2.」、`ext2_chain_run_plan_v2.md`（見積もりの訂正） | 済 |  |
| 71 | 2026-12-09 | EXT2 | 訂正 | 12/8 の報告で「私のものではない」と書いた失敗した scope は、CC 自身が動かしたものだった（2026-12-07 07:56:16、memory の上限の確認で、意図どおりの oom-kill） | `ext2_notes_20261209_v1.md`「3.」 | 済 |  |
| 72 | 2026-12-09 | EXT2 | 訂正 | 12/9 の朝の報告の「約 4.7 人 / 時間、12-14 ごろ」は誤りだった。build の終わりの見込みは 2026-12-11 の 15 時 20 分〜17 時ごろ | `ext2_notes_20261209_v1.md`「6. J4」 | 済 |  |
| 73 | 2026-12-09 | EXT2 | 訂正 | 前の報告（ds の chain v1）の 9 章の 5「E2 は A だけに定義がある」と、`select_eligibility.json` の R の注記は不正確だった。動きは変わらないので code は直さない | `ext2_notes_20261209_v2.md`「2. 前の報告の不正確な文言」 | 済 |  |
| 74 | 2026-12-09 | EXT2 | 訂正 | ds の chain v1 の rehearsal で並列の bug（`importlib` の遅延読み込みで `AttributeError`）を見つけ、tag `ext2-ds007857-chain-v1` の前に直した | `ext2_notes_20261209_v2.md`「4. 並列の bug」 | 済 |  |
| 75 | 2026-12-09 | EXT2 | 記録なし | 逸脱：なし | `ext2_smoke_report_v1.md`「6. 逸脱」 | 済 |  |
| 76 | 2026-12-21 | EXT2 | 記録なし | 手順からの逸脱：なし | `ext2_results_report_v1.md`「13. 手順からの逸脱」 | 済 |  |
| 77 | 2026-12-21 | EXT2 | 記録なし | 手順からの逸脱：なし | `ext2_ds007857_results_report_v1.md`「8. 手順からの逸脱」 | 済 |  |

## 確かめた file（逸脱の記載なし、または『なし』）

- 『なし』と書かれていたもの（表に「記録なし」の行として入れた）: `b31_posthoc_q1_q5prep_report_v1.md`、`b31_posthoc_q1_results_v1.md`、`b31_posthoc_q4_supplement_v1.md`、`b31_posthoc_set3_results_v1.md`、`b31_posthoc_set3_u5b_results_v1.md`、`ext2_smoke_report_v1.md`、`ext2_results_report_v1.md`、`ext2_ds007857_results_report_v1.md`
- 検索語に当たったが、一覧に入れる記載がなかったもの（計画の中の手順、方法の説明、条件の文、ほかの行と同じ事柄など）: `b31_probe_results_summary_v1.md`、`b31_embedding_extraction_summary_v1.md`、`b31_evaluation_feasibility_summary.md`、`b31_task_control_summary.md`、`b31_causal_reliance_design_draft_v1.md`、`b31_posthoc_q1_spec_v1.md`、`b31_posthoc_set3_plan_v1.md`、`b31_reextract_equivalence_qc_v1.md`、`ext1_prereg_plan_v1.md`、`ext1_pipeline_feasibility_v1.md`、`ext1_pipeline_pilot_result_v1.md`、`ext1_run_independence_check_v1.md`、`ext1_run_plan_v1.md`、`ext1_run_plan_v2.md`、`ext1_run_plan_v3.md`、`ext1_unattended_chain_note_v1.md`、`ext2_pilot_criteria_v1.md`、`ext2_pilot_metric_definitions_v2.md`、`ext2_build_affine_run_plan_v1.md`、`ext2_chain_run_plan_v1.md`、`ext2_smoke_criteria_v1.md`、`ext2_results_recording_plan_v1.md`、`ext2_analysis_plan_v3_amendment1.md`、`ext2_postresult_notes_v1.md`、`ext2_ds007857_geo_dense_check_v1.md`
- そのほかの `b31_*.md`、`ext1_*.md`、`ext2_*.md` は、検索語（逸脱、訂正、再実行、事故、OOM、停止、erratum、superseded、誤り、incident）に当たらなかった。

## 草稿の作成のときに、入れるかどうか迷った行と、入れなかった候補

表の行の扱いは変えていない。読む人が確かめられるように、ここに並べる。

入れたが、入れるべきか迷った行：
- #3（b31 の cc_design_decisions #1、CC が自分の待機の loop を止めた。「事故」とした）
- #4（b31 13ckpt の freeze amendment v1。freeze の前の、指示からの変更。「訂正」とした）
- #15（set2、Q1 の入力の構造の確認を 1 回。逸脱の章にあるが、逸脱かどうかは明らかでない）
- #35（ds008942 の 33 人の前処理の失敗。「事故」としたが、記録は data の側の原因としている）
- #11、#16、#20、#45（実際の項目もある章の、「再実行なし」の行）
- #64、#68（「解釈」と「注意」の小項目を 1 行にまとめた）

入れなかった候補：
- `pretraining_membership_summary.md`（前提が誤っていた check の FAIL と訂正。file 名が b31_ / ext1_ / ext2_ で始まらないので対象の外にした）
- b31 Q5 計画 v2 の C1 の修正（Q5 の結果は、amendment v1、v2 のほかに逸脱なしとしている）
- `b31_reextract_equivalence_qc_v1.md`（計画した再抽出の QC。記録は「再実行」と呼んでいない）
- b31 13ckpt の 8.2（抽出が見積もりより速かった。実行計画 v2 で GPU 並列の command を外した）
- `b31_baseline_decisions_for_review_v1.md` の #21（置き換えた設計の決定）と、target feasibility の closeout（前の勧めを置き換えた）
- `ext2_analysis_plan_v3_amendment1.md`（実装の前に 2 点を足したもの。訂正ではない）
- EXT2 feasibility の 11 章の注記（後の commit で埋めた章）
- EXT2 notes v1 の 4（分散 0 の問題 3 件。code は変えないと決めた）
- EXT2 pilot prep v1 の 8 の 5〜6、prep v2 の 6 の 6（注記）
- EXT2 結果後の覚え書きの 2（F の見込みが外れた点）

この表は、既存の記録の写しの索引であり、新しい判断を含まない。
