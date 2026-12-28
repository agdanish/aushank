#!/usr/bin/env python3
"""EXPLORATORY. What does Patram 1.5 contribute, and what does each other part add? Recorded replies only, no model is called.

  .venv/bin/python scripts/v3/contribution.py blind      V1's 68 real test bills, each printed line once (seen before)          results/v3/contribution_blind.json
  .venv/bin/python scripts/v3/contribution.py tuning     V1's 64 real tuning bills (thresholds come from them)                  results/v3/contribution_tuning.json
  .venv/bin/python scripts/v3/contribution.py invented   the 100 invented test pages of V1 (seen before)                        results/v3/contribution_invented.json
  .venv/bin/python scripts/v3/contribution.py v2         once, only after results/rigour/v2_comparison.json is written          results/v3/contribution_v2.json

The unit is the page. Brackets: 95% from drawing whole pages again, 4,000 times, seed 1. Each step is also tested by the exact two-sided sign test over pages. Many figures, no correction for their number.
Counting is that of the frozen scripts/v3/v3_on_bills.py: rungs 3, 4, 6 and 7 are its own output (function ``one``), the others go through the same steps with its ``pairs`` and ``pointed_beside``.

LADDER   slips: a printed line whose true batch is on the list is let through or not shown, and nothing points a person to it. work: rows a person has to look at; a page to be counted costs all its printed rows
  1 OCR exact           plain OCR, the number letter for letter on the list. A line without a number goes to a person, in every rung
  2 OCR fuzzy           plain OCR, one edit and the expiry, a part of the number counts
  3 Patram exact        one look at the page            4 Patram fuzzy     the same look, one edit and the expiry
  5 both, no page rule  the numbers of Patram and OCR, one edit and the expiry, a part of the OCR number counts
  6 simple              rung 5, and the page is counted when neither the sums nor the numbers of rows of the two readers agree
  7 V1 app              more looks where V1 asks for them, V1's doubt rule, the page is counted when V1's arithmetic does not prove it
  8 OCR + sums          rung 2, and the page is counted when the sums do not agree. NOT OCR alone: the totals below the table were read by Patram, and what OCR read below the table was not recorded. So a rung
                        "OCR as the only reader, with a page rule" cannot be computed fairly. This one is the nearest: OCR reads the table, Patram the totals. V1's arithmetic (complete.assess) refuses a page
                        without a table from Patram, so OCR's rows are handed to it in Patram's place
  OCR alone is taken from the recorded OCR reply itself, as the reader treats it when Patram gave nothing. In V1's own tables the OCR rows had been laid beside Patram's before they were counted.
  Thresholds: real bills as in v3_on_bills.py, OCR fuzzy from V1's tuning bills (results/summary.json); invented pages from the 60 invented calibration pages. The rungs do not contain one another: 3 does not
  contain 2, and 7 does not contain 6. ``same_budget``: thresholds moved after the fact as low as the work allows (v3_on_bills.at_budget). None: counting pages alone costs more
READING  by printed line. A row that is not shown is wrong. Not counted: a field without a label, and amounts on V1's invented vouchers and handwritten registers, which print none
  either        at least one reader has it right. An upper limit, no system: nobody tells which of the two is right. line: every labelled one of batch, expiry, amount; either_reader_whole_line: one reader has all
                three right; either: each of the three is right in one of the two
  together      batch numbers, Patram right or wrong against OCR right or wrong. phi above 0 and an odds ratio above 1: the errors go together. Below: they avoid each other. rescued: of the lines that one reader
                has wrong, the share that the other has right
KINDS    of a wrong batch number, the first that fits: row missing; another cell (a tax code of 4, 6 or 8 digits from a chapter of medicines, cosmetics or devices, the expiry, quantity or amount of the row, or a
         value that the code takes for no batch number); number of another row; blank; stuck on (the true number whole, two or more characters beside it); look-alike (only characters of the frozen table);
         lost or added (nothing else happened); other character (only changed, at most two); other text
Examples come from invented pages, or from bills that passed results/rigour/v1_gate.json, one for a page. For V2 there are none.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import Counter
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]

import numpy as np                                                                # noqa: E402

import v3_on_bills as b                                                           # noqa: E402  frozen, read only
from aushank import codes, complete, data, mock, parse                            # noqa: E402
from aushank import evaluation as ev                                              # noqa: E402
from aushank.methods import BY_NAME, Method, _exact                               # noqa: E402
from aushank.reader import Reader                                                 # noqa: E402
from aushank.schema import Line                                                   # noqa: E402
from aushank.synth.bills import ORDERS                                            # noqa: E402
from metrics import apart, draws, kind, share                                     # noqa: E402
from v3 import pipeline                                                           # noqa: E402

b.Replay = b.v2.Replay = lru_cache(maxsize=4)(b.Replay)                           # a recording is read from disk once, not four times a page. It is only read
LADDER = ("1 OCR exact", "2 OCR fuzzy", "3 Patram exact", "4 Patram fuzzy", "5 both, no page rule", "6 simple", "7 V1 app")
EXTRA = "8 OCR + sums"
FROZEN = {"3 Patram exact": "patram", "4 Patram fuzzy": "patram, fuzzy", "6 simple": "simple", "7 V1 app": "app"}
BESIDE = (("6 simple", "2 OCR fuzzy"), ("6 simple", EXTRA), ("4 Patram fuzzy", "2 OCR fuzzy"), ("3 Patram exact", "1 OCR exact"), ("6 simple", "4 Patram fuzzy"), (EXTRA, "2 OCR fuzzy"))
FIELDS, BUDGETS = ("batch", "expiry", "amount"), (1, 2, 3, 5)
OCR_EXACT = Method("ocr_exact", "OCR, exact", "o", _exact("o"))
TAX = re.compile(r"(?:21|22|30|33|34|38|39|40|90|96)\d\d(?:\d\d){0,2}")
KINDS = ("row missing", "another cell", "number of another row", "blank", "stuck on", "look-alike", "lost or added", "other character", "other text")


# ---- the pages -------------------------------------------------------------------------------------------------------------------
def bills(split: str) -> list:
    """As v3_on_bills.seen: the blind ones without the 13 doubled label rows."""
    twice = json.loads((ROOT / "results/rigour/method_rescore.json").read_text(encoding="utf-8"))["phantom_rows"]
    docs = [d for x in split.split("+") for d in data.load("bills", x, to="nobody") if d.truth["lines"]]
    for d in docs:
        d.truth["lines"] = [x for i, x in enumerate(d.truth["lines"]) if i + 1 not in twice.get(d.doc_id, [])]
    return docs


def v2_bills() -> tuple[list, dict]:
    """The bills of v3_on_bills.score, chosen by the same steps, which stand inside that function."""
    b.must_fit()
    final = ROOT / "v2/labels/final.json"
    if not b.committed(final):
        sys.exit("REFUSED: V2's labels are not committed")
    typed, left, docs = json.loads(final.read_text(encoding="utf-8"))["bills"], {}, []
    old = {b.v2.key(r["truth"]["lines"]): r["doc_id"] for r in data.rows("bills") if r["truth"]["lines"]}
    for d in sorted(data.load("bills", "blind", root=ROOT / "v2", to="nobody"), key=lambda d: d.doc_id):
        x = typed.get(d.doc_id)
        if x is None or x["other"] or not x["lines"]:
            left[d.doc_id] = "not typed" if x is None else x["other"] or "no lines"
            continue
        d.truth["lines"] = [{"sno": None, "product": None, "batch": None if q or not n else n, "expiry": e or None, "qty": None, "amount": a or None} for n, e, a, q in x["lines"]]
        k = b.v2.key(d.truth["lines"])
        if k in old:
            left[d.doc_id] = f"the same lines as {old[k]}"
            continue
        old[k] = d.doc_id
        docs.append(d)
    return docs, left


def setting(what: str) -> tuple:
    """(registry, channel, policy) and the thresholds. For invented pages the ones from invented calibration pages are put in place of those from real bills."""
    v1 = json.loads((ROOT / "results/summary.json").read_text(encoding="utf-8"))["sets"]["synthetic" if what == "invented" else "bills"]["methods"]
    taus = {"ocr_exact": 0.0, "ocr_part": v1["ocr_part"]["threshold"]}
    if what == "invented":
        old = json.loads((ROOT / "results/v3/decide_test.json").read_text(encoding="utf-8"))["methods"]
        b.s.TAUS.update({k: old[k]["threshold"] for k in ("fo_part", "fo_linkage")})
        b.APP_TAU = v1["lean"]["threshold"]
        return b.s.setting(), {**taus, "fo_part": b.s.TAUS["fo_part"], "near_expiry": b.s.TAUS["near_expiry"], "lean": b.APP_TAU}
    return b.tools(), {**taus, "fo_part": b.s.TAUS["fo_part"], "near_expiry": b.s.TAUS["near_expiry"], "lean": b.APP_TAU}


# ---- one page --------------------------------------------------------------------------------------------------------------------
def system(reading, me: Method, truth: dict, tau: float, counted: bool, t) -> dict:
    """Slips and work of one system on one page, step by step as in v3_on_bills.one."""
    n = len(truth["lines"])
    trials, idle = mock.run(reading, truth, [me], *t)
    miss = [bool(w) and not b.pointed_beside(reading, me, truth, x.line, tau, t) for w, x in zip(mock.missed(trials, tau), trials)]
    lost = [w and x.omitted for w, x in zip(miss, trials)]
    eye = int(mock.reviewed(idle, tau).sum())
    return {"slips": float(sum(w and not (g and counted) for w, g in zip(miss, lost))), "missed": float(sum(miss)), "row_not_shown": sum(lost), "eye_checks": eye,
            "needs": {"listed": [[float(x.need), bool(x.stop), bool(x.omitted and counted)] for x in trials], "innocent": [[float(x.need), bool(x.stop)] for x in idle if not x.on_list]},
            "work": n if counted else eye, "page_to_count": counted}


def what_happened(true: str, raw: str | None, row, others: set[str]) -> str:
    """The kind of a wrong batch number. ``row``: the printed line; ``others``: the numbers of the other printed rows."""
    text, read = codes.plain(raw or "").strip(), codes.batch(raw)
    bare = re.sub(r"[^0-9A-Za-z]", "", text).upper()
    if not bare or codes.is_null(raw):
        return "blank"
    beside = codes.expiry(text) is not None and codes.expiry(text) == codes.expiry(row.get("expiry")) or any(row.get(f) and ev._right(f, row.get(f), text) for f in ("qty", "amount"))
    if read is None or TAX.fullmatch(bare) or beside:
        return "another cell"
    if read in others:
        return "number of another row"
    k = kind(true, read)
    if k == "other character":
        return k if sum(x != y for x, y in zip(true, read)) <= 2 else "other text"
    return {"lost": "lost or added", "added": "lost or added", "mixed": "other text"}.get(k, k)


def lines_of_page(printed: list, readers: dict[str, list], columns) -> list[dict]:
    """For every printed line and reader: which fields are right, and what became of a wrong batch number."""
    at = {w: b.pairs(printed, shown) for w, shown in readers.items()}
    numbers, out = [codes.batch(x.get("batch")) for x in printed], []
    for i, x in enumerate(printed):
        fields = [f for f in columns if x.get(f) and (f != "batch" or numbers[i])]
        one = {"fields": fields, "printed": x.get("batch")}
        for w, shown in readers.items():
            y = shown[at[w][i]] if i in at[w] else None
            one[w] = {"right": {f: y is not None and ev._right(f, x.get(f), y.get(f)) for f in fields}, "read": y.get("batch") if y is not None else None,
                      "kind": None if "batch" not in fields else "row missing" if y is None else "right" if ev._right("batch", x.get("batch"), y.get("batch")) else
                      what_happened(numbers[i], y.get("batch"), x, {c for k, c in enumerate(numbers) if c and k != i})}
        out.append(one)
    return out


def facts(d, tape: Path, t, taus: dict) -> dict | None:
    frozen = b.one(d, tape, t)
    if frozen is None:
        return None
    r = Reader(b.Replay(None, tape, "replay"), pipeline.config())
    whole = r.read([d])[0]
    o = r.last_replies[0].get("o")
    ocr = replace(whole, lines=r._add_witness([], parse.witness_lines(o) if o is not None and not o.error else []), rows_in_reply=0)
    both = whole.only("fo")
    truth = {"doc_id": d.doc_id, "lines": d.truth["lines"]}
    handed = replace(ocr, lines=[Line(i, {"f": x.views["o"]}, x.band) for i, x in enumerate(ocr.lines)])
    proven = bool(ocr.lines) and complete.assess(handed).proven
    part, f, n_o = b.s.RULES[1], sum("f" in x.views for x in both.lines), sum("o" in x.views for x in both.lines)
    count = not (bool(both.lines) and complete.assess(both).proven or f == n_o and f > 0)
    res = {"page": d.doc_id, "printed": frozen["printed"], "recalls": frozen["recalls"], **{k: frozen[v] for k, v in FROZEN.items()},
           "1 OCR exact": system(ocr, OCR_EXACT, truth, taus["ocr_exact"], False, t), "2 OCR fuzzy": system(ocr, BY_NAME["ocr_part"], truth, taus["ocr_part"], False, t),
           "5 both, no page rule": system(both, part, truth, taus["fo_part"], False, t), EXTRA: system(ocr, BY_NAME["ocr_part"], truth, taus["ocr_part"], not proven, t)}
    again = {"6 simple": system(both, part, truth, taus["fo_part"], count, t), "3 Patram exact": system(both.only("f"), BY_NAME["plain"], truth, 0.0, False, t)}
    res["same_steps_as_frozen"] = all(again[k][q] == res[k][q] for k in again for q in ("slips", "work", "missed", "eye_checks"))
    printed = mock.truth_lines(truth)
    columns = [q for q in FIELDS if q in ORDERS.get(d.truth.get("layout"), FIELDS)]
    readers = {"patram": mock.shown_lines(both.only("f").lines, "f"), "ocr": mock.shown_lines(ocr.lines, "o")}
    res["lines"] = lines_of_page(printed, readers, columns)
    res["rows"] = {w: len(x) for w, x in readers.items()}
    return res


# ---- all pages -------------------------------------------------------------------------------------------------------------------
def four(pr, po) -> dict:
    """Right and wrong of two readers on the same lines: phi and the odds ratio with half a line added to every cell."""
    a, q, c, z = (float(np.sum(x)) for x in (pr & po, pr & ~po, ~pr & po, ~pr & ~po))
    return four_of(a, q, c, z)


def four_of(a: float, q: float, c: float, z: float) -> dict:
    side = (a + q) * (c + z) * (a + c) * (q + z)
    return {"phi": (a * z - q * c) / side ** 0.5 if side > 0 else float("nan"), "odds_ratio": (a + 0.5) * (z + 0.5) / ((q + 0.5) * (c + 0.5)),
            "patram_wrong_rescued": 100 * c / (c + z) if c + z else float("nan"), "ocr_wrong_rescued": 100 * q / (q + z) if q + z else float("nan")}


def _num(x: float, digits: int = 2):
    return None if not np.isfinite(x) else round(float(x), digits)


def together(rows: list[dict], pick: np.ndarray) -> dict:
    cells = np.array([[sum(p == x and o == y for p, o in v) for x, y in ((1, 1), (1, 0), (0, 1), (0, 0))] for r in rows for v in [[(x["patram"]["right"]["batch"], x["ocr"]["right"]["batch"]) for x in r["lines"] if "batch" in x["fields"]]]], float)
    a, q, c, z = cells.sum(0)
    now, drawn = four_of(a, q, c, z), [four_of(*x) for x in cells[pick].sum(1)]
    n = a + q + c + z
    inside = float(sum((c_ + z_) * (q_ + z_) / (a_ + q_ + c_ + z_) for a_, q_, c_, z_ in cells if a_ + q_ + c_ + z_))
    out = {"lines": int(n), "both_right": int(a), "only_patram_right": int(q), "only_ocr_right": int(c), "both_wrong": int(z), "both_wrong_if_independent": _num((c + z) * (q + z) / n), "both_wrong_if_independent_inside_each_page": _num(inside)}
    for k, v in now.items():
        x = np.array([w[k] for w in drawn], float)
        x = x[np.isfinite(x)]
        out[k] = {"value": _num(v), "low": _num(np.quantile(x, 0.025)) if len(x) else None, "high": _num(np.quantile(x, 0.975)) if len(x) else None}
    p = out["phi"]
    out["verdict"] = "go together" if p["low"] is not None and p["low"] > 0 else "avoid each other" if p["high"] is not None and p["high"] < 0 else "no direction shown"
    return out


def reading(rows: list[dict], pick: np.ndarray) -> dict:
    out: dict = {}
    count = lambda say, over: ([sum(bool(say(x)) for x in r["lines"] if over(x)) for r in rows], [sum(1 for x in r["lines"] if over(x)) for r in rows])      # noqa: E731
    got = {"patram": lambda x, f: x["patram"]["right"][f], "ocr": lambda x, f: x["ocr"]["right"][f], "either": lambda x, f: x["patram"]["right"][f] or x["ocr"]["right"][f]}
    for f in FIELDS:
        c = {w: count(lambda x, g=g, f=f: g(x, f), lambda x, f=f: f in x["fields"]) for w, g in got.items()}
        out[f] = {**{w: share(*v, pick) for w, v in c.items()}, "patram_minus_ocr": apart(*c["patram"], *c["ocr"], pick), "either_minus_patram": apart(*c["either"], *c["patram"], pick)}
    c = {w: count(lambda x, g=g: all(g(x, f) for f in x["fields"]), lambda x: x["fields"]) for w, g in got.items()}
    c["either_reader_whole_line"] = count(lambda x: any(all(x[w]["right"].values()) for w in ("patram", "ocr")), lambda x: x["fields"])
    out["line"] = {**{w: share(*v, pick) for w, v in c.items()}, "patram_minus_ocr": apart(*c["patram"], *c["ocr"], pick), "either_minus_patram": apart(*c["either"], *c["patram"], pick)}
    return out


def kinds(rows: list[dict]) -> dict:
    out = {}
    for me, other in (("patram", "ocr"), ("ocr", "patram")):
        wrong = [x for r in rows for x in r["lines"] if "batch" in x["fields"] and not x[me]["right"]["batch"]]
        out[me] = {"wrong": len(wrong), "the_other_reader_is_right": sum(x[other]["right"]["batch"] for x in wrong),
                   "by_kind": {k: {"wrong": len(v), "the_other_reader_is_right": sum(x[other]["right"]["batch"] for x in v)} for k in KINDS if (v := [x for x in wrong if x[me]["kind"] == k])}}
    return out


def only_one(rows: list[dict], may_show) -> dict:
    """What one reader has right and the other has not: counts for each field, and at most five numbers to look at, one for a page."""
    out = {}
    for me, other in (("patram", "ocr"), ("ocr", "patram")):
        mine = {f: sum(f in x["fields"] and x[me]["right"][f] and not x[other]["right"][f] for r in rows for x in r["lines"]) for f in FIELDS}
        cases = [(r["page"], x) for r in rows for x in r["lines"] if "batch" in x["fields"] and x[me]["right"]["batch"] and not x[other]["right"]["batch"]]
        first = {p: x for p, x in reversed(cases) if may_show(p)}
        out[f"{me} right, {other} wrong"] = {"lines": mine, f"what {other} did to the batch number": dict(Counter(x[other]["kind"] for _, x in cases).most_common()), "pages": len({p for p, _ in cases}),
                                             "examples": [{"page": p, "printed": x["printed"], f"{me}_read": x[me]["read"], f"{other}_read": x[other]["read"], "kind": x[other]["kind"]} for p, x in sorted(first.items())[:5]]}
    return out


def summary(rows: list[dict], may_show=lambda page: False) -> dict:
    pick, names = draws(len(rows)), (*LADDER, EXTRA)
    n, k = [r["printed"] for r in rows], [r["recalls"] for r in rows]
    test = lambda x, y: {q: b.s.compare(rows, lambda r: r[x][q], lambda r: r[y][q]) for q in ("slips", "work")}         # noqa: E731
    return {"pages": len(rows), "printed_rows": sum(n), "recalls": sum(k),
            "ladder": {z: {"slips": share([r[z]["slips"] for r in rows], k, pick), "work": share([r[z]["work"] for r in rows], n, pick), "pages_with_a_slip": sum(r[z]["slips"] > 0 for r in rows), "slips_because_the_row_is_not_shown": int(sum(r[z]["row_not_shown"] for r in rows if not r[z]["page_to_count"])),
                           "pages_to_count": sum(r[z]["page_to_count"] for r in rows)} for z in names},
            "each_step": {f"{y} against {x}": test(y, x) for x, y in zip(LADDER, LADDER[1:])}, "beside": {f"{x} against {y}": test(x, y) for x, y in BESIDE},
            "same_budget": {f"at most {q} rows of 100": {z: b.at_budget(rows, z, q) for z in names} for q in BUDGETS},
            "reading": reading(rows, pick), "together": together(rows, pick), "kinds": kinds(rows), "only_one_is_right": only_one(rows, may_show),
            "rows_shown": {w: {"fewer than printed": sum(r["rows"][w] < r["printed"] for r in rows), "more": sum(r["rows"][w] > r["printed"] for r in rows)} for w in ("patram", "ocr")},
            "same_steps_as_frozen": all(r["same_steps_as_frozen"] for r in rows)}


def against_file(rows: list[dict], what: str) -> dict:
    """The four frozen rungs against the file that v3_on_bills.py wrote."""
    f, name = {"blind": (ROOT / "results/v3/v3_on_seen_bills.json", "blind, each line once"), "tuning": (ROOT / "results/v3/v3_on_seen_bills.json", "tuning"), "v2": (b.OUT, None)}.get(what, (None, None))
    if f is None or not f.exists():
        return {"file": None}
    old = json.loads(f.read_text(encoding="utf-8"))
    old = old[name] if name else old
    here = {v: [sum(r[k]["slips"] for r in rows), sum(r[k]["work"] for r in rows)] for k, v in FROZEN.items()}
    there = {v: [old[v]["slips"], old[v]["work"]] for v in FROZEN.values()}
    return {"file": str(f.relative_to(ROOT)), "agrees": here == there and len(rows) == old["bills"], "here": here, "there": there}


# ---- on screen --------------------------------------------------------------------------------------------------------------------
def _f(x: dict) -> str:
    return "none" if x["per_100"] is None else f"{x['count']:4.0f} = {x['per_100']:.1f} ({x['low']:.1f}, {x['high']:.1f})"


def table(r: dict, title: str) -> list[str]:
    t = [f"EXPLORATORY  {title}: {r['pages']} pages, {r['printed_rows']} printed rows, {r['recalls']} recalls", f"{'':22s}{'slips = per 100':28s}{'rows to look at = per 100':28s}step: slips, p; work, p"]
    step = {k.split(" against ")[0]: v for k, v in r["each_step"].items()}
    for z, x in r["ladder"].items():
        s = step.get(z)
        t.append(f"  {z:20s}{_f(x['slips']):28s}{_f(x['work']):28s}" + ("" if not s else "; ".join(f"{s[q]['difference_per_100']:+.1f} ({s[q]['low']:.1f}, {s[q]['high']:.1f}) p {s[q]['p']:.3f}" for q in ("slips", "work"))))
    t += [f"  beside: {k}: " + "; ".join(f"{q} {v[q]['difference_per_100']:+.1f} ({v[q]['low']:.1f}, {v[q]['high']:.1f}) p {v[q]['p']:.3f}" for q in ("slips", "work")) for k, v in r["beside"].items()]
    t += [f"  {k}: " + ", ".join(f"{z[0]}: {'none' if x is None else int(x['slips'])}" for z, x in v.items()) for k, v in r["same_budget"].items()]
    t += [f"  reading {f:8s}" + "  ".join(f"{w} {x[w]['per_100']} ({x[w]['low']}, {x[w]['high']})" for w in ("patram", "ocr", "either") ) + f"  patram minus ocr {x['patram_minus_ocr']['difference']} ({x['patram_minus_ocr']['low']}, {x['patram_minus_ocr']['high']})" for f, x in r["reading"].items()]
    g = r["together"]
    t += [f"  batch: both right {g['both_right']}, only Patram {g['only_patram_right']}, only OCR {g['only_ocr_right']}, both wrong {g['both_wrong']} (independent {g['both_wrong_if_independent']}, page by page {g['both_wrong_if_independent_inside_each_page']}): {g['verdict']}",
          "  " + "; ".join(f"{k} {g[k]['value']} ({g[k]['low']}, {g[k]['high']})" for k in ("phi", "odds_ratio", "patram_wrong_rescued", "ocr_wrong_rescued"))]
    t += [f"  {w} wrong {x['wrong']}, other right {x['the_other_reader_is_right']}: " + ", ".join(f"{k} {v['wrong']}/{v['the_other_reader_is_right']}" for k, v in x["by_kind"].items()) for w, x in r["kinds"].items()]
    t += [f"  {k}: {v['lines']}" for k, v in r["only_one_is_right"].items()]
    return t + [f"  same steps as the frozen program: {r['same_steps_as_frozen']}; its file: {r['check'].get('agrees', 'none')}"]


def main() -> int:
    what = (sys.argv[1:2] or [""])[0]
    if what not in ("blind", "tuning", "invented", "v2") or len(sys.argv) > 2:
        sys.exit(__doc__)
    out, left, cache = ROOT / f"results/v3/contribution_{what}.json", {}, os.environ.get("CONTRIBUTION_CACHE")       # a folder for finished pages while the summary is worked on. Never for V2
    if what == "v2":
        if not (ROOT / "results/rigour/v2_comparison.json").exists():
            sys.exit("REFUSED: results/rigour/v2_comparison.json is not there. V2 is scored first")
        if out.exists():
            sys.exit("REFUSED: computed already. The result stands")
        docs, left = v2_bills()
        tape, cache = b.V2TAPE, None
    elif what == "invented":
        docs, tape = [d for d, *_ in b.s.pages("seen")], ROOT / "results/recordings/synthetic-test.jsonl"
    else:
        docs, tape = bills({"blind": "blind", "tuning": "dev+holdout"}[what]), ROOT / f"results/recordings/bills-{'blind' if what == 'blind' else 'dev-holdout'}.jsonl"
    os.nice(max(0, 15 - os.nice(0)))
    t, taus = setting(what)
    rows = []
    for d in docs:
        f = Path(cache) / f"contribution-{what}-{d.doc_id}.json" if cache else None
        r = json.loads(f.read_text(encoding="utf-8")) if f and f.exists() else facts(d, tape, t, taus)
        if f and not f.exists():
            f.write_text(json.dumps(r), encoding="utf-8")
        if r:
            rows.append(r)
        else:
            left[d.doc_id] = "not read"
    if not rows:
        sys.exit("nothing is recorded")
    gate = json.loads((ROOT / "results/rigour/v1_gate.json").read_text(encoding="utf-8"))["pages"]
    may = (lambda p: True) if what == "invented" else (lambda p: False) if what == "v2" else (lambda p: gate.get(p, {}).get("pass") is True)
    r = {"what": __doc__.splitlines()[0], "kind": "exploratory" + ("" if what == "v2" else ", on pages that were seen before"), "definitions": __doc__, "thresholds": taus, "left_out": left, **summary(rows, may), "check": against_file(rows, what),
         "pages_one_by_one": {q["page"]: {z: [q[z]["slips"], q[z]["work"]] for z in (*LADDER, EXTRA)} for q in rows}}
    out.write_text(json.dumps(r, indent=1), encoding="utf-8")
    print("\n".join(table(r, what)))
    print("left out:", left or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
