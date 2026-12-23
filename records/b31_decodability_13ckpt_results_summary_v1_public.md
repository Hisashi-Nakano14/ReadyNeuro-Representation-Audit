# 13 checkpoint の decodability：結果のまとめ（v1）

- 作成日: 2026-11-30
- 根拠: `CC_instruction_b31_13ckpt_S3_v2.md`（S3 v1 を置き換えたもの。どちらも `artifacts/` に写しがあります）
- 対象: ReadyNeuro b31 holdout（subject-disjoint, study-overlapping holdout）、primary cohort b31_primary_v1（21 study × 5 人 = 105 人）、公開されている ReadyNeuro の 13 checkpoint（HF `medarc/CortexMAE-ReadyNeuro`、revision `42a31cfb…`）
- 凍結済みの仕様: `b31_decodability_13ckpt_config_v2.yaml` / `_plan_v2.md`、`b31_decodability_posthoc_baseline_config_v2.yaml` / `_plan_v2.md`、`b31_decodability_13ckpt_freeze_amendment_v1.md`、`b31_posthoc_baseline_freeze_amendment_v2.md`、`b31_decodability_13ckpt_run_plan_v3.md`
- 位置づけ: 公開 checkpoint の間での study の decodability の記述です。causal reliance、scanner の効果、site の効果としては解釈しません。D1〜D4 は、pilot の結果を見た後に追加した post-hoc descriptive baselines です。

---

## 1. 照合と QC（数値の結果より先に記載）

### 1.1 状態確認（S3 §1）

- branch `research/readyneuro-domain-audit`、HEAD `487af05`（S3 の作業開始時点）。
- tag はすべて元の commit を指しています: `b31-decodability-13ckpt-freeze-v1` と `b31-posthoc-baseline-freeze-v1` → `8f1eb6a`、`b31-posthoc-baseline-freeze-v2` → `dbd04d3`。それ以外の b31 の tag も動いていません。
- J1〜J5 と D2〜D4 が使う 13 ファイル: sha256 がすべて freeze の tag の時点と同一（`git diff` も 0）。
- 解析用の process と tmux のセッションは残っていませんでした。GPU を使っている process もありませんでした。

### 1.2 job の実行記録（本人がターミナルで実行）

| job | 時刻（2026-11-30） | 結果 |
|---|---|---|
| J1 重みの download と照合 | 〜09:08 | 11 行すべて `OK`（sha256、tensor 数 196、step、config blob）。`artifacts/test_logs/b31_13ckpt_weights_verification_v1.json` |
| J3 random-init 5 seed | 10:15〜11:01 | 5 seed とも `ran (rc=0)`、`weights_loaded: false`、1 seed あたり 526〜555 秒 |
| J5 D2 | 10:29〜10:36 | `artifacts/b31_baseline_d2_v1.json` |
| J2 11 checkpoint の抽出 | 11:01〜12:42 | 11 個とも `ran (rc=0)`、`problems: []`、決定性 3 clip が bitwise で一致、1 個あたり 538〜548 秒 |
| 照合（`--pretrained-only`） | 12:43 と 12:47 | 2.1 の経緯を参照 |
| J4 11 checkpoint の probe と permutation | 12:51〜15:24 | `result.json` が 11 個。leakage audit はすべての representation で ok |

### 1.3 照合（S3 §2）

- **pretrained の新しい 11 checkpoint**: 凍結済みの `verify_and_aggregate` を読み取り専用で呼ぶ照合（S3 v2 §2.2）を 15:27 にもう一度行い、**11 / 11 で全 check が真**でした（12:50 の 1 回目も 11 / 11）。log: `b31_13ckpt_run_records/run_logs/b31_13ckpt_reverify_readonly.log`。
  - check の内容: npz 105 個と qc 105 個、QA の token 3 個、決定性（QA の 3 clip が bitwise で一致）、checkpoint の sha256 が plan と一致、凍結済みの K18 / K16 の block と run key と shape / dtype、NaN / Inf がないこと。
