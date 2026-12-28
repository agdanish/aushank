"""The evidence ledger of V3 on readings made by hand. No model, no picture of a real bill."""
from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from aushank.schema import BillReading, Cell, Line, ReadLine            # noqa: E402
from v3 import ledger as v3                                             # noqa: E402

GOODS = [("AMBROLITE SYRUP", "KX2041", "120.00"), ("CEFOTIL 500", "7731B", "310.50"), ("DOLOVEX TAB", "PQ118", "45.25"), ("ZINCOVEL DROPS", "GT5502", "88.10"), ("RABICERT 20", "MM90", "212.40")]


def band(k):
    return 100 + 40 * k, 120 + 40 * k


def cells(k, **other):
    p, b, a = GOODS[k]
    return {n: Cell(v) for n, v in {"sno": None, "product": p, "batch": b, "expiry": "05/27", "qty": "1", "amount": a, **other}.items()}


def line(k, who="fo", at=None, **other):
    v = {}
    if "f" in who:
        v["f"] = ReadLine(cells(k, **other), "f")
    if "o" in who:
        v["o"] = ReadLine(cells(k, **other), "o", band=band(k if at is None else at))
    return Line(0, v)


def bill(*lines, total=None, count=None):
    return BillReading("x", [replace(x, index=i) for i, x in enumerate(lines)], printed_amounts=[total] if total else [], printed_count=count, rows_in_reply=sum("f" in x.views for x in lines))


def ink(n, without=(), **other):
    return v3.Ink(**{"size": (1000, 900), "head": (60, 90), "span": (300, 400), "rows": [band(k) for k in range(n) if k not in without], "step": 40.0, **other})


def total(*ks):
    return round(sum(float(GOODS[k][2]) for k in ks), 2)


def test_every_row_claimed_by_text_is_a_proof_without_arithmetic():
    p = v3.judge(bill(line(0), line(1), line(2)), ink(3))
    assert (p.state, p.proof, p.places) == (v3.ACCOUNTED, "ledger", [])
    assert [r.how for r in p.rows] == ["text"] * 3 and [s.anchored for s in p.lines] == ["text"] * 3


def test_both_proofs():
    assert v3.judge(bill(line(0), line(1), total=total(0, 1)), ink(2)).proof == "both"


def test_a_free_row_that_both_readers_skip_stays_open_although_the_sum_agrees():
    p = v3.judge(bill(line(0), line(2), total=total(0, 2)), ink(3))
    assert p.arithmetic["proven"] and p.state == v3.OPEN and p.proof is None
    assert [(x.kind, x.box[1], x.box[3]) for x in p.places] == [("row", *band(1))]


def test_room_for_a_row_is_open_even_when_the_detector_missed_it():
    p = v3.judge(bill(line(0), line(2), total=total(0, 2)), ink(3, without=(1,)))
    assert p.state == v3.OPEN and [x.kind for x in p.places] == ["room"]


def test_faint_print_beside_the_table_is_open():
    assert v3.judge(bill(line(0), line(1), total=total(0, 1)), ink(2, beside=[band(2)])).state == v3.OPEN


def test_a_line_that_ocr_alone_has_is_shown_and_counts():
    p = v3.judge(bill(line(0), line(1, "o"), line(2)), ink(3))
    assert p.state == v3.ACCOUNTED and p.rows[1].how == "ocr"


def test_counting_alone_is_no_proof():
    """Patram may have skipped the row and invented the line."""
    b = bill(line(0), line(3, "f"), line(2))
    p = v3.judge(b, ink(3))
    assert p.state == v3.OPEN and [(x.kind, x.line) for x in p.places] == [("line", 1)]
    p = v3.judge(replace(b, printed_amounts=[total(0, 3, 2)]), ink(3))
    assert (p.state, p.proof) == (v3.ACCOUNTED, "arithmetic")


def test_a_line_read_twice_is_set_aside():
    p = v3.judge(bill(line(0), line(0, "f"), line(1)), ink(2))
    assert p.state == v3.ACCOUNTED and [bool(s.set_aside) for s in p.lines] == [False, True, False]


def test_twice_printed_stays_open_when_the_bill_adds_up_only_with_both():
    p = v3.judge(bill(line(0), line(0, "f"), line(1), total=total(0, 0, 1)), ink(2))
    assert p.state == v3.OPEN and [x.line for x in p.places] == [1]


def test_an_invented_line():
    b = bill(line(0), line(4, "f"), line(1))
    p = v3.judge(b, ink(2))
    assert p.state == v3.OPEN and [(x.kind, x.line) for x in p.places] == [("line", 1)]
    p = v3.judge(replace(b, printed_amounts=[total(0, 1)]), ink(2))
    assert p.state == v3.ACCOUNTED and p.lines[1].set_aside
    p = v3.judge(replace(b, printed_amounts=[total(0, 4, 1)]), ink(2))
    assert p.state == v3.OPEN and p.arithmetic["proven"]


def test_the_bill_prints_one_item_more():
    p = v3.judge(bill(line(0), line(1), count=3), ink(2))
    assert p.state == v3.OPEN and p.count_page


def test_many_open_places_become_one_page_to_count():
    p = v3.judge(bill(line(0)), ink(5))
    assert p.count_page and len(p.places) == 1


def test_nothing_read_and_no_table():
    assert v3.judge(bill(), ink(2)).state == v3.UNREADABLE
    none = v3.Ink((1000, 900), None)
    assert v3.judge(bill(line(0), line(1)), none).count_page
    assert v3.judge(bill(line(0), line(1), total=total(0, 1)), none).proof == "arithmetic"


@pytest.mark.parametrize("n", [2, 5])
def test_rows_of_ink_from_a_picture(n):
    img = sheet(range(n))
    k = v3.look(img, (60, 80), (300, 400))
    assert len(k.rows) == n and not k.beside
    assert v3.account(img, bill(*(line(i) for i in range(n))), (60, 80)).proof == "ledger"


def sheet(rows, faint=None):
    img = Image.new("RGB", (1000, 900), "white")
    d = ImageDraw.Draw(img)
    for y, k in [(60, None), *((band(k)[0], k) for k in rows)]:
        for x in range(10, 960, 80):
            d.text((x, y), "AB1234", fill=(200, 200, 200) if k is not None and k == faint else "black", font=ImageFont.load_default(20))
    return img


def test_a_faint_last_row_is_seen_although_both_readers_skip_it():
    p = v3.account(sheet(range(4), faint=3), bill(line(0), line(1), line(2), total=total(0, 1, 2)), (60, 80), (300, 400))
    assert p.state == v3.OPEN and p.arithmetic["proven"]


def test_a_row_without_any_ink_leaves_room():
    p = v3.account(sheet([0, 1, 3, 4]), bill(line(0), line(1), line(3), line(4), total=total(0, 1, 3, 4)), (60, 80))
    assert [x.kind for x in p.places] == ["room"]
    p = v3.account(sheet([1, 2, 3]), bill(line(1), line(2), line(3), total=total(1, 2, 3)), (60, 80))
    assert [x.kind for x in p.places] == ["room"]


def test_lines_that_come_to_less_than_the_bill_ask_for_one_look_below_the_table():
    p = v3.judge(bill(line(0), line(1), total=total(0, 1, 2)), ink(2))
    assert [(x.kind, x.box[1]) for x in p.places] == [("room", band(1)[1] + 1)]
    p = v3.judge(bill(line(0), line(1), total=100.0), ink(2))
    assert p.proof == "ledger" and p.notes


def test_everything_can_be_stored():
    import json
    json.dumps(v3.judge(bill(line(0), line(2)), ink(3)).to_json())
