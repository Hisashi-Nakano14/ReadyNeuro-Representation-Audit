# b31 representation-level causal reliance：解析仕様の下書き v1（未凍結・未実行）

- 作成日: 2026-11-27
- 状態: **下書き**です。LEACE、classifier、inference のいずれも実行していません。事前登録として凍結するのは、ユーザーの確認を受けた後です。
- 前提: b31 は **subject-disjoint, study-overlapping holdout** として扱います。これまでに確認できたのは「study（provenance）D → frozen representation Z」の decodability だけです。本設計では「Z の中で D と関係する成分 → downstream の Y の予測」に対する reliance を問います。
- target は `b31_downstream_target_feasibility_summary_v1.md` に基づき、**primary を sex**、**secondary を age**（連続値、16 study、study と交絡している注記つき）とします。

## 0. Cohort、fold、representation

- 凍結済みの primary cohort（21 study × 5 人 = 105 人）と、凍結済みの outer 5-fold / inner 4-fold をそのまま使います。
- Y が欠損している subject の扱い:
  - f_Y の学習と評価には使いません。
  - E_study（LEACE）の学習には使います。study label は全員に付いているためです。
  - fold の割り当ては変えません。
- **感度分析**: ds005713 の `sub-080` と `sub-029fu`（別の label で training に入っている同一人物）を除いた版。
- Z は `mean1024_K18`（凍結済み）です。checkpoint は 747h/seed42 と 22373h/seed42 です。
- 各 outer fold の test に入るのは、sex は 14〜21 人（欠損による）、age は約 15 人です。

## 1. Primary intervention: LEACE（study を消去）

- **学習データ**: outer fold f の **training subject だけ**（84 人）と、その study label（21 クラスの one-hot）を使います。test subject の study label は、学習にも評価にも一切使いません。
- **変換**: LEACE（Belrose et al., 2023）の閉形式 `E(x) = x − W⁺ P_{WΣ_xz} W (x − μ)` です。
- **n < p への対処（事前に固定）**: training は 84 人、次元は 1024 です。
  - 主案は「training の中心化行列の行空間（ランク 83 以下）に射影し、その空間で白色化する」方式です。共分散は Ledoit–Wolf で縮小推定します。
  - 消去されるランクは 20 以下（クラス数 − 1）です。
- **適用**: 同じ変換を、その fold の test の Z にそのまま適用します。
- **感度分析の intervention**: centroid difference projection です。training の study 重心の差が張る部分空間を、直交射影で除きます。

## 2. Reliance の estimand（fixed-head）

- f_Y を元の Z で学習し、**固定**します。前処理は primary probe と同じ方式で、事前登録済みの C grid、inner CV、同点なら最小の C です。
  - sex: L2 logistic regression
  - age: ridge regression（α grid は未確定）
- **同じ test subject で**次の 2 つを比べます。
  - original: `f_Y(Z_test)`
  - study-erased: `f_Y(E_f(Z_test))`
- **loss**: sex は log-loss（cross-entropy）を primary、balanced accuracy と AUC を secondary にします。age は MSE を primary、MAE を secondary にします。
- `Delta_loss_study = Loss_Y(E_study(Z)) − Loss_Y(Z)` です。test subject 全体（105 人のうち Y が判明している人）で out-of-fold に集計します。
- **主な指標**: `Excess reliance = Delta_loss_study − Delta_loss_control` です。control は下記の 2b（distortion-matched random）を主、2a（label-shuffled LEACE）を副とします。control の Delta は、R 回の平均を使います。
- **checkpoint の比較**: `Excess(22373h) − Excess(747h)` を、study で層化した paired subject bootstrap（10,000 回）で評価します。
- **不確実性**: subject の bootstrap（study 層化、10,000 回）。p 値だけで判断しません。

## 3. Control

1. **label-shuffled LEACE**: 各 outer fold の training 内で study label を並べ替え（クラスの人数構成は保つ）、同じ手順で LEACE を学習して test に適用します。R = 200 で、seed は固定します。
2. **distortion-matched random control**:
   - LEACE と同じランク r の部分空間を、Haar 分布に従う一様乱数で選び、同じ白色化空間で直交射影により除きます。
   - その後、training subject での平均 L2 移動量が LEACE の値と一致するよう、スケールを 1 つだけ（training データのみで）合わせます。
   - R = 200 で、seed は固定します。
3. **removal completeness（消去がどこまで効いたか）**: 消去後の representation から、新たに学習した linear probe（primary probe と同じ nested CV。消去は各 outer fold の training で学習）で study をどこまで decode できるかを測ります。
   - fold の手順は primary probe と同じで、train と test の間に leakage がないようにします。
   - LEACE、shuffled、random のそれぞれについて報告します。
   - n < p では、test 側に study の情報が残る可能性があり、それ自体を結果として報告します。
