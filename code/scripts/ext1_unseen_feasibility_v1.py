#!/usr/bin/env python
"""ext1: metadata-only feasibility audit of OpenNeuro studies NOT used by ReadyNeuro.

Criteria: artifacts/ext1_unseen_feasibility_criteria_v1.md / .yaml (committed before any catalog query, ce66089).
Only small metadata is fetched (GraphQL responses, anonymous S3 list responses, participants.tsv/.json,
dataset_description.json, one rest BOLD sidecar per candidate + dataset-level task-*_bold.json). No images, no weights.
Every response is cached under CACHE and its size added to a byte ledger; the run stops above STOP_BYTES.

  python scripts/ext1_unseen_feasibility_v1.py catalog      # GraphQL catalog of public datasets
  python scripts/ext1_unseen_feasibility_v1.py prescreen    # validate the summary-task prescreen on used studies
  python scripts/ext1_unseen_feasibility_v1.py listing      # S3 listings for the condition-3 set
  python scripts/ext1_unseen_feasibility_v1.py metadata     # participants / description / readme / sidecars
  python scripts/ext1_unseen_feasibility_v1.py review       # licence strings + overlap passages for reading (no counts)
  python scripts/ext1_unseen_feasibility_v1.py tabulate     # apply the criteria; write outputs once
"""

from __future__ import annotations

import csv
import gzip
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ART = REPO / "artifacts"
CACHE = Path("/data1/test/readyneuro/sources/ext1_catalog_v1")
LEDGER = CACHE / "byte_ledger.json"
STOP_BYTES = 450_000_000
UA = "metadata-audit-client"
GQL = "https://openneuro.org/crn/graphql"
S3 = "https://s3.amazonaws.com/openneuro.org"
RN = Path("/data1/test/readyneuro/sources/ReadyNeuro/manifests")
CORPUS_DATE = "2026-07-16"
MAX_USED = "ds008162"
HUMAN = frozenset({"", "human", "humans", "homo sapiens", "homo sapien"})
REST_PLAIN = re.compile(r"^(bold)?rest(ing)?(state)?(\d+|ap|pa)?$")
SEX_MAP = {"m": "M", "male": "M", "f": "F", "female": "F"}
OVERLAP_WORDS = re.compile(r"same (participants|subjects|cohort|individuals|sample)|subset of|overlap|also (included|part of)|"
                           r"previously (released|published|shared)|openneuro\.org/datasets/ds\d{6}|\bds\d{6}\b", re.I)
_lock = threading.Lock()


# ----------------------------------------------------------------------------- pure (unit-tested)
def is_rest_plain(label: str) -> bool:
    return bool(REST_PLAIN.match((label or "").lower()))


def task_label(key: str) -> str | None:
    m = re.search(r"_task-([^_]+)_", key.rsplit("/", 1)[-1])
    return m.group(1) if m else None


def is_bids_file(key: str) -> bool:
    low = key.lower()
    return "/derivatives/" not in low and "/sourcedata/" not in low


def is_human(species) -> bool:
    return species is None or str(species).strip().lower() in HUMAN


def is_fmri_catalog(summary: dict | None) -> bool:
    """Condition 2 at catalog level (deviation D1: no dataTypes field in API 5.13.0):
    secondaryModalities contains mri_functional (case-insensitive) OR (modalities has mri AND tasks non-empty)."""
    if not summary:
        return False
    sec = {str(x).lower() for x in summary.get("secondaryModalities") or []}
    mod = {str(x).lower() for x in summary.get("modalities") or []}
    return "mri_functional" in sec or ("mri" in mod and bool(summary.get("tasks")))


def norm_sex(value, levels: dict | None):
    if value is None:
        return None
    v = str(value).strip()
    if v == "" or v.lower() in ("n/a", "na", "nan", "none"):
        return None
    if v.lower() in SEX_MAP:
        return SEX_MAP[v.lower()]
    if levels and v in levels:
        lv = str(levels[v]).strip().lower()
        return SEX_MAP.get(lv) or {"men": "M", "women": "F"}.get(lv)
    return None


