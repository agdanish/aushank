"""The comparison must be hard to win: strong simple rules, a fine scale, an exact test. And a neighbour in a series is no misread failed batch."""
import math
from dataclasses import replace

import numpy as np
import pytest

from aushank import evaluation as ev
from aushank.channel import Channel, Reading, next_in_series
from aushank.match import Matcher, Policy
from aushank.methods import ALWAYS, BY_NAME
from aushank.registry import Failed, Registry
from aushank.schema import BillReading, Cell, Line, ReadLine


def line(batch, expiry=None, p=0.999):
    return Line(0, {"f": ReadLine({"batch": Cell(batch, logprob=math.log(p), char_doubt=[1 - p] * len(batch)), "expiry": Cell(expiry)})})


def small():
    return Registry([Failed("Alpha", "C22017", "", "2024-05"), Failed("Beta", "TX99841", "", "2025-01")])


def test_four_bills_to_none_is_no_proof():
    n = np.ones(68)
    ref, ours = np.zeros(68), np.zeros(68)
    ref[:4] = 1
    t = ev.sign_test(ours, n, ref, n)
    assert t == {"bills_better": 4, "bills_worse": 0, "p": 0.125}
    assert ev.verdict({"low": -4.7, "high": -0.6, **t}) == "no difference shown"
    assert ev.verdict({"low": -9.0, "high": -2.0, "p": 0.01}) == "fewer" and ev.verdict({"low": 2.0, "high": 9.0, "p": 0.01}) == "more"


def test_holm_by_hand():
    assert ev.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": 0.005}) == {"a": 0.03, "b": 0.06, "c": 0.06, "d": 0.02}      # 4 x 0.005, 3 x 0.01, 2 x 0.03, and 0.04 may not go below that
    assert ev.holm({"a": 0.02}, 4) == {"a": 0.08}                                                   # three comparisons that could not be made count as failed
    assert ev.holm({"a": 0.5, "b": 0.9}) == {"a": 1.0, "b": 1.0}


def fixed(ps: dict) -> dict:
    return {k: {"label": k, "difference": -3.0, "low": -5.0, "high": -1.0, "p": p, "verdict": "fewer" if p < 0.05 else "no difference shown"} for k, p in ps.items()}


def test_the_reference_decides_alone_and_the_other_five_are_adjusted():
    a = fixed({"near_expiry": 0.04, "near_or_unsure": 0.02, "disagree": 0.03, "edits_all": 0.009, "near_or_unsure_all": 0.04, "part_all": 0.045})
    every = ev.fewer_than_all(a)
    ev.adjust(a)
    assert {k: v["verdict"] for k, v in a.items()} == {"near_expiry": "fewer", "edits_all": "fewer", **dict.fromkeys(("near_or_unsure", "disagree", "near_or_unsure_all", "part_all"), "no difference shown")}
    assert "p_adjusted" not in a["near_expiry"] and a["edits_all"]["p_adjusted"] == 0.045 and every         # all six pass unadjusted, so the sentence about every rule stands
    del a["disagree"]
    assert not ev.fewer_than_all(a)                                                                 # a comparison that was not made has not passed
    more = {"near_or_unsure": {**fixed({"x": 0.04})["x"], "low": 1.0, "high": 5.0, "verdict": "more"}}
    ev.adjust(more)
    assert more["near_or_unsure"]["verdict"] == "more"                                              # bad news needs no adjustment


def recalls(misses: dict, n=12, lines=2, checks: dict | None = None):
    """``misses``: method -> the bills on which its first line is missed. Two lines a bill, ten innocent lines a bill, of which ``checks`` are sent to a person."""
    from aushank.mock import Idle, Trial
    trials = [Trial(m, f"b{k:02d}", i, False, False, False, 0.5 if i == 0 and k in gone else 5.0, False) for m, gone in misses.items() for k in range(n) for i in range(lines)]
    return trials, [Idle(m, f"b{k:02d}", False, 5.0 if i < (checks or {}).get(m, 0) else 0.0, False) for m in misses for k in range(n) for i in range(10)]


