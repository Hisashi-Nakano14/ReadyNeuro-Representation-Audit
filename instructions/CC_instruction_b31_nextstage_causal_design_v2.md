# CC 指示書：ReadyNeuro / CortexMAE 次段階の設計（b31、v2）

- 作成日：2026-11-27
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- この v2 は、同日の元の草案と `CC_instruction_b31_posthoc_baseline_expansion_design_v1.md` を置き換える。旧案は使わない。
- **【v2】** と付いた箇所が、元の草案からの変更・追加。それ以外は元の草案のまま。

## v2 の変更点（一覧）

| 節 | 変更 |
|---|---|
| 0 | 禁止事項の追加、予想時間、不在中の進め方、作業の順序 |
| A2 | 新設：decodability 結果の追補（exact McNemar と表現） |
| C2 | 新設：person overlap の機械的な確認（21 study） |
| D4 | simple-statistics baseline の読み方を片側に変更 |
| F | Tier A+（男女各10人）を追加し、最初に評価する |
| G | 主張の範囲に、cohort の限定を追加 |
| H | sex predictor `f_Y` の仕様を固定 |
| J | unit test の内容を具体化 |
| N | 大きさで読む判定規則を追加（符号では判定しない） |
| O | completeness の確認方法を差し替え（元の方法は必ず PASS になるため） |
| R | CI を判定に使わないことを明記 |
| T・V・W | 上記に合わせて成果物、test、最終報告を更新 |

---

# 0. 範囲、禁止事項、進め方

今回は、設計、metadata 監査、コード準備、synthetic test まで。

## 0.1 一切実行しないこと

- 新しい raw fMRI の download
- 新しい checkpoint inference
- random-init encoder の forward
- real data への LEACE の fit
- causal-reliance 解析
- classifier の本番学習
- permutation の本番計算
- 長時間 job、バックグラウンド job
- push
- **【v2】** 既存の b31 embedding を使った sex・age の予測、および sex・age と embedding の関係を見る計算や可視化
- **【v2】** 設計の freeze を示す tag（設計の確定は、本人の確認後に別の指示で行う）

real data に対して実行してよい計算は1件だけ：**【v2】** A2 の exact McNemar（commit 済みの OOF 予測の集計。再学習しない）。

数時間〜数十時間かかる本番計算は、後日ユーザー本人がターミナルから開始する。CC からバックグラウンド job を開始しない。

## 0.2 予想時間 【v2】

| 作業 | 予想時間 |
|---|---|
| 状態確認、A、A2、B | 20〜30分 |
| C、C2 | 30〜40分 |
| F（metadata の集計と tier の判定） | 30〜60分 |
| D の plan と config | 30分 |
| G〜S の plan と config | 40〜60分 |
| 実装と synthetic test（V） | 90〜150分 |
| 本番用 script の骨格と U のまとめ | 40〜60分 |
| commit、監査用 zip、報告 | 15分 |

- 合計：CC の作業として 5〜7 時間程度。重い計算はない。
- 本人がターミナルから実行するもの：**この指示書ではなし**。
- synthetic test は1本あたり10分以内、thread 数は8以下（`OMP_NUM_THREADS` などで制限）。超えそうなら data の大きさを下げる。

## 0.3 不在中の進め方 【v2】

本人は2日間不在で、途中の質問に答えられない。

- この指示書に書かれていない設計上の判断が必要になったら、CC が最小限の判断をして先へ進み、その内容をすべて `artifacts/b31_cc_design_decisions_v1.md` に記録する（何を、なぜ、他の選択肢は何か）。
- 禁止事項に触れる場合だけ、その作業を中止する。
- 最後まで終えたら止める。

## 0.4 作業の順序 【v2】

