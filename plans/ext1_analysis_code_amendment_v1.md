# ext1 解析の code の amendment v1：GPU 0 で抽出が動かなかった不具合の修正

- 作成日: 2026-12-02
- 対象: `scripts/ext1_analysis_v1.py`（tag `ext1-analysis-code-freeze-v1`。**変更していない**）
- 修正版: `scripts/ext1_analysis_v2.py`、test `research_tests/test_ext1_analysis_v2.py`、run plan `artifacts/ext1_run_plan_v2.md`。新しい tag `ext1-analysis-code-freeze-v2`。既存の tag は動かしていない。
- **ext1 の embedding を作る前の修正です。** ext1 の新しい被験者の選択、抽出、特徴、解析は、まだ何も行っていません。失敗したのは、pilot の 5 人を使う GPU の確認だけです。
- 修正は抽出の GPU の扱いだけで、解析の内容（選択、特徴、probe、判定）は変えていません（b31 での再現の確認をやり直し、すべて一致。5 を参照）。

## 1. 不具合の内容

- 2026-12-02、本人が run plan の note（`artifacts/ext1_run_plan_note_gpu_check_v1.md`）の手順 1 として、`CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=0` で `gpu-check` を起動したところ、2 つの checkpoint とも、重みの照合の後に `run with CUDA_VISIBLE_DEVICES=1` と出て `rc=1` で終わりました（log: `/data1/test/readyneuro/ext1/logs/ext1_gpu_check_gpu0_v1.log`）。出力の folder は作られていません（凍結済みの main は、出力の folder を作る前に止まる）。

## 2. 原因

- 凍結済みの pilot の抽出の `main()`（`scripts/b31_extract_embeddings.py` の 140–141 行）が、それ自身で `if os.environ.get("CUDA_VISIBLE_DEVICES") != "1": sys.exit("run with CUDA_VISIBLE_DEVICES=1")` を確かめています。
- v1 は、wrapper（`b31_extract_13ckpt_v2.py`）の `gpu_info`（GPU 1 だけを許す）を置き換えただけで、`main()` の中のこの確認を見落としていました。そのため、GPU 0 では `main()` が必ず止まります。GPU 1 では、この確認は通ります。
- 設計判断 B3（`artifacts/ext1_cc_design_decisions_v1.md`）の「GPU を 2 基とも使える形にする」は、v1 では実現していませんでした。

## 3. test が見落とした理由

- v1 の test は、GPU を使わずに済む範囲（guard の条件、判定の規則、fold、漏れ）だけを確かめ、抽出の経路は GPU が必要なので test していませんでした。
- `gpu_info` の置き換えが、凍結済みの `main()` に届く環境変数にどう影響するかを確かめる test がありませんでした。凍結済みの `main()` の中に別の GPU の確認があることを、code を読んだときに見落としていました。

## 4. 修正（`scripts/ext1_analysis_v2.py`）

- 起動の時の `CUDA_VISIBLE_DEVICES`（0 または 1、`CUDA_DEVICE_ORDER=PCI_BUS_ID`）で、**先に CUDA を初期化して物理的な GPU を確定**し（`torch.cuda.init()` と、torch と `nvidia-smi` の UUID の一致の確認）、その後で、凍結済みの `main()` の確認のためだけに `CUDA_VISIBLE_DEVICES` を `"1"` にします。CUDA は初期化の後にこの変数を読み直さないので、使う GPU は変わりません。これは、以前の `b31_extract_13ckpt.py` の `bind_gpu` と同じ方法です（13 checkpoint の v2 では、2 基を使わないと決めたので、その選択肢を削除していた）。
- 記録: 各出力の `ext1_run.json` と、凍結済みの wrapper が書く `wrapper_run.json`（random-init では `random_init.json`）に、`physical_gpu_index`、`nvidia_smi_uuid`、`torch_uuid`、`pci_bus_id`、`cuda_visible_devices_at_launch`（起動の時の値）、`cuda_visible_devices_presented_to_frozen_guard`（`"1"`）、抽出の後の `post_run_torch_uuid` と `same_gpu_after_run` を書きます。凍結済みの `extraction_run.json` の `environment.CUDA_VISIBLE_DEVICES` は、確認に見せた値（`"1"`）になるので、その旨を `note` に書きます。抽出の前と後で UUID が違えば止めます。照合（`verify`）は、`same_gpu_after_run` が真であることも確かめます。
- GPU の確認: 出力を物理的な GPU ごとの folder（`/data1/test/readyneuro/embeddings/ext1_gpu_check_v2/gpu0/`、`.../gpu1/`）に分け、`gpu-check-compare --gpu=N` で、それぞれを pilot と比べます。report の GPU の記録が folder の GPU と一致することも確かめます。`gpu-check-decide` が、2 つの report に run plan v2 の規則を当てます（両方が一致 → 2 基、片方だけ → その GPU だけ、どちらも不一致 → 抽出に進まない、片方の report がない → 判定しない）。これで、note v1 の「folder の名前を変える」手順は要らなくなります。
- そのほか: 抽出の guard が要求する code の tag を `ext1-analysis-code-freeze-v2` に変えました（v1 の tag だけでは起動しない）。b31 での確認の出力先を `artifacts/ext1_code_validation_v2/` にしました。選択、特徴、probe、H1〜H3、記述、判定の code は v1 と同じです。

## 5. test と b31 での再現の確認（やり直し）

- test: `research_tests/test_ext1_analysis_v2.py` 18 件 pass（v1 の 12 件と同じ内容 + 新しい 6 件: 凍結済みの main の中の GPU の確認があることの記録、GPU 0 で起動したときに凍結済みの main に `"1"` が見え、物理的な GPU 0 と起動の時の値と見せた値が記録されること、GPU 1 で変わらないこと、GPU ごとの確認の folder、抽出の途中で GPU が変わったら止まること、判定の規則の 4 つの分岐と欠けた場合、v2 の tag の要求）。GPU と torch は使わず、凍結済みの抽出を記録だけの関数に置き換えて確かめます。
- b31 での再現（`artifacts/ext1_code_validation_v2/`）: D2、Q1 の 2 つ（bit 単位）、sex の識別（21 の特徴の組）、study の probe（2 checkpoint の balanced accuracy と正解数）。結果は `validation_summary_v2.json`。

## 6. 注意

- 本人は 2026-12-02、v1 の code のまま GPU 1 での確認を実行しています（出力は v1 の `/data1/test/readyneuro/embeddings/ext1_gpu0_check_v1/`）。GPU 1 の経路は v1 と v2 で同じですが、run plan v2 では、2 基とも v2 で確認をやり直し、v2 の report で判定します（v1 の GPU 1 の結果は、参考の記録として残す）。
- その確認の結果（v1 の `gpu-check-compare` の report `artifacts/ext1_results/gpu_equivalence.20261202T081840.json`。本人の実行による）: GPU の記録は physical index 1、UUID `GPU-5c3b6eec-f879-df99-1d13-3ef96b79d58b`、PCI bus `00000000:70:00.0`（bus の順序で 1 番目の GPU）。pilot と **10 / 10 file が bit 単位で一致**しました。この report の `decision`（「use both GPUs」）は、v1 の code が 1 基の確認だけから書く行で、note v1 と run plan v2 のとおり判定には使いません。判定は、v2 での 2 基の確認と `gpu-check-decide` で行います。
- v2 の確認の結果（`gpu_equivalence_gpu0`、`gpu_equivalence_gpu1`、`gpu_decision`）は同じ `artifacts/ext1_results/` に、別の名前で保存されます。v1 の report は上書きされません。
