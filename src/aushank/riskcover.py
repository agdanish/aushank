"""Where is a reader silently wrong, and what would have caught it? Section 4.3 of docs/TEST_PLAN.md, term by term.

One reading is under test: Patram's one look at the whole page ("f"), or plain OCR ("o"). A value is one field of one labelled printed line:

  right       the value is read as labelled
  wrong       another value is shown. Silent, unless the reader itself marked it
  blank       the line is shown and the value is empty. A wrong value too, but not a silent one: a person sees the gap, so every signal counts it as flagged
  not shown   the line is missing from the reading. Always silent. A signal that is another look catches it when that look has the row

A signal flags values for a person. What counts: how many of the wrong values it catches, what it costs (values flagged, and rows that only the other look
has), and what is left: wrong values per 100 not flagged (risk), and the share not flagged (coverage). Intervals resample whole bills.

Batch and expiry are scored on our labels. Name, strips and amount are scored on the labels of the invoice benchmark by its rule (bench.py), and on pages with
exact labels on those. One test belongs to this analysis: ``one_test``.
"""
from __future__ import annotations

import math
import re

import numpy as np

from . import bench, certify, codes, complete, mock
from .evaluation import APP, REFERENCE, _boot, _right, sign_test
from .methods import BY_NAME
from .parse import money
from .schema import FIELDS, BillReading, uses

READERS = {"patram": ("f", "Patram, one look at the page"), "ocr": ("o", "Plain OCR")}
OURS = ("batch", "expiry")                      # scored on our labels
PUBLIC = ("name", "strips", "amount")           # scored on the benchmark's labels, which never saw our OCR draft
_CELL = {"name": "product", "strips": "qty"}    # where a field of the benchmark sits in a reading
POINTS = (0.35, 0.70, 0.90, 0.99)               # "check every value whose least certain token is below this probability"
OWN = "probability_35"                          # the app's own limit (check.HARDLY): the point that the union uses
UNION = ("abstention", OWN, "strips", "ocr")
OTHER = {"abstention": "fd", "strips": "s", "ocr": "o"}      # signals that are another look, and the look
FEW = 10                                        # with fewer wrong values only counts are given
NONE_SHOWN = "no difference shown between the two"

LABELS = {"abstention": "Patram's own marks and blanks, two requests", "strips": "Enlarged strips read something else, or only one of the two has it",
          "ocr": "Plain OCR reads something else, or only one of the two has it", "arithmetic": "The page look alone does not prove the row count (whole page)", "union": "Any of the first four, token limit 0.35"}
LABELS |= {f"probability_{int(100 * p):02d}": f"Least certain token below {p:.2f}" for p in POINTS}
ORDER = ("abstention", *(f"probability_{int(100 * p):02d}" for p in POINTS), "strips", "ocr", "arithmetic", "union")


def _int(v):
    m = re.match(r"\s*(\d+)", str(v or ""))                          # as bench.items_of reads a quantity
    return int(m[1]) if m else None


def _value(field: str, text):
    """The value as it is compared between two readings. None: nothing was read."""
    if field == "batch":
        return codes.batch(text)
    if field == "expiry":
        return codes.expiry(text)
    if field == "strips":
        return _int(text)
    if field == "amount":
        return money(text)
    return str(text).strip() or None if text else None


def _same(field: str, a, b) -> bool:
    if field == "name":
        return bench.same_medicine(a, b)
    if field == "amount":
        return abs(a - b) <= bench.TOLERANCE
    return a == b


class _Field:
    """The values of one field for one reader, bill by bill."""

    def __init__(self):
        self.rows = []                          # (bill, case, {signal: flagged}, probability of the least certain token or None, silent)
        self.extra = []                         # (bill, signal): a row that only the other look has and no label knows. It costs a look and catches nothing

    def add(self, bill: str, case: str, flags: dict, prob: float | None, silent: bool) -> None:
        if case == "blank":
            flags = {k: True for k in flags}    # a gap is seen whatever the signal says
        if sum(k in flags for k in UNION) > 1:                       # plain OCR has one of the four: no union
            flags["union"] = any(flags.get(k, False) for k in UNION)
        self.rows.append((bill, case, flags, prob, silent))


