# CC 追加指示 2：metadata の整理と文書化（addendum 2 v2）

- 作成日：2026-11-27
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 前提：`CC_instruction_b31_nextstage_addendum_v2.md` の作業を、X5 の報告まで終えてから着手する。実行中の作業を中断しない。
- `CC_instruction_b31_nextstage_causal_design_v2.md`（以下 v2）の禁止事項はすべてそのまま適用する。食い違う場合は v2 を優先する。
- この追加分の報告は、v2 と addendum v2 の報告とは別に出す。
- **この addendum 2 v2 は addendum 2 v1 を置き換える。** v1 をすでに受け取っている場合は、Z1-2 だけをこの v2 に従ってやり直す。ほかは v1 と同じ（zip の名前だけ変わる）。
- 【addendum 2 v2】と付いた箇所が、v1 からの変更・追加。

## 0. 位置づけ

本人の不在中に進められる、**metadata の整理と文書化だけ**を行う。

- model output、embedding、OOF 予測は使わない。新しい解析はしない。
- 設計、閾値、tier の規則は変更しない。
- 取得できない情報は「不明」と書き、推測しない。
- 判断が必要になったら最小限の判断をして進み、`artifacts/b31_cc_design_decisions_v1.md` に追記する。
- ネットワークからの取得は、metadata の小さいファイルに限る。合計 200 MB を超える取得が必要なら、実行せずに報告する。checkpoint の重みは download しない。

## 予想時間

| 作業 | 内容 | 予想時間 |
|---|---|---|
| Z1 | checkpoint の目録と、study ごとの exposure の表 | 20〜40分 |
| Z2 | scale・seed 拡張の計算量の見積もり | 15分 |
| Z3 | 方法の事実表 | 30〜45分 |
| Z4 | dataset の license と引用の表 | 20〜30分 |
| Z5 | commit、監査用 zip、報告 | 10分 |

- 合計：CC の作業として 1.5〜2.5 時間程度。計算はほぼない。
- 本人がターミナルから実行するもの：**なし**。

---

## Z1. checkpoint の目録と、study ごとの exposure の表

scale による比較では、「pretraining の量」と「pretraining に含まれる study の構成」が同時に変わる。これを切り分けるための材料を、metadata だけで作る。

### Z1-1. checkpoint の目録

公開されている ReadyNeuro の scaling 系列について、checkpoint の一覧を作る。

- scale（pretraining の時間数）、seed、公開場所、revision、file size、license
- pilot で使った2つ（readyneuro-747h/seed42、readyneuro-22373h/seed42）がどれに当たるか
- scale ごとに公開されている seed の数

出力：`artifacts/b31_checkpoint_inventory_v1.csv`

### Z1-2. study ごとの exposure

pretraining の split や manifest が取得できる checkpoint について、21 study のそれぞれを次のとおり表にする。pilot の2つを最優先とし、ほかの scale は取得できる範囲で加える。

- その study が pretraining に含まれているか
- 含まれる被験者数、recording 数、時間数（取得できる範囲で）
- pretraining corpus 全体に占める、その study の割合（被験者数と時間数）【addendum 2 v2】
- first-seen scale：その study が初めて pretraining に入る scale【addendum 2 v2】
- expected sampling exposure：学習中にその study の recording が提示された回数の期待値。学習の設定から計算できる場合だけ出し、計算できなければ「不明」とする【addendum 2 v2】
- その study の b31 holdout の被験者が、pretraining 側に入っていないこと（被験者 ID での照合）
- known-person の counterpart（v2 の C と C2 で `known` としたもの）が pretraining 側に入っているか【addendum 2 v2】

study ごとの exposure を調べた既存の audit がある場合は、作り直さず、それを根拠として使う。既存の数値と食い違いがあれば、修正せずに報告する。【addendum 2 v2】

あわせて次を確認する。

- scaling 系列が nested か（小さい scale の pretraining 集合が、大きい scale に含まれるか）。
- 被験者 ID の照合で不一致や疑わしい例があれば、判断せずに一覧にする。v2 の C2 と重なるものは、その旨を書く。

