# ext1 pipeline pilot：software の環境 v1

- 作成日: 2026-12-01
- 状態: 2026-12-01 14:02 に本人が FreeSurfer の license を置き、FSL の利用が非商用（大学での学術研究）であることを確認した。その後に導入した（下の 5）。

## 1. 前処理の code が必要とする software（ReadyNeuro `23ddb77`）

`preprocess/openneuro.py` が PATH 上に要求する CLI（行 63–70）:

| CLI | 入る software | 使い方（code の中） |
|---|---|---|
| `N4BiasFieldCorrection` | ANTs | `-d 3 -s 4` |
| `mri_synthseg` | FreeSurfer | `--robust --cpu --threads 1` |
| `mri_convert`、`mri_mask`、`lta_convert` | FreeSurfer | |
| `mri_synthmorph` | FreeSurfer | `register -m rigid -j 1 -t <lta> <moving> <fixed>` |
| `mcflirt` | FSL | `-meanvol -mats` |

python: `requires-python >= 3.14`、`nibabel>=5.4.2`、`nitransforms>=25.1.0`、`numpy>=2.4.6`、`s3fs`、build の extra は `templateflow>=24.2`（`uv.lock` で固定されている）。

## 2. version

- **code にも文書にも、FreeSurfer、FSL、ANTs の version の指定はありません。**
- 手がかり: code は `mri_synthmorph register …` という subcommand の形を使っています。この形（`register` と `apply`）は FreeSurfer 8.0.0 で入ったもので、7.4.1 以前の `mri_synthmorph` にはありません（FreeSurfer の release notes と SynthMorph の説明の頁）。したがって、公開の入力は **FreeSurfer 8.0.0 以降**で作られたと考えられます。
- 公式の container（Docker Hub `freesurfer/freesurfer`）の 8 系: 8.0.0、8.1.0、8.2.0（8.2.0 の image は 2026-04-24 に更新。corpus の archive の一覧の固定日 2026-07-16 より前）。8.2.0 は現在の stable release です。
- **案: FreeSurfer 8.2.0 を使う。** 当時の version が分からないので、8.2.0 は推測です（8.0.0 や 8.1.0 だった可能性も残る）。bit 単位で一致しなかった場合に、version の違いが原因かどうかは、この pilot だけでは区別できません。
- FSL と ANTs にも手がかりはありません。案: FSL は FSL の公式の conda channel の `fsl-mcflirt` の最新版、ANTs は conda-forge の `ants` の最新版（導入の時点の version と checksum を記録する）。

## 3. 管理者権限なしで導入できるか

- この計算機には、`singularity 4.2.2`（`/opt/singularity/4.2.2/bin/singularity`）と `micromamba`、`uv` があり、どれも管理者権限なしで使えます。FreeSurfer、FSL、ANTs は入っていません。
- 導入の案（どれも利用者の領域だけで行い、管理者権限は不要）:

| software | 方法 | 入手元 | 導入先（案） | 容量の目安 |
|---|---|---|---|---|
| FreeSurfer 8.2.0 | `singularity pull` で公式の Docker image を SIF に変換 | `docker://freesurfer/freesurfer:8.2.0` | `/data1/test/readyneuro/tools/ext1/freesurfer_8.2.0.sif` | 約 14 GB（圧縮の image の大きさ） |
| FSL（mcflirt） | `micromamba create` | `https://fsl.fmrib.ox.ac.uk/fsldownloads/fslconda/public`（`fsl-mcflirt`）、conda-forge | `/data1/test/readyneuro/tools/ext1/env_fsl_ants` | 1〜3 GB |
| ANTs（N4） | 同じ環境に `ants` | conda-forge | 同上 | 約 1 GB |
| python 3.14 と ReadyNeuro の build の依存 | `uv sync --extra build`（`uv.lock` のとおり） | PyPI | `/data1/test/readyneuro/tools/ext1/readyneuro_venv` | 1 GB 未満 |
| MNI152NLin2009cAsym | templateflow が初回に取得 | templateflow | `/data1/test/readyneuro/tools/ext1/templateflow` | 100 MB 未満 |

- 合計の目安は約 20 GB で、上限の 40 GB に収まります。
- FreeSurfer の CLI は container の中にあるので、`mri_synthseg` などの名前の小さな wrapper（`singularity exec --bind <作業の directory> <sif> mri_synthseg "$@"`）を PATH に置きます。前処理の code と規則は変えません。
- ReadyNeuro の code は、clone 済みの `/data1/test/readyneuro/sources/ReadyNeuro`（commit `23ddb77`）をそのまま使います。

