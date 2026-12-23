# CC 指示書：b31 causal arm の close と、13 checkpoint の decodability の実行準備（v2）

- 作成日：2026-11-30
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 起点：commit `a8a9164`
- 言語：報告は日本語。artifact の言語は既存の artifact に合わせる
- **この v2 は v1 を置き換える。** v1 をすでに受け取っている場合は、【v2】と付いた箇所だけを追加で行う。
- 【v2】と付いた箇所が、v1 からの変更・追加。
- 以下、`CC_instruction_b31_nextstage_causal_design_v2.md` を「設計書」と呼ぶ（この指示書の v2 とは別の文書）。

---

## 0. 決定事項（この指示書の前提）

1. **b31 での causal-reliance は NO-GO。** 2026-11-27 に固定した stop/go 規則を当てはめた結果である。設計書の causal design は freeze せず、close する。記録上のラベルは `Causal arm: NO-GO_THIS_DESIGN` とする。【v2】
2. **scale の主張は行わない。** scale-claim gate が未達（747h の seed が2）なので、表現は「公開 checkpoint の間の比較」に限定する。
3. **A（実行する）**：既存の105人で、公開されている13 checkpoint の study decodability、post-hoc baseline、known-person-disjoint sensitivity を行う。この指示書では実行の準備までを行う。
   - **凍結済みの105人（21 study × 5人）を主解析として維持する。**【v2】
   - holdout の人数を増やす解析は、行う場合も別の freeze（expanded-b31 sensitivity）とし、この解析には混ぜない。【v2】
   - ds005713 の known-person overlap の2人も、主解析には残す。20 study × 5人の known-person-disjoint sensitivity は別に行う。【v2】
4. **B（保留）**：causal arm を別の母集団で再設計するかは決めていない。判断材料として、metadata の集計だけを行う。記録上のラベルは `Alternative causal cohort exploration: metadata-only GO / real analysis HOLD` とする。【v2】

## 1. この指示書で実行してよいこと・いけないこと

**実行してよいこと**

- 文書、config、script の作成と commit
- metadata の集計
- 既存の simulation の CSV の集計（G1）
- synthetic data での test、GPU を使わない dry-run（入力の存在確認と出力先の確認まで）
- 1本あたり10分以内、8 thread 以内の処理

**禁止**

- GPU を使う処理、CPU を全開にする処理
- checkpoint の forward、embedding の抽出、random-init encoder の forward
- 実データでの probe・classifier の学習、permutation
- checkpoint の重みと raw の download（コマンド列と照合 script の作成まで）
- sex・age と embedding の関係を見る計算
- 既存の artifact、tag、凍結済みファイルの変更
- 本人が「freeze してよい」と伝える前の、freeze の tag
- push、バックグラウンド job

## 2. 予想時間

**CC の作業**

| 作業 | 内容 | 予想時間 |
|---|---|---|
| G1 | stop/go 規則の適用の記録と、causal arm の close | 15〜20分 |
| A1 | 13 checkpoint の解析仕様 | 30分 |
| A2 | baseline に関わる設計判断の確認表 | 20〜30分 |
| A3 | 抽出と download の準備、dry-run | 40〜60分 |
| A4 | 解析 script の準備と synthetic test | 40〜60分 |
| B1 | 別の母集団の metadata 集計と、pretraining の study 一覧 | 40〜70分 |
| Z | commit、監査用 zip、報告 | 15分 |

合計：3.5〜5時間程度。重い計算はない。

**本人がターミナルから実行するもの（この指示書では準備だけ。起動は freeze の後）**

| job | 概算 | 区分 |
|---|---|---|
| 11 checkpoint の重みの download | CC が容量から見積もる | CC が見積もる |
| 11 checkpoint の embedding 抽出 | GPU 1基で約11時間、2基で約5.6時間 | **3時間超** |
| random-init encoder 5 seed の forward | GPU 1基で約5時間、2基で約2.5時間 | **3時間超（2基なら1時間超）** |
| 13 checkpoint の permutation | 約2.3時間 | 1時間超 |
| 13 checkpoint の probe | CC が pilot の log から見積もる | CC が見積もる |

概算は、addendum 2 の Z2 の見積もり（1 checkpoint あたり約1時間）から按分したもの。CC は pilot の実測 log で見積もり直し、最終報告に書く。

---

## G1. stop/go 規則の適用の記録と、causal arm の close

### 記録する規則

次の規則は、2026-11-27 に、CC の報告を開く前に本人が固定した。固定は repo の外で行われ、repo 内の記録はこの artifact が最初である。その旨を artifact に明記する。

