"""Red team, third round, the rest: ways to a false "No match", and switches that change a run without a trace. All failed at commit 1bae469.

Replies are hand-made; batch numbers on the lists are the real, public ones; every other number is invented."""
import json
import sys
from pathlib import Path

import pytest
from PIL import Image
from test_redteam import EXPIRY, LISTED, Fake, _app, _bill, _reply, _row, m                      # noqa: F401

from aushank import check, codes, complete
from aushank.backends.openai_http import OpenAIBackend
from aushank.reader import Config, Doc, Reader
from aushank.schema import BillReading, Cell, Completion, Line, ReadLine, Token

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


@pytest.mark.parametrize("exp", [EXPIRY, None])
@pytest.mark.parametrize("cell", ["{} 04-27", "{}-04/27", "{} 04-2027", "{} CIPLA", "{} SUN", "SUN {}", "{} 10S", "{} TAB", "{} 3004", "{} 12", "{} 5%", "LOT-{}", "LOT{}", "B.No{}", "BATCH-{}", "BN {}"])
def test_something_beside_a_listed_number_never_clears_it(m, cell, exp):                          # noqa: F811
    assert _app(m, _reply(_bill(cell.format(LISTED), exp)))[1].lines[0].status != "no_match"


def test_one_batch_number_on_two_strengths_of_a_brand_is_noticed(m):                             # noqa: F811
    rows = [_row(1, "CROCIN 650 TAB", "QK73911", "04/28"), _row(2, "CROCIN 500 TAB", "QK73911", "04/28"), _row(3, "CEFIXIME 200", "ZZ90817", "06/28")]
    assert _app(m, _reply(rows))[1].status != "no_match"
    assert codes.strength("CROCIN 650 TAB 15'S") == codes.strength("CROCIN 650 10TAB") == "650"      # a pack size is no strength


def test_rows_of_print_far_above_the_lines_overrule_a_sum():
    lines = [Line(i, {"f": ReadLine({"batch": Cell(f"QK7391{i}"), "amount": Cell("100.00"), "sno": Cell(str(i + 1))}, "f")}) for i in range(3)]
    assert not complete.assess(BillReading("two bills", lines, printed_amounts=[300.0], counted_rows=9, rows_in_reply=3)).proven
    assert complete.assess(BillReading("a remark under each line", lines, printed_amounts=[300.0], counted_rows=6, rows_in_reply=3)).proven


@pytest.mark.parametrize("cell, month", [("08/31/2027", "2027-08"), ("31/08/2027", "2027-08"), ("01/08/2027", "2027-08"), ("08/01/2027", None), ("08\u201327", "2027-08"), ("08 /27", "2027-08"), ("03/23 05/25", "2025-05")])
def test_an_expiry_with_the_month_first(cell, month):
    assert codes.expiry(cell) == month


@pytest.mark.parametrize("code, other", [("687", "2027-09"), ("4660", "2030-02"), ("5051", "2027-01")])
def test_a_listed_number_read_right_is_never_cleared_however_short(m, code, other):              # noqa: F811
    assert any(r.code == code and r.expiry == other for r in m.reg.rows)

    class Spells(Fake):
        """The spelled look confirms what the page look read."""
        def run(self, reqs):
            t = " ".join(code)
            c = Completion(t, [Token(x, -0.0005) for x in t])
            return [c if r.meta["view"] == "p0" else o for r, o in zip(reqs, super().run(reqs))]
    b = Reader(Spells(_reply(_bill(code, "03/29", product="AMOXICLAV"))), Config()).read([Doc("x", Image.new("RGB", (400, 400), "white"), "t")], None)[0]
    assert check.check(b, m).lines[0].status != "no_match"


def test_a_leftover_revision_does_not_make_a_foreign_server_ours(monkeypatch):
    monkeypatch.setenv("PATRAM_BASE_URL", "https://private-team-address.example/v1")
    monkeypatch.setenv("PATRAM_API_KEY", "not-a-real-key-000")
    monkeypatch.setenv("PATRAM_REVISION", "02bef1f")
    b = OpenAIBackend()
    assert b.hosted and b.limit and "private-team-address" not in b.safe("no answer from https://private-team-address.example/v1")


def test_leftover_switches_change_nothing(monkeypatch):
    monkeypatch.setenv("AUSHANK_LAYOUT", "markdown")
    monkeypatch.setenv("AUSHANK_MAX_CROPS", "48")
    c = Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8")))
    assert (c.layout, c.max_crops) == ("json", 0)


