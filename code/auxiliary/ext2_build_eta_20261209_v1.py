"""J4: remaining build time from ext1's per-subject times x the ratio (ext2 affine, 8 procs / ext1, 12 procs) of the
subjects already done. Reads records only (no label): ext1 preprocess_status.csv, ext2 build state/*.json, pilot v2
build_status.csv, BUILD_STATUS.json."""
import csv, json, statistics as S, sys, datetime as dt
from pathlib import Path
B = Path("/data1/test/readyneuro/ext2/build_affine_v1")
ext1 = {}
for r in csv.DictReader(open("/data1/test/readyneuro/ext1/build/preprocess_status.csv")):
    if r["status"] == "ok":
        ext1[r["key"]] = float(r["seconds"])
keys = [k for k in Path("/home/test/CortexMAE-ReadyNeuro/artifacts/ext2_cohort_648_ids_v1.txt").read_text().split() if k]
status = json.loads((B / "BUILD_STATUS.json").read_text())
done, running, ratios, ratios_build = {}, set(status["running"]), [], []
for k in keys:
    p = B / "affine" / "state" / f"{k}.json"
    if (B / "affine" / "done" / f"{k}.json").exists() and p.exists():
        a = [x for x in json.loads(p.read_text())["attempts"] if x.get("result") == "ok"][-1]
        done[k] = a
        if k in ext1:
            ratios.append(a["seconds"] / ext1[k])
            ratios_build.append(a["step_seconds"]["build"] / ext1[k])
pilot = {}
pp = Path("/data1/test/readyneuro/ext2/pilot_v2/build_status.csv")
if pp.exists():
    rows = list(csv.DictReader(open(pp)))
    cols = list(rows[0]) if rows else []
    for r in rows:
        if r.get("level") == "affine" and r.get("status", r.get("result")) in ("ok",) and r.get("key") in ext1:
            pilot[r["key"]] = float(r["seconds"]) / ext1[r["key"]]
rem = [k for k in keys if k not in done]
rem_ext1 = [ext1.get(k) for k in rem]
missing_ext1 = sum(x is None for x in rem_ext1)
med_e1 = S.median(ext1.values())
rem_sum = sum(x if x is not None else med_e1 for x in rem_ext1)
q = lambda xs, p: sorted(xs)[min(len(xs) - 1, int(p * (len(xs) - 1) + 0.5))]
upd = dt.datetime.fromisoformat(status["updated"])
started = dt.datetime.fromisoformat(status["started"])
elapsed = (upd - started).total_seconds()
res = {"BUILD_STATUS": {k: status[k] for k in ("updated", "done", "failed", "remaining")} | {"n_running": len(running)},
       "elapsed_hours_at_update": round(elapsed / 3600, 2),
       "n_done_with_ratio": len(ratios),
       "ratio_total_ext2_over_ext1": {"median": S.median(ratios), "mean": S.mean(ratios), "q25": q(ratios, .25), "q75": q(ratios, .75),
                                       "min": min(ratios), "max": max(ratios)},
       "ratio_build_step_only": {"median": S.median(ratios_build), "mean": S.mean(ratios_build)},
       "pilot_v2_ratio_affine_over_ext1": {"n": len(pilot), "values": pilot, "median": S.median(pilot.values()) if pilot else None},
       "ext1_seconds": {"n": len(ext1), "median": med_e1, "done_subjects_mean": S.mean(ext1[k] for k in done if k in ext1),
                        "remaining_mean": rem_sum / len(rem), "remaining_missing_ext1_time": missing_ext1},
       "remaining_subjects": len(rem), "remaining_ext1_seconds_sum": rem_sum}
# consistency: CPU-seconds of done subjects / 8 vs elapsed
res["check_done_seconds_over_8_hours"] = round(sum(a["seconds"] for a in done.values()) / 8 / 3600, 2)
out = {}
for name, r in (("q25", res["ratio_total_ext2_over_ext1"]["q25"]), ("median", res["ratio_total_ext2_over_ext1"]["median"]),
                ("mean", res["ratio_total_ext2_over_ext1"]["mean"]), ("q75", res["ratio_total_ext2_over_ext1"]["q75"])):
    h = rem_sum * r / 8 / 3600
    out[name] = {"ratio": round(r, 3), "remaining_hours": round(h, 1), "end": (upd + dt.timedelta(hours=h)).isoformat(timespec="minutes")}
res["projection"] = out
Path(sys.argv[1]).write_text(json.dumps(res, indent=1, default=str))
print(json.dumps({k: v for k, v in res.items() if k != "pilot_v2_ratio_affine_over_ext1"} | {"pilot_median": res["pilot_v2_ratio_affine_over_ext1"]["median"], "pilot_n": len(pilot), "pilot_cols": cols}, indent=1, default=str))
