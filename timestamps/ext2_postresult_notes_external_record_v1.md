# EXT2 結果後の覚え書き v1 の時刻の証明

- 作成日：2026-12-21（CC）。指示書 `CC_instruction_ext2_paper_bundle_v1.md` の第 2 部。
- 方法は、これまでの外部の記録（`ext2_ds007857_results_external_record_v1.md` など）と同じ。FreeTSA は使っていない。
- **結果：DigiCert の RFC 3161 時刻認証を 1 回目で取得した。`Verification: OK`。**
- 外に送ったのは、archive の sha256（32 byte）だけ。

## 1. 証明の対象

- archive：`artifacts/ext2_postresult_notes_timestamp/bundle_v1.tar`
- **sha256：`2c67087da2105dcc1852e03bfe960672f8f4e1ed18a36c3192b371235f350d35`**
- 中身は `bundle/` の 3 個（各 sha256 は `bundle_files_sha256.txt`）。
  - `ext2_postresult_notes_v1.md`（覚え書き。指示書の付録 A の文面のまま）
  - `ext2_ds007857_geo_dense_check_v1.md`（第 1 部の確認）
  - `tags_commit.txt`：tag `ext2-postresult-notes-v1` → commit `5cd3fcdf30e3333c1659dd0b59c1e03429c08fda`（tag object `2ab2ba1048759260dfd8bdad4203cd48155a94be`）
- archive の作り方：名前の順、mtime `2026-12-21 00:00:00Z`、owner 0。

## 2. 結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161、SHA-256、証明書を要求、nonce なし | **2026-12-20 23:12:35 GMT**（2026-12-21 08:12:35 JST）、serial `0xAC6F876964E94B263C966AF58B2C6606` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_postresult_notes_timestamp
openssl ts -verify -data bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この archive がこの時刻に存在したことだけである。第三者の時刻は DigiCert の 1 つだけ。
- 覚え書きは、主解析と ds007857 の結果を見た後に書かれた（覚え書きの冒頭のとおり）。事前の計画ではない。
