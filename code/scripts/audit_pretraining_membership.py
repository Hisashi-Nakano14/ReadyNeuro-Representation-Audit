#!/usr/bin/env python
"""Audit which ReadyNeuro shards each released readyneuro-* checkpoint was pretrained on.

Metadata only: no fMRI is read. Inputs (all small, pinned, saved under --sources):

* this repo's ``configs/data/openneuro_*.yaml``  -- the training URL lists;
* ReadyNeuro ``manifests/openneuro_rebuild_manifest.jsonl.gz`` (one record per shard of the
  paper's corpus, with its batch) and ``manifests/corpus_manifest.tsv`` (one row per study);
* Hugging Face ``medarc/CortexMAE-ReadyNeuro`` ``MANIFEST.tsv`` (folder -> training run name);
* Hugging Face ``medarc/ReadyNeuro`` ``subset_manifest.tsv`` (which shards the 500 GB HF subset holds).

Membership here means "listed in the checkpoint's training URL set" (a batch prefix glob, or
the enumerated 1520h list), resolved against the paper's shard manifest. It is NOT a claim
that every clip of every listed shard was drawn; see the summary for that caveat.

    uv run --no-sync python scripts/audit_pretraining_membership.py
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import math
import re
import subprocess
import sys
from pathlib import Path

from webdataset.shardlists import expand_urls

REPO = Path(__file__).resolve().parent.parent
BUCKET = "s3://openneuro/v1/openneuro-pretrain-shards-v6"
HELD_OUT_BATCH = "b31"
# Scale order; the folder names on the Hub and the config names in configs/data/.
SCALES = ["747h", "1520h", "2984h", "5919h", "11837h", "22373h"]
CONFIG = {s: REPO / f"configs/data/openneuro_{s}.yaml" for s in SCALES}
# Claimed in each config's header comment (paper corpus / public bucket), checked below.
CLAIMED = {
    "747h": dict(shards=972, subjects=972, studies=459, public_shards=952, public_studies=447),
    "1520h": dict(shards=2002, subjects=2002, studies=604, public_shards=1969, public_studies=588),
    "2984h": dict(shards=3890, subjects=3890, studies=708, public_shards=3817, public_studies=691),
    "5919h": dict(shards=7801, subjects=7801, studies=762, public_shards=7658, public_studies=743),
    "11837h": dict(shards=15592, subjects=15578, studies=800, public_shards=15324, public_studies=779),
    "22373h": dict(shards=29740, subjects=29678, studies=837, public_shards=29256, public_studies=816),
}
CLAIMED_HOURS = {"747h": 747, "1520h": 1520, "2984h": 2984, "5919h": 5919, "11837h": 11837, "22373h": 22373}
# The byte -> hours rule make_openneuro_hours_urls.py uses (documented there as running high).
VOXELS = 183_000
TRAIN_STEPS, BATCH, CLIP_FRAMES = 200_000, 128, 16
PILOT_SHARD, PILOT_RUN = "ds004604__022", "func_gas_0"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(repo: Path, *args: str) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True,
                              text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def prefix_to_batch(prefix: str) -> str:
    """``.../openneuro-pretrain-shards-v6[-bN]/train/native`` -> ``b0`` / ``bN``."""
    match = re.fullmatch(re.escape(BUCKET) + r"(?:-b(\d+))?/train/native/?", prefix)
    if not match:
        raise ValueError(f"unrecognised training prefix {prefix!r}")
    return f"b{match.group(1) or 0}"


def url_to_batch_shard(url: str) -> tuple[str, str]:
    prefix, name = url.rsplit("/", 1)
    return prefix_to_batch(prefix), name.removesuffix(".tar")


def parse_config(path: Path) -> dict:
    """Return the config's training set as batches (globs) and/or explicit shards.

    Commented-out ``# - s3://...  # withdrawn`` lines in the enumerated list are kept as
    members: the config says the paper trained on them and only the public bucket lacks them.
    """
    import yaml

    data = yaml.safe_load(path.read_text())
    globs, explicit = set(), []
    for url in data["data"]["urls"]:
        for expanded in expand_urls(url):
            if expanded.endswith(".tar"):
                explicit.append((*url_to_batch_shard(expanded), "active"))
            else:
                globs.add(prefix_to_batch(expanded))
    for line in path.read_text().splitlines():
        match = re.match(r"\s*#\s*-\s*(s3://\S+\.tar)\s*#\s*withdrawn", line)
        if match:
            explicit.append((*url_to_batch_shard(match.group(1)), "commented_withdrawn"))
    validation = (data.get("validation") or {}).get("sets")
    return {"globs": globs, "explicit": explicit, "validation_sets": validation,
            "header": [l for l in path.read_text().splitlines() if l.startswith("#")]}


def regenerate_1520h(manifest: Path, corpus: Path) -> list[tuple[str, str]]:
    """Re-run the repo's own generator logic (without letting it write the yaml)."""
    spec = importlib.util.spec_from_file_location("gen", REPO / "configs/data/make_openneuro_hours_urls.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    gen.MANIFEST, gen.CORPUS, gen.OUTPUT = manifest, corpus, None
    hours, chosen = 0.0, []
    for record in gen.nested_order(gen.load()):  # identical to gen.main() up to the write
        if hours >= gen.TARGET_HOURS:
            break
        hours += record["bytes"] / gen.VOXELS / 3600
        chosen.append(record)
    return [(r["batch"], r["shard"]) for r in chosen]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--sources", type=Path, default=Path("/data1/test/readyneuro/sources"))
    parser.add_argument("--out", type=Path, default=REPO / "artifacts")
    args = parser.parse_args(argv)

    rn_repo = args.sources / "ReadyNeuro"
    manifest_path = rn_repo / "manifests/openneuro_rebuild_manifest.jsonl.gz"
    corpus_path = rn_repo / "manifests/corpus_manifest.tsv"
    hf_model_manifest = args.sources / "hf_model_card/MANIFEST_42a31cfb.tsv"
    hf_model_card = args.sources / "hf_model_card/README_42a31cfb.md"
    hf_subset = args.sources / "hf_dataset/subset_manifest_3f56867e.tsv"
    args.out.mkdir(parents=True, exist_ok=True)
    checks: list[tuple[str, bool, str]] = []

    def check(name: str, ok: bool, detail: str = "") -> None:
        checks.append((name, bool(ok), detail))

    # ---------------- load sources ----------------
    with gzip.open(manifest_path, "rt") as handle:
        meta = json.loads(handle.readline())["_meta"]
        records = [json.loads(line) for line in handle]
    check("manifest record count == _meta.records", len(records) == meta["records"],
          f"{len(records)} vs {meta['records']}")
    studies = {row["accession"]: row for row in csv.DictReader(open(corpus_path), delimiter="\t")}
    withdrawn = {acc for acc, row in studies.items() if row["withdrawn"] == "yes"}
    hf_rows = {row["shard"]: row for row in csv.DictReader(open(hf_subset), delimiter="\t")}
    hf_runs = {row["folder"]: row for row in csv.DictReader(open(hf_model_manifest), delimiter="\t")}

    by_key = {(r["batch"], r["shard"]): r for r in records}
    check("(batch, shard) unique in manifest", len(by_key) == len(records))
    name_count = collections.Counter(r["shard"] for r in records)

    # ---------------- checkpoint -> training config ----------------
    configs = {s: parse_config(CONFIG[s]) for s in SCALES}
    run_name_rule = {"747h": "b1", "1520h": "h1604", "2984h": "b4", "5919h": "b8", "11837h": "b16", "22373h": None}
    checkpoint_map = []
    for scale in SCALES:
        folders = sorted(f for f in hf_runs if f.startswith(f"readyneuro-{scale}/"))
        names = [hf_runs[f]["run"] for f in folders]
        token = run_name_rule[scale]
        # Model card: "b1, b4, b8 and b16 are the first 1, 4, 8 and 16 shard batches, and h1604 is the 1,520 h subset".
        if token is None:
            consistent = all(re.fullmatch(r"on-native-s\d+", n) for n in names)
        else:
            consistent = all(re.fullmatch(rf"on-native-{token}-s\d+", n) for n in names)
        globs = configs[scale]["globs"]
        if token and token.startswith("b"):
            consistent &= globs == {f"b{i}" for i in range(int(token[1:]))}
        if token is None:
            consistent &= globs == {f"b{i}" for i in range(31)}
        if token == "h1604":
            consistent &= not globs and bool(configs[scale]["explicit"])
        check(f"checkpoint {scale}: Hub run names agree with config", consistent, f"{folders} -> {names}")
        checkpoint_map.append((scale, folders, names, CONFIG[scale].relative_to(REPO)))

    # ---------------- membership per (batch, shard) ----------------
    members: dict[str, set[tuple[str, str]]] = {}
    for scale in SCALES:
        cfg = configs[scale]
        chosen = {k for k in by_key if k[0] in cfg["globs"]}
        for batch, shard, _ in cfg["explicit"]:
            chosen.add((batch, shard))
        missing_explicit = [(b, s) for b, s, _ in cfg["explicit"] if (b, s) not in by_key]
        check(f"{scale}: every explicit URL resolves to a manifest record", not missing_explicit,
              f"{len(missing_explicit)} unresolved")
        members[scale] = chosen
        check(f"{scale}: no training member is in {HELD_OUT_BATCH}",
              all(b != HELD_OUT_BATCH for b, _ in chosen))

    # 1520h: commented-out entries must be exactly the withdrawn-study ones.
    expl = configs["1520h"]["explicit"]
    bad = [(b, s, st) for b, s, st in expl if (st == "commented_withdrawn") != (s.split("__")[0] in withdrawn)]
    check("1520h: commented-out entries == shards of withdrawn studies", not bad, f"{len(bad)} mismatches")
    regenerated = regenerate_1520h(manifest_path, corpus_path)
    listed = [(b, s) for b, s, _ in expl]
    # The yaml interleaves active and commented lines in generator order; compare as order-insensitive and ordered.
    yaml_order = []
    for line in CONFIG["1520h"].read_text().splitlines():
        m = re.search(r"(s3://\S+\.tar)", line)
        if m:
            yaml_order.append(url_to_batch_shard(m.group(1)))
    check("1520h: yaml list == regenerated by make_openneuro_hours_urls.py (same order)",
          yaml_order == regenerated, f"{len(yaml_order)} vs {len(regenerated)}")
    check("1520h: contains all of b0", {k for k in by_key if k[0] == "b0"} <= set(listed))
    per_batch = collections.Counter(b for b, _ in listed)
    batch_sizes = collections.Counter(b for b, _ in by_key)
    order = sorted(per_batch, key=lambda b: int(b[1:]))
    full, partial = order[:-1], order[-1]
    check("1520h: whole batches then one partial batch (prefix of the nested order)",
          order == [f"b{i}" for i in range(len(order))]
          and all(per_batch[b] == batch_sizes[b] for b in full) and per_batch[partial] < batch_sizes[partial],
          ", ".join(f"{b}: {per_batch[b]}/{batch_sizes[b]}" for b in order))

    # ---------------- nesting ----------------
    def subjects(keys):
        return {(by_key[k]["accession"], by_key[k]["subject_dir"]) for k in keys}

    def study_set(keys):
        return {by_key[k]["accession"] for k in keys}

    for small, large in zip(SCALES, SCALES[1:]):
        check(f"nested shards {small} ⊂ {large}", members[small] <= members[large],
              f"{len(members[small] - members[large])} not contained")
        check(f"nested subjects {small} ⊂ {large}", subjects(members[small]) <= subjects(members[large]))
        check(f"nested studies {small} ⊂ {large}", study_set(members[small]) <= study_set(members[large]))

    # ---------------- header-claim verification ----------------
    scale_stats = {}
    for scale in SCALES:
        keys = members[scale]
        public = {k for k in keys if by_key[k]["accession"] not in withdrawn}
        est_hours = sum(by_key[k]["bytes"] for k in keys) / VOXELS / 3600
        stats = dict(
            shards=len(keys), studies=len(study_set(keys)), subjects=len(subjects(keys)),
            public_shards=len(public), public_studies=len(study_set(public)),
            withdrawn_shards=len(keys) - len(public),
            batches=sorted({b for b, _ in keys}, key=lambda b: int(b[1:])),
            runs_listed=sum(len(by_key[k]["runs"]) for k in keys),
            byte_estimated_hours=round(est_hours, 1),
        )
        scale_stats[scale] = stats
        for field, claimed in CLAIMED[scale].items():
            check(f"{scale}: {field} matches config header ({claimed})", stats[field] == claimed,
                  f"manifest gives {stats[field]}")
    held = {k for k in by_key if k[0] == HELD_OUT_BATCH}
    held_public = {k for k in held if by_key[k]["accession"] not in withdrawn}
    check("b31: 980 shards / 448 studies (manifests/README.md)",
          len(held) == 980 and len(study_set(held)) == 448, f"{len(held)} / {len(study_set(held))}")
    check("b31 public: 966 shards / 439 studies (config footnotes)",
          len(held_public) == 966 and len(study_set(held_public)) == 439,
          f"{len(held_public)} / {len(study_set(held_public))}")
    train_subjects = subjects(members["22373h"])
    held_subjects = subjects(held)
    check("no b31 subject (accession, subject_dir) appears in any training batch",
          not (held_subjects & train_subjects), f"{len(held_subjects & train_subjects)} overlap")

    # ---------------- per-shard rows ----------------
    def first_scale(key_set_by_scale, key):
        for scale in SCALES:
            if key in key_set_by_scale[scale]:
                return scale
        return "never"

    subj_members = {s: subjects(members[s]) for s in SCALES}
    study_members = {s: study_set(members[s]) for s in SCALES}

    def group(first: str) -> str:
        return {"never": "never_seen", SCALES[0]: "seen_at_all_scales"}.get(first, "seen_only_at_larger_scales")

    rows = []
    for r in records:
        key = (r["batch"], r["shard"])
        acc, subj = r["accession"], r["subject_dir"]
        study_row = studies.get(acc, {})
        shard_first = first_scale(members, key)
        subject_first = first_scale(subj_members, (acc, subj))
        study_first = first_scale(study_members, acc)
        hf = hf_rows.get(r["shard"]) if name_count[r["shard"]] == 1 else None
        row = {
            "batch": r["batch"],
            "shard": r["shard"],
            "accession": acc,
            "subject_dir": subj,
            "s3_url": f"{BUCKET if r['batch'] == 'b0' else f'{BUCKET}-{r['batch']}'}/train/native/{r['shard']}.tar",
            "study_withdrawn": "yes" if acc in withdrawn else "no",
            "in_public_bucket": "no (withdrawn study)" if acc in withdrawn else "expected (not listed; unverified)",
            "study_license": study_row.get("license", ""),
            "eval_overlap": study_row.get("eval_overlap", ""),
            "subject_in_two_batches": "yes" if name_count[r["shard"]] > 1 else "no",
            "n_runs_listed": len(r["runs"]),
            "run_labels_listed": ";".join(run["run"] for run in r["runs"]),
            "runs_stored": "unknown (finalizer may drop listed runs; needs shard member names)",
            "manifest_bytes": r["bytes"],
            "byte_estimated_hours": round(r["bytes"] / VOXELS / 3600, 4),
            "in_hf_subset": "yes" if hf else ("ambiguous (name in 2 batches)" if name_count[r["shard"]] > 1 and r["shard"] in hf_rows else "no"),
            "hf_subset_hours": hf["hours"] if hf else "",
            "hf_bytes_match_manifest": ("yes" if hf and int(hf["bytes"]) == r["bytes"] else ("NO" if hf else "")),
        }
        for scale in SCALES:
            row[f"train_{scale}"] = "yes" if key in members[scale] else "no"
        row |= {
            "shard_first_seen_scale": shard_first,
            "subject_first_seen_scale": subject_first,
            "study_first_seen_scale": study_first,
            "subject_group": group(subject_first),
            "study_group": group(study_first),
            "evidence": (
                "1520h: enumerated URL list (configs/data/openneuro_1520h.yaml, incl. commented withdrawn); "
                "others: batch-prefix glob in configs/data/openneuro_<h>.yaml; batch from "
                "openneuro_rebuild_manifest.jsonl.gz; checkpoint<->config via Hub MANIFEST.tsv run names"
            ),
        }
        rows.append(row)
    rows.sort(key=lambda r: (int(r["batch"][1:]), r["shard"]))

    csv_path = args.out / "pretraining_membership_audit.csv"
    with open(csv_path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    # Run-level detail (membership is inherited from the shard; no checkpoint subsets runs).
    runs_path = args.out / "pretraining_membership_runs.csv.gz"
    with gzip.open(runs_path, "wt", newline="") as handle:
        fields = ["batch", "shard", "run_label", "run_idx", "source_uri", "tr_acq", "runs_stored",
                  *[f"train_{s}" for s in SCALES]]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for r in records:
            key = (r["batch"], r["shard"])
            for run in r["runs"]:
                stored = "unknown"
                if r["shard"] == PILOT_SHARD and run["run"] == PILOT_RUN:
                    stored = "yes (read from HF copy in pilot_v1)"
                writer.writerow({
                    "batch": r["batch"], "shard": r["shard"], "run_label": run["run"], "run_idx": run["idx"],
                    "source_uri": run["uri"], "tr_acq": run.get("tr_acq"), "runs_stored": stored,
                    **{f"train_{s}": "yes" if key in members[s] else "no" for s in SCALES},
                })

    # Study-level table.
    study_path = args.out / "pretraining_membership_studies.csv"
    per_study = collections.defaultdict(list)
    for row in rows:
        per_study[row["accession"]].append(row)
    with open(study_path, "w", newline="") as handle:
        fields = ["accession", "withdrawn", "license", "eval_overlap", "study_first_seen_scale", "study_group",
                  *[f"train_shards_{s}" for s in SCALES], "heldout_b31_shards", "heldout_b31_in_hf_subset",
                  "corpus_manifest_train_subjects", "corpus_manifest_val_subjects"]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for acc in sorted(per_study):
            rs = per_study[acc]
            writer.writerow({
                "accession": acc, "withdrawn": rs[0]["study_withdrawn"], "license": rs[0]["study_license"],
                "eval_overlap": rs[0]["eval_overlap"], "study_first_seen_scale": rs[0]["study_first_seen_scale"],
                "study_group": rs[0]["study_group"],
                **{f"train_shards_{s}": sum(r[f"train_{s}"] == "yes" for r in rs) for s in SCALES},
                "heldout_b31_shards": sum(r["batch"] == HELD_OUT_BATCH for r in rs),
                "heldout_b31_in_hf_subset": sum(r["batch"] == HELD_OUT_BATCH and r["in_hf_subset"] == "yes" for r in rs),
                "corpus_manifest_train_subjects": studies[acc]["train_subjects"],
                "corpus_manifest_val_subjects": studies[acc]["val_subjects"],
            })
    check("every manifest accession is in corpus_manifest.tsv", set(per_study) <= set(studies))
    check("corpus_manifest train/val subject counts agree with shard manifest",
          all(int(studies[a]["train_subjects"]) == len({r["subject_dir"] for r in rs if r["batch"] != HELD_OUT_BATCH})
              and int(studies[a]["val_subjects"]) == len({r["subject_dir"] for r in rs if r["batch"] == HELD_OUT_BATCH})
              for a, rs in per_study.items()))

    # ---------------- summaries for the markdown ----------------
    hf_hit = [r for r in rows if r["in_hf_subset"] == "yes"]
    check("every HF subset shard resolves to one manifest record",
          len(hf_hit) == len(hf_rows), f"{len(hf_hit)} of {len(hf_rows)}")
    check("HF subset bytes == manifest bytes for every resolved shard",
          all(r["hf_bytes_match_manifest"] == "yes" for r in hf_hit))
    pilot = [r for r in rows if r["shard"] == PILOT_SHARD]
    groups = collections.Counter(r["subject_group"] for r in rows)
    study_groups = collections.Counter(per_study[a][0]["study_group"] for a in per_study)
    never_studies = sorted(a for a in per_study if per_study[a][0]["study_group"] == "never_seen")
    held_rows = [r for r in rows if r["batch"] == HELD_OUT_BATCH]
    held_by_study_group = collections.Counter(r["study_group"] for r in held_rows)
    held_public_rows = [r for r in held_rows if r["study_withdrawn"] == "no"]
    held_public_cc = [r for r in held_public_rows if r["study_license"] in {"CC0", "PDDL", "other: pd"}]
    held_overlap = sorted({r["accession"] for r in held_rows if r["eval_overlap"]})
    larger_rows = [r for r in rows if r["subject_group"] == "seen_only_at_larger_scales"]
    larger_by_first = collections.Counter(r["subject_first_seen_scale"] for r in larger_rows)
    hf_groups = collections.Counter(r["subject_group"] for r in hf_hit)
    hf_by_first = collections.Counter(r["subject_first_seen_scale"] for r in hf_hit)
    passes = {s: TRAIN_STEPS * BATCH / (CLAIMED_HOURS[s] * 3600 / CLIP_FRAMES) for s in SCALES}
    never_drawn = {s: math.exp(-passes[s]) * CLAIMED[s]["shards"] for s in SCALES}

    sources = [
        ("CortexMAE-ReadyNeuro repo", str(REPO), f"git {git(REPO, 'rev-parse', 'HEAD')}"),
        *[(f"training config {s}", str(CONFIG[s].relative_to(REPO)), f"sha256 {sha256(CONFIG[s])[:16]}…") for s in SCALES],
        ("1520h generator", "configs/data/make_openneuro_hours_urls.py",
         f"sha256 {sha256(REPO / 'configs/data/make_openneuro_hours_urls.py')[:16]}…"),
        ("ReadyNeuro repo (cloned, code not executed)", f"https://github.com/SophontAI/ReadyNeuro → {rn_repo}",
         f"git {git(rn_repo, 'rev-parse', 'HEAD')}; manifests identical to tag v0.1.0 "
         f"({'yes' if not git(rn_repo, 'diff', '--stat', 'v0.1.0', 'HEAD', '--', 'manifests/') else 'NO'})"),
        ("shard manifest", str(manifest_path), f"sha256 {sha256(manifest_path)}; _meta.generated {meta['generated']}"),
        ("study manifest", str(corpus_path), f"sha256 {sha256(corpus_path)}"),
        ("Hub model card", f"https://huggingface.co/medarc/CortexMAE-ReadyNeuro/raw/42a31cfb053703cd5d20620699d79d6672ba14a4/README.md → {hf_model_card}",
         f"sha256 {sha256(hf_model_card)[:16]}…"),
        ("Hub model MANIFEST.tsv", f"https://huggingface.co/medarc/CortexMAE-ReadyNeuro/raw/42a31cfb053703cd5d20620699d79d6672ba14a4/MANIFEST.tsv → {hf_model_manifest}",
         f"sha256 {sha256(hf_model_manifest)[:16]}…"),
        ("Hub dataset subset_manifest.tsv", f"https://huggingface.co/datasets/medarc/ReadyNeuro/raw/3f56867e2d42107dfa4dda99f4cb4a91be6d9712/subset_manifest.tsv → {hf_subset}",
         f"sha256 {sha256(hf_subset)[:16]}…"),
    ]
    payload = dict(
        generated=dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds"),
        checks=checks, scale_stats=scale_stats, checkpoint_map=[(s, f, n, str(c)) for s, f, n, c in checkpoint_map],
        groups=groups, study_groups=study_groups, never_studies=never_studies,
        held=len(held_rows), held_public=len(held_public_rows), held_public_cc=len(held_public_cc),
        held_studies=len({r["accession"] for r in held_rows}),
        held_public_studies=len({r["accession"] for r in held_public_rows}),
        held_by_study_group=held_by_study_group, held_overlap=held_overlap,
        held_hf=sum(r["in_hf_subset"] == "yes" for r in held_rows),
        held_runs=sum(r["n_runs_listed"] for r in held_public_rows),
        held_hours=round(sum(r["byte_estimated_hours"] for r in held_public_rows), 1),
        larger_by_first=larger_by_first, hf_groups=hf_groups, hf_by_first=hf_by_first,
        hf_total=len(hf_rows), pilot=pilot, passes=passes, never_drawn=never_drawn, sources=sources,
    )
    (args.out / "pretraining_membership_checks.json").write_text(json.dumps(payload, indent=1, default=str))
    failed = [c for c in checks if not c[1]]
    print(f"{len(checks)} checks, {len(failed)} failed")
    for name, ok, detail in checks:
        print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    print(json.dumps({k: payload[k] for k in ["groups", "study_groups", "never_studies", "held", "held_public",
                                              "held_public_cc", "held_studies", "held_public_studies",
                                              "held_by_study_group", "held_overlap", "held_hf", "held_runs",
                                              "held_hours", "larger_by_first", "hf_groups", "hf_by_first",
                                              "passes", "never_drawn"]}, indent=1, default=str))
    for s in SCALES:
        print(s, scale_stats[s])
    for p in pilot:
        print("pilot", {k: p[k] for k in p if k.startswith(("train_", "shard", "batch", "subject", "study", "run", "in_hf", "hf_"))})
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
