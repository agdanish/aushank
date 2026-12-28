"""The account of a page for V4: the frozen ledger of V3, and then each open place is asked for a second witness.

V3 opens a place wherever the table has room for one more row. Its idea of a step comes from invented layouts; on real scans the space under the headings and between rows is less even,
and most of these places are empty paper. A second witness is one of
  print    letters in that stretch, however faint, measured against the rows of this page and the paper between them (the test that V3 uses below the last row)
  sums     the lines come to less than the bill, or only to the subtotal of some tax rates
  count    Patram and OCR do not give the same number of lines, or the bill prints more items than were read
Which of the switches below are on was chosen in scripts/v4/v4_dev.py. Pure code, no model call.
"""
from __future__ import annotations

import importlib.util
import statistics
import sys
from dataclasses import dataclass, field, replace

from aushank.parse import money
from aushank.schema import BillReading
from v3 import ledger as v3


def _own_copy():
    """The code of v3/ledger.py loaded a second time under another name, so that its limit on open places can be lifted without touching the frozen module that others use."""
    spec = importlib.util.spec_from_file_location("v4._ledger_of_v3", v3.__file__)
    m = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    m.MAX_PLACES = 10 ** 6
    return m


_each = _own_copy()


@dataclass(frozen=True)
class Rule:
    room: str = "always"            # when a place without a row of ink stays open. always: as V3 | witness: space needs one of the three witnesses, and the look below the last row, which V3
                                    # asks for when the sums fall short, needs another one than the sums | print: only with print in it
    own_step: bool = False          # space is measured against this page's own rows: more than OWN times its widest usual step, and nothing is concluded from the space under the headings
    settled: bool = False           # where the sum of the lines agrees with the bill, space without print opens no place
    row_like: bool = False          # a row of ink that nobody claims must look like the rows of the table, stand near them, and be no piece of a row that OCR read
    ocr_batch: bool = False         # a line that both readers have and only OCR gave a number for is weighed like any other, instead of always going to a person
    unplaced: str = "drop"          # a line of Patram's without a row of ink. drop: V3 leaves it out of its answer, on v3d-034 all four lines of the page, and says "accounted for".
                                    # shown: every line gets a verdict like any other | asked: it is CANNOT, unless the sum with it agrees or the bill prints this number of items


PRINT = v3.SHADOW                   # strength of print in a stretch, 0 paper, 1 a known row of this page
OWN = 1.8
LIKE = 0.5                          # share of the columns filled by the known rows that a row of ink must fill as well
FAR = 5.0                           # row heights to the nearest row that was read. Steps are 1.6 to 2.6 heights on invented pages, so two rows lost in a run still count as near


@dataclass
class Ink:
    """The rows of ink as V3 finds them, and what V4 measures on the same picture."""
    v3: v3.Ink
    space: list[tuple[v3.Band, float]] = field(default_factory=list)       # each stretch with room for a row, and the strength of the print in it
    like: dict[v3.Band, float] = field(default_factory=dict)               # each row of ink: share of the usual columns that it fills


