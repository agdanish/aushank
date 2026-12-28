#!/usr/bin/env python3
"""EXPLORATORY. A compact set of extra measures of V3 and the simple systems on the same recorded pages. No model is called.

  .venv/bin/python scripts/v3/metrics.py seen           the 100 invented test pages of V1 (seen before, bf16)         results/v3/metrics_seen.json
  .venv/bin/python scripts/v3/metrics.py development    the 60 challenge pages for development (8 bits)               results/v3/metrics_development.json
  .venv/bin/python scripts/v3/metrics.py confirm        locked and reserved pages, once, only after results/v3/confirm.json is written      results/v3/metrics_confirm.json

Written after the seen and the development pages had been looked at, many figures, no correction for their number. Nothing here replaces scripts/v3/v3_score.py.
The unit is the page. Brackets are 95% intervals from drawing whole pages again, 4,000 times, seed 1, the same draws for every figure, so differences are paired. Where nothing was counted at all such
an interval is empty of meaning ("0 to 0"); then ``pages_at_most`` says what share of pages could still have it (95%, one-sided).
Pictures and readings are those of v3_score.one: the simple systems see the page as it is, V3 its own picture. A printed line and a shown line are the same row when aushank.mock.pairs says so.

A. READING
  patram        one look at the page, nothing else                 ocr      plain OCR alone
  v3            the lines that v3/pipeline.py shows (pipeline.answer): lines "not on paper" taken out, rows joined. Where the two readers differ, V3 shows Patram's value
  v3_scored     the same with every line left in. This is what scripts/v3/v3_score.py measures: it compares ``id`` of the lines "not on paper" with the lines of a second copy, so none is ever taken out there.
                Both are given, because they differ (seen on the development pages, 27 December 2026). "check" in the file compares v3_scored with the file of v3_score.py
  exact         of 100 printed values, how many are shown right. A row that is not shown is wrong. A field that the page does not print is not counted. Batch: letters and digits; expiry: the month; amount: to one paisa
                Vouchers and handwritten registers of V1's generator print no amount, though the truth file holds one: it is not counted there. (aushank.evaluation.fields counts it as wrong)
  legible       the same for batch numbers that can be read by eye at all (the truth says so)
  cer           character errors of the batch number (changed, lost, added) per 100 printed characters, on the rows that are shown. A row shown without a number has lost all its characters. It can pass 100
  line          rows of which batch, expiry and amount are all right
  not_shown     printed rows without a shown row.   not_printed   shown rows that nobody printed.   rows_right    pages with as many rows shown as printed
B. DECISION   mock recall: each printed line in turn has its true batch on a copy of the list (as in v3_score)
  patram_exact, ocr_exact    letter for letter       ocr_part    OCR, one edit and the expiry, a part of the number counts       near_expiry   Patram, one edit and the expiry
  fo_part       both readers, one edit and the expiry, a part counts ("simple")         fo_linkage   both readers, record linkage ("careful")       v3, v3_scored   the verdicts of V3 on its lines, see A
  Thresholds are the frozen ones from the 60 invented calibration pages.
  recall        listed batches that are stopped or sent to a person, as a line
  silent        listed batches let through or not shown, and nothing points a person to the row. What can point: for v3 its open places, also one that asks about the very line that was taken out; for fo_part the count of the page when neither the sums nor the numbers of
                rows agree; for fo_linkage the count when the sums do not agree. The other four have no check of the page, so every miss of theirs is silent. ``not_shown`` says how many misses are of that kind
  looks         lines sent to a person, per 100 printed lines whose batch is not on the real list. ``all_looks`` adds open places and, for a page to be counted, all its rows (the "work" of v3_score)
  decided       of the printed lines not on the real list, the share that is shown, not sent to a person, not named by an open place, and not on a page that has to be counted
  look_wrong    precision of a look, strict: of the lines sent to a person, the share whose shown batch number is not the printed one, or is blank, or whose row nobody printed
  look_fair     precision of a look, wide: look_wrong, or the right number was not certain: the truth says it cannot be read by eye, or Patram and OCR do not both give the same number, or Patram's least certain
                token is under 0.35 (the constant HARDLY of the frozen code). The same facts for every system, also for one that did not ask OCR
C. RISK AGAINST COVERAGE   lines of v3_scored, so that no line is hidden from the comparison, rows that nobody printed included; wrong: as in look_wrong. The riskiest lines go to a person first; the figure is the share of wrong numbers among the rest.
  token         Patram's least certain token in the number; no number from Patram: first                  agreement   lines where both give the same number last, inside each group by the token
  need          the score by which V3 sends a line to a person, against the real list. It asks "is a failed batch near", not "is this misread", so it is not made for this curve
  area          mean of the share over all coverages from one line to all. Lower is better. Lines with equal scores count with their expected value
  budgets       matching alone, the four rules on the SAME readings (the lines of v3_scored), each threshold moved after the fact until exactly 1, 2, 3 or 5 of 100 lines go to a person (aushank.evaluation.at_budget), equally for
                all. Rows not shown count for all alike, unless V3's account points to them. The thresholds stay as they are inside the resampling, so the intervals are somewhat too narrow. The second opinion inside
                V3 has one single score, so under its own number of looks V3 can only draw lots among those lines
D. FAILURES THAT GO TOGETHER   printed lines for which both readers gave a number (V3's pictures, the rules on the lines of v3_scored)
  same_wrong    both give the same wrong number.   both_wrong   both are wrong, equal or not
  expected      both_wrong if the two failed independently: wrong of Patram x wrong of OCR / lines; ``expected_by_page`` the same inside each page, added up, so that a bad page is no surprise. Nobody can say
                fairly how often two independent mistakes give the same text, so same_wrong is set against these figures, which are above that number
  kinds         look-alike: only characters of the frozen table of look-alikes changed. other character. lost, added: characters only lost, only added. stuck on: the whole true number with two or more characters beside
                it. mixed: the rest
  caught        of the same_wrong lines, how many each rule stops or sends to a person when that batch is listed
E. V3 WITHOUT ONE PART   on the same readings, slips by unseen and rows to look at as in v3_score, against v3_scored (function compare of v3_score.py), so that one part differs at a time
  v3            as the pipeline shows it, with the lines "not on paper" taken out
  no_account    all lines shown, no open places, no page to count                    no_second_opinion    decide alone, without the part rule
  no_ocr        Patram alone. The account finds the table by OCR's headings, so without them only the sums are left: they agree, or the page is counted            part_rule_alone    without the doubt model
  sums_only     V3's verdicts, all lines shown; the page is complete when its sums agree, else it is counted
"""
from __future__ import annotations

