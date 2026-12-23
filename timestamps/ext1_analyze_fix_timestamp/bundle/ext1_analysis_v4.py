#!/usr/bin/env python
"""ext1 analysis v4 (amendment artifacts/ext1_analysis_code_amendment_v4.md; v1, v2 and v3 kept unchanged). The only
change from v3 in what runs:
  * study_manufacturers (H3, Manufacturer per study) no longer imports _parse_bids_name from readyneuro.openneuro. That
    module imports nibabel (and, through readyneuro.io, s3fs), which the analysis environment (b31-probe) does not
    have; on 2026-12-07 the analyze stage stopped there (ModuleNotFoundError, no result written). The pure function
    _parse_bids_name and the regular expression _ENTITY it uses are copied verbatim from ReadyNeuro commit 23ddb77
    (MIT license), below study_manufacturers;
  bookkeeping: CODE_TAG = ext1-analysis-code-freeze-v4; the b31 validation writes to artifacts/ext1_code_validation_v4/;
  `import re` (used by the copied regular expression).

ext1 analysis v3 (amendment artifacts/ext1_analysis_code_amendment_v3.md; v1 and v2 kept unchanged). Changes from
v2, all in the memory handling (what is read, selected, computed and decided is unchanged):
  * every stage that streams the ext1 shards (select, extract, features) runs inside ShardCacheRelease: before a shard
    is opened, the page cache of the shards streamed before it is released (posix_fadvise DONTNEED; the files and the
    bytes read from them do not change), and the rest is released when the stage ends. In v2 the cache of every shard
    read stayed in memory; the 648 ext1 shards are 391 GB (> 251 GB RAM), and on 2026-12-04 the select stage filled the
    page cache until memory reclaim stalls made systemd-oomd kill the desktop session (incident
    artifacts/ext1_incident_20261204_oom_v1.md);
  * select is split into select_subjects() (the v2 loop, unchanged calls) so that the b31 check runs the same code;
    it prints a progress line every 25 subjects (log only; the output files are those of v2);
  * new subcommand validate-select-b31 (b31 105 subjects: selection CSVs and qc_subject output vs the frozen record,
    every forwarded input x and coord vs the frozen record; writes only to artifacts/ext1_code_validation_v3/);
  * the extraction guard requires the tag ext1-analysis-code-freeze-v3.

ext1 analysis v2 (amendment artifacts/ext1_analysis_code_amendment_v1.md; v1 kept unchanged). Changes from v1, all
in the GPU handling of the extraction (selection, features, probes, decisions unchanged):
  * the frozen pilot main() (scripts/b31_extract_embeddings.py) has its own check CUDA_VISIBLE_DEVICES == "1"; v2 binds
    CUDA to the physical GPU chosen at launch (CUDA_VISIBLE_DEVICES=0|1, PCI bus order) BEFORE that check and then
    presents "1" to the frozen check only (the device mapping is fixed once CUDA is initialised; same method as the
    earlier b31_extract_13ckpt.py bind_gpu). The launch value, the value presented, and the GPU UUID before and after
    the run are recorded;
  * the GPU equivalence check writes one tree per physical GPU and `gpu-check-decide` applies the rule of
    artifacts/ext1_run_plan_v2.md (both match -> both GPUs; one -> that GPU only; none -> no extraction).

ext1 analysis (preregistration artifacts/ext1_prereg_plan_v1.md, tag ext1-prereg-freeze-v1; implementation
interpretations artifacts/ext1_prereg_interpretations_v1.md). Frozen b31 functions are called unchanged.

Subcommands (run plan: artifacts/ext1_run_plan_v1.md)
  select                      (.venv, CPU)    frozen run/clip selection on the ext1 shards; retention + STOP rule
  extract --gpu N --part P    (.venv, USER, GPU N)  13 checkpoints + 5 random-init seeds, half each (P = 0 / 1)
  gpu-check                   (.venv, USER, GPU from CUDA_VISIBLE_DEVICES)  pilot 5 subjects x 2 checkpoints
  gpu-check-compare --gpu=N   (CPU)           that GPU's tree vs the pilot, bitwise
  gpu-check-decide            (CPU)           rule over both GPUs' latest reports
  verify                      (.venv, CPU)    completeness, sha256 manifest, NaN, determinism, weights, random-init hash
  features                    (.venv, CPU)    D2 + Q1 (absolute: out-of-range coordinates to the edge cells)
  analyze                     (b31-probe, CPU, <= 8 processes)  folds, H1, H2, H3, descriptive, decision
  validate-features / validate-probe-sex / validate-select-b31   (on b31; writes only to the validation folder VAL)
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
sys.path.insert(0, str(REPO / "scripts"))

PREREG_TAG = "ext1-prereg-freeze-v1"
CODE_TAG = "ext1-analysis-code-freeze-v4"
EXTERNAL_RECORD = ART / "ext1_prereg_external_record_v1.md"
GUARD = "--i-am-the-user-starting-a-long-job"
EXT1 = Path("/data1/test/readyneuro/ext1")
SHARDS = EXT1 / "build" / "shards" / "train" / "native"
WORK = EXT1 / "build" / "work"
MIRROR = EXT1 / "raw" / "openneuro.org"
COHORT_CSV = ART / "ext1_cohort_subjects_v1.csv"
RES = ART / "ext1_results"
SEL = RES / "selection"
VAL = ART / "ext1_code_validation_v4"
EMB = Path("/data1/test/readyneuro/embeddings/ext1_v1")
EMB_RANDOM = Path("/data1/test/readyneuro/embeddings/ext1_v1_random_init")
FEAT = Path("/data1/test/readyneuro/baselines/ext1_v1")
GPU_CHECK_ROOT = Path("/data1/test/readyneuro/embeddings/ext1_gpu_check_v2")      # + /gpu<physical index>
PILOT_EMB = Path("/data1/test/readyneuro/embeddings/ext1_pipeline_pilot_v1")
PILOT_SEL = ART / "ext1_pipeline_pilot" / "selection"
PILOT_SHARDS = Path("/data1/test/readyneuro/ext1_pilot/build/shards/train/native")
B31_RANDOM = Path("/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1/random_init")
ARCH = "readyneuro-747h/seed42"
SEEDS = (101, 202, 303, 404, 505)
PILOT_CKPTS = ["readyneuro-747h/seed42", "readyneuro-22373h/seed42"]
FORBIDDEN = [Path("/data1/test/readyneuro/embeddings/b31_primary_v1"), Path("/data1/test/readyneuro/embeddings/b31_posthoc_baseline_v1"),
             Path("/data1/test/readyneuro/embeddings/b31_reextract_qc_v1"), Path("/data1/test/readyneuro/embeddings/b31_q5_holdout_extension_v1"),
             Path("/data1/test/readyneuro/embeddings/b31_q5_pilot_equiv_v1"), PILOT_EMB, Path("/data1/test/readyneuro/raw"),
             Path("/data1/test/readyneuro/baselines/b31_primary_v1"), Path("/data1/test/readyneuro/baselines/b31_posthoc_q1_v1")]
MATERIAL, H2_BA, H2_DIFF, P_MAX, TOL = 0.095238, 0.60, 0.05, 0.05, 1e-12
N_OUTER, N_INNER, N_PERM = 5, 4, 1000
SEED_U1, SEED_H3, SEED_H2 = 41001, 41004, 41005
F_MIN = M_MIN = 5
MIN_STUDIES = 8


# ============================================================================= pure (unit-tested)
def h(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def outer_folds(rows: list[dict]) -> dict:
    """rows: {study, subject, sex}. Per study x sex stratum: sha256(study|subject|sex|ext1-fold-v1) ascending -> i mod 5."""
    out, strata = {}, {}
    for r in rows:
        strata.setdefault((r["study"], r["sex"]), []).append(r)
    for (st, sx), rs in strata.items():
        for i, r in enumerate(sorted(rs, key=lambda r: h(f"{r['study']}|{r['subject']}|{r['sex']}|ext1-fold-v1"))):
            out[(r["study"], r["subject"])] = i % N_OUTER
    return out


def inner_folds(rows: list[dict], outer: dict, held_out: int) -> dict:
    """Training side of outer fold `held_out` only; per stratum sha256(...|ext1-inner-v1) ascending -> i mod 4."""
    out, strata = {}, {}
    for r in rows:
        if outer[(r["study"], r["subject"])] != held_out:
            strata.setdefault((r["study"], r["sex"]), []).append(r)
    for rs in strata.values():
        for i, r in enumerate(sorted(rs, key=lambda r: h(f"{r['study']}|{r['subject']}|{r['sex']}|ext1-inner-v1"))):
            out[(r["study"], r["subject"])] = i % N_INNER
    return out


def retained_studies(included: list[dict]) -> list[str]:
    by = {}
    for r in included:
        by.setdefault(r["study"], {"F": 0, "M": 0})[r["sex"]] += 1
    return sorted(s for s, c in by.items() if c["F"] >= F_MIN and c["M"] >= M_MIN)


def stop_label(n_retained: int) -> str:
    return "EXT1 = STOP" if n_retained < MIN_STUDIES else "EXT1 = PROCEED"


def normalize_manufacturer(value) -> str | None:
    if value is None:
        return None
    v = str(value).strip().upper()
    if "SIEMENS" in v:
        return "Siemens"
    if "PHILIPS" in v:
        return "Philips"
    if v.startswith("GE"):
        return "GE"
    return None


def h1_rule(pre: dict, rnd: dict, d2: float, q1abs: float, q1norm: float) -> dict:
    """pre: ckpt -> BA (13); rnd: seed -> BA (5)."""
    import numpy as np

    rmean = float(np.mean(list(rnd.values())))
    per = {}
    for ck, b in pre.items():
        a = (b - rmean >= MATERIAL - TOL) and sum(b - r > 0 for r in rnd.values()) >= 4
        bb = b - d2 >= MATERIAL - TOL
        c = b - max(q1abs, q1norm) >= MATERIAL - TOL
        per[ck] = {"a": bool(a), "b": bool(bb), "c": bool(c)}
    n = {k: sum(v[k] for v in per.values()) for k in ("a", "b", "c")}
    ok = all(n[k] >= 7 for k in ("a", "b", "c"))
    return {"per_checkpoint": per, "counts": n, "random_init_mean": rmean,
            "label": "H1 CONFIRMED" if ok else "H1 NOT CONFIRMED"}


def h2_rule(d2_ba: float, d2_p: float, pre: dict) -> dict:
    a = d2_ba >= H2_BA - TOL and d2_p <= P_MAX + TOL
    per = {ck: bool(b - d2_ba < H2_DIFF) for ck, b in pre.items()}
    nb = sum(per.values())
    ok = bool(a and nb >= 7)
    return {"a": bool(a), "b_per_checkpoint": per, "b_count": nb, "label": "H2 CONFIRMED" if ok else "H2 NOT CONFIRMED"}


def asymmetry(h1: str, h2: str) -> str:
    return "ASYMMETRY CONFIRMED" if (h1 == "H1 CONFIRMED" and h2 == "H2 CONFIRMED") else "ASYMMETRY NOT CONFIRMED"


def guard_reasons(tag_list: set[str], record_text: str | None) -> list[str]:
    """Missing conditions for the extraction (all three are required)."""
    out = []
    if PREREG_TAG not in tag_list:
        out.append(f"tag {PREREG_TAG} missing")
    if CODE_TAG not in tag_list:
        out.append(f"tag {CODE_TAG} missing")
    if not record_text or "検証の結果" not in record_text or "Verification: OK" not in record_text:
        out.append(f"{EXTERNAL_RECORD.name}: no verified timestamp record")
    return out


def fewshot_ext1(X, keys, labels, outer: dict, m: int) -> list[str]:
    """I6: for test fold k, per study the first m training-fold subjects by sha256(study|subject|ext1-fewshot-v1)."""
    import numpy as np

    import b31_posthoc_set3_v1 as s3

    X = np.asarray(X, dtype=np.float64)
    labels = np.asarray(labels, dtype=object)
    fold = np.array([outer[k] for k in keys])
    pred = np.empty(len(keys), dtype=object)
    for k in range(N_OUTER):
        te = np.where(fold == k)[0]
        pool = [i for i in np.where(fold != k)[0]]
        tr = []
        for st in sorted(set(labels[pool].tolist())):
            cand = sorted((i for i in pool if labels[i] == st), key=lambda i: h(f"{keys[i][0]}|{keys[i][1]}|ext1-fewshot-v1"))
            tr += cand[:m]
        tr = np.array(sorted(tr))
        tf = s3.fit_standardizer(X[tr])
        Ztr = tf(X[tr])
        classes = sorted(set(labels[tr].tolist()))
        cents = np.stack([Ztr[labels[tr] == c].mean(0) for c in classes])
        pred[te] = s3.nearest_centroid(cents, classes, tf(X[te]))
    return [str(p) for p in pred]


def clip_to_abs_range(coord):
    import numpy as np

    import b31_posthoc_q1_v1 as q1
    c = np.asarray(coord, dtype=np.float64)
    return np.clip(c, q1.ABS_LO, q1.ABS_HI), int(np.sum(np.any((c < q1.ABS_LO) | (c > q1.ABS_HI), axis=1)))


# ============================================================================= shared helpers
def tags() -> set[str]:
    return set(subprocess.run(["git", "-C", str(REPO), "tag", "-l"], capture_output=True, text=True).stdout.split())


def require_tags(*need):
    have = tags()
    miss = [t for t in need if t not in have]
    if miss:
        sys.exit(f"refusing: tag(s) {miss} missing")


def _inside(p: Path, r: Path) -> bool:
    p, r = p.resolve(), r.resolve()
    return p == r or r in p.parents


def assert_safe(root: Path):
    for f in FORBIDDEN:
        if _inside(root, f) or _inside(f, root):
            sys.exit(f"refusing: {root} overlaps the frozen tree {f}")


def write_once(path: Path, obj) -> Path:
    if path.exists():
        sys.exit(f"{path} exists; each analysis is run once")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, default=str))
    return path


def save_report(path_stem: Path, obj: dict) -> Path:
    """Never overwrite: the report gets a timestamped name; a pointer file names the latest."""
    path_stem.parent.mkdir(parents=True, exist_ok=True)
    p = path_stem.with_name(f"{path_stem.name}.{dt.datetime.now().strftime('%Y%m%dT%H%M%S')}.json")
    p.write_text(json.dumps(obj, indent=1, default=str))
    path_stem.with_name(path_stem.name + ".latest").write_text(p.name + "\n")
    return p


def sha256_file(p: Path) -> str:
    x = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            x.update(b)
    return x.hexdigest()


# ============================================================================= page cache (v3: memory handling only)
def release_file_cache(path) -> bool:
    """posix_fadvise(DONTNEED) on the whole file: its clean page-cache pages are dropped. Neither the file nor anything
    later read from it changes (a later read comes from the disk again)."""
    try:
        fd = os.open(str(path), os.O_RDONLY)
    except OSError:
        return False
    try:
        os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


class ShardCacheRelease:
    """While active, ShardReader.sample_stream(url) first releases the page cache of the shards streamed before it, so
    at most the shard being read stays cached; leaving the block releases the rest and restores the original method.
    The samples are exactly those of the original sample_stream (it is called unchanged)."""

    def __init__(self, release=None):
        self.release = release or release_file_cache
        self.pending: list[str] = []
        self.n_streamed = 0
        self.n_released = 0

    def _release_pending(self):
        for url in self.pending:
            if "://" not in url and not url.startswith("pipe:") and self.release(url):
                self.n_released += 1
        self.pending = []

    def __enter__(self):
        from fmrifm.pretrain_data import ShardReader

        self._cls, self._orig = ShardReader, ShardReader.__dict__["sample_stream"]
        orig, me = self._orig, self

        def sample_stream(reader, url):
            me._release_pending()
            me.pending.append(str(url))
            me.n_streamed += 1
            return orig(reader, url)
        ShardReader.sample_stream = sample_stream
        return self

    def __exit__(self, *exc):
        self._cls.sample_stream = self._orig
        self._release_pending()
        return False


def peak_rss_gib() -> float:
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20


def cohort_sex() -> dict:
    return {(r["study"], r["subject"]): r["sex"] for r in csv.DictReader(open(COHORT_CSV)) if r["eligible"] == "True"}


# ============================================================================= select (.venv)
def ext1_manifest() -> dict:
    """{key: {"runs": [...]}} from the driver's per-subject work items (qc_subject's run list)."""
    out = {}
    for p in sorted(WORK.glob("*/results/subjects.json")):
        for it in json.loads(p.read_text())["items"]:
            out[it["key"]] = {"runs": it["sources"]["runs"], "shard": it["key"]}
    return out


def select_subjects(bases: list[dict], manifest: dict, shards_dir: Path, cohort: str, available=None, keep_qc=False):
    """The v2 selection loop (frozen qc_subject + select_rows, same order), inside ShardCacheRelease.
    Returns (run rows, K18 clip rows, K16 clip rows, excluded rows, {shard: (qc, runs)} if keep_qc)."""
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import build_sampler

    import b31_posthoc_q5_v1 as q5
    import b31_primary_v1 as pv

    fz = q5._load("b31_freeze", REPO / "scripts/b31_primary_v1_freeze.py")
    pv.SHARDS = shards_dir
    config = parse_config(["--config", str(REPO / "configs/model.yaml")])
    sampler = build_sampler(config)
    min_patches = config.data.context_patches + config.data.target_patches
    rows, c18, c16, excluded, qc_runs = [], [], [], [], {}
    t0 = time.time()
    with ShardCacheRelease() as rel:
        for n, base in enumerate(bases, 1):
            if available is not None and not available(base):
                excluded.append({**base, "reason": "no preprocessed shard"})
                continue
            qc, runs = pv.qc_subject(base["shard"], manifest, config, sampler, min_patches)
            if keep_qc:
                qc_runs[base["shard"]] = (qc, runs)
            row, a, b, reason = q5.select_rows(base, qc, runs, cohort, fz)
            if row is None:
                excluded.append({**base, "reason": reason})
            else:
                rows.append(row)
                c18 += a
                c16 += b
            if n % 25 == 0 or n == len(bases):
                print(f"[select] {n}/{len(bases)} {time.time() - t0:.0f}s peak_rss={peak_rss_gib():.2f}GiB "
                      f"shards_released={rel.n_released}", flush=True)
    print(f"[select] page cache released for {rel.n_released} of {rel.n_streamed} shards streamed", flush=True)
    return rows, c18, c16, excluded, qc_runs


def cmd_select():
    require_tags(PREREG_TAG, CODE_TAG)
    import b31_posthoc_q5_v1 as q5

    if SEL.exists():
        sys.exit(f"{SEL} exists; selection is run once")
    manifest = ext1_manifest()
    sex = cohort_sex()
    bases = []
    for (st, sub), sx in sorted(sex.items()):
        key = f"{st}__{sub.removeprefix('sub-')}"
        bases.append({"study": st, "subject": sub, "shard": key, "ranking_sha256": h(f"{st}|{sub}|ext1"), "rank_within_study": ""})
    rows, c18, c16, excluded, _ = select_subjects(
        bases, manifest, SHARDS, "ext1",
        available=lambda b: (SHARDS / f"{b['shard']}.tar.done").exists() and b["shard"] in manifest)
    SEL.mkdir(parents=True)
    q5.write_csv(SEL / "final_runs.csv", rows, q5.RUN_COLUMNS)
    q5.write_csv(SEL / "final_clips_k18.csv", c18, q5.CLIP_COLUMNS)
    q5.write_csv(SEL / "final_clips_k16.csv", c16, q5.CLIP_COLUMNS)
    q5.write_csv(SEL / "excluded.csv", excluded, ["study", "subject", "shard", "ranking_sha256", "rank_within_study", "reason"])
    included = [{"study": r["study"], "subject": r["subject"], "sex": sex[(r["study"], r["subject"])]} for r in rows]
    kept = retained_studies(included)
    by = {}
    for r in included:
        by.setdefault(r["study"], {"F": 0, "M": 0})[r["sex"]] += 1
    res = {"n_cohort": len(sex), "n_included": len(rows), "n_excluded": len(excluded), "included_by_study": by,
           "retained_studies": kept, "n_retained": len(kept), "stop_rule": stop_label(len(kept)),
           "n_analysed_subjects": sum(1 for r in included if r["study"] in kept),
           "rules": "qc_subject + run_rule_v2 + even_blocks (frozen, via b31_posthoc_q5_v1.select_rows)",
           "created": dt.datetime.now().astimezone().isoformat()}
    (SEL / "selection.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))
    print(f"[select] peak_rss={peak_rss_gib():.2f}GiB", flush=True)


def analysed(plan_runs=None) -> tuple[list[tuple[str, str]], list[str], list[dict]]:
    """Retained-study included subjects (sorted): keys, study labels, rows with sex."""
    sel = json.loads((SEL / "selection.json").read_text())
    if sel["stop_rule"] != "EXT1 = PROCEED":
        sys.exit("EXT1 = STOP: the retained studies are fewer than 8; no analysis")
    sex = cohort_sex()
    runs = [r for r in csv.DictReader(open(SEL / "final_runs.csv")) if r["study"] in sel["retained_studies"]]
    rows = sorted(({"study": r["study"], "subject": r["subject"], "sex": sex[(r["study"], r["subject"])]} for r in runs),
                  key=lambda r: (r["study"], r["subject"]))
    keys = [(r["study"], r["subject"]) for r in rows]
    return keys, [k[0] for k in keys], rows


# ============================================================================= extract (.venv, USER, GPU)
def models() -> list[tuple[str, object]]:
    import b31_posthoc_set2_v1 as s2
    return [("ckpt", c["id"]) for c in s2.plan13()] + [("random", s) for s in SEEDS]


def gpu_info() -> dict:
    """Replaces the frozen GPU-1-only check: one GPU, PCI bus order, index/name/UUID recorded and cross-checked."""
    vis = os.environ.get("CUDA_VISIBLE_DEVICES")
    if vis not in ("0", "1"):
        sys.exit("start with CUDA_VISIBLE_DEVICES=0 or 1 (one GPU)")
    if os.environ.get("CUDA_DEVICE_ORDER") != "PCI_BUS_ID":
        sys.exit("start with CUDA_DEVICE_ORDER=PCI_BUS_ID")
    import torch

    torch.cuda.init()                                      # binds the process to the launch-selected physical GPU
    if not torch.cuda.is_initialized():
        sys.exit("CUDA did not initialise")
    q = subprocess.run(["nvidia-smi", f"--id={vis}", "--query-gpu=index,name,uuid,pci.bus_id", "--format=csv,noheader"],
                       capture_output=True, text=True).stdout.strip().split(", ")
    props = torch.cuda.get_device_properties(0)
    t_uuid = "GPU-" + str(props.uuid) if hasattr(props, "uuid") else ""
    if t_uuid and q[2] != t_uuid:
        sys.exit(f"GPU identity mismatch: nvidia-smi {q[2]} vs torch {t_uuid}")
    return {"physical_gpu_index": int(vis), "device_name": torch.cuda.get_device_name(0), "nvidia_smi_uuid": q[2],
            "torch_uuid": t_uuid, "pci_bus_id": q[3], "cuda_device_order": "PCI_BUS_ID", "cuda_visible_devices_at_launch": vis,
            "gpu_mapping": "CUDA_VISIBLE_DEVICES at launch selects the physical GPU (PCI bus order); CUDA initialised before "
                           "the frozen checks"}


def present_to_frozen_guard(info: dict) -> dict:
    """The frozen pilot main() exits unless CUDA_VISIBLE_DEVICES == "1". After CUDA is initialised (gpu_info) the device
    mapping is fixed, so the variable is set to "1" for that check only. Recorded explicitly."""
    os.environ["CUDA_VISIBLE_DEVICES"] = "1"
    return info | {"cuda_visible_devices_presented_to_frozen_guard": "1",
                   "note": "extraction_run.json environment.CUDA_VISIBLE_DEVICES shows the value presented to the frozen "
                           "guard ('1'); the physical GPU is the one recorded in physical_gpu_index / nvidia_smi_uuid / "
                           "pci_bus_id / torch_uuid (launch value: cuda_visible_devices_at_launch)"}


def post_run_uuid() -> str:
    import torch
    props = torch.cuda.get_device_properties(0)
    return "GPU-" + str(props.uuid) if hasattr(props, "uuid") else ""


def gpu_decision(eq0, eq1) -> str:
    """Rule of the run plan v2 over the two physical GPUs' comparisons with the pilot (True / False / None = missing)."""
    if eq0 is None or eq1 is None:
        return "incomplete: both GPU checks are required"
    if eq0 and eq1:
        return "use both GPUs (0 and 1)"
    if eq0:
        return "use GPU 0 only"
    if eq1:
        return "use GPU 1 only"
    return "no extraction (neither GPU reproduces the pilot)"


