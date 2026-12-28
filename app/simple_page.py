"""The screen of the system "simple": the verdicts of product/simple.py, the questions of product/guard.py, and what a person has answered so far.

Plain data in, plain data out, in the shape that the V1 screens already use, so that the list check, the record and the slip work for both systems.
Nothing here decides anything about a line: ``evaluated`` is the word of product/simple.py, and it is kept beside whatever came later.
"""
from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from aushank import check, codes, complete                                       # noqa: E402
from aushank.methods import PART, with_parts                                     # noqa: E402
from aushank.schema import Cell, Line, ReadLine                                  # noqa: E402
from product import guard, simple                                                # noqa: E402

STATUS = {simple.STOP: "stop", simple.LOOK: "check", simple.NONE: "no_match"}
NAME = {"f": "Patram", "o": "plain OCR", "h": "a person"}
ASIDE = 500                                                                      # rows that only plain OCR saw, outside the lines, and whose number is listed or close to it
ADDED = 1000                                                                     # lines that a person typed because nobody read them are numbered from here
NEAR = "a number on the failed list is one step away from what was read"
NO_LIST = "No list of failed batches is held on this computer"
SHA = hashlib.sha256(Path(simple.__file__).read_bytes()).hexdigest()[:12]


def rows_json(rows: list[ReadLine]) -> list[dict]:
    return [{"order": r.order, "band": r.band, "cells": {k: c.value for k, c in r.cells.items()}} for r in rows]


def rows_back(rows) -> list[ReadLine]:
    return [ReadLine({k: Cell(v) for k, v in r["cells"].items()}, "o", r.get("order", 0), tuple(r["band"]) if r.get("band") else None) for r in rows or []]


def words(why: str, near: list[dict], exact: bool = False) -> str:
    """The reason of simple.py as it applies here. Its rule asks when the month agrees, or when Patram was very unsure; its sentence does not say which."""
    if why != NEAR:
        return why
    if exact:                                                                    # simple.py says "one step away" here too
        return "one of the two readers gives a number that is on the failed list, the other gives another number"
    return "a number on the failed list is close to what was read, and " + ("the expiry is the same" if near and near[0]["expiry_agrees"] else "Patram was not sure of a character")


def beside(ln: Line, m, most: int = 2) -> list:
    """The listed entries that explain the verdict, the nearest first, as the rule of simple.py measures it: one edit nearer when the month agrees, a part of the OCR number counts.
    simple.near() leaves the expiry and the parts out, so it can show another entry than the one that made the rule ask, or none."""
    got = {v: codes.batch(x.get("batch")) for v, x in ln.views.items()}
    if not len(m.reg) or not any(got.values()):
        return []
    d = np.min([m.edits(c).astype(float) for c in got.values() if c] + ([with_parts(m, got["o"], PART)] if got.get("o") else []), axis=0)
    months = {x for v in ln.views.values() if (x := codes.expiry(v.get("expiry")))}
    agrees = np.array([e in months for e in m.reg.expiries], dtype=bool)
    rank = np.where(agrees & (d > 0), np.maximum(d - 1, 0.01), d) - 0.001 * agrees
    return [m.reg.rows[int(i)] for k, i in enumerate(np.argsort(rank, kind="stable")[:most]) if d[int(i)] <= 2 and (not k or rank[int(i)] <= 1 and (d.min() > 0 or d[int(i)] == 0))]


def candidate(e, month: str | None) -> dict:
    return {"batch": e.batch, "product": e.product, "expiry": e.expiry, "maker": e.maker, "reason": e.reason, "list": e.list, "source": e.source, "score": None, "differs": [],
            "expiry_agrees": None if not month or not e.expiry else month == e.expiry}


def typed(batch: str, expiry: str, m, product: str = "") -> dict:
    """A number that a person typed from a pack goes through the same rule as a number that was read. Two numbers in the field: each of them, and the gravest answer counts."""
    return max((_typed(x, expiry, m, product) for x in codes.batches(batch) or [batch]), key=lambda t: ("no_match", "check", "stop").index(t["status"]))


