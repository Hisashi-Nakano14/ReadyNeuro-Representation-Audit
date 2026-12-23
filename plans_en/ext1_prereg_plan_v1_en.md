> English translation of `plans/ext1_prereg_plan_v1.md` (SHA-256 `f670460221b749ae9954cbda93200cc55fce3236c55e17f3f7336947827502b0`), made with a large language model on 22 December 2026 and reworded in a few places on 23 December 2026. The Japanese original is the document that was fixed and time-stamped, and it is authoritative.

# ext1 preregistration v1

- Date: 2026-12-01
- Instruction: `artifacts/CC_instruction_ext1_prereg_and_acquisition_prep_v1.md` (sha256 `9aa66ab1…ad10`)
- The "content of the preregistration" below is copied verbatim from the relevant section of the instruction. Numbers and rules were not changed.
- **This file was committed, and the tag `ext1-prereg-freeze-v1` was set, before any image of the new studies was obtained.**

## Content of the preregistration

### A. Studies and participants

- **Studies**: the following 10 (not used in training, and published after the list of studies for the corpus had been fixed). ds008579, ds008985, ds008765, ds004665, ds008919, ds009062, ds008557, ds008942, ds008844, ds008507
- ds007544 is not used. It comes from the same project as ds008557, so that participants may overlap, and its publication date lies at the boundary, just after the list was fixed.
- **Participants**: all eligible participants of each study. Eligible means that binary sex is clear, that there is at least one `rest_plain` BOLD run, and that there is a T1w image. No selection uses model output.
- **After preprocessing and selection**: participants who meet the frozen rules for the selection of runs and clips (K = 18) are the "included participants".
- **Retention of studies**: only studies with at least 5 women and at least 5 men among the included participants are used.
- **Stopping rule**: if fewer than 8 studies are retained, `EXT1 = STOP`, and the analysis is not started. The conditions are not loosened.

### B. Input

- The raw data obtained are only the `rest_plain` runs and the T1w images. This holds only if check R3 is passed.
- Preprocessing uses the ReadyNeuro code (commit `23ddb77`) and the software of the pilot (FreeSurfer 8.2.0, FSL mcflirt 2111.0, ANTs 2.6.5). Code and rules are not changed. Runs are restricted by restricting the files placed in the input.
- Stated as a limitation: the preprocessing does not reproduce the released inputs bit for bit (verdict of the pilot: `PASS (functional)`).

### C. Features

- pretrained: mean1024_K18 of the 13 checkpoints
- random-init: mean1024_K18 of 5 seeds (101, 202, 303, 404, 505)
- D2: the same 18 features as in b31
- Q1: the two definitions of b31. (i) The grid of absolute coordinates uses the range fixed in b31 (x −77 to 67, y −115 to 77, z −49 to 71) unchanged, and coordinates outside the range go into the cell at the edge. (ii) Relative coordinates

### D. Folds and probe

- Outer: 5 folds. Within each stratum of study × sex, participants are sorted in ascending order of `SHA256(study_id|subject_id|sex|ext1-fold-v1)` and assigned to folds 0 to 4 in turn.
- Inner: 4 folds are made on the training side in the same way (with the string `ext1-inner-v1`).
- The probe is the same as the primary probe of b31 (StandardScaler, the same logistic regression, the same grid of C, the same selection criterion).

### E. Hypotheses and decisions

**H1 (readability of study)**

- Measure: out-of-fold balanced accuracy over the retained studies.
- `H1 CONFIRMED` if all three of the following are met, otherwise `H1 NOT CONFIRMED`.
  - (a) For at least 7 of the 13 checkpoints, both conditions hold for the same checkpoint: pretrained − mean of the 5 random-init seeds >= 0.095238, and pretrained is higher than at least 4 of the 5 seeds.
  - (b) For at least 7 of 13, pretrained − D2 >= 0.095238.
  - (c) For at least 7 of 13, pretrained − (the higher of the two Q1) >= 0.095238.

**H2 (sex is not readable beyond the statistics of the input)**

- Method: the same as U5 of b31 (cross-validation leaving out one study at a time, nearest-centroid classification with centroids that weight studies equally, pooled balanced accuracy, 1,000 permutations of sex within study).
- `H2 CONFIRMED` if both of the following are met, otherwise `H2 NOT CONFIRMED`.
  - (a) With D2, balanced accuracy >= 0.60 and p <= 0.05.
  - (b) For at least 7 of the 13 checkpoints, pretrained − D2 < 0.05.

**Asymmetry**

- `ASYMMETRY CONFIRMED` only if both `H1 CONFIRMED` and `H2 CONFIRMED`.

**H3 (secondary; no confirmatory claim)**

- Method: the same as U4 of b31 (decoding of Manufacturer in unseen studies, 1,000 permutations at the level of studies).
- The Manufacturer string is set in upper case; strings containing `SIEMENS` are Siemens, strings containing `PHILIPS` are Philips, and strings beginning with `GE` are GE.
- For each feature set, `manufacturer decodable in unseen studies` if p <= 0.05. Reported descriptively.

**Reported descriptively** (not used for decisions)

- The values of the 13 checkpoints, and the seed means per scale
- Decoding from few examples (U2 of b31), and the share of feature variance due to study (U1 of b31)
- Sex decoding with Q1 (i) and (ii), and with pretrained