def ext1_qa_clips(runs: list[dict], k18: dict) -> list[tuple[str, int]]:
    out = []
    for study in sorted({r["study"] for r in runs})[:3]:
        first = min((r for r in runs if r["study"] == study), key=lambda r: r["subject"])
        out.append((first["shard"], int(k18[first["shard"]][0]["block_index"])))
    return out


def _plan(sel_dir: Path, cohort: str, studies: list[str] | None):
    import b31_posthoc_q5_v1 as q5
    runs, k18, k16 = q5.plan_from(sel_dir, cohort)
    if studies is not None:
        runs = [r for r in runs if r["study"] in studies]
        k18 = {k: v for k, v in k18.items() if any(r["shard"] == k for r in runs)}
        k16 = {k: v for k, v in k16.items() if any(r["shard"] == k for r in runs)}
    return runs, k18, k16


def run_model(kind: str, ident, mode: str) -> dict:
    import b31_extract_13ckpt_v2 as wrap
    import b31_extract_embeddings as ex

    info = present_to_frozen_guard(gpu_info())
    if mode == "ext1":
        sel = json.loads((SEL / "selection.json").read_text())
        plan = _plan(SEL, "ext1", sel["retained_studies"])
        ex.SHARDS, ex.qa_clips = SHARDS, ext1_qa_clips
        pre_root, rnd_root = EMB, EMB_RANDOM
    else:                                                   # gpu-check: pilot 5 subjects, frozen qa_clips
        plan = _plan(PILOT_SEL, "primary", None)
        ex.SHARDS = PILOT_SHARDS
        pre_root = GPU_CHECK_ROOT / f"gpu{info['physical_gpu_index']}"
        rnd_root = pre_root / "random_init"
    for r in (pre_root, rnd_root):
        assert_safe(r)
    ex.frozen_plan = lambda: plan
    wrap.gpu_info = lambda: info                           # the frozen run_* functions record this dict
    wrap.EMBED_ROOT, wrap.RANDOM_ROOT, ex.EMBED_ROOT = pre_root, rnd_root, pre_root
    t0 = time.time()
    with ShardCacheRelease() as rel:
        res = wrap.run_checkpoint(ident) if kind == "ckpt" else wrap.run_random_init(int(ident))
    print(f"[ext1-extract] {kind}:{ident} page cache released for {rel.n_released} of {rel.n_streamed} shards streamed; "
          f"peak_rss={peak_rss_gib():.2f}GiB", flush=True)
    out_dir = (pre_root / ident) if kind == "ckpt" else (rnd_root / f"seed{ident}" / ARCH)
    after = post_run_uuid()
    info = info | {"post_run_torch_uuid": after, "same_gpu_after_run": (after == info.get("torch_uuid")) if after else None}
    if out_dir.exists():
        (out_dir / "ext1_run.json").write_text(json.dumps({"kind": kind, "id": ident, "mode": mode, "wall_seconds": time.time() - t0,
                                                          "n_subjects": len(plan[0]), "result": res, **info}, indent=1, default=str))
    if after and after != info.get("torch_uuid"):
        sys.exit(f"GPU changed during the run: {info.get('torch_uuid')} -> {after}")
    return res