def _typed(batch: str, expiry: str, m, product: str) -> dict:
    ln = Line(0, {"f": ReadLine({"batch": Cell(batch.strip() or None, logprob=0.0), "expiry": Cell(expiry.strip() or None), "product": Cell(product.strip() or None)})})
    if not len(m.reg):
        return {"status": "check", "why": "there is no list to compare this number with", "candidates": []}
    says, why = simple.judge(ln, None, m)
    month = codes.expiry(expiry)
    near = [candidate(e, month) for e in beside(ln, m)]
    if says == simple.NONE and codes.batch(batch) and guard._near_no_month(ln, m):          # here nobody has to look twice: the person holds the pack, so the question costs nothing
        says, why = simple.LOOK, "the number is one step away from a listed one, and the expiry could not be compared"
    return {"status": STATUS[says], "why": words(why, near), "candidates": near if says != simple.NONE else []}


_LOOKS = str.maketrans("OQDILSBZG", "000115826")                                  # signs that people and readers take for one another


def _one_step(a: str, b: str) -> bool:
    """At most one sign changed, lost or added."""
    if a == b or abs(len(a) - len(b)) > 1:
        return a == b
    k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    return a[k + 1:] == b[k + 1:] or a[k + 1:] == b[k:] or a[k:] == b[k + 1:]


def around(batch: str, m) -> tuple[list[str], list[str]]:
    """Every listed number that a typed one could stand for: (inside it or holding it, one step away). Look-alikes count as equal. This is the last look before a line is closed, so it asks rather too often."""
    if not hasattr(m, "_looks"):
        m._looks = {k: k.translate(_LOOKS) for k in m.reg.index}
    held, near = set(), set()
    raw = codes.plain(batch).upper()
    pieces = {codes.batch(x) for x in re.split(r"[^A-Z0-9]+", raw)} | set(re.findall(r"\d+|[A-Z]+", raw))      # "02 CIPLA", "0062CIPLA"
    for part in re.split(r"[^A-Z0-9]+", raw):                                    # "TST2391/AB": the part before the stroke is a number by itself. "2301TST": the two halves the other way round
        runs = re.findall(r"\d+|[A-Z]+", part)
        for x in {part, "".join(reversed(runs)) if len(runs) == 2 else ""}:
            if len(x) >= 5 and any(ch.isdigit() for ch in x):
                near |= {k for k, k_ in m._looks.items() if len(k) >= 5 and (_one_step(k, x) or _one_step(k_, x.translate(_LOOKS)))}
    for c in {codes.batch(x) for x in codes.batches(batch) or [batch]} | {codes.batch(batch)}:
        if not c:
            continue
        c_, out = c.translate(_LOOKS), {x for x in pieces if x and x != c}
        for k, k_ in m._looks.items():
            if k in out or len(k) >= 5 and k_ in c_ and k_ != c_ or len(c) >= 4 and c_ in k_ and k_ != c_:
                held.add(k)
            if _one_step(k, c) or _one_step(k_, c_):
                near.add(k)
    return sorted(held), sorted(near)


def strict(batch: str, expiry: str, m, product: str = "") -> dict:
    """A number that a person typed to answer a question. Whatever holds a listed number, or could stand for one, is a question again, whatever the expiry says."""
    t = typed(batch, expiry, m, product)
    if not len(m.reg):
        return {**t, "about": []}
    held, near = around(batch, m)
    if t["status"] != "no_match" or not held + near:
        return {**t, "about": sorted({*held, *near})}
    rows = [m.reg.rows[m.reg.index[k][0]] for k in [*near, *held][:2]]
    return {"status": "check", "why": "a listed number is very close to what you typed" if near else "a listed number stands inside what you typed, or the other way round", "candidates": [candidate(e, codes.expiry(expiry)) for e in rows], "about": sorted({*held, *near})}


