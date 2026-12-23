# EXT2 results v1 (summary, filled mechanically)

- run: `2a763ae55f214ca087372bb84407fabf`, 2026-12-12T14:48:09+09:00 → 2026-12-12T15:52:30+09:00
- plan: `ext2-analysis-plan-v3`, amendment: `ext2-analysis-plan-v3-amend1`, code: `ext2-analysis-code-freeze-v1` (`a797f80a050f2c3e6fe0c77036592dcf1be61860`)
- bootstrap: seed 20261208, 5000 reps, sha256 `c6756818c550a18427d0247d65dfd9e22c314d9e4d85057252906a32d1009fc5`

## cohort

- cohort 648; ineligible 0 (A: {'E1': 0, 'E3': 0, 'E4': 0, 'E2': 0, 'E5': 0}; R: {'E1': 0, 'E3': 0, 'E4': 0, 'E2': 0, 'E5': 0})
- paired cohort 648; retained studies 9; stop rules {'ineligible_ge_33': False, 'retained_lt_8': False}

| study | F | M |
|---|---:|---:|
| ds004665 | 32 | 22 |
| ds008507 | 10 | 9 |
| ds008557 | 20 | 20 |
| ds008579 | 139 | 90 |
| ds008765 | 38 | 37 |
| ds008844 | 20 | 11 |
| ds008919 | 28 | 24 |
| ds008985 | 58 | 48 |
| ds009062 | 26 | 16 |

## 3.10 check

| set | record | computed | diff |
|---|---:|---:|---:|
| D2 | 0.771245 | 0.771245 | 0.00e+00 |
| readyneuro-747h/seed42 | 0.780197 | 0.780197 | 0.00e+00 |
| readyneuro-747h/seed43 | 0.780727 | 0.780727 | 0.00e+00 |
| readyneuro-1520h/seed42 | 0.786454 | 0.786454 | 0.00e+00 |
| readyneuro-1520h/seed43 | 0.786960 | 0.786960 | 0.00e+00 |
| readyneuro-2984h/seed42 | 0.795046 | 0.795046 | 0.00e+00 |
| readyneuro-2984h/seed43 | 0.790521 | 0.790521 | 0.00e+00 |
| readyneuro-5919h/seed42 | 0.795961 | 0.795961 | 0.00e+00 |
| readyneuro-5919h/seed43 | 0.791436 | 0.791436 | 0.00e+00 |
| readyneuro-11837h/seed42 | 0.805395 | 0.805395 | 0.00e+00 |
| readyneuro-11837h/seed43 | 0.802724 | 0.802724 | 0.00e+00 |
| readyneuro-22373h/seed42 | 0.797741 | 0.797741 | 0.00e+00 |
| readyneuro-22373h/seed43 | 0.793698 | 0.793698 | 0.00e+00 |
| readyneuro-22373h/seed44 | 0.778368 | 0.778368 | 0.00e+00 |

## main (GEO, EMB)

| family | BA_R | BA_A | ΔBA | ρ | n(den ≤ 0) | evaluable | category |
|---|---|---|---|---|---:|---|---|
| GEO | 0.7682 [0.7303, 0.7997] | 0.5617 [0.5171, 0.6072] | -0.2064 [-0.2578, -0.1478] | 0.2302 [0.0630, 0.4065] | 0 | True | REMOVED |
| EMB | 0.7912 [0.7438, 0.8165] | 0.6006 [0.5535, 0.6325] | -0.1906 [-0.2327, -0.1412] | 0.3453 [0.1946, 0.4644] | 0 | True | PARTIAL |

### 3.6 row

- GEO が REMOVED、EMB が PARTIAL:
  部分的に弱まる。ρ_EMB と区間を報告する。

### 3.7 flag

- U2 (m = 1) EMB mean: R 0.9401, A 0.9400, R − A 0.0001; caveat: none

### 3.8 leave one study out

