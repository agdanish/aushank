"""scripts/v3/metrics.py on small invented examples whose results can be worked out by hand."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]

import metrics as M                                                               # noqa: E402

from aushank.schema import Cell, Line, ReadLine                                   # noqa: E402


@pytest.fixture(autouse=True)
def frozen_scorer(monkeypatch):
    """Another test file loads the scorer that counts "as shown", which changes the frozen one for the whole process. Here its own function is wanted, in any order of the tests."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("v3_score_as_frozen", ROOT / "scripts/v3/v3_score.py")
    fresh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fresh)
    monkeypatch.setattr(M.v3_score, "_pointed", fresh._pointed)


def row(batch, product="PARACETAMOL 500", amount="10.00", expiry="05/27", sno=None, view="f", logprob=None):
    return ReadLine({"sno": Cell(sno), "product": Cell(product), "batch": Cell(batch, logprob=logprob), "expiry": Cell(expiry), "amount": Cell(amount)}, view)


def test_curve_by_hand():
    c = M.Curve([0.1, 0.2, 0.3, 0.4], [0, 0, 1, 1])                               # the two wrong lines are the riskiest: 0, 0, 1 of 3, 2 of 4
    assert [c.at(v) for v in (50, 75, 100)] == pytest.approx([0, 100 / 3, 50])
    assert c.area() == pytest.approx(100 * (0 + 0 + 1 / 3 + 1 / 2) / 4)
    worst = M.Curve([4, 3, 2, 1], [0, 0, 1, 1])                                   # the wrong ones are kept first: 1, 1, 2 of 3, 2 of 4
    assert worst.area() == pytest.approx(100 * (1 + 1 + 2 / 3 + 1 / 2) / 4)
    level = M.Curve([7, 7, 7, 7], [1, 0, 0, 1])                                   # no order at all: half are wrong wherever one cuts
    assert [level.at(v) for v in (25, 50, 100)] == pytest.approx([50, 50, 50]) and level.area() == pytest.approx(50)


def test_a_page_drawn_twice_counts_twice():
    risk, wrong = [0.1, 0.2, 0.3], [0, 1, 0]
    a, b = M.Curve(risk, wrong).weigh(np.array([1, 2, 0])), M.Curve([0.1, 0.2, 0.2], [0, 1, 1])
    assert a.area() == pytest.approx(b.area()) and a.at(100) == pytest.approx(200 / 3)


def test_character_errors_and_rows():
    printed = [row("AB1234", "PARACETAMOL 500", "10.00"), row("CD5678", "AZITHROMYCIN 250", "20.00"), row("EF9012", "CETIRIZINE 10", "30.00")]
    shown = [row("AB1Z34", "PARACETAMOL 500", "10.00"), row("CD-5678", "AZITHROMYCIN 250", "21.00")]      # one character changed; the number right and the amount wrong; the third is not shown
    c = M.read_score(printed, shown, [True, True, False])
    assert (c["cer"], c["cer_n"]) == (1, 12)
    assert (c["batch"], c["batch_n"], c["legible"], c["legible_n"], c["amount"], c["expiry"]) == (1, 3, 1, 2, 1, 2)
    assert (c.get("line", 0), c["not_shown"], c.get("not_printed", 0), c.get("rows_right", 0)) == (0, 1, 0, 0)
    c = M.read_score(printed, [*printed, row("ZZ7777", "OMEPRAZOLE 20", "99.00")], [True] * 3)
    assert (c["line"], c["not_shown"], c["not_printed"], c["rows_right"], c["cer"]) == (3, 0, 1, 0, 0)
    c = M.read_score(printed, [row("AB1234", amount=None)], [True] * 3, ("batch", "expiry"))               # a page without an amount column
    assert c["line"] == 1 and "amount_n" not in c
    c = M.read_score(printed[:1], [row(None)], [True])                                                     # a row without a number has lost all its characters
    assert (c["cer"], c["cer_n"], c["batch"]) == (6, 6, 0)


def test_kinds():
    assert M.kind("AB1234", "ABI234") == "look-alike" and M.kind("AB1234", "AB1934") == "other character"
    assert M.kind("AB1234", "AB134") == "lost" and M.kind("AB1234", "AB12234") == "added"
    assert M.kind("BK63705", "KUVABK63705") == "stuck on" and M.kind("AB1234", "AX134") == "mixed"