def answered(one: dict, f: dict, m) -> None:
    """Put the number that a person typed into a line. Until it was typed twice it closes nothing, unless it is on the list: then the line stops at once."""
    was = {k: one[k] for k in ("status", "batch", "expiry", "reasons", "candidates")}
    t = strict(f["batch"], f.get("expiry") or one["expiry"] or "", m, one["product"] or "")
    one.update(was=was, fixed=f, batch=f["batch"], expiry=f.get("expiry") or one["expiry"], about=t["about"])
    if t["status"] != "stop" and (was["status"] != "no_match" or f.get("hot") or t["status"] == "check") and int(f.get("times") or 1) < 2:                 # one slip of a finger must not clear a flagged line
        one.update(again=True, status="check", candidates=t["candidates"] or one["candidates"], reasons=[f"you typed {f['batch']}. Type it once more, so that a typing mistake cannot clear this line"])
    else:
        one.update(status=t["status"], candidates=t["candidates"], reasons=[f"you typed {f['batch']} from the pack", *([t["why"]] if t["why"] else [])])


def _another_row(ln: Line, got: set[str]) -> bool:
    """The place comes from plain OCR. When its number is as long as Patram's and of another kind of count, 913944 and 913947, it may have seen the row beside: signs that look alike are no such difference."""
    if len(got) != 2:
        return False
    a, b = (x.translate(_LOOKS) for x in got)
    return a != b and len(a) == len(b) and a[:-3] == b[:-3] and a[-3:].isdigit() and b[-3:].isdigit()


def _band(i: int, lines: list[Line]) -> tuple[tuple | None, bool]:
    """Where the line stands on the picture, and whether that is only a guess between its neighbours. Plain OCR gives places, Patram gives none."""
    if lines[i].band:
        got = {c for v in lines[i].views.values() if (c := codes.batch(v.get("batch")))}
        return tuple(lines[i].band), len(got) > 1 and any(k != i and lines[i].best("product") == x.best("product") for k, x in enumerate(lines)) or _another_row(lines[i], got)
    a, b = lines[i - 1].band if i else None, lines[i + 1].band if i + 1 < len(lines) else None
    if a and b and 4 < b[0] - a[1] < 6 * (a[1] - a[0]):
        return (int(a[1]), int(b[0])), True
    return None, False


def place(i: int, lines: list[Line]) -> dict:
    """Where a person finds the line on the paper. A number is called the bill's own only if both readers gave it, or if one gave it and it fits the count from the lines on which both agree.
    One reader alone is not enough, not even with an unbroken run: on an invented bill Patram numbered lines 3, 4 and 5 as 1, 2 and 12, and it can count by itself what it shows.
    Otherwise it is the row as read, and the text says so: a position on the screen is no line number (docs/v3/WORKFLOW_DEFECT.md)."""
    def said(ln):
        return {m[0].lstrip("0") for v in ln.views.values() if (m := re.search(r"\d{1,3}", str(v.get("sno") or ""))) and m[0].strip("0")}
    mine, others = said(lines[i]), [said(x) for k, x in enumerate(lines) if k != i]
    names = [x.best("product") for x in lines]
    out = {"row": i + 1, "of": len(lines), "after": names[i - 1] if i else None, "before": names[i + 1] if i + 1 < len(lines) else None}
    both = lambda k: sum(bool(re.search(r"\d", str(v.get("sno") or ""))) for v in lines[k].views.values()) > 1 and len(said(lines[k])) == 1        # noqa: E731
    sure = [(k, int(next(iter(said(x))))) for k, x in enumerate(lines) if both(k)]
    pairs_ = list(zip(sure, sure[1:]))
    rising = all(b > a for (_, a), (_, b) in pairs_) and 2 * sum(b - a == k - i_ for (i_, a), (k, b) in pairs_) >= len(pairs_) and all(b - a - (k - i_) <= 2 for (i_, a), (k, b) in pairs_) and (len(lines) > 1 or [n for _, n in sure] in ([], [1]))      # 10, 5, 3 and 3, 5, 10 are quantities, not line numbers; so is a 10 on a bill with one line
    steps = {n - k for k, n in sure}
    if len(mine) == 1 and rising and (both(i) or steps == {int(next(iter(mine))) - i}) and not any(mine & x for x in others):
        n = next(iter(mine))
        return {**out, "printed": n, "short": n, "text": f"Line {n} on the bill"}
    why = "the readers give two numbers for it, " + " and ".join(sorted(mine, key=int)) if len(mine) > 1 else "no line number was read" if not mine else f"number {next(iter(mine))} was read on more than one line" if any(mine & x for x in others) else "the numbers that were read do not count up" if not rising else f"only one reader gave a number, {next(iter(mine))}"
    return {**out, "printed": None, "short": f"row {i + 1}", "text": f"Row {i + 1} of {len(lines)} as read; {why}"}


