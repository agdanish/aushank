"""Mock recalls: what happens to each line if its batch were on the failed list?

Medicine makers test their recall procedures with mock recalls. The same idea gives an honest test
here without waiting for a real hit. For every printed line, its true batch number is added to the
list and we ask: does the tool stop it, send it to a person, or let it through? No picture is edited
and the reading never sees the list. Three questions per line:

  own batch listed        -> must be stopped or sent to a person. Letting it through is a MISS.
  look-alike listed       -> a batch one character away is on the list. Stopping the sale is a WRONG STOP.
  the real list, untouched -> how many innocent lines does a person have to look at?

A printed line that the method does not show at all is a miss, for every method, also when the page is marked "a line may be
missing". Otherwise a reader that returns nothing and always warns would score best. How many of those misses stood on a marked
page is counted beside it.

The app does not take every look at every bill. ``Method.lean`` repeats its rule line by line: the mock batch is on the list
before the app decides whether to look again, and a row that only the second look would have found does not count without it.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import linear_sum_assignment

from . import codes, complete
from .channel import Channel
from .match import Matcher, Policy
from .methods import ALWAYS, FIRST, NEVER, Method, lines_of, near, second_look
from .reader import _same_row
from .registry import Failed, Registry
from .schema import FIELDS, BillReading, Cell, ReadLine, uses


@dataclass
class Trial:
    method: str
    doc_id: str
    line: int                 # index of the printed line
    omitted: bool             # the method has no line for it
    warned: bool              # omitted, but the page is marked "a line may be missing"
    stop: bool
    need: float
    twin_stop: bool           # wrong stop when a look-alike is listed


@dataclass
class Idle:
    method: str
    doc_id: str
    stop: bool
    need: float
    on_list: bool             # the true batch really is on the list, so a hit here is right
    unproven: bool = False    # the method tells the person to count the lines of this bill
    printed: bool = True      # a line of the bill. False: a row that this method shows and nobody printed. It costs a look like any other
    shown: bool = True        # False: a printed line that this method does not show. Nobody is sent there, and it still counts among the innocent lines


def truth_lines(truth: dict) -> list[ReadLine]:
    return [ReadLine({k: Cell(None if ln.get(k) is None else str(ln[k])) for k in FIELDS}, "truth", i)
            for i, ln in enumerate(truth["lines"])]


def look_alike(code: str, rng: random.Random, taken: set) -> str:
    """One character changed, near the end where neighbouring batches differ."""
    pos = [i for i, c in enumerate(code) if c.isdigit()][-3:] or list(range(len(code)))
    for _ in range(60):
        i = rng.choice(pos)
        s = code[:i] + rng.choice("0123456789") + code[i + 1:]
        if s != code and s not in taken:
            return s
    return code + "7"


def _matcher(rows: list[Failed], real: Registry, ch: Channel, policy: Policy) -> Matcher:
    """Matcher over a few entries that scores exactly as if they had been added to the real list."""
    small = Registry([Failed(f"{x.product}\u200b{i}", x.batch, x.manufactured, x.expiry, x.maker, x.reason, x.list, x.source) for i, x in enumerate(rows)])
    small.background = real.background if real.background is not None else small.background
    m = Matcher(small, ch, policy)
    m.size = len(real) + 1
    m.full = real                     # a rule that counts how common a kind of agreement is must count it on the whole list, not on these few entries
    return m


def pairs(printed: list[ReadLine], shown: list[ReadLine], need: float = 1.0) -> dict[int, int]:
    """Printed line -> the shown line that is the same row, by content. Order plays no part except between equals: a label that was
    added last, or a row that only one look found, must not cost a reader a line that it read."""
    if not printed or not shown:
        return {}
    s = np.array([[_same_row(a, b) + 0.02 * (1 - abs(i / len(printed) - j / len(shown))) for j, b in enumerate(shown)] for i, a in enumerate(printed)])
    s[s < need] = 0.0
    return {int(i): int(j) for i, j in zip(*linear_sum_assignment(-s)) if s[i, j] > 0}


def shown_lines(lines, use: str) -> list[ReadLine]:
    """Lines as one method would print them, from its own looks only."""
    out = []
    for ln in lines:
        mine = replace(ln, views={("s" if k in ("fd", "raw") else k): v for k, v in ln.views.items() if uses(k, use)})
        out.append(ReadLine({n: Cell(mine.best(n)) for n in FIELDS}))
    return out


class _Shown:
    """What one method shows for one bill: its lines, the printed line behind each, and whether it warns."""

    def __init__(self, reading: BillReading, me: Method, printed: list[ReadLine]):
        self.lines = lines_of(reading, me)
        self.warns = me.knows_missing and not complete.assess(reading.only(me.views)).proven
        self.at = pairs(printed, shown_lines(self.lines, me.views))


def run(reading: BillReading, truth: dict, methods: list[Method], real: Registry, ch: Channel, policy: Policy, bare: bool = False) -> tuple[list[Trial], list[Idle]]:
    """``bare``: the mock entry holds the batch number only, as when a list leaves out the expiry.

    The entry never holds the product name of the bill. Official lists mostly print the generic name and a bill prints the brand, so a
    copied name would confirm a match more often than a real entry does, and only our own method would profit from it."""
    t_lines = truth_lines(truth)
    rng = random.Random(str(truth.get("doc_id")))
    codes_here = {codes.batch(x.get("batch")) for x in t_lines}
    listed = [Failed("", x.get("batch") or "", "", "" if bare else codes.expiry(x.get("expiry")) or "", list="mock") for x in t_lines]
    twins = [Failed("", look_alike(x.code, rng, codes_here), "", x.expiry, list="mock") if x.code else x for x in listed]
    m_real, light, trials, idle = Matcher(real, ch, policy), reading.only(FIRST), [], []
    own, twin = ([_matcher([x], real, ch, policy) if x.code else None for x in rows] for rows in (listed, twins))
    again = any(me.lean for me in methods) and second_look(m_real, reading)
    look = {}                                                         # which mock entries would make the app look again, were they on the list
    if any(me.lean for me in methods) and not again:
        for name, rows in (("own", listed), ("twin", twins)):
            has = [i for i, x in enumerate(rows) if x.code]
            look[name] = dict(zip(has, near(_matcher([rows[i] for i in has], real, ch, policy), light).tolist())) if has else {}
    for me in methods:
        full = _Shown(reading, me, t_lines)
        first = _Shown(light, me, t_lines) if me.lean and not again else None
        for i, x in enumerate(listed):
            if not x.code:
                continue                                              # the batch number is not legible even for the labeller
            s, w = (full if first is None or look[name][i] else first for name in ("own", "twin"))
            wrong = i in w.at and me.judge(w.lines[w.at[i]], twin[i], reading)[0]
            if i in s.at:
                trials.append(Trial(me.name, reading.doc_id, i, False, False, *me.judge(s.lines[s.at[i]], own[i], reading), wrong))
            else:
                trials.append(Trial(me.name, reading.doc_id, i, True, s.warns, False, NEVER, wrong))
        if bare:
            continue                                                  # innocent lines meet the real list, which does not change
        s = first or full                                             # one entry for every printed line and every row that nobody printed, so that all methods are measured by the same lines
        back = {j: i for i, j in s.at.items()}
        for j, ln in enumerate(s.lines):
            i = back.get(j)
            idle.append(Idle(me.name, reading.doc_id, *me.judge(ln, m_real, reading), i is not None and listed[i].code in real.index, s.warns, i is not None))
        idle += [Idle(me.name, reading.doc_id, False, NEVER, x.code in real.index, s.warns or not s.lines, True, False) for i, x in enumerate(listed) if i not in s.at]
    return trials, idle


# ---- summaries --------------------------------------------------------------------------------
def missed(trials: list[Trial], tau: float) -> np.ndarray:
    """1 for every line that is neither stopped nor put before a person at threshold ``tau``. A line that is not shown is a miss."""
    return np.array([not (t.stop or t.need >= tau) for t in trials], float)


def escaped(trials: list[Trial], tau: float) -> dict[str, bool]:
    """Bill by bill: would at least one of its batches, if listed, be missed?"""
    out: dict[str, bool] = {}
    for t, m in zip(trials, missed(trials, tau)):
        out[t.doc_id] = out.get(t.doc_id, False) or bool(m)
    return out


def reviewed(idle: list[Idle], tau: float) -> np.ndarray:
    """1 for every innocent line that a person has to look at when the list is the real one."""
    return np.array([(i.need >= tau) and not i.stop for i in idle if not i.on_list], float)


def innocent(idle: list[Idle]) -> int:
    """Printed lines whose batch is not on the real list: the same number for every method on the same pages."""
    return sum(x.printed and not x.on_list for x in idle)


def eye_rate(idle: list[Idle], tau: float) -> float:
    """Lines that a person has to look at, rows that nobody printed included, per printed innocent line. Per line SHOWN it would favour a method that invents rows,
    and at equal rates two methods would not send the same number of lines."""
    n = innocent(idle)
    return float(reviewed(idle, tau).sum()) / n if n else 0.0


def grid(need: list[float], points: int = 40) -> np.ndarray:
    """Candidate thresholds, from the tuning split."""
    x = np.array([n for n in need if NEVER < n < ALWAYS])
    if x.size == 0:
        return np.array([0.0])
    return np.unique(np.concatenate([np.quantile(x, np.linspace(0, 1, points)), [x.min() - 1, x.max() + 1]]))


__all__ = ["Trial", "Idle", "run", "pairs", "missed", "escaped", "shown_lines", "reviewed", "innocent", "eye_rate", "grid", "truth_lines", "look_alike"]