def cmd_extract(argv):
    have = tags()
    rec = EXTERNAL_RECORD.read_text() if EXTERNAL_RECORD.exists() else None
    miss = guard_reasons(have, rec)
    if miss:
        sys.exit("refusing: " + "; ".join(miss))
    if GUARD not in argv:
        sys.exit(f"refusing to run: GPU job; the user starts it with {GUARD}")
    one = [a for a in argv if a.startswith("--model=")]
    if one:                                                # child: exactly one model in this process
        kind, ident = one[0].split("=", 1)[1].split(":", 1)
        print(json.dumps(run_model(kind, ident, "ext1"), default=str), flush=True)
        return
    part = next((int(a.split("=")[1]) for a in argv if a.startswith("--part=")), None)
    if part not in (0, 1):
        sys.exit("--part=0 or --part=1 (half of the 18 models each; GPU set by CUDA_VISIBLE_DEVICES)")
    if not (SEL / "selection.json").exists():
        sys.exit("refusing: run `select` first")
    todo = [m for i, m in enumerate(models()) if i % 2 == part]
    rcs = {}
    for kind, ident in todo:
        tag = f"{kind}:{ident}"
        print(f"[ext1-extract] part {part} {tag} start {dt.datetime.now().astimezone().isoformat()}", flush=True)
        rcs[tag] = subprocess.run([sys.executable, __file__, "extract", f"--model={tag}", GUARD]).returncode
        print(f"[ext1-extract] part {part} {tag} end {dt.datetime.now().astimezone().isoformat()} rc={rcs[tag]}", flush=True)
    ok = all(v == 0 for v in rcs.values())
    print(f"[ext1-extract] part {part} DONE" if ok else f"[ext1-extract] part {part} FAILED {rcs}", flush=True)


