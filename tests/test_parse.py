import json
import math
import re
import time

import pytest

from aushank import parse, prompts
from aushank.schema import FIELDS, Completion, Token


def test_rows_with_fences_marks_and_unclear_list():
    t = '```json\n{"lines": [{"sno": "1", "product": "DOLO", "batch": "EE26A005", "expiry": "12/27", "qty": 10, "amount": "1,200.50"}, {"sno": 2, "product": "X", "batch": "<partial_blur>BT60S</partial_blur>", "expiry": null, "qty": "5+1", "amount": 20}], "unclear": [1]}\n```'
    ls, notes = parse.lines(Completion(t), "f")
    assert [x.get("batch") for x in ls] == ["EE26A005", "BT60S"] and not notes
    assert ls[0].cells["batch"].mark == "doubt" and ls[1].cells["batch"].mark == "doubt" and ls[1].get("expiry") is None


def test_cut_off_reply_keeps_complete_rows():
    t = '{"lines": [{"sno": "1", "product": "A", "batch": "B1", "expiry": "1/27", "qty": 1}, {"sno": "2", "product": "B", "bat'
    ls, notes = parse.lines(Completion(t, truncated=True), "s0")
    assert len(ls) == 1 and "cut off" in notes[0]


def test_looping_reply_is_cut():
    row = '{"sno": "3", "product": "A", "batch": "B1", "expiry": "1/27", "qty": 1}'
    ls, notes = parse.lines(Completion('{"lines": [' + ", ".join([row] * 9) + "]}"), "f")
    assert len(ls) == 2 and any("repeated" in n for n in notes)


def test_illegible_and_null_are_not_values():
    t = '{"lines": [{"sno": 1, "product": "A", "batch": "<illegible_complete></illegible_complete>", "expiry": "n/a", "qty": 1}]}'
    c = parse.lines(Completion(t), "f")[0][0].cells
    assert c["batch"].value is None and c["batch"].mark == "unreadable" and c["expiry"].value is None


def test_probability_lands_on_the_right_characters():
    parts = [('{"lines": [{"sno": "1", "product": "A", "batch": "', -.001), ("EE", -.01), ("26", -.02), ("A0", -1.6), ("05", -.01), ('", "expiry": "12/27", "qty": 1}]}', -.001)]
    c = Completion("".join(p for p, _ in parts), [Token(p, lp) for p, lp in parts])
    cell = parse.lines(c, "f")[0][0].cells["batch"]
    assert cell.logprob == -1.6 and len(cell.char_doubt) == 8
    assert cell.char_doubt[4] > 0.7 and cell.char_doubt[0] < 0.05
    r = parse.readings(cell, "f")[0]
    assert r.text == "EE26A005" and r.doubt[5] > 0.7


def test_spelled_code_keeps_alternatives():
    c = Completion("E 8", [Token("E", -.01), Token(" 8", -.7, [(" 8", -.7), (" B", -.8)])])
    cell = parse.spelled(c)
    assert cell.value == "E8" and math.isclose(cell.alternatives[1]["B"], math.exp(-.8))
    assert parse.spelled(Completion("null")).value is None
    assert parse.spelled(Completion("The batch number is not printed on this row of the page.")).mark == "unreadable"


