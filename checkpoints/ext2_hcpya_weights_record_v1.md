# EXT2 pilot v1, A7: hcpya weights and model card record

- Created 2026-12-08 by CC (instruction `artifacts/CC_instruction_ext2_pilot_v1.md`, A7).
- Script: `scripts/ext2_hcpya_weights_fetch_v1.py`.
- Raw result: `artifacts/ext2_hcpya_weights_v1.json`.
- No data was read and no forward pass was run.
- These weights are fetched and fixed here only. **Whether hcpya seed43 and seed44 are used in the analysis is decided by the preregistration (decision, instruction section 2).**

## 1. Fetch

- Repository: `medarc/CortexMAE-ReadyNeuro`.
- Pinned revision: `42a31cfb053703cd5d20620699d79d6672ba14a4`.
- Route: `huggingface_hub.hf_hub_download(..., revision=<pinned>, cache_dir=/data1/test/readyneuro/ext2/hf_cache)`. This is the same route as the b31 and ext1 weights.
- seed42 of both models was fetched in the feasibility step and is only re-verified here.
- Fetched today (2026-12-08 11:3x JST): `hcpya-native/seed43`, `hcpya-native/seed44`, `hcpya-mni/seed43`, `hcpya-mni/seed44`.
  - Each was `config.yaml` plus `model.safetensors`, 1,211,731,968 bytes per weights file.
  - About 11–17 s per weights file. The requests were unauthenticated (no token was used).

## 2. Verification (all 6)

The checks are the same as the frozen `verify_checkpoint`:
- sha256 of the weights equals the value in `MANIFEST_42a31cfb.tsv` and the LFS oid in the pinned tree (`/data1/test/readyneuro/sources/hf_model_card/`).
- The git blob sha1 of `config.yaml` equals the pinned tree.
- safetensors metadata step is 200000, and there are 196 tensors.
- Strict `fmrifm.checkpoint.load_weights` succeeds into `fmrifm.model.build_model(config.yaml)` on the CPU (torch 2.11.0+cu128, CUDA hidden).

| folder | MANIFEST run | weights sha256 | tensors | step | sha = MANIFEST / = tree / config blob = tree | strict load (CPU) |
|---|---|---|---:|---:|---|---|
| hcpya-native/seed42 | hcp-native-s42 | `4f8d8d3fcf34d9493b2002f01666d209477223eebf97f36e844a452fad3a8457` | 196 | 200000 | yes / yes / yes | ok |
| hcpya-native/seed43 | hcp-native-s43 | `1c3962718e8b40f26e1de00cc68a16616f0a8a6de7ee3e82f70765c0334e8cfc` | 196 | 200000 | yes / yes / yes | ok |
| hcpya-native/seed44 | hcp-native-s44 | `799bd55ed0a6820bd164f5e83f6d37dd4cb0f98259cc897b9333cf44398f647d` | 196 | 200000 | yes / yes / yes | ok |
| hcpya-mni/seed42 | hcp-mni-s42 | `3cc3b645ae7ad5fa74702c6f30ed3090a0b639b92f3167a62776cb4467115de0` | 196 | 200000 | yes / yes / yes | ok |
| hcpya-mni/seed43 | hcp-mni-s43 | `232d14f8bd34268dc0aa47ca335e6afe374b4879d33e36c004b24293526dfa77` | 196 | 200000 | yes / yes / yes | ok |
| hcpya-mni/seed44 | hcp-mni-s44 | `10c1045d8bbb2c190437915cd63a0b3f99c12f536f72bee7286b9281fdd20a61` | 196 | 200000 | yes / yes / yes | ok |

The `config.yaml` of all six are byte-identical (`diff` shows no difference). The model and the `preproc` section are therefore the same: `patch_valid_fraction_threshold: 0.1`, `clip_value: 3.0`, `clip_frames: 16`.

## 3. Model card quotes

Source: `/data1/test/readyneuro/sources/hf_model_card/README_42a31cfb.md`. This is the README at the pinned revision; sha256 `a92237974a17ca642feb91ce4553c03bdff0ae88b5f86667008516ca4d970004`. Line numbers refer to that file. Quotes are verbatim.

### 3.1 Training data of the two models (subjects, hours, seeds)

Lines 51–60 (table, two rows quoted with the header):

> | folder | pretraining corpus | preparation | stored BOLD hours | seeds | runs |
> |---|---|---|---:|---|---:|
> | `hcpya-native/` | HCP-YA, 880 participants | native | 1,482 | 42, 43, 44 | 3 |
> | `hcpya-mni/` | HCP-YA, 880 participants | MNI (HCP minimal preprocessing) | 1,482 | 42, 43, 44 | 3 |

Lines 13–15:

> The `hcpya-*` runs, pretrained on HCP-YA, are the paper's ablations.

Lines 129–130:

> All 19 runs use one recipe (`configs/model.yaml`). Only the corpus and the seed differ.

Lines 62–63:

> The 1,520 h subset matches HCP-YA in hours.

**Are the two models a pair?** As far as the card states, yes.
- They have the same participant count (880).
- They have the same stored hours (1,482).
- They have the same seeds (42, 43, 44).
- They use the same recipe.
- The preparation is the only stated difference.

The card does **not** say in so many words that the two used the identical set of HCP-YA runs. It gives the same numbers for both. (CC's reading; not a quote.)

### 3.2 Preprocessing of the `hcpya-mni` training input

Lines 37–39:

> - Pretrained on native-space fMRI: volumes are rigidly aligned to a 2 mm MNI152NLin2009cAsym grid,
>   without nonlinear normalization. The `hcpya-mni` runs are the exception. They use the HCP
>   minimally preprocessed volumes, which are nonlinearly normalized to MNI space.

Lines 108–110 (inputs, for all models):

> Inputs follow the training preprocessing: 1 s frames, each voxel z-scored within its run, then each
> frame z-scored across the subject's cortical grey-matter voxels, voxels outside that mask set to 0,
> only patches with more than 10% cortical grey matter kept, and values clipped to ±3.

### 3.3 Statements on inputs prepared differently from the paper

Lines 179–180 (Limitations):

> - The models expect the paper's preparation: a 2 mm grid, 1 s frames and patches from a cortical
>   grey-matter mask. Other preparations are untested.

Lines 116–117 (Brainmarks plugins):

> The plugin name selects which preparation of the benchmark data
> to evaluate on, and every folder works with both.

Lines 151–154 (Evaluation):

> Table 1 covers the
> `hcpya-mni`, `hcpya-native`, `readyneuro-1520h` and `readyneuro-22373h` runs on MNI-normalized
> benchmark scans; Appendix Table 6 covers all eight folders on both MNI-normalized and native-space
> benchmark scans.

The card says nothing about inputs that are *affinely* (not nonlinearly) aligned to MNI. The EXT2 affine input (`MNI152NLin2009cAsym_affine`) is therefore one of the "other preparations" that are untested. (CC's reading; not a quote.)

### 3.4 Other passages relevant to the use of the hcpya models

Lines 165–166:

> Users of the `hcpya-*` models should follow the
> [WU-Minn HCP Open Access Data Use Terms](...).

Lines 174–176:

> - The `hcpya-*` models were pretrained on HCP-YA runs that include the Task21 probe's training
>   participants; only its validation and test participants are held out. Use the Brainmarks splits
>   when evaluating them on HCP-YA.

Line 184 (License):

> The weights are released under CC BY-NC 4.0.
