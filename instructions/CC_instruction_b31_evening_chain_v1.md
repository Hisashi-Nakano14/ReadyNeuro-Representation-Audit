# CC 指示書：再抽出の完了を待って、E3 と post hoc の追加解析を続けて行う（v1）

- 作成日：2026-11-30
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 一緒に渡すもの：`CC_instruction_b31_posthoc_set2_v1.md`
- すでに渡してあるもの：`CC_instruction_b31_reextract_qc_and_status_v1.md`

## 状況

- 再抽出（E2）は、本人がターミナルから起動済みである（`tmux` の session `b31_reextract`）。
- 本人はこの後不在になる。確認が必要な点は、判断せずに報告に書いて止まる。

## 予想時間

| 内容 | 予想時間 |
|---|---|
| 再抽出の完了を待つ | 約20分。最長で約2時間 |
| E3（比較、記録、zip） | 10〜15分 |
| post hoc の追加解析（set 2） | 60〜90分 |

本人がターミナルから実行するものはない。

## 手順

### 1. 再抽出の完了を待つ

- `/data1/test/readyneuro/logs/b31_reextract_qc_v1.log` に `[reextract] DONE` が出るまで待つ。
- 5分おきに確認する。最長で3時間まで待つ。
- 確認は、log を読むことと `tmux has-session -t b31_reextract` だけで行う。`pgrep` は使わない（以前、待機の loop が自分自身に一致して終わらなくなったため）。
- 待機の loop には必ず上限の回数を付け、終わったら残さない。
- job には触れない。止めない。再起動しない。

**次の場合は、何もせずに報告して止まる。**

- 3時間たっても `[reextract] DONE` が出ない。
- log に `Traceback`、`FAIL`、`refusing` が出ている。
- session が消えているのに `[reextract] DONE` が出ていない。

### 2. E3 を実行する

`CC_instruction_b31_reextract_qc_and_status_v1.md` の E3 を、書かれているとおりに実行する。

### 3. 判定によって分かれる

- **`RE-EXTRACTION EQUIVALENCE: PASS (bitwise)` で、tag `b31-reextract-equivalence-qc-v1` を打てた場合**：続けて、`CC_instruction_b31_posthoc_set2_v1.md` を最初から最後まで実行する。
- **`NOT BITWISE` の場合**：E3 の報告だけをして止まる。post hoc の追加解析には進まない。

### 4. 守ること

- GPU を使う処理、download、job の起動はしない。
- 2つの指示書に書かれていない変更や解析はしない。
- 凍結済みのファイル、既存の tag、既存の結果を変更しない。

## 最後の報告

次を1つの報告にまとめる。

1. 再抽出の完了時刻と、1個あたりの所要時間
2. E3 の判定、比べた数と一致した数
3. post hoc の追加解析に進んだかどうか。進んだ場合は、その指示書の S1 の報告の項目すべて
4. 判断せずに残した点
5. commit、tag、監査用 zip の場所と sha256
