# CC 指示書:EXT2 pilot(affine の技術確認、label を使わない)v1

- 作成日:2026-12-08
- repo:`~/CortexMAE-ReadyNeuro`
- branch:`research/readyneuro-domain-audit`(**local のみ。push しない**)
- 前提 tag:`ext2-feasibility-v1`(4f7875f)、`ext2-feasibility-criteria-v1`(2bfc041)、`ext1-results-v1`
- 報告は日本語
- 構成:**第1部**(CC の準備)→ **本人が起動** → **第2部**(CC の検証)

---

## 1. 位置づけ

feasibility の判定は GO_TO_PILOT(経路 A)。本人が pilot に進むと決めた。

pilot の目的は、技術の確認だけ。

1. builder の変更が、剛体では既存の入力を再現する。
2. affine の入力が、幾何として正しい。
3. affine の入力が、select、抽出、特徴量の計算を通る。
4. 本番(648 人、前処理 約 50 時間)の memory、時間、容量を見積もる。

label は一切使わない。性別、年齢、Manufacturer を読まない。

事前登録は、pilot の結果を見てから F が書く。この指示書では、事前登録の文書を書かない。

---

## 2. 決定事項

本人がこの指示書を渡した時点で、承認済みとして扱う。A2 で記録する。

| 項目 | 決定 |
|---|---|
| pilot | 進む |
| 経路 | A(raw から作り直す) |
| 水準 | 剛体(既存)と affine。非線形、7 自由度、9 自由度は入れない |
| affine の space 名 | `MNI152NLin2009cAsym_affine`。`MNI` 単独の名前を使わない |
| pilot の対象 | ext1 の 9 study から 1 人ずつ、計 9 人 |
| 並列数 | pilot は 8 並列。本番の値は、pilot の実測を見て決める |
| hcpya の重み | seed43 と seed44 も取得し、sha256 を固定する。解析に入れるかは事前登録で決める |
| 解析 cohort、ds007857、密な baseline の定義 | 事前登録で決める。この指示書では決めない |

---

## 3. 予想時間

| 段階 | 担当 | 予想時間 | 備考 |
|---|---|---|---|
| 第1部 準備(A1〜A10) | CC | 3〜4時間 | 実データで builder を動かさない |
| pilot の実行 | **本人** | **1.5〜2.5時間** | 1時間超。build 18 回(8 並列)と、抽出など。CC が run plan で見積もり直す |
| 第2部 検証(B1〜B5) | CC | 45〜60分 | 計算のやり直しをしない |

- 3時間を超える計算:この指示書の範囲にはない。
- この先の本番には、前処理 約 50 時間、抽出 約 16 時間がある。どちらも本人の起動。

---

## 4. 禁止

1. push。
2. 既存 tag の移動と削除。b31 と ext1 の artifacts、凍結コード、raw、shards、log の変更、削除、移動。
3. 実データに対する builder の実行。GPU を使う処理。CPU を全開にする処理。1時間を超える処理。これらは本人が起動する。
4. `--i-am-the-user-starting-a-long-job` の使用。テストでも使わない。
5. **ext1 と b31 の script を、CLI として実行すること。`--help` も不可。** 読むこと、関数を import して使うことはよい。
6. `participants.tsv` など、label を含む file を開くこと。label を端末に表示すること。
7. 事前登録の文書を書くこと。
8. pytest の全体実行。旧 b31 の guard test を実行しない。
9. FreeSurfer license の内容を、repo、zip、報告に入れること。
10. 付録 A の基準と、A2 で commit する定義を、起動の後に変えること。
11. pilot が止まったとき、CC が再起動すること。止まった段と理由を報告して止まる。

---

## 5. 第1部:準備(CC、3〜4時間)

### A1 状態確認(5分)

`git status` が clean、branch、HEAD、前提 tag。動いている tmux session と長時間 job(あっても止めない)。`df -h /data1`。

### A2 決定と判定基準の固定(15分)