def test_boxes_and_totals_survive_odd_replies():
    assert parse.boxes(Completion("sorry"))["rows"] is None
    w = parse.boxes(Completion('{"document": "medicine purchase bill", "headings": {"bbox": [10, 300, 990, 330]}, "rows": {"bbox": [10, 330, 990, 600]}, "has_batch_column": true}'))
    assert w["rows"] == (0.01, 0.33, 0.99, 0.6) and w["has_batch_column"]
    assert parse.boxes(Completion('{"rows": {"bbox": [900, 330, 10, 600]}}'))["rows"] is None
    assert parse.totals(Completion('{"item_count":"5","amounts":[{"gross": "1,553.18"},582.29,null,"Rs 620.00"]}')) == (5, [1553.18], [], [])  # small numbers without words are not totals
    n, bill, rates, loose = parse.totals(Completion('{"item_count": null, "amounts": [{"label": "SUB TOTAL", "amount": 1000.0}, {"label": "SGST PAYBLE", "amount": 25}, {"label": "GST 5.00", "amount": 900},'
                                             '{"label": "GRAND TOTAL", "amount": "1,050.00"}], "tax_rows": [{"label": "GST 18%", "amount": 100}]}'))
    assert (n, bill, rates, loose) == (None, [1000.0, 1050.0], [900.0, 100.0], [])
    assert parse.totals(Completion('{"amounts": [1050, 1000, 900, 50]}'))[1:] == ([], [], [1050.0, 1000.0, 900.0])
    assert parse.totals(Completion('{"amounts": {"Gross": 200, "Discount": 20, "Net": 180}}'))[1] == [200.0, 180.0]
    assert parse.totals(Completion('{"amounts": [{"label": "TOTAL", "amount": "60.000"}, {"label": "CASH", "amount": "100.000"}]}'), "receipt")[1] == [60000.0]
    assert [parse.whole(x) for x in ("60.000", "60,000", 60.0, "Rp 25.000", "1.234.000", "-60.000", None)] == [60000, 60000, 60000, 25000, 1234000, -60000, None]


@pytest.mark.parametrize("cell", ["[illegible]", "not readable", "Not Legible", "not clear", "unknown", "N.A.", "Not Available", "XXXX", "-do-", "ditto", "same as above", "—",
                                  "112.50", "03/27", "30049099", None, "", ["N.A."]])
def test_words_that_mean_nothing_was_read_never_pass_as_a_batch_number(cell):
    """Otherwise the code matches nothing on the list and the line is cleared: the most dangerous mistake there is."""
    from aushank.check import line_decision
    from aushank.match import Matcher
    from aushank.registry import Failed, Registry
    from aushank.schema import Line
    m = Matcher(Registry([Failed("X", "EE26A005", "", "2027-12")]))
    r = parse.lines(Completion(json.dumps({"lines": [{"sno": 1, "product": "DOLO 650", "batch": cell, "expiry": "12/27"}]})), "f")[0]
    d = line_decision(Line(0, {"f": r[0]}), m)
    assert d.status == "check" and d.always


@pytest.mark.parametrize("cell", ["WP260236016 / AB12345", "WP260236016, AB12345", "WP260236016\nAB12345", "WP260236016<br>AB12345", "WP260236016 AB12345", ["WP260236016", "AB12345"]])
def test_two_batch_numbers_in_one_cell_are_both_checked(cell):
    from aushank.check import line_decision
    from aushank.match import Matcher
    from aushank.registry import Failed, Registry
    from aushank.schema import Line
    r = parse.lines(Completion(json.dumps({"lines": [{"product": "DOLO 650", "batch": cell, "expiry": "12/27"}]})), "f")[0]
    for listed in ("WP260236016", "AB12345"):
        assert line_decision(Line(0, {"f": r[0]}), Matcher(Registry([Failed("X", listed, "", "2027-12")]))).status in ("check", "stop"), (cell, listed)


def test_one_batch_number_with_strokes_or_a_blank_stays_one():
    """Strokes never cut a number. Around a blank the joined number stays, and since red team round 3 (26 December) a piece of four or more characters is compared as well:
    "MFR 0147" may be a maker beside a short number, and 207 listed numbers are shorter than five characters. The price: 16 of 174 tuning lines go to a person, 14 before."""
    from aushank import codes
    for raw, want in {"CT/25/663": ["CT25663"], "GTH 0147 A": ["0147", "GTH0147A"], "MC 26003": ["26003", "MC26003"], "PSV-02/26": ["PSV0226"], "B.No. EE26A005": ["EE26A005"]}.items():
        assert codes.batches(raw) == want