def test_the_sentence_says_when_a_rule_does_as_well_at_no_more_eye_checks():
    methods = [BY_NAME[m] for m in ("near_expiry", "near_or_unsure", "lean")]
    trials, idle = recalls({"near_expiry": range(12), "near_or_unsure": range(12), "lean": []}, checks={"lean": 1, "near_expiry": 0, "near_or_unsure": 0})
    for x in trials + idle:
        if x.method == "near_or_unsure" and x.need == 0.0:
            x.need = 0.7                                                                             # its missed lines lie below its innocent ones: no threshold helps
    u = ev.table(trials, idle, dict.fromkeys(BY_NAME, 1.0), methods)["lean"]
    v = u["against"]["near_expiry"]
    assert v["verdict"] == "fewer" and v["missed_at_our_eye_checks"] == 0.0 and v["as_few_at_our_eye_checks"]
    said = ev.sentence(u, "near_expiry")
    assert said.startswith("Ours missed fewer") and "at no more eye checks than ours that rule misses as few or fewer, 0.0 against 0.0" in said and said.count(". ") == 0
    v = u["against"]["near_or_unsure"]
    assert v["missed_at_our_eye_checks"] > 0 and not v["as_few_at_our_eye_checks"] and "at no more eye checks" not in ev.sentence(u, "near_or_unsure")
    assert v["p_adjusted"] == 0.0025 and "after Holm" in ev.sentence(u, "near_or_unsure")             # 2 / 2^12 = 0.0005, times five
    assert not u["fewer_than_every_simple_rule"] and ev.every_rule_sentence(u) == ""                 # only two of the six were made here
    assert "Verdict" in ev.against_markdown(u, decides=True) and "Verdict" not in ev.against_markdown(u) and "No verdict" in ev.against_markdown(u)


def test_our_share_of_eye_checks_is_not_rounded_before_the_other_rule_gets_it():
    from aushank.mock import Idle, Trial
    idle = [Idle("m", "d", False, float(-i), False) for i in range(170)]
    t = [Trial("m", "d", 0, False, False, False, -2.0, False)]
    assert ev.at_budget(t, idle, 100 * 3 / 170)[0] == 0.0                                            # the third line of 170 is sent, whole


def test_resampled_by_supplier_the_unit_is_the_supplier():
    trials, _ = recalls({"near_expiry": range(8), "lean": []})
    one = ev.regrouped(trials, {"lean": 1.0, "near_expiry": 1.0}, {f"b{k:02d}": f"b{k:02d}" for k in range(12)})
    assert (one["groups"], one["groups_better"], one["groups_worse"], one["difference"]) == (12, 8, 0, -33.33) and one["high"] < 0 and "verdict" not in one
    two = ev.regrouped(trials, {"lean": 1.0, "near_expiry": 1.0}, {f"b{k:02d}": "A" if k < 8 else "B" for k in range(12)})
    assert (two["groups"], two["groups_better"], two["difference"], two["high"]) == (2, 1, -33.33, 0.0) and two["p"] == 1.0       # one supplier has it all: nothing left


def test_the_result_by_layout_and_damage():
    trials, idle = recalls({"near_expiry": range(6), "lean": [0]}, checks={"lean": 1})
    got = ev.by_part(trials, idle, {"lean": 1.0, "near_expiry": 1.0}, {f"b{k:02d}": "ruled" if k < 6 else "plain" for k in range(12)})
    assert got["ruled"] == {"pages": 6, "lines": 12, "lean": {"missed_per_100": 8.33, "eye_checks_per_100": 10.0}, "near_expiry": {"missed_per_100": 50.0, "eye_checks_per_100": 0.0}}
    assert got["plain"]["near_expiry"]["missed_per_100"] == 0.0 and "| ruled | 6 | 12 | 8.33 | 50.0 |" in ev.parts_markdown({"layout": got})


