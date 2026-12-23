# Reproducing the analysis

This file describes how the embeddings and results were produced and what another group has to do to repeat them.

**What has been tested.** The stages below were run once, on the original computer. Nobody has repeated the preprocessing, the model inference or the analysis of real data on another computer. Only the synthetic tests of Section 7 were run elsewhere.

**The scripts are published as they were run.** Their SHA-256 values are tied to the time stamps, so they were not cleaned up for release. They do not run on another computer without changes (Section 3).

**Scope.** Sections 2 to 6 cover the rigid-level analysis (`ext1`), the paired analysis (`ext2`) and the external dataset, which are the analyses reported in the article. Section 8 covers the exploratory stage (`b31`). The scripts that drew the figures are not part of this release.

## 1. What can be done without the MRI data

- Consult the released aggregate result records in `results/`, including the bootstrap replicates.
- Recompute the percentile intervals from the bootstrap values per replicate: `results/data1/ext2/chain_v1/analysis/bootstrap_values.npy`, with column names in `bootstrap_columns.json`.
- Verify the plans and code against the time stamps (`README.md`).
- Run the synthetic tests of Section 7.

Decoding cannot be repeated from this repository alone, because participant-level embeddings, features and labels are not included.

## 2. What has to be obtained

| Item | Source | Fixed by |
|---|---|---|
| MRI data, 10 studies and ds007857 | OpenNeuro | accession and snapshot in `datasets/datasets.tsv`; see the note below |
| Model weights | `medarc/CortexMAE-ReadyNeuro` on Hugging Face | revision `42a31cfb053703cd5d20620699d79d6672ba14a4`; SHA-256 in `checkpoints/` |
| Model code | https://github.com/SophontAI/CortexMAE-ReadyNeuro | commit `822468e6f9d60a7e41f0d20629fc8a59eee2b85a` |
| Preprocessing code | https://github.com/SophontAI/ReadyNeuro | commit `23ddb7754cbd902ff382baeac67f09e6c8b9d4e8` |
| FreeSurfer 8.2.0 | container; digest in `environment/existing_records/ext1_pipeline_environment_v1.md` | a FreeSurfer licence is needed |
| FSL MCFLIRT 2111.0, ANTs 2.6.5 | conda packages; exact list in `environment/existing_records/env_fsl_ants_explicit.txt` | |
| Python packages | `environment/packages_*.txt`, one list for each of the three environments | listed on 22 December 2026 |

**The scripts do not download a fixed snapshot.** `ext1_acquisition_v1.py` and `ext2_ds007857_fetch_v2.py` read the file list of the public OpenNeuro bucket (`s3.amazonaws.com/openneuro.org`) at the time they are run, and they record the number of the latest snapshot at that time. The snapshot numbers in `datasets/datasets.tsv` are these records (`records/ext1_dataset_versions_v1.json`). If a dataset has been changed since December 2026, the same commands will list other files. To obtain a given snapshot, use a tool that takes a version number, for example DataLad with the repositories at https://github.com/OpenNeuroDatasets, and place the files under `raw/openneuro.org/<accession>/`. In that case the file lists that the scripts expect also have to be adapted, including the entries for `participants.tsv` and the JSON sidecars. This route has not been tested here.

**Comparing the raw files with those used here.** `datasets/file_lists/` contains the lists of the downloaded files: 9,415 files (614.6 GB) for the ten studies and 2,686 files (61.7 GB) for ds007857. Each row gives the path in the bucket (`key`), the size, the ETag and the date of the file. For all of these files the ETag is the MD5 checksum. After a download, the files can therefore be checked one by one, whatever the route of the download:

```
cd <data folder>/raw/openneuro.org
tail -n +2 <this repository>/datasets/file_lists/ext1_fetch_manifest_v2.csv |
  awk -F, '{print $6 "  " $4}' | md5sum -c --quiet
```

For ds007857 use `ds007857_fetch_manifest_v2.csv` in the same way. The command checks the files named in the list: a missing file is reported as well, and additional files are not. It compares with the checksums recorded at the time of the original download; it does not show that a snapshot is the same in every respect. A file that is reported as `FAILED` differs from the one used here, for example because the dataset has been changed since. `restore_layout.py` does not place these two lists, because `cohort-v2` writes its own. To give one of them to the scripts instead, copy it to the place that the script expects and adapt the column `local_path`, which holds the paths of the original computer. The numbers of participants at each step can be compared with `records/ext1_results_summary_v1.md` and `records/ext2_results_report_v1.md`, and the final list of 648 participants by its SHA-256 (Section 3).