## 4. 本人の操作が必要なもの（導入の前）

1. **FreeSurfer の license**（必須。SynthSeg は license がないと動かない）:
   - <https://surfer.nmr.mgh.harvard.edu/registration.html> で登録すると（無料）、`license.txt` が email で届きます。
   - その file を `/data1/test/readyneuro/tools/ext1/freesurfer_license.txt` に置いてください（CC は license の内容を repo や zip に入れません）。
2. **FSL の利用条件の確認**: FSL は非商用の利用は無料で、商用には license が必要です。この研究の利用が非商用（学術）であることを確認してください。
3. ANTs、templateflow、python の package には、本人の操作は要りません。

## 5. 導入したもの（2026-12-01）

すべて利用者の領域（`/data1/test/readyneuro/tools/ext1/`）に導入しました。管理者権限は使っていません。

| software | version | 入手元 | checksum | 導入先 | 容量 |
|---|---|---|---|---|---|
| FreeSurfer | **8.2.0**（`mri_convert --version` → `freesurfer 8.2.0`、path `/usr/local/freesurfer/8.2.0-1`） | `docker://freesurfer/freesurfer:8.2.0`（image の digest `sha256:5648104ca75a24f6ee5a8786146f99b405c2bda1da12bff723a15056da8ddf6b`、amd64）を `singularity 4.2.2 pull` で SIF に変換 | SIF の sha256 `dcd05793240526aaaa6292624a42b3572a38d03b3a62785f782068e757173d88` | `freesurfer_8.2.0.sif` | 13.7 GB |
| FSL `mcflirt` | `fsl-mcflirt 2111.0`（`h465c9ab_11`）、`fsl-base 2610.0`、`fsl-miscmaths 2412.7`、`fsl-newimage 2601.0` | `https://fsl.fmrib.ox.ac.uk/fsldownloads/fslconda/public` | `bin/mcflirt` の sha256 `75a193562149cdb9e5b552e37738f0c07b0f907fd9261fb9b49ca5d0a9756ffe`。全 package の URL と md5: `env_fsl_ants_explicit.txt`（sha256 `953904fc…e9ee`） | `env_fsl_ants/` | 0.83 GB（package cache `mamba_root/` 0.56 GB） |
| ANTs `N4BiasFieldCorrection` | `ants 2.6.5`（`hbeacdd8_1`。`--version` → `2.6.5.dev1-g89fa5be`）、`libitk 5.4.8` | conda-forge | `bin/N4BiasFieldCorrection` の sha256 `532ef9b1fd1b9071547a1d9e9ee4d438577fc5c2b0cf0458d2a3f27f7ee1ea57` | 同上 | 同上 |
| python と ReadyNeuro の build の依存 | python 3.14.8（uv が管理）、nibabel 5.4.2、nitransforms 25.1.0、numpy 2.5.3、templateflow 25.1.2 | PyPI、`uv sync --frozen --extra build`（ReadyNeuro `23ddb77` の `uv.lock`、sha256 `c16a7b83…aaea`） | `uv.lock` が全 package の hash を固定 | `readyneuro_venv/`（cache `uv_cache/`、python `uv_python/`） | 0.53 GB（cache 0.50 GB） |
| MNI152NLin2009cAsym | templateflow が初回の利用時に取得 | templateflow | （P3 の後に記録） | `templateflow/` | — |
| 道具 | micromamba 2.9.0、uv 0.13.0、singularity 4.2.2（既存） | | | | |

- 取得した量: FreeSurfer の image 約 14 GB（圧縮）、conda の package 約 0.6 GB、PyPI の package 約 0.5 GB。合計は上限の 40 GB に収まりました。`singularity pull` の途中の cache（27 GB）は、SIF を作った後に削除しました。導入先の合計は 16 GB です。
- FreeSurfer の CLI（`mri_synthseg`、`mri_synthmorph`、`mri_convert`、`mri_mask`、`lta_convert`）は、`bin/` の wrapper から `singularity exec --cleanenv` で container の中のものを呼びます。引数は変えません。thread 数の環境変数（`OMP_NUM_THREADS`、`ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS`）を container に渡し、license は container の中の `/opt/fs_license.txt` に読み取り専用で bind して `FS_LICENSE` で指定します。`mcflirt` と `N4BiasFieldCorrection` は `bin/` に symlink を置きました。
- 前処理の code の preflight は、host の `FS_LICENSE` も調べます（P3 の最初の起動はこれが未設定で、処理の前に止まりました。6 を参照）。
- license の file の内容は、repo にも zip にも入れていません。

