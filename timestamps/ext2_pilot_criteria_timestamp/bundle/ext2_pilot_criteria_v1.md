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
