#!/usr/bin/env python3
"""V3 development: the batch column alone as a second look (v3/columns.py), against V1's look at the whole page. The plan is fixed before any reply. EXPLORATORY, no result for the report.

  .venv/bin/python scripts/v3/column_probe.py --plan       no server: places, sheets, OCR of page and sheets -> results/v3/column_plan.json. Refuses to change once a reply is recorded
  .venv/bin/python scripts/v3/column_probe.py --dry        a stub answers, nothing is kept
  .venv/bin/python scripts/v3/column_probe.py              asks the server on port 8011. Each reply is on the disk at once; the same command goes on where it stopped
  .venv/bin/python scripts/v3/column_score.py              scores what is recorded

Only invented pages with exact labels: calibration pages that V1 has read, in the order of a fingerprint of their names, and the 60 pages of v3data/challenge-development.
  choose    10 calibration pages, both designs: a row number drawn in front of each piece, or the beginning of the medicine's name from the same row.
            The design with more exact batch numbers on the right row goes on. A tie goes to the row number, whose sheets are smaller. The runner does this by itself.
  challenge 60 pages, the chosen design. The page look on them is read by scripts/v3/read_challenge.py
  calibration 20 other calibration pages, the chosen design, and V1's page question word for word with the same 8-bit weights
The 10 pages of the choice count in no comparison.

PRIMARY COMPARISON, named before any reply: legible batch numbers exactly right on their own row, column look against page look, on the 80 pages of challenge and calibration.
  Unit: the page (better, worse or equal). Exact two-sided sign test, 0.05. A page on which no batch column was found counts as nothing read by the column look.
RULES, before any reply:
  1. The column look takes the place of the page look for batch numbers only if the primary comparison favours it.
  2. It is kept as a third witness if "column differs from page" finds at least half of the page look's wrong numbers that OCR does not contradict, and flags at most 5 of 100 numbers that the
     page look has right. Otherwise it is dropped. Plain OCR, which costs no question, is the rival to beat.
  3. On sheets on which OCR alone is as good as Patram, the text says so.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(Path(__file__).resolve().parent), str(ROOT / "src"), str(ROOT / "v3"), str(ROOT / "scripts")]

import columns                                                                # noqa: E402
import crop_probe as cp                                                       # noqa: E402  the place of the rows of an invented page
import crops                                                                  # noqa: E402
from aushank import codes, page, parse, prompts, witness                      # noqa: E402
from aushank.backends import Replay, make                                     # noqa: E402
from aushank.reader import Reader                                             # noqa: E402
from aushank.schema import Completion, Params, Request, Token                 # noqa: E402

OUT = ROOT / "results/v3"
PLAN, TAPE = OUT / "column_plan.json", OUT / "column_replies.jsonl"
VERSION = "column1"
CHALLENGE = ROOT / "v3data/challenge-development"
ASK = {**columns.PROMPTS, "page": prompts.table("bill")}


# ---- pages ----------------------------------------------------------------------------------------
@lru_cache(maxsize=None)
def rows() -> dict:
    """doc_id -> set, picture, truth. Reserved pages are never parsed."""
    out = {d: {"set": "calibration", "image": cp.PAGES / r["image"], "truth": r["truth"], "row": r} for d, r in cp.known().items() if r["split"] == "calibration"}
    for line in (CHALLENGE / "manifest.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        if r["split"] != "development":
            sys.exit("REFUSED: this is not the development part")
        out[r["doc_id"]] = {"set": "challenge", "image": CHALLENGE / r["image"], "truth": r["truth"], "row": r}
    return out


@lru_cache(maxsize=2)
def straight(doc_id: str):
    return page.straighten(page.load(rows()[doc_id]["image"]))


def truth(doc_id: str) -> list[dict] | None:
    """Printed medicine rows: number, expiry, and the height of the middle of the row on the straightened page. batch None: nobody can read it."""
    r = rows()[doc_id]
    m = straight(doc_id)[1]
    if r["set"] == "challenge":
        def middle(q) -> float:
            return page.move(m, sum(p[0] for p in q) / 4, sum(p[1] for p in q) / 4)[1]
        return [{**{k: x[k] for k in ("sno", "product", "expiry", "qty", "amount")}, "batch": x["batch"] if x["legible"] == "yes" else None, "at": round(middle(x["quad"]), 1), "target": x["target"]} for x in r["truth"]["lines"]]
    boxes = cp.drawn_again(r["row"], page.load(r["image"]))
    if boxes is None:
        return None
    out = []
    for i, x in enumerate(r["truth"]["lines"]):
        b = boxes[f"row:{i}"]
        out.append({**{k: x[k] for k in ("sno", "product", "batch", "expiry", "qty", "amount")}, "at": round(page.move(m, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2)[1], 1), "target": False})
    return out


def belongs(bands: list, printed: list[dict]) -> list:
    """For each band the printed row whose middle lies in it (the nearest one), or None. A printed row is given once."""
    out, used = [], set()
    for a, b in bands:
        near = min(((abs((a + b) / 2 - t["at"]), i) for i, t in enumerate(printed) if i not in used), default=(9e9, None))
        ok = near[0] <= 0.6 * (b - a)
        out.append(near[1] if ok else None)
        if ok:
            used.add(near[1])
    return out


def read_by_ocr(sheet: columns.Sheet) -> list:
    """Plain OCR on the sheet that Patram gets: for each row of the sheet the text in the batch cell."""
    ws, out = witness.words(sheet.image), []
    for x0, y0, x1, y1 in sheet.boxes:
        mine = sorted((w for w in ws if y0 <= w.cy <= y1 and x0 - 10 <= w.cx <= x1), key=lambda w: w.x0)
        out.append(" ".join(w.text for w in mine) or None)
    return out


def look_at(doc_id: str) -> dict | None:
    """Everything about one page that needs no Patram."""
    printed = truth(doc_id)
    if printed is None:
        return None
    img = straight(doc_id)[0]
    p = columns.places(img)
    out = {"doc_id": doc_id, "set": rows()[doc_id]["set"], "family": rows()[doc_id]["truth"].get("family", rows()[doc_id]["row"].get("group")), "layout": rows()[doc_id]["row"].get("group"), "printed": printed, "places": None, "sheets": {}}
    if p:
        out["places"] = {"rows": [list(b) for b in p.rows], "ocr": [x and x["batch"] for x in p.seen], "names": [x and x["product"] for x in p.seen], "is": belongs(p.rows, printed), "letter": p.letter}
        for d in columns.DESIGNS:
            out["sheets"][d] = [{"rows": s.rows, "size": list(s.image.size), "pixels": cp.finger(s.image), "tokens": crops.seen(*s.image.size).tokens, "ocr": read_by_ocr(s)} for s in columns.sheets(img, p, d)]
    return out


def plan() -> dict:
    recorded = set()
    for line in (ROOT / "results/recordings/synthetic-calibration.jsonl").open(encoding="utf-8"):
        recorded.add(json.loads(line)["doc_id"])
    cal, t0 = [], time.time()
    for d in sorted((d for d in recorded if rows()[d]["set"] == "calibration"), key=lambda d: hashlib.sha256(f"{VERSION}|{d}".encode()).hexdigest()):
        if len(cal) < 30 and (x := look_at(d)):
            cal.append(x)
    if len(cal) < 30:
        sys.exit(f"only {len(cal)} calibration pages")
    print(f"calibration pages looked at, {time.time() - t0:.0f} s", flush=True)
    items = [{**x, "part": "choose" if i < 10 else "calibration"} for i, x in enumerate(cal)]
    items += [{**look_at(d), "part": "challenge"} for d in sorted(d for d, r in rows().items() if r["set"] == "challenge")]
    return {"what": __doc__.split("\n")[0], "version": VERSION, "primary": "legible batch numbers exactly right on their own row, column look against page look, 80 pages of challenge and calibration, exact two-sided sign test on pages",
            "prompts": ASK, "items": items}


def questions(pl: dict, design: str | None) -> list[dict]:
    """In their final order. Until the design is chosen: only the 10 pages of the choice."""
    by = {w: [x for x in pl["items"] if x["part"] == w] for w in ("choose", "challenge", "calibration")}
    sheets = lambda x, d: [{"doc_id": x["doc_id"], "ask": d, "sheet": k, "pixels": s["pixels"], "tokens": s["tokens"]} for k, s in enumerate(x["sheets"].get(d, []))]      # noqa: E731
    if design is None:
        return [q for x in by["choose"] for d in columns.DESIGNS for q in sheets(x, d)]
    out = [q for x in by["challenge"] for q in sheets(x, design)]
    for x in by["calibration"]:
        out += [*sheets(x, design), {"doc_id": x["doc_id"], "ask": "page", "sheet": 0, "pixels": None, "tokens": 2400}]
    return out


@lru_cache(maxsize=4)
def drawn(doc_id: str, design: str) -> list:
    img = straight(doc_id)[0]
    return columns.sheets(img, columns.places(img), design)


def request(q: dict) -> Request:
    if q["ask"] == "page":
        img = lambda: Reader._fit(straight(q["doc_id"])[0])                   # noqa: E731  the picture and the question of V1
        most, note = 2600, f"page{page.VERSION}"
    else:
        img = lambda: drawn(q["doc_id"], q["ask"])[q["sheet"]].image          # noqa: E731
        most, note = 1400, f"{columns.VERSION};{crops.VERSION};page{page.VERSION}"
    return Request(img, ASK[q["ask"]], Params(most), {"dataset": "v3-columns", "doc_id": q["doc_id"], "view": f"{q['ask']}:{q['sheet']}", "draw": f"{VERSION};{note}"})


# ---- the choice between the designs ----------------------------------------------------------------
def column_rows(x: dict, design: str, replies: dict) -> dict[int, tuple] | None:
    """Printed row -> (batch number, expiry) as the column look gives them on that row. None when a reply is missing."""
    out: dict[int, tuple] = {}
    if not x["places"]:
        return out
    for k, s in enumerate(x["sheets"][design]):
        d = replies.get((x["doc_id"], f"{design}:{k}"))
        if d is None:
            return None
        got = parse.lines(Completion(d["text"], truncated=d["cut"]), "f")[0]
        p = columns.Places(x["places"]["rows"], [{"product": n} for n in x["places"]["names"]], [], None, None, x["places"]["letter"])       # names as OCR read them, never the label
        for i, r in columns.attach(got, columns.Sheet(None, s["rows"], []), p, design).items():
            t = x["places"]["is"][i]
            if t is not None:
                out[t] = (r.get("batch"), r.get("expiry"))
    return out


def exact(x: dict, got: dict[int, tuple]) -> int:
    return sum(bool(codes.batch(t["batch"])) and i in got and codes.batch(got[i][0]) == codes.batch(t["batch"]) for i, t in enumerate(x["printed"]))


def choice(pl: dict, replies: dict) -> tuple[str | None, dict]:
    some, n = [x for x in pl["items"] if x["part"] == "choose"], {}
    for d in columns.DESIGNS:
        got = [column_rows(x, d, replies) for x in some]
        if any(g is None for g in got):
            return None, {}
        n[d] = sum(exact(x, g) for x, g in zip(some, got))
    return ("name" if n["name"] > n["number"] else "number"), {**n, "of": sum(bool(codes.batch(t["batch"])) for x in some for t in x["printed"])}


def recorded(path: Path, pl: dict) -> dict:
    """(page, view) -> reply. Only replies to the pictures of the plan."""
    pixels = {(x["doc_id"], f"{d}:{k}"): s["pixels"] for x in pl["items"] for d, ss in x["sheets"].items() for k, s in enumerate(ss)}
    out = {}
    if path.exists():
        for line in path.open(encoding="utf-8"):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            k = d["doc_id"], d["view"]
            if not d.get("error") and pixels.get(k, d["pixels"]) == d["pixels"]:
                out[k] = d
    return out


# ---- asking --------------------------------------------------------------------------------------
class Stub:
    """Answers with the label, every ninth number with a wrong last character. For --dry only. NOT PATRAM."""
    identity = "SIMULATED"

    def __init__(self, pl):
        self.items, self.n = {x["doc_id"]: x for x in pl["items"]}, 0

    def run(self, rs: list[Request]) -> list[Completion]:
        out = []
        for r in rs:
            r.pixels()
            x, (ask, k) = self.items[r.meta["doc_id"]], r.meta["view"].split(":")
            some = range(len(x["printed"])) if ask == "page" else [x["places"]["is"][i] for i in x["sheets"][ask][int(k)]["rows"]]
            lines = []
            for n, i in enumerate(some, 1):
                t = x["printed"][i] if i is not None else {"product": None, "batch": None, "expiry": None}
                self.n += 1
                b = t["batch"] and (t["batch"][:-1] + "Q" if self.n % 9 == 0 else t["batch"])
                lines.append({"sno": n if ask != "name" else None, "product": t["product"] if ask != "number" else None, "batch": b, "expiry": t["expiry"]})
            text = json.dumps({"lines": lines})
            out.append(Completion(text, [Token(text, -0.1)], 1, 1, 0.0))
        return out


def run(dry: bool, minutes: float | None) -> int:
    if not PLAN.exists():
        sys.exit("no plan yet: --plan first")
    pl = json.loads(PLAN.read_text(encoding="utf-8"))
    if pl["prompts"] != ASK or pl["version"] != VERSION:
        sys.exit("the questions in this file are not those of the plan")
    if not dry:
        for k, v in {"PATRAM_BASE_URL": "http://localhost:8011/v1", "PATRAM_CONCURRENCY": "1", "PATRAM_TIMEOUT": "3600", "PATRAM_PRECISION": "8bit-cpu", "PATRAM_GPU": "none, 4 processor cores",
                     "PATRAM_REVISION": "02bef1fe7f87ee19288aacca852a7314567e3d96", "PATRAM_MODEL_NAME": "patram"}.items():
            os.environ.setdefault(k, v)
    path = Path(tempfile.mkdtemp()) / "dry.jsonl" if dry else TAPE
    tape = Replay(Stub(pl) if dry else make("openai"), path, "live", batch=1)
    if not dry and ("SIMULATED" in tape.identity or "8bit-cpu" not in tape.identity):
        sys.exit(f"REFUSED: the server would be recorded as {tape.identity}")
    t0, done = time.time(), 0
    for stage in ("choose", "confirm"):
        design = None
        if stage == "confirm":
            design, n = choice(pl, recorded(path, pl))
            if design is None:
                sys.exit("the replies for the choice are not complete. The same command goes on from here")
            print(f"the choice is made: {design} {n}", flush=True)
        todo = questions(pl, design)
        print(f"{stage}: {len(todo)} questions, model {tape.identity}, replies go to {path}", flush=True)
        for n, q in enumerate(todo, 1):
            if minutes and time.time() - t0 > 60 * minutes:
                print(f"time is over before question {n}. The same command goes on from here")
                tape.close()
                return 0
            r = request(q)
            if tape.has(r):
                continue
            img = r.pixels()
            if q["pixels"] and cp.finger(img) != q["pixels"]:
                sys.exit(f"{q['doc_id']} {q['ask']}: this is not the picture of the plan. Nothing was asked")
            r.image = img
            c = tape.run([r])[0]
            if c.error:
                print(f"{q['doc_id']} {q['ask']}: {c.error[:200]}\nstopped. The same command goes on from here", flush=True)
                tape.close()
                return 1
            done += 1
            if not dry:
                print(f"{stage} {n}/{len(todo)} {q['doc_id']} {q['ask']} {c.seconds:.0f} s, {(time.time() - t0) / 60:.0f} min", flush=True)
    tape.close()
    print(f"asked now: {done}. Replies in {path}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--minutes", type=float, help="begin no further question after this time")
    a = ap.parse_args()
    if a.plan:
        if TAPE.exists():
            sys.exit("REFUSED: replies are recorded. The plan stays as it is")
        pl = plan()
        first, then = questions(pl, None), {d: questions(pl, d) for d in columns.DESIGNS}
        lines = {x["doc_id"]: len(x["printed"]) for x in pl["items"]}
        need = lambda qs: sum(0.017 * (q["tokens"] + 250) + 0.17 * lines[q["doc_id"]] * (60 if q["ask"] == "page" else 27) for q in qs) / 60                     # noqa: E731
        pl["questions"] = {d: len(first) + len(q) for d, q in then.items()}
        pl["minutes_expected"] = {d: round(need(first) + need(q)) for d, q in then.items()}
        cp.save(PLAN, pl)
        print(pl["questions"], pl["minutes_expected"], "pages without a batch column:", [x["doc_id"] for x in pl["items"] if not x["places"]])
        return 0
    return run(a.dry, a.minutes)


if __name__ == "__main__":
    sys.exit(main())