- **pilot の 2 checkpoint**: 219 ファイルずつ、sha256 が `b31_embedding_manifest_v1.csv` とすべて一致しました（`b31_13ckpt_extraction_verification_v1.json` の `pilot`）。
- **random-init の 5 seed**: 集約されていなかったので、凍結済みの照合 script（`b31_verify_13ckpt_outputs_v2.py`。`--pretrained-only` を付けない全体の照合）で集約しました（15:27）。実行の前に、既存の report を時刻付きの名前で複製しました（`artifacts/b31_13ckpt_preserved_reports/*.20261130T152714.*`）。保存された report の全文（`artifacts/b31_13ckpt_extraction_verification_v1.json`）で、**5 seed とも 5 つの check がすべて真**、`weights_loaded` はすべて false、初期化時の hash は互いに異なる（`random_init_hashes_distinct: true`）ことを確認しました。この実行で pretrained の 11 個は「already aggregated (not repeated)」で、照合も集約もし直されていません。作り直された pretrained の manifest（`b31_13ckpt_embedding_manifest_v1.csv`、2,420 ファイル）は、複製と完全に一致しました。
- **subject の並び順**: 13 checkpoint と random-init の 5 seed の `subject_level/subject_order.csv` が、すべて凍結済みの cohort の順（study, subject）と一致しました（probe が使う関数はこの順を確認しないため、読み取りで確認しました）。
- **J4 と J5 の出力**: `artifacts/b31_13ckpt/<checkpoint>/result.json` が 11 個（各 4 representation、permutation 200 回）、`artifacts/b31_baseline_d2_v1.json`（105 人の OOF）。D2 の特徴は 105 人 × 18、非有限値は 0、並び順は cohort と一致しました。
- **log**: `Traceback`、`FAIL`、`refusing` はどの log にも 0 件でした（読み取り専用の照合は `refusing to overwrite` を例外として捕まえて ok と表示するので、log には出ていません）。torch の `UserWarning`（rms_norm の dtype の不一致で fused 実装を使えない）は、pilot と同じ警告です。
- J2 と J4 の log のうち `b31_13ckpt_probe.log` と `b31_baseline_d2.log` は 0 byte です。どちらの subcommand も標準出力に何も書かない仕様で、error も出ていないためです。

### 1.4 random-init の QC（S3 §3）

`scripts/b31_randominit_qc_v1.py`（GPU なし、15:27:51〜15:28:32、約 41 秒）: **RANDOM-INIT QC: PASS（D3 の probe を許可）**。

| check | 結果 |
|---|---|
| 5 seed がそろっている | PASS |
| 1. どの seed の初期化時の hash も、13 個の pretrained の encoder の hash と一致しない | PASS |
| 2. 5 seed の hash が互いに異なる | PASS |
| 3. 全 seed で `weights_loaded` が false | PASS |
| pretrained の hash が 13 個そろい、互いに異なる | PASS |
| 4. random-init の clip の vector が、pilot（747h/seed42）の同じ被験者・同じ block の vector と一致しない | PASS（12,910 vector を比較、一致 0、最小の最大絶対差 2.84） |
| 5. manifest に kind=random-init と seed が全ファイルについて書かれている | PASS（1,100 ファイル） |

---

## 2. 13 checkpoint の結果（primary: mean1024、K = 18）

### 2.1 checkpoint ごとの値

