#!/usr/bin/env python3
"""The cases of the Evidence Lab (app/lab): which bills are shown is decided by written rules, not by hand.

  python scripts/draw_development.py && python scripts/make_lab.py            writes app/lab/{cases,readings}.json and app/samples/lab/*.jpg. No model is called
  python scripts/make_lab.py --check                                          chooses again and compares. Nothing is written
  python scripts/make_lab.py --read-two                                       with a Patram server: reads the picture with two bills again, one page

Pictures: the 60 invented development pages of V3, which had been seen before; one sheet of the robustness test with a drawn blur; the invented cash memo of the app; and two development pages in one
picture. Readings: what Patram 1.5 and plain OCR answered for the picture, from the recordings of those runs. A picture is kept here as JPG to save room, so a recording that knows its picture by its
points cannot answer for it any more: app/lab/readings.json therefore keeps the reading in the form of the app's own store, and cases.json keeps the SHA-256 of the picture that was read.
The list is invented too: the batches of every other development page, and the batch of the case. "matching" says how many development lines or pages fit the rule, so that a case is not taken for a rate.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "app"), str(ROOT / "scripts"), str(ROOT / "scripts/v3")]

from PIL import Image                                                           # noqa: E402

import lab                                                                      # noqa: E402
import server                                                                   # noqa: E402
import simple_page as v                                                         # noqa: E402
from aushank import mock, page, witness                                         # noqa: E402
from aushank.backends import Replay                                             # noqa: E402
from aushank.reader import Doc, Reader                                          # noqa: E402
from aushank.schema import BillReading                                          # noqa: E402

DEV, OUT, PICTURES = ROOT / "v3data/challenge-development", ROOT / "app/lab", ROOT / "app/samples/lab"
WIDE, READERS, TESTS = 1700, "What the readers missed", "Challenge"
ANSWER = "The page asks a person to look or to count."


def recorded(tape: Path, dataset: str, name: str, picture: Path) -> dict:
    """The recorded reading of one picture, in the form of the app's store, and what is known about the run."""
    box = Replay(None, tape, "replay")
    r = Reader(box, v.simple.config())
    b = r.read([Doc(name, picture, dataset)])[0].only("fo")
    first = r.last_replies[0]
    if n := v.guard.unread_rows(first.get("f")):
        b.warnings.append(f"f: {n} rows of the reply could not be read")
    mine = [d for d in box.store.values() if d["doc_id"] == name and d["dataset"] == dataset and d["view"] == "f"]
    return {"reading": {**b.to_json(), "rows": v.rows_json(v.guard.left_out(b, first))}, "model": mine[0]["model"] if mine else None, "read_on": (mine[0].get("at") or "")[:10] or None if mine else None}


def jpg(img: Image.Image) -> tuple[bytes, float]:
    img, k = img.convert("RGB"), min(1.0, WIDE / img.width)
    if k < 1:
        img = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
    f = io.BytesIO()
    img.save(f, "JPEG", quality=84, optimize=True)
    return f.getvalue(), k


def around(quad, k: float, size, more: int = 10) -> list[int]:
    """The box around the four corners that the generator wrote down, in points of the picture that is served."""
    xs, ys = [p[0] * k for p in quad], [p[1] * k for p in quad]
    return [max(0, round(min(xs) - more)), max(0, round(min(ys) - more)), min(round(size[0] * k), round(max(xs) + more)), min(round(size[1] * k), round(max(ys) + more))]