def needs(x: dict) -> str | None:
    """What a person still has to do about a line before the page can be complete. Nothing that is flagged is closed by a press alone, except to confirm it.
    type: type the number of the pack. again: the same number once more. confirm: say that the pack shows the listed batch, or type another number. differs: say that the number typed is not the listed one."""
    if x["status"] == "no_match":
        return None
    d = (x.get("decided") or {}).get("decision")
    if x.get("again"):
        return "again"
    if x["status"] == "stop":
        return None if d == "confirmed" else "confirm"
    if (x.get("fixed") or x.get("added")) and x["candidates"]:
        return None if d == "different" else "differs"
    return "type"


def page(bill, m, rows=(), person: dict | None = None, on=guard.ON, lists: dict | None = None) -> dict:
    """``person``: {"fixed": {index: {batch, expiry}}, "added": [{batch, expiry, product}], "counted": {"printed": n}} as it stands in the store. ``lists``: what the app says about its lists."""
    person, lists = person or {}, lists or {}
    b = bill.only("fo")
    a = simple.from_reading(b, m)
    x = guard.look(b, a, m, list(rows), on, simple.judge)
    fixed, own = {int(k): v for k, v in (person.get("fixed") or {}).items()}, [y.line for y in a.lines]
    out, none = [], not len(m.reg)
    for i, y in enumerate(a.lines):
        ln, status, ask = y.line, STATUS[y.says], x.asks.get(i, [])
        month, part = check.expiry(ln, "fo"), check.listed_part(ln, m, "fo") if any(q.guard == "inside" for q in ask) else ""
        near = [candidate(e, month) for e in ([m.reg.rows[k] for k in m.reg.index[part]][:2] if part and y.says == simple.NONE else beside(ln, m) if y.says != simple.NONE or any(q.guard == "near_no_month" for q in ask) else [])]
        why = ([words(y.why, near, any(codes.batch(v.get("batch")) in m.reg.index for v in ln.views.values()))] if y.why else []) + [q.text for q in ask]
        if none:                                                                 # simple.py has nothing to compare with and says NO MATCH: that is no answer
            status, why = "check", ["there is no list to compare this line with"]
        alone = [] if len(ln.views) > 1 or not a.lines else ["only plain OCR gave this line, Patram did not"] if "o" in ln.views else ["only Patram gave this line, plain OCR did not"]
        band, guess = _band(i, own)
        at = place(i, own)
        one = {"index": i, "sno": ln.best("sno"), "no": at["short"], "place": at, "product": y.product or None, "batch": y.batch or None, "expiry": y.expiry or None, "qty": ln.best("qty"), "status": "check" if ask and status == "no_match" else status,
               "evaluated": y.says, "reasons": why, "notes": alone + [q.text for q in x.tells.get(i, [])], "guards": [q.guard for q in ask],
               "candidates": near,
               "readings": {v: r.get("batch") for v, r in ln.views.items()}, "views": {NAME[v]: {k: r.get(k) for k in ("sno", "product", "batch", "expiry", "qty", "amount")} for v, r in sorted(ln.views.items())},
               "band": band, "place_is_a_guess": guess, "strip": None, "span": next((v.span for v in ln.views.values() if v.span), None) if not guess else None}
        if i in fixed:
            answered(one, fixed[i], m)
        out.append(one)
    aside = set()
    for k, v in enumerate(x.rows if "left_out" in on else []):                       # not shown as a line by either rule, but its number is listed or close to it: then it has to be answered like a line
        t = strict(v.get("batch") or "", v.get("expiry") or "", m, v.get("product") or "") if codes.batch(v.get("batch")) else {"status": "no_match"}
        if t["status"] == "no_match":
            continue
        aside.add(k)
        cells = {c: v.get(c) for c in ("sno", "product", "batch", "expiry", "qty", "amount")}
        out.append({"index": ASIDE + k, "sno": None, "no": f"extra {k + 1}", "place": {"row": None, "of": len(own), "after": None, "before": None, "printed": None, "short": f"extra {k + 1}", "text": "A row that only plain OCR saw"},
                    "product": cells["product"] or None, "batch": cells["batch"] or None, "expiry": cells["expiry"] or None, "qty": cells["qty"], "status": t["status"], "evaluated": None, "aside": True,
                    "reasons": ["plain OCR saw this row, and the app did not take it for a medicine line", *([t["why"]] if t["why"] else [])], "notes": [], "guards": ["left_out"], "candidates": t["candidates"], "readings": {"o": cells["batch"]},
                    "views": {NAME["o"]: cells}, "band": tuple(v.band) if v.band else None, "place_is_a_guess": False, "strip": None, "span": None})
        if ASIDE + k in fixed:
            answered(out[-1], fixed[ASIDE + k], m)
    for k, f in enumerate(person.get("added") or []):
        if f.get("gone"):
            continue
        t = strict(f.get("batch", ""), f.get("expiry", ""), m, f.get("product", ""))
        out.append({"index": ADDED + k, "sno": f"added {k + 1}", "no": f"added {k + 1}", "place": {"row": None, "of": len(own), "after": None, "before": None, "printed": None, "short": f"added {k + 1}", "text": f"Line that you added, number {k + 1}"},
                    "product": f.get("product") or None, "batch": f.get("batch") or None, "expiry": f.get("expiry") or None, "qty": None, "status": t["status"], "evaluated": None,
                    "reasons": ["a person typed this line, because neither reader had it", *([t["why"]] if t["why"] else [])], "notes": [], "guards": [], "candidates": t["candidates"], "readings": {"h": f.get("batch") or None},
                    "views": {NAME["h"]: {k_: f.get(k_) or None for k_ in ("product", "batch", "expiry")}}, "band": None, "place_is_a_guess": False, "strip": None, "span": None, "added": True, "about": t["about"]})
        if f.get("fixed"):
            answered(out[-1], f["fixed"], m)
        elif t["status"] == "check":
            out[-1].update(again=True, reasons=[f"you typed {f.get('batch') or 'no number'}, and {t['why']}. Type the number once more"] if f.get("batch") else out[-1]["reasons"])
    n, shown = len(a.lines), sum(not z.get("aside") or z["status"] != "no_match" for z in out)      # a row beside the lines that is no medicine after all fills no gap in the count
    must = a.count_page or bool(x.page)
    why = ([a.why_count] if a.why_count else []) + [q.text + "." for q in x.page]
    counted = person.get("counted") or None
    missing = max(0, int(counted["printed"]) - shown) if counted else 0
    sure = complete.assess(b)
    r = {"doc_id": b.doc_id, "system": "simple", "lines": out, "read": n, "shown": shown, "count_page": must, "evaluated_count": a.count_page, "why_count": why, "count_notes": [q.text + "." for q in x.page_tells], "counted": counted, "missing": missing,
         "rows_proven": bool(n) and (not must or counted is not None) and not missing, "proof": sure.by, "problems": sure.problems if n else [], "coverage": NO_LIST.lower() if none else m.reg.coverage, "list_size": len(m.reg), "no_list": none, "gaps": guard.gaps(own),
         "other_rows": [{k: v.get(k) for k in ("product", "batch", "expiry", "amount")} for k, v in enumerate(x.rows) if k not in aside],
         "readers": {"Patram": sum("f" in z.views for z in own), "plain OCR": sum("o" in z.views for z in own)},
         "versions": {"system": f"simple, product/simple.py {SHA}", "guard": f"{guard.VERSION}, asking: {', '.join(sorted(on)) or 'none'}", "list": f"{lists.get('mark') or 'no mark'}, newest month {m.reg.as_of if not none else 'none'}"},
         "warnings": check.plain([w for w in b.warnings if not w.startswith(("o: ", "p: "))]) + [w for w in lists.get("notes", []) if w]}
    probs = [[c.logprob for v, z in ln.views.items() if v == "f" and (c := z.cells.get("batch")) and c.value] for ln in own]
    if own and any(probs) and all(lp is None for p in probs for lp in p):
        r["warnings"].append(check.NO_DOUBT)
    return settle(r)