import json
import math
import os
import sys
from collections import Counter
from dataclasses import replace
from functools import lru_cache
from multiprocessing import get_context
from pathlib import Path
from types import SimpleNamespace

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]

import numpy as np                                                                # noqa: E402

import v3_score                                                                   # noqa: E402
from aushank import check, codes, complete, mock                                  # noqa: E402
from aushank import evaluation as ev                                              # noqa: E402
from aushank.backends import Replay                                               # noqa: E402
from aushank.backends.cache import MissingReplies                                 # noqa: E402
from aushank.channel import LOOKALIKE, align, edit_distance                       # noqa: E402
from aushank.match import Matcher                                                 # noqa: E402
from aushank.methods import ALWAYS, BY_NAME, LISTED, NEVER, UNKNOWN, Method, _exact      # noqa: E402
from aushank.reader import Doc, Reader                                            # noqa: E402
from aushank.synth.bills import ORDERS                                            # noqa: E402
from v3 import decide as d3                                                       # noqa: E402
from v3 import ledger, pipeline                                                   # noqa: E402

DRAWS, SEED = 4000, 1
COVER, BUDGETS = (100, 99, 97, 95, 90, 80), (1, 2, 3, 5)
SYSTEMS = ("patram_exact", "ocr_exact", "ocr_part", "near_expiry", "fo_part", "fo_linkage", "v3", "v3_scored")
SIMPLE = SYSTEMS[:-2]
MATCHED = ("v3", "fo_part", "near_expiry", "fo_linkage")
WITHOUT = ("v3", "no_account", "no_second_opinion", "no_ocr", "part_rule_alone", "sums_only")


def _alone(ln, m, bill):
    """decide without the second opinion, in the words of the mock recall (as v3_score._judge)."""
    v = d3.decide_line(d3.evidence(ln), pipeline._plain(m), d3.THRESHOLD, d3.V3)
    need = LISTED if v.listed and v.state != d3.CLEAR and v.score != math.inf else ALWAYS if v.score == math.inf else NEVER if v.score == -math.inf else v.score
    return v.state == d3.STOP, need


METHODS = {"patram_exact": BY_NAME["plain"], "ocr_exact": Method("ocr_exact", "OCR, exact", "o", _exact("o")), "ocr_part": BY_NAME["ocr_part"], "near_expiry": BY_NAME["near_expiry"],
           "fo_part": BY_NAME["fo_part"], "fo_linkage": BY_NAME["fo_linkage"], "v3": BY_NAME["decide"], "alone": Method("alone", "decide alone", "fo", _alone)}
METHODS = {k: replace(m, name=k) for k, m in METHODS.items()}
TAUS = {"patram_exact": 0.0, "ocr_exact": 0.0, "v3": v3_score.TAUS["decide"], "alone": v3_score.TAUS["decide"], **{k: v3_score.TAUS[k] for k in ("near_expiry", "fo_part", "fo_linkage")}}      # exact match knows only always and never
TAUS["ocr_part"] = json.loads((ROOT / "results/v3/decide_test.json").read_text(encoding="utf-8"))["methods"]["ocr_part"]["threshold"]      # found with the others on the calibration pages


# ---- one page --------------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=4)
def _tape(path: Path) -> Replay:
    return Replay(None, path, "replay")


