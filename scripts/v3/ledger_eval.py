#!/usr/bin/env python3
"""Does the evidence ledger (v3/ledger.py) beat 'arithmetic, or Patram and OCR have the same number of rows'? Exploratory, development data only.

  python scripts/v3/ledger_eval.py ink   synthetic:calibration     needs the masked pictures; writes results/v3/ledger_ink.json
  python scripts/v3/ledger_eval.py score synthetic:calibration     no pictures; writes results/v3/ledger_eval.json
  the same with challenge:development           the pages of v3data/challenge-development whose replies are there, on one look
  python scripts/v3/ledger_eval.py bands                            rows of ink on the development challenge pages against their true corners
Only invented pages. Rules and constants were chosen on synthetic:calibration; synthetic:test (the 100 pages of V1, seen) was run afterwards. The hash of v3/ledger.py is
kept beside each set. Real bills are refused here until the organisers have said whether masked ones may be used.

The route is the one that the app takes (one look, or all looks).

Rules
  v1               complete.assess proves it (sum, item count)
  same_count       Patram's page look and OCR gave the same number of rows
  v1_or_same       either of them. The strongest simple rule
  counts3_or_v1    the same, but the rows of ink must agree as well: Patram = OCR = ink. A count, no ledger. Shows what claiming adds to counting
  ledger           the ledger alone: its proof never uses arithmetic
  ledger_or_v1     either proof is enough, a contradiction is ignored
  v3               v3/ledger.py: either proof is enough and none may speak against it
A rule that is no ledger can only say: count this page. The ledger says which places to look at, or to count the page.

Errors. Real replies are changed, put together again by the frozen reader and judged again. One at a time, for each printed row of each page with two rows or more:
  patram_skips               the row is missing in every look of Patram. OCR still has it, so the merged reading shows it
  both_skip                  and in OCR
  both_skip_free             and the row costs nothing: the printed total is the sum of the others. Pages that the sum proves
  both_skip_ink_lost         both skip it and the detector of rows does not see it either (nothing in the step beside the table)
  both_skip_free_ink_lost    the same for a row that costs nothing
  patram_repeats             the row stands twice in Patram's page look
  patram_invents             a row of another bill stands behind it in Patram's page look
  skip_and_invent            Patram skips the row and gives a row of another bill instead; OCR skips it too
  skip_and_repeat            Patram skips the row and gives its neighbour twice; OCR skips it too
  patram_merges, both_merge  the row and the next one are one line (names joined, number of the first, amount of the second), in Patram or in both
  faint_50, faint_30, faint_15   both skip it, and the picture shows the row at that part of its contrast (first, last and one other row of each page)
silent = the page is called complete although a printed row stands in no line, or a line that nobody printed is shown without a mark. The rest is caught.
pointed = of the caught ones, those where a place to look at holds the row, or names the line.
"""
from __future__ import annotations

import copy
import hashlib
import json
import sys
from collections import Counter, defaultdict
from dataclasses import asdict, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT, ROOT / "scripts/rigour", ROOT / "src"):
    sys.path.insert(0, str(p))

import numpy as np                                                         # noqa: E402
from scipy.stats import beta                                               # noqa: E402

from safety_common import SETS, app_matcher, docs_of                       # noqa: E402
from safety_states import exact                                            # noqa: E402
from aushank import codes, complete, mock, parse                           # noqa: E402
from aushank.backends import Replay                                        # noqa: E402
from aushank.methods import FIRST, near, unsure                            # noqa: E402
from aushank.reader import Config, Doc, Reader, _same_row                                  # noqa: E402
from aushank.schema import BASELINE_VIEWS, Cell, Completion, ReadLine      # noqa: E402
from v3 import ledger as v3                                                # noqa: E402

OUT = ROOT / "results/v3"
RULES = ("v1", "same_count", "v1_or_same", "counts3_or_v1", "ledger", "ledger_or_v1", "v3")
FAINT = (50, 30, 15)
CHALLENGE = "challenge:development"
ALLOWED = ("synthetic:calibration", "synthetic:test", CHALLENGE)          # compliant data only


# ---- replies that were changed, for the frozen reader ----------------------------------------------
class Rows(Completion):
    """Rows of one reply, already taken apart, so that one can be left out, doubled or added."""


