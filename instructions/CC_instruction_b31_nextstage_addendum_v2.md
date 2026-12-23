# CC 追加指示：b31 次段階の設計（v2）に続く追加作業（addendum v2）

- 作成日：2026-11-27
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 前提：`CC_instruction_b31_nextstage_causal_design_v2.md`（以下 v2）の作業を、W の最終報告まで終えてから着手する。
- v2 の禁止事項はすべてそのまま適用する。この追加指示と v2 が食い違う場合は、v2 を優先する。
- v2 の最終報告は v2 の分として先に出す。この追加分は別の報告にする。
- **この addendum v2 は addendum v1 を置き換える。** addendum v1 をすでに受け取っている場合は、v1 の X4 を破棄し、この v2 の X4 に従う。X1〜X3 は v1 と同じ。X5 は zip の名前だけが変わる。
- 【addendum v2】と付いた箇所が、addendum v1 からの変更・追加。

## 0. 位置づけ

本人が2日間不在の間に進められる、**real data の解析を伴わない準備**だけを行う。

- 設計、閾値、tier の規則は変更しない。
- 気づいた設計上の問題は、直さずに報告する。
- 判断が必要になったら最小限の判断をして進み、`artifacts/b31_cc_design_decisions_v1.md` に追記する。

## 予想時間

| 作業 | 内容 | 予想時間 |
|---|---|---|
| X1 | 追加取得の準備（実行しない） | 30〜45分 |
| X2 | 環境の記録 | 10分 |
| X3 | 既存結果の数値の照合 | 15〜20分 |
| X4 | 設計の simulation（synthetic のみ） | 実装 60〜90分＋実行 60分以内 |
| X5 | commit、監査用 zip、報告 | 10分 |

- 合計：CC の作業として 3〜4 時間程度。
- 本人がターミナルから実行するもの：**なし**。
- X4 の実行は、calibration を含めて合計60分以内、thread 数は8以下。これを超える計算はしない。

作業は X1 → X2 → X3 → X4 → X5 の順に行う。X4 で問題が起きても、X1〜X3 の成果物は X5 で確定させる。

---

## X1. 追加取得の準備（実行しない）

v2 の F で tier が採用された場合だけ行う。NO-GO の場合は行わず、その旨を報告する。

1. 採用された cohort の subject のうち、raw が未取得のものを一覧にする（study、subject、file、size）。size は取得元の metadata から得る。**download はしない。**
2. v2 の C の replacement 候補についても、同じ一覧を作る。
3. 本人がターミナルから実行するための取得コマンド列を作る。
   - `tmux` の中で実行する形にする。
   - 途中で止まっても再開できる形にする。
   - pilot の取得と同じ方式、同じ保存先の規則にする。
4. 取得後の照合 script を作る（file 数、size、checksum、`.part` が残っていないこと、read-only にすること、manifest の作成）。pilot の照合と同じ形式にする。
5. 見積もりを出す。根拠は pilot の実測 log とする。
   - 総容量と、保存先の空き容量
   - 取得の所要時間
   - embedding 抽出の所要時間（2 checkpoint。GPU 1基の場合と2基の場合）
   - 1時間を超える工程と、3時間を超える工程を明示する

出力：

- `artifacts/b31_causal_cohort_acquisition_plan_v1.md`
- `artifacts/b31_causal_cohort_acquisition_list_v1.csv`
- `scripts/` に取得コマンド列と照合 script（**実行しない**）

## X2. 環境の記録

解析環境を記録する。pilot の時点の記録がすでにある場合は、差分だけを書く。

- OS、Python、主要 package の version（pip または conda の一覧）
- CUDA、driver、GPU
- repo の commit、依存する外部 repo の commit
- checkpoint の sha256 と取得元の revision
- dataset の取得元と revision

出力：`artifacts/b31_environment_snapshot_v1.md` と `.json`

## X3. 既存結果の数値の照合

凍結済みの decodability pilot について、summary に書かれた数値が、commit 済みの結果ファイルから再現できるかを確認する。**再学習はしない。新しい model output は作らない。**

1. `artifacts/b31_probe_results_summary_v1.md` に出てくる数値を一覧にする。
2. 数値ごとに、根拠となる結果ファイルと、その中の位置を対応づける。
3. OOF 予測から再計算できるもの（balanced accuracy、macro-F1、accuracy、fold 別の値、正解数）は再計算し、summary の値と一致するか確認する。
4. 再計算できないもの（bootstrap、permutation）は、結果ファイルの値と summary の値が一致するかだけを確認する。

出力：`artifacts/b31_probe_results_number_ledger_v1.csv`（数値、出所、再計算の可否、一致・不一致）

不一致があれば、修正せずに報告する。既存の artifact は変更しない。

---

## X4. 設計の simulation（synthetic のみ）

### 目的