def _has(readings: list[BillReading], view: str) -> set:
    """Which signals this recording can give at all. One that it cannot give (no strips at all, no probabilities) is left out, not counted as silent."""
    seen = set()
    for b in readings:
        for ln in b.lines:
            for k, v in ln.views.items():
                seen.add(k if k in ("fd", "raw") else k[0])
                if k == view:
                    seen |= {("probability", n) for n, c in v.cells.items() if c.logprob is not None}
    return seen


def _signals(field: str, line, view: str, has: set) -> tuple[dict, float | None]:
    """Signals on one shown value."""
    name = _CELL.get(field, field)
    cell = line.views[view].cells.get(name)
    mine = None if cell is None else _value(field, cell.value)
    out, prob = {}, None
    if view == "f" and "fd" in has:
        other = line.views["fd"].cells.get(name) if "fd" in line.views else None
        out["abstention"] = (cell is not None and cell.mark != "clear") or other is None or other.mark != "clear" or _value(field, other.value) is None
    if ("probability", name) in has:                                  # a reader that scores batch numbers only has no score for an expiry
        prob = None if cell is None or cell.logprob is None else math.exp(min(0.0, cell.logprob))
        for p in POINTS:
            out[f"probability_{int(100 * p):02d}"] = prob is None or prob < p            # no probability is not known, never sure
    if view == "f":
        for signal in ("strips", "ocr"):
            if (kind := OTHER[signal]) in has:
                got = [x for k, v in line.views.items() if uses(k, kind) and (x := _value(field, v.get(name))) is not None]
                out[signal] = bool(got) if mine is None else not got or any(not _same(field, mine, x) for x in got)
    return out, prob


def _only_others(b: BillReading, view: str, has: set) -> dict[str, list]:
    """For every signal that is another look: the rows which that look has and the reading under test has not."""
    if view != "f":
        return {}
    return {s: [ln for ln in b.lines if view not in ln.views and any(uses(k, kind) for k in ln.views)] for s, kind in OTHER.items() if kind in has}


def _judge(field: _Field, bill: str, name: str, case: str, line, view: str, has: set, whole: dict) -> None:
    flags, prob = _signals(name, line, view, has)
    marked = line.views[view].cells.get(_CELL.get(name, name)).mark != "clear" if case == "wrong" else False
    field.add(bill, case, {**flags, **whole}, prob, case == "wrong" and not marked)


def _skipped(field: _Field, bill: str, found: dict[str, bool], whole: dict, has: set, name: str) -> None:
    """A labelled value on a line that is not shown: no token, so no probability. Another look catches it when it has the row."""
    probs = {f"probability_{int(100 * p):02d}": False for p in POINTS} if ("probability", _CELL.get(name, name)) in has else {}
    field.add(bill, "not shown", {**probs, **found, **whole}, None, True)


def _ours(f: dict[str, _Field], b: BillReading, truth: dict, bill: str, view: str, has: set, whole: dict, others: dict) -> dict[int, bool]:
    """Our labels: batch and expiry, and all five fields where the labels are exact and there is no public benchmark. Returns printed line -> silently wrong, for the batch."""
    names = [n for n in ((*OURS, *PUBLIC) if "published" not in truth else OURS) if _CELL.get(n, n) in truth.get("checked", FIELDS)]
    lines = [ln for ln in b.lines if view in ln.views]
    tl = mock.truth_lines(truth)
    shown = mock.shown_lines(lines, view)
    at, silent = mock.pairs(tl, shown), {}
    gone = [i for i in range(len(tl)) if i not in at]
    seen, spare = {}, {}
    for s, rows in others.items():
        hit = mock.pairs([tl[i] for i in gone], mock.shown_lines(rows, OTHER[s]))
        seen[s], spare[s] = {gone[i] for i in hit}, len(rows) - len(hit)
    for name in names:
        for s, n in spare.items():
            f[name].extra += [(bill, s)] * n
        for i, t in enumerate(tl):
            true = t.get(_CELL.get(name, name))
            if not true or _value(name, true) is None:
                continue
            if i not in at:
                _skipped(f[name], bill, {s: i in x for s, x in seen.items()}, whole, has, name)
            else:
                line = lines[at[i]]
                read = _value(name, line.views[view].get(_CELL.get(name, name)))
                ok = read is not None and (_right(name, true, read) if name in OURS else _same(name, _value(name, true), read))
                _judge(f[name], bill, name, "blank" if read is None else "right" if ok else "wrong", line, view, has, whole)
            if name == "batch":
                silent[i] = f[name].rows[-1][4]
    return silent