def cmd_gpu_check(argv):
    miss = guard_reasons(tags(), EXTERNAL_RECORD.read_text() if EXTERNAL_RECORD.exists() else None)
    if miss:
        sys.exit("refusing: " + "; ".join(miss))
    if GUARD not in argv:
        sys.exit(f"refusing to run: GPU job; the user starts it with {GUARD}")
    one = [a for a in argv if a.startswith("--model=")]
    if one:
        print(json.dumps(run_model("ckpt", one[0].split("=", 1)[1], "gpu-check"), default=str), flush=True)
        return
    rcs = {}
    for ck in PILOT_CKPTS:
        rcs[ck] = subprocess.run([sys.executable, __file__, "gpu-check", f"--model={ck}", GUARD]).returncode
        print(f"[ext1-gpu-check] {ck} rc={rcs[ck]}", flush=True)
    print("[ext1-gpu-check] DONE" if all(v == 0 for v in rcs.values()) else f"[ext1-gpu-check] FAILED {rcs}", flush=True)


def cmd_gpu_check_compare(argv):
    import numpy as np

    g = next((a.split("=", 1)[1] for a in argv if a.startswith("--gpu=")), None)
    if g not in ("0", "1"):
        sys.exit("gpu-check-compare --gpu=0 or --gpu=1")
    root = GPU_CHECK_ROOT / f"gpu{g}"
    out = {"gpu_tree": str(root), "pairs": [], "created": dt.datetime.now().astimezone().isoformat()}
    for ck in PILOT_CKPTS:
        a, b = root / ck / "clips", PILOT_EMB / ck / "clips"
        for p in sorted(b.glob("*.npz")):
            q = a / p.name
            eq = q.exists()
            if eq:
                with np.load(p) as x, np.load(q) as y:
                    eq = sorted(x.files) == sorted(y.files) and all(np.array_equal(x[k], y[k]) and x[k].dtype == y[k].dtype for k in x.files)
            out["pairs"].append({"checkpoint": ck, "file": p.name, "bitwise": bool(eq)})
        meta = json.loads((root / ck / "ext1_run.json").read_text()) if (root / ck / "ext1_run.json").exists() else {}
        out[f"{ck}_gpu"] = {k: meta.get(k) for k in ("physical_gpu_index", "device_name", "nvidia_smi_uuid", "pci_bus_id",
                                                     "cuda_visible_devices_at_launch", "post_run_torch_uuid", "same_gpu_after_run")}
    ids = {out[f"{ck}_gpu"].get("physical_gpu_index") for ck in PILOT_CKPTS}
    out["recorded_gpu_matches_tree"] = ids == {int(g)}
    out["all_bitwise"] = bool(len(out["pairs"]) == 10 and all(p["bitwise"] for p in out["pairs"]) and out["recorded_gpu_matches_tree"])
    p = save_report(RES / f"gpu_equivalence_gpu{g}", out)
    print(json.dumps({k: v for k, v in out.items() if k != "pairs"}, indent=1), f"\nreport {p}")