1. 状態確認：`git status`、branch、HEAD、tag `b31-probe-results-v1` が指す commit、解析用 process が動いていないこと。CC の表示に出ている「1 shell still running」の中身を特定して報告する（止めてよいか判断できなければ止めない）。
2. A、A2、B。
3. **この指示書の全文を repo に保存して commit する。F の集計を始める前に行う。** cohort の規則が集計より先に固定されていたことを、git の履歴で示すため。
4. C、C2。
5. F。
6. D と G〜S の plan・config。
7. 実装、synthetic test、本番用 script の骨格。
8. commit、監査用 zip、最終報告。

---

# A. 現在の target feasibility を close する

現在の105人 cohort について、

- sex = FAIL
- age = FAIL
- causal-reliance target = 採用しない

で close する。

注意：今回の acceptance criteria は、feasibility audit の結果報告の後に固定された。「事前登録」「結果を見る前に固定」とは記載しない。

正確な位置づけ：

`post-hoc target acceptance rule, applied without changing the prespecified numeric thresholds after they were supplied`

既存の artifact は変更せず、close-out 用の新規 artifact に経緯を記録する。

- `artifacts/b31_target_feasibility_closeout_v1.md`
- `artifacts/b31_target_feasibility_closeout_v1.json`

close-out には次も書く。**【v2】**

- age は欠損率だけで FAIL だったが、この cohort では基準を変えて再判定しない。
- 前回の推奨（primary は sex、secondary は age）は、この判定で置き換える。

# A2. decodability 結果の追補 【v2】

凍結済みの `b31-probe-results-v1` と既存の summary は変更しない。追補を別ファイルで作る。

- `artifacts/b31_probe_results_addendum_v1.md`
- `artifacts/b31_probe_results_addendum_v1.json`
- 冒頭に「primary の結果を見た後に追加した post hoc の記述」と明記する。

計算（primary：mean1024_K18）。commit 済みの OOF 予測だけを使う。

- b：747h が正解で 22373h が不正解の被験者数
- c：747h が不正解で 22373h が正解の被験者数
- 整合確認：b − c = 5（99 − 94）。一致しなければ中止して報告する。
- exact McNemar（両側）：n = b + c、p = min(1, 2 × Σ_{k=max(b,c)}^{n} C(n,k) × 0.5^n)。n = 0 なら p = 1。
- sensitivity の3つ（K16、temporal4096、meansd2048）は、OOF 予測が保存されている場合だけ同じ計算をする。

追補に必ず書く文：

1. 表現は「22373h では study/provenance decodability が低い方向を示した」までとし、「有意に低下した」とは書かない。
2. 事前登録済みの bootstrap CI は、学習済み classifier の OOF 予測を固定した条件のもとで、被験者を再標本化した CI である。classifier の再学習、checkpoint の seed、pretraining の確率的な変動による不確実性は含まない。
3. bootstrap の再標本化の単位と、study による層別の有無を、事前登録と実装のとおりに記載する。

# B. 現在の未 commit 成果物を commit

現在 uncommitted の、

- downstream target feasibility
- causal reliance draft
- target acceptance criteria / result
- 関連 script

を確認し、既存の結果を変更せず commit する。A と A2 の成果物も含める。

- 推奨 tag：`b31-target-feasibility-v1`（**【v2】** これは記録の確定なので打ってよい。設計の freeze を示す tag は打たない）
- branch：`research/readyneuro-domain-audit`
- local only。push しない。
- raw、embedding、checkpoint、HF cache は git に入れない。

# C. decodability pilot の person-overlap 問題を別解析として計画する

凍結済みの primary decodability result（`b31-probe-results-v1`）は絶対に書き換えない。

新たに判明した ds005713 の known person overlap を記録する。

- b31 `sub-080`：training 側に follow-up `sub-080fu` が存在
- b31 `sub-029fu`：training 側に baseline `sub-029` が存在

この2人は既存の primary 結果には残す。

後日実行する post-hoc sensitivity として、同じ study の凍結済み ranking から次順位の eligible な b31 subject へ replacement し、