def readings(d: Doc, tape: Path, name: str, part: str):
    """(what V3 read, what one look at the page as it is read), chosen as v3_score.one does. None: not recorded."""
    try:
        if part in ("seen", "development"):
            from aushank import page
            thin = min(page.straighten(page.load(d.source))[0].size) < pipeline.THIN
            set1 = "synthetic" if part == "seen" else "challenge-development"
            tape3, set3, tape1 = (ROOT / "v3data/recordings/v3-development.jsonl", "v3-development", tape) if thin else (tape, set1, tape)
        else:
            tape3, set3, tape1, set1 = tape, name, tape, name.replace("v3-", "asitis-")
        got = pipeline.read(_tape(tape3), Doc(d.doc_id, d.source, set3))
        if got.thin or part in ("seen", "development"):
            asis = Reader(_tape(tape1), pipeline.config()).read([Doc(d.doc_id, d.source, set1)])[0]
        elif not got.turned:
            asis = got.reading
        else:
            asis = pipeline.Careful(_tape(tape3), pipeline.config()).read([Doc(d.doc_id, d.source, set3)])[0]
    except (MissingReplies, FileNotFoundError):
        return None
    return got, asis


def kind(true: str, read: str) -> str:
    """What happened between two different numbers."""
    if true in read and len(read) - len(true) >= 2:
        return "stuck on"
    ops = [(o, x, y) for o, x, y in align(true, read) if o != "="]
    what = {o for o, _, _ in ops}
    if what == {"s"}:
        return "look-alike" if all(y in LOOKALIKE.get(x, "") or x in LOOKALIKE.get(y, "") for _, x, y in ops) else "other character"
    return {"d": "lost", "i": "added"}.get("".join(what), "mixed")


def read_score(printed: list, shown: list, eye: list[bool], columns=("batch", "expiry", "amount")) -> dict:
    """Counts of section A for one page. ``printed``, ``shown``: aushank.schema.ReadLine. ``eye``: can the batch number be read by eye? ``columns``: the fields that the page prints."""
    at = mock.pairs(printed, shown)
    c = Counter(printed=len(printed), not_shown=len(printed) - len(at), not_printed=len(shown) - len(at), rows_right=int(len(printed) == len(shown)), pages=1)
    for i, t in enumerate(printed):
        s = shown[at[i]] if i in at else None
        right = {f: s is not None and ev._right(f, t.get(f), s.get(f)) for f in columns if t.get(f)}
        for f, ok in right.items():
            c[f"{f}_n"] += 1
            c[f] += ok
        c["line"] += all(right.values())
        if "batch" in right and eye[i]:
            c["legible_n"] += 1
            c["legible"] += right["batch"]
        true = codes.batch(t.get("batch"))
        if s is not None and true:
            c["cer_n"] += len(true)
            c["cer"] += edit_distance(true, codes.batch(s.get("batch")) or "")
    return {k: int(v) for k, v in c.items()}


def _number(ln, view: str) -> str | None:
    return codes.batch(ln.views[view].get("batch")) if view in ln.views else None


def token_risk(ln) -> float:
    """0 sure to 1 not sure at all, 3 without a number from Patram."""
    if not _number(ln, "f"):
        return 3.0
    lp = ln.views["f"].cells["batch"].logprob
    return UNKNOWN if lp is None else -math.expm1(min(0.0, lp))


def agreement_risk(ln) -> float:
    """2 more when OCR does not give the same number."""
    f = _number(ln, "f")
    return token_risk(ln) + (0.0 if f and f == _number(ln, "o") else 2.0)


def _pointed(places, gone: set[int], asked: set[int] = frozenset()) -> set[int]:
    """As v3_score._pointed: printed rows without a shown line to which an open place points. ``asked``: printed rows whose line was taken out while an open place asks about that very line.
    v3_score has no such case, because no line is ever taken out there."""
    rows = [mock.Trial("decide", "", i, True, False, False, NEVER, False) for i in gone]
    return v3_score._pointed(SimpleNamespace(account=SimpleNamespace(places=places)), None, None, rows) | gone & asked


def _run(reading, t: dict, names, tools) -> dict:
    """{rule: (trials, idle)} of the frozen mock recall."""
    trials, idle = mock.run(reading, t, [METHODS[n] for n in names], *tools)
    return {n: ([x for x in trials if x.method == n], [x for x in idle if x.method == n]) for n in names}


