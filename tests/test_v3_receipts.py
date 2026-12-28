"""V3 receipts: the definition of a row, the rules, and the lock. No pictures, no model."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]

from v3 import receipts as R                                       # noqa: E402

LABEL = {"gt_parse": {"menu": [{"nm": "MILK TEA (L)", "cnt": "1", "price": "24,000", "sub": [{"nm": "JELLY", "price": "4,000"}, {"nm": "less ice"}, {"nm": "straw", "price": "0"}]},
                               {"nm": "RICE BOWL", "cnt": "2", "unitprice": "@15.000", "price": "30.000"}, {"nm": "=*LARGE*=", "cnt": "2"}],
                      "sub_total": {"subtotal_price": "58,000"}, "total": {"total_price": "58,000", "cashprice": "100,000"}}}
GOOD = [("MILK TEA (L)", 24000.0), ("JELLY", 4000.0), ("RICE BOWL", 30000.0)]
TOTALS = json.dumps({"amounts": [{"label": "SUB TOTAL", "amount": "58,000"}, {"label": "TOTAL", "amount": "58,000"}, {"label": "CASH", "amount": "100,000"}]})


def page(*lines):
    """OCR of a made-up receipt: (name, price) a line, prices end at 400."""
    words, rows = [], []
    for k, (n, p) in enumerate(lines):
        y = 100 + 30 * k
        words += [[n, 20, y, 20 + 9 * len(n), y + 18, 0.99], [p, 400 - 10 * len(p), y, 400, y + 18, 0.99]]
        rows.append({"band": [y, y + 18], "ink": [0.3] * 48})
    return {"doc_id": "x", "size": [420, 600], "words": words, "rows": rows, "column": [[r["band"][0], r["band"][1]] for r in rows]}


OCR = page(("1 MILK TEA (L)", "24,000"), ("JELLY", "4,000"), ("2 RICE BOWL", "30.000"), ("SUB TOTAL", "58,000"), ("CASH", "100,000"))
READ = [R.Read(*x) for x in GOOD]


def test_definition():
    assert [i.name for i in R.items(LABEL) if i.row] == ["MILK TEA (L)", "JELLY", "RICE BOWL"]
    assert [i.name for i in R.items(LABEL) if i.zero] == ["straw"]


def test_a_right_list_with_or_without_remarks():
    assert not R.compare(LABEL, GOOD).wrong
    c = R.compare(LABEL, [*GOOD, ("less ice", None), ("straw", 0.0)])
    assert not c.wrong and c.zero == (1, 1)


def test_each_error_has_its_name():
    assert len(R.compare(LABEL, GOOD[1:]).missing) == 1
    assert R.compare(LABEL, [*GOOD, GOOD[2]]).repeated
    assert R.compare(LABEL, [*GOOD, ("CASH", 100000.0)]).totals
    assert R.compare(LABEL, [("MILK TEA (L) JELLY", 4000.0), GOOD[2]]).merged
    assert R.compare(LABEL, [*GOOD, ("Fried Noodles", 21000.0)], "MILK TEA").nowhere
    assert R.compare(LABEL, [*GOOD, ("Table seven", None)], "Table seven").other
    assert R.compare(LABEL, [GOOD[0], GOOD[1], ("RICE BOWL", 80000.0)]).wrong_price


def test_totals_are_set_aside():
    keep, aside = R.only_items([*READ, R.Read("Sub Total", 58000.0), R.Read("something under it", 5.0)])
    assert keep == READ and len(aside) == 2


def test_inventory_without_headings():
    inv = R.inventory(OCR)
    assert [r.price for r in inv.rows] == [24000, 4000, 30000] and inv.ended and not inv.faint


def test_rules_see_what_they_should():
    ok = R.judge(READ, TOTALS, R.inventory(OCR))
    assert all(ok.values())
    cut = R.judge(READ[:2], TOTALS, R.inventory(OCR))
    assert not any(cut.values())
    both = {**OCR, "words": [w for w in OCR["words"] if w[2] != 160]}                          # OCR loses the row too, the ink stays
    j = R.judge(READ[:2], TOTALS, R.inventory(both))
    assert j["same_count"] and j["arithmetic_or_same_count"] and not j["ledger"] and not j["arithmetic"]
    free = R.judge(READ[:2], TOTALS, R.inventory(both), adds_up=True)
    assert free["arithmetic"] and not free["ledger"]
    assert not any(R.judge([], TOTALS, R.inventory(OCR)).values())


def test_the_locked_part_stays_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(R, "LOCKS", tmp_path / "none.json")
    with pytest.raises(SystemExit, match="REFUSED"):
        R.load("locked")


def test_an_uncommitted_lock_file_opens_nothing(tmp_path, monkeypatch):
    (tmp_path / "docs").mkdir()
    f = tmp_path / "docs/l.json"
    f.write_text(json.dumps({"files": {}}))
    monkeypatch.setattr(R, "ROOT", tmp_path)
    monkeypatch.setattr(R, "LOCKS", f)
    assert "not committed" in R.closed()[0]


def test_the_sample_holds_only_names_and_hashes():
    if not R.LOCKED.exists():
        pytest.skip("not chosen yet")
    d = json.loads(R.LOCKED.read_text(encoding="utf-8"))
    ids = [x["doc_id"] for x in d["sample"]]
    assert len(ids) == len(set(ids)) == R.SAMPLE and ids == sorted(ids, key=R.mark)
    assert all(set(x) == {"doc_id", "picture", "label"} and len(x["picture"]) == len(x["label"]) == 64 for x in d["sample"])
    assert not {x[0] for x in d["passed_over"]} & set(ids)