**A4 以降より先に行う。**

1. 2 章の表を `artifacts/ext2_user_decisions_20261208_v1.md` に書く。
2. 付録 A の本文を、文言を変えずに `artifacts/ext2_pilot_criteria_v1.md` に書く。
3. 付録 A の量の計算の定義を `artifacts/ext2_pilot_metric_definitions_v1.md` に書く。mask の作り方、閾値、体積の数え方、比べる配列、許容差。付録 A の閾値は変えない。定義だけを具体化する。
4. commit する。tag `ext2-pilot-criteria-v1`。
5. DigiCert で RFC 3161 timestamp を付ける。再試行は 1 回まで。FreeTSA は使わない。

### A3 対象の選定(10分)

- ext1 の最終 cohort(648 人)の ID の一覧だけを使う。label を読まない。
- study ごとに、被験者 ID を昇順に並べ、0 始まりで `floor(n/2)` 番目の 1 人を取る。
- それが `ds004665__003` なら、次の 1 人にする(feasibility で label が表示されたため)。
- 9 人の ID を `artifacts/ext2_pilot_subjects_v1.txt` に書く。

### A4 builder の変更(40〜60分)

**変更の範囲**
- `preprocess/openneuro.py` 133 行の `-m rigid` を引数にする。
- 251 行(T1→MNI)の呼び出しにだけ、`affine` を渡せるようにする。
- 315 行(EPI→T1)は剛体のまま。
- 既定値は `rigid`。引数を渡さないときの動作は、変更前と同じにする。

**affine のとき**
- 出力の space 名を `MNI152NLin2009cAsym_affine` にする。
- 既存の剛体の shard と同じ directory に書かない。
- 被験者ごとに、T1→MNI の変換を保存する。SynthMorph の出力(LTA)、FSL 形式に直した行列、合成に使った行列。本番でも保存する。

**拡縮を含む行列の扱い**
- LTA→FSL の変換、行列の合成、逆行列、BOLD の再標本化を、1 か所ずつ読む。
- 剛体を仮定した処理がないかを確かめる。例:転置で逆行列を作る、回転と並進だけを取り出す、voxel の大きさを片方だけで扱う。
- 見つけた場合:剛体のときの出力が bitwise で変わらない直し方ができるなら、直して diff に記録する。できないなら、直さずに止めて報告する。

**単体 test(合成データ、CPU、数秒)**
- 拡縮とせん断を含む行列で、「LTA→FSL→適用」の結果が、LTA を直接適用した結果と合う。
- 向きと voxel の大きさが違う、合成の画像の組でも合う。
- 剛体の行列で、変更前のコードと同じ出力になる。

**記録**
- diff を `artifacts/ext2_builder_patch_v1.diff` に保存する。
- 変更前後の file の sha256 を記録する。
- commit する。tag `ext2-builder-patch-v1`。

### A5 pilot script(60〜80分)

`scripts/ext2_pilot_v1.py` を作る。6 章のコマンドで、そのまま動くようにする。

**起動の規則**
- guard flag がなければ、計画を標準出力に出して終了する。**file にも log にも、何も書かない。**

**段**

| 段 | 内容 |
|---|---|
| `build_rigid_regress` | 9 人。変更後のコードで、`rigid` を指定して作る |
| `build_affine` | 9 人。`affine` で作る |
| `noise_floor` | K1 で bitwise に合わなかった被験者だけ。変更前のコードで作り直す。最大 3 人 |
| `select_affine` | affine の shard で select をやり直す |
| `extract` | GPU。下の表 |
| `features` | D2、Q1、密な baseline の候補。affine の 9 人と、既存の剛体の 9 人 |
| `verify` | 付録 A の量を計算し、`pilot_metrics.json` に書く。重ね合わせ画像を作る |

**extract の対象**

