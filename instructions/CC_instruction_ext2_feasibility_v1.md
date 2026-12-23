# CC 指示書:EXT2 feasibility(読解と棚卸しのみ)v1

- 作成日:2026-12-08
- repo:`~/CortexMAE-ReadyNeuro`
- branch:`research/readyneuro-domain-audit`(**local のみ。push しない**)
- 前提:tag `ext1-results-v1`(commit 5db69df)、timestamp の記録 34d8896、tag `ext1-analysis-code-freeze-v4`
- 報告は日本語
- この指示書の範囲で、本人がターミナルから実行する計算はない

---

## 1. 位置づけ

b31 と ext1 の解析は閉じている。事後の追加解析はしない。

EXT2 は、別の事前登録研究として切る。問いは次の1つ。

> native 空間のモデルから読める性別の信号は、脳の大きさと形(入力の幾何)から来ているのか。

主設計の案は次のとおり。

- native 学習の checkpoint に、**位置合わせの種類だけを変えた入力**を与える。水準は、剛体(現行、6自由度)、affine(12自由度)、非線形。
- 同じ被験者で、「幾何の統計 → 性別」と「embedding → 性別」を水準ごとに比べる。
- 主 cohort は ext1 の 648 人。未使用の study は小さな再現として添える。
- `hcpya-native` と `hcpya-mni` の重みを使う比較は副次。

この指示書は feasibility だけを扱う。コードと metadata を読み、数え、見積もる。builder は変えず、動かさない。解析はしない。

結果の向きは前提にしない。幾何と embedding が並んで下がる場合も、embedding だけが残る場合も、どちらも結果として扱う。

---

## 2. 予想時間

| 作業 | 担当 | 予想時間 | 備考 |
|---|---|---|---|
| T0 状態確認 | CC | 5分 | |
| T1 判定基準の固定 | CC | 10分 | T2 以降より先に行う |
| T2 builder の読解 | CC | 40〜60分 | 読むだけ |
| T3 `hcpya` の重みの確認 | CC | 20〜30分 | 取得は合計 10 GB まで |
| T4 密な baseline の確認 | CC | 20〜30分 | 計時は3人まで、CPU 4 thread まで |
| T5 未使用 study の棚卸し | CC | 30〜40分 | metadata のみ |
| T6 費用の見積もり | CC | 20分 | |
| T7 pilot 計画の下書き | CC | 15分 | 実行しない |
| T8 ext1 の追記 | CC | 15分 | 別 commit |
| T9 報告・commit・zip | CC | 20分 | |
| **合計** | CC | **約3時間(2.5〜4時間)** | |

- 1時間を超える計算:なし
- 3時間を超える計算:なし
- 本人がターミナルから実行するもの:なし

この先の段階(pilot、前処理の作り直し、抽出)には、3時間を超える計算が入る見込み。T6 で見積もる。

---

## 3. 禁止

1. push。
2. 既存 tag の移動と削除。b31 と ext1 の artifacts、凍結コードの変更。
3. builder(ReadyNeuro の前処理)のコード変更と実行。`--help` と version の表示はよい。
4. GPU を使う処理。CPU を全開にする処理。1時間を超える処理。必要になったら止めて報告する。
5. `--i-am-the-user-starting-a-long-job` の使用。テストでも使わない。
6. 性別、年齢、Manufacturer などの label を、embedding、幾何の統計、密な特徴量と結合する処理。分類、相関、検定、図示のすべて。T5 で label の人数を数えるのはよい。
7. ext1 の 648 人について、新しい特徴量を全員分計算すること。計時は T4 の3人まで。
8. 画像データの新規ダウンロード。T5 で取得してよいのは metadata(`participants.tsv`、`dataset_description.json`、JSON sidecar)だけ。
9. raw、shards、ログの削除と移動。
10. pytest の全体実行。旧 b31 の guard test は実 artifacts を書き換えるので、実行しない。
11. FreeSurfer license の内容を、repo、zip、報告に入れること。
12. 付録 A の基準を、T1 の commit の後に変えること。変えたい点があれば、理由を報告に書くだけにする。

---

## 4. F の未確認の前提

