# ReadyNeuro-Representation-Audit

Version 1.0.2. Archived on Zenodo: https://doi.org/10.5281/zenodo.25555119

Code, fixed plans, time stamps, aggregate results and the record of deviations for the article

> Nakano, H. *Differential sensitivity of sex and study decoding to affine registration in a native-space fMRI foundation model: a paired audit across 13 checkpoints.* Manuscript in preparation.

The study is an independent audit of [CortexMAE-ReadyNeuro](https://huggingface.co/medarc/CortexMAE-ReadyNeuro) (Liu et al., 2026). It is not affiliated with the developers of the model.

## What was done

The inputs of 648 participants from nine OpenNeuro studies, none of which is listed in the pretraining corpus of the model, were prepared twice: with the rigid registration of the released pipeline and with an affine registration of the T1-weighted image to the template. All other steps were the same. Sex and study of origin were decoded from the frozen embeddings of 13 checkpoints and from features computed from the model input alone. The main results are in `results/ext2_results/ext2_results_v1_public.json`.

## Names used in the files

| Name in the files | Name in the article |
|---|---|
| `b31` | exploratory stage (105 participants, 21 studies of the corpus) |
| `ext1` | rigid-level analysis (preregistered) |
| `EXT2`, `ext2` | paired analysis (rigid and affine) |
| `ds007857` | external dataset |
| `R` / `A` | rigid / affine level |
| `EMB` | pretrained embedding, 13 checkpoints |
| `GEO` | patch geometry, 7 features |
| `D2` | input statistics, 18 features |
| `Q1` | coordinates (absolute, normalized) |
| `DENSE`, `DENSE-OCC`, `DENSE-INT` | dense grid, occupancy, intensity |
| `SCALE1`, `SCALE3` | log determinant, three log singular values |
| `RAND` | random-init encoders |
| `HCPYA` | HCP-YA models of the same release |

## Contents

| Folder | Content |
|---|---|
| `plans/`, `plans_en/` | Preregistration, processing and analysis plans, amendments, criteria (Japanese originals); English translations of the four central documents |
| `timestamps/` | RFC 3161 time stamps of the fixed plans, code and results, with 14 of the 16 archives they refer to |
| `code/`, `configs/` | Scripts for acquisition, selection, extraction, features and analysis; tests on synthetic data |
| `preprocessing_patch/` | The change to the ReadyNeuro preprocessing code that adds the affine level |
| `results/` | Aggregate result records |
| `records/` | Reports, logs and run records |
| `deviations/` | Record of deviations, corrections, reruns and incidents (Japanese index and English version) |
| `instructions/` | Instructions given to the AI coding agent (Japanese originals, unedited) |
| `datasets/` | OpenNeuro accession numbers, snapshot versions and DOIs; lists of the downloaded files with MD5 checksums |
| `checkpoints/` | Repository, revision and SHA-256 of every checkpoint used |
| `environment/`, `how_made/` | Software environment and launch commands |
| `restore_layout.py` | Copies the files to the paths they had in the working repository |
| `PROVENANCE.tsv` | Source, commit or tag, SHA-256 and licence of every file except itself and `MANIFEST.sha256` |
| `EXCLUDED.tsv` | Files left out of this release or changed for it, with the SHA-256 of the originals |
| `MANIFEST.sha256` | SHA-256 of every file except itself |

Most documents are in Japanese, because the study was conducted in Japanese. File names, code, keys of the result files and tables are in English.

## What is not included

- Model weights. They are available from the developers under CC BY-NC 4.0.
- MRI data. They are available from OpenNeuro; all datasets used in the analyses are listed there under CC0.
- Participant-level embeddings, input-derived features, predictions and labels of the study cohorts.

A full re-analysis therefore requires downloading the data and the weights and repeating the preprocessing and the model inference. See `REPRODUCE.md`, which also states what has to be adapted.

### Files changed for this release

Some originals contain participant-level values next to aggregate results. For these, a copy without the participant-level part is given under a name that ends in `_public`:

- `results/ext2_results/ext2_results_v1_public.json`: the main result file without one list of 648 counts (`secondary/S6/Q1_patches_out_of_abs_range_A`). Every other key and value is that of the original.
- `results/ext2_feasibility_report_v1_public.json` and `records/ext2_feasibility/dense_baseline_timing_v1_public.json`: without the number of brain voxels of three participants of a timing test.
- `records/b31_decodability_13ckpt_results_summary_v1_public.md`, `records/b31_posthoc_q4_supplement_v1_public.md` and `records/b31_posthoc_set2_results_v1_public.md`: reports of the exploratory stage without three passages that listed results of single participants. The counts and tests are unchanged.
- `results/ext1_pipeline_pilot_result_v1_public.json` and `records/ext1_pipeline_pilot_result_v1_public.md`: without the identifiers of eight participants outside the pilot, who had been named as the most similar other participant of the same study. The similarity values are unchanged.

`EXCLUDED.tsv` gives the SHA-256 of each original. The originals are kept by the author. Other people cannot compare the public copies with them.

### Participants

- Several files contain participant identifiers. They are the public identifiers of OpenNeuro. No file links an identifier to sex, age or a prediction. In some datasets the identifiers themselves contain a group code chosen by the original study (for example `YA` and `OA` in ds008765); these codes were not used as variables in the reported analyses.
- By decision of the author, technical measures of the pilot participants are included with identifiers, as an exception to the rule above, because the pilots were judged on them. They cover the nine participants of the affine pilot (one per study: determinant, brain volume, coverage, Dice coefficient, patch counts, and mean and standard deviation of the patch coordinates; the article reports part of them in Online Resource 1) and the five participants of the first pilot (comparison of the released and the rebuilt input, and similarity of their embeddings). The files are `results/ext2_pilot_report_v1.json`, `records/ext2_pilot_report_v1.md`, `records/data1/ext2/pilot_v2/`, `results/ext1_pipeline_pilot_result_v1_public.json`, `records/ext1_pipeline_pilot*` and `records/ext1_run_independence_check_v1.*`.
- By a second decision of the author, one further value is included: the report on the study that failed preprocessing (`records/ext1_ds008942_preprocess_failure_v1.md`, also in the time-stamped archive of the third version of the rigid-level code) quotes the error message of one participant, which contains the coverage value. Without this exception the archive could not be published.
- The verification records of the extraction list participants with the difference between two extractions. All differences are zero.

### Paths and personal remarks

The scripts, records and instructions are unedited. They therefore contain the paths of the original computer, the names of its account and of the machine, and in some instructions remarks on when the author was present. The same text is part of the time-stamped archives, and changing it would have made them unverifiable. The files were searched for passwords, keys and access tokens, and none was found.

## Verifying the files

```
sha256sum -c MANIFEST.sha256
```

Time stamps, for example that of the analysis plan of the paired analysis:

```
cd timestamps/ext2_analysis_plan_v3_timestamp
openssl ts -verify -data ext2_analysis_plan_v3_bundle_v1.tar \
  -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

`timestamps/README.tsv` lists all 16 time stamps. For 14 of them the time-stamped archive is included, so that its content can be checked against the time stamp. The archives of the results of the rigid-level analysis (`ext1_results_timestamp`) and of the paired analysis (`ext2_results_timestamp`) contain participant-level values and are not included. For these two, only the recorded SHA-256 can be checked:

```
cd timestamps/ext2_results_timestamp
openssl ts -verify -digest b8373b28766c7201212c9bf05396e335a17f91b19063df17e378ebd0a1ee1863 \
  -in digicert_response.tsr -CAfile system_ca_bundle_used.pem
```

This shows that an archive with this SHA-256 existed at the time given. It does not show what the archive contains. A time stamp in general shows that an archive existed at a given time; it does not show that results were unseen.

## Use of AI tools

The code was written and run by an AI coding agent (Claude Code, Anthropic) under the direction of the author. Claude (Anthropic) assisted with plans, instructions and documents, and ChatGPT (OpenAI) was used as a second reviewer and for the literature search. The abbreviations in the documents are `CC` (Claude Code), `F` (Claude in the chat interface) and `A` or `GPT` (ChatGPT); `本人` is the author. The instructions, the design decisions of the coding agent (`records/*_cc_design_decisions_v1.md`) and the recorded deviations are included so that the process can be examined. They are not a complete transcript of what the tools were asked and what they answered.

## Licences

- Code (`code/`, `configs/`, `restore_layout.py`): MIT, see `LICENSE`.
- Documents and aggregate results created in this project: CC BY 4.0, see `LICENSE-CC-BY-4.0.md`.
- Parts derived from the code of the developers: see `THIRD_PARTY_NOTICES.md`.

The licences do not change the terms of the model weights, the MRI data or other third-party material. The HCP-YA models of the release were trained on data of the Human Connectome Project; their model card asks users to follow the WU-Minn HCP Open Access Data Use Terms.

## Versions

- 1.0.2 (23 December 2026). The year of the suggested citation below was changed from 2027 to 2026, because the archive is published in December 2026 and not, as first planned, in January 2027. Apart from this file, only `CITATION.cff` (version number), `PROVENANCE.tsv` and `MANIFEST.sha256` differ from version 1.0.1 (tag `v1.0.1`).
- 1.0.1 (23 December 2026). `deviations/DEVIATIONS_EN.md` was revised in four passages so that it agrees with Online Resource 2 of the article: the path of the Japanese index; the statement that the translation of Tables B to D was checked by the author; item A10 (the first two versions of the rigid-level analysis code have git tags only); and item A13 (the recorded value of the excluded participant could not be mapped to female or male). No row of Tables B to D was changed. The SHA-256 of the previous file is `3e787ed6942a06b74d5a167cfe81ba2ebacb6da2c3a905f23b78892530b340b9`. Apart from that file, only this README, `CITATION.cff`, `PROVENANCE.tsv` and `MANIFEST.sha256` differ from version 1.0.0. The Japanese index, the original records, the time-stamped archives, the plans, the code and the results are unchanged.
- 1.0.0 (23 December 2026). First assembled version (tag `v1.0.0`). It was replaced by version 1.0.1 before the archive was published.

## How to cite

Please cite the article named above and this archive:

> Nakano, H. (2026). *ReadyNeuro-Representation-Audit: code, fixed plans, time stamps and aggregate results* (Version 1.0.2). Zenodo. https://doi.org/10.5281/zenodo.25555119

## References

- Liu, X. C., Lane, C., Muhammad, H., Abraham, T. M., & Scotti, P. S. (2026). Scaling fMRI foundation models with native-space data from heterogeneous public studies. In *NeurIPS 2026 Workshop on Foundation Models for the Brain and Body*. https://openreview.net/forum?id=rLMKAJCLc1
- Datasets: see `datasets/datasets.tsv`.

## Contact

Hisashi Nakano, Department of Health Data Science, Niigata University of Health and Welfare, Japan. ORCID 0000-0002-9023-880X
