#!/usr/bin/env python3
"""Pages a minute, response time and cost per 1,000 pages on a stated GPU. Run it ON the GPU machine.

  python scripts/speed.py --pages 200 --gpu-inr-per-hour 84.24 --set bills

Three routes: Patram's page look only, the app's route (second look where it matters), every page read twice.
Cost uses the list price before tax and measured wall time. Both the full queue and one bill at a time are
printed, because a small shop does not keep a GPU busy. The pages are tuning pages, taken again and again until there are enough: how long a page
takes says nothing about how well it is read, and test pages stay unseen.
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank import data                                                        # noqa: E402
from aushank.backends import WithWitness, make                                  # noqa: E402
from aushank.match import Matcher                                               # noqa: E402
from aushank.methods import second_look                                         # noqa: E402
from aushank.reader import Config, Reader                                       # noqa: E402
from aushank.registry import Registry                                           # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--set", default="synthetic")
    ap.add_argument("--split", help="default: the tuning pages of the set")
    ap.add_argument("--pages", type=int, default=200)
    ap.add_argument("--single", type=int, default=20)
    ap.add_argument("--gpu-inr-per-hour", type=float, required=True)
    ap.add_argument("--backend", default="openai")
    a = ap.parse_args()
    split = a.split or data.SPLITS.get(a.set, (None,))[0]
    if not split:
        sys.exit(f"{a.set} has no tuning pages. Take --set bills, lists or synthetic")
    docs = data.load(a.set, split, to=a.backend)
    if not docs:
        sys.exit("no pages: build the data first")
    many = [docs[i % len(docs)] for i in range(a.pages)]
    reg = Registry.held(ROOT)
    m, base = Matcher(reg), json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))
    inner = WithWitness(make(a.backend), workers=max(2, (os.cpu_count() or 2) - 2))
    routes = {"page look only": (Config(**{**base, "use_strips": False, "use_spell": False, "use_witness": False}), None),
              "as the app runs it": (Config(**base), lambda x: second_look(m, x)), "every page twice": (Config(**base), None)}
    res = {}
    for name, (cfg, worth_it) in routes.items():
        def go(batch):
            t = time.perf_counter()
            r = Reader(inner, cfg)
            b = r.read(batch, worth_it)
            if r.failed or r.refused:
                sys.exit(f"{len(r.failed) + len(r.refused)} calls failed, so the time means nothing. First: {(r.failed + r.refused)[0]}")
            again = sum("where" in x for x in r.last_replies) if worth_it else 0
            return time.perf_counter() - t, sum(x.calls for x in b), again, sum(x.prompt_tokens for x in b), sum(x.output_tokens for x in b)
        wall, calls, again, tin, tout = go(many)
        one = [go([d])[0] for d in many[: a.single]]
        per = wall / a.pages
        res[name] = {"pages": a.pages, "pages_per_minute": round(60 / per, 1), "inr_per_1000_pages_full_queue": round(1000 * per * a.gpu_inr_per_hour / 3600, 1),
                     "response_median_s": round(statistics.median(one), 1), "response_p95_s": round(statistics.quantiles(one, n=20)[-1] if len(one) > 1 else one[0], 1),
                     "inr_per_1000_pages_one_at_a_time": round(1000 * statistics.mean(one) * a.gpu_inr_per_hour / 3600, 1), "patram_calls_per_page": round(calls / a.pages, 2),
                     "second_look_share": round(again / a.pages, 3), "tokens_in_per_page": round(tin / a.pages), "tokens_out_per_page": round(tout / a.pages)}
        print(name, json.dumps(res[name]))
    gpu, prec = os.environ.get("PATRAM_GPU", "unknown"), os.environ.get("PATRAM_PRECISION", "bf16")
    f = ROOT / ("results/partial" if "SIMULATED" in inner.identity else "results") / f"speed_{gpu.replace(' ', '-')}_{prec}.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"gpu": gpu, "precision": prec, "model": inner.identity, "simulated": "SIMULATED" in inner.identity, "set": a.set, "split": split, "different_pages": min(len(docs), a.pages), "inr_per_hour": a.gpu_inr_per_hour,
                             "price_note": "list price before tax", "concurrency": os.environ.get("PATRAM_CONCURRENCY", "12"), "routes": res}, indent=1), encoding="utf-8")
    print("written to", f)


if __name__ == "__main__":
    main()
