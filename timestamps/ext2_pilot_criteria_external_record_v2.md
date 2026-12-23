# EXT2 pilot 判定基準 v2 の時刻の証明

- 作成日:2026-12-08(CC)。指示書 `CC_instruction_ext2_pilot_prelaunch_fix_v1.md` の D2-3。
- 方法は v1(`ext2_pilot_criteria_external_record_v1.md`)と同じ。
- **結果:DigiCert の RFC 3161 時刻認証を 1 回目で取得し、`Verification: OK`。**
- 外に送ったのは archive の sha256(32 byte)だけ。

## 1. 証明の対象

- archive:`artifacts/ext2_pilot_criteria_v2_timestamp/ext2_pilot_criteria_bundle_v2.tar`
- **sha256:`dca8bf8ac9a3101c37b6b83a1c63695d34745b3e643a299da7ffe5795df6ee3d`**
- 中身は `bundle/`。各 file の sha256 は `bundle_files_sha256.txt` にある。
  - `ext2_pilot_criteria_v2.md`
  - `ext2_pilot_metric_definitions_v2.md`
  - `CC_instruction_ext2_pilot_prelaunch_fix_v1.md`
  - `tags_commit.txt`(tag `ext2-pilot-criteria-v2` → commit `0e3f593f4ebd38aef5bdf2ca0f0613b6b05dc9bd`)
- archive の作り方:名前の順に並べ、mtime を `2026-12-08 00:00:00Z`、owner を 0 に固定した。

## 2. 結果

| サービス | 方式 | 取得した時刻 | 検証 |
|---|---|---|---|
| DigiCert(`http://timestamp.digicert.com`) | RFC 3161。SHA-256、証明書を要求、nonce なし | **2026-12-08 03:51:05 GMT**(12:51:05 JST)。serial `0x7717F5B81810067865D924A9D3485297` | **OK** |

## 3. 検証の手順

```
cd artifacts/ext2_pilot_criteria_v2_timestamp
openssl ts -verify -data ext2_pilot_criteria_bundle_v2.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

## 4. 限界

- 示すのは、この archive がこの時刻に存在したことだけである。
- 第三者の時刻は DigiCert の 1 つだけである。
- pilot はこの時刻にはまだ起動していない(`/data1/test/readyneuro/ext2/pilot_v1/` と `pilot_v2/` はどちらも存在しない)。