| 入力 | モデル |
|---|---|
| affine の 9 人 | 22373h の seed 42、random-init の seed 101、`hcpya-native` の seed 42、`hcpya-mni` の seed 42 |
| rigid_regress の 9 人 | 22373h の seed 42(ext1 の既存の embedding と比べる) |

**密な baseline の候補**
平均画像と、時間方向の SD の画像を、6³、12³、24³ の格子に置いたもの。ここでは計算できることだけを確かめる。定義は事前登録で決める。

**実行の条件**
- build は 8 並列。
- build は、memory を制限した scope の中で動かす。chain v2 と同じ方法(`MemoryMax`、`MemorySwapMax=0`)。値は A8 の実測から決め、run plan に書く。
- pilot では、被験者ごとの中間生成物(scratch)を消さずに残す。K2 の計算に使う。
- 段ごとに `PILOT_STATUS.json` を更新する。全部終われば `PILOT_COMPLETE.json` を書く。
- 失敗したら、その段で止まり、理由を書く。再起動したときは、済んだ段を飛ばす。
- 出力先は `/data1/test/readyneuro/ext2/pilot_v1/`。ext1 の directory には書かない。既存の ext1 の shard と embedding は読むだけ。
- `participants.tsv` を開かない。

**測るもの**
- build の process ごとの peak RSS。scope 全体の memory の最大。
- 段ごとの wall-clock。build 1 回あたりの時間。
- 被験者あたりの出力の容量(shard、変換、scratch)。
- OOM と oomd の記録の有無。

**重ね合わせ画像**
9 人について、剛体と affine を並べた PNG を作る。直交 3 断面。BOLD の平均画像に、T1 由来の脳 mask の輪郭と、選ばれた patch の範囲を重ねる。判定には使わない。本人が目で確かめる。

### A6 rehearsal(30〜40分)

- build 以外の段(`select_affine` から `verify` まで)を、合成の shard で端から端まで通す。import を含め、本番で初めて通る行を残さない。
- extract の rehearsal は CPU で、合成入力を使う。
- build の段は、実データなしでは通せない。引数の組み立てと、コマンド行の生成までを dry-run で確かめ、生成されるコマンド行を run plan に載せる。
- rehearsal の出力は `/data1/test/readyneuro/ext2/scratch/` に置き、終わったら消す。

### A7 hcpya の重みと model card(15〜20分)

- `hcpya-native` と `hcpya-mni` の seed43、seed44 を、固定した revision から取得する。sha256 を記録する。
- 6 個の重みすべてで、CPU での strict load を確かめる。
- 固定した revision の model card から、次を引用して記録する。
  - 2 つのモデルの学習データ(被験者数、時間数、seed の数)。対になっているか。
  - `hcpya-mni` の学習入力の前処理。
  - 論文と違う前処理の入力についての記述があれば、その文。
- 記録先は `artifacts/ext2_hcpya_weights_record_v1.md`。

### A8 見積もり(20分)

**ext1 の前処理の実績**(log から)
- 並列数。
- process ごとの peak RSS(記録があれば)。
- 全体の wall-clock と、被験者あたりの時間。

**本番の見積もり**
- 8 並列のときと、ext1 と同じ並列数のときの、affine 648 人の前処理の時間。

**ds007857 の容量**(数字だけ。取得しない)
- raw の容量(feasibility の表から)。
- 剛体と affine の 2 水準分の shard の容量。
- affine 648 人分と合わせた合計と、`/data1` の空きの 80% との比較。

### A9 run plan(15分)

`artifacts/ext2_pilot_run_plan_v1.md` に書く。

- 起動コマンド(6 章のものと同じであること)。
- 段ごとの予想時間と、合計。
- memory の上限の値と、その根拠。
- 進み具合の見方。終わったときの見え方。
- 止まったときに本人が見る file。

### A10 commit・tag・zip・報告(20分)