| study removed | ρ_GEO | band | ρ_EMB | band |
|---|---|---|---|---|
| ds004665 | 0.3697 | between | 0.3242 | le_1/3 |
| ds008507 | 0.2054 | le_1/3 | 0.3994 | between |
| ds008557 | 0.1859 | le_1/3 | 0.4084 | between |
| ds008579 | 0.3635 | between | 0.2594 | le_1/3 |
| ds008765 | 0.1626 | le_1/3 | 0.4688 | between |
| ds008844 | 0.2064 | le_1/3 | 0.3915 | between |
| ds008919 | 0.2282 | le_1/3 | 0.3114 | le_1/3 |
| ds008985 | 0.2369 | le_1/3 | 0.2948 | le_1/3 |
| ds009062 | 0.1746 | le_1/3 | 0.3443 | between |

- range: {'GEO': [0.16259233874038526, 0.36966463414634154], 'EMB': [0.25938337403373657, 0.4688210615607103]}; caveat: {'GEO': '1 study の除外で区分の境界を越える', 'EMB': '1 study の除外で区分の境界を越える'}

| study | GEO BA_R | GEO BA_A | sign | EMB BA_R | EMB BA_A | sign |
|---|---|---|---|---|---|---|
| ds004665 | 0.7472 | 0.4489 | - | 0.7915 | 0.5071 | - |
| ds008507 | 0.6944 | 0.5833 | - | 0.6752 | 0.5154 | - |
| ds008557 | 0.8250 | 0.6250 | - | 0.8538 | 0.6231 | - |
| ds008579 | 0.7404 | 0.5317 | - | 0.7988 | 0.6427 | - |
| ds008765 | 0.8805 | 0.5512 | - | 0.8472 | 0.5208 | - |
| ds008844 | 0.6591 | 0.6386 | - | 0.7301 | 0.5196 | - |
| ds008919 | 0.8631 | 0.5357 | - | 0.8159 | 0.5870 | - |
| ds008985 | 0.7112 | 0.5338 | - | 0.7286 | 0.6601 | - |
| ds009062 | 0.8029 | 0.6370 | - | 0.8241 | 0.6130 | - |

### 3.9 time selection

- subjects whose run / frames / K18 blocks differ: 0

## secondary (numbers in ext2_results_v1.json)

- S1 D2: BA_R 0.7712, BA_A 0.5856, ρ 0.3156 [0.2152, 0.5131]
- S2 DENSE run: True; excluded (missing member): 0
  - DENSE_6: BA_R 0.7680, BA_A 0.5835, ρ 0.3116 —
  - DENSE-INT_6: BA_R 0.6916, BA_A 0.4827, ρ -0.0901 —
  - DENSE-OCC_6: BA_R 0.7843, BA_A 0.6059, ρ 0.3724 —
  - DENSE_12: BA_R 0.7581, BA_A 0.6469, ρ 0.5693 [0.2309, 0.5915]
  - DENSE-INT_12: BA_R 0.6975, BA_A 0.4998, ρ -0.0011 [-0.1432, 0.2537]
  - DENSE-OCC_12: BA_R 0.7725, BA_A 0.6395, ρ 0.5119 [0.2801, 0.6069]
  - DENSE_24: BA_R 0.7766, BA_A 0.6465, ρ 0.5296 —
  - DENSE-INT_24: BA_R 0.6840, BA_A 0.5111, ρ 0.0603 —
  - DENSE-OCC_24: BA_R 0.7929, BA_A 0.6507, ρ 0.5145 —
- S3 SCALE1 BA 0.7776 [0.7466, 0.8096]; SCALE3 BA 0.7812 [0.7470, 0.8105]; AUC (a) 0.8614 [0.8331, 0.8882], (b) 0.8574 [0.8285, 0.8860]
  - note (amendment 1-1): SCALE1 は 1 次元である。3.1 の識別(学習側での標準化と、cosine の最近傍)は、
1 次元では、学習側の平均を閾値にした分類になる。2 つの重心が同じ符号になると、
全員が同じ性別と予測され、BA は 0.5 になる。この場合の 0.5 は、大きさと性別の
関係が弱いことを意味しない。
- S4 EMB mean Pearson: R {'pearson_all': 0.979852104439206, 'pearson_study_weighted': 0.9908287818418798}, A {'pearson_all': 0.3371848704571324, 'pearson_study_weighted': 0.6466930341144498}
- S5 residual EMB (R) mean BA 0.5624 [0.5326, 0.6095]
- S6 RAND mean: BA_R 0.5592, BA_A 0.6356
- S8 HCPYA native mean ρ 0.4082; mni mean ρ 0.3689

