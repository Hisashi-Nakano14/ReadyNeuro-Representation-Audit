# EXT2 smoke v1 の報告

- 作成：2026-12-09(CC)。指示書 `CC_instruction_ext2_smoke_v1.md` 第2部(L1〜L3)。
- 判定の元：`/data1/test/readyneuro/ext2/smoke_v1/SMOKE_COMPLETE.json`(run id `d441d603d2704afab5070117e4daeeda`)。計算はやり直していない。
- 判定基準：`artifacts/ext2_smoke_criteria_v1.md`(tag `ext2-smoke-criteria-v1`)。
- 実行：本人が起動。2026-12-09 11:28:26 〜 12:06:11(37 分 45 秒)。
  - 起動時の点検は全部 ok(`smoke_v1/start_checks.json`)。
  - ds007857 の取得は、起動前の 11:21:16 に検証済み(2,686 file、299 人)。
- smoke は label を読んでいない。`analyze` と `analyze_ds007857` は動かしていない。

## 1. 判定(L1)

**SMOKE_PASS**

付録 A の 11 の確認が、すべて pass です(fail 0、not_evaluated 0)。15 の段は、すべて ok で終わりました(rc 0、oom_kill 0)。

### A の部(主解析の chain、canary の 9 人)

| 確認 | 結果 | 根拠の数値 |
|---|---|---|
| A1 build_check | pass | n_done 9、E1 / E3 / E4 = 0 / 0 / 0、problems なし。写した 327 file は sha256 がすべて元と一致。9 人の変換(4×4、有限)と QC の記録を読めた |
| A2 select | pass | 9 人すべて選ばれた(E1〜E5、union すべて 0)。run・frame・K18 の R との違い 0 人、K16 の block の違い 0 人。frame は 9 人とも ext1 と同じ(309〜618) |
| A3 canary | pass | 4 モデル(22373h seed42、random-init seed101、hcpya-native seed42、hcpya-mni seed42)とも、9/9 人が pilot v2 と bitwise で一致 |
| A4 extract_R_hcpya | pass | hcpya-native seed42 と hcpya-mni seed42 とも、9 人そろい、不良 0 |
| A5 verify | pass | all_ok。canary 4/4、モデルの目録 6/6 ok |
| A6 features | pass | 下の表 |

A6 の数値:

| 項目 | 値 |
|---|---|
| D2、Q1_absolute、Q1_normalized の pilot v2 との差の最大 | 0.0、0.0、0.0(基準 ≤ 1e-12) |
| GEO (9, 7)、scale (9, 4)、DENSE A / R の n6 (9, 648)、n12 (9, 5184)、n24 (9, 41472) | すべて有限 |
| dense_missing | A、R とも空 |
| scale_check | n 9、n_mismatch 0。SCALE1 の差の最大 5.6e-17、SCALE3 は 1.4e-17 |
| exp(SCALE1) と pilot v2 の det_T1_to_template の相対差の最大 | 0.0(基準 ≤ 1e-6) |

### B の部(ds007857 の chain、2 人)

対象の 2 人:
- ds007857__mindm428(BOLD 196,692,865 bytes)
- ds007857__mindo356(BOLD 196,757,599 bytes)

選び方は、検証済みの manifest の BOLD の bytes の昇順(299 人中の 150 位と 151 位)です。第1部での仮の選択と同じ 2 人になりました。

| 確認 | 結果 | 根拠の数値 |
|---|---|---|
| B1 build | pass | 下の表 |
| B2 幾何 | pass | 下の表 |
| B3 select | pass | 2 人とも適格(不適格 R 0、A 0。時間の選択の R と A の違い 0)。R と A とも、選ばれた run は `func_rest_2`(task rest、rest_class `rest_plain`、479 frame) |
| B4 extract | pass | 4 モデル × R と A の 8 つすべてで、2 人そろい、不良 0 |
| B5 verify / features | pass | 下の表 |

B1 の数値。R、A × 2 人の 4 つすべてで、次がそろっていました。
- done の印、shard の QC ok、変換 3 file、QC の記録、build の記録 status ok、kernel の sha256 一致
- 試行 1 回、E1 0
- coverage で落ちた run 0、使える run がない被験者 0
- bold_shape [97, 115, 97]、run 4 つ(auditory、motor、rest、visual)

| level | 被験者 | patch の数 | build の時間 | 子 process の RSS |
|---|---|---|---|---|
| R | mindm428 | 627 | 741 秒 | 11.0 GiB |
| R | mindo356 | 611 | 751 秒 | 11.0 GiB |
| A | mindm428 | 924 | 751 秒 | 11.0 GiB |
| A | mindo356 | 953 | 765 秒 | 11.0 GiB |

