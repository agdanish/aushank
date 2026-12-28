"""Section 4.3 of the plan, counted on hand-made readings where every case is known."""
import math

import numpy as np

from aushank import riskcover as rc
from aushank.mock import Idle, Trial
from aushank.reader import Doc
from aushank.schema import BillReading, Cell, Line, ReadLine


def look(view, batch, prob=None, product="Med", qty="2", amount="10.00", mark="clear"):
    lp = None if prob is None else math.log(prob)
    cells = {"product": Cell(product, logprob=lp), "batch": Cell(batch, mark, lp), "expiry": Cell("05/27", logprob=lp), "qty": Cell(qty, logprob=lp), "amount": Cell(amount, logprob=lp)}
    return ReadLine(cells, view)


def line(i, **views):
    return Line(i, views)


NAMES = ["Alpha Forte", "Bravo Plus", "Charlie DS", "Delta XR", "Echo MD"]


def row(view, k, b, p=None, **kw):
    return look(view, b, p, NAMES[k], "2", f"{k + 1}0.00", **kw)


def bill(doc="b1", published=True):
    """Line 1 right. Line 2 wrong, the strips and OCR differ. Line 3 wrong in the same way in every look, but unsure. Line 4 blank. Line 5 not shown."""
    truth = [{"product": n, "batch": b, "expiry": "05/27", "qty": "2", "amount": f"{k + 1}0.00"} for k, (n, b) in enumerate(zip(NAMES, ["AA1111", "BB2222", "CC3333", "DD4444", "EE5555"]))]
    lines = [line(0, f=row("f", 0, "AA1111", 0.999), s0=row("s0", 0, "AA1111"), o=row("o", 0, "AA1111", 0.99)),
             line(1, f=row("f", 1, "BB2227", 0.999), s0=row("s0", 1, "BB2222"), o=row("o", 1, "BB2222", 0.99)),
             line(2, f=row("f", 2, "CC3833", 0.2), s0=row("s0", 2, "CC3833"), o=row("o", 2, "CC3833", 0.99)),
             line(3, f=row("f", 3, None), o=row("o", 3, "DD4444", 0.99))]
    t = {"lines": truth, "labels": "hand made"}
    if published:
        t |= {"published": [{"brand": n, "qty": 2, "pack": 10, "amounts": [10.0 * (k + 1)]} for k, n in enumerate(NAMES)], "checked": ["batch", "expiry"]}
    return BillReading(doc, lines), Doc(doc, "none.png", "bills", "bill", t)


def fields(b, d, reader="patram", **kw):
    return rc.report([b], [d], readers=(reader,), **kw)[reader]["fields"]


def test_silently_wrong_is_misread_without_a_mark_or_not_shown():
    b, d = bill()
    f = fields(b, d)["batch"]
    assert (f["values"], f["right"], f["wrong"], f["blank"], f["not_shown"], f["all_wrong"]) == (5, 1, 2, 1, 1, 4)
    s = f["silent"]                                                                 # BB2227, CC3833 and the line that is not shown. The blank is no silent error
    assert (s["values"], s["misread"], s["skipped"], s["per_100"]) == (3, 2, 1, 60.0)
    b.lines[2].views["f"].cells["batch"].mark = "doubt"                             # Patram itself says that it is unsure: still wrong, no longer silent
    f = fields(b, d)["batch"]
    assert f["wrong"] == 2 and (f["silent"]["values"], f["silent"]["misread"]) == (2, 1)


def test_nothing_silently_wrong_gives_the_bound_for_whole_bills():
    b, d = bill()
    for ln, code in zip(b.lines, ("AA1111", "BB2222", "CC3333", "DD4444")):
        ln.views["f"].cells["batch"].value = code
    b.lines.append(line(4, f=row("f", 4, "EE5555", 0.99)))
    many = [(BillReading(f"b{k}", b.lines), Doc(f"b{k}", "none.png", "bills", "bill", d.truth)) for k in range(40)]
    s = rc.report([x for x, _ in many], [y for _, y in many], readers=("patram",))["patram"]["fields"]["batch"]["silent"]
    assert (s["per_100"], s["low"]) == (0.0, 0.0) and 8.8 < s["high"] < 9.5          # the 9% of section 4, not 0 to 0