def test_the_reference_has_a_fine_scale():
    m, rule = Matcher(small(), Channel(), Policy()), BY_NAME["near_expiry"].judge
    need = [rule(line("C22018", p=p), m, None)[1] for p in (0.999, 0.6, 0.2)] + [rule(line("ZZ11", p=0.999), m, None)[1]]
    assert need[0] < need[1] < need[2] < 0 and need[3] < need[0]


def test_near_or_unsure_takes_either_reason():
    m, rule = Matcher(small(), Channel(), Policy()), BY_NAME["near_or_unsure"].judge
    from aushank import codes
    m = Matcher(Registry([Failed("Alpha", "C22017", "", codes.expiry("05/24"))]), Channel(), Policy())
    first = rule(line("C22018", "05/24"), m, None)[1]                          # one edit and the same month: before every other line, yet it can be cut
    sure, unsure = (rule(line("QQ7788", "01/25", p), m, None)[1] for p in (0.999, 0.2))
    beside = rule(line("C22018", "01/25", 0.999), m, None)[1]                  # one edit, another month
    assert sure < beside < unsure < first < ALWAYS and unsure > 0


def test_a_neighbour_read_without_doubt_scores_lower_than_a_doubtful_one():
    reg = small()
    with_series, without = Matcher(reg, Channel(), Policy()), Matcher(reg, Channel(), Policy(series=0.0))
    sure, unsure = Reading("C22018", [0.0005] * 6), Reading("C22018", [0.0005] * 5 + [0.6])
    assert with_series.scores([sure])[0] < without.scores([sure])[0] - 0.5
    assert with_series.scores([unsure])[0] > with_series.scores([sure])[0] + 3
    exact = Reading("C22017", [0.0005] * 6)
    assert with_series.scores([exact])[0] == without.scores([exact])[0]           # the listed number itself loses nothing
    got = next_in_series("C22018", reg.columns, reg.lengths)
    assert got[0] > 0 and got[1] == 0 and next_in_series("D22017", reg.columns, reg.lengths)[0] == 0


def test_without_probabilities_is_really_without():
    m = Matcher(small(), Channel(), Policy())
    a, b = (BY_NAME["no_probabilities"].judge(line("C22018", p=p), m, None) for p in (0.999, 0.2))
    assert a == b


def test_a_page_look_alone_does_not_know_what_the_strips_counted():
    """The score table once took this number for granted, skipped second looks that the app takes, and so counted too few calls."""
    from aushank import complete
    from aushank.methods import unsure
    from aushank.schema import BillReading, Cell, Line, ReadLine
    rows = [Line(i, {"f": ReadLine({"sno": Cell(str(i + 1)), "batch": Cell(f"AB{i}2345", logprob=-0.001, char_doubt=[0.001] * 7), "amount": Cell("10.00")})}) for i in range(3)]
    b = BillReading("x", rows, printed_count=3, printed_amounts=[99.0], counted_rows=3)
    assert complete.assess(b).proven and b.only("fso").counted_rows == 3
    assert b.only("fo").counted_rows is None and unsure(b)


def test_the_benchmarks_limit_of_twelve_items_holds_for_our_answers_too():
    from aushank import bench
    from aushank.schema import Cell, ReadLine
    rows = [ReadLine({"product": Cell(f"MED {i}"), "qty": Cell("1"), "amount": Cell("5.00")}) for i in range(13)]
    assert len(bench.items_of(rows[:12])) == 12 and bench.items_of(rows) == []


