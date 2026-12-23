# b31 評価 feasibility 監査（raw fMRI 取得前）

- 作成日: 2026-11-27
- 生成スクリプト: `scripts/b31_feasibility_audit.py`。チェック 5 件はすべて PASS で、集計値と合わせて `b31_evaluation_feasibility_checks.json` に記録しています。
- 再実行: `cd /home/test/CortexMAE-ReadyNeuro && uv run --no-sync python scripts/b31_feasibility_audit.py`
- 入力は 2 つです。
  - 前回の `pretraining_membership_audit.csv`（読み取りのみ。sha256 `91abeb11…`）
  - ReadyNeuro の `openneuro_rebuild_manifest.jsonl.gz`（sha256 `97885d0c…`）
- 前回の成果物 5 ファイルは、スクリプト実行の前後で sha256 が変わっていないことを確認しました。
- raw fMRI の取得、S3 の設定、embedding の抽出、checkpoint の inference は、いずれも行っていません。

**前提**: b31 は OOD とは扱わず、**subject-disjoint, study-overlapping holdout** として扱います。b31 の subject はどの checkpoint の training リストにも含まれていませんが、その study は（`ds003445` を除き）training に含まれています。

## 結論

| 問い | 判定 | 根拠（数値は public、つまり withdrawn を除いた study） |
|---|---|---|
| 評価デザイン | **Moderate** | 安定 exposure の study は 0 件で、Strong は不可能です。一方、5 人以上の held-out subject を持つ study が 35 あるので、Weak ではありません。 |
| study-decoding pilot に進めるか | **進める（条件付き）** | 35 study × 5 subject（175 subjects）で、study 単位の 35 クラス decoding が組めます。 |
| stable-exposure subset を primary にできるか | **できない** | 条件 A・B・C を満たす study は、完全一定でも、増加 +10%、+25%、+50% まで許容しても **0 件**です。 |
| stable と growing の比較 | **ご指定の形では不可能** | 747h から含まれる study はすべて単調に増加し、22373h まで増え続けます（頭打ちになる scale は 297 study すべてで 22373h）。代わりに、増加の大きさの違い（4.3 倍〜123 倍）を連続的な共変量として使えます。 |

## 1. b31 の study 別分布

全行は `b31_evaluation_feasibility.csv`（448 studies）にあります。列は study ID、b31 shard 数、unique subject 数、listed run 数、TR、task、全 scale に含まれるか、などです。

| b31 held-out subject 数の下限 | 全 b31 study | public | public かつ 747h から全 scale | 左に加えて license が open、評価 overlap なし | 該当 subject の合計（public・全 scale） |
|---|---:|---:|---:|---:|---:|
| ≥2 | 205 | 202 | 157 | 151 | 622 |
| ≥3 | 102 | 101 | 87 | 85 | 482 |
| ≥5 | 35 | 35 | **35** | **35** | 310 |
| ≥10 | 8 | 8 | 8 | 8 | 148 |
| ≥20 | 3 | 3 | 3 | 3 | 80 |

- b31 では shard 数と unique subject 数が全 study で一致します（b31 の subject が 2 batch にまたがる例はありません）。
- run 数は manifest に listed された数です。実際に保存された run 数はこれより少ない可能性があります（コーパス全体では 1,361 / 173,975 の run が保存段階で落とされています）。
- 5 人以上の 35 study は、すべて 747h から全 scale に含まれ、すべて public、open license（CC0 / PDDL / pd）で、評価ベンチマークとの overlap もありません。
- study-ID decoding への含意:
  - 最低限の条件（≥2）を満たす study は 157 あります。ただし 1 study あたり 2 人では、subject 単位の CV が「1 人で学習、1 人でテスト」になり不安定です。
  - ≥5 の 35 study が、実用的な最大のセットです。
  - ≥10 は 8 study しかなく、大きな多クラス問題にはなりません。

## 2. Training exposure の推移（study × scale）

`b31_exposure_trajectories.csv`（448 studies × 6 scales = 2,688 行）。