| checkpoint | BAcc | macro-F1 | accuracy | 正解数 / 105 | 出典 |
|---|---|---|---|---|---|
| readyneuro-747h/seed42 | 0.9429 | 0.9425 | 0.9429 | 99 | 凍結済みの pilot |
| readyneuro-747h/seed43 | 0.9429 | 0.9425 | 0.9429 | 99 | J4 |
| readyneuro-1520h/seed42 | 0.9333 | 0.9322 | 0.9333 | 98 | J4 |
| readyneuro-1520h/seed43 | 0.9429 | 0.9417 | 0.9429 | 99 | J4 |
| readyneuro-2984h/seed42 | 0.9048 | 0.9035 | 0.9048 | 95 | J4 |
| readyneuro-2984h/seed43 | 0.9238 | 0.9229 | 0.9238 | 97 | J4 |
| readyneuro-5919h/seed42 | 0.9143 | 0.9131 | 0.9143 | 96 | J4 |
| readyneuro-5919h/seed43 | 0.9048 | 0.9035 | 0.9048 | 95 | J4 |
| readyneuro-11837h/seed42 | 0.8952 | 0.8955 | 0.8952 | 94 | J4 |
| readyneuro-11837h/seed43 | 0.9238 | 0.9229 | 0.9238 | 97 | J4 |
| readyneuro-22373h/seed42 | 0.8952 | 0.8946 | 0.8952 | 94 | 凍結済みの pilot |
| readyneuro-22373h/seed43 | 0.8952 | 0.8936 | 0.8952 | 94 | J4 |
| readyneuro-22373h/seed44 | 0.9143 | 0.9131 | 0.9143 | 96 | J4 |

chance は 1/21 = 0.0476 です。13 個の BAcc の範囲は 0.8952〜0.9429 です。

### 2.2 scale ごとの `m_s` と seed 間の範囲 `r_s`（公開されている seed の平均）

| scale | seed の数 | `m_s` | `r_s` |
|---|---|---|---|
| 747h | 2 | 0.9429 | 0.0000 |
| 1520h | 2 | 0.9381 | 0.0095 |
| 2984h | 2 | 0.9143 | 0.0190 |
| 5919h | 2 | 0.9095 | 0.0095 |
| 11837h | 2 | 0.9095 | 0.0286 |
| 22373h | 3 | 0.9016 | 0.0190 |

### 2.3 checkpoint 間の差（規則 5.1）

- `D` = max `m_s` − min `m_s` = **0.041270**
- `r` = max `r_s` = **0.028571**
- 閾値 = 10/105 = 0.095238
- `D < 0.095238` に当てはまるので、**判定: `checkpoint differences not resolved at this sample size`**（差を強調しません）。

### 2.4 scale の順位と `m_s` の Spearman 相関（記述のみ）

- ρ = −0.9856（6 scale）。p 値は計算しておらず、判定にも使いません。scale の傾向についての推論には使いません。

### 2.5 permutation（primary のみ、200 回、seed 314159、outer fold 内での並べ替え）

| checkpoint | null の平均 | null の 95 percentile | 観測値以上の回数 / 200 |
|---|---|---|---|
| 747h/seed42（pilot） | 0.0439 | 0.0857 | 0 |
| 747h/seed43 | 0.0457 | 0.0862 | 0 |
| 1520h/seed42 | 0.0447 | 0.0957 | 0 |
| 1520h/seed43 | 0.0461 | 0.0957 | 0 |
| 2984h/seed42 | 0.0463 | 0.0862 | 0 |
| 2984h/seed43 | 0.0474 | 0.0862 | 0 |
| 5919h/seed42 | 0.0444 | 0.0862 | 0 |
| 5919h/seed43 | 0.0470 | 0.0952 | 0 |
| 11837h/seed42 | 0.0467 | 0.0952 | 0 |
| 11837h/seed43 | 0.0462 | 0.0952 | 0 |
| 22373h/seed42（pilot） | 0.0455 | 0.0857 | 0 |
| 22373h/seed43 | 0.0470 | 0.0952 | 0 |
| 22373h/seed44 | 0.0463 | 0.0952 | 0 |

13 個とも、観測値以上になった並べ替えは 0 / 200 でした（pilot と同じ式で (0+1)/(200+1) = 0.0050）。

### 2.6 sensitivity の 3 つの representation（記述のみ）

