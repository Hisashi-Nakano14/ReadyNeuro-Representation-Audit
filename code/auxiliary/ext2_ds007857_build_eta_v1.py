"""ds007857 build time estimate: ext1 per-subject seconds vs chosen BOLD bytes / runs (ext1 manifest v2, no label);
applied to the ds007857 listing (fetch v2 rule, metadata only). Writes JSON to argv[1]."""
import csv, json, sys, statistics as S
from pathlib import Path
import numpy as np
REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path.insert(0, str(REPO / "scripts"))
sec = {r["key"]: float(r["seconds"]) for r in csv.DictReader(open("/data1/test/readyneuro/ext1/build/preprocess_status.csv")) if r["status"] == "ok"}
cohort = [k for k in (REPO / "artifacts/ext2_cohort_648_ids_v1.txt").read_text().split() if k]
chosen = {}
for r in csv.DictReader(open(REPO / "artifacts/ext1_run_selection_v2.csv")):
    if r["chosen"] == "True":
        chosen.setdefault(f"{r['study']}__{r['subject'][4:]}", []).append((r["key"], int(r["frames"])))
by = {}
for r in csv.DictReader(open(REPO / "artifacts/ext1_fetch_manifest_v2.csv")):
    by[r["key"]] = int(r["bytes"])
rows = []
for k in cohort:
    if k in sec and k in chosen:
        b = sum(by[x] for x, _ in chosen[k]); f = sum(fr for _, fr in chosen[k])
        rows.append((sec[k], b, len(chosen[k]), f))
A = np.array(rows, float)
y = A[:, 0]
X = np.c_[np.ones(len(A)), A[:, 1] / 1e9, A[:, 2]]
coef, *_ = np.linalg.lstsq(X, y, rcond=None)
res = y - X @ coef
r2 = 1 - (res ** 2).sum() / ((y - y.mean()) ** 2).sum()
import importlib.util
spec = importlib.util.spec_from_file_location("f2", REPO / "scripts/ext2_ds007857_fetch_v2.py"); f2 = importlib.util.module_from_spec(spec); spec.loader.exec_module(f2)
keys = f2.listing()
facts = f2.builder_facts(keys, with_frames=False)
mr, runsel, summ = f2.manifest_rows(keys, facts, *f2.builder_limits(), with_frames=False)
ds = {}
for r in mr:
    if r["role"] == "bold":
        d = ds.setdefault(r["subject"], [0, 0]); d[0] += int(r["bytes"]); d[1] += 1
Xd = np.array([[1, b / 1e9, n] for b, n in ds.values()])
pred = Xd @ coef
per_level = float(pred.sum())
out = {"ext1_n": len(rows), "fit_seconds = a + b*GB + c*runs": coef.tolist(), "r2": r2,
       "ext1_resid_sd": float(res.std()), "ext1_GB_per_subject_median": float(np.median(A[:, 1] / 1e9)),
       "ext1_runs_per_subject_median": float(np.median(A[:, 2])),
       "ds_subjects": len(ds), "ds_GB_per_subject_median": float(np.median([b / 1e9 for b, _ in ds.values()])),
       "ds_runs_per_subject": {str(int(a)): int(b) for a, b in zip(*np.unique([n for _, n in ds.values()], return_counts=True))},
       "ds_pred_seconds_per_subject_median": float(np.median(pred)), "ds_pred_seconds_per_subject_max": float(pred.max()),
       "ds_pred_total_cpu_seconds_per_level": per_level,
       "ds_pred_hours_both_levels_8_parallel_ratio_1.007": per_level * 2 * 1.007 / 8 / 3600,
       "ratio_check_ext1_seconds_per_GB_median": float(np.median(A[:, 0] / (A[:, 1] / 1e9)))}
Path(sys.argv[1]).write_text(json.dumps(out, indent=1, default=lambda x: int(x) if hasattr(x, "item") else str(x)))
print(json.dumps(out, indent=1, default=lambda x: int(x) if hasattr(x, "item") else str(x)))
