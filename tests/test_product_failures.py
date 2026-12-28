"""What the product does when something goes wrong. Invented bills and hand-made replies; no model is called.

In every case (the function ``holds``): no line that a reader gave disappears; a page that nobody read, or a call that failed, is never a clear answer; every verdict names its evidence;
the verdicts of the app are those of product/simple.py, and with the added questions off nothing else asks. That simple.py is what the scorer counts: tests/test_product_simple.py."""
import io
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "app"), str(ROOT / "tests")]
import server                                                                      # noqa: E402
import simple_page                                                                 # noqa: E402
import test_redteam as t                                                           # noqa: E402

from aushank import codes, page as pages, parse                                    # noqa: E402
from aushank.backends import OpenAIBackend, Replay                                 # noqa: E402
from aushank.reader import Doc, Reader                                             # noqa: E402
from aushank.registry import Registry                                              # noqa: E402
from aushank.schema import BillReading, Completion                                              # noqa: E402
from product import guard, simple                                                  # noqa: E402

LISTED, EXPIRY, row = t.LISTED, t.EXPIRY, t._row
GOOD = [row(1, "CROCIN 650 TAB", "HK77120", "09/28"), row(2, "PARACETAMOL 650", "QK73911", "04/28"), row(3, "CEFIXIME 200", "ZZ90817", "06/28")]
BILL = [row(1, "CROCIN 650 TAB", LISTED, EXPIRY), *GOOD[1:]]


def said(rows):
    return Completion(json.dumps({"lines": rows}))


def with_(rows, i, **change):
    return [{**r, **change} if k == i else r for k, r in enumerate(rows)]


class Two:
    """Patram and plain OCR by hand. It draws the picture first, as a real server would make it do."""
    identity = "hand-made"

    def __init__(self, f, o=None, totals=t.TOTAL):
        self.f = f if isinstance(f, Completion) else said(f)
        self.o = o if isinstance(o, Completion) else Completion(json.dumps({"lines": [{**r, "lp": -0.05, "band": [100 + 40 * i, 130 + 40 * i], "span": [100, 220]} for i, r in enumerate(o or [])]}))
        self.totals = totals if isinstance(totals, Completion) else Completion(json.dumps(totals))

    def run(self, requests):
        for r in requests:
            r.pixels()
        return [{"f": self.f, "totals": self.totals, "o": self.o}[r.meta["view"]] for r in requests]


def photo(size=(900, 1200), colour="white", text=True, kind="PNG") -> bytes:
    im = Image.new("RGB", size, colour)
    if text:
        for k in range(12):
            ImageDraw.Draw(im).text((40, 60 + 40 * k), f"{k} INVENTED BILL FOR A TEST 123.45", fill="black")
    f = io.BytesIO()
    im.save(f, kind)
    return f.getvalue()


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    monkeypatch.setattr(server, "AGAIN_AFTER", 0)                                    # a test types faster than a person
    a = server.App("simulated", False)
    a.pretend = False
    a.play = lambda *k, **kw: setattr(a, "live", Reader(server.Told(Two(*k, **kw), a._tell), a._config()))
    return a


def holds(app, p, f=(), o=()):
    """The rules that no failure may break. ``f``, ``o``: the rows that the two readers gave."""
    text = re.sub(r'"data:image/jpeg;base64,[^"]*"', '""', json.dumps(p, ensure_ascii=False)).lower()
    assert "safe" not in text.replace(LISTED.lower(), "")
    on_screen = {n: [(v[n]["product"], v[n]["batch"]) for x in p["lines"] if n in (v := x["views"])] for n in ("Patram", "plain OCR")}
    aside = [(x["product"], x["batch"]) for x in p["other_rows"]]
    for name, rows in (("Patram", f), ("plain OCR", o)):
        for r in rows:
            blank = lambda v: None if codes.is_null(v) else v                                                              # noqa: E731
            assert (blank(r["product"]), blank(r["batch"])) in on_screen[name] + aside, (name, r)
    if not p["lines"] or p.get("no_list"):
        assert p["status"] == "cannot_check" and not p["finished"]
    if p["status"] == "no_match":
        assert p["lines"] and p["rows_proven"] and not p["open"] and p["list_size"]
    assert p["finished"] == (p["status"] != "cannot_check" and not p["to_look_at"] and not p["to_count"] and not p["missing"])
    assert p["coverage"] and set(p["versions"]) == {"system", "guard", "list"} and guard.VERSION in p["versions"]["guard"] and simple_page.SHA in p["versions"]["system"]
    for x in p["lines"]:
        assert x["views"] and set(x["views"]) <= {"Patram", "plain OCR", "a person"}                                       # who read it
        if x["status"] != "no_match":
            assert x["reasons"] and all(x["reasons"])
        if x["evaluated"] == simple.STOP or any("on the failed list" in r for r in x["reasons"]):
            c = x["candidates"][0]
            assert c["batch"] and c["list"], x                                                                             # which entry, of which list
    if p.get("stored"):
        b, more = server.stored(server.STORE / f"{p['key']}.json")
        want = simple.from_reading(b, app.matcher)
        assert [x["evaluated"] for x in p["lines"] if not x.get("added") and not x.get("aside")] == [y.says for y in want.lines] and p["evaluated_count"] == want.count_page
        bare = simple_page.page(b, app.matcher, simple_page.rows_back(more["rows"]), None, frozenset(), {})
        assert [x["status"] for x in bare["lines"]] == [simple_page.STATUS[y.says] for y in want.lines] or p.get("no_list")
        assert bare["count_page"] == want.count_page
        order = ("no_match", "check", "stop")
        for full, plain in zip([x for x in p["lines"] if not x.get("added") and not x.get("aside") and not x.get("fixed")], [x for x in bare["lines"] if x["index"] not in {y["index"] for y in p["lines"] if y.get("fixed")}]):
            assert order.index(full["status"]) >= order.index(plain["status"])                                             # a guard only adds
        assert p["count_page"] >= bare["count_page"]
    return p