BAcc:

| checkpoint | mean1024 K16 | temporal4096 K18 | meansd2048 K18 |
|---|---|---|---|
| 747h/seed42（pilot） | 0.9333 | 0.9524 | 0.9143 |
| 747h/seed43 | 0.9429 | 0.9524 | 0.9619 |
| 1520h/seed42 | 0.9333 | 0.9429 | 0.9238 |
| 1520h/seed43 | 0.9429 | 0.9429 | 0.9048 |
| 2984h/seed42 | 0.9048 | 0.9143 | 0.8952 |
| 2984h/seed43 | 0.9429 | 0.9238 | 0.9048 |
| 5919h/seed42 | 0.9048 | 0.8952 | 0.8952 |
| 5919h/seed43 | 0.9048 | 0.9048 | 0.9238 |
| 11837h/seed42 | 0.9143 | 0.8857 | 0.9143 |
| 11837h/seed43 | 0.9238 | 0.9238 | 0.9143 |
| 22373h/seed42（pilot） | 0.8952 | 0.9048 | 0.8952 |
| 22373h/seed43 | 0.9048 | 0.8952 | 0.9143 |
| 22373h/seed44 | 0.9143 | 0.9238 | 0.9238 |

| representation | BAcc の範囲 | `D` | `r` | Spearman ρ（記述） | `summarize` が出したラベル |
|---|---|---|---|---|---|
| mean1024 K16 | 0.8952〜0.9429 | 0.0333 | 0.0381 | −0.8827 | not resolved |
| temporal4096 K18 | 0.8857〜0.9524 | 0.0524 | 0.0381 | −0.7714 | not resolved |
| meansd2048 K18 | 0.8952〜0.9619 | 0.0381 | 0.0476 | −0.4058 | not resolved |

3 つとも、primary と同じく 0.89〜0.96 の範囲にあります。

---

## 3. Post-hoc descriptive baselines（D1〜D4）

### 3.1 D1: metadata による acquisition の一意性（classifier なし。`artifacts/b31_baseline_d1_v2.json`）

- signature =（RepetitionTime、Manufacturer、ManufacturersModelName、MagneticFieldStrength）。欠損は `missing` として残しています。
- 一意な signature を持つ study: **21 のうち 19**。1 つの signature を共有する最大の study 数: **2**（ds002790 と ds004856: TR 2.0、Philips、model と field strength は missing）。
- field ごとの unique な値の数: RepetitionTime 11、Manufacturer 5、ManufacturersModelName 11、MagneticFieldStrength 3。
- 欠損のパターン: 4 つとも present 15 study、model と field strength が missing 3、TR 以外が missing 2、manufacturer と model が missing 1。
- **限界**: signature は各 study の**最初の 1 人**の値を使っています。5 人の間で値が異なる study が 5 つあります（ds004884、ds006303、ds007286、ds007522、ds008162）。

### 3.2 D2: simple statistics of the actual preprocessed encoder input, including deterministic padding（`artifacts/b31_baseline_d2_v1.json`）

- 18 特徴（clip ごと、K = 18 の subject 平均）、probe は primary と同じ（b31-probe 環境、scikit-learn 1.9.1）。
- **BAcc 0.2667、macro-F1 0.2409、accuracy 0.2667（28 / 105）**。
- 限界: padding に由来する情報（patch の mask の形）を含みます。生理学的な signal statistics とは呼びません。

### 3.3 D3: random-init の CortexMAE（`artifacts/b31_13ckpt/baseline_random_init_v1.json`）

| seed | BAcc | macro-F1 | accuracy | 正解数 / 105 |
|---|---|---|---|---|
| 101 | 0.6381 | 0.6217 | 0.6381 | 67 |
| 202 | 0.6286 | 0.6168 | 0.6286 | 66 |
| 303 | 0.6667 | 0.6573 | 0.6667 | 70 |
| 404 | 0.5810 | 0.5583 | 0.5810 | 61 |
| 505 | 0.5905 | 0.5750 | 0.5905 | 62 |
| 5 seed の平均 | 0.6210 | | | |

