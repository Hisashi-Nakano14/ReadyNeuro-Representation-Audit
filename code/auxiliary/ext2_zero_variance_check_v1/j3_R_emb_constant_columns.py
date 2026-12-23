"""J3: constant columns of ext1's R embeddings (mean1024_K18, 648 subjects). Reads embeddings only; no label."""
import json, sys
from pathlib import Path
import numpy as np
REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path[:0] = [str(REPO / "scripts")]
sys.dont_write_bytecode = True
import ext2_analysis_v1 as A
import ext2_chain_v1 as C
cfg = C.default_cfg()
keys = [A.key_of(k) for k in Path(cfg["cohort_ids"]).read_text().split() if k]
k18 = A.plan_from(Path(cfg["ext1_sel"]))[1]
out = {"n_subjects": len(keys), "representation": "mean1024 over the K18 blocks (ext2_analysis_v1.load_emb)", "models": {}}
models = [(f"ckpt:{c}", Path(cfg["ext1_emb"]) / c) for c in cfg["ckpts"]] + \
         [(f"random:{s}", Path(cfg["ext1_emb_random"]) / f"seed{s}" / C.ARCH) for s in cfg["random_seeds"]]
for name, d in models:
    X = A.load_emb(d, keys, k18).astype(np.float64)
    ptp, var = np.ptp(X, 0), X.var(0)
    out["models"][name] = {"shape": list(X.shape), "n_constant_columns": int((ptp == 0).sum()),
                           "min_column_variance": float(var.min()), "min_column_ptp": float(ptp.min()),
                           "all_finite": bool(np.isfinite(X).all())}
    print(name, out["models"][name], flush=True)
Path(sys.argv[1]).write_text(json.dumps(out, indent=1))