- 21 study × 5 subjects
- 同じ rest / run / clip の規則
- 同じ representation
- 同じ fold / probe family

で再評価する計画だけを作る。

replacement の候補は model output を見ず、既存の ranking と known-person-overlap の情報だけで決める。raw の取得、embedding の抽出、probe の再実行はまだしない。

成果物：

- `artifacts/b31_known_person_overlap_sensitivity_plan_v1.md`
- `artifacts/b31_known_person_overlap_replacements_v1.csv`

表現は `known-person-disjoint sensitivity` とし、すべての cross-study 同一人物を完全に排除できたとは主張しない。

# C2. person overlap の機械的な確認 【v2】

ds005713 以外でも同じ問題がないかを、metadata だけで確認する。model output は使わない。

- 対象：21 study。
- 使うもの：被験者 ID、session の情報、participants.tsv、dataset の説明文。
- 確認する内容：同一人物が複数の被験者 ID で登録されている既知のパターン（`fu` などの接尾辞、baseline / follow-up の対応、他の dataset との対応の記載）。
- metadata から対応が確定できるもの → `known`。b31 側の被験者に training 側の counterpart があれば、C の replacement 計画と F の除外に反映する。
- 確定できないもの → `unknown` として記録し、除外しない。
- 出力：`artifacts/b31_person_overlap_scan_v1.csv`
- **F の集計より前に行う。**

---

# D. decodability baseline を post-hoc descriptive baseline として計画する

既存の decodability pilot は事前登録済みだが、以下の baseline は結果を見た後に追加するため、`post-hoc descriptive baselines` と明示する。

primary の結論を書き換える目的ではない。0.94 という study decodability が、

- 入力データ自体
- architecture
- pretraining

のどこから来るかを解釈するための補助解析である。

## D1. metadata-only acquisition uniqueness

classifier は使わない。

21 の primary study について、study-level の core acquisition signature を作る。原則として、利用可能な次の metadata だけを使う。

- original RepetitionTime
- Manufacturer
- ManufacturersModelName
- MagneticFieldStrength

値が欠損している場合は `missing` として保持し、推測しない。

報告するもの：

- 21 study 中、完全に一意な signature を持つ study の数
- 同一の signature を共有する最大の study 数
- 各 field 単独の unique count
- missing pattern

これだけを記述的に報告する計画とする。

## D2. preprocessed-input simple-statistics baseline

学習済み encoder を使わず、凍結済みの K=18 clip の preprocessed input `x` と `coord` だけから特徴を作る。

各 clip について、次の18特徴を固定する。

signal distribution：
1. mean
2. standard deviation（ddof=0）
3. median
4. q05
5. q25
6. q75
7. q95
8. fraction <= −2.99
9. fraction >= +2.99

temporal change：
10. mean absolute first temporal difference
11. standard deviation of first temporal difference（ddof=0）

geometry：
12. valid patch count N
13–15. coord x / y / z の mean
16–18. coord x / y / z の standard deviation（ddof=0）

各 subject について、K=18 clips を算術平均して 18D にする。

study-decoding probe は既存の primary と完全に同じにする。

- frozen outer folds
- frozen inner folds
- StandardScaler
- same logistic regression
- same C grid
- balanced accuracy primary

まだ実行しない。

## D3. random-init CortexMAE baseline

pretrained weight をロードせず、同じ encoder architecture を random initialization から作る。

固定 seed：101、202、303、404、505（5 seeds）。

各 seed で、weight initialization 直後の state_dict の sha256 を保存できる仕様にする。

input、K=18、global mean1024 pooling、subject aggregation、probe procedure は、pretrained の primary と完全に同じにする。

まだ forward しない。

## D4. baseline の解釈閾値

105 subjects では、1 subject = 0.0095238 accuracy。

結果を見てから閾値を決めないため、**10 subjects 相当 = 10/105 = 0.095238** を material difference threshold として固定する。

