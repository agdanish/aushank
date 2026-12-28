"""Many bills at once, a run that is killed, a server that has moods: the replies stay the same, and none is lost, asked twice or invented."""
import json
import random
import subprocess
import sys
import threading
import time
import urllib.error
from pathlib import Path

import pytest
from PIL import Image
from test_server import PIC, Server

from aushank.backends import OpenAIBackend, Replay, WithWitness, openai_http
from aushank.backends.cache import InUse
from aushank.backends.pool import Pool, arrivals
from aushank.backends.simulated import SimulatedReader
from aushank.reader import Config, Reader
from aushank.schema import Completion, Params, Request

ROOT = Path(__file__).resolve().parents[1]
NO_OCR = Config(use_witness=False, ask_doubt=True, ask_raw=True)


class Moody:
    """The pretend reader behind a pool of threads, with answers that overtake each other."""
    identity = "SIMULATED moody"

    def __init__(self, limit=6, fail=lambda r: False):
        self.sim, self.pool, self.fail, self.asked, self.most, self.now = SimulatedReader(char_error=0.08), Pool(limit), fail, [], 0, 0

    bills_at_once = property(lambda self: self.pool.limit)

    def hungry(self):
        return self.pool.hungry()

    def _one(self, r):
        self.now += 1
        self.most = max(self.most, self.now)
        time.sleep(random.random() * 0.02)
        self.now -= 1
        self.asked.append((r.meta["doc_id"], r.meta["view"]))
        return Completion("", error="HTTP 502") if self.fail(r) else self.sim._one(r)

    def each(self, rs):
        return arrivals({self.pool.submit(r.meta["rank"], lambda r=r: self._one(r), r.meta.get("picture")): i for i, r in enumerate(rs)})


def rows(f):
    return {(d["doc_id"], d["view"]): {k: v for k, v in d.items() if k not in ("at", "sec", "key")} for d in map(json.loads, f.read_text(encoding="utf-8").splitlines())}


@pytest.fixture(scope="module")
def docs(make_doc):
    return [make_doc(300 + k, lay, rec, n=5)[0] for k, (lay, rec) in enumerate([("ruled", "clean_scan"), ("open", "worn_scan"), ("boxed", "phone"), ("dense", "photocopy"), ("ruled", "faded_scan")])]


def test_many_bills_at_once_read_the_same_as_one_after_the_other(docs, tmp_path):
    class Plain(SimulatedReader):
        identity = "SIMULATED moody"
    one = Reader(Replay(WithWitness(Plain(char_error=0.08), workers=0), tmp_path / "a.jsonl"), NO_OCR)
    one.backend.inner.__class__ = type("Alone", (WithWitness,), {"bills_at_once": 1})
    many = Moody()
    got = Reader(Replay(WithWitness(many), tmp_path / "b.jsonl"), NO_OCR)
    a, b = one.read(docs), got.read(docs)
    strip = lambda x: {k: v for k, v in x.to_json().items() if k != "seconds"}                                             # noqa: E731
    assert [strip(x) for x in a] == [strip(x) for x in b] and many.most > 2
    assert rows(tmp_path / "a.jsonl") == rows(tmp_path / "b.jsonl") and len(many.asked) == len(set(many.asked))


def test_a_run_that_is_killed_goes_on_with_what_is_missing(docs, tmp_path):
    f = tmp_path / "r.jsonl"
    whole = Moody()
    Reader(Replay(WithWitness(whole), tmp_path / "whole.jsonl"), NO_OCR).read(docs)
    Reader(Replay(WithWitness(Moody()), f), NO_OCR).read(docs[:3])
    lines = f.read_text(encoding="utf-8").splitlines(keepends=True)
    f.write_text("".join(lines[:9]) + lines[9][:40], encoding="utf-8")                                 # the moment of the kill: half a line at the end
    later = Moody()
    r = Reader(Replay(WithWitness(later), f), NO_OCR)
    r.read(docs)
    assert not r.failed and later.asked and len(later.asked) < len(whole.asked)
    kept = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.endswith("}")]
    assert len({d["key"] for d in kept}) == len(kept) and {(d["doc_id"], d["view"]) for d in kept} == set(rows(tmp_path / "whole.jsonl"))
    Reader(Replay(None, f, "replay"), NO_OCR).read(docs)                                               # nothing was glued to the half line