def test_signals_catch_what_the_plan_says_and_a_row_of_the_other_look_costs():
    b, d = bill()
    s = fields(b, d)["batch"]["signals"]
    assert all(x["few"] and "caught_percent" not in x and x["wrong"] == 4 for x in s.values())      # fewer than ten wrong values: counts only
    # the blank is caught by every signal. OCR and strips also catch BB2227, the token CC3833. Nobody has the missing line. Line 4 has no strip: "only one of the two has it"
    assert (s["ocr"]["caught"], s["ocr"]["flagged"]) == (2, 2) and (s["probability_35"]["caught"], s["probability_35"]["flagged"]) == (2, 2) and s["strips"]["caught"] == 2
    assert (s["union"]["caught"], s["union"]["flagged"]) == (3, 3)
    assert (s["arithmetic"]["caught"], s["arithmetic"]["flagged"]) == (4, 5)        # no total on the page: every value of the page, the missing line too
    assert "abstention" not in s                                                    # no request with doubt marks was recorded: left out, not counted as silent
    b.lines += [line(4, o=row("o", 4, "EE5555", 0.99)), line(5, o=look("o", "ZZ9999", 0.99, "Stamp paid", "7", "999.00"))]
    s = fields(b, d)["batch"]["signals"]
    assert (s["ocr"]["caught"], s["ocr"]["flagged"], s["ocr"]["rows_added"]) == (3, 3, 1)           # the missing line is caught, and the row that nobody printed costs a look
    assert (s["strips"]["caught"], s["strips"]["rows_added"]) == (2, 0) and s["union"]["rows_added"] == 1
    assert fields(b, d)["amount"]["signals"]["ocr"]["rows_added"] == 1


def test_only_one_of_the_two_has_the_value():
    b, d = bill()
    del b.lines[0].views["o"].cells["batch"]                                        # a right value that OCR lacks is flagged for nothing
    s = fields(b, d)["batch"]["signals"]["ocr"]
    assert (s["caught"], s["flagged"]) == (2, 3)


def test_benchmark_fields_and_a_misread_name():
    b, d = bill()
    b.lines[1].views["f"].cells["product"] = Cell("Zzzzzz")
    got = fields(b, d)
    assert (got["name"]["wrong"], got["name"]["not_shown"]) == (1, 1)               # a misread name is paired by strips and amount
    assert got["amount"]["wrong"] == 0 and got["strips"]["wrong"] == 0
    assert got["name"]["signals"]["ocr"]["caught"] == 1 and "published" in got["name"]["labels"]


def test_exact_labels_score_all_five_fields_without_the_benchmark():
    b, d = bill(published=False)
    b.lines[0].views["f"].cells["amount"].value = "70.00"
    got = fields(b, d)
    assert set(got) == {"batch", "expiry", "name", "strips", "amount"} and got["amount"]["labels"] == "hand made"
    assert (got["amount"]["wrong"], got["strips"]["wrong"], got["name"]["not_shown"]) == (1, 0, 1)


def test_a_reader_without_a_signal_gets_no_row_for_it():
    b, d = bill()
    got = fields(b, d, "ocr")
    assert set(got["batch"]["signals"]) == {f"probability_{p}" for p in (35, 70, 90, 99)}
    for ln in b.lines:
        ln.views["o"].cells["expiry"].logprob = None
    assert not fields(b, d, "ocr")["expiry"]["signals"]
    assert rc.markdown("x", rc.report([b], [d]))


def test_risk_coverage_curve():
    b, d = bill()
    c = fields(b, d)["batch"]["curves"]["probability"]
    assert c[0] == [80.0, 75.0, 0.0]                                                # nothing flagged but the blank: 3 of the 4 values left are wrong
    assert [20.0, 100.0] == c[-1][:2]                                               # everything flagged: the line that is not shown is left, and wrong
    assert [x[0] for x in c] == sorted((x[0] for x in c), reverse=True)


# the one test ------------------------------------------------------------------------------------------------------------------------------------

def made(rows, extra=()):
    f = rc._Field()
    for bill_, case, ocr, p in rows:
        f.add(bill_, case, {"ocr": ocr}, p, False)
    f.extra = [(x, "ocr") for x in extra]
    return f


