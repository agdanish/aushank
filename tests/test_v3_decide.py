"""v3/decide.py: the four answers, every switch, and that with all switches off it is the frozen record linkage. Invented readings only."""
import math

import pytest

from aushank.channel import Channel
from aushank.match import Matcher, Policy
from aushank.methods import BY_NAME
from aushank.registry import Failed, Registry
from aushank.schema import BillReading, Cell, Line, ReadLine
from v3 import decide as d3
from v3.decide import CANNOT, CLEAR, LOOK, STOP, Evidence, Look, Rule

LIST = [("BK63705", "2027-05"), ("QT22147F", "2027-01"), ("F43", "2026-11"), ("PDPFL940", "2027-08"), ("9142", "2027-02"), *((f"QX{70000 + 37 * i}", f"2027-{i % 12 + 1:02d}") for i in range(300))]


@pytest.fixture(scope="module")
def m():
    return Matcher(Registry([Failed(f"medicine {i}", b, "", e, list="test-2026-11") for i, (b, e) in enumerate(LIST)]), Channel(), Policy(affix=0.01, ocr={"sub": 0.005}))


def line(patram=None, ocr=None, sure=0.99, month="2026-03", other="", **k):
    return Evidence(Look(patram, month, sure) if patram else None, Look(ocr, other or month) if ocr else None, **k)


RULES = [Rule(), Rule(model="doubt"), d3.V3]


def one(e, m, rule, threshold=3.0):
    return d3.decide_line(e, m, threshold, rule)


@pytest.mark.parametrize("rule", RULES)
def test_the_four_answers(m, rule):
    assert one(line("BK63705", "BK63705"), m, rule).state == STOP
    assert one(line("BK63705", None, month="2027-05"), m, rule).state == STOP              # one reader, and the expiry agrees
    assert one(line("ZZ91183", "ZZ91183"), m, rule).state == CLEAR
    assert one(line(None, None), m, rule).state == CANNOT
    for v in (one(line("BK63705", "BK63705"), m, rule), one(line("ZZ91183", "ZZ91183"), m, rule), one(line(), m, rule)):
        assert len(v.reasons) == 1 and v.reasons[0]


@pytest.mark.parametrize("rule", RULES)
def test_a_listed_number_is_never_cleared(m, rule):
    for e in (line("BK63705", None), line("BK63705", "BK63765"), line("BK63765", "BK63705"), line(None, "BK63705"), line("BK63705", None, anchored=False)):
        v = one(e, m, rule, math.inf)
        assert v.state in (LOOK, STOP) and v.score == math.inf and v.listed == ["BK63705"]


@pytest.mark.parametrize("rule", RULES)
def test_no_answer_says_safe(m, rule):
    for e in (line("BK63705", "BK63705"), line("ZZ91183", "ZZ91183"), line("PDPL940", "PDPL940"), line()):
        assert "safe" not in one(e, m, rule).reasons[0].lower()


def test_one_character_off_with_the_same_month_goes_to_a_person(m):
    for rule in RULES:
        assert one(line("QT22147E", "QT22147E", 0.6, "2027-01"), m, rule).state == LOOK


def test_the_makers_name_joined_to_the_number(m):
    glued = line("KUVABK63705", None, month="2027-05")
    assert one(glued, m, Rule(), 4.0).state == CLEAR
    assert one(glued, m, Rule(part="border"), 4.0).state == LOOK
    assert one(glued, m, Rule(part="border", who="o"), 4.0).state == CLEAR                  # Patram's reading does not count then
    assert one(glued, m, Rule(model="doubt", glue=True), 0.0).score > one(glued, m, Rule(model="doubt"), 0.0).score
    assert one(line("KUVA F-43", None, month="2026-11"), m, Rule(part="border"), 1.0).listed[0] == "F43"      # three characters count where a sign stands beside them


def test_a_short_number_needs_two_readings(m):
    rule = Rule(short=5)
    assert one(line("7781", None), m, rule, 9.0).state == LOOK
    assert one(line("7781", "77811"), m, rule, 9.0).state == LOOK
    assert one(line("7781", "7781"), m, rule, 9.0).state == CLEAR
    assert one(line("ZZ91183", None), m, rule, 9.0).state == CLEAR


def test_a_line_that_is_not_on_the_paper(m):
    e = line("ZZ91183", None, anchored=False)
    v = one(e, m, Rule(paper=True), 9.0)
    assert v.state == CANNOT and not v.on_paper and "nothing is printed" in v.reasons[0]
    assert one(e, m, Rule(), 9.0).state == CLEAR
    assert one(Evidence(Look("ZZ91183")), m, Rule(paper=True), 9.0).state == CLEAR           # not known is not the same as not printed


def test_a_second_look_is_asked_for_and_used_only_where_the_rule_says(m):
    differ, same = line("ZZ91183", "ZZ91188"), line("ZZ91183", "ZZ91183")
    assert one(differ, m, Rule(again="differ")).ask_again and not one(same, m, Rule(again="differ")).ask_again and not one(differ, m, Rule()).ask_again
    second = Look("BK63705", None, 0.9)
    assert one(Evidence(differ.patram, differ.ocr, second), m, Rule(again="differ"), 9.0).state == LOOK
    assert one(Evidence(differ.patram, differ.ocr, second), m, Rule(), 9.0).state == CLEAR
    assert one(Evidence(same.patram, same.ocr, second), m, Rule(again="differ"), 9.0).state == CLEAR


