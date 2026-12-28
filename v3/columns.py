"""The batch column alone: a second look that is made for Patram's tiles. Plain image processing and the place of words that OCR found. No model.

A page of 1,450 pixels reaches Patram with capital letters of about 16 pixels, and most of what it is shown is not a batch number. Here the cell with the batch number and the cell with
the expiry are cut out of every row and stacked on a sheet that has exactly the size of a tiling (v3/crops.py), so the letters arrive at 30 pixels or more and keep their shape. The maker's
name in the next column is left behind. Something must tie each piece to its row:
  number    a row number that we draw in front of it
  name      the first letters of the medicine, cut from the same row

``places`` finds the columns and the rows, ``sheets`` draws. Positions come from the frozen OCR witness, rows that it missed from the ink between its rows.
"""
from __future__ import annotations

import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

_ROOT = Path(__file__).resolve().parents[1]
for _p in (_ROOT / "src", _ROOT / "v3"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import crops                                                                  # noqa: E402
from aushank import codes, page, prompts, witness                             # noqa: E402  frozen, read only
from aushank.synth.fonts import font                                          # noqa: E402

VERSION = "columns1"
WANT, LEAST = 32.0, 30.0             # wanted and least height of a capital letter on the sheet; less only where three times enlarged is not enough
DESIGNS = ("number", "name")
NAME_WIDTH = 9.0                     # letters of the medicine's name that are shown, in heights of a capital

_WHAT = ("This picture was put together from the table of medicines on a distributor's bill: the {tie}, the batch number and the expiry of every row, cut out and set one below the other. "
         "The first line is the headings. Read every line under it. Reply with JSON only: an object with the key lines, a list with one object per line, each with the keys {key}, "
         "batch (the batch number: copy every letter and digit exactly, one by one), expiry (the expiry month and year as printed). "
         "One object per line, in order from top to bottom. Never skip a line and never repeat one. Use null for anything that is not in the picture.")
PROMPTS = {"number": _WHAT.format(tie="row number", key="sno (the row number at the start of the line)"),
           "name": _WHAT.format(tie="beginning of the medicine's name", key="product (the beginning of the medicine name, as far as it can be seen)")}
assert "copy every letter and digit exactly, one by one" in prompts._COLS                      # the wording of V1


@dataclass
class Places:
    rows: list                       # bands of pixels, top to bottom
    seen: list                       # for each row what OCR read: {"batch", "expiry", "product"}, or None for a row that only the ink shows
    batch: list                      # for each row (x0, x1)
    expiry: tuple | None
    name: tuple | None
    letter: float


def _column(head, kind: str):
    return next((w for w in head if kind in witness._kinds(w.text)), None)


def _reach(line: np.ndarray, x: int, tall: float) -> int:
    """The right edge of a cell: from ``x`` on to the first real gap, at most seven letters further, so that a long number is not cut."""
    gap = max(4, round(0.35 * tall))
    for k in range(max(0, x - gap // 2), min(len(line) - gap, x + round(7 * tall))):
        if not line[k: k + gap].any():
            return max(x, k + gap // 2)
    return x


def _at(w, a: int, b: int) -> tuple[float, float]:
    """Where the letters a to b of a word stand. OCR gives one box for a word, and a word often holds two cells."""
    one = (w.x1 - w.x0) / max(1, len(w.text))
    return w.x0 + a * one, w.x0 + b * one


def _left(starts: list, tall: float, heading: float) -> float:
    """Where the values of a column begin. OCR often joins two headings to one word, so the values count, and the heading only where no value was read.
    A value that begins far left of the others has the column before it stuck to it."""
    if not starts:
        return heading
    mid = statistics.median(starts)
    return min(x for x in starts if mid - x < 2 * tall)


def _gutter(mask: np.ndarray, bands: list, x: float, tall: float) -> int:
    """The left edge of a column: the emptiest place close to ``x``, in the middle of the widest gap, so that no part of the column before it shows."""
    a, b = max(0, round(x - 0.4 * tall)), min(mask.shape[1] - 1, round(x + 0.5 * tall))
    some = sum(mask[y0:y1, a: b + 1].any(0).astype(int) for y0, y1 in bands)
    best, start = (0, 0), None
    for k, empty in enumerate([*(some == some.min()), False]):
        if empty and start is None:
            start = k
        elif not empty and start is not None:
            best, start = max(best, (k - start, start + (k - start) // 2)), None
    return a + best[1]


def places(img: Image.Image, ws: list | None = None) -> Places | None:
    """Rows and columns of the table on a straightened page, or None when OCR finds no batch column."""
    ws = witness.words(img) if ws is None else ws
    lines, head_at = witness.table(ws)
    lines = [x for x in lines if x.band and x.span]
    most = 1.7 * statistics.median([x.band[1] - x.band[0] for x in lines] or [0])
    lines = [x for x in lines if x.band[1] - x.band[0] <= most]               # a stamp can join rows to one. The ink gives them back
    if not lines or head_at is None:
        return None
    head = next((r for r in witness.rows(ws) if min(w.y0 for w in r) == head_at[0] and max(w.y1 for w in r) == head_at[1]), [])
    high = [x.band[1] - x.band[0] for x in lines]
    first, last = lines[0].band[0], lines[-1].band[1]
    ink = page.text_rows(img, max(0, int(head_at[1]) - 2), min(img.height, last + 4))
    tall = float(statistics.median(b - a for a, b in ink)) if ink else 0.55 * statistics.median(high)
    tall = min(max(tall, 0.4 * statistics.median(high)), 0.8 * statistics.median(high))
    rows = [(x.band, {"batch": x.get("batch"), "expiry": x.get("expiry"), "product": x.get("product")}) for x in lines]
    mids = [(a + b) / 2 for (a, b), _ in rows]
    for a, b in ink:                                                          # a row that OCR did not give
        m = (a + b) / 2
        if m < last and all(abs(m - y) > 0.6 * statistics.median(high) for y in mids) and 0.6 * tall < b - a < 1.8 * tall and m > head_at[1]:
            p = round(0.4 * (statistics.median(high) - (b - a)))
            rows.append(((max(0, a - max(0, p)), min(img.height, b + max(0, p))), None))
    rows.sort(key=lambda r: r[0][0])

    body = [w for w in ws if first - 2 <= w.cy <= last + 2]
    span = (lines[0].span[0], max(x.span[1] for x in lines))
    numbers = []                                                              # where the batch numbers stand, each looked up in the words of its own row
    for x in lines:
        if (c := x.get("batch")) and codes.batch(c):
            numbers += [_at(w, k, k + len(c)) for w in body if x.band[0] <= w.cy <= x.band[1] and w.x0 < span[1] and w.x1 > span[0] and (k := w.text.find(c)) >= 0][:1]
    x0 = _left([a for a, _ in numbers], tall, span[0])
    mask = page._no_rules(page.ink(img)).astype(bool)
    bands = [r[0] for r in rows]
    x0 = _gutter(mask, bands, x0, tall)
    right = [b for _, b in numbers]
    x1 = max(x for x in right if x - statistics.median(right) < 8 * tall) if right else span[1]          # OCR may have stuck the next column to one of the numbers
    x1 = min(img.width, int(x1 + 0.3 * tall))
    batch = [(x0, _reach(mask[a:b].any(0), x1, tall)) for (a, b), _ in rows]
    expiry = name = None
    if w := _column(head, "expiry"):
        v = [_at(q, m.start(), m.end()) for q in body if q.x0 < w.x1 and q.x1 > w.x0 for m in witness._EXP.finditer(q.text)]
        v = [q for q in v if w.x0 - 2 * tall < (q[0] + q[1]) / 2 < w.x1 + 2 * tall]
        a = _gutter(mask, bands, _left([q[0] for q in v], tall, w.x0), tall)
        b = statistics.median(q[1] for q in v) if v else w.x1
        expiry = (a, min(img.width, _gutter(mask, bands, b + 0.4 * tall, tall)))
    if w := _column(head, "product"):
        v = []                                                                # the heading may be stuck to the one before it, so the names themselves count
        for q in body:
            code = witness._HSN_IN_FRONT.match(q.text)                        # a tax code stuck to the name: the name starts behind it
            t = q.text[code.end():] if code else q.text
            if q.x0 < w.x1 + 4 * tall and q.x1 > w.x0 and len(t) > 5 and re.match(r"[A-Za-z]{4}", t):
                v.append(_at(q, code.end() if code else 0, 0)[0])
        n0 = _gutter(mask, bands, statistics.median(v) if v else w.x0, tall)
        name = (n0, min(img.width, int(n0 + NAME_WIDTH * tall)))
    return Places([r[0] for r in rows], [r[1] for r in rows], batch, expiry, name, tall)


@dataclass
class Sheet:
    image: Image.Image
    rows: list                       # which rows of the page stand on it
    boxes: list                      # for each of them where its batch number stands: x0, y0, x1, y1


def _plan(p: Places, height: int, some: range, design: str) -> tuple[list, dict, float, float]:
    """Cuts, columns (left edge and width) and size of a sheet in pixels of the page."""
    t = p.letter
    cuts = [crops.span(p.rows[i], height, p.rows[i - 1] if i else None, p.rows[i + 1] if i + 1 < len(p.rows) else None, 0.1) for i in some]
    wide = {"tie": 2.6 * t if design == "number" else p.name[1] - p.name[0], "batch": max(8 * t, max(b - a for a, b in p.batch)), "expiry": max(5 * t, p.expiry[1] - p.expiry[0]) if p.expiry else 5 * t}
    at, x = {}, 0.0
    for k, w in wide.items():
        at[k] = (x, w)
        x += w + 1.6 * t
    return cuts, at, x - 1.6 * t, 2.2 * t + sum(b - a + 0.5 * t for a, b in cuts)


def _one(img: Image.Image, p: Places, some: range, design: str, f: crops.Fit) -> Sheet:
    cuts, at, _, _ = _plan(p, img.height, some, design)
    t, z = p.letter, f.zoom
    out = Image.new("RGB", f.size, crops.paper(img.crop((0, p.rows[0][0], img.width, p.rows[-1][1]))))
    d, plain, bold = ImageDraw.Draw(out), font("sans", max(8, round(1.35 * t * z))), font("sans_bold", max(8, round(1.25 * t * z)))
    X = lambda v: f.left + round(v * z)                                       # noqa: E731
    y = f.top
    for k, word in (("tie", "Row" if design == "number" else "Medicine"), ("batch", "Batch No."), ("expiry", "Expiry")):
        d.text((X(at[k][0]), y), word, font=bold, fill=(20, 20, 24))
    y += round(2.0 * t * z)
    boxes = []
    for n, (i, (a, b)) in enumerate(zip(some, cuts)):
        high = round((b - a) * z)
        d.line([(f.left, y), (f.size[0] - f.left, y)], fill=(170, 170, 170), width=1)
        y += round(0.25 * t * z)

        def put(k: str, x0: int, x1: int) -> None:
            out.paste(img.crop((x0, a, x1, b)).convert("RGB").resize((max(1, round((x1 - x0) * z)), high), Image.LANCZOS), (X(at[k][0]), y))
        if design == "number":
            d.text((X(at["tie"][0]), y + high / 2), str(n + 1), font=plain, fill=(20, 20, 24), anchor="lm")
        else:
            put("tie", *p.name)
        put("batch", *p.batch[i])
        if p.expiry:
            put("expiry", *p.expiry)
        boxes.append((X(at["batch"][0]), y, X(at["batch"][0] + at["batch"][1]), y + high))
        y += high + round(0.25 * t * z)
    return Sheet(out, list(some), boxes)


def sheets(img: Image.Image, p: Places, design: str = "number") -> list[Sheet]:
    """The batch column of a page on as few sheets as keep the letters large. Row numbers begin with 1 on every sheet."""
    if design not in DESIGNS or design == "name" and p.name is None:
        return []
    n = len(p.rows)
    for k in range(1, n + 1):
        parts = [range(n * i // k, n * (i + 1) // k) for i in range(k)]
        fits = []
        for some in parts:
            _, _, w, h = _plan(p, img.height, some, design)
            fits.append(crops.fit(int(w) + 1, int(h) + 1, p.letter, WANT))
        if k == n or all(f.zoom * p.letter >= min(LEAST, 0.95 * crops.MAX_ZOOM * p.letter) for f in fits):
            return [_one(img, p, some, design, f) for some, f in zip(parts, fits)]
    return []


def attach(rows: list, sheet: Sheet, p: Places, design: str) -> dict[int, object]:
    """Row of the page -> the line of the reply that belongs to it. ``rows``: ReadLines of one reply."""
    out: dict[int, object] = {}
    if design == "number":
        for r in rows:
            k = str(r.get("sno") or "").strip(" .")
            if k.isdigit() and 1 <= int(k) <= len(sheet.rows):
                out.setdefault(sheet.rows[int(k) - 1], r)
        return out
    if len(rows) == len(sheet.rows):
        return dict(zip(sheet.rows, rows))
    from difflib import SequenceMatcher
    for r in rows:                                                            # a line is missing or one too many: by the letters of the name, where OCR has read them
        said = (r.get("product") or "").upper()
        best = max(((SequenceMatcher(None, said, ((p.seen[i] or {}).get("product") or "").upper()[: max(4, len(said))]).ratio(), -i) for i in sheet.rows if i not in out), default=(0, 0))
        if best[0] >= 0.6:
            out[-best[1]] = r
    return out