def test_a_lost_character_needs_doubt_beside_it():
    """SB9625 read as SB19625: likely when the tokens there were unsure, not when every token was sure."""
    m = Matcher(Registry([Failed("Alpha", "SB9625", "", "2027-05")]), Channel(), Policy())
    sure, there, elsewhere = (m.scores([Reading("SB19625", p)])[0] for p in ([0.001] * 7, [0.001, 0.001, 0.8, 0.8, 0.8, 0.001, 0.001], [0.001] * 5 + [0.8, 0.8]))
    assert there > sure + 3 and there > elsewhere + 1
    lost = Matcher(Registry([Failed("Alpha", "SB19625", "", "2027-05")]), Channel(), Policy())
    assert lost.scores([Reading("SB9625", [0.001, 0.001, 0.8, 0.8, 0.001, 0.001])])[0] > lost.scores([Reading("SB9625", [0.001] * 6)])[0] + 3


def test_doubt_of_one_token_is_counted_once():
    """Three characters of one unsure token are one doubt, not three. The curve for the whole number moves every misread candidate alike and leaves the listed number itself alone."""
    ch = Channel()
    m, old = (Matcher(small(), c, Policy()) for c in (ch, Channel(slip_from=0.0, slip_slope=1.0)))
    for p, up in (([0.0005] * 6, False), ([0.0005] * 3 + [0.85] * 3, True)):
        r = Reading("C22018", p)
        assert (m.scores([r])[0] > old.scores([r])[0]) == up
        assert math.isclose(m.scores([Reading("C22017", p)])[0], old.scores([Reading("C22017", p)])[0])
    assert ch.slipped(Reading("C22018"))[1] == ch.slipped(Reading("C22018", [0.5] * 6, view="o"))[1] == ch.slipped(Reading("C22018", [0.5] * 6, view="p"))[1] == 0


def test_the_curve_for_a_whole_number_is_the_one_measured_on_public_readings():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import real_readings as rr
    got, ch = rr.fitted(rr.first(rr.load())), Channel()
    assert abs(got.slip_from - ch.slip_from) < 0.01 and abs(got.slip_slope - ch.slip_slope) < 0.01


def test_one_number_alone_scores_as_on_the_full_list():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    import real_readings as rr
    m = Matcher(small(), Channel(), Policy())
    for r in (Reading("C22018", [0.001] * 5 + [0.7]), Reading("TX9984", [0.01] * 6), Reading("C22017")):
        assert math.isclose(m.scores([r]).max(), max(rr.alone(c, m).scores([r])[0] for c in m.reg.codes))


def test_a_neighbour_two_digits_on_is_a_neighbour_but_only_when_read_surely():
    """C22031 is as likely another box of the same maker as a misreading of C22017, if both digits were read without doubt. Else it may be the failed batch itself."""
    reg = small()
    k = next_in_series("C22031", reg.columns, reg.lengths, (True,) * 6)
    assert 0 < k[0] < next_in_series("C22018", reg.columns, reg.lengths)[0]
    assert next_in_series("C31017", reg.columns, reg.lengths, (True,) * 6)[0] == 0           # two digits further in front: another product or year
    for sure in (None, (True,) * 5 + (False,), (True,) * 4 + (False, True)):
        assert next_in_series("C22031", reg.columns, reg.lengths, sure)[0] == 0
    m, without = Matcher(reg, Channel(), Policy()), Matcher(reg, Channel(), Policy(series=0.0))

    def cut(*r):
        return without.scores([Reading(*r)])[0] - m.scores([Reading(*r)])[0]
    assert cut("C22031", [0.0005] * 6) > 1 and cut("C22031", [0.0005] * 4 + [0.1, 0.1]) == cut("C22031") == cut("C22031", [0.0005] * 6, None, "o") == 0
    assert cut("C22018", [0.0005] * 6) > cut("C22018", [0.0005] * 5 + [0.97]) + 1.5 > 1.5    # in log odds: doubt weakens the one-digit neighbour, it does not remove it


