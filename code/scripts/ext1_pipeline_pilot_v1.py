#!/usr/bin/env python
"""ext1 pipeline pilot: rebuild the public ReadyNeuro input (shard) of 5 b31 subjects from OpenNeuro raw with the
UNCHANGED ReadyNeuro builder, then compare with the public shards (P4) and, after the user's extraction, with the frozen
embeddings (P6).

Criteria: artifacts/ext1_pipeline_pilot_criteria_v1.md (commit e7e377d, before any install or fetch).

  # P2 (ReadyNeuro build venv: /data1/test/readyneuro/tools/ext1/readyneuro_venv/bin/python)
  python scripts/ext1_pipeline_pilot_v1.py discover     # builder's own discover() for the 5 work keys -> items.json
  python scripts/ext1_pipeline_pilot_v1.py fetch        # download the discovered raw files, size/sha256/ETag
  python scripts/ext1_pipeline_pilot_v1.py versions     # OpenNeuro snapshot of each dataset
  python scripts/ext1_pipeline_pilot_v1.py etag-recheck # after P3: the bucket ETags are unchanged
  # P4 (b31-probe venv)
  python scripts/ext1_pipeline_pilot_v1.py compare-shards
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
OUT = ART / "ext1_pipeline_pilot"
ROOT = Path("/data1/test/readyneuro/ext1_pilot")          # dedicated; never the frozen trees
RAW = ROOT / "raw"
SHARDS_NEW = ROOT / "build" / "shards" / "train" / "native"
SHARDS_PUBLIC = Path("/data1/test/readyneuro/raw/b31_primary_v1/shards")
READYNEURO = Path("/data1/test/readyneuro/sources/ReadyNeuro")
KEYS = ["ds000030__11104", "ds000201__9094", "ds000221__010284", "ds002785__0173", "ds002790__0011"]
UA = "metadata-audit-client"
RAW_LIMIT = 20 * 10**9


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""):
            h.update(b)
    return h.hexdigest()


# ----------------------------------------------------------------------------- P2
def builder_cfg() -> dict:
    import yaml

    cfg = yaml.safe_load((READYNEURO / "dataset_configs" / "openneuro.yaml").read_text())
    cfg["subjects"] = list(KEYS)
    return cfg


def cmd_discover():
    sys.path.insert(0, str(READYNEURO / "src"))  # noqa
    from readyneuro.builder.discover import openneuro as disc

    p = OUT / "discover_items.json"
    if p.exists():
        sys.exit(f"{p} exists")
    items = disc.discover(builder_cfg())
    OUT.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"created": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "items": items}, indent=1))
    # the public shard's source list (rebuild manifest) for comparison of the run selection
    import gzip
    man = {}
    with gzip.open(READYNEURO / "manifests" / "openneuro_rebuild_manifest.jsonl.gz", "rt") as h:
        h.readline()
        for line in h:
            r = json.loads(line)
            if r["shard"] in KEYS:
                man[r["shard"]] = r
    rows = []
    for it in items:
        m = man[it["key"]]
        rows.append({"key": it["key"], "t1_same": it["sources"]["t1"]["uri"] == m["t1"]["uri"],
                     "runs_now": [r["uri"] for r in it["sources"]["runs"]],
                     "runs_manifest": [r["uri"] for r in m["runs"]],
                     "run_list_same": [r["uri"] for r in it["sources"]["runs"]] == [r["uri"] for r in m["runs"]],
                     "tr_now": [r["tr_acq"] for r in it["sources"]["runs"]], "tr_manifest": [r["tr_acq"] for r in m["runs"]]})
    (OUT / "discover_vs_manifest.json").write_text(json.dumps(rows, indent=1))
    print(json.dumps([{k: r[k] for k in ("key", "t1_same", "run_list_same")} for r in rows], indent=1))
    print("missing keys:", sorted(set(KEYS) - {it["key"] for it in items}))


def _head(uri: str) -> dict:
    url = "https://s3.amazonaws.com/" + uri.removeprefix("s3://")
    req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        return {"bytes": int(r.headers["Content-Length"]), "etag": r.headers["ETag"].strip('"'),
                "last_modified": r.headers.get("Last-Modified")}


def cmd_fetch():
    items = json.loads((OUT / "discover_items.json").read_text())["items"]
    jobs = []
    for it in items:
        s = it["sources"]
        jobs.append((it["key"], s["t1"]["name"], s["t1"]["uri"]))
        jobs += [(it["key"], r["name"], r["uri"]) for r in s["runs"]]
    heads = {uri: _head(uri) for _, _, uri in jobs}
    total = sum(h["bytes"] for h in heads.values())
    print(f"{len(jobs)} files, {total/1e9:.2f} GB", flush=True)
    if total > RAW_LIMIT:
        sys.exit("raw above 20 GB: stop and report")
    rows = []
    for key, name, uri in jobs:
        dest = RAW / key / "raw" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            url = "https://s3.amazonaws.com/" + uri.removeprefix("s3://")
            tmp = dest.with_suffix(dest.suffix + ".part")
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r, \
                    open(tmp, "wb") as f:
                for b in iter(lambda: r.read(1 << 22), b""):
                    f.write(b)
            tmp.rename(dest)
        size = dest.stat().st_size
        rows.append({"key": key, "name": name, "uri": uri, "bytes": size, "bytes_head": heads[uri]["bytes"],
                     "size_ok": size == heads[uri]["bytes"], "etag": heads[uri]["etag"],
                     "last_modified": heads[uri]["last_modified"], "sha256": sha256_file(dest)})
        print(f"[fetch] {key} {name} {size} {'OK' if rows[-1]['size_ok'] else 'SIZE MISMATCH'}", flush=True)
    with open(OUT / "raw_files_v1.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"all sizes ok: {all(r['size_ok'] for r in rows)}; total {sum(r['bytes'] for r in rows)/1e9:.2f} GB")


def cmd_versions():
    out = {}
    for key in KEYS:
        ds = key.split("__")[0]
        q = {"query": f'{{ dataset(id: "{ds}") {{ id latestSnapshot {{ tag created hexsha }} snapshots {{ tag created }} }} }}'}
        req = urllib.request.Request("https://openneuro.org/crn/graphql", data=json.dumps(q).encode(),
                                     headers={"Content-Type": "application/json", "User-Agent": UA})
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.load(r)["data"]["dataset"]
        snaps = sorted(d["snapshots"], key=lambda s: s["created"])
        out[ds] = {"latest": d["latestSnapshot"], "n_snapshots": len(snaps),
                   "snapshots_after_2026-08-02": [s for s in snaps if s["created"][:10] >= "2026-08-02"],
                   "latest_before_sampled": next((s for s in reversed(snaps) if s["created"] < "2026-08-02T19:42:58"), None)}
    (OUT / "dataset_versions_v1.json").write_text(json.dumps(out, indent=1))
    print(json.dumps({k: {"latest": v["latest"]["tag"], "created": v["latest"]["created"],
                          "after_sampled": len(v["snapshots_after_2026-08-02"])} for k, v in out.items()}, indent=1))


def cmd_etag_recheck():
    rows = list(csv.DictReader(open(OUT / "raw_files_v1.csv")))
    res = []
    for r in rows:
        h = _head(r["uri"])
        res.append({"uri": r["uri"], "etag_p2": r["etag"], "etag_now": h["etag"], "same": h["etag"] == r["etag"]})
    (OUT / "etag_recheck_v1.json").write_text(json.dumps(res, indent=1))
    print(f"ETag unchanged: {sum(x['same'] for x in res)} / {len(res)}")


# ----------------------------------------------------------------------------- P4 (.venv: fmrifm, numpy)
def _members(tar_path: Path) -> dict:
    import tarfile

    out = {}
    with tarfile.open(tar_path) as tf:
        for m in tf.getmembers():
            if m.isfile():
                out[m.name] = tf.extractfile(m).read()
    return out


def _npy(b: bytes):
    import io

    import numpy as np
    return np.load(io.BytesIO(b), allow_pickle=False)


def _layout(tar_path: Path, sampler):
    from fmrifm.pretrain_data import ShardReader

    reader = ShardReader()
    for sample in reader.sample_stream(str(tar_path)):
        d = reader.decode_sample(sample)
        if d["_kind"] == "bundle":
            return sampler.build_layout(d)
    raise ValueError("no bundle")


def compare_pair(pub: Path, new: Path, sampler) -> dict:
    import numpy as np

    a, b = _members(pub), _members(new)
    key = pub.stem
    names_a, names_b = set(a), set(b)
    res = {"key": key, "members_public": len(a), "members_rebuilt": len(b),
           "only_in_public": sorted(names_a - names_b), "only_in_rebuilt": sorted(names_b - names_a), "members": {}}
    for n in sorted(names_a & names_b):
        if n.endswith(".json"):
            ja, jb = json.loads(a[n]), json.loads(b[n])
            res["members"][n] = {"bytes_equal": a[n] == b[n], "content_equal": ja == jb,
                                 "keys_differing": sorted(k for k in set(ja) | set(jb) if ja.get(k) != jb.get(k))}
        else:
            xa, xb = _npy(a[n]), _npy(b[n])
            res["members"][n] = {"bytes_equal": a[n] == b[n], "shape_public": list(xa.shape), "shape_rebuilt": list(xb.shape),
                                 "dtype_public": str(xa.dtype), "dtype_rebuilt": str(xb.dtype),
                                 "array_equal": bool(xa.shape == xb.shape and xa.dtype == xb.dtype and np.array_equal(xa, xb))}
    # voxel index maps (bold grid and t1 grid)
    def grid(prefix):
        ia, ib = _npy(a[f"{key}.{prefix}_idx.npy"]).astype(np.int64), _npy(b[f"{key}.{prefix}_idx.npy"]).astype(np.int64)
        common, pa, pb = np.intersect1d(ia, ib, assume_unique=True, return_indices=True)
        return ia, ib, common, pa, pb
    ia, ib, common, pa, pb = grid("bold")
    res["bold_voxels"] = {"public": int(ia.size), "rebuilt": int(ib.size), "common": int(common.size),
                          "index_arrays_equal": bool(ia.size == ib.size and np.array_equal(ia, ib))}
    ca = _npy(a[f"{key}.bold_cortical_gm.npy"]).astype(bool)
    cb = _npy(b[f"{key}.bold_cortical_gm.npy"]).astype(bool)
    sa, sb = set(ia[ca].tolist()), set(ib[cb].tolist())
    res["cortical_mask_dice_bold"] = 2 * len(sa & sb) / max(1, len(sa) + len(sb))
    ta, tb, tc, tpa, tpb = grid("t1")
    cta = _npy(a[f"{key}.t1_cortical_gm.npy"]).astype(bool)
    ctb = _npy(b[f"{key}.t1_cortical_gm.npy"]).astype(bool)
    s1, s2 = set(ta[cta].tolist()), set(tb[ctb].tolist())
    res["cortical_mask_dice_t1"] = 2 * len(s1 & s2) / max(1, len(s1) + len(s2))
    va, vb = _npy(a[f"{key}.t1_values.npy"]), _npy(b[f"{key}.t1_values.npy"])
    if tc.size:
        x, y = va[tpa].astype(np.float64), vb[tpb].astype(np.float64)
        res["t1_values_common"] = {"max_abs_diff": float(np.max(np.abs(x - y))),
                                   "pearson": float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else None}
    # per run signal (int8 values: voxels x frames)
    runs = sorted({n.split("__", 2)[2].rsplit(".", 2)[0] for n in names_a | names_b if n.count("__") >= 2})
    res["runs"] = {}
    for r in runs:
        na, nb = f"{key}__{r}.values.npy", f"{key}__{r}.values.npy"
        if na not in a or nb not in b:
            res["runs"][r] = {"present_public": na in a, "present_rebuilt": nb in b}
            continue
        xa, xb = _npy(a[na]), _npy(b[nb])
        f = min(xa.shape[1], xb.shape[1])
        x, y = xa[pa, :f].astype(np.float64), xb[pb, :f].astype(np.float64)
        res["runs"][r] = {"frames_public": int(xa.shape[1]), "frames_rebuilt": int(xb.shape[1]),
                          "bitwise": bool(xa.shape == xb.shape and xa.dtype == xb.dtype and np.array_equal(xa, xb)),
                          "max_abs_diff_common": float(np.max(np.abs(x - y))) if x.size else None,
                          "pearson_common": float(np.corrcoef(x.ravel(), y.ravel())[0, 1]) if x.size else None,
                          "frac_equal_common": float(np.mean(x == y)) if x.size else None}
    # patches (frozen sampler.build_layout)
    la, lb = _layout(pub, sampler), _layout(new, sampler)
    ga, gb = np.asarray(la.bold_grid.centers), np.asarray(lb.bold_grid.centers)
    wa, wb = np.asarray(la.bold_centers), np.asarray(lb.bold_centers)
    seta, setb = {tuple(v) for v in ga.tolist()}, {tuple(v) for v in gb.tolist()}
    res["patches"] = {"n_public": int(len(ga)), "n_rebuilt": int(len(gb)), "common_grid_centers": len(seta & setb),
                      "grid_centers_equal": bool(ga.shape == gb.shape and np.array_equal(ga, gb)),
                      "world_centers_equal": bool(wa.shape == wb.shape and np.array_equal(wa, wb)),
                      "world_centers_max_abs_diff_mm": float(np.max(np.abs(wa - wb))) if wa.shape == wb.shape else None}
    res["bitwise"] = bool(not res["only_in_public"] and not res["only_in_rebuilt"]
                          and all(m.get("bytes_equal") for m in res["members"].values())
                          and res["patches"]["grid_centers_equal"] and res["patches"]["world_centers_equal"])
    return res


def cmd_compare_shards():
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import build_sampler

    out_json = ART / "ext1_pipeline_pilot_shard_comparison_v1.json"
    if out_json.exists():
        sys.exit(f"{out_json} exists; compare is run once")
    sampler = build_sampler(parse_config(["--config", str(REPO / "configs/model.yaml")]))
    per = []
    for k in KEYS:
        new = SHARDS_NEW / f"{k}.tar"
        if not (new.exists() and Path(str(new) + ".done").exists()):
            sys.exit(f"refusing: {new} missing or without .done")
        per.append(compare_pair(SHARDS_PUBLIC / f"{k}.tar", new, sampler))
        print(f"[compare] {k} bitwise={per[-1]['bitwise']}", flush=True)
    verdict = "SHARD: BITWISE" if all(p["bitwise"] for p in per) else "SHARD: NOT BITWISE"
    res = {"verdict": verdict, "criteria": "artifacts/ext1_pipeline_pilot_criteria_v1.md (e7e377d)", "subjects": per,
           "rebuilt_sha256": {k: sha256_file(SHARDS_NEW / f"{k}.tar") for k in KEYS},
           "public_sha256": {k: sha256_file(SHARDS_PUBLIC / f"{k}.tar") for k in KEYS},
           "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    out_json.write_text(json.dumps(res, indent=1))
    print(verdict)


# ----------------------------------------------------------------------------- P5 (.venv)
SEL = OUT / "selection"
EMB_ROOT = Path("/data1/test/readyneuro/embeddings/ext1_pipeline_pilot_v1")
CKPTS = ["readyneuro-747h/seed42", "readyneuro-22373h/seed42"]
GUARD = "--i-am-the-user-starting-a-long-job"


def _q5():
    sys.path.insert(0, str(REPO / "scripts"))
    import b31_posthoc_q5_v1 as q5          # frozen; its select_rows / plan_from / assert_safe_root are reused unchanged
    return q5


def cmd_select():
    """Frozen run/clip selection (qc_subject, run_rule_v2, even_blocks) on the REBUILT shards of the 5 subjects."""
    from fmrifm.config import parse_config
    from fmrifm.pretrain_data import build_sampler

    q5 = _q5()
    import b31_primary_v1 as pv
    fz = q5._load("b31_freeze", REPO / "scripts/b31_primary_v1_freeze.py")
    if SEL.exists():
        sys.exit(f"{SEL} exists; selection is run once")
    pv.SHARDS = SHARDS_NEW
    config = parse_config(["--config", str(REPO / "configs/model.yaml")])
    sampler = build_sampler(config)
    min_patches = config.data.context_patches + config.data.target_patches
    manifest = pv.load_manifest()
    subjects = [s for s in q5.cohort_subjects("pilot") if s["shard"] in KEYS]
    assert sorted(s["shard"] for s in subjects) == sorted(KEYS)
    run_rows, c18, c16, excluded = [], [], [], []
    for s in subjects:
        qc, runs = pv.qc_subject(s["shard"], manifest, config, sampler, min_patches)
        row, a, b, reason = q5.select_rows(s, qc, runs, "primary", fz)
        if row is None:
            excluded.append({**s, "reason": reason})
        else:
            run_rows.append(row)
            c18 += a
            c16 += b
    SEL.mkdir(parents=True)
    q5.write_csv(SEL / "final_runs.csv", run_rows, q5.RUN_COLUMNS)
    q5.write_csv(SEL / "final_clips_k18.csv", c18, q5.CLIP_COLUMNS)
    q5.write_csv(SEL / "final_clips_k16.csv", c16, q5.CLIP_COLUMNS)
    q5.write_csv(SEL / "excluded.csv", excluded, ["study", "subject", "shard", "ranking_sha256", "rank_within_study", "reason"])
    # informative: the frozen rows of the same 5 subjects
    fr = {r["shard"]: r for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["shard"] in KEYS}
    diffs = [{"shard": r["shard"], "column": c, "rebuilt": r[c], "frozen": fr[r["shard"]][c]}
             for r in csv.DictReader(open(SEL / "final_runs.csv")) for c in q5.RUN_COLUMNS if fr[r["shard"]][c] != r[c]]
    clips_same = {}
    for k, frozen_name, new_name in ((18, "b31_primary_v1_final_clips.csv", "final_clips_k18.csv"),
                                     (16, "b31_primary_v1_final_clips_k16.csv", "final_clips_k16.csv")):
        f_rows = sorted([{c: r[c] for c in q5.CLIP_COLUMNS} for r in csv.DictReader(open(ART / frozen_name))
                         if r["cohort"] == "primary" and r["shard"] in KEYS], key=lambda r: (r["shard"], int(r["clip_index"])))
        n_rows = sorted([{c: r[c] for c in q5.CLIP_COLUMNS} for r in csv.DictReader(open(SEL / new_name))],
                        key=lambda r: (r["shard"], int(r["clip_index"])))
        clips_same[f"K{k}"] = f_rows == n_rows
    summary = {"n_included": len(run_rows), "n_excluded": len(excluded), "raw_tree": str(SHARDS_NEW),
               "run_cell_differences_vs_frozen": diffs, "clips_identical_vs_frozen": clips_same,
               "rules": "qc_subject (b31_primary_v1.py), run_rule_v2 + even_blocks (b31_primary_v1_freeze.py), unchanged",
               "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    (SEL / "selection.json").write_text(json.dumps(summary, indent=1, default=str))
    print(json.dumps(summary, indent=1, default=str))


def _run_one(ck: str) -> dict:
    q5 = _q5()
    import b31_extract_13ckpt_v2 as wrap
    import b31_extract_embeddings as ex

    q5.assert_safe_root(EMB_ROOT)
    out_dir = EMB_ROOT / ck
    state = wrap.prepare_out_dir(out_dir)
    if state == "complete":
        return {"checkpoint": ck, "status": "skipped (complete)"}
    info = wrap.gpu_info()                       # exits unless CUDA_VISIBLE_DEVICES=1
    wrap.patch_pilot_module(ex, wrap.registry())
    plan = q5.plan_from(SEL, "primary")
    ex.frozen_plan = lambda: plan
    ex.SHARDS = SHARDS_NEW
    ex.EMBED_ROOT = EMB_ROOT                     # frozen qa_clips unchanged (rank-1 subjects of ds000030/201/221)
    assert ex.EMBED_ROOT / ck == out_dir
    t0 = time.time()
    rc = ex.main(["--checkpoint", ck])
    (out_dir / "ext1_pilot_run.json").write_text(json.dumps({"checkpoint": ck, "wall_seconds": time.time() - t0,
                                                            "return_code": rc, "prior_state": state, "selection_dir": str(SEL),
                                                            "raw_tree": str(SHARDS_NEW), "n_subjects": len(plan[0]), **info}, indent=1))
    return {"checkpoint": ck, "status": f"ran (rc={rc})"}


def cmd_extract(argv):
    import subprocess

    if GUARD not in argv:
        sys.exit(f"refusing to run: GPU job; the user starts it with {GUARD}")
    if not (SEL / "final_runs.csv").exists():
        sys.exit("refusing: selection missing")
    one = [a for a in argv if a.startswith("--checkpoint=")]
    if one:
        ck = one[0].split("=", 1)[1]
        if ck not in CKPTS:
            sys.exit(f"{ck} not allowed")
        print(json.dumps(_run_one(ck)), flush=True)
        return
    rcs = {}
    for ck in CKPTS:                             # one process per checkpoint, as in the frozen runs
        print(f"[ext1-pilot-extract] {ck} start {time.strftime('%Y-%m-%dT%H:%M:%S%z')}", flush=True)
        rcs[ck] = subprocess.run([sys.executable, __file__, "extract", f"--checkpoint={ck}", GUARD]).returncode
        print(f"[ext1-pilot-extract] {ck} end {time.strftime('%Y-%m-%dT%H:%M:%S%z')} rc={rcs[ck]}", flush=True)
    print("[ext1-pilot-extract] DONE" if all(v == 0 for v in rcs.values()) else f"[ext1-pilot-extract] FAILED {rcs}", flush=True)


# ----------------------------------------------------------------------------- P6 (b31-probe venv)
FROZEN_EMBED = Path("/data1/test/readyneuro/embeddings/b31_primary_v1")


def embedding_verdict(per: list[dict]) -> str:
    if all(r["bitwise"] for r in per):
        return "EMBEDDING: BITWISE"
    if all(r["nearest_is_self"] and r["self_cos_gt_same_study_max"] for r in per):
        return "EMBEDDING: FUNCTIONALLY EQUIVALENT"
    return "EMBEDDING: NOT EQUIVALENT"


def overall(emb: str) -> str:
    return {"EMBEDDING: BITWISE": "EXT1 PIPELINE = PASS (bitwise)",
            "EMBEDDING: FUNCTIONALLY EQUIVALENT": "EXT1 PIPELINE = PASS (functional)"}.get(emb, "EXT1 PIPELINE = FAIL")


def cmd_compare_embeddings():
    import numpy as np

    sys.path.insert(0, str(REPO / "scripts"))
    import b31_posthoc_set2_v1 as s2
    import b31_probe_lib as lib

    out_json = ART / "ext1_pipeline_pilot_result_v1.json"
    if out_json.exists():
        sys.exit(f"{out_json} exists; compare is run once")
    keys, labels, _ = s2.cohort()
    q5 = _q5()
    runs, k18, _ = q5.plan_from(SEL, "primary")
    per = []
    for ck in CKPTS:
        if not (EMB_ROOT / ck / "extraction_run.json").exists():
            sys.exit(f"refusing: {EMB_ROOT / ck} not complete")
        sub = FROZEN_EMBED / ck / "subject_level"
        s2.check_order(sub, keys)
        F = np.load(sub / "mean1024_K18.npy")
        Fn = F.astype(np.float64) / np.linalg.norm(F.astype(np.float64), axis=1, keepdims=True)
        for r in runs:
            with np.load(EMB_ROOT / ck / "clips" / f"{r['shard']}.npz") as z:
                row_of = {int(b): i for i, b in enumerate(z["block_index"])}
                rows18 = [row_of[int(x["block_index"])] for x in k18[r["shard"]]]
                v = lib.aggregate_subject(z["mean1024"][rows18])
            i = keys.index((r["study"], r["subject"]))
            vn = v.astype(np.float64) / np.linalg.norm(v.astype(np.float64))
            cos = Fn @ vn
            same = [j for j, k in enumerate(keys) if k[0] == r["study"] and j != i]
            nn = int(np.argmax(cos))
            per.append({"checkpoint": ck, "study": r["study"], "subject": r["subject"],
                        "bitwise": bool(v.dtype == F.dtype and np.array_equal(v, F[i])),
                        "max_abs_diff": float(np.max(np.abs(v.astype(np.float64) - F[i].astype(np.float64)))),
                        "cos_self": float(cos[i]), "nearest": "/".join(keys[nn]), "nearest_cos": float(cos[nn]),
                        "nearest_is_self": nn == i,
                        "same_study_max_cos": float(max(cos[j] for j in same)),
                        "same_study_max_subject": "/".join(keys[max(same, key=lambda j: cos[j])]),
                        "self_cos_gt_same_study_max": bool(cos[i] > max(cos[j] for j in same))})
    emb = embedding_verdict(per)
    res = {"embedding_verdict": emb, "verdict": overall(emb), "per_subject_checkpoint": per,
           "shard_comparison": json.loads((ART / "ext1_pipeline_pilot_shard_comparison_v1.json").read_text())["verdict"],
           "criteria": "artifacts/ext1_pipeline_pilot_criteria_v1.md (e7e377d)", "created": time.strftime("%Y-%m-%dT%H:%M:%S%z")}
    out_json.write_text(json.dumps(res, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "per_subject_checkpoint"}, indent=1))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmds = {"discover": cmd_discover, "fetch": cmd_fetch, "versions": cmd_versions, "etag-recheck": cmd_etag_recheck,
            "compare-shards": cmd_compare_shards}
    if argv[:1] == ["extract"]:
        cmd_extract(argv[1:])
        return 0
    cmds["select"] = cmd_select
    cmds["compare-embeddings"] = cmd_compare_embeddings
    if len(argv) != 1 or argv[0] not in cmds:
        sys.exit(f"usage: ext1_pipeline_pilot_v1.py {{{'|'.join(cmds)}}}")
    cmds[argv[0]]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
