# EXT2 pilot 判定基準 v1 の時刻の証明

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext2_pilot_v1.md` の A2-5。feasibility と同じ方法。FreeTSA は指示により使っていない）
- **結果: DigiCert の RFC 3161 時刻認証を 1 回目で取得し、`Verification: OK`。**
- 外に送ったのは archive の sha256（32 byte）だけです。

## 1. 証明の対象

- `artifacts/ext2_pilot_criteria_timestamp/ext2_pilot_criteria_bundle_v1.tar`
- **sha256: `36f142f8ecf482651e2a30031588b1aec937e615103901751c77f20cb8df94c2`**
- 中身（`bundle/`。各 file の sha256 は `bundle_files_sha256.txt`）:
  - `ext2_pilot_criteria_v1.md`（付録 A の書き写し）
  - `ext2_pilot_metric_definitions_v1.md`（量の定義）
  - `ext2_user_decisions_20261208_v1.md`（決定の記録）
  - `CC_instruction_ext2_pilot_v1.md`（指示書の写し）
  - `tags_commit.txt`（tag `ext2-pilot-criteria-v1` → commit `e0b0b39fa7c763195445a183eef9db5c66cd6aa9`）
- archive は名前の順、mtime `2026-12-08 00:00:00Z`、owner 0 に固定。

## 2. 使ったサービスと結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161（SHA-256、証明書を要求、nonce なし） | **2026-12-08 02:11:30 GMT**（11:11:30 JST）、serial `0x7DA2787134E52E18BDC258450B42BF07` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_pilot_criteria_timestamp
sha256sum ext2_pilot_criteria_bundle_v1.tar        # 36f142f8…94c2
openssl ts -verify -data ext2_pilot_criteria_bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この sha256 の archive が 2026-12-08 02:11:30 GMT に存在したことだけです。
- 第三者の時刻は 1 つ（DigiCert）だけです。
- builder の変更（A4）は、この時刻の後に始めました。
