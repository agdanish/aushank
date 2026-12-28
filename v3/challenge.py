"""V3 challenge pages: invented purchase bills with exact truth, each built around one way of failing that V1 never met.

The frozen generator (src/aushank/synth) draws the bill. It is used from outside: the text of single cells is replaced while it draws, and what happens to the
paper afterwards is done here. Nothing printed is real: fictional distributors, buyers and codes, generic medicine names.

  page(part, k)        one page: picture and truth. The same part and number give the same page
  FAMILIES             the twelve families and their variants
  remove, repeat, merge, invent      break a finished reading on purpose (see the end of this file)

What the truth says of every printed row, top to bottom:
  sno product batch expiry qty amount      as printed. expiry YYYY-MM, or None when the bill prints none
  free        True: goods without a price, amount 0.00
  legible     "yes" or "no": can a careful person read the batch number? By rule on the finished picture, see ``legible``
  visible     can anybody see that something is printed in this row?
  ink         measured values behind the two answers
  quad        four corners of the row in the finished picture; batch_quad the same for the batch number
  target      True on the rows that the family is about
and of the page: family, variant, params, layout, masked, amount_total, item_count, ink_rows (rows of ink in the table, the second row of a long name included).
"""
from __future__ import annotations

import contextlib
import copy
import gzip
import hashlib
import io
import json
import math
import random
import re
import subprocess
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [p for p in (str(ROOT / "src"),) if p not in sys.path]

from aushank import codes, parse                                                  # noqa: E402
from aushank.schema import BillReading, Cell, Line, ReadLine                      # noqa: E402
from aushank.synth import bills, damage                                           # noqa: E402
from aushank.synth.fonts import font                                              # noqa: E402

VERSION = 1
PARTS = {"development": (20270000, 60), "locked": (20271000, 120)}                # first seed, pages. STEP seeds belong to each page: number of the page x STEP + attempt
STEP = 8
WORD = "aushank-v3-challenge"
GREY = 16.0                                    # a stroke must be this much darker than the paper beside it (of 255), in every third and at every character of the number
TIMES_NOISE = 2.0                              # and this many times the unevenness that is left in the cell
HIGH = 7.0                                     # and the characters this many pixels high
SEEN = 7.0                                     # a row whose strokes are on average this much darker than the paper can be seen, though perhaps not read

FAMILIES = {                                   # family -> variants, taken in turn. Every family has the same number of pages
    "faint_priced": ["priced"],
    "faint_free": ["free"],
    "free_row": ["one", "two"],
    "row_damage": ["fold", "stain"],
    "thin": ["1", "2", "3"],
    "shared_band": ["wrapped", "touching"],
    "repeated": ["product", "batch_priced", "product_apart", "batch_free"],
    "maker_beside": ["letters", "digits"],
    "hard_codes": ["short", "lookalike"],
    "hidden_fields": ["no_expiry", "stamp", "two_expiries", "stamp"],
    "capture": ["skew", "blur", "turn", "small", "jpeg", "skew"],
    "clean": ["clean"],
}
LAYOUTS = ["ruled", "open", "dotmatrix", "boxed", "dense"]
LONG = ["AMOXYCILLIN AND|CLAVULANATE 625 TAB", "TELMISARTAN 40 AND|AMLODIPINE 5 TAB", "PARACETAMOL AND|TRAMADOL TAB", "CEFPODOXIME DRY|SYRUP 50MG 30ML", "CALCIUM CARBONATE|WITH VITAMIN D3",
        "GLIMEPIRIDE 2 AND|METFORMIN SR TAB"]
ALIKE = "0O1I5S8B2Z6G"
TWIN = {"0": "O", "O": "0", "1": "I", "I": "1", "5": "S", "S": "5", "8": "B", "B": "8", "2": "Z", "Z": "2", "6": "G", "G": "6"}


# ---- drawing from outside ---------------------------------------------------------------------
class _Told(str):
    """A name that remembers how much of it was printed: the generator cuts letters off a name until it fits its column."""
    row: dict

    def __getitem__(self, k):
        t = _Told(str.__getitem__(self, k))
        t.row = self.row
        t.row["product_printed"] = str(t)
        return t


@contextlib.contextmanager
def _own_cells():
    """While this is open the frozen generator prints ``row["_text"][column]`` where it is given, and nothing for a row with ``_hide``."""
    old = bills._fmt

    def fmt(key, row, style):
        if row.get("_hide"):
            return ""
        t = row.get("_text", {})
        x = t[key] if key in t else old(key, row, style)
        if key == "product":
            row["product_printed"] = x
            x = _Told(x)
            x.row = row
        return x
    bills._fmt = fmt
    try:
        yield
    finally:
        bills._fmt = old


@dataclass
class Sheet:
    """A drawn bill on its way to the finished picture."""
    img: np.ndarray                             # RGB
    boxes: dict
    ink: list[np.ndarray]                       # one for each row of ink: how much of a stroke covers the pixel, 0 to 1
    size: float                                 # height of the type in pixels


def _draw(b: bills.Bill, seed: int) -> Sheet:
    with _own_cells():
        full = bills.draw(b, 2200, seed)
        printed = [x.pop("product_printed") for x in b.lines]
        a, ink = np.asarray(full.image).astype(np.int16), []
        for i in range(len(b.lines)):
            c = copy.copy(b)
            c.lines = [{**x, "_hide": True} if j == i else x for j, x in enumerate(b.lines)]
            d = np.abs(np.asarray(bills.draw(c, 2200, seed).image).astype(np.int16) - a).max(2).astype(np.float32)
            ink.append(d / max(1.0, float(d.max())))
    for x, t in zip(b.lines, printed):
        x["printed"] = t
    x0, y0, x1, y1 = full.boxes["row:0"]
    return Sheet(a.astype(np.uint8).copy(), dict(full.boxes), ink, (y1 - y0) / 1.35)