Sex is read from the `participants.tsv` file of each dataset. The random-init encoders are generated from the seeds 101, 202, 303, 404 and 505; the hashes of their state dictionaries are recorded in `records/b31_13ckpt_run_records/random_init/`.

## 3. What has to be adapted

Work in a separate copy, and keep a list of every change made to a script.

1. **Layout.** The scripts expect to lie in `scripts/` of a clone of the model code, with plans and records in `artifacts/`. `restore_layout.py` copies the files of this repository to these places and compares each with its SHA-256:

   ```
   git clone https://github.com/SophontAI/CortexMAE-ReadyNeuro work
   git -C work checkout 822468e6f9d60a7e41f0d20629fc8a59eee2b85a
   python restore_layout.py --target work
   ```

   It also writes two lists that several stages read. `artifacts/ext2_cohort_648_ids_v1.txt` is taken from the time-stamped archive of the processing plan and must have the SHA-256 `9c53ee49103433271e09c6b73fd8ce8f291c83169923876bd199c9c7ecc84344`. `artifacts/ext2_pilot_subjects_v1.txt` (nine participants) is written from the keys of `records/data1/ext2/pilot_v2/verify/geometry_metrics.json`, and must have the SHA-256 `4c16308c7e6c2862e3aed3cfda8763ac4e7883292bae54b3ae20b7d1aa7718d2`, which was recorded in `records/data1/ext2/smoke_v1/smoke_config.json`.

2. **Absolute paths.** Data, weights and outputs were under `/data1/test/readyneuro`, and the repository was at `/home/test/CortexMAE-ReadyNeuro`. These paths are written as constants near the top of each script and in the function `default_cfg()` of the later scripts.

3. **Checks of git tags.** Most stages refuse to run unless certain git tags exist, and some compare the working files with the files at a tag. The tags belong to a private repository and are not part of this release; `PROVENANCE.tsv` gives the tag and commit of every file. In a re-analysis these checks cannot confirm the original state. Replace them by two steps:
   - before any change, compare the scripts with the SHA-256 values in `PROVENANCE.tsv` (`restore_layout.py` does this);
   - commit the adapted scripts in your own copy, give this commit tags with **new names of your own**, and enter these names where the scripts expect the original ones (the constants `TAG`, and the entries `required_tags`, `code_tag` and `freeze_tag`).

   Do not create tags with the original names. They would suggest that your copy is the state that was fixed and time-stamped in this study.

4. **Commit of the changed preprocessing code.** The build of the affine level checks two things: that the preprocessing code is at commit `30808f39c433790f678a596236b33842b9c1fbf5`, and that `preprocess/openneuro.py` has a given SHA-256. The commit is in a private clone and cannot be obtained. The file can be made from the public code:

   ```
   git clone https://github.com/SophontAI/ReadyNeuro ReadyNeuro_ext2_v1
   cd ReadyNeuro_ext2_v1
   git checkout 23ddb7754cbd902ff382baeac67f09e6c8b9d4e8
   git apply <this repository>/preprocessing_patch/ext2_builder_patch_v1.diff
   sha256sum preprocess/openneuro.py
   ```

   The result must be `efbb9a325f16472067ff54af524b37d9a5bdff0e6f93d86aa578ff7732565355`, the value that the script expects (before the patch: `fe16ba0f33ea93cf6ebff29fd80896f74ce2dd45426da812852eb77e2b87cacc`). Both values were confirmed with these commands on 23 December 2026. Commit the change, enter the hash of your own commit as `expected_builder_commit`, and leave the check of the SHA-256 as it is.

5. **Guard option.** Long computations start only with the option `--i-am-the-user-starting-a-long-job`. It was introduced so that only the author, and not the coding agent, could start them.

6. **Memory limits.** The chains start each stage in a systemd scope with a memory limit and expect a Linux system with systemd and two graphics processors.

**What must not be removed.** The rules that decide which participants, runs and studies enter the analysis, and the stopping rules, are part of the design (Section 6). The same holds for the checks of the SHA-256 of the weights and of the list of participants.

## 4. Stages

Times are those of the original run on a workstation with a 32-core Intel Xeon w7-3565X processor, 251 GiB of memory and two NVIDIA RTX PRO 6000 Blackwell Max-Q graphics processors. "Frozen as" gives the tag of the original repository.

