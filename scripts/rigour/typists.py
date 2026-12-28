#!/usr/bin/env python3
"""How fast and how alike did the two typists work? Reads only what they sent (v2/labels/typed), before any third look. Prints and stores counts, never a batch number.

  .venv/bin/python scripts/rigour/typists.py        results/rigour/v2_typists.json
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts/rigour")]

import v2_label_page as t                                                         # noqa: E402


def speed(x: dict) -> dict:
    x = [b for b in x.values() if b.get("sec")]
    lines, sec = sum(len(b["lines"]) for b in x), sum(min(b["sec"], 600) for b in x)
    return {"bills": len(x), "lines": lines, "minutes": round(sec / 60, 1), "seconds_a_bill": round(sec / max(1, len(x)), 1), "seconds_a_line": round(sec / max(1, lines), 1),
            "numbers_not_readable": sum(q for b in x for *_, q in b["lines"]), "bills_over_10_minutes_cut_to_10": sum(b["sec"] > 600 for b in x), "private_data_seen": [b["id"] for b in x if b["other"] == "private"], "no_bill": [b["id"] for b in x if b["other"] == "unusable"]}


def alike(a: dict, b: dict) -> dict:
    both = sorted(set(a) & set(b))
    r = {"bills_typed_by_both": len(both), "same_number_of_lines": sum(len(a[i]["lines"]) == len(b[i]["lines"]) for i in both), "bills_alike_in_all": sum(not t.differ(a[i], b[i]) for i in both), "lines": 0, "batch_same": 0, "expiry_same": 0, "amount_same": 0,
         "both_say_not_readable": 0, "one_says_not_readable": 0}
    for i in both:
        if len(a[i]["lines"]) != len(b[i]["lines"]):
            continue
        for x, y in zip(a[i]["lines"], b[i]["lines"]):
            p, q = t.clean(x), t.clean(y)
            r["lines"] += 1
            raw = [re.sub(r"[^A-Z0-9]", "", z[0].upper()) for z in (x, y)]                    # an entry without a digit is no number for the scorer: two different ones are no agreement
            r["batch_same"] += p[0] == q[0] and p[3] == q[3] and (bool(p[0]) or raw[0] == raw[1])
            r["expiry_same"] += p[1] == q[1]
            r["amount_same"] += p[2] == q[2]
            r["both_say_not_readable"] += p[3] and q[3]
            r["one_says_not_readable"] += p[3] != q[3]
    return r


if __name__ == "__main__":
    a, b = t.load("A"), t.load("B")
    res = {"what": __doc__.splitlines()[0], "first": speed(a), "second": speed(b), "before_any_third_look": alike(a, b)}
    (ROOT / "results/rigour/v2_typists.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
    for n, x in (("first", res["first"]), ("second", res["second"])):
        if x["bills"]:
            print(f"{n}: {127 - x['bills']} bills left, about {(127 - x['bills']) * x['seconds_a_bill'] / 60:.0f} minutes at this speed")