def _items(lines: list, look) -> list[dict]:
    return [{"brand": look(ln, "product") or "", "strips": _int(look(ln, "qty")), "units": None, "amount": money(look(ln, "amount"))} for ln in lines]


def _pair(labels: list[dict], items: list[dict]) -> tuple[list, list[bool]]:
    """Lines are paired by name as the benchmark's scorer does. What is left over is paired by strips and amount together, so that a misread name is a wrong name and not a missing line."""
    hit = bench.match(labels, items)
    named = [k is not None for k in hit]
    for n, g in enumerate(labels):
        if hit[n] is None:
            hit[n] = next((k for k, x in enumerate(items) if k not in hit and bench.line_ok(g, x)), None)
    return hit, named


def _public(f: dict[str, _Field], b: BillReading, truth: dict, bill: str, view: str, has: set, whole: dict, others: dict) -> None:
    """Name, strips and amount against the benchmark's labels."""
    labels = truth.get("published") or []
    lines = [ln for ln in b.lines if view in ln.views]
    items = _items(lines, lambda ln, n: ln.views[view].get(n))
    hit, named = _pair(labels, items)
    gone, seen = [n for n, k in enumerate(hit) if k is None], {}
    for s, rows in others.items():
        theirs = _items(rows, lambda ln, n, kind=OTHER[s]: next((v.get(n) for k, v in sorted(ln.views.items()) if uses(k, kind) and v.get(n)), None))
        at, _ = _pair([labels[n] for n in gone], theirs)
        seen[s] = {n for n, k in zip(gone, at) if k is not None}
        # creams, syrups and injections are on the bill but not labelled: such a row is no mistake of the other look
        spare = sum(k not in at and not any(bench.is_optional(o, x["brand"]) for o in truth.get("optional") or []) for k, x in enumerate(theirs))
        for name in PUBLIC:
            f[name].extra += [(bill, s)] * spare
    for n, (g, k, ok) in enumerate(zip(labels, hit, named)):
        for name in PUBLIC:
            if name == "amount" and g.get("amounts") is None:
                continue
            if k is None:
                _skipped(f[name], bill, {s: n in x for s, x in seen.items()}, whole, has, name)
                continue
            x = items[k]
            if name == "name":
                case = "blank" if not x["brand"] else "right" if ok else "wrong"
            elif name == "strips":
                case = "blank" if x["strips"] is None else "right" if bench.strips_ok(g, x) else "wrong"
            else:
                case = "blank" if x["amount"] is None else "right" if bench.amount_ok(g, x) else "wrong"
            _judge(f[name], bill, name, case, lines[k], view, has, whole)


def _pct(x: float) -> float | None:
    return None if x != x else round(100 * float(x), 2)


def _ratio(num: np.ndarray, den: np.ndarray, seed: int = 0) -> tuple[float | None, float | None, float | None]:
    """sum / sum in percent with its interval by bills. Nothing seen, or everything: the bound for whole bills instead."""
    if not den.sum():
        return None, None, None
    lo, hi = _boot(num, den, np.random.default_rng(seed))
    if not num.any():
        hi = certify.upper_bound(num[den > 0] / den[den > 0], 0.025)
    elif (num == den).all():                                          # and the same when nothing got away
        lo = 1 - certify.upper_bound(0 * num[den > 0], 0.025)
    return _pct(num.sum() / den.sum()), _pct(lo), _pct(hi)