**simple-statistics baseline（D2）【v2：読み方を片側に変更】**

18特徴は入力に含まれる情報の下限にすぎない。高ければ「入力の構造で足りる」と読めるが、低くても「入力に study 情報がない」とは言えない。checkpoint ごとに次のとおり読む。

- pretrained BAcc − simple-stat BAcc < 0.095238
  → `no material separation at this sample size`（18個の要約統計だけで、pretrained と同程度に study を識別できる）
- pretrained BAcc − simple-stat BAcc >= 0.095238
  → `simple statistics below pretrained; not interpreted`（pretraining の寄与とは解釈しない）

**random-init baseline（D3）**

- pretrained BAcc − random-init の 5-seed 平均 BAcc >= 0.095238、かつ 5 seed 中少なくとも 4 seed で差の方向が同じ
  → `materially above random-init baseline`
- それ以外
  → `not materially separated`

p 値だけで「違う」とは判定しない。exact paired McNemar は補助的に計算できる仕様としてよいが、materiality rule を置き換えない。

---

# E. causal-reliance v1 では age を使わない

現時点の v1 causal-reliance では、

- primary target candidate = sex
- age = 使用しない

とする。age は missing が多く、study による説明率が高く、最初の causal analysis には不向きである。age を後から使う場合は、別 version の freeze を必要とする。

# F. 新しい sex-balanced causal cohort の metadata-only feasibility

同じ21の resting-state study の b31 held-out subjects 全体を対象に、metadata だけで新しい causal cohort を設計する。raw の追加 download は禁止。

candidate subject の条件：

1. b31 holdout
2. plain resting-state eligible
3. binary sex が metadata で明確
4. known training-person overlap がない（**【v2】** C2 で `known` となったものを含む）
5. ds005405 は含めない
6. その他の既知の flag は保持するが、自動では除外しない

ds005713 については、baseline / follow-up の対応が判明している subject で、training 側に counterpart がある場合、candidate から除外する。

cross-study の person overlap が完全には確認できない問題は、`unknown` として残す。

subject の選択は model output を使わず、

`SHA256(study_id|subject_id|sex|b31-causal-sex-v1)`

の昇順とする（全 tier で共通）。

tier は **A+ → A → B → NO-GO** の順に、機械的に評価する。

## Tier A+ 【v2】

study 内に female >= 10、male >= 10 がある study を eligible とする。

各 eligible study から exactly female 10、male 10 を選ぶ（study あたり 20 subjects）。

Tier A+ の eligible study が **12 study 以上** なら、Tier A+ を causal v1 cohort として採用し、全 eligible study を使用する。Tier A+ に届かない study は使わない。

理由：12 study × 20人 = 240人以上となり、Tier A で得られる最大の人数（21 study × 10人 = 210人）を必ず上回る。sex predictor の学習に使える人数が、この設計で最も不足しやすい。

## Tier A

Tier A+ の eligible study が12未満の場合のみ評価する。

study 内に female >= 5、male >= 5 がある study を eligible とする。

各 eligible study から exactly female 5、male 5 を選ぶ（study あたり 10 subjects）。

Tier A の eligible study が **8 study 以上** なら、Tier A を採用し、全 eligible study を使用する。

## Tier B

Tier A の eligible study が8未満の場合のみ評価する。

female >= 4、male >= 4 の study を eligible とする。

各 study から exactly female 4、male 4 を選ぶ（study あたり 8 subjects）。

Tier B の eligible study が **10 study 以上** なら、Tier B を採用する。

## NO-GO

どの tier も満たさなければ、

`SEX-BALANCED CAUSAL COHORT = NO-GO`

とし、これ以上条件を緩めない。

## fold