def facts(d: Doc, truth: dict, tape: Path, name: str, part: str, tools) -> dict | None:
    """Everything that is counted on one page, as plain numbers."""
    both = readings(d, tape, name, part)
    if both is None:
        return None
    got, asis = both
    t = {"doc_id": d.doc_id, "lines": v3_score.lines_of(truth)}
    eye = [x.get("legible", "yes") == "yes" for x in truth["lines"] if x.get("visible", True) is not False]
    printed, n = mock.truth_lines(t), len(t["lines"])
    a = pipeline.answer(got, Matcher(*tools))
    b1, b3 = asis.only("fo"), got.reading.only("fo")
    kept = replace(b3, lines=[x for x, _ in a.lines])
    every = d3.join(b3) if d3.V3.join else b3
    res = {"page": d.doc_id, "part": part, "printed": n, "read": {}, "rules": {}, "same": {}, "without": {}}

    columns = [f for f in ("batch", "expiry", "amount") if f in ORDERS.get(truth.get("layout"), ("batch", "expiry", "amount"))]
    for who, lines, use in (("patram", b1.only("f").lines, "f"), ("ocr", b1.only("o").lines, "o"), ("v3", kept.lines, "fo"), ("v3_scored", every.lines, "fo")):
        res["read"][who] = read_score(printed, mock.shown_lines(lines, use), eye, columns)

    # B
    f, o = sum("f" in x.views for x in b1.lines), sum("o" in x.views for x in b1.lines)
    sums = bool(b1.lines) and complete.assess(b1).proven
    count = {"v3": a.account.count_page, "v3_scored": a.account.count_page, "fo_part": not (sums or f == o and f > 0), "fo_linkage": not sums}
    runs, on_v3 = _run(b1, t, SIMPLE, tools), _run(every, t, [*SIMPLE, "v3", "alone"], tools)
    runs |= {"v3_scored": on_v3["v3"], "v3": on_v3["v3"] if not a.not_on_paper else _run(kept, t, ["v3"], tools)["v3"]}
    lines_asked = {p.line for p in a.account.places if p.line is not None}
    asked = {i for i, j in mock.pairs(printed, mock.shown_lines(b3.lines, "fo")).items() if j in lines_asked}
    named = {id(v) for p in a.account.places if p.line is not None for v in b3.lines[p.line].views.values()}
    for k in SYSTEMS:
        trials, idle = runs[k]
        ours, rule = k in ("v3", "v3_scored"), "v3" if k == "v3_scored" else k
        s = mock._Shown(kept if k == "v3" else every if ours else b1, METHODS[rule], printed)
        back = {j: i for i, j in s.at.items()}
        miss = mock.missed(trials, TAUS[rule])
        gone = {x.line for x in trials if x.omitted}
        seen = set(range(n)) if count.get(k) else _pointed(a.account.places, gone, asked) if ours else set()
        c = Counter(recalls=len(trials), missed=int(miss.sum()), not_shown=len(gone), silent=sum(bool(w) and not (x.omitted and x.line in seen) for x, w in zip(trials, miss)),
                    innocent=mock.innocent(idle), count_page=int(bool(count.get(k))))
        for j, x in enumerate(idle):
            if x.on_list:
                continue
            look = x.need >= TAUS[rule] and not x.stop
            c["looks"] += look
            ln = s.lines[j] if j < len(s.lines) else None
            if ln is None:
                continue
            c["decided"] += x.printed and not look and not count.get(k) and not (ours and any(id(v) in named for v in ln.views.values()))
            if look:
                i = back.get(j)
                wrong = i is None or not ev._right("batch", printed[i].get("batch") or "", ln.best("batch", METHODS[rule].views))
                a_, b_ = _number(ln, "f"), _number(ln, "o")
                c["look_wrong"] += wrong
                c["look_fair"] += wrong or not eye[i] or not a_ or a_ != b_ or token_risk(ln) > 1 - math.exp(check.HARDLY)
        c["all_looks"] = c["looks"] + (n if count.get(k) else len(a.account.places) if ours else 0)
        res["rules"][k] = {q: int(c[q]) for q in ("recalls", "missed", "silent", "not_shown", "innocent", "looks", "all_looks", "decided", "look_wrong", "look_fair", "count_page")}

    # C
    s = mock._Shown(every, METHODS["v3"], printed)
    back = {j: i for i, j in s.at.items()}
    idle = on_v3["v3"][1]
    res["lines"] = [[int(back.get(j) is None or not ev._right("batch", printed[back[j]].get("batch") or "", ln.best("batch", "fo"))), token_risk(ln), agreement_risk(ln), float(idle[j].need)] for j, ln in enumerate(s.lines)]
    gone = {x.line for x in on_v3["v3"][0] if x.omitted}
    near = set(range(n)) if a.account.count_page else _pointed(a.account.places, gone)
    res["budget"] = {k: {"trials": [[float(x.need), bool(x.stop), bool(x.omitted), x.omitted and x.line in near] for x in on_v3[k][0]], "idle": [[float(x.need), bool(x.stop), bool(x.on_list), bool(x.printed)] for x in on_v3[k][1]]} for k in MATCHED}

    # D
    num = {}
    for v in "fo":
        shown = mock.shown_lines(b3.only(v).lines, v)
        num[v] = {i: c for i, j in mock.pairs(printed, shown).items() if (c := codes.batch(shown[j].get("batch")))}
    true = {i: c for i, x in enumerate(printed) if (c := codes.batch(x.get("batch")))}
    two = [i for i in true if i in num["f"] and i in num["o"]]
    wrong = {v: [i for i in two if num[v][i] != true[i]] for v in "fo"}
    same = [i for i in wrong["f"] if num["f"][i] == num["o"][i]]
    caught = {k: {x.line for x, w in zip(on_v3[k][0], mock.missed(on_v3[k][0], TAUS[k])) if not w} for k in (*SIMPLE, "v3", "alone")}
    res["same"] = {"lines": len(two), "patram_wrong": len(wrong["f"]), "ocr_wrong": len(wrong["o"]), "both_wrong": len(set(wrong["f"]) & set(wrong["o"])), "same_wrong": len(same),
                   "kinds": {v: [kind(true[i], num[v][i]) for i in wrong[v]] for v in "fo"},
                   "cases": [{"line": i + 1, "printed": true[i], "both_read": num["f"][i], "kind": kind(true[i], num["f"][i]), "legible": eye[i], "caught_by": [k for k in caught if i in caught[k]]} for i in same]}

    # E
    def scored(rule: str, reading, places: list, counted: bool, run=None) -> dict:
        trials, idle = run or _run(reading, t, [rule], tools)[rule]
        miss, gone = mock.missed(trials, TAUS[rule]), {x.line for x in trials if x.omitted}
        seen = set(range(n)) if counted else _pointed(places, gone, asked if places is a.account.places else set()) if places else set()
        return {"slips": float(sum(bool(w) and not (x.omitted and x.line in seen) for x, w in zip(trials, miss))), "work": int(mock.reviewed(idle, TAUS[rule]).sum()) + (n if counted else len(places))}
    one, acc = b3.only("f"), a.account
    lone = ledger.account(got.page.img, one, None)
    places, counted = acc.places, acc.count_page
    res["without"] = {"v3_scored": scored("v3", every, places, counted, on_v3["v3"]), "v3": scored("v3", kept, places, counted, runs["v3"]), "no_account": scored("v3", every, [], False, on_v3["v3"]),
                      "no_second_opinion": scored("alone", every, places, counted, on_v3["alone"]), "no_ocr": scored("v3", one, lone.places, lone.count_page),
                      "part_rule_alone": scored("fo_part", every, places, counted, on_v3["fo_part"]), "sums_only": scored("v3", every, [], not (b3.lines and complete.assess(b3).proven), on_v3["v3"])}
    res["taken_out"] = [{"read": _number(x, "f"), "printed_on_the_page": _number(x, "f") in {codes.batch(p.get("batch")) for p in printed} - {None}} for x in a.not_on_paper]
    return res