def _score(t: np.ndarray, few: bool, seed: int = 0) -> dict:
    """``t``: one row per bill: wrong values, of these caught, values flagged, rows flagged that no label knows, values."""
    wrong, caught, flagged, extra, n = t.T
    c, cl, ch = _ratio(caught, wrong, seed)
    g, gl, gh = _ratio(flagged + extra, n, seed)
    left = n - flagged
    out = {"flagged": int(flagged.sum()), "rows_added": int(extra.sum()), "wrong": int(wrong.sum()), "caught": int(caught.sum()), "passed": int((wrong - caught).sum()), "few": few}
    if few:
        return out
    out.update(flagged_per_100=g, flagged_low=gl, flagged_high=gh, caught_percent=c, caught_low=cl, caught_high=ch, coverage_percent=_pct(left.sum() / n.sum()),
               risk_per_100=_pct((wrong - caught).sum() / left.sum()) if left.sum() else None)
    if len(t) > 1:                                                    # does it do more than flag at random? Its share of the wrong values against its share of everything
        pick = np.random.default_rng(seed).integers(0, len(t), (2000, len(t)))
        s = [x[pick].sum(1) for x in (caught, wrong, flagged + extra, n + extra)]
        d = s[0] / np.maximum(s[1], 1e-9) - s[2] / np.maximum(s[3], 1e-9)
        out["more_than_chance"] = bool(np.quantile(d[s[1] > 0], 0.025) > 0) if (s[1] > 0).any() else False
    return out


def _table(field: _Field, signal: str, bills: list[str]) -> np.ndarray:
    at = {b: i for i, b in enumerate(bills)}
    out = np.zeros((len(bills), 5))
    for bill, case, flags, _, _ in field.rows:
        bad, mark = case != "right", bool(flags.get(signal, False))
        out[at[bill]] += (bad, bad and mark, mark, 0, 1)
    looks = [s for s in UNION if s in OTHER] if signal == "union" else [signal]
    for bill, s in field.extra:
        if bill in at and s in looks:
            out[at[bill], 3] += 1
    return out


def _curve(field: _Field, points: int = 60) -> list[list[float]]:
    """[coverage %, wrong values per 100 not flagged, probability] for "check every value whose least certain token is below the probability"."""
    rows = [(case, p) for _, case, _, p, _ in field.rows]
    probs = sorted({p for case, p in rows if p is not None and case != "blank"})
    if not probs:
        return []
    cuts = [0.0, *probs, 1.01]
    if len(cuts) > points:
        cuts = [cuts[i] for i in sorted({round(x) for x in np.linspace(0, len(cuts) - 1, points)})]
    out = []
    for cut in cuts:
        left = [case for case, p in rows if case == "not shown" or case != "blank" and p is not None and p >= cut]
        if left:
            out.append([round(100 * len(left) / len(rows), 3), round(100 * sum(c != "right" for c in left) / len(left), 3), round(float(cut), 6)])
    return out


def _summary(field: _Field, labels: str) -> dict:
    rows = field.rows
    bills = sorted({r[0] for r in rows})
    n, at = len(rows), {b: i for i, b in enumerate(bills)}
    count = {k: sum(r[1] == k for r in rows) for k in ("right", "wrong", "blank", "not shown")}
    misread = sum(r[4] and r[1] == "wrong" for r in rows)
    quiet = np.zeros((len(bills), 2))
    for bill, _, _, _, silent in rows:
        quiet[at[bill]] += (silent, 1)
    per, lo, hi = _ratio(quiet[:, 0], quiet[:, 1])
    bad = n - count["right"]
    names = [s for s in ORDER if any(s in r[2] for r in rows)]
    out = {"labels": labels, "bills": len(bills), "values": n, "right": count["right"], "wrong": count["wrong"], "blank": count["blank"], "not_shown": count["not shown"], "all_wrong": bad,
           "silent": {"values": int(quiet[:, 0].sum()), "misread": misread, "skipped": count["not shown"], "per_100": per, "low": lo, "high": hi,
                      "misread_per_100": round(100 * misread / n, 2), "skipped_per_100": round(100 * count["not shown"] / n, 2)},
           "signals": {s: {"label": LABELS[s], **_score(_table(field, s, bills), bad < FEW)} for s in names}}
    if curve := _curve(field):
        out["curves"] = {"probability": curve}
    return out