以下は F(この指示書の作成者)の理解で、コードでは確かめていない。T2〜T5 の中で確認し、正誤を報告する。違っていた場合は、コードと記録の内容を優先する。

| 番号 | 前提 | 確認する作業 |
|---|---|---|
| P1 | builder の位置合わせは 6 自由度の剛体で、変換の種類を設定で切り替えられる可能性がある | T2 |
| P2 | 任意の生データを MNI に標準化する処理は、公開コードに含まれていない。原論文の MNI 条件は、各データセットが配布する前処理済みデータを読んでいる | T2 |
| P3 | `hcpya-native` と `hcpya-mni` の重みが公開されている。所在と revision は未確認 | T3 |
| P4 | 既存の shards から、被験者ごとの平均画像を再構成できる | T4 |
| P5 | 新しい study で Tier A を満たしたのは 11。10 を事前登録し、9 が残った。除外は ds008942(撮像範囲)と ds007544(ds008557 と同じ project) | T5 |
| P6 | 未使用で Tier A を満たす study は数個以下 | T5 |

---

## 5. 作業

### T0 状態確認(5分)

- `git status` が clean であること、branch、HEAD、前提 tag の存在。
- 動いている tmux session と長時間 job の有無。あっても止めない。報告だけする。
- `df -h /data1`。
- 作業用の directory として `/data1/test/readyneuro/ext2/` を作る(`hf_cache/`、`scratch/`、`logs/`)。

clean でなければ、ここで止めて報告する。

### T1 判定基準の固定(10分)

**T2 以降より先に行う。**

1. 付録 A の本文を、そのまま `artifacts/ext2_feasibility_criteria_v1.md` に書き写す。文言を変えない。
2. commit する。tag `ext2-feasibility-criteria-v1` を付ける。
3. ext1 と同じ手順で、この commit に RFC 3161 timestamp を付ける。DigiCert を使う。FreeTSA は使わない。失敗したら再試行は1回まで。それでも失敗したら作業を続け、報告に書く。

### T2 builder の読解(40〜60分)

読むだけ。コードを変えない。builder を動かさない。

**2-1 処理段の一覧**
raw の BIDS から shard までの各段を順に書く。段ごとに、道具と version、主な設定、入力と出力、中間生成物が残っているか(path と容量)。

**2-2 位置合わせ**
- 道具と、実際のコマンド行。
- 自由度。
- 動かす画像(平均 EPI か、T1w か)。
- 目標(template の名前、解像度、座標系)。
- 被験者ごとの変換が保存されているか。保存先。

**2-3 切り替え**
- affine(12自由度)にするとき変える箇所。file、関数、行、パラメータまで。
- 同じ道具で、7自由度(全体の拡縮だけ)、9自由度、非線形ができるか。`--help` で確認してよい。

**2-4 補間の回数**
元の voxel から入力までに、何回再補間しているか。動き補正と位置合わせの変換を合成して、1回で補間しているか。

**2-5 mask と patch**
- 脳 mask の作り方。被験者のデータから作るのか、template の固定 mask か。
- patch の選び方。patch 数が被験者で変わる理由。
- 座標の定義。D2 の座標の平均と SD、Q1 の固定範囲(x −77..67、y −115..77、z −49..71)が何を指すか。
- affine にしたとき、これらが被験者の間で定数になるか、変動が残るか。コードから言える範囲で書く。

**2-6 coverage の判定**
60% の基準が、affine でどう変わるか。

**2-7 3つの経路の比較**

| 経路 | 内容 |
|---|---|
| A | raw から作り直す。位置合わせの自由度だけを変える |
| B | 残っている中間生成物(動き補正の後など)から、位置合わせ以降だけをやり直す |
| C | 既存の入力(shards)に、後から変換をかける |

経路ごとに次を書く。
- 可否。
- 変えるコード。
- 補間の回数。
- 必要な元データと、それが残っているか。
- 対照が要るか。経路 C は補間が1回増えるので、「再補間だけ」の対照が要る。
- 危険。

経路は選ばない。比較だけを書く。

**2-8 初めて通る経路**
affine にしたとき、ext1 の本番で一度も実行されなかったコード経路の一覧。関数名と行。ext1 では、この種の経路で3回止まっている。