def test_token_probability_flags_as_many_values_as_ocr_and_ties_share():
    f = made([("a", "wrong", True, 0.5), ("a", "right", True, 0.9), ("a", "right", False, 0.9), ("a", "right", False, 0.99), ("a", "not shown", True, None), ("a", "blank", True, None)], extra=["a"])
    assert list(rc.as_doubtful(f)) == [1, 1, 1, 1, 0, 1]                            # five flags of OCR, one of them on a row of its own: five values can be flagged
    f = made([("a", "wrong", True, 0.5), ("a", "right", True, 0.9), ("a", "wrong", False, 0.9), ("a", "right", False, 0.99)])
    assert list(rc.as_doubtful(f)) == [1, 0.5, 0.5, 0]                              # two flags: the surest cut goes through two values with the same probability
    assert list(rc.as_doubtful(made([("a", "wrong", True, None), ("a", "right", False, 0.1)]))) == [1, 0]      # no probability is not known, never sure


def many(n, ocr_right, public=True, field_rows=None):
    """n bills: on each, one wrong value that OCR flags and the token does not (``ocr_right``), or the other way round; and a right value that takes the other flag."""
    rows = [x for k in range(n) for x in ((f"b{k}", "wrong", ocr_right, 0.99 if ocr_right else 0.1), (f"b{k}", "right", not ocr_right, 0.1 if ocr_right else 0.99))]
    f = made(rows)
    return {"batch": f, "amount": f if public else made([(x[0], "right", False, 0.9) for x in rows])}


def test_the_one_test_needs_interval_sign_test_and_the_public_fields():
    x = rc.one_test(many(12, True))
    assert (x["wrong"], x["ocr"], x["token"], x["difference"], x["bills_better"], x["bills_worse"]) == (24, 24, 0.0, 100.0, 12, 0) and x["verdict"] == "plain OCR catches more"
    x = rc.one_test(many(12, False))
    assert x["difference"] == -100.0 and x["verdict"] == "token probability catches more"
    x = rc.one_test(many(4, True))
    assert x["low"] > 0 and x["p"] == 0.125 and x["verdict"] == rc.NONE_SHOWN       # four bills to none
    x = rc.one_test(many(12, True, public=False))
    assert x["low"] > 0 and x["p"] < 0.05 and x["difference_on_name_strips_amount"] == 0 and x["verdict"] == rc.NONE_SHOWN      # OCR only wins on labels that began as an OCR draft


def test_the_one_test_is_not_made_without_probabilities_or_ocr():
    f = made([("a", "wrong", True, None)])
    assert not (x := rc.one_test({"batch": f}))["made"] and "no token probabilities" in rc.test_sentence(x)
    f = rc._Field()
    f.add("a", "wrong", {}, 0.5, True)
    assert "no plain OCR" in rc.one_test({"batch": f})["why"]


def test_more_than_chance_needs_an_interval_above_zero():
    t = np.array([[1.0, 1, 1, 0, 10]] * 30)                                         # one wrong value in ten, and only that one is flagged
    assert rc._score(t, False)["more_than_chance"] is True
    t = np.array([[1.0, k % 2, 5, 0, 10] for k in range(30)])                       # half of everything flagged, half of the wrong ones caught
    all_caught = rc._score(np.array([[1.0, 1, 1, 0, 10]] * 40), False)
    assert all_caught["caught_percent"] == 100.0 and 90 < all_caught["caught_low"] < 91.5            # everything caught on 40 bills: the bound, not 100 to 100
    x = rc._score(t, False)
    assert x["more_than_chance"] is False and (x["caught_percent"], x["flagged_per_100"], x["coverage_percent"], x["risk_per_100"]) == (50.0, 50.0, 50.0, 10.0)


def test_our_matcher_has_its_own_row_with_the_reference_beside_it():
    b, d = bill()
    t = lambda m, i, need: Trial(m, "b1", i, False, False, False, need, False)      # noqa: E731
    trials = [t("lean", 1, 5.0), t("lean", 2, 5.0), t("lean", 3, 5.0), t("near_expiry", 1, 5.0), t("near_expiry", 2, 0.0)]
    idle = [Idle(m, "b1", False, n, False) for m in ("lean", "near_expiry") for n in (0.0, 2.0)]
    r = rc.report([b], [d], trials, idle, {"lean": 1.0, "near_expiry": 1.0}, readers=("patram",))["patram"]["matcher"]
    assert [(v["caught"], v["silently_wrong"], v["eye_checks_per_100"]) for v in r.values()] == [(2, 3, 50.0), (1, 3, 50.0)]       # line 4 was blank: not silent, not counted