def cmd_gpu_check_decide():
    res = {}
    for g in ("0", "1"):
        ptr = RES / f"gpu_equivalence_gpu{g}.latest"
        res[g] = latest_report(RES / f"gpu_equivalence_gpu{g}") if ptr.exists() else None
    eq = {g: (r["all_bitwise"] if r else None) for g, r in res.items()}
    out = {"gpu0_all_bitwise": eq["0"], "gpu1_all_bitwise": eq["1"], "decision": gpu_decision(eq["0"], eq["1"]),
           "reports": {g: (RES / f"gpu_equivalence_gpu{g}.latest").read_text().strip() if res[g] else None for g in res},
           "gpus": {g: (r or {}).get("readyneuro-747h/seed42_gpu") for g, r in res.items()},
           "created": dt.datetime.now().astimezone().isoformat()}
    p = save_report(RES / "gpu_decision", out)
    print(json.dumps({k: v for k, v in out.items() if k != "gpus"}, indent=1), f"\nreport {p}")


# ============================================================================= verify (.venv)
def cmd_verify():
    import numpy as np

    import b31_posthoc_q5_v1 as q5
    import b31_posthoc_set2_v1 as s2

    sel = json.loads((SEL / "selection.json").read_text())
    runs, k18, k16 = _plan(SEL, "ext1", sel["retained_studies"])
    expected = {r["shard"] for r in runs}
    reg = {c["id"]: c for c in s2.plan13()}
    checks, manifest = [], {}

    def check(name, ok, detail=""):
        checks.append([name, bool(ok), detail])

    for kind, ident in models():
        d = (EMB / ident) if kind == "ckpt" else (EMB_RANDOM / f"seed{ident}" / ARCH)
        tag = ident if kind == "ckpt" else f"random_init/seed{ident}"
        if not (d / "extraction_run.json").exists():
            check(f"{tag}: extraction_run.json present", False)
            continue
        meta = json.loads((d / "extraction_run.json").read_text())
        npz = {p.stem for p in (d / "clips").glob("*.npz")}
        qcs = {p.name.removesuffix(".qc.json") for p in (d / "clips").glob("*.qc.json")}
        check(f"{tag}: npz and qc.json exactly the analysed subjects ({len(expected)})", npz == expected == qcs, f"{len(npz)}/{len(qcs)}")
        bad, n_nan = [], 0
        sha_expected = reg[ident]["sha256"] if kind == "ckpt" else reg[ARCH]["sha256"]
        for r in runs:
            sh = r["shard"]
            if sh not in npz:
                continue
            with np.load(d / "clips" / f"{sh}.npz") as z:
                arrs = {k: z[k] for k in z.files}
            b = sorted({int(x["block_index"]) for x in k18[sh] + k16[sh]})
            n_nan += sum(int((~np.isfinite(arrs[k])).sum()) for k in ("mean1024", "temporal4096", "meansd2048"))
            q = json.loads((d / "clips" / f"{sh}.qc.json").read_text())
            if (arrs["block_index"].tolist() != b or q["run_key"] != r["run_key"] or q["valid_patches"] != int(r["cortical_patches"])
                    or q["checkpoint_sha256"] != sha_expected):
                bad.append(sh)
            n_nan += sum(c["n_nan"] + c["n_inf"] for c in q["clips"])
        check(f"{tag}: blocks, run keys, patch counts and checkpoint sha256 match the selection", not bad, bad[:5])
        check(f"{tag}: no NaN/Inf", n_nan == 0, n_nan)
        check(f"{tag}: determinism clips bitwise (3)", len(meta["determinism"]) == 3 and all(x["bitwise_identical"] for x in meta["determinism"]),
              meta["determinism"])
        check(f"{tag}: weights verification has no problems", not meta["verification"]["problems"], meta["verification"]["problems"])
        if kind == "random":
            mine = json.loads((d / "random_init.json").read_text())
            ref = json.loads((B31_RANDOM / f"seed{ident}" / ARCH / "random_init.json").read_text())
            check(f"{tag}: encoder state dict at init == b31 (same seed)",
                  mine.get("encoder_state_dict_sha256_at_init") == ref["encoder_state_dict_sha256_at_init"] and mine.get("weights_loaded") is False,
                  [mine.get("encoder_state_dict_sha256_at_init"), ref["encoder_state_dict_sha256_at_init"]])
        run_meta = json.loads((d / "ext1_run.json").read_text()) if (d / "ext1_run.json").exists() else {}
        check(f"{tag}: GPU identity recorded and unchanged during the run",
              run_meta.get("nvidia_smi_uuid", "").startswith("GPU-") and run_meta.get("same_gpu_after_run") is True,
              {k: run_meta.get(k) for k in ("physical_gpu_index", "nvidia_smi_uuid", "pci_bus_id", "cuda_visible_devices_at_launch",
                                            "post_run_torch_uuid", "same_gpu_after_run")})
        manifest[tag] = {str(p.relative_to(d)): sha256_file(p) for p in sorted(d.rglob("*")) if p.is_file()}
    logs = sorted(Path("/data1/test/readyneuro/ext1/logs").glob("ext1_extract_part*.log"))
    lines = [ln for lg in logs for ln in lg.read_text(errors="replace").splitlines()]
    err = [ln for ln in lines if "Traceback" in ln or "Error" in ln or "FAILED" in ln]
    check("extraction logs present, no Traceback/Error/FAILED, both parts DONE",
          len(logs) >= 2 and not err and sum("DONE" in ln for ln in lines) >= 2, err[:5])
    res = {"all_ok": all(ok for _, ok, _ in checks), "n_checks": len(checks), "checks": checks, "sha256_manifest": manifest,
           "n_subjects": len(expected), "created": dt.datetime.now().astimezone().isoformat()}
    p = save_report(RES / "extraction_verification", res)
    print(f"{sum(ok for _, ok, _ in checks)} / {len(checks)} checks OK; all_ok={res['all_ok']}; full report: {p}")


def latest_report(stem: Path) -> dict:
    ptr = stem.with_name(stem.name + ".latest")
    return json.loads((stem.parent / ptr.read_text().strip()).read_text())


