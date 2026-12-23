"""Post-hoc descriptive decodability baselines (instruction v2, section D). Library only.

D1 metadata acquisition signatures, D2 18 simple statistics per clip, D3 random-init state-dict hashing,
D4 materiality rules. Nothing here is run on real data from this repository state.
"""

from __future__ import annotations

import hashlib
from collections import Counter

import numpy as np

MATERIAL = 10 / 105          # 0.095238..., ten subjects of the 105-subject cohort
RANDOM_INIT_SEEDS = (101, 202, 303, 404, 505)
D2_FEATURES = ["mean", "sd", "median", "q05", "q25", "q75", "q95", "frac_le_-2.99", "frac_ge_2.99",
               "mean_abs_dt", "sd_dt", "n_patches", "coord_mean_x", "coord_mean_y", "coord_mean_z",
               "coord_sd_x", "coord_sd_y", "coord_sd_z"]


# --------------------------------------------------------------------------- D1
def acquisition_signatures(study_meta: dict) -> dict:
    """study_meta: {study: {"RepetitionTime": .., "Manufacturer": .., "ManufacturersModelName": ..,
    "MagneticFieldStrength": ..}}; missing values must be passed as None and are kept as 'missing'."""
    fields = ["RepetitionTime", "Manufacturer", "ManufacturersModelName", "MagneticFieldStrength"]
    sig = {s: tuple("missing" if m.get(f) in (None, "") else str(m[f]) for f in fields) for s, m in study_meta.items()}
    counts = Counter(sig.values())
    return {"signatures": {s: list(v) for s, v in sig.items()},
            "n_unique_signature_studies": sum(1 for s in sig if counts[sig[s]] == 1),
            "max_studies_sharing_signature": max(counts.values()),
            "per_field_unique_count": {f: len({v[i] for v in sig.values()}) for i, f in enumerate(fields)},
            "missing_pattern": dict(Counter(tuple(x == "missing" for x in v) for v in sig.values()))}


# --------------------------------------------------------------------------- D2
def simple_stats_clip(x: np.ndarray, coord: np.ndarray) -> np.ndarray:
    """x: preprocessed clip as fed to the encoder [T=16, N, 216] (zero-filled out-of-mask voxels included);
    coord: [N, 3] world mm. Returns the 18 fixed features (float64)."""
    x = np.asarray(x, dtype=np.float64)
    coord = np.asarray(coord, dtype=np.float64)
    if x.ndim != 3 or coord.ndim != 2 or coord.shape[1] != 3 or x.shape[1] != coord.shape[0]:
        raise ValueError("x must be [T, N, P] and coord [N, 3]")
    v = x.ravel()
    q05, q25, med, q75, q95 = np.quantile(v, [0.05, 0.25, 0.5, 0.75, 0.95])
    dt = np.diff(x, axis=0).ravel()
    return np.array([v.mean(), v.std(ddof=0), med, q05, q25, q75, q95, (v <= -2.99).mean(), (v >= 2.99).mean(),
                     np.abs(dt).mean(), dt.std(ddof=0), float(coord.shape[0]),
                     *coord.mean(0), *coord.std(0, ddof=0)], dtype=np.float64)


def simple_stats_subject(clips: list[tuple[np.ndarray, np.ndarray]]) -> np.ndarray:
    return np.mean([simple_stats_clip(x, c) for x, c in clips], axis=0)


# --------------------------------------------------------------------------- D3
def state_dict_sha256(state_dict) -> str:
    """sha256 over (key, dtype, shape, raw bytes) of every tensor in sorted key order."""
    h = hashlib.sha256()
    for k in sorted(state_dict):
        t = state_dict[k].detach().cpu().contiguous()
        h.update(k.encode())
        h.update(str(t.dtype).encode())
        h.update(str(tuple(t.shape)).encode())
        h.update(t.numpy().tobytes())
    return h.hexdigest()


def build_random_init_encoder(config, seed: int):
    """Same architecture as the pretrained encoder, random init with a fixed seed; NO weights loaded."""
    import random

    import torch

    from fmrifm.model import build_model

    torch.manual_seed(seed)
    np.random.seed(seed)
    random.seed(seed)
    model = build_model(config)
    return model, state_dict_sha256(model.encoder.state_dict())


# --------------------------------------------------------------------------- D4
def judge_simple_stats(pretrained_ba: float, simple_ba: float) -> str:
    """One-sided reading (v2): low simple-stat accuracy does not mean the input lacks study information."""
    if pretrained_ba - simple_ba < MATERIAL:
        return "no material separation at this sample size"
    return "simple statistics below pretrained; not interpreted"


def judge_random_init(pretrained_ba: float, random_bas) -> str:
    random_bas = list(random_bas)
    if len(random_bas) != len(RANDOM_INIT_SEEDS):
        raise ValueError("need one balanced accuracy per random-init seed")
    diffs = [pretrained_ba - r for r in random_bas]
    mean_diff = pretrained_ba - float(np.mean(random_bas))
    if mean_diff >= MATERIAL and sum(d > 0 for d in diffs) >= 4:
        return "materially above random-init baseline"
    return "not materially separated"
