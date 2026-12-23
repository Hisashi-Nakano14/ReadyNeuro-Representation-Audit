# ext1 S1：公開 code の確認（実行していない）

- 作成日: 2026-12-01
- 読んだだけで、前処理は実行していません。新しい取得は、repository の HEAD の確認（`git ls-remote`）だけです。repository の中身は、既存の clone を読みました。

## 1. repository

| | ReadyNeuro（corpus を作る code） | CortexMAE-ReadyNeuro（model の code。この repo の upstream） |
|---|---|---|
| 場所 | <https://github.com/SophontAI/ReadyNeuro> | <https://github.com/SophontAI/CortexMAE-ReadyNeuro> |
| commit | `23ddb7754cbd902ff382baeac67f09e6c8b9d4e8`（2026-11-26。2026-12-01 の `git ls-remote` で HEAD と一致） | `822468e6f9d60a7e41f0d20629fc8a59eee2b85a`（2026-11-26。同じく HEAD と一致） |
| license | code は MIT（Sophont AI）。corpus は CC0 1.0（`DATA_LICENSE.md`）。manifest も CC0 | MIT |
| 既存の clone | `/data1/test/readyneuro/sources/ReadyNeuro` | この repo |

## 2. 新しい OpenNeuro の study から、同じ形式の入力（shard）を作れるか

**作れる見込みです（code の上では）。**

- 前処理の本体は `preprocess/openneuro.py`（README の言う from-raw kernel）です。単独の script で、`readyneuro` の package を import しません。
- driver（`python -m readyneuro.builder.driver --config dataset_configs/openneuro.yaml`）の OpenNeuro の discover（`src/readyneuro/builder/discover/openneuro.py`）は、`cfg["subjects"]` に work key（`<accession>__<label>`）の一覧を与えると、seed による抽出（`sample_batch`）を使わずに、その被験者だけを処理します。`scripts/native_smoke.py` も、この仕組みで 1 人を処理します。
- 出力は、1 被験者 1 つの WebDataset の tar（schema version 3）です。BOLD は 1 s に resample された in-mask の int8、T1 の 1 mm の層と組織の mask を含みます（`src/readyneuro/builder/finalize_pretrain.py`）。b31 の shard と同じ形式です。
- 書き出し先: 公開の bucket（`s3://openneuro/v1/`）ではなく、自分の置き場（`pretrain_root` と `out_profile`）を指定する必要があります。local の path を書き出し先にできるかどうかは、確かめていません。

**足りない部分、注意する部分**

- builder は、run の task を区別しません。被験者の `func/*_bold` を（50 frame 以上のものを）最大 20 個、file 名の順に選びます。rest だけの shard を作るには、選ぶ run を変える必要があります（corpus の規則からの逸脱になる）。逆に、corpus と同じ規則で作るなら、task の run も入ります。
- 外部の software の version が文書に書かれていません（下の 3）。
- OpenNeuro の study の version（snapshot）は、corpus では固定されていませんでした。新しい study は、取得する snapshot を固定して記録すれば足ります。

## 3. 必要な入力と、外部の software

- 入力: 被験者ごとに `anat/*_T1w.nii*`（最初の 1 つ）と、`func/*_bold.nii*`（50 frame 以上、最大 20 個）、BOLD の sidecar（RepetitionTime。dataset の階層の `*_bold.json` を含む）、`participants.tsv`（age と sex を metadata に入れる）。T1w のない被験者は作れません。T1 の FOV が 100 mm 未満の被験者は外されます。脳の coverage が 60% 未満の run は外されます。
- 外部の software（PATH 上に必要。`BUILDING.md` の External tools）:
  - FreeSurfer: `mri_synthseg`（`--robust --cpu --threads 1`）、`mri_synthmorph`（rigid）、`mri_convert`、`mri_mask`、`lta_convert`。FreeSurfer の license（無料の登録）が必要。
  - FSL: `mcflirt`（非商用は無料）
  - ANTs: `N4BiasFieldCorrection`
  - templateflow（`MNI152NLin2009cAsym`）、aws CLI v2.13 以上
  - python: `nibabel>=5.4.2`、`nitransforms>=25.1.0`、`numpy>=2.4.6`（`pyproject.toml`、`uv.lock` あり）
- **version**: FreeSurfer、FSL、ANTs の version は、文書にも shard の metadata（`<shard>.json`）にも書かれていません。`mri_synthmorph` があることから FreeSurfer 7.4 以降と推測できますが、確かめていません。