# ============================================================================= features (.venv)
def compute_features(plan, shards_dir: Path) -> tuple[list, dict]:
    """D2 + Q1 through the frozen generator (subjects_and_inputs) with frozen_plan / SHARDS re-pointed."""
    import numpy as np

    import b31_baseline_lib as bl
    import b31_extract_embeddings as ex
    import b31_posthoc_q1_v1 as q1
    from b31_run_posthoc_baselines import subjects_and_inputs

    original = (ex.frozen_plan, ex.SHARDS, q1.cells_absolute)
    frozen_cells = q1.cells_absolute
    oor = {}

    def cells_absolute_edge(coord, lo=q1.ABS_LO, hi=q1.ABS_HI):
        c, n = clip_to_abs_range(coord)
        oor["n"] = n
        return frozen_cells(c, lo, hi)
    ex.frozen_plan, ex.SHARDS, q1.cells_absolute = (lambda: plan), shards_dir, cells_absolute_edge
    order, d2, qa, qn, n_oor = [], [], [], [], []
    try:
        with ShardCacheRelease() as rel:
            for run, clips in subjects_and_inputs():
                order.append((run["study"], run["subject"]))
                d2.append(bl.simple_stats_subject(clips))
                f = q1.subject_features(clips)
                qa.append(f["absolute"])
                qn.append(f["normalized"])
                n_oor.append(oor.get("n", 0))
        print(f"[features] page cache released for {rel.n_released} of {rel.n_streamed} shards streamed; "
              f"peak_rss={peak_rss_gib():.2f}GiB", flush=True)
    finally:
        ex.frozen_plan, ex.SHARDS, q1.cells_absolute = original
    return order, {"D2": np.stack(d2), "Q1_absolute": np.stack(qa).astype(np.float64),
                   "Q1_normalized": np.stack(qn).astype(np.float64), "patches_out_of_abs_range": n_oor}


def cmd_features():
    import numpy as np

    rep = latest_report(RES / "extraction_verification")
    if not rep["all_ok"]:
        sys.exit("refusing: the saved extraction verification report is not all OK")
    assert_safe(FEAT)
    if FEAT.exists():
        sys.exit(f"{FEAT} exists; features are computed once")
    sel = json.loads((SEL / "selection.json").read_text())
    plan = _plan(SEL, "ext1", sel["retained_studies"])
    order, f = compute_features(plan, SHARDS)
    FEAT.mkdir(parents=True)
    for k in ("D2", "Q1_absolute", "Q1_normalized"):
        np.save(FEAT / f"{k}.npy", f[k])
    with open(FEAT / "subject_order.csv", "w", newline="") as fh:
        csv.writer(fh, lineterminator="\n").writerows([("study", "subject"), *order])
    (FEAT / "features_qc.json").write_text(json.dumps({"n_subjects": len(order), "patches_out_of_abs_range": f["patches_out_of_abs_range"],
                                                       "subjects_with_out_of_range": int(sum(x > 0 for x in f["patches_out_of_abs_range"]))}, indent=1))
    print(f"features for {len(order)} subjects -> {FEAT}")


# ============================================================================= analyze (b31-probe venv)
def ext1_feature_sets(keys) -> list[dict]:
    import numpy as np

    import b31_posthoc_set2_v1 as s2
    import b31_probe_lib as lib

    sel = json.loads((SEL / "selection.json").read_text())
    runs, k18, _ = _plan(SEL, "ext1", sel["retained_studies"])
    by_key = {(r["study"], r["subject"]): r for r in runs}
    out = []

    def agg(d):
        rows = []
        for k in keys:
            sh = by_key[k]["shard"]
            with np.load(d / "clips" / f"{sh}.npz") as z:
                row_of = {int(b): i for i, b in enumerate(z["block_index"])}
                rows.append(lib.aggregate_subject(z["mean1024"][[row_of[int(x["block_index"])] for x in k18[sh]]]))
        return np.stack(rows)
    for c in s2.plan13():
        out.append({"name": c["id"], "group": "pretrained", "scale": c["scale_hours"], "X": agg(EMB / c["id"])})
    for s in SEEDS:
        out.append({"name": f"random_init/seed{s}", "group": "random_init", "scale": None, "X": agg(EMB_RANDOM / f"seed{s}" / ARCH)})
    order = [tuple(r) for r in list(csv.reader(open(FEAT / "subject_order.csv")))[1:]]
    idx = [order.index(k) for k in keys]
    for n in ("D2", "Q1_absolute", "Q1_normalized"):
        out.append({"name": n, "group": n.split("_")[0], "scale": None, "X": np.load(FEAT / f"{n}.npy")[idx]})
    return out


def probe_ba(X, keys, labels, outer, inner_fn=None) -> dict:
    """Frozen nested_cv; when inner_fn is given, lib.inner_folds is replaced only during the call."""
    import b31_probe_lib as lib

    orig = lib.inner_folds
    if inner_fn is not None:
        lib.inner_folds = inner_fn
    try:
        records, chosen = lib.nested_cv(X, keys, labels, outer)
    finally:
        lib.inner_folds = orig
    yt, yp = [r.true for r in records], [r.pred for r in records]
    return lib.metrics(yt, yp) | {"n_correct": int(sum(a == b for a, b in zip(yt, yp))), "n": len(yt),
                                  "selected_C": {str(f): c["C"] for f, c in chosen.items()},
                                  "oof": [[r.study, r.subject, r.fold, r.true, r.pred] for r in records]}


def _probe_job(args):
    name, X, keys, labels, outer, rows = args
    from threadpoolctl import threadpool_limits
    with threadpool_limits(1):
        return name, probe_ba(X, keys, labels, outer, inner_fn=lambda o, f: inner_folds(rows, outer, f))