class Choice:
    def __init__(self):
        self.pages = [json.loads(x) for x in (DEV / "manifest.jsonl").read_text(encoding="utf-8").splitlines()]
        self.app = server.App("openai", True)
        self.got = {r["doc_id"]: recorded(ROOT / "v3data/recordings/challenge-development.jsonl", "challenge-development", r["doc_id"], DEV / r["image"]) for r in self.pages}
        self.lines, self.used, self.cases, self.readings, self.files = [], set(), [], {}, {}
        for r in self.pages:
            d = self.got[r["doc_id"]]["reading"]
            b = BillReading.from_json({k: x for k, x in d.items() if k != "rows"})
            seen = [x for x in r["truth"]["lines"] if x["visible"]]
            pair = mock.pairs(mock.truth_lines({"lines": seen}), mock.shown_lines(b.lines, "fo"))
            for i, x in enumerate(seen):
                at = pair.get(i)
                views = b.lines[at].views if at is not None else {}
                f, o = (views[w].get("batch") if w in views else None for w in "fo")
                self.lines.append({"page": r, "truth": x, "line": at, "f": f, "o": o, "f_right": lab.same(f, x["batch"]), "o_right": lab.same(o, x["batch"])})

    def others(self, *pages) -> list:
        return [[x["batch"], x["expiry"] or "", x["product"]] for r in self.pages if r["doc_id"] not in pages for x in r["truth"]["lines"]]

    def status(self, z: dict) -> str | None:
        """What the app answers for this line when its own printed batch stands on the invented list."""
        d, x = self.got[z["page"]["doc_id"]]["reading"], z["truth"]
        b = BillReading.from_json({k: y for k, y in d.items() if k != "rows"})
        p = lab.rules(self.app, b, d["rows"], lab.entries([[x["batch"], x["expiry"] or "", x["product"]], *self.others(z["page"]["doc_id"])]))
        return None if z["line"] is None else p["lines"][z["line"]]["status"]

    def add(self, ident: str, part: str, title: str, question: str, rule: str, matching: str, expected: str, want: list, limitation: str, z: dict | None = None, **more) -> None:
        case = {"id": ident, "part": part, "group": READERS if part == "examples" else TESTS, "title": title, "question": question, "image": f"/lab/{ident}.jpg", "rule": rule, "matching": matching, "expected": expected, "want": want,
                "limitation": limitation, "listed": [], "printed": None, "line": None, "crop": None}
        if z:
            r, x = z["page"], z["truth"]
            img, g = Image.open(DEV / r["image"]), self.got[r["doc_id"]]
            raw, k = jpg(img)
            self.files[f"{ident}.jpg"] = raw
            self.readings[ident] = g["reading"]
            case |= {"printed": {k_: x[k_] for k_ in ("product", "batch", "expiry")}, "line": z["line"], "crop": around(x["quad"], k, img.size), "listed": [[x["batch"], x["expiry"] or "", x["product"]]], "model": g["model"], "read_on": g["read_on"],
                     "lines_printed": sum(y["visible"] for y in r["truth"]["lines"]), "source": {"page": r["doc_id"], "kind": r["recipe"], "pixels_sha256": r["pixels"], "legible": x["legible"]}}
        self.cases.append({**case, **more})


