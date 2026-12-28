"""The two experiments that are off: tables as markdown, and more tiles for the whole page. Off, nothing that is sent or recorded changes."""
import sys
from pathlib import Path

import pytest

from PIL import Image

from aushank import parse, prompts
from aushank.backends import OpenAIBackend, Replay
from aushank.reader import Config, Doc, Reader, _Page
from aushank.schema import Completion, Params, Request, Token

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools")]


def request(cfg: Config, view: str = "f", size=(3000, 4000)):
    pg = _Page(Doc("d", None))
    pg._img, pg.matrix = Image.new("RGB", size, "white"), None
    return Reader(None, cfg)._req(pg, view, "p", lambda: pg.whole)


def test_off_by_default(monkeypatch):
    monkeypatch.delenv("AUSHANK_LAYOUT", raising=False)
    monkeypatch.delenv("AUSHANK_MAX_CROPS", raising=False)
    cfg = Config()
    assert (cfg.layout, cfg.max_crops) == ("json", 0)
    r = request(cfg)
    assert r.params.max_crops == 0 and "crops" not in r.meta["draw"]
    assert prompts.table("bill", cfg.layout) == prompts.ALL["table"] and prompts.strip("bill", cfg.layout) == prompts.ALL["strip"]


def test_more_tiles_show_more_pixels_and_record_apart(monkeypatch):
    monkeypatch.setenv("AUSHANK_MAX_CROPS", "48")
    more, plain = request(Config()), request(Config(max_crops=0))
    assert more.params.max_crops == 48 and more.meta["draw"] != plain.meta["draw"]
    assert more.pixels().width > 1.3 * plain.pixels().width
    tape = Replay(None, ROOT / "no-such-file", "live", identity="x")
    assert tape.key(more) != tape.key(plain)
    assert request(Config(), "o").params.max_crops == 0


def test_server_is_asked_for_tiles_only_when_switched_on():
    b, sent = OpenAIBackend("http://localhost:9/v1"), []

    def call(path, body=None, timeout=None):
        sent.append(body)
        return {"choices": [{"message": {"content": "x"}, "finish_reason": "stop"}], "usage": {}}

    b._call = call
    img = Image.new("RGB", (20, 20), "white")
    b._one(Request(img, "p", Params()))
    b._one(Request(img, "p", Params(max_crops=48)))
    assert "mm_processor_kwargs" not in sent[0] and sent[1]["mm_processor_kwargs"] == {"max_crops": 48}


def test_markdown_reply_of_the_fake_server_is_read_like_json():
    import json
    pytest.importorskip("fake_patram_server", reason="not part of the public copy")
    from fake_patram_server import as_grid
    rows = [{"sno": "1", "product": "PARA 500", "batch": "EE26A005", "expiry": "05/27", "qty": "2", "amount": "10.50"},
            {"sno": "2", "product": "CETI", "batch": None, "expiry": None, "qty": "1", "amount": "3.00"}]
    toks = [Token('{"lines": [{"batch": "', -0.001)] + [Token(ch, -0.5 if i == 3 else -0.001) for i, ch in enumerate("EE26A005")] + [Token('"}]}', -0.001)]
    c = as_grid(Completion(json.dumps({"lines": rows}), toks, 100, 90))
    assert c.text.startswith("| " + prompts.HEADINGS) and parse.trouble(c) is None
    read = parse.lines(c, "f")[0]
    assert [x.get("batch") for x in read] == ["EE26A005", None]
    assert read[0].get("product") == "PARA 500" and read[0].get("amount") == "10.50"
    assert read[0].cells["batch"].logprob == -0.5 and read[0].cells["batch"].char_doubt[3] > 0.3


def test_look_ab_counts_each_read_number_once():
    from look_ab import right, summarise
    truth = [{"batch": "A123"}, {"batch": "A123"}, {"batch": "B9"}, {"batch": None}]
    assert right(truth, [{"batch": "A123"}, {"batch": "B8"}]) == (1, 3)
    page = {"right": 1, "of": 3, "rows": 2, "rows_of": 4, "trouble": False, "in": 100, "out": 50, "sec": 1.0}
    s = summarise({"json24": [page], "json48": [{**page, "right": 2, "in": 101}]})
    assert s["json48"]["against_json24"] == {"pages_better": 1, "pages_worse": 0} and s["json48"]["tiles_honoured"] is False
