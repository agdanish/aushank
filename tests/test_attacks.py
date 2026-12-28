"""Defects that an attack on the app found on 28 December, each with the reply or file that brought it out. Invented bills and hand-made replies only: this shows what the app does with such a reply, not how often Patram gives one."""
import io
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "app"), str(ROOT / "tests")]
from test_product_failures import BILL, GOOD, app, photo, with_      # noqa: E402,F401
import server                                                        # noqa: E402
from aushank import codes, page as pages                             # noqa: E402
from aushank.backends import OpenAIBackend, WithWitness              # noqa: E402
from aushank.reader import Reader                                    # noqa: E402
from aushank.registry import Registry                                # noqa: E402
from aushank.schema import Completion                                # noqa: E402

NONE = {"amounts": []}
GOOD = [{**r, "sno": None} for r in GOOD]
EMPTY = {"sno": None, "product": None, "batch": None, "expiry": None, "qty": None, "amount": None}


def go(app, f, o, raw=None, totals=NONE):
    app.play(f, o, totals=totals)
    return app.read(raw or photo())["pages"][0]


@pytest.mark.parametrize("last", [EMPTY, {**EMPTY, "sno": "4"}, {**EMPTY, "sno": "4", "product": "[illegible]", "batch": "[illegible]", "qty": "3"}])
def test_1_a_row_that_patram_reports_but_cannot_read_is_never_dropped_in_silence(app, last):
    p = go(app, [*GOOD, last], GOOD)
    assert not p["finished"] and p["status"] != "no_match"


def test_1_a_row_behind_the_list_without_a_batch_key(app):
    p = go(app, Completion(json.dumps({"lines": GOOD}) + '\n{"product": "ORS POWDER", "expiry": "05/27", "amount": "450.42"}'), GOOD)
    assert not p["finished"]


def test_2_a_row_of_plain_ocr_with_a_medicine_and_no_number_is_a_question(app):
    p = go(app, GOOD, [*GOOD, {**EMPTY, "product": "ORS POWDER 21GM", "amount": "450.42"}])
    assert p["other_rows"] and not p["finished"]


@pytest.mark.parametrize("kind", ["TIFF", "GIF"])
def test_3_a_file_with_several_pictures_is_not_answered_for_the_first_alone(app, kind):
    a, b, f = Image.open(io.BytesIO(photo())), Image.open(io.BytesIO(photo(text=False))), io.BytesIO()
    a.save(f, kind, save_all=True, append_images=[b])
    app.play(GOOD, GOOD)
    try:
        r = app.read(f.getvalue())
    except ValueError:                                               # refused in words: also right
        return
    assert r["of"] == 2


def test_4_months_whose_batches_are_not_held_are_not_claimed(app, monkeypatch, tmp_path):
    """A compiled list with fewer rows than its note says is broken: its months must not be claimed. Refused at start, and the lists of before stay in use after it."""
    f = tmp_path / "failed.csv"
    heading = "batch,product,expiry,maker,reason,list,source"
    f.write_text(heading + chr(10), encoding="utf-8")
    f.with_suffix(".meta.json").write_text(json.dumps({"rows_kept": 5}), encoding="utf-8")
    with pytest.raises(ValueError, match="broken or not complete"):
        server.whole_list(str(f))
    before = app.reg

    def broken(name):
        raise ValueError("broken or not complete")
    monkeypatch.setattr(server, "whole_list", broken)
    with pytest.raises(ValueError):
        app.load_list()
    assert app.reg is before


@pytest.mark.parametrize("batch", ["TST23०१", "TST২৩01"])
def test_5_digits_of_another_script_are_not_dropped_from_a_number(app, batch):
    x = go(app, with_(BILL, 0, batch=batch), with_(BILL, 0, batch=None))["lines"][0]
    assert x["status"] != "no_match"


