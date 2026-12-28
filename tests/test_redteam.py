"""Red team, 25 December 2026: fourteen ways to a false all-clear or to private data on a masked page. All failed when they were written, all are fixed.

Replies are hand-made; batch numbers on the lists are the real, public ones; every other number is invented."""
import json
import math
import re
import sys
from pathlib import Path

import pytest
from PIL import Image

from aushank import check, codes, parse
from aushank.channel import Channel, Reading
from aushank.match import Matcher, Policy
from aushank.methods import second_look
from aushank.reader import Config, Doc, Reader
from aushank.registry import Registry
from aushank.schema import Completion, Line, Token

ROOT = Path(__file__).resolve().parents[1]
LISTED, EXPIRY = "TST2301", "04/27"                       # on data/registry/failed.csv, expiry 2027-04
OTHERS = [("PARACETAMOL 650", "QK73911", "04/28"), ("CEFIXIME 200", "ZZ90817", "06/28")]
TOTAL = {"item_count": None, "amounts": [{"label": "Grand Total", "amount": "300.00"}]}


@pytest.fixture(scope="module")
def m():
    return Matcher(Registry.held(ROOT), Channel(), Policy())


def _row(n, product, batch, expiry, amount="100.00"):
    return {"sno": None if n is None else str(n), "product": product, "batch": batch, "expiry": expiry, "qty": "10", "amount": amount}


def _bill(batch, expiry=EXPIRY, product="CROCIN"):
    return [_row(1, product, batch, expiry), *(_row(k, *x) for k, x in enumerate(OTHERS, 2))]


def _tokens(text, low=None, lp=-1.8):
    """One token a piece, all near certain, except inside the part between the two positions of ``low``."""
    out, at = [], 0
    for x in re.finditer(r"[A-Za-z]+|\d|\s+|[^\w\s]|\w", text):
        out.append(Token(x[0], lp if low and at < low[1] and at + len(x[0]) > low[0] else -0.0005))
        at += len(x[0])
    return out


def _reply(rows):
    text = json.dumps({"lines": rows}, ensure_ascii=False)
    return Completion(text, _tokens(text))


class Fake:
    """Plays the replies through the real reader. The spelled look always declines, so it can only make the tool more careful."""
    identity = "hand-made"

    def __init__(self, page, totals=TOTAL, ocr=None):
        self.page, self.totals = page, totals
        self.ocr = [{**r, "lp": -0.05, "band": [100 + 40 * i, 130 + 40 * i], "span": [300, 420]} for i, r in enumerate(ocr or [])]

    def run(self, requests):
        said = {"f": self.page, "totals": Completion(json.dumps(self.totals)), "o": Completion(json.dumps({"lines": self.ocr})),
                "where": Completion("{}"), "geom": Completion("", error="no picture here")}
        return [said.get(r.meta["view"]) or Completion("null") for r in requests]


def _app(m, page, **kw):
    """The route of the app: one look, then a second one only where second_look() asks for it."""
    b = Reader(Fake(page, **kw), Config()).read([Doc("x", Image.new("RGB", (400, 400), "white"), "t")], lambda x: second_look(m, x))[0]
    return b, check.check(b, m)


def test_the_harness_finds_a_listed_batch_and_clears_an_ordinary_bill(m):
    """Not a defect: the control for everything below."""
    assert _app(m, _reply(_bill(LISTED)))[1].lines[0].status == "stop"
    assert _app(m, _reply(_bill("HK77120")))[1].status == "no_match"


# ---- a listed batch that was read letter for letter, and still "No match" -------------------------------------------------
@pytest.mark.parametrize("cell", [f"{LISTED} {EXPIRY}", f"{LISTED} EXP {EXPIRY}", f"{LISTED} 125.50", f"30049099 {LISTED}", f"Lot No. {LISTED}", f"{LISTED}/AB12345", f"{LISTED}, T12"])
def test_a_listed_batch_with_something_beside_it_in_the_cell(m, cell):
    assert _app(m, _reply(_bill(cell)))[1].lines[0].status != "no_match"


@pytest.mark.parametrize("batch", ["8DTI2401V", "8SLI2401Y", "BDTI2401ZA", "BSLI2402Z"])
def test_both_batches_of_one_official_entry_can_be_found(m, batch):
    assert any(batch in e.batch for e in m.reg.rows)
    assert m.decide([Reading(batch)]).status != "no_match"


def test_the_entry_that_is_shown_is_the_one_that_was_read(m):
    d = m.decide([Reading("MVRW25004")], "2026-12")
    assert any("MVRW25004" in c.entry.batch for c in d.candidates)


@pytest.mark.parametrize("cell", [None, "125.50"])
def test_a_batch_number_that_only_plain_ocr_read_is_not_cleared(m, cell):
    assert _app(m, _reply(_bill(cell)), ocr=_bill("4817"))[1].lines[0].status != "no_match"