- **Primary（training リスト上の exposure）**: `train_shards`、`train_unique_subjects`、`train_runs_listed`、コーパス全体に占める subject の割合。
- **時間の推定**: `train_byte_est_hours` は `bytes / 183000 / 3600` で計算した**推定値**です。
  - HF subset の 672 shards で sidecar の実測時間と比べると、比の中央値 1.054、5–95% 範囲 0.87–1.26、最小 0.59、最大 3.09 でした。
  - shard 単位では ±25% 程度ずれるので、hours は記述用途に限り、判定には使っていません。
  - frame 数は manifest にないため計算していません。
- **sampler exposure（`EST_*` 列。推定値で、観測値ではない）**: 現行 loader が shard を一様に復元抽出すると仮定した値です。listed shard 1 つあたりの期待抽出回数は次のとおりです。

  | scale | 747h | 1520h | 2984h | 5919h | 11837h | 22373h |
  |---|---:|---:|---:|---:|---:|---:|
  | 期待抽出回数 | 152 | 75 | 38 | 19 | 9.6 | 5.1 |

  study ごとの期待 clip 抽出数は「25.6M × その study の時間の割合」として計算しています。学習した実際のコードと、そのときの dataloader の状態はないため、検証できません。

**構造上の重要な発見**: ReadyNeuro の batch は、study をまたいで層化されているように見えます。各 study の subject は b0〜b31 に分散しているので、batch を足すたびに、ほぼすべての study の subject 数が増えます。

- コーパス全体の subject 数の増加は **30.5 倍**（972 → 29,678）です。
- primary 35 study の増加は 7.8〜123 倍で、tertile の境界は 29 倍と 40.5 倍でした。
- その結果、**study がコーパスに占める割合はほぼ一定**です。22373h と 747h の比は、subject の割合で見ると中央値 1.21（0.26–4.03）、byte-hours の割合で見ると中央値 1.15 です。
- 学習量（step 数）は scale によらず固定です。そのため推定上は、**study ごとの期待 clip 抽出数も scale によらずほぼ一定**で、変わるのは **unique subject の多様性**（1 subject あたりの反復回数は 152 回から 5 回に減る）です。この解釈は sampler 推定に依存します。

## 3. Stable-exposure study の探索

条件: (A) b31 に held-out subject がいる、(B) 747h〜22373h の全 checkpoint に含まれる、(C) training subject 数が増えない、またはほとんど増えない。

| 許容する増加（22373h と 747h の比較） | 該当 study 数 |
|---|---:|
| 完全一定 | **0** |
| +10% 以内 | **0** |
| +25% 以内 | **0** |
| +50% 以内 | **0** |

- A・B を満たす 297 study の増加は、最小 4.33 倍（+333%）、中央値 23.5 倍です。
- 隣り合う scale の間だけに限定して探しても、途中で増加が止まる study はありません（頭打ち scale は全 study で 22373h）。
- 「747h より後の scale だけで安定」という緩い条件でも、該当はありません。

## 4. Growth の大小による比較（stable と growing の代わり）

全 study が増加し続けるため、「stable」群は作れません。primary 35 study の中での**相対的な**比較は可能です。

| 区分（primary 35 内） | 数 | 例（747h → 22373h の subject 数、b31 subject 数） |
|---|---:|---|
| 低成長（コーパス全体の 30.5 倍の半分以下、≤15.3 倍） | 2 | `ds003126`（6→47、5）、`ds005405`（7→82、5） |
| 増加量 tertile の low / mid / high | 12 / 12 / 11 | 列 `growth_tertile_within_primary` |
| 高成長（コーパス全体の 2 倍以上、≥61 倍） | 4 | `ds002843`（2→137）、`ds005901`（1→92）、`ds006148`（3→207）、`ds006303`（1→123） |

- 注意: 747h の subject 数は 1〜34 と小さく（中央値 5）、増加倍率の多くはこの小さな基準値のばらつきから来ています。高成長の 4 study のうち 2 つは、747h で subject が 1 人です。
- そのため、群に分けて比べるより、**各 checkpoint 内の study 間の違い**を共変量に使う方が筋がよいと考えます。例えば 22373h では、同じ checkpoint 内で study の training subject 数が 38〜983 と大きく違います。共変量の候補は log(training subject 数) と log(割合) です。

