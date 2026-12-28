"""The evidence record of a stored bill says what the app holds, names what is open, fills in nothing and writes nothing."""
import hashlib
import json
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "app"), str(ROOT / "src"), str(ROOT)]
import evidence  # noqa: E402
import server  # noqa: E402


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    return server.App("openai", True)


@pytest.fixture
def get(app):
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(app))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield lambda p: urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f"http://127.0.0.1:{http.server_port}{p}", timeout=20)
    http.shutdown()


def files() -> dict:
    return {f.name: f.read_bytes() for f in server.STORE.iterdir()}


def test_the_record_holds_what_the_app_shows_and_writes_nothing(app):
    for s in app.samples:
        app.read(b"", s["id"])
    before = files()
    for s in app.samples:
        r, d = app.look(s["id"]), app.evidence(s["id"])
        own = {x["line"]: x for x in d["lines"]}
        assert len(own) == len(r["lines"])
        for x in r["lines"]:
            y = own[x["index"]]
            assert y["used"]["batch"] == (x["batch"] or "not recorded") and y["open"] == bool(x["needs"]) and y["position"] == x["place"]["text"] and y["rule"] == (x["evaluated"] or y["rule"])
            for name, k in evidence.READERS:
                assert (y["readings"][k] or {}).get("batch") == ((x["views"].get(name) or {}).get("batch") or None)
            assert [c["batch"] for c in y["listed"]] == [c["batch"] for c in x["candidates"]]
        assert (d["state"] == "OPEN") == (not r["finished"]) == bool(d["open_items"])
        assert sum(x["open"] for x in d["lines"]) + r["to_count"] <= len(d["open_items"])
        assert d["bill"]["live_or_recorded"] == "recorded" and d["bill"]["picture_sha256"] == hashlib.sha256((ROOT / "app/samples" / s["image"]).read_bytes()).hexdigest() == s["sha256"]
        html = evidence.page(d)
        assert not re.search(r"\bsafe\b", html, re.I) and "does not clear a medicine" in html and ("OPEN:" in html) == (not r["finished"])
    assert before == files()


def test_open_lines_stand_first_and_say_what_is_asked(app):
    app.read(b"", "photo")
    d = app.evidence("photo")
    assert d["state"] == "OPEN" and d["lines"][0]["open"] and d["lines"][0]["asked_of_a_person"] in d["open_items"][0]
    assert not d["lines"][0]["readers_agree_on_the_batch"] and "The readers differ" in evidence.page(d)


def test_an_answer_of_a_person_appears_with_its_time(app):
    app.read(b"", "carbon")
    assert app.evidence("carbon")["state"] == "OPEN"
    at = app.decide("carbon", 5, "confirmed")["at"]
    d = app.evidence("carbon")
    x = next(x for x in d["lines"] if x["line"] == 5)
    assert x["answers_of_a_person"] == [{"what": "The pack shows the failed batch", "value": None, "expiry": None, "at": at}] and d["state"] != "OPEN" and d["result"]["status"] == "STOP SALE"
    assert [h["what"] for h in d["history"]] == ["Bill read", "A person decided"] and d["history"][1]["at"] == at
    app.read(b"", "carbon")                                             # read anew: the answer is history and no longer counts
    d = app.evidence("carbon")
    assert d["state"] == "OPEN" and [h["belongs_to_an_earlier_reading"] for h in d["history"]] == [True, True, False]


def test_a_line_that_could_not_be_checked_stays_open(app):
    app.read(b"", "photo")
    k = app.look("photo")["to_look_at"][0]
    app.decide("photo", k, "unverified")
    d = app.evidence("photo")
    assert d["state"] == "OPEN" and "It stays open" in d["lines"][0]["answers_of_a_person"][0]["what"]


def test_a_typed_number_and_a_count_are_shown_as_typed_by_a_person(app):
    app.read(b"", "photo")
    k = app.look("photo")["to_look_at"][0]
    app.correct("photo", k, "ZZTOP9981", "")
    d = app.evidence("photo")
    x = next(x for x in d["lines"] if x["line"] == k)
    assert x["open"] and x["used"]["batch"] == "ZZTOP9981" and x["used"]["read_before_a_person_typed"] and x["answers_of_a_person"][0]["value"] == "ZZTOP9981"
    assert x["readings"]["patram"]["batch"] != "ZZTOP9981"               # what the readers read stays as it was
    app.read(b"", "folded")
    n = app.look("folded")["shown"]
    app.count("folded", n + 1)
    d = app.evidence("folded")
    assert d["page"]["counted_by_a_person"]["printed"] == n + 1 and d["page"]["lines_missing"] == 1 and any("not on the screen" in t for t in d["open_items"])
    app.add("folded", "", "", "A MEDICINE")
    assert any("A person added this line" in a["what"] for x in app.evidence("folded")["lines"] for a in x["answers_of_a_person"])


def test_a_typed_number_does_not_erase_why_the_line_was_flagged(app):
    r = app.read(b"", "carbon")["pages"][0]
    x = next(x for x in r["lines"] if x["status"] == "stop")
    app.correct("carbon", x["index"], "ZZZ999", "")
    y = next(y for y in app.evidence("carbon")["lines"] if y["line"] == x["index"])
    assert y["before_a_person_typed"]["status"] == "STOP SALE" and y["before_a_person_typed"]["listed"][0]["batch"] == x["candidates"][0]["batch"]
    assert "Listed batch then" in evidence.page(app.evidence("carbon"))


