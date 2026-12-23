# EXT2 feasibility 判定基準 v1 の時刻の証明

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext2_feasibility_v1.md` の T1-3。ext1 と同じ方法。FreeTSA は指示により使っていない）
- **結果: DigiCert の RFC 3161 時刻認証を 1 回目で取得し、`Verification: OK`。**
- 外に送ったのは archive の sha256（32 byte）だけです。

## 1. 証明の対象

- `artifacts/ext2_criteria_timestamp/ext2_criteria_bundle_v1.tar`
- **sha256: `38ab9a9a12fb8ff9bda4d715992631e8200e8fede29267c2fce84544116e9553`**
- 中身（`bundle/`。各 file の sha256 は `bundle_files_sha256.txt`）:
  - `ext2_feasibility_criteria_v1.md`（付録 A の書き写し。sha256 `aa990684…d194`）
  - `CC_instruction_ext2_feasibility_v1.md`（指示書の写し）
  - `tags_commit.txt`（tag `ext2-feasibility-criteria-v1` → commit `2bfc0411f42344e7afb3e5802e5e47fa1b2a0602`）
- archive は名前の順、mtime `2026-12-08 00:00:00Z`、owner 0 に固定。

## 2. 使ったサービスと結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161（SHA-256、証明書を要求、nonce なし） | **2026-12-08 01:12:57 GMT**（10:12:57 JST）、serial `0x23B4A19D4E53CFD657C6C5214CB345F2` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_criteria_timestamp
sha256sum ext2_criteria_bundle_v1.tar        # 38ab9a9a…9553
openssl ts -verify -data ext2_criteria_bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この sha256 の archive が 2026-12-08 01:12:57 GMT に存在したことだけです。
- 第三者の時刻は 1 つ（DigiCert）だけです。
- T2 以降の作業（builder の読解、study の集計、費用の見積もり）は、この時刻の後に始めました。
