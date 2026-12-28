#!/usr/bin/env python3
"""How good is plain OCR on invented bills, by kind of damage? A real measurement that needs no GPU and no Patram.

  python scripts/ocr_baseline.py --pages 100 --handwritten 24

It tells two things before any GPU money is spent: how strong the free baseline is, and whether shrinking a page to
Patram's tile budget destroys print that OCR could read at full size. Writes results/ocr_baseline.json.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image                                                              # noqa: E402

from aushank import codes, page, tiles, witness                                 # noqa: E402
from aushank.channel import edit_distance                                       # noqa: E402
from aushank.mock import truth_lines                                            # noqa: E402
from aushank.reader import _align                                               # noqa: E402
from aushank.registry import Registry                                           # noqa: E402
from aushank.synth import bills, damage                                         # noqa: E402

REG = Registry.load(ROOT / "data/registry/nsq_sample.csv")
LAYOUTS = ["ruled", "boxed", "open", "dotmatrix", "dense", "reversed", "voucher"]


def score(want, got) -> list[int]:
    pair = {i: j for i, j in _align(want, got, need=1.0) if i is not None and j is not None}
    exact = near = month = 0
    for i, t in enumerate(want):
        if i in pair:
            a, b = codes.batch(t.get("batch")), codes.batch(got[pair[i]].get("batch"))
            exact += a == b
            near += b is not None and edit_distance(a, b) <= 1
            month += codes.expiry(got[pair[i]].get("expiry")) == t.get("expiry")
    return [len(want), len(pair), exact, near, month]


def one(job):
    k, hand = job
    recipe = ["clean_scan", "worn_scan", "phone", "carbon_scan"][k % 4] if hand else list(damage.RECIPES)[k % 10]
    b = bills.make(f"o{hand}{k}", (9500 if hand else 9000) + k, [r.batch for r in REG.rows], "handwritten" if hand else LAYOUTS[(k // 10) % 7], taken=set(REG.codes))
    img, _ = page.straighten(damage.apply(bills.draw(b, 2200), recipe, k).image)
    want, s = truth_lines(b.truth()), tiles.seen(*img.size)
    small = img.resize((int(img.width * s.scale), int(img.height * s.scale)), Image.LANCZOS) if s.scale < 1 else img
    return ("handwriting font" if hand else recipe), score(want, witness.read(img)[0]), score(want, witness.read(small)[0]), s.scale


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pages", type=int, default=100)
    ap.add_argument("--handwritten", type=int, default=24)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    with Pool(a.workers) as p:
        res = p.map(one, [(k, False) for k in range(a.pages)] + [(k, True) for k in range(a.handwritten)], chunksize=1)
    groups = collections.defaultdict(list)
    for r in res:
        groups[r[0]].append(r)
        groups["all printed" if r[0] != "handwriting font" else "all handwriting font"].append(r)
    out = {}
    for name, x in groups.items():
        f, s = ([sum(r[i][j] for r in x) for j in range(5)] for i in (1, 2))
        pct = lambda v: [round(100 * v[j] / v[0], 1) for j in range(1, 5)]                                          # noqa: E731
        out[name] = {"pages": len(x), "lines": f[0], "found_exact_near_expiry": pct(f), "same_at_patram_page_scale": pct(s), "scale": round(sum(r[3] for r in x) / len(x), 2)}
        print(f"{name:22s} {len(x):3d} pages {f[0]:4d} lines | lines found, batch exact, within one character, expiry: {pct(f)} | after shrinking to {out[name]['scale']}: {pct(s)}")
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results/ocr_baseline.json").write_text(json.dumps({"what": "PP-OCR through RapidOCR on invented bills. No Patram.", "groups": out}, indent=1), encoding="utf-8")
