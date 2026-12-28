"""The Evidence Lab. What it shows has to come out of the rules of the app at that moment, on invented lists, and must not touch a bill or a list of the user."""
import hashlib
import json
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
import lab  # noqa: E402
import server  # noqa: E402

CASES = lab.cases()["cases"]
RUN = [x["id"] for x in CASES if x.get("go") != "newlist"]


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STORE", tmp_path / "store")
    return server.App("openai", True)


@pytest.fixture
def web(app):
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.handler(app))
    threading.Thread(target=http.serve_forever, daemon=True).start()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def ask(path, post=False):
        try:
            r = opener.open(urllib.request.Request(f"http://127.0.0.1:{http.server_port}{path}", data=b"" if post else None), timeout=120)
            return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()
    yield ask
    http.shutdown()


def prints(folder: Path) -> dict:
    return {str(f.relative_to(folder)): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(folder.rglob("*")) if f.is_file()}


def test_what_the_page_gets(app, web):
    code, raw = web("/api/lab")
    d = json.loads(raw)
    assert code == 200 and d["live"] is False and len(d["examples"]) >= 5 and len(d["challenge"]) >= 7
    for x in d["examples"] + d["challenge"]:
        assert all(x[k] for k in ("id", "title", "group", "question", "image", "rule", "matching", "expected", "limitation")), x["id"]
        assert web(x["image"])[0] == 200 and "safe" not in json.dumps(x).lower()


@pytest.mark.parametrize("ident", RUN)
def test_a_case_says_what_came_out(app, ident):
    r, case = lab.run(app, ident), next(x for x in CASES if x["id"] == ident)
    assert r["readings"] == "recorded" and r["list"]["invented"] and r["model"].startswith("vllm:patram") and r["holds"] == (r["result"] in case["want"])
    assert "safe" not in json.dumps(r).lower() and r["line"]["human"]
    p = r["line"]["printed"]
    if p:
        for who in ("patram", "ocr"):
            assert r["line"][who]["right"] == lab.same(r["line"][who]["batch"], p["batch"])
    if r["crop"]:
        w, h = Image.open(lab.picture(Path(r["image"]).name)).size
        a, b, c, d = r["crop"]
        assert r["place"] == "from the generator" and 0 <= a < c <= w and 0 <= b < d <= h
    else:
        assert r["place"] is None


def test_the_examples_show_what_their_titles_say(app):
    r = {x: lab.run(app, x) for x in RUN}
    f, o = lambda x: r[x]["line"]["patram"]["right"], lambda x: r[x]["line"]["ocr"]["right"]          # noqa: E731
    assert f("patram-right") and not o("patram-right") and o("ocr-right") and not f("ocr-right") and not f("both-wrong") and not o("both-wrong")
    assert not r["both-wrong"]["line"]["exact_patram"] and not r["both-wrong"]["line"]["exact_ocr"] and r["both-wrong"]["line"]["status"] == "check"
    assert r["line-lost"]["line"]["index"] is None and r["line-lost"]["status"] != "no_match"


def test_two_bills_in_one_photo_are_asked_about(app):
    r, kept = lab.run(app, "two-bills"), json.loads((ROOT / "app/lab/two_bills_read.json").read_text(encoding="utf-8"))
    assert hashlib.sha256(lab.picture("two_bills.jpg").read_bytes()).hexdigest() == kept["file_sha256"] and r["model"] == kept["model"]      # this picture was read, not the two pages it is made of
    assert r["result"] == "asks" and any("two bills" in x for x in r["page_reasons"]) and r["lines_printed"] == kept["printed"]


def test_a_failure_is_shown_as_one(app):
    r = lab.run(app, "missed")
    assert r["holds"] is False and r["line"]["status"] == "no_match" and "does not clear" in r["line"]["human"] and r["expected_miss"]


def test_the_answer_is_computed_and_changes_with_the_list(app, monkeypatch):
    whole = lab.cases()
    other = json.loads(json.dumps(whole))
    next(x for x in other["cases"] if x["id"] == "clean")["listed"] = []
    monkeypatch.setattr(lab, "cases", lambda: other)
    r = lab.run(app, "clean")
    assert r["result"] == "no_match" and r["holds"] is False and not r["line"]["exact_patram"]
    monkeypatch.setattr(lab, "cases", lambda: whole)
    assert lab.run(app, "clean")["result"] == "stop"


def test_the_lab_touches_no_bill_and_no_list(app, web):
    app.read(b"", "carbon")
    mark, bills, lists, own = app.reg.mark, prints(server.STORE), prints(ROOT / "data/registry"), prints(ROOT / "app/lab")
    for x in RUN:
        assert web(f"/api/lab/run/{x}", True)[0] == 200
    assert web("/api/lab/newlist", True)[0] == 200
    assert (mark, bills, lists, own) == (app.reg.mark, prints(server.STORE), prints(ROOT / "data/registry"), prints(ROOT / "app/lab"))