### 3.4 D4: baseline との比較（規則 5.2。`artifacts/b31_13ckpt/baseline_judgement_v1.json`）

| checkpoint | pretrained BAcc | − random-init 平均 | pretrained が上回った seed 数 | random-init のラベル | − simple-stat | simple-statistics のラベル |
|---|---|---|---|---|---|---|
| 747h/seed42 | 0.9429 | 0.3219 | 5 / 5 | materially above random-init baseline | 0.6762 | simple statistics below pretrained; not interpreted |
| 747h/seed43 | 0.9429 | 0.3219 | 5 / 5 | materially above random-init baseline | 0.6762 | simple statistics below pretrained; not interpreted |
| 1520h/seed42 | 0.9333 | 0.3124 | 5 / 5 | materially above random-init baseline | 0.6667 | simple statistics below pretrained; not interpreted |
| 1520h/seed43 | 0.9429 | 0.3219 | 5 / 5 | materially above random-init baseline | 0.6762 | simple statistics below pretrained; not interpreted |
| 2984h/seed42 | 0.9048 | 0.2838 | 5 / 5 | materially above random-init baseline | 0.6381 | simple statistics below pretrained; not interpreted |
| 2984h/seed43 | 0.9238 | 0.3029 | 5 / 5 | materially above random-init baseline | 0.6571 | simple statistics below pretrained; not interpreted |
| 5919h/seed42 | 0.9143 | 0.2933 | 5 / 5 | materially above random-init baseline | 0.6476 | simple statistics below pretrained; not interpreted |
| 5919h/seed43 | 0.9048 | 0.2838 | 5 / 5 | materially above random-init baseline | 0.6381 | simple statistics below pretrained; not interpreted |
| 11837h/seed42 | 0.8952 | 0.2743 | 5 / 5 | materially above random-init baseline | 0.6286 | simple statistics below pretrained; not interpreted |
| 11837h/seed43 | 0.9238 | 0.3029 | 5 / 5 | materially above random-init baseline | 0.6571 | simple statistics below pretrained; not interpreted |
| 22373h/seed42 | 0.8952 | 0.2743 | 5 / 5 | materially above random-init baseline | 0.6286 | simple statistics below pretrained; not interpreted |
| 22373h/seed43 | 0.8952 | 0.2743 | 5 / 5 | materially above random-init baseline | 0.6286 | simple statistics below pretrained; not interpreted |
| 22373h/seed44 | 0.9143 | 0.2933 | 5 / 5 | materially above random-init baseline | 0.6476 | simple statistics below pretrained; not interpreted |

- random-init: **13 / 13 が `materially above random-init baseline`**（閾値 0.095238、かつ 4 seed 以上）。
- simple-statistics: 13 / 13 が `simple statistics below pretrained; not interpreted`。凍結済みの規則どおり片側で読み、解釈しません。
- これらのラベルは baseline との比較だけに使い、checkpoint 間の差には使いません。

---

## 4. known-person-disjoint sensitivity（`artifacts/b31_13ckpt/known_person_disjoint_v1.json`）

ds005713 を除いた 20 study × 5 人 = 100 人、凍結済みの fold から ds005713 の行を除いたもの、primary の representation、permutation なし、13 checkpoint すべて。chance は 1/20 = 0.05 です。post-hoc の sensitivity であり、study をまたいだ person overlap をすべて排除できたとは主張しません。