## 6. P2 と P3 の記録（2026-12-01）

### P2（raw の取得）

- builder 自身の `discover()`（ReadyNeuro `23ddb77`、`dataset_configs/openneuro.yaml` に `subjects` だけを与えた）で、5 人の T1 と run を決めました。T1 と run の一覧、順序、TR は、5 人すべてで rebuild manifest と同じでした（`artifacts/ext1_pipeline_pilot/discover_vs_manifest.json`）。
- その 34 file（T1 5、BOLD 29）を `/data1/test/readyneuro/ext1_pilot/raw/` に匿名の HTTPS で取得しました。合計 3.40 GB（上限 20 GB）。size は HEAD と 34 / 34 一致。file ごとの URI、size、ETag、sha256: `artifacts/ext1_pipeline_pilot/raw_files_v1.csv`。
- dataset の version（最新の snapshot）: ds000030 1.0.0（2020-04-21）、ds000201 1.0.3（2020-02-18）、ds000221 1.0.0（2020-07-22）、ds002785 2.0.0（2020-07-21）、ds002790 2.0.0（2020-07-21）。どれも 2026-08-02（manifest の `sampled`）より後の snapshot はありません（`artifacts/ext1_pipeline_pilot/dataset_versions_v1.json`）。
- builder は、作業の directory（scratch）に raw を自分で取得し直し、被験者ごとに消します（規則どおり）。そのため、P3 の後に bucket の ETag を確かめ直し、34 / 34 が P2 の時点と同じでした（`etag_recheck_v1.json`）。

### P3（入力の作成）

- コマンド（ReadyNeuro の clone で実行。`--set` は出力先と並列の数だけ。前処理の規則は変えていない）:
  `env -u AWS_PROFILE PATH=/data1/test/readyneuro/tools/ext1/bin:/usr/local/bin:/usr/bin:/bin TEMPLATEFLOW_HOME=/data1/test/readyneuro/tools/ext1/templateflow FS_LICENSE=/data1/test/readyneuro/tools/ext1/freesurfer_license.txt CUDA_VISIBLE_DEVICES= /data1/test/readyneuro/tools/ext1/readyneuro_venv/bin/python -m readyneuro.builder.driver --config dataset_configs/openneuro.yaml --set 'subjects=[5 人の work key]' --set results_dir=/data1/test/readyneuro/ext1_pilot/build/results --set scratch=/data1/test/readyneuro/ext1_pilot/build/scratch --set pretrain_root=/data1/test/readyneuro/ext1_pilot/build/shards --set out_profile=null --set workers=5 --set stage_ahead=5 --set batch_workers=5`
- 起動は 3 回。最初の 2 回は環境の設定の誤りで、shard は 1 つも作られていません。
  1. 14:11: host の `FS_LICENSE` が未設定で、前処理の preflight で止まった（処理の前。1 秒）。
  2. 14:12–14:24: FreeSurfer の wrapper の `--cleanenv` が、前処理の code の設定する `FSLOUTPUTTYPE` を container に渡さず、5 人すべてが `lta_convert` で止まった（anat の段階）。wrapper を直し、code が設定する 5 つの環境変数（`FSLOUTPUTTYPE`、`OMP_NUM_THREADS`、`OPENBLAS_NUM_THREADS`、`MKL_NUM_THREADS`、`ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS`）をすべて渡すようにした。
  3. 14:25–15:07: 5 人すべて完了（`5 shipped, 0 failed`）。
  log: `artifacts/ext1_pipeline_pilot/build_records/`。
- 所要時間: 5 人を 5 worker（5 core）で並行して、**wall time 41.8 分**。被験者ごとの完了は、開始から 19、35、37、39、42 分。
- CPU 時間: 外部の tool（SynthSeg、SynthMorph、mcflirt、N4 など）が動いていた時間の合計は、10 秒ごとの sample から約 84 core 分（5 人の合計）。python の resample と書き出しは含まない。1 人あたり、少なくとも約 17 core 分、多くて約 42 core 分（wall time × 5 core ÷ 5 人）。
- memory: 1 process の peak は 15.2 GB（`mri_synthseg`。文書の 14.5 GB に近い）、5 人を並行したときの合計の peak は 46.7 GB。被験者ごとの合計の peak は 13.6–19.2 GB。
- 作り直した shard の sha256: `artifacts/ext1_pipeline_pilot_shard_comparison_v1.json` の `rebuilt_sha256`。
