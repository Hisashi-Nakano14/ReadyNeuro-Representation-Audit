# CC 指示書：13 checkpoint の decodability — job 完了後の照合と要約（S3、v2）

- 作成日：2026-11-30
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 前提：本人がターミナルから J1、J3 → J2、J5、J4 を実行し、すべて完了している。
- **この v2 は S3 の指示書 v1 を置き換える。** 変更したのは「2. 照合」と「6. 結果のまとめ」の逸脱の記録である。
- この指示書は、新しいセッションでも単独で使えるように書いてある。規則は下にすべて書いてあるが、食い違いがあれば、凍結済みの plan と config（tag の時点のもの）を優先し、食い違いを報告する。

## 予想時間

| 誰が | 内容 | 予想時間 |
|---|---|---|
| CC | 照合、QC、残りの job、規則の当てはめ、要約、zip | 30〜50分 |
| 本人 | この指示書ではなし | — |

1本あたり1時間を超えそうな処理が出たら、実行せずに見積もりを報告する。

## 最初に読むもの

- `artifacts/b31_decodability_13ckpt_freeze_amendment_v1.md`
- `artifacts/b31_posthoc_baseline_freeze_amendment_v2.md`
- 13 checkpoint の plan と config の v2、post-hoc baseline の plan と config の v2
- `artifacts/b31_decodability_13ckpt_run_plan_v3.md`

## 禁止

- 解析の仕様、閾値、規則の変更
- 解析の再実行（各1回。やむを得ず再実行した場合は、理由を記録する）
- GPU を使う処理、download
- 凍結済みのファイルの書き換え、既存の tag の移動や削除
- 規則にない解析や解釈の追加
- push

test を実行する場合は、旧版の guard test 2件（`test_b31_13ckpt.py` と `test_b31_13ckpt_v2.py` の `test_guards_refuse_without_flags`）を `--deselect` で外す。test が実データの出力先にファイルを作らないことを確認する。

---

## 1. 状態確認

1. `git status`、HEAD、tag の一覧を記録する。次の tag が元の commit を指していることを確認する。
   - `b31-decodability-13ckpt-freeze-v1`、`b31-posthoc-baseline-freeze-v1`（`8f1eb6a`）
   - `b31-posthoc-baseline-freeze-v2`（`dbd04d3`）
2. J1〜J5 と D2〜D4 が使う13ファイルの sha256 が、freeze の時点と同じであることを確認する。
3. 解析用の process が残っていないことを確認する。

## 2. 照合

### 2.1 これまでの経緯（2026-11-30。結果のまとめに記録する）

- J2 の完了後、本人が `b31_verify_13ckpt_outputs_v2.py --pretrained-only` を実行した。画面と log の表示は、script の仕様で4,000文字に切られ、`"ok": true` を確認できたのは11個のうち7個だった。
- 原因を調べるために同じ script をもう一度実行した結果、`artifacts/b31_13ckpt_extraction_verification_pretrained_only_v1.json` が上書きされ、1回目の check ごとの記録が失われた。2回目は11個すべてが `already aggregated (not repeated)` だった。
- その後、凍結済みの `verify_and_aggregate` を読み取り専用で呼び出して照合し直し、11個すべてが ok だった（`/data1/test/readyneuro/logs/b31_13ckpt_reverify_readonly.log`、12:50）。
- J4 は、run plan v3 のコマンドから照合の部分を除いて起動した。run plan の書き方では、照合が失敗しても probe に進むためである。

### 2.2 照合の注意

- **照合 script の画面の表示で判定しない。** 表示は4,000文字で切れる。判定は、保存された report の全文で行う。
- **照合 script を実行する前に、既存の report を時刻つきの名前で複製して残す。** 上書きで記録を失わない。
- pretrained の11個については、`--pretrained-only` の照合 script を**もう一度実行しない**。代わりに、2.1 と同じ読み取り専用の照合をもう一度行い、11個すべてが ok であることを確認する（数秒で終わる。何も書き込まない）。

### 2.3 確認する内容

1. embedding：新しい11 checkpoint（2.2 の読み取り専用の照合）と、pilot の2 checkpoint（sha256）がそろっている。
2. random-init：5 seed がそろっている。file 数、manifest、NaN や欠損がないこと。集約が必要な場合は、凍結済みの手順で行い、report の全文で全 check が真であることを確認する。
3. J4 と J5 の出力がそろっていること：`artifacts/b31_13ckpt/<checkpoint>/result.json` が11個、`artifacts/b31_baseline_d2_v1.json`。
4. どの log にも `Traceback`、`FAIL`、`refusing` が出ていないこと。ただし、読み取り専用の照合が出す `refusing to overwrite` は合格の印なので、除いて数える。
5. **問題があれば、解析に進まずに報告して止める。**

