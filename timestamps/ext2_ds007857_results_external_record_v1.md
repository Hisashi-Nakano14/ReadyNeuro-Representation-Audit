# EXT2 ds007857 の結果 v1 の時刻の証明

- 作成日：2026-12-21（CC）。指示書 `CC_instruction_ext2_results_recording_v1.md` の第2部。
- 方法は、主解析の結果の記録（`ext2_results_external_record_v1.md`）と同じ。FreeTSA は使っていない。
- **結果：DigiCert の RFC 3161 時刻認証を 1 回目で取得した。`Verification: OK`。**
- 外に送ったのは、archive の sha256（32 byte）だけ。

## 1. 証明の対象

- archive：`artifacts/ext2_ds007857_results_timestamp/bundle_v1.tar`
- **sha256：`8e1632e2200d3e9659a7df7e697e8121ea1f5be6b1a7d1e4b7dd33e75220054c`**
- 中身は `bundle/` の 4 個（各 sha256 は `bundle_files_sha256.txt`）。
  - `ext2_ds007857_results_v1.json`（ds007857/chain_v1/analysis の結果の file、中身を変えない写し）
  - `ext2_ds007857_results_files_sha256.txt`
  - `ext2_ds007857_results_report_v1.md`（報告）
  - `tags_commit.txt`：tag `ext2-ds007857-results-v1` → commit `84b6d0f74baa64e516b0714dae8230d33f967970`（tag object `c9312e334441f95dcf1d389a9cdcfb8b9b22bac0`）
- archive の作り方：名前の順、mtime `2026-12-21 00:00:00Z`、owner 0。

## 2. 結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161、SHA-256、証明書を要求、nonce なし | **2026-12-20 22:58:43 GMT**（2026-12-21 07:58:43 JST）、serial `0xE62CEC6AC2F2E91CAFEA597BC45ED944` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_ds007857_results_timestamp
openssl ts -verify -data bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この archive がこの時刻に存在したことだけである。第三者の時刻は DigiCert の 1 つだけ。
- 結果の file ができたのは 2026-12-13 21:40（chain の記録）で、この時刻はその後である。結果より前に固定したのは、手順（tag `ext2-results-recording-plan-v1`、DigiCert 2026-12-09 05:27:25 GMT）と、計画・追補・code・ds の chain（それぞれの外部の記録）である。
