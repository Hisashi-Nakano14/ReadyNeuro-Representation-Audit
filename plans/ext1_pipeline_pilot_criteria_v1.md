# ext1 pipeline pilot の基準 v1

- 作成日: 2026-12-01
- 指示書: `artifacts/CC_instruction_ext1_pipeline_pilot_v1.md`（sha256 `816c95bd…22c3`）
- 下の「被験者の決め方」と「判定の基準」は、指示書の該当の節をそのまま写したもの。
- **この file は、software の導入と raw の取得の前に commit した。** 結果を見て、基準を変えない。

### 被験者の決め方

- b31 の primary の105人から選ぶ（凍結済みの embedding がある人）。
- 21 study を accession の順に並べ、OpenNeuro で現在も取得できる study を、先頭から5つ使う。
- 各 study で、凍結済みの ranking で最初の被験者を使う。
- model output は見ない。

### 判定の基準

**(1) 入力の比較**：作り直した入力と、公開されている入力を、5人について比べる。

- run の構成、patch の数、座標、信号の配列が、すべて bit 単位で一致 → `SHARD: BITWISE`
- それ以外 → `SHARD: NOT BITWISE`。次を報告する：一致しなかった項目、信号の絶対差の最大値、run ごとの相関、皮質の mask の重なり（Dice）、patch の数と座標の違い。

**(2) embedding の比較**：作り直した入力から、凍結済みの選択と抽出の経路で、`readyneuro-747h/seed42` と `readyneuro-22373h/seed42` の embedding（mean1024_K18）を作り、凍結済みのものと比べる。

- 5人 × 2 checkpoint のすべてが bit 単位で一致 → `EMBEDDING: BITWISE`
- それ以外は、次の両方を満たせば `EMBEDDING: FUNCTIONALLY EQUIVALENT` とする。
  - 5人 × 2 checkpoint のすべてで、作り直した embedding に cosine 類似度で最も近い凍結済みの embedding（105人の中）が、本人のものである。
  - 5人 × 2 checkpoint のすべてで、作り直した embedding と本人の凍結済みの embedding の cosine 類似度が、その本人と同じ study のほかの被験者との類似度の最大値を上回る。
- どちらも満たさない → `EMBEDDING: NOT EQUIVALENT`

**(3) 総合の判定**

- `EMBEDDING: BITWISE` → `EXT1 PIPELINE = PASS (bitwise)`
- `EMBEDDING: FUNCTIONALLY EQUIVALENT` → `EXT1 PIPELINE = PASS (functional)`。ext1 では、「前処理は公開されているものと bit 単位では一致しない」ことを限界として明記する。
- `EMBEDDING: NOT EQUIVALENT` → `EXT1 PIPELINE = FAIL`。ext1 には進まない。software の version を開発者に問い合わせるかどうかは、本人が決める。

結果を見て、基準を変えない。


---

## 被験者の決め方の当てはめ（P0 の 3。software の導入と raw の取得の前）

- 21 study（`artifacts/b31_primary_v1_final_runs.csv` の primary）を accession の順に並べました。
- 「OpenNeuro で現在も取得できる」の判定: (a) OpenNeuro の catalog（ext1 の監査で 2026-12-01 に取得した `artifacts/ext1_unseen_feasibility/catalog_v1.json.gz`）に公開の dataset としてある、(b) 選んだ被験者の `s3://openneuro.org/<accession>/<subject>/` が匿名で一覧できる（2026-12-01 に確認）。21 study のすべてが (a) を満たしました。先頭の 5 つの study で (b) を確かめました。
- 各 study で、凍結済みの ranking（`rank_within_study`）が 1 の被験者を使います。model output は見ていません。

| # | study | 被験者 | shard | rebuild manifest の run の数 | `sampled` | 公開の shard（local） |
|---|---|---|---|---|---|---|
| 1 | ds000030 | sub-11104 | ds000030__11104 | 8 | 2026-08-02T19:42:58Z | `/data1/test/readyneuro/raw/b31_primary_v1/shards/ds000030__11104.tar` |
| 2 | ds000201 | sub-9094 | ds000201__9094 | 10 | 2026-08-02T19:42:58Z | `…/ds000201__9094.tar` |
| 3 | ds000221 | sub-010284 | ds000221__010284 | 1 | 2026-08-02T19:42:58Z | `…/ds000221__010284.tar` |
| 4 | ds002785 | sub-0173 | ds002785__0173 | 6 | 2026-08-02T19:42:58Z | `…/ds002785__0173.tar` |
| 5 | ds002790 | sub-0011 | ds002790__0011 | 4 | 2026-08-02T19:42:58Z | `…/ds002790__0011.tar` |

## 判定の基準の具体化（比較を始める前に決めたもの）

1. **入力（shard）の比較の項目**: 公開の shard と作り直した shard の、tar の member の名前の集合（run の構成）、各 `.npy` の shape・dtype・値、`.json` の内容。「patch の数、座標」は、凍結済みの選択と抽出の経路が shard から作る patch の数（cortical patch の数）と座標（各 patch の座標）とし、両方の shard に同じ経路の関数を CPU で当てて比べます（model output は使わない）。「信号の配列」は各 run の BOLD の値（int8）と T1 の値です。
2. **bit 単位の一致**: すべての member の名前が同じで、すべての `.npy` が shape、dtype、byte 列まで一致し、`.json` が同じ内容であること。
3. **NOT BITWISE のときに報告する数**: 一致しなかった member、run ごとの信号の絶対差の最大値（同じ voxel の index の上で。index が違う場合は共通の voxel の上で、と index の違いの数）、run ごとの Pearson 相関（共通の voxel × frame）、皮質の mask（`cortical_gm`）の Dice、patch の数と座標の違い。
4. **embedding の比較**: 凍結済みの embedding は `/data1/test/readyneuro/embeddings/b31_primary_v1/<ckpt>/subject_level/mean1024_K18.npy`（105 人）。cosine 類似度は 1024 次元の生の値（標準化しない）で計算します。「最も近い凍結済みの embedding」は、105 人すべての中での最大。「同じ study のほかの被験者」は、凍結済みの 105 人のうち、本人と同じ study の残りの 4 人。
5. 浮動小数の比較の許容は設けません（bit 単位の判定は byte 列で、cosine の大小は計算した値のまま比べる）。