def test_6_two_zeros_read_as_the_letter_o_are_asked(app):
    e = next(e for e in app.reg.rows if e.code and e.expiry and e.batch.isalnum() and len(e.code) >= 7 and e.code.count("0") >= 2)
    rows = with_(BILL, 0, batch=e.code.replace("0", "O"), expiry=f"{e.expiry[5:]}/{e.expiry[2:4]}")
    x = go(app, rows, rows)["lines"][0]
    assert x["status"] != "no_match", (e.code, x["batch"])


def test_7_one_number_on_every_medicine_is_no_batch_number(app):
    p = go(app, [{**r, "batch": "GTI/48213"} for r in GOOD], [{**r, "batch": None} for r in GOOD])
    assert not p["finished"]


@pytest.mark.parametrize("text,code", [("The model `patram` does not exist.", 404), ("billing service timeout, try again", 500)])
def test_8_one_refusal_does_not_end_the_app_for_good(app, text, code):
    state = {"bad": True}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def give(self, c, d):
            raw = json.dumps(d).encode()
            self.send_response(c)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            self.give(200, {"data": [{"id": "patram"}]})

        def do_POST(self):
            q = self.rfile.read(int(self.headers["Content-Length"])).decode()
            if state["bad"]:
                return self.give(code, {"error": text})
            self.give(200, {"choices": [{"message": {"content": json.dumps(NONE if "Read only the part below" in q else {"lines": GOOD})}, "finish_reason": "stop"}]})
    http = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    try:
        app.live = Reader(server.Told(WithWitness(OpenAIBackend(f"http://127.0.0.1:{http.server_port}/v1", retries=2, timeout=5)), app._tell), app._config())
        with pytest.raises(server.NoModel):
            app.read(photo())
        state["bad"] = False                                         # the server is well again
        assert app.read(photo())["pages"][0]["lines"]
    finally:
        http.shutdown()


def test_9_a_place_taken_from_another_printed_line_is_called_a_guess(app):
    f = [GOOD[0], {**GOOD[1], "batch": "GT913947"}]                  # Patram left line 2 out and gave line 3
    o = [GOOD[0], {**GOOD[1], "batch": "GT913944"}]                  # plain OCR saw line 2 and not line 3. Same medicine, same amount
    x = go(app, f, o)["lines"][1]
    assert len({codes.batch(v["batch"]) for v in x["views"].values()}) == 2 and x["place_is_a_guess"]


def test_10_a_picture_of_16_bits_is_not_turned_into_white_paper():
    import cv2
    import numpy as np
    g = np.asarray(Image.open(io.BytesIO(photo())).convert("L")).astype(np.uint16) * 257
    imgs, _ = pages.pages(server.one_picture(cv2.imencode(".png", g)[1].tobytes()))
    assert np.asarray(imgs[0].convert("L")).min() < 128              # black print is still black


HEADS, ROWS = ("S.No", "Particulars", "Batch No", "Exp", "MRP", "Amount"), (("CROCIN 650", "HK77120", "09/28"), ("CEFIXIME 200", "ZZ90817", "06/28"), ("ORS POWDER", "QK73911", "04/28"))


def _print(at: float, left: float = 0, heads: bool = True, split: bool = False) -> list:
    """The words of an invented bill, as plain OCR gives them."""
    from aushank.witness import Word
    out = [Word(t, left + 20 + 160 * i, at + (22 if split and i % 2 else 0), left + 130 + 160 * i, at + 20 + (22 if split and i % 2 else 0), 0.99) for i, t in enumerate(HEADS)] if heads else []
    for k, (p, b, e) in enumerate(ROWS):
        out += [Word(t, left + 20 + 160 * i, at + 60 + 40 * k, left + 130 + 160 * i, at + 80 + 40 * k, 0.99) for i, t in enumerate((str(k + 1), p, b, e, "120.00", f"{310 + k}.50"))]
    return [*out, Word("Grand Total", left + 20, at + 220, left + 150, at + 240, 0.99), Word("934.50", left + 820, at + 220, left + 930, at + 240, 0.99)]


