# ext1 の無人の連鎖の停止（2026-12-04 00:50、systemd-oomd）の記録 v1

- 作成日: 2026-12-07（CC。指示書 `CC_instruction_ext1_select_oom_fix_v1.md` の D1）
- 対象: 無人の連鎖 v1（`scripts/ext1_unattended_chain_v1.py`、tag `ext1-unattended-chain-v1`）と、その中の選択（`scripts/ext1_analysis_v2.py select`、tag `ext1-analysis-code-freeze-v2`）
- 調べ方: すべて読み取りだけ（`journalctl --user`、`sar`（sysstat の 10 分ごとの記録 `/var/log/sysstat/sa04`）、`oomctl`、連鎖の状態のファイルと log、page cache の常駐の確認（mmap + mincore））。

## 1. 失ったもの

- **失ったのは待ち時間だけです。** 停止の時点で、ext1 の embedding は 1 つも作られておらず、特徴も解析の結果もありません（抽出は選択の後の段で、まだ始まっていなかった）。
- 選択の出力（`artifacts/ext1_results/selection/`）も作られていません。選択は全員を処理し終えてから folder を作って書く作りで、その前に止まりました（2026-12-07 に確認：folder はない）。書きかけの出力はありません。
- 前処理の出力（648 人の shard、`PREPROCESS_COMPLETE.json`）は、停止の 23 分前に完了しており、影響を受けていません。

## 2. 経緯（確認済みの事実）

| 時刻 | 出来事 | 根拠 |
|---|---|---|
| 2026-12-02 08:46:27 | 本人が連鎖 v1 を起動 | `CHAIN_STATUS.json` の `started` |
| 2026-12-04 00:27:53 | 前処理が完了（681 人中 648 人が成功、33 人が失敗、照合の不合格 0 人。失敗はすべて ds008942） | `build/PREPROCESS_COMPLETE.json`、`chain/preprocess_summary.json` |
| 2026-12-04 00:31:27 | 連鎖が選択を開始（`select: start`） | `logs/ext1_chain_v1.log`、`logs/ext1_select_v1.log`（開始の行だけ） |
| 2026-12-04 00:50:41 | systemd-oomd が、ターミナルの scope と利用者の service 一式を kill。デスクトップの session、`tmux`、連鎖、選択が止まる | `journalctl --user`（3 節） |

- PC の再起動はありません（起動は 2026-10-09）。memory は 251 GB、swap は 15 GB（16 GiB）。
- 選択と連鎖の log に error はありません。`CHAIN_STATUS.json` は `status: running` のまま、選択は開始の記録だけで、終了の記録がありません。`CHAIN_COMPLETE.json` はありません。

## 3. journal の該当行（`journalctl --user --since "2026-12-04 00:25" --until "2026-12-04 01:00"`、抜粋）

```
12月 04 00:50:41 LAB055 systemd[3838]: vte-spawn-409e8930-d1fa-4b14-94a2-d62ff05078d4.scope: systemd-oomd killed some process(es) in this unit.
12月 04 00:50:41 LAB055 systemd[3838]: vte-spawn-409e8930-d1fa-4b14-94a2-d62ff05078d4.scope: Failed with result 'oom-kill'.
12月 04 00:50:41 LAB055 systemd[3838]: vte-spawn-409e8930-d1fa-4b14-94a2-d62ff05078d4.scope: Consumed 3w 3d 23h 4min 130ms CPU time, 233.6G memory peak, 10.5M memory swap peak.
12月 04 00:50:41 LAB055 systemd[3838]: pipewire.service: systemd-oomd killed some process(es) in this unit.
12月 04 00:50:41 LAB055 systemd[3838]: dbus.service: systemd-oomd killed some process(es) in this unit.
12月 04 00:50:41 LAB055 systemd[3838]: dbus.service: Failed with result 'oom-kill'.
12月 04 00:50:41 LAB055 systemd[3838]: gnome-session-manager@ubuntu.service: systemd-oomd killed some process(es) in this unit.
12月 04 00:50:41 LAB055 systemd[3838]: gnome-session-manager@ubuntu.service: Failed with result 'oom-kill'.
12月 04 00:50:41 LAB055 systemd[3838]: gnome-terminal-server.service: systemd-oomd killed some process(es) in this unit.
12月 04 00:50:41 LAB055 systemd[3838]: app-gnome-firefox-1765910.scope: Failed with result 'oom-kill'.
（ほかに gvfs-daemon、wireplumber、pipewire-pulse、evolution-source-registry、IBus、SettingsDaemon、tracker-miner-fs-3、
 speech-dispatcher、別の vte-spawn の scope 2 つ、Evolution の通知、update-notifier も同じ時刻に kill）
```