def cmd_analyze():
    import numpy as np
    from concurrent.futures import ProcessPoolExecutor

    import b31_posthoc_set3_v1 as s3

    out_json = RES / "ext1_results_v1.json"
    if out_json.exists():
        sys.exit(f"{out_json} exists; the analysis is run once")
    rep = latest_report(RES / "extraction_verification")
    if not rep["all_ok"]:
        sys.exit("refusing: the saved extraction verification report is not all OK")
    keys, labels, rows = analysed()
    outer = outer_folds(rows)
    sets = ext1_feature_sets(keys)
    t0 = time.time()
    # H1: study probes (parallel, 1 thread each, <= 8 processes)
    with ProcessPoolExecutor(8) as pool:
        h1 = dict(pool.map(_probe_job, [(f["name"], f["X"], keys, labels, outer, rows) for f in sets]))
    pre = {f["name"]: h1[f["name"]]["balanced_accuracy"] for f in sets if f["group"] == "pretrained"}
    rnd = {int(f["name"].split("seed")[1]): h1[f["name"]]["balanced_accuracy"] for f in sets if f["group"] == "random_init"}
    H1 = h1_rule(pre, rnd, h1["D2"]["balanced_accuracy"], h1["Q1_absolute"]["balanced_accuracy"], h1["Q1_normalized"]["balanced_accuracy"])
    # H2: sex in unseen studies (set 3 U5, seed 41005)
    studies = np.array(labels, dtype=object)
    sex = np.array([r["sex"] for r in rows], dtype=object)
    perms = s3.within_study_perms(studies, np.isin(sex, ["F", "M"]), N_PERM, SEED_H2)
    h2 = {f["name"]: s3.u5_run(f["X"], studies, sex, perms) for f in sets}
    H2 = h2_rule(h2["D2"]["balanced_accuracy_pooled"], h2["D2"]["p_permutation"],
                 {f["name"]: h2[f["name"]]["balanced_accuracy_pooled"] for f in sets if f["group"] == "pretrained"})
    # H3: Manufacturer (set 3 U4, seed 41004)
    man = study_manufacturers(keys)
    targets = {s: v for s, v in man.items() if v and sum(x == v for x in man.values()) >= 2}
    h3 = {}
    if len(set(targets.values())) >= 2:
        p3 = s3.u4_study_perms(len(targets), N_PERM, SEED_H3)
        h3 = {f["name"]: s3.u4_run(f["X"], studies, targets, p3) for f in sets}
    # descriptive: U1, U2
    rng = np.random.default_rng(SEED_U1)
    p1 = [rng.permutation(len(keys)) for _ in range(N_PERM)]
    u1 = {f["name"]: s3.r2_study(f["X"], labels, p1) for f in sets}
    u2 = {f["name"]: {str(m): s3.balanced_accuracy(labels, fewshot_ext1(f["X"], keys, labels, outer, m)) for m in (1, 2, 3, 4)} for f in sets}
    scales = sorted({f["scale"] for f in sets if f["group"] == "pretrained"})
    scale_mean = {str(s): float(np.mean([pre[f["name"]] for f in sets if f["scale"] == s])) for s in scales}
    res = {"status": "preregistered confirmatory analysis (ext1)", "prereg": "artifacts/ext1_prereg_plan_v1.md (tag ext1-prereg-freeze-v1)",
           "code_tag": CODE_TAG, "n_subjects": len(keys), "studies": sorted(set(labels)),
           "subjects_per_study_sex": {s: {x: int(sum((studies == s) & (sex == x))) for x in ("F", "M")} for s in sorted(set(labels))},
           "H1": H1 | {"balanced_accuracy": {k: {kk: vv for kk, vv in v.items() if kk != "oof"} for k, v in h1.items()},
                       "scale_seed_mean_pretrained": scale_mean},
           "H2": H2 | {"per_feature_set": h2, "seed": SEED_H2},
           "ASYMMETRY": asymmetry(H1["label"], H2["label"]),
           "H3": {"manufacturer_by_study": man, "targets": targets, "per_feature_set": h3, "seed": SEED_H3,
                  "labels": {k: v["reading"] for k, v in h3.items()}},
           "descriptive": {"U1": u1, "U2_fewshot_balanced_accuracy": u2},
           "oof_predictions": {k: v["oof"] for k, v in h1.items()}, "seconds": round(time.time() - t0, 1),
           "created": dt.datetime.now().astimezone().isoformat()}
    write_once(out_json, res)
    print(json.dumps({"H1": H1["label"], "H1_counts": H1["counts"], "H2": H2["label"], "ASYMMETRY": res["ASYMMETRY"]}, indent=1))


def study_manufacturers(keys) -> dict:
    """Study-level Manufacturer: first included subject (name order), its selected rest run, applicable *_bold.json
    (BIDS inheritance: nearest level first, then most entities), normalized per E.
    v4: _parse_bids_name is the verbatim copy below (v3 imported it from readyneuro.openneuro)."""
    runs = {(r["study"], r["subject"]): r for r in csv.DictReader(open(SEL / "final_runs.csv"))}
    out = {}
    for st in sorted({k[0] for k in keys}):
        first = min(k for k in keys if k[0] == st)
        uri = runs[first]["source_uri"]
        rel = uri.split("openneuro.org/", 1)[1] if "openneuro.org/" in uri else uri
        parts = rel.split("/")
        img = _parse_bids_name(parts[-1].replace(".nii.gz", ".json").replace(".nii", ".json"))
        val = None
        for depth in range(len(parts) - 1, 0, -1):
            base = MIRROR / "/".join(parts[:depth])
            cands = []
            for p in base.glob("*bold.json") if base.exists() else []:
                c = _parse_bids_name(p.name)
                if img and c and c[1] == img[1] and all(img[0].get(a) == b for a, b in c[0].items()):
                    cands.append((len(c[0]), p))
            for _, p in sorted(cands, reverse=True):
                m = json.loads(p.read_text()).get("Manufacturer")
                if m:
                    val = m
                    break
            if val:
                break
        out[st] = normalize_manufacturer(val)
    return out


# ---- verbatim copy (v4), from ReadyNeuro (https://github.com/SophontAI/ReadyNeuro), file src/readyneuro/openneuro.py,
# ---- commit 23ddb7754cbd902ff382baeac67f09e6c8b9d4e8, lines 501-515 (sha256 of those 15 lines:
# ---- 4670fe5be07ffab2f7408acb7c79f54b0370b839b20f73482c138de02fc9f688). License: MIT, "Copyright (c) 2026 Sophont AI";
# ---- the permission notice (ReadyNeuro LICENSE) is in artifacts/ext1_analysis_code_amendment_v4.md, section 4.
# ---- Copied (not imported) because readyneuro.openneuro imports nibabel and s3fs, absent from the b31-probe venv.
_ENTITY = re.compile(r"^([A-Za-z0-9]+)-([A-Za-z0-9]+)$")


def _parse_bids_name(name: str) -> tuple[dict[str, str], str] | None:
    """``sub-01_task-rest_run-01_bold.json`` -> ``({sub: 01, task: rest, run: 01}, 'bold.json')``.

    ``None`` if the name is not ``<key-value>_..._<suffix>`` shaped (a dir, a non-BIDS file)."""
    parts = name.split("_")
    ents: dict[str, str] = {}
    for tok in parts[:-1]:
        m = _ENTITY.match(tok)
        if not m:
            return None
        ents[m.group(1)] = m.group(2)
    return ents, parts[-1]
# ---- end of the verbatim copy


# ============================================================================= B3: validation on b31
def cmd_validate_features():
    import numpy as np

    import b31_extract_embeddings as ex

    out = VAL / "features_v1.json"
    if out.exists():
        sys.exit(f"{out} exists")
    plan = ex.frozen_plan()                                  # the frozen b31 CSVs
    order, f = compute_features(plan, ex.SHARDS)
    d2_ref = np.load("/data1/test/readyneuro/baselines/b31_primary_v1/simple_stats/subject_features.npy")
    q1_dir = Path("/data1/test/readyneuro/baselines/b31_posthoc_q1_v1")
    res = {"n_subjects": len(order),
           "D2": {"bitwise": bool(f["D2"].dtype == d2_ref.dtype and np.array_equal(f["D2"], d2_ref)), "dtype": [str(f["D2"].dtype), str(d2_ref.dtype)]},
           "patches_out_of_abs_range": int(sum(f["patches_out_of_abs_range"]))}
    for v in ("absolute", "normalized"):
        ref = np.load(q1_dir / f"features_{v}.npy")
        res[f"Q1_{v}"] = {"bitwise": bool(f[f"Q1_{v}"].dtype == ref.dtype and np.array_equal(f[f"Q1_{v}"], ref))}
    ref_order = [tuple(r) for r in list(csv.reader(open(q1_dir / "subject_order.csv")))[1:]]
    res["order_equal"] = order == ref_order
    res["pass"] = bool(res["order_equal"] and res["D2"]["bitwise"] and res["Q1_absolute"]["bitwise"] and res["Q1_normalized"]["bitwise"])
    write_once(out, res)
    print(json.dumps(res, indent=1))