@pytest.mark.parametrize("listed,read,expiry", [("SBC25059", "SBC25025", "2027-08"), ("K18230707", "K18230783", "2027-05")])
def test_two_misread_digits_of_a_failed_batch_are_not_taken_for_its_neighbour(listed, read, expiry):
    """Found by the second red team: both lines were called "no match"."""
    from pathlib import Path
    from aushank.registry import Registry
    m = Matcher(Registry.held(Path(__file__).resolve().parents[1]), Channel(), Policy())
    for doubt in (None, *([p if a != b else 0.0005 for a, b in zip(listed, read)] for p in (0.1, 0.4))):
        d = m.decide([Reading(read, doubt, view="f")], expiry)
        assert d.status == "check" and listed in [c.entry.code for c in d.candidates]


def test_a_probability_that_is_no_number_is_not_certainty():
    m, nan = Matcher(small(), Channel(), Policy()), float("nan")
    assert m.scores([Reading("C2201", [nan] * 5)])[0] > m.scores([Reading("C2201", [0.0] * 5)])[0] and np.isfinite(m.scores([Reading("C22019", [nan] * 6)])).all()
    assert math.isclose(Channel().chance(Reading("C2", [0.0]), 1), Channel().sub)            # the list ends before the text


def test_the_app_says_when_only_some_lines_have_probabilities():
    from aushank import check
    from aushank.schema import BillReading
    m = Matcher(small(), Channel(), Policy())
    a, b, c = (line("ZZ90817", p=x) for x in (0.999, 0.99, 0.999))
    for k, x in enumerate((a, b, c)):
        x.index = k
    assert not {check.SOME_DOUBT, check.NO_DOUBT} & set(check.check(BillReading("x", [a, b, c]), m).to_dict()["warnings"])
    b.views["f"].cells["batch"] = Cell("ZZ90817")
    assert check.SOME_DOUBT in check.check(BillReading("x", [a, b, c]), m).to_dict()["warnings"]
    assert check.NO_DOUBT in check.check(BillReading("x", [b]), m).to_dict()["warnings"]


def two(patram, ocr, p=0.999, strip=None):
    """One line as Patram's page look and plain OCR read it, and an enlarged strip if there is one."""
    x = line(patram, p=p)
    if ocr:
        x.views["o"] = ReadLine({"batch": Cell(ocr, logprob=-0.01)})
    if strip:
        x.views["s0"] = ReadLine({"batch": Cell(strip, logprob=math.log(p), char_doubt=[1 - p] * len(strip))})
    return x


def test_where_the_two_readers_differ_comes_before_every_line_on_which_they_agree():
    m, rule = Matcher(small(), Channel(), Policy()), BY_NAME["disagree"].judge
    agree, unsure, differ, alone = (rule(x, m, None)[1] for x in (two("QQ7788", "QQ7788"), two("QQ7788", "QQ7788", 0.2), two("QQ7788", "QQ77B8"), two("QQ7788", None)))
    assert agree == alone < unsure < differ < ALWAYS                                           # no second opinion is no contradiction
    assert rule(two("C22017", "C22017"), m, None)[0] and rule(two("C22017", "C22O17X"), m, None) == (False, ALWAYS)          # one of them reads a listed number: a person looks


def test_the_hardest_rival_uses_every_look():
    m, one, every = Matcher(small(), Channel(), Policy()), BY_NAME["near_or_unsure"].judge, BY_NAME["near_or_unsure_all"].judge
    x = two("C22099", "C22018")
    assert every(x, m, None)[1] > one(x, m, None)[1]                                          # OCR reads a number beside a listed one, and the two differ
    assert every(two("QQ7788", "QQ7788", 0.6), m, None)[1] < one(two("QQ7788", "QQ7788", 0.6), m, None)[1]      # two looks agree: no doubt is left
    assert every(two("C22018", "C22O99", 0.9, "C22018"), m, None)[1] < ALWAYS and every(two("C22017", "C22017"), m, None)[0]
    assert {"disagree", "near_or_unsure_all"} <= set(ev.AGAINST)


def test_weighted_distance_counts_a_look_alike_as_half_an_edit():
    from aushank.methods import weighted_edits
    m = Matcher(small(), Channel(), Policy())
    assert list(weighted_edits(m, "C22017")) == [0.0, weighted_edits(m, "C22017")[1]]
    assert weighted_edits(m, "C22O17")[0] == 0.5 and weighted_edits(m, "C22917")[0] == 1.0 and weighted_edits(m, "C2201")[0] == 1.0


