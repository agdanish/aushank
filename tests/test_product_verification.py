"""What the timing test of 27 December showed must not happen in the app (docs/v3/WORKFLOW_DEFECT.md): a row of the screen taken for a line of the bill, a warning that is waved through, a near match that nobody compared,
a bill that counts as complete too early. These tests check the program. They say nothing about what a person does with it: nobody has tried the new screen."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "app"), str(ROOT / "tests")]
pytest.importorskip("numpy")
import server                                                                      # noqa: E402
import simple_page                                                                 # noqa: E402
from test_product_failures import BILL, EXPIRY, GOOD, LISTED, app, read, row, with_  # noqa: E402, F401

NEAR = "TST23O1"                                                                   # one sign beside LISTED
UNREADABLE = with_(GOOD, 1, batch=None)


def line(p, i=0):
    return next(x for x in p["lines"] if x["index"] == i)


# ---- misleading order ---------------------------------------------------------------------------------------------------------
def test_a_flagged_line_keeps_the_number_of_the_bill_wherever_it_stands_on_the_screen(app):
    rows = [row(4, "CROCIN 650 TAB", "HK77120", "09/28"), row(5, "PARACETAMOL 650", "QK73911", "04/28"), row(6, "DOLO", LISTED, EXPIRY)]
    p = read(app, rows, rows)
    x = next(x for x in p["lines"] if x["status"] == "stop")
    assert (x["index"], x["no"], x["place"]["printed"], x["place"]["text"]) == (2, "6", "6", "Line 6 on the bill")          # third row on the screen, line 6 on the paper
    assert x["place"]["after"] == "PARACETAMOL 650" and x["place"]["before"] is None
    app.decide(p["key"], 2, "confirmed")
    assert "line 6" in app.slip(p["key"], 2) and next(e for e in app.events() if e["what"] == "decided")["lines"][0]["no"] == "6"                                     # the slip and the record name the same line


@pytest.mark.parametrize("f,o,text", [((None, None, None), (None, None, None), "no line number was read"), ((1, 2, 3), (1, 2, 8), "the readers give two numbers"), ((1, 2, 2), (1, 2, 2), "read on more than one line"), ((5, 6, 1), (5, 6, None), "only one reader gave a number"), ((None, None, 1), (None, None, None), "only one reader gave a number, 1")])
def test_a_place_on_the_screen_is_never_given_out_as_a_number_of_the_bill(app, f, o, text):
    names = ["CROCIN 650 TAB", "PARACETAMOL 650", "CEFIXIME 200"]
    rows = lambda n: [{**row(1, names[k], BILL[(k + 1) % 3]["batch"], BILL[(k + 1) % 3]["expiry"]), "sno": n[k]} for k in range(3)]     # noqa: E731
    p = read(app, rows(f), rows(o))
    x = line(p, 2)
    assert x["status"] == "stop" and x["place"]["printed"] is None and x["no"] == "row 3" and text in x["place"]["text"] and x["place"]["text"].startswith("Row 3 of 3 as read")
    assert x["place"]["after"] == "PARACETAMOL 650"                                                                          # so that a person finds it all the same


def test_a_number_of_one_reader_counts_when_it_fits_the_others(app):
    f, o = [{**x, "sno": n} for x, n in zip(BILL, (4, 5, 6))], [{**x, "sno": n} for x, n in zip(BILL, (4, 5, None))]
    assert [x["no"] for x in read(app, f, o)["lines"]] == ["4", "5", "6"]
    alone = [{**x, "sno": None} for x in BILL]
    p = read(app, f, alone)                                                                                                  # an unbroken run of one reader alone: it may be Patram's own count, and a first line that both missed would shift it
    assert [x["no"] for x in p["lines"]] == ["row 1", "row 2", "row 3"] and "only one reader gave a number, 4" in p["lines"][0]["place"]["text"]
    down = [{**x, "sno": n} for x, n in zip(BILL, (10, 5, 3))]                                                              # a column of quantities that both readers took for numbers
    p = read(app, down, down)
    assert [x["place"]["printed"] for x in p["lines"]] == [None] * 3 and "do not count up" in p["lines"][0]["place"]["text"]
    up = [{**x, "sno": n} for x, n in zip(BILL, (3, 5, 10))]
    assert [x["place"]["printed"] for x in read(app, up, up)["lines"]] == [None] * 3
    gap = [{**x, "sno": n} for x, n in zip(BILL, (1, 2, 4))]                                                                 # a line between them was not read: these are line numbers
    assert [x["no"] for x in read(app, gap, gap)["lines"]] == ["1", "2", "4"]


def test_the_screen_never_builds_a_line_number_from_the_order_of_the_cards():
    """The page has to take the place from the server. The flaw of the test page was a sorted table without numbers."""
    s = (ROOT / "app/index.html").read_text(encoding="utf-8")
    card = s[s.index("function simpleCard(x)"):s.index("function countCard(r)")]
    assert "${WHERE(x)}" in card and "NUMBER(x)}" not in card and "BETWEEN(x)" in card
    assert "x.no?esc(x.no)" in s and "Flagged lines stand first here" in s
    table = s[s.index("function simpleTable(r)"):s.index("function openWords(r)")]
    assert "r.lines.map(" in table and ".sort(" not in table                                                                 # the table stays in the order of the bill


# ---- ignored warnings -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("rows", [with_(BILL, 0, batch=NEAR), UNREADABLE], ids=["near a listed batch", "not readable"])
@pytest.mark.parametrize("press", ["looked", "different", "confirmed"])
def test_no_press_closes_a_question(app, rows, press):
    p = read(app, rows, rows)
    i = p["to_look_at"][0]
    assert line(p, i)["status"] == "check" and line(p, i)["needs"] == "type"
    with pytest.raises(ValueError, match="type the batch number"):
        app.decide(p["key"], i, press)
    assert not app.look(p["key"])["finished"] and [e["what"] for e in app.events()] == ["read"]


def test_i_cannot_check_it_is_kept_and_leaves_the_bill_open(app):
    rows = with_(BILL, 0, batch=NEAR)
    p = read(app, rows, rows)
    q = app.decide(p["key"], 0, "unverified")["page"]
    assert q["to_look_at"] == [0] and not q["finished"] and q["state"] == "open" and q["cannot_verify"] == 1
    app.recheck()
    assert server.App("simulated", False).look(p["key"])["state"] == "open"                                                  # after a restart as well
    assert "could not check this line" in server.paper.table(app.events())
    assert app.status()["again"]["open"] == 1                                                                               # and in the count of the stored bills


def test_answers_of_the_earlier_screen_close_nothing_now(app):
    """Before 27 December one press was enough. Such an answer may stand in the record of a computer."""
    p = read(app, with_(BILL, 0, batch=NEAR), with_(BILL, 0, batch=NEAR))
    x = line(p)
    for press in ("different", "looked", "confirmed"):
        app.note("decided", key=p["key"], index=0, code=server.code_of(x), decision=press, list=app.reg.mark, system="simple", lines=[])
        q = app.look(p["key"])
        assert not q["finished"] and q["confirmed"] == 0 and q["status"] == "check", press


def test_the_screen_of_stored_bills_has_no_easier_way_out(app):
    """A new list flags a line of an old bill. Until 27 December that screen still offered the one press."""
    rows = with_(BILL, 0, batch=NEAR)
    key = read(app, rows, rows)["key"]
    h = app.recheck()["hits"][0]
    assert h["needs"] == "type" and h["place"]["text"] == "Line 1 on the bill"
    app.correct(key, 0, LISTED, "")
    assert app.recheck()["hits"][0]["needs"] == "confirm"
    app.decide(key, 0, "confirmed")
    assert app.recheck()["hits"][0]["needs"] is None
    s = (ROOT / "app/index.html").read_text(encoding="utf-8")
    card = s[s.index("function hit(h)"):s.index("async function again(")]
    assert "simple?answerBox(h):act(h)" in card and "querySelectorAll('.onepage').forEach(wire)" in s


# ---- ambiguous matches ----------------------------------------------------------------------------------------------------------
def test_a_near_match_is_decided_by_the_number_of_the_pack(app):
    near = with_(BILL, 0, batch=NEAR)
    key = read(app, near, near)["key"]
    q = app.correct(key, 0, LISTED, "")["page"]                                                                             # the pack shows the listed batch: the reading was wrong
    assert line(q)["status"] == "stop" and line(q)["needs"] == "confirm" and not q["finished"]
    assert app.decide(key, 0, "confirmed")["page"]["finished"]
    q = app.correct(key, 0, NEAR, EXPIRY)["page"]                                                                           # the pack really shows the near number
    assert line(q)["needs"] == "again" and not q["finished"]
    with pytest.raises(ValueError, match="once more"):
        app.decide(key, 0, "different")
    q = app.correct(key, 0, NEAR.lower(), "")["page"]
    assert line(q)["status"] == "check" and line(q)["needs"] == "differs" and line(q)["candidates"][0]["batch"] == LISTED and not q["finished"]
    with pytest.raises(ValueError, match="not the listed one"):
        app.decide(key, 0, "confirmed")                                                                                     # nobody can confirm a batch that they did not type
    q = app.decide(key, 0, "different")["page"]
    assert q["finished"] and q["ruled_out"] == 1 and q["confirmed"] == 0


def test_two_readers_that_disagree_leave_the_line_open(app):
    p = read(app, BILL, with_(BILL, 0, batch="HK99999"))
    assert line(p)["status"] == "check" and line(p)["needs"] == "type" and p["state"] == "open"


# ---- premature clearance -------------------------------------------------------------------------------------------------------
def test_one_slip_of_a_finger_does_not_clear_a_stop(app):
    key = read(app, BILL, BILL)["key"]
    with pytest.raises(ValueError, match="on the failed list"):
        app.decide(key, 0, "different")
    q = app.correct(key, 0, "HK77120", "09/28")["page"]
    assert line(q)["needs"] == "again" and line(q)["status"] == "check" and line(q)["was"]["status"] == "stop" and not q["finished"]
    q = app.correct(key, 0, "HK77121", "09/28")["page"]                                                                     # another number: the count starts anew
    assert line(q)["needs"] == "again" and not q["finished"]
    q = app.correct(key, 0, "HK77121", "09/28")["page"]
    assert q["finished"] and line(q)["status"] == "no_match" and q["ruled_out"] == 1 and line(q)["was"]["batch"] == LISTED
    assert not app.correct(key, 0, "", "")["page"]["finished"]                                                              # taken back: open again


def test_a_bill_is_complete_only_when_nothing_is_open(app):
    rows = with_(with_(BILL, 1, batch=None), 2, batch=None)
    key = read(app, rows, rows)["key"]
    states = [app.look(key)["state"], app.decide(key, 0, "confirmed")["page"]["state"], app.decide(key, 1, "unverified")["page"]["state"], app.correct(key, 1, "QK73911", "04/28")["page"]["state"], app.correct(key, 1, "QK73911", "04/28")["page"]["state"],
              app.correct(key, 2, "ZZ90817", "06/28")["page"]["state"]]
    assert states == ["open"] * 6
    q = app.correct(key, 2, "ZZ90817", "06/28")["page"]
    assert q["state"] == "complete" and q["status"] == "stop" and q["confirmed"] == 1                                        # complete, and still a stop


def test_a_complete_page_is_never_called_clear_or_safe(app):
    key = read(app, BILL, BILL)["key"]
    for _ in range(2):
        q = app.correct(key, 0, "HK77120", "09/28")["page"]
    assert q["finished"] and "safe" not in json.dumps(q).lower()
    s = (ROOT / "app/index.html").read_text(encoding="utf-8")
    band = s[s.index("function simpleInner(r"):s.index("function takeIn(r)")]
    assert "NOT COMPLETE. Still open" in band and 'does not clear a medicine' in band


# ---- the nine routes to a false all-clear that a red team found on the night of 27 December -------------------------------------
def twice(app, key, i, batch, expiry=""):
    app.correct(key, i, batch, expiry)
    return app.correct(key, i, batch, expiry)["page"]


def test_route_1_a_listed_row_that_only_ocr_saw_is_answered_like_a_line(app):
    p = read(app, GOOD, [*GOOD, {**row(None, "OMEZ 20 CAP", LISTED, None), "amount": None}])
    x = next(x for x in p["lines"] if x.get("aside"))
    assert x["status"] == "stop" and x["place"]["text"] == "A row that only plain OCR saw" and x["evaluated"] is None and LISTED not in [o["batch"] for o in p["other_rows"]]
    q = app.count(p["key"], 3)["page"]
    assert not q["finished"] and q["status"] == "stop" and app.recheck()["hits"][0]["candidates"][0]["batch"] == LISTED
    assert app.decide(p["key"], x["index"], "confirmed")["page"]["confirmed"] == 1


def test_route_2_a_listed_line_cannot_be_taken_away(app):
    p = read(app, GOOD, GOOD)
    app.count(p["key"], 4)
    app.add(p["key"], LISTED, EXPIRY, "")
    with pytest.raises(ValueError, match="cannot just be taken away"):
        app.add(p["key"], "", "", "", 1000)
    assert app.look(p["key"])["state"] == "open"
    twice(app, p["key"], 1000, "HK77121")
    app.add(p["key"], "", "", "", 1000)


@pytest.mark.parametrize("typed", ["TST23\u0966\u0967", "\uff34\uff33\uff342301", "TST\u200b2301"])
def test_route_3_a_listed_number_in_other_signs_stops(app, typed):
    p = read(app, BILL, BILL)
    assert line(app.correct(p["key"], 0, typed, "")["page"])["status"] == "stop"


@pytest.mark.parametrize("typed", ["\u0442\u0441\u04422301", "\u0422ST2301", "AB1 " * 10 + LISTED])
def test_route_3_what_cannot_be_compared_is_refused_and_never_cut(app, typed):
    p = read(app, BILL, BILL)
    for call in (lambda: app.correct(p["key"], 0, typed, ""), lambda: app.add(p["key"], typed, "", "")):
        with pytest.raises(ValueError, match="A to Z|too long"):
            call()
    assert app.look(p["key"])["to_look_at"] == [0]


@pytest.mark.parametrize("typed", ["TST2301CIPLA", "TST2301AB", "TST2301EXP0427", "X/TST2301"])
def test_route_3_a_listed_number_inside_the_typed_one_is_a_question(app, typed):
    p = read(app, BILL, BILL)
    q = twice(app, p["key"], 0, typed)
    assert not q["finished"] and line(q)["needs"] in ("differs", "confirm") and line(q)["candidates"][0]["batch"] == LISTED


@pytest.mark.parametrize("first,second", [("", "12/30"), ("12/30", ""), ("12/30", "12/30")])
def test_route_4_the_expiry_cannot_talk_a_near_number_away(app, first, second):
    p = read(app, BILL, BILL)
    app.correct(p["key"], 0, NEAR, first)
    q = app.correct(p["key"], 0, NEAR, second)["page"]
    assert not q["finished"] and line(q)["needs"] == "differs"
    wrong = with_(BILL, 0, expiry="04/22")                                                                                  # the expiry of the bill itself was misread
    q = twice(app, read(app, wrong, wrong)["key"], 0, NEAR)
    assert not q["finished"] and line(q)["needs"] == "differs"


def test_route_5_an_answer_belongs_to_the_number_that_was_typed_and_to_the_list_of_that_day(app, tmp_path):
    key = read(app, BILL, BILL)["key"]
    twice(app, key, 0, NEAR)
    assert app.decide(key, 0, "different")["page"]["finished"]
    q = twice(app, key, 0, "TST230I")                                                                                       # another number near the same batch
    assert not q["finished"] and line(q)["needs"] == "differs"
    app.note("decided", key=key, index=0, code=LISTED, decision="different", list=app.reg.mark, system="simple", lines=[])      # an answer of the earlier screen
    assert not app.look(key)["finished"]
    assert app.decide(key, 0, "different")["page"]["finished"]
    f = tmp_path / "list.csv"
    f.write_text(f"product,batch,manufactured,expiry,maker,reason,list,source\nA,{LISTED},,2027-04,,,state-2026-11,\nB,TST230Y,,2027-04,,,state-2026-12,\n", encoding="utf-8")
    app.lists = [f]
    app.recheck()
    assert not app.look(key)["finished"]                                                                                    # a second listed batch as near as the first


def test_route_6_an_added_near_number_is_typed_twice_too(app):
    key = read(app, GOOD, GOOD)["key"]
    app.count(key, 4)
    q = app.add(key, NEAR, EXPIRY, "")["page"]
    assert line(q, 1000)["needs"] == "again"
    with pytest.raises(ValueError, match="once more"):
        app.decide(key, 1000, "different")
    q = app.correct(key, 1000, NEAR, EXPIRY)["page"]
    assert line(q, 1000)["needs"] == "differs" and app.decide(key, 1000, "different")["page"]["finished"]


def test_route_7_one_press_that_arrives_twice_is_one_time(app, monkeypatch):
    monkeypatch.setattr(server, "AGAIN_AFTER", 0.7)
    key = read(app, BILL, BILL)["key"]
    app.correct(key, 0, "HK77121", "")
    with pytest.raises(ValueError, match="a moment ago"):
        app.correct(key, 0, "HK77121", "")
    assert line(app.look(key))["needs"] == "again"


def test_route_8_every_card_of_a_bill_shows_the_same_state():
    s = (ROOT / "app/index.html").read_text(encoding="utf-8")
    a = s[s.index("async function answer("):s.index("function wire(root)")]
    assert "querySelectorAll('.onepage')" in a and "z.dataset.key===key" in a


def test_route_9_the_front_page_counts_what_is_open_now(app):
    key = read(app, BILL, BILL)["key"]
    app.recheck()
    assert app.status()["again"]["open"] == 1
    app.decide(key, 0, "confirmed")
    assert app.status()["again"]["open"] == 0
    app.decide(key, 0, "undo")
    assert app.status()["again"]["open"] == 1
    read(app, BILL, BILL, raw=__import__("test_product_failures").photo(colour="ivory"))                                    # read since the last check
    assert app.status()["again"]["open"] == 2
    server.App("simulated", False, "v1").decide(key, 0, "different")                                                        # one press in the first app
    assert server.App("simulated", False).status()["again"]["open"] == 2


# second round: the same attacker against the fixes
def test_second_round_a_typed_stop_cannot_be_taken_back(app):
    key = read(app, GOOD, GOOD)["key"]
    assert line(app.correct(key, 0, LISTED, "")["page"])["status"] == "stop"
    for done in (False, True):
        with pytest.raises(ValueError, match="cannot just be taken back"):
            app.correct(key, 0, "", "")
        if not done:
            app.decide(key, 0, "confirmed")
    q = app.correct(key, 0, "HK77121", "")["page"]
    assert line(q)["needs"] == "again" and not q["finished"]                                                                # one typing does not clear it either
    app.correct(key, 0, "HK77121", "")
    app.correct(key, 0, "", "")                                                                                             # nothing on the list any more: now it can go back
    app.count(key, 4)
    app.add(key, LISTED, "", "")
    app.correct(key, 1000, "HK77121", "")
    assert line(app.correct(key, 1000, "", "")["page"], 1000)["status"] == "stop"                                           # taken back: the listed number that the person had added stands there again


@pytest.mark.parametrize("typed", ["TST23??", "TST23**", "TST2\u25cf\u25cf1", "TST 2\u20ac01"])
def test_second_round_a_sign_that_nobody_can_read_is_refused(app, typed):
    p = read(app, BILL, BILL)
    with pytest.raises(ValueError, match="cannot be read"):
        app.correct(p["key"], 0, typed, "")
    with pytest.raises(ValueError, match="cannot be read"):
        app.typed(typed, "")


@pytest.mark.parametrize("typed", ["TST23OI", "T5T23O1", "T2301", "TST23 01/27", "HK77121TST23O1", "7ST230I", "TST2391-SUN", "TST2391/AB", "2301TST"])
def test_second_round_what_could_stand_for_a_listed_number_is_asked(app, typed):
    p = read(app, BILL, BILL)
    q = twice(app, p["key"], 0, typed)
    assert not q["finished"] and line(q)["status"] in ("check", "stop")


def test_third_round_two_people_at_once(app):
    """One types the listed number, the other another one, on an unflagged line, at the same moment."""
    import threading
    for _ in range(12):
        key = read(app, GOOD, GOOD)["key"]
        both = [threading.Thread(target=lambda b=b: app.correct(key, 0, b, "")) for b in (LISTED, "HK77121")]
        [t.start() for t in both]
        [t.join() for t in both]
        typed = [e["lines"][0]["batch"] for e in app.events() if e["what"] == "corrected" and e["key"] == key]
        assert line(app.look(key))["status"] == "stop" if typed[-1] == LISTED else not app.look(key)["finished"], typed


def test_third_round_numbers_that_do_not_count_lines(app):
    one = [{**BILL[0], "sno": 10}]
    assert read(app, one, one)["lines"][0]["place"]["printed"] is None
    odd = [{**x, "sno": n} for x, n in zip(BILL, (5, 6, 10))]
    assert [x["place"]["printed"] for x in read(app, odd, odd)["lines"]] == [None] * 3


def test_second_round_every_listed_number_typed_with_letters_for_digits_is_asked(app):
    """Every 0 and 1 typed as O and I, for every number on the real lists. In the first round more than half got through."""
    lost = [k for k in app.reg.index if set(k) & set("01") and (t := k.replace("0", "O").replace("1", "I")) and any(c.isdigit() for c in t) and not any(simple_page.around(t, app.matcher))]
    assert not lost, (len(lost), lost[:5])


@pytest.mark.parametrize("typed", ["{0} CIPLA", "HK77121 {0}", "00{0}ZZ"])
def test_second_round_short_listed_numbers_inside_something_else(app, typed):
    short = [k for k in app.reg.index if len(k) <= 4 and k.isdigit()][:12]
    assert short and all(k in simple_page.around(typed.format(k), app.matcher)[0] or typed.startswith("00") for k in short)


def test_second_round_the_typing_box_is_as_strict(app):
    assert app.typed("TST23\u0966\u0967", "")["status"] == "stop" and app.typed("TST2301CIPLA", "")["status"] == "check" and app.typed("TST23OI", "")["status"] == "check"


def test_second_round_a_third_near_batch_on_a_new_list_asks_again(app, tmp_path):
    f = tmp_path / "list.csv"
    head = "product,batch,manufactured,expiry,maker,reason,list,source\n"
    two = "".join(f"{x},{LISTED},,2027-04,,,state-2026-1{k},\n" for k, x in enumerate("AB"))
    f.write_text(head + two, encoding="utf-8")
    app.lists = [f]
    app.recheck()
    rows = with_(BILL, 0, batch="TST230X")
    key = read(app, rows, rows)["key"]
    twice(app, key, 0, "TST230X")
    assert app.decide(key, 0, "different")["page"]["finished"]
    f.write_text(head + two + "C,TST230Y,,2027-04,,,state-2026-12,\n", encoding="utf-8")
    app.recheck()
    assert not app.look(key)["finished"] and app.status()["again"]["open"] == 1


def test_second_round_a_row_that_is_no_medicine_fills_no_gap(app):
    p = read(app, GOOD, [*GOOD, {**row(None, "OMEZ 20 CAP", LISTED, None), "amount": None}])
    app.count(p["key"], 4)
    q = twice(app, p["key"], simple_page.ASIDE, "HK77121")
    assert q["missing"] == 1 and not q["finished"]


def test_second_round_the_page_is_drawn_anew_after_a_check_of_the_stored_bills():
    s = (ROOT / "app/index.html").read_text(encoding="utf-8")
    assert "redraw();" in s[s.index("async function again("):] and "'/api/look'" in s and "You have answered since this check" in s


def test_the_screen_says_that_agreement_is_no_proof():
    s = (ROOT / "app/index.html").read_text(encoding="utf-8")
    assert "can make the same mistake: that both agree is no proof" in s and "double-checked" not in s.lower() and "verified by" not in s.lower()


# ---- the bills of the timing test themselves -----------------------------------------------------------------------------------
REC, MAN = ROOT / "results/recordings/synthetic-test.jsonl", ROOT / "data/synthetic/manifest.jsonl"
TIMED = ROOT / "results/v3/workflow_ready.json"


@pytest.mark.skipif(not (REC.exists() and MAN.exists() and TIMED.exists() and (ROOT / "data/synthetic/images").exists()), reason="the invented test pages are not here")
def test_on_the_bills_of_the_timing_test_the_place_is_the_line_of_the_paper():
    """Recorded replies. A printed number that the app gives out has to be the number on the paper, on all 40 bills; and no question may be closed on them without an answer."""
    from aushank import codes, data
    from aushank.backends import Replay
    from aushank.channel import Channel
    from aushank.match import Matcher, Policy
    from aushank.reader import Reader
    from aushank.registry import Registry
    want = {x["bill"] for p in json.loads(TIMED.read_text(encoding="utf-8"))["persons"].values() for x in p["answers"]}
    docs = [d for d in data.load("synthetic", "test", to="nobody") if d.doc_id in want]
    cfg = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
    m = Matcher(Registry.held(ROOT), Channel.load(ROOT / cfg["channel"]) if cfg["channel"] else Channel(), Policy(**cfg["policy"]))
    given = right = 0
    for d, b in zip(docs, Reader(Replay(None, REC, "replay"), simple_page.simple.config()).read(docs), strict=True):
        truth: dict = {}                                                            # a batch can stand on two lines of one bill
        for k, x in enumerate(d.truth["lines"]):
            for name in (codes.batch(x["batch"]), x["product"]):                     # by batch and by medicine: on one bill Patram gave line 3 the batch number of line 2
                truth.setdefault(name, set()).update({str(k + 1), re.sub(r"\D", "", str(x.get("sno") or "")).lstrip("0")})
        p = simple_page.page(b, m)
        assert (p["state"] == "open") == bool(p["to_look_at"] or p["to_count"])
        for x in p["lines"]:
            if (n := x["place"]["printed"]) and (t := truth.get(codes.batch(x["batch"]), set()) | truth.get(x["product"], set())):
                given += 1
                right += n in t
    assert len(docs) == 40 and given >= 50 and right == given, (given, right)
