"""V4: a place without a row of ink needs a second witness. Readings and pictures made by hand, no model, no real bill."""
from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "tests")]
from test_v3_ledger import band, bill, ink, line, sheet, total           # noqa: E402

from aushank.channel import Channel                                      # noqa: E402
from aushank.match import Matcher, Policy                                # noqa: E402
from aushank.registry import Failed, Registry                            # noqa: E402
from v3 import decide, ledger as v3                                      # noqa: E402
from v4 import ledger as v4, pipeline                                    # noqa: E402

WITNESS = v4.Rule(room="witness", ocr_batch=True, row_like=True)
GAP = (band(1)[1], band(3)[0])                                           # the space that row 2 leaves


def spaced(strength=0.0, **other):
    return v4.Ink(ink(5, without=(2,), **other), [(GAP, strength)])


def four(**other):
    return bill(line(0), line(1), line(3), line(4), **other)


def test_the_frozen_v3_is_untouched():
    want = json.loads((ROOT / "docs/v3/V3_LOCKS.json").read_text(encoding="utf-8"))["files"]
    for f in ("v3/ledger.py", "v3/decide.py", "v3/pipeline.py"):
        assert hashlib.sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == want[f]
    assert v3.MAX_PLACES == 3


@pytest.mark.parametrize("b", [four(), four(total=total(0, 1, 3, 4)), bill(line(0)), bill(line(0), line(4, "f"), line(1)), bill(line(0), line(1), count=3)])
@pytest.mark.parametrize("k", [ink(5), ink(5, without=(2,)), ink(2), ink(2, beside=[band(2)])])
def test_without_a_switch_v4_is_v3(b, k):
    space = [(q, 0.0) for q in v3._rooms(k, [v3.RowOfInk(r) for r in k.rows])]
    assert asdict(v4.account(b, v4.Ink(k, space), v4.Rule())) == asdict(v3.judge(b, k))


def test_empty_space_alone_opens_nothing():
    assert v3.judge(four(), spaced().v3).state == v3.OPEN
    a = v4.account(four(), spaced(), WITNESS)
    assert a.state == v3.ACCOUNTED and a.proof == "ledger" and a.notes


def test_space_with_a_second_witness_stays_open():
    assert v4.account(four(), spaced(0.2), WITNESS).places[0].kind == "room"                               # print
    assert v4.account(four(total=total(0, 1, 2, 3, 4)), spaced(), WITNESS).places                          # sums
    assert v4.account(four(count=5), spaced(), WITNESS).places                                             # the bill's own count
    assert v4.account(bill(line(0), line(1), line(3), line(4, "o")), spaced(), WITNESS).places             # the readers differ in number


def test_sums_that_fall_short_need_another_witness():
    b = bill(line(0), line(1), total=total(0, 1, 2))
    assert v3.judge(b, ink(2)).places and not v4.account(b, v4.Ink(ink(2)), WITNESS).places
    assert v4.account(b, v4.Ink(ink(2, beside=[band(2)])), WITNESS).places


def test_a_row_of_ink_that_nobody_read_stays_open_unless_it_is_a_piece_or_far_away():
    k = v4.Ink(ink(3), [], {band(i): 1.0 for i in range(3)})
    b = bill(line(0), line(1), total=total(0, 1))
    assert [p.kind for p in v4.account(b, k, WITNESS).places] == ["row"]
    far = (700, 720)
    k2 = v4.Ink(replace(ink(2), rows=[band(0), band(1), far]), [((band(1)[1], far[0]), 0.0)], {far: 1.0})
    assert not v4.account(b, k2, WITNESS).places


def test_two_rows_that_ocr_read_as_one_leave_the_second_open():
    b = bill(line(0), line(1), total=total(0, 1))
    b.lines[1].views["o"].band = (band(1)[0], band(2)[1])
    k = v4.Ink(ink(3), [], {band(i): 1.0 for i in range(3)})
    assert v4.account(b, k, WITNESS).places


def test_print_in_the_space_is_measured_on_the_picture():
    faint = v4.look(sheet(range(5), faint=2), (60, 80), (300, 400))
    empty = v4.look(sheet([0, 1, 3, 4]), (60, 80), (300, 400))
    assert len(faint.v3.rows) == 5 or max(s for _, s in faint.space) >= v4.PRINT
    assert empty.space and max(s for _, s in empty.space) < v4.PRINT