# ---- all pages -------------------------------------------------------------------------------------------------------------------
def draws(pages: int) -> np.ndarray:
    return np.random.default_rng(SEED).integers(0, pages, (DRAWS, pages))


def _ends(x: np.ndarray, digits: int = 2) -> dict:
    x = x[np.isfinite(x)]
    return {"low": round(float(np.quantile(x, 0.025)), digits), "high": round(float(np.quantile(x, 0.975)), digits)} if len(x) else {"low": None, "high": None}


def _ratio(a: np.ndarray, b: np.ndarray, pick: np.ndarray) -> np.ndarray:
    with np.errstate(divide="ignore", invalid="ignore"):
        return 100 * a[pick].sum(1) / b[pick].sum(1)


def share(num, den, pick: np.ndarray) -> dict:
    """num of den, per 100, with its interval."""
    a, b = np.array(num, float), np.array(den, float)
    if not b.sum():
        return {"count": float(a.sum()), "of": 0.0, "per_100": None, "low": None, "high": None}
    out = {"count": float(a.sum()), "of": float(b.sum()), "per_100": round(100 * float(a.sum() / b.sum()), 2), **_ends(_ratio(a, b, pick))}
    if not a.any():
        out["pages_at_most"] = round(100 * (1 - 0.05 ** (1 / int((b > 0).sum()))), 1)
    return out


def apart(n1, d1, n0, d0, pick: np.ndarray) -> dict:
    """The first share minus the second, in points per 100, paired by page."""
    a, b, c, d = (np.array(x, float) for x in (n1, d1, n0, d0))
    if not b.sum() or not d.sum():
        return {"difference": None, "low": None, "high": None}
    return {"difference": round(100 * float(a.sum() / b.sum() - c.sum() / d.sum()), 2), **_ends(_ratio(a, b, pick) - _ratio(c, d, pick))}


class Curve:
    """Wrong lines among the least risky ones. Lines with the same score enter together, each with the mean of its group."""

    def __init__(self, risk, wrong, weight=None):
        risk, wrong = np.asarray(risk, float), np.asarray(wrong, float)
        self.order = np.argsort(risk, kind="stable")
        r = risk[self.order]
        self.last = np.flatnonzero(np.append(r[1:] != r[:-1], True))
        self.wrong = wrong[self.order]
        self.weigh(np.ones(len(r)) if weight is None else weight)

    def weigh(self, w: np.ndarray) -> "Curve":
        w = np.asarray(w, float)[self.order]
        self.n, self.bad = (np.concatenate([[0.0], np.cumsum(x)[self.last]]) for x in (w, w * self.wrong))
        return self

    def at(self, cover: float) -> float:
        """Share of wrong ones, per 100, among the ``cover`` percent that no person looks at."""
        k = cover / 100 * self.n[-1]
        return 100 * float(np.interp(k, self.n, self.bad)) / k

    def area(self) -> float:
        k = np.arange(1, int(round(self.n[-1])) + 1)
        return 100 * float(np.mean(np.interp(k, self.n, self.bad) / k))