## 3. random-init の QC

`scripts/b31_randominit_qc_v1.py` を実行する（GPU なし、約5〜10分）。

- **PASS しなければ、D3 の probe には進まない。** 報告して止める。

## 4. 残りの job

GPU を使わず、1時間以内のものだけを実行する。

- 集約
- known-person-disjoint sensitivity（ds005713 を除く 20 study × 5人、13 checkpoint すべて）
- D3 の probe（random-init の5 seed）
- D4 の判定
- 13 checkpoint の要約

## 5. 規則の当てはめ

凍結した規則を、機械的に当てはめる。

### 5.1 checkpoint 間の差

- `m_s`：scale s の、公開されている seed の平均 BAcc
- `r`：scale 内の seed 間の範囲（最大 − 最小）の、全 scale での最大
- `D`：`m_s` の最大 − 最小

`D` と `r` を報告する。`D < 0.095238`、または `D <= r` の場合は、`checkpoint differences not resolved at this sample size` と書き、差を強調しない。それ以外の場合はラベルを付けず、数値の記述だけにする。

checkpoint 間の差に、「significant」「material」という語を使わない。

### 5.2 baseline との比較（D4。13 checkpoint のそれぞれに当てはめる）

random-init：

- pretrained BAcc − random-init の 5-seed 平均 BAcc >= 0.095238、かつ 5 seed 中少なくとも 4 seed で差の方向が同じ
  → `materially above random-init baseline`
- それ以外 → `not materially separated`

simple-statistics：

- pretrained BAcc − simple-stat BAcc < 0.095238 → `no material separation at this sample size`
- pretrained BAcc − simple-stat BAcc >= 0.095238 → `simple statistics below pretrained; not interpreted`

### 5.3 A 単独での論文化

- 13 checkpoint のうち、`materially above random-init baseline` が7未満 → `A-ALONE MANUSCRIPT = NO-GO`
- それ以外 → `MANUSCRIPT CANDIDATE — requires scientific review`（自動的に論文化 GO ではない）
- simple-statistics の結果、exposure と結果の関係、checkpoint 間の差は、この規則に使わない。
- known-person-disjoint sensitivity が主要な結果と明確に矛盾する場合は、その旨を明記する。

## 6. 結果のまとめ

`artifacts/b31_decodability_13ckpt_results_summary_v1.md` に書く。

含めるもの：

- 照合と QC の結果（数値の結果より先に書く）
- 13 checkpoint の BAcc、macro-F1、accuracy、正解数の一覧。scale ごとの `m_s` と seed 間の範囲
- `D`、`r`、5.1 の判定
- scale の順位と `m_s` の Spearman 相関（記述のみ。p 値で判定しない）
- permutation の結果（primary のみ）
- sensitivity の3つの representation の要約（記述のみ）
- D1 の結果。あわせて次の限界を書く：signature は各 study の最初の1人の値を使っている。5人の間で値が異なる study が5つある（ds004884、ds006303、ds007286、ds007522、ds008162）。
- D2 の結果。`simple statistics of the actual preprocessed encoder input, including deterministic padding` と表記する。
- D3 と D4 の結果（13 checkpoint それぞれのラベル）
- known-person-disjoint sensitivity の結果
- study ごとの exposure の表（並べて示すだけ。結果との関連を model 化しない）
- 5.3 の判定
- 事前の仕様からの逸脱と、再実行の有無。少なくとも次を書く。
  - 2.1 の経緯（表示の制限、report の上書き、読み取り専用での再照合、J4 の起動方法の変更）
  - 実行の順番を J3 → J2 に変えたこと
  - 抽出の所要時間が、見積もり（1個あたり約1時間）よりかなり短かったこと（1個あたり約10分）。原因は確認していない

表現の制限：

- 「scale の効果」「scale によって変化した」とは書かない。「公開 checkpoint の間で」と書く。
- causal reliance、scanner の効果、site の効果とは解釈しない。
- 気づいた点は「所見」として分けて書き、規則による判定と混ぜない。

## 7. commit、tag、監査用 zip、報告

1. commit し、local で tag `b31-decodability-13ckpt-results-v1` を打つ。
2. 監査用 zip を作る。
   - 名前：`b31_audit_decodability_13ckpt_results_v1_<実行日YYYYMMDD>.zip`
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
   - 以前の zip は消さずに残す。
3. 報告（日本語、簡潔に）：
   - 照合と QC の結果
   - 13 checkpoint の BAcc の一覧、`D` と `r`、5.1 の判定
   - D4 のラベルの内訳（13個のうち、`materially above random-init baseline` の数）
   - 5.3 の判定
   - known-person-disjoint sensitivity が同じ向きかどうか
   - 逸脱と再実行の有無
   - commit、tag、監査用 zip の2つの場所と sha256
4. ここで止める。
