# b31 task-control audit（raw fMRI 取得前の最後の metadata 監査）

- 作成日: 2026-11-27
- 生成スクリプト: `scripts/b31_task_control_audit.py`。チェック 5 件はすべて PASS で、`b31_task_control_checks.json` に記録しています。
- 再実行: `uv run --no-sync python scripts/b31_task_control_audit.py`（cache から集計）。sidecar の再取得には `--fetch` を付けます。
- 前提: b31 は **subject-disjoint, study-overlapping holdout** として扱い、OOD とは呼びません。
- 前回までの成果物 9 ファイルは、実行の前後で sha256 が同一であることを確認しました（`protected_sha256`）。
- raw fMRI の取得、S3 の profile 設定、embedding の抽出、inference は、いずれも行っていません。

## 判定: `TASK-CONTROLLED PILOT = PARTIAL`

| 優先度 | 成立するか | 内容 |
|---|---|---|
| A. rest、study あたり ≥10 subjects | **成立（5 study）** | ds004169, ds004856, ds006148, ds007286, ds007522。chance は 20% です。 |
| B. rest、study あたり ≥5 subjects | **成立（22 study）** | AHDC の 2 accession を除いた数です（§5）。chance は 4.55% です。 |
| C. rest 以外の同一 task label | **不十分** | 3 study 以上が ≥5 subjects を持つ label は `nback` だけです（4 study。うち 2 つは AHDC の兄弟）。paradigm が同一かは unknown です。 |
| D. task を揃えない 35 study | primary にしない | A と B が成立するためです。 |

PARTIAL とした理由は次の 3 点です。task は label の上では揃えられますが、**「同じ resting-state 条件か」は metadata では確認できません**。

1. 開眼・閉眼・固視の条件が sidecar に書かれているのは、22 study 中 1 study（ds000221、「eyes open」）だけです。
2. B の 22 study は、元の TR が 12 通り（0.66–3 s）あり、vendor も Siemens / Philips / GE が混在しています。
3. 複数 session の study があり、session 名に介入を示唆するものがあります（例: ds005405 の `ses-bhb` / `ses-glc`。意味は未確認）。

## 1. Task 分布（35 study）

全行は `b31_task_control_audit.csv` にあります（public な b31 study × task label の 1,034 行。sidecar の情報は 35 study 分のみ）。

- task label は、BIDS filename の `task-<label>` と ReadyNeuro の internal run label の双方を保持しています。b31 の全 run で両者は一致しました。
- `TaskName` は sidecar から取得しました（run レベルの JSON を優先し、なければ dataset レベルの `task-<label>_bold.json` を使用）。b31 の 1,775 run すべてで sidecar が見つかりました。
- TaskName が label と異なるのは ds006148 の 1 件だけです（label `rest`、TaskName `rfMRI_Harm_InvPE-Off/On`）。HCP 式の resting fMRI の略称なので、rest として一致扱いにしています。
- TR は manifest の `tr_acq` と sidecar の `RepetitionTime` で食い違いがありませんでした。
- 列: study、study の b31 subject 数、task label、TaskName、その task を持つ subject 数、run 数、TR（manifest と sidecar）、scanner、開眼・閉眼・固視の記載、sidecar の取得元、同じ label を持つ study 数、paradigm の同一性の判定。

## 2. Resting-state cohort

**同義語の統合ルール**（小文字にした BIDS task label に正規表現を適用）:

| 区分 | ルール | 今回見つかった label | 統合するか |
|---|---|---|---|
| `rest_plain` | `^(bold)?rest(ing)?(state)?(\d+|ap|pa)?$` | rest, resting, restingstate, rest1–4, restAP, restPA, boldrest1/2 | 統合する |
| `rest_eyes_open` / `rest_eyes_closed` | `^rest(ing)?(state)?eyes(open|closed)$` | resteyesopen, resteyesclosed | 統合する（条件は列で区別） |
| `rest_modified` | `^rest(pre|post|awake|light|deep|recovery)$` | restpre/post（介入の前後）、restawake/light/deep/recovery（鎮静の深さ） | **統合しない** |
| `not_rest` | 上記以外 | `restaurative` など、似ているが別のもの | — |

study 別の集計は `b31_task_control_cohorts.csv` にあります（public な b31 study すべて）。

| b31 で rest run を持つ subject 数（全 scale、open license、評価 overlap なし） | study 数 | AHDC の 2 accession を除いた数 |
|---|---:|---:|
| ≥2 | 65 | 63 |
| ≥3 | 45 | 43 |
| **≥5** | **24** | **22** |
| **≥10** | **5** | **5** |
| ≥20 | 2 | 2 |

