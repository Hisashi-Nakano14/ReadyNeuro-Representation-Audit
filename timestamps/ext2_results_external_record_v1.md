# EXT2 主解析の結果 v1 の時刻の証明

- 作成日：2026-12-21（CC）。指示書 `CC_instruction_ext2_results_recording_v1.md` の M5-1。
- 方法は、これまでの外部の記録（`ext2_results_recording_plan_v1_external_record_v1.md` など）と同じ。FreeTSA は使っていない。
- **結果：DigiCert の RFC 3161 時刻認証を 1 回目で取得した。`Verification: OK`。**
- 外に送ったのは、archive の sha256（32 byte）だけ。

## 1. 証明の対象

- archive：`artifacts/ext2_results_timestamp/bundle_v1.tar`
- **sha256：`b8373b28766c7201212c9bf05396e335a17f91b19063df17e378ebd0a1ee1863`**
- 中身は `bundle/` の 5 個（各 sha256 は `bundle_files_sha256.txt`）。
  - `ext2_results_v1.json`、`ext2_results_summary_v1.md`（chain_v1/analysis の結果の file、中身を変えない写し）
  - `ext2_results_files_sha256.txt`（結果の file 一式の sha256。被験者ごとの予測と label の file は sha256 だけ）
  - `ext2_results_report_v1.md`（報告）
  - `tags_commit.txt`：tag `ext2-results-v1` → commit `c46b7bf74e113fec6969224c4815a05712ae2219`（tag object `a52bd821b750ed78700e4caf9d23ba7f0f663bb2`）
- archive の作り方：名前の順、mtime `2026-12-21 00:00:00Z`、owner 0。

## 2. 結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161、SHA-256、証明書を要求、nonce なし | **2026-12-20 22:52:26 GMT**（2026-12-21 07:52:26 JST）、serial `0xFB43474C7FE359A48EB9A0DB54BE7B60` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_results_timestamp
openssl ts -verify -data bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この archive がこの時刻に存在したことだけである。第三者の時刻は DigiCert の 1 つだけ。
- 結果の file ができたのは 2026-12-12 15:52（chain の記録）で、この時刻はその後である。結果より前に固定したのは、手順（tag `ext2-results-recording-plan-v1`、DigiCert 2026-12-09 05:27:25 GMT）と、計画・追補・code（それぞれの外部の記録）である。
