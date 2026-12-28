from pathlib import Path

import numpy as np
import pytest

from aushank import codes, complete, tiles
from aushank.channel import ALPHABET, Channel, Reading, edit_distance, edit_distances
from aushank.match import CHECK, NO_MATCH, STOP, Matcher, Policy
from aushank.registry import Failed, Registry
from aushank.schema import BillReading, Cell, Line, ReadLine


ROOT = Path(__file__).resolve().parents[1]


def test_tiles_match_the_published_limits():
    s = tiles.seen(1240, 1754)                                 # A4 at 150 dpi
    assert (s.rows, s.cols) == (6, 4) and s.tiles <= 24
    assert tiles.seen(3000, 4000).scale < 0.4                   # a phone photo is shrunk to well under half
    assert tiles.best_zoom(3600, 380) > 2.4 * tiles.seen(3600, 2600).scale - 1e-6 or tiles.best_zoom(3600, 380) > 0.95
    for w, h in ((1450, 200), (900, 900), (3000, 260)):
        z = tiles.best_zoom(w, h)
        assert tiles.seen(int(w * z), int(h * z)).scale > 0.97  # a strip enlarged to the budget is not shrunk again


@pytest.mark.parametrize("raw,want", [("B.No. EE26A005", "EE26A005"), ("CT/25/663", "CT25663"), ("C 364", "C364"), ("B 82", "B82"), ("(N)252286", "N252286"), ("null", None), ("-", None), ("BNO123", "BNO123")])
def test_batch_cleaning(raw, want):
    assert codes.batch(raw) == want


@pytest.mark.parametrize("raw,want", [("03/23", "2023-03"), ("Mar-23", "2023-03"), ("31/03/2023", "2023-03"), ("2027-12", "2027-12"), ("NOV/2024", "2024-11"), ("13/27", None), ("", None)])
def test_expiry_cleaning(raw, want):
    assert codes.expiry(raw) == want


def test_fast_edit_distance_equals_the_slow_one(reg):
    rng = np.random.default_rng(0)
    for _ in range(60):
        c = reg.codes[rng.integers(len(reg))]
        t = "".join(ch if rng.random() > 0.2 else ALPHABET[rng.integers(36)] for ch in c)[rng.integers(2):]
        d = edit_distances(t, reg.columns, reg.lengths)
        j = rng.integers(len(reg))
        assert d[j] == edit_distance(reg.codes[j], t)


def test_channel_is_a_probability(reg):
    """Over all one-character codes, the chances of what can be read add up to at most one."""
    ch = Channel()
    m = np.array([[0]])
    total = sum(np.exp(ch.loglik(Reading(x), m.T, np.array([1])))[0] for x in ALPHABET)
    assert 0.9 < total <= 1.0


def test_channel_learns_confusions():
    ch = Channel.fit([("A8B", "A6B")] * 30 + [("A8B", "A8B")] * 70, "test")
    x = Matcher(Registry([Failed("p", "A8B"), Failed("p", "A3B")]), ch)
    s = x.scores([Reading("A6B")])
    assert s[0] > s[1]


R = Registry([Failed("Compound Sodium Lactate Injection", "EE26A005", "2026-01", "2027-12", list="central-2026-11"), Failed("Compound Sodium Lactate Injection", "EE26A008", "2026-01", "2027-12", list="central-2026-11"),
              Failed("Paracetamol Tablets", "305", "", "2027-05", list="central-2026-11")])


def test_stop_needs_a_second_key():
    m = Matcher(R)
    assert m.decide([Reading("EE26A005"), Reading("EE26A005")], "2027-12").status == STOP
    assert m.decide([Reading("EE26A005")], None, "SODIUM LACTATE COMPOUND INJ").status == STOP
    assert m.decide([Reading("EE26A005")], None, None).status == CHECK
    assert m.decide([Reading("EE26A005")], "2028-03").status == CHECK
    assert m.decide([Reading("EE26A005"), Reading("EE26A006")], "2027-12").status == CHECK


