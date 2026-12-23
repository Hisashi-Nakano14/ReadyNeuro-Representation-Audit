# CC 指示書：D1 の不具合修正と、起動前の整備（v1）

- 作成日：2026-11-30
- 対象：`~/CortexMAE-ReadyNeuro`、branch `research/readyneuro-domain-audit`（local only。push しない）
- 起点：commit `15e4168`（freeze の commit は `8f1eb6a`）
- 前提：`CC_instruction_b31_decodability_13ckpt_freeze_v2.md`（以下、freeze の指示書）の S1 の報告を受けたもの

## 0. 位置づけ

freeze の後に見つかった、D1 の出力の書き出しの不具合を直す。

- D1 の出力ファイルは作られておらず、D1 の結果は誰も見ていない。
- 影響するのは D1 だけである。
- 解析の仕様、閾値、規則は変更しない。

## 予想時間

| 誰が | 内容 | 予想時間 |
|---|---|---|
| CC | F1〜F8 | 20〜30分 |
| 本人 | この指示書ではなし | — |

## 禁止

- **既存の tag を動かさない。削除しない。**
- **凍結済みのファイルを書き換えない。** 直す場合は、版番号を上げた新しいファイルを作る。
- D2・D3・D4 と J1〜J5 が使うファイルを変更しない。
- GPU を使う処理、download、J1〜J5 の起動。
- F1〜F8 に書かれていない変更。必要になったら、変更せずに報告して止める。

---

## F1. D1 の修正

- 凍結済みの `scripts/b31_baseline_lib.py` は書き換えない。
- D1 だけが使う、版番号を上げた新しいファイルで直す（tuple の key を文字列に変換する）。集計の内容は変えない。
- 新しく作ったファイルを報告する。
- D2・D3・D4 の script が import するファイルの sha256 が、freeze の時点から変わっていないことを確認する。

## F2. test の追加

- D1 の戻り値を JSON に書き出し、読み戻せることを確認する test を追加する。
- すべての test をやり直す。

## F3. 経緯の記録

`artifacts/b31_posthoc_baseline_freeze_amendment_v2.md` に次を書く。

- tag の後に実行した D1 が、JSON の書き出しで TypeError になった。
- 出力ファイルは作られておらず、結果は見られていない。
- 原因、修正の内容、test が見落とした理由。
- 影響するのは D1 だけで、D2・D3・D4 と J1〜J5 が使うファイルは変わっていない。

## F4. commit と tag

- 新しい commit を作る。
- その commit に、local で `b31-posthoc-baseline-freeze-v2` を打つ。
- 既存の `b31-posthoc-baseline-freeze-v1` と `b31-decodability-13ckpt-freeze-v1` は、元の commit を指したままにする。
- tag、commit、`git status` を確認する。

## F5. D1 の再実行

D1 を1回だけ実行し、次を報告する。

- 21 study のうち、signature が完全に一意な study の数
- 同じ signature を共有する最大の study 数
- field ごとの unique の数
- missing pattern

## F6. random-init の QC の追加

random-init の出力は、凍結済みの main() の都合で `seed<s>/readyneuro-747h/seed42/` の下に入る。名前だけでは pretrained と区別しにくいので、pretrained の重みを誤って読んでいないことを確認する QC を足す。

- 凍結済みの照合 script は変更しない。新しい script として作る。
- J3 の完了後に実行する。GPU は使わない。
- 確認する内容：
  1. 各 seed の初期化直後の state_dict の sha256 が、13個の pretrained checkpoint のどの state_dict の sha256 とも異なる（pretrained 側の sha256 は、同じ方法で計算する）。
  2. 5 seed の sha256 が互いに異なる。
  3. `random_init.json` の `weights_loaded` が false である。
  4. random-init の embedding が、同じ被験者の pilot（747h/seed42）の embedding と一致しない。
  5. manifest に、random-init であることと seed が明記されている。
- **この QC が PASS しない限り、D3 の probe には進まない。** freeze の指示書の S3 の照合に、この QC を加える。
- synthetic data での test を付ける。

## F7. run plan の更新

`artifacts/b31_decodability_13ckpt_run_plan_v3.md` を作る。v2 は残す。

1. **実行の順番を J3 → J2 に変える。** random-init の経路は、実際の forward をまだ一度も通っていない。先に走らせれば、問題があっても最初の数分で分かる。解析の内容と結果には影響しない。
2. **起動前の確認を改める。** `git describe --tags --exact-match HEAD` は、HEAD に tag がないため使えない。代わりに、freeze の tag と HEAD の差分が、許可されたファイル（D1 の log、D1 の修正、amendment、run plan、QC の script）だけであることを確認する手順にする。
3. J1、J3 → J2、J4、J5 の起動コマンドの全文、所要時間、完了の確認方法、再開の方法を書く。
4. J3 を起動した直後に本人が確認すること（最初の seed の `random_init.json` が書かれ、`weights_loaded` が false であること）を書く。

## F8. 監査用 zip、報告

1. 監査用 zip を作る。
   - 名前：`b31_audit_d1_fix_v1_<実行日YYYYMMDD>.zip`
   - 保存先：`artifacts/audit/`
   - **同じ zip を `~/Desktop/` にも置き、2つの sha256 が一致することを確認する。**
   - 以前の zip は消さずに残す。
2. 報告して止める。報告には次を含める。
   - 新しく作ったファイル、commit、tag、`git status`
   - D2・D3・D4 と J1〜J5 が使うファイルの sha256 が変わっていないこと
   - test の結果
   - D1 の結果
   - run plan v3 の起動コマンドと所要時間

---

## この後の流れ

- **本人が実行する job**（CC は起動しない）
  - J1：重みの download（13.33 GB、約3〜30分）
  - J3 → J2：random-init（5 seed、約5時間）に続けて embedding 抽出（11個、約11時間）。GPU1 単独。**合計約16時間（3時間超）**
  - J5：D2 の特徴抽出と probe（CPU のみ、約1時間）。J3 → J2 と同時に動かしてよい
  - J4：probe と permutation（11個、CPU のみ、**約2.2〜2.7時間、1時間超**）。J2 の完了後
- **job の完了後**：freeze の指示書の S3 のとおり。照合に F6 の QC を加える。