- Tier A+ **【v2】**：5-fold。各 study・各 sex について、hash 順の10人を、順位 r（0始まり）に対して fold `r mod 5` に割り当てる。各 test fold には、各 study から female 2、male 2 が入る。
- Tier A：5-fold。各 study・各 sex について、hash 順の5人を fold 0..4 へ1人ずつ割り当てる。各 test fold には、各 study から female 1、male 1 が入る。
- Tier B：4-fold で同様。

この fold を、downstream predictor、study eraser、control、completeness probe のすべてで共通に使う。

## 参考表 【v2】

tier ごとに、eligible study の数、総人数、除外した人数（理由別）を表にする。判定には上の規則だけを使う。

---

# G. causal-reliance で答える問いを限定する

主張の対象：

`frozen CortexMAE representation上で学習された線形sex predictorが、linearly identifiable study/provenance componentにどの程度依存しているか`

**【v2】cohort の限定を plan に明記する。**

- この問いは、**study と sex を設計上独立にした cohort**（各 study で男女同数）についてのものである。
- この cohort では、predictor が study を近道として使う理由が設計上ない。測っているのは、sex predictor の重みと study subspace の重なりであり、study と sex が相関するデータで生じる shortcut 依存の大きさではない。
- 依存が material でなかった場合に言えるのは「均衡した cohort では依存が小さい」までである。「CortexMAE の表現は provenance に対して頑健である」とは言わない。

以下とは言わない：

- CortexMAE 本体が因果的に study へ依存する
- scanner effect
- site causal effect
- biological causal effect

# H. primary reliance definition を固定する

primary は **fixed-head causal reliance** とする。

各 outer fold で、training subjects だけを使い、

1. original Z から sex predictor `f_Y` を fit
2. original Z + study label から study eraser `E_study` を fit

test subjects について、

- original：`f_Y(Z_test)`
- erased：`f_Y(E_study(Z_test))`

を比較する。predictor `f_Y` は、erased representation で再学習しない。これが primary。

erased representation 上で predictor を再学習する解析は、`recoverability after erasure` として secondary に分離する。

**【v2】`f_Y` の仕様を固定する。**

- StandardScaler（outer training で fit）＋ L2 logistic regression。
- C grid は、primary decodability の probe と同じ。
- C は、outer training の中の inner CV（study × sex で層別）で、log loss が最小のものを選ぶ。primary の estimand が log loss なので、選択の基準も log loss にそろえる。
- test の被験者は、scaler の fit にも C の選択にも使わない。

# I. downstream predictor floor gate

causal reliance は、元の representation で sex prediction 自体が十分に成立している場合だけ計算する。

OOF prediction で、

1. pooled balanced accuracy >= 0.60
2. study ごとに算出した balanced accuracy の単純平均 >= 0.60

の両方を満たすこと。

片方でも満たさなければ、

`DOWNSTREAM SEX SIGNAL FLOOR = FAIL`

として、causal-reliance の estimand を計算・解釈しない。結果を見て閾値は変更しない。

# J. LEACE の n<p 対応を固定する

1024D で training の n が小さいため、raw empirical covariance の逆行列は使わない。

primary の LEACE では、

- outer-training subjects のみ
- feature の center も training のみ
- covariance estimator = Ledoit-Wolf shrinkage
- float64 で fit
- study label = one-hot
- test の study label は fit に使用しない
- test の feature には、training で fit した同一の affine transform だけを適用

とする。PCA で結果を見ながら次元を選ばない。

numerical eigendecomposition で必要な場合の eigenvalue floor は、`1e-8 × largest eigenvalue` に固定する。

LEACE transform の数値 rank と condition number を保存する。

実装前に、synthetic data で unit test を行う。**【v2】内容は次の3つ。**

1. n > p の synthetic data で、empirical covariance を使った場合に、reference の LEACE の式と一致する。
2. Ledoit-Wolf を使った場合に、fit に使ったデータ上で、消去後の特徴と one-hot の study label の交差共分散が、許容誤差の範囲で 0 になる。
3. 同じ入力と seed で、結果が一致する（決定的である）。

まだ real data には fit しない。