ROWS = [{"sno": str(k), "product": f"MED {k}", "batch": f"AB{k}1234", "expiry": "12/27", "qty": "10", "amount": "120.50"} for k in range(1, 7)]


@pytest.mark.parametrize("name, find, put", [("inch mark", '"MED 3"', '"NEEDLE 1.5" 24G"'), ("zeros in front", '"AB31234"', "00123"), ("comma in a number", '"120.50"', "1,240.50"),
                                             ("raw line break", "MED 3", "MED\n3"), ("comma before the end", '"120.50"}', '"120.50",}')])
def test_one_broken_value_does_not_cost_a_row(name, find, put):
    for text in (json.dumps({"lines": ROWS}), json.dumps({"lines": ROWS}, indent=1), "Here is the table:\n```json\n" + json.dumps({"lines": ROWS}) + "\n```"):
        got, notes = parse.lines(Completion(text.replace(find, put, 3).replace(put + '", "batch"', put + '", "batch"')), "f")
        assert len(got) == 6 and [r.get("batch") for r in got][3:] == ["AB41234", "AB51234", "AB61234"] and not notes, (name, len(got), notes)


def test_a_reply_that_is_cut_off_gives_no_half_batch_number():
    text = json.dumps({"lines": ROWS})
    for cut in range(text.index("AB61234") - 30, text.index("AB61234") + 20):
        got, notes = parse.lines(Completion(text[:cut], truncated=True), "f")
        assert [r.get("batch") for r in got] == [f"AB{k}1234" for k in range(1, 6)] and notes == ["f: the reply was cut off"]


def test_plain_tables_are_read_and_useless_replies_are_noted():
    head = "| S.No | Product Name | Batch No. | Exp. | Qty | Amount |\n|---|---|---|---|---|---|\n"
    md = head + "".join("| " + " | ".join(r.values()) + " |\n" for r in ROWS)
    html = "<table><tr><th>S.No</th><th>Product Name</th><th>Batch No.</th><th>Exp.</th><th>Qty</th><th>Amount</th></tr>" + "".join(
        "<tr>" + "".join(f"<td>{v}</td>" for v in r.values()) + "</tr>" for r in ROWS) + "</table>"
    for text in (md, "Sure.\n\n" + md + "\nTotal: 723.00", html):
        got, notes = parse.lines(Completion(text), "f")
        assert [{k: r.get(k) for k in ROWS[0]} for r in got] == ROWS and not notes
    for text in ("", "I'm sorry, I cannot read this image.", "null", "{}"):
        assert parse.lines(Completion(text), "f") == ([], ["f: the reply held no table"])
    assert parse.lines(Completion('{"lines": []}'), "f") == ([], [])                                                     # an empty page, said properly


def test_odd_shapes_in_a_reply_do_not_stop_a_run():
    row = {"sno": 1, "product": {"value": "DOLO", "confidence": 0.9}, "batch": {"value": "AB1234", "confidence": 0.8}, "expiry": ["12/27"], "qty": 3, "amount": 12.5}
    for unclear in (3, "1", None, {"a": 1}, [1]):
        got, _ = parse.lines(Completion(json.dumps({"supplier": {"name": "ABC"}, "name": "ABC Pharma", "lines": [row], "unclear": unclear})), "fd")
        assert [got[0].get(k) for k in ("product", "batch", "expiry", "qty", "amount")] == ["DOLO", "AB1234", "12/27", "3", "12.5"]
    for text in ('{"amounts": 3}', '{"amounts": {"net": null}}', '{"amounts": [null, [1]], "item_count": {"a": 2}, "tax_rows": "x"}', "[]", "null", ""):
        parse.totals(Completion(text))
        parse.boxes(Completion(text))


