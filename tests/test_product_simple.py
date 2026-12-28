"""What a person sees (product/simple.py) is what the scorer counts (scripts/v3/v3_on_bills.py). Recorded replies, no model."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3")]
if not (ROOT / "scripts/v3/v3_on_bills.py").exists() or not (ROOT / "v3data/recordings/challenge-development.jsonl").exists():
    pytest.skip("recordings are not here", allow_module_level=True)

from aushank import mock                                                          # noqa: E402
from aushank.backends import Replay                                               # noqa: E402
from aushank.match import Matcher                                                 # noqa: E402
from aushank.reader import Doc                                                    # noqa: E402
from aushank.schema import BillReading                                            # noqa: E402

_own = BillReading.only, mock.pairs
import v3_on_bills as v                                                           # noqa: E402
from product import simple                                                        # noqa: E402

_scorer = BillReading.only, mock.pairs                                            # the scorer of V3 replaces both for its whole process. Here only while these tests run, or later test files check other code than ours
BillReading.only, mock.pairs = _own


@pytest.fixture(autouse=True)
def the_scorer(monkeypatch):
    monkeypatch.setattr(BillReading, "only", _scorer[0])
    monkeypatch.setattr(mock, "pairs", _scorer[1])


def pages():
    rows = [json.loads(x) for x in (ROOT / "v3data/challenge-development/manifest.jsonl").read_text(encoding="utf-8").splitlines()]
    return rows[:14]


@pytest.mark.parametrize("row", pages(), ids=lambda r: r["doc_id"])
def test_shown_is_what_is_scored(row):
    from scripts import draw_development
    if why := draw_development.draw():
        pytest.skip(why)
    reg, ch, pol = v.tools()
    m, doc = Matcher(reg, ch, pol), Doc(row["doc_id"], ROOT / "v3data/challenge-development" / row["image"], "challenge-development")
    a = simple.check(Replay(None, ROOT / "v3data/recordings/challenge-development.jsonl", "replay"), doc, m)
    assert not a.failed
    from aushank.reader import Reader
    bill = Reader(Replay(None, ROOT / "v3data/recordings/challenge-development.jsonl", "replay"), simple.config()).read([doc])[0].only("fo")
    assert len(a.lines) == len(bill.lines)                                         # nothing that a reader gave is hidden
    truth = {"doc_id": row["doc_id"], "lines": [{k: x.get(k) for k in ("sno", "product", "batch", "expiry", "qty", "amount")} for x in row["truth"]["lines"]]}
    trials, idle = mock.run(bill, truth, [v.s.RULES[1]], reg, ch, pol)
    looks = int(mock.reviewed([x for x in idle], v.s.TAUS["fo_part"]).sum())
    mine = sum(x.says == simple.LOOK for x in a.lines)
    hidden = sum(x.omitted for x in trials)                                        # the scorer adds nothing for lines that nobody read
    assert mine == looks, (mine, looks, hidden)


def test_nothing_read_is_never_a_clear_page():
    reg, ch, pol = v.tools()
    empty = BillReading(doc_id="x", lines=[])
    a = simple.from_reading(empty, Matcher(reg, ch, pol))
    assert a.count_page and a.lines == [] and "Nothing" in a.why_count