def test_strips_are_not_cut_while_the_position_of_the_table_is_missing(docs, tmp_path):
    """They would be cut in other places, recorded, and replayed for ever."""
    f, sick = tmp_path / "r.jsonl", Moody(fail=lambda r: r.meta["view"] == "where" and r.meta["doc_id"] == docs[1].doc_id)
    r = Reader(Replay(WithWitness(sick), f), NO_OCR)
    r.read(docs)
    assert [(d, v) for d, v, _ in r.failed] == [(docs[1].doc_id, "where")] and not {v for d, v in rows(f) if d == docs[1].doc_id} & {"geom", "s0", "p0"}
    Reader(Replay(WithWitness(Moody()), f), NO_OCR).read(docs)
    Reader(Replay(WithWitness(Moody()), tmp_path / "clean.jsonl"), NO_OCR).read(docs)
    assert rows(f) == rows(tmp_path / "clean.jsonl")


def test_two_runs_cannot_write_one_recording(tmp_path):
    f = tmp_path / "r.jsonl"
    code = f"import sys,time; sys.path.insert(0,{str(ROOT / 'src')!r}); from aushank.backends.cache import _claim; from pathlib import Path; _claim(Path({str(f)!r})); print('mine',flush=True); time.sleep(60)"
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    try:
        assert p.stdout.readline().strip() == "mine"
        m = Moody()
        with pytest.raises(InUse):
            Replay(m, f).run(PIC)
        assert not m.asked                                                                             # and no call was spent
    finally:
        p.kill()
        p.wait()
    Replay(SimulatedReader(), f)._begin()                                                              # a killed run leaves no lock behind


def test_the_first_bill_goes_first_and_questions_about_one_picture_stay_together():
    p, order, gate = Pool(1), [], threading.Event()
    jobs = [p.submit((0,), gate.wait, "x")]
    time.sleep(0.05)
    for rank, group in (((2, 0), "b"), ((1, 1), "a"), ((2, 1), "b"), ((1, 0), "a"), ((0, 9), None), ((5, 0), "x")):
        jobs.append(p.submit(rank, lambda r=rank: order.append(r), group))
    gate.set()
    [j.result(5) for j in jobs]
    assert order == [(5, 0), (0, 9), (1, 0), (1, 1), (2, 0), (2, 1)]


def test_ocr_from_the_shelf_is_the_same_and_costs_nothing(tmp_path, monkeypatch, make_doc):
    from aushank.backends import witness
    calls = []
    monkeypatch.setattr(witness, "_one", lambda r: calls.append(r.pixels().size) or Completion('{"head": null, "lines": []}', seconds=7.0))
    doc = make_doc(310, n=3)[0]
    assert witness.prepare([doc], tmp_path, tell=lambda s: None) == 0 and len(calls) == 1
    r = Reader(WithWitness(SimulatedReader(), shelf=tmp_path), Config())
    r.read([doc])
    assert len(calls) == 1 and r.last_replies[0]["o"].seconds == 7.0


# ---- a server with moods ------------------------------------------------------------------------
@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(openai_http.time, "sleep", lambda s: None)


def test_five_alternatives_are_better_than_no_probabilities(quick, monkeypatch):
    b, seen = OpenAIBackend("http://localhost:1/v1", concurrency=1), []

    def call(path, body=None, timeout=None):
        seen.append(body)
        if body.get("top_logprobs", 0) > 5 or body["max_tokens"] == 9999:                              # the second message quotes the whole request, as many servers do
            raise urllib.error.HTTPError(path, 400, "no", {}, __import__("io").BytesIO(b"top_logprobs must be at most 5" if body["max_tokens"] != 9999 else json.dumps({"error": "too long", "request": {"top_k": -1, "seed": 0, "logprobs": True}}).encode()))
        return {"choices": [{"message": {"content": "A"}, "logprobs": {"content": [{"token": "A", "logprob": -0.5, "top_logprobs": []}]}}]}
    monkeypatch.setattr(b, "_call", call)
    img = Image.new("RGB", (30, 20))
    a, c, d = (b.run([Request(img, "x", Params(n, top=t))])[0] for n, t in ((10, 1), (20, 8), (9999, 1)))
    assert a.tokens and c.tokens and seen[2]["top_logprobs"] == 5 and b.probabilities
    assert d.error and d.final and b.extra and b.seed                                                  # one page that is too long changes nothing for the others


