"""From readings to the numbers in the report. No model call happens here.

The rule for thresholds is the same for every method: on the calibration bills, look at the settings that
send at most BUDGET of 100 innocent lines to a person, take those that miss the fewest failed batches, and
if several tie, go half-way between the most careful and the least careful of them. Then the methods are
compared on bills none of them has seen.
"""
from __future__ import annotations

import json
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from difflib import SequenceMatcher

import numpy as np
from scipy import stats

from . import bench, certify, check, codes, complete, mock
from .channel import Channel
from .match import Policy
from .match import Matcher
from .methods import ALWAYS, BY_NAME, FIRST, METHODS, NEVER, Method, lines_of, second_look
from .parse import money
from .reader import Doc
from .registry import Registry
from .schema import FIELDS, BillReading, uses

BARE = ("near_expiry", "ocr", "aushank", "lean")      # methods shown again for a list that gives the batch number only
BENCH_READERS = {"Patram, page as it arrived": "raw", "Patram, one look": "f", "Plain OCR, our column rules": "o", "Aushank, all looks": "fspo"}
AS_RUN = "Aushank, as the app runs it"
REFERENCE = "near_expiry"          # the fair baseline: one page look, fuzzy match, expiry. Differences are quoted against it.
PLAIN = "plain"                                                    # one look by Patram at our straightened page, exact match: what the product adds to the model as a whole
AGAINST = (REFERENCE, "near_or_unsure", "disagree", "edits_all", "near_or_unsure_all", "part_all")      # ours is always shown against these: the reference, the strongest simple rule on one look, "send where two
#                                    readers differ", and three plain rules on the same evidence as ours. The last one also looks for a piece of the next cell in the OCR number, as ours does
APP = "lean"                       # the route the app runs. Headline, limits, failures and the gate use this one and no other.
NEED_PROBABILITIES = ("confidence", "near_or_unsure", "weighted_or_unsure", "no_probabilities")      # left out when the server gives none: each would repeat another rule under a new name
CHECKS = (1, 2, 3, 5, 10)          # eye checks per 100 innocent lines at which every method is also shown side by side


_shared: dict = {}


def _share(*setting) -> None:
    _shared["setting"] = setting


def _one_bill(job):
    reg, ch, policy, names, bare = _shared["setting"]
    return mock.run(job[0], job[1], [BY_NAME[n] for n in names], reg, ch, policy, bare)


