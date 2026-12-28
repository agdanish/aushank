"""v3/crops.py: what Patram's image processor does with a shape, and pieces of a page that it leaves alone. No model."""
import ast
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "v3"), str(ROOT / "scripts/v3")]

import crops                                                                  # noqa: E402

RELEASED = Path.home() / "models/Patram1.5-7B/image_processing_patram15.py"


@pytest.mark.skipif(not RELEASED.exists(), reason="the released model is not on this computer")
def test_tiling_is_the_released_one():
    f = next(n for n in ast.parse(RELEASED.read_text(encoding="utf-8")).body if isinstance(n, ast.FunctionDef) and n.name == "select_tiling")
    space = {"np": np}
    exec(compile(ast.Module([f], []), "released", "exec"), space)
    rng = np.random.default_rng(1)
    shapes = [(int(a), int(b)) for a, b in rng.integers(1, 6500, (1500, 2))] + [(w, h) for w in (18, 112, 113, 378, 379, 1400, 6496) for h in (1, 72, 111, 112, 113, 378, 644, 6496)]
    for w, h in shapes:
        assert crops.tiling(w, h) == tuple(int(v) for v in space["select_tiling"](h - 112, w - 112, 266, 24)), (w, h)


def test_known_shapes():
    assert crops.tiling(1402, 72) == (1, 1) and crops.tiling(1400, 111) == (1, 1) and crops.tiling(1400, 112) == (1, 5) and crops.tiling(18, 657) == (1, 1)
    assert crops.collapses(1402, 72) and crops.collapses(18, 657) and not crops.collapses(1400, 112) and not crops.collapses(300, 90)
    s = crops.seen(1402, 72)
    assert s.size == (378, 378) and s.tokens == 392 and s.stretch > 19             # tokens as counted by the real processor
    assert crops.seen(1176, 1708).tokens == 2758 and crops.seen(2800, 300).tokens == 1722


def test_a_prepared_piece_is_never_drawn_again():
    rng = np.random.default_rng(2)
    for w, h, letter in [(1402, 72, 12.0), (30, 700, 14.0), (5, 5, 10.0), (1450, 2050, 15.0), (4000, 60, 30.0), *((int(a), int(b), float(c)) for a, b, c in rng.integers((20, 10, 6), (3000, 2500, 40), (300, 3)))]:
        f = crops.fit(w, h, letter)
        s = crops.seen(*f.size)
        assert (s.rows, s.cols, s.x, s.y) == (f.rows, f.cols, 1.0, 1.0) and f.rows * f.cols <= 24
        assert f.left + w * f.zoom <= f.size[0] and f.top >= 0 and f.top + h * f.zoom <= f.size[1] + 1
        assert f.zoom <= crops.MAX_ZOOM
        assert f.zoom < 1 or letter * f.zoom >= min(20, 3 * letter) - 1e-6 or f.rows * f.cols > 12      # large letters, or the budget is used up
        x, y = f.back(f.left + 10 * f.zoom, f.top + 4 * f.zoom)
        assert abs(x - 10) < 1e-6 and abs(y - 4) < 1e-6


def test_more_tiles_are_not_spent_than_needed():
    assert (crops.fit(1400, 72, 14.0).rows, crops.fit(1400, 72, 14.0).cols) == (1, 8)          # 1.43 times 1,400 pixels and the margin
    assert crops.fit(300, 40, None).zoom == 1.0 and crops.fit(300, 40, None).cols == 1


def test_prepare_keeps_shape_and_colour():
    a = np.full((60, 1000, 3), (250, 240, 200), np.uint8)
    a[20:40, 100:120] = 0
    out = crops.prepare(Image.fromarray(a), 20.0)
    b = np.asarray(out)
    assert tuple(b[2, 2]) == (250, 240, 200) and out.size == crops.fit(1000, 60, 20.0).size
    ys, xs = np.nonzero(b[..., 0] < 100)
    assert abs((xs.max() - xs.min()) - (ys.max() - ys.min())) <= 2                              # a square stays a square
    assert crops.prepare(Image.fromarray(a), 20.0, fill="white").getpixel((2, 2)) == (255, 255, 255)
    assert crops.sheet(Image.fromarray(a)).size == (1000, 378)


def test_a_row_is_cut_without_its_neighbours_and_keeps_the_heading():
    assert crops.span((100, 120), 1000, (70, 90), (124, 144)) == (95, 122)
    assert crops.span((3, 23), 25) == (0, 25)
    a = np.full((200, 50, 3), 255, np.uint8)
    a[10:20], a[100:110] = 10, 90
    out = np.asarray(crops.under_heading(Image.fromarray(a), (10, 20), (100, 110)))
    assert out.shape[0] == 26 and (out[:10] == 10).all() and (out[16:] == 90).all()
    assert crops.under_heading(Image.fromarray(a), None, (100, 110)).size == (50, 10)


def test_groups_share_whole_rows():
    assert [list(g) for g in crops.groups(7, 3, 1)] == [[0, 1, 2], [2, 3, 4], [4, 5, 6]]
    for n in range(0, 30):
        g = crops.groups(n, 5, 1)
        assert sorted({i for r in g for i in r}) == list(range(n)) and all(len(r) <= 5 for r in g)
    with pytest.raises(ValueError):
        crops.groups(5, 2, 2)


def reply(text):
    return {"text": text, "cut": False, "in": 1, "out": 1, "sec": 1.0}


def test_scores():
    import crop_score as cs
    row = {"product": "CALCIUM D3 TAB", "batch": "MF-46456", "expiry": "2028-09"}
    it = {"printed": [row]}
    good = '{"lines": [{"sno": 1, "product": "CALCIUM D3 TAB", "batch": "MF46456", "expiry": "09/28", "qty": "1", "amount": "2.00"}]}'
    made = '{"lines": [{"sno": 1, "product": "Paracetamol", "batch": "A-2023-001", "expiry": "12/25"}, {"sno": 2, "product": "Ibuprofen", "batch": "B-2023-002", "expiry": "12/25"}]}'
    assert cs.judge(it, "page", reply(good))["clean"]
    j = cs.judge(it, "page", reply(made))
    assert not j["clean"] and j["right"] == 0 and j["invented_rows"] == 2 and len(j["gives"]) == 2
    j = cs.judge(it, "kind", reply('{"kind": "unreadable", "product": null, "batch": "MF46456"}'))
    assert j["gives"] == [] and not j["clean"]
    assert cs.judge(it, "kind", reply('{"kind": "medicine", "sno": null, "product": "CALCIUM D3 TAB", "batch": "MF46456"}'))["clean"]
    assert cs.judge({"printed": []}, "empty", reply('{"lines": []}'))["clean"]
    assert cs.sign(20, 0) < 1e-5 and cs.sign(3, 3) == 1.0
