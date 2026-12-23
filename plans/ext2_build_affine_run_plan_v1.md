# EXT2 affine の本番 build の run plan v1

- 作成日：2026-12-08。作成者：CC。
- 指示書：`artifacts/CC_instruction_ext2_build_affine_v1.md` の E6。
- script：`scripts/ext2_build_affine_v1.py`。
  - pilot v2 の build の code（`scripts/ext2_pilot_build_v2.py`）を import して再利用している。v2 の file は変えていない。
- 処理計画：`artifacts/ext2_processing_plan_v1.md`（tag `ext2-processing-plan-v1`）。
- 起動するのは本人。CC は起動しない。

## 1. 起動コマンド（指示書の 6 章と同じ）

```sh
tmux new-session -d -s ext2_build_affine_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_build_affine_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_build_affine_v1_console.log"
```

- guard flag をつけずに実行すると、計画と起動時の点検を表示して終わる。file も log も書かない。
- 起動時の点検（1 つでも NO なら、起動しない）：
  - tag `ext2-processing-plan-v1`、`ext2-builder-patch-v1`、`ext2-build-affine-prep-v1` がある。
  - builder が commit `30808f3` にある。kernel の sha256 が合う。
  - cohort の一覧の sha256 が記録（`9c53ee49…4344`）と合う。648 人で、重複がない。
  - 648 人の raw と、ext1 の shard がある。
  - canary の 9 人の、pilot v2 の affine の shard がある。
  - `/data1` の空きが 700 GB 以上（再開のときは、残りの人数の割合に応じて減らす）。
  - 同じ build の scope が動いていない。
  - build の環境（thread 数、device、道具）が ext1 の `subject_env()` と同じ。
  - `BUILD_ABORTED.json` がない。
- tmux の画面を見るとき：`tmux attach -t ext2_build_affine_v1`（離れるときは Ctrl-b d）。

## 2. 予想時間と、終わる日時の目安

- build の本体は約 **70.8 時間**。pilot v2 の実測から、648 人、8 並列で外挿した値（`artifacts/ext2_pilot_report_v1.md` 4 章）。
- 被験者ごとの QC がこれに加わる。shard の検証、patch 数、幾何の QC で、1 人 1〜2 分、8 並列で合計 1.5〜3 時間と見込む。
- **合計は約 72〜74 時間**。
- 終わる日時の目安：起動から約 3 日。
  - 例えば 2026-12-08（火）18:00 に起動すると、**2026-12-11（金）18:00〜20:00 ごろ**。
- 待ち行列の並び：
  1. canary の 9 人（ext1 で時間がかかった順。最初の 2 人で、それぞれ 100 分前後）。
  2. 残りの 639 人（ext1 で時間がかかった順）。
- 長い被験者を先に処理するので、終わりに近づくほど 1 人あたりの時間は短くなる。

## 3. 進み具合の見方

```sh
cat /data1/test/readyneuro/ext2/build_affine_v1/BUILD_STATUS.json
```

| 項目 | 意味 |
|---|---|
| `status` | `running`、`complete`、`aborted` |
| `done` | 完了した人数（648 人のうち） |
| `failed` | 失敗している人数（再試行を待つ人を含む） |
| `failed_E1` | 2 回失敗した人数（E1。これ以上試さない） |
| `running` | 今 build している被験者 |
| `remaining` | 残りの人数 |
| `canary.state` | `pending`（確認中）、`passed`（9 人すべて一致）、`failed` |
| `free_gb` | `/data1` の空き（GB） |

そのほかの見方：

- 被験者ごとの記録：`/data1/test/readyneuro/ext2/build_affine_v1/build_status.csv`（1 回の試行で 1 行）。
- 全体の log：`/data1/test/readyneuro/ext2/build_affine_v1/logs/build_affine_v1.log`。
- 被験者ごとの log：`/data1/test/readyneuro/ext2/build_affine_v1/affine/logs/<key>.log`。

## 4. 終わったときの見え方

- `BUILD_COMPLETE.json` ができる。
  - path は `/data1/test/readyneuro/ext2/build_affine_v1/BUILD_COMPLETE.json`。
  - 中身は、完了の人数、E1 の人数と一覧（各試行の失敗の段と理由）、canary の結果、QC の印（E3 と E4 に当たった被験者）。
- `BUILD_STATUS.json` の `status` が `complete` になる。
- console に `COMPLETE` の行が出る。
- 出力の場所：
  - shard：`build_affine_v1/affine/shards/train/MNI152NLin2009cAsym_affine/<key>.tar`
  - 変換：`build_affine_v1/affine/transforms/<key>/`
  - QC の記録：`build_affine_v1/affine/qc/<key>.json`
  - 完了の印：`build_affine_v1/affine/done/<key>.json`
  - canary の記録：`build_affine_v1/canary.json`
- scratch は、被験者ごとに消える。終わった時点で `affine/hold/` は空になる。
- 容量の目安：
  - shard が約 0.54 TB。
  - build 中は、8 人分の scratch（1 人 最大約 19 GB）が一時的に加わる。

## 5. 止まったときの見え方

止まる条件に当たると、新しい build を始めない。動いている build は、終わるまで待つ。その後、`BUILD_ABORTED.json` に理由を書いて止まる。

| 条件 | `BUILD_ABORTED.json` の `reason` |
|---|---|
| canary が pilot v2 と bitwise に一致しない。または canary の被験者が 2 回失敗した | `canary mismatch: …` または `canary: …` |
| `/data1` の空きが 100 GB を下回った | `/data1 free … GB < 100 GB` |
| 失敗した被験者が 33 人に達した | `failed subjects reached 33 …` |
| scope が完了の前に終わった（OOM や oomd による kill など） | `the build scope ended without BUILD_COMPLETE.json …`（memory.events を含む） |

- `BUILD_STATUS.json` の `status` は `aborted` になる。console には `STOPPED` の行が出る。
- `BUILD_ABORTED.json` がある間は、同じコマンドで起動しても始まらない（起動時の点検で NO になる）。
- 原因を確かめた後で続けるなら、本人が `BUILD_ABORTED.json` の名前を変えてから、同じコマンドで起動する。CC は再起動しない。

## 6. 機械が再起動した場合

同じコマンド（1 章）で起動し直す。

- 完了の印がある被験者は飛ばす。
- 再起動で中断された試行は「中断」として記録する。失敗の回数には数えず、最初から作り直す。
  - 作りかけの出力は `affine/incomplete/<key>.<時刻>/` に移す（消さない）。
  - その試行の scratch は消す。
- canary の比較が済んでいない完了済みの被験者は、起動の直後に比べる。
- 空きの点検は、残りの人数に応じて下げる（700 GB × 残りの割合。100 GB 未満にはしない）。

## 7. 失敗した被験者

- 1 回目の失敗：
  - その試行の scratch を消す。作りかけの出力を `incomplete/` に移す。
  - 同じ設定で、すぐにもう 1 回だけ試す（待ち行列の先頭に戻す）。
  - 再起動の後も、失敗が 1 回の被験者は、もう 1 回試す。
- 2 回目の失敗：E1 として記録し、それ以上試さない。

## 8. 起動の後に CC が行うこと

- 本人が「終わった」または「止まった」と伝えるまで、CC は何もしない。
- 第2部（解析計画）が固定されるまで、解析のコードは書かず、動かさない。