def risk_coverage(rows: list[dict], pick: np.ndarray) -> dict:
    x = np.array([ln for r in rows for ln in r["lines"]], float)
    page = np.array([i for i, r in enumerate(rows) for _ in r["lines"]])
    times = np.stack([np.bincount(p, minlength=len(rows)) for p in pick])
    out, drawn = {"lines": len(x), "wrong": int(x[:, 0].sum())}, {}
    for k, name in enumerate(("token", "agreement", "need"), 1):
        c = Curve(x[:, k], x[:, 0])
        now = [*(c.at(v) for v in COVER), c.area()]
        drawn[name] = np.array([[*(d.at(v) for v in COVER), d.area()] for t in times for d in [c.weigh(t[page])]])
        out[name] = {q: {"wrong_per_100": round(v, 3), **_ends(drawn[name][:, i], 3)} for i, (q, v) in enumerate(zip((*map(str, COVER), "area"), now))}
        if name != "token":
            out[name]["minus_token"] = {q: {"difference": round(v - out["token"][q]["wrong_per_100"], 3), **_ends(drawn[name][:, i] - drawn["token"][:, i], 3)} for i, (q, v) in enumerate(zip((*map(str, COVER), "area"), now))}
    out["best_possible_area"] = round(Curve(x[:, 0], x[:, 0]).area(), 3)
    return out


def budgets(rows: list[dict], pick: np.ndarray) -> dict:
    out: dict = {}
    n = [len(r["budget"]["v3"]["trials"]) for r in rows]
    for b in BUDGETS:
        lost = {}
        for k in MATCHED:
            tr = [mock.Trial(k, r["page"], 0, gone, False, stop, need, False) for r in rows for need, stop, gone, _ in r["budget"][k]["trials"]]
            idle = [mock.Idle(k, r["page"], stop, need, on, False, pr) for r in rows for need, stop, on, pr in r["budget"][k]["idle"]]
            z = ev.at_budget(tr, idle, b) * np.array([not to for r in rows for *_, to in r["budget"][k]["trials"]])
            lost[k] = np.array([p.sum() for p in np.split(z, np.cumsum(n)[:-1])])
        out[str(b)] = {k: {**share(v, n, pick), **({"v3_minus_this": apart(lost["v3"], n, v, n, pick)} if k != "v3" else {})} for k, v in lost.items()}
    return out


def together(rows: list[dict], pick: np.ndarray) -> dict:
    s = [r["same"] for r in rows]
    n, f, o, both, same = (np.array([x[k] for x in s], float) for k in ("lines", "patram_wrong", "ocr_wrong", "both_wrong", "same_wrong"))
    inside = np.divide(f * o, n, out=np.zeros(len(n)), where=n > 0)
    exp = float(f.sum() * o.sum() / max(1.0, n.sum()))
    with np.errstate(divide="ignore", invalid="ignore"):
        times = {k: x[pick].sum(1) * n[pick].sum(1) / (f[pick].sum(1) * o[pick].sum(1)) for k, x in (("both_wrong", both), ("same_wrong", same))}
        paged = same[pick].sum(1) / inside[pick].sum(1)
    cases = [{"page": r["page"], **c} for r in rows for c in r["same"]["cases"]]
    kinds = lambda v: dict(Counter(q for x in s for q in x["kinds"][v]).most_common())                                 # noqa: E731
    return {"lines": int(n.sum()), "patram_wrong": share(f, n, pick), "ocr_wrong": share(o, n, pick), "both_wrong": share(both, n, pick), "same_wrong": share(same, n, pick), "same_wrong_of_patrams_wrong": share(same, f, pick),
            "expected_both_wrong": round(exp, 2), "expected_by_page": round(float(inside.sum()), 2),
            "times_expected": {k: {"times": round(float(x.sum()) / exp, 2) if exp else None, **_ends(times[k])} for k, x in (("both_wrong", both), ("same_wrong", same))},
            "same_wrong_times_expected_by_page": {"times": round(float(same.sum() / inside.sum()), 2) if inside.sum() else None, **_ends(paged)},
            "kinds": {"same_wrong": dict(Counter(c["kind"] for c in cases).most_common()), "patram": kinds("f"), "ocr": kinds("o")},
            "caught": {k: sum(k in c["caught_by"] for c in cases) for k in (*SIMPLE, "v3", "alone")}, "cases": cases}