def choose() -> Choice:
    c = Choice()
    L = c.lines

    def first(fits):
        """The first line that fits, on a page that no case before it has taken."""
        hits = [z for z in L if fits(z)]
        z = next(z for z in hits if z["page"]["doc_id"] not in c.used)
        c.used.add(z["page"]["doc_id"])
        return z, f"{len(hits)} of {len(L)} printed lines on the 60 development pages"
    both = lambda z: z["f"] and z["o"]                                                            # noqa: E731
    z, n = first(lambda z: both(z) and z["f_right"] and not z["o_right"])
    c.add("patram-right", "examples", "Patram is right, plain OCR is wrong", "Look at the batch number: which reader joined it with the word beside it?",
          "The first line on which both readers gave a number and only that of Patram is the printed one.", n, "The line is pointed at, because one reader gives the listed number.", ["stop", "check"], "With plain OCR alone, a search for the exact number finds nothing here.", z)
    z, n = first(lambda z: both(z) and z["o_right"] and not z["f_right"])
    c.add("ocr-right", "examples", "Plain OCR is right, Patram is wrong", "Compare the characters one by one: 0 and O, 1 and I.",
          "The first line on a page not used above on which both readers gave a number and only that of plain OCR is the printed one.", n, "The line is pointed at, because one reader gives the listed number.", ["stop", "check"], "With Patram alone, a search for the exact number finds nothing here.", z)
    z, n = first(lambda z: both(z) and not z["o_right"] and not z["f_right"] and z["truth"]["legible"] == "yes")
    c.add("both-wrong", "examples", "Both readers are wrong, and the line is still pointed at", "Neither number is the printed one. What makes the app ask?",
          "The first line that a person can read, on a page not used above, on which both readers gave a number and neither is the printed one.", n, "The line is pointed at: a listed number is close to what was read.", ["stop", "check"],
          "Both exact searches miss this batch. The rule finds it only because the numbers are close and the month agrees.", z)
    z, n = first(lambda z: z["line"] is None)
    c.add("line-lost", "examples", "Neither reader has the line", "One printed line is on no list of what was read. How does the app notice?",
          "The first printed line that neither reader gave, on a page not used above.", n, "The page asks a person to count the printed lines.", ["line_missing_asked"], "The app does not know which line is missing, nor what stands in it. It knows only that rows and sums do not agree.", z)
    missed = [z for z in L if not z["f_right"] and not z["o_right"] and z["line"] is not None and c.status(z) == "no_match"]
    z = missed[0]
    c.used.add(z["page"]["doc_id"])
    c.add("missed", "examples", "A miss of Aushank", "The printed batch is on the list, and the app does not point at the line.",
          "The first line whose printed batch is on the invented list and that the app answers with NO MATCH.", f"{len(missed)} of {len(L)} printed lines on the 60 development pages", "The line is pointed at.", ["stop", "check"],
          "Here the app fails. A fold hides part of the number, both readers gave a wrong one, and nothing on the list is near enough. In the registered main test 26 of 3,354 listed batches were missed (results/v3/eligible.json).", z, known_miss=True)

    fam = lambda z, name: z["page"]["recipe"].startswith(name)                                    # noqa: E731
    z, n = first(lambda z: fam(z, "clean:"))
    c.add("clean", "challenge", "A clean bill", "Nothing disturbs the print.", "The first line of the first development page of the kind \"clean\".", f"{len({z['page']['doc_id'] for z in L if fam(z, 'clean:')})} of 60 development pages are of this kind", "STOP SALE.", ["stop"],
          "A clean drawn page is the easiest case. It says nothing about photos from a shop.", z)
    z, n = first(lambda z: fam(z, "hard_codes:lookalike") and both(z) and lab.codes.batch(z["f"]) != lab.codes.batch(z["o"]))
    c.add("look-alike", "challenge", "Characters that look alike", "O or 0, I or 1: the readers do not agree.", "The first line of the kind \"look-alike characters\" on which the two readers gave different numbers.",
          f"{len([1 for z in L if fam(z, 'hard_codes:lookalike') and both(z) and lab.codes.batch(z['f']) != lab.codes.batch(z['o'])])} of {len([1 for z in L if fam(z, 'hard_codes:lookalike')])} lines of this kind", "CHECK BY EYE.", ["check"],
          "When both readers make the same mistake, nothing tells the app that a character is doubtful.", z)
    z, n = first(lambda z: z["line"] is not None and z["o"] and not z["f"])
    c.add("no-row", "challenge", "Patram gives no number for a printed line", "One reader is silent on a line that can be read.", "The first line that a page has, plain OCR gave with a number, and Patram without one, on a page not used above.", f"{len([1 for z in L if z['line'] is not None and z['o'] and not z['f']])} of {len(L)} printed lines on the 60 development pages",
          "The line is pointed at from the second reading.", ["stop", "check"], "Had plain OCR failed as well, only the count of lines could have shown it.", z)
    blurred(c)
    memo(c)
    two(c)
    c.cases.append({"id": "new-list", "part": "challenge", "group": TESTS, "title": "A new list arrives", "question": "Which bill of the past holds a batch that failed today?", "image": "/samples/carbon.jpg", "rule": "The three sample bills carbon, photo and folded. The added batch is the first on the first bill that both readers gave alike and that is on no official list.",
                    "matching": "one played sequence", "expected": "The stored bill is found without reading it again. The bill with an open question stays open.", "want": [], "limitation": "A stored reading that is wrong stays wrong. The new list is compared with what was read, not with the paper.", "go": "newlist"})
    c.others_ = c.others(*sorted(c.used))
    return c


