"""Regression tests of the scoring chain, with small invented pages. Every test also feeds the faulty behaviour and shows that the check would see it.

Under test: scripts/v3/v3_on_bills.py and v3_as_shown.py (the path that scores V3 as shown, simple, the app and Patram alone), typists.py (agreement of two people), and scripts/audit/recompute.py.
``FROZEN FAULT`` marks a test that documents a known fault of a frozen file (docs/v3/V3_ERRATA.md): it passes as long as the fault is there, so nobody can forget it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace as Fake

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour"), str(ROOT / "scripts/audit")]

import recompute as mine                                                          # noqa: E402

from aushank.channel import Channel                                               # noqa: E402
from aushank.match import Policy                                                  # noqa: E402
from aushank.registry import Failed, Registry                                     # noqa: E402
from aushank.schema import BillReading, Cell, Line, ReadLine                      # noqa: E402

from aushank import mock                                                          # noqa: E402

PLAIN_PAIRS = mock.pairs
PLAIN_ONLY = BillReading.only                                                     # before any scorer replaces it
import v3_score as frozen                                                         # noqa: E402

FROZEN_POINTED, FROZEN_TAUS = frozen._pointed, dict(frozen.TAUS)
import v3_on_bills as bills                                                       # noqa: E402

BillReading.only, frozen._pointed, mock.pairs = PLAIN_ONLY, FROZEN_POINTED, PLAIN_PAIRS                    # the import changes both for the whole process: other tests want them as they were
BILL_TAUS = dict(frozen.TAUS)
frozen.TAUS.clear()
frozen.TAUS.update(FROZEN_TAUS)

TRUTH = [{"sno": 1, "product": "ALPHA TAB", "batch": "TST2301", "expiry": "04/27", "qty": 1, "amount": "10.00"},
         {"sno": 2, "product": "BETA SYRUP", "batch": "QRX5588", "expiry": "05/27", "qty": 2, "amount": "20.00"},
         {"sno": 3, "product": "GAMMA GEL", "batch": "MNK9914", "expiry": "06/27", "qty": 3, "amount": "30.00"}]
TOOLS = Registry([Failed("Other", "ZZZZ000001", "", "2020-01", list="state-2020-01")]), Channel(), Policy()


def look(row: dict, view: str) -> ReadLine:
    return ReadLine({k: Cell(None if row[k] is None else str(row[k]), "clear", -0.0001 if view == "f" else None) for k in ("sno", "product", "batch", "expiry", "qty", "amount")}, view)


def reading(rows=TRUTH, views="fo", totals=(60.0,)) -> BillReading:
    return BillReading("x-1", [Line(i, {v: look(r, v) for v in views}) for i, r in enumerate(rows)], printed_amounts=list(totals), rows_in_reply=len(rows))


def v3_says(b: BillReading, hide=(), places=(), count=False):
    """An answer of V3 as v3/pipeline.py builds it: objects of its own copy of the reading, some of them put aside."""
    from v3 import decide

    def answer(got, m):
        copy = got.reading.only("fo")
        shown = [ln for i, ln in enumerate(copy.lines) if i not in hide]
        return Fake(account=Fake(count_page=count, places=list(places), state="accounted_for"), not_on_paper=[ln for i, ln in enumerate(copy.lines) if i in hide],
                    lines=[(ln, decide.decide_line(decide.evidence(ln), m, decide.THRESHOLD, decide.V3)) for ln in shown])
    return answer


@pytest.fixture
def score(monkeypatch):
    """``one`` of a scorer on an invented reading, without pictures, recordings or models."""
    def run(b: BillReading, answer, which=bills, only=None, rows=TRUTH):
        monkeypatch.setattr(bills.mock, "pairs", bills.pairs if which is bills else PLAIN_PAIRS)      # each scorer with its own pairing, whatever another test file left behind
        monkeypatch.setattr(BillReading, "only", only or (bills.shown.only if which is bills else PLAIN_ONLY))
        monkeypatch.setattr(frozen, "_pointed", bills.shown.pointed if which is bills else FROZEN_POINTED)
        monkeypatch.setattr(frozen, "TAUS", dict(BILL_TAUS if which is bills else FROZEN_TAUS))
        monkeypatch.setattr(which.pipeline, "read", lambda box, doc: Fake(reading=b, thin=False, turned=False))
        monkeypatch.setattr(which.pipeline, "answer", answer)
        monkeypatch.setattr(which, "Replay", lambda *a: None)
        monkeypatch.setattr(which, "Reader", lambda *a: Fake(read=lambda docs: [b]))
        truth = {"lines": [dict(r) for r in rows], "group": "g", "family": "f"}
        doc = Fake(doc_id="x-1", source=None, truth=truth)
        if which is frozen:
            return frozen.one(doc, truth, Path("none"), "v3-x", "x", TOOLS)
        monkeypatch.setattr(bills, "is_thin", lambda d: False)
        monkeypatch.setattr(bills.v2, "read", lambda docs, tape, extra: (docs, [b], []))
        return bills.one(doc, Path("none"), TOOLS)
    return run


# ---- 1. rows that are hidden without a word -----------------------------------------------------------------------------------------
def test_a_row_that_v3_hides_is_a_slip(score):
    b = reading()
    assert score(b, v3_says(b))["V3"]["slips"] == 0                               # everything shown, every number right
    r = score(reading(), v3_says(b, hide={1}))
    assert (r["V3"]["slips"], r["V3"]["row_not_shown"]) == (1, 1)
    assert score(reading(), v3_says(b, hide={0, 1, 2}))["V3"]["slips"] == 3       # v3d-034: nothing is shown and nothing is asked


def test_the_repair_is_what_finds_it(score):
    """Fault fed: ``only`` gives a fresh copy each time, so the hidden line is not recognised."""
    b = reading()
    assert score(b, v3_says(b, hide={1}), only=PLAIN_ONLY)["V3"]["slips"] == 0


def test_FROZEN_FAULT_v3_score_does_not_see_hidden_rows(score):
    b = reading()
    r = score(b, v3_says(b, hide={0, 1, 2}), which=frozen)
    assert r["V3"]["slips"] == 0 and r["V3"]["row_not_shown"] == 0                # wrong: 3 rows are hidden. docs/v3/V3_ERRATA.md
    assert score(reading(), v3_says(b, hide={0, 1, 2}), which=frozen, only=bills.shown.only)["V3"]["slips"] == 3      # the frozen scorer with the repair of v3_as_shown.py


def test_a_question_about_the_hidden_row_is_no_slip_and_costs_a_look(score):
    b = reading()
    r = score(b, v3_says(b, hide={1}, places=[Fake(kind="line", line=1)]))
    assert (r["V3"]["slips"], r["V3"]["work"]) == (0, 1)


def shown(rows, state=mine.CLEAR, at=None) -> list[dict]:
    return [{**{k: r[k] for k in ("batch", "product", "expiry", "amount")}, "state": state, "need": None, "at": at[i] if at else None} for i, r in enumerate(rows)]


def test_second_scorer_on_hidden_rows():
    two = shown([TRUTH[0], TRUTH[2]], mine.STOP, at=[100, 300])
    assert mine.slipped(1, TRUTH, mine.Said(two))
    assert mine.slipped(1, TRUTH, mine.Said(two, count=True)) is None
    assert mine.slipped(1, TRUTH, mine.Said(two, places=[("spot", 200)])) is None
    assert mine.slipped(1, TRUTH, mine.Said(two, places=[("spot", 400)]))          # a question about another place of the page does not help this row
    asked = {k: TRUTH[1][k] for k in ("batch", "product", "expiry", "amount")}
    assert mine.slipped(1, TRUTH, mine.Said(two, places=[("line", asked)])) is None
    assert mine.slipped(0, TRUTH, mine.Said(shown(TRUTH), count=True))             # counting rows does not find a number that was cleared


# ---- 2. a whole table is missing -----------------------------------------------------------------------------------------------------
def test_an_empty_reading_is_no_clean_page(score):
    empty = reading(rows=[], totals=())
    r = score(empty, v3_says(empty, count=True))
    assert (r["simple"]["slips"], r["simple"]["work"], r["simple"]["page_to_count"]) == (0, 3, True)      # 0 rows and 0 rows are "the same number": the page must still be counted
    assert (r["app"]["work"], r["V3"]["work"]) == (3, 3)
    assert (r["patram"]["slips"], r["patram"]["row_not_shown"]) == (3, 3)          # one look alone says nothing about a missing row
    assert score(empty, v3_says(empty))["V3"]["slips"] == 3                        # fault fed: an empty answer that asks nothing


def test_second_scorer_on_a_missing_table():
    assert sum(bool(mine.slipped(i, TRUTH, mine.Said([]))) for i in range(3)) == 3
    assert mine.Said([], count=True).looks(3) == 3 and mine.Said([]).looks(3) == 0


# ---- 3. counting from 0 and from 1 ---------------------------------------------------------------------------------------------------
def dropped(monkeypatch, tmp_path, numbers) -> list[str]:
    """What v3_on_bills.py ``seen`` leaves of a bill whose second row is a doubled label."""
    (tmp_path / "results/rigour").mkdir(parents=True)
    (tmp_path / "results/v3").mkdir()
    (tmp_path / "results/rigour/method_rescore.json").write_text(json.dumps({"phantom_rows": {"x-1": numbers}}))
    got = []
    monkeypatch.setattr(bills, "ROOT", tmp_path)
    monkeypatch.setattr(bills, "tools", lambda: None)
    monkeypatch.setattr(bills.data, "load", lambda name, split, to: [Fake(doc_id="x-1", truth={"lines": [TRUTH[0], {**TRUTH[0], "product": "ALPHA AGAIN"}, TRUTH[1]]})] if split == "blind" else [])
    monkeypatch.setattr(bills, "one", lambda d, tape, t: got.append([x["product"] for x in d.truth["lines"]]) or None)
    monkeypatch.setattr(bills, "summary", lambda rows: {})
    monkeypatch.setattr(bills, "show", lambda r: None)
    bills.seen()
    return got[0]


def test_doubled_rows_are_counted_from_1(monkeypatch, tmp_path):
    assert dropped(monkeypatch, tmp_path, [2]) == ["ALPHA TAB", "BETA SYRUP"]


def test_counting_from_0_would_drop_a_real_row(monkeypatch, tmp_path):
    assert dropped(monkeypatch, tmp_path, [1]) == ["ALPHA AGAIN", "BETA SYRUP"]    # fault fed: the same row called 1, as a list from 0 would


@pytest.mark.skipif((ROOT / "results/public_filter.json").exists(), reason="some of the 13 rows stand on bills that are not in the public copy")
def test_the_13_dropped_rows_repeat_a_row_that_stays():
    twice = json.loads((ROOT / "results/rigour/method_rescore.json").read_text())["phantom_rows"]
    every = {r["doc_id"]: r["truth"]["lines"] for r in mine.jsonl("data/bills/manifest.jsonl")}
    kept = {p["id"]: p["rows"] for p in mine.pages("blind")}

    def like(x: dict, y: dict) -> bool:
        number = mine.alike(mine.batch(x.get("batch")) or "", mine.batch(y.get("batch")) or "-") > 0.85
        paid = mine.money(x.get("amount")) is not None and mine.money(x.get("amount")) == mine.money(y.get("amount"))
        month = mine.expiry(x.get("expiry")) is not None and mine.expiry(x.get("expiry")) == mine.expiry(y.get("expiry"))
        name = "deriphyllin" in str(x.get("product")).lower() and "deriphyllin" in str(y.get("product")).lower()      # one doubled row has a name only
        return number or paid or month or name

    def repeats(first: int) -> int:
        good = 0
        for bill, numbers in twice.items():
            out = [n - first for n in numbers]
            stay = [x for i, x in enumerate(every[bill]) if i not in out]
            good += sum(any(like(every[bill][i], y) for y in stay) for i in out if 0 <= i < len(every[bill]))
        return good
    assert sum(map(len, twice.values())) == 13
    assert sum(len(every[b]) - len(kept[b]) for b in twice) == 13
    assert repeats(1) == 13 > repeats(0)


# ---- 4. doubled labels ----------------------------------------------------------------------------------------------------------------
def test_a_doubled_label_is_counted_but_blames_nobody(score):
    b = reading()
    assert score(b, v3_says(b))["simple"]["slips"] == 0
    r = score(reading(), v3_says(b), rows=[*TRUTH, TRUTH[1]])                      # fault fed: a row stands twice in the labels. V1's scorer blamed the reader for it; now the flagged line of the same batch counts
    assert (r["simple"]["slips"], r["simple"]["row_not_shown"], r["recalls"], r["printed"]) == (0, 0, 4, 4)


def test_a_row_that_is_really_missing_is_still_a_slip(score):
    b = reading(TRUTH[:2])
    r = score(b, v3_says(b))
    assert r["simple"]["slips"] == r["patram"]["slips"] == 1


def test_a_line_without_a_number_points_to_no_other_row(score):
    """Row 3 is missing. Another line has the same amount and month and no number: it is flagged, but it does not send anybody to row 3."""
    other = {**TRUTH[0], "batch": None, "amount": TRUTH[2]["amount"], "expiry": TRUTH[2]["expiry"], "product": "SOMETHING ELSE", "sno": None}
    b = reading([TRUTH[0], TRUTH[1], other, {**other, "amount": "1.11", "expiry": None}])
    r = score(b, v3_says(b))
    assert r["simple"]["slips"] >= 0 and not bills.pointed_beside(b.only("fo"), bills.s.RULES[1], {"lines": [dict(x) for x in TRUTH]}, 2, -0.2224, TOOLS)


def test_one_shown_line_answers_for_one_printed_row():
    assert mine.pair([TRUTH[1], TRUTH[1]], shown([TRUTH[1]])) == {0: 0}


@pytest.mark.parametrize("name", ["blind", "tuning", "seen", "calibration", "development"])
def test_no_page_of_ours_holds_the_same_row_twice(name):
    if name in ("blind", "tuning") and (ROOT / "results/public_filter.json").exists():
        pytest.skip("real bills: not in the public copy")
    for p in mine.pages(name):
        rows = [(mine.batch(x["batch"]), mine.expiry(x["expiry"]), mine.money(x["amount"]), str(x["product"])) for x in p["rows"] if x["batch"]]
        assert len(rows) == len(set(rows)), p["id"]


# ---- 5. agreement that is too good ------------------------------------------------------------------------------------------------------
def typed(bill: str, *lines) -> dict:
    return {"id": bill, "other": None, "sec": 30, "lines": [list(x) for x in lines]}


def test_agreement_shows_the_bills_it_leaves_out():
    import typists
    a = {"1": typed("1", ("TST2301", "04/27", "10", 0)), "2": typed("2", ("QRX5588", "05/27", "20", 0), ("MNK9914", "06/27", "30", 0))}
    b = {"1": a["1"], "2": typed("2", ("QRX5588", "05/27", "20", 0))}
    r = typists.alike(a, b)
    assert (r["bills_typed_by_both"], r["same_number_of_lines"], r["bills_alike_in_all"]) == (2, 1, 1)
    assert r["batch_same"] == r["lines"] == 1                                      # 100 of 100 lines alike, although a row is missing on the other bill: this figure may only stand beside the two above


def test_a_number_that_cannot_be_used_is_not_agreement():
    """Two different entries without a digit both become "nothing", and nothing equals nothing. The third look is then never asked."""
    import v2_label_page
    a, b = ["ABCD", "04/27", "10", 0], ["WXYZ", "04/27", "10", 0]
    assert v2_label_page.clean(a)[0] is None and v2_label_page.same(a, b)          # DOCUMENTS A FAULT of v2_label_page.py: these two typed different things
    assert mine.agreement({"1": typed("1", a)}, {"1": typed("1", b)}, ("ann", "bob"))["same"] == 0


def test_copies_and_missing_pages_are_refused():
    a = {str(i): typed(str(i), (f"TST{i}", "04/27", "10", 0)) for i in range(8)}
    with pytest.raises(ValueError, match="same source"):
        mine.agreement(a, dict(a), ("ann", "bob"))
    with pytest.raises(ValueError, match="same source"):
        mine.agreement(a, {**a, "1": typed("1", ("X1", "", "", 0))}, ("ann", "ann"))
    with pytest.raises(ValueError, match="not compared"):
        mine.agreement(a, {k: v for k, v in a.items() if k != "3"}, ("ann", "bob"))


# ---- 6. a page that is left out ------------------------------------------------------------------------------------------------------------
def test_a_page_without_replies_is_named(monkeypatch, tmp_path):
    (tmp_path / "results/rigour").mkdir(parents=True)
    (tmp_path / "results/v3").mkdir()
    (tmp_path / "results/rigour/method_rescore.json").write_text('{"phantom_rows": {}}')
    monkeypatch.setattr(bills, "ROOT", tmp_path)
    monkeypatch.setattr(bills, "tools", lambda: None)
    monkeypatch.setattr(bills.data, "load", lambda name, split, to: [Fake(doc_id=f"x-{i}", truth={"lines": TRUTH}) for i in range(3)] if split == "blind" else [])
    monkeypatch.setattr(bills, "one", lambda d, tape, t: None if d.doc_id == "x-1" else {"page": d.doc_id, **{z: None for z in ("patram", "simple", "app", "V3", "careful")}})
    monkeypatch.setattr(bills, "summary", lambda rows: {"bills": len(rows)})
    monkeypatch.setattr(bills, "show", lambda r: None)
    bills.seen()
    out = json.loads((tmp_path / "results/v3/v3_on_seen_bills.json").read_text())["blind, each line once"]
    assert out["bills"] + len(out["left_out"]) == 3 and out["left_out"] == ["x-1"]


COPY = (ROOT / "results/public_filter.json").exists()                              # the public copy holds only the real bills that passed the privacy check


@pytest.mark.parametrize(("name", "pages", "rows"), [("blind", 68, 164), ("tuning", 64, 163), ("seen", 100, 1114), ("calibration", 60, 549), ("development", 60, 324)])
def test_every_page_of_a_set_is_there(name, pages, rows):
    if COPY and name in ("blind", "tuning"):
        pytest.skip("some of these bills are not in the public copy")
    p = mine.pages(name)
    assert (len(p), sum(len(x["rows"]) for x in p)) == (pages, rows)


@pytest.mark.parametrize("name", ["blind", "tuning", "seen", "calibration", "development"])
def test_the_second_scorer_names_what_it_left_out(name):
    if COPY and name in ("blind", "tuning"):
        pytest.skip("some of these bills are not in the public copy")
    f = ROOT / f"results/audit/recompute_{name}.json"
    if not f.exists():
        pytest.skip("not computed yet")
    r = json.loads(f.read_text())
    have = {p["id"] for p in mine.pages(name)}
    assert {x["page"] for x in r["pages"]} == have
    for s, t in r["total"].items():
        assert t["pages"] + len(r["left_out"].get(s, {})) == len(have), s


# ---- 7. a row is shown under a wrong number, and the person is sent there all the same -----------------------------------------------------
def test_a_flagged_row_with_a_wrong_number_on_the_screen(score):
    """Two bills of the first evaluation. The two readers differ, the screen shows Patram's wrong number, OCR's right one raises the alarm. The person gets there."""
    wrong = {**TRUTH[1], "batch": "8A0K77", "amount": "21.40"}
    b = reading([TRUTH[0], TRUTH[1], TRUTH[2]], totals=(61.4,))
    b.lines[1].views["f"] = look(wrong, "f")
    b.lines[1].views["o"] = look({**TRUTH[1], "amount": "21.40"}, "o")
    r = score(b, v3_says(b), rows=[{**x, "product": None, "sno": None, "qty": None} for x in TRUTH])      # labels as V2 has them: number, expiry, amount
    assert (r["simple"]["slips"], r["simple"]["row_not_shown"]) == (0, 0)          # V1's pairing (mock.pairs) counted it as not shown and as a slip. Repaired in v3_on_bills.py after the audit
    assert mine.pair(TRUTH, shown([TRUTH[0], wrong, TRUTH[2]])) == {0: 0, 1: 1, 2: 2}      # with the product and the month the row is found again
