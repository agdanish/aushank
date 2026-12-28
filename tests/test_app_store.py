"""The app after the first answer: pages that nobody read, a new list, a damaged file. Second red team, 26 December 2026. The replies are hand-made."""
import csv
import io
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from html import escape
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "app")]
import server                                                                      # noqa: E402
import test_redteam as t                                                           # noqa: E402

from aushank import check, codes                                                       # noqa: E402
from aushank.reader import Config, Reader                                       # noqa: E402
from aushank.schema import Cell, Completion, Line, ReadLine                                           # noqa: E402


class Played(t.Fake):
    """bad: pages without an answer. empty: pages without a table. listed: pages whose first line is the listed batch."""

    def __init__(self, bad=(), listed=(), empty=()):
        super().__init__(None)
        self.bad, self.listed, self.empty = bad, listed, empty

    def run(self, requests):
        out = []
        for r in requests:
            d = r.meta["doc_id"].removesuffix("r")
            p = int(d.rsplit("-p", 1)[1]) if "-p" in d else 1
            if p in self.bad and r.meta["view"] == "f":
                out.append(Completion("", error="HTTP 500: broken"))
                continue
            self.page = t._reply([] if p in self.empty else t._bill(t.LISTED if p in self.listed else "HK77120", t.EXPIRY if p in self.listed else "09/28"))
            out += super().run([r])
        return out


def pdf(n):
    pages = []
    for k in range(n):
        im = Image.new("RGB", (600, 800), "white")
        ImageDraw.Draw(im).text((50, 50), f"page {k}", fill="black")
        pages.append(im)
    f = io.BytesIO()
    pages[0].save(f, "PDF", save_all=True, append_images=pages[1:])
    return f.getvalue()


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    a = server.App("simulated", False, "v1")
    a.pretend = False
    a.play = lambda fake=None, **k: setattr(a, "live", Reader(server.Told(fake or Played(**k), a._tell), Config(use_witness=False)))
    return a


def test_a_page_without_an_answer_is_named_after_a_new_list(app):
    app.play(bad=(2,))
    r = app.read(pdf(3), label="PDF")
    assert [p["status"] == "cannot_check" for p in r["pages"]] == [False, True, False]
    again = app.recheck()
    assert again["bills"] == 2 and len(again["unread"]) == 1 and "page 2" in again["unread"][0]["bill"]
    assert app.recheck()["unread"], "asking twice does not clear it"
    assert not app.looked(again["unread"][0]["key"])["unread"] and app.recheck()["bills"] == 2                          # only a person clears it
    app.looked("../../LIMITS")
    assert not [f for f in server.STORE.iterdir() if f.suffix == ".part"]


def test_pages_beyond_the_sixth_are_named_after_a_new_list(app):
    app.play(listed=(7,))
    r = app.read(pdf(8), label="PDF")
    assert len(r["pages"]) == 6 and r["of"] == 8
    again = app.recheck()
    assert not again["hits"] and [u["bill"].split(", ")[-1] for u in again["unread"]] == ["pages 7 to 8"]


def test_a_page_that_could_not_be_checked_is_named_and_holds_no_picture(app):
    app.play(empty=(1,))
    assert app.read(pdf(1), label="PDF")["pages"][0]["status"] == "cannot_check"
    again = app.recheck()
    assert again["bills"] == 0 and len(again["unread"]) == 1 and "No medicine lines" in again["unread"][0]["why"]
    assert all(f.stat().st_size < 400 for f in server.STORE.iterdir())


def test_an_upload_that_fails_as_a_whole_says_so_at_once_and_leaves_no_note(app):
    app.play(bad=(1, 2))
    with pytest.raises(server.NoModel):
        app.read(pdf(2), label="PDF")
    assert not list(server.STORE.iterdir())


