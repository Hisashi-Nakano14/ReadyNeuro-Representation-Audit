# EXT2 smoke 判定基準 v1

- 固定日:2026-12-09
- 目的:週末の無人運転の前に、実データで動かしたことのない経路を通す。
- smoke は label を読まない。分類、相関、検定を行わない。
  analyze と analyze_ds007857 は動かさない。
- smoke の出力は、本番の解析に使わない。本番の chain は、すべてを最初から作る。

## A の部:主解析の chain の経路(canary の 9 人)

A1 QC の読み取り
本番の build が書いた QC の記録と変換を、9 人すべてで読める。E1、E3、E4 に
当たる被験者がいない。

A2 select
9 人すべてが選ばれる。run、frame の数、K18 と K16 の block が、R と同じ。

A3 抽出
4 つのモデルの A の embedding が、9 人すべてで、pilot v2 の embedding と
bitwise に一致する。

A4 R の HCPYA の抽出
R の 9 人について、hcpya-native の seed 42 と hcpya-mni の seed 42 の抽出が終わる。
形が正しく、NaN と Inf がない。

A5 verify
chain の verify が通る。

A6 特徴量
固定済みの特徴量の code が、9 人すべてで終わる。
- A の D2 と Q1 が、pilot v2 の値と一致する(差が 1e-12 以下)。
- GEO、DENSE(n = 6、12、24。OCC、INT、全体)、SCALE に、NaN と Inf がない。
- 平均画像と SD の画像の member が、R と A の 9 人すべてにある。
- SCALE と build の QC の行列式の照合が、code の中の基準で通る。
- SCALE1 から戻した行列式が、pilot v2 の行列式と一致する(相対の差が 1e-6 以下)。

## B の部:ds007857 の chain の経路(2 人)

B1 build
2 人について、R と A の build が、本物の経路で終わる。shard の検証が通る。
変換と QC の記録がある。

B2 A の幾何
2 人とも、行列式が 0.5 以上 2.0 以下。体積の整合が 5% 以内。

B3 select
R と A の select が終わる。選ばれた run が rest の run である。

B4 抽出
4 つのモデルの抽出が、R と A の 2 人で終わる。形が正しく、NaN と Inf がない。

B5 verify と特徴量
verify が通る。固定済みの特徴量の code が、R と A で終わる。NaN と Inf がない。

## 判定の label

- SMOKE_PASS:A1〜A6 と B1〜B5 がすべて通過。
- SMOKE_FAIL:どれかが不通過。
- SMOKE_INCOMPLETE:完走しなかった。または、確認できなかった項目がある。

B の部の不通過のうち、対象の 2 人のデータそのものに原因がある場合
(例:その被験者の全 run が coverage の基準を満たさない)は、その旨を書く。
経路の誤りとは区別する。

label は CC が付ける。不通過があっても、CC は code を直さない。