v2 で固定した閾値（I の 0.60、N の 0.50、O の `chance + 0.05`）が、正解のわかっている synthetic data でどう振る舞うかを、freeze の前に確認する。

- **real data は一切使わない。** 既存の embedding も読まない。
- 結果は予備的なものであり、scenario に依存する。real data での結果の予測ではない。plan にその旨を書く。

### scenario の軸

- 次元：p = 1024。
- 構成：
  - (a) Tier A の最小構成：8 study × 男女各5人
  - (b) Tier A+ の最小構成：12 study × 男女各10人
  - (c) v2 の F で採用された tier の実際の構成（(a)(b) と異なる場合のみ）
- noise の spectrum：a = 0（等方）と a = 1（減衰）。
- sex の信号の強さ：ideal accuracy 0.70 と 0.90 の2水準。
- sex の方向と study subspace の重なり：ρ = 0、0.5、1。
- sex と study は独立（設計どおり、各 study で男女同数）。

### X4-1. 生成は whitened space で定義する 【addendum v2】

noise covariance Σ の固有値を λ_j ∝ j^(−a)（j = 1, …, 1024）とし、平均が 1 になるよう正規化する。

まず whitened coordinate 上で、

- noise ~ N(0, I)
- study mean
- sex signal

を生成し、最後に Σ^(1/2) を掛けて観測特徴 X を作る。

`x_i = Σ^(1/2) ( m_study(i) + y_i × (δ/2) × u + ε_i )`、`y_i ∈ {+1, −1}`、`ε_i ~ N(0, I)`

これにより、

- sex separation δ
- study subspace との重なり ρ

は whitened metric 上で定義される。

sex separation は固定値とする。

- ideal accuracy 0.70：δ = 1.0488010254
- ideal accuracy 0.90：δ = 2.5631031311

男女の平均 shift は、それぞれ ±δ/2 × u とする（どちらの性を + にするかは固定して記録する）。

**補足（実装依存を減らすための具体化）。**

- Σ の固有ベクトルは、seed から決定的に生成した random な直交行列 Q とする（Gaussian 行列の QR 分解。R の対角が正になるよう符号を固定する）。
- Σ = Q diag(λ) Qᵀ、Σ^(1/2) = Q diag(√λ) Qᵀ（対称な平方根）とする。
- **Σ を座標軸に沿った対角行列にしない。** 対角だと StandardScaler で打ち消され、a = 1 が a = 0 とほぼ同じになる。
- a = 0 では Σ = I とする。

### X4-2. study mean の配置を固定する 【addendum v2】

S studies の平均は、whitened space 内の S − 1 次元部分空間に置いた **centered regular simplex** とする。

- 全 study の mean norm と study 間 distance が対称になるようにする。任意の random な study mean 配置にはしない。
- 各頂点の norm を γ とする（重心は原点）。このとき study 間の距離はすべて γ × √(2S/(S−1)) になる。
- simplex を 1024 次元へ埋め込む orthonormal basis は、scenario / replicate の seed から決定的に生成する。
- u_in は、この study subspace 内の単位方向とする。
- u_out は、同じ subspace に直交する単位方向とする。
- u_in と u_out は、どちらも seed から決定的に生成する。
- sex の方向は `u = √ρ × u_in + √(1−ρ) × u_out` とする。

### X4-3. study-signal magnitude の calibration を replicate から分離する 【addendum v2】

study decoding BAcc がおおむね 0.9 以上になる study mean scale γ は、本 simulation の replicate を見ながら毎回調整しない。

本番の replicate とは独立した synthetic calibration seed を使い、事前に固定した有限の grid から、「calibration で BAcc >= 0.90 となる最小の γ」を1つだけ選ぶ。その γ を全 scenario・全 replicate で固定する。

calibration：

- real data は使わない。
- sex signal は入れない（δ = 0）。
- X4 全体の60分制限に含める。
- grid、seed、得られた γ を artifact に記録する。
- calibration の結果を見て grid を追加しない。

適切な γ が grid 内に存在しなければ、勝手に grid を拡張せず、未決事項として報告する。その場合、本番の simulation は実行しない。

**補足（実装依存を減らすための具体化）。**

- γ の定義：whitened space での各 study 平均の norm（X4-2 のとおり）。
- grid：γ ∈ {2, 3, 4, 5, 6, 8, 10, 12, 16}
- calibration seed：314159 を起点にする（本番の seed 系列とは別）。
- 評価する組合せ：構成 (a)(b) × a = 0, 1 の4通り。
- 各組合せについて 5 replicate を作り、消去前の study decoding BAcc の平均を出す。probe は v2 と同じ study probe とし、simulation で認めた簡略化を同じように適用する。
- grid を小さい順に評価し、**4通りすべてで平均 BAcc >= 0.90 となった最初の γ** を採用して止める。
- 各 γ・各組合せの BAcc を記録する。