出力：`artifacts/b31_study_exposure_by_checkpoint_v1.csv` と `.md`

**exposure と decodability の結果との関連は計算しない。** 表を作るだけにする。

## Z2. scale・seed 拡張の計算量の見積もり

v2 の S で「pilot の後に別 freeze」とした、複数 scale・複数 seed への拡張について、計算量だけを見積もる。実行はしない。

- Z1-1 の目録にもとづく checkpoint の数（scale × seed）
- 1 checkpoint あたりの embedding 抽出時間と保存容量（pilot の実測 log を根拠にする）
  - b31 の pilot cohort（105人）の場合
  - v2 の F で採用された causal cohort の場合（NO-GO の場合は Tier A の最小構成で試算する）
- 全 checkpoint を合計した抽出時間（GPU 1基の場合と2基の場合）
- probe と causal-reliance の本番計算の時間（addendum v2 までに出した見積もりを流用する）
- 1時間を超える工程と、3時間を超える工程を明示する

出力：`artifacts/b31_scaling_extension_cost_estimate_v1.md`

## Z3. 方法の事実表

凍結済みの decodability pilot について、論文の Methods を書くための材料を、事実と根拠の対応表として作る。文章の原稿は書かない。

- 1行に1つの事実を書き、根拠となるファイルの path と、その中の位置（行、key など）を添える。
- 推測、解釈、評価は書かない。根拠が見つからない項目は「不明」と書く。

含める項目：

1. データの取得元と version
2. b31 cohort の選択規則（ranking の規則、適格・除外の条件、study ごとの人数）
3. 前処理（config の記載どおり）
4. clip の規則と K
5. representation の定義（mean1024、temporal4096、meansd2048、K16 と K18）
6. checkpoint（名前、seed、sha256）
7. probe（model、前処理、C grid、outer fold と inner fold の作り方）
8. 統計（bootstrap の単位・層別・回数・seed、permutation の方法・回数・seed）
9. software と version（addendum v2 の X2 を参照してよい）
10. 事前登録からの逸脱の有無
11. post hoc として追加した項目の一覧と、それぞれの位置づけ（A2 の追補、post-hoc baseline、known-person-disjoint sensitivity、target acceptance）

出力：`artifacts/b31_methods_fact_sheet_v1.md`

## Z4. dataset の license と引用の表

21 study と、使用した model について、公開と引用に必要な情報を表にする。取得元は dataset の metadata（dataset_description.json など）と、model の公開ページの記載。

study ごと：

- accession、dataset の名前、DOI、使用した version（snapshot）
- license
- 引用すべき論文、謝辞の指定（記載がある場合はその場所を示す）
- 全被験者数

model：

- weights の license、引用すべき論文、取得元と revision

出力：`artifacts/b31_dataset_license_citation_table_v1.csv` と `.md`

## Z5. commit、監査用 zip、報告

1. Z1〜Z4 の成果物を commit する。freeze を示す tag は打たない。
2. この追加指示の全文を、v2 の指示書と同じ置き場に保存し、commit に含める。
3. 監査用 zip を作る。
   - 名前：`b31_audit_nextstage_causal_design_v2_addendum2_v2_<実行日YYYYMMDD>.zip`
   - 中身：直前の zip の中身に、この追加指示と Z1〜Z4 の成果物を加えたもの
   - 保存先：直前の zip と同じ場所
   - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
   - 以前の zip は消さずに残す。
4. 報告（日本語、簡潔に）：
   - Z1：公開されている scale の数と、scale ごとの seed の数。21 study のうち、pilot の2つの checkpoint それぞれで pretraining に含まれていた study の数。study ごとの first-seen scale の分布。nested かどうか。holdout の照合で見つかった問題の有無。既存の audit との食い違いの有無
   - Z2：拡張の合計時間の見積もり（1時間超、3時間超の工程）
   - Z3：「不明」となった項目、事前登録からの逸脱の有無
   - Z4：license や引用の指定で注意が必要な study
   - 監査用 zip の2つの場所と sha256
   - 本番計算と raw の取得は一切開始していないこと
5. ここで止める。
