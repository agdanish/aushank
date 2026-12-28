#!/usr/bin/env python3
"""Fetch the public benchmark CORD v2: photos of shop and restaurant receipts with every item row labelled.

  python scripts/fetch_receipts.py            the official test split, 100 receipts (one file, about 230 MB)

Source: huggingface.co/datasets/naver-clova-ix/cord-v2, CC BY 4.0, Park et al. 2019, "CORD: A Consolidated Receipt
Dataset for Post-OCR Parsing". No public benchmark holds medicine bills or batch numbers (docs/TEST_PLAN.md, section 3).
CORD can still test one of our claims in public: is every printed row read, and does the arithmetic notice when one
is missing? Nothing is tuned on it, and the train split is not touched.

Rows without a price are remarks under an item ("less sugar") and are left out of the truth.
"""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank import data, net, parse                                           # noqa: E402

REV = "7f0115a4b758a71d6473b8d085751692da2fef98"
URL = f"https://huggingface.co/datasets/naver-clova-ix/cord-v2/resolve/{REV}/data/test-00000-of-00001-9c204eb3f4e11791.parquet"
SHA256 = "51c65f1788faff392abe2a0b55b023eb23e9be551c509138eaa3a832514224e7"


def _many(v) -> list:
    return v if isinstance(v, list) else [] if v is None else [v]


def _text(v) -> str | None:
    s = " ".join(str(x) for x in _many(v) if isinstance(x, (str, int, float))).strip()
    return s or None


def item_rows(gt_parse: dict) -> tuple[list[dict], int]:
    """(rows that carry a price, number of rows without one)."""
    out, bare = [], 0
    for m in _many(gt_parse.get("menu")):
        if not isinstance(m, dict):
            continue
        for x in [m, *[s for s in _many(m.get("sub")) if isinstance(s, dict)]]:
            price = next((p for p in (parse.whole((_many(x.get(k)) or [None])[-1]) for k in ("price", "itemsubtotal")) if p is not None), None)
            if price is None:
                bare += 1
                continue
            n = "".join(c for c in (_text(x.get("cnt")) or "").split(".")[0] if c.isdigit())
            out.append({"sno": None, "product": _text(x.get("nm")), "batch": None, "expiry": None, "qty": n or None, "amount": int(price)})
    return out, bare


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", help="a parquet file that is already on disk")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    import pyarrow.parquet as pq
    raw = Path(a.file).read_bytes() if a.file else net.get(URL, SHA256, tries=10)
    base, manifest, no_rows = data.DATA / "receipts", [], 0
    (base / "images").mkdir(parents=True, exist_ok=True)
    for k, r in enumerate(pq.read_table(io.BytesIO(raw)).to_pylist()[: a.limit]):
        rows, bare = item_rows(json.loads(r["ground_truth"])["gt_parse"])
        if not rows:
            no_rows += 1
            continue
        name = f"cord-test-{k:03d}"
        (base / "images" / name).write_bytes(r["image"]["bytes"])
        manifest.append({"doc_id": name, "split": "test", "image": f"images/{name}", "kind": "receipt", "group": name, "recipe": "phone photo",
                         "truth": {"lines": rows, "amount_total": None, "item_count": None, "rows_without_price": bare}})
    data.write("receipts", manifest)
    print(f"{len(manifest)} receipts, {sum(len(m['truth']['lines']) for m in manifest)} priced rows, {no_rows} receipts without a priced row left out")


if __name__ == "__main__":
    main()