def is_new(accession: str, pub_date: str | None) -> bool:
    if int(accession[2:]) > int(MAX_USED[2:]):
        return True
    return bool(pub_date) and pub_date[:10] > CORPUS_DATE


def subject_files(keys: list[tuple[str, int]]) -> dict:
    """{sub: {"t1": [...], "rest": [...], "bold": [...], "bytes_t1_rest": int}} from (key, size) of raw BIDS files."""
    out = {}
    for k, size in keys:
        if not is_bids_file(k):
            continue
        parts = k.split("/")
        if len(parts) < 3 or not parts[1].startswith("sub-"):
            continue
        s = out.setdefault(parts[1], {"t1": [], "rest": [], "bold": [], "bytes_t1_rest": 0})
        name = parts[-1]
        if re.search(r"_T1w\.nii(\.gz)?$", name) and "/anat/" in k:
            s["t1"].append(k)
            s["bytes_t1_rest"] += size
        elif re.search(r"_bold\.nii(\.gz)?$", name) and "/func/" in k:
            s["bold"].append(k)
            if is_rest_plain(task_label(k)):
                s["rest"].append(k)
                s["bytes_t1_rest"] += size
    return out


def tiers(F: int, M: int) -> dict:
    return {"A_plus": F >= 10 and M >= 10, "A": F >= 5 and M >= 5}


def decide(new_counts: dict, all_counts: dict) -> str:
    if new_counts["A_plus"] >= 12:
        return "EXT1 FEASIBILITY = GO (A+)"
    if new_counts["A"] >= 8:
        return "EXT1 FEASIBILITY = GO (A)"
    if all_counts["A_plus"] >= 12 or all_counts["A"] >= 8:
        return "EXT1 FEASIBILITY = CONDITIONAL (depends on older studies not included in the corpus)"
    return "EXT1 FEASIBILITY = NO-GO"


# ----------------------------------------------------------------------------- fetch with ledger
def _ledger_add(n: int, what: str):
    with _lock:
        d = json.loads(LEDGER.read_text()) if LEDGER.exists() else {"total_bytes": 0, "by_kind": {}}
        d["total_bytes"] += n
        d["by_kind"][what] = d["by_kind"].get(what, 0) + n
        LEDGER.write_text(json.dumps(d, indent=1))
        if d["total_bytes"] > STOP_BYTES:
            raise SystemExit(f"byte ledger above {STOP_BYTES}: stop and report")


def _get(url: str, kind: str, data: bytes | None = None, attempts: int = 4) -> bytes | None:
    headers = {"User-Agent": UA}
    if data is not None:
        headers["Content-Type"] = "application/json"
    for i in range(attempts):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=headers), timeout=90) as r:
                body = r.read()
            _ledger_add(len(body), kind)
            return body
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            time.sleep(2 * (i + 1))
        except (urllib.error.URLError, TimeoutError, ConnectionError):
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"failed after {attempts} attempts: {url}")


GQL_ERRORS: list = []


def gql(query: str, partial: bool = False) -> dict:
    body = _get(GQL, "graphql", json.dumps({"query": query}).encode())
    d = json.loads(body)
    if d.get("errors"):
        if partial and d.get("data"):
            GQL_ERRORS.extend(e.get("message") for e in d["errors"])      # e.g. one dataset's snapshot 404
            return d["data"]
        raise RuntimeError(d["errors"][0].get("message"))
    return d["data"]


def cached_json(path: Path, fetch):
    if path.exists():
        return json.loads(path.read_text())
    obj = fetch()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))
    return obj


def s3_list(prefix: str, delimiter: str | None = None) -> tuple[list[tuple[str, int]], list[str]]:
    keys, prefixes, token = [], [], None
    ns = "{http://s3.amazonaws.com/doc/2006-03-01/}"
    while True:
        q = {"list-type": "2", "prefix": prefix}
        if delimiter:
            q["delimiter"] = delimiter
        if token:
            q["continuation-token"] = token
        body = _get(f"{S3}?{urllib.parse.urlencode(q)}", "s3_list")
        if body is None:
            raise PermissionError(prefix)
        root = ET.fromstring(body)
        keys += [(c.find(ns + "Key").text, int(c.find(ns + "Size").text)) for c in root.findall(ns + "Contents")]
        prefixes += [p.find(ns + "Prefix").text for p in root.findall(ns + "CommonPrefixes")]
        if root.find(ns + "IsTruncated").text != "true":
            return keys, prefixes
        token = root.find(ns + "NextContinuationToken").text


