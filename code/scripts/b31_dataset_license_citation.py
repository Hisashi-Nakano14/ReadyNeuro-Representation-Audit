#!/usr/bin/env python
"""Z4: license / citation table for the 21 primary studies and the model (metadata only, no inference)."""

from __future__ import annotations

import csv
import gzip
import importlib.util
import json
from datetime import datetime
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
SRC = Path("/data1/test/readyneuro/sources")
README = SRC / "openneuro_sidecars/_readme_21"
PART = SRC / "openneuro_sidecars/_participants_21"
SNAP = SRC / "openneuro_sidecars/_snapshots_21"


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}


def main() -> int:
    spec = importlib.util.spec_from_file_location("tfa", REPO / "scripts/b31_target_feasibility_audit.py")
    tfa = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tfa)
    studies = sorted({r["study"] for r in csv.DictReader(open(ART / "b31_primary_v1_final_runs.csv")) if r["cohort"] == "primary"})
    corpus = {r["accession"]: r for r in csv.DictReader(open(SRC / "ReadyNeuro/manifests/corpus_manifest.tsv"), delimiter="\t")}
    with gzip.open(SRC / "ReadyNeuro/manifests/openneuro_rebuild_manifest.jsonl.gz", "rt") as h:
        h.readline()
        manifest = [json.loads(l) for l in h]
    rows = []
    for st in studies:
        desc = load_json(README / f"{st}_dataset_description.json")
        recs = [r for r in manifest if r["accession"] == st]
        sampled = sorted(datetime.fromisoformat(r["sampled"].replace("Z", "+00:00")) for r in recs)
        uploaded = sorted(datetime.fromisoformat(r["uploaded"] + "T23:59:59+00:00") for r in recs)
        snaps = [(s["tag"], datetime.fromisoformat(s["created"].replace("Z", "+00:00")))
                 for s in ((load_json(SNAP / f"{st}.json").get("data") or {}).get("dataset") or {}).get("snapshots") or []]
        before = [s for s in snaps if s[1] < sampled[0]]
        between = [s for s in snaps if sampled[0] <= s[1] <= uploaded[-1]]
        used = max(before, key=lambda s: s[1])[0] if before else "unknown"
        status = "ambiguous (snapshot created between sampled and uploaded: " + ",".join(t for t, _ in between) + ")" if between else "determined"
        table, meta, psource = tfa.load_participants(st)
        refs = desc.get("ReferencesAndLinks")
        rows.append({
            "accession": st, "dataset_name": desc.get("Name", "unknown"),
            "dataset_doi_current_description": desc.get("DatasetDOI", "unknown"),
            "snapshot_used_by_rule": used, "snapshot_rule_status": status,
            "rule": "latest OpenNeuro snapshot created before the earliest manifest 'sampled' date (ReadyNeuro manifest _meta)",
            "sampled_range": f"{sampled[0].date()}..{sampled[-1].date()}",
            "license_dataset_description": desc.get("License", "unknown"),
            "license_readyneuro_corpus_manifest": corpus[st]["license"],
            "license_source_corpus_manifest": corpus[st]["license_source"],
            "how_to_acknowledge": (desc.get("HowToAcknowledge") or "")[:300] or "not stated in dataset_description.json",
            "references_and_links": json.dumps(refs, ensure_ascii=False)[:400] if refs else "not stated in dataset_description.json",
            "funding": json.dumps(desc.get("Funding"), ensure_ascii=False)[:200] if desc.get("Funding") else "",
            "citation_location": "dataset_description.json (HowToAcknowledge / ReferencesAndLinks); README may add more",
            "participants_total_in_participants_file": len(table) if table else "unknown",
            "participants_file": psource,
            "metadata_version_note": "dataset_description/participants fetched 2026-11-27 = current files, may differ from the snapshot used",
        })
    model_card = (SRC / "hf_model_card/README_42a31cfb.md").read_text()
    rows.append({
        "accession": "MODEL medarc/CortexMAE-ReadyNeuro", "dataset_name": "CortexMAE-ReadyNeuro encoder weights",
        "dataset_doi_current_description": "n/a", "snapshot_used_by_rule": "revision 42a31cfb053703cd5d20620699d79d6672ba14a4",
        "snapshot_rule_status": "determined (pinned revision)", "rule": "Hugging Face revision pinned in the probe config",
        "sampled_range": "", "license_dataset_description": "cc-by-nc-4.0 (model card front matter)",
        "license_readyneuro_corpus_manifest": "ReadyNeuro corpus: CC0 1.0 (repo README); code: MIT",
        "license_source_corpus_manifest": "README_42a31cfb.md",
        "how_to_acknowledge": "cite liu2026scaling (model card 'Citation' section); Brainmarks (Lane et al. 2026) if used",
        "references_and_links": "https://openreview.net/forum?id=rLMKAJCLc1",
        "funding": "", "citation_location": "README_42a31cfb.md, section 'Citation'",
        "participants_total_in_participants_file": "", "participants_file": "",
        "metadata_version_note": "weights used: readyneuro-747h/seed42 and readyneuro-22373h/seed42 (sha256 in probe config)",
    })
    assert "cc-by-nc-4.0" in model_card
    with open(ART / "b31_dataset_license_citation_table_v1.csv", "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r["accession"], "|", r["license_dataset_description"], "|", r["license_readyneuro_corpus_manifest"], "|",
              r["snapshot_used_by_rule"], r["snapshot_rule_status"][:60], "|", r["participants_total_in_participants_file"],
              "| ack:", "yes" if not r["how_to_acknowledge"].startswith("not stated") else "no",
              "| refs:", "yes" if not r["references_and_links"].startswith("not stated") else "no")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