| Stage | Script in `code/scripts/` | Frozen as (tag) | Time |
|---|---|---|---|
| 1a. Eligible participants and first file list | `ext1_acquisition_v1.py cohort` | contained in `ext1-analysis-code-freeze-v1` | not recorded |
| 1b. File list with all functional runs | `ext1_acquisition_v1.py cohort-v2` | same | not recorded |
| 1c. Download, first file list | `ext1_acquisition_v1.py fetch` | same | not recorded |
| 2. Download of the remaining files, then preprocessing, rigid | `ext1_acquisition_v1.py preprocess`, ReadyNeuro `23ddb77` | same | at most 56.5 h, including waiting for the download; 12 processes |
| 3. Selection of runs and clips | `ext1_analysis_v3.py select` | `ext1-analysis-code-freeze-v3` | 0.8 h |
| 4. Embeddings, rigid, 18 models | `ext1_analysis_v3.py extract` | same | 9.6 h, two GPUs |
| 5. Input-derived features, rigid | `ext1_analysis_v3.py features` | same | 0.8 h |
| 6. Rigid-level analysis | `ext1_analysis_v4.py analyze` | `ext1-analysis-code-freeze-v4` | 3 min |
| 7. HCP-YA weights; pilot of the affine level, nine participants | `ext2_hcpya_weights_check_v1.py`, `ext2_hcpya_weights_fetch_v1.py`, `ext2_pilot_v2.py` | `ext2-pilot-prep-v2`, `ext2-builder-patch-v1` | 2.2 h (pilot), one GPU |
| 8. Preprocessing, affine | `ext2_build_affine_v1.py`, ReadyNeuro `23ddb77` with `preprocessing_patch/ext2_builder_patch_v1.diff` | `ext2-build-affine-prep-v1`, `ext2-builder-patch-v1` | 71.2 h, 8 processes |
| 9. Selection, affine | `ext2_chain_v1.py` | `ext2-chain-v1` | 1.1 h |
| 10. Embeddings, affine, 24 models | `ext2_chain_v1.py` | same | 17.6 h, two GPUs |
| 11. Embeddings, rigid, 6 HCP-YA models | `ext2_chain_v1.py` | same | 3.2 h, two GPUs |
| 12. Features, both levels | `ext2_features_v1.py` | same | 1.1 h |
| 13. Paired analysis | `ext2_analysis_v1.py analyze` | `ext2-analysis-code-freeze-v1` | 1.1 h, 40 processes |
| 14. External dataset: download | `ext2_ds007857_fetch_v2.py` | `ext2-ds007857-chain-v1` | 0.7 h |
| 15. External dataset: all other stages | `ext2_ds007857_chain_v1.py`, `ext2_analysis_v1.py analyze-ds007857` | same | 29.8 h |

Notes on the order:

- **Stages 1 and 2.** `cohort` writes the table of participants with sex and the file list v1 (T1-weighted images and resting-state runs). `cohort-v2` needs these two files and the listings saved by `cohort`. It applies the rule of the preprocessing code to all functional runs (at least 50 frames, at most 20 runs per participant, in the order of the file names) and writes the file list v2. This list was needed because the check of whether preprocessing gives the same result with resting-state runs alone had failed (`records/ext1_run_independence_check_v1.md`, `records/ext1_acquisition_decision_v1.md`). `preprocess` refuses to start without file list v2; it waits for the end of `fetch`, downloads the files that only list v2 contains, checks them and then builds the inputs. In all, 9,415 files (614.6 GB) were downloaded. `cohort` and `cohort-v2` run in the environment of the preprocessing code and refuse to overwrite their outputs.
- **Stage 7 cannot be left out without changing stages 8, 10 and 15.** The nine pilot participants serve as a control ("canary"): stage 8 compares their affine inputs, and stage 10 their affine embeddings from four models, bit by bit with those of the pilot, and stops at the first difference. Stage 15 reads one affine pilot input as a reference for the format. The inputs and embeddings of the original pilot are not released. A re-analysis therefore has to run the pilot itself, and agreement with it then shows that the re-analysis is consistent in itself, not that it agrees with the original run.
- **Stage 8** needs the rigid inputs of stage 2, the two lists of Section 3 and the patched preprocessing code.
- **Stages 9 to 13** are started together by `ext2_chain_v1.py` and need the outputs of stages 3 to 6 and 8.
- **Stage 15** needs the outputs of stages 9 to 13, which are the training side of its first analysis.

The commands that started the runs are in `how_made/launch_commands.md`, and those of the individual stages in `how_made/stage_commands_from_logs.txt`. The full command line of stages 1 and 2 was not recorded; the header of the script gives its form, and preprocessing was started with `--max-procs=12`.