# ----------------------------------------------------------------------------- used studies
def used_studies() -> set[str]:
    a = {r["accession"] for r in csv.DictReader(open(ART / "b31_pretraining_study_list_v1.csv"))}
    b = {r["accession"] for r in csv.DictReader(open(RN / "corpus_manifest.tsv"), delimiter="\t")}
    return a | b


# ----------------------------------------------------------------------------- stages
FIELDS = ("id created publishDate metadata { species firstSnapshotCreatedAt } "
          "latestSnapshot { tag created size summary { modalities secondaryModalities tasks totalFiles subjects } "
          "description { Name License } }")


def cmd_catalog():
    CACHE.mkdir(parents=True, exist_ok=True)

    def fetch():
        nodes, after = [], None
        while True:
            arg = f'first: 100, filterBy: {{public: true}}' + (f', after: "{after}"' if after else "")
            d = gql(f"{{ datasets({arg}) {{ pageInfo {{ hasNextPage endCursor count }} edges {{ node {{ {FIELDS} }} }} }} }}",
                    partial=True)
            ds = d["datasets"]
            nodes += [e["node"] for e in ds["edges"] if e and e.get("node")]
            print(f"[catalog] {len(nodes)} / {ds['pageInfo']['count']}", flush=True)
            if not ds["pageInfo"]["hasNextPage"]:
                return {"fetched": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "count_reported": ds["pageInfo"]["count"], "nodes": nodes,
                        "graphql_errors": GQL_ERRORS}
            after = ds["pageInfo"]["endCursor"]
    cat = cached_json(CACHE / "catalog.json", fetch)
    print(f"catalog: {len(cat['nodes'])} public datasets (reported {cat['count_reported']})")


def catalog():
    cat = json.loads((CACHE / "catalog.json").read_text())
    return {n["id"]: n for n in cat["nodes"]}


def summary_rest(node) -> bool:
    s = (node.get("latestSnapshot") or {}).get("summary") or {}
    return any(is_rest_plain(re.sub(r"[\s_\-]", "", str(t))) or is_rest_plain(str(t)) for t in s.get("tasks") or [])


def cmd_prescreen():
    cat = catalog()
    with gzip.open(RN / "openneuro_rebuild_manifest.jsonl.gz", "rt") as h:
        h.readline()
        man = [json.loads(l) for l in h]
    mrest = Counter()
    for r in man:
        mrest[r["accession"]] |= 0
        if any(is_rest_plain(task_label(x["uri"]) or "") for x in r["runs"]):
            mrest[r["accession"]] = 1
    checked = [a for a in mrest if a in cat]
    miss = [a for a in checked if mrest[a] and not summary_rest(cat[a])]
    extra = [a for a in checked if not mrest[a] and summary_rest(cat[a])]
    res = {"used_studies_in_catalog": len(checked), "manifest_rest_plain": sum(mrest[a] for a in checked),
           "summary_misses": miss, "summary_extra_not_in_manifest_runs": len(extra),
           "prescreen_usable": not miss}
    (CACHE / "prescreen_validation.json").write_text(json.dumps(res, indent=1))
    print(json.dumps({k: (v if k != "summary_misses" else len(v)) for k, v in res.items()}, indent=1))


def condition_sets():
    cat = catalog()
    used = used_studies()
    c1 = sorted(a for a in cat if re.match(r"^ds\d{6}$", a) and a not in used)
    c2 = [a for a in c1 if is_human((cat[a].get("metadata") or {}).get("species"))
          and is_fmri_catalog((cat[a].get("latestSnapshot") or {}).get("summary"))]
    return cat, used, c1, c2


