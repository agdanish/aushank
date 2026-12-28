"""V3 from a picture to an answer: two questions to Patram, one plain OCR, an account of the page, a verdict for each line.

    read      the frozen V1 reader with its first looks only (page table, totals, OCR), and two protections around it:
              a page that is under 112 pixels on one side after straightening goes to Patram on a white sheet (v3/crops.py: sent as it is, Patram 1.5 squeezes it into one tile and
              invents rows), and a page on which nobody can read a line is turned upside down once
    account   v3/ledger.py: every row of ink needs a line, every line needs a row of ink, and the bill's own sums
    decide    v3/decide.py: STOP, LOOK, CLEAR or CANNOT for every line, against the lists held. A line that it would clear goes to a person all the same when the best simple rule asks for
              one (one edit and the expiry, a part of the number counts). Reason, found on development pages: when both readers lose the same character of a short number, decide clears
              130 of 1,151 simulated cases and the simple rule none (results/v3/decide_short.json); together they cost one more look on the 60 calibration pages (results/v3/either.json)

The work left for a person is a list of places on the page and of lines, never "check everything". Nothing here says that a medicine is safe.
Not one frozen file of V1 is changed; they are imported.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field, replace
from pathlib import Path

from aushank import page
from aushank.methods import ALWAYS, LISTED, NEVER, PART, _edits
from aushank.reader import Config, Doc, Reader
from aushank.schema import BillReading

from . import crops, decide, ledger

ROOT = Path(__file__).resolve().parents[1]
THIN = 112                                       # pixels. From the image processor of Patram 1.5 (results/v3/crop_geometry.json)


PART_RULE, PART_THRESHOLD = _edits("fo", True, PART), -0.2449      # the simple rule and its threshold from the 60 calibration pages (results/v3/decide_test.json, fo_part)


def _plain(m):
    """decide was tuned with the matcher's own threshold at 0 (see decide.decide)."""
    if m.policy.threshold == 0:
        return m
    m = copy.copy(m)
    m.policy = replace(m.policy, threshold=0.0)
    return m


def verdict(ln, matcher, bill=None) -> decide.Verdict:
    """decide, and the simple rule as a second opinion on what decide would clear."""
    v = decide.decide_line(decide.evidence(ln), _plain(matcher), decide.THRESHOLD, decide.V3)
    if v.state != decide.CLEAR:
        return v
    stop, need = PART_RULE(ln, matcher, bill)
    if stop or need in (ALWAYS, LISTED) or need != NEVER and need >= PART_THRESHOLD:
        return replace(v, state=decide.LOOK, reasons=[*v.reasons, "a listed number is one step away from what was read"])
    return v


class Careful(Reader):
    """The V1 reader without second looks. Only the picture of the page looks may differ from V1: a thin page lies on a white sheet. OCR sees the page as in V1."""

    def _req(self, pg, view, prompt, draw, params=None):
        if view in ("f", "totals", "where"):
            draw = lambda: on_sheet(pg.whole)                                       # noqa: E731
        return super()._req(pg, view, prompt, draw, params)


def on_sheet(img):
    return crops.sheet(img) if min(img.size) < THIN else img


def config() -> Config:
    base = json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))
    return replace(Config(**base), use_strips=False, use_spell=False, use_witness=True)


@dataclass
class Read:
    reading: BillReading
    page: object                                 # the page of the frozen reader, with .img, the straightened picture
    replies: dict
    turned: bool = False
    failed: list = field(default_factory=list)

    @property
    def thin(self) -> bool:
        return min(self.page.img.size) < THIN


def _whole(b: BillReading) -> int:
    return sum(sum(bool(ln.best(k)) for k in ("product", "batch", "expiry", "amount")) >= 2 for ln in b.lines)


def read(backend, doc: Doc) -> Read:
    """``backend``: a recording or a server, as for the V1 reader. Two questions to Patram; four on a page that nobody could read the first time."""
    r = Careful(backend, config())
    b = r.read([doc])[0]
    got = Read(b, r.last_pages[0], r.last_replies[0], False, r.failed)
    if got.failed or _whole(b):
        return got
    r2 = Careful(backend, config())
    turned = replace(doc, doc_id=f"{doc.doc_id}-turned180", source=page.load(doc.source).rotate(180, expand=True))
    b2 = r2.read([turned])[0]
    if r2.failed:
        return replace(got, failed=r2.failed)
    return Read(b2, r2.last_pages[0], r2.last_replies[0], True) if _whole(b2) > _whole(b) else got


@dataclass
class Answer:
    account: ledger.PageLedger
    lines: list                                  # (line, Verdict) for every line that stands on the page
    not_on_paper: list                           # lines that a reader gave and no ink supports: named, never shown as a medicine
    thin: bool
    turned: bool

    @property
    def look_at(self) -> int:
        """Lines and places for a person. A page to count is one place."""
        return sum(v.state in (decide.LOOK, decide.CANNOT) for _, v in self.lines) + len(self.account.places)


def head(replies: dict) -> tuple | None:
    """Top and bottom of the table headings on the straightened page, as OCR found them."""
    c = replies.get("o")
    try:
        h = json.loads(c.text).get("head") if c and c.text else None
    except ValueError:
        return None
    return tuple(h) if h else None


def answer(got: Read, matcher) -> Answer:
    b = got.reading.only("fo")
    a = ledger.account(got.page.img, b, head(got.replies))
    ghost = {id(ln) for ln, s in zip(b.lines, a.lines) if s.anchored is None and "o" not in ln.views}      # neither ink nor OCR stands behind it. The account asks a person about each
    kept = replace(b, lines=[ln for ln in b.lines if id(ln) not in ghost])
    kept = decide.join(kept) if decide.V3.join else kept
    return Answer(a, [(x, verdict(x, matcher, kept)) for x in kept.lines], [ln for ln in b.lines if id(ln) in ghost], got.thin, got.turned)