def blurred(c: Choice) -> None:
    """One picture of the robustness test (docs/v3/ROBUST_PROTOCOL.md), drawn again from its seed and compared with its fingerprint."""
    from v3 import camera, challenge
    rows = json.loads((ROOT / "v3data/robust/seals.json").read_text(encoding="utf-8"))
    for k in range(24):
        sheet, truth = challenge.sheet(k)
        lines = [x for x in truth["lines"] if x["visible"]]
        if len(lines) >= 4:
            break
    f = io.BytesIO()
    img = camera.take(sheet, "blur", "strong", rows["seed"] + k)
    img.save(f, "JPEG", quality=95)
    seal = next(r for r in rows["rows"] if r["doc_id"] == f"r{k + 1:02d}-blur-strong")
    if hashlib.sha256(f.getvalue()).hexdigest() != seal["file"]:
        raise SystemExit("the blurred picture came out different here: other versions of Pillow, numpy or OpenCV")
    tmp = OUT.parent / "lab-tmp.jpg"
    tmp.write_bytes(f.getvalue())
    try:
        g = recorded(ROOT / "v3data/recordings/v3-robust.jsonl", "v3-robust", seal["doc_id"], tmp)
    finally:
        tmp.unlink()
    b = BillReading.from_json({k_: y for k_, y in g["reading"].items() if k_ != "rows"})
    pair = mock.pairs(mock.truth_lines({"lines": lines}), mock.shown_lines(b.lines, "fo"))
    x = lines[0]
    c.files["blurred.jpg"], c.readings["blurred"] = jpg(img)[0], g["reading"]
    c.add("blurred", "challenge", "A badly blurred photo", "Can the numbers still be read? Can you read them?", "The first sheet of the robustness test with at least four lines, at the strongest drawn blur; its first line.", "24 of 312 pictures of that test have this blur (docs/v3/ROBUST_PROTOCOL.md)" if len(rows["rows"]) == 312 else f"24 of {len(rows['rows'])} drawn pictures of that test have this blur",
          "The line is pointed at, or the page asks for a count.", ["stop", "check", "line_missing_asked"], "This is a second miss of Aushank: both readers gave wrong numbers, and neither is near enough to the listed one. On bad pictures the app misses far more: 127 of 1,539 listed batches in that test (results/v3/robust.json). The place of the line on the bent picture is not known, so none is shown.",
          printed={k_: x[k_] for k_ in ("product", "batch", "expiry")}, line=pair.get(0), listed=[[x["batch"], x["expiry"] or "", x["product"]]], model=g["model"], read_on=g["read_on"], lines_printed=len(lines),
          source={"page": seal["doc_id"], "kind": "blur, strong", "file_sha256": seal["file"], "legible": x["legible"]})


def memo(c: Choice) -> None:
    f = ROOT / "app/samples/memo.jpg"
    g = recorded(ROOT / "app/samples/recordings.jsonl", "sample", "memo", f)
    if v.guard.no_batch_column(witness.words(page.straighten(page.load(str(f)))[0])):
        g["reading"]["warnings"].append(v.guard.NO_COLUMN)
    c.files["no-batch-column.jpg"], c.readings["no-batch-column"] = jpg(Image.open(f))[0], g["reading"]
    c.add("no-batch-column", "challenge", "A bill without batch numbers", "The bill prints no batch. What must the app not say?", "The sample bill of the app that prints no batch numbers.", "one sample bill", "No line is cleared: the page cannot be checked, or asks.", ["cannot_check", "asks", "check"],
          "Here the app asks because plain OCR saw no line of the table. Without a printed batch only the pack can tell. Among 28 invoices without that column the heading rule asked on 22 (product/two_tables.json).", model=g["model"], read_on=g["read_on"], source={"page": "app/samples/memo.jpg", "kind": "cash memo", "file_sha256": hashlib.sha256(f.read_bytes()).hexdigest()})


def two(c: Choice) -> None:
    """Read once by Patram on 28 December for this page; the picture on the disk is the one that was read."""
    f, kept = PICTURES / "two_bills.jpg", OUT / "two_bills_read.json"
    d = json.loads(kept.read_text(encoding="utf-8"))
    if hashlib.sha256(f.read_bytes()).hexdigest() != d["file_sha256"]:
        raise SystemExit("app/samples/lab/two_bills.jpg is not the picture that was read")
    c.files["two_bills.jpg"], c.readings["two-bills"] = f.read_bytes(), d["reading"]
    c.add("two-bills", "challenge", "Two bills in one photo", "Two bills lie side by side. Does the app take them for one?", "The first two development pages of the kind \"clean\", side by side in one picture.", "15 first and 15 other pairs were tried for the rule (product/two_tables.json)", ANSWER, ["asks", "cannot_check"],
          f"The readers are asked for one table. This time {len(d['reading']['lines'])} lines came back for {d['printed']} printed ones; when the same two pages were read before, 5 did (results/external/two_bills_live.json). On the first bill the name of the maker stands in front of all 8 batch numbers. So the app asks when it sees two headings (44 of 45 new pairs, product/two_tables.json), and cannot say which lines are missing.", image="/lab/two_bills.jpg", model=d["model"], read_on=d["read_on"], lines_printed=d["printed"],
          source={"page": " + ".join(d["pages"]), "kind": "side by side", "file_sha256": d["file_sha256"]})