1. commit する。tag `ext2-pilot-prep-v1`。
2. 監査用の zip を作る。
   - `artifacts/audit/ext2_audit_pilot_prep_v1_YYYYMMDD.zip`
   - 中身:決定の記録、基準、定義、対象の一覧、diff、script、test、rehearsal の記録、hcpya の記録、見積もり、run plan、`git log` と tag の一覧、sha256。
   - 入れないもの:FreeSurfer license、raw、shards、重み。
3. `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に写す。sha256 の一致を確かめる。索引に 1 行を足す。
4. 準備の報告を出す。
   - READY か、そうでないか。
   - 起動コマンドと、予想時間。
   - A4 で見つけた、剛体を仮定した処理の有無と対応。
   - A7 の model card の引用。
   - A8 の見積もり。
   - 指示からの逸脱。

**ここで止まる。起動は本人が行う。**

---

## 6. 本人の起動(1.5〜2.5時間)

CC が READY と報告した後に、本人がターミナルから実行する。

```sh
tmux new-session -d -s ext2_pilot_v1 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_pilot_v1.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_pilot_v1_console.log"
```

進み具合の確認:

```sh
cat /data1/test/readyneuro/ext2/pilot_v1/PILOT_STATUS.json
```

終わると、`/data1/test/readyneuro/ext2/pilot_v1/PILOT_COMPLETE.json` ができる。

---

## 7. 第2部:検証(CC、45〜60分)

本人が「pilot が終わった」と伝えた後に始める。

### B1 完了の確認

`PILOT_COMPLETE.json` を確かめる。なければ、`PILOT_STATUS.json` と log から、止まった段と理由を報告して止まる。再起動しない。

### B2 判定

`pilot_metrics.json` を読み、付録 A の K1〜K6 を判定する。計算をやり直さない。定義を変えない。

### B3 報告のみの量

- patch 数(剛体と affine、9 人)。変動係数。
- 座標の平均と SD の特徴量(剛体と affine)。
- select の時間方向の選択が、剛体と同じか。違うなら、どこが違うか。
- coverage(剛体と affine)。
- 行列式の一覧。
- 時間、memory、容量の実測。648 人への外挿(8 並列と、ext1 と同じ並列数)。
- feasibility の「初めて通る経路」12 か所のうち、通ったものと、通らなかったもの。
- 重ね合わせ画像の path の一覧。

### B4 報告

`artifacts/ext2_pilot_report_v1.md` と `.json` を作る。内容は 8 章の項目。

### B5 commit・tag・zip

1. commit する。tag `ext2-pilot-v1`。
2. `artifacts/audit/ext2_audit_pilot_results_v1_YYYYMMDD.zip` を作る。報告、`pilot_metrics.json`、`PILOT_STATUS.json`、`PILOT_COMPLETE.json`、console log、重ね合わせ画像、sha256。shards、embedding、重み、license は入れない。
3. Desktop の folder に写す。sha256 の一致を確かめる。索引に 1 行を足す。

**ここで止まる。本番の準備を始めない。事前登録を書かない。**

---

## 8. 最終報告の項目(第2部)

1. 判定の label と、K1〜K6 の表。条件ごとに、成立 / 不成立 / 計算できず、と数値。
2. K1 の内訳。bitwise に合った人数。合わなかった場合の noise floor との比較。
3. K2 の、9 人それぞれの値。行列式、体積の整合、Dice(剛体と affine)。
4. B3 の報告のみの量。
5. 本番の見積もり。前処理の時間、memory の上限の案、並列数の案、容量。
6. 重ね合わせ画像の path。
7. 止まった箇所、やり直した箇所。
8. commit の hash、tag、zip の sha256、timestamp の成否。
9. 指示からの逸脱。なければ「なし」。

---

## 付録 A:`artifacts/ext2_pilot_criteria_v1.md` の本文

以下を、文言を変えずに書き写す。

```markdown
# EXT2 pilot 判定基準 v1

- 固定日:2026-12-08
- この基準は、builder の変更と pilot の起動より前に固定した。
- pilot は label を使わない。性別、年齢、Manufacturer を読まない。

