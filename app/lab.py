"""The Evidence Lab: a few invented bills on which one can see what each reader missed, and what the rules of the app make of it.

Nothing here touches the bills of the user or the official lists. A case holds what Patram and plain OCR answered for one invented picture, recorded once (app/lab/readings.json), and an invented list
(app/lab/cases.json); the pictures are in app/samples/lab. ``run`` puts the two together with the rules of the app, now, at every press: product/simple.py and product/guard.py through app/simple_page.py. What comes out is computed, also
when it is not what was expected. With a Patram server, ``fresh`` reads the picture again; without one it says so and shows no recorded answer in its place.
``new_list`` plays the arrival of a new list with the real app, in a process of its own with a store of its own.

  python app/lab.py          the second part alone: a new list arrives, printed as JSON
"""
from __future__ import annotations

import csv
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT, FOLDER, PICTURES = HERE.parent, HERE / "lab", HERE / "samples/lab"
if str(ROOT / "src") not in sys.path:
    sys.path[:0] = [str(ROOT / "src"), str(HERE)]

from aushank import codes                                                       # noqa: E402
from aushank.match import Matcher                                               # noqa: E402
from aushank.registry import Failed, Registry                                   # noqa: E402
from aushank.schema import BillReading                                          # noqa: E402

SAID = {"stop": "STOP SALE", "check": "CHECK BY EYE", "no_match": "NO MATCH", "cannot_check": "CANNOT CHECK"}
SHOWN = ("id", "title", "group", "question", "image", "rule", "matching", "expected", "limitation")
OPEN = "An answer NO MATCH does not clear a medicine."


def _json(name: str):
    f = FOLDER / name
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def cases() -> dict:
    return _json("cases.json") or {"cases": [], "others": []}


def about(app) -> dict:
    """What the page shows before anything is pressed."""
    c = cases()["cases"]
    card = lambda x: {k: x.get(k) for k in SHOWN} | {"go": x.get("go", "run")}                          # noqa: E731
    costs, facts = ROOT / "product/costs.json", ROOT / "results/lab/contribution.json"
    return {"examples": [card(x) for x in c if x["part"] == "examples"], "challenge": [card(x) for x in c if x["part"] == "challenge"],
            "costs": json.loads(costs.read_text(encoding="utf-8")) if costs.exists() else None,
            "facts": json.loads(facts.read_text(encoding="utf-8")).get("for_the_page", []) if facts.exists() else [],
            "live": bool(app.live is not None and app.reach()["state"] != "down")}


def entries(rows, name: str = "invented-2026-11") -> Registry:
    """A list held in memory. rows: [batch, expiry, medicine]."""
    return Registry([Failed(product=p, batch=b, expiry=e or "", list=name, source="") for b, e, p in rows])


def rules(app, bill: BillReading, rows: list, reg: Registry) -> dict:
    """The page as the app would show it, against another list."""
    import simple_page as v
    return v.page(bill.only("fo"), Matcher(reg, app.channel, app.policy), v.rows_back(rows), None, app.guards or v.guard.ON, {"mark": "invented"})


def same(a, b) -> bool:
    return bool(codes.batch(a)) and codes.batch(a) == codes.batch(b)


def _reader(cell: dict | None, printed: dict | None) -> dict:
    """What one reader gave for the line. right is None when nobody knows what is printed."""
    got = {k: (cell or {}).get(k) for k in ("batch", "expiry")}
    return {**got, "has_line": cell is not None, "right": same(got["batch"], printed["batch"]) if printed else None}