# K. cross-fitting

study subspace の推定と、評価する subject を完全に分ける。

各 outer fold で、

- eraser fit = outer training のみ
- downstream predictor fit = outer training のみ
- test = outer held-out subjects のみ

test subject の study label は、eraser の fit にも parameter の選択にも使用禁止。hyperparameter の選択がある場合は、outer training の中だけで行う。

# L. Y-stratified pseudo-study control

巻き添え消去の control として、primary control を作る。

outer training subjects について、**sex strata 内で study label を permute** する。female の中、male の中でそれぞれ study label を置換し、sex と study label の構成関係を保存しつつ、実際の study と feature の対応を壊す。

この pseudo-study label で、同じ LEACE を fit する。

- 回数：100 controls / outer fold
- seed：424242（permutation index から決定的に派生 seed を作る）
- primary control effect は、100 controls の平均

# M. distortion/rank-matched random control

secondary control として、study LEACE が除去した effective rank と同じ rank の random subspace removal を作る。

random orthonormal basis は、outer training の feature 空間上で生成する。

training subjects 上の RMS L2 displacement が study LEACE と一致するよう、projection strength を決定的に scale する。

- 100 controls / outer fold
- seed：515151

結果を見て control を選び直さない。

実装上、必要な scale が 1 を超えるなどの問題が起きる場合の扱いを、real data の実行前に synthetic test で固定し、勝手に変更しない。**【v2】** 固定した扱いは、`artifacts/b31_cc_design_decisions_v1.md` に記録する。

# N. primary causal-reliance estimand

loss は binary cross-entropy / log loss。

各 test subject について、

`Delta_study = Loss(f_Y(E_study(Z)), Y) - Loss(f_Y(Z), Y)`

Y-stratified pseudo-study control について、`Delta_pseudo` を同じ方法で計算し、100 controls で平均する。

primary estimand：

`Excess_reliance = Delta_study - mean(Delta_pseudo)`

primary report は、

1. pooled Excess_reliance
2. study ごとに計算した Excess_reliance の単純平均

の両方。study sizes は設計上等しいが、両方を報告する。

secondary：

- balanced accuracy change
- mean predicted probability for true class change
- random-control-adjusted effect（`Delta_study − mean(Delta_random)`）

## 判定規則 【v2】

**符号では判定しない。大きさで読む。**

理由：各 study で男女同数の cohort では、消去による logit のずれが男女に同じ向きにかかり、log loss は二次の効果で増える。`Delta_study` は正に偏るので、`Excess_reliance > 0` だけでは依存の証拠にならない。

定義：

- `L0`：original の OOF log loss（pooled）
- `L_ref = ln 2`：男女同数なので、定数予測の log loss
- `S0 = L_ref − L0`：predictor の skill

規則：

1. `S0 <= 0` の場合 → `LOG-LOSS SKILL = ABSENT`。Excess_reliance は数値を報告するが、解釈しない。
2. `S0 > 0` の場合、
   - pooled の `Excess_reliance / S0 >= 0.50`、かつ
   - study ごとの Excess_reliance の単純平均 `/ S0 >= 0.50`

   を満たせば → `material fixed-head reliance on the study component`
   （消去によって、predictor の skill の半分以上が失われる）

   それ以外 → `no material reliance at this sample size`
3. random-control-adjusted effect にも、同じ 0.50 の規則を当てはめる。pseudo-study control と結果が食い違う場合は `control-dependent` と書き、study に固有の依存とは解釈しない。
4. O が INCOMPLETE の場合、`material` は下限として報告し、`no material` は `inconclusive due to incomplete removal` と書く。
5. R の CI は判定に使わない。

結果を見て閾値は変更しない。

# O. removal completeness gate 【v2：確認方法を差し替え】