def look(img, head, span=None) -> Ink:
    k = v3.look(img, head, span)
    out = Ink(k)
    if not k.rows:
        return out
    paper, h = v3._Paper(img, k.rows), int(statistics.median(b - a for a, b in k.rows))
    for a, z in v3._rooms(k, [v3.RowOfInk(r) for r in k.rows]):
        top = a == k.head[1]
        a1, z1 = a + (2 if top else 1), z - 1
        w = min(h, z1 - a1)
        best = max((float(statistics.median(paper.like(y, y + w, (a1, z1)))) for y in range(a1, max(a1 + 1, z1 - w + 1), max(1, h // 6))), default=0.0) if w >= 4 else 0.0
        out.space.append(((a, z), best))
    out.like = {r: float((paper.like(*r) >= 0.3).mean()) for r in k.rows}
    return out


def _count_against(b: BillReading, a: v3.PageLedger) -> bool:
    kept = sum(not s.set_aside for s in a.lines)
    return sum("f" in x.views for x in b.lines) != sum("o" in x.views for x in b.lines) or bool(b.printed_count) and kept < b.printed_count <= kept + 3


def _speaks_against(b: BillReading, a: v3.PageLedger) -> bool:
    """Does anything but the empty space say that a line is missing?"""
    from aushank.complete import Completeness
    kept = replace(b, lines=[ln for ln, s in zip(b.lines, a.lines) if not s.set_aside])
    c = Completeness(a.arithmetic["proven"], a.arithmetic["by"], a.arithmetic["problems"])
    return v3.short(kept, c) or _count_against(b, a)


def account(b: BillReading, ink: Ink, rule: Rule) -> v3.PageLedger:
    """The account of the page. Under every rule but V3's own, a page on which no line has a place is never accounted for, whatever the sums say: nothing on the paper was compared with them."""
    a = _account(b, ink, rule)
    if rule.unplaced != "drop" and a.state == v3.ACCOUNTED and all(s.anchored is None for s in a.lines):
        whole = v3.Place("page", v3._box(ink.v3, 0, ink.v3.size[1]), f"{len(a.lines)} lines were read, but no table was found in the picture. Compare them with the paper")
        return replace(a, state=v3.OPEN, proof=None, places=[whole])
    return a


def supported(b: BillReading, a: v3.PageLedger, i: int) -> bool:
    """Does the bill itself speak for line ``i``, which stands on no row of ink? The sum agrees with this line in it and the line has a price, or the bill prints as many items as were read."""
    c = a.arithmetic
    kept = sum(not s.set_aside for s in a.lines)
    return not a.lines[i].set_aside and (c["proven"] and "sum" in c["by"] and bool(money(b.lines[i].best("amount"))) or b.printed_count == kept)


def _account(b: BillReading, ink: Ink, rule: Rule) -> v3.PageLedger:
    a = _each.judge(b, ink.v3)                                 # the places one by one; too many of them become one page to count below, after the second witness
    if a.state != v3.OPEN:
        return a
    count = _count_against(b, a)
    against, sums = _speaks_against(b, a), a.arithmetic["proven"] and "sum" in a.arithmetic["by"]
    usual = [v3._mid(q) - v3._mid(p) for p, q in zip(ink.v3.rows, ink.v3.rows[1:])]
    wide = statistics.median(usual) if usual else 0.0

    def stands(p: v3.Place) -> bool:
        if p.kind == "room":
            here = next(((q, s) for q, s in ink.space if q[0] == p.box[1] and q[1] == p.box[3]), None)
            if here is None:                                   # below the last row. V3 looks there when it saw print, or when the lines come to less than the bill
                return rule.room == "always" or not p.ask.startswith("The lines add up to less") or rule.room == "witness" and count
            (top, end), strength = here
            if strength >= PRINT:
                return True
            if rule.own_step:
                up, down = (next((r for r in ink.v3.rows if r[i] == x), None) for i, x in ((1, top), (0, end)))
                if up is None or v3._mid(down) - v3._mid(up) <= OWN * wide:
                    return False
            if rule.settled and sums:
                return False
            return rule.room == "always" or rule.room == "witness" and against
        if p.kind == "row" and rule.row_like:
            band = (p.box[1], p.box[3])
            high = band[1] - band[0]
            read = [r.band for r in a.rows if r.line is not None]
            # (a line of OCR that is two rows high holds two rows, and then the free one is no piece)
            piece = any(v.band and v.band[1] - v.band[0] <= 2.4 * high and min(v.band[1], band[1]) - max(v.band[0], band[0]) >= 0.6 * high for ln in b.lines for q, v in ln.views.items() if q == "o")
            near = not read or min(max(band[0] - r[1], r[0] - band[1]) for r in read) <= FAR * high
            return count or near and not piece and ink.like.get(band, 1.0) >= LIKE
        return True
    left = [p for p in a.places if stands(p)]
    if len(left) > v3.MAX_PLACES:
        a = replace(a, notes=[*a.notes, f"{len(left)} places are open"])
        n = sum(not s.set_aside for s in a.lines)
        left = [v3.Place("page", v3._box(ink.v3, ink.v3.head[0] if ink.v3.head else 0, a.rows[-1].band[1] + ink.v3.step), f"{len(a.rows)} rows of print and {n} lines read. Compare them")]
    n = sum(not s.set_aside for s in a.lines)
    if a.places and not left and b.printed_count is not None and n < b.printed_count <= n + 3:          # V3 asks this only when no other place is open
        left = [v3.Place("page", v3._box(ink.v3, 0, ink.v3.size[1]), f"The bill says {b.printed_count} items and {n} lines were read. Count them")]
    if left:
        return replace(a, places=left)
    weak = any(s.anchored == "order" for s in a.lines if not s.set_aside)
    proof = "both" if a.arithmetic["proven"] and not weak else "arithmetic" if a.arithmetic["proven"] else "ledger"
    return replace(a, state=v3.ACCOUNTED, proof=proof, places=[], notes=[*a.notes, "there is space for a row, but no print in it and nothing else says that one is missing"])