def summary(rows: list[dict]) -> dict:
    pick = draws(len(rows))
    out: dict = {"pages": len(rows), "printed_lines": sum(r["printed"] for r in rows)}
    # A
    col = lambda who, k: [r["read"][who].get(k, 0) for r in rows]                                                      # noqa: E731
    under = {"batch": "batch_n", "legible": "legible_n", "expiry": "expiry_n", "amount": "amount_n", "cer": "cer_n", "line": "printed", "not_shown": "printed", "not_printed": "printed", "rows_right": "pages"}
    out["A_reading"] = {who: {k: share(col(who, k), col(who, d), pick) for k, d in under.items()} for who in ("patram", "ocr", "v3", "v3_scored")}
    out["A_differences"] = {f"{x} minus {y}": {k: apart(col(x, k), col(x, d), col(y, k), col(y, d), pick) for k, d in under.items()} for x, y in (("patram", "ocr"), ("v3", "patram"), ("v3", "ocr"), ("v3", "v3_scored"), ("v3_scored", "patram"))}
    # B
    col = lambda s, k: np.array([r["rules"][s][k] for r in rows], float)                                               # noqa: E731
    out["B_decision"] = {s: {"recall": share(col(s, "recalls") - col(s, "missed"), col(s, "recalls"), pick), "silent": share(col(s, "silent"), col(s, "recalls"), pick), "misses_not_shown": int(col(s, "not_shown").sum()),
                             "looks": share(col(s, "looks"), col(s, "innocent"), pick), "all_looks": share(col(s, "all_looks"), [r["printed"] for r in rows], pick), "decided": share(col(s, "decided"), col(s, "innocent"), pick),
                             "look_wrong": share(col(s, "look_wrong"), col(s, "looks"), pick), "look_fair": share(col(s, "look_fair"), col(s, "looks"), pick), "pages_to_count": int(col(s, "count_page").sum())} for s in SYSTEMS}
    out["B_differences"] = {f"{v} minus {w}": {k: apart(col(v, k), col(v, d), col(w, k), col(w, d), pick) for k, d in (("silent", "recalls"), ("looks", "innocent"), ("decided", "innocent"))} for v in SYSTEMS[-2:] for w in SYSTEMS if v != w}
    out["lines_taken_out_by_v3"] = {"lines": sum(len(r["taken_out"]) for r in rows), "number_is_printed_on_the_page": sum(x["printed_on_the_page"] for r in rows for x in r["taken_out"]), "pages": [r["page"] for r in rows if r["taken_out"]]}
    # C, D
    out["C_risk_coverage"], out["C_budgets"], out["D_together"] = risk_coverage(rows, pick), budgets(rows, pick), together(rows, pick)
    # E
    now = [{"recalls": r["rules"]["v3"]["recalls"], **r["without"]} for r in rows]
    out["E_without"] = {k: {"slips": sum(r[k]["slips"] for r in now), "work": sum(r[k]["work"] for r in now),
                            **({} if k == "v3_scored" else {f"{q}_against_v3_scored": v3_score.compare(now, lambda r, k=k, q=q: r[k][q], lambda r, q=q: r["v3_scored"][q], SEED) for q in ("slips", "work")})} for k in ("v3_scored", *WITHOUT)}
    return out


def same_as_v3_score(out: dict, part_name: str) -> dict:
    """The slips and the work here against the file of v3_score.py: the readings are put together twice, so they have to agree."""
    f = ROOT / "results/v3" / {"confirm": "confirm.json"}.get(part_name, f"system_{part_name}.json")
    if not f.exists():
        return {"file": None}
    a = json.loads(f.read_text(encoding="utf-8"))["all"]
    mine = {s: (out["B_decision"][k]["silent"]["count"], out["B_decision"][k]["all_looks"]["count"]) for s, k in (("V3", "v3_scored"), ("simple", "fo_part"), ("careful", "fo_linkage"))}
    theirs = {s: (float(a[s]["slip_by_unseen"]), float(a[s]["rows_to_look_at"])) for s in mine}
    return {"file": str(f.relative_to(ROOT)), "agrees": mine == theirs, "here": mine, "there": theirs}


# ---- on screen --------------------------------------------------------------------------------------------------------------------
def _f(x: dict, key: str = "per_100", digits: int = 1) -> str:
    v = x.get(key)
    return "none" if v is None else f"{v:.{digits}f} ({x['low']:.{digits}f}, {x['high']:.{digits}f})"


