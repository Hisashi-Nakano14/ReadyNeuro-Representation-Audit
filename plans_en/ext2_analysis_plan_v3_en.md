> English translation of `plans/ext2_analysis_plan_v3.md` (SHA-256 `02a93e950fa852998b7138ff1044209e4a59a083fe0568827b2f797c4f16674c`), made with a large language model on 22 December 2026 and reworded in a few places on 23 December 2026. The Japanese original is the document that was fixed and time-stamped, and it is authoritative.

# EXT2 analysis plan v3 (preregistration, part 2)

- Date fixed: 2026-12-08
- Premise: EXT2 processing plan v1 (tag ext2-processing-plan-v1). Participants, levels, exclusions and stopping rules are fixed there.
- This plan was fixed before features were computed from the affine inputs, before embeddings were extracted from them, and before they were joined to labels.

## 0. What has and has not been seen at the time of fixing

Seen

- The results of ext1 (648 participants, rigid). BA for sex: 0.7712 for D2 and 0.7784 to 0.8054 for the 13 pretrained checkpoints.
- The results of pilot v2 (nine participants, no labels used).
- The progress of the affine build (numbers completed and failed, canary).

Not seen

- Any result of sex or study decoding with the affine inputs, for any family.
- Any result of sex decoding from GEO, DENSE or SCALE alone. These have not been computed for the rigid level either.

## 1. Question

To what extent does the sex signal that can be read from the native-space embedding depend on the global geometry and spatial coverage that remain in the input?

Global geometry means what an affine transform can express (overall size, aspect ratios, shear).

What this intervention can and cannot show

- The affine weakens global geometry. It does not necessarily remove it completely.
- Local morphology (cortical thickness, sulcal shape and so on) remains.
- Missing parts due to the field of view remain after the affine.
- With the affine, the resampling factor also changes from participant to participant. It is not an intervention that changes geometry alone.
- Causal dependence or independence is not asserted from a single intervention.

No direction of the result is assumed.

## 2. What is compared

### 2.1 Levels

- R: rigid. The existing inputs and embeddings of ext1.
- A: affine. The output of the build of processing plan v1.

### 2.2 Participants and folds

- The paired cohort, under the rules of processing plan v1.
- Analyses that use folds use the folds of ext1 as they are, with ineligible participants removed. Folds are not remade.

### 2.3 Feature families

GEO (main)

- The 7 of the 18 D2 features that are determined by the patch positions alone: the number of patches, the mean of the coordinates (3 axes) and the SD of the coordinates (3 axes).
- These 7 columns are taken from the D2 that the frozen ext1 function returns. They are not recomputed.

EMB (main)

- The 13 pretrained checkpoints, as in ext1. The representation is mean1024_K18.

D2 (secondary)

- All 18 features. Same as H2 of ext1.

DENSE (secondary)

- Input: the mean image per run and the image of the temporal SD in the shard. The array is 97×115×97 (the 2 mm template grid).
- Grid: the voxel indices of the array are divided as evenly as possible into n parts along each axis. Where this does not divide evenly, cell widths may differ. The range is the whole array. The main value is n = 12; n = 6 and n = 24 are sensitivity checks.
- Two kinds of cell value: (a) the mean over the brain voxels in the cell (0 for a cell without brain voxels); (b) the fraction of brain voxels in the cell.
- Value of a participant: computed per run for the runs chosen by `select`, then averaged over runs.
- Three sets are used. DENSE-OCC: (b), n³ dimensions. DENSE-INT: (a) of the mean image and (a) of the SD image, concatenated in this order, 2n³ dimensions. DENSE: DENSE-INT and DENSE-OCC concatenated in this order, 3n³ dimensions.
- Cells are ordered by the axes of the array (first, second, third), with the later axis running faster.
- Standardization is done inside the classifier, on the training side only. No dimension reduction.

SCALE (secondary)

- Made from the linear part of the T1→template affine saved by the build of A. SCALE1: natural logarithm of the determinant, 1 dimension. SCALE3: natural logarithms of the three singular values, in descending order, 3 dimensions.
- These are quantities of the participant that do not depend on the level.

RAND (secondary)

- The 5 random-init seeds. The representation is mean1024_K18.

Q1 (secondary)

- (i) and (ii). The definitions of ext1 are not changed. Coordinates outside the range are put into the cell at the edge, as in ext1. The number of patches outside the range is reported.

HCPYA (secondary)

- hcpya-native and hcpya-mni, 3 seeds each. The representation is made in the same way as EMB.

## 3. Main analysis

### 3.1 Estimator

- Sex decoding uses the function of H2 of ext1, frozen. One study is left out at a time. Standardization uses the rows of the training side only. Centroids give equal weight to each study. Classification is by nearest centroid with cosine. BA is computed over all participants pooled.
- It is computed for each family and each level in the paired cohort.
- For EMB, the BA is computed per checkpoint, and the mean of the 13 is the BA of EMB.

### 3.2 Quantities reported