### F. What is not done

- No causal-reliance analysis is done.
- No test of a trend along scale is done. "Effect of scale" and "changed with scale" are not written.
- No analysis that is not written above is added after seeing the results. If one is added, it is labelled exploratory and reported separately.

### G. Records

- Each analysis is run once. No change of specification and no rerun after seeing the results.
- Deviations are recorded as amendments in new files, with tags under new names.
- **Before the extraction of embeddings starts, the author also records this preregistration in a place that keeps a time given by a third party.**

---

## Interpretations (decided before freezing; the content above is not changed)

### I1. Eligibility and list of participants

- The definitions are those of the ext1 audit (tag `ext1-unseen-feasibility-v1`): binary sex is the `sex` / `gender` column of `participants.tsv`, normalized with `norm_sex` of b31 (including the codes in `Levels` of `participants.json`). `rest_plain` applies the rule of b31 to the `task-` label in the name of the BOLD file. T1w is `*_T1w.nii*` in `anat/`. Derivatives and sourcedata are excluded.
- The list is made in R2 by the same rules after the file lists of the 10 studies have been obtained again (with ETags). Differences from the time of the audit are recorded.

### I2. Files obtained (B)

- Per participant: all `rest_plain` BOLD runs, every `*_bold.json` that may apply to them (at the level of the run, and those subject to BIDS inheritance at the levels of session, participant and dataset), and the T1w image that the builder chooses (the first of the participant's sorted `*_T1w.nii*`). Per dataset: `participants.tsv`, `participants.json`, `dataset_description.json`.
- If R3 gives `RUN INDEPENDENCE: FAIL`, this restriction is not applied (the author decides).

### I3. Applying the builder to restricted input (B)

- The ReadyNeuro code (`23ddb77`) is not changed. Because the builder's discovery reads the public bucket directly, the builder's own functions (`bold_frames`, `is_wholebrain_t1`, `run_tr`, `participants_meta` and `_task_of` of `readyneuro.openneuro`, and `discover._staged_name`) are applied to the local files in the same order and with the same rules as `subject_files` (sort BOLD by name → drop runs below 50 frames → at most 20 → names `func_<task>_<index>` → no build if the field of view of the T1 is below 100 mm), work items are made, and these are passed to the driver. The index is the position within the restricted BOLD runs.
- The driver is started for one participant at a time (up to 12 at once, 1 process and 1 thread each), with an output directory of its own.

### I4. Included participants and retention of studies (A)

- "Included participants": after preprocessing, participants who meet K = 18 when the frozen `qc_subject` (`scripts/b31_primary_v1.py`), `run_rule_v2` and `even_blocks` (`scripts/b31_primary_v1_freeze.py`) are applied unchanged.
- The retention of studies is decided by counting the sex (values of I1) of the included participants.

### I5. Folds (D)

- `subject_id` is the BIDS name with `sub-` (as in b31). `sex` is `F` / `M`. SHA256 is the lower-case hexadecimal hash of the UTF-8 string `study_id|subject_id|sex|ext1-fold-v1`.
- Within each stratum of study × sex, participants are sorted in ascending order of the hash and assigned from position 0 to fold `i mod 5`.
- Inner: on the training side of each outer fold, `i mod 4` is assigned within each stratum in ascending order of the hash of `study_id|subject_id|sex|ext1-inner-v1`.
- The choice of C is the same as in the primary analysis of b31 (largest mean inner balanced accuracy; the smaller C in case of a tie).

### I6. Details of the decisions (E)

- The thresholds are used exactly as written (0.095238, 0.60, 0.05, 0.05). The floating-point tolerance is 1e-12 (as in b31).
- "Pretrained is higher" in H1 (a) means pretrained − that seed > 0 (strict).
- The balanced accuracy of H1 is computed over the retained studies, with the probe trained only on the included participants of the retained studies. H2, H3 and the descriptive analyses also use the included participants of the retained studies.
- Permutation of H2: sex is permuted 1,000 times within study. The seed is 41005. p is (1 + number of values at least as large as the observed one) / (1 + 1,000). (b) compares pooled balanced accuracies.
- H3: Manufacturer is defined per study, by applying the normalization of E to the value in the sidecar (with BIDS inheritance) of a rest BOLD run of the first included participant of the study (in the order of subject names). Studies without a value, or with a value that is none of the three, are not used. Only classes with at least two studies are used (as in U4 of b31). The permutation seed is 41004.
- Descriptive (U1, U2): the permutation of U1 has seed 41001 and 1,000 permutations. The m-shot of U2 uses, for test fold k, m participants per study (m = 1 to 4) from the other folds, in ascending order of the hash of `study_id|subject_id|ext1-fewshot-v1`.

### I7. Features (C)

- The code for extraction and features is written under the next instruction. The definitions are the same as in the frozen code of b31 (`scripts/b31_extract_embeddings.py`, `scripts/b31_run_posthoc_baselines.py`, `scripts/b31_posthoc_q1_v1.py`). Random-init uses the weights of the same 5 seeds as b31 (the hash of the state dict is checked). In Q1 (i), coordinates outside the range go into the cell at the edge (as in C).