| checkpoint | BAcc | macro-F1 | accuracy | 正解数 / 100 | （参考）primary の BAcc |
|---|---|---|---|---|---|
| 747h/seed42 | 0.9200 | 0.9193 | 0.9200 | 92 | 0.9429 |
| 747h/seed43 | 0.9400 | 0.9396 | 0.9400 | 94 | 0.9429 |
| 1520h/seed42 | 0.9300 | 0.9288 | 0.9300 | 93 | 0.9333 |
| 1520h/seed43 | 0.9400 | 0.9388 | 0.9400 | 94 | 0.9429 |
| 2984h/seed42 | 0.9100 | 0.9091 | 0.9100 | 91 | 0.9048 |
| 2984h/seed43 | 0.9300 | 0.9291 | 0.9300 | 93 | 0.9238 |
| 5919h/seed42 | 0.9100 | 0.9088 | 0.9100 | 91 | 0.9143 |
| 5919h/seed43 | 0.9200 | 0.9191 | 0.9200 | 92 | 0.9048 |
| 11837h/seed42 | 0.9100 | 0.9104 | 0.9100 | 91 | 0.8952 |
| 11837h/seed43 | 0.9200 | 0.9190 | 0.9200 | 92 | 0.9238 |
| 22373h/seed42 | 0.9300 | 0.9291 | 0.9300 | 93 | 0.8952 |
| 22373h/seed43 | 0.9100 | 0.9088 | 0.9100 | 91 | 0.8952 |
| 22373h/seed44 | 0.9100 | 0.9088 | 0.9100 | 91 | 0.9143 |

- 13 個の BAcc の範囲は 0.91〜0.94 で、primary（0.8952〜0.9429）と同じ向きです（どちらも chance を大きく上回る高い decodability）。
- **主要な結果との明確な矛盾はありません。** なお、「明確な矛盾」の数値の基準は事前に決めていません。ここでは、13 個すべてが primary と同じく高い値にとどまったことを根拠にしています。

---

## 5. study ごとの exposure（並べて示すだけ。結果との関連は model 化していません）

`artifacts/b31_study_exposure_by_checkpoint_v1.csv` から、各 scale の pretraining に含まれた被験者数（括弧内は byte からの推定時間 h）:

| study | 747h | 1520h | 2984h | 5919h | 11837h | 22373h |
|---|---|---|---|---|---|---|
| ds000030 | 7 (6.8) | 13 (12.4) | 25 (23.6) | 48 (43.8) | 102 (93.0) | 223 (202.8) |
| ds000201 | 2 (3.8) | 4 (7.9) | 7 (13.0) | 15 (24.8) | 33 (57.2) | 66 (113.5) |
| ds000221 | 10 (8.2) | 20 (15.8) | 42 (36.2) | 77 (67.4) | 143 (126.1) | 265 (233.5) |
| ds002785 | 3 (1.5) | 9 (5.2) | 19 (11.2) | 46 (27.7) | 90 (52.2) | 177 (104.9) |
| ds002790 | 8 (3.3) | 14 (6.0) | 20 (8.8) | 40 (17.5) | 94 (41.4) | 177 (78.0) |
| ds002843 | 2 (2.0) | 7 (10.0) | 19 (28.4) | 38 (56.1) | 78 (117.8) | 137 (205.6) |
| ds003346 | 4 (0.7) | 8 (1.4) | 14 (2.5) | 26 (4.5) | 52 (9.1) | 116 (20.4) |
| ds003592 | 6 (7.0) | 13 (14.2) | 25 (26.8) | 62 (66.1) | 125 (133.6) | 236 (252.8) |
| ds004169 | 34 (6.4) | 62 (11.3) | 112 (20.2) | 244 (44.9) | 493 (92.5) | 983 (186.7) |
| ds004718 | 1 (0.5) | 2 (1.0) | 4 (2.0) | 10 (4.7) | 23 (10.9) | 38 (18.1) |
| ds004856 | 15 (21.3) | 28 (40.2) | 55 (77.9) | 96 (131.8) | 193 (277.0) | 364 (531.9) |
| ds004884 | 7 (6.7) | 19 (19.6) | 34 (37.9) | 50 (56.9) | 98 (118.6) | 180 (203.6) |
| ds005237 | 5 (4.1) | 11 (8.8) | 21 (16.2) | 50 (38.7) | 109 (85.5) | 198 (153.7) |
| ds005270 | 6 (3.6) | 10 (5.9) | 21 (12.3) | 47 (27.7) | 83 (48.9) | 134 (78.4) |
| ds005613 | 2 (1.1) | 7 (3.6) | 9 (4.7) | 22 (11.1) | 47 (23.5) | 81 (39.8) |
| ds005713 | 3 (0.6) | 10 (1.9) | 21 (3.9) | 40 (7.4) | 88 (16.6) | 175 (32.6) |
| ds006148 | 3 (5.7) | 16 (32.5) | 24 (51.1) | 49 (110.8) | 108 (239.0) | 207 (454.7) |
| ds006303 | 1 (1.5) | 3 (3.7) | 18 (18.4) | 31 (30.6) | 69 (68.7) | 123 (121.4) |
| ds007286 | 8 (7.0) | 19 (17.1) | 39 (35.3) | 79 (72.1) | 167 (151.5) | 340 (309.2) |
| ds007522 | 21 (3.8) | 56 (11.3) | 100 (20.3) | 219 (44.0) | 423 (85.1) | 778 (156.0) |
| ds008162 | 1 (1.0) | 3 (2.5) | 10 (8.1) | 18 (14.6) | 30 (23.9) | 57 (47.9) |