## 4. 計算時間と資源（`BUILDING.md` の Cost）

- CPU のみ（GPU は不要。SynthSeg は `--cpu`）。1 被験者 1 core。thread 数は 1 に固定（`OMP_NUM_THREADS=1`、`ITK_GLOBAL_DEFAULT_NUMBER_OF_THREADS=1`）。
- 時間: 被験者ごとに約 340 s、run ごとに約 50 s、frame ごとに約 0.3 s。典型的な run は約 130 s。4 run・911 frame の被験者で 14 分、訓練の record の中央値は約 16 分。
- memory: peak で 14.5 GB（1 被験者あたり）。config の既定は 24 worker（約 5 GB / worker と書かれている）。
- 目安: rest の run 1 つ（約 300 frame）だけなら、1 被験者あたり約 8 分 / core。

## 5. corpus の作成日と、study を含める・外す規則

- 作成日: OpenNeuro の archive の一覧を **2026-07-16** に固定（`openneuro_rebuild_manifest.jsonl.gz` の `_meta.index_frozen`。BUILDING.md の「July 2026 listing」）。
- 規則（`src/readyneuro/openneuro.py`、`dataset_configs/openneuro.yaml`）:
  1. `s3://openneuro.org` の root にある `dsNNNNNN` の accession すべて。
  2. OpenNeuro の `metadata.species` がヒトでないと明記された accession を除く（未記載はヒトとみなす）。
  3. 各 accession の `sub-*` を並べた 37,128 の (accession, subject) を、seed 20260713 で 1 回 shuffle する。
  4. その順に、T1w があり（FOV 100 mm 以上）、50 frame 以上の BOLD が 1 つ以上ある被験者だけを残し、32,000 人（32 batch × 1,000）に達したところで止める。読み出しが拒否された被験者は飛ばす。
  5. study の単位で含める・外すという規則はありません。study は、その被験者が抽出に入ったかどうかで決まります。
- このため、corpus の作成時に存在した study が含まれなかった理由は、(a) ヒトでないと明記、(b) T1w と使える BOLD を持つ被験者がいない、(c) 読み出しの拒否、(d) 抽出が 32,000 人で止まり、その study の被験者に届かなかった、のどれかです。(c) と (d) は、公開されていない固定の一覧（`openneuro_index.json`）がないと確かめられません。

## 6. 同等性を確かめる方法の案（実行しない）

目的: 新しい study に使う build の環境が、公開の shard を作った環境と同じ出力になるかを、b31 の被験者 1 人で確かめる。

1. b31 の holdout の 105 人から 1 人を選ぶ。条件: その accession で、rebuild manifest の `sampled` と `uploaded` の間に新しい snapshot が作られていない（version を一意に決められる）。run の数が少なく（1〜2）、時間の短い被験者。
2. manifest の `t1` と `runs` の URI（正確な source の path）と、`sampled` の前の最新の snapshot を記録する。その snapshot の raw の file（T1w、BOLD、sidecar、participants.tsv）を取得し、file の sha256 を記録する（今の bucket の file が、その snapshot と同じかも確かめる）。
3. FreeSurfer、FSL、ANTs、python の package の version を記録した環境で、driver に `subjects=[<work key>]` を与えて 1 人だけ build する（書き出し先は自分の置き場）。
4. 作った shard と、公開の shard（すでに local にある `/data1/test/readyneuro/raw/b31_primary_v1/` の同じ被験者）を、tar の member ごとに比べる: `.json` の内容、各 `.npy` の shape、dtype、値（bit 単位）。
5. 判定: すべての member が bit 単位で一致 → 同じ環境とみなせる。一致しない場合は、どの member がどれだけ違うかを記録して止める（許容の基準は、この監査では決めない）。

予想される困難: tool の version が不明なので、bit 単位の一致は得られない可能性があります。SynthSeg と SynthMorph は neural network で、CPU、1 thread でも、version や数値 library の違いで結果が変わりえます。

## 7. 分からなかった点

- FreeSurfer、FSL、ANTs の正確な version（文書にも shard にもない）。
- 新しい study の shard を、公開の shard と bit 単位で一致する環境で作れるか（6 の確認が必要）。
- 書き出し先に local の path を使えるか（S3 互換の置き場が必要かもしれない）。
- 含まれなかった older の study の、多くの理由（5 の (c)、(d)。固定の一覧が公開されていない）。
- 1 被験者あたりの所要時間の、rest の run だけの場合の実測（文書の値からの推計だけ）。