def fresh_reading(app, picture: Path) -> tuple[BillReading, list, str]:
    """The picture read now by the connected Patram and plain OCR, as App._page does it for a photo. Nothing is stored."""
    server = sys.modules[type(app).__module__]                              # the app that runs, also when it was started as a program: a second copy would have errors and words of its own
    if app.live is None:
        raise RuntimeError("No Patram server is connected: this is the recorded demo. Nothing was read, and the recorded reading is not shown in its place.")
    if app.reach()["state"] == "down":
        raise server.NoModel(f"{app.model['why']} Nothing was read, and the recorded reading is not shown in its place.")
    from aushank.reader import Doc
    import simple_page as v
    with app.lock:
        server.SEEN.pop("words", None)
        b = app.live.read([Doc("lab-" + picture.stem, picture, "app")])[0]
        lost = [x for x in app.live.failed + app.live.refused if x[1] not in ("o", "geom")]
        if lost:
            raise server.NoModel(f"The Patram server did not answer, so nothing was checked. The recorded reading is not shown in its place. ({lost[0][2][:120]})")
        first, g = app.live.last_replies[0], v.guard
        rows = g.left_out(b.only("fo"), first)
        if n := g.unread_rows(first.get("f")):
            b.warnings.append(f"f: {n} rows of the reply could not be read")
        words = server.SEEN.pop("words", [])
        b.warnings += [say for say, ask in ((g.TWO, g.two_tables), (g.NO_COLUMN, g.no_batch_column)) if ask(words)]
        return b, v.rows_json(rows), str(getattr(app.live.backend, "identity", "a Patram server"))


def the_line(page: dict, case: dict) -> dict | None:
    """The line of the case on the page. For a recorded reading the place is known; in a fresh one it is the line with the nearest number."""
    lines = [x for x in page["lines"] if not x.get("aside")]
    p = case.get("printed")
    if p is None:
        return None
    if case.get("line") is not None and not case.get("_fresh"):
        return next((x for x in lines if x["index"] == case["line"]), None)
    one = Matcher(entries([[p["batch"], p["expiry"], p["product"]]]))
    near = [(min(int(one.edits(c)[0]) for c in got), x["index"], x) for x in lines if (got := [c for r in x["readings"].values() if (c := codes.batch(r))])]
    best = min(near, default=None, key=lambda z: z[:2])
    return best[2] if best and best[0] <= 2 else None


def outcome(page: dict, x: dict | None, case: dict) -> tuple[str, str]:
    """(word, sentence) of what happened, from the page alone."""
    if case.get("printed") is None:
        why = " ".join(page["why_count"])
        if page["status"] == "cannot_check":
            return "cannot_check", page["headline"]
        return ("asks", f"The page stays open and asks a person: {why}") if page["to_count"] else (page["status"], page["headline"])
    if x is None:
        return ("line_missing_asked", f"The printed line is not on the screen. The page asks for a count: {' '.join(page['why_count'])}") if page["to_count"] else ("line_missing", "The printed line is not on the screen, and the page does not ask for a count.")
    hit = next((c["batch"] for c in x["candidates"] if same(c["batch"], case["printed"]["batch"])), None)
    said = SAID[x["status"]]
    if x["status"] == "no_match":
        return "no_match", f"{said}. The line is not pointed at." + (" The page as a whole still asks for a count." if page["to_count"] else "")
    return x["status"], f"{said}. " + (f"The listed batch {hit} stands beside the line." if hit else "No entry of the list stands beside the line." if not x["candidates"] else "Another entry of the list stands beside the line.")


def human(page: dict, x: dict | None) -> str:
    if x is None or x["status"] == "no_match":
        count, n = "Count the printed lines and type what is missing." if page["to_count"] else "", len(page["to_look_at"])
        flagged = f"Compare the pack on {n} flagged line{'s' * (n != 1)} of this page." if n else ""
        return " ".join(filter(None, (count, flagged))) or f"Nothing is asked. {OPEN}"
    return {"stop": "Keep the packs apart, compare the number with the pack, then answer on the line.", "check": "Hold the pack beside the line, compare the number, and answer." if x["batch"] else "Type the number that is printed on the pack."}[x["status"]]