def read(app, f, o=None, raw=None, **kw):
    app.play(f, o, **kw)
    p = app.read(raw or photo(), label="")["pages"][0]
    rows = lambda x: x if isinstance(x, list) else []                                                                      # noqa: E731
    return holds(app, p, rows(f), rows(o))


# ---- lines ------------------------------------------------------------------------------------------------------------------
def test_an_ordinary_bill_is_answered_and_a_listed_batch_stops(app):
    """The control for everything below."""
    p = read(app, GOOD, GOOD)
    assert p["status"] == "no_match" and p["finished"] and [x["batch"] for x in p["lines"]] == [r["batch"] for r in GOOD]
    p = read(app, BILL, BILL)
    assert p["status"] == "stop" and not p["finished"] and p["lines"][0]["candidates"][0]["batch"] == LISTED and p["to_look_at"] == [0]


def test_no_table_is_no_answer(app):
    for f in ([], Completion("I cannot see a table."), Completion("null"), Completion("[]")):
        p = read(app, f, [])
        assert p["status"] == "cannot_check" and not p["stored"] and "CANNOT CHECK" in p["headline"]
    assert len(app.recheck()["unread"]) == 4 and app.recheck()["bills"] == 0


@pytest.mark.parametrize("f,o", [(BILL[1:], BILL), (BILL, BILL[1:]), (BILL, BILL[:1] + BILL[2:])])
def test_a_row_that_one_reader_misses_is_shown_and_the_page_is_counted(app, f, o):
    p = read(app, f, o, totals={"amounts": []})
    assert len(p["lines"]) == 3 and p["count_page"] and p["to_count"] and p["lines"][0]["status"] == "stop"
    p = read(app, f, o)                                                                                                    # the sums settle it only if Patram's rows add up to the total
    assert len(p["lines"]) == 3 and p["lines"][0]["status"] == "stop"


def test_the_blind_spot_a_row_that_both_readers_miss(app):
    """Documented, not repaired: both left out the listed line, the two counts agree, and the sums are not asked. The page says that such a row would not show, and names the open sum."""
    both = [{**r, "sno": None} for r in BILL[1:]]
    p = read(app, both, both)
    assert not p["count_page"] and p["status"] == "no_match" and p["finished"]                                             # the slip
    assert any("both left out would not show" in x and "do not add up" in x for x in p["count_notes"])
    app.guards = simple_page.guard.ON | {"no_sum"}                                                                         # the stricter setting: --guards with no_sum
    p = read(app, both, both)
    assert p["to_count"] and not p["finished"]
    p = app.count(p["key"], 3)["page"]
    assert p["missing"] == 1 and not p["finished"]
    app.guards = simple_page.guard.ON
    numbered = [BILL[1], {**BILL[2], "sno": "4"}]                                                                          # printed numbers 2 and 4: here the paper itself says so
    p = read(app, numbered, numbered)
    assert p["to_count"] and p["gaps"] == [3] and "number 3" in " ".join(p["why_count"])