def as_doubtful(field: _Field) -> np.ndarray:
    """For every value of the field, the share of it that token probability flags when it flags as many values as plain OCR does, the most doubtful first. An empty value comes before
    all others, as it does for OCR. Values tied at the cut share what is left equally. A line that is not shown has no token and cannot be flagged."""
    k = sum(bool(r[2].get("ocr")) for r in field.rows) + sum(s == "ocr" for _, s in field.extra)
    score = np.array([-1.0 if case == "not shown" else 2.0 if case == "blank" else 1.0 if p is None else 1 - p for _, case, _, p, _ in field.rows])
    can = np.sort(score[score >= 0])[::-1]
    if k >= len(can):
        return (score >= 0).astype(float)
    cut = can[k]
    return np.where(score > cut, 1.0, np.where(score == cut, (k - (can > cut).sum()) / (can == cut).sum(), 0.0))


def one_test(fields: dict[str, _Field], seed: int = 0) -> dict:
    """The one test of section 4.3: does plain OCR catch more of Patram's wrong values than token probability, at the same number of flagged values in each field, five fields pooled?

    ``bills_better`` and ``bills_worse``: OCR caught more, or fewer. Less than half a value, which only the sharing of ties makes, counts as none."""
    fields = {k: v for k, v in fields.items() if v.rows}
    without = [k for k, v in fields.items() if not any(r[3] is not None for r in v.rows)]
    if not fields or without:
        return {"made": False, "why": "the server gave no token probabilities" + (f" for {', '.join(without)}" if fields and len(without) < len(fields) else "") if fields else "there are no labelled values"}
    if not any("ocr" in r[2] for v in fields.values() for r in v.rows):
        return {"made": False, "why": "there is no plain OCR reading beside it"}
    bills = sorted({r[0] for v in fields.values() for r in v.rows})
    at, t, by = {b: i for i, b in enumerate(bills)}, np.zeros((len(bills), 3)), {}
    for name, v in fields.items():
        mine = np.zeros(3)
        for (bill, case, flags, _, _), token in zip(v.rows, as_doubtful(v)):
            if case != "right":
                x = (float(bool(flags.get("ocr"))), float(token), 1.0)
                t[at[bill]] += x
                mine += x
        by[name] = {"wrong": int(mine[2]), "flagged": sum(bool(r[2].get("ocr")) for r in v.rows) + sum(s == "ocr" for _, s in v.extra), "ocr": int(mine[0]), "token": round(float(mine[1]), 1)}
    ocr, token, wrong = t.T
    if not wrong.sum():
        return {"made": False, "why": "no value was wrong"}
    pick = np.random.default_rng(seed + 1).integers(0, len(bills), (4000, len(bills)))
    w = wrong[pick].sum(1)
    d = (ocr - token)[pick].sum(1)[w > 0] / w[w > 0]
    signs = sign_test(-np.where(np.abs(ocr - token) < 0.5, token, ocr), np.ones(len(bills)), -token, np.ones(len(bills)))      # it counts who is smaller, so both are turned round
    public = sum(by[k]["ocr"] - by[k]["token"] for k in PUBLIC if k in by)
    out = {"made": True, "bills": len(bills), "wrong": int(wrong.sum()), "ocr": int(ocr.sum()), "token": round(float(token.sum()), 1), "ocr_percent": _pct(ocr.sum() / wrong.sum()), "token_percent": _pct(token.sum() / wrong.sum()),
           "difference": _pct((ocr - token).sum() / wrong.sum()), "low": _pct(np.quantile(d, 0.025)), "high": _pct(np.quantile(d, 0.975)), **signs,
           "difference_on_name_strips_amount": round(public, 1), "fields": by}
    return {**out, "verdict": test_verdict(out)}