def test_the_privacy_scan_knows_the_other_forms(monkeypatch, tmp_path):
    import private_scan
    monkeypatch.setattr(private_scan, "ROOT", tmp_path)
    (tmp_path / "results").mkdir()
    for k, text in enumerate(("98765-43210", "0731-4041234", "someone@example.com", "shop@okaxis", "D.L. No: 20B/123456", "27 ABCPE" + " 1234 F 1 Z 5")):
        (tmp_path / f"results/{k}.json").write_text(json.dumps({"text": text}), encoding="utf-8")
        assert private_scan.check([f"results/{k}.json"]), text


@pytest.mark.parametrize("cell", ["1#10", "1\u00d710", "1x10", "10 TAB", "100 ML", "1 X 100ML", "500MG"])
def test_a_pack_size_in_the_batch_column_is_no_batch_number(cell):
    """The real Patram gave 1#10 for the batch on a tuning bill. As '110' it matches nothing, and a failed batch would have been cleared."""
    assert codes.batch(cell) is None and codes.batches(cell) == []
    assert codes.batch("QXLAN52") == "QXLAN52" and codes.batch("L#1204") == "L1204" and codes.batch("ML100") == "ML100"


def _sum_bill(snos, amounts, counted, total, printed_count=None):
    lines = [Line(k, {"f": ReadLine({"sno": Cell(s), "product": Cell(f"MED {k}"), "batch": Cell(f"AB12{k}"), "amount": Cell(f"{a:.2f}")}, "f")}) for k, (s, a) in enumerate(zip(snos, amounts))]
    b = BillReading("x", lines, rows_in_reply=len(lines))
    b.printed_amounts, b.counted_rows, b.printed_count = [total], counted, printed_count
    return complete.assess(b).proven


def test_a_column_that_is_no_serial_number_does_not_send_a_whole_bill_to_a_person():
    """Seen on eight real tuning bills: quantities or rack numbers in the first column. Only the separate count of printed rows may outweigh them."""
    for snos in (["3", "3", "3"], ["1", "9", "10"], ["2", "30", "10"]):
        assert _sum_bill(snos, [10, 20, 30], 3, 60)
        assert not _sum_bill(snos, [10, 20, 30], 4, 60)               # one more row of print was seen: a free line may be missing
        assert not _sum_bill(snos, [10, 20, 30], None, 60)                                            # nobody counted
    assert not _sum_bill(["1", "2", "4"], [10, 20, 30], 3, 60)                                       # this is a series, and 3 is missing
    assert not _sum_bill(["1", "2", "3"], [10, 20, 30], 3, 60, printed_count=4)


def test_one_line_and_its_total_rounded_to_a_rupee():
    assert _sum_bill([None], [1324.92], 1, 1325.0)
    assert not _sum_bill([None], [1324.92], 2, 1325.0) and not _sum_bill([None], [1324.92], None, 1325.0) and not _sum_bill([None], [1324.92], 1, 1326.0)


def test_one_printed_row_does_not_become_two_lines():
    """A tuning bill: the strip gave the tax code for the batch, so OCR's reading of the same row was added as a line of its own."""
    f = ReadLine({"sno": Cell(None), "product": Cell("TESTAMOL-XT TAB"), "batch": Cell("QX22-2065"), "expiry": Cell("08/24"), "amount": Cell("776.12")}, "f")
    s = ReadLine({**f.cells, "batch": Cell("30049099")}, "s0")
    o = ReadLine({"product": Cell(None), "batch": Cell("QX22-2065"), "expiry": Cell("08/24"), "amount": Cell("776.12")}, "o", band=(31, 57))
    r = Reader(None, Config())
    assert len(r._add_witness([Line(0, {"s0": s, "f": f})], [o])) == 1
    other = ReadLine({**o.cells, "amount": Cell("12.00")}, "o", band=(60, 80))
    assert len(r._add_witness([Line(0, {"s0": s, "f": f})], [other])) == 2                          # the same batch at another price is another line
    assert codes.batch("21/10/22") is None


def test_what_can_be_a_series_stays_evidence_although_the_rows_were_counted():
    """Red team round 4: the count is made inside the table that Patram pointed at. One wrong box hides a free first line from the strips and from the count."""
    for snos in (["2", "3", "4"], ["2", "3", "6"], ["2", "4", "5"], [None, "2", "4"], ["1", "2", "9"]):
        assert not _sum_bill(snos, [10, 20, 30], 3, 60), snos


