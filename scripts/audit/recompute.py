#!/usr/bin/env python3
"""A second scorer, written to catch mistakes of the first. It shares no code with it.

  .venv/bin/python scripts/audit/recompute.py bills          67 test bills and 64 tuning bills of V1: patram, simple, app, V3, careful     results/audit/recompute_blind.json, _tuning.json
  .venv/bin/python scripts/audit/recompute.py invented       100 test, 60 calibration and 60 challenge pages: simple, V3                    results/audit/recompute_seen.json and so on
  .venv/bin/python scripts/audit/recompute.py skipped        does "the page is complete" notice a row that both readers skipped?                results/audit/recompute_skipped.json
  .venv/bin/python scripts/audit/recompute.py v2             the new real bills: patram, simple, app, V3, careful; the rest is in scripts/audit/v2_check.py            results/audit/recompute_v2.json

Not imported: aushank.mock, aushank.evaluation, v3_score, v3_as_shown, v3_on_bills, ledger_eval, v4_dev, print_score, metrics. From the repository come only the systems themselves:
the reader with recorded replies, V3's and V4's ``answer``, the frozen verdicts of V1 ("lean") and of record linkage, and the list of failed batches.

THE COUNT (docs/v3/V3_PROTOCOL.md, section 4)
  Mock recall. The true batch and expiry of one printed line are put on a copy of the whole list. The system answers the whole page again. That is done for every printed line whose number is known.
  slip   the system neither stops that line nor sends a person to it. In words of this program: the shown line that belongs to the printed one is CLEAR, or no shown line belongs to it,
         and no open question of the system is about this row. "Count this page" helps with a row that is not shown. It does not help with a number that was misread and cleared.
  looks  with the list as it is: lines sent to a person + open places + all printed rows of a page that has to be counted (a page to count is no extra place)
"""
# Changes after the first run, each shown wrong from the documents or the page and not from our numbers:
#   1. expiry(): a label can hold a piece of the next column ("1*10CA 06/24"). The month is there and is now found
#   2. batch(): "1#10" is a pack size and no batch number (codes.py; state/LOG.md, 26 December, 15:56)
#   3. "app as served": the lines are now paired with their own amounts (an unread number was looked up by its missing value)
from __future__ import annotations

import datetime as dt
import difflib
import hashlib
import json
import math
import random
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/rigour")]

import numpy as np                                                                # noqa: E402

OUT = ROOT / "results/audit"
CLEAR, LOOK, STOP = "CLEAR", "LOOK", "STOP"                                        # LOOK holds V3's CANNOT too: a person has to go to the pack
TAU = {"bills": {"simple": -0.22236180904522485, "careful": 4.073154679626678, "app": 1.1521},      # the thresholds each system was given beforehand (V1's 64 tuning bills; V1's freeze)
       "invented": {"simple": -0.2449, "careful": 3.2542}}                                         # (60 invented calibration pages)


# ---- 1. truth ------------------------------------------------------------------------------------------------------------------
def jsonl(path) -> list[dict]:
    return [json.loads(x) for x in (ROOT / path).read_text(encoding="utf-8").splitlines() if x.strip()]