def collect(readings: list[BillReading], docs: list[Doc], reg: Registry, ch: Channel, policy: Policy, methods: list[Method] = METHODS, bare: bool = False, workers: int = 1):
    """Mock recalls for many bills. With several ``workers`` the bills are shared out; the order, and so every number, stays the same."""
    jobs = [(b, d.truth) for b, d in zip(readings, docs)]
    if workers > 1 and len(jobs) >= 12:
        with ProcessPoolExecutor(min(workers, 61), initializer=_share, initargs=(reg, ch, policy, [m.name for m in methods], bare)) as ex:
            parts = list(ex.map(_one_bill, jobs, chunksize=max(1, len(jobs) // (6 * workers))))
    else:
        parts = [mock.run(b, t, methods, reg, ch, policy, bare) for b, t in jobs]
    return [x for t, _ in parts for x in t], [x for _, i in parts for x in i]


def usable(*readings) -> list[Method]:
    """Every method, but without those that live on token confidence when the server gave no token probabilities: it would repeat the plain reading under another name."""
    probs = all(any(c.logprob is not None for b in r for x in b.lines if "f" in x.views and (c := x.views["f"].cells.get("batch"))) for r in readings)
    return METHODS if probs else [m for m in METHODS if m.name not in NEED_PROBABILITIES]


def _by_method(xs) -> dict:
    out = defaultdict(list)
    for x in xs:
        out[x.method].append(x)
    return out


def thresholds(trials, idle, budget: float, methods: list[Method] = METHODS) -> dict[str, float]:
    """One rule for all: within the budget, the fewest misses on calibration bills; of several that tie, half-way in score between the
    most careful and the least careful. The least careful one alone is cheaper and misses more on new bills; the middle of the grid,
    where most settings are careful ones, costs twice the eye checks for nothing (tried with the simulated reader, before any reply of Patram)."""
    T, idle_m, out = _by_method(trials), _by_method(idle), {}
    for me in methods:
        g = np.sort(mock.grid(_open(T[me.name], idle_m[me.name]), 200))
        rate = [100 * mock.eye_rate(idle_m[me.name], tau) for tau in g]
        ok = [i for i in range(len(g)) if rate[i] <= budget] or [int(np.argmin(rate))]
        miss = [float(mock.missed(T[me.name], g[i]).mean()) if T[me.name] else 0.0 for i in ok]
        best = [i for i, m in zip(ok, miss) if m <= min(miss) + 1e-12]
        out[me.name] = float(g[best[0]] + g[best[-1]]) / 2
    return out


def _open(trials, idle) -> list[float]:
    """The scores that a threshold can act on. A stopped line is stopped at every threshold, and must not use up the steps of the grid."""
    return [x.need for x in (*trials, *idle) if not x.stop]


def at_budget(trials, idle, checks: float) -> np.ndarray:
    """For every trial of one method: the chance that it is missed when exactly ``checks`` lines per 100 printed innocent lines go to a person on these pages, or as
    many as the method can send. The number of lines is the same for every method, whatever it shows. The threshold follows from the number of innocent lines alone, never from what was missed, so no method gains by it,
    ours included. Lines with the same score at the threshold are drawn at random, and the expected value is returned. A method that must send more
    lines than the budget, whatever its threshold, has them drawn the same way."""
    inno = [x for x in idle if not x.on_list]
    v = np.sort(np.array([x.need for x in inno if not x.stop and x.need > NEVER], float))[::-1]
    k = round(checks / 100 * mock.innocent(idle), 9)                            # 3 of 170 lines are 3, not 2.9999999
    if k >= len(v):
        tau, share = -np.inf, 1.0
    else:
        tau = v[int(k)]
        share = (k - (v > tau).sum()) / (v == tau).sum()
    return np.array([0.0 if t.stop else 1.0 if t.omitted or t.need <= NEVER or t.need < tau else 1.0 - share if t.need == tau else 0.0 for t in trials], float)


def paired(n1: np.ndarray, d1: np.ndarray, n0: np.ndarray, d0: np.ndarray, pick: np.ndarray) -> dict:
    """Both tests for ``1`` minus ``0``, bill by bill. A difference of less than half a line, which only the drawing of tied lines makes, counts as none."""
    diff = n1[pick].sum(1) / np.maximum(d1[pick].sum(1), 1e-9) - n0[pick].sum(1) / np.maximum(d0[pick].sum(1), 1e-9)
    v = {"difference": round(100 * float(n1.sum() / d1.sum() - n0.sum() / d0.sum()), 2), "low": round(100 * float(np.quantile(diff, 0.025)), 2), "high": round(100 * float(np.quantile(diff, 0.975)), 2),
         **sign_test(np.where(np.abs(n1 - n0) < 0.5, n0, n1), d1, n0, d0)}
    return {**v, "verdict": verdict(v)}


def _boot(num: np.ndarray, den: np.ndarray, rng, n: int = 2000) -> tuple[float, float]:
    """95% interval for sum(num) / sum(den), resampling whole bills."""
    if len(num) < 2:
        return float("nan"), float("nan")
    pick = rng.integers(0, len(num), (n, len(num)))
    r = num[pick].sum(1) / np.maximum(den[pick].sum(1), 1e-9)
    return float(np.quantile(r, 0.025)), float(np.quantile(r, 0.975))


def _per_bill(ids: list[str], values: np.ndarray, order: list[str]) -> tuple[np.ndarray, np.ndarray]:
    at = {k: i for i, k in enumerate(order)}
    idx = np.array([at[i] for i in ids], int)
    return np.bincount(idx, weights=values, minlength=len(order)), np.bincount(idx, minlength=len(order)).astype(float)


def sign_test(n1: np.ndarray, d1: np.ndarray, n0: np.ndarray, d0: np.ndarray) -> dict:
    """Bill by bill, exact: on how many bills did one method miss a smaller share than the other? Resampling alone is too sure of itself when only a few
    bills differ: 4 bills against 0 gives an interval below zero, and p = 0.125."""
    a, b = n1 / np.maximum(d1, 1e-9), n0 / np.maximum(d0, 1e-9)
    better, worse = int((a < b - 1e-12).sum()), int((a > b + 1e-12).sum())
    return {"bills_better": better, "bills_worse": worse, "p": round(float(stats.binomtest(better, better + worse).pvalue), 4) if better + worse else 1.0}


def verdict(v: dict) -> str:
    """The only place where a difference is put into words. Both tests have to agree."""
    if v["high"] < 0 and v["p"] < 0.05:
        return "fewer"
    return "more" if v["low"] > 0 and v["p"] < 0.05 else "no difference shown"


def holm(ps: dict[str, float], of: int | None = None) -> dict[str, float]:
    """p values adjusted by Holm's method. ``of``: how many comparisons were fixed. One that could not be made counts as one that failed, so leaving a rule out never helps."""
    out, top, m = {}, 0.0, max(of or 0, len(ps))
    for i, (k, p) in enumerate(sorted(ps.items(), key=lambda x: x[1])):
        out[k] = top = max(top, min(1.0, (m - i) * p))
    return {k: round(out[k], 4) for k in ps}


def adjust(against: dict[str, dict]) -> None:
    """Section 4.4 of the plan. The reference decides alone. "Fewer than" one of the other five needs its p below 0.05 after Holm's adjustment over the five, and its interval
    below zero. "More" is not adjusted: the adjustment protects against claims in our favour, not against bad news."""
    others = {k: v["p"] for k, v in against.items() if k != REFERENCE}
    for k, q in holm(others, len(AGAINST) - 1).items():
        v = against[k]
        v["p_adjusted"] = q
        if v["verdict"] == "fewer" and q >= 0.05:
            v["verdict"] = "no difference shown"


def fewer_than_all(against: dict[str, dict]) -> bool:
    """"Fewer than every simple rule": all six comparisons pass, unadjusted. One that could not be made has not passed."""
    return all(k in against and verdict(against[k]) == "fewer" for k in AGAINST)


def regrouped(trials, taus: dict[str, float], groups: dict[str, str], name: str = REFERENCE, seed: int = 0) -> dict | None:
    """The main comparison once more with whole groups (suppliers, layouts) as the unit. It stands beside the other and decides nothing, so it has no verdict."""
    n, order = {}, sorted({groups[t.doc_id] for t in trials})
    for k in (APP, name):
        t = [x for x in trials if x.method == k]
        if not t:
            return None
        n[k] = _per_bill([groups[x.doc_id] for x in t], mock.missed(t, taus[k]), order)
    pick = np.random.default_rng(seed + 1).integers(0, len(order), (4000, len(order)))
    v = paired(*n[APP], *n[name], pick)
    return {"groups": len(order), "difference": v["difference"], "low": v["low"], "high": v["high"], "groups_better": v["bills_better"], "groups_worse": v["bills_worse"], "p": v["p"]}


def by_part(trials, idle, taus: dict[str, float], part_of: dict[str, str]) -> dict[str, dict]:
    """Ours and the reference on each kind of page, by layout or by damage. It describes: the pages of one kind are few."""
    out = {}
    for part in sorted({part_of[t.doc_id] for t in trials}):
        t, i = [x for x in trials if part_of[x.doc_id] == part], [x for x in idle if part_of[x.doc_id] == part]
        row = {"pages": len({x.doc_id for x in t}), "lines": sum(x.method == APP for x in t)}
        for k in (APP, REFERENCE):
            a, b = [x for x in t if x.method == k], [x for x in i if x.method == k]
            row[k] = {"missed_per_100": round(100 * float(mock.missed(a, taus[k]).mean()), 2) if a else None, "eye_checks_per_100": round(100 * mock.eye_rate(b, taus[k]), 2)}
        out[part] = row
    return out


def at_checks(trials, idle, name: str, checks: float) -> float | None:
    """The misses per 100 of a method on these pages when it sends exactly this many lines to a person (``at_budget``)."""
    t, i = [x for x in trials if x.method == name], [x for x in idle if x.method == name]
    if not t or not i:
        return None
    return round(100 * float(at_budget(t, i, checks).mean()), 2)


def table(trials, idle, taus: dict[str, float], methods: list[Method] = METHODS, seed: int = 0, units: dict[str, str] | None = None, budget: float = 3.0) -> dict[str, dict]:
    """``budget``: the eye checks per 100 at which the paired comparison at equal work is made.
    ``units``: page -> the printed sheet it shows. Several photos of one sheet go wrong together, so intervals resample sheets."""
    T, idle_m, out, unit = _by_method(trials), _by_method(idle), {}, lambda d: (units or {}).get(d, d)
    pages = sorted({t.doc_id for t in trials})
    bills = sorted({unit(x.doc_id) for x in [*trials, *idle]})            # a bill without a legible batch number has no trial, but its lines still cost eye checks
    miss, equal = {}, {}
    for me in methods:
        t, i, tau = T[me.name], idle_m[me.name], taus[me.name]
        if not t:
            continue
        rng = np.random.default_rng(seed)
        m = mock.missed(t, tau)
        num, den = _per_bill([unit(x.doc_id) for x in t], m, bills)
        miss[me.name] = (num, den)
        equal[me.name] = _per_bill([unit(x.doc_id) for x in t], at_budget(t, i, budget), bills)
        esc = mock.escaped(t, tau)
        n_esc, sheets = sum(esc.values()), {}
        for d, e in esc.items():
            sheets[unit(d)] = sheets.get(unit(d), False) or e
        n_sheets = sum(sheets.values())
        inno = [x for x in i if not x.on_list]
        rv, lines = mock.reviewed(i, tau), max(1, mock.innocent(i))
        rn, rd = (_per_bill([unit(x.doc_id) for x in inno], w, bills)[0] if len(rv) else np.zeros(len(bills)) for w in (rv, np.array([x.printed for x in inno], float)))      # sent, and printed innocent lines
        loss = num[den > 0] / den[den > 0]                             # a bill without a legible number proves nothing about misses
        lo, hi = _boot(num, den, rng)
        if not num.any():                                             # resampling cannot show what did not happen: use the bound that holds for whole bills
            hi = certify.upper_bound(loss, 0.025)
        out[me.name] = {
            "label": me.label, "kind": me.kind, "looks": me.looks, "threshold": round(tau, 4),
            "lines": len(t), "bills": len(pages), "sheets": int((den > 0).sum()),
            "missed_per_100": round(100 * float(m.mean()), 2), "missed_low": round(100 * lo, 2), "missed_high": round(100 * hi, 2), "missed_lines": int(m.sum()),
            "bills_escaped": n_esc, "bills_escaped_upper": round(100 * float(stats.beta.ppf(0.95, n_sheets + 1, len(sheets) - n_sheets)) if n_sheets < len(sheets) else 100.0, 2),
            "mean_loss_upper": round(100 * certify.upper_bound(loss), 2),
            # Every line that is not shown is a miss. Some of them stand on a page marked "a line may be missing": counted, not forgiven.
            "dropped_per_100": round(100 * float(np.mean([x.omitted for x in t])), 2), "dropped_silently_per_100": round(100 * float(np.mean([x.omitted and not x.warned for x in t])), 2),
            "missed_on_marked_pages_per_100": round(100 * float(np.mean([x.omitted and x.warned for x in t])), 2),
            "eye_checks_per_100": round(100 * mock.eye_rate(i, tau), 2), "eye_checks": int(rv.sum()), "innocent_lines": mock.innocent(i),
            "false_stops_per_100": round(100 * sum(x.stop for x in inno) / lines, 2),
            "wrong_stops_on_twins_per_100": round(100 * float(np.mean([x.twin_stop for x in t])), 2),
            # the price of the warning "a line may be missing": bills on which a person has to count the lines
            "count_bills_per_100": round(100 * len({x.doc_id for x in i if x.unproven} | (set(pages) - {x.doc_id for x in i})) / len(pages), 1) if me.knows_missing else None,
            "missed_at": {str(c): round(100 * float(at_budget(t, i, c).mean()), 2) for c in CHECKS},
            # the lines this method sends whatever its threshold: below this number of eye checks it cannot go
            "floor_eye_checks_per_100": round(100 * mock.eye_rate(i, ALWAYS), 2),
        }
        if len(rv):
            a, b = _boot(rn, rd, rng)
            out[me.name].update(eye_low=round(100 * a, 2), eye_high=round(100 * b, 2))
    if APP in miss:
        n1, d1 = miss[APP]
        pick = np.random.default_rng(seed + 1).integers(0, len(bills), (4000, len(bills)))
        for name in (*AGAINST, PLAIN):
            if name not in miss:
                continue
            n0, d0 = miss[name]
            diff = n1[pick].sum(1) / np.maximum(d1[pick].sum(1), 1e-9) - n0[pick].sum(1) / np.maximum(d0[pick].sum(1), 1e-9)
            same = at_checks(trials, idle, name, 100 * mock.eye_rate(idle_m[APP], taus[APP]))       # the exact share: a rounded one takes a piece of a line from the other rule
            v = {"difference": round(100 * float(n1.sum() / d1.sum() - n0.sum() / d0.sum()), 2), "low": round(100 * float(np.quantile(diff, 0.025)), 2), "high": round(100 * float(np.quantile(diff, 0.975)), 2),
                 **sign_test(n1, d1, n0, d0), "missed_at_our_eye_checks": same, "as_few_at_our_eye_checks": same is not None and same <= out[APP]["missed_per_100"]}
            if name == PLAIN:                                          # described, never decided: this comparison was added after the tuning bills had been read
                out[APP]["described"] = {name: {"label": out[name]["label"], **v}}
                continue
            out[APP].setdefault("against", {})[name] = {"label": out[name]["label"], **v, "verdict": verdict(v),
                                                        "equal_checks": {"checks": budget, "ours": round(100 * float(equal[APP][0].sum() / equal[APP][1].sum()), 2),
                                                                         "other": round(100 * float(equal[name][0].sum() / equal[name][1].sum()), 2), **paired(*equal[APP], *equal[name], pick)}}
        if out[APP].get("against"):
            out[APP]["fewer_than_every_simple_rule"] = fewer_than_all(out[APP]["against"])
            adjust(out[APP]["against"])
    if REFERENCE in miss:                                             # paired: the same resampled bills for both methods
        rng = np.random.default_rng(seed + 1)
        n0, d0 = miss[REFERENCE]
        pick = rng.integers(0, len(bills), (4000, len(bills)))
        for name, (n1, d1) in miss.items():
            if name == REFERENCE:
                continue
            diff = n1[pick].sum(1) / np.maximum(d1[pick].sum(1), 1e-9) - n0[pick].sum(1) / np.maximum(d0[pick].sum(1), 1e-9)
            out[name].update(vs_reference=round(100 * float(n1.sum() / d1.sum() - n0.sum() / d0.sum()), 2),
                             vs_low=round(100 * float(np.quantile(diff, 0.025)), 2), vs_high=round(100 * float(np.quantile(diff, 0.975)), 2))
    return out


def curves(trials, idle, methods: list[Method] = METHODS) -> dict[str, list[list[float]]]:
    """(eye checks per 100 innocent lines, failed batches missed per 100) for every threshold."""
    T, idle_m, out = _by_method(trials), _by_method(idle), {}
    for me in methods:
        if not T[me.name]:
            continue
        pts = {(round(100 * mock.eye_rate(idle_m[me.name], tau), 3), round(100 * float(mock.missed(T[me.name], tau).mean()), 3))
               for tau in mock.grid(_open(T[me.name], idle_m[me.name]), 60)}
        best, keep = 1e9, []
        for x, y in sorted(pts):
            if y < best:
                keep.append([x, y])
                best = y
        out[me.name] = keep
    return out


# ---- accuracy per field -----------------------------------------------------------------------
def _right(name: str, true: str, read: str | None) -> bool:
    if read is None:
        return False
    if name == "batch":
        return codes.batch(true) == codes.batch(read)
    if name == "expiry":
        return codes.expiry(true) is not None and codes.expiry(true) == codes.expiry(read)
    if name in ("qty", "amount", "sno"):
        a, b = money(true), money(read)
        return a is not None and b is not None and abs(a - b) < 0.011
    a, b = " ".join(str(true).lower().split()), " ".join(str(read).lower().split())
    return a == b or SequenceMatcher(None, a, b).ratio() >= 0.85


READERS = {"Patram, page as it arrived": "raw", "Patram, page straightened": "f", "Patram, strips": "s", "Plain OCR": "o", "Aushank": "fspo"}


def fields(readings: list[BillReading], docs: list[Doc]) -> dict[str, dict]:
    """Share of printed values read correctly. A skipped line counts as wrong in every field.
    ``checked`` in the truth names the fields that a person or an exact source vouches for; an unchecked draft scores nobody."""
    out = {}
    for label, use in READERS.items():
        ok, n, rows, found, extra = defaultdict(int), defaultdict(int), 0, 0, 0
        for b, d in zip(readings, docs):
            tl = mock.truth_lines(d.truth)
            ls = [x for x in b.lines if any(uses(k, use) for k in x.views)]
            shown = mock.shown_lines(ls, use)
            pr = mock.pairs(tl, shown)
            rows, found, extra = rows + len(tl), found + len(pr), extra + len(shown) - len(pr)
            for i, t in enumerate(tl):
                for f in FIELDS:
                    if f == "sno" or not t.get(f) or f not in d.truth.get("checked", FIELDS):
                        continue
                    n[f] += 1
                    ok[f] += i in pr and _right(f, t.get(f), shown[pr[i]].get(f))
        if found:
            out[label] = {**{f: round(100 * ok[f] / n[f], 2) for f in FIELDS if n[f]}, "lines_found": round(100 * found / rows, 2), "lines_invented": extra, "lines": rows}
    return out


def rows_check(readings: list[BillReading], docs: list[Doc], m: Matcher | None = None) -> dict[str, dict]:
    """Is every printed row there, and does the arithmetic notice when one is missing? With a matcher, also for the app's own route.

    noticed     pages with a skipped row that were not confirmed, so a person is told to count
    unnoticed   pages with a skipped row that the arithmetic confirmed all the same: the dangerous kind
    confirmed   complete pages for which the arithmetic says so; on the others a person counts for nothing
    """
    out = {}
    routes = {"Patram, one look": lambda b: "f", "Aushank, all looks": lambda b: "fspo"}
    if m is not None:
        routes[AS_RUN] = lambda b: "fspo" if second_look(m, b) else FIRST
    for label, route in routes.items():
        n = found = short = noticed = whole = confirmed = 0
        for b, d in zip(readings, docs):
            use = route(b)
            mine, tl = b.only(use), mock.truth_lines(d.truth)
            rows = mock.shown_lines(mine.lines, use)
            at = mock.pairs(tl, rows)
            left = [x for i, x in enumerate(tl) if i not in at and not x.get("batch")]              # a label whose batch nobody could read, and an amount with or without tax:
            free = [x for j, x in enumerate(rows) if j not in at.values()]                            # only the name is left to know the row by. The same for every reader
            pair = mock.pairs(left, free, 0.3)
            got = len(at) + sum(codes.product_overlap(left[i].get("product"), free[j].get("product")) >= 0.5 for i, j in pair.items() if left[i].get("product") and free[j].get("product"))
            ok = bool(mine.lines) and complete.assess(mine).proven
            n, found = n + len(tl), found + got
            if got < len(tl):
                short, noticed = short + 1, noticed + (not ok)
            else:
                whole, confirmed = whole + 1, confirmed + ok
        out[label] = {"rows": n, "rows_found_percent": round(100 * found / max(1, n), 2), "pages_with_a_skipped_row": short, "noticed": noticed,
                      "unnoticed": short - noticed, "complete_pages": whole, "confirmed": confirmed}
    return out


def benchmark(readings: list[BillReading], docs: list[Doc], board: dict | None, dropped: list[dict], m: Matcher | None = None) -> dict[str, dict]:
    """Medicine lines read right on the public benchmark, by its own rule and split, next to its leaderboard. With a matcher, also
    for the app's own route, which looks twice only where it can matter.

    A line on a page that we had to drop, because it could not be masked, counts as not read. The paired columns compare the
    same printed lines: right for us only, right for the other model only, exact McNemar test.
    """
    out, rng = {}, np.random.default_rng(7)
    for split in sorted({d.truth.get("split") for d in docs}):
        mine = [(b, d) for b, d in zip(readings, docs) if d.truth.get("split") == split and d.truth.get("published")]
        if not mine:
            continue
        gone = {x["bill_id"]: x.get("benchmark_lines", 0) for x in dropped if x["split"] == split}
        lines = sum(len(d.truth["published"]) for _, d in mine) + sum(gone.values())
        r = {"bills": len(mine), "lines": lines, "lines_on_dropped_pages": sum(gone.values()), "readers": {}, "leaderboard": {}, "paired": {}}
        routes = {label: [use] * len(mine) for label, use in BENCH_READERS.items()}
        if m is not None:
            routes[AS_RUN] = ["fspo" if second_look(m, b) else FIRST for b, _ in mine]
        for label, looks in routes.items():
            if not any(uses(k, use) for use, (b, _) in zip(looks, mine) for x in b.lines for k in x.views):
                continue
            right, invented, parts = {k: [False] * n for k, n in gone.items()}, 0, defaultdict(int)
            for use, (b, d) in zip(looks, mine):
                items = bench.items_of(mock.shown_lines(b.only(use).lines, use))
                hit = bench.match(d.truth["published"], items)
                for g, k in zip(d.truth["published"], hit):
                    parts["name"] += k is not None
                    parts["strips"] += k is not None and bench.strips_ok(g, items[k])
                    parts["amount"] += k is not None and bench.amount_ok(g, items[k])
                right[d.doc_id] = [k is not None and bench.line_ok(g, items[k]) for g, k in zip(d.truth["published"], hit)]
                invented += sum(k not in hit and not any(bench.is_optional(o, x["brand"]) for o in d.truth.get("optional") or []) for k, x in enumerate(items))
            num, den = np.array([sum(v) for v in right.values()], float), np.array([len(v) for v in right.values()], float)
            lo, hi = _boot(num, den, rng)
            r["readers"][label] = {"right": int(num.sum()), "low": round(lo * lines, 1), "high": round(hi * lines, 1), "invented": invented, "parts": dict(parts), "kind": "ours" if label == (AS_RUN if m is not None else "Aushank, all looks") else "part"}
            for model, by in (board or {}).get("models", {}).items():
                if split in by:
                    r["leaderboard"][model] = sum(map(sum, by[split].values()))
                    both = [(x, y) for k, v in right.items() for x, y in zip(v, by[split].get(k, []))]
                    a, c, p = bench.mcnemar([x for x, _ in both], [y for _, y in both])
                    r["paired"].setdefault(label, {})[model] = {"only_this_reader": a, "only_the_other": c, "p": round(p, 4)}
        out[split] = r
    return out


def benchmark_markdown(split: str, r: dict) -> str:
    rows = [(v["right"], f"| {'**' if v['kind'] == 'ours' else ''}{k}{'**' if v['kind'] == 'ours' else ''} | {'OCR text' if 'OCR' in k and 'Dawa' not in k else 'the picture'} | {v['right']} | {v['low']:.0f} to {v['high']:.0f} | {v['parts']['name']}, {v['parts']['strips']}, {v['parts']['amount']} | {v['invented']} |")
            for k, v in r["readers"].items()]
    rows += [(n, f"| {m} | OCR text | {n} | | | |") for m, n in r["leaderboard"].items()]
    L = [f"{r['bills']} bills, {r['lines']} labelled medicine lines, split `{split}`. A line is right when name, strips and amount are right, by the benchmark's own rule.", "",
         f"| Reader | Input | Lines right of {r['lines']} | 95% interval | name, strips, amount right | Invented lines |", "|---|---|---|---|---|---|", *[x for _, x in sorted(rows, key=lambda t: -t[0])]]
    ours = next((k for k, v in r["readers"].items() if v["kind"] == "ours"), None)
    for label in [x for x in ("Patram, one look", ours) if x in r["paired"]]:
        L += ["", f"{label}, line by line: " + "; ".join(f"against {m}, {v['only_this_reader']} lines right only here and {v['only_the_other']} only there (p = {v['p']})" for m, v in list(r["paired"][label].items())[:3]) + "."]
    if r["lines_on_dropped_pages"]:
        L += ["", f"{r['lines_on_dropped_pages']} lines are on pages that could not be masked. They count as not read."]
    return "\n".join(L)


def rows_markdown(r: dict) -> str:
    L = ["| Is every printed row there? | Rows found, % | Pages with a skipped row | noticed | unnoticed | Complete pages | confirmed by arithmetic |", "|---|---|---|---|---|---|---|"]
    return "\n".join(L + [f"| {k} | {v['rows_found_percent']} | {v['pages_with_a_skipped_row']} | {v['noticed']} | {v['unnoticed']} | {v['complete_pages']} | {v['confirmed']} |" for k, v in r.items()])


def failures(trials, taus, docs: list[Doc], readings: list[BillReading], method: str = APP) -> list[dict]:
    """Every failed batch that would slip through, with what each look read. All of them: a report that hides some is worthless."""
    by, truth, out = {b.doc_id: b for b in readings}, {d.doc_id: d.truth for d in docs}, []
    ts = [t for t in trials if t.method == method]
    for t, m in zip(ts, mock.missed(ts, taus[method])):
        if m:
            tl = mock.truth_lines(truth[t.doc_id])
            ls = lines_of(by[t.doc_id], BY_NAME[method])
            pr = mock.pairs(tl, mock.shown_lines(ls, "fspo"))
            looks = {k: v.get("batch") for k, v in ls[pr[t.line]].views.items() if uses(k, "fspo")} if t.line in pr else {}
            out.append({"doc_id": t.doc_id, "line": t.line + 1, "batch": tl[t.line].get("batch"), "recipe": truth[t.doc_id].get("recipe"),
                        "why": ("line skipped, page marked 'a line may be missing'" if t.warned else "line skipped") if t.omitted else "misread", "read": looks})
    return out


def second_look_rate(readings: list[BillReading], reg: Registry, ch: Channel, policy: Policy) -> float:
    """Share of bills on which the app spends strips and spelling, with the real list."""
    m = Matcher(reg, ch, policy)
    return float(np.mean([second_look(m, b) for b in readings])) if readings else 0.0


# ---- text -------------------------------------------------------------------------------------
def sentence(u: dict, name: str, where: str = "") -> str:
    """One comparison in words, by the rules of section 4.4. ``u``: the entry of the app's route. ``where``: words such as " on invented bills"."""
    v = u["against"][name]
    figures = f"difference {v['difference']} per 100, 95% interval {v['low']} to {v['high']}, exact p = {v['p']}" + (f", {v['p_adjusted']} after Holm's adjustment for {len(AGAINST) - 1} rules" if "p_adjusted" in v else "")
    if v["verdict"] == "more":
        return f'Ours missed more failed batches than "{v["label"]}"{where} ({figures}).'
    if v["verdict"] != "fewer":
        return f'Against "{v["label"]}"{where} no difference is shown ({figures}).'
    text = f'Ours missed fewer failed batches than "{v["label"]}"{where} ({figures})'
    if v.get("as_few_at_our_eye_checks"):
        text += f', but at no more eye checks than ours that rule misses as few or fewer, {v["missed_at_our_eye_checks"]} against {u["missed_per_100"]} per 100, with its threshold picked after the fact'
    return text + "."


def every_rule_sentence(u: dict) -> str:
    """The sentence about all six rules together, or nothing."""
    if not u.get("fewer_than_every_simple_rule"):
        return ""
    cheap = [v["label"] for v in u["against"].values() if v.get("as_few_at_our_eye_checks")]
    return "Ours missed fewer failed batches than every simple rule that we compare" + (f', but at no more eye checks than ours, with thresholds picked after the fact, {" and ".join(chr(34) + x + chr(34) for x in cheap)} miss as few or fewer' if cheap else "") + "."


def regrouped_sentence(g: dict | None, what: str) -> str:
    return "" if not g else (f"Resampled by {what} ({g['groups']}) instead of by page, the interval of this difference is {g['low']} to {g['high']}; ours is better on {g['groups_better']} and worse on {g['groups_worse']} of them, exact p = {g['p']}. "
                             "This stands beside the comparison and decides nothing.")


def described_sentence(v: dict) -> str:
    """Ours against Patram with exact match. The plan calls it a description, and so does this sentence, whatever the figures are."""
    x = (v.get("described") or {}).get(PLAIN)
    return "" if not x else (f"Described, not decided, and added to the plan after the tuning bills had been read: against {x['label']} the difference is {x['difference']} per 100 (95% interval {x['low']} to {x['high']}), "
                             f"{x['bills_better']} bills better and {x['bills_worse']} worse (exact p = {x['p']}). The app also marked {v['count_bills_per_100']} of 100 bills on which a person must count the lines; plain Patram never warns.")


def against_markdown(v: dict, decides: bool = False) -> str:
    """Ours against the other rules, with both tests: at the thresholds chosen on other pages, and with both rules made to send the same number of lines.
    ``decides``: the one comparison that was fixed for a verdict. Everywhere else the figures describe, and no verdict is printed."""
    if not v.get("against"):
        return ""
    end = " Verdict |" if decides else ""
    L = ["", f"{v['label']} against", "", f"| Rule | Difference in missed per 100 (95% interval) | Bills better / worse, exact p |{' p after Holm |' if decides else ''} The rule at our number of eye checks, its threshold picked after the fact |{end}", "|---|---|---|---|" + ("---|---|" if decides else ""),
         *(f"| {x['label']} | {x['difference']} ({x['low']} to {x['high']}) | {x['bills_better']} / {x['bills_worse']}, p = {x['p']} |" + (f" {x.get('p_adjusted', 'not adjusted, it decides alone')} |" if decides else "")
           + f" {x['missed_at_our_eye_checks']} (ours {v['missed_per_100']}) |" + (f" {x['verdict']} |" if decides else "") for x in v["against"].values())]
    if decides:
        L += ["", *(sentence(v, k) + "  " for k in v["against"]), every_rule_sentence(v)]
        if gone := [k for k in AGAINST if k not in v["against"]]:
            L += ["", f"Not made, because the server gave no token probabilities or the look is missing: {', '.join(BY_NAME[k].label for k in gone)}. In the adjustment each counts as a comparison that failed."]
    else:
        L += ["", "These figures describe these pages. No verdict rests on them."]
    equal = [(x["label"], x["equal_checks"]) for x in v["against"].values() if x.get("equal_checks")]
    if equal:
        L += ["", f"The same with both rules sending exactly {equal[0][1]['checks']:g} of 100 innocent lines to a person, thresholds picked after the fact. It describes and decides nothing.", "",
              "| Rule | Missed per 100, ours / the rule | Difference (95% interval) | Bills better / worse, exact p |", "|---|---|---|---|",
              *(f"| {n} | {x['ours']} / {x['other']} | {x['difference']} ({x['low']} to {x['high']}) | {x['bills_better']} / {x['bills_worse']}, p = {x['p']} |" for n, x in equal)]
    return "\n".join(L)


def second_markdown(x: dict) -> str:
    """Section 4.2 of the plan: the main comparison on invented bills, with its own sentence."""
    u, r = x["methods"][APP], x["methods"][REFERENCE]
    return (f"### Second analysis: the same comparison on invented bills\n\n{x['pages']} pages, {x['lines']} lines, split `{x['split']}`, thresholds from `{x['calibration']}`. Failed batches missed per 100: {u['label']} {u['missed_per_100']}, {r['label']} {r['missed_per_100']}. "
            f"Eye checks per 100 innocent lines: {u['eye_checks_per_100']} and {r['eye_checks_per_100']}.\n\n{sentence(u, REFERENCE, ' on invented bills')} {SECOND_LIMIT}\n\n{regrouped_sentence(x.get('by_layout'), 'layout')}\n")


SECOND_LIMIT = "We made these pages, and the interval holds for this generator only. It does not change the main comparison."


def parts_markdown(by: dict) -> str:
    """Ours and the reference by layout and by damage (section 7 of the plan)."""
    L = []
    for what, rows in by.items():
        L += ["", f"| By {what} | Pages | Lines | Missed per 100: ours | {BY_NAME[REFERENCE].label} | Eye checks per 100: ours | {BY_NAME[REFERENCE].label} |", "|---|---|---|---|---|---|---|",
              *(f"| {k} | {v['pages']} | {v['lines']} | {v[APP]['missed_per_100']} | {v[REFERENCE]['missed_per_100']} | {v[APP]['eye_checks_per_100']} | {v[REFERENCE]['eye_checks_per_100']} |" for k, v in rows.items())]
    return "\n".join(L)


def workload_markdown(methods: dict) -> str:
    """Every method side by side at the same number of eye checks, with what each one costs."""
    if not any("missed_at" in v for v in methods.values()):
        return ""
    L = ["", "Failed batches missed per 100 when every method sends the same number of innocent lines to a person. The number at the thresholds above differs from method to method.", "",
         "| Method | " + " | ".join(f"{c} of 100" for c in CHECKS) + " | Lines it always sends, per 100 | Lines not shown, per 100 | of these without a warning | Wrong stops per 100 look-alikes | Mean share of a bill's lines missed, at most (95%) | Looks |", "|---|" + "---|" * (len(CHECKS) + 6)]
    for v in methods.values():
        if "missed_at" in v:
            L.append(f"| {v['label']} | " + " | ".join(str(v["missed_at"][str(c)]) for c in CHECKS) + f" | {v['floor_eye_checks_per_100']} | {v['dropped_per_100']} | {v['dropped_silently_per_100']} | {v['wrong_stops_on_twins_per_100']} | {v['mean_loss_upper']} | {v['looks']} |")
    return "\n".join(L)


def markdown(name: str, title: str, s: dict) -> str:
    L = [f"### {title}", "", f"{s['bills']} pages, {s['lines']} lines, split `{s['split']}`. Labels: {'; '.join(f'{k} ({n} pages)' for k, n in s.get('labels', {}).items()) or 'not stated'}.", "",
         "| Method | Failed batches missed per 100 (95% interval) | of these, skipped lines on a page marked 'a line may be missing' | Pages marked so, per 100 | Pages with a miss | Eye checks per 100 innocent lines | Wrong stops per 100 innocent lines |",
         "|---|---|---|---|---|---|---|"]
    for v in s["methods"].values():
        b = "**" if v["kind"] == "ours" else ""
        L.append(f"| {b}{v['label']}{b} | {b}{v['missed_per_100']}{b} ({v['missed_low']} to {v['missed_high']}) | {v['missed_on_marked_pages_per_100']} | {'never warns' if v['count_bills_per_100'] is None else v['count_bills_per_100']} | {v['bills_escaped']} of {v['bills']} | {v['eye_checks_per_100']} | {v['false_stops_per_100']} |")
    L += [workload_markdown(s["methods"]), against_markdown(s["methods"].get(APP, {}))]
    if s.get("by"):
        L.append(parts_markdown(s["by"]))
    if s.get("bare_list"):
        L += ["", "The same mock recalls if the list gave the batch number only, without expiry and product. Thresholds unchanged.", "", "| Method | Missed per 100 (95% interval) |", "|---|---|"]
        L += [f"| {v['label']} | {v['missed_per_100']} ({v['missed_low']} to {v['missed_high']}) |" for v in s["bare_list"].values()]
    cols = [f for f in FIELDS if f != "sno" and any(f in v for v in s["fields"].values())]
    L += ["", "| Values read correctly, % | " + " | ".join(cols) + " | lines found |", "|---|" + "---|" * (len(cols) + 1)]
    for lab, v in s["fields"].items():
        L.append(f"| {lab} | " + " | ".join(str(v.get(f, "")) for f in cols) + f" | {v['lines_found']} |")
    if s.get("rows_check"):
        L += ["", rows_markdown(s["rows_check"])]
    return "\n".join(L) + "\n"


def stored_figures(root) -> list[str]:
    """Figures that need a GPU, so a replay can only repeat them: the second live pass, precision, speed and cost. Each names its file."""
    out = []
    read = lambda p: json.loads(p.read_text(encoding="utf-8"))                                                                    # noqa: E731
    f = root / "results/rerun/agreement.json"
    if f.exists():
        a = read(f)
        rows = [f"| {n} | {BY_NAME[m].label} | {v['missed_first']} | {v['missed_second']} | {v['eye_checks_first']} | {v['eye_checks_second']} |" for n, by in a["sets"].items() for m, v in by.items()]
        out.append(f"### Second live pass {a.get('how', 'after a server restart')} (stored, `{f.relative_to(root).as_posix()}`)\n\n{a['identical_replies_percent']}% of {a['replies_compared']} replies were identical.\n\n"
                   "| Pages | Method | Missed, first pass | second pass | Eye checks, first pass | second pass |\n|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n")
    q = [(p, read(p)) for p in sorted(root.glob("results/quant/*/summary.json"))]
    q = [(p, x["sets"]["bills"]) for p, x in q if not x.get("simulated") and "bills" in x["sets"]]
    if q:
        out.append("### Precision, same runtime (stored, `results/quant/`)\n\n| Precision | Batch numbers right, one page look, % | Missed per 100, as the app runs it |\n|---|---|---|\n"
                   + "\n".join(f"| {p.parent.name} | {x['fields'].get('Patram, page straightened', {}).get('batch', '')} | {x['methods'][APP]['missed_per_100']} |" for p, x in q) + "\n")
    s = [(p, x) for p in sorted(root.glob("results/speed_*.json")) if not (x := read(p)).get("simulated")]
    if s:
        out.append("### Speed and cost (stored, `results/speed_*.json`)\n\n| GPU, precision, route | Pages a minute | Response, median and 95th percentile | Rs per 1,000 pages, full queue | one at a time |\n|---|---|---|---|---|\n"
                   + "\n".join(f"| {x['gpu']}, {x['precision']}, {k} | {v['pages_per_minute']} | {v['response_median_s']} s, {v['response_p95_s']} s | {v['inr_per_1000_pages_full_queue']} | {v['inr_per_1000_pages_one_at_a_time']} |"
                               for _, x in s for k, v in x["routes"].items()) + "\n")
    return out


def dump(obj, path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1, ensure_ascii=False), encoding="utf-8")


__all__ = ["collect", "thresholds", "table", "curves", "fields", "failures", "markdown", "dump", "second_look_rate", "check", "rows_check", "rows_markdown", "benchmark", "benchmark_markdown", "stored_figures"]
