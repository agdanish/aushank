"""Lines with evidence -> STOP, LOOK, CLEAR or CANNOT, each with its reasons. Pure code, no model call, no picture.

  STOP    the number stands on the list, no reader gives another one, and either both readers gave it or the expiry month agrees
  LOOK    a listed number explains what was read well enough, or a rule of caution asks for a person
  CLEAR   nothing on the list explains it. It does NOT say that the medicine is safe
  CANNOT  no usable batch number, so nothing could be compared; or the line stands on no printed row (``on_paper`` is False)

The one public function is ``decide``. It takes a reading of V1 (aushank.schema.BillReading) and uses two looks of it, Patram's page look and plain OCR. Strips, spelled
numbers and counted rows are left out, even if they are there. Whether a line stands on the paper and whether a row is missing are questions for v3/ledger.py.

Two ways of weighing the evidence, both from the frozen V1: record linkage (Fellegi and Sunter, 1969; ``linkage`` in aushank.methods) and
the doubt model of the app (aushank.check, aushank.match). Class Rule has a switch for every part that was tried on top of them, so that the table
of scripts/v3/decide_eval.py measures this file and nothing else. ``V3`` holds the switches that were chosen, ``THRESHOLD`` the threshold.

What was known when the rule was chosen (night to 27 December 2026). It was picked by a fixed order (``chosen`` in the script) on the 60 invented calibration pages, among
47 settings of this file. That is not a clean choice. The author had read the list of wrong readings on the 100 invented test pages and on the real bills, and knew what the
frozen rules score on those test pages, ``doubt_fo`` among them, which is this rule but for the pairing of rows. The idea of pairing (``join``) came from a real bill. So the numbers
on the 100 test pages are development, and only pages that nobody has read can confirm the rule.
"""
from __future__ import annotations

import copy
import math
import re
from collections import Counter
from dataclasses import dataclass, field, replace

import numpy as np

from aushank import check, codes, parse
from aushank.methods import LEVELS, PUBLIC_M, _whole, levels, part_edits
from aushank.schema import BillReading, Cell, Line, ReadLine

__all__ = ["decide", "Verdict", "STOP", "LOOK", "CLEAR", "CANNOT"]                  # the rest serves the table of rules in scripts/v3/decide_eval.py

STOP, LOOK, CLEAR, CANNOT = "STOP", "LOOK", "CLEAR", "CANNOT"
ALWAYS = math.inf
UNKNOWN = 0.98                 # certainty where the server gave no probability: about one wrong character in fifty


@dataclass(frozen=True)
class Look:
    """What one reader gave for one line."""
    raw: str | None = None                 # the batch cell as read
    expiry: str | None = None              # YYYY-MM
    sure: float | None = None              # probability of the least certain token of the number, None when there is none
    cell: Cell | None = None               # the cell of the V1 reader, with a doubt for every character. The doubt model uses it when it is there

    @property
    def code(self) -> str | None:
        return codes.batch(self.raw)


@dataclass(frozen=True)
class Evidence:
    """One line of the bill. ``anchored``: does it stand on a printed row (a row of OCR or of ink)? None: not known, and then it is taken for a printed row."""
    patram: Look | None = None
    ocr: Look | None = None
    second: Look | None = None             # a closer look by Patram at this line, when one was paid for
    anchored: bool | None = None
    product: str | None = None


@dataclass
class Verdict:
    state: str
    reasons: list[str]
    score: float                           # weight of evidence for the best listed batch, natural logarithm. inf: a person looks whatever the threshold
    batch: str | None = None               # the number to show
    listed: list[str] = field(default_factory=list)      # listed numbers behind the verdict, best first
    on_paper: bool = True
    ask_again: bool = False                # a second look is worth its price here (``asks``)


@dataclass(frozen=True)
class Rule:
    """The switches. All at their defaults: the frozen ``linkage`` on one look and OCR."""
    model: str = "linkage"                 # linkage | doubt (the channel model of the app). ``part``, ``who`` and ``sure`` belong to linkage; ``alone``, ``glue`` and ``probabilities`` to doubt
    part: str = "no"                       # a listed number inside the reading, or the reading inside it. no | border (at one end or at a sign, letter for letter) | any (anywhere, one edit allowed)
    who: str = "fo"                        # whose reading may hold a neighbour's text: o, or fo for both
    sure: str = "both"                     # what makes a reading certain. both: token probability and agreement | token | agree: agreement alone, no probabilities needed
    alone: str = "look"                    # a number that OCR alone gave. look: always to a person, as V1 has it | score: weighed like any other
    glue: bool = False                     # Patram's reading may hold a piece of the next cell too, as V1 allows for OCR
    probabilities: bool = True             # use the token probabilities of the server
    short: int = 0                         # numbers up to this length go to a person unless two readings agree. 0: off
    join: bool = False                     # pair a row that only Patram has with the row that only OCR has in the same place (``join``)
    paper: bool = False                    # a line that stands on no printed row is reported as such and sends nobody to it, unless it looks like a listed batch
    again: str = "never"                   # when a second look is used. never | differ | near | differ_or_near | always
    use: str = "union"                     # how. union: one more reading | vote: a number that two of the three looks give stands alone


