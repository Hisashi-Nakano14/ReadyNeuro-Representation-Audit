> English translation of `plans/ext2_processing_plan_v1.md` (SHA-256 `e18fb7545aa4bdde6d11594d131759ecc76251588c17f34f4d3a0841b5eec378`), made with a large language model on 22 December 2026 and reworded in a few places on 23 December 2026. The Japanese original is the document that was fixed and time-stamped, and it is authoritative.

# EXT2 processing plan v1 (preregistration, part 1)

- Date fixed: 2026-12-08
- This plan was fixed before the affine inputs were made.
- Part 1 defines only the data processing and the exclusion rules. Hypotheses, measures and decision rules are defined in part 2 (analysis plan).
- Part 2 is fixed before any computation that joins labels to features or embeddings. Until then, the analysis code is not run on real data.
- The results of pilot v2 (nine participants; a technical check that does not use labels) were seen before this plan. The pilot did not read sex, age or manufacturer.

## Research question

Does the sex signal that can be read from a native-space model come from the size and shape of the brain (the geometry of the input)?

## Levels

- Rigid: the existing inputs and embeddings of ext1 are used as they are. They are not rebuilt.
- Affine: only the T1→template registration is changed, to the affine model of SynthMorph. EPI→T1 stays rigid. The name of the space is MNI152NLin2009cAsym_affine. The builder is that of tag ext2-builder-patch-v1.
- No non-linear, 7-degree-of-freedom or 9-degree-of-freedom level is made.

## Participants

The 648 participants (9 studies) of the final cohort of ext1. The file of the list and its sha256 are recorded. No participant is added.

## Processing conditions

- Eight builds in parallel. The build environment is the same as in the ext1 production run (each build one process with one thread, CPU).
- Memory limit 180 GiB, no swap. Same as in pilot v2.
- For each participant, the transform (LTA, and the matrix in FSL format) and the QC record are saved.
- The processing does not read labels.

## Exclusion of participants (without labels)

A participant who meets any of the following is ineligible at the affine level.

- E1: the build failed. One retry with the same settings is allowed.
- E2: coverage below 0.60. Same criterion as in ext1.
- E3: the determinant of the linear part of the T1→template affine is below 0.5 or above 2.0.
- E4: the volume of the brain mask in the output space differs by more than 5% from the volume of the native brain mask multiplied by the determinant.
- E5: with the affine input, `select` excludes the participant under the same rules as in ext1.

The overlap (Dice) of the BOLD and T1 masks is recorded but not used for exclusion.

## Analysis cohort

- Only participants who are eligible at both the rigid and the affine level are used (paired cohort).
- An ineligible participant is not replaced by another.
- An ineligible participant is removed from both levels.
- For the retention of studies, the rule of the ext1 preregistration is applied unchanged to the paired cohort.
- The verdicts and numbers of ext1 stay as they are for the 648 participants.

## Stopping rules

- If 33 or more participants (more than 5% of 648) are ineligible under E1–E5, the analysis is not started and the cause is investigated.
- If fewer than 8 studies are retained, no confirmatory analysis is done; the results are described only.

## Canary

The nine participants of pilot v2 are built first, and it is confirmed that they agree bitwise with the affine shards of pilot v2. If even one does not agree, the build stops and no new build is started.

## Not done at this stage

- Reading labels.
- Computing features from the affine inputs, extracting embeddings, classification.
- Running the analysis code on real data before part 2 is fixed.