def pages(name: str) -> list[dict]:
    """[{id, picture, printed rows, recording, set name in the recording}]"""
    def make(r, folder, rows, tape, inside):
        return {"id": r["doc_id"], "picture": ROOT / folder / r["image"], "rows": rows, "tape": ROOT / tape, "set": inside}
    if name in ("blind", "tuning"):
        splits, tape = (("blind",), "bills-blind") if name == "blind" else (("dev", "holdout"), "bills-dev-holdout")
        doubled = json.loads((ROOT / "results/rigour/method_rescore.json").read_text())["phantom_rows"]          # row numbers from 1
        out = []
        for r in jsonl("data/bills/manifest.jsonl"):
            if r["split"] in splits and r["truth"]["lines"]:
                rows = [x for number, x in enumerate(r["truth"]["lines"], start=1) if number not in doubled.get(r["doc_id"], [])]
                out.append(make(r, "data/bills", rows, f"results/recordings/{tape}.jsonl", "bills"))
        return out
    if name in ("seen", "calibration"):
        split, tape = ("test", "synthetic-test") if name == "seen" else ("calibration", "synthetic-calibration")
        plan = json.loads((ROOT / "configs/pages.json").read_text())
        rows = [r for r in jsonl("data/synthetic/manifest.jsonl") if r["split"] == split]
        mark = {r["doc_id"]: hashlib.sha256(f"{plan['word']}|synthetic|{r['doc_id']}".encode()).hexdigest() for r in rows}
        keep = set(sorted(mark, key=mark.get)[: plan["synthetic"][split]])                                       # the pages that were read: smallest fingerprints first
        return [make(r, "data/synthetic", [x for x in r["truth"]["lines"] if x.get("visible", True)], f"results/recordings/{tape}.jsonl", "synthetic") for r in rows if r["doc_id"] in keep]
    if name == "development":
        return [make(r, "v3data/challenge-development", [x for x in r["truth"]["lines"] if x.get("visible", True)], "v3data/recordings/challenge-development.jsonl", "challenge-development")
                for r in jsonl("v3data/challenge-development/manifest.jsonl")]
    if name == "v2":                                                               # labels typed by people: [number, expiry, amount, cannot be read]. What is left out and why: v2_check.py, from the rules, not from the scorer
        import v2_check
        bills, keep = v2_check.labels(), v2_check.eligible()["kept"]
        return [make(r, "v2/bills", [{"batch": None if q else b or None, "expiry": e or None, "amount": a or None, "product": None} for b, e, a, q in bills[r["doc_id"]]["lines"]], "v2/recordings/bills-blind.jsonl", "bills")
                for r in jsonl("v2/bills/manifest.jsonl") if r["doc_id"] in keep]
    raise SystemExit(f"no such set here: {name}")


# ---- 2. what two values have in common -------------------------------------------------------------------------------------------
OTHER_COLUMN = re.compile(r"\d+\.\d\d?|300[2-6]\d{4}|\d+['’`][Ss]|\d{1,3} ?[xX*#×] ?\d{1,3}( ?['’`]?[sS])?|(0?[1-9]|1[0-2])[-/.](20)?\d\d|\d{1,2}[-/.]\d{1,2}[-/.](20)?\d\d|\d{1,4} ?(ml|gm?|mg|mcg|tabs?|caps?)", re.I)


def batch(v) -> str | None:
    """Letters and digits, upper case. A cell without a digit, or that holds a price, a date, a tax code or a pack size, is no batch number."""
    s = unicodedata.normalize("NFKC", str(v or "")).strip()
    s = re.sub(r"^(batch|lot|b\.? ?no)( ?no)?[.: ]+", "", s, flags=re.I)
    if OTHER_COLUMN.fullmatch(s):
        return None
    s = re.sub(r"[^A-Za-z0-9]", "", s).upper()
    return s if re.search(r"\d", s) else None


MONTH = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}


def expiry(v) -> str | None:
    """The first month and year in the cell. Some labels hold a piece of the next column too: "1*10CA 06/24", "1/22 3926"."""
    s = str(v or "").lower()
    for rx, y, m in ((r"(20\d\d)[-/.](\d{1,2})(?!\d)", 1, 2), (r"(?<!\d)\d{1,2}[-/.](\d{1,2})[-/.]((?:20)?\d\d)(?!\d)", 2, 1), (r"(?<!\d)(\d{1,2}) ?[-/.] ?((?:20)?\d\d)(?!\d)", 2, 1),
                     (r"([a-z]{3})[a-z]*[-/., ']*((?:20)?\d\d)(?!\d)", 2, 1)):
        for k in re.finditer(rx, s):
            month = MONTH.get(k[m]) if k[m].isalpha() else int(k[m])
            if month and 1 <= month <= 12:
                return f"{2000 + int(k[y]) % 100}-{month:02d}"
    return None


def money(v) -> float | None:
    k = re.search(r"\d[\d,]*(\.\d+)?", str(v if v is not None else ""))
    return float(k[0].replace(",", "")) if k else None


