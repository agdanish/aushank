#!/usr/bin/env python3
"""V3 development: how should a small piece of a page be handed to Patram? 212 questions on invented pages, the plan fixed before any reply. EXPLORATORY, no result for the report.

  .venv/bin/python scripts/v3/crop_probe.py --shapes          no server: what the image processor makes of the shapes that V1 sent. Writes results/v3/crop_geometry.json
  .venv/bin/python scripts/v3/crop_probe.py --plan            no server: chooses the crops and writes results/v3/crop_plan.json. Refuses to change a plan once a reply is recorded
  .venv/bin/python scripts/v3/crop_probe.py --dry             a stub answers, nothing is kept
  .venv/bin/python scripts/v3/crop_probe.py                   asks the server on port 8011. Each reply is on the disk at once; the same command goes on where it stopped
  .venv/bin/python scripts/v3/crop_score.py                   scores what is recorded

Only invented pages: the tune and calibration pages of V1. No real bill is opened or asked about.
PART A, thin pages, V1's page question word for word. The heading and the first 1 to 3 rows of a page, together under 112 pixels high, at the size at which V1 would send them. 20 pages.
  raw    as it is (the processor squeezes it into one tile)      sheet  on plain white paper, 378 pixels high, not enlarged      prep  v3/crops.prepare
PART B, one printed row, not the first, with the heading above it. V1's strip question word for word. 16 pages.
  raw    not enlarged      v1  page.draw_row of V1 (enlarged up to 4 times)      prep  v3/crops.prepare
PART C, which question. All pictures are prepared. Questions: v1 (V1's strip question), kind, empty (both new, below).
  the 16 rows of part B (v1 is answered there already); 12 rows made unreadable (6 whole, 6 only the batch number); 12 printed lines that are no medicine row (6 below the table, 6 above it)
Order: part A first, because it decides most. Then rounds of one page of each other kind, so that a run that is stopped is still balanced.

PRIMARY COMPARISON, named before any reply: part A, raw against prep, 20 pages. A page counts as clean when every printed row comes back with its exact batch number and no other row
  comes back. Exact two-sided sign test on pages, 0.05. Everything else is description.
RULES, before any reply:
  1. If the primary comparison favours prep, thin pictures are not sent as they are any more. If sheet has as many clean pages as prep, sheet is taken: the simpler one wins a tie.
  2. For a single row prep replaces V1's drawing if it has at least as many exact numbers of 16 and needs fewer tokens.
  3. Of the three questions the one with the fewest numbers given for the 24 lines without a legible one is taken, among those that read at most one fewer of the 16 rows
     than the best. A tie goes to V1's question.
How pages were chosen: at most 2,600 pixels wide, in the order of a fingerprint of their names, each page once. The place of every row is known from drawing the page again with its own
seed; it must agree with a band of ink. No reader, neither Patram nor OCR, plays any part in the choice.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import statistics
import sys
import tempfile
import time
from collections import Counter
from functools import lru_cache
from itertools import zip_longest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "v3"), str(ROOT / "scripts")]

import cv2                                                                    # noqa: E402
import numpy as np                                                            # noqa: E402
from PIL import Image                                                         # noqa: E402

import crops                                                                  # noqa: E402
from aushank import page, prompts, tiles                                      # noqa: E402
from aushank.backends import Replay, make                                     # noqa: E402
from aushank.schema import Completion, Params, Request, Token                 # noqa: E402

OUT = ROOT / "results/v3"
PLAN, TAPE = OUT / "crop_plan.json", OUT / "crop_replies.jsonl"
VERSION = "probe2"                                                            # probe1 held real bills and was never asked
PAGES = ROOT / "data/synthetic"
SPLITS = ("tune", "calibration")
STRUCK_OUT: dict[str, str] = {}                                               # items struck out by eye before any reply, and why

KIND = ("This picture shows two pieces cut from one page of a medicine distributor's bill: at the top the column headings of the table of medicines, and under them one single printed line. "
        "That line may be a medicine row. It may also be something else, such as a total, a tax line, an address or a note. Read that one line only. "
        f"Reply with JSON only: an object with the keys kind (one of: medicine, other, unreadable), {prompts._COLS}. "
        "If the line or its batch number cannot be read, set kind to unreadable and do not guess. Use null for anything that is not on the page.")
EMPTY = ("This picture is one single printed line cut from a medicine distributor's bill, with the column headings of the table of medicines above it. Read that one line only. "
         f"Reply with JSON only: an object with the key lines, a list with one object for that line, with the keys {prompts._COLS}. "
         "If the line is not a medicine row but, for example, a total, a tax line, an address or a note, the list is empty. "
         "If the batch number cannot be read, its value is null: never guess. Use null for anything that is not on the page.")
ASK = {"page": prompts.table("bill"), "v1": prompts.strip("bill"), "kind": KIND, "empty": EMPTY}


# ---- invented pages and the place of their rows ---------------------------------------------------
def order(word: str, name: str) -> str:
    return hashlib.sha256(f"{VERSION}|{word}|{name}".encode()).hexdigest()


@lru_cache(maxsize=None)
def known() -> dict:
    """doc_id -> manifest row, tune and calibration pages only. The other rows are not parsed further than their name."""
    out = {}
    for line in (PAGES / "manifest.jsonl").open(encoding="utf-8"):
        if json.loads(line[: line.index(",")] + "}")["doc_id"].split("-")[0] in SPLITS:
            r = json.loads(line)
            if r["split"] in SPLITS:
                out[r["doc_id"]] = r
    return out


@lru_cache(maxsize=3)
def _straight(doc_id: str):
    return page.straighten(page.load(PAGES / known()[doc_id]["image"]))


def picture(doc_id: str) -> Image.Image:
    return _straight(doc_id)[0]


def drawn_again(r: dict, raw: Image.Image) -> dict | None:
    """The page drawn once more with its own seed, for the place of every row. None when it is not the stored page."""
    import make_synthetic as ms
    ms._init(2026)
    t, k = r["truth"], int(r["doc_id"].split("-")[1])
    b = ms.bills.make(r["doc_id"], t["seed"], ms._shapes, t["layout"], None, ms._taken, free_line=k % 8 == 5, tax_table=k % 2 == 0)
    if [x["batch"] for x in b.lines] != [x["batch"] for x in t["lines"]]:
        return None
    d = ms.damage.apply(ms.bills.draw(b, 2200), r["recipe"], t["seed"])
    if d.image.size != raw.size:
        return None
    return d.boxes if np.abs(np.asarray(d.image.convert("L"), float) - np.asarray(raw.convert("L"), float)).mean() < 3 else None


def places(doc_id: str) -> dict | None:
    """Heading and rows as bands of ink on the straightened page, or None where drawing and ink do not agree."""
    r = known()[doc_id]
    raw = page.load(PAGES / r["image"])
    if raw.width > 2600 or (boxes := drawn_again(r, raw)) is None:
        return None
    img, m = _straight(doc_id)
    n = len(r["truth"]["lines"])

    def middle(b) -> float:
        return page.move(m, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2)[1]
    at = [middle(boxes["head"]), *(middle(boxes[f"row:{i}"]) for i in range(n))]
    ink = page.text_rows(img)
    pitch = (at[-1] - at[0]) / n
    found = [min(ink, key=lambda b: abs((b[0] + b[1]) / 2 - y), default=None) for y in at]
    if len(set(found)) != n + 1 or any(b is None or abs((b[0] + b[1]) / 2 - y) > 0.3 * pitch or b[1] - b[0] > pitch for b, y in zip(found, at)):
        return None
    if any(found[0][1] < b[0] and b not in found and b[1] < found[-1][0] for b in ink):
        return None                                                           # something else is printed between the rows
    spans = []
    for i in range(n):
        x0, y0, x1, y1 = boxes[f"batch:{i}"]
        spans.append([round(page.move(m, x, (y0 + y1) / 2)[0]) for x in (x0, x1)])
    up = [b for b in ink if b[1] < found[0][0]]
    return {"head": list(crops.span(found[0], img.height, up[-1] if up else None, found[1], 0.35)), "rows": [list(b) for b in found[1:]], "spans": spans,
            "letter": float(statistics.median(b[1] - b[0] for b in found[1:])), "size": list(img.size), "ink": ink, "head_ink": found[0],
            "truth": [{k: x[k] for k in ("product", "batch", "expiry")} for x in r["truth"]["lines"]]}


def choose() -> tuple[list[dict], dict]:
    items, why = [], Counter()
    line = iter(sorted(known(), key=lambda x: order("page", x)))

    def take(word: str, n: int, how) -> None:
        k = 0
        while k < n:
            doc_id = next(line, None)
            if doc_id is None:
                raise SystemExit(f"only {k} of {n} pages for {word}: {dict(why)}")
            why["pages looked at"] += 1
            if f"{word}-{doc_id}" in STRUCK_OUT:
                why["struck out by eye"] += 1
            elif (p := places(doc_id)) is None:
                why["too wide, or drawing and ink do not agree"] += 1
            elif (x := how(p, k, doc_id)) is None:
                why[f"no fitting line for {word}"] += 1
            else:
                items.append({"id": f"{word}-{doc_id}", "part": word[0], "doc_id": doc_id, "layout": known()[doc_id]["group"], "recipe": known()[doc_id]["recipe"],
                              "head": p["head"], "letter": p["letter"], **x})
                k += 1

    def cut(p, bands, i) -> list[int]:
        return list(crops.span(bands[i], p["size"][1], bands[i - 1] if i else None, bands[i + 1] if i + 1 < len(bands) else None))

    def thin(p, k, _):
        """Heading and first rows. 1, 2, 3, 1, 2 ... rows are wanted; as many are taken as stay under 112 pixels."""
        for m in range(min(1 + k % 3, len(p["rows"])), 0, -1):
            bottom = crops.span(p["rows"][m - 1], p["size"][1], None, p["rows"][m] if m < len(p["rows"]) else None, 0.35)[1]
            if bottom - p["head"][0] < crops.EDGE:
                return {"cut": [p["head"][0], bottom], "printed": p["truth"][:m]}
        return None

    def single(p, k, doc_id):
        if len(p["rows"]) < 2:
            return None
        i = 1 + int(order("row", doc_id)[:8], 16) % (len(p["rows"]) - 1)
        return {"cut": cut(p, p["rows"], i), "band": p["rows"][i], "span": p["spans"][i], "printed": [p["truth"][i]]}

    def spoilt(p, k, doc_id):
        x = single(p, k, doc_id)
        return x and {**x, "spoil": ("row", "batch")[k % 2]}

    def other(p, k, doc_id):
        """A line of print below the table (a total, a count, a remark) or above it (an address, a licence, the number of the bill)."""
        ink, t = p["ink"], p["letter"]
        found = [i for i, b in enumerate(ink) if (b[0] > p["rows"][-1][1] if k % 2 == 0 else b[1] < p["head_ink"][0]) and 0.6 * t < b[1] - b[0] < 1.8 * t]
        if not found:
            return None
        i = found[int(order("line", doc_id)[:8], 16) % len(found)]
        return {"cut": cut(p, ink, i), "band": list(ink[i]), "where": ("below", "above")[k % 2], "printed": []}

    take("A", 20, thin)
    take("B", 16, single)
    take("Cspoilt", 12, spoilt)
    take("Cother", 12, other)
    return items, dict(why)


# ---- the pictures --------------------------------------------------------------------------------
def spoil(img: Image.Image, box, tall: float) -> Image.Image:
    """Print inside the box as a camera far away would see it: letters 1.5 pixels high, enlarged again. Nobody can read that."""
    x0, y0, x1, y1 = (int(v) for v in box)
    a = np.asarray(img.convert("RGB")).copy()
    part, s = a[y0:y1, x0:x1], 1.5 / tall
    small = cv2.resize(part, (max(1, round(part.shape[1] * s)), max(1, round(part.shape[0] * s))), interpolation=cv2.INTER_AREA)
    a[y0:y1, x0:x1] = cv2.resize(small, (part.shape[1], part.shape[0]), interpolation=cv2.INTER_CUBIC)
    return Image.fromarray(a)


@lru_cache(maxsize=4)
def _piece(key: str) -> Image.Image:
    it = json.loads(key)
    img = picture(it["doc_id"])
    if it.get("spoil"):
        x0, x1 = (0, img.width) if it["spoil"] == "row" else (it["span"][0] - 8, it["span"][1] + 8)
        img = spoil(img, (max(0, x0), it["cut"][0], min(img.width, x1), it["cut"][1]), it["letter"])
    if it["part"] == "A":
        return img.crop((0, it["cut"][0], img.width, it["cut"][1]))
    return crops.under_heading(img, tuple(it["head"]), tuple(it["cut"]))


def draw(it: dict, arm: str) -> Image.Image:
    if arm == "v1":
        img = picture(it["doc_id"])
        return page.draw_row(img, page.Table(tuple(it["head"]), (it["head"][1], img.height)), tuple(it["band"]))
    p = _piece(json.dumps(it))
    return p if arm == "raw" else crops.sheet(p) if arm == "sheet" else crops.prepare(p, it["letter"])


def questions(items: list[dict]) -> list[dict]:
    """Every question in its final order. All questions about one item follow one another, so a run that is stopped leaves whole pairs."""
    def about(it: dict) -> list[dict]:
        arms = {"A": [("raw", "page"), ("sheet", "page"), ("prep", "page")],
                "B": [("raw", "v1"), ("v1", "v1"), ("prep", "v1"), ("prep", "kind"), ("prep", "empty")]}.get(it["part"], [("prep", q) for q in ("v1", "kind", "empty")])
        k = int(order("arms", it["id"])[:8], 16) % len(arms)
        return [{"item": it["id"], "part": it["part"], "arm": a, "ask": q} for a, q in arms[k:] + arms[:k]]
    kinds = [[it for it in items if it["id"].startswith(w + "-")] for w in ("B", "Cspoilt", "Cother")]
    rounds = [it for row in zip_longest(*kinds) for it in row if it]
    return [q for it in [x for x in items if x["part"] == "A"] + rounds for q in about(it)]


def request(it: dict, q: dict) -> Request:
    """400 tokens hold seven rows, twice what is printed. A reply that is cut there has made rows up."""
    return Request(lambda: draw(it, q["arm"]), ASK[q["ask"]], Params(400),
                   {"dataset": "v3-crops", "doc_id": it["id"], "view": f"{q['part']}:{q['arm']}:{q['ask']}", "draw": f"{VERSION};{crops.VERSION};page{page.VERSION}"})


def finger(img: Image.Image) -> str:
    return hashlib.sha256(repr(img.size).encode() + img.convert("RGB").tobytes()).hexdigest()[:16]


def seconds(tokens: int, out: int) -> float:
    """From the log of the server: 17 milliseconds for each token read, a fifth of a second for each token written."""
    return 0.017 * tokens + 0.2 * out


def plan() -> dict:
    items, why = choose()
    by, qs = {x["id"]: x for x in items}, questions(items)
    for q in qs:
        img = draw(by[q["item"]], q["arm"])
        s = crops.seen(*img.size)
        q.update(size=list(img.size), tiles=[s.rows, s.cols], collapses=crops.collapses(*img.size), tokens=s.tokens + len(ASK[q["ask"]]) // 4, pixels=finger(img))
    need = sum(seconds(q["tokens"], 60 * max(1, len(by[q["item"]]["printed"]))) for q in qs)
    return {"what": __doc__.split("\n")[0], "version": VERSION, "primary": "part A, raw against prep, clean pages of 20, exact two-sided sign test", "questions": len(qs),
            "minutes_expected": round(need / 60), "choice": why, "struck_out": STRUCK_OUT, "prompts": ASK, "items": items, "order": qs}


# ---- answers -------------------------------------------------------------------------------------
class Stub:
    """Answers with the label where the picture keeps its detail and with invented rows where it collapses. For --dry only. NOT PATRAM."""
    identity = "SIMULATED"

    def __init__(self, items):
        self.items = items

    def run(self, rs: list[Request]) -> list[Completion]:
        out = []
        for r in rs:
            img, it, ask = r.pixels(), self.items[r.meta["doc_id"]], r.meta["view"].split(":")[2]
            rows = [{"sno": None, **x, "qty": "1", "amount": "1.00"} for x in it["printed"]]
            if crops.collapses(*img.size):
                rows = [{"sno": str(k), "product": f"Medicine {k}", "batch": f"A-2023-00{k}", "expiry": "12/25", "qty": "1", "amount": "100.00"} for k in (1, 2)]
            if it.get("spoil") and ask != "v1":
                rows[0]["batch"] = None
            text = json.dumps({"kind": "unreadable" if it.get("spoil") else "medicine" if rows else "other", **(rows[0] if rows else {})} if ask == "kind" else {"lines": rows})
            out.append(Completion(text, [Token(text, -0.1)], crops.seen(*img.size).tokens, 1, 0.0))
        return out


def run(parts: list[str], dry: bool, minutes: float | None) -> int:
    if not PLAN.exists():
        sys.exit("no plan yet: --plan first")
    pl = json.loads(PLAN.read_text(encoding="utf-8"))
    if pl["prompts"] != ASK or pl["version"] != VERSION:
        sys.exit("the questions in this file are not those of the plan")
    items = {x["id"]: x for x in pl["items"]}
    if any(x["doc_id"].split("-")[0] not in SPLITS for x in pl["items"]):
        sys.exit("REFUSED: the plan names a page that is no invented tuning page")
    if not dry:
        for k, v in {"PATRAM_BASE_URL": "http://localhost:8011/v1", "PATRAM_CONCURRENCY": "1", "PATRAM_TIMEOUT": "3600", "PATRAM_PRECISION": "8bit-cpu", "PATRAM_GPU": "none, 4 processor cores",
                     "PATRAM_REVISION": "02bef1fe7f87ee19288aacca852a7314567e3d96", "PATRAM_MODEL_NAME": "patram"}.items():
            os.environ.setdefault(k, v)
    path = Path(tempfile.mkdtemp()) / "dry.jsonl" if dry else TAPE
    tape = Replay(Stub(items) if dry else make("openai"), path, "live", batch=1)
    if not dry and ("SIMULATED" in tape.identity or "8bit-cpu" not in tape.identity):
        sys.exit(f"REFUSED: the server would be recorded as {tape.identity}")
    todo, t0, done = [q for q in pl["order"] if q["part"] in parts], time.time(), 0
    print(f"{len(todo)} questions, model {tape.identity}, replies go to {path}", flush=True)
    for n, q in enumerate(todo, 1):
        if minutes and time.time() - t0 > 60 * minutes:
            print(f"time is over before question {n}. The same command goes on from here")
            break
        r = request(items[q["item"]], q)
        if tape.has(r):
            continue
        img = r.pixels()
        if finger(img) != q["pixels"]:
            sys.exit(f"{q['item']} {q['arm']}: this is not the picture of the plan. Nothing was asked")
        r.image = img
        c = tape.run([r])[0]
        if c.error:
            print(f"{q['item']} {q['arm']} {q['ask']}: {c.error[:200]}\nstopped. The same command goes on from here", flush=True)
            tape.close()
            return 1
        done += 1
        if not dry:
            print(f"{n}/{len(todo)} {q['item']} {q['arm']}:{q['ask']} {c.seconds:.0f} s, {(time.time() - t0) / 60:.0f} min", flush=True)
    tape.close()
    print(f"asked now: {done}. Replies in {path}")
    return 0


# ---- the shapes that V1 sent ---------------------------------------------------------------------
def shapes() -> dict:
    sys.path.insert(0, str(ROOT / "scripts/rigour"))
    from patram_common import code, load, look

    def budget(w, h, most):
        z = min(most, tiles.best_zoom(w, h))
        return (w, h) if abs(z - 1) < 0.02 else (max(1, int(w * z)), max(1, int(h * z)))

    def table(xs):
        q = lambda v: [round(float(a), 1) for a in np.percentile(v, [10, 50, 90])]                    # noqa: E731
        return {"pictures": len(xs), "collapsed": sum(x[3] for x in xs), "letter_by_height": q([x[0] for x in xs]), "letter_by_width": q([x[1] for x in xs]), "visual_tokens": q([x[2] for x in xs])}
    some = ((1402, 72), (1400, 111), (1400, 112), (1400, 113), (1400, 300), (1400, 378), (1442, 378), (1400, 700), (1450, 2050), (1700, 2400), (500, 100), (300, 90), (5600, 360))
    out = {"what": "EXPLORATORY. Height of a band of print (about a capital letter) in pixels of Patram's input: 10th, 50th and 90th of 100. letter_by_height uses the scale of the height, letter_by_width "
                   "that of the width: where the two differ, letters are stretched. No model is run. Invented pages of V1 only.",
           "rule": {f"{w} x {h}": {"tiles": [s.rows, s.cols], "drawn_at": s.size, "scale_x": round(s.x, 3), "scale_y": round(s.y, 3), "visual_tokens": s.tokens} for w, h in some for s in [crops.seen(w, h)]},
           "sets": {}}
    for name in ("invented calibration", "invented test"):
        got = {k: [] for k in ("page", "strip", "row_v1", "row_unzoomed", "row_prepared", "batch_cell_unzoomed", "batch_cell_prepared")}
        bins = Counter()
        for p in load(name):
            g = json.loads(p.replies["geom"].text)
            bands = [b for s in g["strips"] for b in s[2]]
            if not bands:
                continue
            (w, h), tall = g["size"], statistics.median(b - a for a, b in bands)

            def add(kind, size, sent):
                s = crops.seen(*sent)
                got[kind].append((tall * sent[1] / size[1] * s.y, tall * sent[0] / size[0] * s.x, s.tokens, crops.collapses(*sent)))

            def ready(kind, size):
                f = crops.fit(*size, tall)
                got[kind].append((tall * f.zoom, tall * f.zoom, crops.tokens(f.rows, f.cols), False))
            add("page", (w, h), (w, h) if max(w, h) <= 2600 else budget(w, h, 1.0))
            rows, at = look(p, "f")
            n = [i for i, a in enumerate(p.printed) if code(a)]
            low = min(got["page"][-1][:2])
            b = next(f"{lo} to {hi}" for lo, hi in ((0, 10), (10, 12), (12, 14), (14, 17), (17, 999)) if low < hi)
            bins[b, "printed"] += len(n)
            bins[b, "right"] += sum(i in at and code(rows[at[i]]) == code(p.printed[i]) for i in n)
            for a, b_, bs in g["strips"]:
                top = g["head"][1] - g["head"][0] + 6 if g["head"] and g["head"][1] <= a + 5 else 0
                add("strip", (w, top + b_ - a), budget(w, top + b_ - a, 3.0))
                for y0, y1 in bs:
                    size = (w, top + y1 - y0 + 2 * int(0.45 * (y1 - y0)))
                    cell = (max(1, int(0.13 * w)), size[1])
                    add("row_v1", size, budget(*size, 4.0))
                    add("row_unzoomed", size, size)
                    ready("row_prepared", size)
                    add("batch_cell_unzoomed", cell, cell)
                    ready("batch_cell_prepared", cell)
        out["sets"][name] = {**{k: table(v) for k, v in got.items()}, "page_look_exact_by_letter": {b: [bins[b, "right"], bins[b, "printed"]] for b in sorted({x[0] for x in bins}, key=lambda x: int(x.split()[0]))}}
    return out


def save(path: Path, d: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
    print("wrote", path)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shapes", action="store_true")
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--part", default="A,B,C")
    ap.add_argument("--minutes", type=float, help="begin no further question after this time")
    ap.add_argument("--look", type=Path, help="write the pictures of the plan into this folder, to look at them")
    a = ap.parse_args()
    if a.shapes:
        save(OUT / "crop_geometry.json", shapes())
    elif a.plan:
        if TAPE.exists():
            sys.exit("REFUSED: replies are recorded. The plan stays as it is")
        pl = plan()
        save(PLAN, pl)
        print(pl["questions"], "questions, about", pl["minutes_expected"], "minutes,", dict(Counter(q["part"] for q in pl["order"])), pl["choice"])
    elif a.look:
        a.look.mkdir(parents=True, exist_ok=True)
        pl = json.loads(PLAN.read_text(encoding="utf-8"))
        by = {x["id"]: x for x in pl["items"]}
        for q in pl["order"]:
            draw(by[q["item"]], q["arm"]).save(a.look / f"{q['item']}_{q['arm']}.png")
    else:
        return run(a.part.split(","), a.dry, a.minutes)
    return 0


if __name__ == "__main__":
    sys.exit(main())