_lines, _witness, _lost = parse.lines, parse.witness_lines, parse.lost_rows
parse.lines = lambda c, view: (list(c.rows), []) if isinstance(c, Rows) else _lines(c, view)                       # in this process only
parse.witness_lines = lambda c: list(c.rows) if isinstance(c, Rows) else _witness(c)
parse.lost_rows = lambda c: c.lost if isinstance(c, Rows) else _lost(c)


def rows(rs, lost=0) -> Rows:
    c = Rows("")
    c.rows, c.lost = rs, lost
    return c


class Bill:
    """One page of a set: its recorded replies, taken apart, and the reading that the frozen reader makes of them."""

    def __init__(self, d, b, r, pg, reader, m):
        self.d, self.pg, self.reader, self.m, self.full = d, pg, reader, m, b
        self.rest = {k: v for k, v in r.items() if k in ("totals", "where")}
        self.looks = {k: _lines(c, k)[0] for k, c in r.items() if k == "f" or (k[0] == "s" and k[1:].isdigit())}
        self.lost, self.ocr = _lost(r["f"]), _witness(r["o"])
        self.one = m is None                                       # only the page look was recorded
        self.close = not self.one and bool(near(m, b).any())
        self.truth = mock.truth_lines(d.truth)
        self.spelled = {}
        first = self.make(self.looks, self.ocr)
        for ln, was in zip(first.lines, b.lines):
            for k, v in was.views.items():
                if k[0] == "p":
                    for x in ln.views.values():
                        self.spelled.setdefault(id(x), (k, v))
        self.b = self.make(self.looks, self.ocr)
        shown = mock.shown_lines(self.b.lines, "fspo")
        self.at = mock.pairs(self.truth, shown)
        if len(self.at) < len(self.truth):                         # a row without a legible number: by its name, as the frozen rows_check does
            free = [j for j in range(len(shown)) if j not in self.at.values()]
            for i, t in enumerate(self.truth):
                j = next((j for j in free if i not in self.at and codes.product_overlap(t.get("product"), shown[j].get("product")) >= 0.5), None)
                if j is not None:
                    self.at[i] = j
                    free.remove(j)

    def make(self, looks, ocr, **change):
        """The frozen merge on these rows, spelled numbers put back where their line still stands."""
        b = self.reader._merge(self.pg, {**self.rest, **{k: rows(v, self.lost if k == "f" else 0) for k, v in looks.items()}, "o": rows(ocr)})
        for ln in b.lines:
            got = next((self.spelled[id(v)] for v in ln.views.values() if id(v) in self.spelled), None)
            if got:
                ln.views[got[0]] = got[1]
        self.reader._drop_ghosts(b)
        return replace(b, **change)

    def route(self, b):
        return b.only("fspo" if not self.one and (self.close or unsure(b)) else FIRST)


def challenge():
    """The development challenge pages whose replies are complete. One look of Patram (8 bits, processor), OCR, totals; no strips. A batch number is legible or not as the truth says."""
    base, tape = ROOT / "v3data/challenge-development", ROOT / "v3data/recordings/challenge-development.jsonl"
    views = defaultdict(set)
    for line in tape.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue                                               # the runner is writing this line
        views[r["doc_id"]].add(r["view"])
    docs = []
    for line in (base / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if views[r["doc_id"]] >= {"f", "o", "totals", "where"}:
            t = {**r["truth"], "lines": [{**x, "batch": x["batch"] if x["legible"] == "yes" else None} for x in r["truth"]["lines"]]}
            docs.append(Doc(r["doc_id"], base / r["image"], "challenge-development", "bill", t))
    cfg = replace(Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))), ask_where=True)
    reader = Reader(Replay(None, tape, "replay"), cfg)
    got = reader.read(docs, lambda b: False)
    return [Bill(d, b, r, pg, reader, None) for d, b, r, pg in zip(docs, got, reader.last_replies, reader.last_pages)], got


def load(key):
    if key == CHALLENGE:
        return challenge()
    name, split = SETS[key]
    cfg = Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8")), ask_doubt=True, ask_raw=True)
    docs = [d for d in docs_of(key) if d.truth["lines"]]
    reader = Reader(Replay(None, ROOT / "results/recordings" / f"{name}-{split.replace('+', '-')}.jsonl", "replay"), cfg)
    got, m = reader.read(docs), app_matcher(key)
    return [Bill(d, b, r, pg, reader, m) for d, b, r, pg in zip(docs, got, reader.last_replies, reader.last_pages)], got


