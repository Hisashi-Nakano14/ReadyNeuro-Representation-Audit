# ext1 事前登録の時刻の証明 v1

- 作成日: 2026-12-01
- **検証の結果: 2 つの RFC 3161 時刻認証の両方で `Verification: OK`。**（B の抽出の guard が参照する記録です）
- 外に送ったのは archive の sha256（32 byte）だけです。文書の中身は送っていません。

## 1. 証明の対象（archive）

- `artifacts/ext1_prereg_timestamp/ext1_prereg_bundle_v1.tar`
- **sha256: `1524e9681f18577124fcf7296f63d470af2c9cbbe40e9bc03795ac686cd8c1e7`**
- 中身（`bundle/`。各 file の sha256 は `bundle_files_sha256.txt`）:
  - `ext1_prereg_plan_v1.md`（`f6704602…02b0`）、`ext1_prereg_plan_v1.yaml`（`b73051b7…af34`）。tag `ext1-prereg-freeze-v1` の commit の版と同一（`git diff` で差なし）
  - `CC_instruction_ext1_prereg_and_acquisition_prep_v1.md`（指示書の写し、`9aa66ab1…ad10`）
  - `ext1_acquisition_decision_v1.md`（R3 の不合格と、すべての run を取得する判断の記録）
  - `ext1-prereg-freeze-v1_commit.txt`（tag が指す commit `63447328555b0eed56fd7b756c6c527cc0b9bf72`）
  - `tags_and_commits.txt`（取得の時点のすべての tag と commit）
- archive は、名前の順、mtime `2026-12-01 00:00:00Z`、owner 0 に固定して作りました（`tar --sort=name --mtime=… --owner=0 --group=0 --numeric-owner`）。

## 2. 使ったサービスと結果

| サービス | 方式 | 取得した時刻（認証局の時刻） | 応答の file | 検証 |
|---|---|---|---|---|
| DigiCert（`http://timestamp.digicert.com`） | RFC 3161（SHA-256、証明書を要求、nonce なし） | **2026-12-01 07:02:19 GMT**（16:02:19 JST）、serial `0xD27EF1E494410E17E1AA66D69F64EC42` | `digicert_response.tsr` | **OK**（DigiCert Trusted Root G4 までの chain。token の中の証明書: `digicert_certs_in_token.pem`、使った CA の束: `system_ca_bundle_used.pem`） |
| FreeTSA（`https://freetsa.org/tsr`） | RFC 3161（同じ request） | **2026-12-01 07:02:19 GMT**、serial `0x0AEB19A9` | `freetsa_response.tsr` | **OK**（`freetsa_cacert.pem` と `freetsa_tsa.crt`。FreeTSA の公開の頁から取得） |

- request: `request.tsq`。すべての file の sha256: `timestamp_files_sha256.txt`。置き場所: `artifacts/ext1_prereg_timestamp/`。
- OpenTimestamps は使いませんでした（RFC 3161 で 2 つ成功したため。OpenTimestamps の証明は bitcoin の承認まで数時間かかり、その場では検証が完了しないため）。

## 3. 検証の手順（誰でも再現できる）

```
cd artifacts/ext1_prereg_timestamp
sha256sum ext1_prereg_bundle_v1.tar        # 1524e968…c1e7
openssl ts -reply -in digicert_response.tsr -text        # Status: Granted、Time stamp、Message data（= 上の sha256）
openssl ts -verify -data ext1_prereg_bundle_v1.tar -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
openssl ts -verify -data ext1_prereg_bundle_v1.tar -in freetsa_response.tsr -CAfile freetsa_cacert.pem -untrusted freetsa_tsa.crt
```

2026-12-01 に、取得の直後と、証明書を保存した後の 2 回、どちらも `Verification: OK` でした（OpenSSL 3.0.13）。

## 4. 限界

- この証明が示すのは、**この sha256 を持つ文書が、その時刻（2026-12-01 07:02:19 GMT）に存在した**ことです。文書が公開されていたことは示しません。公開の登録サイトへの登録は、本人が別に判断します。
- 証明の時刻は、事前登録の tag（`ext1-prereg-freeze-v1`、commit の時刻は 2026-12-01 15:27:09 JST）の後で、ext1 の embedding の抽出の前です。新しい study の画像の取得は、すでに始まっています（raw の directory の作成は 2026-12-01 15:49 JST。抽出はまだ）。