def settle(r: dict, decided=lambda x: None) -> dict:
    """What is still open on the page, and the sentence on top. ``decided``: what a person said about a line."""
    for x in r["lines"]:
        x["decided"] = decided(x)
        x["needs"] = needs(x)
    none, stop = r["no_list"], [x for x in r["lines"] if x["status"] == "stop"]
    look = [x for x in r["lines"] if x["status"] == "check"]
    r["to_look_at"] = [x["index"] for x in r["lines"] if x["needs"]]
    r["to_count"], n, said = r["count_page"] and r["counted"] is None, r["shown"], lambda k: f"{k} line{'s' if k != 1 else ''}"
    r["open"] = len(r["to_look_at"]) + r["to_count"] + r["missing"]
    if none:
        r["status"], r["headline"] = "cannot_check", f"CANNOT CHECK: {NO_LIST}, so nothing can be compared."
    elif not n:
        r["status"], r["headline"] = "cannot_check", "CANNOT CHECK: no medicine line could be read on this page. Take a sharper photo of the whole table, or type the lines below."
    elif stop:
        r["status"], r["headline"] = "stop", f"STOP SALE: {said(len(stop))} on the failed list. Compare the pack, and keep it apart until you have."
    elif look:
        r["status"], r["headline"] = "check", f"CHECK BY EYE: {len(look)} of {said(n)}."
    elif not r["rows_proven"]:
        r["status"], r["headline"] = "check", "COUNT THE LINES: a line of this bill may not be on the screen."
    else:
        r["status"], r["headline"] = "no_match", f"No match in the lists held ({r['coverage']}) for the {said(n)} read."
    if r["status"] in ("stop", "check") and not r["rows_proven"] and (stop or look):
        r["headline"] += " Count the lines as well: one may not be on the screen."
    sure = [x for x in r["lines"] if x["decided"] and x["decided"]["decision"] == "confirmed" and x["status"] == "stop"]
    r["confirmed"] = len(sure)
    if sure:                                                                     # found by a person: it stays on top, whatever else is open or answered
        r["status"], r["headline"] = "stop", f"STOP SALE: you confirmed {len(sure)} failed batch{'es' if len(sure) > 1 else ''}. Keep the packs apart and tell your supplier."
    r["ruled_out"] = sum(bool(x.get("was")) and x["was"]["status"] != "no_match" and x["status"] != "stop" and not x["needs"] for x in r["lines"])
    r["cannot_verify"] = sum((x["decided"] or {}).get("decision") == "unverified" for x in r["lines"] if x["needs"])
    r["finished"] = r["status"] != "cannot_check" and not r["open"]
    r["state"] = "complete" if r["finished"] else "not checked" if r["status"] == "cannot_check" else "open"
    return r