- ≥5 の study は、すべて前回の 35 study に含まれます（rest subject 数は b31 subject 数を超えないため）。
- B の 22 study の rest TR: 2 s が 9 study、3 s が 3 study、それ以外は 1 study ずつ（2.5 / 1.4 / 0.75 / 2.1 / 1.65 と 1.85 / 0.8 / 0.802 / 1.008 / 1 / 0.662）です。
- subject あたりの rest run は、15 study で最小 1 本です。
- run の長さ（frame 数）は manifest にないので、clip 数は未確定です。

## 3. Rest 以外で複数 study に共通する task

`b31_task_control_checks.json` の `shared_labels` に全件があります。名前が同じというだけなので、すべて「same label, paradigm unknown」としています。

| label | b31 にある study 数 | ≥5 subjects の study（全 scale） |
|---|---:|---|
| nback | 7 | ds004169 (32), ds007286 (18), ds005896 (9), ds005901 (6)。AHDC を除くと 2 |
| stopsignal | 5 | ds000030 (5), ds002790 (5) |
| mid / face / qreact | 5 / 3 / 2 | AHDC の 2 accession のみ |
| faces | 4 | ds000201 (9), ds002785 (8) |
| emomatching, workingmemory | 2 | AOMIC の 2 accession のみ |

`nback` と `nbk`（ds005270）のように表記が違うものは統合していません。いずれの task も、条件 C を満たす study 数に届きません。

## 4. Task-controlled pilot の候補

| cohort | study 数 × subject 数 | chance | TR | 取得量の見積もり（shard 全体、manifest bytes） |
|---|---|---:|---|---|
| A: rest ≥10 | 5 × 10 = 50 | 20.0% | 2.1 / 2 / 2 / 1.008 / 1 | 29–36 GB |
| **B: rest ≥5（推奨 primary）** | **22 × 5 = 110** | **4.55%** | 12 通り | 54–68 GB |
| B-TR2: rest ≥5 かつ TR = 2 s | 9 × 5 = 45 | 11.1% | すべて 2 s | 16–22 GB |

取得量に幅があるのは、どの subject を選ぶかで変わるためです。rest run だけを取り出して取得することはできず、shard（subject）単位で取得する必要があります。

## 5. Sibling study の確認（metadata で確認できた範囲）

| 対象 | 同じ collection か | 同じ scanner か | 同じ参加者か | 扱い |
|---|---|---|---|---|
| ds005896 / ds005901 | **確認済み**: dataset_description の Name、Authors、Funding と README が同一（AHDC study） | **確認済み**: run sidecar の InstitutionName（CCBBI）と DeviceSerialNumber（167002）が同一 | **同一コホートは確認済み。個人の重複は可能性が高いが照合できない**（下記） | **2 つとも primary から除外** |
| ds002785 / ds002790 | **確認済み**: 2 つの README とも「part of AOMIC」と記載、著者が同一（AOMIC-PIOP1 / PIOP2） | unknown（いずれも Philips。model、station、serial は記載なし） | unknown。重複を示す証拠はない（同じ label の人の性別一致は 65/143 = 45% で、無関係な場合の期待値 51% と同程度） | 2 つとも残し、flag を付ける。2 つを 1 クラスに統合する版と、ds002790 を除く版を感度分析にする |

AHDC で個人の重複を照合できない理由:

- README には「wave 6 で撮像された 120 人のうち 110 人は wave 3 でも撮像」とあり、各 accession の参加者数（262 人 / 120 人）は wave 3 / wave 6 の人数とほぼ一致します。ただし、どちらの accession がどの wave かは書かれていません。
- 同じ subject label の 113 人で性別が一致するのは 58 人で、無関係な場合の期待値 50.7% と同程度でした。身長も 3 cm 以内に収まるのは 19/114 人だけです。つまり label は同じ人物を指していません。
- 両 accession とも training に含まれるので、一方の b31 subject が、もう一方の training に別の label で入っている可能性を否定できません。person レベルの holdout が成り立たないため、両方を除外しました。
- b31 の label が相手 accession の training と重なる例: ds005901 の b31 に 4 件、ds005896 の b31 に 2 件。AOMIC は ds002785 に 6 件、ds002790 に 5 件ですが、前述のとおり label の一致は同一人物を意味しません。

35 study すべてについても系統的に確認しました（dataset Name が同じ、または著者が 2 人以上重複）。上の 2 組に加えて次が見つかりました。

