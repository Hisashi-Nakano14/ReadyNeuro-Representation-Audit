# datasets/

`datasets.tsv` lists every dataset with one row per accession number. `file_lists/` contains the lists of the files that were downloaded.

| Column | Meaning |
|---|---|
| `accession`, `name`, `license` | From the `dataset_description.json` of the dataset |
| `snapshot` | OpenNeuro snapshot behind the data used here |
| `snapshot_basis` | How the snapshot is known (see below) |
| `doi_in_description` | DOI given in the `dataset_description.json` that was read |
| `doi_of_snapshot` | DOI of the snapshot used, if the DOI in the description refers to it; otherwise `not recorded` |
| `n_rigid_level`, `n_paired`, `n_other` | Number of participants in the rigid-level analysis, the paired analysis and other uses |
| `role` | Stage of the study |
| `source` | Records from which the row was made |

`snapshot_basis`:

- `latest at download`: the scripts downloaded the current files of the public bucket and recorded the latest snapshot at that time. The snapshot was not requested by number.
- `inferred`: the exploratory stage used inputs released by the developers of the model. The snapshot was inferred as the latest one created before the sampling date in the manifest of the developers. The versions that the developers actually read are not documented.
- `inferred, ambiguous`: as above, but another snapshot was created between the sampling and the release.

For the exploratory studies the descriptions were read on 27 November 2026. For ds003346, ds003592, ds004169, ds005613, ds005713, ds007286 and ds007522 the DOI in the description refers to another version than the inferred snapshot.

Items that could not be found in the records are given as `not recorded`. Nothing was filled in by assumption. The HCP-YA data were not obtained in this study; only model weights trained on them by the developers were used.

## File lists

| File | Content |
|---|---|
| `file_lists/ext1_fetch_manifest_v2.csv` | 9,415 files (614.6 GB) of the ten preregistered studies, 681 participants |
| `file_lists/ds007857_fetch_manifest_v2.csv` | 2,686 files (61.7 GB) of ds007857, 299 participants |

Both are unchanged copies of the lists that the download scripts wrote and used. Columns: `study`, `subject`, `role` (T1-weighted image, functional run, JSON sidecar, dataset file), `key` (path in the public OpenNeuro bucket), `bytes`, `etag` (for all files the MD5 checksum), `etag_kind`, `last_modified`, `local_path` (path on the original computer) and, in the first list, `in_v1` (whether the file was already in the first list, which was restricted to resting-state runs and T1-weighted images). The lists contain no sex, age or other participant data. For the exploratory stage, which used inputs released by the developers, there is no such list.

`datasets.tsv` replaces the table in release candidate 1 (Japanese notes, one column for snapshot and status). The values are the same.