# ---- Patram's own doubt, lost on the way ----------------------------------------------------------------------------------
def _unsure(rows, find, shown=None):
    text = json.dumps({"lines": rows}, ensure_ascii=False)
    if shown:
        text = text.replace(find, shown)
    find = shown or find
    at = text.index(f'"{find}"') + 1
    return Completion(text, _tokens(text, (at, at + len(find))))


def test_an_unsure_answer_goes_to_a_person(m):
    """Not a defect: the control for the next three."""
    assert _app(m, _unsure(_bill("HK77120"), "HK77120"))[1].lines[0].status == "check"


def test_a_split_character_does_not_switch_off_the_doubt(m):
    rows = _bill("HK77120")
    rows[2]["amount"] = "\u20b9 100.00"
    c = _unsure(rows, "HK77120")
    i = next(i for i, t in enumerate(c.tokens) if t.text == "\u20b9")
    c.tokens[i:i + 1] = [Token("\ufffd", -0.001), Token("\ufffd", -0.001)]                    # what an OpenAI-style server sends for half a character
    assert _app(m, c)[1].lines[0].status == "check"


def test_an_escaped_stroke_does_not_switch_off_the_doubt(m):
    assert _app(m, _unsure(_bill("HK/77120"), "HK/77120", "HK\\/77120"))[1].lines[0].status == "check"


def test_the_doubt_comes_from_the_batch_cell(m):
    assert _app(m, _unsure(_bill("QK7", product="VITAMIN QK7 TAB"), "QK7"))[1].lines[0].status == "check"


def test_missing_probabilities_are_said(m):
    c = _reply(_bill("HK77120"))
    r = _app(m, Completion(c.text))[1]
    assert r.warnings or r.status != "no_match"


# ---- values of another column -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cells", [("10'S", "1X15", "15'S"), ("125.5", "48.5", "310.5"), ("CROCIN 650", "PARACETAMOL 650", "CEFIXIME 200")])
def test_a_shifted_column_is_no_all_clear(m, cells):
    rows = _bill(LISTED)
    for r, x in zip(rows, cells):
        r["batch"] = x
    assert _app(m, _reply(rows))[1].status != "no_match"


def test_a_lone_tax_code_is_no_batch_number(m):
    r = _app(m, _reply([_row(1, "CROCIN", "3004", EXPIRY)]), totals={"amounts": [{"label": "Grand Total", "amount": "100.00"}]})[1]
    assert r.status != "no_match"


def test_no_batch_column_is_no_all_clear(m):
    b, _ = _app(m, _reply(_bill("HK77120")))
    b.has_batch_column, b.document = False, "cash memo"
    assert check.check(b, m).status != "no_match"


# ---- a line that is missing -------------------------------------------------------------------------------------------------
def test_a_repeated_line_does_not_stand_in_for_a_skipped_one(m):
    rows = [_row(n, p, b, "05/28", None) for n, p, b in ((1, "CROCIN", "QK73911"), (2, "DOLO", "ZZ90817"), (2, "DOLO", "ZZ90817"), (4, "AZEE", "HJ55102"), (5, "OMEZ", "LM40993"))]
    r = _app(m, _reply(rows), totals={"item_count": 5, "amounts": []})[1]
    assert not r.rows_proven and r.status != "no_match"


def test_a_free_line_that_was_skipped_is_noticed_although_one_serial_number_is_unread(m):
    rows = [_row(n, p, b, "05/28") for n, p, b in ((1, "CROCIN", "QK73911"), (2, "DOLO", "ZZ90817"), (4, "AZEE", "HJ55102"), (None, "OMEZ", "LM40993"))]
    r = _app(m, _reply(rows), totals={"amounts": [{"label": "Grand Total", "amount": "400.00"}]})[1]
    assert not r.rows_proven


# ---- the small print of the match --------------------------------------------------------------------------------------------
def test_the_later_of_two_dates_is_the_expiry():
    assert codes.expiry("04/25 03/27") == "2027-03" and codes.expiry("MFG 04/25 EXP 03/27") == "2027-03"


@pytest.mark.parametrize("typed", [f"{LISTED} / AB12345", f"{LISTED} EXP {EXPIRY}"])
def test_the_look_up_form_finds_a_listed_batch(m, typed):
    sys.path.insert(0, str(ROOT / "app"))
    import server
    app = server.App.__new__(server.App)
    app.reg, app.matcher = m.reg, m
    assert app.lookup(typed, "")["status"] != "no_match"


def test_a_short_batch_and_the_same_medicine_are_looked_at(m):
    e = next(e for e in m.reg.rows if e.code == "35" and e.product.startswith("Povidone"))
    assert m.decide([Reading(e.code)], "2031-01", e.product).status != "no_match"


