#!/usr/bin/env python3
"""Time of the two questions that Aushank asks on a processor without a graphics card, from the times recorded with the 340 invented bills of the main test (8-bit weights, 4 processor cores, one request at a time). No model.

  .venv/bin/python scripts/v3/cost_processor.py          results/v3/cost_processor.json
bills_per_day = 86,400 / mean seconds of the two answers of a bill: the machine never idle, no other work on it. No price is in it: we rented no processor machine and have no figure for one.
"""
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
main = json.loads((ROOT / "results/v3/eligible.json").read_text(encoding="utf-8"))
asked, plain, gpus = {}, {}, set()
for part in ("locked", "reserved"):
    for x in map(json.loads, (ROOT / f"v3data/recordings/v3-{part}.jsonl").read_text(encoding="utf-8").splitlines()):
        name = f"{part}:{x['doc_id']}"
        if name in main["pages_one_by_one"] and x["view"] in ("f", "totals"):
            asked.setdefault(name, {})[x["view"]] = x["sec"]
            gpus.add((x["gpu"], x["model"].split(":")[-1]))
        elif name in main["pages_one_by_one"] and x["view"] == "o":
            plain[name] = x["sec"]


def spread(v):
    v = sorted(v)
    return {"median_s": round(statistics.median(v), 1), "mean_s": round(statistics.mean(v), 1), "p95_s": round(v[int(0.95 * len(v)) - 1], 1), "longest_s": round(v[-1], 1)}


both = {k: v for k, v in asked.items() if len(v) == 2}
total = [sum(v.values()) for v in both.values()]
out = {"what": __doc__.splitlines()[0], "definitions": __doc__, "machine and precision": sorted(gpus), "bills": len(both), "bills_without_both_answers": main["pages"] - len(both), "printed_rows": main["printed_rows"],
       "both_questions": spread(total), "table_question": spread([v["f"] for v in both.values()]), "totals_question": spread([v["totals"] for v in both.values()]), "plain_ocr": spread(plain.values()),
       "bills_within_3_minutes_per_100": round(100 * sum(t <= 180 for t in total) / len(total), 1), "bills_per_day_never_idle": round(86400 / statistics.mean(total))}
(ROOT / "results/v3/cost_processor.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k != "definitions"}, indent=1))
