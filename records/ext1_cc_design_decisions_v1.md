# ext1 CC の設計判断 v1

- 作成日: 2026-12-01（本人は不在。最小限の判断をして進めた点の記録）
- 指示書: `CC_instruction_ext1_timestamp_and_analysis_code_v1.md`

## A. 時刻の証明

1. RFC 3161 の時刻認証局を 2 つ（DigiCert、FreeTSA）使い、OpenTimestamps は使わなかった。理由: RFC 3161 はその場で検証が完了する。OpenTimestamps は bitcoin の承認まで数時間かかり、その場で検証できない。
2. 証明の対象の archive に、事前登録の md と yaml、指示書の写し、判断の記録（`ext1_acquisition_decision_v1.md`。凍結の後の記録だが、指示書の A の 1 に含めるよう書かれている）、tag の commit、tag の一覧を入れた。archive は、名前の順、mtime と owner を固定した tar にして、同じ中身から同じ hash が再現できるようにした。
3. DigiCert の検証のために、検証に使った system の CA の束を保存した（後で別の計算機で検証できるように）。

## B. 解析の code

1. **選択の run の一覧**: rebuild manifest に ext1 の被験者がないので、`qc_subject` に渡す run の一覧を、前処理の driver が残した work item（`build/work/<key>/results/subjects.json`）から作る。
2. **決定性の clip**: 凍結済みの `qa_clips` は b31 の study を名指しするので、「維持された study を accession の順に並べた最初の 3 つで、名前の順で最初の含めた被験者の K18 の clip_index 0」とした（Q5 の考え方に合わせた）。
3. **GPU**: 凍結済みの `gpu_info`（GPU 1 だけを許す）を、同じ記録の形の関数で置き換えた。`CUDA_VISIBLE_DEVICES` が 0 か 1 の 1 基、`CUDA_DEVICE_ORDER=PCI_BUS_ID` を必須にし、index、名前、UUID（`nvidia-smi` と torch）、PCI bus を記録し、UUID が食い違えば止める。b31 の記録の `physical_gpu_index: 1` は既定の順序のもとでの値で、bus の順序での確認はしていなかったため、ext1 では順序を固定した。
4. **2 基への割り当て**: 18 の model を、番号の偶数（part 0）と奇数（part 1）に分ける。それぞれの tmux で別の GPU を使う。完了した model は飛ばすので、片方の GPU だけで両方の part を順に回すこともできる。
5. **GPU の間の同等性の確認**: pilot の 5 人 × 2 checkpoint を GPU 0 で作り、pilot の結果（GPU 1）と、clip の npz の全配列を bit 単位で比べる。この確認の起動にも、抽出と同じ 3 つの guard を要求する。
6. **random-init**: 凍結済みの `run_random_init`（seed を固定した初期化、重みを読まない）を、出力の root と GPU の記録の関数だけを差し替えて呼ぶ。初期化の直後の state dict の hash が b31 の記録と同じかを、照合の項目にした。
7. **inner の fold**: 凍結済みの `nested_cv` は内部で `lib.inner_folds` を呼ぶので、ext1 の inner の規則の関数を、その呼び出しの間だけ差し替える（code を複製しないため）。b31 での確認では差し替えない。
8. **Q1 の範囲の外**: 凍結済みの `cells_absolute` は範囲の外で止まるので、座標を範囲の端の値に置き換えてから凍結済みの関数を呼ぶ wrapper を、特徴の計算の間だけ差し替える。範囲の外だった patch の数を記録する。
9. **probe の並列**: H1 の 21 の probe を 8 process（1 process 1 thread）で並列に回す。前処理が 12 core を使うため、8 を上限にした。
10. **report**: 照合と GPU の確認の report は、時刻つきの名前で保存し、最新の名前を `.latest` に書く（上書きしない）。後の段は `.latest` の report の `all_ok` を確かめてから進む。
11. **H3 の実行の条件**: 対象の study に Manufacturer のクラスが 2 つ以上ない場合は、H3 を行わず、空の結果を残す（事前登録の「同じ値の study が 2 つ以上あるクラスだけ」による）。
12. **features と analyze の前提**: 抽出の照合の report が `all_ok` でなければ、特徴と解析を拒否する。
13. **出力の場所**: 解析の結果は `artifacts/ext1_results/`、b31 での確認は `artifacts/ext1_code_validation/`、特徴は `/data1/test/readyneuro/baselines/ext1_v1/`、embedding は `/data1/test/readyneuro/embeddings/ext1_v1/` と `ext1_v1_random_init/`。凍結済みの tree と重なる出力先は拒否する。
14. **見積もり**: 抽出は Q5 の実測（1 人 4.8 秒 / checkpoint）、選択は Q5（96 人 310 秒）、特徴は b31 の Q1（105 人 305 秒）から。解析の対象は約 650 人と仮定した。
