> English translation of `plans/ext2_analysis_plan_v3_amendment1.md` (SHA-256 `4889be6ad437e2e2d4cc730fbe8c39b448a50c96dafcc638310cc039fb2c26a2`), made with a large language model on 22 December 2026 and reworded in a few places on 23 December 2026. The Japanese original is the document that was fixed and time-stamped, and it is authoritative.

# EXT2 analysis plan v3, amendment 1

- Date fixed: 2026-12-08
- At the time of this amendment, nothing listed as "not seen" in section 0 of v3 has been seen. No computation that joins labels to features or embeddings has been done. The analysis code has not been written either.
- The text of v3 is not changed. The following two points are added.
- Both were found before implementation, while the fixing of v3 was being checked.

## Amendment 1-1: a measure that does not depend on the classifier is added to S3

Reason: SCALE1 has one dimension. In one dimension, the classification of 3.1 (standardization on the training side and nearest centroid by cosine) becomes a classification with the training mean as threshold. If the two centroids have the same sign, everyone is predicted to have the same sex and the BA is 0.5. A value of 0.5 in this case does not mean that the relation between size and sex is weak.

Added measure: the AUC of SCALE1 for sex, defined as the probability that the value of a woman is larger than that of a man.

- (a) AUC over all participants.
- (b) Mean of the AUCs per study, weighted by the number of participants.

The interval is given by the 2.5% and 97.5% points over the same bootstrap samples as in 3.3.

In the analysis of ds007857, (a) is also computed for SCALE1.

The BA of S3 in v3 is reported as planned, together with the property described above.

## Amendment 1-2: participants without the information needed for DENSE

A participant whose shard has no mean image or no SD image is removed only from the analyses that use DENSE (S2, and DENSE in ds007857). The number is reported.

If that number exceeds 5% of the paired cohort, the analyses that use DENSE are not done, and this is reported.

The main analysis and the other secondary analyses include these participants.
