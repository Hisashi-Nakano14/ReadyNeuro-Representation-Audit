# ext1 amendment v3 と新しい code の時刻の証明 v1

- 作成日: 2026-12-07（CC。指示書 `CC_instruction_ext1_select_oom_fix_v1.md` の D6.4。事前登録のとき（`artifacts/ext1_prereg_external_record_v1.md`）と同じ方法）
- **検証の結果: 2 つの RFC 3161 時刻認証の両方で `Verification: OK`。**
- 外に送ったのは archive の sha256（32 byte）だけです。文書と code の中身は送っていません。

## 1. 証明の対象

- `artifacts/ext1_select_oom_fix_timestamp/ext1_select_oom_fix_bundle_v1.tar`
- **sha256: `f61f0f77685e161ef801953c76fc21f5766e419601c16832548c3fd60067408c`**
- 中身（`bundle/`。各 file の sha256 は `bundle_files_sha256.txt`。どれも tag `ext1-analysis-code-freeze-v3` / `ext1-unattended-chain-v2` の commit `422a76d2…` の版と同一、`git diff` で差なし）:
  amendment v3、run plan v4、経緯の記録、ds008942 の原因、指示書の写し、b31 での検証の要約 v3、`scripts/ext1_analysis_v3.py`、`scripts/ext1_unattended_chain_v2.py`、測定の script 2 つ、test 3 つ、`tags_commit.txt`。
- archive は名前の順、mtime `2026-12-07 00:00:00Z`、owner 0 に固定（`tar --sort=name --mtime=… --owner=0 --group=0 --numeric-owner`）。

## 2. 使ったサービスと結果

| サービス | 方式 | 取得した時刻（認証局の時刻） | 応答 | 検証 |
|---|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161（SHA-256、証明書を要求、nonce なし） | **2026-12-06 23:41:15 GMT**（2026-12-07 08:41:15 JST）、serial `0x6BB8C4379E989341CFBC0BDDD10C057D` | `digicert_response.tsr` | **OK** |
| FreeTSA（`https://freetsa.org/tsr`） | RFC 3161（同じ request） | **2026-12-06 23:41:15 GMT**、serial `0x0B1F9FEC` | `freetsa_response.tsr` | **OK** |

- 置き場所: `artifacts/ext1_select_oom_fix_timestamp/`（request `request.tsq`、全 file の sha256 `timestamp_files_sha256.txt`）。

## 3. 検証の手順

```
cd artifacts/ext1_select_oom_fix_timestamp
sha256sum ext1_select_oom_fix_bundle_v1.tar        # f61f0f77…408c
openssl ts -verify -data ext1_select_oom_fix_bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
openssl ts -verify -data ext1_select_oom_fix_bundle_v1.tar -in freetsa_response.tsr -CAfile freetsa_cacert.pem -untrusted freetsa_tsa.crt
```
（OpenSSL 3.0.13。2026-12-07 に両方 `Verification: OK`。）

## 4. 限界

- 示すのは、この sha256 の archive が 2026-12-06 23:41:15 GMT に存在したことだけです。時刻は tag の commit の後で、ext1 の embedding の抽出の前（抽出はまだ起動されていない）。
