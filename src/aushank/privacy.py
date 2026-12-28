"""Keep people's and firms' private numbers out of every model, recording and commit.

Real distributor bills print PAN, GSTIN (which contains the PAN), bank account, IFSC, phone and names.
The contest forbids real PAN and bank data. So before Patram, Claude or any person working on this
repository sees a real page:

  1. the new page starts white, and only the table is copied onto it. Nothing above the headings survives, read or unread;
  2. from below the table, words on a short allow list and plain amounts are copied too. Codes, stamps, signatures are not, and
     neither is a box much taller than a line of print: that is handwriting, a stamp or text printed sideways in the margin;
  3. the masked page is read again, and any private-looking string that is left is painted over;
  4. if one still remains, or the headings cannot be found, the bill is dropped and counted.

What it cannot do: a firm's stamp across the table stays, except for a phone or tax number that OCR recognises in it.

The page keeps its size and place, so masking does not make the page easier to read. Runs fully offline
on open-source OCR.
"""
from __future__ import annotations

import hashlib
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import page, witness



def version() -> str:
    """Names the masking rules. Somebody's look at ten masked pages is worth something only for pages that these same rules made."""
    here = Path(__file__).parent
    return hashlib.sha256(b"".join((here / f"{x}.py").read_bytes().replace(b"\r\n", b"\n") for x in ("privacy", "witness"))).hexdigest()[:12]


def looked_at(root: Path) -> str:
    """The note that ten masked pages were looked at, or "" when there is none or the rules have changed since."""
    f = root / "state/masks_ok.txt"
    text = f.read_text(encoding="utf-8").strip() if f.exists() else ""
    return text if f"[rules {version()}]" in text else ""


PATTERNS = {
    "PAN or GSTIN": r"(?<![A-Z0-9])(?:\d{2})?[A-Z]{3}[ABCFGHJLPT][A-Z](?!0000)\d{4}[A-Z](?:[1-9A-Z]Z[0-9A-Z])?(?![A-Z0-9])",
    "IFSC": r"\b(?!EXAM)[A-Z]{4}0[A-Z0-9]{6}\b",
    "bank account": r"(?i)(?:a/?c|acc(?:oun)?t)\s*(?:no\.?)?\s*[:.-]?\s*\d{9,18}",
    "Aadhaar-like": r"(?<!\d)[2-9]\d{3}[ -]\d{4}[ -]\d{4}(?!\d)",
    "mobile number": r"(?<![\dA-Z/-])(?:\+?91[ -]?)?[6-9]\d{4}[ ]?\d{5}(?![\dA-Z])",
    "email": r"[\w.+-]+@[\w-]+\.\w{2,}",
    "token": r"\bhf_[A-Za-z0-9]{20,}|JL_API_KEY\s*=\s*\S+|HF_TOKEN\s*=\s*hf",
}
# Words of the totals block. The words beside an amount decide what it stands for (parse.amount_kind), so they have to survive.
_KEEP = re.compile(r"^(?:total|gross|net|sub|grand|amount|amt|amnt|payable|payble|to pay|pay|gst|sgst|cgst|igst|utgst|disc|discount|special|spl|trade|less|add|adj|round|rounding|off|tax|taxable|item|items|qty|quantity|"
                   r"products?|goods|no\.?|nos\.?|of|free|sch|scheme|cd|dn|cn|cr|dr|note|credit|debit|tcs|oct|cess|page|value|val|bill|invoice|inv|roff|others?|charges?|freight|type|class|slab|rate|exempt|mrp|rs\.?|rupees|only|before|after|"
                   r"incl|excl|inclusive|exclusive|and|the|\W|%|\d{1,3})+$", re.I)
_AMOUNT = re.compile(r"^(?:rs\.?|₹|inr)?\s*[-+]?\d[\d,]*(?:\.\d{1,2})?\s*%?$", re.I)


def find(text: str) -> list[str]:
    """Names of the private patterns present in ``text``."""
    return [k for k, rx in PATTERNS.items() if re.search(rx, text)]