**元の方法は使わない。** 元の案は「erased outer-training で probe を fit し、erased outer-test で評価する」だった。しかし LEACE は、fit に使った被験者の上で、特徴と study label の交差共分散を厳密に 0 にする。そのため、この probe は定数予測になり、held-out に study 情報が残っていても chance しか出ない。gate が必ず PASS になる。

**差し替え後の手順。**

1. 各 outer fold k で、outer training だけで fit した `E_study,k` を、fold k の held-out subjects に適用する。全 subject について、自分を fit に含まない eraser で消去した特徴（out-of-fold erased 特徴）を得る。
2. out-of-fold erased 特徴を全 fold 分まとめ、fresh linear study probe を、同じ fold 構造で交差検証する（fold k を test、残りを train）。
3. probe は primary decodability と同じ probe family（StandardScaler、same logistic regression、same C grid）。C の選択は、probe の training 側だけで行う。
4. eraser は refit しない。

chance = 1 / number_of_studies

primary completeness criterion（閾値は元のまま）：

post-erasure の held-out study BAcc が、

1. `chance + 0.05` 以下、かつ
2. study-label permutation null の 95th percentile 以下

の両方を満たすこと。

permutation：100回、seed 626262。fold × sex の層の中で study label を置換し、out-of-fold erased 特徴は固定したまま、probe の交差検証をやり直す。

満たさない場合：

`REMOVAL COMPLETENESS = INCOMPLETE`

として、reliance estimate は `lower-bound / inconclusive due to incomplete removal` と扱う（読み方は N の規則4）。結果を見て閾値を変更しない。

**限界として plan に書くこと。** probe の training 側の特徴を作った eraser は、probe の test 側の subject を fit に含んでいる。そのため、この確認は残存する study 情報を過小に見積もる可能性がある。

# P. intervention validity / off-manifold QC

各 outer test subject について、

- L2 displacement
- relative L2 displacement
- vector norm before / after
- training distribution からの Mahalanobis distance
- nearest-neighbor distance

を記録する。study LEACE、pseudo-study control、random control の分布を比較する。

結果を見て除外の threshold を作らない。QC は記述的に報告する。

# Q. recoverability after erasure

secondary analysis のみ。

erased training representation で sex predictor を再学習し、erased test で評価する。

fixed-head reliance とは混同せず、`recoverability after study-information erasure` と表記する。primary の causal-reliance の結論を置き換えない。

# R. confidence interval

primary の Excess_reliance について、conditional descriptive CI として、study cluster bootstrap 10,000回を計画する。

- seed：161803
- study を replacement ありで再標本化し、選ばれた study 内の subject effect を集計する。

これは、

- pretrained seed uncertainty
- eraser refit uncertainty
- full training-pipeline uncertainty

を含まないことを明記する。「因果効果の完全な CI」とは呼ばない。

**【v2】** study の数が少ない場合（目安として20未満）、cluster bootstrap の CI は狭くなりやすく、再標本化の回数を増やしても補えない。この CI は記述としてだけ報告し、判定には使わない。判定は N の規則だけで行う。

# S. 解析 checkpoint

最初の causal pilot は引き続き、

- readyneuro-747h/seed42
- readyneuro-22373h/seed42

のみ。6 scale / multiple seed への拡張は、この pilot の後に別の freeze とする。

---

# T. 今回作る成果物

real analysis を実行せず、以下を新規作成する。

1. `artifacts/b31_decodability_posthoc_baseline_plan_v1.md`
2. `artifacts/b31_decodability_posthoc_baseline_config_v1.yaml`
3. `artifacts/b31_causal_sex_cohort_feasibility_v1.csv`
4. `artifacts/b31_causal_sex_cohort_plan_v1.md`
5. `artifacts/b31_causal_reliance_plan_v1.md`
6. `artifacts/b31_causal_reliance_config_v1.yaml`
7. 必要な fold 候補の CSV（tier の採否が metadata だけで確定した場合のみ生成）
8. synthetic test / validation script
9. 本番用 script の骨格（real data では実行しない）