def cmd_listing():
    cat, used, c1, c2 = condition_sets()
    pv = json.loads((CACHE / "prescreen_validation.json").read_text())
    todo = [a for a in c2 if summary_rest(cat[a])] if pv["prescreen_usable"] else list(c2)
    est = sum(((cat[a].get("latestSnapshot") or {}).get("summary") or {}).get("totalFiles") or 0 for a in todo) * 420
    print(f"listing {len(todo)} studies (prescreen {'used' if pv['prescreen_usable'] else 'NOT used'}); "
          f"rough list-size estimate {est/1e6:.0f} MB", flush=True)
    (CACHE / "listing_plan.json").write_text(json.dumps({"todo": todo, "estimate_bytes": est,
                                                         "prescreen_used": pv["prescreen_usable"]}, indent=1))
    if est > STOP_BYTES:
        sys.exit("estimated listing size above the limit: stop and report")

    def one(a):
        p = CACHE / "listing" / f"{a}.json"
        if p.exists():
            return
        try:
            _, subs = s3_list(f"{a}/", "/")
            subs = [s for s in subs if s.split("/")[1].startswith("sub-")]
            keys = []
            for s in subs:
                keys += s3_list(s)[0]
            obj = {"accession": a, "n_sub_dirs": len(subs), "keys": keys, "error": None}
        except PermissionError as e:
            obj = {"accession": a, "n_sub_dirs": 0, "keys": [], "error": f"listing denied: {e}"}
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj))
    with ThreadPoolExecutor(8) as pool:
        for i, _ in enumerate(pool.map(one, todo)):
            if i % 25 == 0:
                print(f"[listing] {i}/{len(todo)}", flush=True)
    print("listing done")


def _fetch_file(a: str, rel: str, kind: str) -> bytes | None:
    p = CACHE / "files" / a / rel.replace("/", "__")
    miss = p.with_suffix(p.suffix + ".absent")
    if p.exists():
        return p.read_bytes()
    if miss.exists():
        return None
    body = _get(f"{S3}/{a}/{urllib.parse.quote(rel)}", kind)
    p.parent.mkdir(parents=True, exist_ok=True)
    if body is None:
        miss.write_text("")
        return None
    p.write_bytes(body)
    return body


def listing(a):
    p = CACHE / "listing" / f"{a}.json"
    return json.loads(p.read_text()) if p.exists() else None


def cond3_studies(c2):
    out = []
    for a in c2:
        L = listing(a)
        if L and any(f["rest"] for f in subject_files(L["keys"]).values()):
            out.append(a)
    return out


def cmd_metadata():
    cat, used, c1, c2 = condition_sets()
    c3 = cond3_studies(c2)
    print(f"metadata for {len(c3)} condition-3 studies", flush=True)

    def one(a):
        _fetch_file(a, "participants.tsv", "participants")
        _fetch_file(a, "participants.json", "participants")
        _fetch_file(a, "dataset_description.json", "description")
        snap = (cat[a].get("latestSnapshot") or {}).get("tag")
        p = CACHE / "readme" / f"{a}.json"
        if not p.exists() and snap:
            try:
                d = gql(f'{{ snapshot(datasetId: "{a}", tag: "{snap}") {{ readme }} }}')
                txt = (d.get("snapshot") or {}).get("readme")
            except RuntimeError as e:
                txt = None
                (CACHE / "readme").mkdir(parents=True, exist_ok=True)
                (CACHE / "readme" / f"{a}.error").write_text(str(e))
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"readme": txt}))
        # one rest BOLD sidecar (first subject, first rest run) + dataset-level task json
        files = subject_files(listing(a)["keys"])
        rest = sorted(k for f in files.values() for k in f["rest"])
        if rest:
            k = rest[0]
            _fetch_file(a, re.sub(r"\.nii(\.gz)?$", ".json", k.split("/", 1)[1]), "sidecar")
            _fetch_file(a, f"task-{task_label(k)}_bold.json", "sidecar")
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(one, c3))
    print("metadata done")