- この 286 行の中に、kernel の OOM killer の記録はありません（kill したのは `systemd-oomd`）。system 側の `systemd-oomd` の log は、この利用者の権限では読めません（`adm` の group が必要）。
- 選択と連鎖が動いていたのは、1 行目の `vte-spawn-409e8930-….scope`（ターミナルの scope。前処理の 12 process もこの scope で 2 日間動いていた）です。`233.6G memory peak` は、この scope の生涯の最大で、**page cache を含みます**（4 節）。swap の最大は 10.5 MB です。

## 4. memory の実際の使われ方（sysstat の記録、2026-12-04）

| 時刻 | 空き（GB） | 使用中（page cache を除く、GB） | page cache（GB） | swap 使用（GB） | 直接の回収（pgscand/s） | memory の圧力（some, avg10） |
|---|---|---|---|---|---|---|
| 00:30:00 | 159.8 | 9.8 | 88.7 | 0.74 | 0 | 0.00% |
| 00:40:20 | 88.8 | 13.0 | 156.5 | 0.74 | 0 | 0.00% |
| 00:50:20 | 24.8 | 12.4 | 221.2 | 0.74 | 2,827 | **47.86%** |
| 01:00:20 | 34.2 | 6.4 | 217.7 | 0.06 | 1,640 | 0.00% |

（`sar -r`、`sar -S`、`sar -B`、`sar -q MEM` の値。kB を 10^9 で割った。）

- **process が確保した memory（page cache を除く）は、PC 全体で約 12 GB のままでした。swap もほとんど使われていません（0.74 GB のまま）。** 「251 GB と swap を使い切った」のではなく、増えたのは page cache（読んだファイルの写し）で、19 分で約 133 GB 増え、空きが 160 GB から 25 GB まで減りました。
- 00:40〜00:50 の間に、kernel の直接の回収（`pgscand`）が初めて起き（この日のほかの時間帯と、12 月 5〜7 日にはない）、memory の圧力（PSI の some）が 10 秒平均で 47.86% になりました。
- `oomctl` によると、この PC の `systemd-oomd` は、`user@1001.service`（この利用者の service 全体）を memory の圧力で監視しており、限度は **50%（20 秒）** です（swap の使用率の監視は、ここでは対象外）。kill は、この圧力の規則によるものと考えられます（system 側の oomd の log が読めないので、圧力の値そのものは確認できていない）。
- 2026-12-07 の時点でも、ext1 の shard（648 個、391 GB）のうち **176.7 GB が page cache に残っていました**。残っていたのは、名前の順（＝選択が処理する順）で最初の 342 人分の全部と、ds008765 の一部（98.7 GB 中 37.9 GB）、それに前処理が最後に書いた ds009062 と ds008985 の一部です。選択は 19 分で約 143 GB（約 370 人分）を読んだことになり、毎秒約 124 MB で、page cache の増え方（133 GB）と合います。

## 5. 原因（D2 の実測で確かめた。詳細は `artifacts/ext1_analysis_code_amendment_v3.md`）

- 選択は、各被験者の shard を全部読みます（run の数とフレーム数を数えるため）。v2 の code は、読んだ shard の page cache を解放しないので、読んだ量がそのまま memory に残ります。ext1 の shard は合計 391 GB で、memory（251 GB）より大きいので、全員を読む前に空きがなくなり、kernel の回収が始まります。
- 回収の待ちで memory の圧力が上がり、`systemd-oomd` が、圧力の高い利用者の service の中の unit（ターミナルの scope、デスクトップの service 一式）を kill しました。
- 選択の process 自体が確保する memory は、人数によらず約 3.5 GiB です（D2 の実測。見積もりの「2〜4 GB」は、この部分については正しかった）。見積もりが見落としたのは page cache です。
- b31（105 人、shard 59 GB）や pilot では、読む量が memory より十分に小さく、同じ作りでも問題が出ませんでした。

## 6. 2026-12-07 に CC がしたこと（この記録に関係するもの）

- 残っていた ext1 の shard の page cache（176.7 GB）を、`posix_fadvise(DONTNEED)` で解放しました（ファイルには触れていない。解放の後、空きは 27 GB → 192 GB）。測定を、ファイルが cache にない状態で行うためと、次の読み込みで同じ回収が起きないようにするためです。
- `CHAIN_STATUS.json` と log は、読んだだけで変えていません。
