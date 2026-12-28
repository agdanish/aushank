#!/usr/bin/env python3
"""What the V1 audit left open on the 100 receipts: which rows were skipped, and what were the rows that are not on the receipts? From V1's recordings and the labels of CORD. No model.

  .venv/bin/python scripts/v3/receipts_audit.py            writes results/v3/receipts_audit.json
V1 counted a zero-price addition as a row and paired rows with its own code (evaluation.rows_check, scripts/fetch_receipts.item_rows). Both are repeated here, then the same looks are scored with v3/receipts.RULE.
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts")]

from aushank import codes, mock, parse                                            # noqa: E402
from aushank.backends import Replay                                               # noqa: E402
from aushank.reader import Config, Doc, Reader                                    # noqa: E402
from fetch_receipts import item_rows                                              # noqa: E402
from v3 import receipts as R                                                      # noqa: E402


def main() -> None:
    f = ROOT / "results/recordings/receipts-test.jsonl"
    labels = {i: g for i, (_, g) in R.load("test").items()}
    ocr = {d["doc_id"]: "\n".join(w[0] for w in d["words"]) for d in map(json.loads, (R.OUT / "receipts_ocr_test.jsonl").read_text(encoding="utf-8").splitlines())}
    reader = Reader(Replay(None, f, "replay"), Config(**json.loads((ROOT / "configs/reader.json").read_text())))
    got = reader.read([Doc(i, None, "receipts", "receipt", None) for i in sorted(labels)])
    out: dict = {"what": __doc__, "definition": R.RULE, "receipts_with_ocr": len(ocr), "looks": {}}
    for name, use in (("one look", "f"), ("all looks", "fspo")):
        v1, kinds, skipped, detail, rows = Counter(), Counter(), {}, {}, 0
        for b in got:
            g, mine = labels[b.doc_id], b.only(use)
            truth = mock.truth_lines({"lines": item_rows(g["gt_parse"])[0]})
            shown = mock.shown_lines(mine.lines, use)
            at = mock.pairs(truth, shown)
            left, free = [x for k, x in enumerate(truth) if k not in at], [x for j, x in enumerate(shown) if j not in at.values()]
            pair = mock.pairs(left, free, 0.3)
            by_name = sum(codes.product_overlap(left[i].get("product"), free[j].get("product")) >= 0.5 for i, j in pair.items() if left[i].get("product") and free[j].get("product"))
            v1.update(rows=len(truth), found=len(at) + by_name, shown=len(shown), not_paired=len(shown) - len(at) - by_name)
            c = R.compare(g, [(x.get("product"), parse.whole(x.get("amount"))) for x in shown], ocr.get(b.doc_id, ""))
            rows += c.rows
            kinds.update({k: len(getattr(c, k)) for k in ("missing", "merged", "repeated", "totals", "other", "nowhere", "wrong_price")})
            if len(at) + by_name < len(truth):
                skipped[b.doc_id] = {"v1_missing": len(truth) - len(at) - by_name, "v3_missing": c.missing + c.merged, "read": [[x.get("product"), x.get("qty"), x.get("amount")] for x in shown]}
            if c.nowhere:
                detail[b.doc_id] = c.nowhere
        out["looks"][name] = {"v1_code": dict(v1), "v3_definition": {"printed_item_rows": rows, **kinds}, "receipts_that_v1_called_skipped": skipped, "nowhere": detail}
    (R.OUT / "receipts_audit.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    for k, v in out["looks"].items():
        print(k, v["v1_code"], v["v3_definition"])
        print(json.dumps(v["receipts_that_v1_called_skipped"], ensure_ascii=False)[:1500])
        print("  nowhere:", json.dumps(v["nowhere"], ensure_ascii=False)[:2500])


if __name__ == "__main__":
    main()
