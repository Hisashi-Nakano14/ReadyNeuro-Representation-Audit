#!/usr/bin/env python
"""Q5 raw verification v2 (amendment artifacts/b31_posthoc_q5_amendment_v1.md). CPU only, read-only on the raw tree.

Fixes the pass criterion of scripts/b31_posthoc_q5_prepare_v1.py verify (unchanged, frozen), whose ETag condition
`etag_check.endswith("match")` rejected every real multipart result ("multipart match (part 8 MiB)").
The ETag acceptance is now EXACTLY the one the primary acquisition accepted (scripts/b31_primary_v1_freeze.py:
`str(etag_check).startswith("multipart match")`) - no wider. Everything else is unchanged: the same shard list, the same
measurement function (prepare_v1.verify_rows with b31_primary_v1.multipart_etag_ok: size, ETag, sha256, leftover .part),
the same report path and columns. Before writing, an existing report is copied to a timestamped name (never deleted).

  /home/test/CortexMAE-ReadyNeuro/.venv/bin/python scripts/b31_posthoc_q5_raw_verify_v2.py
"""

from __future__ import annotations

import csv
import datetime as dt
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
CRITERION = 'size_ok and str(etag_check).startswith("multipart match") and not partial_left (primary acquisition criterion)'


def etag_accepted(etag_check) -> bool:
    """Exactly the primary acquisition's acceptance (b31_primary_v1_freeze.py)."""
    return str(etag_check).startswith("multipart match")


def judge(rec: dict) -> bool:
    return bool(rec.get("size_ok")) and etag_accepted(rec.get("etag_check", "")) and not rec.get("partial_left")


def verify(rows: list[dict], raw: Path, etag_fn, report: Path) -> tuple[list[dict], Path | None]:
    import b31_posthoc_q5_prepare_v1 as p1

    res = p1.verify_rows(rows, raw, etag_fn)        # measurements unchanged; v1 'ok' is replaced below
    for r in res:
        r["ok"] = judge(r)
        r["ok_criterion"] = "v2: " + CRITERION
    backup = None
    if report.exists():
        backup = report.with_name(report.stem + "." + dt.datetime.now().strftime("%Y%m%dT%H%M%S") + report.suffix)
        shutil.copy2(report, backup)
    with open(report, "w", newline="") as h:
        w = csv.DictWriter(h, fieldnames=sorted({k for r in res for k in r}), lineterminator="\n")
        w.writeheader()
        w.writerows(res)
    return res, backup


def main() -> int:
    import b31_posthoc_q5_prepare_v1 as p1
    from b31_primary_v1 import multipart_etag_ok

    rows = list(csv.DictReader(open(p1.LIST_CSV)))
    report = p1.RAW.parent / "q5_raw_verification_v1.csv"
    res, backup = verify(rows, p1.RAW, multipart_etag_ok, report)
    bad = [r["shard"] for r in res if not r["ok"]]
    print(f"previous report kept as: {backup}")
    print(f"{len(res) - len(bad)} / {len(res)} shards OK (criterion: {CRITERION})")
    print("Q5 RAW VERIFY (v2): PASS" if not bad else f"Q5 RAW VERIFY (v2): FAIL {bad[:10]}")
    return 0 if not bad else 1


if __name__ == "__main__":
    raise SystemExit(main())