def table(out: dict, title: str) -> list[str]:
    a, b, c, d, e = (out[k] for k in ("A_reading", "B_decision", "C_risk_coverage", "D_together", "E_without"))
    t = [f"EXPLORATORY  {title}: {out['pages']} pages, {out['printed_lines']} printed lines. Per 100, 95% interval over pages", "A reading      batch exact        expiry             amount             whole line         char. errors      not shown/not printed/pages with right rows"]
    t += [f"  {w:10s}" + "".join(f"{_f(a[w][k]):>19s}" for k in ("batch", "expiry", "amount", "line", "cer")) + f"   {a[w]['not_shown']['count']:.0f} / {a[w]['not_printed']['count']:.0f} / {a[w]['rows_right']['count']:.0f}" for w in a]
    t += ["B decision      recall             silent (n)               looks                decided              look: wrong          look: wrong or unsure"]
    t += [f"  {s:12s}{_f(x['recall']):>19s}{_f(x['silent']):>18s} {x['silent']['count']:3.0f}" + "".join(f"{_f(x[k]):>21s}" for k in ("looks", "decided", "look_wrong", "look_fair")) for s, x in b.items()]
    t += [f"C wrong numbers among lines nobody looks at ({c['wrong']} of {c['lines']} wrong), at coverage", "  score     " + "".join(f"{v:>7d}%" for v in COVER) + "     area under the curve      area minus token"]
    t += [f"  {k:10s}" + "".join(f"{c[k][str(v)]['wrong_per_100']:8.2f}" for v in COVER) + f"   {_f(c[k]['area'], 'wrong_per_100', 2):>22s}" + (f"   {_f(c[k]['minus_token']['area'], 'difference', 2):>22s}" if k != "token" else "") for k in ("token", "agreement", "need")]
    t += ["  misses that nothing points to, at the same looks per 100 lines, same readings:  " + "  ".join(f"{q} looks" for q in BUDGETS)]
    t += [f"  {k:12s}" + "".join(f"{out['C_budgets'][str(q)][k]['count']:9.1f}" for q in BUDGETS) for k in MATCHED]
    t += [f"D same wrong number from both readers: {d['same_wrong']['count']:.0f} of {d['lines']} lines (Patram wrong {d['patram_wrong']['count']:.0f}, OCR {d['ocr_wrong']['count']:.0f}, both {d['both_wrong']['count']:.0f}); both wrong if independent: "
          f"{d['expected_both_wrong']}, page by page {d['expected_by_page']}", f"  kinds: {d['kinds']['same_wrong']}", "  caught: " + ", ".join(f"{k} {v}" for k, v in d["caught"].items()), "E V3 without one part       slips   rows to look at   slips against v3_scored per 100     work against v3_scored per 100"]
    t += [f"  {k:20s}{x['slips']:10.0f}{x['work']:14d}" + ("" if k == "v3_scored" else "".join(f"{_f(x[q], 'difference_per_100'):>30s}" for q in ("slips_against_v3_scored", "work_against_v3_scored"))) for k, x in e.items()]
    x = out["lines_taken_out_by_v3"]
    t += [f"lines that V3 takes out as not on paper: {x['lines']}, of these with a number that is printed on the page: {x['number_is_printed_on_the_page']}, on {len(x['pages'])} pages"]
    t += [f"slips and work of v3_scored, simple and careful agree with {out['check']['file']}: {out['check']['agrees']}"] if out.get("check", {}).get("file") else []
    return t


_TOOLS = None


def _job(job):
    global _TOOLS
    if _TOOLS is None:
        import cv2
        cv2.setNumThreads(1)
        _TOOLS = v3_score.setting()
    return facts(*job, _TOOLS)


def collect(parts: list[str]) -> tuple[list[dict], list[str]]:
    jobs = [(d, truth, tape, name, part) for part in parts for d, truth, tape, name in v3_score.pages(part)]
    with get_context("fork").Pool(2) as pool:
        got = pool.map(_job, jobs, chunksize=4)
    return [r for r in got if r], [f"{j[4]}:{j[0].doc_id}" for j, r in zip(jobs, got) if not r]


def main() -> int:
    what = (sys.argv[1:2] or [""])[0]
    parts = {"seen": ["seen"], "development": ["development"], "confirm": ["locked", "reserved"]}.get(what)
    if not parts or len(sys.argv) > 2:
        sys.exit(__doc__)
    out = ROOT / f"results/v3/metrics_{what}.json"
    if what == "confirm":
        if not (ROOT / "results/v3/confirm.json").exists():
            sys.exit("REFUSED: results/v3/confirm.json is not there. The confirmation is scored first, by scripts/v3/v3_score.py")
        if out.exists():
            sys.exit("REFUSED: computed already. The result stands")
        import v3_lock
        v3_lock.must_fit()
    os.nice(5)
    rows, gone = collect(parts)
    if not rows:
        sys.exit("nothing is recorded")
    r = {"what": __doc__.splitlines()[0], "kind": "exploratory" + (", on pages nobody had seen before confirm.json" if what == "confirm" else ", on pages that were seen while V3 was made"), "definitions": __doc__, "thresholds": TAUS, "not_read": gone,
         "all": summary(rows), **({p: summary(x) for p in parts if (x := [q for q in rows if q["part"] == p])} if len(parts) > 1 else {})}
    r["all"]["check"] = same_as_v3_score(r["all"], what)
    r["pages"] = [{k: v for k, v in q.items() if k not in ("budget", "lines")} for q in rows]
    out.write_text(json.dumps(r, indent=1), encoding="utf-8")
    print("\n".join(table(r["all"], what)))
    print("not read:", len(gone), gone[:6])
    return 0


if __name__ == "__main__":
    sys.exit(main())