B2 の数値:

| 被験者 | det_T1_to_template | volume_ratio − 1 |
|---|---|---|
| mindo356 | 1.647 | −0.00065 |
| mindm428 | 1.533 | −0.00052 |

基準は det が [0.5, 2.0] の中、|volume_ratio − 1| が 0.05 以下です。

B5 の数値:
- verify は all_ok。FEATURES_DONE と R_D2_DONE がある。
- 有限であること:
  - A:D2 (2, 18)、Q1_abs、Q1_norm (2, 648)、GEO、scale、DENSE の 3 つ
  - R:DENSE の 3 つ
  - R_D2:D2、Q1、GEO
- dense_missing は A、R とも空。scale の不一致 0。

## 2. 不通過(L2)

なし。

log について:
- 3 つの抽出の log に、torch の `UserWarning: Mismatch dtype between input and weight (Half vs float)` が計 14 行あります。
- この warning は、b31 の抽出と pilot v2 の抽出の log にも同じ形で出ています。A3 で bitwise の一致を確かめているので、問題ではありません。
- エラーと Traceback はありません。

## 3. 実測の時間と、見積もりより早く終わった理由

### 段ごとの実測

| 段 | 実測 | 見積もり | memory の最大 |
|---|---|---|---|
| A_prepare | 0.3 秒 | < 1 分 | 0.03 GiB |
| A_build_check | 0.3 秒 | < 1 分 | 0.04 GiB |
| A_select | 62 秒 | 約 1 分 | 5.6 GiB |
| A_extract_A | 330 秒 | 約 5〜8 分 | 5.7 GiB |
| A_extract_R_hcpya | 150 秒 | 約 3〜5 分 | 4.3 GiB |
| A_verify | 0.5 秒 | 約 1〜2 分 | 0.06 GiB |
| A_features | 60 秒 | 約 2〜3 分 | 3.9 GiB |
| B_prepare | 0.3 秒 | < 1 分 | 0.03 GiB |
| **B_build** | **1,536 秒(25.6 分)** | **約 50〜65 分** | **25.1 GiB** |
| B_build_check | 0.2 秒 | < 1 分 | 0.03 GiB |
| B_select | 12 秒 | < 1 分 | 1.8 GiB |
| B_extract | 90 秒 | 約 5〜10 分 | 8.5 GiB |
| B_verify | 0.3 秒 | < 1 分 | 0.04 GiB |
| B_features | 22 秒 | 約 1 分 | 3.1 GiB |
| judge | 0.6 秒 | < 1 分 | 0.06 GiB |
| **合計** | **37 分 45 秒** | **約 1.2〜1.6 時間** | |

部ごとにまとめると:
- A の部:10.0 分(見積もり 15〜20 分)
- B_build:25.6 分(見積もり 50〜65 分)
- B の残り:2.1 分(見積もり 約 10 分)

### 早く終わった理由

**差の大部分(約 30 分)は B_build です。** build の 1 job(1 人 1 level)の時間を、約 1,605 秒と見積もっていました。実測は 741〜765 秒で、見積もりの約 0.47 倍です。

1. **見積もりの式が、小さい被験者の時間を大きく見積もる。**
   - 見積もりは、ext1 の 648 人の秒を BOLD の GB と run の数で回帰した式から出しました(秒 ≈ 1293 ＋ 2280 × GB − 37 × run、R² 0.83)。
   - この式の切片 1,293 秒だけで、今回の実測(約 750 秒)を超えています。
   - 回帰の当てはまりは、時間の大部分を占める大きな被験者で決まります。0.2 GB の被験者は、その範囲の下の端にあたります。
   - 本番の build の記録でも同じ傾向です。小さい被験者は、式より短く終わっています。
     - ds004665__1031:1 run、scratch 0.79 GB、297 秒
     - ds008919__037:1 run、scratch 3.34 GB、1,069 秒
   - 今回の 2 人の scratch は 3.8〜4.0 GB で、時間は約 750 秒。本番の記録の並びと矛盾しません。
2. **CPU の取り合いで遅くなったのではない。**
   - smoke の build の子 process の CPU 時間 / 経過時間は 0.97〜0.98 で、本番の build(中央値 0.983)と同じです。1 thread をほぼ使い切っています。
   - 本番の build の 8 並列と同時に動きましたが(64 core。本番の build は 8 並列で 1 thread ずつ。12:57 の load average は約 8)、遅れていません。
   - つまり、時間の差は機械の混み具合ではなく、被験者のデータの量によるものです。
