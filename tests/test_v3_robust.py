"""The simulator and the adding up of docs/v3/ROBUST_PROTOCOL.md. No model, no sealed sheet."""
import copy
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if not (ROOT / "scripts/v3/robust.py").exists():
    pytest.skip("not in the public copy", allow_module_level=True)
sys.path[:0] = [str(ROOT), str(ROOT / "scripts/v3")]

from v3 import camera                                                             # noqa: E402

import robust                                                                     # noqa: E402


@pytest.fixture(scope="module")
def sheet():
    img = Image.new("RGB", (620, 877), "white")
    d = ImageDraw.Draw(img)
    for y in range(100, 600, 25):
        d.text((40, y), "10 PRODUCT 40 TAB  T220411  04/27  784.80", fill="black")
    return img


@pytest.fixture(autouse=True)
def small(monkeypatch):
    monkeypatch.setattr(camera, "PHOTO", 700)


@pytest.mark.parametrize("kind", camera.KINDS)
def test_same_seed_same_picture_and_strong_is_worse(sheet, kind, monkeypatch):
    monkeypatch.setitem(camera.P, "screen", {"mild": (375, 0.9), "strong": (270, 1.0)})
    monkeypatch.setitem(camera.P, "sent", {"mild": (640, 45), "strong": (420, 25)})
    a, b, c = (np.asarray(camera.take(sheet, kind, "strong", s)) for s in (1, 1, 2))
    assert (a == b).all() and (kind == "sent" or a.shape != c.shape or (a != c).any())
    assert np.asarray(camera.take(sheet, "clean", "", 1)).shape[0] == 700


def rows():
    f = ROOT / "results/v3/system_development.json"
    if not f.exists():
        pytest.skip("no development result here")
    x = [r for r in json.loads(f.read_text())["pages"]][:24]
    out = []
    for kind, level in [("clean", ""), ("hand", "strong"), ("dark", "strong"), ("photo", "screen")]:
        for i, r in enumerate(copy.deepcopy(x)):
            out.append({**r, "sheet": i + 1, "kind": kind, "level": level})
    return out


def test_parts_are_kept_apart_and_a_block_that_was_not_read_whole_does_not_count():
    x = rows()
    r = robust.result(x, [])
    n = sum(y["recalls"] for y in x[:24])
    assert r["simulated"]["pictures"] == 48 and r["simulated"]["sheets"] == 24 and r["simulated"]["recalls"] == 2 * n
    assert r["photographs_of_a_screen"]["pictures"] == 24 and r["by_block"]["clean"]["recalls"] == n
    cut = [y for y in x if not (y["kind"] == "dark" and y["sheet"] == 5)]
    r = robust.result(cut, ["r05-dark-strong"])
    assert r["simulated"]["pictures"] == 24 and r["blocks_not_whole"] == ["dark strong"] and "dark strong" not in r["by_block"]
    r = robust.result([y for y in x if y["kind"] != "photo"], [])
    assert r["photographs_of_a_screen"] == "none were taken or read"


def test_the_order_puts_strong_before_photographs_before_mild():
    k = [b[1] or "clean" for b in robust.BLOCKS]
    assert k == ["clean"] + ["strong"] * 5 + ["screen"] + ["mild"] * 5 and len(robust.BLOCKS) == 12
