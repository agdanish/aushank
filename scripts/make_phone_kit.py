#!/usr/bin/env python3
"""Test bills to print and photograph, and the reader for the photos that come back.

  python scripts/make_phone_kit.py                 writes data/phone_kit/print-these.pdf (10 pages, A4)
  python scripts/make_phone_kit.py --photos        takes the photos in data/phone/incoming into the test set

Print the pages on any printer. Use a pen: tick lines, scribble a number, fold one page, make one carbon or photocopy.
Page 9 lists eight rows to copy by hand into the empty register on page 10: that gives real handwriting.
Photograph pages 1 to 8 and page 10 four times each: flat in good light, creased in lamp light, at an angle with a
shadow, and carelessly. Every page carries its number (TEST BILL P01),
which is how a photo finds its answers. The bills are invented, so nothing private is in the pictures.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image, ImageDraw                                                   # noqa: E402

from aushank import data, page, witness                                         # noqa: E402
from aushank.registry import Registry                                           # noqa: E402
from aushank.synth import bills                                                 # noqa: E402
from aushank.synth.fonts import font                                            # noqa: E402

KIT = data.DATA / "phone_kit"


def build(again: bool = False) -> None:
    if (KIT / "print-these.pdf").exists() and not again:
        sys.exit("data/phone_kit/print-these.pdf exists. Photos belong to the pages that were printed, so it is not made again. New pages and new answers: --again")
    reg = Registry.held(ROOT)
    rng, pages, truth = random.Random(20261224), [], {}
    generic = [r for r in reg.rows if r.list[-7:] in ("2026-10", "2026-11") and r.expiry and re.search(r"injection|tablets|syrup|capsules", r.product, re.I) and "brand" not in r.product.lower() and len(r.code) >= 6]
    for k, layout in enumerate(["ruled", "open", "dotmatrix", "dense", "boxed", "ruled", "reversed", "voucher"], 1):
        plant = rng.sample(generic, 1) if k in (1, 3, 6) else []
        b = bills.make(f"P{k:02d}", 5200 + k, [r.batch for r in reg.rows], layout, rng.randint(7, 16) if layout != "ruled" else rng.randint(4, 9), set(reg.codes), plant)
        d = bills.draw(b, 2200)
        sheet = Image.new("RGB", (2480, 3508), "white")
        sheet.paste(d.image, (140, 200))
        ImageDraw.Draw(sheet).text((140, 90), f"TEST BILL {b.doc_id}   invented, for software testing only", font=font("sans_bold", 44), fill=(70, 70, 70))
        pages.append(sheet)
        truth[b.doc_id] = b.truth()
    # Real handwriting: one page of rows to copy, one empty register to fill in by pen.
    h = bills.make("P09", 5299, [r.batch for r in reg.rows], "handwritten", 8, set(reg.codes))
    rows_page, form = Image.new("RGB", (2480, 3508), "white"), Image.new("RGB", (2480, 3508), "white")
    d, f, fb = ImageDraw.Draw(rows_page), font("mono", 46), font("sans_bold", 50)
    d.text((160, 160), "Copy these rows by hand into the empty register on the next page.", font=fb, fill=(20, 20, 20))
    d.text((160, 240), "Write as you normally would. Do not photograph this page.", font=font("sans", 44), fill=(20, 20, 20))
    for i, r in enumerate(h.lines):
        y_, m_ = r["expiry"].split("-")
        d.text((160, 420 + 110 * i), f"{r['sno']:>2}  {r['product']:<26.26}  {r['batch']:<14}  {m_}/{y_[2:]}  {r['qty']:>4}", font=f, fill=(20, 20, 20))
    d = ImageDraw.Draw(form)
    d.text((140, 90), "TEST BILL P09   invented, for software testing only", font=font("sans_bold", 44), fill=(70, 70, 70))
    d.text((140, 260), "STOCK ISSUE REGISTER", font=font("sans_bold", 64), fill=(20, 20, 20))
    xs = [140, 300, 1220, 1740, 2080, 2340]
    for i in range(10):
        d.line([(xs[0], 480 + 150 * i), (xs[-1], 480 + 150 * i)], fill=(20, 20, 20), width=4)
    for x in xs:
        d.line([(x, 480), (x, 480 + 150 * 9)], fill=(20, 20, 20), width=4)
    for x, t in zip(xs, ["S.No", "Medicine", "Batch No.", "Expiry", "Qty"]):
        d.text((x + 20, 520), t, font=font("sans_bold", 52), fill=(20, 20, 20))
    pages += [rows_page, form]
    truth["P09"] = h.truth()
    KIT.mkdir(parents=True, exist_ok=True)
    pages[0].save(KIT / "print-these.pdf", save_all=True, append_images=pages[1:], resolution=300)
    (KIT / "truth.json").write_text(json.dumps(truth, indent=1), encoding="utf-8")
    print(f"{len(pages)} pages -> {KIT / 'print-these.pdf'}")


def take() -> None:
    truth, out = json.loads((KIT / "truth.json").read_text(encoding="utf-8")), []
    base = data.DATA / "phone"
    (base / "images").mkdir(parents=True, exist_ok=True)
    for f in sorted((base / "incoming").glob("*")):
        if f.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
            continue
        img = page.load(f)
        text = " ".join(w.text for w in witness.words(img))
        m = re.search(r"BILL\s*P\s*0?(\d{1,2})", text, re.I)
        if not m:
            print(f"{f.name}: page number not found. Rename the file to P01-something.jpg")
            m = re.match(r"P0?(\d{1,2})", f.stem, re.I)
            if not m:
                continue
        key = f"P{int(m[1]):02d}"
        name = f"{key}-{len([o for o in out if o['group'] == key]) + 1}"
        img.save(base / "images" / f"{name}.jpg", quality=92)                      # saved again without the camera's location and time data
        out.append({"doc_id": name, "split": "test", "image": f"images/{name}.jpg", "group": key, "recipe": "phone photo", "truth": truth[key]})
    data.write("phone", out)
    print(f"{len(out)} photos of {len({o['group'] for o in out})} pages in the test set")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--photos", action="store_true")
    ap.add_argument("--again", action="store_true", help="make new pages; photos of the old ones are then worthless")
    a = ap.parse_args()
    take() if a.photos else build(a.again)
