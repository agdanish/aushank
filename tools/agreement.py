#!/usr/bin/env python3
"""Do two live passes agree? Greedy decoding on a busy server is not perfectly repeatable, so we measure it.

  python tools/agreement.py results results/rerun        writes results/rerun/agreement.json
"""
from __future__ import annotations

import gzip
import json
import sys
from pathlib import Path


def replies(folder: Path) -> dict:
    out = {}
    for f in sorted((folder / "recordings").glob("*.jsonl*")):
        with (gzip.open if f.suffix == ".gz" else open)(f, "rt", encoding="utf-8") as fh:
            for x in fh:
                if x.strip():
                    d = json.loads(x)
                    if not str(d.get("model", "")).startswith("witness"):
                        out[d["dataset"], d["doc_id"], d["view"]] = d["text"]
    return out


if __name__ == "__main__":
    a, b = (Path(p) for p in sys.argv[1:3])
    x, y = replies(a), replies(b)
    both = x.keys() & y.keys()
    res = {"replies_compared": len(both), "identical_replies_percent": round(100 * sum(x[k] == y[k] for k in both) / max(1, len(both)), 2), "sets": {}}
    one, two = (json.loads((p / "summary.json").read_text(encoding="utf-8")) for p in (a, b))
    s, t = one["sets"], two["sets"]
    res["models"] = [", ".join(x.get("model") or []) for x in (one, two)]
    res["how"] = "a second time on the same server" if res["models"][0] == res["models"][1] else f"on another server ({res['models'][1]})"
    for name in s.keys() & t.keys():
        res["sets"][name] = {m: {"missed_first": s[name]["methods"][m]["missed_per_100"], "missed_second": t[name]["methods"][m]["missed_per_100"],
                                 "eye_checks_first": s[name]["methods"][m]["eye_checks_per_100"], "eye_checks_second": t[name]["methods"][m]["eye_checks_per_100"]}
                             for m in ("near_expiry", "ocr", "aushank", "lean") if m in s[name]["methods"] and m in t[name]["methods"]}
    (b / "agreement.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    print(json.dumps(res, indent=1))
