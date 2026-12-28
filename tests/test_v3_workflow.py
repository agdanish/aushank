"""The plan and the arithmetic of docs/v3/WORKFLOW_PROTOCOL.md, on invented names."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "scripts/v3/workflow.py").exists():
    pytest.skip("not in the public copy", allow_module_level=True)
sys.path[:0] = [str(ROOT), str(ROOT / "scripts/v3")]

import workflow as w                                                              # noqa: E402

BILLS = [(f"p{k:03d}", {"lines": [{"batch": f"AB{k:03d}{i:02d}7", "expiry": "2028-0" + str(1 + i % 9)} for i in range(3 + k % 10)]}) for k in range(60)]


def test_the_plan_is_fair():
    p = w.plan(BILLS, w.PAIRS)
    assert p == w.plan(BILLS, w.PAIRS) and len(p) == 40 and len({x["bill"] for x in p}) == 40
    for k in range(20):
        a, b = (x for x in p if x["pair"] == k)
        assert a["kind"] == b["kind"] and abs(a["lines"] - b["lines"]) <= 1 and a["turn"] == b["turn"]
    truth = dict(BILLS)
    for x in p:
        printed = [z["batch"] for z in truth[x["bill"]]["lines"]]
        assert x["kind"] != "listed" or x["entry"][0] == printed[x["line"]]
        assert x["kind"] != "neighbour" or x["entry"][0] not in printed
        assert (x["kind"] == "none") == (x["entry"] is None)
    one, two = w.sequence(p, 1), w.sequence(p, 2)
    way = [{x["bill"]: y for x, y in s} for s in (one, two)]
    assert all(way[0][b] != way[1][b] for b in way[0]) and sorted(way[0].values()).count("hand") == 20
    first = [one[i][1] for i in range(0, 40, 2)]
    assert first.count("hand") == 10 and {x["kind"] for x, y in one if y == "hand"} == {"listed", "neighbour", "none"}


def test_the_arithmetic():
    a = []
    for k in range(20):
        for way, sec in (("hand", 80 + k), ("tool", 20 + k)):
            a.append({"pair": k, "way": way, "seconds": sec, "lines": 5, "kind": "listed" if k < 10 else "none", "answer": 1, "right": k < 9, "left_the_page": 0})
    r = w.result(a)
    assert r["tool_against_hand"]["pairs"] == 20 and 0.2 < r["tool_against_hand"]["low"] < r["tool_against_hand"]["time_ratio"] < 0.5 and r["tool_against_hand"]["p"] < 0.001
    assert r["hand"]["listed_and_named"] == 9 and r["tool"]["false_alarms"] == 10
    assert "tool_against_hand" not in w.result(a[:8])