3. **build の並び方は見積もりどおり。**
   - 2 worker で、R と A の 1 人目が同時に始まり(11:38:30)、2 人目はその後(11:51)。2 巡で約 25.6 分です。
   - 巡の数の想定は合っていて、1 job が短かったことだけが差です。
4. **その他の段:見積もりに置いた余裕の分です。**
   - A の部と B の抽出の見積もりには、余裕を持たせていました。
   - A の部の実測は pilot v2 と同程度です(select 62 秒 / pilot 53 秒、抽出 330 秒 / pilot 359 秒)。
   - verify は、pilot v2 の verify(幾何の計算を含めて 69 秒)と中身が違います。chain の verify は記録の点検だけなので、1 秒未満でした。

## 4. 本番の見積もりを直す必要があるか

### 主解析の chain(select_A 約 0.9 h、extract_A 約 12.9 h、features 約 1.1 h):直す必要なし

- smoke の 9 人の時間は、固定の費用(module の読み込み、モデルの読み込み、ext1 の選択の読み込み)が大部分を占めます。本番の 1 人あたりの速さを直す材料にはなりません。
- 9 人の実測は pilot v2 の実測と同程度で、本番の見積もりの元になった ext1 の実測とも矛盾しません。
  - A_extract_A:4 モデル 330 秒、つまり 1 モデル約 82 秒。本番の見積もりの 1 人あたり約 7.9 秒 × 9 人 ＝ 約 71 秒に、モデルの読み込みを足すとほぼ合います。

### ds の chain(select 0.2〜0.5 h、extract 13〜14 h、features 0.2〜0.5 h):直す必要なし

- 2 人の実測(select 12 秒、抽出 90 秒、特徴量 22 秒)は小さすぎて、本番の時間を決める材料になりません。見積もりと矛盾もしません。

### ds の chain の build(見積もり 30〜38 h):実際は半分程度になる見込み

指示書の 3 項目には含まれませんが、報告します。

- ds007857 の 299 人は大きさがそろっています(BOLD 0.149〜0.222 GB、run の数の中央値 4)。
- 今回の 1 job 約 760 秒を全員に当てると、299 人 × 2 level × 760 秒 ÷ 8 並列 ≈ 約 16 時間です(見積もりは 30〜38 時間)。
- ただし、元は 2 人の実測です。CC は、見積もりの数字(script の `STAGE_HOURS` と run plan)を直していません。
- 時間で止まる仕組みはないので、見積もりがずれても動きには影響しません。
- memory:
  - smoke では 2 並列で最大 25.1 GiB(子 process 1 つあたり約 11 GiB)でした。
  - 8 並列なら約 90〜100 GiB の見込みで、ds の chain の build の上限 180 GiB に収まります。

## 5. build と主解析の chain の状態(2026-12-09 12:57 に読んだ値)

| 対象 | 状態 |
|---|---|
| 本番の build(`build_affine_v1`) | running。済み 95 / 648、失敗 0(E1 0)、残り 553、空き 855.6 GB。canary passed(9/9) |
| 主解析の chain(`chain_v1`) | running、wait_build で待機中 |
| ds007857 の取得 | 検証済み(`FETCH_VERIFIED.json`、2026-12-09 11:21:16、2,686 file、61.74 GB、299 人) |
| ds の chain | まだ起動していない(起動は本人が行う) |

- tmux の session は `ext2_build_affine_v1` と `ext2_chain_v1` の 2 つ。smoke の session は閉じています。
- smoke の出力は `smoke_v1/` にだけあります。本番の出力先には何も書いていません(smoke の起動時の点検と script の guard)。
- smoke の出力は本番の解析に使いません。CC は消していません。

## 6. 逸脱

なし。

## 7. この commit に含めたもの

- `artifacts/ext2_smoke_report_v1.md`:この報告。
- `research_tests/test_ext2_build_complete_contract_v1.py` と、その記録 `artifacts/ext2_build_complete_contract_tests_v1.txt`。
  - 本番の build の script が書く `BUILD_COMPLETE.json` と、被験者ごとの done の印、QC の記録、shard を、主解析の chain の `stage_build_check` が正しく読むことを確かめる test です(9/9 pass。合成のデータ、CPU 4 thread、16 GiB)。
  - 2026-12-09 の確認(読むだけ)で作り、本人の指示でこの commit に入れました。
  - 結論は、食い違いなしです。
