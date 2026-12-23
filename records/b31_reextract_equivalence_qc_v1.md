# 再抽出による同等性の QC（v1）

- 作成日: 2026-11-30
- 根拠: `CC_instruction_b31_reextract_qc_and_status_v1.md`（E3）、`CC_instruction_b31_evening_chain_v1.md`
- これは QC であり、解析ではありません。結果、判定、規則は変更していません。
- 機械可読版: `b31_reextract_equivalence_qc_v1.json`（`scripts/b31_reextract_equivalence_qc_v1.py compare` が 1 回だけ書き出したもの）

## 判定

**`RE-EXTRACTION EQUIVALENCE: PASS (bitwise)`**

| 項目 | 数 |
|---|---|
| 比べたファイル | 216（2 checkpoint × (npz 105 + QA token 3)） |
| 比べた配列 | 1,686（2 checkpoint × (105 npz × 8 配列 + QA token 3)） |
| bit 単位で一致した配列 | 1,686 |
| 一致しなかった配列 | 0 |
| 足りないファイル / 余分なファイル / 足りない配列 | 0 / 0 / 0 |

- 比べた配列: 各 npz の `block_index`、`start_frame`、`end_frame`、`in_K18`、`in_K16`、`mean1024`、`temporal4096`、`meansd2048`、および `qa_tokens/*.npy`（fp16 の token 全体）。dtype、shape、bytes がすべて一致することを条件にしました。
- 凍結済みの pilot の embedding（`/data1/test/readyneuro/embeddings/b31_primary_v1/`）は読むだけで、書き込んでいません。

## 再抽出の実行

- 本人がターミナル（`tmux` session `b31_reextract`）で起動しました。GPU 1、`HF_HUB_OFFLINE=1`、thread 8。
- 出力先: `/data1/test/readyneuro/embeddings/b31_reextract_qc_v1/`（専用の tree）
- log: `/data1/test/readyneuro/logs/b31_reextract_qc_v1.log`（写しは `artifacts/b31_reextract_qc_run_records/`。`[reextract] DONE`、`Traceback` / `FAIL` / `refusing` は 0 件）
- 2 個とも `ran (rc=0)`、105 / 105 人、決定性の 3 clip は bitwise で一致しました。
- 比較: 2026-11-30 16:11（GPU なし、1 回）。log: `/data1/test/readyneuro/logs/b31_reextract_compare_v1.log`

## 所要時間

| checkpoint | pilot の時点（2026-11-27） | 11-30 の抽出（新しい 11 個） | 今回の再抽出（2026-11-30） |
|---|---|---|---|
| readyneuro-747h/seed42 | 3,720 秒（10:17 開始） | — | 541 秒（15:51 開始） |
| readyneuro-22373h/seed42 | 3,566 秒（11:19 開始） | — | 547 秒（16:00 開始） |
| 新しい 11 checkpoint | — | 538〜548 秒 | — |
| （参考）random-init 5 seed | — | 526〜555 秒 | — |

被験者 1 人あたりの秒数（`clips/*.qc.json` の `seconds`）:

| | 中央値 | 最小 | 最大 |
|---|---|---|---|
| pilot 747h/seed42 | 31.8 | 12.4 | 129.0 |
| pilot 22373h/seed42 | 32.2 | 3.9 | 137.6 |
| 再抽出 747h/seed42 | 4.8 | 2.9 | 12.6 |
| 再抽出 22373h/seed42 | 4.9 | 2.9 | 12.8 |
| 11-30 747h/seed43（参考） | 4.9 | — | — |

### 所要時間の差の原因

**確認できたこと**:

- 出力は bit 単位で一致しました。したがって、時間の差は出力の値に影響していません。
- `extraction_run.json` に記録された環境は、pilot と今回で同じでした（Python 3.14.8、torch 2.11.0+cu128、CUDA 12.8、GPU は NVIDIA RTX PRO 6000 Blackwell Max-Q、`CUDA_VISIBLE_DEVICES=1`、torch の thread 8、`OMP_NUM_THREADS=8`、platform も同じ）。違うのは git の commit（pilot `09ab6bb`、今回 `c074b84`）だけで、抽出に使う凍結済みのファイル（`b31_extract_embeddings.py` など）は同一です。
- forward の回数（2,582）と peak VRAM（1.47 GiB）も同じです。
- 差は被験者ごとの時間全体に及んでいます（中央値で約 6.5 倍）。

**確認できていないこと（以下は推測です）**:

- 2026-11-27 の時点での、GPU 1 や CPU、disk を使っていたほかの process の有無は記録がなく、確認できません。ほかの job との競合があった可能性があります（推測）。
- raw の tar（/data1）を読む速さが、file cache の状態などで違った可能性があります（推測）。
- これらを確かめる記録はないため、原因は特定していません。

## 結論の範囲

- 現在の条件で抽出した pilot の 2 checkpoint の embedding は、凍結済みの pilot の embedding と bit 単位で同一でした。
- この QC は、13 checkpoint の結果（tag `b31-decodability-13ckpt-results-v1`）の数値や判定を変更しません。