def test_verdict(x: dict) -> str:
    """All three have to agree: the interval by bills, the exact sign test, and the sign on the three fields whose labels never saw our OCR draft."""
    way = 1 if x["low"] > 0 else -1 if x["high"] < 0 else 0
    if not way or x["p"] >= 0.05 or x["difference_on_name_strips_amount"] * way <= 0 or (x["bills_better"] - x["bills_worse"]) * way <= 0:
        return NONE_SHOWN
    return "plain OCR catches more" if way > 0 else "token probability catches more"


def _recall(silent: dict[tuple[str, int], bool], trials: list, idle: list, taus: dict[str, float]) -> dict:
    """Our matcher needs a list, so it stands apart from the signals. Batch numbers only, from the mock recalls of the report: of the silently wrong ones, how many do the app's rule and
    the reference still stop or send to a person when the true batch is listed, and how many innocent lines does each send with the real list."""
    out = {}
    for name in (APP, REFERENCE):
        flag = {(t.doc_id, t.line): t.stop or t.need >= taus[name] for t in trials if t.method == name} if name in taus else {}
        if flag:
            bad = [k for k, x in silent.items() if x]
            out[name] = {"label": BY_NAME[name].label, "silently_wrong": len(bad), "caught": sum(bool(flag.get(k, False)) for k in bad), "eye_checks_per_100": round(100 * mock.eye_rate([x for x in idle if x.method == name], taus[name]), 2)}
    return out


def report(readings: list[BillReading], docs: list, trials: list | None = None, idle: list | None = None, taus: dict[str, float] | None = None, readers: tuple = ("patram", "ocr"), units: dict[str, str] | None = None) -> dict:
    """One entry per reader. ``trials``, ``idle`` and ``taus`` add the row of our matcher. ``units``: page -> the printed sheet it shows."""
    out = {}
    for key in readers:
        view, title = READERS[key]
        if not any(view in ln.views for b in readings for ln in b.lines):
            continue
        has, fields, silent = _has(readings, view), {n: _Field() for n in (*OURS, *PUBLIC)}, {}
        for b, d in zip(readings, docs):
            whole = {"arithmetic": not complete.assess(b.only("f")).proven} if view == "f" else {}
            others, bill = _only_others(b, view, has), (units or {}).get(b.doc_id, b.doc_id)
            if d.truth.get("lines"):
                silent.update({(b.doc_id, i): x for i, x in _ours(fields, b, d.truth, bill, view, has, whole, others).items()})
            if d.truth.get("published"):
                _public(fields, b, d.truth, bill, view, has, whole, others)
        stored = "; ".join(sorted({d.truth.get("labels") or "known exactly" for d in docs if d.truth.get("lines")}))
        public = any("published" in d.truth for d in docs)
        got = {n: _summary(f, "the invoice benchmark's published labels" if n in PUBLIC and public else stored) for n, f in fields.items() if f.rows}
        if got:
            out[key] = {"label": title, "fields": got}
            if view == "f":
                out[key]["test"] = one_test(fields)
                if trials and taus and (row := _recall(silent, trials, idle or [], taus)):
                    out[key]["matcher"] = row
    return out


def silent_sentence(f: dict, reader: str = "One look by Patram") -> str:
    """The headline number of section 4.3. It describes the reader; no test belongs to it."""
    s = f["silent"]
    return (f"{reader} gave {s['per_100']} of 100 batch numbers silently wrong (95% interval {s['low']} to {s['high']}): of {f['values']} labelled lines, {s['misread']} misread without a mark of its own and {s['skipped']} not shown at all.")