def run(app, ident: str, fresh: bool = False) -> dict:
    data = cases()
    case = next((dict(x) for x in data["cases"] if x["id"] == ident), None)
    if case is None:
        raise ValueError("There is no such case in the Evidence Lab.")
    if case.get("go") == "newlist":
        raise ValueError("This case is the list update: it runs through /api/lab/newlist.")
    t = time.perf_counter()
    if fresh:
        bill, rows, model = fresh_reading(app, PICTURES / Path(case["image"]).name)
        case["_fresh"], when = True, time.strftime("%Y-%m-%d %H:%M")
    else:
        d = _json("readings.json")[ident]
        bill, rows, model, when = BillReading.from_json({k: v for k, v in d.items() if k != "rows"}), d["rows"], case["model"], case.get("read_on")
    reg = entries([*case["listed"], *data["others"]])
    page = rules(app, bill, rows, reg)
    mod = sys.modules[type(app).__module__]
    sharp = mod.sharpness(mod.page.load(str(PICTURES / Path(case["image"]).name)))      # the app measures every photo that is read
    if page["lines"] and (sharp is None or sharp < mod.SHARP):
        page["warnings"].insert(0, mod.BLURRED)
    x, p = the_line(page, case), case.get("printed")
    word, seen = outcome(page, x, case)
    got = (x or {}).get("views", {})
    pat, ocr = _reader(got.get("Patram"), p), _reader(got.get("plain OCR"), p)
    exact = lambda r: bool(codes.batch(r["batch"])) and codes.batch(r["batch"]) in reg.index                      # noqa: E731
    line = {"index": x["index"] if x else None, "place": x["place"]["text"] if x else None, "printed": p, "patram": pat, "ocr": ocr, "exact_patram": exact(pat), "exact_ocr": exact(ocr), "status": x["status"] if x else None,
            "reasons": x["reasons"] if x else [], "notes": x["notes"] if x else [], "candidates": x["candidates"] if x else [], "human": human(page, x)}
    return {**{k: case.get(k) for k in SHOWN}, "readings": "fresh" if fresh else "recorded", "read_on": when, "model": model, "source": case.get("source"), "list": {"name": data["list_name"], "entries": len(reg), "invented": True},
            "seconds": round(time.perf_counter() - t, 3), "status": page["status"], "headline": page["headline"], "line": line, "crop": case.get("crop"), "place": "from the generator" if case.get("crop") else None,
            "page_reasons": [*page["why_count"], *page["warnings"]], "lines_read": page["read"], "lines_printed": case.get("lines_printed"), "rows": page["readers"], "versions": page["versions"],
            "observed": seen, "result": word, "holds": word in case["want"], "expected_miss": bool(case.get("known_miss"))}


# ---- a new list arrives
class Counting:
    """Stands before the recorded replies, or in the place of the class that calls a Patram server, and counts the questions."""

    def __init__(self, inner):
        self.inner, self.asked = inner, 0

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def run(self, requests):
        self.asked += len(requests)
        return self.inner.run(requests)


def _write_list(f: Path, rows) -> None:
    with open(f, "w", newline="", encoding="utf-8") as h:
        w = csv.writer(h)
        w.writerow(["product", "batch", "manufactured", "expiry", "maker", "reason", "list", "source"])
        w.writerows([p, b, "", e, "", "invented, for this demonstration", name, ""] for b, e, p, name in rows)