@pytest.mark.parametrize("wrong", ["TST23O1", "T5T2301", "TST230I", "TST2391", "TST230", "TST23011", "TS72301"])
def test_a_wrong_character_asks_when_the_month_agrees(app, wrong):
    p = read(app, with_(BILL, 0, batch=wrong), with_(BILL, 0, batch=wrong))
    x = p["lines"][0]
    assert x["status"] == "check" and x["candidates"][0]["batch"] == LISTED and x["candidates"][0]["expiry_agrees"] and "the expiry is the same" in x["reasons"][0]


@pytest.mark.parametrize("real,read_as", [("0", "O"), ("1", "I"), ("5", "S"), ("8", "B")])
def test_look_alikes_both_ways(app, real, read_as):
    for e in app.reg.rows:
        if e.code and e.expiry and len(e.code) >= 7 and real in e.code and "/" not in e.batch:
            break
    month = "/".join((e.expiry[5:], e.expiry[2:4]))
    wrong = e.code[::-1].replace(real, read_as, 1)[::-1]
    p = read(app, with_(BILL, 0, batch=wrong, expiry=month), with_(BILL, 0, batch=wrong, expiry=month))
    assert p["lines"][0]["status"] != "no_match" and e.code in {codes.batch(c["batch"]) for c in p["lines"][0]["candidates"]}
    p = read(app, with_(BILL, 0, batch=wrong, expiry=month), with_(BILL, 0, batch=e.batch, expiry=month))                  # one reader is right
    x = p["lines"][0]
    assert x["status"] != "no_match" and codes.batch(x["candidates"][0]["batch"]) == e.code and len({v["batch"] for v in x["views"].values()}) == 2


def test_an_exact_number_stops_whatever_the_expiry_says(app):
    for exp in ("12/31", None, "??", "13/27"):
        p = read(app, with_(BILL, 0, expiry=exp), with_(BILL, 0, expiry=exp))
        assert p["lines"][0]["status"] == "stop"
    assert p["lines"][0]["candidates"][0]["expiry_agrees"] is None


@pytest.mark.parametrize("exp,asks", [("13/27", True), ("00/27", True), ("smudge", True), (None, False), ("12/31", False)])
def test_one_step_away_without_a_month_is_at_least_said(app, exp, asks):
    """The rule of simple.py wants the month to agree. When no month can be read it lets a number pass that is one step from a listed one. The app says so beside the line; a question costs 1.3 looks for 100 rows."""
    rows = with_(BILL, 0, batch="TST2307", expiry=exp)                                     # one step from a listed number, and no sign that looks like another
    x = read(app, rows, rows)["lines"][0]
    assert x["evaluated"] == simple.NONE and (x["status"] == "check") == asks
    assert any("expiry could not be compared" in n for n in x["notes"]) == (exp != "12/31")
    app.guards = simple_page.guard.ON | {"near_no_month"}
    x = read(app, rows, rows)["lines"][0]
    assert (x["status"] == "check") == (exp != "12/31") and (exp == "12/31" or x["candidates"][0]["batch"] == LISTED)


@pytest.mark.parametrize("cell,what", [("30049099", "tax code"), ("3004", "tax code"), ("34011190", "tax code"), ("125.50", "a price"), ("04/28", "a date"), ("27ABCDE1234F1Z5", "GSTIN")])
def test_a_value_of_another_column_in_the_batch_cell_is_named(app, cell, what):
    p = read(app, with_(GOOD, 1, batch=cell), GOOD)
    x = p["lines"][1]
    assert any(what in w for w in x["reasons"] + x["notes"]) and x["views"]["plain OCR"]["batch"] == "QK73911"
    assert (x["status"] == "check") == (what != "tax code")                                                                # tax_code costs more than one look for 100 rows: information only
    p = read(app, with_(GOOD, 1, batch=cell), with_(BILL, 1, batch=LISTED, expiry=EXPIRY))                                 # and the number of plain OCR still counts
    assert p["lines"][1]["status"] != "no_match"


@pytest.mark.parametrize("cell", ["TST2301/CIPLA", "TST2301 CIPLA", "(TST2301)-SUN"])
def test_a_listed_number_beside_something_else_in_the_cell(app, cell):
    x = read(app, with_(BILL, 0, batch=cell), with_(BILL, 0, batch=cell))["lines"][0]
    assert x["status"] == "check" and x["candidates"][0]["batch"] == LISTED


def test_the_same_line_twice_stays_twice_and_is_named(app):
    rows = [GOOD[0], GOOD[1], {**GOOD[1], "sno": "3"}]
    p = read(app, rows, rows)
    assert len(p["lines"]) == 3 and any("another line" in n for n in p["lines"][2]["notes"])