GLUED = 0.01                   # how often a reading holds a piece of the next cell or lost one: Policy.affix of V1, fixed there on tuning pages
CORE = 4                       # characters that a listed number inside a longer reading must have; 3 where a sign stands beside it
NEAR = {"linkage": 0.0, "doubt": -3.0}      # score at which a listed batch counts as near, for a second look. Doubt: LOOK_AGAIN of V1. Neither was tuned here
_SIGN = re.compile(r"[^0-9A-Za-z]+")


# ---- record linkage --------------------------------------------------------------------------------------------------------------
def _pieces(raw: str) -> set[str]:
    """Runs of neighbouring tokens of a cell: "KUVA BK/63705" -> KUVA, KUVABK, KUVABK63705, BK, BK63705, 63705."""
    t = [x.upper() for x in _SIGN.split(codes.plain(raw)) if x]
    return {"".join(t[i:j]) for i in range(len(t)) for j in range(i + 1, len(t) + 1)}


def inside(m, code: str, raw: str, how: str) -> np.ndarray:
    """For every listed number: is it a part of this reading, or this reading a part of it?"""
    if how == "any":
        ok = np.minimum(m.reg.lengths, len(code)) >= CORE
        return ok & (part_edits(m, code) <= 1) & (m.edits(code) > 0)
    tokens = {x for x in _pieces(raw) if len(x) >= 3}
    return np.array([c != code and (len(c) >= CORE and (code.startswith(c) or code.endswith(c)) or c in tokens or len(code) >= CORE and (c.startswith(code) or c.endswith(code))) for c in m.reg.codes], bool)


def _kept(whole, key: tuple, make):
    """Counts over the whole list. Kept, because one reading is asked about many times in an evaluation."""
    kept = whole.__dict__.setdefault("counts_of_list", {})
    if key not in kept:
        kept[key] = make()
    return kept[key]


def _certainty(looks: list[tuple[str, Look]], rule: Rule) -> float:
    got, p = [x.code for _, x in looks], [x.sure for k, x in looks if k != "o"]
    s = max((x for x in p if x is not None), default=UNKNOWN) if p and rule.probabilities else UNKNOWN if p else 1.0      # OCR alone: 1, as the frozen rule has it
    if rule.sure == "token":
        return s
    if len(set(got)) < len(got):                                      # two looks gave the same number
        return 1.0
    return 0.5 if rule.sure == "agree" else s * (0.5 if len(got) > 1 else 1.0)


def _linkage(m, looks: list[tuple[str, Look]], month: str | None, rule: Rule) -> np.ndarray:
    """Weight of evidence of every listed batch, over all readings of the line. Frequencies among unrelated batches are counted on the whole list."""
    whole, pol, sure = _whole(m), m.policy, _certainty(looks, rule)
    row = np.array(next(c for b, c in PUBLIC_M if sure >= b), float)
    logm, n = np.log((row + 0.5) / (row.sum() + LEVELS / 2)), len(whole.reg) + LEVELS / 2
    best = np.full(len(m.reg), -np.inf)
    for who, x in looks:
        c = x.code
        w = (logm - np.log((_kept(whole, (c,), lambda: np.bincount(levels(whole, c), minlength=LEVELS)) + 0.5) / n))[levels(m, c)]
        if rule.part != "no" and (who == "o" or "f" in rule.who):
            here = inside(m, c, x.raw, rule.part)
            if here.any():
                chance = (_kept(whole, (c, x.raw, rule.part), lambda: int(inside(whole, c, x.raw, rule.part).sum())) + 0.5) / n
                w = np.where(here, np.maximum(w, math.log(GLUED) - math.log(chance)), w)
        best = np.maximum(best, w)
    if month:
        same = m.reg.expiries == month
        best = best + np.where(m.reg.expiries != "", np.where(same, math.log((1 - pol.expiry_misread) * pol.months), math.log(pol.expiry_misread)), 0.0)
    return best