def test_after_a_new_list_the_history_shows_both_versions(app, tmp_path):
    f = tmp_path / "list.csv"
    head = "product,batch,manufactured,expiry,maker,reason,list,source\n"
    f.write_text(head + "A,QQ77Z1234,,2028-05,,,state-2026-11,\n", encoding="utf-8")
    app.lists = [f]
    app.load_list()
    app.read(b"", "carbon")
    old = app.reg.mark
    f.write_text(head + "A,QQ77Z1234,,2028-05,,,state-2026-11,\nB,WDH-007291,,2029-04,,,state-2026-12,\n", encoding="utf-8")
    d = app.evidence("carbon")                                           # the files are new, and the app has not taken them in yet: said, not hidden
    assert "changed" in d["versions"]["list_files"] and d["lines"][0]["status"] != "STOP SALE"
    assert d["state"] == "OPEN" and "not compared with the new ones" in d["open_items"][0]              # an old answer must not look finished
    app.recheck()
    d = app.evidence("carbon")
    assert app.reg.mark != old and [h["list_version"] for h in d["history"]] == [old, app.reg.mark] and d["versions"]["list_version"] == app.reg.mark and d["versions"]["list_files"] == "as loaded"
    assert d["state"] == "OPEN" and d["lines"][0]["status"] == "STOP SALE" and d["lines"][0]["listed"][0]["batch"] == "WDH-007291"
    assert d["history"][1]["what"] == "Stored bill checked again"


def test_what_was_never_kept_is_not_filled_in(app):
    app.read(b"", "carbon")
    f = server.STORE / "carbon.json"
    (server.STORE / "own1.json").write_text(json.dumps({**json.loads(f.read_text(encoding="utf-8")), "label": "Photo", "by": "Patram"}), encoding="utf-8")
    d = app.evidence("own1")
    assert d["bill"]["picture_sha256"] == "not kept" and d["bill"]["model"] == "not recorded" and d["bill"]["read_at"] == "not recorded" and d["history"] == [] and d["bill"]["live_or_recorded"] == "live"


def test_unknown_and_damaged_bills_get_a_plain_sentence(app, get):
    app.read(b"", "carbon")
    (server.STORE / "torn.json").write_text("{", encoding="utf-8")
    (server.STORE / "odd.json").write_text("[1]", encoding="utf-8")
    for p, say in (("nobody", "not stored"), ("torn", "damaged"), ("odd", "damaged")):
        for end in ("", ".json"):
            with pytest.raises(urllib.error.HTTPError) as e:
                get(f"/evidence/{p}{end}")
            assert e.value.code == 404 and say in e.value.read().decode()
    for p in ("/evidence/../server", "/evidence/record.jsonl", "/evidence/carbon/1"):
        with pytest.raises(urllib.error.HTTPError):
            get(p)
    r = get("/evidence/carbon.json")
    assert "aushank-evidence-carbon.json" in r.headers["Content-Disposition"] and json.load(r)["bill"]["key"] == "carbon"
    assert "Evidence record" in get("/evidence/carbon").read().decode()


def test_text_of_a_bill_cannot_become_part_of_the_page(app):
    app.read(b"", "carbon")
    f, bad = server.STORE / "carbon.json", "<script>alert(1)</script>"
    d = json.loads(f.read_text(encoding="utf-8"))
    d["label"] = bad
    for v in d["lines"][0]["views"].values():
        v["cells"]["product"]["value"] = v["cells"]["batch"]["value"] = f"{bad}77"
    d["by"] = bad
    f.write_text(json.dumps(d), encoding="utf-8")
    html = evidence.page(app.evidence("carbon"))
    assert "<script" not in html and "&lt;script&gt;" in html
    x = app.evidence("carbon")
    x["lines"][0]["listed"] = [{"batch": "A1", "medicine": bad, "expiry": bad, "maker": bad, "failed_for": bad, "list": bad, "source": "javascript:alert(1)"}]
    html = evidence.page(x)
    assert "<script" not in html and 'href="javascript' not in html


def test_a_damaged_log_is_tolerated(app):
    app.read(b"", "carbon")
    with open(server.STORE / server.RECORD, "a", encoding="utf-8") as g:
        g.write('{"what": "read", "key": "carb\n[1, 2]\n{"what": "again", "key": "carbon", "lines": "none", "status": 7}\n{"what": "strange", "key": "carbon"}\n')
    d = app.evidence("carbon")
    assert [h["what"] for h in d["history"]] == ["Bill read", "Stored bill checked again"] and d["history"][1]["at"] == "not recorded" and evidence.page(d)


def test_the_first_system_has_no_such_record(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    with pytest.raises(ValueError, match="simple system"):
        server.App("openai", True, "v1").evidence("carbon")


def test_the_record_carries_the_time_it_was_made(app):
    app.read(b"", "carbon")
    assert app.evidence("carbon")["made_at"][:10] == time.strftime("%Y-%m-%d")