def play(store: Path) -> dict:
    """The real app, start to end, in the folder ``store``: three invented bills are read from recordings, list A is replaced by list B, the app checks its stored readings again."""
    import server
    plan = cases()["new_list"]
    server.STORE = store / "store"
    lists = store / "invented_list.csv"
    old = [[*r, "invented-2026-10"] for r in cases()["others"]]
    _write_list(lists, old)
    app = server.App("openai", True)
    app.lists = [lists]
    app.load_list()
    count, calls = Counting(app.replay.backend), []
    app.replay.backend = count
    from aushank.backends import OpenAIBackend
    ask = OpenAIBackend.run                                                  # every call of the app to a model goes through this function

    def counted(self, requests):
        calls.extend(requests)
        return ask(self, requests)
    OpenAIBackend.run = counted
    held = lambda name: {"name": name, "entries": len(app.reg), "mark": app.reg.mark, "coverage": app.reg.coverage}                      # noqa: E731
    steps, asked, called = [], 0, 0

    def step(title, text, t, name):
        nonlocal asked, called
        steps.append({"title": title, "text": text, "seconds": round(time.perf_counter() - t, 3), "questions_answered_from_the_recording": count.asked - asked, "model_calls": len(calls) - called, "list": held(name)})
        asked, called = count.asked, len(calls)

    def open_now():
        out = []
        for b in app.bills():
            page = app.look(b["key"])
            why = [*page["why_count"]] if b["to_count"] else []
            why += [f"{x['place']['text']}: {'; '.join(x['reasons'])}" for x in page["lines"] if x["needs"] and (b["key"], x["index"]) not in new]
            if why:
                out.append({"bill": b["label"], "key": b["key"], "why": why})
        return out
    new: set = set()
    t = time.perf_counter()
    for k in plan["bills"]:
        app.read(b"", k)
    n = sum(b["shown"] for b in app.bills())
    before = open_now()
    step("Bills are read and stored", f"{len(plan['bills'])} invented bills, {n} lines, read from {count.asked} recorded replies of Patram and plain OCR. {len(calls) or 'No'} question{'s' * (len(calls) != 1)} went to a model. Only the text is kept, no picture.", t, "Invented list A")
    t = time.perf_counter()
    a = app.recheck()
    first = {(h["key"], h["index"]) for h in a["hits"]}
    step("Checked against list A", f"{len(a['hits'])} line{'s' * (len(a['hits']) != 1)} pointed at. {len(before)} bill{'s' * (len(before) != 1)} still open for another reason.", t, "Invented list A")
    t = time.perf_counter()
    b, e, p = plan["added"]
    _write_list(lists, [*old, [b, e, p, "invented-2026-11"]])
    app.load_list()
    step("List B arrives", f"One batch more than list A: {b}. In the app this happens when a list file changes.", t, "Invented list B")
    t = time.perf_counter()
    r = app.recheck()
    new = {(h["key"], h["index"]) for h in r["hits"] if (h["key"], h["index"]) not in first}
    step("The stored bills are checked again", f"{r['bills']} bills, {r['lines']} lines, from the stored text. {len(new)} line{'s are' if len(new) != 1 else ' is'} new.", t, "Invented list B")
    hits = [{"bill": h["bill"], "key": h["key"], "line": h["place"]["text"], "product": h["product"], "batch": h["batch"], "readings": h["readings"], "listed": h["candidates"][0]["batch"] if h["candidates"] else None, "list": h["candidates"][0]["list"] if h["candidates"] else None,
             "status": h["status"], "new": h["new"], "reasons": h["reasons"], "action": "Keep the packs apart, compare the number with the pack, then answer on the line." if h["status"] == "stop" else "Hold the pack beside the line, compare the number, and answer."}
            for h in r["hits"] if (h["key"], h["index"]) in new]
    return {"steps": steps, "affected": hits, "still_open_before": before, "still_open": open_now(), "bills": r["bills"], "lines": r["lines"], "readings": "recorded", "invented": True, "decided_by_a_person": len(app.decided), "guards": app.view.guard.VERSION,
            "note": "Invented bills and invented lists. The seconds were measured now on this computer. Model calls are counted where the app calls a model. " + OPEN}


def new_list() -> dict:
    """In a process of its own, so that the store and the lists of this app cannot be touched."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("PATRAM_")}
    with tempfile.TemporaryDirectory(prefix="aushank-lab-") as d:
        p = subprocess.run([sys.executable, str(Path(__file__).resolve()), d], capture_output=True, text=True, encoding="utf-8", timeout=180, env={**env, "PYTHONIOENCODING": "utf-8"})
    if p.returncode:
        print(p.stderr[-2000:], file=sys.stderr)
        raise RuntimeError("The demonstration of the new list did not run. Nothing of your bills or lists was touched.")
    return json.loads(p.stdout.splitlines()[-1])


def picture(name: str) -> Path | None:
    f = PICTURES / name
    return f if re.fullmatch(r"[\w-]+\.jpg", name) and f.exists() else None


if __name__ == "__main__":
    if len(sys.argv) > 1:
        print(json.dumps(play(Path(sys.argv[1])), ensure_ascii=False, default=str))
    else:
        print(json.dumps(new_list(), indent=1, ensure_ascii=False))