@dataclass
class Masked:
    image: Image.Image | None
    dropped: str | None = None                 # why the page was dropped
    painted: int = 0
    left: list[str] = field(default_factory=list)
    before: list[str] = field(default_factory=list)      # what OCR read on the page, top to bottom. For the caller's checks, in memory only
    after: str = ""                                      # and on the masked page


# With its name beside it a number is private anywhere on the page, the batch column included.
_LABELLED = {"labelled tax number": r"(?i)\b(?:pan|gstin?|gst)\s*(?:no\.?)?\s*[:.-]?\s*(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{10,15}\b",
             "labelled phone number": r"(?i)\b(?:ph|phone|mob|mobile|tel|cell|contact|whatsapp)\b\D{0,8}\d[\d -]{6,}|(?:ph|mob|tel)\W{0,3}(?:no\W{0,3})?[6-9]\d{4}"}
# Outside the table also: a number that OCR split with blanks or a stroke, and a landline. Too eager for free text and batch numbers.
_LOOSE = {"mobile number": r"(?<!\d)[6-9]\d{4}[ -]{1,12}\d{5}(?!\d)", "landline": r"(?<!\d)0\d{2,4}[ -]{1,6}\d{6,8}(?!\d)", "long number": r"(?<![\d.,])\d{4,}(?:[ -]{1,4}\d{4,}){1,4}(?![\d.,])"}


def _allowed(text: str) -> bool:
    """May this text from below the table stay? Words such as Total and GST, and amounts of money. No long bare number: it may be a phone or an account."""
    t = text.strip()
    bare = [x for x in re.findall(r"\d[\d,.]*", t) if not re.search(r"\.\d{1,2}$", x)]
    if any(len(re.sub(r"\D", "", x)) > 5 and "," not in x for x in bare) or sum(len(re.sub(r"\D", "", x)) >= 4 for x in bare) > 1:
        return False
    if _AMOUNT.match(t):
        return len(re.sub(r"\D", "", t)) <= 9 or "." in t
    words = re.findall(r"[A-Za-z]+\.?|\d[\d,.]*|\S", t)
    return bool(words) and all(_KEEP.match(w) or _AMOUNT.match(w) for w in words) and len(re.sub(r"\D", "", t)) <= 14


def _printed(w, h: float) -> bool:
    """One line of upright print? OCR often reads a digit or an amount into a signature or into a phone number that runs up the margin,
    and the box it gives then covers all of it. Seen on a real bill on 25 December. A grand total may be twice as high as the rest."""
    high, wide = w.y1 - w.y0, w.x1 - w.x0
    return high <= 2.6 * h and (high <= 1.3 * wide or len(w.text.strip()) < 2 and high <= 1.8 * h)


def _above(ws, head, h: float, x: np.ndarray) -> np.ndarray:
    """Where the headings begin, for every place across the page. Paper is bent, so one height for all would show the line above them:
    on real bills that was the seller's address, licence and phone number. Only words that name a column count, and one that stands
    much higher or lower than its neighbours does not."""
    row = sorted((w for w in ws if head[0] - 2.5 * h <= w.cy <= head[1] + 2.5 * h and _printed(w, h)
                  and sum(ch.isdigit() for ch in w.text) < 4), key=lambda w: w.cx)                      # "GSTIN 27AB..." is no heading, although it begins like one
    ns = [w for w in row if head[0] - 0.35 * h <= w.cy <= head[1] and witness._kinds(w.text)]
    good = [w for i, w in enumerate(ns) if abs(w.cy - statistics.median(v.cy for v in ns[max(0, i - 3): i + 4])) <= 0.6 * h]
    if not good:
        return np.full_like(x, head[0])
    # A heading that we cannot name ("Net Amout") still belongs to the row when it stands level with its neighbour. The line above is a whole line higher.
    left, right = [w for w in row if w.cx < good[0].cx][::-1], [w for w in row if w.cx > good[-1].cx]
    for w in left + right:
        end = good[0] if w.cx < good[0].cx else good[-1]
        if abs(w.cy - end.cy) <= min(0.5 * h, 0.12 * abs(w.cx - end.cx) + 0.15 * h):
            good = [w, *good] if end is good[0] and w.cx < end.cx else [*good, w]
    # 0.5: the very top of the print. Any slack here once showed the lower half of a phone number.
    return np.interp(x, [w.cx for w in good], [w.cy - 0.5 * min(w.y1 - w.y0, 1.3 * h) for w in good]).astype(np.float32)


