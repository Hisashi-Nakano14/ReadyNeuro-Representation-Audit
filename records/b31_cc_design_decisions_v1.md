# CC が自分で決めた設計判断の一覧（v1）

- 作成日: 2026-11-27
- 根拠: `CC_instruction_b31_nextstage_causal_design_v2.md` の 0.3（指示書にない判断が必要になったときは、CC が最小限の判断をして記録する）
- 各項目に、何を決めたか、なぜそう決めたか、他にどんな選択肢があったかを書きます。

| # | 節 | 決めたこと | 理由 | 他の選択肢 |
|---|---|---|---|---|
| 1 | 0.4 | 「1 shell still running」の正体は、前のターンで CC が起動した待機ループ `until ! pgrep -f scripts/b31_run_probe.py; do sleep 20; done` でした。これを停止しました | `pgrep -f` が、待機ループ自身のコマンドライン（対象の文字列を含む）にマッチし続けるため、永久に終わらない状態でした。中身は sleep だけで副作用がありません | 放置する（無害だが、資源を使い続ける） |
| 2 | A2 | McNemar は、sensitivity の 3 つについても計算しました | 3 つとも OOF 予測が commit 済みだったため（指示書の条件を満たす） | primary だけ計算する |
| 3 | 0.4 / T12 | 指示書の全文を `artifacts/CC_instruction_b31_nextstage_causal_design_v2.md` に保存し、F の集計より前に commit しました（`7019fca`） | 既存の指示書の置き場がなかったため | `docs/` を新しく作る |
| 4 | C2 | ds005713 では、README の命名規則（患者 `sub-NNN`、健常者 `sub-NN`、follow-up `sub-NNNfu`）だけを同一人物の判定根拠にしました。2 桁の `sub-29` と 3 桁の `sub-029` は別人として扱います | README に明記されている規則だけを根拠にするため | 数字が一致すれば同一人物候補にする（README と矛盾するので不採用） |
| 5 | C2 | ds004169 の双子・兄弟姉妹（`family_id` が同じ）は、同一人物ではないので除外せず、flag だけを付けました | 指示書の対象は同一人物だけです | 血縁者も除外する（cohort がさらに小さくなる） |
| 6 | C2 | ds005237 で数字部分が一致した組（NDAR GUID の一部、例: `TF281GWR` と `YA281VEM`）は、無関係として扱いました | GUID の数字部分がたまたま一致しただけです | — |
| 7 | C | ds005713 は eligible な b31 subject がちょうど 5 人しかいないため、replacement は**できません**。known-person-disjoint な感度分析は「**ds005713 を除いた 20 study × 5 人 = 100 人**」で計画しました。fold は、凍結済みの outer / inner fold から ds005713 の行を除くだけです（各 fold に各 study 1 人という構造はそのまま保たれる） | 指示書の「21 study × 5 人」は満たせないため、各 study 5 人と fold の構造が保たれる最小限の変更にしました | ds005713 を 3 人で残す（fold ごとの class 構成が崩れる） |
| 8 | F | 順位付けの hash に入れる sex は、正規化後の `F` / `M` にしました | 元の表記は study ごとに異なる（male、m、1 など）ため | 元の表記をそのまま使う |
| 9 | F | 「plain resting-state eligible」は、manifest に `rest_plain` の run が listed されていることで判定しました（raw を読まない） | raw の追加取得は禁止されているため。primary の ranking と同じ基準です | 保存されている run で判定する（raw が必要） |
| 10 | F | 判定は NO-GO で、指示書どおり fold の CSV は作っていません | — | — |
| 11 | J | LEACE の交差共分散 Σ_XZ は経験値（training の中心化済み行列から計算）、Σ_XX は Ledoit–Wolf にしました。固有値の下限は `1e-8 ×（最大固有値）` です | 指示書 J のとおり。Ledoit–Wolf 推定は正定値なので、W⁺W = I が成り立ち、fit したデータ上で交差共分散がちょうど 0 になります（unit test 2 で確認） | Σ_XZ も縮小推定する |
| 12 | J | 実数値の rank は、`W Σ_XZ` の特異値のうち `1e-10 ×（最大特異値）` より大きいものの数にしました | — | `matrix_rank` の既定の tolerance を使う |
| 13 | M | random control の部分空間は、「**training の行空間（白色化した後）**」から Haar 分布に従う一様乱数で選びます。scale は、training subject での RMS の L2 移動量を LEACE と一致させます | 指示書の「outer training の feature 空間上で生成」を、データが実際に存在する部分空間と解釈しました | 1024 次元全体から一様に選ぶ（データのない方向を消すことになる） |
| 14 | M | **scale は上限なし（1 を超えても可）**とし、各 control の scale を記録して、1 を超えるものに flag を付けます。判定（N の規則 3）には上限なしの control を使います。scale を 1 に抑えた「純粋な除去」版も記述用に計算しますが、判定には使いません | synthetic data（n = 84、p = 1024、21 study）では、scale は**すべての control で 1 を超え**、中央値は 2.09 でした（log: `artifacts/test_logs/b31_random_control_scale_synthetic.log`）。study の方向は、ランダムな方向より大きな分散を持つためです。上限を設けると、移動量をそろえるという control の目的が果たせません | 上限を 1 にする（移動量がそろわない）、rank を増やして移動量をそろえる（rank がそろわない） |
| 15 | H | `f_Y` の inner CV の fold は、「残りの outer fold」（Tier A+ / A は 4 つ、Tier B は 3 つ）にしました。cohort の設計上、study × sex で自動的に層別されます | primary の probe と同じ方式で、決定的になります | 改めて hash で割り当てる |
| 16 | H | `f_Y` の C の選択で log loss が同点の場合（差が 1e-12 以内）は、最小の C（正則化が最も強い）を選びます | primary の probe の同点処理にそろえました | — |
| 17 | O | completeness 用の probe の C は、primary の probe と同じく、inner CV の balanced accuracy で選びます | 指示書の「same probe family」に従いました | log loss で選ぶ |
| 18 | O | 置換の層は、「fold × sex」の組み合わせにしました（`f|F` など） | 指示書の「fold × sex の層」をそのまま実装しました | — |
| 19 | D2 | 18 特徴は、encoder に入力するときの `x`（patch 内の皮質外 voxel を 0 で埋めたものを含む）で計算します | 指示書が「preprocessed input x」と指定しているため | 皮質内の voxel だけで計算する |
| 20 | D3 | random-init は、`torch.manual_seed(seed)`、`numpy.random.seed(seed)`、`random.seed(seed)` を設定してから `build_model` を呼び、encoder の state_dict の sha256（key の順に、名前、dtype、shape、bytes を並べたもの）を保存します | 再現性と照合のため | — |
| 21 | D3 / U | 本番では、各 subject の入力を一度だけ decode し、5 つの seed の encoder に続けて通す設計にしました | これまでの実績で、所要時間の大半は decode でした。seed ごとに decode し直すと約 5 時間かかります | seed ごとに別のプロセスで実行する |
| 22 | V | completeness gate の陽性対照のうち「元の方法は chance を返す」は、synthetic data（n ≫ p）での値を `artifacts/b31_synthetic_naive_completeness_record_v1.txt` に記録しました（0.1667。chance は 0.1667） | V の指示のとおりです | — |
| 23 | T13 | 監査用 zip の置き場は `artifacts/audit/` にしました（既存の置き場がなかったため）。zip 自体は git に入れません（これまで zip は commit していないため） | 指示書の「既存の扱いに合わせる」に従いました | zip を commit する |
| 24 | V | synthetic test は repo 本体の `tests/` ではなく、`research_tests/` に置きました | upstream の test suite を変えないため（これまでと同じ） | — |
| 25 | V | random-init の state_dict hash のテストは、torch のある `.venv` で、小さな config を build するだけで行いました（forward はしない） | probe 用の環境には torch がなく、random-init の forward は禁止されているため | テストしない |

