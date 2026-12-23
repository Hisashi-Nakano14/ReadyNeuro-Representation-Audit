# EXT2 解析の code の凍結（v1）の時刻の証明

- 作成日：2026-12-08（CC）。指示書 `CC_instruction_ext2_analysis_code_and_chain_v1.md` の H9。
- 方法は、計画 v3 と追補 1 のとき（`ext2_analysis_plan_v3_amend1_external_record_v1.md`）と同じ。FreeTSA は使っていない。
- **結果：DigiCert の RFC 3161 時刻認証を 1 回目で取得した。`Verification: OK`。**
- 外に送ったのは、archive の sha256（32 byte）だけ。

## 1. 証明の対象

- archive：`artifacts/ext2_analysis_code_freeze_v1_timestamp/bundle_v1.tar`
- **sha256：`339802c35993c07b765b9f67b31e7acc11310524e4a6d89b52d48d36cdabaf1e`**
- 中身は `bundle/` の 8 つ（各 sha256 は `bundle_files_sha256.txt`）。
  - `ext2_analysis_v1.py`（解析）、`ext2_features_v1.py`（特徴量）、`ext2_chain_v1.py`（chain）
  - `ext2_chain_rehearsal_v1.py`（rehearsal）、`ext2_ds007857_fetch_v1.py`（ds007857 の取得）
  - `test_ext2_analysis_v1.py`、`ext2_synthetic_world_v1.py`（test）
  - `tags_commit.txt`：
    - tag `ext2-analysis-code-freeze-v1` → commit `a797f80a050f2c3e6fe0c77036592dcf1be61860`（tag object `ccad6930b77960a323455c2e3e3407741c1c28d6`）
    - tag `ext2-chain-v1` → 同じ commit（tag object `cacccc514f1a18559edf27c09dde3c256e683430`）
- archive の作り方：名前の順、mtime `2026-12-08 00:00:00Z`、owner 0。

## 2. 結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161、SHA-256、証明書を要求、nonce なし | **2026-12-08 11:02:42 GMT**（20:02:42 JST）、serial `0xE984769481CE46E11B4996E0B8C82B09` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_analysis_code_freeze_v1_timestamp
openssl ts -verify -data bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この archive がこの時刻に存在したことだけである。第三者の時刻は DigiCert の 1 つだけ。
- この時刻までに、解析の code、特徴量の code、chain を実データで動かしたことはない。label と特徴量や embedding の結合も行っていない（test と rehearsal は合成の data と合成の label だけ）。