21 study すべてが 747h から pretraining に含まれ、b31 の被験者の ID が pretraining 側に見つかった例はどの scale でも 0 件です（`b31_study_exposure_by_checkpoint_v1.md`）。時間は byte からの推定（±25% 程度）です。

---

## 6. A 単独での論文化（規則 5.3）

- 13 checkpoint のうち `materially above random-init baseline`: **13**（必要数 7）。
- known-person-disjoint sensitivity: 主要な結果との明確な矛盾なし（4 章）。
- **判定: `MANUSCRIPT CANDIDATE — requires scientific review`**。自動的に論文化 GO ではありません。
- この規則には、simple-statistics の結果、exposure と結果の関係、checkpoint 間の差を使っていません。
- 注: `baseline_judgement_v1.json` の `known_person_disjoint_clear_contradiction` は `null` です。凍結済みの `baseline-judge` は known-person-disjoint の結果を読まない作りで、D4 の判定が known-person-disjoint より先に実行されたためです。矛盾の有無は、この文書の 4 章で記載しています。

---

## 7. 所見（規則による判定とは分けて記載）

1. 747h/seed42（pilot）と 747h/seed43 は、primary の BAcc と macro-F1 が同じ値で、誤分類された 6 人とその予測先の study も同じでした（個人ごとの列挙は、公開版では省いた。原本の SHA-256 は EXCLUDED.tsv にある）。2 つの subject-level の embedding は同一ではなく（最大絶対差 7.49）、重みの sha256 も異なるので、複製ではないことを確認しました。
2. random-init の CortexMAE でも、study の BAcc は 0.58〜0.67 で、chance（0.0476）を大きく上回りました。D2 の simple statistics は 0.27 でした。
3. 公開 checkpoint の間で、primary の BAcc はすべて 0.8952〜0.9429 の範囲に入り、`D`（0.0413）は閾値（0.0952）より小さい値でした。
4. 抽出の所要時間は 1 checkpoint あたり約 9 分（538〜548 秒）で、pilot の実測（3,566〜3,720 秒）より大幅に短くなりました。決定性の check と照合はすべて通っています。原因は確認していません。

---

## 8. 事前の仕様からの逸脱と再実行

### 8.1 照合の経緯（S3 v2 §2.1）

