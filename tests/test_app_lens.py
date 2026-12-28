"""What the studio page needs from the server besides the answers: the picture without marks, the list of stored bills, the fonts. All of it only shows; none of it decides or writes."""
import base64
import io
import json
import re
import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "src"), str(ROOT)]
import server  # noqa: E402

PAGE = (ROOT / "app/index.html").read_text(encoding="utf-8")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    return server.App("openai", True)


def test_the_marks_are_given_in_points_of_the_picture_that_is_shown(app):
    for s in app.samples:
        r = app.read(b"", s["id"])["pages"][0]
        img, p = Image.open(io.BytesIO(base64.b64decode(r["paper"]["src"].split(",")[1]))), r["paper"]
        assert abs(img.width / img.height - p["w"] / p["h"]) < 0.01 and img.width == round(p["w"] * p["of"]) <= server.PAPER_WIDE
        assert all(0 <= x["band"][0] < x["band"][1] <= p["h"] and (not x["span"] or 0 <= x["span"][0] < x["span"][1] <= p["w"]) for x in r["lines"] if x["band"])


def test_a_place_that_no_reader_gave_is_empty_and_the_page_draws_no_mark_for_a_guess(app):
    assert all(x["band"] is None for x in app.read(b"", "memo")["pages"][0]["lines"])
    assert "x.band&&!x.place_is_a_guess" in PAGE and "filter(x=>trusted(x,r)).map" in PAGE


def test_the_picture_is_not_stored(app):
    app.read(b"", "carbon")
    assert "paper" not in json.loads((server.STORE / "carbon.json").read_text(encoding="utf-8")) and "paper" not in app.look("carbon")


def test_the_list_of_stored_bills_says_what_is_open_and_writes_nothing(app):
    for k in ("carbon", "folded", "photo"):
        app.read(b"", k)
    app.decide("carbon", 5, "confirmed")
    (server.STORE / "torn.json").write_text("{", encoding="utf-8")
    before = {f.name: f.read_bytes() for f in server.STORE.iterdir()}
    r = {b["key"]: b for b in app.bills()}
    assert before == {f.name: f.read_bytes() for f in server.STORE.iterdir()}
    assert r["carbon"]["status"] == "stop" and r["carbon"]["finished"] and r["carbon"]["stop"] == 1 and r["carbon"]["answered"] == 1
    assert r["photo"]["to_look_at"] == 1 and not r["photo"]["finished"] and r["folded"]["to_count"] and "damaged" in r["torn"]


def test_fonts_come_from_this_computer_and_the_route_gives_nothing_else(app):
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(app))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    get = lambda p: urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{http.server_port}{p}", timeout=20)      # noqa: E731
    try:
        for f in re.findall(r"url\((/assets/[\w.-]+)\)", PAGE):
            assert get(f).read()[:4] == b"wOF2"
        assert "SIL OPEN FONT LICENSE" in get("/assets/LICENSES.txt").read().decode()
        for p in ("/assets/../server.py", "/assets/..%2fserver.py", "/assets/none.woff2"):
            with pytest.raises(urllib.error.HTTPError):
                get(p)
    finally:
        http.shutdown()


def test_the_page_loads_nothing_from_outside():
    assert not re.findall(r"""(?:src|href)=["']https?://|@import|url\(["']?https?:""", PAGE)


def test_no_key_and_no_view_change_can_send_an_answer():
    keys = PAGE[PAGE.index("document.addEventListener('keydown'"):PAGE.index("document.addEventListener('focusin'")]
    moves = PAGE[PAGE.index("function pick(i"):PAGE.index("const PAGES={}")] + PAGE[PAGE.index("function go(v"):PAGE.index("const KEYS=")]
    writes = r"/api/(decide|correct|add|count|looked|check|sample)|answer\(|decide\("
    assert "e.target.closest('input,textarea,select" in keys and "$('dlg').open" in keys and not re.search(writes, keys + moves)