def _back(m: np.ndarray, x0: float, y0: float, x1: float, y1: float) -> list[tuple[float, float]]:
    """Corners of a box on the straightened page, taken back to the page as it arrived."""
    inv = np.linalg.inv(m)
    return [page.move(inv, x, y) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]


def mask(img: Image.Image, known: tuple[str, ...] = ()) -> Masked:
    """Find the table on a straightened copy, then copy it from the original, so the page keeps its size, place and tilt.

    ``known``: products known to be on this bill. A row further down that names one of them still belongs to the table, so a
    table that OCR lost half-way is not cut off by the masking."""
    flat, m = page.straighten(img)
    ws = witness.words(flat)
    text = [" ".join(w.text for w in r) for r in witness.rows(ws)]
    lines, head = witness.table(ws)
    if head is None or not lines:
        return Masked(None, "the table headings could not be found", before=text)
    h = statistics.median(w.y1 - w.y0 for w in ws)
    real = [ln for ln in lines if sum(bool(ln.get(k)) for k in ("product", "amount", "expiry")) >= 2]      # a lone code may be a tax number, a lone date stands beside a signature
    if not real:
        return Masked(None, "no complete medicine line could be found", before=text)
    sums = [statistics.mean(w.cy for w in r) for r in witness.rows(ws) if re.search(r"(?i)\b(?:sub|grand)?\s?total\b", " ".join(w.text for w in r))]
    real = [ln for ln in real if not any(ln.band[0] <= c <= ln.band[1] for c in sums)] or real          # a row of totals is not a medicine: what is written above it by hand goes
    end = max(ln.band[1] for ln in real) + 0.5 * h
    for r in witness.rows(ws):
        if len(r) >= 4 and statistics.mean(w.cy for w in r) > end and any(names(" ".join(w.text for w in r), n) for n in known):
            end = max(w.y1 for w in r) + 0.5 * h
    spans = [ln.span for ln in real if ln.span]
    batch = (min(x[0] for x in spans) - 0.5 * h, max(x[1] for x in spans) + 0.5 * h) if spans else (0.0, 0.0)
    px = np.asarray(img.convert("RGB"))
    yy, xx = np.mgrid[0: px.shape[0], 0: px.shape[1]].astype(np.float32)          # where every pixel lies on the straight page, whatever the tilt
    y = (m[1, 0] * xx + m[1, 1] * yy + m[1, 2]) / (m[2, 0] * xx + m[2, 1] * yy + m[2, 2])
    keep = (y >= max(0, head[0] - 0.35 * h)) & (y <= end)
    inside = [w for w in ws if head[0] - 0.35 * h <= w.cy <= end and _printed(w, h)]
    x = (m[0, 0] * xx + m[0, 1] * yy + m[0, 2]) / (m[2, 0] * xx + m[2, 1] * yy + m[2, 2])
    keep &= y >= _above(ws, head, h, x)
    keep &= (x >= min(w.x0 for w in inside) - 2 * h) & (x <= max(w.x1 for w in inside) + 2 * h)      # the margin beside the table is not the table
    below, painted = Image.new("L", img.size, 0), 0
    d = ImageDraw.Draw(below)
    stay = [w for w in ws if w.cy > end and _allowed(w.text) and _printed(w, h)]
    gone = [w for w in ws if w.cy > end and not any(w is x for x in stay)]
    painted += len(gone)
    for w in stay:
        d.polygon(_back(m, w.x0 - 0.2 * h, w.y0 - 0.1 * h, w.x1 + 0.2 * h, w.y1 + 0.1 * h), fill=255)
    for w in gone:                                                     # lines stand so close that the box of a total holds the tops of the bank line below it
        if _printed(w, h):
            d.polygon(_back(m, w.x0, w.y0, w.x1, w.y1), fill=0)
    for w in stay:                                                     # but never into the letters that stay
        cut = 0.15 * (w.y1 - w.y0)
        d.polygon(_back(m, w.x0, w.y0 + cut, w.x1, w.y1 - cut), fill=255)
    keep |= np.asarray(below) > 0
    got = np.where(keep[..., None], px, 255).astype(np.uint8)
    for w in stay:
        _trim(got, _back(m, w.x0 - 0.2 * h, w.y0 - 0.1 * h, w.x1 + 0.2 * h, w.y1 + 0.1 * h))
    out = Image.fromarray(got)
    d = ImageDraw.Draw(out)
    seen = witness.words(out)
    inv = np.linalg.inv(m)
    if sides := _sideways(out, seen, [page.move(inv, w.cx, w.cy) for w in ws if _upright(w)]):
        for w in sides:
            d.rectangle(w, fill="white")
        painted, seen = painted + len(sides), None
    for _ in range(3):                                                 # read the result again: does anything private remain?
        seen = witness.words(out) if seen is None else seen
        bad = _private(seen, m, head, end, h, batch)
        if not bad:
            return Masked(out, None, painted, [], text, " ".join(w.text for w in seen))
        for w, _ in bad:
            d.rectangle((int(w.x0) - 4, int(w.y0) - 4, int(w.x1) + 4, int(w.y1) + 4), fill="white")
            painted += 1
        seen = None
    seen = witness.words(out)
    left = sorted({k for _, kinds in _private(seen, m, head, end, h, batch) for k in kinds})
    return Masked(None if left else out, "private data could not be removed" if left else None, painted, left, text, " ".join(w.text for w in seen))