def test_doubt_reaches_the_list_only_when_it_matters():
    m = Matcher(R)
    assert m.decide([Reading("EE26AO05")], "2027-12").status == CHECK
    assert m.decide([Reading("E26A005")], "2027-12").status == CHECK          # a dropped character
    assert m.decide([Reading("XK7731")], "2027-12").status == NO_MATCH
    assert m.decide([], "2027-12").status == CHECK                             # unreadable goes to a person
    m.size = 6000                                                              # against a list of real length
    d = m.decide([Reading("305")], "2028-01")                                  # until 26 December this was cleared as another maker's batch. If the expiry is misread, that is a miss;
    assert d.status == CHECK and d.always                                      # looking costs nothing on the tuning bills: 0 of 160 printed numbers stand on a list
    assert m.decide([Reading("305")], "2027-05").status == STOP


def test_candidate_shows_where_the_doubt_is():
    d = Matcher(R).decide([Reading("EE26A00S")], "2027-12")
    assert (7, "5", "S") in d.candidates[0].differs


def test_longer_list_asks_for_stronger_evidence():
    a, b = Matcher(R), Matcher(R)
    b.size = 6000
    assert b.scores([Reading("EE26A005")])[0] < a.scores([Reading("EE26A005")])[0]


def _bill(amounts, printed=(), count=None, sno=None, rows=None):
    ls = [Line(i, {"f": ReadLine({"sno": Cell(str(sno[i]) if sno else str(i + 1)), "batch": Cell("X1"), "amount": Cell(None if a is None else f"{a:.2f}")})}) for i, a in enumerate(amounts)]
    return BillReading("b", ls, count, list(printed), rows)


def test_proof_that_no_line_was_skipped():
    assert complete.assess(_bill([100.5, 49.5], [150.0])).proven
    assert complete.assess(_bill([100.4, 49.9], [150.0])).proven                       # rounded to the rupee
    assert not complete.assess(_bill([100.5], [150.0])).proven                          # one of two lines is missing
    assert complete.assess(_bill([1, 2, 3], count=3)).proven
    c = complete.assess(_bill([1, 2], count=3))
    assert not c.proven and "3 items" in c.problems[0]
    assert not complete.assess(_bill([10, 20], [99.0], count=2)).proven                 # a count does not outweigh a wrong sum
    assert complete.assess(_bill([10, 20], [99.0], count=2, rows=2)).proven             # unless the rows of print agree as well
    assert not complete.assess(_bill([10, None], [10.0])).proven


def test_subtotal_of_one_tax_rate_is_not_the_total():
    b = _bill([40, 60], [118.0, 100.0], sno=[1, 2])                                     # the 18% line was skipped, and the 5% subtotal is printed as well
    b.class_amounts = [100.0, 18.0]
    c = complete.assess(b)
    assert not c.proven and "tax rate" in c.problems[0]
    b = _bill([40, 60, 18], [118.0], sno=[1, 2, 3])
    b.class_amounts = [100.0, 18.0]
    assert complete.assess(b).proven
    b.class_amounts = [118.0]
    assert complete.assess(b).proven                                                    # a single rate is the whole bill


def test_a_total_that_nobody_named_needs_a_second_sign():
    """An amount without words may be a subtotal. It counts only when image processing saw no further row of print."""
    b = _bill([40, 60], [], sno=[1, 2])
    b.loose_amounts = [118.0, 100.0]
    c = complete.assess(b)
    assert not c.proven and "without words" in c.problems[0]
    b.counted_rows = 3
    assert not complete.assess(b).proven
    b.counted_rows = 2
    assert complete.assess(b).proven


def test_lines_that_only_plain_ocr_saw_are_never_a_clean_answer():
    """Patram gave no table. The OCR lines may add up perfectly: the page still goes to a person."""
    b = _bill([100.5, 49.5], [150.0])
    assert complete.assess(b).proven
    for ln in b.lines:
        ln.views = {"o": ln.views["f"]}
    c = complete.assess(b)
    assert not c.proven and "plain OCR" in c.problems[0]