**2-9 P2 の確認**
- 公開コードに、任意の生データを MNI に標準化する処理があるか。
- 評価時に前処理を選ぶ plugin の実体。何を読み、何を切り替えているか。

### T3 `hcpya` の重みの確認(20〜30分)

**3-1 所在**
HF の repo 名、revision hash、file 名、容量。b31 と ext1 で固定した revision `42a31cfb…` に含まれるか。

**3-2 config の比較**
architecture、patch size、入力の形、正規化、座標の扱い。13 checkpoint との違い。

**3-3 `hcpya-mni` の学習入力**
座標系、voxel size、格子、mask、元データ(HCP の公式 MNI 前処理か、位置合わせは非線形か)。model card と config から書く。

**3-4 読み込みの確認**
- 2つの重みの合計が 10 GB 以下なら、`/data1/test/readyneuro/ext2/hf_cache/` に取得する。10 GB を超えるなら取得せず、容量を報告する。
- CPU で、現行の抽出コードの model class に strict で読み込めるかを見る。
- 合成入力1個の forward を CPU で行う。5分で終わらなければ中止して報告する。
- 実データは通さない。

**3-5 抽出の経路**
現行の抽出 script にこの重みを渡すとき、変える箇所。

### T4 密な baseline の確認(20〜30分)

密な baseline とは、被験者ごとの平均画像と、時間方向の SD の画像を、粗い格子に置いたもの。格子の候補は 6³、12³、24³。格子と特徴量の定義は事前登録で決める。ここでは決めない。

**4-1 shard の中身**
voxel の値、patch の座標、時間方向の情報。平均画像と SD の画像を、モデルの入力の格子の上に再構成できるか。

**4-2 Q1 との違い**
Q1(648 特徴)の定義を、凍結コードから引用する。密な baseline と何が違うかを書く。

**4-3 計時**
- 対象は3人。ext1 の 9 study を study ID 順に並べ、最初、中央、最後の study から、被験者 ID 順の先頭を1人ずつ取る。
- 再構成と、3つの格子への縮小について、時間と memory を測る。
- CPU は 4 thread まで。label は読まない。
- 出力は `/data1/test/readyneuro/ext2/scratch/` に置く。repo に入れない。計時が済んだら消す。

**4-4 affine の後**
affine の入力でも、同じコードで作れるか。コードから言える範囲で書く。

**4-5 見積もり**
648 人分の時間と容量。

### T5 未使用 study の棚卸し(30〜40分)

metadata だけを使う。画像は取得しない。取得の方法は ext1 feasibility と同じにする。

**5-1 定義の引用**
tag `ext1-unseen-feasibility-v1` の Tier A の定義と、pretraining に使われた study の一覧の出所を引用する。定義は変えない。

**5-2 既知の候補**
ext1 feasibility で Tier A を満たした study の一覧と、その後の扱い。事前登録に入れたか、入れなかった理由は何か。P5 の正誤をここで確認する。

**5-3 今日の時点の再抽出**
ext1 feasibility の候補抽出を、同じ条件で、今日の日付で行う。同じコードがあればそれを使う。新しく現れた study を報告する。

**5-4 除外**
- b31 の 21 study。
- ext1 で事前登録した study(ds008942 を含む)。
- ds007544。
- pretraining に使われた study。
- 既使用の study と、同じ project、同じ研究室、被験者の重複が疑われるもの。これは理由を付けて別枠に書き、数に入れない。

**5-5 候補の表**
`artifacts/ext2_unused_study_inventory_v1.tsv` に、1 study を1行で書く。

列:study ID、公開日、被験者数、性別 label のある人数、女性の数、男性の数、年齢の範囲、Manufacturer、磁場強度、TR、task か rest か、撮像範囲の危険(7T の slab など)、bold の容量、license、区分(候補 / 別枠 / 除外)、理由。

**5-6 区分**
付録 A の R-A、R-B、R-C のどれに当たるか。

### T6 費用の見積もり(20分)

**6-1 実測**
ext1 の `CHAIN_STATUS.json`、`CHAIN_COMPLETE.json`、ログから、段ごとの wall-clock を拾う。前処理(build)、select、extract、verify、features、analyze。被験者あたり、checkpoint あたりに直す。