- False-positive gate：ρ = 0 で `material` が10%を超える → v3 で設計を修正し、本番は NO-GO
- Detection gate：ρ = 1 で `material` が80%未満 → 検出力不足として、本番は NO-GO
- Scale-claim gate：4 scale 以上、かつ両端の scale に各 3 seed 以上 → scale の主張が可能。未達なら「公開 checkpoint 間の比較」に限定
- False-positive gate と Detection gate は、floor gate を通過した replicate が10以上の scenario（適格な scenario）だけで判定する
- 適格な scenario のうち1つでも基準を外れたら、その gate は不通過
- `material` は 設計書の N の規則による最終ラベルで数える。`control-dependent` は `material` に数えない
- 適格な scenario が1つもなければ、判定不能として本番は NO-GO
- cohort の成立、sex predictor の floor、removal completeness は、設計書の基準をそのまま使う

### 当てはめ

1. cohort：`artifacts/b31_causal_sex_cohort_feasibility_v1.csv` と plan から、tier ごとの適格 study 数と必要数を転記し、NO-GO と記録する。
2. Scale-claim gate：`artifacts/b31_checkpoint_inventory_v1.csv` から、scale の数と scale ごとの seed 数を転記し、判定を記録する。
3. False-positive gate と Detection gate：`artifacts/b31_causal_design_simulation_v1.csv` から、scenario ごとに次を表にし、規則を機械的に当てはめる。新しい simulation は実行しない。
   - floor gate を通過した replicate の数、適格かどうか
   - `material` の割合（最終ラベル）、`control-dependent` の割合
   - ρ = 0 と ρ = 1 の scenario についての判定
4. floor gate と completeness gate：実データでは未実行なので「該当なし」と記録する。

### design concern の記録

simulation で見つかった問題を、修正せずに記録する。

- floor gate をほとんど通過しない。
- completeness gate が実質的に素通りになる。考えられる機構として、次を書く：各 eraser の fit に、probe の test 側の被験者が含まれている。そのため、消去後の残差が probe の train 側と test 側で逆向きに相関し、probe が系統的に外れて、BA が chance を下回る。CC の所見と食い違う場合は、両方を併記する。
- control の種類によって判定が分かれる例、`S0 <= 0` の多発、ρ = 0.5 で閾値に届かない点。

### close

- 設計書にもとづく causal plan、config、script は変更せず、「freeze していない。b31 では NO-GO として close」と位置づける。ラベルは `NO-GO_THIS_DESIGN`。別の母集団での再設計を妨げるものではないが、現在の b31 の balanced-sex design は再開しない。【v2】
- 出力：`artifacts/b31_causal_stopgo_closeout_v1.md` と `.json`

---

## A1. 13 checkpoint の解析仕様

- 出力：`artifacts/b31_decodability_13ckpt_plan_v1.md` と `artifacts/b31_decodability_13ckpt_config_v1.yaml`
- 位置づけを冒頭に書く：「pilot（2 checkpoint）の結果を見た後に計画した拡張解析。追加する11 checkpoint の結果を見る前に仕様を固定する」。

### 仕様（この指示書で固定する。CC は変更しない）

- **checkpoint**：`artifacts/b31_checkpoint_inventory_v1.csv` の13個すべて。
- **pilot の2つ**（readyneuro-747h/seed42、readyneuro-22373h/seed42）：既存の embedding と凍結済みの結果をそのまま使う。再抽出も再計算もしない。
- **cohort**：b31 の同じ105人、同じ21 study のラベル。
- **入力と representation**：pilot と同じ clip の規則（K = 18）。primary は mean1024_K18。sensitivity は pilot と同じ3つ（K16、temporal4096、meansd2048）。
- **probe**：pilot と完全に同じ（frozen outer folds、frozen inner folds、StandardScaler、same logistic regression、same C grid）。
- **指標**：balanced accuracy（主）、macro-F1、accuracy、fold 別の値、正解数。OOF 予測を保存する。
- **permutation**：pilot と同じ方法と回数。
- **実行は各 checkpoint 1回。** 結果を見た後の仕様変更や再実行はしない。

### 要約と読み方（この指示書で固定する）

定義：

- `m_s`：scale s の seed 平均の BAcc
- `r_s`：scale s の中での seed 間の範囲（最大 − 最小）。`r` はその最大値
- `D`：`m_s` の最大 − 最小

読み方（10 subjects 相当 = 0.095238 を閾値とする）：