def test_a_spelled_answer_inside_a_sentence():
    for text, want in {"E E 2 6 A 0 0 5": "EE26A005", "The batch number is E E 2 6 A 0 0 5": "EE26A005", "The batch number is EE26A005.": "EE26A005", "MC 26003": "MC26003",
                       "The batch number cannot be read": None, "N/A": None, "null": None}.items():
        assert parse.spelled(Completion(text)).value == want, text


def test_a_tax_code_in_the_batch_column_is_not_a_batch_number():
    row = lambda p, b: {"product": p, "batch": b, "expiry": "12/27"}                                                                 # noqa: E731
    got, _ = parse.lines(Completion(json.dumps({"lines": [row("DOLO", "3004"), row("AZEE", "3004"), row("PAN", "EE26A005")]})), "f")
    assert [r.get("batch") for r in got] == [None, None, "EE26A005"] and got[0].cells["batch"].mark == "unreadable"
    got, _ = parse.lines(Completion(json.dumps({"lines": [row("DOLO", "3305"), row("AZEE", "AB1234")]})), "f")
    assert got[0].get("batch") == "3305"                                                                                # one line alone may really carry it: 3305 is on an official list


TABLE = [{"sno": "1", "product": "DOLO 650 TAB", "batch": "DL2201", "expiry": "09/27", "qty": "10", "amount": "280.00"},
        {"sno": "2", "product": "PAN 40", "batch": "PN-118A", "expiry": "11/26", "qty": "5", "amount": "495.50"}]


def _described(row):
    """Patram sometimes copies our description into the key. Seen in replies that another entrant recorded."""
    said = dict(re.findall(r"(sno|product|batch|expiry|qty|amount) \(([^)]*)\)", prompts.table()))
    assert set(said) == set(FIELDS)
    return {f"{k} ({said[k]})": v for k, v in row.items()}


@pytest.mark.parametrize("reply", [
    json.dumps({"lines": [_described(r) for r in TABLE]}),
    json.dumps({"lines": None}) + "\n\n" + json.dumps(TABLE),                              # the object is closed and the rows follow as a second list
    json.dumps({"lines": []})[:-1] + ', "unclear": []}' + "\n\n" + json.dumps([_described(r) for r in TABLE]),
    '{"supplier": {"value": "A B Distributors", "bbox": [40, 40, 400, 65]}}, "lines": ' + json.dumps(TABLE) + "}",      # closed one bracket too early
    json.dumps(TABLE),
    json.dumps({"lines": {k: [r[k] for r in TABLE] for k in FIELDS}}),                      # column by column
    json.dumps({"lines": [{"#": r["sno"], "Product Name": r["product"], "Batch No.": r["batch"], "Exp. (MM/YY)": r["expiry"], "Qty": r["qty"], "Qty (free)": "1", "Amount": r["amount"]} for r in TABLE]}),
])
def test_the_shapes_that_patram_gives_a_table_lose_no_row(reply):
    ls, notes = parse.lines(Completion(reply), "f")
    assert [[x.get(k) for k in FIELDS] for x in ls] == [list(r.values()) for r in TABLE] and not notes


def test_rows_that_cannot_be_read_are_never_taken_for_an_empty_table():
    assert parse.trouble(Completion('{"lines": []}')) is None
    for t in ('{"lines": [["1", "DOLO 650", "DL2201"], ["2", "PAN 40", "PN-118A"]]}', '{"lines": ["1 DOLO 650 DL2201"]}', '{"lines": null}'):
        ls, notes = parse.lines(Completion(t), "f")
        assert not ls and (parse.NO_TABLE in notes[0] or "could not be read" in notes[0])
    ls, notes = parse.lines(Completion('{"lines": []}\n\n1 | DOLO 650 | DL2201'), "f")
    assert not ls and parse.NO_TABLE in notes[0]