def test_readers_that_contradict_each_other_are_both_shown(app):
    other = [{**r, "batch": b, "product": n} for r, b, n in zip(GOOD, ("XX11111", LISTED, "YY22222"), ("ALPHA", "BETA", "GAMMA"))]
    p = read(app, GOOD, with_(other, 1, expiry=EXPIRY), totals={"amounts": []})
    assert {v["batch"] for x in p["lines"] for v in x["views"].values()} == {r["batch"] for r in GOOD + other} and any(x["status"] != "no_match" for x in p["lines"])
    x = read(app, GOOD, with_(GOOD, 0, batch="MM44444"))["lines"][0]                                                       # neither is near the list: information, no question
    assert x["status"] == "no_match" and any("different numbers" in n for n in x["notes"]) and {v["batch"] for v in x["views"].values()} == {"HK77120", "MM44444"}


def test_a_row_of_plain_ocr_that_the_reader_leaves_out_is_shown_apart(app):
    stray = {**row(None, "OMEZ 20 CAP", "OM5521", None), "amount": None}
    p = read(app, GOOD, GOOD + [stray])
    assert [x["batch"] for x in p["other_rows"]] == ["OM5521"] and p["status"] == "no_match"
    p = read(app, GOOD, GOOD + [{**stray, "batch": LISTED}])
    x = p["lines"][-1]                                                                                                     # since the red team of 27 December it stands among the lines and has to be answered
    assert x["aside"] and x["batch"] == LISTED and x["status"] == "stop" and not p["other_rows"] and p["to_count"] and LISTED in " ".join(p["why_count"])


# ---- pictures ---------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name,raw", [("blank", photo(text=False)), ("black", photo(colour="black", text=False)), ("tiny", photo((3, 2), text=False)), ("one point", photo((1, 1), text=False)), ("thin", photo((3000, 12), text=False)),
                                      ("tall", photo((12, 3000), text=False)), ("huge", photo((9000, 7000), kind="JPEG"))])
def test_odd_pictures_never_give_a_clear_answer(app, name, raw):
    app.play([], [])
    try:
        assert app.read(raw)["pages"][0]["status"] == "cannot_check"
    except ValueError as e:                                                                                                # refused in words
        assert str(e)
    p = read(app, GOOD, [], raw=raw, totals=t.TOTAL)                                                                       # a model can make up a bill, with a total that fits, for an empty page
    assert not p["finished"] and p["to_count"] and "nothing but Patram" in " ".join(p["why_count"])


def test_files_that_are_no_picture(app):
    app.play(GOOD, GOOD)
    for raw in (b"", b"no picture", b"%PDF-1.4 broken", b"PK\x03\x04 a table", photo()[:300], b"<svg xmlns='http://www.w3.org/2000/svg'/>"):
        with pytest.raises(ValueError, match="cannot be opened|no pages"):
            app.read(raw)
    assert not list(server.STORE.glob("*.json"))


def test_a_pdf_with_two_pages_gives_two_answers(app):
    f = io.BytesIO()
    a, b = Image.open(io.BytesIO(photo())), Image.open(io.BytesIO(photo(text=False)))
    a.save(f, "PDF", save_all=True, append_images=[b])

    class ByPage(Two):
        def run(self, requests):
            self.f = said(BILL if requests[0].meta["doc_id"].endswith("-p1") else [])
            self.o = Two([], BILL if requests[0].meta["doc_id"].endswith("-p1") else []).o
            return super().run(requests)
    app.live = Reader(server.Told(ByPage([]), app._tell), app._config())
    r = app.read(f.getvalue(), label="PDF")
    assert [p["status"] for p in r["pages"]] == ["stop", "cannot_check"] and r["of"] == 2 and "page 2" in app.recheck()["unread"][0]["bill"]
    holds(app, r["pages"][0], BILL, BILL)
    holds(app, r["pages"][1])


def test_a_page_upside_down_is_turned_and_a_page_on_its_side_is_no_clear_answer(app):
    class Way(Two):
        def run(self, requests):
            up = self.turned and requests[0].meta["doc_id"].endswith("r")
            self.f, self.o = said(BILL if up else []), Two([], BILL if up else []).o
            return super().run(requests)
    for turned, status in ((True, "stop"), (False, "cannot_check")):
        fake = Way([])
        fake.turned = turned
        app.live = Reader(server.Told(fake, app._tell), app._config())
        p = holds(app, app.read(photo())["pages"][0], *([BILL] * 2 if turned else []))
        assert p["status"] == status

    class OcrOnly(Two):                                                                                                    # OCR saw rows: they stay, whatever a turned look would say
        def run(self, requests):
            assert not requests[0].meta["doc_id"].endswith("r")
            return super().run(requests)
    app.live = Reader(server.Told(OcrOnly([], BILL), app._tell), app._config())
    p = holds(app, app.read(photo())["pages"][0], [], BILL)
    assert len(p["lines"]) == 3 and p["to_count"]