# ---- the doubt model of the app ----------------------------------------------------------------------------------------------------
def _line(looks: list[tuple[str, Look]], product: str | None, rule: Rule) -> Line:
    """The line as the V1 code wants it."""
    def cell(x: Look) -> Cell:
        c = x.cell or Cell(x.raw, "clear", math.log(max(x.sure, 1e-300)) if x.sure is not None else None)
        return c if rule.probabilities else replace(c, logprob=None, char_doubt=None, alternatives=None)
    return Line(0, {k: ReadLine({"batch": cell(x), "expiry": Cell(x.expiry), "product": Cell(product)}, k) for k, x in looks})


def _doubt(m, looks: list[tuple[str, Look]], product: str | None, rule: Rule) -> tuple[float, str, list[str]]:
    """(log odds of the best listed batch, inf when a person must look whatever the threshold; the reason for that; nearest listed numbers), from the frozen decision of the app."""
    ln = _line(looks, product, rule)
    month, ours = check.expiry(ln), any(k != "o" and x.code for k, x in looks)
    d = check.line_decision(ln, m) if ours or rule.alone == "look" else m.decide(check.readings(ln), month, product)
    score, near = ALWAYS if d.always else d.score, d.candidates
    if rule.glue and ours and score != ALWAYS:                             # Patram's reading once more, with the slips that V1 allows to OCR
        s = m.scores([replace(r, view="o") for k, x in looks if k != "o" for r in parse.readings(ln.views[k].cells["batch"], k)], month, product)
        score = max(score, float(s.max()) if len(s) else -math.inf)
    return score, d.reasons[0] if d.always and d.reasons else "", [c.entry.code for c in near]


# ---- the decision ------------------------------------------------------------------------------------------------------------------
def _expiry(looks: list[Look]) -> str | None:
    """The month that most looks give. Two different months, once each: not known."""
    top = Counter(x.expiry for x in looks if x.expiry).most_common(2)
    return None if not top or len(top) == 2 and top[0][1] == top[1][1] else top[0][0]


def asks(e: Evidence, near: bool, rule: Rule) -> bool:
    """Is a second look at this line worth its price?"""
    p, o = (x.code if x else None for x in (e.patram, e.ocr))
    return {"never": False, "always": True, "differ": p != o, "near": near, "differ_or_near": near or p != o}[rule.again]


def _weigh(e: Evidence, looks: list[tuple[str, Look]], month: str | None, m, rule: Rule) -> tuple[float, str, list[str]]:
    if not len(m.reg):
        return -math.inf, "", []
    if rule.model == "doubt":
        return _doubt(m, [(k, x) for k, x in (("f", e.patram), ("o", e.ocr), ("p", e.second)) if x and (x.cell or x.raw) and (k != "p" or any(j == "p" for j, _ in looks))], e.product, rule)
    w = _linkage(m, looks, month, rule)
    order = np.argsort(-w)[:3]
    return float(w[order[0]]), "", [m.reg.codes[int(i)] for i in order]


def decide_line(e: Evidence, m, threshold: float, rule: Rule) -> Verdict:
    looks = [(k, x) for k, x in (("f", e.patram), ("o", e.ocr)) if x and x.code]
    month, on = _expiry([x for x in (e.patram, e.ocr) if x]), not (rule.paper and e.anchored is False)
    best, must, near = _weigh(e, looks, month, m, rule) if looks else (-math.inf, "", [])
    want = asks(e, best >= NEAR[rule.model], rule)
    if want and e.second and e.second.code:
        three = [*looks, ("p", e.second)]
        top, votes = Counter(x.code for _, x in three).most_common(1)[0]
        looks = [z for z in three if z[1].code == top] if rule.use == "vote" and votes > 1 else three
        best, must, near = _weigh(e, looks, month, m, rule)
    got = [x.code for _, x in looks]
    hit = [c for c in dict.fromkeys(got) if c in m.reg.index]

    def out(state: str, why: str, score: float = best, listed: list[str] | None = None) -> Verdict:
        return Verdict(state, [why], score, got[0] if got else None, listed or [], on, want)
    if not got:
        return out(CANNOT, "no batch number could be read on this line", ALWAYS) if on else out(CANNOT, "Patram gave this line, but nothing is printed there", -math.inf)
    if hit:
        agree, listed = len(got) > 1, {m.reg.rows[i].expiry for i in m.reg.index[hit[0]]}
        if len(set(got)) == 1 and on and (agree or month and month in listed):
            return out(STOP, "the batch number is on the failed list, and " + ("both readers give it" if agree else "the expiry month agrees"), ALWAYS, hit)
        return out(LOOK, "the readers differ and one of the numbers is on the failed list" if len(set(got)) > 1 else "the batch number is on the failed list, and only one reader gives it", ALWAYS, hit)
    if best == ALWAYS:
        return out(LOOK, must or "a rule of caution", ALWAYS)
    if best >= threshold:
        return out(LOOK, f"what was read may be the failed batch {near[0]}" if near else "Patram was very unsure of this number, and no other look confirms it", listed=near)
    if not on:
        return out(CANNOT, "Patram gave this line, but nothing is printed there")
    if rule.short and min(map(len, got)) <= rule.short and (len(got) < 2 or len(set(got)) > 1):
        return out(LOOK, f"a number of {min(map(len, got))} characters that no second reading confirms", ALWAYS)
    return out(CLEAR, f"no batch in the lists held explains {got[0]}")


