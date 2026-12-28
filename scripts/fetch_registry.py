#!/usr/bin/env python3
"""Build data/registry/failed.csv: batches that failed a government quality test.

THE KIT ALREADY HOLDS THESE FILES: frozen on 25 December 2026, 6,956 rows of 93 months, the number the source states. Run this only
to take in a newer month.

  python scripts/fetch_registry.py                    download the compiled list (CC BY 4.0) again and freeze it
  python scripts/fetch_registry.py --pdf a.pdf b.pdf  add official monthly PDFs you have on disk

Compiled list: https://blacklisted.co.in/data, CC BY 4.0. Required credit line, also in NOTICE.md:
"Source: CDSCO / FSSAI, compiled by blacklisted.co.in". It is compiled from the monthly alerts of
CDSCO, the national regulator. Compare a sample with the official table before relying on it:
https://cdscoonline.gov.in/CDSCO/viewPublicNSQDrug

The compiled file ended with September 2026 when this kit was made. data/registry/late_2026.csv closes the gap: the complete
central and State tables of October and November 2026. Both are always loaded together (Registry.held).

Two files are written. failed.csv leaves out batches that expired before --since, because a shop cannot still be selling them
lawfully. failed_all.csv keeps everything and is used for the public bills, which are from about 2020 to 2023: scored against
today's list they would meet no batch of their own time, and the number of eye checks would look too small.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank import net                                                        # noqa: E402
from aushank.registry import Registry                                          # noqa: E402

URL = "https://blacklisted.co.in/data/nsq/all.csv"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--since", default="2026-12", help="drop batches that expired before this month")
    ap.add_argument("--csv", help="use a CSV that is already on disk")
    ap.add_argument("--pdf", nargs="*", default=[])
    a = ap.parse_args()
    raw = ROOT / "data/registry/raw_all.csv"
    if a.csv:
        raw = Path(a.csv)
    elif not raw.exists():
        raw.parent.mkdir(parents=True, exist_ok=True)
        raw.write_bytes(net.get(URL, timeout=120))
    reg = Registry.from_blacklisted(raw, a.since)
    everything = Registry.from_blacklisted(raw)
    if a.pdf:
        from make_lists import table_rows                         # same folder
        reg = reg.with_extra([f for p in a.pdf for f in table_rows(Path(p), as_failed=True)])
    out = ROOT / "data/registry/failed.csv"
    reg.save(out)
    everything.save(ROOT / "data/registry/failed_all.csv")
    lens = sorted(len(c) for c in reg.codes)
    meta = {"source": URL, "licence": "CC BY 4.0", "credit": "Source: CDSCO / FSSAI, compiled by blacklisted.co.in", "read_on": dt.date.today().isoformat(),
            "raw_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(), "rows_in_raw": len(everything), "kept_not_expired_before": a.since, "rows_kept": len(reg),
            "latest_month": everything.as_of, "months": sorted(everything.months), "all_sha256": hashlib.sha256((ROOT / "data/registry/failed_all.csv").read_bytes()).hexdigest(), "with_expiry": sum(bool(r.expiry) for r in reg.rows), "median_length": lens[len(lens) // 2] if lens else 0,
            "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}
    (ROOT / "data/registry/failed.meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in meta.items() if k != "months"}, indent=1))
    print("lists held now:", Registry.held(ROOT).coverage)


if __name__ == "__main__":
    main()
