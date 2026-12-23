# Dataset の license と引用の表（v1）

- 作成日: 2026-11-27
- 機械可読版: `b31_dataset_license_citation_table_v1.csv`（引用文、ReferencesAndLinks、funding を含む）
- 生成スクリプト: `scripts/b31_dataset_license_citation.py`
- 取得元: 各 study の `dataset_description.json`、`participants.*`、README、OpenNeuro の snapshot 一覧（GraphQL）、model card。いずれも 2026-11-27 時点の版で、corpus を作った時点の snapshot と同じとは限りません。

| accession | dataset の名前 | license（dataset_description / ReadyNeuro の corpus manifest） | 使った snapshot（規則による推定） | 被験者数（participants ファイル） | 謝辞・引用の指定 |
|---|---|---|---|---:|---|
| ds000030 | UCLA Consortium for Neuropsychiatric Phenomics LA5c Study | CC0 / CC0 | 1.0.0 | 272 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds000201 | The Stockholm Sleepy Brain Study: Effects of Sleep Deprivati | CC0 / CC0 | 1.0.3 | 86 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds000221 | MPI-Leipzig_Mind-Brain-Body | CC0 / CC0 | 1.0.0 | 318 | HowToAcknowledge あり / ReferencesAndLinks なし |
| ds002785 | AOMIC-PIOP1 | CC0 / CC0 | 2.0.0 | 216 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds002790 | AOMIC-PIOP2 | CC0 / CC0 | 2.0.0 | 226 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds002843 | Cognitive Training | CC0 / CC0 | 1.0.1 | 166 | HowToAcknowledge なし / ReferencesAndLinks あり |
| ds003346 | SUDMEX_CONN: The Mexican dataset of cocaine use disorder pat | CC0 / CC0 | 1.1.3 | 145 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds003592 | Neurocognitive aging data release with behavioral, structura | CC0 / CC0 | 1.0.13 | 301 | HowToAcknowledge なし / ReferencesAndLinks なし |
| ds004169 | Queensland Twin IMaging (QTIM) | CC0 / CC0 | 1.0.7 **（曖昧）** | 1202 | HowToAcknowledge あり / ReferencesAndLinks なし |
| ds004718 | Le Petit Prince Hong Kong: Naturalistic fMRI and EEG dataset | CC0 / CC0 | 1.1.2 | 52 | HowToAcknowledge なし / ReferencesAndLinks なし |
| ds004856 | The Dallas Lifespan Brain Study | CC0 / CC0 | 1.3.0 | 464 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds004884 | Aphasia Recovery Cohort (ARC) Dataset | CC0 / CC0 | 1.0.2 | 245 | HowToAcknowledge あり / ReferencesAndLinks なし |
| ds005237 | Transdiagnostic Connectome Project | CC0 / CC0 | 1.1.3 | 245 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds005270 | BOLD variability during cognitive control for an adult lifes | CC0 / CC0 | 1.0.0 | 158 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds005613 | NEBULA101 NeuroBehavioural Understanding of Language Aptitud | CC0 / CC0 | 1.0.1 | 101 | HowToAcknowledge なし / ReferencesAndLinks なし |
| ds005713 | A large-scale dataset of pre- and post-surgical MRI data in  | CC0 / CC0 | 2.0.2 | 172 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds006148 | The Multimodal Dataset to Investigate Task-Evoked Negative B | CC0 / CC0 | 1.0.7 | 266 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds006303 | Reduced Threat-Related Neural Efficiency: A Possible Biomark | CC0 / CC0 | 1.1.2 | 149 | HowToAcknowledge なし / ReferencesAndLinks なし |
| ds007286 | YaleNeuroConnect | CC0 / CC0 | 1.0.5 | 410 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds007522 | Precision Aging Network: Closing the Gap Between Cognitive H | CC0 / CC0 | 2.0.0 **（曖昧）** | 1143 | HowToAcknowledge あり / ReferencesAndLinks あり |
| ds008162 | Precision drawing during task fMRI in healthy adults and ind | CC0 / CC0 | 1.0.3 | 71 | HowToAcknowledge あり / ReferencesAndLinks あり |

## Model

| 項目 | 値 |
|---|---|
| weights | `medarc/CortexMAE-ReadyNeuro`、revision `42a31cfb053703cd5d20620699d79d6672ba14a4`（readyneuro-747h/seed42 と readyneuro-22373h/seed42） |
| weights の license | **CC BY-NC 4.0**（model card の front matter）。code は MIT、ReadyNeuro の corpus は CC0 1.0 |
| 引用 | liu2026scaling（*Scaling fMRI Foundation Models with Native-Space Data from Heterogeneous Public Studies*, NeurIPS 2026 Workshop、https://openreview.net/forum?id=rLMKAJCLc1）。Brainmarks を使う場合は Lane et al. 2026 も（model card の Citation の節） |

## 注意が必要な点

1. **model の weights は CC BY-NC 4.0（非商用）**です。data（CC0）と license が異なります。
2. **snapshot が曖昧な study**: ds004169 と ds007522。manifest の `sampled` から `uploaded` までの間に新しい snapshot が作られているため、どの version を使ったか確定できません（ReadyNeuro の manifest の `_meta` がこの扱いを規定しています）。
3. **ds004169（QTIM）**: README によると、OpenNeuro にない追加の変数には data transfer agreement と倫理承認が必要です（今回は使っていません）。HowToAcknowledge では Strike et al. の引用が指定されています。
4. **ds007522（PAN）**: MRI データは CC0 です。PAN Data Portal にある関連データには、別の利用条件があります（今回は使っていません）。
5. **dataset_description に HowToAcknowledge がない study**: ds002843、ds003592、ds004718、ds005613、ds006303。このうち ReferencesAndLinks もないのは ds003592、ds004718、ds005613、ds006303 です。これらの study では、引用すべき論文は metadata からは**不明**です（README にも明示的な指定は見つかりませんでした）。
6. license は 21 study すべてで CC0 でした（dataset_description と ReadyNeuro の corpus manifest で一致）。
7. 被験者数は、現時点の participants ファイルの行数です。ds005713 は xlsx から数えました。snapshot によって変わる可能性があります。