def page(name, lines, f, o, both, same, cases=()):
    return {"page": name, "same": {"lines": lines, "patram_wrong": f, "ocr_wrong": o, "both_wrong": both, "same_wrong": same, "kinds": {"f": ["lost"] * f, "o": ["added"] * o}, "cases": list(cases)}}


def test_same_wrong_against_independent_failures():
    one = {"line": 1, "printed": "AB1234", "both_read": "ABI234", "kind": "look-alike", "legible": True, "caught_by": ["v3", "near_expiry"]}
    rows = [page("a", 10, 2, 5, 2, 1, [one]), page("b", 10, 0, 0, 0, 0)]
    r = M.together(rows, M.draws(2))
    assert (r["lines"], r["same_wrong"]["count"], r["both_wrong"]["count"]) == (20, 1, 2)
    assert r["expected_both_wrong"] == 0.5 and r["expected_by_page"] == 1.0       # 2 x 5 / 20, and inside the page 2 x 5 / 10
    assert r["times_expected"]["both_wrong"]["times"] == 4 and r["same_wrong_times_expected_by_page"]["times"] == 1
    assert r["kinds"]["same_wrong"] == {"look-alike": 1} and r["caught"]["v3"] == 1 and r["caught"]["fo_part"] == 0


def test_risk_of_one_line():
    def ln(f, o, lp):
        return Line(0, {k: v for k, v in (("f", row(f, logprob=lp)), ("o", row(o, view="o"))) if v.get("batch")})
    sure, unsure = ln("AB1234", "AB1234", np.log(0.9)), ln("AB1234", "AB1Z34", np.log(0.9))
    assert M.token_risk(sure) == pytest.approx(0.1) == M.token_risk(unsure)
    assert M.agreement_risk(sure) == pytest.approx(0.1) and M.agreement_risk(unsure) == pytest.approx(2.1)
    alone = ln("AB1234", None, np.log(0.4))
    assert M.agreement_risk(alone) == pytest.approx(2.6)                                                    # nobody confirms it
    assert M.token_risk(ln(None, "AB1234", None)) == 3.0 > M.token_risk(alone)


def test_share_and_difference():
    pick = M.draws(4)
    assert pick.shape == (4000, 4) and (pick == M.draws(4)).all()
    s = M.share([1, 0, 1, 0], [10, 10, 10, 10], pick)
    assert s["per_100"] == 5 and s["low"] == 0 and s["high"] == 10
    none = M.share([0, 0, 0, 0], [10, 10, 10, 10], pick)
    assert none["high"] == 0 and none["pages_at_most"] == pytest.approx(100 * (1 - 0.05 ** 0.25), abs=0.1)
    d = M.apart([1, 1, 1, 1], [10] * 4, [0] * 4, [10] * 4, pick)
    assert (d["difference"], d["low"], d["high"]) == (10, 10, 10)
    assert M.share([0, 0], [0, 0], M.draws(2))["per_100"] is None


def test_an_open_place_points_only_with_enough_places():
    place = lambda kind: type("P", (), {"kind": kind, "line": None})()                                      # noqa: E731
    assert M._pointed([place("room")], {3}) == {3} and M._pointed([place("room")], {3, 4}) == set() and M._pointed([place("line")], {3}) == set()
    assert M._pointed([place("line")], {3, 4}, {4, 9}) == {4}                                               # the line that was taken out is the one asked about


def test_confirm_refuses(tmp_path, monkeypatch):
    monkeypatch.setattr(M, "ROOT", tmp_path)
    monkeypatch.setattr(M, "collect", lambda parts: pytest.fail("a locked page would have been opened"))
    monkeypatch.setattr(sys, "argv", ["metrics.py", "confirm"])
    with pytest.raises(SystemExit, match="REFUSED"):
        M.main()
    (tmp_path / "results/v3").mkdir(parents=True)
    (tmp_path / "results/v3/confirm.json").write_text("{}")
    (tmp_path / "results/v3/metrics_confirm.json").write_text("{}")
    with pytest.raises(SystemExit, match="computed already"):
        M.main()
