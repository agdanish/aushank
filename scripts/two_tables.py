#!/usr/bin/env python3
"""How well does the app see that a picture holds two bills? The rule is product/guard.two_tables, on the words of plain OCR. Processor only, no model.

  python scripts/draw_development.py && python scripts/two_tables.py          writes product/two_tables.json. About 10 minutes on one processor

Pictures: the 60 development pages of V3, invented and seen before. Alone, the rule must stay silent. Then two of them in one picture: one above the other, side by side, and one above the other
with the headings of the second covered. The rule was written and mended while looking at the 15 first pairs, where it had missed 7 of 15 side by side. The 15 other pairs were put together
after that and the rule was not changed any more. They are made of the same 60 pages. None of this is a rate for photos that people take.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("AUSHANK_OCR_THREADS", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from PIL import Image, ImageDraw                                                  # noqa: E402

from aushank import page, witness                                                 # noqa: E402
from product import guard                                                         # noqa: E402

BASE = ROOT / "v3data/challenge-development"


def look(img: Image.Image) -> list:
    """What plain OCR sees. With TWO_TABLES_CACHE=<folder> it is kept there, so that the rule can be run again without the OCR."""
    keep = os.environ.get("TWO_TABLES_CACHE")
    f = Path(keep) / f"{hashlib.sha256(repr(img.size).encode() + img.tobytes()).hexdigest()[:24]}.json" if keep else None
    if f and f.exists():
        return [witness.Word(*x) for x in json.loads(f.read_text(encoding="utf-8"))]
    ws = witness.words(page.straighten(page.load(img))[0])
    if f:
        f.write_text(json.dumps([[w.text, w.x0, w.y0, w.x1, w.y1, w.score] for w in ws]), encoding="utf-8")
    return ws


def beside(a: Image.Image, b: Image.Image, down: bool) -> Image.Image:
    w, h = (max(a.width, b.width), a.height + b.height + 60) if down else (a.width + b.width + 60, max(a.height, b.height))
    out = Image.new("RGB", (w, h), "white")
    out.paste(a, (0, 0))
    out.paste(b, (0, a.height + 60) if down else (a.width + 60, 0))
    return out


def main() -> None:
    rows = [json.loads(x) for x in (BASE / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    pics = [page.load(str(BASE / r["image"])) for r in rows]
    alone, bare, covered = [], [], {}
    for r, im in zip(rows, pics):
        ws = look(im)
        alone.append(r["doc_id"]) if guard.two_tables(ws) else None
        bare.append(r["doc_id"]) if guard.no_batch_column(ws) else None
        img = page.straighten(im)[0]
        head = witness.table(ws)[1]
        if head:                                                                  # the same page with a white bar over its headings
            ImageDraw.Draw(img).rectangle([0, head[0] - 4, img.width, head[1] + 4], fill="white")
            covered[r["doc_id"]] = img
        print(".", end="", flush=True)
    out = {"what": __doc__.splitlines()[0], "guard": guard.VERSION, "definitions": __doc__, "one bill in the picture": {"pictures": len(rows), "asked": len(alone), "which": alone}}
    out["no heading for batch numbers (guard.no_batch_column)"] = {"bills that have one": len(rows), "asked": len(bare), "which": bare}
    gst = sorted((ROOT / "data/external/gst").glob("*"))                          # invoices of docs/EXTERNAL_PROTOCOL.md, which print no batch. The rule was made after they had been read: this shows only that it works as meant
    if gst:
        hit = [f.stem for f in gst if guard.no_batch_column(look(page.load(str(f))))]
        out["no heading for batch numbers (guard.no_batch_column)"] |= {"invoices without a batch column": len(gst), "asked there": len(hit), "not asked there": [f.stem for f in gst if f.stem not in hit]}
    first = [(i, (i + 7) % len(rows)) for i in range(0, len(rows), 4)]            # 15 pairs, fixed: every fourth page with the seventh after it
    other = [(i, (i + 13) % len(rows)) for i in range(2, len(rows), 4)]
    ways = ("one above the other", "side by side", "one above the other, second headings covered")
    for name, pairs in [(w, first) for w in ways] + [(f"{w}, other pairs", other) for w in ways]:
        n, hit, miss = 0, 0, []
        for i, j in pairs:
            second = covered.get(rows[j]["doc_id"]) if "covered" in name else pics[j]
            if second is None:
                continue
            n += 1
            got = guard.two_tables(look(beside(pics[i], second, "above" in name)))
            hit += got
            miss += [] if got else [f"{rows[i]['doc_id']} + {rows[j]['doc_id']}"]
            print(":", end="", flush=True)
        out[name] = {"pictures": n, "asked": hit, "missed": miss}
    (ROOT / "product/two_tables.json").write_text(json.dumps(out, indent=1) + "\n", encoding="utf-8")
    print("\n" + json.dumps({k: v for k, v in out.items() if k != "definitions"}, indent=1))


if __name__ == "__main__":
    main()
