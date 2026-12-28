#!/usr/bin/env python3
"""V3, the evidence ledger of one page: has every printed row been read, and does every line that was read stand on the paper?

Three witnesses that fail in different ways are set against each other, and the arithmetic of the bill is a fourth:
  ink      rows of print between the headings and the end of the table, from pixels alone. It cannot read, so it cannot invent a medicine
  OCR      lines with a place on the page
  Patram   lines without a place. A line gets its place when OCR shows the same words there

Claims. Every row of ink must be claimed by one line, and every line must stand on one row.
  text     Patram's words were found by OCR at that row
  ocr      only OCR has a line there. The line is shown, so nothing is hidden
  order    Patram has a line, OCR has none, and the number of free rows between its neighbours fits. That is counting, not seeing: Patram may have
           skipped this row and invented a line. It never proves a page by itself
Room. Rows of a table stand at even steps. Two neighbours with space for a third between them, or a first row too far below the headings, stay open even if nothing at all was seen
there: this witness needs no ink. Below the last row there is no such limit. There faint print is looked for, and the arithmetic decides whether a person looks as well.

States
  accounted_for   proof "ledger": every row claimed by text or ocr, every line on a row, no room for another. Proof "arithmetic": the sum or the item count of the
                  bill agrees (complete.assess, frozen), and no row of ink speaks against it. Proof "both"
  open            with places to look at: boxes of pixels, each with one question. Only when no table can be found in the picture, or when more than
                  MAX_PLACES are open, the question is "count this page"
  unreadable      nothing was read
A sum above the total is silence: a single misread amount does it. A sum below the total may be a lost last row, so the page asks for one look at the end of the table. These speak against each other
and stay open: arithmetic agrees but a row of ink is not claimed; the serial numbers jump and there is room; the bill prints one to three items more than were read.

Pure functions, no model, no network. Exploratory. Every constant rests on invented pages (the calibration pages of V1 and the development challenge pages); no real bill was used for a choice. scripts/v3/ledger_eval.py measures it.
"""
from __future__ import annotations

import statistics
import sys
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

import numpy as np

