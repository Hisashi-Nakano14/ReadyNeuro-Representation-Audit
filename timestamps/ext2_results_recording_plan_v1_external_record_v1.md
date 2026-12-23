# EXT2 結果の記録の手順 v1 の時刻の証明

- 作成日：2026-12-09（CC）。指示書 `CC_instruction_ext2_results_recording_v1.md` の第0部 3。
- 方法は、これまでの外部の記録（`ext2_ds007857_chain_v1_external_record_v1.md` など）と同じ。FreeTSA は使っていない。
- **結果：DigiCert の RFC 3161 時刻認証を 1 回目で取得した。`Verification: OK`。**
- 外に送ったのは、archive の sha256（32 byte）だけ。

## 1. 証明の対象

- archive：`artifacts/ext2_results_recording_plan_v1_timestamp/bundle_v1.tar`
- **sha256：`a2a9f32dea2bd2555fc591f35bf2d4d89ce783f2e70cba01f40b60df66419f6c`**
- 中身は `bundle/` の 3 個（各 sha256 は `bundle_files_sha256.txt`）。
  - `ext2_results_recording_plan_v1.md`（付録 A の写し）
  - `CC_instruction_ext2_results_recording_v1.md`（指示書の写し）
  - `tags_commit.txt`：tag `ext2-results-recording-plan-v1` → commit `7c4a3935ea654866bcba333b3975fc5e24eba114`（tag object `cdcc690321bdd21def198e0b530188c084cbee8a`）
- archive の作り方：名前の順、mtime `2026-12-09 00:00:00Z`、owner 0。

## 2. 結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161、SHA-256、証明書を要求、nonce なし | **2026-12-09 05:27:25 GMT**（14:27:25 JST）、serial `0xD0A90B22FFC3D74D567261454B2FC0F4` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_results_recording_plan_v1_timestamp
openssl ts -verify -data bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この archive がこの時刻に存在したことだけである。第三者の時刻は DigiCert の 1 つだけ。
- この時刻（14:27 JST）の状態（状態の file を読んだだけ）：
  - build は実行中（105 / 648、失敗 0）。
  - 主解析の chain は wait_build、ds007857 の chain は wait_main で待機中。
  - `CHAIN_COMPLETE.json`、`DS007857_COMPLETE.json`、結果の file は存在しない。
- 主解析と ds007857 の解析は、まだ実データで動いていない。