# Not a serial number that OCR joined to the tax code beside it, 2 and 30049079. The headings of the tax tariff are those of medicines, cosmetics and dressings.
_LONG = r"(?<![\d.,])(?!\d{1,2}(?:300[2-6]|330[3-7]|340[1-2]|2106|2936|9018|9619)\d{4}(?!\d))\d{9,}(?![\d.,])"


def _trim(px: np.ndarray, corners) -> None:
    """Blank the slivers of another line at the upper and lower edge of a copied cell, whether OCR had read that line or not: ink that touches
    the edge and is parted from the cell's own print by an empty row of pixels."""
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    x0, x1, y0, y1 = max(0, int(min(xs))), min(px.shape[1], int(max(xs)) + 1), max(0, int(min(ys))), min(px.shape[0], int(max(ys)) + 1)
    if x1 - x0 < 4 or y1 - y0 < 8:
        return
    cell = px[y0:y1, x0:x1]
    grey = cell.astype(np.float32).min(axis=2)
    copied = grey < 250                                                # white is what was not copied
    if not copied.any():
        return
    ink = grey < np.median(grey[copied]) - 45 if np.median(grey[copied]) > 120 else grey < 120
    ink = ink[:, ink.mean(axis=0) < 0.8]                               # the rule of a box runs through all rows
    rows = ink.sum(axis=1) > 0
    n = len(rows)
    for step, first in ((1, 0), (-1, n - 1)):
        i = first
        while 0 <= i < n and not rows[i] and abs(i - first) < 0.12 * n:
            i += step
        k = i
        while 0 <= k < n and rows[k]:
            k += step
        if k != i and abs(k - first) <= 0.35 * n:
            cell[min(first, k): max(first, k) + 1] = 255


def _upright(w) -> bool:
    return sum(ch.isdigit() for ch in w.text) >= 2 and w.x1 - w.x0 > 0.8 * (w.y1 - w.y0)


