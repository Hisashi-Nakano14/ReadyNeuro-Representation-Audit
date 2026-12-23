# ext1 amendment v4 と新しい code の時刻の証明 v1

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext1_analyze_fix_v1.md` の F6.4。これまで（`artifacts/ext1_select_oom_fix_external_record_v1.md`）と同じ方法）
- **結果: DigiCert の RFC 3161 時刻認証を取得し、`Verification: OK`。FreeTSA は 4 回とも拒否された（サービス側の error。下の 2）。**
- 外に送ったのは archive の sha256（32 byte）だけです。文書と code の中身は送っていません。

## 1. 証明の対象

- `artifacts/ext1_analyze_fix_timestamp/ext1_analyze_fix_bundle_v1.tar`
- **sha256: `16f2b5257a9dc95a782bc3b4d264e767cf0d913748cf1f9f0dffe26785dc1385`**
- 中身（`bundle/`。各 file の sha256 は `bundle_files_sha256.txt`。どれも tag `ext1-analysis-code-freeze-v4` / `ext1-unattended-chain-v3` の commit `6276da4…` の版と同一。`git diff` と `cmp` で差なし）:
  amendment v4、run plan v5、指示書の写し 2 つ（`CC_instruction_ext1_analyze_fix_v1.md`、`CC_instruction_ext1_results_recording_v1.md`）、b31 での検証の要約 v4、`scripts/ext1_analysis_v4.py`、`scripts/ext1_unattended_chain_v3.py`、import の点検と予行の script、test 2 つ、import の点検の結果、予行の結果、予行の 2 回の比較、`tags_commit.txt`。
- archive は名前の順、mtime `2026-12-08 00:00:00Z`、owner 0 に固定（`tar --sort=name --mtime=… --owner=0 --group=0 --numeric-owner`）。

## 2. 使ったサービスと結果

| サービス | 方式 | 取得した時刻（認証局の時刻） | 応答 | 検証 |
|---|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161（SHA-256、証明書を要求、nonce なし） | **2026-12-07 23:39:48 GMT**（2026-12-08 08:39:48 JST）、serial `0x25D5396C704CABD4B0F7F2644BD9CCBE` | `digicert_response.tsr`（token `digicert_token.der`、証明書 `digicert_certs_in_token.pem`） | **OK** |
| FreeTSA（`https://freetsa.org/tsr`） | RFC 3161（同じ request） | — | 4 回（08:39〜08:40 JST、約 20 秒おき）とも `Status: Rejected.`、`Status description: Error during serial number generation.`（`freetsa_response_rejected_attempt1〜4.tsr`、4 つとも同じ内容） | 取得できず |

- FreeTSA の拒否の理由: サービス側で serial number を作れなかったという error。request は DigiCert で受理されたものと同じで、2026-12-07 の時と同じ作り方（`openssl ts -query -sha256 -cert -no_nonce`）。指示書のとおり、理由を記録して先へ進んだ。
- 置き場所: `artifacts/ext1_analyze_fix_timestamp/`（request `request.tsq`、全 file の sha256 `timestamp_files_sha256.txt`）。

## 3. 検証の手順

```
cd artifacts/ext1_analyze_fix_timestamp
sha256sum ext1_analyze_fix_bundle_v1.tar        # 16f2b525…1385
openssl ts -verify -data ext1_analyze_fix_bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```
（OpenSSL 3.0.13。2026-12-08 に `Verification: OK`。）

## 4. 限界

- 示すのは、この sha256 の archive が 2026-12-07 23:39:48 GMT（2026-12-08 08:39:48 JST）に存在したことだけです。時刻は tag の commit の後で、連鎖 v3（解析のやり直し）の起動の前（まだ起動されていない）。
- 第三者の時刻は 1 つ（DigiCert）だけです。
