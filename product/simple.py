"""The simple Patram-assisted check, as something that can be used. It is the system called "simple" in docs/rigour/V2_COMPARISON_PROTOCOL.md, not a new one.

  Patram 1.5   reads the table and the totals: two questions a page
  plain OCR    reads the same page. It never replaces Patram; it is a second opinion on each number and on the number of rows
  lines        STOP SALE     the number is on the list held, and every reader that gave a number gave this one
               CHECK BY EYE  a listed number is one step away from what a reader gave and the expiry does not speak against it, or no number could be read
               NO MATCH      nothing on the lists held is near. That does not say that a medicine is safe
  page         to be counted by hand when its sums do not agree and the two readers have a different number of rows, or when nothing was read

Every line that a reader gave is shown. Nothing is hidden: hiding lines is how V3 failed (docs/v3/V3_ERRATA.md).
tests/test_product_simple.py compares this file, bill by bill, with what the scorer counts.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from aushank import complete                                                      # noqa: E402
from aushank.methods import ALWAYS, LISTED, NEVER, PART, _edits                   # noqa: E402
from aushank.reader import Config, Doc, Reader                                    # noqa: E402

THRESHOLD = -0.22236180904522485      # from V1's 64 real tuning bills (results/rigour/baseline_simple_once.json, fo_part)
RULE = _edits("fo", True, PART)
STOP, LOOK, NONE = "STOP SALE", "CHECK BY EYE", "NO MATCH"


@dataclass
class Line:
    product: str
    batch: str
    expiry: str
    says: str
    why: str
    listed: list                        # entries of the list to compare with
    line: object                        # the reading behind it


@dataclass
class Answer:
    lines: list[Line]
    count_page: bool
    why_count: str
    page: object                        # the straightened page of the reader, with .img
    failed: list

    @property
    def rows_to_look_at(self) -> int:
        return len(self.lines) if self.count_page else sum(x.says != NONE for x in self.lines)


def config() -> Config:
    return replace(Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))), use_strips=False, use_spell=False, use_witness=True)


def judge(ln, bill, matcher) -> tuple[str, str]:
    stop, need = RULE(ln, matcher, bill)
    if stop:
        return STOP, "this number is on the failed list"
    if need in (ALWAYS, LISTED):
        return LOOK, "no batch number could be read" if need == ALWAYS else "one reader gives a number that is on the failed list"
    if need != NEVER and need >= THRESHOLD:
        return LOOK, "a number on the failed list is one step away from what was read"
    return NONE, ""


def near(ln, matcher, most: int = 2) -> list:
    """The entries of the list to put beside the line: the same number, else the nearest."""
    import numpy as np
    from aushank import codes
    got = {codes.batch(x.get("batch")) for x in ln.views.values() if x.get("batch")} - {None, ""}
    same = [matcher.reg.rows[i] for c in sorted(got) for i in matcher.reg.index.get(c, [])]
    if same or not got or not len(matcher.reg):
        return same[:most]
    d = np.min([matcher.edits(c) for c in got], axis=0)
    return [matcher.reg.rows[int(i)] for i in np.argsort(d, kind="stable")[:most] if d[int(i)] <= 2]


def from_reading(bill, matcher, page=None, failed=()) -> Answer:
    b = bill.only("fo")
    f, o = sum("f" in x.views for x in b.lines), sum("o" in x.views for x in b.lines)
    sums = bool(b.lines) and complete.assess(b).proven
    count = not (sums or f == o and f > 0)
    why = "" if not count else "Nothing was read on this page." if not b.lines else f"Patram read {f} rows, plain OCR {o}, and the sums do not settle it. Count the printed lines."
    out = []
    for ln in b.lines:
        says, reason = judge(ln, b, matcher)
        out.append(Line(ln.best("product") or "", ln.best("batch") or "", ln.best("expiry") or "", says, reason, near(ln, matcher) if says != NONE else [], ln))
    return Answer(out, count, why, page, list(failed))


def check(backend, doc: Doc, matcher) -> Answer:
    """``backend``: a Patram server with the OCR reader beside it, or a recording."""
    r = Reader(backend, config())
    bill = r.read([doc])[0]
    return from_reading(bill, matcher, r.last_pages[0], r.failed)