def test_letters_that_look_the_same_are_not_dropped():
    assert codes.batch("\u0421\u0410DC-01") in ("CADC01", None)


def test_the_batch_number_of_the_neighbour_is_noticed(m):
    assert _app(m, _reply(_bill(OTHERS[0][1])))[1].status != "no_match"


# ---- masking. Every private-looking string is invented and put together at run time ----------------------------------------------
PHONE, ACCOUNT = "98251" + "23456", "50200" + "012345678"


def _page():
    from aushank.synth import bills
    b = bills.make("mask", 88, ["EE26A005", "MA75959", "SL86781"], "ruled", 6, set())
    d = bills.draw(b, 1300)
    return d, d.image.copy()


def _write(img, text, at, size=20, turn=0):
    """Write on the page and return where the ink is."""
    import numpy as np
    from PIL import ImageDraw

    from aushank.synth.fonts import font
    f = font("sans", size)
    label = Image.new("L", (int(f.getlength(text)) + 16, int(1.7 * size)), 0)
    ImageDraw.Draw(label).text((8, 4), text, font=f, fill=255)
    label = label.rotate(turn, expand=True)
    ink = Image.new("L", img.size, 0)
    ink.paste(label, (int(at[0]), int(at[1])))
    img.paste((0, 0, 0), (0, 0), ink)
    return np.asarray(ink) > 128


def _left(img, ink):
    """Share of the private ink that is still on the masked page. A dropped page shows none."""
    import numpy as np

    from aushank import privacy
    out = privacy.mask(img).image
    return 0.0 if out is None else float((np.asarray(out.convert("L"))[ink] < 128).mean())


@pytest.mark.parametrize("text", [f"{PHONE[:5]}      {PHONE[5:]}", f"HDFC {ACCOUNT}"], ids=["phone in two words", "bank account"])
def test_mask_private_number_on_a_table_row(text):
    from PIL import ImageDraw
    d, img = _page()
    r = d.boxes["row:4"]
    ImageDraw.Draw(img).rectangle((60, r[1], 1000, r[3]), fill="white")
    assert _left(img, _write(img, text, (330, r[1] - 4))) < 0.1


def test_mask_line_above_strongly_bent_headings():
    import cv2
    import numpy as np
    from PIL import ImageDraw
    d, img = _page()
    top = d.boxes["head"][1]
    ImageDraw.Draw(img).rectangle((0, top - 34, img.width, top - 4), fill="white")
    ink = _write(img, "GSTIN 27" + "ABC" + "PK" + "1234" + "L" + "1Z5", (1080, top - 30), 19)
    yy, xx = np.mgrid[0: img.height, 0: img.width].astype(np.float32)
    down = yy + 38 * np.sin(np.pi * xx / img.width)
    bent = Image.fromarray(cv2.remap(np.asarray(img), xx, down, cv2.INTER_LINEAR, borderValue=(255, 255, 255)))
    assert _left(bent, cv2.remap(ink.astype(np.uint8) * 255, xx, down, cv2.INTER_LINEAR) > 128) < 0.1


@pytest.mark.parametrize("x", [2, 560], ids=["narrow margin", "inside the table"])
def test_mask_sideways_number(x):
    d, img = _page()
    assert _left(img, _write(img, f"Ph {PHONE}", (x, d.boxes["row:0"][1]), 16, 90)) < 0.1


@pytest.mark.parametrize("gap,most", [(0, 0.05), (3, 0.05), (7, 0.01)])
def test_mask_bank_line_tight_below_the_total(gap, most):
    """Seen on two real bills on 25 December, by eye: the box of a total held the tops of the letters of the bank line below it, 16 to 23% of the ink here.
    With the first two gaps the lines are printed into each other: the pixels that touch the total stay, no letter does."""
    _, img = _page()
    ink = _write(img, "IFSC XKBX" + "0000" + "958  Branch: Nandla  A/c", (925, 472 + gap), 18)
    assert _left(img, ink) < most


def test_mask_keeps_the_totals_whole():
    """The blanking of slivers must not reach into the print that stays."""
    import numpy as np

    from aushank import privacy, witness
    _, img = _page()
    out = privacy.mask(img).image
    seen = " ".join(w.text for w in witness.words(out))
    assert all(x in seen for x in ("12284.91", "12111.17", "173.74", "12285.00", "Total Qty", "No. of Products"))
    for x0, y0, x1, y1 in ((1191, 357, 1271, 381), (1191, 467, 1270, 488), (933, 467, 1026, 488)):
        a, b = (np.asarray(x.convert("L").crop((x0, y0, x1, y1))) < 128 for x in (img, out))
        assert (a & b).sum() >= 0.98 * a.sum()