**6-2 容量**
`/data1` の空き、raw の容量、shards の容量。記録があれば記録を使う。`du` は directory ごとに1回まで。

**6-3 見積もりの表**

| 構成 | 内容 |
|---|---|
| S1 | affine、648 人、13 checkpoint と random-init 5 seed |
| S2 | affine と非線形、ほかは S1 と同じ |
| S3 | affine、648 人、checkpoint を減らした場合。1 checkpoint あたりの時間を示す |

構成ごと、可能な経路ごとに、追加の容量、前処理の時間、抽出の時間(GPU 2 基)、特徴量と解析の時間を書く。3時間を超える段に印を付ける。

**6-4 memory**
2026-12-04 の停止(page cache と memory pressure)の対策が、そのまま使えるか。memory を制限した scope と、fadvise。

### T7 pilot 計画の下書き(15分)

`artifacts/ext2_pilot_plan_draft_v1.md` に書く。**実行しない。** F が次の指示書で確定する。

- 対象:6 人以下、3 study 以上。ext1 の pipeline pilot の被験者を第一候補にする。選び方は、label を見ない規則として書く。
- 水準:剛体と affine。剛体は、変更後のコードで作り直し、既存の入力と一致するかを見る(回帰の確認)。
- 確認項目の案:
  1. 剛体の再現。bitwise か、数値の許容差か。
  2. affine の入力が抽出を通る。
  3. shard の schema が同じ。
  4. 被験者ごとの変換が保存される。
  5. D2 と Q1 の特徴量が計算できる。
  6. T2 の 2-8 の経路をすべて通す。
  7. label と結合しない。
- 予想時間と、誰が起動するか。GPU、CPU 全開、1時間超のどれかに当たれば本人。
- 合否の基準の案。

### T8 ext1 の追記(15分、別 commit)

判定は変えない。記録だけを足す。同じ内容の記録がすでにあれば、作らずに path を報告する。

**8-1 `artifacts/ext1_postresult_notes_v1.md` を作る。**

- **H1 の基準 (a) の閾値の由来**
  閾値 0.095238(= 10/105)は、b31 の値を F の提案でそのまま持ち込んだ。ext1 では random-init の平均が 0.9094 で、BA の上限は 1 なので、差の上限は 0.0906 になる。閾値に届く余地がなかった。F の設計の誤り。判定(H1 NOT CONFIRMED)は変えない。数値は `ext1_results_v1.json` と照合し、該当箇所を引用する。
- **H3 の検出力**
  Siemens 6 study、Philips 2 study では、label の並べ方は 28 通り。凍結コードの検定の定義(片側か両側か、p の数え方)から、到達できる最小の p を計算して書く。H3 は「情報なし」と読む。判定は変えない。
- **FreeTSA**
  再試行はしない。DigiCert の timestamp で足りる。

**8-2 旧 b31 の guard test に注意書きを足す。**
旧 test は変更しない。test の directory に `README_do_not_run_b31_guard_tests_v1.md` を置き、実行すると実 artifacts を書き換えること、実行しないことを書く。

**8-3** commit する。tag `ext1-postresult-notes-v1` を付ける。

### T9 報告・commit・zip(20分)

1. `artifacts/ext2_feasibility_report_v1.md` と `artifacts/ext2_feasibility_report_v1.json` を作る。内容は 6 章の項目。
2. T2〜T7 の成果物を commit する。tag `ext2-feasibility-v1` を付ける。
3. 監査用の zip を作る。
   - 名前:`artifacts/audit/ext2_audit_feasibility_v1_YYYYMMDD.zip`(作成日)
   - 中身:基準、報告(md と json)、study の表、pilot 計画の下書き、ext1 の追記、作った script、`git log` と tag の一覧、各 file の sha256。
   - 入れないもの:FreeSurfer license、raw、shards、重み。