def test_one_page_that_breaks_the_app_does_not_lose_the_others(app, monkeypatch):
    app.play()
    sheet = app._page
    monkeypatch.setattr(app, "_page", lambda doc, *a: sheet(doc, *a) if not doc.doc_id.endswith("-p2") else 1 / 0)
    r = app.read(pdf(3), label="PDF")
    assert [bool(p.get("error")) for p in r["pages"]] == [False, True, False] and "page 2" in app.recheck()["unread"][0]["bill"]


def test_missing_probabilities_are_still_said_after_a_new_list(app):
    app.play(t.Fake(Completion(json.dumps({"lines": t._bill("HK77120")}))))
    assert app.read(pdf(1), label="PDF")["pages"][0]["warnings"]
    assert "probabilit" in json.dumps(app.recheck()["warnings"])


def test_a_damaged_file_in_the_store_is_named_and_the_others_are_checked(app):
    app.play(listed=(1,))
    app.read(pdf(1), label="PDF")
    for name, text in (("half.json", '{"doc_id": "x", "lin'), ("list.json", "[]"), ("null.json", "null"), ("bytes.json", "\ud800"), ("half.unread", "{")):
        (server.STORE / name).write_bytes(text.encode("utf-8", "surrogatepass"))
    again = app.recheck()
    assert again["bills"] == 1 and again["hits"][0]["status"] == "stop" and len(again["unread"]) == 5
    assert all(any(name in u["why"] for u in again["unread"]) for name in ("half.json", "list.json", "null.json", "bytes.json", "half.unread"))


def test_a_medicine_called_infinity_keeps_its_name(app):
    app.play(t.Fake(t._reply(t._bill("HK77120", product="Infinity NaN Care 5 TAB"))))
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(app))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    try:
        direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        r = json.loads(direct.open(urllib.request.Request(f"http://127.0.0.1:{http.server_port}/api/check", pdf(1), method="POST"), timeout=60).read())
    finally:
        http.shutdown()
    assert r["pages"][0]["lines"][0]["product"] == "Infinity NaN Care 5 TAB"
    assert server.finite({"a": [float("inf"), float("nan"), 1.5, "Infinity"], "b": (float("-inf"),)}) == {"a": [None, None, 1.5, "Infinity"], "b": [None]}


def test_every_warning_of_the_app_has_a_hindi_text():
    page = (ROOT / "app/index.html").read_text(encoding="utf-8")
    keys = re.findall(r"\['([^']+)','", page.split("const HINDI_NOTE=[")[1].split("]];")[0])
    said = [server.BLURRED, check.NO_DOUBT, *check._PLAIN.values(), *check.plain(["two looks at this page disagree on most lines: take a sharper photo"])]
    assert "two looks at this page disagree on most lines" in (ROOT / "src/aushank/reader.py").read_text(encoding="utf-8")
    assert [w for w in said if sum(k in w for k in keys) != 1] == [] and [k for k in keys if not any(k in w for w in said)] == []


@pytest.mark.parametrize("strips", [False, True])
def test_a_page_upside_down_is_turned_once_even_when_the_strips_showed_something(app, monkeypatch, strips):
    class Flat(t.Fake):
        def run(self, requests):
            self.page = t._reply(t._bill(t.LISTED) if all(r.meta["doc_id"].endswith("r") for r in requests) else [])
            return super().run(requests)
    app.play(Flat(None))
    if strips:
        read = app.live.read

        def with_strips(docs, *a):
            out = read(docs, *a)
            if not out[0].lines:
                out[0].lines = [Line(0, {"s0": ReadLine({"product": Cell("x")})})]
            return out
        monkeypatch.setattr(app.live, "read", with_strips)
    r = app.read(pdf(1), label="PDF")["pages"][0]
    assert r["status"] == "stop" and not [f for f in server.STORE.iterdir() if f.suffix == server.UNREAD]


