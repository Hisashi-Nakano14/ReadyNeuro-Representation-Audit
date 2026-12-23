# CortexMAE-ReadyNeuro pretraining membership 監査

- 作成日: 2026-11-27
- 生成スクリプト: `scripts/audit_pretraining_membership.py`。自動チェック 76 件はすべて PASS で、詳細は `pretraining_membership_checks.json` にあります。
- 再実行: `cd /home/test/CortexMAE-ReadyNeuro && uv run --no-sync python scripts/audit_pretraining_membership.py`
- 使ったのは metadata だけです。raw fMRI は取得していません。取得したデータは合計 7.26 MB です（ReadyNeuro git clone 7.0 MB と HF の card / manifest / tree JSON）。

## 判定: **PARTIAL**

| 粒度 | 全 checkpoint 共通の held-out | 根拠 |
|---|---|---|
| subject（study 内の subject ID） | **YES**。b31 holdout は 980 shards / 448 studies で、公開 bucket 上は 966 shards / 439 studies。 | 6 つの training config はどれも b31 を含みません（glob の展開結果と 1520h の列挙リストで確認）。b31 の (accession, subject_dir) は、training batch b0–b30 のどの subject とも重なりません（0 件）。 |
| study | **NO**（実質的に構築不可） | 全 checkpoint で一度も使われていない study は `ds003445` の 1 つだけで、subject 1 人（listed run 6、byte 推定で約 0.9 h）です。 |
| person（study をまたいだ同一人物） | **unknown** | manifest の subject ID は study 内でしか一意でありません。`ds003465` の b31 subject `f5635rv` は HCP-YA と参加者が重なる study に属し、同じく HCP-YA と重なる training study `ds003452` に同じ人がいる可能性があります。その他の study についても、study をまたいだ同一人物かどうかは判定できません。 |

したがって、全 checkpoint 共通の held-out evaluation set は、**subject レベルの b31 holdout としてなら構築できます**。study レベルで未知（novel study）の held-out は構築できません。

**実務上の制約**: HF の 500 GB subset（672 shards）には **b31 の shard が 1 つも含まれていません**。b31 を使うには `s3://openneuro/v1/openneuro-pretrain-shards-v6-b31/` へのアクセスが必要です（aws CLI と `openneuro-public` profile。いずれも未セットアップ）。

## 1. Checkpoint と training source の対応

| checkpoint folder（Hub） | Hub MANIFEST.tsv の run 名 | training config | training URL | 対応の根拠 |
|---|---|---|---|---|
| `readyneuro-747h/seed42,43` | `on-native-b1-s42/43` | `configs/data/openneuro_747h.yaml` | `…-shards-v6/train/native`（= b0） | model card の記述「b1 … = first 1 shard batch」と glob（b0 の 1 batch）が一致。folder 名と config 名の hours も一致 |
| `readyneuro-1520h/seed42,43` | `on-native-h1604-s42/43` | `configs/data/openneuro_1520h.yaml` | 2,002 件の shard URL を列挙（うち 33 件は withdrawn study のためコメントアウト） | 「h1604 is the 1,520 h subset」。generator の `TARGET_HOURS = 1604` |
| `readyneuro-2984h/seed42,43` | `on-native-b4-s42/43` | `configs/data/openneuro_2984h.yaml` | `…v6{,-b{1..3}}` = b0–b3 | b4 = 先頭 4 batch |
| `readyneuro-5919h/seed42,43` | `on-native-b8-s42/43` | `configs/data/openneuro_5919h.yaml` | b0–b7 | b8 = 先頭 8 batch |
| `readyneuro-11837h/seed42,43` | `on-native-b16-s42/43` | `configs/data/openneuro_11837h.yaml` | b0–b15 | b16 = 先頭 16 batch |
| `readyneuro-22373h/seed42,43,44` | `on-native-s42/43/44` | `configs/data/openneuro_22373h.yaml` | b0–b30 | full corpus。b31 は validation holdout |

Hub の checkpoint 内にある `config.yaml` は `model` と `preproc` だけで、data の項目を持ちません。このため checkpoint と corpus の対応は、**Hub の `MANIFEST.tsv`（run 名）、model card の記述、repo の `configs/data/` の 3 つを突き合わせて推定したもの**です。学習時の `logs/<run>/config.yaml` は公開されていないので、直接は確認できません。

## 2. Nested 構造の検証（実データのリストによる）

- shard、subject、study の 3 粒度すべてで 747h ⊂ 1520h ⊂ 2984h ⊂ 5919h ⊂ 11837h ⊂ 22373h が成り立ちます（各粒度で包含されない要素は 0 件）。
- 1520h は **b0 全 972、b1 全 970、b2 のうち 60/980** からなります。repo の `make_openneuro_hours_urls.py` のロジックを manifest に対して再実行すると、yaml のリスト 2,002 件と**順序まで完全一致**しました（yaml ファイルには書き込んでいません）。
  - 当初は「b0 と b1 だけ」と想定していましたが誤りで、チェックが FAIL したため上記の事実に合わせて修正しました。