def test_sentence(x: dict) -> str:
    if not x["made"]:
        return f"Plain OCR was not tested against token probability: {x['why']}."
    head = f"Plain OCR against Patram's token probability, at the same number of flagged values in each field: {x['ocr']} and {x['token']} of {x['wrong']} wrong values caught"
    tests = f"difference {x['difference']} points, 95% interval {x['low']} to {x['high']}, exact p = {x['p']}"
    return f"{head} ({tests})" + (f": {x['verdict']}." if x["verdict"] else ".")


def matcher_sentence(row: dict) -> str:
    n = next(iter(row.values()))["silently_wrong"]
    return (f"Our matcher needs a list, so it stands apart. With the true batch on the list, of these {n} silently wrong batch numbers "
            + " and ".join(f"\"{v['label']}\" still stops or sends to a person {v['caught']} ({v['eye_checks_per_100']} eye checks per 100 innocent lines)" for v in row.values()) + ".")


def markdown(name: str, r: dict, decides: bool = True) -> str:
    """One table per reader and field, for results/report.md. ``decides``: the pages that the one test was fixed for, the public bills. Elsewhere the same figures describe."""
    L = [f"### Where is the reading silently wrong, and what catches it: {name}", "",
         "Silently wrong: misread without a mark of the reader's own, or not shown at all. Risk: wrong values left per 100 values not flagged. Coverage: share of values not flagged. An empty value counts as flagged by every signal. 95% intervals by bill. "
         "The signals are described; only the one test below compares two of them."]
    span = lambda a, b, c: "" if a is None else f"{a} ({b} to {c})"                                                                         # noqa: E731
    for key, x in r.items():
        L += ["", f"**{x['label']}**", "", "| Field | Labelled values | Silently wrong per 100 | misread | not shown | Empty | Labels |", "|---|---|---|---|---|---|---|"]
        L += [f"| {field} | {f['values']} on {f['bills']} bills | {span(f['silent']['per_100'], f['silent']['low'], f['silent']['high'])} | {f['silent']['misread']} | {f['silent']['skipped']} | {f['blank']} | {f['labels']} |" for field, f in x["fields"].items()]
        for field, f in x["fields"].items():
            if not f["signals"]:
                continue
            L += ["", f"{x['label']}, {field}, {f['all_wrong']} wrong values." + (f" Fewer than {FEW}: counts only." if f["all_wrong"] < FEW else ""), ""]
            if f["all_wrong"] < FEW:
                L += ["| Signal | Values flagged | Rows only the other look has | Wrong values caught |", "|---|---|---|---|"]
                L += [f"| {s['label']} | {s['flagged']} | {s['rows_added']} | {s['caught']} of {s['wrong']} |" for s in f["signals"].values()]
                continue
            L += ["| Signal | Flagged per 100 values | Wrong values caught | in % | Risk | Coverage, % | More than flagging at random? |", "|---|---|---|---|---|---|---|"]
            L += [f"| {s['label']} | {span(s['flagged_per_100'], s['flagged_low'], s['flagged_high'])} | {s['caught']} of {s['wrong']} | {span(s['caught_percent'], s['caught_low'], s['caught_high'])} | {'' if s['risk_per_100'] is None else s['risk_per_100']} | {s['coverage_percent']} | "
                  f"{'yes' if s.get('more_than_chance') else 'nothing shown'} |" for s in f["signals"].values()]
        if x.get("matcher"):
            L += ["", matcher_sentence(x["matcher"])]
        if t := x.get("test"):
            L += ["", "**The one test.** " + test_sentence(t) if decides else "The test of this analysis is made on the public bills alone. The same figures here describe. " + test_sentence({**t, "verdict": ""})]
            if t["made"]:
                L += [f"On {t['bills_better']} bills plain OCR caught more, on {t['bills_worse']} fewer. On name, strips and amount alone the difference is {t['difference_on_name_strips_amount']} values.", "",
                      "| Field | Wrong values | Values flagged by each | caught by plain OCR | by token probability |", "|---|---|---|---|---|", *(f"| {k} | {v['wrong']} | {v['flagged']} | {v['ocr']} | {v['token']} |" for k, v in t["fields"].items())]
    return "\n".join(L) + "\n"