- J2 の完了後、本人が `b31_verify_13ckpt_outputs_v2.py --pretrained-only` を実行しました（12:43）。画面と log の表示は script の仕様（`print(...[:4000])`）で 4,000 文字に切られ、`"ok": true` を確認できたのは 11 個のうち 7 個でした。
- 原因を調べるために同じ script をもう一度実行した結果（12:47）、`artifacts/b31_13ckpt_extraction_verification_pretrained_only_v1.json` が上書きされ、1 回目の check ごとの記録が失われました。2 回目は 11 個すべてが `already aggregated (not repeated)` でした（集約は全 check が真のときだけ行われる仕様なので、1 回目は 11 個とも全 check が真だったと推定されます）。現在のこのファイルは 2 回目の内容です。
- その後、凍結済みの `verify_and_aggregate` を読み取り専用で呼び出して照合し直し、11 個すべてが ok でした（12:50）。S3 v2 §2.2 に従い、15:27 にもう一度同じ照合を行い、11 個すべてが ok でした。どちらもファイルを書き込んでいません（log を除く）。
- J4 は、run plan v3 のコマンドから照合の部分を除いて起動しました（run plan の書き方では、照合が失敗しても probe に進むため）。

### 8.2 その他

- 実行の順番を J3 → J2 に変えました（run plan v3 で事前に決めた変更。解析の内容には影響しません）。
- 抽出の所要時間が、見積もり（1 個あたり約 1 時間）よりかなり短くなりました（1 個あたり約 10 分）。原因は確認していません。D2 も見積もり（約 1 時間）に対して約 7 分でした。
- random-init の集約は、凍結済みの照合 script を `--pretrained-only` なしで 1 回実行して行いました（15:27）。その前に既存の report と manifest を `artifacts/b31_13ckpt_preserved_reports/` に複製しました。
- random-init の出力先は `.../random_init/seed<s>/readyneuro-747h/seed42/` です（凍結済みの `main()` の仕様。freeze の時点で報告済み）。
- S3 で CC が実行したもの（すべて GPU なし、8 thread 以下、各 1 回）: random-init の集約（照合 script）、random-init の QC、D3 の probe（`baseline-probe`、15:29〜15:33）、D4 の判定（`baseline-judge`）、13 checkpoint の要約（`summarize`）、known-person-disjoint（`kp-disjoint`、15:33〜15:37）。log: `b31_13ckpt_run_records/run_logs/b31_s3_remaining_jobs.log`。
- **解析の再実行はありません。** probe、permutation、D2、D3、D4、要約、known-person-disjoint は、それぞれ 1 回だけ実行しました。照合 script の `--pretrained-only` の 2 回目（本人、12:47）は照合の表示の確認のためで、解析は含みません。
- S3 では test を実行していません。
- 仕様、閾値、規則の変更はありません。

---

## 9. ファイル

- 結果: `artifacts/b31_13ckpt/`（11 個の `result.json` と `oof_predictions.csv`、`summary_v1.json`、`baseline_random_init_v1.json`、`baseline_judgement_v1.json`、`known_person_disjoint_v1.json`）、`artifacts/b31_baseline_d2_v1.json`、`artifacts/b31_baseline_d1_v2.json`
- 照合と QC: `artifacts/b31_13ckpt_extraction_verification_v1.json`、`artifacts/b31_13ckpt_extraction_verification_pretrained_only_v1.json`（2 回目の内容）、`artifacts/b31_13ckpt_embedding_manifest_v1.csv`、`artifacts/b31_randominit_qc_v1.json`、`artifacts/test_logs/b31_13ckpt_weights_verification_v1.json`、`artifacts/b31_13ckpt_preserved_reports/`
- 実行記録: `artifacts/b31_13ckpt_run_records/run_logs/`（/data1 の log の写し。repo の `.gitignore` が `logs/` を除外するため、folder 名を `run_logs` にしています）、`artifacts/b31_13ckpt_run_records/random_init/`（random-init の照合、QC、manifest、各 seed の `random_init.json` の写し）
- embedding、raw、checkpoint は commit していません（/data1 に置いたままです）。