V3 = Rule(model="doubt", join=True)         # results/v3/decide_choice.json: chosen on 60 invented calibration pages, by a rule written down before this file was scored on the test pages
# results/v3/decide_tune.json, thresholds.d_join, by the rule of the plan: at most 3 of 100 innocent lines to a person. Log odds, for a matcher whose own threshold is 0
THRESHOLD = -1.9677803697521268


# ---- from the reading of V1 to evidence -------------------------------------------------------------------------------------------
def _same(f: Line, o: Line) -> bool:
    """Does anything but the batch number say that both looks saw this row? The amount or the expiry month."""
    a, b = f.views["f"], o.views["o"]
    paid, month = [parse.money(x.get("amount")) for x in (a, b)], [codes.expiry(x.get("expiry")) for x in (a, b)]
    return paid[0] is not None and paid[0] == paid[1] or month[0] is not None and month[0] == month[1]


def join(b: BillReading) -> BillReading:
    """Rows that only Patram has and rows that only OCR has, between two rows that both have: when there are as many of the one as of the other, and the amount or the month agrees in every
    pair, they are the same rows in the same order. The reader of V1 pairs by content. Where Patram took the tax code for the batch number, the contents differ and one printed row became two.
    Amount and month were added after the first 19 challenge pages: on thin pictures Patram invents rows, and by place alone they were laid over rows that OCR had read right."""
    def one(ln: Line) -> str:
        return "f" if "f" in ln.views and "o" not in ln.views else "o" if "o" in ln.views and "f" not in ln.views else ""
    out: list[Line] = []
    gap: list[Line] = []

    def close() -> None:
        f, o = [x for x in gap if one(x) == "f"], [x for x in gap if one(x) == "o"]
        out.extend([replace(x, views={**x.views, **y.views}, band=x.band or y.band) for x, y in zip(f, o)] if len(f) == len(o) and all(map(_same, f, o)) else gap)
        gap.clear()
    for ln in b.lines:
        if one(ln):
            gap.append(ln)
        else:
            close()
            out.append(ln)
    close()
    return replace(b, lines=[replace(x, index=i) for i, x in enumerate(out)])


def look(v: ReadLine | None) -> Look | None:
    if v is None or "batch" not in v.cells and not v.get("expiry"):
        return None
    c = v.cells.get("batch")
    return Look(c.value if c else None, codes.expiry(v.get("expiry")), math.exp(min(0.0, c.logprob)) if c and c.logprob is not None else None, c)


def evidence(ln: Line, anchored: bool | None = None, second: str = "p") -> Evidence:
    """One line of a V1 reading. ``anchored`` comes from v3/ledger.py (a line with a row). Without it a line is anchored when OCR saw its row. ``second``: the kind of closer look, p or s."""
    return Evidence(look(ln.views.get("f")), look(ln.views.get("o")), look(next((v for k, v in ln.views.items() if k[0] == second), None)),
                    True if anchored is None and "o" in ln.views else anchored, ln.best("product", "fo"))


def decide(b: BillReading, m) -> list[tuple[Line, Verdict]]:
    """Every line of the bill with its verdict. ``m``: aushank.match.Matcher over the lists held, with the policy of configs/policy.json."""
    if m.policy.threshold != 0:                                       # the frozen code asks its own threshold which cautions apply. THRESHOLD was found with 0
        m = copy.copy(m)
        m.policy = replace(m.policy, threshold=0.0)
    b = b.only("fo")
    return [(x, decide_line(evidence(x), m, THRESHOLD, V3)) for x in (join(b) if V3.join else b).lines]