def test_a_server_that_is_down_is_waited_for_and_that_is_no_failed_try(quick, monkeypatch):
    b, n = OpenAIBackend("http://localhost:1/v1", concurrency=2, retries=2), []

    def call(path, body=None, timeout=None):
        n.append(path)
        if len(n) < 14:
            raise urllib.error.URLError("refused")
        return {"choices": [{"message": {"content": "A"}}]}
    monkeypatch.setattr(b, "_call", call)
    assert [c.error for c in b.run(PIC * 2)] == [None, None] and "/models" in n
    n.clear()
    b.patience = 1
    monkeypatch.setattr(b, "_call", lambda *a, **k: (_ for _ in ()).throw(urllib.error.URLError("refused")))
    out = b.run(PIC * 5)
    assert all(c.error and not c.final for c in out) and "no server for" in b.stop                      # and in the end it says so once, not a thousand times


def test_too_many_requests_make_it_slower_and_calm_makes_it_faster(quick):
    s = Server("slow down")
    b = OpenAIBackend(s.url, concurrency=8, hosted=False)
    b.gap = b.least_gap = 0.001
    assert not b.run(PIC)[0].error and b.pool.limit == 4 and b.gap > 0.001
    b.run(PIC * 60)
    assert 4 < b.pool.limit <= 8


def test_a_file_that_is_no_picture_costs_only_itself(quick, tmp_path):
    def broken():
        raise OSError("truncated")
    s = Server()
    bad = Request(broken, "y", Params(), {"view": "f", "doc_id": "bad"})
    out = Replay(OpenAIBackend(s.url, concurrency=2), tmp_path / "r.jsonl").run([*PIC, bad])
    assert not out[0].error and out[1].final and "truncated" in out[1].error and len(s.bodies) == 1


def test_the_plan_asks_for_everything_once_and_an_interim_score_is_no_result(tmp_path, monkeypatch, docs):
    import evaluate
    gate = pytest.importorskip("gate", reason="the decision script is not part of the public copy")
    from aushank import data
    names = []
    for k, d in enumerate(docs):
        (tmp_path / "data/synthetic/images").mkdir(parents=True, exist_ok=True)
        d.source.save(tmp_path / f"data/synthetic/images/{k}.png")
        names.append({"doc_id": d.doc_id, "split": "calibration", "image": f"images/{k}.png", "group": "g", "recipe": d.truth["recipe"], "truth": d.truth})
    monkeypatch.setattr(data, "DATA", tmp_path / "data")
    data.write("synthetic", names, tmp_path / "data")
    monkeypatch.setattr(evaluate, "FIRST_BILLS", 2)
    monkeypatch.setattr(evaluate, "SHELF", tmp_path / "shelf")
    monkeypatch.setattr("aushank.backends.witness._one", lambda r: Completion('{"head": null, "lines": []}'))

    def go(out, *more, fail=lambda r: False):
        m = Moody(fail=fail)
        monkeypatch.setattr(evaluate, "make", lambda kind: m)
        monkeypatch.setattr(sys, "argv", ["evaluate.py", "--sets", "synthetic", "--tune-only", "--out", str(tmp_path / out), *more])
        return evaluate.main(), m.asked
    assert go("plain", "--live")[0] == 0
    code, first = go("plan", "--live", "--plan", fail=lambda r: r.meta["view"] == "raw")
    assert code == 3 and not (tmp_path / "plan/summary.json").exists() and [v for _, v in first[:3]] != ["raw"]
    s = json.loads((tmp_path / "plan/so_far.json").read_text(encoding="utf-8"))["sets"]["synthetic/calibration"]
    assert s["page"]["bills"] == s["looks"]["bills"] == 5 and "full" not in s and "raw" not in s["looks"]["sets"]["synthetic"]["methods"] and s["looks"]["simulated"]
    assert gate.main(["--from", str(tmp_path / "plan"), "--so-far"]) == 0
    code, rest = go("plan", "--live", "--plan")
    assert code == 0 and {v for _, v in rest} == {"raw"}
    assert (tmp_path / "plan/summary.json").read_text(encoding="utf-8") == (tmp_path / "plain/summary.json").read_text(encoding="utf-8")
    assert rows(tmp_path / "plan/recordings/synthetic-calibration.jsonl") == rows(tmp_path / "plain/recordings/synthetic-calibration.jsonl")