- AOMIC-ID1000（ds003097）が PIOP1/2 と同じ著者
- ds001894 / ds003604: Booth lab による小児の縦断言語研究 2 つ。参加者の重複は unknown です。

これらは rest cohort（B）には入っていません。cohort D を使う場合は対処が必要です。

## 6. 推奨 pilot 設計（提案。実行はしない）

- **使用する task**: resting-state のみです（`rest_plain`、`rest_eyes_open`、`rest_eyes_closed`。`rest_modified` は使わない）。
  - **subject ごとに、最初に listed された session の rest run だけ**を使うことを事前に登録します。ds000201、ds005405、ds004856 などは session ごとに条件が異なる可能性があるためです。全 session を使う版は感度分析にします。
- **推奨 study 数**: primary は B の **22 study**。
  - ご指定の優先順位では A（5 study × 10 人）が先です。しかし 5 クラスの study decoding は ceiling に張り付きやすく、scale 間の差が出にくいと考えます。そこで **B を primary、A を事前登録した secondary** にすることを提案します。どちらを primary にするかはご判断ください。
  - TR を揃えた secondary として B-TR2（9 study）も用意します。
- **study あたりの subject 数**: B は 5 人、A は 10 人。多い study からは、seed を固定した事前登録ルールで選びます。
- **5-fold の subject 単位 CV**: **可能**です。B では各 fold で各 study から 1 人をテストに回します（テスト 22 人、学習 88 人）。A では各 fold で各 study から 2 人です。
  - split の単位は必ず subject にします。同じ subject の clip や run が train と test にまたがることはありません。
  - clip を独立したサンプルとして random に split することはしません。
  - fold の割り当ては全 checkpoint で共通にします。
- **clip の扱い**: 長い run を持つ subject が結果を支配しないよう、subject あたりの clip 数に上限を設けます（上限値は download 後に frame 数を見て、評価の前に固定）。subject 単位の予測は、clip ごとの確率を subject 内で平均して出します。
- **metric**: primary は subject 単位の **balanced accuracy** と **macro-F1** です。chance は 1/K で、B は 4.55%、A は 20%、B-TR2 は 11.1% です。clip 単位の指標は参考値にとどめます。
- **747h と 22373h の両端比較**: **進められます**。
  - テスト subject と fold が両 checkpoint で同一なので、paired 比較になります。推論は subject を単位とし、study で層化した subject の bootstrap、または subject 内での checkpoint ラベルの置換検定で行います。
  - テストは 110 人なので、大きな差しか検出できない pilot と位置づけます。
  - exposure の推移（前回の監査で、全 study が 22373h まで増加し続けることを確認）は、共変量として記述します。

## unknown のまま残した点

- 開眼・閉眼・固視の条件（記載は 22 study 中 1 study のみ）、rest run の長さ、実際に保存された run（listed の数は上限）
- session 名の意味（介入か、時点か）
- AHDC の個人照合、AOMIC の scanner が同一か
- sidecar は OpenNeuro の**現時点の版**です（key に version がない）。コーパスを構築したときの snapshot と同じ内容とは限りません。
- 同一人物が他の study にも参加しているか（今回は Name と著者による簡易確認のみ）

## 取得した metadata とソース

- 公開 OpenNeuro bucket（`https://s3.amazonaws.com/openneuro.org/`）から匿名 HTTPS で取得しました。AWS の設定や認証情報は使っていません。
  - JSON / README 1,642 ファイル、6.09 MB（存在しない key への 404 が 190 件）
  - AHDC の `participants.tsv` 2 ファイル、16 KB（性別と身長の照合だけに使用）
  - 1 ファイルあたり 2 MB を上限にし、画像ファイルは一切取得していません。
  - 保存先は `/data1/test/readyneuro/sources/openneuro_sidecars/` です。
- 入力ファイル:
  - `artifacts/b31_evaluation_feasibility.csv`（読み取りのみ）
  - ReadyNeuro の `openneuro_rebuild_manifest.jsonl.gz`（sha256 `97885d0c…`）
- repo の commit は `822468e6f9d60a7e41f0d20629fc8a59eee2b85a` です。新しく追加したファイルはすべて untracked です。

## 成果物（新規）

- `artifacts/b31_task_control_audit.csv`（study × task label）
- `artifacts/b31_task_control_cohorts.csv`（study ごとの rest subject 数と TR）
- `artifacts/b31_task_control_checks.json`（チェック結果、rest ルール、cohort、sibling の証拠と判定、取得の統計、前回成果物の sha256）
- `artifacts/b31_task_control_summary.md`（本書）
- `scripts/b31_task_control_audit.py`