def test_a_new_list_finds_the_stored_bill_and_closes_no_open_question():
    r = lab.new_list()
    assert r["invented"] and r["readings"] == "recorded" and r["bills"] == 3 and r["decided_by_a_person"] == 0
    a, b = r["steps"][0]["list"], r["steps"][-1]["list"]
    assert b["entries"] == a["entries"] + 1 and a["mark"] != b["mark"]
    want = lab.cases()["new_list"]["added"][0]
    assert [x["listed"] for x in r["affected"]] == [want] and r["affected"][0]["new"] and r["affected"][0]["status"] == "stop"
    assert r["still_open"] == r["still_open_before"] and [x["key"] for x in r["still_open"]] == ["folded"]
    assert all(x["model_calls"] == 0 for x in r["steps"]) and r["steps"][0]["questions_answered_from_the_recording"] > 0
    assert f"{r['steps'][0]['questions_answered_from_the_recording']} recorded replies" in r["steps"][0]["text"]
    assert all(x["questions_answered_from_the_recording"] == 0 for x in r["steps"][1:])          # the second check asks nobody anything
    assert all(x["seconds"] >= 0 for x in r["steps"]) and sum(x["seconds"] for x in r["steps"]) > 0


def test_the_calls_to_a_model_are_counted(tmp_path, monkeypatch):
    """The counter stands where the app calls a model: a call made while the bills are checked again shows up in that step."""
    from aushank.backends import OpenAIBackend
    monkeypatch.setattr(server, "STORE", tmp_path / "unused")
    monkeypatch.setattr(OpenAIBackend, "run", lambda self, requests: [])
    real = server.App.recheck

    def asks(self, *a, **k):
        OpenAIBackend.run(None, ["one", "two"])
        return real(self, *a, **k)
    monkeypatch.setattr(server.App, "recheck", asks)
    assert [x["model_calls"] for x in lab.play(tmp_path)["steps"]] == [0, 2, 0, 2]


def test_fresh_needs_a_server_and_never_falls_back(app, web):
    code, raw = web("/api/lab/run/clean?fresh=1", True)
    d = json.loads(raw)
    assert code == 400 and "No Patram server" in d["error"] and "line" not in d


def test_a_dead_server_is_told_as_such_also_when_the_app_is_the_program(tmp_path, monkeypatch):
    """Started as a program the app is the module __main__. Its own error has to come back, or the page takes a dead server for a mistake of the user."""
    import types
    monkeypatch.setenv("PATRAM_BASE_URL", "http://127.0.0.1:9/v1")
    main = types.ModuleType("aushank_app_as_a_program")
    main.__file__ = str(ROOT / "app/server.py")
    monkeypatch.setitem(sys.modules, main.__name__, main)
    from aushank import witness
    monkeypatch.setattr(witness, "words", witness.words)
    exec(compile((ROOT / "app/server.py").read_text(encoding="utf-8"), main.__file__, "exec"), main.__dict__)
    main.STORE = tmp_path / "store"
    app = main.App("openai", False)
    assert main.NoModel is not server.NoModel
    with pytest.raises(main.NoModel, match="not shown in its place"):
        lab.run(app, "clean", True)


def test_what_is_not_there(web):
    assert web("/api/lab/run/nothing", True)[0] == 400 and web("/api/lab/run/new-list", True)[0] == 400
    assert web("/api/lab/run/../../x", True)[0] == 404 and web("/lab/none.jpg")[0] == 404 and web("/lab/cases.json")[0] == 404 and web("/lab/../server.py")[0] == 404


def test_the_pictures_are_small_and_the_rules_choose_the_same_cases():
    assert sum(f.stat().st_size for d in ("app/lab", "app/samples/lab") for f in (ROOT / d).iterdir()) < 6_000_000
    if not list((ROOT / "v3data/challenge-development/images").glob("*.png")):
        pytest.skip("the development pictures are not drawn here")
    if not (ROOT / ".git").exists():
        pytest.skip("the sheet with the drawn blur opens only in a Git clone, where the lock of V3 can be checked: v3/challenge.py")
    sys.path.insert(0, str(ROOT / "scripts"))
    import make_lab
    c = make_lab.choose()
    assert json.loads(json.dumps(c.cases)) == CASES and c.others_ == lab.cases()["others"]


def test_a_page_without_one_line_in_question_names_every_open_task(app):
    r = lab.run(app, "two-bills")
    assert r["status"] == "stop" and "Count the printed lines" in r["line"]["human"] and "flagged line" in r["line"]["human"]