def read_participants(a):
    tsv = _cached(a, "participants.tsv")
    js = _cached(a, "participants.json")
    meta = {}
    if js:
        try:
            meta = json.loads(js.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            meta = {}
    if not tsv:
        return None, meta, "participants.tsv absent"
    try:
        text = tsv.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = tsv.decode("latin-1")
    rows = list(csv.DictReader(text.splitlines(), delimiter="\t"))
    if not rows:
        return None, meta, "participants.tsv empty"
    idcol = next((c for c in rows[0] if c and c.strip().lower() in ("participant_id", "bids_id")), None)
    if idcol is None:
        return None, meta, "participants.tsv has no participant_id column"
    table = {}
    for r in rows:
        pid = (r.get(idcol) or "").strip()
        if pid and not pid.startswith("sub-"):
            pid = f"sub-{pid}"
        if pid:
            table[pid] = r
    return table, meta, "ok"


def _cached(a, rel):
    p = CACHE / "files" / a / rel.replace("/", "__")
    return p.read_bytes() if p.exists() else None


def sex_column(table: dict) -> str | None:
    cols = next(iter(table.values())).keys()
    for want in ("sex", "gender"):
        c = next((c for c in cols if c and c.strip().lower() == want), None)
        if c:
            return c
    return None


def age_range(table: dict):
    cols = next(iter(table.values())).keys()
    c = next((c for c in cols if c and c.strip().lower() in ("age", "age_years", "ageatscan", "age_at_scan")), None)
    vals = []
    for r in table.values():
        try:
            x = float(str(r.get(c, "")).strip())
            if x == x:
                vals.append(x)
        except (TypeError, ValueError):
            pass
    return (min(vals), max(vals), c) if vals else (None, None, c)


def overlap_hits(a, used):
    desc_raw = _cached(a, "dataset_description.json")
    try:
        desc = json.loads(desc_raw.decode("utf-8-sig")) if desc_raw else {}
    except (ValueError, UnicodeDecodeError):
        desc = {}
    rd = CACHE / "readme" / f"{a}.json"
    readme = (json.loads(rd.read_text()).get("readme") if rd.exists() else None) or ""
    text = json.dumps(desc, ensure_ascii=False) + "\n" + readme
    hits = []
    for m in OVERLAP_WORDS.finditer(text):
        frag = text[max(0, m.start() - 160): m.end() + 160].replace("\n", " ")
        hits.append({"match": m.group(0), "used_ids_nearby": sorted(set(re.findall(r"ds\d{6}", frag)) & used), "context": frag})
    return desc, readme, hits


def cmd_review():
    """Writes, for the condition-3 studies with >= 1 binary-sex subject, the licence strings and the overlap passages
    for CC to read (conditions 5 and 6). Writes no counts or tiers."""
    cat, used, c1, c2 = condition_sets()
    c3 = cond3_studies(c2)
    out = []
    for a in c3:
        table, meta, _ = read_participants(a)
        col = sex_column(table) if table else None
        levels = (next((v for k, v in meta.items() if col and k.strip().lower() == col.strip().lower() and isinstance(v, dict)), {})
                  or {}).get("Levels") if col else None
        if not (table and col and any(norm_sex(r.get(col), levels) for r in table.values())):
            continue
        desc, _, hits = overlap_hits(a, used)
        lic = desc.get("License") or ((cat[a].get("latestSnapshot") or {}).get("description") or {}).get("License") or "unstated"
        out.append({"accession": a, "license": lic, "hits": hits})
    (CACHE / "review_conditions_5_6.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"review: {len(out)} studies, {sum(1 for o in out if o['hits'])} with overlap flags; "
          f"licences: {Counter(str(o['license'])[:40] for o in out).most_common(12)}")


def cmd_tabulate():
    out_csv = ART / "ext1_unseen_candidate_studies_v1.csv"
    out_json = ART / "ext1_unseen_feasibility_result_v1.json"
    if out_csv.exists() or out_json.exists():
        sys.exit("outputs exist; tabulate runs once")
    cat, used, c1, c2_catalog = condition_sets()
    plan = json.loads((CACHE / "listing_plan.json").read_text())
    listed = {a: listing(a) for a in plan["todo"]}
    # condition 2 re-check at listing (>= 1 *_bold.nii*); unlisted (prescreen-failed) studies keep the catalog verdict
    c2 = [a for a in c2_catalog if a not in listed or any(f["bold"] for f in subject_files(listed[a]["keys"]).values())]
    c3 = [a for a in c2 if a in listed and any(f["rest"] for f in subject_files(listed[a]["keys"]).values())]
    rows, c4, c5, c6, excl6, flagged = [], [], [], [], [], []
    for a in c3:
        node = cat[a]
        snap = node.get("latestSnapshot") or {}
        files = subject_files(listed[a]["keys"])
        table, meta, pstat = read_participants(a)
        col = sex_column(table) if table else None
        levels = (next((v for k, v in meta.items() if col and k.strip().lower() == col.strip().lower() and isinstance(v, dict)), {})
                  or {}).get("Levels") if col else None
        sex = {pid: norm_sex(r.get(col), levels) for pid, r in table.items()} if (table and col) else {}
        n_sex = sum(1 for v in sex.values() if v)
        elig = {s: sex.get(s) for s, f in files.items() if sex.get(s) in ("F", "M") and f["rest"] and f["t1"]}
        F, M = sum(v == "F" for v in elig.values()), sum(v == "M" for v in elig.values())
        desc_raw = _cached(a, "dataset_description.json")
        try:
            desc = json.loads(desc_raw.decode("utf-8-sig")) if desc_raw else {}
        except (ValueError, UnicodeDecodeError):
            desc = {}
        lic = desc.get("License") or (snap.get("description") or {}).get("License") or "unstated"
        rd = CACHE / "readme" / f"{a}.json"
        readme = (json.loads(rd.read_text()).get("readme") if rd.exists() else None) or ""
        text = json.dumps(desc, ensure_ascii=False) + "\n" + readme
        hits = []
        for m in OVERLAP_WORDS.finditer(text):
            frag = text[max(0, m.start() - 160): m.end() + 160].replace("\n", " ")
            ids = set(re.findall(r"ds\d{6}", frag)) & used
            hits.append({"match": m.group(0), "used_ids_nearby": sorted(ids), "context": frag})
        sc = {}
        rest = sorted(k for f in files.values() for k in f["rest"])
        if rest:
            for rel in (re.sub(r"\.nii(\.gz)?$", ".json", rest[0].split("/", 1)[1]), f"task-{task_label(rest[0])}_bold.json"):
                b = _cached(a, rel)
                if b:
                    try:
                        sc = json.loads(b.decode("utf-8-sig")) | sc
                    except (ValueError, UnicodeDecodeError):
                        pass
        pub = node.get("publishDate") or (node.get("metadata") or {}).get("firstSnapshotCreatedAt")
        ag = age_range(table) if table else (None, None, None)
        row = {"accession": a, "name": (snap.get("description") or {}).get("Name") or desc.get("Name") or "",
               "publish_date": (pub or "")[:10], "publish_date_source": "publishDate" if node.get("publishDate") else
               ("firstSnapshotCreatedAt" if pub else "unknown"),
               "new_or_older": "new" if is_new(a, pub) else "older",
               "n_subject_dirs": len(files), "n_participants_rows": len(table) if table else 0,
               "participants_status": pstat, "sex_column": col or "", "n_sex_clear": n_sex,
               "n_with_rest_plain": sum(1 for f in files.values() if f["rest"]),
               "n_with_t1w": sum(1 for f in files.values() if f["t1"]),
               "eligible_F": F, "eligible_M": M, "eligible_total": F + M,
               "tier": "A+" if tiers(F, M)["A_plus"] else ("A" if tiers(F, M)["A"] else ""),
               "age_min": ag[0], "age_max": ag[1], "age_column": ag[2] or "",
               "anat_T1w_present": any(f["t1"] for f in files.values()),
               "sidecar_Manufacturer": "Manufacturer" in sc, "sidecar_ManufacturersModelName": "ManufacturersModelName" in sc,
               "sidecar_MagneticFieldStrength": "MagneticFieldStrength" in sc, "sidecar_RepetitionTime": "RepetitionTime" in sc,
               "sidecar_checked": bool(sc), "license": str(lic).replace("\n", " ")[:200],
               "overlap_flags": len(hits), "overlap_used_ids_mentioned": ";".join(sorted({i for h in hits for i in h["used_ids_nearby"]})),
               "overlap_status": "", "snapshot_size_bytes": snap.get("size"),
               "eligible_t1_rest_bytes": sum(files[s]["bytes_t1_rest"] for s in elig),
               "duration": "duration unverified", "older_reason": "", "notes": ""}
        if not row["new_or_older"] == "new":       # I3: only reasons checkable from metadata; else reason unknown
            row["older_reason"] = ("reason unknown" if any(f["t1"] and f["bold"] for f in files.values())
                                   else "no subject with both T1w and BOLD in the file listing")
        rows.append(row)
        if hits:
            flagged.append({"accession": a, "hits": hits})
        if n_sex > 0:
            c4.append(a)
    # condition 5: all c4 are public & listed; licence exclusions only if explicitly forbidding (decided by reading)
    lic_excl = json.loads((CACHE / "license_exclusions.json").read_text()) if (CACHE / "license_exclusions.json").exists() else {}
    c5 = [a for a in c4 if a not in lic_excl]
    ov_excl = json.loads((CACHE / "overlap_exclusions.json").read_text()) if (CACHE / "overlap_exclusions.json").exists() else {}
    c6 = [a for a in c5 if a not in ov_excl]
    notes = json.loads((CACHE / "review_notes.json").read_text()) if (CACHE / "review_notes.json").exists() else {}
    for r in rows:
        a = r["accession"]
        if a in notes:
            r["notes"] = notes[a]
        r["overlap_status"] = ("excluded: " + ov_excl[a]) if a in ov_excl else ("overlap unknown" if a in c5 else "")
        if a in lic_excl:
            r["notes"] = "excluded by licence: " + lic_excl[a]
        r["passes_all_conditions"] = a in c6
    with open(out_csv, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    (CACHE / "overlap_flagged_passages.json").write_text(json.dumps(flagged, indent=1, ensure_ascii=False))
    fin = [r for r in rows if r["passes_all_conditions"]]

    def counts(rs):
        ap = [r for r in rs if r["tier"] == "A+"]
        aa = [r for r in rs if r["tier"] in ("A+", "A")]
        return {"A_plus": len(ap), "A_plus_subjects": sum(r["eligible_total"] for r in ap),
                "A": len(aa), "A_subjects": sum(r["eligible_total"] for r in aa),
                "ge10_eligible_any_sex": sum(1 for r in rs if r["eligible_total"] >= 10), "studies": len(rs)}
    new = counts([r for r in fin if r["new_or_older"] == "new"])
    older = counts([r for r in fin if r["new_or_older"] == "older"])
    both = counts(fin)
    res = {"criteria": "artifacts/ext1_unseen_feasibility_criteria_v1.md (commit ce66089)",
           "catalog_public_datasets": len(cat), "used_studies": len(used),
           "condition_counts": {"catalog_public_dsNNNNNN": len([a for a in cat if re.match(r'^ds\d{6}$', a)]),
                                "c1_not_used": len(c1), "c2_human_fmri_catalog": len(c2_catalog),
                                "c2_after_listing_recheck": len(c2), "c3_rest_plain": len(c3), "c4_binary_sex": len(c4),
                                "c5_not_withdrawn_licence": len(c5), "c6_no_described_overlap": len(c6)},
           "prescreen": plan, "new": new, "older": older, "new_plus_older": both, "decision": decide(new, both),
           "tier_studies": [{k: r[k] for k in ("accession", "name", "new_or_older", "tier", "eligible_F", "eligible_M",
                                               "eligible_total", "snapshot_size_bytes", "eligible_t1_rest_bytes", "overlap_status")}
                            for r in fin if r["tier"]],
           "byte_ledger": json.loads(LEDGER.read_text())}
    out_json.write_text(json.dumps(res, indent=1, default=str))
    print(json.dumps({k: v for k, v in res.items() if k not in ("tier_studies", "prescreen")}, indent=1, default=str))


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    cmds = {"catalog": cmd_catalog, "prescreen": cmd_prescreen, "listing": cmd_listing, "metadata": cmd_metadata,
            "review": cmd_review, "tabulate": cmd_tabulate}
    if len(argv) != 1 or argv[0] not in cmds:
        sys.exit(f"usage: ext1_unseen_feasibility_v1.py {{{'|'.join(cmds)}}}")
    cmds[argv[0]]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
