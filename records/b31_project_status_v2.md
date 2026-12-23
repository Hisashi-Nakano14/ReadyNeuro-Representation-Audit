# b31 研究の状態の記録（v2）

- 作成日: 2026-11-30
- 根拠: `CC_instruction_b31_reextract_qc_and_status_v1.md`（E1-4）
- 起点: commit `b5b2b9a`（tag `b31-decodability-13ckpt-results-v1`）
- v1（`b31_project_status_v1.md`、commit `c074b84`）からの変更: 3 章の未了の事項（再抽出の QC が完了）、4 章と 6 章に今回の tag と zip を追加。v1 は変更せずに残しています。
- この文書は、既存の artifact の内容を転記したものです。新しい解釈は加えていません。

## 1. 各 arm の位置づけ

| arm | 状態 | 根拠の artifact |
|---|---|---|
| causal arm | **`NO-GO_THIS_DESIGN / CLOSED`** | `b31_causal_stopgo_closeout_v1.md`（記録上のラベル `Causal arm: NO-GO_THIS_DESIGN`。「現在の b31 での男女同数の design は再開しません」）、`b31_decodability_13ckpt_freeze_amendment_v1.md`（`NO-GO_THIS_DESIGN / CLOSED`） |
| ReadyNeuro の中での alternative sex-balanced causal cohort | **`HOLD`** | `b31_decodability_13ckpt_freeze_amendment_v1.md`（「男女同数の cohort を組める母集団がなかった」）、`b31_alternative_pool_feasibility_v1.md`（記録上のラベル `Alternative causal cohort exploration: metadata-only GO / real analysis HOLD`） |
| 13-checkpoint decodability descriptive arm | **実行済み**。結果は tag `b31-decodability-13ckpt-results-v1`（commit `b5b2b9a`） | `b31_decodability_13ckpt_results_summary_v1.md` |
| scale についての主張 | **`public checkpoint comparison` に限定** | `b31_decodability_13ckpt_freeze_amendment_v1.md`（scale-claim gate が未達のため。「pretraining の scale によって変化する」という主張はしない）、`b31_decodability_13ckpt_plan_v2.md` |
| A 単独の論文化 | 規則による判定は **`MANUSCRIPT CANDIDATE — requires scientific review`**（自動的に論文化 GO ではない） | `b31_decodability_13ckpt_results_summary_v1.md` の 6 章、`artifacts/b31_13ckpt/baseline_judgement_v1.json` |

13-checkpoint decodability の結果のうち、規則による判定（`b31_decodability_13ckpt_results_summary_v1.md` からの転記）:

- checkpoint 間の差: `D` = 0.041270、`r` = 0.028571 → `checkpoint differences not resolved at this sample size`
- D4: 13 checkpoint のうち 13 が `materially above random-init baseline`。simple-statistics は 13 とも `simple statistics below pretrained; not interpreted`
- known-person-disjoint sensitivity: 主要な結果との明確な矛盾なし（数値の基準は事前に決めていない）

その他の記録済みの判定（転記）:

- 105 人の cohort での downstream target（sex、age）: sex **FAIL**、age **FAIL**（`b31_target_feasibility_closeout_v1.md`、tag `b31-target-feasibility-v1`）
- study-decoding pilot v1（2 checkpoint、事前登録、1 回だけの実行）: tag `b31-probe-results-v1`（`b31_probe_results_summary_v1.md`）

## 2. 本人の判断（2026-11-30）

- 13 checkpoint の結果を**短い技術報告**としてまとめる。
- あわせて、**記録として凍結する**。
- scale に沿った傾向を確かめる追加の研究（holdout の拡張）は**行わない**。

## 3. 未了の事項

- **再抽出による同等性の QC**: **完了**（2026-11-30）。判定は `RE-EXTRACTION EQUIVALENCE: PASS (bitwise)`（1,686 / 1,686 の配列が bit 単位で一致）。`b31_reextract_equivalence_qc_v1.md`、tag `b31-reextract-equivalence-qc-v1`。
- 未了の事項は、この QC についてはありません。
- （`CC_instruction_b31_evening_chain_v1.md` により、続けて `CC_instruction_b31_posthoc_set2_v1.md` を実行します。その状態はこの文書には含めていません。）

## 4. tag の一覧（すべて local。push していない）

