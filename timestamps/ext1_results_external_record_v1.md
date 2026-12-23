# ext1 結果の一式の時刻の証明 v1

- 作成日: 2026-12-08（CC。指示書 `CC_instruction_ext1_results_recording_v1.md` の R4.3。これまでと同じ方法）
- **結果: DigiCert の RFC 3161 時刻認証を取得し、`Verification: OK`。FreeTSA は 3 回とも拒否された（サービス側の error。同じ日の amendment v4 の時と同じ）。**
- 外に送ったのは archive の sha256（32 byte）だけです。結果の中身は送っていません。

## 1. 証明の対象

- `artifacts/ext1_results_timestamp/ext1_results_bundle_v1.tar`
- **sha256: `a0188ebcf91a44aa4eea18877dce9c1e59aa37fbb0a37744d99595ef57ea368a`**
- 中身（`bundle/`。各 file の sha256 は `bundle_files_sha256.txt`。どれも tag `ext1-results-v1` の commit `5db69df…` の版と同一）:
  結果のまとめ（md、json）、了承の記録、`ext1_results_v1.json`、ラベルの照合 `label_check_v1.json`、選択（`selection.json`、`final_runs.csv`、`excluded.csv`）、抽出の照合の report、連鎖の状態（`CHAIN_STATUS.json`、`CHAIN_COMPLETE.json` の写し）、まとめと照合の script、`tags_commit.txt`。
- archive は名前の順、mtime `2026-12-08 00:00:00Z`、owner 0 に固定。

## 2. 使ったサービスと結果

| サービス | 方式 | 取得した時刻（認証局の時刻） | 応答 | 検証 |
|---|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161（SHA-256、証明書を要求、nonce なし） | **2026-12-07 23:51:09 GMT**（2026-12-08 08:51:09 JST）、serial `0x96622B77D9619798574BEB5EF2FF82D2` | `digicert_response.tsr`（token `digicert_token.der`、証明書 `digicert_certs_in_token.pem`） | **OK** |
| FreeTSA（`https://freetsa.org/tsr`） | RFC 3161（同じ request） | — | 3 回（08:51〜08:52 JST）とも `Status: Rejected.`、`Error during serial number generation.`（`freetsa_response_rejected_attempt1〜3.tsr`） | 取得できず |

## 3. 検証の手順

```
cd artifacts/ext1_results_timestamp
sha256sum ext1_results_bundle_v1.tar        # a0188ebc…368a
openssl ts -verify -data ext1_results_bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```
（OpenSSL 3.0.13。2026-12-08 に `Verification: OK`。）

## 4. 限界

- 示すのは、この sha256 の archive が 2026-12-07 23:51:09 GMT（2026-12-08 08:51:09 JST）に存在したことだけです。結果のファイルの作成（08:48:02 JST）の約 3 分後。
- 第三者の時刻は 1 つ（DigiCert）だけです。