# ---- pictures --------------------------------------------------------------------------------------
def picture(b: Bill, r: dict):
    """The straightened page, pixel for pixel in the frame of the recording: the matrix that was recorded is used where this computer would straighten a little differently."""
    import cv2
    from PIL import Image
    from aushank import page
    raw = page.load(b.d.source)
    img, _ = page.straighten(raw)
    g = parse.json_object(r["geom"].text) if "geom" in r and r["geom"].text else {}
    if g and list(img.size) != list(g["size"]):
        px = np.asarray(raw)
        edge = [int(v) for v in np.median(px[:, [0, -1]].reshape(-1, 3), axis=0)]
        return Image.fromarray(cv2.warpPerspective(px, np.array(g["matrix"]), tuple(g["size"]), flags=cv2.INTER_CUBIC, borderValue=edge)), True
    return img, False


def fade(img, band, part):
    """The same page with one row of print at a part of its contrast."""
    import cv2
    from PIL import Image
    px = np.asarray(img).astype(np.float32)
    a, z = max(0, band[0] - 3), min(img.height, band[1] + 3)
    m = max(0, a - 40), min(img.height, z + 40)
    area = np.asarray(img)[m[0]:m[1]]
    paper = np.stack([cv2.medianBlur(cv2.dilate(area[..., k].copy(), np.ones((9, 9), np.uint8)), 31) for k in range(3)], 2).astype(np.float32)[a - m[0]:z - m[0]]
    px[a:z] = paper + (px[a:z] - paper) * part / 100
    return Image.fromarray(np.clip(px, 0, 255).astype(np.uint8))


def place(r):
    o = parse.json_object(r["o"].text) if r["o"].text else {}
    g = parse.json_object(r["geom"].text) if "geom" in r and r["geom"].text else {}
    return o.get("head") or g.get("head"), next((x["span"] for x in o.get("lines") or [] if x.get("span")), None)


def ink(keys):
    f = OUT / "ledger_ink.json"
    out = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    for key in keys:
        bills, _ = load(key)
        out[key] = {}
        for b, r in zip(bills, bills[0].reader.last_replies):
            img, warped = picture(b, r)
            head, span = place(r)
            k = v3.look(img, head, span)
            x = out[key][b.d.doc_id] = {"ink": asdict(k), "recorded_matrix_used": warped, "faint": {}}
            if len(b.truth) < 2 or not k.rows:
                continue
            ground, shown = v3.claims(k, b.b.lines)
            band = {i: ground[shown[j].row].band for i, j in b.at.items() if shown[j].row is not None}
            if not band:
                continue
            ends = {min(band), max(band)}
            others = [i for i in sorted(band) if i not in ends]
            pick = sorted(ends) + ([others[int(hashlib.sha256(b.d.doc_id.encode()).hexdigest(), 16) % len(others)]] if others else [])
            for i in pick:
                x["faint"][str(i)] = {str(c): asdict(v3.look(fade(img, band[i], c), head, span)) for c in FAINT}
        n = [len(x["ink"]["rows"]) for x in out[key].values()]
        print(key, len(n), "pages; as many rows of ink as printed rows on", sum(a == len(b.truth) for a, b in zip(n, bills)), "; other:", {b.d.doc_id: (a, len(b.truth)) for a, b in zip(n, bills) if a != len(b.truth)})
        OUT.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(out), encoding="utf-8")