def test_two_bills_on_one_photo_are_not_excused_by_the_item_count_of_one():
    assert not _sum_bill(["1", "2", "3"], [100, 100, 100], 9, 300, printed_count=3)
    assert _sum_bill(["1", "2", "3"], [100, 100, 100], 3, 300, printed_count=3)


def _one_cell(m, cell, **others):
    views = {"f": ReadLine({"product": Cell("CROCIN 650"), "batch": Cell(cell), "expiry": Cell("04/27")}, "f")}
    views.update({k: ReadLine({"batch": Cell(None, "unreadable")}, k) for k in others.get("declined", ())})
    return check.line_decision(Line(0, views), m).status


@pytest.mark.parametrize("cell", ["XQ77120 SUN", "XQ77 120I", "XQ77120-04/27"])
def test_pieces_of_one_cell_are_one_look(m, cell):
    """Two looks declined; one reading with a blank in it had counted as two, and the line was cleared."""
    assert _one_cell(m, cell, declined=("s0", "p0")) != "no_match"


@pytest.mark.parametrize("cell", ["{}/CIPLA", "CIPLA/{}", "{}-CIPLA", "3004/{}", "{}/04/27", "{}(04/27)", "{}-0427", "{}-APR27", "{}/10S", "BT.NO.{}"])
def test_a_listed_number_with_a_neighbour_behind_a_sign_is_not_cleared(m, cell):
    assert _one_cell(m, cell.format(LISTED)) != "no_match"


def test_a_row_of_ocr_does_not_vanish_as_the_twin_of_a_line_that_has_its_own():
    f = ReadLine({"product": Cell("CROCIN 650 TAB"), "batch": Cell("QK73911"), "amount": Cell("100.00")}, "f")
    o = [ReadLine({"product": Cell(n), "batch": Cell("QK73911"), "expiry": Cell("04/27"), "amount": Cell("100.00")}, "o", band=(20 * k, 20 * k + 10)) for k, n in enumerate(("CR0C1N", "CROCIN 650 TAB"))]
    for rows in (o, o[::-1]):
        assert len(Reader(None, Config())._add_witness([Line(0, {"f": f})], rows)) == 2


def test_the_page_look_is_believed_first_and_the_question_about_a_line_keeps_its_words():
    ln = Line(0, {"s0": ReadLine({"qty": Cell("438"), "product": Cell("STRIP")}, "s0"), "f": ReadLine({"qty": Cell("12"), "product": Cell("PAGE")}, "f")})
    assert ln.best("qty") == "12" and ln.best("product", order="spof") == "STRIP"


def _ghost_bill(price, counted, spelled=None, printed=300.0, listed_o=False):
    f = [ReadLine({"sno": Cell(str(k + 1)), "product": Cell(f"MED {k}"), "batch": Cell(f"QK7391{k}"), "expiry": Cell("04/27"), "amount": Cell("100.00")}, "f") for k in range(3)]
    lines = [Line(k, {"f": x, **({"o": ReadLine(dict(x.cells), "o")} if k != 1 or listed_o else {})}) for k, x in enumerate(f)]
    ghost = Line(2, {"o": ReadLine({"batch": Cell(LISTED), "expiry": Cell("04/27"), "amount": Cell(price)}, "o")})
    if spelled:
        ghost.views["p2"] = ReadLine({"batch": Cell(spelled)}, "p2")
    b = BillReading("x", [*lines[:2], ghost, lines[2]], rows_in_reply=3)
    b.printed_amounts, b.counted_rows = [printed], counted
    Reader._drop_ghosts(b)
    assert [x.index for x in b.lines] == list(range(len(b.lines)))
    return len(b.lines)


def test_a_row_that_only_ocr_cut_differently_goes_but_a_row_that_may_be_a_line_stays():
    assert _ghost_bill("100.00", 3) == 3                                          # Patram's lines are the whole sum and all the printed rows
    assert _ghost_bill("0.00", 3) == 4 and _ghost_bill(None, 3) == 4              # a free line changes no sum: it stays
    assert _ghost_bill("100.00", 4) == 4 and _ghost_bill("100.00", None) == 4     # one more printed row was counted, or nobody counted
    assert _ghost_bill("100.00", 4, printed=400.0) == 4                           # the total wants this line
    assert _ghost_bill("100.00", 4, spelled="QK73911", printed=400.0) == 3        # Patram read the neighbour's number in this very row, and the neighbour has no row of OCR
    assert _ghost_bill("100.00", 4, spelled="QK73911", printed=400.0, listed_o=True) == 4
    assert _ghost_bill("0.00", 4, spelled="QK73911") == 4