- 6 つの config のヘッダーに書かれた数値（shard、subject、study、公開 shard、公開 study）は、すべて manifest から再計算した値と一致します。b31 の数値（980 / 448、公開 966 / 439）も一致します。

## 3. Checkpoint ごとの構成

数値は論文の corpus（withdrawn study を含む）に基づきます。hours の claimed は config に書かれた sidecar 実測値で、manifest からは検証できません。byte 推定は `bytes / 183000 / 3600` で、generator の注記どおり高めに出ます。

| checkpoint | hours（claimed / byte 推定） | studies | shards | subjects | batches | 公開 shards / studies | withdrawn shards | listed runs |
|---|---|---:|---:|---:|---|---|---:|---:|
| 747h | 747 / 790.7 | 459 | 972 | 972 | b0 | 952 / 447 | 20 | 5,764 |
| 1520h | 1,520 / 1,605.2 | 604 | 2,002 | 2,002 | b0, b1, b2 の一部 | 1,969 / 588 | 33 | 11,707 |
| 2984h | 2,984 / 3,147.6 | 708 | 3,890 | 3,890 | b0–b3 | 3,817 / 691 | 73 | 23,075 |
| 5919h | 5,919 / 6,241.9 | 762 | 7,801 | 7,801 | b0–b7 | 7,658 / 743 | 143 | 45,947 |
| 11837h | 11,837 / 12,476.9 | 800 | 15,592 | 15,578 | b0–b15 | 15,324 / 779 | 268 | 91,883 |
| 22373h | 22,373 / 23,616.5 | 837 | 29,740 | 29,678 | b0–b30 | 29,256 / 816 | 484 | 173,975 |
| （b31 holdout） | — | 448 | 980 | 980 | b31 | 966 / 439 | 14 | 5,855 |

OpenNeuro の dataset ID、subject ID、run ID は 1 行ずつファイルに出力しています。

- `pretraining_membership_audit.csv`: shard 単位で 30,720 行。列は `accession`、`subject_dir`、`run_labels_listed`、`train_<scale>`、各種の first-seen 情報、群、根拠です。
- `pretraining_membership_runs.csv.gz`: run 単位で 179,830 行。OpenNeuro 上の元 URI と `tr_acq` を含みます。
- `pretraining_membership_studies.csv`: study 単位で 838 行。scale ごとの training shard 数と b31 の shard 数を持ちます。

## 4–5. 3 群への分類

subject 単位（shard 行に付与。同じ subject が 2 batch にまたがる 62 件は和集合で判定）:

| 群 | shards | 内訳 |
|---|---:|---|
| never_seen（b31） | 980 | 公開 966。license が CC0/PDDL/pd のもの 933 |
| seen_only_at_larger_scales | 28,768 | 初めて使われる scale: 1520h 1,030 / 2984h 1,888 / 5919h 3,911 / 11837h 7,791 / 22373h 14,148 |
| seen_at_all_scales（b0） | 972 | 747h 以上のすべてで使用 |

study 単位: never_seen 1（`ds003445`）、seen_only_at_larger_scales 378、seen_at_all_scales 459。

**b31 subject を、その study がどの scale から使われているかで分ける**と（公開分）:

| b31 subject の study 群 | 公開 shards / studies | 評価 overlap を除いた数 | listed runs | byte 推定時間 |
|---|---|---|---:|---:|
| study は全 scale で既出（747h から） | 762 / 297 | 759 / 294 | 4,555 | 608 h |
| study は大きい scale でのみ既出 | 203 / 141 | 203 / 141 | 1,194 | 173 h |
| study も未使用（`ds003445`） | 1 / 1 | 1 / 1 | 6 | 0.9 h |

前者の 762 shards（297 studies）は、**subject はどの checkpoint も見ておらず、study はどの checkpoint も見ている**集合です。scale によって露出条件が変わらないので、全 checkpoint を同じ土俵で比べる held-out の第一候補になります。後者の 203 shards は、scale によって「study が未知か既知か」が変わるため、比較には交絡が入ります。

b31 のうち評価ベンチマークと重なる study に属するもの: `ds000244__12`、`ds002685__08`（HCP task21 と stimulus が重複）、`ds003465__f5635rv`（HCP-YA と subject が重複）。

## 6. Pilot に使った入力の membership

| 対象 | 747h | 1520h | 2984h | 5919h | 11837h | 22373h | 根拠 |
|---|---|---|---|---|---|---|---|
| shard `ds004604__022`（batch b1） | **no** | yes | yes | yes | yes | yes | b1 は 747h の glob（b0）に含まれない。1520h には列挙あり（`openneuro_1520h.yaml` 1914 行目）。2984h 以上は b1 を含む glob |
| run `ds004604__022__func_gas_0` | no | yes | yes | yes | yes | yes | manifest の listed run はこの 1 本だけ。pilot で実際に読み込み、保存されていることを確認済み |
| study `ds004604` | yes（b0 に 1 shard） | yes（3） | yes（6） | yes（11） | yes（21） | yes（40） | `pretraining_membership_studies.csv` |