def bands(_keys):
    """Development challenge pages (v3data/challenge-development, made for V3): the rows of ink against the true corners of every printed row. No reading is needed.
    The place of the headings and of the batch column comes from the truth ("true") and from plain OCR of the page ("ocr"), as in the app."""
    from aushank import page, witness
    base = ROOT / "v3data/challenge-development"
    pages, fam = [], {h: defaultdict(Counter) for h in ("true", "ocr")}
    for line in (base / "manifest.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        t = r["truth"]
        img, m = page.straighten(page.load(base / r["image"]))
        at = lambda quad: [page.move(m, *p) for p in quad]                                                         # noqa: E731
        ys = lambda quad: (min(p[1] for p in at(quad)), max(p[1] for p in at(quad)))                                # noqa: E731
        true = [ys(x["quad"]) for x in t["lines"]]
        more = [ys(x["quad"]) for x in t["more_ink"]] + [ys(x["quad"]) for x in t.get("tax_rows", []) if isinstance(x, dict) and "quad" in x]
        xs = [p[0] for x in t["lines"] for p in at(x["batch_quad"])]
        lines, head = witness.read(img)
        out = {"doc_id": r["doc_id"], "family": t["family"], "variant": t["variant"], "size": list(img.size), "true_rows": true, "true_head": ys(t["head_quad"]) if len(t["head_quad"]) == 4 else [min(p[1] for p in at(t["head_quad"])), max(p[1] for p in at(t["head_quad"]))],
               "ocr_head": head, "ocr_lines": [x.band for x in lines], "lines": [{k: x[k] for k in ("free", "legible", "visible", "target")} | {"ink": x["ink"]["row"]} for x in t["lines"]]}
        for how, h, span in (("true", out["true_head"], (min(xs), max(xs))), ("ocr", head, next((x.span for x in lines if x.span), None))):
            k = v3.look(img, h, span)
            c, what = fam[how][t["family"]], []
            c["pages"] += 1
            mids = [sum(q) / 2 for q in true]
            holds = [[i for i, y in enumerate(mids) if a <= y <= b] for a, b in k.rows]
            near_ = lambda i: [q for q, (a, b) in enumerate(k.rows) if a <= mids[i] <= b or true[i][0] <= (a + b) / 2 <= true[i][1]]   # noqa: E731
            rooms = v3._rooms(k, [v3.RowOfInk(q) for q in k.rows]) if k.rows else []
            for i, x in enumerate(t["lines"]):
                got = near_(i)
                w = "missed" if not got else "split" if len(got) > 1 else "merged" if len(holds[got[0]]) > 1 else "found"
                flag = w == "missed" and any(min(z, true[i][1]) - max(a, true[i][0]) >= 0.5 * (true[i][1] - true[i][0]) for a, z in rooms + k.beside)
                c["rows"] += 1
                c[w] += 1
                c["missed_but_the_place_is_open"] += flag
                if x["free"]:
                    c["free_rows"] += 1
                    c["free_" + w] += 1
                    c["free_missed_but_the_place_is_open"] += flag
                if w != "found":
                    what.append({"row": i + 1, "of": len(mids), "what": w, "open": flag, "free": x["free"], "visible": x["visible"], "ink": x["ink"]["row"]})
            used = {q for i in range(len(mids)) for q in near_(i)}
            extra = [k.rows[q] for q in range(len(k.rows)) if q not in used]
            c["bands_without_a_row"] += len(extra)
            c["of_these_the_second_row_of_a_long_name"] += sum(any(a <= sum(q) / 2 <= b or q[0] <= (a + b) / 2 <= q[1] for q in more) for a, b in extra)
            c["pages_with_as_many_bands_as_rows"] += len(k.rows) == len(mids)
            c["open_places_where_no_row_was_missed"] += sum(not any(min(z, q[1]) - max(a, q[0]) >= 0.5 * (q[1] - q[0]) for q in true) for a, z in rooms + k.beside)
            out[how] = {"ink": asdict(k), "rooms": rooms, "not_found": what, "extra": extra}
        pages.append(out)
    res = {"what": bands.__doc__.split("\n")[0], "exploratory": True, "ledger_sha256": hashlib.sha256((ROOT / "v3/ledger.py").read_bytes()).hexdigest(), "families": {}, "all": {}, "pages": pages}
    for how, by in fam.items():
        res["families"][how] = {f: dict(c) for f, c in sorted(by.items())}
        res["all"][how] = dict(sum(by.values(), Counter()))
        print(how, res["all"][how])
        for f, c in sorted(by.items()):
            print("  ", f, {a: b for a, b in c.items() if b})
    (OUT / "ledger_bands.json").write_text(json.dumps(res, indent=1), encoding="utf-8")


# ---- the rules -------------------------------------------------------------------------------------
def verdicts(b: Bill, reading, k: v3.Ink, n_page, n_ocr):
    """{rule: (complete?, places to look at, pages to count, ledger or None)}"""
    mine = b.route(reading)
    c = complete.assess(mine).proven if mine.lines else False
    same = n_page == n_ocr > 0
    led = v3.judge(mine, k)
    alone = led.proof in ("ledger", "both") or (led.state == v3.OPEN and not led.places)
    plain = {"v1": c, "same_count": same, "v1_or_same": c or same, "counts3_or_v1": c or (same and n_page == len(k.rows)), "ledger": alone, "ledger_or_v1": alone or c}
    out = {r: (ok, 0, 0 if ok else 1, None) for r, ok in plain.items()}
    count = led.count_page
    weak = sum(s.anchored == "order" for s in led.lines)
    out["ledger"] = (alone, 0 if alone or count else max(1, len(led.places), weak), int(not alone and count), led)
    if alone:                                              # the lines that the ledger sets aside are part of its proof
        out["ledger_or_v1"] = (True, 0, 0, led)
    if not plain["ledger_or_v1"]:
        out["ledger_or_v1"] = (False, 0 if count else max(1, len(led.places)), int(count), led)
    out["v3"] = (led.state == v3.ACCOUNTED, 0 if count else len(led.places), int(count), led)
    return out


def boot(x, seed=0):
    x = np.array(x, float)
    if len(x) < 2:
        return None
    r = x[np.random.default_rng(seed).integers(0, len(x), (4000, len(x)))].mean(1)
    return [round(100 * float(q), 1) for q in np.quantile(r, (0.025, 0.975))]


# ---- errors ----------------------------------------------------------------------------------------
def other_row(bills, me, i):
    """A row that Patram really read on another bill of the set, with another batch number."""
    here = {codes.batch(t.get("batch")) for t in me.truth}
    k = int(hashlib.sha256(f"{me.d.doc_id}|{i}".encode()).hexdigest(), 16)
    pool = [r for b in bills if b is not me for r in b.looks["f"] if r.get("batch") and r.get("product") and codes.batch(r.get("batch")) not in here]
    return ReadLine(copy.deepcopy(pool[k % len(pool)].cells), "f")


def ink_of(x) -> v3.Ink:
    """As it was before it went into a file: bands are pairs, not lists."""
    pair = lambda b: tuple(b) if b else None                                                                       # noqa: E731
    return v3.Ink(tuple(x["size"]), pair(x["head"]), pair(x["span"]), [pair(r) for r in x["rows"]], x["step"], [pair(r) for r in x["beside"]])


def same_name_and_price(a, b):
    return bool(a.get("amount")) and a.get("amount") == b.get("amount") and codes.product_overlap(a.get("product"), b.get("product")) >= 0.5


def cases(bills, b: Bill, inks):
    """(kind, row, looks, ocr, changes of the reading, ink, ids that show the row, ids of false lines)"""
    k0 = ink_of(inks["ink"])
    ground, claimed = v3.claims(k0, b.b.lines)
    where = lambda j: ground[claimed[j].row].band if claimed[j].row is not None else None                          # noqa: E731
    summed = "sum" in complete.assess(b.route(b.b)).by and complete.assess(b.route(b.b)).proven
    used = {id(v) for ln in b.b.lines for v in ln.views.values()}

    def stray(r):
        """Rows of OCR that were read too differently to be joined with Patram's line of the same printed row: they show this row as well."""
        return {id(x) for x in b.ocr if id(x) not in used and r is not None and x.band and abs(sum(x.band) - sum(ground[r].band)) <= 1.1 * k0.step}
    for i, j in sorted(b.at.items()):
        ln = b.b.lines[j]
        ids = {id(v) for k, v in ln.views.items() if k not in BASELINE_VIEWS and k[0] in "fso"} | stray(claimed[j].row)
        ids |= {id(v) for q, x in enumerate(b.b.lines) if q not in b.at.values() for v in x.views.values() if any(_same_row(v, w) >= v3.SAME or same_name_and_price(v, w) for w in ln.views.values())}
        looks = {k: [x for x in v if id(x) not in ids] for k, v in b.looks.items()}
        ocr = [x for x in b.ocr if id(x) not in ids]
        band = where(j)
        lost = replace(k0, rows=[r for r in k0.rows if r != band])
        assert band is None or not ground[claimed[j].row].ink or len(lost.rows) == len(k0.rows) - 1
        amounts = [parse.money(x.best("amount")) for q, x in enumerate(b.route(b.b).lines) if q != j] if summed and len(b.route(b.b).lines) == len(b.b.lines) else [None]
        free = None if any(a is None for a in amounts) else {"printed_amounts": [round(sum(amounts), 2)], "class_amounts": [], "loose_amounts": []}
        fewer = {"counted_rows": b.b.counted_rows - 1} if b.b.counted_rows else {}
        mine = [x for x in b.looks["f"] if id(x) in ids]
        yield "patram_skips", i, looks, b.ocr, {}, k0, ids, (), band
        yield "both_skip", i, looks, ocr, {}, k0, ids, (), band
        if band:
            yield "both_skip_ink_lost", i, looks, ocr, fewer, lost, ids, (), band
        if free:
            yield "both_skip_free", i, looks, ocr, free, k0, ids, (), band
            if band:
                yield "both_skip_free_ink_lost", i, looks, ocr, {**free, **fewer}, lost, ids, (), band
        for c, k in (inks["faint"].get(str(i)) or {}).items():
            yield f"faint_{c}", i, looks, ocr, {}, ink_of(k), ids, (), band
            if free:
                yield f"faint_{c}_free", i, looks, ocr, free, ink_of(k), ids, (), band
        if not mine:
            continue
        at = b.looks["f"].index(mine[0])
        put = lambda rs, x, where: rs[:where] + [x] + rs[where:]                                                   # noqa: E731
        again, wrong = ReadLine(copy.deepcopy(mine[0].cells), "f"), other_row(bills, b, i)
        yield "patram_repeats", i, {**b.looks, "f": put(b.looks["f"], again, at + 1)}, b.ocr, {}, k0, None, {id(again)}, band
        yield "patram_invents", i, {**b.looks, "f": put(b.looks["f"], wrong, at + 1)}, b.ocr, {}, k0, None, {id(wrong)}, band
        yield "skip_and_invent", i, {**looks, "f": put(looks["f"], wrong, at)}, ocr, {}, k0, ids, {id(wrong)}, band
        if looks["f"]:
            q = max(0, at - 1)
            twin = ReadLine(copy.deepcopy(looks["f"][q].cells), "f")
            yield "skip_and_repeat", i, {**looks, "f": put(looks["f"], twin, q + 1)}, ocr, {}, k0, ids, {id(twin)}, band
        nxt = b.b.lines[j + 1] if j + 1 < len(b.b.lines) and j + 1 in b.at.values() else None
        if nxt and "f" in nxt.views:
            two = {id(v) for k, v in nxt.views.items() if k not in BASELINE_VIEWS and k[0] in "fso"} | stray(claimed[j + 1].row)
            join = lambda x, y: {n: Cell(" ".join(filter(None, (x.get(n), y.get(n)))) or None) if n == "product" else Cell((y if n == "amount" else x).get(n)) for n in x.cells}   # noqa: E731
            one = ReadLine(join(mine[0], nxt.views["f"]), "f")
            fused = {k: [x for x in v if id(x) not in ids | two] for k, v in b.looks.items()}
            fused["f"] = put(fused["f"], one, at)
            yield "patram_merges", i, fused, b.ocr, {}, k0, two, (), where(j + 1)
            if "o" in ln.views and "o" in nxt.views and ln.views["o"].band and nxt.views["o"].band:
                o1, o2 = ln.views["o"], nxt.views["o"]
                both = ReadLine(join(o1, o2), "o", band=(o1.band[0], o2.band[1]), span=o1.span)
                yield "both_merge", i, fused, [both if x is o1 else x for x in b.ocr if x is not o2], {}, k0, two, (), where(j + 1)


def outcome(reading, v, ids, false, band):
    """(silent, pointed) of one rule. ``ids``: the looks that show the row in question; ``false``: lines that nobody printed."""
    ok, _places, _count, led = v
    aside = {s.index for s in led.lines if s.set_aside} if led else set()
    has = [{id(x) for x in ln.views.values()} for ln in reading.lines]
    hidden = ids is not None and not any(h & ids for i, h in enumerate(has) if i not in aside)
    extra = {i for i, h in enumerate(has) if h & set(false) and len(reading.lines[i].views) == 1 and i not in aside}
    if ok:
        return hidden or bool(extra), False
    if led is None or led.count_page:
        return False, False
    point = any(p.kind in ("row", "room") and band and min(p.box[3], band[1]) - max(p.box[1], band[0]) >= 0.5 * (band[1] - band[0]) for p in led.places) if hidden else \
        any(p.kind == "line" and p.line in extra for p in led.places) or bool(aside)
    return False, point


LOST = ("both_skip", "faint_50", "faint_30", "faint_15", "both_skip_ink_lost", "both_skip_free", "faint_50_free", "faint_30_free", "faint_15_free", "both_skip_free_ink_lost")


def strength(slip, clean_proof, n, lost):
    """How much is a proof worth? For each kind of proof: the chance that a page on which both readers lose a row still gets it (mean over pages, for each way the ink may fail).
    With r, the share of pages on which both readers really lose a row, at most r * chance pages in 100 are called complete by this proof and are not. r is taken at its
    upper bound (one-sided 95%), because it was 0 on every set so far."""
    r = float(beta.ppf(0.95, lost + 1, n - lost))
    out = {"pages_with_a_row_lost_by_both_readers": lost, "of": n, "upper_95_percent": round(100 * r, 1), "proofs": {}}
    for q in ("ledger", "arithmetic", "both"):
        by = {k: round(100 * float(np.mean([np.mean(x) for x in slip[k][q].values()])), 1) for k in LOST if k in slip}
        worst = max(by.values())
        out["proofs"][q] = {"complete_pages_with_this_proof": clean_proof[q], "percent_of_pages_with_a_lost_row_that_still_get_it": by, "worst": worst,
                            "false_assurance_per_100_pages_at_most_if_the_ink_is_whole": round(r * max(by[k] for k in ("both_skip", "both_skip_free")), 2), "and_at_most_in_the_worst_case": round(r * worst, 2)}
    return out


def score(keys):
    f = OUT / "ledger_eval.json"
    out = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {"what": __doc__.split("\n")[0], "exploratory": True, "sets": {}}
    inks = json.loads((OUT / "ledger_ink.json").read_text(encoding="utf-8"))
    for key in keys:
        bills, got = load(key)
        same = sum([[sorted(k for k in x.views if k not in BASELINE_VIEWS) for x in b.b.lines] == [sorted(k for k in x.views if k not in BASELINE_VIEWS) for x in g.lines if set(x.views) - set(BASELINE_VIEWS)] for b, g in zip(bills, got)])
        clean, cost, states, extra = defaultdict(dict), {}, Counter(), 0
        silent, pointed, warned = (defaultdict(lambda: defaultdict(lambda: defaultdict(list))) for _ in range(3))
        missing_now, slip, clean_proof, seen = [], defaultdict(lambda: defaultdict(lambda: defaultdict(list))), Counter(), Counter()
        for b in bills:
            x = inks[key][b.d.doc_id]
            k = ink_of(x["ink"])
            v = verdicts(b, b.b, k, len(b.looks["f"]), len(b.ocr))
            if len(b.at) < len(b.truth):
                missing_now.append({"doc_id": b.d.doc_id, "family": b.d.truth.get("family"), "rows": [i + 1 for i in range(len(b.truth)) if i not in b.at], "of": len(b.truth), "called_complete_by": [r for r in RULES if v[r][0]], "v3_places": [[p.kind, *p.box[1::2]] for p in v["v3"][3].places]})
            led = v["v3"][3]
            states[led.state + (f" by {led.proof}" if led.proof else "")] += 1
            clean_proof[led.proof or led.state] += 1
            ground, stand = v3.claims(k, b.b.lines)
            for i, j in b.at.items():                                      # do the witnesses fail together? Rows that OCR does not have, and what the ink says there
                no_ocr, no_ink = not ("o" in b.b.lines[j].views), stand[j].row is None or not ground[stand[j].row].ink
                seen["rows"] += 1
                seen["ocr_has_no_line_joined_with_it"] += no_ocr
                seen["no_ink"] += no_ink
                seen["neither"] += no_ocr and no_ink
            mine = b.route(b.b)                                            # what is wrong on this page as it was read, without any change of ours
            at = mock.pairs(b.truth, mock.shown_lines(mine.lines, "fspo"))
            for r in RULES:
                aside = {s.index for s in v[r][3].lines if s.set_aside} if v[r][3] else set()
                hidden = len(b.at) < len(b.truth)
                false_line = any(j not in at.values() and j not in b.at.values() and j not in aside for j in range(len(mine.lines))) if len(mine.lines) != len(b.truth) else False
                clean[r][b.d.doc_id] = (*v[r][:3], hidden, false_line)
            if len(b.truth) < 2:
                continue
            for kind, _i, looks, ocr, change, kk, ids, false, band in cases(bills, b, x):
                rd = b.make(looks, ocr, **change)
                vs = verdicts(b, rd, kk, len(looks["f"]), len(ocr))
                mine = b.route(rd)
                for r in RULES:
                    s, p = outcome(mine, vs[r], ids, false, band)
                    silent[kind][r][b.d.doc_id].append(s)
                    pointed[kind][r][b.d.doc_id].append(p)
                    warned[kind][r][b.d.doc_id].append(not vs[r][0])
                    if r == "v3":
                        for q in ("ledger", "arithmetic", "both"):
                            slip[kind][q][b.d.doc_id].append(s and vs[r][3].proof == q)
        n = len(bills)
        for r in RULES:
            sent = {i: x for i, x in clean[r].items() if not x[0]}
            cost[r] = {"pages_sent_to_a_person": len(sent), "percent": round(100 * len(sent) / n, 1), "percent_95": exact(len(sent), n), "pages_to_count": sum(x[2] for x in sent.values()),
                       "places_to_look_at": sum(x[1] for x in sent.values()), "which": {i: "count" if x[2] else x[1] for i, x in sent.items()},
                       "sent_for_nothing": sum(not (x[3] or x[4]) for x in sent.values()),
                       "called_complete_with_a_hidden_row": [i for i, x in clean[r].items() if x[0] and x[3]], "called_complete_with_a_line_that_is_not_printed": [i for i, x in clean[r].items() if x[0] and x[4]]}
        errors = {kind: {r: {"cases": sum(map(len, by.values())), "pages": len(by), "silent": sum(map(sum, by.values())), "caught_percent_mean_of_pages": round(100 * float(np.mean([1 - np.mean(x) for x in by.values()])), 1),
                             "percent_95_by_page": boot([1 - np.mean(x) for x in by.values()]), "page_not_called_complete": sum(map(sum, warned[kind][r].values())), "pointed": sum(map(sum, pointed[kind][r].values()))}
                         for r, by in rs.items()} for kind, rs in silent.items()}
        out["sets"][key] = {"ledger_sha256": hashlib.sha256((ROOT / "v3/ledger.py").read_bytes()).hexdigest(), "pages": n, "printed_rows": sum(len(b.truth) for b in bills), "readings_equal_to_the_frozen_merge": same,
                            "pages_where_a_printed_row_is_really_missing": missing_now, "v3_states": dict(states), "do_witnesses_fail_together": dict(seen),
                            "strength": strength(slip, clean_proof, n, len(missing_now)), "complete_pages": cost, "errors": errors}
        print(f"\n{key}: {n} pages, merge as frozen on {same}, really missing: {missing_now}, {dict(states)}")
        print("  together:", dict(seen))
        for q, x in out["sets"][key]["strength"]["proofs"].items():
            print("  strength", q, x)
        for r, x in cost.items():
            print(f"  {r:14s} sent {x['pages_sent_to_a_person']:3d} ({x['percent']}% {x['percent_95']}) count {x['pages_to_count']} places {x['places_to_look_at']} for nothing {x['sent_for_nothing']} hidden {x['called_complete_with_a_hidden_row']} false {x['called_complete_with_a_line_that_is_not_printed']}", x["which"] if r in ("v1_or_same", "v3", "ledger") else "")
        for kind, rs in errors.items():
            print(f"  {kind:24s} n={rs['v3']['cases']:4d} silent:", {r: x["silent"] for r, x in rs.items()}, "pointed v3", rs["v3"]["pointed"], "v3 caught", rs["v3"]["caught_percent_mean_of_pages"], rs["v3"]["percent_95_by_page"])
    f.write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["bands"]:
        sys.exit(bands(None))
    if len(sys.argv) < 3 or sys.argv[1] not in ("ink", "score") or set(sys.argv[2:]) - set(ALLOWED):
        sys.exit(__doc__)
    {"ink": ink, "score": score}[sys.argv[1]](sys.argv[2:])
