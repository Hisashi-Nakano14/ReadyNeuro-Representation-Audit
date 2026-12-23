# EXT2 処理計画 v1 の時刻の証明

- 作成日：2026-12-08（CC）。指示書 `CC_instruction_ext2_build_affine_v1.md` の E2-5。
- 方法は、判定基準 v2 のとき（`ext2_pilot_criteria_external_record_v2.md`）と同じ。FreeTSA は使っていない。
- **結果：DigiCert の RFC 3161 時刻認証を 1 回目で取得した。`Verification: OK`。**
- 外に送ったのは、archive の sha256（32 byte）だけ。

## 1. 証明の対象

- archive：`artifacts/ext2_processing_plan_v1_timestamp/ext2_processing_plan_bundle_v1.tar`
- **sha256：`3147dd246fad7c090200410e614ec05af811fac741af762cdbabce3bc4b6e5f9`**
- 中身は `bundle/` の次の 5 つ。各 file の sha256 は `bundle_files_sha256.txt` にある。
  - `ext2_processing_plan_v1.md`
  - `ext2_cohort_648_ids_v1.txt`
  - `ext2_processing_plan_notes_v1.md`
  - `CC_instruction_ext2_build_affine_v1.md`
  - `tags_commit.txt`（tag `ext2-processing-plan-v1` → commit `12d42a47faa5c4fccc37cc186e5ffb27a0d039c2`）
- archive の作り方：名前の順に並べ、mtime を `2026-12-08 00:00:00Z`、owner を 0 に固定した。

## 2. 結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161、SHA-256、証明書を要求、nonce なし | **2026-12-08 06:53:59 GMT**（15:53:59 JST）、serial `0x7DF14DCB901AF01916020D4422E27D76` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_processing_plan_v1_timestamp
openssl ts -verify -data ext2_processing_plan_bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この archive がこの時刻に存在したことだけである。
- 第三者の時刻は DigiCert の 1 つだけである。
- この時刻には、affine の本番 build の出力先（`/data1/test/readyneuro/ext2/build_affine_v1/`）はまだ存在しない。
- pilot v2（9 人、label を使わない技術確認）の結果は、この時刻より前に見ている（計画の本文に書いたとおり）。