4. **selectivity（target 以外の構造をどれだけ壊したか）**: 次の量を test subject で計算し、random control の分布に対する percentile として報告します。
   - 消去前後の linear CKA
   - 保持された分散の割合
   - k 近傍の重なり（k = 5）
   - 対象外の target の予測 loss の変化（target が sex なら age、age なら sex）

## 4. Secondary: recoverability after erasure（fixed-head とは別のもの）

- 消去後の representation で f_Y を**学習し直す**解析です。fixed-head の causal reliance とは estimand が違うので、名前と節を分けて **"recoverability after erasure"** として報告します。
- 消去は各 outer fold の training で学習し、f_Y もその training で学習し直して test で評価します。

## 5. Intervention の妥当性（off-manifold の QC。除外基準にはしない）

- **primary の intervention の位置**: subject レベルの representation と downstream head の**間**です。消去した representation を encoder 内部へ戻すことはしません。
- **QC 指標**（test subject ごと）:
  - 消去前後の L2 移動量
  - Mahalanobis 距離（training の Z を Ledoit–Wolf で縮小推定した共分散に対して）
  - training の Z に対する k 近傍距離（k = 5）の比
  - ノルムの分布
- **閾値の決め方**: 結果を見て閾値を選ばないように、各指標を random control（R = 200）の分布に対する percentile として報告するだけにします。あらかじめ決めておく flag は「LEACE の中央値が random control の 95 パーセンタイルを超える」で、記述用です。

## 6. 計算量の見積もり（105 人、2 checkpoint、target 2 つ）

| 処理 | fit の回数の目安 | 分類 |
|---|---|---|
| LEACE の学習（閉形式、5 fold × 2 checkpoint） | 10 回の固有値分解程度 | 軽い（数秒） |
| f_Y の nested CV（1 回あたり 205 fit。2 checkpoint × 2 target） | 820 fit | 軽い（数分） |
| fixed-head の評価（LEACE、shuffled 200、random 200） | 401 × 5 fold × 4 回の推論のみ | 軽い（数分） |
| removal completeness（21 クラスの nested CV。primary probe の実績で 1 回 15〜20 秒） | LEACE と centroid は 4 回。shuffled と random 全部なら 2 × 400 × 2 = 1,600 回の nested CV | LEACE だけなら軽い。全 control なら中程度（8 スレッドで約 8〜9 時間） |
| recoverability（学習し直し） | 205 fit × 3 条件 × 4 | 軽い〜中程度 |
| bootstrap（10,000 回、予測は固定） | 予測の再標本化のみ | 軽い |
| Y の permutation（nested CV を再実行。200 回 × 2 checkpoint × 2 target） | 800 回の nested CV | 中程度（binary / ridge なので約 1〜3 時間） |
| **b31 全体（208 人）への拡大**：raw 47.7 GB の取得と、2 checkpoint 分の embedding 抽出 | 実績から、1 checkpoint あたり約 2 時間（CPU での decode がボトルネック） | 中程度〜長い |
| **6 scale × 2 seed（13 checkpoint）への拡大**：抽出に約 13〜26 時間、さらに control と completeness | — | **長い（数十時間になりうる）。CC からは実行しない** |

## 7. 長時間ジョブをユーザーが実行するときのコマンド案（**まだ実行しない**。スクリプトは未作成）

```sh
# 1) 事前登録 v2 を凍結して commit/tag した後に、ユーザーが端末から実行する
tmux new-session -d -s b31_reliance \
  'cd /home/test/CortexMAE-ReadyNeuro && \
   export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 MKL_NUM_THREADS=8 && \
   mkdir -p /data1/test/readyneuro/logs && \
   /data1/test/venvs/b31-probe/bin/python scripts/b31_run_reliance.py \
     --config artifacts/b31_causal_reliance_config_v1.yaml \
     2>&1 | tee /data1/test/readyneuro/logs/b31_reliance_$(date +%Y%m%d_%H%M%S).log'
# 進み具合:  tmux attach -t b31_reliance   （Ctrl-b d で detach）
# 終了確認:  tmux has-session -t b31_reliance 2>/dev/null || echo finished
```

GPU を使う embedding の拡大抽出では、`CUDA_VISIBLE_DEVICES=1` を付け、checkpoint ごとに別の tmux window で実行します（既存の `scripts/b31_extract_embeddings.py` と同じ方式）。

## 8. 凍結の前に決める必要がある点

1. LEACE を n < p でどう扱うか（span 射影 + Ledoit–Wolf か、ほかの縮小法か）
2. age 用の ridge の α grid
3. ds005713 の 2 人を、primary から除外するか、感度分析だけで除外するか
4. 105 人のままで行うか、208 人に広げるか（広げる場合は fold を作り直し、新しい事前登録が必要）
5. control の R の値と seed、bootstrap と permutation の回数
