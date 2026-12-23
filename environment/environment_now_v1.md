# 環境の記録（2026-12-21 に CC が取得。取得の時点の状態。計算の時点と同じとは限らない）

## OS
Linux LAB055 6.8.0-138-generic #138-Ubuntu SMP PREEMPT_DYNAMIC Fri Jul 31 22:41:49 UTC 2026 x86_64 x86_64 x86_64 GNU/Linux
NAME="Ubuntu"
VERSION="24.04.4 LTS (Noble Numbat)"

## python / torch / CUDA
.venv/bin/python: 3.14.8 torch=2.11.0+cu128 cuda 12.8 cudnn 91900
/data1/test/venvs/b31-probe/bin/python: 3.14.8 torch=なし
/data1/test/readyneuro/tools/ext1/readyneuro_venv/bin/python: 3.14.8 torch=なし

## GPU
index, name, driver_version, memory.total [MiB]
0, NVIDIA RTX PRO 6000 Blackwell Max-Q Workstation Edition, 610.57.04, 97887 MiB
1, NVIDIA RTX PRO 6000 Blackwell Max-Q Workstation Edition, 610.57.04, 97887 MiB

## CPU
CPU(s):                                  64
Model name:                              Intel(R) Xeon(R) w7-3565X
Thread(s) per core:                      2
Core(s) per socket:                      32
Socket(s):                               1

## memory
               total        used        free      shared  buff/cache   available
Mem:             251          15          68           0         169         235

## FreeSurfer / SynthMorph
13691109376 /data1/test/readyneuro/tools/ext1/freesurfer_8.2.0.sif
- FreeSurfer の版は、既存の記録 `existing_records/ext1_pipeline_environment_v1.md`（59 行）にある：8.2.0（`mri_convert --version` → `freesurfer 8.2.0`）、image `docker://freesurfer/freesurfer:8.2.0` と digest。
- SynthMorph（`mri_synthmorph register`）と SynthSeg（`mri_synthseg`）は、この container の中のものを、`bin/` の wrapper から呼ぶ（同じ記録の 67 行）。
- この記録の作成で、FreeSurfer の command は動かしていない。license は読んでいない。
