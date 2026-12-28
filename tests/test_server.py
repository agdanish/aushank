"""The connection to a vLLM server, against a small stand-in that answers in the same format."""
import base64
import io
import json
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from PIL import Image

from aushank import parse, prompts
from aushank.backends.openai_http import OpenAIBackend
from aushank.schema import Params, Request

TOKENS = ['{"', "lines", '": [{"', "batch", '": "', "AB", "8", "1", '"}]}']


class Server:
    """Plays back a list of behaviours, one per request, then keeps answering properly."""

    def __init__(self, *plan):
        self.plan, self.bodies, self.bare = list(plan), [], False
        me = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a): pass

            def reply(self, code, payload):
                raw = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def do_GET(self):
                self.reply(200, {"data": [{"id": "patram"}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                me.bodies.append(body)
                step = me.plan.pop(0) if me.plan else "ok"
                if step == "busy":
                    return self.reply(503, {"error": "overloaded"})
                if step == "strict" and "repetition_penalty" in body:
                    return self.reply(400, {"error": "Unrecognized request argument: repetition_penalty"})
                if step == "slow down":
                    self.send_response(429)
                    self.send_header("Retry-After", "7")
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
                if step == "used up":
                    return self.reply(429, {"error": "Budget has been exceeded for this key"})
                if step == "no probabilities" and "logprobs" in body:
                    return self.reply(400, {"error": "UnsupportedParamsError: does not support parameters: ['logprobs', 'top_logprobs']"})
                if step == "too long":
                    return self.reply(400, {"error": "prompt is longer than the context"})
                if step == "no key":
                    return self.reply(401, {"error": "wrong key"})
                if step == "no choices":
                    return self.reply(200, {"choices": []})
                if step == "dies":                                       # promises an answer and closes the line in the middle of it
                    self.send_response(200)
                    self.send_header("Content-Length", "5000")
                    self.end_headers()
                    self.wfile.write(b'{"choices": [')
                    return self.wfile.flush()
                if step == "bare" or me.bare:
                    return self.reply(200, {"choices": [{"message": {"content": "".join(TOKENS)}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 3000, "completion_tokens": 600}})
                content = [{"token": t, "logprob": -0.9 if t == "8" else -0.001,
                            "top_logprobs": [{"token": t, "logprob": -0.9}, {"token": "B", "logprob": -0.95}]} for t in TOKENS]
                self.reply(200, {"choices": [{"message": {"content": "".join(TOKENS)}, "finish_reason": "length" if step == "cut" else "stop",
                                              "logprobs": {"content": content + [{"token": "<|im_end|>", "logprob": 0.0}]}}],
                                 "usage": {"prompt_tokens": 2900, "completion_tokens": len(TOKENS)}})

        self.http = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.http.server_port}/v1"


@pytest.fixture
def ask(monkeypatch):
    monkeypatch.setattr("aushank.backends.openai_http.time.sleep", lambda s: None)

    def go(*plan):
        s = Server(*plan)
        b = OpenAIBackend(s.url, concurrency=1)
        assert b.health() == ["patram"]
        return s, b.run([Request(Image.new("RGB", (30, 20), "red"), prompts.table(), Params(700))])[0]
    return go


def test_request_is_complete_and_probabilities_come_back(ask):
    s, c = ask()
    body = s.bodies[0]
    assert (body["temperature"], body["top_p"], body["top_k"], body["repetition_penalty"], body["seed"], body["max_tokens"]) == (0.0, 1.0, -1, 1.0, 0, 700)
    picture, text = body["messages"][0]["content"]
    assert Image.open(io.BytesIO(base64.b64decode(picture["image_url"]["url"].split(",")[1]))).size == (30, 20)
    assert text["text"] == prompts.table()
    assert c.error is None and c.prompt_tokens == 2900 and not c.truncated
    assert "".join(t.text for t in c.tokens) == c.text                       # the end mark is dropped, so positions fit
    line = parse.lines(c, "f")[0][0]
    assert line.get("batch") == "AB81" and line.cells["batch"].logprob == -0.9
    assert [t.top for t in c.tokens if t.text == "8"][0][1] == ("B", -0.95)   # the doubt keeps its alternative


def test_busy_server_is_asked_again_and_a_cut_reply_is_marked(ask):
    s, c = ask("busy", "busy", "cut")
    assert len(s.bodies) == 3 and c.error is None and c.truncated


def test_a_server_that_refuses_extra_fields_is_asked_without_them(ask):
    s, c = ask("strict")
    assert c.error is None and len(s.bodies) == 2 and "repetition_penalty" not in s.bodies[1]


def test_a_refused_request_is_an_error_and_never_an_empty_reading(ask):
    s, c = ask("too long")
    assert len(s.bodies) == 1 and c.error.startswith("HTTP 400") and c.text == ""


def test_a_server_that_dies_in_the_middle_of_an_answer_is_asked_again(monkeypatch):
    from aushank.backends import openai_http
    monkeypatch.setattr(openai_http.time, "sleep", lambda s: None)
    req = [Request(Image.new("RGB", (60, 40), "white"), "x", Params(), {"view": "f"})]
    s = Server("dies", "no choices", "ok")
    c = OpenAIBackend(s.url, retries=4, timeout=5).run(req)[0]
    assert not c.error and "AB81" in c.text and len(s.bodies) == 3
    for step, final in (("too long", True), ("no key", False)):                                                         # a refusal of this page, and a mistake in our setup
        c = OpenAIBackend(Server(step).url, retries=2, timeout=5).run(req)[0]
        assert c.error and c.final is final
    c = OpenAIBackend(Server(*["dies"] * 3).url, retries=2, timeout=5).run(req)[0]
    assert c.error and not c.final


PIC = [Request(Image.new("RGB", (60, 40), "white"), "x", Params(), {"view": "f"})]


@pytest.fixture
def team_api(monkeypatch, tmp_path):
    """The stand-in, reached as if it were the API that BharatGen gives to teams."""
    from aushank.backends import openai_http
    naps = []
    monkeypatch.setattr(openai_http.time, "sleep", naps.append)
    monkeypatch.setattr(openai_http, "USAGE", tmp_path / "usage.jsonl")

    def go(*plan, **kw):
        s = Server(*plan)
        return s, OpenAIBackend(s.url, api_key="team-key-0123456789", concurrency=1, timeout=5, hosted=True, **kw), naps
    return go


def test_the_team_api_is_asked_politely_and_named_for_what_it_is(team_api):
    s, b, naps = team_api("slow down", "slow down", "ok")
    c = b.run(PIC)[0]
    assert not c.error and len(s.bodies) == 3 and max(naps) > 6                                  # waited as long as the server said, and that was no failed try
    assert b.identity == "api:patram1.5-7B@weights-not-checkable" and s.bodies[-1]["model"] == "patram1.5-7B"


def test_pace_stays_under_the_limit_of_the_team_api(team_api):
    s, b, naps = team_api()
    b.gap = 0.7
    b.run(PIC * 4)
    assert sum(naps) >= 0.7 * 3 - 0.2                                                            # the naps are not slept here, so each one is counted from the start


def test_credits_are_counted_across_runs_and_stop_the_run(team_api, monkeypatch):
    s, b, _ = team_api()
    s.bare = True
    b.run(PIC * 5)
    assert abs(b.spent - 5 * (3000 * 30 + 600 * 90) / 1e6) < 1e-9
    monkeypatch.setenv("PATRAM_CREDITS_MAX", "0.8")
    b2 = OpenAIBackend(s.url, concurrency=1, hosted=True)
    assert abs(b2.spent - b.spent) < 1e-9                                                        # a new process knows what the last one used
    out = b2.run(PIC * 3)
    assert [bool(c.error) for c in out] == [False, True, True] and "credits" in out[-1].error and not out[-1].final
    monkeypatch.delenv("PATRAM_CREDITS_MAX")
    s, b, _ = team_api("used up")
    out = b.run(PIC * 4)
    assert all("used up" in c.error for c in out) and len(s.bodies) == 1                          # no hammering on an empty account


def test_a_server_without_probabilities_still_reads(team_api):
    s, b, _ = team_api("no probabilities")
    s.bare = True
    c, d = b.run(PIC * 2)
    assert not c.error and c.tokens is None and b.probabilities is False and len(s.bodies) == 3 and "logprobs" not in s.bodies[-1]
    assert parse.lines(c, "f")[0][0].get("batch") == "AB81"


def test_address_and_key_never_reach_an_error_text(monkeypatch, tmp_path):
    monkeypatch.setattr("aushank.backends.openai_http.time.sleep", lambda s: None)
    monkeypatch.setattr("aushank.backends.openai_http.USAGE", tmp_path / "usage.jsonl")
    b = OpenAIBackend("http://secret-host.invalid:9/v1", api_key="team-key-0123456789", retries=1, timeout=2)
    assert b.hosted and "secret-host" not in b.run(PIC)[0].error
    assert b.safe("failed at http://secret-host.invalid:9/v1/x with team-key-0123456789") == "failed at $PATRAM_BASE_URL/x with ***"


def test_settings_come_from_one_place(monkeypatch, tmp_path):
    from aushank.backends.openai_http import settings
    f = tmp_path / "env"
    f.write_bytes("\ufeffHF_TOKEN=x\r\nPATRAM_BASE_URL=https://a.example/v1\r\nexport PATRAM_API_KEY='k1'\r\n".encode())
    for n in ("PATRAM_BASE_URL", "PATRAM_API_KEY", "PATRAM_MODEL_NAME", "PATRAM_REVISION"):
        monkeypatch.delenv(n, raising=False)
    monkeypatch.setenv("PATRAM_ENV_FILE", str(f))
    assert settings() == {"PATRAM_BASE_URL": "https://a.example/v1", "PATRAM_API_KEY": "k1"} and OpenAIBackend().hosted
    monkeypatch.setenv("PATRAM_BASE_URL", "http://localhost:8000/v1")                             # our own server: the key of the team API must not travel there
    b = OpenAIBackend()
    assert b.key == "none" and b.model == "patram" and not b.hosted


class Flaky:
    """The pretend reader, with one page look that gets no answer, or is refused for good."""
    identity = "SIMULATED flaky"

    def __init__(self, inner, final):
        self.inner, self.final, self.broken = inner, final, True

    def run(self, rs):
        from aushank.schema import Completion
        out = self.inner.run(rs)
        return [Completion("", error="HTTP 502: Bad Gateway" if not self.final else "HTTP 400: too long", final=self.final)
                if self.broken and r.meta["view"] == "f" and r.meta["doc_id"].endswith("0001") else c for r, c in zip(rs, out)]


@pytest.mark.parametrize("final", [False, True])
def test_no_result_is_written_while_a_call_has_no_answer(tmp_path, monkeypatch, capsys, make_doc, final):
    """A page without an answer, scored as a page that could not be read, would make a baseline look worse than it is."""
    import sys

    import evaluate
    from aushank import data
    from aushank.backends.simulated import SimulatedReader
    rows = []
    for split in ("calibration", "test"):
        for k in range(3):
            doc, _, d = make_doc(500 + k + 10 * (split == "test"), "ruled", "clean_scan", n=4)
            name = f"{split}-{k:04d}"
            (tmp_path / "data/synthetic/images").mkdir(parents=True, exist_ok=True)
            d.image.save(tmp_path / f"data/synthetic/images/{name}.png")
            rows.append({"doc_id": name, "split": split, "image": f"images/{name}.png", "group": "ruled", "recipe": "clean_scan", "truth": {**doc.truth, "doc_id": name}})
    monkeypatch.setattr(data, "DATA", tmp_path / "data")
    data.write("synthetic", rows, tmp_path / "data")
    flaky = Flaky(SimulatedReader(char_error=0.0, drop_row=0.0), final)
    monkeypatch.setattr(evaluate, "make", lambda kind: flaky)
    monkeypatch.setattr(evaluate, "WithWitness", lambda inner: WithoutOcr(inner))
    out = tmp_path / "out"

    def go(*more):
        monkeypatch.setattr(sys, "argv", ["evaluate.py", "--sets", "synthetic", "--out", str(out), *more])
        return evaluate.main()
    assert go("--live", "--backend", "simulated") == 3 and not (out / "summary.json").exists()
    err = capsys.readouterr().err
    assert "NOTHING WAS WRITTEN" in err and ("refused for good" in err) is final
    if final:                                                                                                            # a person has looked: the page itself is the reason
        assert go("--live", "--backend", "simulated", "--keep-refusals") == 0
        s = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        assert len(s["refused_calls"]) == 2 and s["sets"]["synthetic"]["methods"]["plain"]["missed_per_100"] > 30
    else:
        flaky.broken = False                                                                                             # the server is back: only the missing calls are asked
        assert go("--live", "--backend", "simulated") == 0
        s = json.loads((out / "summary.json").read_text(encoding="utf-8"))
        assert not s["refused_calls"] and s["sets"]["synthetic"]["methods"]["plain"]["missed_per_100"] == 0
    first = (out / "summary.json").read_text(encoding="utf-8")
    assert go() == 0 and (out / "summary.json").read_text(encoding="utf-8") == first                                                    # and the run can be replayed without the model


class WithoutOcr:
    """Page geometry as usual; the OCR witness finds nothing. Keeps the test quick."""

    def __init__(self, inner):
        self.inner, self.identity = inner, inner.identity

    def run(self, rs):
        from aushank.backends.witness import _geometry
        from aushank.schema import Completion
        rest = [r for r in rs if r.meta["view"] not in ("o", "geom")]
        got = iter(self.inner.run(rest))
        return [Completion('{"head": null, "lines": []}') if r.meta["view"] == "o" else _geometry(r) if r.meta["view"] == "geom" else next(got) for r in rs]


def test_an_api_without_a_list_of_models_is_asked_one_question(monkeypatch):
    b, asked, code = OpenAIBackend("https://api.example/v1", model="patram1.5-7B", api_key="k" * 20), [], [404]

    def call(path, body=None):
        asked.append(path)
        if path == "/models":
            raise urllib.error.HTTPError(path, code[0], "no", {}, None)
        return {"choices": []}
    monkeypatch.setattr(b, "_call", call)
    assert b.health() == ["patram1.5-7B"] and asked == ["/models", "/chat/completions"]
    code[0] = 401                                                                                # a wrong key is a wrong key
    with pytest.raises(urllib.error.HTTPError):
        b.health()


def test_a_server_that_sends_no_number_as_probability_costs_no_reply(monkeypatch):
    b = OpenAIBackend("http://localhost:1/v1", retries=1)
    content = [{"token": "E", "logprob": None}, {"token": " 8", "logprob": float("nan"), "top_logprobs": [{"token": " B", "logprob": None}, {"token": " 8", "logprob": -.7}]}, {"token": " 1"}, {"token": " 2", "logprob": -.7}]
    monkeypatch.setattr(b, "_call", lambda *a: {"choices": [{"message": {"content": "E 8 1 2"}, "logprobs": {"content": content}, "finish_reason": "stop"}], "usage": {}})
    c = b.run(PIC)[0]
    assert not c.error and [t.logprob for t in c.tokens] == [None, None, None, -.7] and c.tokens[1].top == [(" 8", -.7)]