## addendum v2（X1〜X5）で追加した判断

| # | 節 | 決めたこと | 理由 | 他の選択肢 |
|---|---|---|---|---|
| 26 | X1 | X1 は実行していません | 指示書のとおり（F が NO-GO の場合は行わない） | — |
| 27 | X2 | pilot の時点の記録（`pilot_v1_rerun/provenance.json`）を基準にして差分を出しました。kernel の文字列は、記録の形式の違いだけなので、同じものとして扱いました | pilot の記録がすでにあったため | — |
| 28 | X3 | 照合する数値の一覧（77 個）は、summary の文字列がそのまま見つかることを確認しながら手で列挙しました。一致の許容幅は、表示されている桁数の半単位です | 自由記述の本文を自動で分解すると誤りやすいため | 正規表現で全部の数値を抜き出す |
| 29 | X4 | v2 の 0.1（バックグラウンド job の禁止）を優先し、simulation は**前景で約 9 分ずつ区切って**実行しました。合計 60 分の予算を state ファイルで管理し、超えた場合は実行を拒否します | addendum に「v2 と食い違う場合は v2 を優先」とあり、tool の前景実行は 1 回 10 分が上限のため | バックグラウンドで 1 回にまとめて実行する（v2 違反） |
| 30 | X4 | 予算に余裕があったので、必須の 8 scenario だけでなく **24 scenario すべてを各 30 replicate** 実行しました（38.5 分） | 指示書の「60 分以内に収まるよう replicate 数を決める（最低 30）」に従い、削る必要がなかったため | 必須の 8 scenario だけ実行する |
| 31 | X4 | C の grid の 3 点は `logspace(-4, 4, 3)` = {1e-4, 1, 1e4} にしました | 凍結済みの grid の両端と中央を残すため | {1e-2, 1, 1e2} |
| 32 | X4 | female を y = +1 にしました | X4-1 の「固定して記録する」に従いました | — |
| 33 | X4 | 時間測定（1 scenario × 5 replicate × 2 構成）には本番とは別の seed（scenario 番号 + 900）を使い、結果には含めていません。予算には計上しています | 本番の replicate と混ざらないようにするため | 本番の最初の 5 replicate を時間測定に使う |
| 34 | X4 | simulation では、白色化を fold 内で共有し、L2 logistic を標準化した training の行空間で解きました（selftest で一致を確認済み） | 指示書で認められた「数学的に等価な高速化」です | 高速化しない（60 分に収まらない） |
| 35 | X4 | Σ の固有ベクトル Q と simplex の基底は、replicate ごとの seed から生成しました | X4-1・X4-2 の「scenario / replicate の seed から決定的に生成」に従いました | scenario ごとに固定する |