## 対象

ext1 の最終 cohort の 9 study から 1 人ずつ、計 9 人。study ごとに被験者 ID を
昇順に並べ、0 始まりで floor(n/2) 番目を取る。ds004665__003 に当たった場合は
次の 1 人にする。

## K1 剛体の再現

変更後のコードで rigid を指定して作った shard を、ext1 の既存の shard と比べる。

(a) 9 人すべてで bitwise に一致する。→ 成立
(b) 一致しない被験者がいる場合、変更前のコードで同じ被験者を作り直す(最大 3 人)。
    patch の集合が既存と一致し、かつ「変更後 対 既存」の値の最大絶対差が、
    「変更前の再実行 対 既存」の最大絶対差の 2 倍以下である。→ 成立(非決定性)
(c) それ以外。→ 不成立

## K2 affine の幾何

被験者ごとに、次の 3 つを満たす。

(a) 保存した T1→MNI の affine の、線形部分の行列式が 0.5 以上 2.0 以下。
(b) 出力の空間での脳 mask の体積(affine)が、native の脳 mask の体積に
    行列式を掛けた値と、±5% で合う。
(c) 出力の空間で、BOLD の平均画像から作った信号の mask と、T1 由来の脳 mask の
    Dice が、同じ被験者の剛体での値から 0.02 を引いた値以上。

加えて、9 人の全体で次を満たす。

(d) 出力の空間での脳 mask の体積の変動係数が、affine で剛体より小さい。

9 人すべてで (a)(b)(c) を満たし、(d) を満たす。→ 成立
1 つでも外れる。→ 不成立

mask の作り方と閾値は、起動の前に ext2_pilot_metric_definitions_v1.md に書いて
commit する。起動の後に変えない。

## K3 経路

(a) affine の 9 人の shard が、既存の schema の検証を通る。
(b) affine の shard で select が通る。
(c) 4 つのモデル(22373h の seed 42、random-init の seed 101、hcpya-native の
    seed 42、hcpya-mni の seed 42)の抽出が、9 人すべてで終わる。出力の形が剛体と
    同じで、NaN と Inf がない。
(d) K1 が (a) で成立した場合、rigid_regress の shard から 22373h の seed 42 で
    抽出した embedding が、ext1 の既存の embedding と、bitwise または ext1 で
    確認済みの許容差の範囲で一致する。K1 が (b) の場合、(d) は報告のみとする。

すべて満たす。→ 成立

## K4 特徴量と変換

D2、Q1、密な baseline の候補(平均画像と SD の画像を 6³、12³、24³ の格子に
置いたもの)が、affine の 9 人で計算でき、NaN と Inf がない。
9 人すべてで、変換(LTA と、FSL 形式の行列)が保存されている。→ 成立

## K5 除外

affine で coverage の基準(60%)を満たさない被験者が、9 人のうち 1 人以下。→ 成立

## K6 資源

(a) memory を制限した scope の中で、OOM と oomd による停止なしに終わる。
(b) 648 人への外挿で、affine 1 水準分の容量が、/data1 の空きの 80% 以下。

両方を満たす。→ 成立

## 判定の label

- PILOT_PASS:K1〜K6 がすべて成立。
- PILOT_FAIL:どれかが不成立。
- PILOT_INCOMPLETE:pilot が完走しなかった。または、計算できなかった条件がある。

label は CC が付ける。本番に進むかどうかは本人が決める。

## 判定に使わない量(報告のみ)

- patch 数と、座標の統計の、剛体から affine への変化。
- select の時間方向の選択が、剛体と同じかどうか。
- 行列式の分布。
- 時間。
- 重ね合わせ画像(本人が目で確かめる)。

## この段階で行わないこと

- label を読むこと。label と、embedding、幾何の統計、密な特徴量との結合。
- 9 人以外の ext1 の被験者の、affine の入力の作成。
- 事前登録の文書の作成。
```