def test_ocr_alone(m):
    e = line(None, "ZZ91183")
    assert one(e, m, Rule(model="doubt"), 9.0).state == LOOK                                  # as V1 has it
    assert one(e, m, Rule(model="doubt", alone="score"), 9.0).state == CLEAR


def test_an_empty_list_clears_nothing_by_accident():
    empty = Matcher(Registry([]), Channel(), Policy())
    for rule in RULES:
        assert one(line("BK63705", "BK63705"), empty, rule).state == CLEAR and one(line(), empty, rule).state == CANNOT


def bill(*rows):
    def view(k, code):
        return ReadLine({"batch": Cell(code, logprob=-0.1), "expiry": Cell("05/27"), "product": Cell("X")}, k)
    return BillReading("b", [Line(i, {k: view(k, c) for k, c in r.items()}) for i, r in enumerate(rows)])


def test_join_pairs_rows_in_order_only_when_their_numbers_are_equal():
    b = d3.join(bill({"f": "A1", "o": "A1"}, {"f": "3004"}, {"o": "B205"}, {"f": "C3", "o": "C3"}))
    assert [sorted(x.views) for x in b.lines] == [["f", "o"]] * 3 and [x.index for x in b.lines] == [0, 1, 2]
    assert [d3.evidence(x).ocr.raw for x in b.lines] == ["A1", "B205", "C3"]
    b = d3.join(bill({"f": "3004"}, {"f": "3401"}, {"o": "B205"}))
    assert len(b.lines) == 3
    b = d3.join(bill({"f": "3004"}, {"f": "A1", "o": "A1"}, {"o": "B205"}))                    # a row that both have stands between them
    assert len(b.lines) == 3


def test_join_never_lays_an_invented_row_over_a_row_that_ocr_read():
    b = bill({"f": "C01"}, {"o": "BG85515"})
    b.lines[0].views["f"].cells.update(expiry=Cell("09/24"), amount=Cell("500.00"))
    b.lines[1].views["o"].cells.update(expiry=Cell("08/29"), amount=Cell("1231.92"))
    assert [sorted(x.views) for x in d3.join(b).lines] == [["f"], ["o"]]
    b.lines[0].views["f"].cells["amount"] = Cell("1,231.92")
    assert [sorted(x.views) for x in d3.join(b).lines] == [["f", "o"]]


def test_a_whole_bill_and_the_shipped_rule(m):
    import json
    from pathlib import Path
    got = d3.decide(bill({"f": "BK63705", "o": "BK63705"}, {"f": "3004"}, {"o": "ZZ91183"}), m)
    assert len(got) == 2 and got[0][1].state == STOP and got[1][1].state in (LOOK, CLEAR)
    c = json.loads((Path(__file__).resolve().parents[1] / "results/v3/decide_choice.json").read_text(encoding="utf-8"))
    assert c["is_what_decide_py_ships"] and c["switches"] == d3.V3.__dict__ and c["threshold"] == d3.THRESHOLD


def test_strips_and_the_policy_of_the_app_change_nothing(m):
    from dataclasses import replace
    plain = bill({"f": "QT22147E", "o": "QT22147F"}, {"f": "ZZ91183", "o": "ZZ91188"}, {"o": "PDPL940"})
    other = {k: ReadLine({"batch": Cell("BK63705")}, k) for k in ("s0", "p0")}
    more = replace(plain, counted_rows=7, lines=[replace(x, views={**x.views, **other}) for x in plain.lines] + [Line(3, {"s0": other["s0"]})])
    app = Matcher(m.reg, m.ch, replace(m.policy, threshold=-2.8))
    see = lambda b, on: [(v.state, v.score, v.batch) for _, v in d3.decide(b, on)]          # noqa: E731
    assert len(see(plain, m)) == 3 and see(plain, m) == see(more, m) == see(plain, app)
    assert app.policy.threshold == -2.8


@pytest.mark.parametrize("name, rule", [("fo_linkage", Rule()), ("doubt_fo", Rule(model="doubt"))])
def test_with_the_switches_off_it_is_the_frozen_rule(m, name, rule):
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/rigour"))
    import baseline_simple  # noqa: F401  registers the rules of the audit
    frozen = BY_NAME[name].judge
    cells = [("QT22147E", "QT22147F", -0.1), ("QT22147E", None, -1.5), (None, "PDPL940", 0), ("PDPL940", "PDPL940", -0.3), ("KUVAF43", "F43", -0.02), ("9148", "9142", -0.9), ("ZZ91183", "ZZ91183", -0.4), ("QX70038", "QX70038", -0.7)]
    for p, o, lp in cells:
        views = {k: ReadLine({"batch": Cell(c, logprob=lp), "expiry": Cell("01/27"), "product": Cell("X TAB")}, k) for k, c in (("f", p), ("o", o)) if c}
        ln = Line(0, views)
        stop, need = frozen(ln, m, None)
        v = d3.decide_line(d3.evidence(ln), m, math.inf, rule)
        if v.score == math.inf:
            assert stop or need >= 1e9 or any(c in m.reg.index for c in (p, o))
        else:
            assert not stop and v.score == pytest.approx(need, abs=0.02)