| tag | commit | 日付 | 内容（tag の message） |
|---|---|---|---|
| `b31-primary-v1-pre-model-freeze` | `2512762` | 2026-11-27 | b31 primary v1: state before any model output (raw/run/clip freeze) |
| `b31-representation-probe-plan-v1` | `09ab6bb` | 2026-11-27 | b31 representation + probe plan v1, pre-registered before model output |
| `b31-embedding-extraction-v1` | `b3a9917` | 2026-11-27 | b31 embeddings extracted and QC'd; no probe performance computed |
| `b31-probe-results-v1` | `49fbf6a` | 2026-11-27 | b31 study-decoding pilot v1 results frozen (pre-registered, single run) |
| `b31-target-feasibility-v1` | `c829696` | 2026-11-27 | b31 105-subject target feasibility closed (sex FAIL, age FAIL); post hoc addendum |
| `b31-decodability-13ckpt-freeze-v1` | `8f1eb6a` | 2026-11-30 | 13-checkpoint decodability plan/config v2 frozen (amendment v1) |
| `b31-posthoc-baseline-freeze-v1` | `8f1eb6a` | 2026-11-30 | post-hoc baseline plan/config v2 frozen (amendment v1) |
| `b31-posthoc-baseline-freeze-v2` | `dbd04d3` | 2026-11-30 | post-hoc baseline freeze v2: D1 JSON fix in a new file (amendment v2) |
| `b31-decodability-13ckpt-results-v1` | `b5b2b9a` | 2026-11-30 | b31 13-checkpoint decodability results v1 (S3 v2) |
| `b31-reextract-equivalence-qc-v1` | この版の commit | 2026-11-30 | b31 re-extraction equivalence QC v1: PASS (bitwise) |

## 5. b31 の commit の一覧（branch `research/readyneuro-domain-audit`）

| commit | 内容 |
|---|---|
| `2512762` | b31 primary v1: pre-model freeze (audits, raw/run/clip freeze) |
| `09ab6bb` | b31 representation + probe plan v1 (pre-registration, no model output) |
| `b3a9917` | b31 embedding extraction v1 (before any probe performance) |
| `47d9420` | b31 probe runner v1 with descriptive verdict rule (committed before running) |
| `49fbf6a` | b31 study-decoding pilot v1 results (pre-registered, single run) |
| `c829696` | b31 target feasibility close-out, post hoc McNemar addendum |
| `7019fca` | Add next-stage causal design instruction v2 (before cohort tabulation) |
| `e4cba38` | b31 next-stage causal design v2: overlap scan, cohort NO-GO, plans, code, tests |
| `5d55305` | b31 next-stage addendum v2: environment record, number ledger, design simulation |
| `a8a9164` | b31 next-stage addendum 2 v2: inventory, exposure, cost, methods facts, licenses |
| `6c597cb` | b31: close causal arm (NO-GO_THIS_DESIGN); prepare 13-checkpoint decodability |
| `8f1eb6a` | b31 13-checkpoint decodability: amendment v1 applied (freeze candidate) |
| `15e4168` | b31: record D1 attempt after freeze (failed at JSON serialisation; not fixed) |
| `dbd04d3` | b31 post-hoc baseline: D1 JSON fix (new file), random-init QC, run plan v3 |
| `487af05` | b31 post-hoc baseline D1 result (run once after tag b31-posthoc-baseline-freeze-v2) |
| `b5b2b9a` | b31: 13-checkpoint decodability results (S3 v2) |
| `c074b84` | b31: re-extraction equivalence QC script/tests and project status v1 (E1) |
| この版の commit | b31: re-extraction equivalence QC result PASS (bitwise) and project status v2 (E3) |

## 6. 監査用 zip の一覧（`artifacts/audit/` と `~/Desktop/` の両方にあり、sha256 は一致）

| zip | sha256 |
|---|---|
| `b31_audit_nextstage_causal_design_v2_20261127.zip` | `6b2085d8bd206e1a386d9bfe9c4fbe1b6e9f8daacb558dc615f5b53973efed7d` |
| `b31_audit_nextstage_causal_design_v2_addendum_v2_20261127.zip` | `ef4e067972fc3aad9280426eef4f10295d7da4f086afe01c0920065bfec31722` |
| `b31_audit_nextstage_causal_design_v2_addendum2_v2_20261127.zip` | `8e9c6deb1d0d736985f53d72456a95c4177bdf345fa6890a7979c3e1ee8e5aad` |
| `b31_audit_decodability_13ckpt_prep_v2_20261130.zip` | `aa169cdcbef20a2a7391342383431b0da6b46381f6417247f02c5377b061696d` |
| `b31_audit_decodability_13ckpt_freeze_v2_20261130.zip` | `c16eccdb9a65915152df888d13f0059b22ece71ebd15167cf485019c388df382` |
| `b31_audit_d1_fix_v1_20261130.zip` | `5d979335202c6c111443298ab865d656ed7f986c1a49e0ae35e58396bc9aef09` |
| `b31_audit_decodability_13ckpt_results_v1_20261130.zip` | `0676c3f72bc8f39bb8ce223908862229766f0e803de46cfe126168260cebbbda` |
| `b31_audit_reextract_qc_v1_20261130.zip` | この文書を含む zip のため、sha256 は報告に記載 |

`artifacts/audit/` は git では追跡していません（これまでと同じ扱い）。