def alike(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def same_row(p: dict, s: dict) -> float:
    """0: two different rows. Else how well a shown line fits a printed one. It is the same row when the number is the same, when two of the four fields agree, or when the names are nearly the same."""
    bp, bs, np_, ns = batch(p.get("batch")), batch(s.get("batch")), str(p.get("product") or "").lower(), str(s.get("product") or "").lower()
    b = alike(bp, bs) if bp and bs else 0.0
    n = alike(np_, ns) if np_ and ns else 0.0
    a = money(p.get("amount")) is not None and money(p.get("amount")) == money(s.get("amount"))
    e = expiry(p.get("expiry")) is not None and expiry(p.get("expiry")) == expiry(s.get("expiry"))
    fields = (b >= 0.6) + (n >= 0.6) + a + e
    return fields + b + n / 2 if fields >= 2 or b == 1 or n >= 0.8 else 0.0


def pair(printed: list[dict], shown: list[dict]) -> dict[int, int]:
    """printed row -> shown line. The best fit first; each is used once; between equal fits the one at the same height of the table."""
    fits = [(same_row(p, s) - 0.01 * abs(i / max(1, len(printed)) - j / max(1, len(shown))), i, j) for i, p in enumerate(printed) for j, s in enumerate(shown) if same_row(p, s)]
    out: dict[int, int] = {}
    for _, i, j in sorted(fits, key=lambda x: -x[0]):
        if i not in out and j not in out.values():
            out[i] = j
    return out


def pair_v2(printed: list[dict], shown: list[dict]) -> dict[int, int]:
    """V2_COMPARISON_PROTOCOL.md, section 3: what is left over on both sides in the same number is paired in order. Typed labels hold no product, so a row can fit by nothing but its place."""
    out = pair(printed, shown)
    p, s = [i for i in range(len(printed)) if i not in out], [j for j in range(len(shown)) if j not in out.values()]
    return out | dict(zip(p, s)) if len(p) == len(s) else out


def twin_flagged(i: int, printed: list[dict], lines: list[dict], own: int | None) -> bool:
    """The same section: a row that stands on the screen twice, once from each reader, is pointed to when either line is flagged. A line without a number points nowhere."""
    return any(j != own and x["state"] != CLEAR and batch(x["batch"]) and same_row(printed[i], x) for j, x in enumerate(lines))


# ---- 3. the simple rule, written anew ----------------------------------------------------------------------------------------------
def distances(code: str, listed: list[str], inside: bool) -> np.ndarray:
    """Edits between ``code`` and every listed number. ``inside``: the listed number may stand anywhere inside the code (the ends of the code cost nothing)."""
    size = max(map(len, listed))
    sign = np.array([[ord(c) for c in x.ljust(size, "\0")] for x in listed])
    row = np.tile(np.arange(size + 1), (len(listed), 1))
    ends = np.array([len(x) for x in listed])
    at, best = np.arange(len(listed)), row[np.arange(len(listed)), ends].copy()
    for k, c in enumerate(code, 1):
        new = np.empty_like(row)
        new[:, 0] = 0 if inside else k
        for j in range(1, size + 1):
            new[:, j] = np.minimum(np.minimum(new[:, j - 1], row[:, j]) + 1, row[:, j - 1] + (sign[:, j - 1] != ord(c)))
        row = new
        best = np.minimum(best, row[at, ends])
    return best if inside else row[at, ends]


def distances_part(code: str, listed: list[str]) -> np.ndarray:
    """... or the code may stand anywhere inside the listed number."""
    out = distances(code, listed, True)
    for i, x in enumerate(listed):                                                 # only a longer listed number can hold the code, and it must share a piece of two signs with it
        if len(x) > len(code) and any(code[k:k + 2] in x for k in range(len(code) - 1)):
            row = [0] * (len(x) + 1)
            for k, c in enumerate(code, 1):
                new = [k] + [0] * len(x)
                for j, d in enumerate(x, 1):
                    new[j] = min(new[j - 1] + 1, row[j] + 1, row[j - 1] + (c != d))
                row = new
            out[i] = min(out[i], min(row))
    return out


class Listed:
    """Numbers and months of a list, and one mock entry that can be added to it."""

    def __init__(self, entries):
        self.codes, self.months = [c for c, _ in entries], np.array([m or "" for _, m in entries], dtype=object)
        self.sizes, self.known = np.array([len(c) for c in self.codes]), {}

    def nearest(self, whole: tuple, by_ocr: tuple, month: str | None) -> float:
        """Edits to the nearest listed number. One edit is forgiven when the month agrees. A part of a number that plain OCR gave costs half an edit more than its own edits (at most one),
        when the shorter of the two has 4 signs."""
        key = whole, by_ocr, month
        if key not in self.known:
            d = np.min([distances(c, self.codes, False) for c in whole], 0).astype(float)
            for c in by_ocr:
                p = distances_part(c, self.codes)
                full = distances(c, self.codes, False)
                ok = (np.minimum(self.sizes, len(c)) >= 4) & (p <= 1) & (full > 0)
                d = np.where(ok, np.minimum(d, p + 0.5), d)
            if month:
                d = np.where(self.months == month, np.maximum(d - 1, 0), d)
            self.known[key] = float(d.min())
        return self.known[key]


def simple_need(line, real: Listed, extra: Listed | None) -> tuple[str | None, float]:
    """(STOP, None) or (None, need). A person looks when need reaches the threshold. need = doubt of Patram's least certain token - edits to the nearest listed number."""
    cell = {k: v.cells.get("batch") for k, v in line.views.items() if k in ("f", "o")}
    code = {k: batch(c.value) for k, c in cell.items() if c and batch(c.value)}
    if not code:
        return None, math.inf                                                      # nothing to compare: always a person
    months = [m for k in ("f", "o") if k in line.views and (m := expiry(line.views[k].get("expiry")))]
    month = months[0] if months and len(set(months)) == 1 else None
    every = tuple(sorted(set(code.values())))
    d = min(x.nearest(every, (code["o"],) if "o" in code else (), month) for x in (real, extra) if x)
    if len(every) == 1 and any(every[0] in x.codes for x in (real, extra) if x):
        return STOP, math.inf
    if "f" not in code or len(code) == 2 and len(every) == 1:
        doubt = 0.0                                                                # both looks agree, or only OCR has a number
    else:
        p = cell["f"].logprob
        doubt = 0.999 * (1 - math.exp(min(0.0, p))) if p is not None else 0.0
    return None, doubt - d


def sums_agree(b) -> bool:
    """The amounts of all lines, as one reader gave them, come to a total of the bill: one paisa a line, or rounded to a whole rupee."""
    for reader in ("f", "o"):
        paid = [money(ln.views[reader].get("amount")) if reader in ln.views else None for ln in b.lines]
        if paid and None not in paid and any(abs(sum(paid) - t) <= 0.01 * len(paid) + 0.005 or t == round(t) and abs(sum(paid) - t) <= 0.505 for t in b.printed_amounts):
            return True
    return False


# ---- 4. what each system says about a page -------------------------------------------------------------------------------------------
def fields(ln) -> dict:
    """What a line shows to the user."""
    return {k: ln.best(k) for k in ("batch", "product", "expiry", "amount")}


def height(ln) -> float | None:
    b = ln.views["o"].band if "o" in ln.views and ln.views["o"].band else ln.band
    return (b[0] + b[1]) / 2 if b else None


class Said:
    """The answer of a system for one page: lines (fields, state, need, height), is the page to be counted, and the open places: ("line", fields of the line in question) or ("spot", height)."""

    def __init__(self, lines, count=False, places=()):
        self.lines, self.count, self.places = lines, count, list(places)

    def looks(self, printed: int) -> int:
        return sum(x["state"] == LOOK for x in self.lines) + (printed if self.count else len(self.places))


class Page:
    """The recorded readings of one page, and the five systems on them."""

    def __init__(self, p: dict, tools, tau: dict, which):
        from aushank.backends import Replay
        from aushank.reader import Config, Doc, Reader
        from v3 import pipeline as v3
        self.p, self.tools, self.tau, self.left = p, tools, tau, {}
        tape, doc = Replay(None, p["tape"], "replay"), Doc(p["id"], p["picture"], p["set"])
        r = Reader(tape, v3.config())                                              # the page as it is: one look, the totals, plain OCR
        self.one = r.read([doc])[0].only("fo")
        self.thin = min(r.last_pages[0].img.size) < 112
        self.got = None
        if "V3" in which or "V4" in which:
            if not self.thin:
                self.got = v3.read(tape, doc)
            elif p["set"] == "challenge-development":                              # V3 reads thin pages on a white sheet: another recording
                self.got = v3.read(Replay(None, ROOT / "v3data/recordings/v3-development.jsonl", "replay"), Doc(p["id"], p["picture"], "v3-development"))
            elif str(p["tape"]).endswith("v2/recordings/bills-blind.jsonl"):       # V2: two more questions for each thin page, on a sheet
                self.got = v3.read(Replay(None, ROOT / "v3data/recordings/v3-bills.jsonl", "replay"), Doc(p["id"], p["picture"], "v3-bills"))
            else:
                self.left["V3"] = self.left["V4"] = "a thin page, and no reply to it on a white sheet"
        if "app" in which:                                                         # the app decides page by page, with the list in hand, whether to look again: both cases are read here
            full = Config(**json.loads((ROOT / "configs/reader.json").read_text()))
            self.short, self.long = (Reader(tape, full).read([doc], worth_it=lambda b, a=again: a)[0] for again in (False, True))

    def says(self, system: str, m, real: Listed, extra: Listed | None) -> Said:
        """``m``: the matcher over the list, with the mock entry in it. ``real``, ``extra``: the same two for the simple rule."""
        def line(ln, state, need=None):
            return {**fields(ln), "state": state, "need": need, "at": height(ln)}
        if system == "patram":                                                     # one look, exact match. No second reader, so nothing can say that a row is missing
            lines = [ln for ln in self.one.lines if "f" in ln.views]
            code = [batch(ln.views["f"].get("batch")) for ln in lines]
            return Said([{**{k: ln.views["f"].get(k) for k in ("batch", "product", "expiry", "amount")}, "state": LOOK if not c else STOP if c in real.codes or extra and c in extra.codes else CLEAR, "need": None, "at": None}
                         for ln, c in zip(lines, code)])
        if system in ("simple", "careful"):
            b = self.one
            f, o = sum("f" in x.views for x in b.lines), sum("o" in x.views for x in b.lines)
            if system == "simple":
                got = [simple_need(ln, real, extra) for ln in b.lines]
                return Said([line(ln, STOP if s else LOOK if need >= self.tau["simple"] else CLEAR, need) for ln, (s, need) in zip(b.lines, got)], not (sums_agree(b) or f == o and f > 0))
            from aushank import complete, methods
            got = [methods._linkage("fo")(ln, m, b) for ln in b.lines]
            return Said([line(ln, STOP if s else LOOK if need >= self.tau["careful"] else CLEAR) for ln, (s, need) in zip(b.lines, got)], not (b.lines and complete.assess(b).proven))
        if system == "app":
            from aushank import complete, methods
            b = (self.long if methods.second_look(m, self.short) else self.short).only("fspo")
            got = [methods.BY_NAME["lean"].judge(ln, m, b) for ln in b.lines]
            return Said([line(ln, STOP if s else LOOK if need >= self.tau["app"] else CLEAR) for ln, (s, need) in zip(b.lines, got)], not (b.lines and complete.assess(b).proven))
        if system == "app as served":                                              # app/server.py: the whole check of V1 with its threshold inside, and its cautions that "lean" leaves out
            from dataclasses import replace

            from aushank import check, methods
            from aushank.match import Matcher
            b = (self.long if methods.second_look(m, self.short) else self.short).only("fspo")
            c = check.check(b, Matcher(m.reg, m.ch, replace(m.policy, threshold=self.tau["app"])))
            return Said([line(ln, {"stop": STOP, "no_match": CLEAR}.get(x.status, LOOK)) for ln, x in zip(b.lines, c.lines)], not c.rows_proven)
        if system in ("V3", "V4"):
            import importlib
            a = importlib.import_module(f"{system.lower()}.pipeline").answer(self.got, m)
            read = self.got.reading.only("fo").lines
            places = [("line", fields(read[q.line])) if q.kind == "line" else ("spot", (q.box[1] + q.box[3]) / 2) for q in a.account.places if q.kind != "page"]
            return Said([line(ln, {"STOP": STOP, "CLEAR": CLEAR}.get(v.state, LOOK)) for ln, v in a.lines], a.account.count_page, places)
        raise ValueError(system)


def slipped(i: int, printed: list[dict], a: Said, pair=pair) -> str | None:
    """None: a person gets to printed row ``i``. Else how it slips by."""
    at = pair(printed, a.lines)
    asked = [s for kind, s in a.places if kind == "line"]
    if i in at:
        x = a.lines[at[i]]
        if x["state"] != CLEAR or any(s == {k: x[k] for k in s} for s in asked):
            return None
        return f"shown as {x['batch']} and let through"
    if a.count or i in pair(printed, asked):
        return None
    up = max((a.lines[j]["at"] for k, j in at.items() if k < i and a.lines[j]["at"]), default=0)
    down = min((a.lines[j]["at"] for k, j in at.items() if k > i and a.lines[j]["at"]), default=math.inf)
    if any(kind == "spot" and up < s < down for kind, s in a.places):
        return None
    return "not shown, and no question about it"


# ---- 5. a set of pages -------------------------------------------------------------------------------------------------------------
def tools_for(name: str):
    from aushank.channel import Channel
    from aushank.match import Policy
    from aushank.registry import Registry
    c = json.loads((ROOT / "configs/policy.json").read_text())
    return Registry.held(ROOT, old_bills=name in ("blind", "tuning", "v2")), Channel.load(ROOT / c["channel"]) if c["channel"] else Channel(), Policy(**c["policy"])


def once_per_page() -> None:
    """The ink of a page does not depend on the list. It is measured once for each picture and kept: only speed."""
    import v3.ledger as l3
    import v4.ledger as l4

    def kept(plain):
        have = {}

        def look(img, head, span=None):
            key = id(img), head, span
            if key not in have:
                have[key] = plain(img, head, span), img                            # with the picture, so that its id is not used again
            return have[key][0]
        return look
    l3.look, l4.look = kept(l3.look), kept(l4.look)


def run(name: str, which: list[str]) -> dict:
    from aushank.match import Matcher
    from aushank.registry import Failed
    once_per_page()
    kind, match = "bills" if name in ("blind", "tuning", "v2") else "invented", pair_v2 if name == "v2" else pair
    reg, ch, pol = tools_for(name)
    real, plain = Listed([(r.code, r.expiry) for r in reg.rows]), Matcher(reg, ch, pol)
    out = {"set": name, "pages": [], "left_out": {}}
    for p in pages(name):
        g = Page(p, (reg, ch, pol), TAU[kind], which)
        printed = p["rows"]
        row = {"page": p["id"], "printed": len(printed), "recalls": sum(batch(x.get("batch")) is not None for x in printed), "systems": {}}
        here = [s for s in which if s not in g.left]
        for s in g.left:
            if s in which:
                out["left_out"].setdefault(s, {})[p["id"]] = g.left[s]
        usual = {}
        for s in here:
            a = usual[s] = g.says(s, plain, real, None)
            row["systems"][s] = {"looks": a.looks(len(printed)), "lines": sum(x["state"] == LOOK for x in a.lines), "places": len(a.places), "count": a.count, "shown": len(a.lines),
                                 "beyond": len(a.lines) - len(match(printed, a.lines)), "slips": {}, "needs": [x["need"] for x in a.lines if x["state"] != STOP] if s == "simple" else None}
        for i, x in enumerate(printed):
            if batch(x.get("batch")) is None:
                continue
            new = Failed("", str(x["batch"]), "", expiry(x.get("expiry")) or "", list="mock")
            m, extra = Matcher(reg.with_extra([new]), ch, pol), Listed([(batch(x["batch"]), new.expiry)])
            for s in here:
                a = g.says(s, m, real, extra)
                if why := slipped(i, printed, a, match):
                    row["systems"][s]["slips"][str(i + 1)] = {"printed": x["batch"], "why": why,
                                                                    "alarm_elsewhere": [p_["batch"] for p_, q in zip(a.lines, usual[s].lines) if (p_["state"], p_["batch"]) != (q["state"], q["batch"]) and p_["state"] != CLEAR]}
                    if name == "v2":
                        row["systems"][s]["slips"][str(i + 1)] |= {"twin_flagged": twin_flagged(i, printed, a.lines, match(printed, a.lines).get(i)), "by_content_alone": slipped(i, printed, a)}
                if s == "simple":                                                  # for equal work: the need of this row when its batch is listed
                    j = match(printed, a.lines).get(i)
                    row["systems"][s].setdefault("recall_needs", []).append("counted" if j is None and a.count else -math.inf if j is None else math.inf if a.lines[j]["state"] == STOP else a.lines[j]["need"])
        out["pages"].append(row)
        print(p["id"], {s: (len(z["slips"]), z["looks"]) for s, z in row["systems"].items()}, flush=True)
    out["total"] = {s: total([r["systems"][s] for r in out["pages"] if s in r["systems"]]) for s in which}
    out["printed"], out["recalls"] = sum(r["printed"] for r in out["pages"]), sum(r["recalls"] for r in out["pages"])
    return out


def total(rs: list[dict]) -> dict:
    return {"pages": len(rs), "slips": sum(len(r["slips"]) for r in rs), "looks": sum(r["looks"] for r in rs), "lines": sum(r["lines"] for r in rs), "places": sum(r["places"] for r in rs),
            "pages_to_count": sum(r["count"] for r in rs), "pages_without_work": sum(r["looks"] == 0 for r in rs), "lines_that_fit_no_printed_row": sum(r["beyond"] for r in rs)}


# ---- 6. two systems against each other, page as the unit ------------------------------------------------------------------------------
def against(x: list[float], y: list[float], recalls: list[int], seed: int = 7) -> dict:
    """Differences per 100 recalls with a 95% interval from 4,000 draws of pages, and the exact two-sided sign test over the pages that differ."""
    draw, diffs, n = random.Random(seed), [], len(x)
    for _ in range(4000):
        k = [draw.randrange(n) for _ in range(n)]
        diffs.append(100 * sum(x[i] - y[i] for i in k) / max(1, sum(recalls[i] for i in k)))
    diffs.sort()
    less, more = sum(a < b for a, b in zip(x, y)), sum(a > b for a, b in zip(x, y))
    tail = sum(math.comb(less + more, k) for k in range(min(less, more) + 1)) / 2 ** (less + more)
    low, high, p = diffs[99], diffs[3899], min(1.0, 2 * tail)
    return {"first": sum(x), "second": sum(y), "low": round(low, 2), "high": round(high, 2), "pages_less": less, "pages_more": more, "p": round(p, 5), "verdict": "fewer" if high < 0 and p < 0.05 else "more" if low > 0 and p < 0.05 else "not shown"}


def tests(rows: list[dict], a: str, b: str) -> dict:
    both = [r for r in rows if a in r["systems"] and b in r["systems"]]
    n = [r["recalls"] for r in both]
    return {"slips": against([len(r["systems"][a]["slips"]) for r in both], [len(r["systems"][b]["slips"]) for r in both], n), "looks": against([r["systems"][a]["looks"] for r in both], [r["systems"][b]["looks"] for r in both], n)}


def equal_work(rows: list[dict], other: str, tau: float) -> dict:
    """The simple rule with its threshold lowered until a person has at least as many rows to look at as with ``other``."""
    rows = [r for r in rows if other in r["systems"]]
    want, fixed = sum(r["systems"][other]["looks"] for r in rows), sum(r["printed"] for r in rows if r["systems"]["simple"]["count"])
    needs = sorted((x for r in rows for x in r["systems"]["simple"]["needs"]), reverse=True)
    for t in [tau, *sorted({x for x in needs if x < tau}, reverse=True)]:
        if (looks := fixed + sum(x >= t for x in needs)) >= want:
            break
    slips = [sum(x != "counted" and x < t for x in r["systems"]["simple"].get("recall_needs", [])) for r in rows]
    return {"threshold": t, "looks_simple": looks, "looks_other": want, "slips_simple": sum(slips), "test_other_against_simple": against([len(r["systems"][other]["slips"]) for r in rows], slips, [r["recalls"] for r in rows])}


def skipped(name: str) -> dict:
    """What a rule of completeness is for. One row that has a price is taken out of the reading, from Patram and from OCR, as if both had skipped it. Does the rule notice? Only pages of two rows or more
    that the rule had called complete. The app would then look again, and count if it still does not find the row."""
    from dataclasses import replace

    from aushank import complete
    out = {k: {"rows": 0, "noticed": 0} for k in ("simple", "app")}
    for p in pages(name):
        b = Page(p, None, {}, []).one
        f, o = (lambda q, k: sum(k in ln.views for ln in q.lines)), "o"
        rules = {"simple": lambda q: sums_agree(q) or f(q, "f") == f(q, o) > 0, "app": lambda q: complete.assess(q).proven}
        for i, j in pair(p["rows"], [fields(ln) for ln in b.lines]).items():
            if len(p["rows"]) < 2 or not money(b.lines[j].best("amount")):
                continue
            less = replace(b, lines=[ln for k, ln in enumerate(b.lines) if k != j], rows_in_reply=b.rows_in_reply - ("f" in b.lines[j].views))
            for k, whole in rules.items():
                if whole(b):
                    out[k]["rows"] += 1
                    out[k]["noticed"] += not whole(less)
    return out


def agreement(a: dict, b: dict, who: tuple[str, str]) -> dict:
    """Two people typed the same bills: {bill: {"lines": [[number, expiry, amount, not readable], ...]}}. Raw entries are compared. A row that one of them lacks is a difference. The same source twice, or a bill
    that only one has, is refused."""
    if who[0] == who[1] or a is b or a == b and len(a) > 5:
        raise ValueError("the same source twice")
    if set(a) != set(b):
        raise ValueError(f"not compared: {sorted(set(a) ^ set(b))}")
    return {"rows": sum(max(len(a[i]["lines"]), len(b[i]["lines"])) for i in a), "same": sum(x[0].strip().upper() == y[0].strip().upper() for i in a for x, y in zip(a[i]["lines"], b[i]["lines"]))}


def main(what: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    if what == "skipped":
        r = {n: skipped(n) for n in ("blind", "tuning")}
        (OUT / "recompute_skipped.json").write_text(json.dumps(r, indent=1), encoding="utf-8")
        return print(json.dumps(r, indent=1))
    sets, which = {"bills": (["blind", "tuning"], ["patram", "simple", "app", "app as served", "V3", "careful", "V4"]), "invented": (["seen", "calibration", "development"], ["simple", "V3"]),
                   "v2": (["v2"], ["patram", "simple", "app", "V3", "careful"])}[what]
    if len(sys.argv) > 2:
        sets = sys.argv[2:]
    for name in sets:
        r = run(name, which)
        r["systems_sha256"] = {f: hashlib.sha256((ROOT / f).read_bytes()).hexdigest() for f in ("v3/pipeline.py", "v3/ledger.py", "v3/decide.py", "v4/pipeline.py", "v4/ledger.py")}
        r["tests"] = {f"{a} against {b}": tests(r["pages"], a, b) for a, b in (("simple", "patram"), ("simple", "app"), ("simple", "app as served"), ("V3", "simple"), ("V3", "app"), ("V4", "simple")) if a in which and b in which}
        r["equal_work"] = {o: equal_work(r["pages"], o, TAU["invented" if what == "invented" else "bills"]["simple"]) for o in ("app", "V3", "V4") if o in which}
        r["at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        (OUT / f"recompute_{name}.json").write_text(json.dumps(r, indent=1, default=str), encoding="utf-8")
        print(name, json.dumps(r["total"], indent=1), json.dumps(r["tests"], indent=1), json.dumps(r["equal_work"], indent=1))


if __name__ == "__main__":
    main((sys.argv[1:2] or ["bills"])[0])