def test_free_goods_do_not_hide_behind_a_sum_that_agrees():
    assert not complete.assess(_bill([10, 20], [30.0], sno=[2, 3])).proven              # line 1 cost nothing and was skipped
    assert complete.assess(_bill([10, 20], [30.0], sno=[16, 17])).proven                # page two of a long bill
    assert not complete.assess(_bill([10, 20, 5], [35.0], sno=[1, 2, 4])).proven        # number 3 cost nothing and was skipped
    c = complete.assess(_bill([10, 20], [30.0], count=3))
    assert not c.proven and "costs nothing" in c.problems[-1]
    assert complete.assess(_bill([10, 20], [30.0], count=225)).proven                   # that count is packs, not lines
    assert complete.assess(_bill([10, 20, 5], [35.0], sno=[1, 8, 3])).proven            # a misread number is no gap


def test_policy_threshold_moves_the_balance():
    r = [Reading("EE26B0O5")]
    assert Matcher(R, policy=Policy(threshold=-50)).decide(r, "2027-12").status == CHECK
    assert Matcher(R, policy=Policy(threshold=50)).decide(r, "2027-12").status == NO_MATCH


def test_registry_reads_the_licensed_csv(tmp_path):
    f = tmp_path / "all.csv"
    f.write_text("month,product,batch,mfg,exp,manufacturer,manufacturer_address,state,reason,reason_cat,source,lab\n"
                 "2026-09,Gauze,GF-02,2026-04,2029-03,M,A,TN,Fails,x,CDSCO,L\n2024-07,Old,OLD1,2023-05,2024-10,M,,,,,State,\n2024-07,NoDate,D0368/23-24,,,M,,,,,State,\n", encoding="utf-8")
    r = Registry.from_blacklisted(f, since="2026-12")
    assert r.codes == ["GF02", "D03682324"] and r.as_of == "2026-09" and r.rows[0].expiry == "2029-03"


def test_public_benchmark_is_scored_by_its_own_rule():
    from aushank import bench
    label = {"brand": "Kimet XL 50", "qty": 10, "pack": 10, "amounts": [1126.1, 1103.58, 1236.0]}
    good = {"brand": "KIMET XL 50 TAB", "strips": 10, "units": None, "amount": 1103.6}
    assert bench.right_lines([label], [good]) == [True]
    assert bench.right_lines([label], [{**good, "strips": 11}]) == [False]                              # free strips counted as bought
    assert bench.right_lines([label], [{**good, "strips": None, "units": 100}]) == [True]
    assert bench.right_lines([label], [{**good, "amount": 1102.0}]) == [False]
    assert bench.right_lines([label, label], [good]) == [True, False]                                   # one item cannot serve two lines
    assert bench.same_medicine("Apln 5mg", "Apin 5mg") and not bench.same_medicine("Telma 40", "Crinis Gold")
    assert bench.is_optional("Testaheal cream", "TESTAHEAL 15 GM CRM")
    assert bench.parse_answer('{"items": [{"brand": "A", "strips": 0}]}') == []                         # the original refuses the whole answer too
    assert [x["brand"] for x in bench.not_read({"published": [label], "optional": ["Testolite H cream"]}, ["TESTOLITE-H 15GM CREAM", None])] == ["Kimet XL 50"]
    assert bench.mcnemar([True] * 9 + [False], [False] * 9 + [True]) == (9, 1, 0.021484375)