Files with lower version numbers (for example `ext1_analysis_v1.py`) are earlier versions. They are kept because later versions refer to them or import from them.

## 5. What a re-analysis can be compared with

| Item | Public reference |
|---|---|
| Raw files | MD5 checksums in `datasets/file_lists/` (Section 2) |
| Patched preprocessing code, weights, scripts | SHA-256 (Sections 2 and 3) |
| Lists of the 648 participants and of the nine pilot participants | SHA-256 (Section 3) |
| Participants per study and sex | `records/ext1_results_summary_v1.md`, `results/ext2_results/ext2_results_v1_public.json` |
| Random-init encoders | hashes of the state dictionaries |
| Accuracies, retained fractions, intervals | `results/` |
| Prepared inputs, embeddings, features, predictions | no public reference; they are not released |

## 6. Rules for selecting studies, participants, runs and clips

| Rule | Document |
|---|---|
| Studies not in the corpus | `plans/ext1_unseen_feasibility_criteria_v1.md`, `records/ext1_unseen_feasibility_result_v1.md` |
| Eligibility of participants, retention of studies, folds | `plans_en/ext1_prereg_plan_v1_en.md`, sections A, D, I1, I4, I5 |
| Runs and clips (K = 18) | `code/scripts/b31_primary_v1.py`, `code/scripts/b31_primary_v1_freeze.py` |
| Exclusion at the affine level (E1 to E5) | `plans_en/ext2_processing_plan_v1_en.md` |
| External dataset | `plans_en/ext2_analysis_plan_v3_en.md`, section 5 |

"Not in the corpus" means that the accession number is absent from the list of studies published by the developers. It does not prove that no participant of these studies took part in a study of the corpus.

## 7. Tests

The tests of the paired analysis use synthetic data only:

```
pip install numpy==2.5.5 scipy==1.18.1 scikit-learn==1.9.1 threadpoolctl pyyaml pytest
cd work
python -m pytest -p no:cacheprovider research_tests/test_ext2_analysis_v1.py
```

On 22 December 2026 all 19 tests passed on a second computer (Linux, Python 3.13, two processor cores, about two minutes), with the files of this repository placed by `restore_layout.py`. Other environments have not been tested.

`code/research_tests/` also contains the other tests that were run before each freeze. Some of them read local files of the original computer and fail elsewhere. Do not run the files named in `code/research_tests/README_do_not_run_b31_guard_tests_v1.md` (`test_b31_13ckpt.py`, `test_b31_13ckpt_v2.py`, `test_b31_causal_design.py`, `test_b31_13ckpt_guards_v3.py`): they can overwrite result files.

## 8. Exploratory stage (`b31`)

The exploratory stage is included for transparency. Its results are not reported in the article, and this file does not claim that it can be repeated.

- **What the later analyses take from it.** The scripts of `ext1` and `ext2` import functions from `b31_*.py` (selection of runs and clips, extraction, features, classifiers) and read `b31_decodability_13ckpt_config_v2.yaml`. These files are placed by `restore_layout.py`. The margin 0.095238 of the preregistration comes from the size of the exploratory cohort (10 of 105 participants). The participants of the exploratory cohort are not part of the training or test data of the reported analyses. The design does carry over choices that were fixed with that cohort: the features and classifiers, the rules for runs and clips, the range of the absolute coordinate histogram and the margin named above.
- **Its input.** It used the held-out inputs released by the developers (`openneuro-pretrain-shards-v6-b31`), not inputs built here. The OpenNeuro snapshot behind them was inferred from the dates in the manifest of the developers; for two studies it is ambiguous. The versions that the developers actually read are not documented (`datasets/README.md`).
- **What is missing.** Participant-level outputs, and the files listed in `EXCLUDED.tsv`. The steps from the released inputs to these results have not been checked for completeness.

## 9. Expected agreement

The preprocessing did not reproduce the inputs released by the developers bit for bit, and the software versions used for those inputs are not documented. In a pilot on five participants, 99.88% to 99.97% of the values were identical, and the embeddings of all ten participant–checkpoint pairs met the criteria of functional equivalence fixed beforehand (`records/ext1_pipeline_pilot_result_v1_public.md`).

On the original computer, nine rigid inputs were built a second time. All image data and other members were bitwise identical, and so were the metadata after age and sex, which the second build did not contain, had been removed (`records/ext2_pilot_report_v1.md`, section 2).

The extent of agreement on another computer is unknown. Identical numbers are not guaranteed, and differences should be reported.