def cmd_validate_probe_sex():
    import numpy as np

    import b31_posthoc_set2_v1 as s2
    import b31_posthoc_set3_v1 as s3

    out = VAL / "probe_sex_v1.json"
    if out.exists():
        sys.exit(f"{out} exists")
    keys, labels, outer_b31 = s2.cohort()
    sets = s3.feature_sets(keys)
    # sex (U5a inputs, seed 31005) through the ext1 H2 path
    studies = np.array(labels, dtype=object)
    sx = s3.sex_of(keys)
    perms = s3.within_study_perms(studies, np.isin(sx, ["F", "M"]), N_PERM, 31005)
    ref = json.loads((ART / "b31_posthoc_set3" / "u5a_v1.json").read_text())["per_feature_set"]
    sex_cmp = {}
    for f in sets:
        r = s3.u5_run(f["X"], studies, sx, perms)
        sex_cmp[f["name"]] = {"new": r["balanced_accuracy_pooled"], "frozen": ref[f["name"]]["balanced_accuracy_pooled"],
                              "equal": r["balanced_accuracy_pooled"] == ref[f["name"]]["balanced_accuracy_pooled"]}
    # study probe (frozen b31 folds, no inner replacement) for the two primary checkpoints
    frozen = json.loads((ART / "b31_probe_results_primary_v1.json").read_text())["checkpoints"]
    probe_cmp = {}
    for ck in PILOT_CKPTS:
        X = next(f["X"] for f in sets if f["name"] == ck)
        r = probe_ba(X, keys, labels, outer_b31)
        fb = frozen[ck]["pooled"]["balanced_accuracy"]
        probe_cmp[ck] = {"new_ba": r["balanced_accuracy"], "frozen_ba": fb, "new_correct": r["n_correct"],
                         "frozen_correct": int(round(fb * 105)), "equal": r["balanced_accuracy"] == fb and r["n_correct"] == int(round(fb * 105))}
    res = {"sex": sex_cmp, "probe": probe_cmp,
           "pass": all(v["equal"] for v in sex_cmp.values()) and all(v["equal"] for v in probe_cmp.values())}
    write_once(out, res)
    print(json.dumps({"sex_all_equal": all(v["equal"] for v in sex_cmp.values()), "probe": probe_cmp, "pass": res["pass"]}, indent=1))


def cmd_validate_select_b31():
    """b31 primary 105 subjects through select_subjects (v3, with ShardCacheRelease): (1) the selection CSVs and the
    qc_subject output vs the frozen b31 record (b31_posthoc_q5_v1.compare_pilot_selection); (2) every forwarded input
    block x (union of K=18 and K=16) vs input_sha256 in the frozen pilot extraction qc.json, and coord (and the K=18 x)
    vs the frozen D2 input path driven by the frozen CSVs without ShardCacheRelease. Writes only to VAL."""
    import b31_extract_embeddings as ex
    import b31_posthoc_q5_v1 as q5
    import b31_primary_v1 as pv
    import b31_run_posthoc_baselines as d2

    out = VAL / "select_b31_v1.json"
    sel = VAL / "select_b31"
    if out.exists() or sel.exists():
        sys.exit(f"{out} or {sel} exists")
    t0 = time.time()
    bases = q5.cohort_subjects("pilot")
    rows, c18, c16, excluded, qc_runs = select_subjects(bases, pv.load_manifest(), q5.FROZEN_RAW, "primary", keep_qc=True)
    sel.mkdir(parents=True)
    q5.write_csv(sel / "final_runs.csv", rows, q5.RUN_COLUMNS)
    q5.write_csv(sel / "final_clips_k18.csv", c18, q5.CLIP_COLUMNS)
    q5.write_csv(sel / "final_clips_k16.csv", c16, q5.CLIP_COLUMNS)
    q5.write_csv(sel / "excluded.csv", excluded, ["study", "subject", "shard", "ranking_sha256", "rank_within_study", "reason"])
    cmp_sel = q5.compare_pilot_selection(sel, qc_runs)
    t_sel = time.time() - t0
    # reference: the frozen D2 input path, frozen CSVs, frozen raw tree, no ShardCacheRelease
    ref = {}
    for run, clips in d2.subjects_and_inputs():
        ref[run["shard"]] = {"coord": hashlib.sha256(clips[0][1].tobytes()).hexdigest(),
                             "coord_dtype_shape": [str(clips[0][1].dtype), list(clips[0][1].shape)],
                             "x18": [hashlib.sha256(x.tobytes()).hexdigest() for x, _ in clips]}
    # new: the v3 selection CSVs drive the same generator, every forwarded block, with ShardCacheRelease
    runs_n, k18_n, k16_n = q5.plan_from(sel, "primary")
    union = {}
    for sh in k18_n:
        by_b = {int(c["block_index"]): c for c in k18_n[sh] + k16_n.get(sh, [])}
        union[sh] = [by_b[b] for b in sorted(by_b)]
    original = ex.frozen_plan
    ex.frozen_plan = lambda: (runs_n, union, k16_n)
    new = {}
    try:
        with ShardCacheRelease() as rel:
            for run, clips in d2.subjects_and_inputs():
                blocks = [int(c["block_index"]) for c in union[run["shard"]]]
                new[run["shard"]] = {"coord": hashlib.sha256(clips[0][1].tobytes()).hexdigest(),
                                     "coord_dtype_shape": [str(clips[0][1].dtype), list(clips[0][1].shape)],
                                     "x": {b: hashlib.sha256(x.tobytes()).hexdigest() for b, (x, _) in zip(blocks, clips)}}
    finally:
        ex.frozen_plan = original
    x_cmp = x_eq = coord_eq = k18_cross = 0
    block_mismatch = []
    for sh, rec in new.items():
        qc = json.loads((q5.FROZEN_EMBED / q5.EQUIV_CKPT / "clips" / f"{sh}.qc.json").read_text())
        frozen = {int(c["block_index"]): c["input_sha256"] for c in qc["clips"]}
        if set(frozen) != set(rec["x"]):
            block_mismatch.append(sh)
        for b, hx in rec["x"].items():
            x_cmp += 1
            x_eq += frozen.get(b) == hx
        coord_eq += rec["coord"] == ref[sh]["coord"] and rec["coord_dtype_shape"] == ref[sh]["coord_dtype_shape"]
        k18_cross += [rec["x"][int(c["block_index"])] for c in k18_n[sh]] == ref[sh]["x18"]
    res = {"code": "scripts/ext1_analysis_v3.py validate-select-b31", "n_subjects_listed": len(bases),
           "selection_vs_frozen": {k: v for k, v in cmp_sel.items()},
           "inputs": {"subjects": len(new), "subjects_reference": len(ref), "x_blocks_compared_with_frozen_record": x_cmp,
                      "x_blocks_bitwise_equal": x_eq, "subjects_with_block_set_mismatch": block_mismatch,
                      "coord_subjects_bitwise_equal": int(coord_eq), "x_K18_equal_to_frozen_path_subjects": int(k18_cross),
                      "reference_x": "input_sha256 in the frozen pilot extraction qc.json (readyneuro-747h/seed42), every forwarded block",
                      "reference_coord": "the frozen D2 input path driven by the frozen CSVs, without ShardCacheRelease"},
           "page_cache_released_shards": rel.n_released, "peak_rss_gib": round(peak_rss_gib(), 3),
           "seconds": {"selection": round(t_sel, 1), "total": round(time.time() - t0, 1)},
           "created": dt.datetime.now().astimezone().isoformat()}
    res["pass"] = bool(cmp_sel["all_equal"] and len(new) == len(ref) == 105 and x_cmp > 0 and x_eq == x_cmp
                       and not block_mismatch and coord_eq == 105 and k18_cross == 105)
    write_once(out, res)
    print(json.dumps({"selection_all_equal": cmp_sel["all_equal"], **{k: v for k, v in res["inputs"].items() if not k.startswith("reference")},
                      "pass": res["pass"], "seconds": res["seconds"], "peak_rss_gib": res["peak_rss_gib"]}, indent=1))


# ============================================================================= main
def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        sys.exit(__doc__)
    cmd, rest = argv[0], argv[1:]
    table = {"select": cmd_select, "gpu-check-decide": cmd_gpu_check_decide, "verify": cmd_verify, "features": cmd_features,
             "analyze": cmd_analyze, "validate-features": cmd_validate_features, "validate-probe-sex": cmd_validate_probe_sex,
             "validate-select-b31": cmd_validate_select_b31}
    if cmd == "extract":
        cmd_extract(rest)
    elif cmd == "gpu-check-compare":
        cmd_gpu_check_compare(rest)
    elif cmd == "gpu-check":
        cmd_gpu_check(rest)
    elif cmd in table:
        table[cmd]()
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