def test_the_first_screen_shows_a_misread_number_that_a_plain_search_does_not_find(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    a = server.App("openai", True, "v1")
    e = a.example()
    if e is None:                                                                    # new recordings may hold no such case: then the page leaves the example out
        pytest.skip("no sample bill shows a misread number near a failed batch")
    line = next(x for x in a.read(b"", e["id"])["pages"][0]["lines"] if x.get("once") == e["read"])
    assert line["status"] == "check" and line["readings"]["f"] == e["read"] and line["candidates"][0]["batch"] == e["listed"]
    assert codes.batch(e["read"]) not in a.reg.index and codes.batch(e["listed"]) in a.reg.index


def test_a_placeholder_is_never_shown_as_a_reading_of_patram(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    a = server.App("openai", True, "v1")
    a.pretend = True
    for s in a.samples:
        r = a.read(b"", s["id"])["pages"][0]
        assert r["simulated"] and "Patram" not in json.dumps([r["headline"], r["warnings"], [x["reasons"] for x in r["lines"]]])
    page = (Path(server.HERE) / "index.html").read_text(encoding="utf-8")
    assert page.count("Read by Patram") == 2 and "FAKE='Placeholder reply, not from Patram'" in page      # both stand behind the question whether it is a placeholder


def test_every_reason_of_the_matcher_has_a_hindi_text():
    code = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ROOT / "src/aushank").glob("*.py")))
    page = (ROOT / "app/index.html").read_text(encoding="utf-8")
    keys = re.findall(r"\['([^']+)','", page.split("const HINDI_WHY=[")[1].split("]];")[0])
    calls = [x for x in code.splitlines() if "Decision(" in x or x.strip().startswith("why = [") or x.startswith("DIFFERS")]
    said = [x for c in calls for x in re.findall(r'"([^"]{20,})"', c) if "match a failed batch" not in x and "expiry_agrees" not in x]
    said += [f"batch number and {x} match a failed batch" for x in ("expiry", "product")]
    assert len(said) >= 10 and [x for x in said if not any(k in x for k in keys)] == [] and [k for k in keys if not any(k in x for x in said)] == []


# ---- the end of a recall: a person decides, prints a slip, saves the record

def csv_rows(app):
    text = server.paper.table(app.events())
    assert text.startswith("\ufeff")
    return list(csv.DictReader(io.StringIO(text[1:])))


@pytest.fixture
def stopped(app):
    app.play(listed=(1,))
    r = app.read(pdf(1), label="PDF")["pages"][0]
    return r["key"], next(x for x in r["lines"] if x["status"] == "stop")


def test_a_slip_exists_only_for_a_line_that_a_person_has_confirmed(app, stopped):
    key, x = stopped
    with pytest.raises(ValueError, match="no slip"):
        app.slip(key, x["index"])
    app.decide(key, x["index"], "different")
    with pytest.raises(ValueError, match="no slip"):
        app.slip(key, x["index"])
    d = app.decide(key, x["index"], "confirmed")
    page, c = app.slip(key, x["index"]), x["candidates"][0]
    assert d["slip"] == f"/slip/{key}/{x['index']}"
    for part in (c["batch"], c["product"], server.paper.list_name(c["list"]), c["source"], x["qty"], server.paper.month(c["expiry"]), "PDF of "):
        assert part and escape(part) in page, part
    assert page.count("<input") == len(server.paper.BLANKS) and "value=" not in page and "safe" not in page.lower() and "not a laboratory result" in page
    app.decide(key, x["index"], "undo")
    with pytest.raises(ValueError, match="no slip"):
        app.slip(key, x["index"])
    for args in ((key, 99, "confirmed"), (key, "0", "confirmed"), (key, x["index"], "safe"), (key, x["index"], "looked"), ("../x", 0, "confirmed"), ("gone", 0, "confirmed")):
        with pytest.raises(ValueError):
            app.decide(*args)


def test_text_from_a_bill_cannot_become_part_of_the_slip(app):
    evil = '<img src=x onerror="alert(1)">'
    page = server.paper.slip(evil, {"batch": evil, "product": evil, "expiry": evil, "qty": evil, "no": evil}, {"batch": evil, "product": evil, "maker": evil, "source": "javascript:alert(1)"}, evil, evil)
    assert "<img" not in page and "javascript:" not in page


