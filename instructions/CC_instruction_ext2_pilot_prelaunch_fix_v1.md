# CC 指示書:EXT2 pilot 起動前の修正(K1 の基準の穴)v1

- 作成日:2026-12-08
- repo:`~/CortexMAE-ReadyNeuro`
- branch:`research/readyneuro-domain-audit`(**local のみ。push しない**)
- 前提 tag:`ext2-pilot-prep-v1`(13e95c3)、`ext2-pilot-criteria-v1`
- 報告は日本語

---

## 1. 位置づけ

pilot はまだ起動していない。データは何も見ていない。起動の前に、K1 の基準の穴を直す。穴は F の書き方の不備。

**穴の内容**

- v1 の K1(b) は、noise floor の作り直しを最大 3 人とした。bitwise に合わない被験者が 4 人以上のとき、作り直さない被験者をどう判定するかを定めていない。
- builder の再現性が、並列数や thread 数に依存するなら、9 人すべてが合わないことがありうる。ext1 の本番は 12 並列、pilot は 8 並列。
- v1 は「変更後 対 既存」と「変更前の再実行 対 既存」を比べるだけで、「変更後 対 変更前の再実行」を直接は比べていない。変更の同等性を見るには、直接の比較のほうが強い。

**直し方**

- 基準と定義を v2 として新しく作る。v1 の file と tag は残す。
- K1 だけを変える。K2〜K6 と判定の label は v1 のまま。
- script も v2 として新しく作る。v1 の script は書き換えない。

---

## 2. 予想時間

| 作業 | 担当 | 予想時間 |
|---|---|---|
| D1〜D6 | CC | 30〜45分 |
| pilot の実行(この後) | 本人 | 約 2.3 時間。noise floor が入ると最大 約 4.1 時間(**3時間超**) |

---

## 3. 禁止

pilot 指示書 v1 の 4 章をそのまま引き継ぐ。特に次の点。

1. push。既存 tag の移動と削除。v1 の file の書き換え。
2. 実データに対する builder の実行。GPU を使う処理。
3. `--i-am-the-user-starting-a-long-job` の使用。
4. ext1 と b31 の script を CLI として実行すること。`--help` も不可。
5. label を含む file を開くこと。

---

## 4. 作業

### D1 確認(読むだけ、5分)

次を報告に書く。

1. tag `ext2-pilot-criteria-v1` と `ext2-builder-patch-v1` の hash。timestamp の成否。
2. v1 の定義 file で、bitwise に合わない被験者が 4 人以上のときの扱いが、どう書かれているか。該当箇所を引用する。
3. build の process あたりの thread 数と、使う device(CPU か GPU か)。ext1 の本番と同じか。

### D2 基準と定義の v2(10分)

1. `artifacts/ext2_pilot_criteria_v2.md` を作る。v1 の全文を写し、K1 だけを付録 A の文に置き換える。冒頭に、改訂日と、1 章の「穴の内容」を理由として書く。
2. `artifacts/ext2_pilot_metric_definitions_v2.md` を作る。K1 の計算の定義を v2 に合わせる。ほかは v1 と同じ。
   - D と F は、既存の shard と共通の patch の上での、値の最大絶対差。
   - P_D と P_F は、既存に対して patch の集合が食い違う patch の数(片方にだけある patch の数)。
3. commit する。tag `ext2-pilot-criteria-v2`。DigiCert で timestamp を付ける。再試行は 1 回まで。

### D3 script の v2(10〜15分)

`scripts/ext2_pilot_v2.py` を作る。v1 との違いは次の点だけ。

- `noise_floor` の対象:bitwise に合わなかった被験者のうち、被験者 ID の昇順で先頭の 3 人。3 人未満なら全員。
- `verify`:K1 を v2 で計算する。「変更後 対 変更前の再実行」の、bitwise の一致と最大絶対差を `pilot_metrics.json` に入れる。作り直さなかった被験者の D と P_D も入れる。
- build の 3 つの段(`build_rigid_regress`、`build_affine`、`noise_floor`)は、process あたりの thread 数と device を、ext1 の本番と同じにする。並列数は 8 のまま。同じにできない場合は、理由を報告する。
- 出力先は `/data1/test/readyneuro/ext2/pilot_v2/`。
- guard flag がなければ、何も書かずに終了する(v1 と同じ)。