def _sideways(img: Image.Image, seen=None, before=()) -> list[tuple[int, int, int, int]]:
    """Boxes of numbers that run up or down the page, beside the rows or across them. OCR does not see those on the upright page, so the page is read twice more, on either side."""
    now, out = [(u.cx, u.cy) for u in (witness.words(img) if seen is None else seen) if _upright(u)], []
    for turn, w in [(t, w) for t in (90, 270) for w in witness.words(img.rotate(t, expand=True))]:
        if w.x1 - w.x0 > 1.5 * (w.y1 - w.y0) and (find(w.text) or re.search(r"\d(?:[ -]?\d){7,}", w.text) or any(re.search(rx, w.text) for rx in _LABELLED.values())):
            x0, x1, y0, y1 = (img.width - w.y1, img.width - w.y0, w.x0, w.x1) if turn == 90 else (w.y0, w.y1, img.height - w.x1, img.height - w.x0)
            # Cells of one column below each other, 12 12 12 12, stand upright. OCR misses some of them on one page and finds them on the other, so both readings count.
            if any(sum(x0 < x < x1 and y0 < y < y1 for x, y in reading) >= 2 for reading in (now, before)):
                continue
            out.append((int(x0) - 4, int(y0) - 4, int(x1) + 4, int(y1) + 4))
    return out


def names(row: str, product: str) -> bool:
    a, b = (re.sub(r"[^a-z0-9]", "", x.lower()) for x in (row, product))
    return len(b) >= 4 and b[:12] in a


def _private(ws, m: np.ndarray, head, end: float, h: float, batch: tuple[float, float]) -> list[tuple[object, set[str]]]:
    """Words that look private, and why. Inside the batch column a batch number can look like a phone number or a PAN, so those two
    rules rest there and nowhere else."""
    out = []
    for w in ws:
        x, y = page.move(m, w.cx, w.cy)
        table, kinds = head[0] - h <= y <= end, set(find(w.text))
        if table and batch[0] <= x <= batch[1]:
            kinds -= {"mobile number", "PAN or GSTIN"}
        kinds |= {k for k, rx in _LABELLED.items() if re.search(rx, w.text)}
        if not table:
            kinds |= {k for k, rx in _LOOSE.items() if re.search(rx, w.text)}
        if not (table and batch[0] <= x <= batch[1]) and re.search(r"[A-Z]{5}\d{4}[A-Z]", w.text):       # also when the edge cut off a part of it
            kinds.add("PAN or GSTIN")
        if table and not batch[0] <= x <= batch[1]:                            # no column but the batch holds a bare number of nine digits, or two groups of five
            kinds |= {k for k, rx in (("long number", _LONG), ("mobile number", _LOOSE["mobile number"])) if re.search(rx, w.text)}
        if kinds:
            out.append((w, kinds))
    cells = [w for w in ws if head[0] - h <= page.move(m, w.cx, w.cy)[1] <= end and not batch[0] <= page.move(m, w.cx, w.cy)[0] <= batch[1]]
    for r in witness.rows(cells):                                      # a phone number in two words on a row of the table
        for a, b in zip(r, r[1:]):
            if b.x0 - a.x1 < 8 * h and re.search(r"(?<![\d.,])[6-9]\d{4}$", a.text.strip()) and re.match(r"\d{5}(?![\d.,])", b.text.strip()):
                out += [(a, {"mobile number"}), (b, {"mobile number"})]
    for r in witness.rows([w for w in ws if not head[0] - h <= page.move(m, w.cx, w.cy)[1] <= end]):      # a number that OCR cut into several words
        text, at = "", []
        for w in r:
            at.append((len(text), len(text) + len(w.text), w))
            text += w.text + " "
        for k, rx in {**PATTERNS, **_LOOSE, **_LABELLED}.items():
            for hit in re.finditer(rx, text):
                parts = [w for a, b, w in at if a < hit.end() and b > hit.start()]
                if len(parts) > 1:
                    out += [(w, {k}) for w in parts]
    return out
