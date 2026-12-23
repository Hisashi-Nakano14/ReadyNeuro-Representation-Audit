# EXT2 ds007857 の取得 v2 と ds の chain v1 の時刻の証明

- 作成日：2026-12-09（CC）。指示書 `CC_instruction_ext2_ds007857_chain_v1.md` の J9。
- 方法は、解析の code の凍結 v1（`ext2_analysis_code_freeze_v1_external_record_v1.md`）と同じ。FreeTSA は使っていない。
- **結果：DigiCert の RFC 3161 時刻認証を 1 回目で取得した。`Verification: OK`。**
- 外に送ったのは、archive の sha256（32 byte）だけ。

## 1. 証明の対象

- archive：`artifacts/ext2_ds007857_chain_v1_timestamp/bundle_v1.tar`
- **sha256：`09374d220ec5dfa3f9d5377fdd3891024737f8d333334451a7d51e2ad071e1d9`**
- 中身は `bundle/` の 12 個（各 sha256 は `bundle_files_sha256.txt`）。
  - `ext2_ds007857_fetch_v2.py`（取得 v2）、`ext2_ds007857_chain_v1.py`（ds の chain）、`ext2_ds007857_chain_rehearsal_v1.py`（rehearsal）
  - `test_ext2_ds007857_v1.py`、`ext2_ds007857_tests_v1.txt`（test 12/12）、`ext2_ds007857_chain_rehearsal_v1.json`（rehearsal 9/9）
  - `ext2_ds007857_chain_run_plan_v1.md`、`ext2_ds007857_download_plan_v2.md`、`ext2_chain_run_plan_v2.md`、`ext2_notes_20261209_v1.md`
  - `CC_instruction_ext2_ds007857_chain_v1.md`（指示書の写し）
  - `tags_commit.txt`：tag `ext2-ds007857-chain-v1` → commit `ae2a0452205baf8a7ef6b3c0a5c2f464b823c773`（tag object `5210d48f916ff324a58b53b283298c5201de65b7`）
- archive の作り方：名前の順、mtime `2026-12-09 00:00:00Z`、owner 0。

## 2. 結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161、SHA-256、証明書を要求、nonce なし | **2026-12-09 01:30:24 GMT**（10:30:24 JST）、serial `0x9FB1FCAC7D0900029C044A69A4EE7DEE` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_ds007857_chain_v1_timestamp
openssl ts -verify -data bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この archive がこの時刻に存在したことだけである。第三者の時刻は DigiCert の 1 つだけ。
- この時刻までに、ds007857 の画像は取得していない。ds の chain、特徴量の code、解析の code を実データで動かしたことはない。
- 実データで行ったのは J3 の確認（R の EMB の列の分散を数えるだけ）だけ。label は読んでいない。