def test_linkage_counts_how_common_an_agreement_is_on_the_whole_list_in_a_mock_recall_too():
    from aushank import mock
    reg = Registry([Failed("Alpha", "C22017", "", "2024-05")] + [Failed("x", f"QZ{i:05d}", "", "2025-01") for i in range(300)])
    own = mock._matcher([reg.rows[0]], reg, Channel(), Policy())
    a, b = (BY_NAME["linkage"].judge(line("C22018", p=0.999), m, None)[1] for m in (own, Matcher(reg, Channel(), Policy())))
    assert abs(a - b) < 0.05


def test_at_equal_eye_checks_every_rule_sends_the_same_number_and_nothing_stopped_is_counted():
    from aushank.mock import Idle, Trial
    idle = [Idle("m", "d", False, float(i // 10), False) for i in range(100)]                       # ten lines share each score
    t = lambda need, stop=False, omitted=False: Trial("m", "d", 0, omitted, False, stop, need, False)      # noqa: E731
    got = ev.at_budget([t(9.0), t(8.0), t(7.0), t(-1.0, stop=True), t(ALWAYS), t(99.0, omitted=True)], idle, 15)
    assert list(got) == [0.0, 0.5, 1.0, 0.0, 0.0, 1.0]                                             # ten lines above 8, then 5 of the 10 at 8
    assert ev.at_budget([t(-5.0)], idle, 100)[0] == 0.0


def test_a_part_of_the_number_counts_for_ocr_and_never_for_patram():
    m = Matcher(Registry([Failed("Alpha", "T77213", "", "2024-05"), Failed("Beta", "FJXCX900", "", ""), Failed("Gamma", "ZQ1", "", "")]))
    from aushank import methods as mt
    assert list(mt.part_edits(m, "OMELT77213")) == [0, 8, 2] and list(mt.part_edits(m, "OMELT77218"))[0] == 1
    assert list(mt.with_parts(m, "OMELT77213"))[0] == 0.5 and list(mt.with_parts(m, "T77213"))[0] == 0      # the whole number costs nothing
    assert list(mt.with_parts(m, "X900"))[1] == 0.5 and list(mt.with_parts(m, "900"))[1] == 5              # three characters are too few to speak for a part
    seen = line("OMELT77213", "2024-05")
    ocr = Line(0, {"o": replace(seen.views["f"], view="o")})
    assert BY_NAME["ocr_part"].judge(ocr, m, None)[1] > 0 > -2 > BY_NAME["ocr"].judge(ocr, m, None)[1]
    assert BY_NAME["part_all"].judge(ocr, m, None)[1] == 0 and BY_NAME["part_all"].judge(seen, m, None) == BY_NAME["edits_all"].judge(seen, m, None)


def test_equal_eye_checks_mean_equal_people_whatever_a_rule_shows():
    """100 printed innocent lines. One rule shows 80 of them; the other shows all, and 20 rows that nobody printed. Five per 100 are five looks for both."""
    from aushank import mock
    I = lambda n, **k: [mock.Idle("m", "d", False, n if k.get("shown", True) else mock.NEVER, False, **k)]                 # noqa: E731
    few = [x for i in range(80) for x in I(float(i))] + [x for _ in range(20) for x in I(0.0, shown=False)]
    many = [x for i in range(100) for x in I(float(i))] + [x for i in range(20) for x in I(100.0 + i, printed=False)]
    trials = [mock.Trial("m", "d", i, False, False, False, float(i), False) for i in range(120)]
    sent = [120 - ev.at_budget(trials, x, 5).sum() for x in (few, many)]
    assert mock.innocent(few) == mock.innocent(many) == 100
    assert sent == [45.0, 5.0]                                                                       # above the fifth highest score: 75 and 115
    assert (mock.eye_rate(few, 75.0), mock.eye_rate(many, 100.0)) == (0.05, 0.20)                     # rows that nobody printed cost looks, and are not lines


def test_every_method_is_measured_by_the_same_printed_lines(make_doc, reg):
    from aushank import mock
    doc, _, _ = make_doc(52, "ruled", "clean_scan", n=5)
    t = [ReadLine({k: Cell(str(x[k])) for k in ("product", "batch", "expiry", "amount")}, "f") for x in doc.truth["lines"]]
    stray = ReadLine({"product": Cell("Stamp"), "batch": Cell("QQ1"), "amount": Cell("1.00")}, "o")
    b = BillReading("x", [Line(0, {"f": t[0]}), Line(1, {"f": t[1], "o": replace(t[1], view="o")}), Line(2, {"o": stray})])
    _, idle = mock.run(b, doc.truth, [BY_NAME[m] for m in ("near_expiry", "ocr", "lean")], reg, Channel(), Policy())
    by = {m: [x for x in idle if x.method == m] for m in ("near_expiry", "ocr", "lean")}
    assert {m: mock.innocent(x) for m, x in by.items()} == dict.fromkeys(by, 5)
    assert {m: (sum(x.shown for x in v), sum(not x.printed for x in v)) for m, v in by.items()} == {"near_expiry": (2, 0), "ocr": (2, 1), "lean": (3, 1)}


def test_a_reading_with_a_piece_of_the_next_cell_is_found_only_when_blocks_are_looked_for():
    reg = Registry([Failed("Alpha", "T77213", "", "2025-01")] + [Failed("x", f"QZ{i:05d}", "", "2025-01") for i in range(50)])
    for text in ("OMELT77213", "T7721312"):
        off, on = (Matcher(reg, Channel(), Policy(affix=a)).decide([Reading(text, None, None, "o")], "2025-01", "Alpha") for a in (0.0, 0.01))
        assert on.score > off.score
    patram = [Matcher(reg, Channel(), Policy(affix=a)).decide([Reading("OMELT77213", None, None, "f")], "2025-01", "Alpha").score for a in (0.0, 0.01)]
    assert patram[0] == patram[1]                       # Patram's readings are not touched


def test_the_slips_of_the_ocr_witness_touch_no_reading_of_patram():
    reg = small()
    old, new = Matcher(reg, Channel(), Policy()), Matcher(reg, Channel(), Policy(ocr={"sub": 0.005}))
    for r in (Reading("C22O17", [0.2] * 6, view="f"), Reading("C22O17", None, view="s")):
        assert list(old.scores([r])) == list(new.scores([r]))
    doubtful, sure = (Reading("C22O17", [p] * 6, view="o") for p in (0.4, 0.001))
    assert new.scores([sure])[0] < old.scores([sure])[0]                         # a reader that seldom swaps characters seldom did so here
    assert abs(new.scores([doubtful])[0] - old.scores([doubtful])[0]) < abs(new.scores([sure])[0] - old.scores([sure])[0])


def test_when_looks_are_short_the_number_on_the_list_comes_first_and_the_unreadable_line_before_the_unlikely_one():
    from aushank import methods as mt
    from aushank.mock import Trial
    m, judge = Matcher(small(), Channel(), Policy()), BY_NAME["doubt_page"].judge
    listed, unread = judge(line("C22017", "01/25"), m, None), judge(line(""), m, None)
    assert not listed[0] and listed[1] > unread[1] == ALWAYS
    t = [Trial("m", "d", 0, False, False, False, need, False) for need in (listed[1], 2.0, unread[1], -2.0, mt.NEVER)]
    need = [x.need for x in mt.queue(t, mt.EVEN)]
    assert need == sorted(need, reverse=True) and need[3:] == [-2.0, mt.NEVER] and need[1] > need[2]
    assert [x.need for x in mt.queue(t, math.inf)] == [x.need for x in t]