- `D >= 0.095238` かつ `D > r` → `material variation across public checkpoints`
- それ以外 → `no material variation across public checkpoints at this sample size`

記述として報告するもの：

- 13個の BAcc の一覧、scale ごとの `m_s` と `r_s`
- scale の順位と `m_s` の Spearman 相関（記述のみ。p 値で判定しない）
- study ごとの exposure（`artifacts/b31_study_exposure_by_checkpoint_v1.csv`）を並べて示す。exposure と結果の関連を model 化しない
- sensitivity の3つの representation について、同じ要約

表現の制限：

- 「scale の効果」「scale によって変化した」とは書かない。「公開 checkpoint の間で」と書く。
- causal reliance、scanner の効果、site の効果とは解釈しない。

### 論文化の判断規則【要確認：実行前に本人が確定する】

plan には次を提案値として書き、【要確認】と付ける。

- 論文化に進むのは、次のどちらかを満たす場合。
  - (a) 13 checkpoint の解析が `material variation across public checkpoints`
  - (b) pilot の2 checkpoint が、どちらも `materially above random-init baseline`（設計書の D4 の規則）
- どちらも満たさない場合は、単独の論文にはせず、記録として保存する。
- 次の2つは、この判断の基準に使わない。【v2】
  - simple-statistics baseline の結果。設計書の D4 で「pretrained を下回る場合は解釈しない」と決めているため。
  - exposure と結果の関係。解析を事前に決めていないため。

---

## A2. baseline に関わる設計判断の確認表

`artifacts/b31_cc_design_decisions_v1.md` の41件のうち、次に関わるものを抜き出して表にする。

- post-hoc baseline（設計書の D1〜D4）
- known-person-disjoint sensitivity（設計書の C。現在の計画は 20 study × 5人）
- 13 checkpoint の解析に影響するもの

1件ごとに、決めた内容、ほかの選択肢、結果に与えうる影響、本人の確認が要るかどうかを書く。causal arm だけに関わるものは、件数だけを示す。

出力：`artifacts/b31_baseline_decisions_for_review_v1.md`

---

## A3. 抽出と download の準備（実行しない）

### 方針

- **embedding の抽出は、pilot で使った経路をそのまま使う。** decode を共有する方式への変更はしない。計算時間は制約ではなく、検証済みの経路を保つことを優先する。
- 出力は pilot と同じ一式（primary と sensitivity の representation）とし、pilot と同じ形式の manifest と sha256 を残す。
- raw は既存のもの（read-only）を使う。raw の追加取得はない。

### 作るもの

1. **重みの download**：追加する11 checkpoint について、取得コマンド列と照合 script を作る。取得元、revision、file size、期待される sha256（取得元に記載がある場合）を一覧にする。総容量と所要時間を見積もる。
2. **抽出の起動コマンド**：本人が `tmux` の中で実行する形にする。
   - GPU 1基で順に実行する場合と、2基に振り分ける場合の両方を示す。
   - 途中で止まった場合に、済んだ checkpoint を飛ばして再開できる形にする。
   - output 先、log 先、完了の確認方法を書く。
3. **random-init encoder（設計書の D3）の起動コマンド**：seed 101、202、303、404、505。初期化直後の state_dict の sha256 を保存する。同じく `tmux` の形にする。
4. **実行後の照合 script**：file 数、sha256、manifest、NaN や欠損がないことを確認する。GPU を使わない。
5. **dry-run**：GPU を使わず、入力の存在、checksum、出力先、引数の解釈だけを確認する。
6. **見積もり**：job ごとに、所要時間（GPU 1基・2基）、GPU メモリ、RAM、保存容量、`/data1` の空きを書く。1時間を超える job と3時間を超える job を明示する。根拠は pilot の実測 log とする。

出力：`artifacts/b31_decodability_13ckpt_run_plan_v1.md` と、`scripts/` の各 script

---

## A4. 解析 script の準備と synthetic test

次の script を用意し、synthetic data で test する。実データでは実行しない。

- 13 checkpoint の probe（pilot の probe ライブラリをそのまま呼ぶ。新しい実装をしない）
- A1 の要約と読み方の規則（`m_s`、`r_s`、`D`、ラベルの分岐）
- post-hoc baseline の D1（metadata の集計）、D2（18特徴）、D3 の probe、D4 の規則
- known-person-disjoint sensitivity

test する内容：

- A1 と D4 の分岐が仕様どおりに動く
- pilot の2 checkpoint について、凍結済みの結果を読み込むだけで、再計算していない
- fold と label が pilot と一致する
- seed が決定的である
- 既存の artifact が変わっていない