def test_a_decision_is_kept_and_ends_when_the_bill_is_read_anew_or_another_batch_is_listed(app, stopped, monkeypatch):
    key, x = stopped
    app.recheck()
    waiting = app.status()["again"]["open"]
    app.decide(key, x["index"], "different")
    assert app.status()["again"]["open"] == waiting - 1 and app.recheck()["hits"][0]["decided"]["decision"] == "different" and app.status()["again"]["open"] == waiting - 1
    again = server.App("simulated", False, "v1")                                                                             # after a restart
    again.load_list()
    assert again.recheck()["hits"][0]["decided"]["decision"] == "different"
    code = server.code_of(x)
    monkeypatch.setattr(server, "code_of", lambda y: code + "9")                                                       # the line now meets another failed batch
    assert again.recheck()["hits"][0]["decided"] is None
    app.note("read", key=key, lines=[])
    assert (key, x["index"], code) not in app.decided


def test_the_record_says_what_was_checked_when_against_which_list_and_what_a_person_decided(app, stopped):
    key, x = stopped
    app.decide(key, x["index"], "confirmed")
    app.typed("ZZ99871", "04/27")
    app.typed("  ", "")
    rows = csv_rows(app)
    line = next(r for r in rows if r["What happened"] == "Bill read" and r["Answer"] == "STOP SALE" and r["Line"])
    assert line["Batch as read"] == x["batch"] and line["Lists held"] == app.reg.coverage and line["Batches on these lists"] == str(len(app.reg)) and line["Read by"] == "Patram" and re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d$", line["Time"])
    assert [r["Decision of a person"] for r in rows if r["What happened"] == "A person decided"] == ["The pack shows the failed batch"]
    assert [(r["Batch as read"], r["Answer"]) for r in rows if r["What happened"] == "Batch number typed"] == [("ZZ99871", "No match in the lists held")]
    n = len(rows)
    app.recheck()
    app.recheck()
    assert len(csv_rows(app)) == n                                                                                     # the same lists with the same answers are no news
    assert "safe" not in server.paper.table(app.events()).lower()


def test_pages_that_were_not_read_stand_in_the_record(app):
    app.play(bad=(2,))
    app.read(pdf(8), label="PDF")
    assert [r["Bill"].split(", ")[-1] for r in csv_rows(app) if r["What happened"] == "Page not read"] == ["page 2", "pages 7 to 8"]
    app.looked(app.recheck()["unread"][0]["key"])
    assert csv_rows(app)[-1]["What happened"].startswith("A person looked")


def test_a_spreadsheet_cannot_change_a_batch_number_or_run_one():
    for t in ("=1+1", "+91", "-5", "@x", "0071", "06E12", "123456789012", "1-2026", "06/27", "Mar-27", "MAR27", "10.50"):
        assert server.paper.cell(t) == "'" + t, t
    for t in ("AB1234", "LGQ01/199/01", "12", "MARK27", "2026-12-26 14:02", ""):
        assert server.paper.cell(t) == t, t
    assert server.paper.cell("a\r\nb\x00".replace("\x00", "")) == "a b"


def test_half_a_line_in_the_record_costs_only_that_line(app, stopped):
    key, x = stopped
    with open(server.STORE / server.RECORD, "ab") as f:
        f.write(b'{"what": "read", "ke')
    app.decide(key, x["index"], "confirmed")
    assert server.App("simulated", False, "v1").decided[(key, x["index"], server.code_of(x))]["decision"] == "confirmed"


def wait_for(yes, seconds=20):
    end = time.monotonic() + seconds
    while not yes() and time.monotonic() < end:
        time.sleep(0.02)
    return yes()