- HF のコピー（pilot で使用、76,738,560 B）は manifest の `bytes` と完全に一致しています。HF subset の 672 shards はすべてこの条件を満たします。
- **pilot の embedding（747h/seed42）は「subject は未学習、study は既学習」の条件**にあたります。他の 5 scale ではこの subject 自体が training data に含まれます。

## 7. 判定できず unknown として残した点

1. **「リストに載っている」ことと「実際に使われた」ことは別です。** loader は shard を一様に復元抽出し、選んだ subject の全 clip を出力します（`PretrainData._sample_segment`）。200k step × 128 clip に対する corpus 1 周あたりの clip 数から計算すると、期待周回数は 747h で 152、1520h で 75、2984h で 38、5919h で 19、11837h で 9.6、22373h で 5.1 です。Poisson 近似で一度も抽出されない shard の期待数は、22373h で約 184、11837h で約 1、それ以下の scale では約 0 になります。
   - これは現行コードを前提にしたモデル推定で、membership の判定ではありません。
   - 実際に抽出された shard は、学習時の dataloader の状態がないと再構成できません。
   - `export_encoder.py` には「earlier research code」という記述があり、論文の学習に使ったコードが現行コードと同一かどうかも unknown です。
2. **loader による除外**: cortical patch が 128 未満（96 + 32）の subject は `sample_subject` でスキップされます。該当する shard は shard 本体（bundle）を読まないと分からないため、unknown です。
3. **run が保存されたか**: finalizer は listed run のうち 1,361 本を落としています。どの run が残ったかは shard の member 名を見ないと分からないため、run 単位の membership は「listed」としてのみ記録しています（pilot の run だけは保存を確認済み）。
4. **公開 bucket の実際の中身**は確認していません（aws CLI がないため）。「withdrawn でなければ公開されている」は manifest からの期待であり、未検証です。
5. **study をまたいだ同一人物**かどうか（上記）。
6. b31 は学習中の validation loss の監視（`val/openneuro_heldout`）に使われました。勾配には使われておらず、公開 checkpoint は固定の step 200000 なので、checkpoint の選択にも使われていません。ただし、論文の recipe（ハイパーパラメータ）の決定に b31 の loss が使われたかどうかは unknown です。

## 使用したソース

| ソース | 場所 / URL | 版 / hash |
|---|---|---|
| CortexMAE-ReadyNeuro repo | `/home/test/CortexMAE-ReadyNeuro` | git `822468e6f9d60a7e41f0d20629fc8a59eee2b85a`（今回は `scripts/` に 2 ファイルと `artifacts/` を新規追加、いずれも untracked。既存ファイルは変更なし） |
| training configs | `configs/data/openneuro_{747h,1520h,2984h,5919h,11837h,22373h}.yaml` | sha256 は `pretraining_membership_checks.json` に記録 |
| 1520h generator | `configs/data/make_openneuro_hours_urls.py` | 関数を import して再実行のみ（ファイル出力なし） |
| ReadyNeuro repo（clone のみで、コードは実行していない） | https://github.com/SophontAI/ReadyNeuro → `/data1/test/readyneuro/sources/ReadyNeuro` | git `23ddb7754cbd902ff382baeac67f09e6c8b9d4e8`。`manifests/` は tag v0.1.0（`eval` extra で pin されている版）と同一 |
| shard manifest | `manifests/openneuro_rebuild_manifest.jsonl.gz` | sha256 `97885d0cc2cdf9115d8d9727a5232b35af7d5a73539edcaea0db696289664828`、`_meta.generated` 2026-08-17、30,720 records |
| study manifest | `manifests/corpus_manifest.tsv` | sha256 `b78f12418fa1d26600e317734391997833fcc49d6e750c2b95eeacf425b83963`、838 rows |
| Hub model card、MANIFEST.tsv、file tree | `https://huggingface.co/medarc/CortexMAE-ReadyNeuro/raw/42a31cfb…/{README.md,MANIFEST.tsv}` → `/data1/test/readyneuro/sources/hf_model_card/` | model revision `42a31cfb053703cd5d20620699d79d6672ba14a4`（= main） |
| Hub dataset card、subset_manifest.tsv、file tree | `https://huggingface.co/datasets/medarc/ReadyNeuro/raw/3f56867e…/…` → `/data1/test/readyneuro/sources/hf_dataset/` | dataset revision `3f56867e2d42107dfa4dda99f4cb4a91be6d9712` |

## 成果物一覧（`artifacts/`）

- `pretraining_membership_audit.csv`: shard 単位の membership と根拠
- `pretraining_membership_runs.csv.gz`: run 単位（membership は shard から継承）
- `pretraining_membership_studies.csv`: study 単位
- `pretraining_membership_checks.json`: 76 件のチェック結果、集計値、ソース一覧
- `pretraining_membership_summary.md`: 本書
