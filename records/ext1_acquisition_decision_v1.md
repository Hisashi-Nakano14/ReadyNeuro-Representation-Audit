# ext1：R3 の不合格と、すべての run を取得する判断の記録 v1

- 作成日: 2026-12-01
- **これは amendment ではありません。** 事前登録（`artifacts/ext1_prereg_plan_v1.md`、tag `ext1-prereg-freeze-v1`）の B は「取得する raw は、`rest_plain` の run と T1w だけとする。ただし R3 の確認が通った場合に限る」と定めています。R3 が通らなかったので、B の定めのとおり、取得を限定しません。本人の判断（2026-12-01）も、B に沿ったものです。

## 1. R3 の経緯（`artifacts/ext1_run_independence_check_v1.md`）

- pilot の被験者 ds000030 sub-11104 を、T1w と rest の run だけの入力で作り直し、すべての run で作ったもの（pilot）と比べました。
- 判定は `RUN INDEPENDENCE: FAIL`。T1 の値と mask、被験者の metadata、patch の数（794）と座標は bit 単位で一致しました。BOLD の in-brain の mask は、builder が被験者のすべての run から作るため、すべての run では 200,000 voxel、rest だけでは 199,958 voxel になりました（ほかの task の run の視野にだけ入る 42 voxel の差）。そのため、rest の run の配列の長さと量子化の `scale`（0.02688167 と 0.02688238）が変わり、int8 の値の約 0.08% が 1 だけ違いました。共通の voxel の上では、平均、SD、皮質の mask は同じでした。
- 指示書のとおり、ここで止まり、本人に判断を求めました。

## 2. 判断（本人、2026-12-01）

- **すべての run を取得する**（選択肢 1）。builder の規則のとおり、被験者ごとに最大 20 run と T1w。
- すでに起動した取得（v1：rest と T1w、3,517 file、233.3 GB）はそのまま進め、v2 の残りのファイルを追加で取得します。v1 の一覧は変更せずに残します。

## 3. 取得の一覧 v2（`artifacts/ext1_fetch_manifest_v2.csv`）

- 作り方（`scripts/ext1_acquisition_v1.py cohort-v2`）: 事前登録の対象の 681 人（v1 と同じ）について、bucket の file の一覧に builder 自身の規則を当てました。raw の BIDS の `*_bold.nii*` を名前で並べる → builder の関数 `bold_frames`（8 KB の ranged な header の読み出し。builder の抽出と同じ）で 50 frame 未満を除く → 最初の 20。T1w は builder の選ぶもの（`*_T1w.nii*` を並べた最初の 1 つ）。各 BOLD に BIDS の継承で適用されうる `*_bold.json`。dataset の metadata（participants.tsv、participants.json、dataset_description.json）。
- 結果: **9,415 file、614.6 GB**（v1 の 3,517 file を含む。v1 にない file は 5,898、381.2 GB）。選んだ BOLD は 4,351（1 人あたり平均 6.4）。50 frame 未満で除いた BOLD は 9。20 を超えて外れた BOLD は 0。`rest_plain` の run は、すべて選ばれました（選ばれた `rest_plain` のない被験者は 0）。ETag はすべて single-part（MD5）。
- run ごとの選択の記録: `artifacts/ext1_run_selection_v2.csv`（BOLD ごとの frame の数、使えるか、選ばれたか）。

## 4. 前処理の入力

- 前処理は、取得した local の file に builder 自身の関数を当てて work item を作り（`build_item`）、ReadyNeuro の driver を変えずに使います。v2 の file がそろった被験者の local の BOLD は、bucket での builder の選択と同じ 20 以内の run になります（v1 で取得した `rest_plain` の file は、すべて v2 の選択に含まれる）。
- 同時に動かす process は 10（本人の判断）。1 process 1 thread。

## 5. 追記（2026-12-01 15:57）

- 本人が、前処理の起動を **12 process**（`--max-procs=12`。1 process 1 thread）で起動し直しました。前処理の log の 15:57:10 の行に `processes 12 x 1 thread` と記録されています。その時点で動いている取得（v1）と前処理の起動の process は、それぞれ 1 つだけでした。4 の「同時に動かす process は 10」は、この起動では 12 です。memory の見積もりは 12 × 15–19 GB で、peak は約 180–230 GB（251 GB 中）です。
