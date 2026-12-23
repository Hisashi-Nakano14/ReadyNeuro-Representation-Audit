# ext1 結果のまとめ v1

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext1_results_recording_v1.md` の R2。指示書 `CC_instruction_ext1_analyze_fix_v1.md` の G2 の追加を含む）
- 出典: `artifacts/ext1_results/ext1_results_v1.json`（連鎖 v3、解析の code `ext1-analysis-code-freeze-v4`、2026-12-08 08:48:02 作成）。この文書の数値は、保存された数値の写しと、その差だけです（`scripts/ext1_results_summary_v1.py` → `artifacts/ext1_results_summary_v1.json`）。解析は再実行していません。
- 事前登録: `artifacts/ext1_prereg_plan_v1.md`（tag `ext1-prereg-freeze-v1`）。

## 1. 判定

| | ラベル |
|---|---|
| **H1** | **H1 NOT CONFIRMED** |
| **H2** | **H2 CONFIRMED** |
| **非対称** | **ASYMMETRY NOT CONFIRMED** |

- 規則は事前登録の E のとおりです（閾値 0.095238、0.60、0.05、0.05、浮動小数の許容 1e-12。解釈 I6）。
- 条件ごとの数（13 checkpoint 中）: H1 (a) **0**、(b) **13**、(c) **13**。H2 (a) **満たす**、(b) **13**。
- 保存された数値に事前登録の規則を当て直したラベル（`scripts/ext1_results_label_check_v1.py`。解析の code の判定の関数は使っていない）は、`CHAIN_COMPLETE.json` と結果のファイルのラベルと一致しました（`artifacts/ext1_results/label_check_v1.json`）。

## 2. cohort

- 事前登録の対象（10 study の適格者）: **681人**。ds007544 は事前登録の A で対象外（ds008557 と参加者が重なる可能性、公開日が境界上）。
- 除外: **33人**。すべて ds008942（33人全員）。理由は `no preprocessed shard`。前処理の builder の規則（fMRI が解剖画像の脳の 60% 以上を覆うこと）で、全員の唯一の rest の run が除かれました（7T の海馬の slab、z 方向 33.6 mm。被覆率 29.0〜45.4%）。事前登録で決めた規則 (ii)（データ側の性質）に当たります（`artifacts/ext1_ds008942_preprocess_failure_v1.md`）。
- 選択（K = 18）での除外: 0人。
- **含めた被験者: 648人**。**維持された study: 9**（女性 5人以上、男性 5人以上。中止の規則の 8 以上を満たし `EXT1 = PROCEED`）。

| study | 女性 | 男性 | 計 |
|---|---|---|---|
| ds004665 | 32 | 22 | 54 |
| ds008507 | 10 | 9 | 19 |
| ds008557 | 20 | 20 | 40 |
| ds008579 | 139 | 90 | 229 |
| ds008765 | 38 | 37 | 75 |
| ds008844 | 20 | 11 | 31 |
| ds008919 | 28 | 24 | 52 |
| ds008985 | 58 | 48 | 106 |
| ds009062 | 26 | 16 | 42 |
| 計 | 371 | 277 | 648 |

## 3. H1 の数値（study の識別、OOF の balanced accuracy、9 study、648人）

| 特徴の組 | balanced accuracy |
|---|---|
| random-init seed 101 | 0.9246 |
| random-init seed 202 | 0.8956 |
| random-init seed 303 | 0.8960 |
| random-init seed 404 | 0.9289 |
| random-init seed 505 | 0.9019 |
| **random-init の 5 seed の平均** | **0.9094** |
| D2 | 0.6948 |
| Q1 (i) 絶対座標 | 0.6364 |
| Q1 (ii) 相対座標 | 0.5782 |

| checkpoint | BA | − random-init の平均 | pretrained の方が高い seed（5 中） | (a) | − D2 | (b) | − Q1 の高い方 | (c) |
|---|---|---|---|---|---|---|---|---|
| readyneuro-747h/seed42 | 0.9958 | +0.0864 | 5 | × | +0.3010 | ○ | +0.3593 | ○ |
| readyneuro-747h/seed43 | 0.9968 | +0.0874 | 5 | × | +0.3020 | ○ | +0.3604 | ○ |
| readyneuro-1520h/seed42 | 0.9990 | +0.0896 | 5 | × | +0.3042 | ○ | +0.3625 | ○ |
| readyneuro-1520h/seed43 | 1.0000 | +0.0906 | 5 | × | +0.3052 | ○ | +0.3636 | ○ |
| readyneuro-2984h/seed42 | 0.9990 | +0.0896 | 5 | × | +0.3042 | ○ | +0.3625 | ○ |
| readyneuro-2984h/seed43 | 1.0000 | +0.0906 | 5 | × | +0.3052 | ○ | +0.3636 | ○ |
| readyneuro-5919h/seed42 | 1.0000 | +0.0906 | 5 | × | +0.3052 | ○ | +0.3636 | ○ |
| readyneuro-5919h/seed43 | 0.9990 | +0.0896 | 5 | × | +0.3042 | ○ | +0.3625 | ○ |
| readyneuro-11837h/seed42 | 0.9990 | +0.0896 | 5 | × | +0.3042 | ○ | +0.3625 | ○ |
| readyneuro-11837h/seed43 | 1.0000 | +0.0906 | 5 | × | +0.3052 | ○ | +0.3636 | ○ |
| readyneuro-22373h/seed42 | 1.0000 | +0.0906 | 5 | × | +0.3052 | ○ | +0.3636 | ○ |
| readyneuro-22373h/seed43 | 0.9990 | +0.0896 | 5 | × | +0.3042 | ○ | +0.3625 | ○ |
| readyneuro-22373h/seed44 | 0.9990 | +0.0896 | 5 | × | +0.3042 | ○ | +0.3625 | ○ |

- 条件を満たした checkpoint の数（13 中）: **(a) 0**（差 ≥ 0.095238 かつ 4 seed 以上で高い）、**(b) 13**、**(c) 13**。H1 は 3 つすべてで 7 以上を要するので `H1 NOT CONFIRMED`。

## 4. H2 の数値（性別、study を 1 つずつ除く交差検証、study で均等にした重心の最近傍、あわせた balanced accuracy、study の中での並べ替え 1,000 回、seed 41005）

- **D2: balanced accuracy 0.7712、p = 0.001** → 条件 (a)（≥ 0.60 かつ p ≤ 0.05）を**満たす**。

| checkpoint | 性別の BA | p | − D2 | (b)（差 < 0.05） |
|---|---|---|---|---|
| readyneuro-747h/seed42 | 0.7802 | 0.001 | +0.0090 | ○ |
| readyneuro-747h/seed43 | 0.7807 | 0.001 | +0.0095 | ○ |
| readyneuro-1520h/seed42 | 0.7865 | 0.001 | +0.0152 | ○ |
| readyneuro-1520h/seed43 | 0.7870 | 0.001 | +0.0157 | ○ |
| readyneuro-2984h/seed42 | 0.7950 | 0.001 | +0.0238 | ○ |
| readyneuro-2984h/seed43 | 0.7905 | 0.001 | +0.0193 | ○ |
| readyneuro-5919h/seed42 | 0.7960 | 0.001 | +0.0247 | ○ |
| readyneuro-5919h/seed43 | 0.7914 | 0.001 | +0.0202 | ○ |
| readyneuro-11837h/seed42 | 0.8054 | 0.001 | +0.0342 | ○ |
| readyneuro-11837h/seed43 | 0.8027 | 0.001 | +0.0315 | ○ |
| readyneuro-22373h/seed42 | 0.7977 | 0.001 | +0.0265 | ○ |
| readyneuro-22373h/seed43 | 0.7937 | 0.001 | +0.0225 | ○ |
| readyneuro-22373h/seed44 | 0.7784 | 0.001 | +0.0071 | ○ |

- 条件 (b) を満たした checkpoint の数: **13（13 中）**。(a) と (b) を満たすので `H2 CONFIRMED`。

## 5. H3 と記述（事前登録に書かれた項目。記述であり、確認の主張はしない）

### H3（未知の study での Manufacturer の識別、study 単位の並べ替え 1,000 回、seed 41004）

- Manufacturer（各 study の最初の含めた被験者の rest の BOLD の sidecar、E の正規化）: Siemens 6 study（ds004665、ds008507、ds008557、ds008579、ds008765、ds009062）、Philips 2 study（ds008844、ds008919）。ds008985 は `UIH` で 3 つのどれにも当たらないため対象外（I6）。対象は 8 study、542人、2 class。
- p ≤ 0.05（`manufacturer decodable in unseen studies`）の特徴の組: **なし**（21 の組すべてで p > 0.05）。

| 特徴の組 | H3 の BA | p |
|---|---|---|
| 13 checkpoint | 0.5447〜0.6362 | 0.340〜0.587 |
| random-init 5 seed | 0.1630〜0.2208 | 0.917 |
| D2 | 0.4781 | 0.626 |
| Q1 (i) 絶対座標 | 0.3459 | 0.942 |
| Q1 (ii) 相対座標 | 0.4591 | 0.684 |

（組ごとの値は `artifacts/ext1_results_summary_v1.json` の `5_H3_and_descriptive.H3_per_feature_set`。）

### 13 checkpoint の値と、公開 checkpoint の学習時間ごとの seed 平均（study の識別の BA）

| 学習時間（h） | 747 | 1520 | 2984 | 5919 | 11837 | 22373 |
|---|---|---|---|---|---|---|
| seed 平均 | 0.9963 | 0.9995 | 0.9995 | 0.9995 | 0.9995 | 0.9993 |

（13 個の値は 3 の表。傾向の検定はしていない。事前登録 F。）

### 少数例での識別（U2、study の識別、m = 各 study から使う人数）と study が特徴のばらつきに占める割合（U1）

| 特徴の組 | U2 m=1 | m=2 | m=3 | m=4 | U1 R²_study |
|---|---|---|---|---|---|
| 13 checkpoint（範囲） | 0.9130〜0.9549 | 0.9508〜0.9832 | 0.9697〜0.9880 | 0.9764〜0.9916 | 0.4706〜0.5496 |
| random-init 5 seed（範囲） | 0.4444〜0.5174 | 0.5516〜0.6094 | 0.6066〜0.6853 | 0.6575〜0.7139 | 0.2162〜0.2291 |
| D2 | 0.3433 | 0.4320 | 0.4257 | 0.4344 | 0.2083 |
| Q1 (i) 絶対座標 | 0.1980 | 0.2264 | 0.2466 | 0.2872 | 0.0758 |
| Q1 (ii) 相対座標 | 0.1769 | 0.1631 | 0.2100 | 0.2467 | 0.0507 |

（U1 の構造がない場合の期待値 0.0124。組ごとの値は json。）

### 性別の識別（Q1 の (i) と (ii)、pretrained、random-init。H2 と同じ方法）

| 特徴の組 | 性別の BA | p |
|---|---|---|
| Q1 (i) 絶対座標 | 0.7744 | 0.001 |
| Q1 (ii) 相対座標 | 0.6489 | 0.001 |
| pretrained 13 checkpoint | 0.7784〜0.8054 | すべて 0.001 |
| random-init 5 seed | 0.5490〜0.5688 | 0.001〜0.012 |

## 6. 事前登録からの逸脱と amendment の一覧

| 項目 | 内容 | 解析の内容を変えたか |
|---|---|---|
| すべての run の取得 | R3 の run ごとの処理の独立性の確認が `RUN INDEPENDENCE: FAIL`（BOLD の mask を被験者のすべての run から作るため）。事前登録の B（「R3 が通った場合に限る」）に沿って、取得を限定せず、builder の規則（最大 20 run）ですべての run を取得した（本人の判断 2026-12-01。`artifacts/ext1_acquisition_decision_v1.md`。amendment ではない） | 変えていない（B の定めのとおり） |
| 解析の code v2（amendment v1） | 抽出の GPU の確認の修正（凍結済みの pilot の main の GPU の確認に、選んだ GPU を渡す）。`artifacts/ext1_analysis_code_amendment_v1.md` | 変えていない |
| 解析の code v3（amendment v3） | 選択、抽出、特徴の段で、読んだ shard の page cache を解放する。`artifacts/ext1_analysis_code_amendment_v3.md`（b31 で bit 単位に同一を確認） | 変えていない |
| 連鎖 v1 → v2、2026-12-04 の停止、選択のやり直し | 2026-12-04、連鎖 v1 の選択が shard の page cache で memory を埋め、`systemd-oomd` がデスクトップの session ごと止めた（選択の出力はなし）。連鎖 v2（段ごとの memory の上限）で、選択を最初からやり直した（2026-12-07）。`artifacts/ext1_incident_20261204_oom_v1.md` | 変えていない |
| 抽出のやり直し | なし（part 0、part 1 とも 1 回目で rc 0。移された log もなし） | — |
| memory の測定のための事前の確認 | 2026-12-07、memory の測定のために、ext1 の 20人の選択（run と clip）と特徴の配列の形を見た。特徴の値は保存しておらず、embedding と解析の結果は作っていない | 変えていない |
| 2026-12-07 の解析の失敗した試行 | 解析の段が `ModuleNotFoundError: No module named 'nibabel'` で止まった（20:07:45〜20:10:20）。H1 と H2 は memory の中で計算されたが、保存も表示もされておらず、値は誰も見ていない。本人の判断（2026-12-08）で「結果のない失敗した試行」とし、事前登録 G の「各1回」には数えない | 変えていない |
| amendment v4（解析の code v4） | H3 の Manufacturer の取得で使う `_parse_bids_name` を、`readyneuro.openneuro` の import から、ReadyNeuro 23ddb77 の一字一句の写しに替えた（10,590 の名前で元と同じ出力）。`artifacts/ext1_analysis_code_amendment_v4.md` | 変えていない |
| 連鎖 v2 → v3 | 解析の段だけを実行する連鎖。失敗した試行を `failed_attempts` に記録。`artifacts/ext1_run_plan_v5.md` | 変えていない |
| code の版の組み合わせ | 抽出の出力と特徴は v3 の code（連鎖 v2、2026-12-07）で作り、解析は v4 の code（連鎖 v3、2026-12-08）で行った。v4 は解析の段の import だけを変えたため、作り直していない | 変えていない |
| 予行での metadata の確認 | 2026-12-08、合成の特徴での予行で、H3 の入力である study ごとの Manufacturer（実際の metadata。model の出力ではない）を見た | 変えていない |

## 7. 限界（すでに記録されているもの）

- 前処理は、公開されている入力を bit 単位では再現しない（pilot の判定は `PASS (functional)`）。
- 対象は、学習に使われていない study であって、未知の施設ではない。
- study ごとの人数に偏りがある（19人〜229人）。
- Manufacturer は、各 study の最初の含めた被験者の値である。
- study は 9 つである。
- model は 1 系列である。

## 8. 所見（判定とは分けて書く。判定の根拠にはしない）

- H1 の条件 (a) は、13 checkpoint のすべてで「5 seed 中 4 以上で pretrained の方が高い」を満たしたが（13 個とも 5 seed すべてより高い）、random-init の平均との差は +0.0864〜+0.0906 で、閾値 0.095238 に届かなかった。random-init の 5 seed の study の識別の balanced accuracy は 0.8956〜0.9289 で、pretrained の値（0.9958〜1.0000）との差の上限は 1 − 0.9094 = 0.0906 だった。
- H3 では、random-init の 5 seed の balanced accuracy（0.1630〜0.2208）が、2 class の偶然の水準（0.5）より低かった。
- 公開 checkpoint の間で、study の識別の balanced accuracy は 0.9958〜1.0000、性別の balanced accuracy は 0.7784〜0.8054 だった。