### X4-4. simulation は validation であり、calibration ではない 【addendum v2】

X4 の最終的な simulation の結果を見て、I / N / O の閾値、tier の規則、control の定義を、この作業中に変更しない。

問題が見つかった場合は、`design concern` として報告するだけにする。

後日、本人が変更すると判断した場合は、v3 として別 version を作り、real-data 解析の前に再 freeze する。

### 解析

各 replicate に、v2 の手順をそのまま適用する（fold、`f_Y`、Ledoit-Wolf LEACE、pseudo-study control、random control、I の floor gate、N の判定規則、O の criterion 1）。

計算量を抑えるため、simulation に限って次の簡略化を認める。簡略化した点は、すべて記録する。

- control は各 20 回（本番は 100 回）。
- O の permutation は省略し、criterion 1（`chance + 0.05` 以下）だけを評価する。
- C grid は 3 点に減らしてよい。
- 数学的に等価な高速化（学習データが張る部分空間への射影など）は使ってよい。

### 計算量の管理

1. 実装後、1 scenario × 5 replicate で所要時間を測る。
2. calibration（X4-3）を含めた合計が 60 分、8 thread 以内に収まるよう、scenario あたりの replicate 数を決める（最低 30）。
3. 必ず実行する scenario：構成 (a)(b) × a = 1 × ideal accuracy 0.70 と 0.90 × ρ = 0 と 1（8 scenario）。【addendum v2】
4. 収まらない場合は、次の順で scenario を削る：構成 (c) → a = 0 → ρ = 0.5。【addendum v2】
5. 本番の seed は 271828 を起点に、scenario と replicate の番号から決定的に作る。
6. 60 分で打ち切り、そこまでの結果で報告する。バックグラウンドで続けない。

3 と 4 の変更理由：whitened space で定義すると、sex の信号は 1024 次元に薄く広がる。この場合、ideal accuracy 0.70 の scenario は、I の floor gate をほとんど通過しない見込みである。floor を通過しないと N の判定規則を評価できないため、0.90 の scenario を必ず実行する側に入れた。

### 報告するもの（scenario ごと）

- floor gate を通過した割合と、通過した replicate の数
- `S0 <= 0`（`LOG-LOSS SKILL = ABSENT`）になった割合
- floor を通過し `S0 > 0` だった replicate のうち、
  - pseudo-study control 基準で `material` になった割合
  - random control 基準で `material` になった割合
  - `control-dependent` になった割合
- `Excess_reliance / S0` の中央値と 5〜95% の範囲
- `REMOVAL COMPLETENESS = INCOMPLETE` になった割合
- 消去の前後の study decoding BAcc

floor を通過した replicate が 10 未満の scenario では、`material` の割合を「評価不能」と書く。【addendum v2】

特に次の2点を、報告の冒頭に書く。

1. ρ = 0（sex の方向が study subspace と直交）で、`material` がどのくらいの割合で出るか。
2. ρ = 1（sex の方向が study subspace の中）で、`material` がどのくらいの割合で出るか。

### 限界として plan に書くこと 【addendum v2】

- sex の信号は whitened space で全方向に薄く広がる。学習のしやすさは次元と人数でほぼ決まり、実際の embedding より厳しい条件である可能性がある。
- γ は「BAcc >= 0.90 となる最小値」である。実データの study の分離がこれより強い場合、ρ = 0 で `material` が出る割合は、simulation より高くなりうる。

### 出力

- `artifacts/b31_causal_design_simulation_v1.md`
- `artifacts/b31_causal_design_simulation_v1.csv`
- `artifacts/b31_causal_design_simulation_calibration_v1.csv`（grid、seed、各 γ の BAcc、採用した γ）【addendum v2】
- `scripts/b31_causal_design_simulation.py`

---

## X5. commit、監査用 zip、報告

1. X1〜X4 の成果物を commit する。freeze を示す tag は打たない。
2. この追加指示の全文を、v2 の指示書と同じ置き場に保存し、commit に含める。
3. 監査用 zip を作り直す。
   - 名前：`b31_audit_nextstage_causal_design_v2_addendum_v2_<実行日YYYYMMDD>.zip`
   - 中身：v2 の zip の中身に、この追加指示と X1〜X4 の成果物、simulation の log を加えたもの
   - 保存先：v2 の zip と同じ場所
   - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
   - v2 の zip は消さずに残す。
4. 報告（日本語、簡潔に）：
   - X1：追加取得の総容量、所要時間の見積もり（1時間超、3時間超の工程）
   - X3：不一致の有無
   - X4：冒頭の2点、採用した γ、実行した scenario と replicate 数、簡略化した点、`design concern`、未決事項
   - 監査用 zip の2つの場所と sha256
   - 本番計算と raw の取得は一切開始していないこと
5. ここで止める。