### D4 rehearsal と test(10分)

- 合成データで、K1 の次の場合を通す。
  1. 9 人すべてが bitwise に一致する。
  2. 1〜3 人が合わない。
  3. 9 人すべてが合わない。(b1) が成り立つ場合と、(b2) で判定する場合の両方。
  4. (c) で不成立になる場合。
- A4 の単体 test(T1〜T5)を、今の HEAD でもう一度通す。前回の逸脱 4 を閉じる。

### D5 run plan の v2(5分)

`artifacts/ext2_pilot_run_plan_v2.md` を作る。起動コマンドは 5 章のもの。段ごとの予想時間、memory の上限、止まったときに見る file。

### D6 commit・tag・zip・報告(10分)

1. commit する。tag `ext2-pilot-prep-v2`。
2. `artifacts/audit/ext2_audit_pilot_prep_v2_YYYYMMDD.zip` を作る。基準 v2、定義 v2、script v2、rehearsal と test の記録、run plan v2、`git log` と tag の一覧、sha256。license、raw、shards、重みは入れない。
3. `~/Desktop/BU_Nakano/b31_ReadyNeuro_audit/` に写す。sha256 の一致を確かめる。索引に 1 行を足す。
4. 報告する。
   - READY か、そうでないか。
   - D1 の 3 項目。
   - v1 から変えた点の一覧。
   - 起動コマンドと予想時間。
   - 指示からの逸脱。

**ここで止まる。起動は本人が行う。**

---

## 5. 本人の起動(v2)

CC が READY と報告した後に、本人がターミナルから実行する。**v1 のコマンドは使わない。**

```sh
tmux new-session -d -s ext2_pilot_v2 "cd /home/test/CortexMAE-ReadyNeuro && /home/test/CortexMAE-ReadyNeuro/.venv/bin/python /home/test/CortexMAE-ReadyNeuro/scripts/ext2_pilot_v2.py --i-am-the-user-starting-a-long-job 2>&1 | tee -a /data1/test/readyneuro/ext2/logs/ext2_pilot_v2_console.log"
```

進み具合の確認:

```sh
cat /data1/test/readyneuro/ext2/pilot_v2/PILOT_STATUS.json
```

終わると、`/data1/test/readyneuro/ext2/pilot_v2/PILOT_COMPLETE.json` ができる。

---

## 6. 第2部の読み替え

pilot 指示書 v1 の第2部(B1〜B5)と 8 章は、そのまま有効。次の点だけ読み替える。

- 基準は `ext2_pilot_criteria_v2.md`、定義は `ext2_pilot_metric_definitions_v2.md`。
- 出力先は `/data1/test/readyneuro/ext2/pilot_v2/`。
- K1 の内訳として、(a)、(b1)、(b2) のどれで成立したか、被験者ごとの D、F、P_D、P_F、Jaccard 係数を報告する。

---

## 付録 A:K1(v2)の本文

`ext2_pilot_criteria_v2.md` の K1 を、次の文に置き換える。文言を変えない。

```markdown
## K1 剛体の再現(v2)

変更後のコードで rigid を指定して作った shard を、ext1 の既存の shard と比べる。

(a) 9 人すべてで bitwise に一致する。→ 成立

(b) 一致しない被験者がいる場合、そのうち被験者 ID の昇順で先頭の 3 人
    (3 人未満なら全員)を、変更前のコードで作り直す。
    次の (i) と (ii) をどちらも満たす。→ 成立(非決定性)

    (i) 作り直した被験者の全員が、(b1) か (b2) のどちらかを満たす。
        (b1) 「変更後」の shard と「変更前の再実行」の shard が、
             bitwise に一致する。
        (b2) D ≤ 2F、かつ P_D ≤ 2 × P_F。
             D は「変更後 対 既存」、F は「変更前の再実行 対 既存」の、
             値の最大絶対差。P_D と P_F は、それぞれ既存に対して
             patch の集合が食い違う patch の数。同じ被験者の値で比べる。

    (ii) 一致しなかった被験者の全員で、「変更後」と既存の patch の集合の
         Jaccard 係数が 0.99 以上。

(c) それ以外。→ 不成立

作り直さなかった被験者の D と P_D は、報告のみとする。
```
