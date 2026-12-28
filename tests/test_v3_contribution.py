"""scripts/v3/contribution.py on small invented examples whose results can be worked out by hand."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def C(monkeypatch):
    """The frozen program behind it changes the pairing for its own process. Here everything is put back afterwards, so that no other test sees it."""
    from aushank import mock
    from aushank.schema import BillReading
    was = mock.pairs, BillReading.only
    monkeypatch.syspath_prepend(str(ROOT / "scripts/rigour"))
    monkeypatch.syspath_prepend(str(ROOT / "scripts/v3"))
    monkeypatch.syspath_prepend(str(ROOT))
    import contribution
    yield contribution
    mock.pairs, BillReading.only = was


def test_two_by_two(C):
    r = C.four_of(90, 4, 4, 2)                                                    # phi = (90*2 - 4*4) / (94 * 6)
    assert r["phi"] == pytest.approx(164 / 564) and r["patram_wrong_rescued"] == pytest.approx(100 * 4 / 6) and r["ocr_wrong_rescued"] == pytest.approx(100 * 4 / 6)
    assert r["odds_ratio"] == pytest.approx(90.5 * 2.5 / (4.5 * 4.5))
    assert C.four_of(81, 9, 9, 1)["phi"] == pytest.approx(0)                      # one in ten each, one in a hundred both: independent


def test_kinds(C):
    from aushank.schema import Cell, ReadLine
    row = ReadLine({"batch": Cell("AB1234"), "expiry": Cell("2027-05"), "qty": Cell("10"), "amount": Cell("250.00")})
    said = {None: "blank", "3004": "another cell", "30049099": "another cell", "05/27": "another cell", "CD5678": "number of another row", "KUVAAB1234": "stuck on", "ABI234": "look-alike",
            "AB134": "lost or added", "AB1934": "other character", "XY98765Q": "other text"}
    assert {k: C.what_happened("AB1234", k, row, {"CD5678"}) for k in said} == said


def test_v2_waits_for_its_result(C, tmp_path, monkeypatch):
    monkeypatch.setattr(C, "ROOT", tmp_path)
    monkeypatch.setattr(C, "v2_bills", lambda: pytest.fail("V2 would have been opened"))
    monkeypatch.setattr(sys, "argv", ["contribution.py", "v2"])
    with pytest.raises(SystemExit, match="V2 is scored first"):
        C.main()
    for f in ("results/rigour/v2_comparison.json", "results/v3/contribution_v2.json"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text(json.dumps({}))
    with pytest.raises(SystemExit, match="computed already"):
        C.main()