def read_two() -> int:
    """Draws the picture of two bills and has it read once by the connected Patram, through the same steps as a photo in the app. The only thing here that calls a model."""
    import time

    import two_tables
    rows = [r for r in map(json.loads, (DEV / "manifest.jsonl").read_text(encoding="utf-8").splitlines()) if r["recipe"].startswith("clean")][:2]
    f = PICTURES / "two_bills.jpg"
    OUT.mkdir(exist_ok=True)
    PICTURES.mkdir(exist_ok=True)
    f.write_bytes(jpg(two_tables.beside(*(Image.open(DEV / r["image"]).convert("RGB") for r in rows), False))[0])
    t = time.time()
    b, left, model = lab.fresh_reading(server.App("openai", False), f)
    d = {"what": "Two invented development bills in one picture, read once by Patram and plain OCR", "pages": [r["doc_id"] for r in rows], "printed": sum(x["visible"] for r in rows for x in r["truth"]["lines"]), "file_sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
         "model": model, "read_on": time.strftime("%Y-%m-%d"), "seconds": round(time.time() - t), "reading": {**b.only("fo").to_json(), "rows": left}}
    (OUT / "two_bills_read.json").write_text(json.dumps(d, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    print(f"{d['printed']} printed, {len(d['reading']['lines'])} read, {d['seconds']} s, {b.warnings}, {model}")
    return 0


def new_list(c: Choice) -> dict:
    """The batch that list B adds: the first on the first bill that both readers gave alike, and that no official list has."""
    g = recorded(ROOT / "app/samples/recordings.jsonl", "sample", "carbon", ROOT / "app/samples/carbon.jpg")["reading"]
    held = set(c.app.reg.codes)
    for x in g["lines"]:
        f, o = (x["views"].get(w, {"cells": {}})["cells"] for w in "fo")
        a, b = ((y.get("batch") or {}).get("value") for y in (f, o))
        if lab.same(a, b) and lab.codes.batch(a) not in held:
            return {"bills": ["carbon", "photo", "folded"], "added": [a, lab.codes.expiry((f.get("expiry") or {}).get("value")) or "", (f.get("product") or {}).get("value") or "a medicine"]}
    raise SystemExit("no such line")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--read-two", action="store_true", help="read the picture with two bills again, with the Patram server at PATRAM_BASE_URL")
    a = ap.parse_args()
    if not (DEV / "images").exists() or not list((DEV / "images").glob("*.png")):
        sys.exit("The development pictures are not here: python scripts/draw_development.py")
    if a.read_two:
        return read_two()
    c = choose()
    texts = {"cases.json": {"what": __doc__.splitlines()[0], "about": __doc__, "guard": v.guard.VERSION, "list_name": "Invented list of failed batches", "cases": c.cases, "others": c.others_, "new_list": new_list(c)}, "readings.json": c.readings}
    texts = {k: json.dumps(x, ensure_ascii=False, indent=1 if k == "cases.json" else None) + "\n" for k, x in texts.items()}
    if a.check:
        bad = [k for k, x in texts.items() if (OUT / k).read_text(encoding="utf-8") != x] + [k for k, x in c.files.items() if (PICTURES / k).read_bytes() != x]
        print("DIFFERENT: " + ", ".join(bad) if bad else f"the same: {len(c.cases)} cases, {len(c.files)} pictures")
        return bool(bad)
    OUT.mkdir(exist_ok=True)
    PICTURES.mkdir(exist_ok=True)
    for k, x in texts.items():
        (OUT / k).write_text(x, encoding="utf-8", newline="\n")
    for k, x in c.files.items():
        (PICTURES / k).write_bytes(x)
    print(f"{len(c.cases)} cases, {sum(map(len, c.files.values())) / 1e6:.1f} MB of pictures")
    for x in c.cases:
        if x.get("go") != "newlist":
            r = lab.run(c.app, x["id"])
            print(f"{x['id']:16s} {str((x.get('source') or {}).get('page')):18s} {r['result']:18s} holds {r['holds']}  {r['line']['patram']['batch']} | {r['line']['ocr']['batch']} | printed {(x['printed'] or {}).get('batch')}  {r['observed'][:110]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
