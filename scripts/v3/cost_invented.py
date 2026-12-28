#!/usr/bin/env python3
"""Speed and price of the two questions that Aushank asks, on the 100 invented test pages, from the times recorded on a rented NVIDIA A30 (bf16, four requests at a time). No model.

  .venv/bin/python scripts/v3/cost_invented.py          results/v3/cost_invented.json
pages_per_minute = 60 x 4 / mean seconds of the two answers of a page. The price is that of the card for this time: before tax, without start-up, idle time, plain OCR and people.
"""
import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
speed, page = json.loads((ROOT / "results/speed_NVIDIA-A30_bf16.json").read_text(encoding="utf-8")), {}
tape = ROOT / "results/recordings/synthetic-test.jsonl"
if tape.exists():
    lines = tape.read_text(encoding="utf-8").splitlines()
else:                                                                             # the public copy packs its recordings
    import gzip
    lines = gzip.decompress(Path(f"{tape}.gz").read_bytes()).decode("utf-8").splitlines()
for x in map(json.loads, lines):
    if x["view"] in ("f", "totals"):
        page.setdefault(x["doc_id"], []).append((x["sec"], x["out"]))
t = sorted(sum(s for s, _ in v) for v in page.values() if len(v) == 2)
rate = 60 * 4 * len(t) / sum(t)
out = {"what": __doc__.splitlines()[0], "definitions": __doc__, "gpu": speed["gpu"], "precision": "bf16", "requests_at_a_time": 4, "priced_for_pages": 1000, "inr_per_hour": speed["inr_per_hour"], "pages": len(t), "response_median_s": round(statistics.median(t), 1),
       "response_p95_s": round(t[int(0.95 * len(t)) - 1], 1), "pages_per_minute": round(rate, 1), "inr_per_1000_pages": round(speed["inr_per_hour"] / 60 / rate * 1000), "tokens_out_per_page": round(sum(o or 0 for v in page.values() for _, o in v) / len(t))}
(ROOT / "results/v3/cost_invented.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in out.items() if k != "definitions"}, indent=1))
