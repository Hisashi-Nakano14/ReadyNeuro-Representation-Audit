"""Contract check (2026-12-09; read-only question before the smoke, no code changed): what ext2_build_affine_v1 writes at the end (BUILD_COMPLETE.json,
done/<k>.json, qc/<k>.json, shards) vs what ext2_chain_v1.stage_build_check reads. Synthetic only, CPU."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path("/home/test/CortexMAE-ReadyNeuro")
sys.path.insert(0, str(REPO / "scripts"))
import ext2_build_affine_v1 as A  # noqa: E402
import ext2_chain_v1 as C  # noqa: E402

REC = json.loads((REPO / "artifacts" / "ext2_build_affine_rehearsal_v1.json").read_text())


def qc_record(det, vol):
    """qc/<k>.json as Build.process writes it (keys read by the chain: geometry.det_T1_to_template,
    geometry.volume_ratio_minus_1, flags.E3_det_out_of_range, flags.E4_volume_mismatch); flags by the same formula."""
    return {"key": "x", "geometry": {"det_T1_to_template": det, "volume_ratio_minus_1": vol, "runs": {}},
            "flags": {"E3_det_out_of_range": not (0.5 <= det <= 2.0), "E4_volume_mismatch": abs(vol) > 0.05}}


def make_build_tree(root: Path, keys, e1=(), geo=None, canary=()):
    """Per-subject outputs in the build's own layout (paths from the build module's functions)."""
    cfg = A.default_cfg()
    cfg.update({"root": str(root), "procs": 2, "ext1_preprocess_status": str(root / "none.csv")})
    (root).mkdir(parents=True, exist_ok=True)
    (root / "subjects.txt").write_text("".join(k + "\n" for k in keys))
    (root / "canary.txt").write_text("".join(k + "\n" for k in canary))
    cfg["subjects_file"], cfg["canary_file"] = str(root / "subjects.txt"), str(root / "canary.txt")
    b = A.Build(cfg)
    for k in keys:
        if k in e1:
            b.save_state(k, {"key": k, "attempts": [{"n": i, "result": "failed", "step": "build", "error": "synthetic"}
                                                    for i in (1, 2)]})
            continue
        det, vol = (geo or {}).get(k, (1.2, 0.01))
        A.write_json(b.lr / "qc" / f"{k}.json", qc_record(det, vol))
        tar = A.shard(cfg, k)
        tar.parent.mkdir(parents=True, exist_ok=True)
        tar.write_bytes(b"")
        Path(str(tar) + ".done").write_text("")
        A.write_json(b.done_path(k), {"key": k, "attempt": 1, "run_id": "r", "shard": str(tar)})
        st = {"key": k, "attempts": [{"n": 1, "result": "ok"}]}
        if k in canary:
            st["canary"] = {"key": k, "bitwise": True}
        b.save_state(k, st)
    return cfg, b


def chain_cfg(tmp: Path, build_root: Path, keys):
    c = C.default_cfg()
    (tmp / "cohort.txt").write_text("".join(k + "\n" for k in keys))
    c.update({"root": str(tmp / "chain"), "build_root": str(build_root), "cohort_ids": str(tmp / "cohort.txt"),
              "A_shards": str(build_root / "affine" / "shards" / "train" / C.AFFINE_SPACE)})
    Path(c["root"]).mkdir(parents=True, exist_ok=True)
    return c


def test_paths_agree():
    """The build's shard / done / qc paths = the chain's (same root)."""
    cfg = dict(A.default_cfg(), root="/x/build")
    c = dict(C.default_cfg(), build_root="/x/build",
             A_shards=str(Path("/x/build") / "affine" / "shards" / "train" / C.AFFINE_SPACE))
    assert A.shard(cfg, "k") == Path(c["A_shards"]) / "k.tar"
    assert A.lroot(cfg) == Path(c["build_root"]) / "affine"
    # production defaults point at each other
    assert C.default_cfg()["build_root"] == A.default_cfg()["root"]
    assert Path(C.default_cfg()["A_shards"]) == A.shard(A.default_cfg(), "k").parent


@pytest.mark.parametrize("case", ["1_normal", "3a_fail_once_retry_same_run", "3b_fail_once_restart", "4_fail_twice_E1",
                                  "5_kill_resume"])
def test_rehearsal_records_read_by_chain(tmp_path, case):
    """The BUILD_COMPLETE.json contents the real build wrote in its rehearsal, read by the chain's stage_build_check
    (per-subject files re-made synthetically to match: the rehearsal scratch was deleted)."""
    where = {"1_normal": "summary", "3a_fail_once_retry_same_run": "summary", "3b_fail_once_restart": "run2",
             "4_fail_twice_E1": "summary", "5_kill_resume": "after_resume"}[case]
    comp = REC["cases"][case][where]["complete"]
    e1 = [x["key"] for x in comp["failed_list"]]
    keys = sorted(set(e1) | {k for k in [f"dsOK0{i}__01" for i in range(1, comp["done"] + 1)]})
    assert len(keys) == comp["n_cohort"]
    root = tmp_path / "build"
    make_build_tree(root, keys, e1=e1)
    A.write_json(root / "BUILD_COMPLETE.json", comp)
    c = chain_cfg(tmp_path, root, keys)
    rc = C.stage_build_check(c)
    bc = json.loads((Path(c["root"]) / "build_check.json").read_text())
    assert rc == 0 and bc["problems"] == [], bc
    assert bc["E1"] == sorted(e1) and bc["n_done"] == comp["done"]


@pytest.mark.parametrize("variant", ["clean", "E3_E4_E1"])
def test_real_writer_then_chain(tmp_path, variant):
    """Build.run() (the real end-of-build code: counts, canary_state, qc_flags, failed_list) writes BUILD_COMPLETE.json;
    stage_build_check reads it."""
    keys = [f"dsT0{i}__01" for i in range(1, 7)]
    canary = keys[:2]
    e1, geo = (), {}
    if variant == "E3_E4_E1":
        e1 = (keys[5],)
        geo = {keys[2]: (2.4, 0.01), keys[3]: (1.1, -0.08), keys[4]: (0.45, 0.07)}
    cfg, b = make_build_tree(tmp_path / "build", keys, e1=e1, geo=geo, canary=canary)
    A.write_json(b.status_path, {"run_id": "rid", "status": "running"}); b.status = {"run_id": "rid", "status": "running"}
    assert b.run() == 0
    comp = json.loads((tmp_path / "build" / "BUILD_COMPLETE.json").read_text())
    c = chain_cfg(tmp_path, tmp_path / "build", keys)
    rc = C.stage_build_check(c)
    bc = json.loads((Path(c["root"]) / "build_check.json").read_text())
    assert rc == 0 and bc["problems"] == [], (bc, comp)
    if variant == "E3_E4_E1":
        assert comp["failed_list"][0]["key"] == keys[5] and len(comp["failed_list"][0]["attempts"]) == 2
        assert bc["E1"] == [keys[5]] and bc["E3"] == sorted([keys[2], keys[4]]) and bc["E4"] == sorted([keys[3], keys[4]])
        assert bc["counts"] == {"E1": 1, "E3": 2, "E4": 2, "union": 4}
    else:
        assert bc["counts"] == {"E1": 0, "E3": 0, "E4": 0, "union": 0} and bc["n_done"] == 6
    assert comp["canary"]["state"] == "passed"


def test_chain_detects_disagreement(tmp_path):
    """Sanity: the chain does notice a BUILD_COMPLETE that disagrees with the per-subject records."""
    keys = [f"dsT0{i}__01" for i in range(1, 4)]
    cfg, b = make_build_tree(tmp_path / "build", keys, geo={keys[0]: (2.4, 0.0)}, canary=keys[:1])
    A.write_json(b.status_path, {"run_id": "rid"}); b.status = {"run_id": "rid"}
    assert b.run() == 0
    p = tmp_path / "build" / "BUILD_COMPLETE.json"
    comp = json.loads(p.read_text())
    comp["qc_flags"]["E3_det_out_of_range"] = []
    p.write_text(json.dumps(comp))
    c = chain_cfg(tmp_path, tmp_path / "build", keys)
    assert C.stage_build_check(c) == 3