def test_benchmark_table_counts_dropped_pages_against_us():
    from aushank import evaluation as ev
    from aushank.reader import Doc
    label = lambda n: [{"brand": f"Medicine {n}", "qty": 2, "pack": 10, "amounts": [50.0 + n]}]          # noqa: E731
    docs = [Doc(f"blind-{n}", None, "bills", "bill", {"split": "blind", "published": label(n), "optional": [], "lines": []}) for n in range(3)]
    read = lambda n, qty: BillReading(f"blind-{n}", [Line(0, {"f": ReadLine({"product": Cell(f"MEDICINE {n} TAB"), "qty": Cell(qty), "amount": Cell(f"{50 + n}.00")})})])     # noqa: E731
    board = {"models": {"Big model": {"blind": {"blind-0": [True], "blind-1": [False], "blind-2": [False], "blind-9": [True]}}}}
    r = ev.benchmark([read(0, "2"), read(1, "2+1"), read(2, "3")], docs, board, [{"bill_id": "blind-9", "split": "blind", "why": "x", "benchmark_lines": 1}])["blind"]
    assert r["lines"] == 4 and r["readers"]["Patram, one look"]["right"] == 2 and r["leaderboard"]["Big model"] == 2
    assert r["paired"]["Patram, one look"]["Big model"] == {"only_this_reader": 1, "only_the_other": 1, "p": 1.0}
    assert "of 4" in ev.benchmark_markdown("blind", r)
    # The app's own route. Bill 0 adds up and carries a batch number, so the app never takes the second look that would have read its amount wrongly.
    calm, unsure = read(0, "2"), read(1, "2")
    for b, printed in ((calm, 50.0), (unsure, 99.0)):
        b.lines[0].views["f"].cells["batch"] = Cell("QQ77123")
        b.lines[0].views["s0"] = ReadLine({"product": Cell(b.lines[0].views["f"].get("product")), "qty": Cell("9"), "amount": Cell("9.00")}, "s0")
        b.lines[0].views["s1"] = b.lines[0].views["p0"] = b.lines[0].views["s0"]
        b.printed_amounts = [printed]
    r = ev.benchmark([calm, unsure], docs[:2], board, [], Matcher(R))["blind"]
    assert r["readers"]["Patram, one look"]["right"] == 2 and r["readers"]["Aushank, all looks"]["right"] == 0
    assert r["readers"][ev.AS_RUN]["right"] == 1 and [k for k, v in r["readers"].items() if v["kind"] == "ours"] == [ev.AS_RUN]


def test_the_answer_names_the_months_it_covers(tmp_path):
    """No match against lists that end in September must not sound like no match in November."""
    one = lambda *m: Registry([Failed("p", f"AB{i}77", "", "2028-01", list=x) for i, x in enumerate(m)])                                # noqa: E731
    assert one("central-2026-08", "state-2026-09", "central-2026-10").coverage == "August 2026 to October 2026"
    assert one("central-2025-06", "state-2026-11").coverage == "only June 2025 and November 2026"
    assert one("central-2026-11").coverage == "November 2026" and one("mock").coverage == "one list without a date"
    assert one(*[f"central-2026-{m:02d}" for m in (1, 2, 3, 4, 5, 7)]).coverage == "January 2026 to July 2026, 1 month missing"
    for d in ("configs", "data/registry"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "configs/policy.json").write_text((ROOT / "configs/policy.json").read_text(encoding="utf-8"), encoding="utf-8")
    one("state-2025-06").save(tmp_path / "data/registry/nsq_sample.csv")
    Registry([Failed("late", "LATE26", "", "2028-01", list="central-2026-10")]).save(tmp_path / "data/registry/late_2026.csv")
    held = Registry.held(tmp_path)
    assert "LATE26" in held.codes and "AB077" in held.codes                                                           # the sample stands in, and the late lists come with it
    Registry([Failed("now", "NOW123", "", "2028-01", list="cdsco-2026-09")]).save(tmp_path / "data/registry/failed.csv")
    Registry([Failed("now", "NOW123", "", "2028-01", list="cdsco-2026-09"), Failed("old", "OLD123", "", "2023-01", list="cdsco-2026-08")]).save(tmp_path / "data/registry/failed_all.csv")
    (tmp_path / "data/registry/failed.meta.json").write_text('{"months": ["2026-08", "2026-09"]}', encoding="utf-8")
    held, old = Registry.held(tmp_path), Registry.held(tmp_path, old_bills=True)
    assert sorted(held.codes) == ["LATE26", "NOW123"] and sorted(old.codes) == ["LATE26", "NOW123", "OLD123"]
    assert held.coverage == "August 2026 to October 2026"                                                             # August was held, although all its batches have expired


