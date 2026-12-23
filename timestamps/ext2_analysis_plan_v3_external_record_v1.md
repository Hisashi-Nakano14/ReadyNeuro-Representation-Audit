# EXT2 解析計画 v3 の時刻の証明

- 作成日：2026-12-08（CC）。指示書 `CC_instruction_ext2_analysis_plan_freeze_v1.md` の F5。
- 方法は、処理計画 v1 のとき（`ext2_processing_plan_external_record_v1.md`）と同じ。FreeTSA は使っていない。
- **結果：DigiCert の RFC 3161 時刻認証を 1 回目で取得した。`Verification: OK`。**
- 外に送ったのは、archive の sha256（32 byte）だけ。

## 1. 証明の対象

- archive：`artifacts/ext2_analysis_plan_v3_timestamp/ext2_analysis_plan_v3_bundle_v1.tar`
- **sha256：`dcfdc2ad971aa6c489f7507e02b8f80381ce3b4f293008325bb0ad30d3101308`**
- 中身は `bundle/` の次の 4 つ。各 file の sha256 は `bundle_files_sha256.txt` にある。
  - `ext2_analysis_plan_v3.md`（本文。付録 A と同じ）
  - `ext2_analysis_plan_v3_annex_v1.md`（付属）
  - `CC_instruction_ext2_analysis_plan_freeze_v1.md`（指示書）
  - `tags_commit.txt`（tag `ext2-analysis-plan-v3` → commit `3d01e87656cf17da08d2493dcdc2334084e84309`）
- archive の作り方：名前の順に並べ、mtime を `2026-12-08 00:00:00Z`、owner を 0 に固定した。

## 2. 結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161、SHA-256、証明書を要求、nonce なし | **2026-12-08 08:06:31 GMT**（17:06:31 JST）、serial `0xD259709614AC20B2880C336714570D8E` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_analysis_plan_v3_timestamp
openssl ts -verify -data ext2_analysis_plan_v3_bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この archive がこの時刻に存在したことだけである。
- 第三者の時刻は DigiCert の 1 つだけである。
- この時刻には、affine の本番 build が動いていた。BUILD_STATUS の記録（17:02）は、完了 3 人、失敗 0、canary 3/9 一致。
  - affine の入力からの特徴量、embedding、label との結合は、まだ行っていない。
- ext1 の結果（648 人、剛体）と pilot v2 の結果は、この時刻より前に見ている（本文の 0 章のとおり）。