def matcher(*codes):
    return Matcher(Registry([Failed("X", c, "", "2027-05", "m", "r", "l", "s") for c in codes]), Channel(), Policy())


def test_a_number_that_only_ocr_gave_is_weighed():
    ln = line(0)
    ln.views["f"].cells["batch"] = replace(ln.views["f"].cells["batch"], value=None)
    b, off = bill(ln), matcher("ZZ99999")
    assert pipeline.verdict(b.lines[0], off, b, v4.Rule()).state == decide.LOOK
    assert pipeline.verdict(b.lines[0], off, b, WITNESS).state == decide.CLEAR
    for listed in ("KX2041", "KX2O41", "KX2047"):                        # the number itself, a look-alike, one digit away
        assert pipeline.verdict(b.lines[0], matcher(listed), b, WITNESS).state in (decide.LOOK, decide.STOP)


def test_a_line_that_only_ocr_has_still_goes_to_a_person():
    b = bill(line(0, "o"))
    assert pipeline.verdict(b.lines[0], matcher("ZZ99999"), b, WITNESS).state == decide.LOOK


SHOWN, ASKED = (replace(WITNESS, unplaced=k) for k in ("shown", "asked"))


@pytest.mark.parametrize("rule", [SHOWN, ASKED])
def test_no_line_vanishes_and_no_page_is_accounted_for_when_no_line_has_a_place(rule):
    b, none = bill(*(line(i, "f") for i in range(3)), total=total(0, 1, 2)), v4.Ink(v3.Ink((1000, 900), None))
    off = matcher("ZZ99999")
    old = pipeline.settle(b, none, off, v4.Rule())                       # the frozen V3: "accounted for", and nothing shown
    assert old.account.state == v3.ACCOUNTED and not old.lines
    a = pipeline.settle(b, none, off, rule)
    assert len(a.lines) == 3 and a.account.state == v3.OPEN and a.account.count_page
    assert pipeline.settle(b, none, matcher("KX2041"), rule).lines[0][1].state in (decide.LOOK, decide.STOP)


@pytest.mark.parametrize("rule", [SHOWN, ASKED])
def test_every_line_of_a_reading_is_in_the_answer(rule):
    for b in (bill(line(0), line(0, "f"), line(1)), bill(line(0), line(4, "f"), line(1)), bill(line(0), line(4, "f"), line(1), total=total(0, 1)), bill(line(0, "f"), line(1, "o"))):
        a = pipeline.settle(b, v4.Ink(ink(2)), matcher("ZZ99999"), rule)
        shown = {id(v) for ln, _ in a.lines for v in ln.views.values()}
        assert all(id(v) in shown for ln in b.lines for v in ln.views.values())


def test_a_line_that_nothing_supports_is_cannot_with_a_place():
    b, k, off = bill(line(0), line(4, "f"), line(1)), v4.Ink(ink(2)), matcher("ZZ99999")
    a = pipeline.settle(b, k, off, ASKED)
    assert a.lines[1][1].state == decide.CANNOT and [p.line for p in a.account.places] == [1]
    assert pipeline.settle(b, k, off, SHOWN).lines[1][1].state == decide.CLEAR
    a = pipeline.settle(replace(b, printed_amounts=[total(0, 4, 1)]), k, off, ASKED)      # the sum agrees with this line in it: decided like any other, and still asked about
    assert a.lines[1][1].state == decide.CLEAR and a.account.places


V34 = ROOT / "v3data/challenge-development/images/v3d-034.png"


@pytest.mark.skipif(not V34.exists(), reason="the challenge pages are not here")
def test_page_v3d_034_an_upside_down_page_whose_four_rows_v3_hid():
    from aushank.backends import Replay
    from aushank.reader import Doc
    from v3 import pipeline as p3
    got = p3.read(Replay(None, ROOT / "v3data/recordings/challenge-development.jsonl", "replay"), Doc("v3d-034", V34, "challenge-development"))
    off = matcher("ZZ99999")
    old, new = p3.answer(got, off), pipeline.answer(got, off)
    assert old.account.state == v3.ACCOUNTED and not old.lines and len(old.not_on_paper) == 4
    assert len(new.lines) == 4 and new.account.state == v3.OPEN and new.account.count_page


def test_the_product_runs_the_rule_that_was_chosen():
    import scripts.v4.v4_dev as dev
    out = json.loads((ROOT / "results/v4/dev.json").read_text(encoding="utf-8"))
    assert pipeline.CHOSEN == dev.VARIANTS[out["chosen"]]