def test_the_complete_lists_of_october_and_november_are_in_the_kit():
    r = Registry.load(ROOT / "data/registry/late_2026.csv")
    n = {x: len({(y.product, y.maker, y.reason, y.source, y.expiry) for y in r.rows if y.list == x}) if x.startswith("central") else sum(y.list == x for y in r.rows) for x in r.lists}      # entries: one may hold two batches
    assert n["central-2026-11"] == 53 and n["state-2026-11"] >= 245 and n["state-2026-10"] >= 280 and n["central-2026-10"] >= 36
    assert all(x.expiry and x.source.startswith("https://") for x in r.rows)


def test_a_batch_number_broken_over_two_lines_of_the_official_list_can_be_printed():
    """17 of the 2,376 entries are like this. One of them stopped the whole set of invented bills."""
    from aushank.registry import Failed
    from aushank.synth import bills
    b = bills.make("broken", 5, ["8456667\n6"], "ruled", 3, plant=[Failed("X", "T-2611\n36", expiry="2027-01")])
    assert sorted(len(x["batch"]) for x in b.lines) == [8, 8, 8] and "T-261136" in [x["batch"] for x in b.lines]
    assert bills.draw(b, 1200).image.width == 1200


def test_two_looks_that_disagree_point_at_the_place(reg):
    """The person has to see which character is in doubt, also when one of the two looks is exactly the listed number."""
    from aushank.channel import Reading
    from aushank.match import CHECK, Matcher
    e = next(r for r in reg.rows if len(r.code) >= 7 and r.code[-1] == "5" and r.expiry)
    d = Matcher(reg).decide([Reading(e.code), Reading(e.code[:-1] + "6")], e.expiry)
    assert d.status == CHECK and d.candidates[0].entry.code == e.code and d.candidates[0].differs == [(len(e.code) - 1, "5", "6")]


def test_an_answer_that_may_be_another_text_is_looked_at_again_and_then_goes_to_a_person():
    """GST4608 was read as INV2024001, at a probability of 0.14 to 0.28. Nothing on the list looks like that, so a comparison of characters calls it "no match"."""
    import math
    from aushank import check
    from aushank.methods import unsure
    look = lambda text, p: ReadLine({"batch": Cell(text, logprob=math.log(p) if p else None)})                           # noqa: E731
    line = lambda **views: Line(1, {k: look(*v) for k, v in views.items()})                                                # noqa: E731
    careful, usual = Matcher(R, policy=Policy(threshold=-2.0)), Matcher(R)
    guess = line(f=("INV2024001", 0.14))
    d = check.line_decision(guess, careful)
    assert check.hardly_read(guess) and d.status == CHECK and "very unsure" in d.reasons[0] and check.line_decision(guess, usual).status == NO_MATCH       # the calibration bills decide how careful
    for calm in (line(f=("INV2024001", 0.97)), line(f=("INV2024001", None)), line(f=("INV2024001", 0.14), o=("INV2024001", 0.9)), line(f=("INV2024001", 0.14), s1=("GST4608", 0.95))):
        assert not check.hardly_read(calm) and check.line_decision(calm, careful).status == NO_MATCH
    assert check.line_decision(line(f=("EE26A005", 0.1)), usual).status == CHECK and check.line_decision(line(f=("EE26A005", 0.1)), usual).always          # on the list as read: a person looks in any case
    assert unsure(BillReading("a", [guess])) and Channel().another(None) == 0 and Channel().another(math.log(0.1)) > 0.3 > 0.05 > Channel().another(math.log(0.35))
    assert Channel.allow_for(3.0, 0.0) == 3.0 and abs(Channel.allow_for(-50.0, 0.2) - math.log(0.2)) < 1e-9 and Channel.allow_for(3.0, 0.2) < 3.0