def test_descriptions_in_the_keys_do_not_hide_the_position_of_the_table_or_its_totals():
    w = parse.boxes(Completion('{"document (one of: medicine purchase bill, other)": "medicine purchase bill", "rows (all medicine rows together)": {"bbox": [10, 330, 990, 600]}, "has_batch_column (true or false)": true}'))
    assert w["rows"] == (0.01, 0.33, 0.99, 0.6) and w["document"] == "medicine purchase bill" and w["has_batch_column"] is True
    n, bill, _, _ = parse.totals(Completion('{"item_count (the number of products)": 5, "amounts (a list)": [{"label (words)": "GRAND TOTAL", "amount (as printed)": "1,050.00"}]}'))
    assert n == 5 and bill == [1050.0]


def test_a_reply_that_runs_away_is_read_in_a_moment():
    """Patram can print blanks or open brackets until it runs out of room. One careless pattern needed minutes for 3,000 blanks."""
    row = json.dumps(TABLE[0])
    start = time.perf_counter()
    for tail in (' "batch": ' + " " * 20000, ' "batch": "PN-118A", "amount": 280.00' + " " * 20000, ' "batch": "PN-118A"' + "\n" * 20000, ' "batch": null' + " " * 20000):
        ls, notes = parse.lines(Completion('{"lines": [' + row + ', {"sno": "2",' + tail, truncated=True), "f")
        assert [x.get("batch") for x in ls] == ["DL2201"] and "cut off" in notes[0]
    for text in ('{"lines": ' + "[" * 4000 + "]" * 4000 + "}", '{"a": ' * 1500, '{"lines": [{"product": "A", "batch": ' + "[" * 900 + '"AB1234"' + "]" * 900 + "}]}"):
        assert not any(x.get("batch") for x in parse.lines(Completion(text), "f")[0])
    assert time.perf_counter() - start < 5


def _batches(text, **kw):
    ls, notes = parse.lines(Completion(text, **kw), "f")
    return [x.get("batch") for x in ls], [x.cells["batch"].mark for x in ls], notes


@pytest.mark.parametrize("cell, value, mark", [
    ('"DL2201 [unclear]"', "DL2201", "doubt"), ('"DL2201 (partially blurred)"', "DL2201", "doubt"), ('"<blur>DL2201</blur>"', "DL2201", "doubt"), ('"DL2201 (?)"', "DL2201", "doubt"),
    ('"<partial_blur>DL2201</partial_blur"', None, "unreadable"), ('"DL2201 expiry 12/27"', None, "unreadable"), ('"<illegible_partial>DL22</illegible_partial>"', None, "unreadable"),
    ('"(N)25567"', "(N)25567", "clear"), ('24E012', "24E012", "clear"), ('00123', "00123", "clear")])
def test_nothing_is_glued_to_a_batch_number(cell, value, mark):
    """'DL2201 [unclear]' read as DL2201UNCLEAR matches nothing, and a failed batch would be cleared."""
    got, marks, _ = _batches('{"lines": [' + json.dumps(TABLE[1]) + ', {"sno": "2", "product": "X", "batch": ' + cell + ', "expiry": "12/27"}]}')
    assert got[1] == value and marks[1] == mark


def test_a_missing_comma_quotation_mark_or_bracket_costs_no_batch_number():
    row = json.dumps(TABLE[0])
    want = ["PN-118A", "DL2201"]
    first = json.dumps(TABLE[1])
    for broken in (row.replace('"DL2201", ', '"DL2201" '), row.replace('{"sno"', '{sno"'), row.replace('"10", "amount"', '"10" "amount"'), row.replace('"09/27", ', '"09/27"\n')):
        got, _, notes = _batches('{"lines": [' + first + ", " + broken + "]}")
        assert got == want and not notes, broken