## addendum 2 v2（Z1〜Z5）で追加した判断

| # | 節 | 決めたこと | 理由 | 他の選択肢 |
|---|---|---|---|---|
| 36 | Z1-1 | checkpoint の目録には HCP-YA の ablation 6 個も参考として載せました。ただし、scaling 系列の数には含めていません | 同じ repo で公開されているため | 載せない |
| 37 | Z1-2 | 「expected sampling exposure」には、既存の監査の EST 値（現行の loader を前提にした推定）を使い、推定であることと、論文の学習コードの version が不明であることを明記しました | 指示書の「学習の設定から計算できる場合だけ」に対し、設定（step 数、batch、loader）はあるが、コードの同一性は確かめられないため | 「不明」とだけ書く |
| 38 | Z1-2 | 時間数には、byte からの推定（±25%）を使いました | sidecar の実測時間は、全 shard については取得できないため | 時間数を空欄にする |
| 39 | Z4 | 「使用した version」は、ReadyNeuro の manifest の規則（`sampled` より前の最新の snapshot）で推定しました。snapshot の一覧は OpenNeuro の GraphQL から取得しました（88 KB） | 指示書の「取得元の metadata」から決められる唯一の方法のため | 「不明」とする |
| 40 | Z4 | 被験者数は、現時点の participants ファイルの行数としました（ds005713 は xlsx） | snapshot ごとの participants ファイルは取得していないため | 各 snapshot の participants を取得する |
| 41 | Z5 | addendum 2 の zip には、直前の zip（addendum v2）の中身をそのまま入れ、その上に追加分を加えました | 指示書の「直前の zip の中身に追加」に従いました | — |
