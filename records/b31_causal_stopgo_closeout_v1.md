# b31 causal arm の stop/go 判定と close（v1）

- 作成日: 2026-11-30
- 記録上のラベル: **`Causal arm: NO-GO_THIS_DESIGN`**
- 機械可読版: `b31_causal_stopgo_closeout_v1.json`
- 生成スクリプト: `scripts/b31_causal_stopgo_closeout.py`。既存の artifact と simulation の生データ（results.jsonl）を集計しただけで、新しい simulation は実行していません。

## 規則の来歴

以下の stop/go 規則は、2026-11-27 に、CC の報告を開く前に本人が固定したものです。固定は repo の外で行われており、**repo の中での最初の記録はこの artifact** です。

- **False-positive gate**: ρ = 0 で `material` が 10% を超える場合、v3 で設計を修正し、本番は NO-GO
- **Detection gate**: ρ = 1 で `material` が 80% 未満の場合、検出力不足として本番は NO-GO
- **Scale-claim gate**: 4 scale 以上、かつ両端の scale にそれぞれ 3 seed 以上あれば、scale についての主張ができる。満たさなければ「公開 checkpoint の間の比較」にとどめる
- False-positive gate と Detection gate は、floor gate を通過した replicate が 10 以上ある scenario（**適格な scenario**）だけで判定します。適格な scenario が 1 つでも基準を外れたら、その gate は不通過です。適格な scenario が 1 つもなければ判定不能とし、本番は NO-GO です。
- `material` は、設計書の N の規則による最終ラベルで数えます。`control-dependent` は `material` に数えません。
- cohort の成立、sex predictor の floor、removal completeness には、設計書の基準をそのまま使います。

## 当てはめた結果

### 1. cohort

| tier | 適格な study 数 | 必要な study 数 | 満たすか |
|---|---:|---:|---|
| A+ | 2 | 12 | いいえ |
| A | 3 | 8 | いいえ |
| B | 4 | 10 | いいえ |

→ `SEX-BALANCED CAUSAL COHORT = NO-GO`（`b31_causal_sex_cohort_feasibility_v1.json`）

### 2. Scale-claim gate

公開されている scale は 6 つ（747、1520、2984、5919、11837、22373 h）で、seed 数は順に 2、2、2、2、2、3 です（`b31_checkpoint_inventory_v1.csv`）。scale 数の条件（4 以上）は満たしますが、小さい側の端（747h）の seed が 2 なので、**未達**です。表現は「**公開 checkpoint の間の比較**」にとどめます。

### 3. False-positive gate と Detection gate（`b31_causal_design_simulation_v1.csv` の元になった per-replicate のデータ）

分母は floor を通過した replicate で、`material` は N の規則による最終ラベルで数えています。

| 構成 | a | ideal acc | ρ | floor 通過 | 適格か | material（最終ラベル） | control-dependent |
|---|---|---|---|---:|---|---|---|
| a | 0 | 0.90 | 0 | 20 | 適格 | 0 / 20 = 0.000 | 0 |
| b | 0 | 0.90 | 0 | 30 | 適格 | 0 / 30 = 0.000 | 0 |
| a | 0 | 0.90 | 0.5 | 18 | 適格（gate の対象外） | 0 / 18 | 0 |
| b | 0 | 0.90 | 0.5 | 29 | 適格（gate の対象外） | 0 / 29 | 0 |
| b | 0 | 0.90 | 1 | 23 | 適格 | **16 / 23 = 0.696** | 6 |
| 残りの 19 scenario | — | — | — | 0〜9 | 不適格 | — | — |

- **False-positive gate**: 適格な scenario（ρ = 0）が 2 つあり、どちらも material は 0% で、10% 以下です → **通過**
- **Detection gate**: 適格な scenario（ρ = 1）は 1 つで、material が 69.6% と 80% 未満です → **不通過**
- 分母を「floor を通過し、かつ S0 > 0」にしても、判定は変わりません（ρ = 1 では 23 / 23 が S0 > 0）。

### 4. floor gate と completeness gate（real data）

real data では実行していないので、**該当なし**です。

### 判定

cohort が NO-GO、Detection gate も不通過のため、**本番は NO-GO** です。

## design concern（修正せずに記録する）

1. **floor gate をほとんど通過しません。** a = 1（減衰型の spectrum）の 12 scenario では、floor を通過した replicate がどれも 10 未満でした。
2. **completeness gate が実質的に素通りになります。** 消去後の study BA が、全 scenario でほぼ 0（chance を下回る）でした。
   - 指示書が挙げている機構: 各 eraser の fit に、probe の test 側の被験者が含まれている。そのため、消去後の残差が probe の train 側と test 側で逆向きに相関し、probe が系統的に外れて、BA が chance を下回る。
   - CC の所見: 上の機構と**一致**します。simulation の記録（`b31_causal_design_simulation_v1.md` の design concern 3）でも、O の節の「限界」（probe の training 側の特徴を作った eraser が、probe の test 側の subject を fit に含んでいる）が原因と考えられる、と書いていました。食い違いはありません。
3. **control の種類によって判定が分かれます**（ρ = 1 で 26% が control-dependent）。**`S0 <= 0` が多発します**（scenario によって 0〜67%）。**ρ = 0.5 では閾値の 0.50 に届きません**（Excess/S0 の中央値は 0.24）。

## close

- 設計書にもとづく causal の plan、config、script（`b31_causal_reliance_plan_v1.md`、`_config_v1.yaml`、`scripts/b31_causal_lib.py`、`scripts/b31_run_causal_reliance.py`、test）は**変更しません**。位置づけは「**freeze していない。b31 では NO-GO として close した**」です。
- ラベルは `NO-GO_THIS_DESIGN` です。別の母集団で再設計することは妨げませんが、**現在の b31 での男女同数の design は再開しません**。
- 別の母集団の検討: `Alternative causal cohort exploration: metadata-only GO / real analysis HOLD`（`b31_alternative_pool_feasibility_v1.md`）