def test_two_batch_numbers_in_one_row_are_both_kept():
    for pair in ('"batch_1": "EE26A005", "batch_2": "ZQW88123"', '"batch": "EE26A005", "batch": "ZQW88123"', '"Batch (as printed)": "EE26A005", "Batch (second)": "ZQW88123"'):
        got, _, notes = _batches('{"lines": [{"sno": "1", "product": "X", ' + pair + ', "expiry": "12/27"}]}')
        assert got == ["EE26A005 / ZQW88123"] and not notes
        assert {r.text for r in parse.readings(parse.Cell(got[0]), "f")} >= {"EE26A005", "ZQW88123"}
    ls, _ = parse.lines(Completion('{"lines": [{"product": "X", "batch": "AB123", "Qty (billed)": "7", "Qty (free)": "2"}]}'), "f")
    assert ls[0].get("qty") == "7"


def test_two_rows_that_ran_together_are_taken_apart():
    a, b = json.dumps(TABLE[0])[:-1], json.dumps({**TABLE[1], "expiry": TABLE[0]["expiry"]})[1:]
    ls, notes = parse.lines(Completion('{"lines": [' + a + ", " + b + "]}"), "f")
    assert [(x.get("sno"), x.get("batch"), x.get("expiry"), x.get("amount")) for x in ls] == [("1", "DL2201", "09/27", "280.00"), ("2", "PN-118A", "09/27", "495.50")] and not notes


@pytest.mark.parametrize("reply, rows", [
    ('{"lines": [%s, ["2", "PAN 40", "PN-118A", "11/26"]]}', 1),                                    # one row as a plain list
    ('{"medicines": [{"product": "PAN 40", "batch": "PN-118A"}], "lines": [%s]}', 1),               # rows under another name before the list
    ('{"lines": [%s, {"product": ["A", "B"], "batch": ["X1", "Y2", "Z3"], "expiry": ["1/27", "2/27"]}]}', 1),
])
def test_a_row_that_cannot_be_used_leaves_a_note(reply, rows):
    c = Completion(reply % json.dumps(TABLE[0]))
    ls, notes = parse.lines(c, "f")
    assert len(ls) == rows and "could not be read" in notes[0] and parse.lost_rows(c) >= 1


def test_supplier_buyer_and_totals_are_no_medicine_rows():
    rows = json.dumps(TABLE)
    for t in ('{"lines": %s, "buyer": {"name": "XYZ Medical Store"}}', '{"supplier": {"name": "ABC"}, "lines": null}\n\n%s', '{"lines": %s, "total": {"description": "TOTAL", "amount": "775.50"}}',
              '{"lines": %s, "totals": [{"description": "SUB TOTAL", "amount": "775.50"}]}', '{"name": "ABC Pharma", "lines": %s}'):
        got, _, notes = _batches(t % rows)
        assert got == ["DL2201", "PN-118A"] and not notes, t
    columns = json.dumps({k: [r[k] for r in TABLE] for k in FIELDS})
    assert _batches('{"name": "ABC Pharma", "lines": ' + columns + "}")[0] == ["DL2201", "PN-118A"]


def test_a_numbered_line_without_a_readable_name_stays_and_a_row_of_totals_goes():
    t = json.dumps({"lines": [TABLE[0], {"sno": "2", "product": None, "batch": None, "expiry": "11/26", "qty": "5", "amount": "495.50"}, {"sno": None, "product": None, "batch": None, "expiry": None, "qty": "15", "amount": "775.50"}]})
    ls, notes = parse.lines(Completion(t), "f")
    assert [x.get("amount") for x in ls] == ["280.00", "495.50"] and ls[1].get("batch") is None and not notes


def test_a_markdown_table_that_was_cut_off_gives_no_half_number_and_odd_rows_are_noted():
    head = "| Sr | Product | Exp | Batch |\n|---|---|---|---|\n| 1 | DOLO 650 | 09/27 | DL2201 |\n"
    assert _batches(head + "| 2 | PAN 40 | 11/26 | PN-1", truncated=True)[0] == ["DL2201"]
    got, _, notes = _batches(head + "| 2 | PAN | 40 | 11/26 | PN-118A |\n")
    assert got == ["DL2201"] and "1 rows of the reply could not be read" in notes[0]