def test_a_new_list_file_is_taken_in_by_itself_and_shown(app, tmp_path):
    f = tmp_path / "list.csv"
    rows = (ROOT / "data/registry/nsq_sample.csv").read_text(encoding="utf-8").splitlines(keepends=True)
    f.write_text("".join(r for r in rows if t.LISTED not in r), encoding="utf-8")
    app.lists = [f]
    app.load_list()
    app.play(listed=(1,))
    assert app.read(pdf(1), label="PDF")["pages"][0]["status"] == "no_match"
    assert not app.status()["checking"] and app.status()["again"] is None                                             # the lists are the same: nothing to do
    head = rows[0].strip().split(",")
    entry = dict.fromkeys(head, "") | {"product": "Test tablets", "batch": t.LISTED, "expiry": codes.expiry(t.EXPIRY), "list": "state-2026-12"}
    f.write_text("".join(r for r in rows if t.LISTED not in r).rstrip("\n") + "\n" + ",".join(entry[h] for h in head) + "\n", encoding="utf-8")
    assert app.status()["checking"] and wait_for(lambda: app.again)
    s = app.status()["again"]
    assert s["new"] == s["open"] == 1 and s["by_itself"] and "December 2026" in s["coverage"] and app.status()["as_of"] == "2026-12"
    h = app.recheck()["hits"][0]
    app.decide(h["key"], h["index"], "confirmed")
    assert app.status()["again"]["new"] == 0 and "Stored bill checked again" in [r["What happened"] for r in csv_rows(app)]
    f.write_text("batch\n\x00", encoding="utf-8")                                                                      # a file that is being written: the lists of before stay
    app.lists = [f, tmp_path]
    app.status()
    assert wait_for(lambda: app.trouble) and app.status()["batches"] == len(app.reg) > 1 and "still in use" in app.status()["trouble"]


def test_the_last_check_names_what_no_list_can_clear(app):
    app.play(empty=(2,))
    app.read(pdf(2), label="PDF")
    app.recheck()
    assert app.status()["again"]["unread"] == 1
    app._recheck = None
    app.again["maybe_missing"] = ["x"]
    assert app.status()["again"]["maybe_missing"] == 1


def test_a_picture_with_too_many_points_is_named_as_that(app):
    f = io.BytesIO()
    Image.new("1", (20000, 15000)).save(f, "PNG")
    app.play()
    with pytest.raises(ValueError, match="too many points"):
        app.read(f.getvalue())
    with pytest.raises(ValueError, match="cannot be opened"):
        app.read(b"no picture")


def test_every_upload_sees_its_own_progress(app):
    seen, gate, first = {}, threading.Event(), threading.Event()

    class Slow(Played):
        def run(self, requests):
            first.set()
            gate.wait(20)
            return super().run(requests)
    app.play(Slow())
    a = threading.Thread(target=lambda: seen.update(a=app.read(pdf(1), label="PDF", ask="a")))
    a.start()
    assert first.wait(20)
    b = threading.Thread(target=lambda: seen.update(b=app.read(pdf(2), label="PDF", ask="b")))
    b.start()
    assert wait_for(lambda: "Another bill" in app.at.get("b", {}).get("text", "")) and "Another" not in app.at["a"]["text"]
    gate.set()
    a.join(30)
    b.join(30)
    assert len(seen["a"]["pages"]) == 1 and len(seen["b"]["pages"]) == 2 and app.at == {}


def test_the_new_addresses_answer_over_http(app, stopped):
    key, x = stopped
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(app))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    direct, url = urllib.request.build_opener(urllib.request.ProxyHandler({})), f"http://127.0.0.1:{http.server_port}"
    try:
        with pytest.raises(urllib.error.HTTPError) as e:
            direct.open(f"{url}/slip/{key}/{x['index']}", timeout=20)
        assert e.value.code == 404
        d = json.loads(direct.open(urllib.request.Request(url + "/api/decide", json.dumps({"key": key, "line": x["index"], "decision": "confirmed"}).encode(), method="POST"), timeout=20).read())
        assert b"Return slip" in direct.open(url + d["slip"], timeout=20).read()
        r = direct.open(url + "/api/record.csv", timeout=20)
        assert "attachment" in r.headers["Content-Disposition"] and r.read().startswith(b"\xef\xbb\xbfTime,")
    finally:
        http.shutdown()
