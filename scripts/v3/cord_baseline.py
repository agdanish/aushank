#!/usr/bin/env python3
"""Plain OCR beside Patram on the public benchmark CORD v2, official test part, 100 receipts. Described afterwards, not registered. Recorded replies and recorded OCR words, no model.

  .venv/bin/python scripts/fetch_receipts.py            once: the labels, which are not redistributed
  .venv/bin/python scripts/v3/cord_baseline.py          results/v3/cord_baseline.json

patram      V1's one look at the receipt as recorded (bf16, NVIDIA A30), its rows paired with the labels as in evaluate.py
ocr rows    rows made from the words of plain OCR by v3/receipts.inventory: a price at the right edge and the words before it. That program was made while looking at these very receipts, which favours OCR
ocr words   no reader at all but an upper limit: the price stands somewhere in the words of OCR, whoever it belongs to
A row is right when name (85% alike, as in evaluate.py) and price are right. Brackets: 95%, 4,000 drawings of whole receipts, seed 1. p: exact sign test over receipts
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]

import numpy as np                                                                # noqa: E402
from scipy import stats                                                           # noqa: E402

from aushank import data, mock, parse                                             # noqa: E402
from aushank import evaluation as ev                                              # noqa: E402
from aushank.backends import Replay                                               # noqa: E402
from aushank.reader import Reader                                                 # noqa: E402
from aushank.schema import Cell, ReadLine                                         # noqa: E402
from product import simple                                                        # noqa: E402
from v3 import receipts                                                           # noqa: E402

OUT = ROOT / "results/v3/cord_baseline.json"
QTY = re.compile(r"^\s*\d+\s*[xX]?\s+")


def count(rows: list[dict], shown: list[dict]) -> list[int]:
    at = mock.pairs(rows, shown)
    hit = lambda f, i: i in at and ev._right(f, rows[i].get(f), shown[at[i]].get(f))                                     # noqa: E731
    return [sum(hit("product", i) for i in range(len(rows))), sum(hit("amount", i) for i in range(len(rows))), sum(hit("product", i) and hit("amount", i) for i in range(len(rows))), max(0, len(shown) - len(at))]


def main() -> int:
    docs = data.load("receipts", "test", to="nobody")
    if len(docs) != 100:
        sys.exit("run scripts/fetch_receipts.py first")
    tape = Replay(None, ROOT / "results/recordings/receipts-test.jsonl", "replay")
    words = {x["doc_id"]: x for x in map(json.loads, (ROOT / "results/v3/receipts_ocr_test.jsonl").open(encoding="utf-8"))}
    from dataclasses import replace
    got = {"patram": [], "ocr rows": []}
    n, up = [], []
    for d, b in zip(docs, Reader(tape, simple.config()).read([replace(d, dataset="receipts") for d in docs]), strict=True):
        truth = mock.truth_lines(d.truth)
        n.append(len(truth))
        got["patram"].append(count(truth, mock.shown_lines([x for x in b.lines if "f" in x.views], "f")))
        inv = receipts.inventory({**words[d.doc_id], "column": []})
        got["ocr rows"].append(count(truth, [ReadLine({"product": Cell(QTY.sub("", r.text)), "amount": Cell(str(r.price))}, "o") for r in inv.rows if not r.off]))
        text = {re.sub(r"\D", "", re.sub(r"[.,]00$", "", p)) for t, *_ in words[d.doc_id]["words"] for p in re.findall(r"\d[\d.,]*", t)}
        up.append(sum(str(int(parse.money(t.get("amount")) or 0)) in text for t in truth))
    n, pick = np.array(n), np.random.default_rng(1).integers(0, len(docs), (4000, len(docs)))

    def share(x) -> dict:
        x = np.asarray(x, float)
        lo, hi = np.quantile(100 * x[pick].sum(1) / n[pick].sum(1), [0.025, 0.975])
        return {"right": int(x.sum()), "of": int(n.sum()), "percent": round(100 * x.sum() / n.sum(), 2), "low": round(lo, 2), "high": round(hi, 2)}

    a, b = (np.array(got[k]) for k in ("patram", "ocr rows"))
    out = {"what": __doc__.splitlines()[0], "definitions": __doc__, "receipts": len(docs), "rows": int(n.sum()),
           **{k: {f: share(np.array(v)[:, i]) for i, f in enumerate(("name", "price", "whole row"))} | {"rows_that_are_no_item": int(np.array(v)[:, 3].sum())} for k, v in got.items()}, "ocr words": {"price": share(up)}}
    x, y = a[:, 2], b[:, 2]
    better, worse = int((x > y).sum()), int((x < y).sum())
    d = 100 * (x - y)[pick].sum(1) / n[pick].sum(1)
    out["whole row, patram minus ocr rows"] = {"points": round(100 * (x - y).sum() / n.sum(), 2), "low": round(np.quantile(d, 0.025), 2), "high": round(np.quantile(d, 0.975), 2), "receipts_better": better, "receipts_worse": worse, "p": round(float(stats.binomtest(better, better + worse).pvalue), 6)}
    OUT.write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "definitions"}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