def _rows_of(m: np.ndarray) -> tuple[int, int]:
    y = np.flatnonzero((m > 0.3).any(1))
    return int(y[0]), int(y[-1]) + 1


def _squeeze(s: Sheet, i: int, gap: int) -> None:
    """Move the row below row ``i`` up until only ``gap`` rows of pixels are free between their characters."""
    a, b = _rows_of(s.ink[i])[1], _rows_of(s.ink[i + 1])[0]
    n = b - a - gap
    if n <= 0:
        return
    cut = slice(a + gap // 2, a + gap // 2 + n)
    s.img = np.delete(s.img, cut, 0)
    s.ink = [np.delete(m, cut, 0) for m in s.ink]
    up = lambda y: y if y <= cut.start else max(cut.start, y - n)                                     # noqa: E731
    s.boxes = {k: (x0, up(y0), x1, up(y1)) for k, (x0, y0, x1, y1) in s.boxes.items()}


# ---- what happens to one row ------------------------------------------------------------------
def _patches(h: int, w: int, cell: int, lo: float, hi: float, r: np.random.Generator) -> np.ndarray:
    return cv2.resize(r.uniform(lo, hi, (max(2, h // cell), max(2, w // cell))).astype(np.float32), (w, h), interpolation=cv2.INTER_CUBIC)


def _fade(s: Sheet, i: int, left: float, r: np.random.Generator) -> None:
    """Row ``i`` keeps the share ``left`` of its ink, a little unevenly, as from a dry ribbon or a print head that hardly touched. The rules of the table stay."""
    h, w = s.ink[i].shape
    y0, y1 = _rows_of(s.ink[i])
    m = s.ink[i][y0:y1] > 0.02                                                   # soft edges keep their share too: a pale stroke, no dark outline
    k = left * _patches(y1 - y0, w, 45, 0.85, 1.15, r)
    a = s.img[y0:y1].astype(np.float32)
    s.img[y0:y1] = np.clip(a + (255 - a) * (m * (1 - np.clip(k, 0, 1)))[..., None], 0, 255).astype(np.uint8)


def _crease(s: Sheet, i: int, wide: float, r: np.random.Generator) -> None:
    """A fold along row ``i``: the print is worn off on a band of ``wide`` times the height of the characters, with a shadow on one side."""
    h, w = s.ink[i].shape
    y0, y1 = _rows_of(s.ink[i])
    high = y1 - y0
    half = max(1.0, wide * high / 2)
    mid = (y0 + y1) / 2 + r.uniform(-0.12, 0.12) * high + r.uniform(-0.10, 0.10) * high * np.linspace(-1, 1, w)
    mid = mid + cv2.GaussianBlur(np.cumsum(r.normal(0, 0.25, w)).astype(np.float32)[None], (0, 0), 25)[0] * 0.15
    yy = np.arange(h, dtype=np.float32)[:, None]
    d = (yy - mid[None]) / half
    worn = np.clip(1.6 - np.abs(d), 0, 1) * np.clip(_patches(h, w, 14, 0.55, 1.25, r), 0, 1)
    shade = np.where(d > 0, np.exp(-np.clip(d, 0, None) * half / (0.9 * high)), 0) * 0.16 + np.exp(-((d - 1.0) / 0.35) ** 2) * 0.10
    a = s.img.astype(np.float32)
    a = a + (246 - a) * (0.93 * worn)[..., None]
    s.img = np.clip(a * (1 - shade)[..., None], 0, 255).astype(np.uint8)


def _stain(s: Sheet, i: int, dark: float, r: np.random.Generator) -> None:
    """Tea or medicine spilt across row ``i``, over the batch number: the paper goes brown, the print is washed out by up to ``dark``."""
    h, w = s.ink[i].shape
    y0, y1 = _rows_of(s.ink[i])
    bx = s.boxes[f"batch:{i}"]
    cx, cy = (bx[0] + bx[2]) / 2 + r.uniform(-0.03, 0.03) * w, (y0 + y1) / 2 + r.uniform(-0.2, 0.2) * (y1 - y0)
    ax, ay = r.uniform(0.16, 0.26) * w, r.uniform(1.0, 1.5) * (y1 - y0)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = np.arctan2((yy - cy) / ay, (xx - cx) / ax)
    rad = np.hypot((xx - cx) / ax, (yy - cy) / ay) / (1 + 0.07 * np.sin(3 * t + r.uniform(0, 6)) + 0.05 * np.sin(5 * t + r.uniform(0, 6)))
    inside = 1 / (1 + np.exp(np.clip((rad - 1) * 22, -50, 50)))
    rim = np.exp(-((rad - 0.97) / 0.035) ** 2)
    a = s.img.astype(np.float32)
    soft = cv2.GaussianBlur(a, (0, 0), 1.0 + 2.2 * dark)
    wash = (inside * _patches(h, w, 60, 0.8, 1.1, r))[..., None]
    a = a + (soft - a) * wash
    a = a + (250 - a) * np.clip(dark * wash, 0, 1)
    tint = np.array([(196, 164, 118), (186, 158, 128), (176, 150, 170)][int(r.integers(3))], np.float32) / 255
    f = np.clip(0.75 * inside + 0.35 * rim, 0, 1)[..., None]
    s.img = np.clip(a * (1 - f * (1 - tint)), 0, 255).astype(np.uint8)


# ---- from paper to picture --------------------------------------------------------------------
def _warp(a: np.ndarray, m: np.ndarray, size: tuple[int, int], fill) -> np.ndarray:
    return cv2.warpPerspective(a, m, size, flags=cv2.INTER_AREA, borderValue=fill)                   # as synth/damage.py does it


def _smaller(a: np.ndarray, k: float) -> np.ndarray:
    return cv2.GaussianBlur(a, (0, 0), 0.42 / k) if k < 0.62 else a                                  # a camera mixes neighbouring points, it does not skip them


def _table_only(s: Sheet, totals: bool, taxes: bool = False) -> np.ndarray:
    """Where the masked copy of a real bill keeps its print: headings and lines, and below them only words of the totals and amounts."""
    h, w = s.ink[0].shape
    keep, z = np.zeros((h, w), np.uint8), s.size
    x0, y0, x1, _ = s.boxes["head"]
    end = max(s.boxes[f"row:{i}"][3] for i in range(len(s.ink)))
    keep[max(0, int(y0 - 0.25 * z)): int(end + 0.25 * z), max(0, int(x0 - 0.5 * z)): int(x1 + 0.5 * z)] = 1
    if totals:
        f = s.boxes["foot"][1]
        for a, b, l, r in ((0.3, 1.75, 0.0, 0.36), (0.3, 1.75, 0.80, 1.0), (2.0, 7.9, 0.70, 1.0), (2.0, 8.2, 0.39, 0.60))[:4 if taxes else 3]:      # count and quantity, sum, totals, tax classes
            keep[int(f + a * z): int(f + b * z), int(l * w): int(r * w)] = 1
    return keep


def _depth(g: np.ndarray, w: np.ndarray) -> tuple[float, float] | None:
    """How much darker than the paper beside it a full stroke is, and the unevenness that a stroke does not explain. Fitted over the pixels, so the soft edges of
    thin strokes do not count as pale print. None when there is too little ink to say."""
    bare = w < 0.04
    if float((w ** 2).sum()) < 6 or bare.sum() < 6:
        return None
    paper = float(np.median(g[bare]))
    d = float((w * (paper - g)).sum() / (w ** 2).sum())
    return d, float(np.std(g - (paper - d * w)))


def legible(grey: np.ndarray, w: np.ndarray, n: int) -> dict:
    """Can a careful person read a number of ``n`` characters? ``w``: its strokes as printed, moved to the finished picture and level (a page is judged before a quarter turn).

    The rule, fixed before the locked pages were made: at every character and in the upper, middle and lower third, a stroke is at least GREY grey levels darker than the paper
    beside it and TIMES_NOISE times the remaining unevenness, and the characters are at least HIGH pixels high. A blurred stroke is wide and pale, so blur lowers the same value."""
    ys, xs = np.flatnonzero((w > 0.3).any(1)), np.flatnonzero((w > 0.3).any(0))
    if not len(ys) or not len(xs):
        return {"least": 0.0, "mean": 0.0, "noise": 0.0, "high": 0.0, "legible": "no"}
    y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
    slope = 0 if len(xs) < 8 else np.polyfit(np.nonzero(w > 0.3)[1], np.nonzero(w > 0.3)[0], 1)[0]
    high = float(max(1.0, (y1 - y0) - abs(slope) * (x1 - x0)))
    pad = 3
    box = slice(max(0, y0 - pad), y1 + pad), slice(max(0, x0 - pad), x1 + pad)
    g, m = grey[box].astype(np.float32), w[box]
    whole = _depth(g, m)
    if whole is None:
        return {"least": 0.0, "mean": 0.0, "noise": 0.0, "high": round(high, 1), "legible": "no"}
    yy, xx = np.mgrid[0:g.shape[0], 0:g.shape[1]]
    level = yy - slope * (xx - g.shape[1] / 2) - (g.shape[0] - high) / 2
    parts = [whole] + [d for k in range(n) if (d := _depth(g[:, _cut(k, n, g.shape[1])], m[:, _cut(k, n, g.shape[1])]))]
    for k in range(3):
        at = np.where((level >= k * high / 3) & (level < (k + 1) * high / 3), m, 0)
        if (at ** 2).sum() >= 6:
            bare = float(np.median(g[m < 0.04]))
            parts.append((float((at * (bare - g)).sum() / (at ** 2).sum()), whole[1]))
    least = min(d for d, _ in parts)
    ok = least >= GREY and least >= TIMES_NOISE * whole[1] and high >= HIGH
    return {"least": round(least, 1), "mean": round(whole[0], 1), "noise": round(whole[1], 1), "high": round(high, 1), "legible": "yes" if ok else "no"}


def _cut(k: int, n: int, width: int) -> slice:
    return slice(k * width // n, max(k * width // n + 3, (k + 1) * width // n))


def _quad(box, m: np.ndarray) -> list[list[float]]:
    x0, y0, x1, y1 = box
    q = m @ np.array([[x0, x1, x1, x0], [y0, y0, y1, y1], [1, 1, 1, 1]], float)
    return [[round(float(x), 1), round(float(y), 1)] for x, y in (q[:2] / q[2]).T]


def _tight(m: np.ndarray, box) -> tuple[int, int, int, int]:
    y0, y1 = _rows_of(m)
    return box[0], y0, box[2], y1


# ---- the contents of a bill -------------------------------------------------------------------
_known: tuple[list[str], set[str]] | None = None


def _shapes() -> tuple[list[str], set[str]]:
    """Patterns of real batch numbers in one piece of 4 to 12 characters, and the codes that must not appear by accident: the kept copy that the invented pages of V1 were drawn from."""
    global _known
    if _known is None:
        x = json.loads(gzip.decompress((ROOT / "data/registry/shapes_of_invented_pages.json.gz").read_bytes()))
        _known = [t for t in x["first"]["batches"] if re.fullmatch(r"[A-Za-z0-9/-]{4,12}", t)], set(x["first"]["codes"]) | set(x["second"]["codes"])
    return _known


def _fresh(make, taken: set[str], own: set[str]) -> str:
    while (c := codes.batch(t := make())) in taken or c in own or c is None:
        pass
    own.add(c)
    return t


def _free(row: dict) -> None:
    row.update(rate=0.0, disc=0, taxable=0.0, gstamt=0.0, amount=0.0, free=0, is_free=True)


def _price(row: dict, qty: int) -> None:
    row["qty"] = qty
    row["taxable"] = round(qty * row["rate"] * (1 - row["disc"] / 100), 2)
    row["gstamt"] = round(row["taxable"] * row["gst"] / 100, 2)
    row["amount"] = round(row["taxable"] + row["gstamt"], 2)


def _level(j: int, n: int, lo: float, hi: float, rng: random.Random) -> float:
    """Page ``j`` of ``n``: its own step between ``lo`` and ``hi``, equal in ratio, so that few pages cover the range."""
    return round(lo * (hi / lo) ** ((j + rng.uniform(0.15, 0.85)) / n), 3)


def _content(family: str, variant: str, seed: int, j: int, n_pages: int, layout: str, rng: random.Random,
             palest: float = 0.03) -> tuple[bills.Bill, dict, list[int]]:
    """The bill, the parameters of its family and the rows that the family is about."""
    shapes, taken = _shapes()
    n = int(variant) if family == "thin" else rng.randint(15, 22) if family == "long" else rng.randint(4, 8)
    b = bills.make("page", seed, shapes, layout, n, taken, tax_table=rng.random() < 0.5)
    own = {codes.batch(x["batch"]) for x in b.lines}
    seen: set[str] = set()
    for x in b.lines:                                                          # no accidental repeats: a repeated line is a family of its own
        if (c := codes.batch(x["batch"])) in seen or c is None:
            x["batch"] = _fresh(lambda: bills.new_code(rng.choice(shapes), rng), taken, own)
        seen.add(c)
        if x["free"] and rng.random() < 0.5:
            x["free"] = 0
    names = rng.sample(bills.MED, n)
    for x, name in zip(b.lines, names):
        x["product"] = name
    i = rng.randrange(n)
    P: dict = {}
    target = [i]
    row = b.lines[i]
    if family == "faint_priced":
        P["ink_left"] = _level(j, n_pages, palest, 0.42, rng)
    elif family == "faint_free":
        _free(row)
        P["ink_left"] = _level(j, n_pages, palest, 0.42, rng)
    elif family == "free_row":
        target = sorted(rng.sample(range(n), 1 if variant == "one" else 2))
        for t in target:
            _free(b.lines[t])
    elif family == "row_damage":
        steps = [k for k in range(n_pages) if FAMILIES[family][k % 2] == variant]
        P.update(share_of_height_worn=_level(steps.index(j), len(steps), 0.18, 0.75, rng)) if variant == "fold" else P.update(washed_out=_level(steps.index(j), len(steps), 0.3, 0.9, rng))
    elif family == "thin":
        target = list(range(n))
    elif family == "shared_band" and variant == "wrapped":
        first, second = rng.choice(LONG).split("|")
        row.update(product=f"{first} {second}", _text={"product": first})
        b.lines.insert(i + 1, {**row, "of": i, "qty": 0, "taxable": 0.0, "gstamt": 0.0, "amount": 0.0, "_text": {**{k: "" for k in bills.COL}, "product": second}})
        P["gap_share"] = round(rng.uniform(0.12, 0.35), 2)
    elif family == "shared_band":
        i = min(i, n - 2)
        target = [i, i + 1]
        P["gap_pixels_before_scan"] = rng.choice([1, 2, 3])
    elif family == "repeated":
        k = i + 1 if variant != "product_apart" else i + rng.randint(2, 3)
        if k >= n:
            i, k = (n - 2, n - 1) if variant != "product_apart" else (0, 2)
        row, twin, target = b.lines[i], b.lines[k], [i, k]
        keep = ("product", "pack", "maker", "mrp", "rate", "disc", "gst", "hsn", "rack")
        twin.update({x: row[x] for x in keep})
        if variant.startswith("batch"):
            twin.update(batch=row["batch"], expiry=row["expiry"])
            _free(twin) if variant == "batch_free" else _price(twin, row["qty"] + rng.choice([5, 10]))
        else:
            _price(twin, twin["qty"])
    elif family == "maker_beside":
        target = list(range(n))
        start = "ABCDEFGHJKLMNPRSTVWXYZ" if variant == "letters" else "123456789"
        for x in b.lines:
            x["batch"] = _fresh(lambda: (c := bills.new_code(rng.choice(shapes), rng), rng.choice(start) + c[1:])[1], taken, own)
    elif family == "hard_codes" and variant == "short":
        target = list(range(n))
        for x in b.lines:
            x["batch"] = _fresh(lambda: bills.new_code(rng.choice(["A12", "000", "A123", "0000", "AB12", "A1234", "00000", "AB123", "00A1"]), rng), taken, own)
    elif family == "hard_codes":
        target = list(range(n))
        for x in b.lines:
            x["batch"] = _fresh(lambda: "".join(rng.choice(ALIKE if rng.random() < 0.8 else "347ACEHKT9") for _ in range(rng.randint(5, 9))), taken, own)
        t = min(i, n - 2)                                                      # two neighbours that differ in one look-alike character
        a = b.lines[t]["batch"]
        swap = lambda k: a[:k] + TWIN[a[k]] + a[k + 1:]                         # noqa: E731
        spots = [k for k, c in enumerate(a) if c in TWIN and codes.batch(swap(k)) and codes.batch(swap(k)) not in taken | own]
        if spots:
            k = rng.choice(spots)
            b.lines[t + 1]["batch"], P["differ_in_one_sign"] = swap(k), [t, t + 1]
    elif family == "hidden_fields" and variant == "no_expiry":
        target = sorted(rng.sample(range(n), rng.randint(1, 2)))
        for t in target:
            b.lines[t].update(_text={"expiry": ""}, no_expiry=True)
    elif family == "hidden_fields" and variant == "two_expiries":
        i = min(i, n - 2)
        a, z, target = b.lines[i], b.lines[i + 1], [i, i + 1]
        y, m = map(int, a["expiry"].split("-"))
        at = y * 12 + m - 1 + rng.choice([-6, -3, 1, 2, 12])
        z.update({x: a[x] for x in ("product", "pack", "maker", "mrp", "rate", "disc", "gst", "hsn", "rack", "batch")}, expiry=f"{at // 12}-{at % 12 + 1:02d}")
        _price(z, z["qty"])
    elif family in ("capture", "clean", "long"):
        target = [] if family == "clean" else list(range(n))
    k = 0
    for x in b.lines:
        if "of" not in x:
            x["sno"] = k = k + 1
    real = [x for x in b.lines if "of" not in x]
    b.amount_total = round(sum(x["amount"] for x in real), 2)
    b.item_count = len(real) if layout != "dotmatrix" and rng.random() < 0.5 else None
    if b.meta.get("tax_rows"):
        b.meta["tax_rows"] = [[g, round(sum(x["amount"] for x in real if x["gst"] == g), 2)] for g in sorted({x["gst"] for x in real})]
    return b, P, target


# ---- one page ---------------------------------------------------------------------------------
def plan(part: str) -> list[tuple[str, int]]:
    """Family and turn for every page number. In blocks of twelve, each family once in each block. Inside a block the smallest SHA-256 of a fixed word, the part, the block and
    the family comes first. So the order knows nothing of the pages, and a run that stops anywhere is a fair and balanced beginning."""
    out = []
    for j in range(PARTS[part][1] // len(FAMILIES)):
        out += [(f, j) for f in sorted(FAMILIES, key=lambda f: hashlib.sha256(f"{WORD}|{part}|{j}|{f}".encode()).hexdigest())]
    return out


LOCK = ROOT / "docs/v3/V3_LOCKS.json"
SEALS = {"locked": "v3data/challenge-locked/seals.json", "print": "v3data/print/seals.json"}


def not_frozen() -> list[str]:
    """Why the locked pages may not be read, scored or drawn again, or nothing when they may: V3 has to be frozen first, as V2 was.
    The lock file holds {"files": {path: SHA-256 with plain line ends}} like that of V2, is committed as it stands, fits every file, and names this file and the seals of the closed pages."""
    git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True).returncode                  # noqa: E731
    if not LOCK.exists():
        return ["docs/v3/V3_LOCKS.json does not exist: V3 is not frozen"]
    if git("ls-files", "--error-unmatch", str(LOCK)) or git("diff", "--quiet", "HEAD", "--", str(LOCK)):
        return ["docs/v3/V3_LOCKS.json is not committed: V3 is not frozen"]
    want = json.loads(LOCK.read_text(encoding="utf-8")).get("files", {})
    print_of = lambda f: hashlib.sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()                 # noqa: E731
    return [f"{f} is not in the freeze" for f in ("v3/challenge.py", *SEALS.values()) if f not in want] + [f"{f} differs from the freeze" for f, h in want.items() if not (ROOT / f).exists() or print_of(f) != h]


def must_be_frozen(part: str) -> None:
    if part != "development" and (bad := not_frozen()):
        raise SystemExit(f"REFUSED: the {part} pages stay closed.\n" + "\n".join(bad[:8]))


def page(part: str, k: int, sealing: bool = False) -> tuple[Image.Image, dict]:
    """Page number ``k`` (from 0) of a part: finished picture and truth. A locked page only after the freeze; ``sealing`` is for scripts/v3/make_challenge.py alone, which keeps
    the picture and the fingerprints and forgets the truth."""
    if not sealing:
        must_be_frozen(part)
    first, n_all = PARTS[part]
    family, j = plan(part)[k]
    for attempt in range(STEP):
        img, t = _page(f"{'v3d' if part == 'development' else 'v3l'}-{k + 1:03d}", family, j, n_all // len(FAMILIES), first + k * STEP + attempt)
        if family != "thin" or t["params"]["high_after_trimming"] < 112:
            return img, t
    raise RuntimeError(f"{part} {k}: no thin page in {STEP} attempts")


def _truth(b: bills.Bill, s: Sheet, grey: np.ndarray, moved, m: np.ndarray, target: list[int]) -> tuple[list[dict], list[dict]]:
    """The medicine lines, and the rows of ink that belong to the line above them. ``moved`` takes strokes from the drawn bill to the picture, ``m`` its points."""
    lines, extra = [], []
    for i, x in enumerate(b.lines):
        whole = moved(s.ink[i])
        ys = np.flatnonzero((whole > 0.1).any(1))
        seen = _depth(grey[ys[0]: ys[-1] + 1].astype(np.float32), whole[ys[0]: ys[-1] + 1]) if len(ys) else None
        quad = _quad(_tight(s.ink[i], s.boxes[f"row:{i}"]), m)
        if "of" in x:
            extra.append({"of": x["of"], "quad": quad})
            continue
        bx = s.boxes[f"batch:{i}"]
        cell = np.zeros_like(s.ink[i])
        cell[:, max(0, bx[0] - 2): bx[2] + 3] = s.ink[i][:, max(0, bx[0] - 2): bx[2] + 3]
        got = legible(grey, moved(cell), len(x["batch"]))
        name = " ".join([x["printed"], *(y["printed"] for y in b.lines if y.get("of") == i)])           # what stands on the paper: a long name is cut off, or goes on in the next row
        lines.append({"sno": x["sno"], "product": name, "batch": x["batch"], "expiry": None if x.get("no_expiry") else x["expiry"], "qty": x["qty"], "amount": x["amount"],
                      "free": bool(x.get("is_free")), "legible": got.pop("legible"), "visible": bool(seen and seen[0] >= SEEN), "ink": {**got, "row": round(seen[0], 1) if seen else 0.0},
                      "target": len(lines) in target, "maker": x["maker"], "quad": quad, "batch_quad": _quad(_tight(cell, bx), m)})
    return lines, extra


def _page(doc_id: str, family: str, j: int, n_pages: int, seed: int) -> tuple[Image.Image, dict]:
    rng, r = random.Random(seed * 7 + 3), np.random.default_rng(seed)
    variant = FAMILIES[family][j % len(FAMILIES[family])]
    at = list(FAMILIES).index(family)
    layout = LAYOUTS[(j * 2 + at) % 5]
    if family == "maker_beside":
        layout = "open"
    elif family == "shared_band":
        layout = ["ruled", "open", "dotmatrix", "dense"][(j + 1) % 4]           # a boxed table may have a rule between the two rows
    elif family == "thin":
        layout = "dense" if variant == "3" else ["open", "dense", "ruled"][(j + j // 3) % 3]
    masked = family == "thin" or ((j // len(FAMILIES[family]) if len(FAMILIES[family]) > 1 else 0) + j + at) % 2 == 0
    b, P, target = _content(family, variant, seed, j, n_pages, layout, rng)
    s = _draw(b, seed)
    row_at = [i for i, x in enumerate(b.lines) if "of" not in x]                 # medicine line -> row of ink
    first = row_at[target[0]] if target else 0
    if family == "shared_band":
        _squeeze(s, first, P["gap_pixels_before_scan"] if variant == "touching" else max(2, int(P["gap_share"] * s.size)))
    if family in ("faint_priced", "faint_free"):
        _fade(s, first, P["ink_left"], r)
    elif variant == "fold":
        _crease(s, first, P["share_of_height_worn"], r)
    elif variant == "stain":
        _stain(s, first, P["washed_out"], r)
    elif variant == "stamp":
        sev = 2 if j % 4 == 1 else 3
        P["severity"] = sev
        own = {"batch:0": s.boxes[f"batch:{first}"], "foot": s.boxes["foot"]}
        s.img = np.asarray(damage.stamp(bills.Drawn(Image.fromarray(s.img), own), sev, rng).image.convert("RGB")).copy()

    # the paper: off-white and uneven. The white around a masked table is pure white, as on the masked real bills
    h, w = s.ink[0].shape
    tone = np.array(rng.choice([(252, 251, 247), (248, 247, 245), (250, 246, 238), (244, 245, 247)]), np.float32) / 255
    a = s.img.astype(np.float32) * tone * _patches(h, w, 260, 0.965, 1.0, r)[..., None]

    # the capture
    width = rng.choice([1390, 1450, 1500, 1650])
    tilt = rng.uniform(-0.6, 0.6)
    sigma, soft, quality = rng.uniform(1.0, 2.5), 0.0, rng.choice([82, 88, 92])
    if family == "thin":                                                        # as the real ones: 1,357 to 1,402 pixels wide and a little tilted
        width, tilt = 1390, rng.choice([-1, 1]) * rng.uniform(0.3, 0.7)
    if variant == "skew":
        tilt = round(rng.choice([-1, 1]) * rng.uniform(2, 6), 1)
        P["degrees"] = tilt
    elif variant == "small":                                                    # a picture sent over a messaging app
        width = P["pixels_wide"] = rng.choice([820, 900, 980])
        quality = P["jpeg_quality"] = rng.choice([45, 60])
    elif variant == "blur":
        soft = P["blur_pixels"] = round(rng.uniform(1.1, 1.9), 2)
        quality = P["jpeg_quality"] = rng.choice([45, 60])
    elif variant == "jpeg":
        quality = P["jpeg_quality"] = rng.choice([14, 20, 26])
    z, c, q = width / w, math.cos(math.radians(tilt)), math.sin(math.radians(tilt))
    lin = np.array([[z * c, -z * q], [z * q, z * c]])
    corners = lin @ np.array([[0, w, w, 0], [0, 0, h, h]], float)
    pad = int(h * z * rng.uniform(0.01, 0.12))
    m = np.array([[*lin[0], -corners[0].min()], [*lin[1], pad - corners[1].min()], [0, 0, 1.0]])
    size = int(np.ptp(corners[0])) + 1, int(np.ptp(corners[1])) + 1 + 2 * pad
    a = _warp(_smaller(a, z), m, size, (254, 254, 254))
    if soft:
        a = cv2.GaussianBlur(a, (0, 0), soft)
    a = np.clip(a + r.normal(0, sigma, (*a.shape[:2], 1)), 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(a).save(buf, "JPEG", quality=quality)
    a = np.asarray(Image.open(io.BytesIO(buf.getvalue())).convert("RGB")).copy()

    # what can be read, judged on the finished picture
    lines, extra = _truth(b, s, cv2.cvtColor(a, cv2.COLOR_RGB2GRAY), lambda x: np.clip(_warp(_smaller(x, z), m, size, 0), 0, 1), m, target)
    if masked:
        keep = _warp(_table_only(s, family != "thin", bool(b.meta.get("tax_rows"))), m, size, 0)
        a[keep == 0] = 255
    if variant == "turn":
        P["quarter_turns"] = turns = rng.choice([1, 3])                         # counter-clockwise
        for _ in range(turns):
            hh, ww = a.shape[:2]
            a, m = np.rot90(a).copy(), np.array([[0, 1, 0], [-1, 0, ww - 1], [0, 0, 1.0]]) @ m
            for o in [*lines, *extra]:
                for key in ("quad", "batch_quad"):
                    if key in o:
                        o[key] = [[y, round(ww - 1 - x, 1)] for x, y in o[key]]
    img = Image.fromarray(a)
    if family == "thin":
        from aushank import page as frozen
        P["high_after_trimming"], P["wide_after_trimming"] = frozen.straighten(img)[0].size[::-1]
    head = _quad(s.boxes["head"], m)
    return img, {"doc_id": doc_id, "family": family, "variant": variant, "params": P, "seed": seed, "layout": layout, "masked": masked, "size": list(img.size),
                 "lines": lines, "more_ink": extra, "ink_rows": len(lines) + len(extra), "head_quad": head, "amount_total": None if family == "thin" else b.amount_total,
                 "item_count": None if family == "thin" else b.item_count, "tax_rows": [] if family == "thin" else b.meta.get("tax_rows", [])}


# ---- sheets to print and photograph -----------------------------------------------------------
PRINT_FIRST, SHEETS, PRINT_STEP = 20272000, 24, 4                              # seeds 20272000 to 20272095
PRINT = [("faint_free", ("free",)), ("free_row", ("one", "two")), ("thin", ("1", "2", "3")), ("maker_beside", ("letters", "digits")), ("hard_codes", ("short",)), ("hard_codes", ("lookalike",)),
         ("repeated", ("product", "batch_priced", "product_apart")), ("long", ("long",))]          # what survives a printer and a phone. The second faint sheet is a priced row
SHEET_SIZE, AT = (2480, 3508), (140, 420)                                      # A4 at 300 dots per inch; where the bill stands on it
MARK_SIDE, MARK_AT = 170, ((2130, 110), (180, 3210))                            # the same mark twice, 14 mm: upper right and lower left, so that a finger or the edge hides one of them at most
_DICT = cv2.aruco.DICT_4X4_50


def sheet(k: int, sealing: bool = False) -> tuple[Image.Image, dict]:
    """Sheet ``k`` (from 0) as it is printed, and its truth. ``legible`` is judged on the sheet; what a photo of it shows is another matter."""
    if not sealing:
        must_be_frozen("print")
    j, at = divmod(k, len(PRINT))
    family, variants = PRINT[sorted(range(len(PRINT)), key=lambda i: hashlib.sha256(f"{WORD}|print|{j}|{i}".encode()).hexdigest())[at]]
    variant = variants[j % len(variants)]
    if family == "faint_free" and j == 1:
        family, variant = "faint_priced", "priced"
    return _sheet(k, family, variant, j, "open" if family == "maker_beside" else "dense" if family in ("thin", "long") else LAYOUTS[(j * 2 + at) % 5], PRINT_FIRST + k * PRINT_STEP)


def _sheet(k: int, family: str, variant: str, j: int, layout: str, seed: int) -> tuple[Image.Image, dict]:
    rng, r = random.Random(seed * 7 + 3), np.random.default_rng(seed)
    b, P, target = _content(family, variant, seed, j, SHEETS // len(PRINT), layout, rng, palest=0.12)
    s = _draw(b, seed)
    if family.startswith("faint"):
        _fade(s, target[0], P["ink_left"], r)
    if family == "thin":
        s.img[_table_only(s, False) == 0] = 255
    out = Image.new("RGB", SHEET_SIZE, "white")
    out.paste(Image.fromarray(s.img), AT)
    if AT[1] + s.img.shape[0] > MARK_AT[1][1] - 60:
        raise RuntimeError(f"sheet {k + 1}: the bill is too long for the paper")
    sign, d = Image.fromarray(cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(_DICT), k, MARK_SIDE)), ImageDraw.Draw(out)
    for x, y in MARK_AT:
        out.paste(sign.convert("RGB"), (x, y))
    d.text((AT[0], 130), f"SHEET {k + 1:02d}", font=font("sans_bold", 60), fill=(60, 60, 60))
    d.text((AT[0], 215), "invented, for software testing only", font=font("sans", 38), fill=(90, 90, 90))
    m = np.array([[1, 0, AT[0]], [0, 1, AT[1]], [0, 0, 1.0]])
    lines, extra = _truth(b, s, cv2.cvtColor(s.img, cv2.COLOR_RGB2GRAY), lambda x: x, m, target)
    thin = family == "thin"
    return out, {"doc_id": f"v3p-{k + 1:02d}", "family": family, "variant": variant, "params": P, "seed": seed, "layout": layout, "masked": thin, "size": list(SHEET_SIZE), "lines": lines, "more_ink": extra,
                 "ink_rows": len(lines) + len(extra), "head_quad": _quad(s.boxes["head"], m), "amount_total": None if thin else b.amount_total, "item_count": None if thin else b.item_count,
                 "tax_rows": [] if thin else b.meta.get("tax_rows", [])}


def sheet_number(img: Image.Image) -> int | None:
    """The number of the sheet on a photo, 1 to 24, from its printed mark, whichever way the photo is turned. None when no mark can be read, or when two marks disagree."""
    grey = np.asarray(img.convert("L"))
    find = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(_DICT), cv2.aruco.DetectorParameters())
    for side in (1600, 3000, 4500):
        k = min(1.0, side / max(grey.shape))
        small = cv2.resize(grey, None, fx=k, fy=k, interpolation=cv2.INTER_AREA) if k < 1 else grey
        for g in (small, cv2.createCLAHE(3.0, (8, 8)).apply(small)):
            _, ids, _ = find.detectMarkers(g)
            got = {int(i) for i in np.ravel(ids)} if ids is not None else set()
            if got:
                return max(got) + 1 if len(got) == 1 and max(got) < SHEETS else None
    return None


def for_scoring(truth: dict) -> dict:
    """The truth as aushank.mock and aushank.evaluation expect it: a batch number that nobody can read is None, as in the checked labels of the real bills."""
    return {**truth, "lines": [{**x, "batch": x["batch"] if x["legible"] == "yes" else None} for x in truth["lines"]]}


def mark(x) -> str:
    """SHA-256 of a picture (its pixels, not its file) or of a truth."""
    if isinstance(x, Image.Image):
        return hashlib.sha256(repr(x.size).encode() + x.convert("RGB").tobytes()).hexdigest()
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


# ---- failure injection on readings ------------------------------------------------------------
# Each function takes a BillReading and gives a new one; the old one is not touched. ``looks``: the letters of the looks that fail (f page, s strips, p spelled, o plain OCR;
# baselines raw and fd go with "f"). counted_rows, the printed count and the amounts below the table stay as they are: the paper does not change when a reader fails.

PATRAM, OCR, ALL = "fsp", "o", "fspo"


def _hit(view: str, looks: str) -> bool:
    return ("f" if view in ("raw", "fd") else view[0]) in looks


def _done(b: BillReading, lines: list[Line], page_rows: int = 0) -> BillReading:
    return replace(b, lines=[replace(x, index=k) for k, x in enumerate(lines)], rows_in_reply=max(0, b.rows_in_reply + page_rows), warnings=list(b.warnings))


def remove(b: BillReading, i: int, looks: str = ALL) -> BillReading:
    """Line ``i`` was skipped by these looks. When no look is left the line is gone; else the others still show it."""
    lines = copy.deepcopy(b.lines)
    gone = any(_hit(v, looks) and v == "f" for v in lines[i].views)
    lines[i].views = {k: v for k, v in lines[i].views.items() if not _hit(k, looks)}
    return _done(b, [x for x in lines if x.views], -int(gone))


def repeat(b: BillReading, i: int, looks: str = PATRAM, at: int | None = None, same_place: bool = False) -> BillReading:
    """These looks gave line ``i`` twice. The copy stands behind it, or before line ``at``. It has no place on the paper, or with ``same_place`` that of the original."""
    lines = copy.deepcopy(b.lines)
    views = {k: v for k, v in copy.deepcopy(lines[i].views).items() if _hit(k, looks)}
    if not views:
        raise ValueError(f"line {i} was not read by any of these looks: {looks}")
    twin = Line(0, views, lines[i].band if same_place else None, lines[i].strip)
    if not same_place:
        for v in views.values():
            v.band = v.span = None
    lines.insert(i + 1 if at is None else at, twin)
    return _done(b, lines, int("f" in views))


def merge(b: BillReading, i: int, looks: str = PATRAM, how: str = "first") -> BillReading:
    """These looks made one line of lines ``i`` and ``i + 1``. ``how``: "first" keeps the upper line and loses the lower one; "mixed" takes the name of the upper and number, expiry and amount
    of the lower one; "joined" writes both texts into every cell."""
    if how not in ("first", "mixed", "joined"):
        raise ValueError(how)
    lines = copy.deepcopy(b.lines)
    a, z = lines[i], lines[i + 1]
    lost = "f" in z.views and _hit("f", looks)
    for k in [k for k in z.views if _hit(k, looks)]:
        low = z.views.pop(k)
        top = a.views.get(k)
        if top is None:
            a.views[k] = low
            lost = lost and k != "f"
            continue
        if how == "mixed":
            top.cells.update({n: low.cells[n] for n in ("batch", "expiry", "qty", "amount") if n in low.cells})
        elif how == "joined":
            for n in {*top.cells, *low.cells}:
                x = " ".join(v for v in (top.get(n), low.get(n)) if v)
                top.cells[n] = Cell(x or None)
        if top.band and low.band:
            top.band = min(top.band[0], low.band[0]), max(top.band[1], low.band[1])
    if not z.views:
        a.band = (min(a.band[0], z.band[0]), max(a.band[1], z.band[1])) if a.band and z.band else a.band or z.band
        lines.remove(z)
    return _done(b, lines, -int(lost))


def invent(b: BillReading, at: int, rng: random.Random, looks: str = "f", free: bool = False, band: tuple[int, int] | None = None) -> BillReading:
    """These looks gave a line before line ``at`` that is not on the paper: another medicine with a number in the pattern of its neighbours. ``looks`` of one letter each; "s" becomes strip 0."""
    lines = copy.deepcopy(b.lines)
    known = [x for ln in lines for v in ln.views.values() if (x := codes.batch(v.get("batch")))]
    number = bills.new_code(rng.choice(known) if known else "AB1234", rng)
    while codes.batch(number) in known:
        number = bills.new_code("AB1234", rng)
    paid = [v for ln in lines for x in ln.views.values() if (v := parse.money(x.get("amount")))]
    amount = 0.0 if free else round(rng.uniform(0.3, 1.5) * (rng.choice(paid) if paid else 200.0), 2)
    cells = {"sno": str(at + 1), "product": rng.choice(bills.MED), "batch": number, "expiry": f"{rng.randint(1, 12):02d}/{rng.randint(27, 29)}", "qty": str(rng.choice([1, 2, 5, 10, 20])), "amount": f"{amount:.2f}"}
    name = {"s": "s0"}
    views = {name.get(c, c): ReadLine({n: Cell(v) for n, v in cells.items()}, name.get(c, c), at, band) for c in looks}
    lines.insert(at, Line(0, views, band))
    return _done(b, lines, int("f" in views))


INJECT = {"remove": remove, "repeat": repeat, "merge": merge, "invent": invent}
