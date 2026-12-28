#!/usr/bin/env python3
"""Draw invented purchase bills with exact answers. Same seed, same bills.

  python scripts/make_synthetic.py                              the full set: 60 tune, 200 calibration, 320 test
  python scripts/make_synthetic.py --tune 7 --calibration 7 --test 14 --out data --workers 2

Layouts ``reversed``, ``voucher`` and ``handwritten`` appear only in the test split. ``long`` test bills (15 to 28 lines) give
skipped lines a fair chance to happen. One bill in eight has a line billed at 0.00: a sum of amounts cannot show that such a line was skipped.
Every second bill prints one subtotal per tax rate, which a careless check could mistake for the total. Everything printed is fictional; see src/aushank/synth/bills.py.
"""
from __future__ import annotations

import argparse
import gzip
import json
import random
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank import data                                                       # noqa: E402
from aushank.synth import bills, damage                                        # noqa: E402

READABLE = [r for r in damage.RECIPES if r != "blurred"]
_shapes, _taken = [], set()


def _init(seed):
    """Not the list as it stands today: it grows, and then the same seed would draw other pages than those that were scored."""
    global _shapes, _taken
    x = json.loads(gzip.decompress((ROOT / "data/registry/shapes_of_invented_pages.json.gz").read_bytes()))["first" if seed == 2026 else "second"]
    _shapes, _taken = x["batches"], set(x["codes"])


def one(job):
    out, split, k, seed = job
    rng = random.Random(seed)
    recipe = "blurred" if split == "test" and k % 20 == 19 else READABLE[k % len(READABLE)]
    held = split == "test" and k % 3 == 0
    layout = (bills.HELD_OUT[(k // 3) % len(bills.HELD_OUT)] if held else rng.choice(bills.SEEN))
    long = split == "test" and k % 4 == 1
    b = bills.make(f"{split}-{k:04d}", seed, _shapes, "dense" if long else layout, rng.randint(15, 28) if long else None, _taken, free_line=k % 8 == 5, tax_table=k % 2 == 0)
    d = damage.apply(bills.draw(b, 2200), recipe, seed)
    f = Path(out) / "synthetic" / "images" / f"{b.doc_id}.jpg"
    f.parent.mkdir(parents=True, exist_ok=True)
    d.image.save(f, quality=90)
    t = b.truth()
    t["boxes"] = {n: list(v) for n, v in d.boxes.items() if n in ("head", "body")}
    return {"doc_id": b.doc_id, "split": split, "image": f"images/{f.name}", "group": b.layout, "recipe": recipe, "truth": t}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tune", type=int, default=60)
    ap.add_argument("--calibration", type=int, default=200)
    ap.add_argument("--test", type=int, default=320)
    ap.add_argument("--seed", type=int, default=2026)
    ap.add_argument("--out", default=str(data.DATA))
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    jobs = [(a.out, s, k, a.seed * 100000 + i * 10000 + k) for i, (s, n) in enumerate((("tune", a.tune), ("calibration", a.calibration), ("test", a.test))) for k in range(n)]
    with Pool(a.workers, _init, (a.seed,)) as p:
        rows = p.map(one, jobs, chunksize=4)
    f = data.write("synthetic", rows, Path(a.out))
    print(f"{len(rows)} bills, {sum(len(r['truth']['lines']) for r in rows)} lines -> {f}")
