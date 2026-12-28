"""The browser tab: the name Aushank and the icon of the app, on every page, from this computer."""
import io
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


@pytest.fixture
def get(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    app = server.App("openai", True)
    app.read(b"", "photo")
    app.read(b"", "carbon")
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(app))
    threading.Thread(target=http.serve_forever, daemon=True).start()

    def ask(path):
        try:
            r = urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{http.server_port}{path}", timeout=20)
        except urllib.error.HTTPError as e:
            r = e
        return r.status, r.headers, r.read()
    yield ask
    http.shutdown()


@pytest.mark.parametrize("path", ["/", "/index.html", "/evidence/photo", "/evidence/none", "/slip/carbon/5", "/slip/none/1"])
def test_every_page_has_the_name_alone_and_the_icon(get, path):
    page = get(path)[2].decode()
    assert re.findall(r"<title>(.*?)</title>", page) == ["Aushank"]
    icons = re.findall(r'<link rel="(?:icon|apple-touch-icon)" href="([^"]+)"', page)
    assert len(icons) == 4 and all(x.startswith("/") and not x.startswith("//") for x in icons)
    for x in icons:
        code, head, body = get(x)
        assert code == 200 and len(body) == int(head["Content-Length"]) > 200 and "max-age" in head["Cache-Control"]


def test_the_icons_are_what_they_say(get):
    kinds = {"/favicon.ico": "image/x-icon", "/favicon.svg": "image/svg+xml", "/favicon.png": "image/png", "/apple-touch-icon.png": "image/png"}
    for path, kind in kinds.items():
        assert get(path)[1]["Content-Type"] == kind and get(path + "?v=1")[2] == get(path)[2]
    ico = Image.open(io.BytesIO(get("/favicon.ico")[2]))
    assert ico.format == "ICO" and {(16, 16), (32, 32), (48, 48)} <= set(ico.info["sizes"])
    assert Image.open(io.BytesIO(get("/favicon.png")[2])).size == (192, 192) and b"http" not in get("/favicon.svg")[2].replace(b"http://www.w3.org/2000/svg", b"")


def test_the_icon_shows_the_mark_of_the_side_bar(get):
    page, svg = get("/")[2].decode(), get("/favicon.svg")[2].decode()
    logo = re.search(r'<svg class="logo".*?</svg>', page)[0]
    assert all(c in logo and c.replace("#fff", "#ffffff") in svg for c in ("#59dcd2", "#809aff"))
    small = Image.open(io.BytesIO(get("/favicon.ico")[2])).convert("RGBA")
    assert len({p[1][:3] for p in small.getcolors(99999) if p[1][3] > 200}) > 3                          # not an empty square


def test_answers_are_still_never_kept_by_the_browser(get):
    assert all(get(p)[1]["Cache-Control"] == "no-store" for p in ("/", "/api/status", "/evidence/photo", "/favicon.svgx", "/assets/favicon.svg"))
