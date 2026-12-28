"""The V3 challenge pages: truth against picture, the seal of the locked part, the marks of the printed sheets, failure injection. Development seeds only; no model."""
from __future__ import annotations

import importlib.util
import json
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from aushank import codes                                               # noqa: E402
from aushank.schema import BillReading, Cell, Line, ReadLine            # noqa: E402
from v3 import challenge as c                                           # noqa: E402

MANIFEST = ROOT / "v3data/challenge-development/manifest.jsonl"
DEV = [json.loads(x) for x in MANIFEST.read_text(encoding="utf-8").splitlines()]
TRUTH = [r["truth"] for r in DEV]


def test_parts_are_balanced_and_seeds_stay_in_their_range():
    for part, (first, n) in c.PARTS.items():
        plan = c.plan(part)
        assert len(plan) == n and set(Counter(f for f, _ in plan).values()) == {n // 12}
        assert all(len({f for f, _ in plan[i:i + 12]}) == 12 for i in range(0, n, 12))              # a stopped run is balanced
        assert first + n * c.STEP <= first + 1000
    assert c.PRINT_FIRST == 20272000 and c.SHEETS * c.PRINT_STEP <= 100
    assert all(20270000 <= t["seed"] <= 20270999 for t in TRUTH)


def test_a_page_is_drawn_again_to_the_pixel():
    k = next(i for i, t in enumerate(TRUTH) if t["family"] == "thin")
    img, t = c.page("development", k)
    assert (c.mark(img), c.mark(t)) == (DEV[k]["pixels"], DEV[k]["truth_mark"]) and json.loads(json.dumps(t)) == TRUTH[k]


def test_the_generator_is_left_as_it_was():
    from aushank.synth import bills
    old = bills._fmt
    with pytest.raises(RuntimeError), c._own_cells():
        assert bills._fmt is not old
        raise RuntimeError
    assert bills._fmt is old
    seal = json.loads((ROOT / "LOCKS.json").read_text(encoding="utf-8"))
    import hashlib
    for f in ("bills", "damage", "fonts"):
        f = f"src/aushank/synth/{f}.py"
        assert seal[f] == hashlib.sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def test_truth_adds_up_and_says_what_the_family_is():
    for t in TRUTH:
        L, hit = t["lines"], [x for x in t["lines"] if x["target"]]
        if t["amount_total"] is not None:
            assert abs(sum(x["amount"] for x in L) - t["amount_total"]) < 0.01
        assert t["item_count"] in (None, len(L)) and t["ink_rows"] == len(L) + len(t["more_ink"])
        assert all(codes.batch(x["batch"]) for x in L) and all((x["amount"] == 0) == x["free"] for x in L)
        kind = t["family"], t["variant"]
        assert bool(hit) == (kind[0] != "clean")
        if kind[0] in ("faint_free", "free_row"):
            assert all(x["free"] for x in hit)
        if kind[0] == "faint_priced":
            assert not any(x["free"] for x in hit)
        if kind[0] == "thin":
            assert 1 <= len(L) <= 3 and t["params"]["high_after_trimming"] < 112 and t["params"]["wide_after_trimming"] > 1300 and t["amount_total"] is None
        if kind[1] in ("batch_priced", "batch_free", "two_expiries"):
            assert len({x["batch"] for x in hit}) == 1 and len({x["expiry"] for x in hit}) == 1 + (kind[1] == "two_expiries")
        elif kind[0] != "clean":
            assert len({x["batch"] for x in L}) == len(L)
        if kind[1] in ("product", "product_apart"):
            assert len({x["product"] for x in hit}) == 1 and len({x["batch"] for x in hit}) == 2
        if kind[1] == "short":
            assert all(3 <= len(x["batch"]) <= 5 for x in L)
        if kind[1] == "lookalike" and (at := t["params"].get("differ_in_one_sign")):
            assert sum(a != b for a, b in zip(*(L[i]["batch"] for i in at))) == 1
        if kind[1] == "no_expiry":
            assert all(x["expiry"] is None for x in hit)
        if kind[1] == "wrapped":
            assert len(t["more_ink"]) == 1
        if kind[0] == "maker_beside":
            assert t["layout"] == "open"


def test_places_in_the_truth_lie_on_print():
    for t, r in zip(TRUTH, DEV):
        f = MANIFEST.parent / r["image"]
        if not f.exists():
            pytest.skip("the pictures are not on this computer: python scripts/v3/make_challenge.py development")
        g = np.asarray(Image.open(f).convert("L")).astype(int)
        for x in t["lines"]:
            if x["legible"] == "no" or t["family"] == "row_damage":
                continue
            q = np.array(x["batch_quad"])
            (x0, y0), (x1, y1) = q.min(0).astype(int), q.max(0).astype(int) + 1
            cell = g[max(0, y0):y1, max(0, x0):x1]
            assert np.median(cell) - np.percentile(cell, 2) > 10, (t["doc_id"], x["sno"])


def test_rule_of_what_can_be_read():
    """Paler print, blur and missing strokes lower the value; the same strokes in full black pass."""
    from PIL import ImageDraw
    from aushank.synth.fonts import font
    import cv2
    im = Image.new("L", (200, 40), 0)
    ImageDraw.Draw(im).text((10, 5), "AB1234", font=font("sans", 24), fill=255)
    w = np.asarray(im).astype(np.float32) / 255
    noise = np.random.default_rng(1).normal(0, 2, w.shape)
    see = lambda depth, picture=None: c.legible(245 - depth * (w if picture is None else picture) + noise, w, 6)      # noqa: E731
    assert see(220)["legible"] == "yes" and see(30)["legible"] == "yes" and see(10)["legible"] == "no"
    assert abs(see(100)["mean"] - 100) < 5
    assert see(220, cv2.GaussianBlur(w, (0, 0), 6))["legible"] == "no"
    worn = w.copy()
    worn[14:22] = 0
    assert see(220, worn)["legible"] == "no"
    assert c.legible(245 - 220 * w[::4, ::4], w[::4, ::4], 6)["legible"] == "no"                    # 4 pixels high
    t = {"lines": [{"batch": "A1", "legible": "no"}, {"batch": "B2", "legible": "yes"}]}
    assert [x["batch"] for x in c.for_scoring(t)["lines"]] == [None, "B2"] and t["lines"][0]["batch"] == "A1"


def _maker():
    spec = importlib.util.spec_from_file_location("make_challenge", ROOT / "scripts/v3/make_challenge.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_closed_parts_stay_closed(monkeypatch, tmp_path):
    monkeypatch.setattr(c, "LOCK", tmp_path / "none.json")
    for go in (lambda: c.page("locked", 0), lambda: c.sheet(0)):
        with pytest.raises(SystemExit, match="REFUSED"):
            go()
    m = _maker()
    monkeypatch.setattr(m.challenge, "LOCK", tmp_path / "none.json")
    with pytest.raises(SystemExit, match="REFUSED"):
        m.truths("locked")


def test_a_lock_that_is_not_committed_opens_nothing(monkeypatch, tmp_path):
    monkeypatch.setattr(c, "ROOT", tmp_path)
    monkeypatch.setattr(c, "LOCK", tmp_path / "lock.json")
    git = lambda *a: subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t@example.org", *a], check=True, capture_output=True)      # noqa: E731
    git("init", "-q")
    import hashlib
    want = {}
    for f in ("v3/challenge.py", *c.SEALS.values()):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text(f)
        want[f] = hashlib.sha256(f.encode()).hexdigest()
    c.LOCK.write_text(json.dumps({"files": want}))
    assert "not committed" in c.not_frozen()[0]
    git("add", "-A")
    git("commit", "-q", "-m", "x")
    assert c.not_frozen() == []
    (tmp_path / "v3/challenge.py").write_text("other")
    assert "differs" in c.not_frozen()[0]
    c.LOCK.write_text("{}")
    assert "not committed" in c.not_frozen()[0]


def test_nothing_of_the_closed_parts_is_told():
    for f in c.SEALS.values():
        if not (ROOT / f).exists():
            pytest.skip("not made yet")
        s = json.loads((ROOT / f).read_text(encoding="utf-8"))
        assert all(set(r) <= {"doc_id", "image", "pixels", "truth_mark"} for r in s["rows"]) and len(s["rows"]) == s["pages"]
    assert not list((ROOT / "v3data/challenge-locked").glob("manifest*"))


def test_marks_of_the_sheets_name_the_photos(monkeypatch, tmp_path):
    from aushank.synth import bills, damage
    m = _maker()
    monkeypatch.setattr(m, "DATA", tmp_path)
    img, t = c._sheet(6, "thin", "2", 1, "dense", 20270902)
    assert c.sheet_number(img) == 7 and c.sheet_number(Image.new("RGB", (900, 1200), "white")) is None
    for who, how, sev, turn in (("1", "flat", 1, 0), ("2", "careless", 3, 90)):
        f = tmp_path / "print/incoming" / who / how / "IMG_1.jpg"
        f.parent.mkdir(parents=True)
        damage.phone(bills.Drawn(img, {}), sev, random.Random(5)).image.rotate(turn, expand=True).save(f, quality=80)
    Image.new("RGB", (900, 1200), "white").save(tmp_path / "print/incoming/1/flat/IMG_2.jpg")
    assert m.photos() == 1                                               # the empty one is reported
    got = json.loads((tmp_path / "challenge-print/photos.json").read_text())["rows"]
    assert {r["doc_id"] for r in got} == {"v3p-07-1-flat", "v3p-07-2-careless"} and all((tmp_path / "challenge-print" / r["image"]).exists() for r in got)


# ---- failure injection
def reading() -> BillReading:
    lines = []
    for i, (p, b, a) in enumerate([("CEFIXIME", "KX2041", "120.00"), ("ORS", "7731B", "0.00"), ("ZINC", "PQ118", "45.25")]):
        cells = lambda: {"sno": Cell(str(i + 1)), "product": Cell(p), "batch": Cell(b), "expiry": Cell("05/27"), "qty": Cell("1"), "amount": Cell(a)}      # noqa: E731, B023
        lines.append(Line(i, {k: ReadLine(cells(), k, i, (100 + 40 * i, 120 + 40 * i) if k == "o" else None) for k in ("f", "o")}, (100 + 40 * i, 120 + 40 * i)))
    return BillReading("x", lines, counted_rows=3, rows_in_reply=3, printed_amounts=[165.25])


def shown(b, k="f"):
    return [x.views[k].get("batch") for x in b.lines if k in x.views]


def test_injection():
    b = reading()
    kept = b.to_json()
    a = c.remove(b, 1)
    assert shown(a) == ["KX2041", "PQ118"] == shown(a, "o") and a.rows_in_reply == 2 and a.counted_rows == 3
    a = c.remove(b, 1, c.PATRAM)
    assert shown(a) == ["KX2041", "PQ118"] and len(shown(a, "o")) == 3 and len(a.lines) == 3
    a = c.remove(b, 1, c.OCR)
    assert len(shown(a)) == 3 and a.rows_in_reply == 3
    a = c.repeat(b, 0)
    assert shown(a) == ["KX2041", "KX2041", "7731B", "PQ118"] and a.lines[1].band is None and a.rows_in_reply == 4 and len(shown(a, "o")) == 3
    assert c.repeat(b, 0, at=3, same_place=True).lines[3].band == b.lines[0].band
    a = c.merge(b, 0)
    assert shown(a) == ["KX2041", "PQ118"] and len(a.lines) == 3 and a.rows_in_reply == 2             # OCR still shows the second row
    a = c.merge(b, 0, c.ALL, "mixed")
    assert len(a.lines) == 2 and (a.lines[0].views["f"].get("product"), a.lines[0].views["f"].get("batch")) == ("CEFIXIME", "7731B") and a.lines[0].band == (100, 160)
    assert c.merge(b, 0, how="joined").lines[0].views["f"].get("batch") == "KX2041 7731B"
    a = c.invent(b, 2, random.Random(1), free=True)
    new = a.lines[2]
    assert len(a.lines) == 4 and codes.batch(new.get("batch") if hasattr(new, "get") else new.views["f"].get("batch")) not in {"KX2041", "7731B", "PQ118"} and new.views["f"].get("amount") == "0.00" and new.band is None
    assert set(c.invent(b, 0, random.Random(2), looks="fs").lines[0].views) == {"f", "s0"}
    for x in (c.remove(b, 0), c.repeat(b, 0), c.merge(b, 0), a):
        assert [ln.index for ln in x.lines] == list(range(len(x.lines))) and BillReading.from_json(json.loads(json.dumps(x.to_json()))).to_json()
    assert b.to_json() == kept
    with pytest.raises(ValueError):
        c.repeat(b, 0, "s")