_ROOT = Path(__file__).resolve().parents[1]
for _p in (_ROOT / "src", _ROOT / "scripts/rigour"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import v2_complete as v2                                           # noqa: E402  read only
from aushank import complete, page                                 # noqa: E402  frozen, read only
from aushank.parse import money                                    # noqa: E402
from aushank.reader import _same_row                               # noqa: E402
from aushank.schema import BASELINE_VIEWS, BillReading             # noqa: E402

__all__ = ["account"]
ACCOUNTED, OPEN, UNREADABLE = "accounted_for", "open", "unreadable"
Band = tuple[int, int]
REACH = 0.55            # a line claims a row whose middle is at most this many steps away (as in the V2 prototype)
ROOM = 1.8              # two neighbours further apart than this many steps have room for a row between them. One lost row makes 1.9 at least; a long name on two rows 1.68 at most
STEP_MOST = 3.0         # a step is 1.6 to 2.6 row heights on invented pages; more than this is two steps
TALL = 1.6              # a band this many times as high as the others holds two rows that touch. Single rows: 1.13 at most
TOP = 1.2               # the first row is at most this many steps below the headings, else there is room for one above it. Invented calibration pages: 0.30 to 1.02; a lost first row adds 1
NEXT = 0.8              # and no two rows stand closer than this many steps. Invented calibration pages: 0.95 at least
SHADOW = 0.10           # print beside the table, as a part of the strength of a known row, from which a person looks. Below the table of clean invented calibration pages: 0.08 at most on 58 of 60
SAME = 3.0              # two lines are one line read twice from here on (the value that the frozen reader uses where strips overlap)
MAX_PLACES = 3          # more open places than this: counting the page is less work


def _mid(b) -> float:
    return (b[0] + b[1]) / 2


# ---- the ink --------------------------------------------------------------------------------------
@dataclass
class Ink:
    """What the picture itself shows, without any reading. ``head`` and ``span`` come from OCR, or the headings from Patram's box."""
    size: tuple[int, int]
    head: Band | None
    span: Band | None = None                               # columns of the batch number
    rows: list[Band] = field(default_factory=list)
    step: float = 0.0
    beside: list[Band] = field(default_factory=list)       # faint print in the step below the last row


def _step(rows: list[Band]) -> float:
    """The distance of neighbouring rows: the middle of the smaller half, because a lost row doubles a distance and nothing halves one. With two rows only there is
    no other distance to compare: more than STEP_MOST heights are taken for two steps."""
    h = statistics.median(b - a for a, b in rows)
    steps = sorted(_mid(b) - _mid(a) for a, b in zip(rows, rows[1:]))
    if not steps:
        return 2.0 * h
    s = statistics.median(steps[: (len(steps) + 1) // 2])
    return s / 2 if len(steps) == 1 and s > STEP_MOST * h else s


class _Paper:
    """How strongly the brightness changes from left to right in 24 columns of a stretch of the page. Letters change it, shadows and creases hardly do."""

    def __init__(self, img, rows: list[Band]):
        import cv2
        g = np.asarray(img.convert("L"))
        k = min(max(15, (min(g.shape) // 20) | 1), 255)                                 # the paper as aushank.page.ink finds it
        flat = cv2.divide(g, cv2.medianBlur(cv2.dilate(g, np.ones((7, 7), np.uint8)), k), scale=255).astype(np.float32)
        soft = cv2.GaussianBlur(flat, (3, 3), 0)
        self.change = np.abs(soft[:, 2:] - soft[:, :-2])
        self.known = np.median([self.cells(*r) for r in rows], 0)
        self.between = [(a[1] + 1, b[0] - 1) for a, b in zip(rows, rows[1:]) if b[0] - a[1] >= 4]

    def cells(self, a: int, b: int) -> np.ndarray:
        return np.array([c.mean() for c in np.array_split(self.change[a:b], 24, axis=1)])

    def like(self, a: int, b: int, area: Band | None = None) -> np.ndarray:
        """For each column that the known rows fill: 0 like the paper between them, 1 like a known row."""
        a0, b0 = area or (a, b)
        quiet = np.median([self.cells(*q) for q in self.between], 0) if self.between else np.median([self.cells(y, y + 3) for y in range(a0, max(a0 + 1, b0 - 3), 3)], 0)
        filled = self.known > 1.5 * quiet + 1
        return ((self.cells(a, b) - quiet) / np.maximum(self.known - quiet, 1e-6))[filled] if filled.any() else np.zeros(1)


def look(img, head, span=None) -> Ink:
    """Rows of ink of the medicine table on the straightened page (aushank.page.straighten)."""
    out = Ink(tuple(img.size), tuple(int(v) for v in head) if head else None, tuple(int(v) for v in span) if span else None)
    if head is None:
        return out
    rows = v2.ink_rows(img, out.head, out.span)
    if not rows:
        return out
    paper, step = _Paper(img, rows), _step(rows)
    # The prototype ends the table at the first row without a batch number that it can see. A stain does that too: go on when the next but one is a row of this table again.
    more = [r for r in page.text_rows(img, max(0, out.head[1] - 2), img.height) if _mid(r) > _mid(rows[-1]) + NEXT * step]
    while more:
        k = next((i for i, r in enumerate(more) if 1.6 * step <= _mid(r) - _mid(rows[-1]) <= 2.4 * step and float((paper.like(*r) >= 0.3).mean()) >= 0.6), None)
        if k is None:
            break
        rows += [(int(a), int(b)) for a, b in more[: k + 1]]
        more = more[k + 1:]
        while more and _mid(more[0]) - _mid(rows[-1]) <= 1.4 * step and float((paper.like(*more[0]) >= 0.3).mean()) >= 0.6:
            rows.append((int(more[0][0]), int(more[0][1])))
            more = more[1:]
    # Two rows that touch are one band of twice the height
    h = statistics.median(b - a for a, b in rows)
    rows = [q for a, b in rows for q in ([(a, (a + b) // 2), ((a + b) // 2, b)] if TALL * h <= b - a < 2.6 * h else [(a, b)])]
    out.rows, out.step = rows, _step(rows)
    a, b = int(_mid(rows[-1]) + NEXT * out.step - h / 2), min(img.height, int(rows[-1][1] + 1.4 * out.step))
    if b - a >= max(4, 0.8 * h):                           # one more row below, however faint? The middle of the columns counts, so a line of totals, which fills few of them, stays near 0
        w = min(int(h), b - a)
        best, y = max((float(np.median(paper.like(y, y + w, (a, b)))), y) for y in range(a, b - w + 1, max(1, int(h) // 6)))
        if best >= SHADOW:
            out.beside = [(int(y), int(y + w))]
    return out


# ---- the ledger -----------------------------------------------------------------------------------
@dataclass
class Place:
    """One thing for a person: look at this box and answer the question."""
    kind: str                                              # row | room | line | page
    box: tuple[int, int, int, int]                         # pixels of the straightened page: left, top, right, bottom
    ask: str
    line: int | None = None                                # the line in question, for kind "line"


@dataclass
class RowOfInk:
    band: Band
    line: int | None = None                                # the line that claims it
    how: str | None = None                                 # text | ocr | order
    ink: bool = True                                       # False: the detector of rows missed it, but OCR read a line there and the table has room for it


@dataclass
class LineShown:
    index: int
    readers: list[str]                                     # patram, ocr
    anchored: str | None                                   # text | ocr | order | None: no row of ink for it
    row: int | None = None
    set_aside: str | None = None                           # why it is not shown as a medicine of this bill


@dataclass
class PageLedger:
    state: str
    proof: str | None                                      # ledger | arithmetic | both
    rows: list[RowOfInk]
    lines: list[LineShown]
    places: list[Place]
    arithmetic: dict                                       # proven, by, problems: of the lines that are shown
    notes: list[str] = field(default_factory=list)

    @property
    def count_page(self) -> bool:
        return any(p.kind == "page" for p in self.places)

    def to_json(self) -> dict:
        return asdict(self)


def _readers(ln) -> list[str]:
    k = {v[0] for v in ln.views if v not in BASELINE_VIEWS}
    return (["patram"] if k & {"f", "s"} else []) + (["ocr"] if "o" in k else [])


def claims(ink: Ink, lines) -> tuple[list[RowOfInk], list[LineShown]]:
    """Who stands where. ``lines``: aushank.schema.Line, top to bottom."""
    rows = [RowOfInk(tuple(r)) for r in ink.rows]
    shown = [LineShown(i, _readers(ln), None) for i, ln in enumerate(lines)]
    if not rows:
        return rows, shown
    seen = {i: ln.views["o"].band for i, ln in enumerate(lines) if "o" in ln.views and ln.views["o"].band}
    offers = sorted((round(abs(_mid(r.band) - _mid(b)) / ink.step, 3), "patram" not in shown[i].readers, i, k)
                    for i, b in seen.items() for k, r in enumerate(rows) if abs(_mid(r.band) - _mid(b)) <= REACH * ink.step)
    for _, _, i, k in sorted(offers, key=lambda t: (t[1], t[0])):           # a line that both readers have goes first, then the nearest
        if rows[k].line is None and shown[i].row is None:
            rows[k].line, rows[k].how = i, "text" if "patram" in shown[i].readers else "ocr"
            shown[i].row, shown[i].anchored = k, rows[k].how
    # The detector of rows lost a stained or faint row that OCR read: a line of OCR that stands where the table has room for a row. Below the table, where totals stand, both readers must have it
    for i, b in sorted(seen.items(), key=lambda t: t[1]):
        if shown[i].row is None and (any(a <= _mid(b) <= z for a, z in _rooms(ink, rows))
                                     or "patram" in shown[i].readers and NEXT * ink.step <= _mid(b) - _mid(rows[-1].band) <= 1.5 * ink.step):
            rows = sorted([*rows, RowOfInk(tuple(b), i, "text" if "patram" in shown[i].readers else "ocr", False)], key=lambda r: _mid(r.band))
            shown[i].row, shown[i].anchored = 0, "text" if "patram" in shown[i].readers else "ocr"
    for k, r in enumerate(rows):
        if r.line is not None:
            shown[r.line].row = k
    # Patram's lines that OCR does not have: only counting can place them
    fixed = [(-1, -1)] + sorted((s.index, s.row) for s in shown if s.row is not None) + [(len(lines), len(rows))]
    for (i0, k0), (i1, k1) in zip(fixed, fixed[1:]):
        some = [s for s in shown[i0 + 1:i1] if s.row is None and "patram" in s.readers]
        free = [k for k in range(k0 + 1, k1) if rows[k].line is None]
        if some and len(some) == len(free):
            for s, k in zip(some, free):
                rows[k].line, rows[k].how, s.row, s.anchored = s.index, "order", k, "order"
    return rows, shown


def _box(ink: Ink, a: float, b: float) -> tuple[int, int, int, int]:
    return 0, max(0, int(a)), ink.size[0], min(ink.size[1], int(b))


def _rooms(ink: Ink, rows: list[RowOfInk]) -> list[Band]:
    """Stretches between two rows, or under the headings, that have space for another row. Geometry alone: it holds for a row that left no ink at all."""
    r = [x.band for x in rows]
    top = [(ink.head[1], r[0][0])] if ink.head and _mid(r[0]) - ink.head[1] > TOP * ink.step else []
    return top + [(a[1], b[0]) for a, b in zip(r, r[1:]) if _mid(b) - _mid(a) > ROOM * ink.step]


def _without(b: BillReading, gone: set[int]) -> BillReading:
    f = sum("f" in b.lines[i].views for i in gone)
    return replace(b, lines=[ln for i, ln in enumerate(b.lines) if i not in gone], rows_in_reply=b.rows_in_reply - f)


def short(b: BillReading, c) -> bool:
    """Does the arithmetic point at a missing row? Every line has an amount and they come to less than some total of the bill, or only to the subtotal of some tax rates.
    More than every total is a misread amount or a discount: no missing row explains it."""
    if c.proven:
        return False
    if any("some tax rates only" in p for p in c.problems):
        return True
    paid = [money(ln.best("amount")) for ln in b.lines]
    return bool(b.printed_amounts) and None not in paid and sum(paid) < max(b.printed_amounts) - 0.505


def judge(b: BillReading, ink: Ink) -> PageLedger:
    """The ledger of one page. ``b``: the reading on the route that was taken (BillReading.only)."""
    whole = _box(ink, 0, ink.size[1])
    if not b.lines:
        return PageLedger(UNREADABLE, None, [RowOfInk(r) for r in ink.rows], [], [Place("page", whole, "No line could be read. Count the rows and type them in, or take a new photo")],
                          asdict(complete.assess(b)))
    rows, shown = claims(ink, b.lines)
    c0, notes = complete.assess(b), []

    if not rows:                                           # no table in the picture: the ledger has nothing to say
        ok = c0.proven
        return PageLedger(ACCOUNTED if ok else OPEN, "arithmetic" if ok else None, rows, shown,
                          [] if ok else [Place("page", whole, f"{len(b.lines)} lines were read. Count the lines on the paper")], asdict(c0), ["no headings or no rows of print could be told apart in the picture"])

    # Lines without a row. The same line twice is shown once. Any other one is set aside when the bill adds up without it, and only without it
    free = [s for s in shown if s.row is None]
    words = [[v for k, v in ln.views.items() if k[0] in "fso" and k not in BASELINE_VIEWS] for ln in b.lines]
    for s in free:
        if any(_same_row(v, w) >= SAME for t in shown if t.row is not None for v in words[s.index] for w in words[t.index]):
            s.set_aside = "the same line was read twice"
    twice = {s.index for s in shown if s.set_aside}
    odd = {s.index for s in free} - twice
    c = complete.assess(_without(b, twice)) if twice else c0
    if c0.proven and not c.proven:                         # the bill adds up only with both: then it may be printed twice
        for i in twice:
            shown[i].set_aside = None
        twice, odd, c = set(), odd | twice, c0
    if odd and not c.proven:
        c1 = complete.assess(_without(b, twice | odd))
        if c1.proven and "sum" in c1.by and all(r.line is not None for r in rows):
            c = c1
            for i in odd:
                shown[i].set_aside = "no row of print, and the bill adds up without it"
            odd = set()
    kept = [s for s in shown if not s.set_aside]

    places: list[Place] = []
    for r in rows:
        if r.line is None:
            places.append(Place("row", _box(ink, *r.band), "A row of print that nobody read. Is it a medicine?"))
    rooms = _rooms(ink, rows) + [(a, z) for a, z in ink.beside if not any(min(z, r.band[1]) - max(a, r.band[0]) > 0 for r in rows)]
    for i in sorted(odd):                                  # one question for each line, and at the row that it is about where that is known
        before = max((s.row for s in kept if s.anchored == "text" and s.index < i), default=-1)
        after = min((s.row for s in kept if s.anchored == "text" and s.index > i), default=len(rows))
        up = rows[before].band if before >= 0 else (ink.head or (0, 0))
        down = rows[after].band if after < len(rows) else (rows[-1].band[1], int(rows[-1].band[1] + 1.5 * ink.step))
        inside = [q for q in rooms if up[0] <= _mid(q) <= down[1]]
        alone = [r for r in rows[before + 1:after] if r.how == "ocr"]
        if inside:
            rooms.remove(inside[0])
            places.append(Place("line", _box(ink, *inside[0]), "Only Patram has this line, and there is space for it here. Is it on the paper?", i))
        elif alone:
            lo, hi = rows[before].line if before >= 0 else -1, rows[after].line if after < len(rows) else len(b.lines)
            same = [j for j in sorted(odd) if lo < j < hi]
            near = alone[min(same.index(i), len(alone) - 1)]       # the first with the first, the second with the second
            places.append(Place("line", _box(ink, *near.band), "Patram and OCR read this row differently. Which line is on the paper?", i))
        else:
            places.append(Place("line", _box(ink, up[0], down[1]), "No row of print was found for this line. Is it on the paper?", i))
    places += [Place("room", _box(ink, a, z), "There is space or faint print here. Is it a medicine?") for a, z in rooms]
    weak = [s for s in kept if s.anchored == "order"]
    for s in weak:                                         # an item count that agrees is counting too, and a sum says nothing of a line at no price
        if not (c.proven and "sum" in c.by and money(b.lines[s.index].best("amount"))):
            places.append(Place("line", _box(ink, *rows[s.row].band), "Only Patram read this row. Is it the line shown?", s.index))

    # The bill's own numbers against the ledger. A gap in the serial numbers between two rows that stand side by side is no missing row: there is no room for it.
    n = len(kept)
    if b.printed_count is not None and n < b.printed_count <= n + 3:
        if not places:
            places.append(Place("page", whole, f"The bill says {b.printed_count} items and {n} lines were read. Count them"))
    elif any("serial numbers have a gap" in p or "costs nothing" in p for p in c.problems) and not places:
        notes.append("the first column does not run 1, 2, 3, and there is no room for another row")
    # The end of the table is the one side that geometry does not close. When the lines add up to less than the bill, a person looks there, and only there.
    if not places and short(b if not twice | {s.index for s in shown if s.set_aside} else _without(b, {s.index for s in shown if s.set_aside}), c):
        end = rows[-1].band[1]
        places.append(Place("room", _box(ink, end + 1, end + 1.5 * ink.step), "The lines add up to less than the bill. Is there a row below the last one?"))
    elif not c.proven and any("add up" in p for p in c.problems):
        notes.append("the line amounts do not agree with the bill, so one of them may be misread")

    ledger = not places and not weak
    if len(places) > MAX_PLACES:
        notes.append(f"{len(places)} places are open")
        places = [Place("page", _box(ink, ink.head[0] if ink.head else 0, rows[-1].band[1] + ink.step), f"{len(rows)} rows of print and {n} lines read. Compare them")]
    proof = None if places else "both" if ledger and c.proven else "ledger" if ledger else "arithmetic" if c.proven else None
    return PageLedger(ACCOUNTED if proof else OPEN, proof, rows, shown, places, asdict(c), notes)


def account(img, reading: BillReading, head, span=None) -> PageLedger:
    """The one function that the rest of V3 calls. ``img``: the straightened page (aushank.page.straighten). ``reading``: what was read on the route that was taken
    (BillReading.only). ``head``: top and bottom of the headings as OCR found them (the "head" of its reply), or None. ``span``: columns of the batch number, else those of OCR's lines."""
    span = span or next((v.span for ln in reading.lines for k, v in ln.views.items() if k == "o" and v.span), None)
    return judge(reading, look(img, head, span))
