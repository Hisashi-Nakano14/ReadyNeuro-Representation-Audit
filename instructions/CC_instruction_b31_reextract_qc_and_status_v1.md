# CC 指示書：再抽出による同等性の QC と、研究の状態の記録（v1）

- 作成日：2026-11-30
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 起点：commit `b5b2b9a`（tag `b31-decodability-13ckpt-results-v1`）

## 0. 位置づけ

13 checkpoint の結果を短い技術報告にまとめることにした。その前に、次の2つを行う。

1. **再抽出による同等性の QC**：pilot の2 checkpoint は pilot の時点で抽出し、新しい11 checkpoint は 2026-11-30 に抽出した。11-30 の抽出は1個あたり約9分で、見積もり（約1時間）よりかなり短く、原因は確認していない。13個を並べて比べるには、現在の条件で抽出した embedding が、凍結済みの pilot の embedding と同じになることを確かめる必要がある。
2. **研究の状態の記録**：各 arm の現在の位置づけを1つの文書にまとめる。

これは QC と記録であり、解析ではない。結果、判定、規則は変更しない。

## 予想時間

| 段階 | 誰が | 内容 | 予想時間 |
|---|---|---|---|
| E1 | CC | QC の script と test の作成、起動コマンドの提示、状態の記録 | 30〜40分 |
| E2 | 本人 | pilot の2 checkpoint の再抽出（GPU 1） | 約20分（11-30 と同じ速さの場合）。最長で約2時間（pilot と同じ速さの場合。1時間超） |
| E3 | CC | 比較、記録、commit、zip | 10〜15分 |

## 禁止

- 凍結済みのファイル、既存の tag、既存の結果と embedding の変更
- `embeddings/b31_primary_v1/` と `b31_posthoc_baseline_v1/` への書き込み
- 解析（probe、判定、要約）の再実行
- CC による GPU の処理と job の起動
- この指示書に書かれていない変更。必要になったら、変更せずに報告して止める
- push

---

## E1. 準備（CC）

### E1-1. QC の script

`scripts/b31_reextract_equivalence_qc_v1.py` を新しく作る。凍結済みのファイルは変更しない。

**extract モード**（本人が起動する。GPU を使う）

- 対象：`readyneuro-747h/seed42` と `readyneuro-22373h/seed42`
- 凍結済みの pilot の main() を、13 checkpoint の抽出と同じ経路でそのまま呼ぶ。
- 出力先は、専用の tree `/data1/test/readyneuro/embeddings/b31_reextract_qc_v1/` とする。
- GPU 1 だけを使う（`CUDA_VISIBLE_DEVICES=1`）。`HF_HUB_OFFLINE=1`。thread の設定は 13 checkpoint の抽出と同じ。
- `--i-am-the-user-starting-a-long-job` がなければ実行を拒否する。
- 1個ごとの所要時間を記録する。

**compare モード**（CC が実行する。GPU を使わない）

- 再抽出した出力と、凍結済みの pilot の embedding を、105人すべて、保存されているすべての配列について比べる。
- 判定の基準（この指示書で固定する）：
  - すべての配列が bit 単位で一致 → `RE-EXTRACTION EQUIVALENCE: PASS (bitwise)`
  - 1つでも一致しない → `RE-EXTRACTION EQUIVALENCE: NOT BITWISE`。一致しなかった配列の数、絶対差の最大値、相対差の最大値を報告する。この場合、結論は出さず、本人の判断を待つ。
- 比べたファイルと配列の数、一致した数を報告する。
- 凍結済みの embedding は読むだけにする。

### E1-2. test

compare の関数について、synthetic data での test を付ける（一致する場合、1 bit だけ違う場合、ファイルが足りない場合）。旧版の guard test 2件は `--deselect` で外す。test が実データの出力先にファイルを作らないことを確認する。

### E1-3. 起動コマンド

本人が `tmux` の中で実行する起動コマンドを、報告に書く。

- 変数に頼らず、path をすべて書いた形にする（1行でそのまま貼れること）。
- log の場所、完了の確認方法、途中で止まった場合の再開方法を書く。
- 起動コマンドの中で、照合などの成否を `| tee … &&` でつながない。

### E1-4. 研究の状態の記録

`artifacts/b31_project_status_v1.md` を作る。既存の artifact の内容を転記するだけにし、新しい解釈を加えない。

- causal arm：`NO-GO_THIS_DESIGN / CLOSED`（根拠の artifact）
- ReadyNeuro の中での alternative sex-balanced causal cohort：`HOLD`
- 13-checkpoint decodability descriptive arm：実行済み。結果は tag `b31-decodability-13ckpt-results-v1`
- scale についての主張：`public checkpoint comparison` に限定
- A 単独の論文化：規則による判定は `MANUSCRIPT CANDIDATE — requires scientific review`
- **本人の判断（2026-11-30）**：短い技術報告としてまとめる。あわせて、記録として凍結する。scale に沿った傾向を確かめる追加の研究（holdout の拡張）は行わない。
- 未了の事項：この指示書の QC
- tag、commit、監査用 zip の一覧

### E1-5. commit と報告

E1-1 から E1-4 を commit し、次を報告して止める。

- 新しく作ったファイル、commit、`git status`
- test の結果
- **E2 の起動コマンド**、所要時間の見積もり、完了の確認方法

---

## E2. 再抽出（本人）

CC は起動しない。E1 の報告にある起動コマンドを、本人がターミナルで実行する。

---

## E3. 比較と記録（CC）

本人が「再抽出が終わった」と伝えた後に行う。

1. 再抽出の出力がそろっていること、log に error がないことを確認する。
2. compare モードを1回実行する。
3. 結果を `artifacts/b31_reextract_equivalence_qc_v1.md` と `.json` に書く。
   - 判定、比べた数、一致した数
   - 再抽出の所要時間。pilot の時点、11-30 の抽出、今回の再抽出の3つを並べる
   - 所要時間の差の原因は、確認できた範囲だけを書く。推測は推測と明記する
4. `artifacts/b31_project_status_v1.md` の未了の事項を、版を上げた新しいファイルで更新する。
5. commit する。判定が `PASS (bitwise)` の場合に限り、local で tag `b31-reextract-equivalence-qc-v1` を打つ。
6. 監査用 zip を作る。
   - 名前：`b31_audit_reextract_qc_v1_<実行日YYYYMMDD>.zip`
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
   - 以前の zip は消さずに残す。
7. 報告して止める。
   - 判定、比べた数と一致した数、所要時間
   - `NOT BITWISE` の場合は、差の大きさと、どの配列で起きたか
   - commit、tag、監査用 zip の2つの場所と sha256