For GEO and for EMB, the following four are always given together.

- BA_R, BA_A
- ΔBA = BA_A − BA_R
- ρ = (BA_A − 0.5) / (BA_R − 0.5)

The primary results are the estimates of ρ_GEO and ρ_EMB with their 95% intervals. No threshold is set for ΔBA.

### 3.3 Intervals

- Bootstrap, 5,000 replicates. Random numbers from numpy `default_rng`, seed 20261208.
- The strata are study × sex. Within each stratum, as many participants as it contains are drawn with replacement.
- The sample of participants of a replicate is used in common for R and A, for GEO, and for all 13 checkpoints of EMB.
- In every replicate, standardization, centroids and classification are redone from the start.
- For EMB, the BAs of the 13 checkpoints are computed and averaged in each replicate before ρ is formed.
- For each of BA_R, BA_A, ΔBA and ρ, the 2.5% and 97.5% points give the interval.
- Replicates in which the denominator (BA_R − 0.5) is 0 or less are not removed. They count as −∞ for the lower limit of ρ and as +∞ for the upper limit. Their number is reported. If either end of the interval is then not finite, that family is not interpreted through ρ.
- This interval is conditional on the present set of studies. The uncertainty due to differences between studies is dealt with in 3.8. *[Translator's note: section 3.8 is a leave-one-study-out sensitivity analysis, not a confidence interval for the variation between studies.]*

### 3.4 Check of evaluability

The lower limit of the 95% interval of BA_R must exceed 0.55. A family that does not meet this is "not evaluable, because it cannot be read at R".

### 3.5 Categories of interpretation fixed beforehand

The primary results are the continuous values and intervals of 3.2; the categories only help their interpretation.

- REMOVED: the estimate of ρ is at most 1/3, and the upper limit of the 95% interval is below 2/3.
- RETAINED: the estimate of ρ is at least 2/3, and the lower limit of the 95% interval is above 1/3.
- PARTIAL: neither of the above.

1/3 and 2/3 are values set beforehand as a symmetric division. They have no special statistical meaning.

### 3.6 Table of interpretation

- GEO REMOVED, EMB REMOVED: consistent with the view that the sex signal of the embedding depends substantially on global geometry and coverage.
- GEO REMOVED, EMB RETAINED: most of the sex signal of the embedding is kept when global geometry is weakened. That the accuracies were the same in ext1 did not mean that the information was the same.
- GEO REMOVED, EMB PARTIAL: partly weakened. ρ_EMB and its interval are reported.
- GEO PARTIAL or RETAINED: the intervention is insufficient. The affine did not sufficiently weaken the sex information in the statistics of geometry. This contrast cannot decide the question. Description only.
- GEO not evaluable: the results of D2 are described and no conclusion is drawn.

### 3.7 Flag for a large degradation of the representation

- Task: study decoding from few examples. The function U2 of ext1 is used, frozen. One example per study. Folds as in 2.2.
- If the mean BA of the 13 checkpoints of EMB falls by more than 0.10 from R to A, the reading of EMB as REMOVED or PARTIAL carries the note "the representation may be substantially degraded".
- If it does not fall, it is still not said that "the input is within the range of the training data", because study decoding is itself affected by scanner, field of view and geometry.
- 0.10 is a value set beforehand and has no special statistical meaning.

### 3.8 Sensitivity analysis leaving out one study (required)

- One study is removed completely, the procedure of 3.1 is applied to the remaining studies, and the estimates of ρ_GEO and ρ_EMB are computed. This is repeated for every study. No intervals.
- Each value and the range are reported.
- If in any repetition the estimate of ρ falls into a band (at most 1/3; between 1/3 and 2/3; at least 2/3) other than that of the overall estimate, the reading carries the note "crosses a boundary of the categories when one study is left out".
- The change of the BA per study from R to A, and its sign, are also reported.

### 3.9 Selection in time

- After `select` has been redone at A, the number of participants whose run, number of frames or K18 blocks differ from R is reported.
- If there is at least one, the estimates of ρ_GEO and ρ_EMB without these participants are reported as a sensitivity analysis.

### 3.10 Check of agreement

At the start of the analysis, the BA for sex of D2 and of the 13 checkpoints is computed for the 648 participants of ext1 at R, and it is confirmed that it agrees with the record of ext1. If it does not, the analysis is stopped and the cause is investigated. This is a check of the code and not a new result.

## 4. Secondary analyses (descriptive only; no verdicts)

The core treated in the main text of the paper is S1, S2, S3, S4 and S7. The others go to the supplement. Secondary analyses that give a BA for sex report the four quantities of 3.2 with intervals from the same bootstrap as in 3.3.

S1 D2 (core)

- Sex from D2, at R and A.
- The BA of EMB minus the BA of D2, with interval, at R and A.

S2 DENSE (core)

- Sex from DENSE, DENSE-OCC and DENSE-INT, at R and A. Intervals only for n = 12.
- Study decoding with the frozen probe of ext1, at R and A.
- Study decoding from few examples with the function U2 of ext1; 1 and 4 examples per study; at R and A.

S3 SCALE (core)

- Sex from SCALE1 and from SCALE3.

S4 Encoding of size (core)

- Target: SCALE1.
- Predictors: each of the 13 checkpoints of EMB, and GEO, at R and A.
- Procedure: one study is left out at a time. StandardScaler and ridge regression are fitted on the training side only. The ridge strength is chosen from 7 values, 10 to the power −2 to 4, as the one with the smallest mean squared error when studies are left out one at a time within the training side.
- The predictions for the left-out studies are concatenated and two values are computed: (a) the Pearson correlation over all participants; (b) the mean of the Pearson correlations per study, weighted by the number of participants.
- For EMB, the mean over the 13 checkpoints and each value are reported.

S5 Sex from the residuals after removing SCALE (supplement)

- EMB at R. Within each fold, using only the participants of the training side, each dimension before standardization is regressed by least squares on a constant and SCALE3. The same coefficients are applied to the left-out study to form residuals. The procedure of 3.1 (standardization, centroids, cosine) is applied to these residuals.
- A test must confirm that, without the residualization, the values equal those of the function of 3.1.

S6 RAND and Q1 (supplement)

- Sex, at R and A. For RAND, the mean of the 5 seeds and each value.

S7 Study decoding (core)

- At A, with the same procedure as ext1 (the quantity of H1, U1, U2). EMB, RAND, D2, GEO, Q1.
- The values at R are produced by running the same code on the paired cohort.

S8 HCPYA (supplement)

- Sex and study decoding, at R and A. Mean and each value for the 3 native seeds and the 3 mni seeds.
- hcpya-mni is trained on the non-linear MNI inputs of HCP. These are not the inputs of A. It is not called a corresponding MNI experiment.

S9 Breakdown (supplement)

- BA_R, BA_A, ΔBA and ρ per checkpoint.

S10 ds007857

- Section 5.

## 5. ds007857: check in an external single study (stress test)

Position

- A check in an external single study, fixed beforehand. It is not called a replication. No verdict is given.
- It is always carried out, whatever the result of the main analysis. Only its place in the order is after the main analysis. The content and code of the analysis are fixed before the main analysis.

Processing

- The two levels R and A are made with the builder of tag ext2-builder-patch-v1. The build environment and the number of parallel processes are those of processing plan v1.
- Exclusions are E1–E5 of processing plan v1. E3 and E4 are applied to A only.
- Participants eligible at both levels are used.

Analysis 1: external evaluation

- Standardization and centroids are made in the same way as in 3.1 on the whole paired cohort of ext1, and all participants of ds007857 are classified. R with R, and A with A.
- Families: GEO, D2, EMB, DENSE (n = 12).
- The four quantities of 3.2 are reported. Intervals come from a bootstrap that resamples the participants of ds007857 with replacement within the strata of sex (5,000 replicates, seed 20261208). The training side is fixed.

Analysis 2: evaluation within the study

- Within ds007857 only, 5-fold cross-validation stratified by sex, repeated 20 times. The splits come from sklearn's StratifiedKFold (with shuffle). The seed of repetition r is 20261208 + r (r from 0 to 19).
- Standardization on the training side only, a centroid per sex, classification by nearest centroid with cosine.
- The same splits are used for R and A and for all families.
- Families: GEO, D2, EMB, DENSE (n = 12), SCALE1, SCALE3.
- The mean and SD of the 20 BAs are reported. The four quantities of 3.2 are formed from the means.

If it cannot be carried out

- If processing is technically impossible, the fact and the reason are reported.
- If fewer than 30 women or fewer than 30 men are eligible at both levels, "not evaluable" is reported.
- In neither case does the conclusion of the main analysis change.

## 6. What is not done

- Adding levels (non-linear, 7 or 9 degrees of freedom).
- Changing the thresholds of the categories, the definitions of the families or the threshold of the flag after seeing results.
- Changing the verdicts and numbers of ext1.
- Running the analysis twice. After the code is fixed, it is run once on real data.
- Writing a reading that is not in the table of 3.6 as a primary conclusion.

## 7. Wording in the paper

- "MNI normalization" is not written on its own. Write "affine registration to the MNI152NLin2009cAsym grid".
- Do not write "geometry was removed". Write "global geometry was weakened".
- Do not call GEO only "brain geometry". Write "global geometry and spatial coverage of the input".
- Do not call ds007857 a "replication".
- Do not call results with hcpya-mni a "corresponding MNI experiment".

## 8. Order of execution

1. Fix this plan (tag and time stamp).
2. Write the analysis code and run it end to end on synthetic data.
3. Fix the analysis code (tag and time stamp).
4. After the build is complete, run `select`, extraction, feature computation and analysis in this order. Labels are read only in the analysis stage.
5. After the main analysis, process and analyse ds007857.
6. Record the results. After the verdicts, the content of the record is not changed.
