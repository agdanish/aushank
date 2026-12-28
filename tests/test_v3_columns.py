"""v3/columns.py: the batch column cut out of a page and laid out for Patram's tiles. OCR words are made by hand, so no OCR and no model."""
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "v3"), str(ROOT / "scripts/v3")]

import columns                                                                # noqa: E402
import crops                                                                  # noqa: E402
from aushank import parse                                                     # noqa: E402
from aushank.schema import Cell, Completion, ReadLine                         # noqa: E402
from aushank.synth.fonts import font                                          # noqa: E402
from aushank.witness import Word                                              # noqa: E402

COLS = [("Sr.", 20, None), ("Product", 90, None), ("Mfg", 420, None), ("Batch", 500, None), ("Exp.", 720, None), ("Qty", 850, None), ("MRP", 930, None), ("Amount", 1050, None)]
ROWS = [["1", "PANTOPRAZOLE DSR", "KUVA", "BK63705", "11/27", "10", "35.20", "352.00"], ["2", "CETIRIZINE 10 TAB", "ARVI", "TSMVC-0871", "02/28", "5", "12.00", "60.00"],
        ["3", "AMLODIPINE 5 TAB", "PUNA", "154", "07/29", "1", "81.00", "81.00"]]


def table(rows=ROWS, missed=()):
    img, ws = Image.new("RGB", (1200, 420), "white"), []
    d, f = ImageDraw.Draw(img), font("sans", 22)
    for y, cells, seen in [(100, [c[0] for c in COLS], True), *((140 + 36 * i, r, i not in missed) for i, r in enumerate(rows))]:
        for (_, x, _), t in zip(COLS, cells):
            d.text((x, y), t, font=f, fill="black")
            x0, y0, x1, y1 = d.textbbox((x, y), t, font=f)
            if seen:
                ws.append(Word(t, x0, y0 - 3, x1, y1 + 3, 0.99))
    return img, ws


def test_rows_and_columns_are_found():
    img, ws = table()
    p = columns.places(img, ws)
    assert [x["batch"] for x in p.seen] == ["BK63705", "TSMVC-0871", "154"]
    assert all(470 < a <= 502 and b < 720 for a, b in p.batch) and 700 < p.expiry[0] <= 722 and 80 < p.name[0] <= 92


def test_a_row_that_ocr_missed_is_taken_from_the_ink():
    img, ws = table(missed={1})
    p = columns.places(img, ws)
    assert len(p.rows) == 3 and p.seen[1] is None and p.rows[1][0] > p.rows[0][0] and p.rows[1][0] < p.rows[2][0]


def test_headings_that_ocr_joined_do_not_bring_in_the_next_column():
    img, ws = table()
    a, b = (next(w for w in ws if w.text == t) for t in ("Mfg", "Batch"))
    ws = [w for w in ws if w is not a and w is not b] + [Word("Mfg Batch", a.x0, a.y0, b.x1, b.y1, 0.9)]
    assert all(470 < x0 <= 502 for x0, _ in columns.places(img, ws).batch)


def test_no_heading_no_column():
    img, ws = table()
    assert columns.places(img, [w for w in ws if w.y0 > 130][:2]) is None


@pytest.mark.parametrize("design", columns.DESIGNS)
def test_sheets_have_the_size_of_a_tiling_and_hold_every_row_once(design):
    img, ws = table()
    p = columns.places(img, ws)
    s = columns.sheets(img, p, design)
    assert [i for x in s for i in x.rows] == [0, 1, 2]
    for x in s:
        q = crops.seen(*x.image.size)
        assert (q.x, q.y) == (1.0, 1.0)
        for x0, y0, x1, y1 in x.boxes:
            assert 0 <= x0 < x1 <= x.image.width and 0 <= y0 < y1 <= x.image.height
            assert (np.asarray(x.image.convert("L"))[y0:y1, x0:x1] < 100).any()


def test_a_long_table_gets_more_sheets_and_keeps_its_letters():
    p = columns.Places([(40 * i, 40 * i + 30) for i in range(90)], [None] * 90, [(500, 650)] * 90, (700, 780), (90, 230), 15.0)
    s = columns.sheets(Image.new("RGB", (1200, 3700), "white"), p)
    assert len(s) > 1 and [i for x in s for i in x.rows] == list(range(90)) and all(x.image.width * x.image.height <= 24 * 378 * 378 for x in s)
    assert all((y1 - y0) / 30 * 15 >= 28 for x in s for _, y0, _, y1 in x.boxes)


def reply(*lines):
    return [ReadLine({k: Cell(v) for k, v in x.items()}, "f") for x in lines]


def test_every_line_goes_to_its_own_row():
    s = columns.Sheet(None, [5, 6, 7], [])
    p = columns.Places([None] * 8, [{"product": x} for x in ("", "", "", "", "", "ASPIRIN 75 TAB", "CEFIXIME 200", "INSULIN 40IU")], [], None, None, 15.0)
    got = columns.attach(reply({"sno": "3", "batch": "C"}, {"sno": "1", "batch": "A"}, {"sno": "9", "batch": "X"}, {"sno": None, "batch": "Y"}), s, p, "number")
    assert {k: v.get("batch") for k, v in got.items()} == {7: "C", 5: "A"}
    got = columns.attach(reply({"product": "ASPIRIN", "batch": "A"}, {"product": "INSULIN 4", "batch": "C"}), s, p, "name")
    assert {k: v.get("batch") for k, v in got.items()} == {5: "A", 7: "C"}


def test_replies_in_the_asked_form_are_read_by_the_frozen_parser():
    rows = parse.lines(Completion('{"lines": [{"sno": 1, "batch": "BK63705", "expiry": "11/27"}, {"sno": 2, "batch": null, "expiry": "02/28"}]}'), "f")[0]
    assert [(r.get("sno"), r.get("batch")) for r in rows] == [("1", "BK63705"), ("2", None)]


def test_votes_and_flags():
    import column_score as cs
    r = {"truth": "A1", "page": "A7", "column": "A1", "ocr": "A1"}
    assert cs.vote(r) == "A1" and cs.vote({**r, "ocr": "A9"}) == "A7"
    assert cs.flags([r], lambda x: x["ocr"] != x["page"])["found"] == 1
    assert cs.two([r], "page", "column")["either right"] == 1
