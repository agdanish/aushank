#!/usr/bin/env python3
"""Plain OCR (RapidOCR, the witness of V1) and the rows of ink for receipts of CORD v2. Processor only, one thread. Appends to results/v3/receipts_ocr_<part>.jsonl and goes on where it stopped.

  nice -n 15 .venv/bin/python scripts/v3/receipts_ocr.py test validation          the locked part is refused until V3 is frozen (v3/receipts.closed)

For each receipt: the size and matrix of the straightened page, every word with its box, and every row of print (aushank.page.text_rows) with the ink in 48 columns across the page.
The rows of ink in the column of prices (v3/receipts.column) go to results/v3/receipts_column_<part>.json, made anew each time.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

os.environ.setdefault("AUSHANK_OCR_THREADS", "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

import numpy as np                                                                # noqa: E402

from aushank import page, witness                                                 # noqa: E402
from aushank.reader import Doc, _Page                                             # noqa: E402
from v3 import receipts                                                           # noqa: E402


def one(doc_id: str, raw: bytes) -> dict:
    pg = _Page(Doc(doc_id, raw, "receipts", "receipt", None))
    img, t = pg.img, time.perf_counter()
    words = witness.words(img)
    sec = time.perf_counter() - t
    m = page.ink(img)
    rows = [{"band": [int(a), int(b)], "ink": [round(float(c.mean()), 3) for c in np.array_split(m[a:b], 48, axis=1)]} for a, b in page.text_rows(img)]
    return {"doc_id": doc_id, "size": list(img.size), "matrix": [[float(f"{v:.9g}") for v in r] for r in pg.matrix], "sec": round(sec, 2),
            "words": [[w.text, *(round(v, 1) for v in (w.x0, w.y0, w.x1, w.y1)), round(w.score, 3)] for w in words], "rows": rows}


def main() -> None:
    for part in sys.argv[1:]:
        receipts.load(part)                                                       # refuses here, before any file is made
        out = receipts.OUT / f"receipts_ocr_{part}.jsonl"
        have = {json.loads(x)["doc_id"] for x in out.read_text(encoding="utf-8").splitlines()} if out.exists() else set()
        with out.open("a", encoding="utf-8") as f:
            for n, (doc_id, (raw, _)) in enumerate(receipts.load(part).items(), 1):
                if doc_id not in have:
                    f.write(json.dumps(one(doc_id, raw), ensure_ascii=False) + "\n")
                    f.flush()
        print(part, n, "receipts have OCR", flush=True)
        seen, cols = {d["doc_id"]: d for d in map(json.loads, out.read_text(encoding="utf-8").splitlines())}, {}
        for doc_id, (raw, _) in receipts.load(part).items():
            cols[doc_id] = receipts.column(_Page(Doc(doc_id, raw, "receipts", "receipt", None)).img, seen[doc_id])
        (receipts.OUT / f"receipts_column_{part}.json").write_text(json.dumps(cols), encoding="utf-8")
        print(part, "column of prices done", flush=True)


if __name__ == "__main__":
    main()