# ---- replies ----------------------------------------------------------------------------------------------------------------
WHOLE = json.dumps({"lines": BILL})


@pytest.mark.parametrize("name,reply", [("empty", Completion("")), ("half", Completion(WHOLE[:len(WHOLE) // 2])), ("cut off", Completion(WHOLE[:len(WHOLE) // 2], truncated=True)), ("one bracket", Completion("{")),
                                        ("other columns", Completion(json.dumps({"lines": [{"rack": "A1", "colour": "red"}] * 3}))), ("prose", Completion("The bill lists three medicines, 1, 2 and 3.")),
                                        ("numbers", Completion("[1, 2, 3]")), ("null rows", Completion('{"lines": [null, null]}'))])
def test_a_bad_reply_never_clears_the_page(app, name, reply):
    for o in (BILL, GOOD, []):
        p = read(app, reply, o)
        assert not p["finished"] and p["status"] != "no_match" and (not p["lines"] or p["to_count"])


def test_a_table_without_a_batch_column_asks_for_every_line(app):
    p = read(app, Completion(json.dumps({"lines": [{"product": r["product"], "price": r["amount"]} for r in GOOD]})), [], totals={"amounts": []})
    assert len(p["lines"]) == 3 and p["to_look_at"] == [0, 1, 2]


def test_a_reply_that_repeats_itself(app):
    p = read(app, said(GOOD + [GOOD[2]] * 40), GOOD)
    assert p["to_count"] and "again and again" in " ".join(p["why_count"]) and not p["finished"]


def test_when_ocr_fails_the_page_is_not_finished(app):
    p = read(app, GOOD, Completion("", error="RuntimeError: no engine", final=True))
    assert p["to_count"] and "Plain OCR failed" in " ".join(p["why_count"]) and not p["finished"] and "engine" not in json.dumps(p["warnings"])
    p = holds(app, app.count(p["key"], 3)["page"], GOOD)
    assert p["finished"]


@pytest.mark.parametrize("view", ["f", "totals"])
def test_a_failed_call_is_no_answer_at_all(app, view):
    dead = Completion("", error="TimeoutError: timed out")
    app.play(dead if view == "f" else GOOD, GOOD, **({"totals": dead} if view == "totals" else {}))
    with pytest.raises(server.NoModel, match="nothing was checked"):
        app.read(photo())
    assert not list(server.STORE.iterdir())


class Server:
    """A server on this computer that goes wrong in one way."""

    def __init__(self, how):
        me = self
        self.how, self.asked = how, 0

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def give(self, code, d):
                raw = json.dumps(d).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                self.give(200, {"data": [{"id": "patram"}]})

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                me.asked += 1
                if me.how == "hangs":
                    return time.sleep(3)
                if me.how == "error":
                    return self.give(500, {"error": "out of memory"})
                if me.how == "refuses":
                    return self.give(400, {"error": "prompt too long"})
                if me.how == "dies":
                    self.send_response(200)
                    self.send_header("Content-Length", "5000")
                    self.end_headers()
                    self.wfile.write(b'{"choices": [')
                    return self.wfile.flush()
                self.give(200, {"choices": [{"message": {"content": {"empty": "", "half": WHOLE[:150]}[me.how]}, "finish_reason": "stop"}]})
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.http.server_port}/v1"


@pytest.mark.parametrize("how", ["hangs", "error", "refuses", "dies", "empty", "half"])
def test_a_server_that_goes_wrong(app, monkeypatch, how):
    monkeypatch.setattr("aushank.backends.openai_http.time.sleep", lambda s: None)
    s = Server(how)
    b = OpenAIBackend(s.url, retries=2, timeout=0.6)

    class Live:
        identity = "a broken server"

        def run(self, requests):
            ocr = Two([], BILL).o
            asked = iter(b.run([r for r in requests if r.meta["view"] != "o"]))
            return [ocr if r.meta["view"] == "o" else next(asked) for r in requests]
    app.live = Reader(server.Told(Live(), app._tell), app._config())
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(app))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    try:
        ask = urllib.request.Request(f"http://127.0.0.1:{http.server_port}/api/check", photo(), method="POST")
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        if how in ("empty", "half"):
            p = holds(app, json.loads(direct.open(ask, timeout=60).read())["pages"][0], [], BILL)
            assert p["to_count"] and p["lines"][0]["status"] == "stop"
        else:
            with pytest.raises(urllib.error.HTTPError) as e:
                direct.open(ask, timeout=60)
            d = json.loads(e.value.read())
            assert e.value.code == 503 and d["no_model"] and "nothing was checked" in d["error"] and "pages" not in d and not list(server.STORE.iterdir())
    finally:
        http.shutdown()
        s.http.shutdown()
    assert s.asked


def test_nobody_waits_a_quarter_of_an_hour_for_a_dead_server(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    monkeypatch.setenv("PATRAM_BASE_URL", "http://127.0.0.1:9/v1")
    a = server.App("openai", False)
    assert a.live.backend.inner.inner.patience <= 90
    with pytest.raises(server.NoModel):
        a.read(photo())


# ---- lists ------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("system", ["simple", "v1"])
@pytest.mark.parametrize("held", ["missing", "empty"])
def test_without_a_list_nothing_is_cleared(tmp_path, monkeypatch, held, system):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")

    def none(root, old_bills=False):
        if held == "missing":
            raise FileNotFoundError("no list")
        return Registry([])
    monkeypatch.setattr(server.Registry, "held", none)
    a = server.App("openai", True, system)
    p = a.read(b"", "carbon")["pages"][0]
    assert p["status"] == "cannot_check" and "no list" in p["headline"].lower() and p["stored"] and "no match" not in p["headline"].lower()
    assert a.lookup(LISTED, EXPIRY)["status"] == "cannot_check" and a.status()["batches"] == 0 and "no list" in a.status()["coverage"]
    assert a.recheck()["bills"] == 0 if held == "empty" else True
    if system == "simple":
        holds(a, p)
        assert all(x["status"] == "check" for x in p["lines"]) and a.look("carbon")["finished"] is False
    monkeypatch.undo()                                                                                                     # the list comes: the reading was kept, and is checked without a new photo
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    assert any(h["status"] == "stop" for h in a.recheck()["hits"])


def test_an_old_list_and_the_small_sample_are_named_with_the_answer(app, monkeypatch):
    monkeypatch.setattr(Registry, "stale", lambda self, *a: True)
    app.sample = True
    p = read(app, GOOD, GOOD)
    assert any("newest list held is of" in w for w in p["warnings"]) and any("small sample list" in w for w in p["warnings"]) and app.reg.as_of in p["versions"]["list"]


# ---- what a person answers --------------------------------------------------------------------------------------------------
def test_the_page_is_finished_only_when_every_question_is_answered(app):
    p = read(app, BILL[:2], BILL, totals={"amounts": []})
    key = p["key"]
    assert p["to_count"] and p["to_look_at"] == [0] and p["open"] == 2
    app.correct(key, 0, "HK77120", "09/28")
    p = app.correct(key, 0, "HK77120", "09/28")["page"]                                        # since 27 December a flagged line is ruled out by a number typed twice, not by a press
    assert not p["finished"] and p["open"] == 1
    p = app.count(key, 4)["page"]
    assert p["missing"] == 1 and not p["finished"] and not p["rows_proven"]
    p = app.add(key, LISTED, EXPIRY, "CROCIN")["page"]                                                                     # the missing line is a listed one
    assert p["missing"] == 0 and p["lines"][-1]["status"] == "stop" and p["to_look_at"] == [1000] and not p["finished"]
    d = app.decide(key, 1000, "confirmed")
    p = d["page"]
    assert p["finished"] and p["status"] == "stop" and p["confirmed"] == 1 and "Keep the packs apart" in p["headline"]     # finished, and still a stop
    assert LISTED in app.slip(key, 1000)
    with pytest.raises(ValueError, match="cannot just be taken away"):
        app.add(key, "", "", "", 1000)
    for _ in range(2):
        app.correct(key, 1000, "HK77121", "09/28")                                                                         # mistyped: the right number, two times, and then the line can go
    assert not app.add(key, "", "", "", 1000)["page"]["finished"] and app.look(key)["missing"] == 1                        # taken back: the hole is there again
    p = app.count(key, None)["page"]
    assert p["to_count"] and not p["finished"]
    rows = app.events()
    assert [e["what"] for e in rows] == ["read", "corrected", "corrected", "counted", "added", "decided", "corrected", "corrected", "added", "counted"]
    x = rows[0]["lines"][0]
    assert x["readings"] == {"Patram": LISTED, "plain OCR": LISTED} and x["listed"]["batch"] == LISTED and x["why"] and rows[1]["versions"]["guard"].startswith(guard.VERSION) and rows[1]["list"] == app.reg.mark
    table = server.paper.table(rows)
    assert "Plain OCR read" in table and "The person counted 4 printed lines" in table and "A person added a line" in table


def test_a_corrected_number_is_checked_and_the_reading_is_kept(app):
    wrong = with_(BILL, 0, batch="T8T23O1", expiry=EXPIRY)
    p = read(app, wrong, wrong)
    assert p["lines"][0]["status"] == "no_match"                                                                           # two wrong characters: beyond the rule. A person can still correct any line
    p = app.correct(p["key"], 0, LISTED, "")["page"]
    x = p["lines"][0]
    assert x["status"] == "stop" and x["was"]["batch"] == "T8T23O1" and x["views"]["Patram"]["batch"] == "T8T23O1" and p["to_look_at"] == [0] and not p["finished"]
    assert app.recheck()["hits"][0]["new"] is False                                                                        # what a person has just typed is no news
    app.decide(p["key"], 0, "confirmed")
    slip = app.slip(p["key"], 0)
    assert "T8T23O1" in slip and LISTED in slip
    assert not app.correct(p["key"], 0, "HK77120", "09/28")["page"]["finished"]                                            # a typed STOP goes the same way as a read one: two times
    p = app.correct(p["key"], 0, "HK77120", "09/28")["page"]
    assert p["finished"] and p["lines"][0]["status"] == "no_match" and "you typed HK77120" in p["lines"][0]["reasons"][0]
    p = app.correct(p["key"], 0, "", "")["page"]
    assert p["lines"][0]["batch"] == "T8T23O1" and not p["lines"][0].get("was")
    again = server.App("simulated", False)                                                                                 # after a restart
    app.correct(p["key"], 0, LISTED, EXPIRY)
    assert again.look(p["key"])["lines"][0]["status"] == "stop"


def test_numbers_that_a_person_typed_meet_the_next_list_as_well(app, tmp_path):
    key = read(app, GOOD, GOOD)["key"]
    app.correct(key, 0, "NEW12345", "05/28")
    app.count(key, 4)
    app.add(key, "NEW67890", "05/28", "")
    assert app.look(key)["finished"] and not app.recheck()["hits"]
    f = tmp_path / "list.csv"
    f.write_text("product,batch,manufactured,expiry,maker,reason,list,source\nA,NEW12345,,2028-05,,,state-2026-12,\nB,NEW67890,,2028-05,,,state-2026-12,\n", encoding="utf-8")
    app.lists = [f]
    r = app.recheck()
    assert [(h["index"], h["status"], h["new"], h["decided"]) for h in r["hits"]] == [(0, "stop", True, None), (1000, "stop", True, None)]
    p = app.look(key)
    assert not p["finished"] and p["to_look_at"] == [0, 1000] and "2026-12" in p["versions"]["list"]


def test_a_stop_can_be_corrected_only_by_a_number(app):
    p = read(app, BILL, BILL)
    for bad in ("not readable", "12.50", "---"):
        with pytest.raises(ValueError, match="batch number"):
            app.correct(p["key"], 0, bad, "")
    for args in ((p["key"], 7, "HK1", ""), (p["key"], True, "HK1", ""), (p["key"], None, "HK1", ""), ("../x", 0, "HK1", ""), ("gone", 0, "HK1", ""), (p["key"], 0, "HK77120", "soon")):
        with pytest.raises(ValueError):
            app.correct(*args)
    for n in (0, -1, "3", 3.5, True, 501):
        with pytest.raises(ValueError):
            app.count(p["key"], n)
    with pytest.raises(ValueError):
        app.add(p["key"], "", "", "")
    assert app.look(p["key"])["lines"][0]["status"] == "stop" and app.look(p["key"])["to_look_at"] == [0]


def test_a_decision_of_one_system_is_not_taken_over_by_the_other(app):
    p = read(app, BILL, BILL)
    app.decide(p["key"], 0, "confirmed")
    v1 = server.App("simulated", False, "v1")
    assert v1.recheck()["hits"][0]["decided"] is None and server.App("simulated", False).look(p["key"])["finished"]
    with pytest.raises(ValueError, match="simple system"):
        v1.count(p["key"], 3)


@pytest.mark.parametrize("typed,expiry,status", [(LISTED, "", "stop"), (LISTED, "12/31", "stop"), (f"{LISTED} / AB12345", "", "stop"), ("TST23O1", EXPIRY, "check"), ("TST23O1", "", "check"), ("TST23O1", "12/31", "check"), ("TST2301CIPLA", "", "check"), ("HK77120", "", "no_match"), ("none", "", "cannot_check")])
def test_a_typed_number(app, typed, expiry, status):
    r = app.typed(typed, expiry)
    assert r["status"] == status and (status in ("no_match", "cannot_check") or r["candidates"][0]["batch"] == LISTED)


# ---- the recorded demo, and pages of the development set -----------------------------------------------------------------------
def test_the_samples_answer_as_simple_does(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    a = server.App("openai", True)
    got = {s["id"]: holds(a, a.read(b"", s["id"])["pages"][0]) for s in a.samples}
    assert got["carbon"]["status"] == got["dots"]["status"] == "stop" and got["folded"]["gaps"] == [5] and got["folded"]["to_count"] and all(p["sheet"] for p in got.values())
    assert len(got["memo"]["to_look_at"]) == 5
    a.replay.backend.store.clear()
    with pytest.raises(RuntimeError, match="No reply of Patram is recorded"):
        a.read(b"", "carbon")


DEV = ROOT / "v3data/challenge-development"


@pytest.mark.skipif(not (ROOT / "v3data/recordings/challenge-development.jsonl").exists() or not (ROOT / "scripts/v3/v3_on_bills.py").exists(), reason="recordings are not here")
def test_the_app_without_guards_asks_what_the_scorer_counts(monkeypatch):
    from scripts import draw_development
    if why := draw_development.draw():
        pytest.skip(why)
    from aushank import mock
    monkeypatch.setattr(BillReading, "only", BillReading.only)                                                             # the scorer replaces both for its whole process: they are put back after this test
    monkeypatch.setattr(mock, "pairs", mock.pairs)
    monkeypatch.syspath_prepend(str(ROOT / "scripts/v3"))
    import v3_on_bills as v
    from aushank.match import Matcher
    reg, ch, pol = v.tools()
    m, n = Matcher(reg, ch, pol), 0
    for r in [json.loads(x) for x in (DEV / "manifest.jsonl").read_text(encoding="utf-8").splitlines()][:40]:
        if not (DEV / r["image"]).exists():
            continue
        reader = Reader(Replay(None, ROOT / "v3data/recordings/challenge-development.jsonl", "replay"), simple.config())
        b = reader.read([Doc(r["doc_id"], DEV / r["image"], "challenge-development")])[0].only("fo")
        rows = guard.left_out(b, reader.last_replies[0])
        p = simple_page.page(b, m, rows, None, frozenset(), {})
        truth = {"doc_id": r["doc_id"], "lines": [{k: x.get(k) for k in ("sno", "product", "batch", "expiry", "qty", "amount")} for x in r["truth"]["lines"]]}
        _, idle = mock.run(b, truth, [v.s.RULES[1]], reg, ch, pol)
        assert sum(x["status"] == "check" for x in p["lines"]) == int(mock.reviewed(list(idle), v.s.TAUS["fo_part"]).sum())
        given = len(parse.lines(reader.last_replies[0]["f"], "f")[0])
        assert sum("Patram" in x["views"] for x in p["lines"]) == given and sum("plain OCR" in x["views"] for x in p["lines"]) + len(p["other_rows"]) == len(parse.witness_lines(reader.last_replies[0]["o"]))
        for x in p["lines"]:
            if x["status"] == "stop" or x["reasons"] and "on the failed list" in x["reasons"][0]:
                assert x["candidates"], (r["doc_id"], x)
        n += 1
    assert n >= 10


def test_the_defaults_are_those_that_were_measured():
    cost = json.loads((ROOT / "product/guard_cost.json").read_text(encoding="utf-8"))
    real = cost["real bills of V1 that passed the gate"]["guards"]
    assert cost["guard"] == guard.VERSION and set(real) >= {*guard.LINE, *guard.PAGE}
    known = {k for k in (*guard.LINE, *guard.PAGE) if "not_measured" not in real[k]}
    assert guard.ON & known == {k for k in known if real[k]["extra_looks_per_100_rows"] < 1}
    assert {*guard.LINE, *guard.PAGE} - known == {"two_tables", "no_column"} <= guard.ON      # its cost on real bills is not known: the recordings do not hold what it needs
    two = json.loads((ROOT / "product/two_tables.json").read_text(encoding="utf-8"))
    assert two["guard"] == guard.VERSION and two["one bill in the picture"]["asked"] == 0
    assert pages.VERSION and "safe" not in (ROOT / "app/index.html").read_text(encoding="utf-8").lower()