job ごとに、所要時間の見積もりと起動コマンドを `artifacts/b31_decodability_13ckpt_run_plan_v1.md` に加える。1時間以内で GPU を使わないものと、本人がターミナルから実行するものを分けて書く。

---

## B1. 別の母集団の metadata 集計（判断はしない）

causal arm を再設計する場合に使える母集団があるかを、metadata だけで確認する。

- これは設計のための情報であり、結果ではない。**採否の判定はしない。** 採否の基準は、再設計する場合に v3 で別に固定する。
- model output は使わない。画像は取得しない。
- ローカルにない metadata の取得は、小さいファイルに限る。合計 200 MB を超える取得が必要なら、実行せずに報告する。

再設計する場合の優先順位は次のとおりとし、plan に書く。【v2】

1. pretraining で未見の、独立した resting-state の cohort
2. ReadyNeuro の前処理に載せられる外部の cohort
3. pretraining 側の被験者（最後の選択肢）

この指示書で CC が集計するのは、ReadyNeuro の内側にある母集団だけである。外部の cohort の候補探しは CC の作業に含めない。

### B1-1. 母集団ごとの集計

次の3つの母集団について、study ごとに、適格な男性と女性の人数を集計する。報告は P3、P1、P2 の順にする。【v2】適格の条件は設計書の F と同じ（plain resting-state eligible、binary sex が metadata で明確、known person overlap がない、ds005405 を含めない）とし、母集団の定義だけを変える。

- **P1**：21 study の、pretraining 側の被験者のうち、747h の pretraining 集合に含まれる人（nested なので、13 checkpoint すべてが学習で見ている）
- **P2**：ReadyNeuro の resting-state の全 study について、P1 と同じ条件の人
- **P3**：ReadyNeuro の全 study の holdout の被験者（b31 の21 study に限らない）

母集団ごとに、1性別あたり m = 5、10、20、40 人について、適格な study の数と総人数を表にする。

注意として書くこと：

- P1 と P2 は、model が pretraining で見た被験者である。未知の被験者についての主張にはならない。
- P2 と P3 で、metadata を取得できた study の数と、できなかった study の数。

出力：`artifacts/b31_alternative_pool_feasibility_v1.csv` と `.md`

あわせて、b31 の21 study について、holdout の適格者の総数（性別を問わない）を study ごとに示す。現在の5人より増やせる余地があるかを見るためで、判断はしない。

### B1-2. pretraining に含まれる study の一覧 【v2】

外部の cohort の候補が pretraining に入っていないかを、後で照合できるようにする。

- ReadyNeuro の pretraining に含まれる全 study について、accession、first-seen scale、747h と 22373h での training 被験者数を一覧にする。
- metadata から分かる範囲で、resting-state を含むかどうかを加える。分からなければ「不明」とする。
- holdout の被験者がいる study には、その人数を加える。

出力：`artifacts/b31_pretraining_study_list_v1.csv`

---

## Z. commit、監査用 zip、報告

1. 成果物を commit する。freeze の tag は打たない。
2. この指示書の全文を、既存の指示書の置き場に保存し、commit に含める。
3. 監査用 zip を作る。
   - 名前：`b31_audit_decodability_13ckpt_prep_v2_<実行日YYYYMMDD>.zip`
   - 中身：この指示書、今回の新規 artifact と script の一式、synthetic test と dry-run の log、`git log`（直近20件）、`git status`、tag の一覧、新規ファイルの sha256 一覧
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
   - 以前の zip は消さずに残す。
4. 最終報告（日本語、簡潔に）：
   - G1：3つの gate の判定と、適格な scenario の数
   - A1：仕様に書けなかった点、あいまいだった点
   - A2：本人の確認が要る設計判断の一覧
   - A3・A4：本人がターミナルから実行する job の一覧（起動コマンド、所要時間、1時間超・3時間超の区別）、CC が実行できる job の一覧
   - B1：母集団ごとに、m = 10 と m = 20 での適格な study の数と総人数。pretraining に含まれる study の総数
   - 監査用 zip の2つの場所と sha256
   - 実データの解析、download、GPU の処理は一切開始していないこと
5. ここで止める。

## freeze について

報告の後、本人が「freeze してよい」と伝えた場合に限り、次の tag を打つ。伝えられるまでは打たない。

- `b31-decodability-13ckpt-freeze-v1`（A1 の plan と config）
- `b31-posthoc-baseline-freeze-v1`（設計書の D の plan と config）

tag を打った後も、job の起動は本人がターミナルから行う。CC は起動しない。
