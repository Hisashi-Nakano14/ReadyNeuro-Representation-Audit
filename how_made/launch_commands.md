# 起動の command（既存の run plan の行を、そのまま写した）

CC はこれらを実行していない。起動はすべて本人が行った（各 run plan による）。

## ext1_run_plan_v5.md

```
line 12:tmux new-session -d -s ext1_chain_v3 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext1_unattended_chain_v3.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext1/logs/ext1_chain_v3_console.log"
```

## ext2_pilot_run_plan_v2.md

```
line 33:tmux new-session -d -s ext2_pilot_v2 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_pilot_v2.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_pilot_v2_console.log"
```

## ext2_build_affine_run_plan_v1.md

```
line 13:tmux new-session -d -s ext2_build_affine_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_build_affine_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_build_affine_v1_console.log"
```

## ext2_chain_run_plan_v2.md

```
line 10:tmux new-session -d -s ext2_chain_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_chain_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_chain_v1_console.log"
```

## ext2_smoke_run_plan_v1.md

```
line 12:tmux new-session -d -s ext2_smoke_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_smoke_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_smoke_v1_console.log"
```

## ext2_ds007857_download_plan_v2.md

```
line 15:tmux new-session -d -s ext2_ds007857_fetch_v2 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_ds007857_fetch_v2.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_ds007857_fetch_v2.log"
```

## ext2_ds007857_chain_run_plan_v1.md

```
line 10:tmux new-session -d -s ext2_ds007857_chain_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_ds007857_chain_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_ds007857_chain_v1_console.log"
```

