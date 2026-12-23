import sys, json, numpy as np
sys.path[:0] = ["/home/test/CortexMAE-ReadyNeuro/scripts", "/tmp/claude-1001/s/425011097999/scratchpad"]
sys.dont_write_bytecode = True
src = open("/tmp/claude-1001/s/425011097999/scratchpad/zero_var_check.py").read().split("def finite_tree")[0]
exec(src)                                   # the same synthetic families
import b31_posthoc_set3_v1 as s3
np.seterr(divide="raise", invalid="raise", over="raise", under="ignore")
out = {}
for fam in ["DENSE-OCC_12", "DENSE-INT_12", "DENSE_12", "DENSE-OCC_6", "DENSE-INT_6", "Q1_absolute", "EDGE_mixed"]:
    try:
        r = s3.u5_run(F[fam], studies, sex, [np.random.default_rng(1).permutation(len(sex))])
        out[fam] = {"ok": True, "BA": r["balanced_accuracy_pooled"], "null_mean_finite": bool(np.isfinite(r["null_mean"]))}
    except Exception as e:
        out[fam] = {"ok": False, "exception": f"{type(e).__name__}: {e}"}
print(json.dumps(out, indent=1))
