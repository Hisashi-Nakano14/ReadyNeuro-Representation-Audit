# EXT2 解析計画 v3 追補 1 の時刻の証明

- 作成日：2026-12-08（CC）。指示書 `CC_instruction_ext2_analysis_code_and_chain_v1.md` の H2。
- 方法は、計画 v3 のとき（`ext2_analysis_plan_v3_external_record_v1.md`）と同じ。FreeTSA は使っていない。
- **結果：DigiCert の RFC 3161 時刻認証を 1 回目で取得した。`Verification: OK`。**
- 外に送ったのは、archive の sha256（32 byte）だけ。

## 1. 証明の対象

- archive：`artifacts/ext2_analysis_plan_v3_amend1_timestamp/bundle_v1.tar`
- **sha256：`091db36e64cf03a632d2d517d2a413a94f6d713d80400a692c0908d634d9c45c`**
- 中身は `bundle/` の 3 つ（各 sha256 は `bundle_files_sha256.txt`）。
  - `ext2_analysis_plan_v3_amendment1.md`（追補 1 の本文。付録 A と同じ）
  - `CC_instruction_ext2_analysis_code_and_chain_v1.md`（指示書）
  - `tags_commit.txt`（tag `ext2-analysis-plan-v3-amend1` → commit `c3f759ce716f81d787eacb8943378767e304f018`）
- archive の作り方：名前の順、mtime `2026-12-08 00:00:00Z`、owner 0。

## 2. 結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161、SHA-256、証明書を要求、nonce なし | **2026-12-08 08:12:56 GMT**（17:12:56 JST）、serial `0xD9E717613A1F50A72F9265D0197E7715` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_analysis_plan_v3_amend1_timestamp
openssl ts -verify -data bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この archive がこの時刻に存在したことだけである。第三者の時刻は DigiCert の 1 つだけ。
- この時刻には、解析の code はまだ書いていない。label と特徴量や embedding の結合も行っていない。