def test_a_subtotal_of_one_tax_rate_keeps_its_words():
    n, bill, rates, loose = parse.totals(Completion('{"item_count": null, "amounts": [{"Sub Total (GST 5%)": 863.60}, {"Sub Total (GST 18%)": 120.25}, {"Grand Total": 983.85}], "tax_rows": []}'))
    assert bill == [983.85] and sorted(rates) == [120.25, 863.6]


def _page(k=None, odd=None, lp=-0.0005):
    """A reply of three lines whose probabilities end at character k, or have one odd value at character k."""
    text = json.dumps({"lines": [{"sno": n, "product": "PAN 40", "batch": b, "expiry": "04/28", "qty": 1, "amount": 9.5} for n, b in enumerate(("HK77120", "SBC25059", "K1823/07"), 1)]})
    k = len(text) if k is None else k if isinstance(k, int) else text.index(k) + 3
    toks = [Token(x, lp) for x in text[:k]] if odd is None else [Token(x, odd[0] if i == k else lp) for i, x in enumerate(text)]
    return [r.cells["batch"] for r in parse.lines(Completion(text, toks), "f")[0]]


def test_where_the_probabilities_end_nothing_is_sure():
    a, b, c = _page()
    assert a.char_doubt and b.char_doubt and c.char_doubt and max(b.char_doubt) < 0.001
    a, b, c = _page("SBC25059")                                                   # three characters into the second number
    assert max(a.char_doubt) < 0.001 and a.logprob is not None
    assert (b.char_doubt, b.logprob) == (c.char_doubt, c.logprob) == (None, None) and b.value == "SBC25059"
    assert all(x.char_doubt is None and x.logprob is None for x in _page(5))


@pytest.mark.parametrize("odd", [math.nan, math.inf, None, "nan", "?", 3.0])
def test_a_probability_that_is_no_number_is_not_known(odd):
    a, b, c = _page("SBC25059", (odd,))
    assert a.char_doubt and c.char_doubt and (b.char_doubt, b.logprob) == (None, None)
    s = parse.spelled(Completion("E 8 1", [Token("E", -.01), Token(" 8", odd, [(" 8", -.7), (" B", odd)]), Token(" 1", -.01)]))
    assert s.value == "E81" and s.char_doubt is None and s.logprob is None


def test_a_spelled_number_longer_than_its_probabilities_is_not_sure():
    s = parse.spelled(Completion("E 8 1", [Token("E", -.01), Token(" 8", -.01)]))
    assert s.value == "E81" and s.char_doubt is None and s.logprob is None


def test_the_witness_without_a_score_is_not_sure():
    for lp in ("NaN", "null", '"x"'):
        c = parse.witness_lines(Completion('{"head": null, "lines": [{"batch": "HK77120", "lp": %s}]}' % lp))[0].cells["batch"]
        assert c.logprob is None and parse.readings(c, "o")[0].doubt is None


def test_unknown_probabilities_survive_the_recording(tmp_path):
    from PIL import Image

    from aushank.backends.cache import Replay
    from aushank.schema import Request

    class One:
        identity = "x"

        def run(self, rs):
            return [Completion("E 8", [Token("E", math.nan), Token(" 8", -.7, [(" 8", -.7), (" B", math.nan)])]) for _ in rs]
    f, r = tmp_path / "r.jsonl", Request(Image.new("RGB", (9, 9)), "p", meta={"view": "p", "doc_id": "a"})
    a = Replay(One(), f)
    a.run([r])
    a.close()
    assert "NaN" not in f.read_text(encoding="utf-8")
    assert [(t.logprob, t.top) for t in Replay(None, f, "replay").run([r])[0].tokens] == [(None, []), (-.7, [(" 8", -.7)])]