@pytest.mark.parametrize("name,words,two", [
    ("one bill", _print(0), False), ("headings on two lines of print", _print(0, split=True), False), ("one above the other", _print(0) + _print(600), True),
    ("side by side", _print(0) + _print(0, left=1100), True), ("side by side, one a little lower", _print(0) + _print(14, left=1100), True), ("the second without headings", _print(0) + _print(600, heads=False), True), ("nothing", [], False)])
def test_11_two_bills_in_one_picture_are_seen(name, words, two):
    from product import guard
    assert guard.two_tables(words) is two, name


def test_11_two_bills_are_never_all_clear_and_a_later_check_asks_again(app):
    """Both readers stop after the first bill, the sums agree and no number is listed: without the question the page would be finished."""
    server.SEEN["words"] = _print(0)
    assert go(app, GOOD, GOOD)["finished"]
    server.SEEN["words"] = _print(0) + _print(600)
    p = go(app, GOOD, GOOD, photo(size=(900, 1300)))
    assert not p["finished"] and "two bills" in json.dumps(p) and "p: two" not in json.dumps(p["warnings"])
    assert app.look(p["key"])["finished"] is False and app.recheck()["maybe_missing"]


def test_11_two_drawn_bills_with_plain_ocr_at_work(app):
    """The whole way with the real OCR and two pictures that the test draws. Only Patram's reply is made by hand: the rows of the first bill."""
    from PIL import ImageDraw, ImageFont
    font = ImageFont.load_default(26)
    im = Image.new("RGB", (1200, 1300), "white")
    for at in (40, 700):
        for i, t in enumerate(HEADS):
            ImageDraw.Draw(im).text((40 + 190 * i, at), t, fill="black", font=font)
        for k, (n, b, e) in enumerate(ROWS):
            for i, t in enumerate((str(k + 1), n, b, e, "120.00", f"{310 + k}.50")):
                ImageDraw.Draw(im).text((40 + 190 * i, at + 60 + 50 * k), t, fill="black", font=font)
        ImageDraw.Draw(im).text((40, at + 260), "Grand Total", fill="black", font=font)
        ImageDraw.Draw(im).text((990, at + 260), "934.50", fill="black", font=font)
    app.play([{"sno": str(k + 1), "product": n, "batch": b, "expiry": e, "qty": "1", "amount": f"{310 + k}.50"} for k, (n, b, e) in enumerate(ROWS)], totals=NONE)
    hand = app.live.backend.inner

    class WithOCR(WithWitness):
        def run(self, requests):
            return [self._witness(r) if r.meta["view"] == "o" else c for r, c in zip(requests, hand.run(requests))]
    app.live = Reader(server.Told(WithOCR(hand), app._tell), app._config())
    f = io.BytesIO()
    im.crop((0, 0, 1200, 400)).save(f, "PNG")
    assert app.read(f.getvalue())["pages"][0]["finished"]
    f = io.BytesIO()
    im.save(f, "PNG")
    p = app.read(f.getvalue())["pages"][0]
    assert not p["finished"] and "two bills" in json.dumps(p)


def test_12_a_tax_code_in_the_batch_cell_of_both_readers_is_not_all_clear_when_no_heading_says_batch(app):
    """Found on invoices that somebody else drew: they have no batch column, and both readers put the tax code there. Such codes are no batch, and the lists do not hold them."""
    from product import guard
    goods = _print(0)
    bare = [w.__class__("HSN/SAC", *list(vars(w).values())[1:]) if w.text == "Batch No" else w for w in goods]
    assert guard.no_batch_column(bare) and not guard.no_batch_column(goods) and not guard.no_batch_column([]) and not guard.two_tables(bare)
    rows = [{**r, "batch": c, "expiry": None} for r, c in zip(GOOD, ("998533", "9401", "6205"))]
    server.SEEN["words"] = bare
    p = go(app, rows, rows)
    assert not p["finished"] and "tax code" in json.dumps(p) and "p: no batch" not in json.dumps(p["warnings"])
