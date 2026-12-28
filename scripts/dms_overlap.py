#!/usr/bin/env python3
"""How many batches of the failed lists held here name one of the 13 medicines that Delhi's Drugs Monitoring System asks chemists to enter? No model.

  python scripts/dms_overlap.py            writes results/external/dms_overlap.json

The 13 names: "SOP for Drugs Monitoring System", chemist module, page 5, Drugs Control Department, Government of NCT of Delhi, https://drugsmonitoring.delhi.gov.in, read on 28 December 2026.
Counted by the name in the product text of the list. A product listed under a brand alone is not found, so this is a lower bound. It says nothing about Delhi: the lists cover the country.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from aushank.registry import Registry                                             # noqa: E402

NAMES = ("Alprazolam", "Buprenorphine", "Chlordiazepoxide", "Codeine", "Diazepam", "Diphenoxylate", "Midazolam", "Nitrazepam", "Pentazocine", "Pregabalin", "Tapentadol", "Tramadol", "Zolpidem")


def main() -> None:
    rows = Registry.held(ROOT).rows
    has = {n: [r for r in rows if n.lower() in r.product.lower()] for n in NAMES}
    every = {(r.code, r.expiry, r.product) for x in has.values() for r in x}
    out = {"what": __doc__.splitlines()[0], "definitions": __doc__, "batches_held": len(rows), "medicines_of_the_portal": len(NAMES), "batches_that_name_one": len(every), "medicines_with_a_failed_batch": sum(bool(x) for x in has.values()),
           "by_medicine": {n: len(x) for n, x in has.items()}}
    (ROOT / "results/external/dms_overlap.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "definitions"}, indent=1))


if __name__ == "__main__":
    main()