## 5. 評価デザインの判定: **Moderate**

- **Strong: 不可能**。within-study exposure をほぼ一定に保てる study は 0 件です。
- **Moderate: 可能**。各 study の exposure の推移は、training リストから完全に再現できます（subject 数、shard 数、listed run 数）。これを使うと次のことができます。
  - (a) checkpoint × study ごとの decodability を、log(training subject 数) と scale に回帰する（study を random effect に入れた mixed model）
  - (b) 増加量 tertile や TR で層別する
  - (c) 共変量として調整する
- **Weak: 該当しない**。35 クラス × 5 subject で、chance は 2.9% です。テスト subject を全 checkpoint で共通にした paired 比較（subject 単位の bootstrap / permutation）を組めます。ただし ≥10 の study は 8 しかないので、効果量が小さい場合は検出力が限られます。

**交絡の候補**: study ID は acquisition の特徴と強く結びついています。

- primary 35 study の b31 run の TR は 18 通りで、TR=2 の study が 13、1 study 内で TR が複数あるのは 4 study です。保存時に 1 s へ resample されていますが、元の TR の影響は残り得ます。
- task と site も study と重なっています。
- task のラベルが共通する組がありました（ヒューリスティックな判定で、同じ project の study かどうかは未確認）。
  - `ds005896` と `ds005901`: rest 以外の task（face/mid/nback/qreact）が完全に一致、TR も 1 で同じ
  - `ds002785` と `ds002790`: emomatching と workingmemory が共通

  study-ID decoding の結果をどう解釈するかは、この点に左右されます。

## 6. 提案（ここで停止）

- **study-decoding pilot に進めるか**: 条件付きで **YES** です。
  - b31 は S3 の `openneuro-pretrain-shards-v6-b31` にしかありません（HF subset には含まれません）。
  - 取得量の見積もりは、35 study × 5 subject で **約 74–95 GB**（manifest bytes で、どの 5 人を選ぶかによって変わる）、35 study の b31 全 310 subject なら約 143 GB です。
- **推奨 study 数**: primary は **35**（列 `recommended_primary_decoding_set == yes`）です。
  - 感度分析として、sibling の疑いがある 2 組を 1 クラスに統合する版（33 クラス）と、≥10 の 8 study 版を用意します。
  - 規模を広げる案として、≥3 の 85 study × 3 subject があります。ただし CV は不安定です。
- **study あたりの推奨 subject 数**: **5 人に固定**します（全 35 study で利用可能）。
  - 多い study は、seed を固定して事前に登録したルールで 5 人を選びます。
  - 5-fold の subject 単位 CV（各 fold で各 study から 1 人をテスト）を使い、clip 数は subject あたりの上限を事前に決めます。
  - 1 subject あたりの listed run 数の最小値が 1 の study が 9 あり、時間の中央値は約 0.70 h（byte 推定）です。
- **stable-exposure subset を primary にできるか**: **NO** です。該当する study がありません。primary は「全 scale に含まれる 35 study」とし、exposure の推移は記述と調整に使います（Moderate デザイン）。

## 判定できず unknown として残した点

- 実際に sampler が抽出したかどうか（推定のみ）
- 保存された run の数（listed の数を上限として報告）
- 正確な時間と frame 数（byte 推定は ±25% 程度）
- cortical patch が 128 未満で loader にスキップされる subject
- study をまたいだ同一人物かどうか
- sibling study かどうか（task 名による推測のみ）

## 成果物（新規。前回の成果物は変更していない）

- `artifacts/b31_evaluation_feasibility.csv`（448 行。b31 の study ごとの集計、判定 tier、根拠）
- `artifacts/b31_exposure_trajectories.csv`（2,688 行。study × scale、list exposure と `EST_*`）
- `artifacts/b31_evaluation_feasibility_checks.json`（チェック結果、集計値、入力ファイルの sha256、前回成果物の sha256）
- `artifacts/b31_evaluation_feasibility_summary.md`（本書）
- `scripts/b31_feasibility_audit.py`（新規、untracked）。repo の commit は `822468e6f9d60a7e41f0d20629fc8a59eee2b85a` です。
