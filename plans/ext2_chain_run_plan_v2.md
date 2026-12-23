# EXT2 chain v1 の実行計画 v2（見積もりの訂正）

- 作成日：2026-12-09（CC）。指示書 `CC_instruction_ext2_ds007857_chain_v1.md` の J5。
- v1（`artifacts/ext2_chain_run_plan_v1.md`）の見積もり（3 章）と終わる日時の目安を直す。**chain の code（tag `ext2-chain-v1`）と起動の命令は変えていない。** 段、点検、記録、止まり方、disk、dry-run、rehearsal は v1 のとおり。
- 主解析の chain は、本人が 2026-12-09 08:30 に起動した（`CHAIN_STATUS.json`：起動時の点検 58 件すべて ok、wait_build で待機中）。

## 1. 起動の命令（v1 と同じ。起動済み）

```
tmux new-session -d -s ext2_chain_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_chain_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_chain_v1_console.log"
```

## 2. 段ごとの見積もり（直したもの）

| 段 | v1 の見積もり | **v2 の見積もり** | 根拠 |
|---|---:|---:|---|
| wait_build | build の終わりまで | build の終わりまで | 3 章 |
| build_check | 1 分未満 | 1 分未満 | 記録を読むだけ |
| select_A | 約 50 分 | **約 0.8〜1.2 時間** | ext1 の select の実測（約 50 分、剛体の shard）。select は shard を全部読むので、affine の shard の大きさの比 1.38 を上限として掛けた（CC の計算。測っていない） |
| **extract_A** | 約 12.8 時間 | **約 17.0〜17.4 時間** | 24 モデル（13 + random-init 5 + HCPYA 6）、GPU ごとに 12 モデル × 5,100〜5,210 秒。affine の 1 モデル（648 人）は ext1 の 3,835 秒 × 1.33〜1.36（pilot v2 の実測の比。`ext2_analysis_plan_facts_v1.md` 341〜356 行） |
| **extract_R_hcpya** | 約 3.2 時間 | **約 3.2 時間** | HCPYA 6 モデルを ext1 の剛体の shard に。GPU ごとに 3 × 3,835 秒 |
| verify | 約 10 分 | 約 10〜20 分 | 30 モデルの file を読む |
| features | 約 1 時間 | **約 1.2〜1.6 時間** | ext1 の features の実測 50 分（剛体）× 1.38 を上限に、DENSE（A と R、選んだ run の mean / std だけ）を足した（CC の計算） |
| analyze | 約 50 分 | 約 50 分 | v1 のとおり（`u5_run` の実測から） |
| **合計（build の後）** | 約 19 時間 | **約 23〜25 時間** | |

- 3 時間を超える段：**extract_A（約 17.0〜17.4 時間）**、**extract_R_hcpya（約 3.2 時間）**。
- v1 の誤りの原因：extract_A の 1 モデルの時間に、剛体の shard の実測（約 64 分）を使っていた（`artifacts/ext2_notes_20261209_v1.md` 2 章）。

## 3. 終わる日時の目安

- build の終わり（`artifacts/ext2_notes_20261209_v1.md` 6 章、J4）：**2026-12-11 の 15 時 20 分〜17 時ごろ**（失敗とやり直しがない場合）。
- chain は `BUILD_COMPLETE.json` を 5 分ごとに確かめるので、build の終わりから 5 分以内に build_check に進む。
- **chain の終わり：2026-12-12 の 14 時〜18 時ごろ**（build の終わり＋約 23〜25 時間）。
- build でやり直しや失敗があれば、その分だけ遅れる。chain が止まった場合（`CHAIN_STOPPED.json`）、CC が再起動することはない。

## 4. ds007857 の chain との関係

- ds007857 の chain（`scripts/ext2_ds007857_chain_v1.py`、run plan `artifacts/ext2_ds007857_chain_run_plan_v1.md`）は、この chain の `CHAIN_COMPLETE.json` を待って始まる。`CHAIN_STOPPED.json` が出た場合は始めない。
- 2 つの chain が同時に GPU を使うことはない（ds007857 の chain は、この chain が完了してから build を始める）。

## 5. 進み具合の見方（v1 のとおり）

```
cat /data1/test/readyneuro/ext2/build_affine_v1/BUILD_STATUS.json
cat /data1/test/readyneuro/ext2/chain_v1/CHAIN_STATUS.json
```

終わったら `CHAIN_COMPLETE.json` または `CHAIN_STOPPED.json` を見る。