**【v2】追加：**

10. A、A2、C、C2 の成果物（各節に記載のファイル）
11. `artifacts/b31_cc_design_decisions_v1.md`（CC が自分で決めた設計判断の一覧）
12. この指示書の全文（既存の指示書の置き場。なければ `artifacts/` 直下）
13. 監査用 zip
    - 名前：`b31_audit_nextstage_causal_design_v2_<実行日YYYYMMDD>.zip`
    - 中身：この指示書、今回の新規 artifact と script の一式、synthetic test の log、`git log`（直近20件）、`git status`、tag の一覧、新規ファイルの sha256 一覧
    - 保存先：repo 内の既存の監査用の置き場（なければ `artifacts/audit/`）
    - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
    - zip を git に入れるかどうかは、既存の扱いに合わせる。

plan と config は commit してよいが、freeze を示す tag は打たない。

# U. heavy job policy

本番計算は CC から開始しない。

各本番 script について、最後に次をまとめる。

- 推定所要時間（1時間を超えるもの、3時間を超えるものを明示する）
- CPU / GPU / RAM の予想
- output 先
- log 先
- resume の可否
- failure 時の再開方法

ユーザーが後日ターミナルから実行するための `tmux` コマンドを提示する。今回はそのコマンドを実行しない。

# V. validation

real model output を新たに生成せず、synthetic data で最低限、以下を test する。

- sex-balanced fold（**【v2】** Tier A+、A、B のそれぞれ）
- no subject leakage
- no study-label leakage into eraser test
- Ledoit-Wolf LEACE numerical stability（J の unit test 3つを含む）
- pseudo-study permutation preserves sex strata
- random control rank
- distortion matching
- fixed-head vs retrained-head がコード上で分離されている
- completeness probe に leakage がない
- deterministic seeds
- deterministic cohort ranking
- existing artifacts unchanged

**【v2】追加：**

- completeness gate の陽性対照：
  - 消去していない特徴を渡すと INCOMPLETE を返す。
  - study の差の一部の rank だけを消去した特徴を渡すと INCOMPLETE を返す。
  - n が p より十分大きく、消去が効く synthetic data では COMPLETE を返す。
  - 同じデータで、元の方法（erased training で fit する probe）が chance を返すことを記録する（元の方法を使わない根拠）。
- N の判定規則：`S0 <= 0` の分岐、`material` と `no material` の分岐、`control-dependent` の分岐が、仕様どおりに動く。
- `f_Y` の C の選択に test の被験者が使われていない。

# W. 最終判定

最終報告（日本語、簡潔に）では、以下を明示する。

1. 105人 target feasibility の close-out
2. **【v2】** A2：b、c、exact McNemar の p
3. **【v2】** Tier A+ の study 数
4. Tier A の study 数
5. Tier B の study 数
6. 採用する causal cohort の tier
7. study 数 / subjects 数
8. known person-overlap の除外数（**【v2】** C2 で新たに見つかったものを分けて示す）
9. causal v1 が実行可能か
10. post-hoc baseline plan が freeze 可能か
11. unresolved の metadata / person-overlap の問題
12. **【v2】** CC が自分で決めた設計判断の一覧（`b31_cc_design_decisions_v1.md` の要約）
13. **【v2】** 本番 script ごとの推定所要時間（1時間超、3時間超を明示）
14. **【v2】** 監査用 zip の2つの場所と sha256
15. 本番計算は一切開始していないこと

最後に、

`CAUSAL DESIGN FREEZE = YES / PARTIAL / NO`

を判定する。**【v2】** これは「freeze できる状態かどうか」の判定であり、YES でも freeze の tag は打たない。設計の確定は、本人が成果物と設計判断の一覧を確認した後に行う。

YES でも停止する。

raw download、random-init forward、LEACE、classifier の本番学習、baseline の計算、causal-reliance の計算は、一切開始しない。