4. 同じ zip を `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に写す。2 か所の sha256 が一致することを確認する。
5. 同じ folder の索引 file に、1行を足す(前回は 22 行目)。

---

## 6. 最終報告の項目

1. 判定の label(付録 A)と、C1〜C4 の表。条件ごとに、成立 / 不成立 / 読解だけでは判断できない、と根拠(file と行)。
2. 経路 A、B、C の比較表。
3. P1〜P6 の正誤。
4. mask と patch の決まり方。affine で幾何の統計が定数になるかどうか。
5. `hcpya` の重み:所在、revision、読み込みの可否、`hcpya-mni` の学習入力。
6. 密な baseline:作れるか、計時の結果、648 人分の見積もり。
7. 未使用 study:区分(R-A / R-B / R-C)、候補の数、人数、男女の数。別枠と除外の理由。
8. 費用の表。3時間を超える段の一覧。
9. 初めて通る経路の一覧。
10. 本人に判断を求める点。
11. commit の hash、tag、zip の sha256、timestamp の成否。
12. 指示からの逸脱。なければ「なし」。

---

## 7. ここで止まる

報告を出したら止まる。pilot を始めない。builder を変えない。事前登録の文書を書き始めない。

---

## 付録 A:`artifacts/ext2_feasibility_criteria_v1.md` の本文

以下を、文言を変えずに書き写す。

```markdown
# EXT2 feasibility 判定基準 v1

- 固定日:2026-12-08
- この基準は、builder の読解、study の集計、費用の見積もりより前に固定した。

## 判定の対象

EXT2 の主設計の案。native 学習の checkpoint に、位置合わせの種類だけを変えた入力
(剛体=現行、affine、非線形)を与え、同じ被験者で「幾何の統計 → 性別」と
「embedding → 性別」を比べる。主 cohort は ext1 の 648 人。

経路は3つを考える。
- A:raw から作り直す。位置合わせの自由度だけを変える。
- B:残っている中間生成物から、位置合わせ以降だけをやり直す。
- C:既存の入力に、後から変換をかける。

## 必須条件

C1(切り替え)
経路 A、B、C の少なくとも1つで、affine(12自由度)の入力を作る手順を、
変える file、関数、行、パラメータまで特定できる。位置合わせ以外の段は、
現行と同じコード、同じ設定で動く。

C2(互換)
その経路で作った入力を、現行の抽出コードが読める。変更が要るとしても、
入力の場所の指定に限られる。

C3(元データ)
その経路に必要な、ext1 の 648 人分の元データが、欠けなく残っている。
件数と容量を記録と照合する。hash の全件再計算はしない。

C4(容量)
affine 1 水準分の追加の容量が、/data1 の空きの 80% 以下。

各条件は、「成立」「不成立」「読解だけでは判断できない」のどれかで答える。
C1〜C3 は同じ1つの経路について成立していなければならない。

## 判定の label

- GO_TO_PILOT:同じ経路について、C1〜C4 がすべて「成立」。
- UNDETERMINED_NEEDS_PILOT:「不成立」がなく、C1 か C2 に
  「読解だけでは判断できない」がある。
- NO-GO_GRADED_REGISTRATION:どの経路でも、C1〜C4 のどれかが「不成立」。

label は CC が付ける。先へ進むかどうかは本人が決める。

## 判定に使わない項目(報告のみ)

- 非線形の位置合わせの可否。
- 7 自由度、9 自由度の可否。
- hcpya-native と hcpya-mni の重みの可否。
- 密な baseline の可否。
- 未使用 study の数。
- 計算時間。

## 未使用 study の区分(報告用)

数えるのは、ext1 feasibility(tag ext1-unseen-feasibility-v1)の Tier A を満たし、
b31、ext1、pretraining のどれにも使われておらず、既使用の study と同じ project
ではない study。人数は、性別 label のある被験者だけを数える。

- R-A:4 study 以上、かつ合計 150 人以上。
- R-B:R-A に届かず、2 study 以上、かつ合計 60 人以上。
- R-C:それ未満。

R-A なら独立の確認 cohort を検討できる。R-B なら小さな再現にとどめる。
R-C なら再現 cohort は置かない。どの場合も、主 cohort は ext1 の 648 人。

## この段階で行わないこと

- builder の変更と実行。
- label と、embedding、幾何の統計、密な特徴量との結合。
- ext1 の 648 人についての、新しい特徴量の全員分の計算。
- 画像データの新規取得。
```
