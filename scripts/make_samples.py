#!/usr/bin/env python3
"""Seven invented bills for the product page, with recorded replies so that it works without a GPU.

  python scripts/make_samples.py                         records with the running Patram server
  python scripts/make_samples.py --backend simulated     placeholder replies, only to look at the screens

Failed batches on these bills are real entries of the official list with generic medicine names; everything else is
fictional. tools/publish.py refuses samples recorded with the simulated reader.
Run it again after every change of a prompt or of configs/reader.json: a recording answers only the exact question it was
made with. A test fails until then. The old recording stays in place if the server does not answer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank import check                                                       # noqa: E402
from aushank.backends import Replay, WithWitness, make                          # noqa: E402
from aushank.backends.simulated import SimulatedReader                          # noqa: E402
from aushank.match import Matcher                                               # noqa: E402
from aushank.reader import Config, Doc, Reader                                  # noqa: E402
from aushank.registry import Registry                                           # noqa: E402
from aushank.synth import bills, damage                                         # noqa: E402
from aushank.synth.bills import Drawn                                          # noqa: E402

PLAN = [("carbon", "Carbon copy", "ruled", "carbon_scan", 7, 1, 11), ("photo", "Phone photo, stamped", "boxed", "phone_hard", 6, 1, 23), ("long", "Long bill, 22 lines", "dense", "worn_scan", 22, 0, 35),
        ("dots", "Faded dot-matrix print", "dotmatrix", "faded_scan", 9, 1, 41), ("issue", "Hospital issue voucher", "voucher", "phone", 10, 0, 58), ("memo", "Cash memo without batch numbers", "memo", "phone", 5, 0, 64), ("folded", "Folded, one line hidden", "ruled", "fold", 8, 0, 77)]


def fold(d: Drawn, row: int) -> Drawn:
    """A crease that hides one printed line, as on a bill that was folded in the file: the part below slides up over it."""
    a, b = d.boxes[f"row:{row}"][1], d.boxes[f"row:{row + 1}"][1]
    px = np.concatenate([np.asarray(d.image.convert("RGB"))[:a], np.asarray(d.image.convert("RGB"))[b:]]).astype(np.float32)
    for i in range(16):                                               # the shadow along the crease
        px[a + i] *= 0.58 + 0.026 * i
        px[a - 1 - i] *= min(1.0, 0.86 + 0.01 * i)
    up = lambda y: y - (b - a) if y >= b else min(y, a)                                                                                              # noqa: E731
    return Drawn(Image.fromarray(px.astype(np.uint8)), {k: (x0, up(y0), x1, up(y1)) for k, (x0, y0, x1, y1) in d.boxes.items()})


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--backend", default="openai")
    a = ap.parse_args()
    out, new = ROOT / "app/samples", ROOT / "app/samples.new"          # pictures and recording change together or not at all
    shutil.rmtree(new, ignore_errors=True)
    new.mkdir(parents=True)
    rec = new / "recordings.jsonl"
    reg = Registry.held(ROOT)
    generic = [r for r in reg.rows if r.expiry and len(r.code) >= 7 and "brand" not in r.product.lower() and re.match(r"(Compound Sodium Lactate|Paracetamol|Amoxycillin|Metronidazole|Telmisartan|Rabeprazole|Gentamicin|Glimepiride|Pantoprazole|Dextrose)\b", r.product)]
    docs, meta = [], []
    for k, (name, title, layout, recipe, n, plant, seed) in enumerate(PLAN):
        b = bills.make(name, 9100 + seed, [r.batch for r in reg.rows], layout, n, set(reg.codes), [generic[(7 * k + 2) % len(generic)]] if plant else None)
        page, truth = bills.draw(b, 2200), b.truth()
        if recipe == "fold":
            page, recipe = fold(page, 4), "clean_scan"
            truth["lines"] = truth["lines"][:4] + truth["lines"][5:]                     # nobody can read what the fold hides
        d = damage.apply(page, recipe, seed)
        d.image.save(new / f"{name}.jpg", quality=88)
        docs.append(Doc(name, new / f"{name}.jpg", "sample", "bill", {**truth, "recipe": recipe, "boxes": {x: list(v) for x, v in d.boxes.items()}}))
        meta.append({"id": name, "title": title, "image": f"{name}.jpg", "sha256": hashlib.sha256((new / f"{name}.jpg").read_bytes()).hexdigest()})
    model = SimulatedReader(char_error=0.008) if a.backend == "simulated" else make(a.backend)       # few slips, so that every kind of answer can be seen
    backend = Replay(WithWitness(model), rec)
    reader = Reader(backend, Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))))
    got = reader.read(docs)
    if reader.failed or reader.refused:
        shutil.rmtree(new)
        sys.exit(f"NOT REPLACED: {len(reader.failed + reader.refused)} calls got no answer, first: {(reader.failed + reader.refused)[0]}")
    (new / "samples.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    (new / "recorded_with.json").write_text(json.dumps({"model": backend.identity, "simulated": "SIMULATED" in backend.identity}), encoding="utf-8")
    out.mkdir(parents=True, exist_ok=True)
    for f in new.iterdir():
        f.replace(out / f.name)
    new.rmdir()
    for d, b in zip(docs, got):
        print(f"{d.doc_id:8s} {check.check(b, Matcher(reg)).headline}   planted: {d.truth['planted']}")


if __name__ == "__main__":
    main()