def test_the_fake_server_says_that_it_is_one():
    fake = pytest.importorskip("fake_patram_server", reason="not part of the public copy")
    assert "SIMULATED" in fake.NAME and "SIMULATED" in OpenAIBackend("http://localhost:1/v1", model=fake.NAME).identity
    r = subprocess.run([sys.executable, str(ROOT / "tools/fake_patram_server.py"), "--pages", "test"], capture_output=True, text=True)
    assert r.returncode and "tuning and calibration pages only" in r.stderr


def cpu_server(monkeypatch):
    """serve/cpu_server.py without torch: what is no arithmetic can be tested on any computer."""
    import importlib.util
    import types
    nn = types.SimpleNamespace(Module=object)
    monkeypatch.setitem(sys.modules, "torch", types.SimpleNamespace(nn=nn, Tensor=object, inference_mode=lambda: lambda f: f))
    spec = importlib.util.spec_from_file_location("cpu_server", ROOT / "serve/cpu_server.py")
    cpu = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cpu)
    return cpu


def test_guessed_tokens_never_change_a_reply(monkeypatch):
    """The model of this test knows what it wants to write. Whatever is guessed, exactly that comes out, in far fewer passes."""
    cpu = cpu_server(monkeypatch)
    rows = [f'{{"sno": "{i}", "product": "TAB {i % 3}", "batch": "K{i * 7919 % 1000}", "qty": "{i % 5}"}}' for i in range(12)]
    replies = [[ord(c) for c in "\n".join(rows)], [ord(c) for c in "\n".join(rows[4:9])], [1, 2, 3], [5] * 40]
    for most in (0, 1, 7, 31):
        g, passes, written = cpu.Guess(keep=700), 0, []
        for want in replies:
            g.start()
            got, draft = [], []
            while len(got) < len(want):
                passes += 1
                for i in range(len(draft) + 1):
                    if len(got) == len(want):
                        break
                    got.append(want[len(got)])
                    g.add(got[-1])
                    if i < len(draft) and draft[i] != got[-1]:
                        break
                draft = g.next(most)
                assert len(draft) <= most and cpu.Guess.START not in draft
            written += got
        assert written == [t for r in replies for t in r]
        assert passes == len(written) if not most else most < 7 or passes < len(written) / 3


def test_the_processor_server_stops_work_that_nobody_waits_for(monkeypatch):
    """Without the model and without torch: only who is answered, and when it gives up."""
    import http.client
    from http.server import ThreadingHTTPServer
    cpu = cpu_server(monkeypatch)

    class Slow:
        lock, steps = threading.Lock(), []

        def read(self, image, prompt, most, top, gone):
            for k in range(most):
                if gone():
                    self.steps.append(k)
                    raise cpu.Gone
                time.sleep(0.02)
            return {"text": "ok", "in": 1, "out": most, "cut": False, "reused": 0, "tokens": [], "seconds": {"first_token": 0, "total": 0}}
    me = Slow()
    srv = ThreadingHTTPServer(("127.0.0.1", 0), cpu.handler(me, "x", None))
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def ask(n):
        c = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=20)
        c.request("POST", "/v1/chat/completions", json.dumps({"max_tokens": n, "messages": [{"role": "user", "content": "x"}]}))
        return c
    first = ask(5000)                                                                                  # a hundred seconds of work
    time.sleep(0.2)
    first.close()
    began = time.monotonic()
    assert json.loads(ask(2).getresponse().read())["choices"][0]["message"]["content"] == "ok" and time.monotonic() - began < 5 and me.steps
    srv.shutdown()
