"""Which decision rule is the simplest that is at least as safe as the V1 app, at less human work and fewer calls of Patram?

  python scripts/v3/decide_eval.py tune         60 invented calibration pages: every rule and its threshold, decide_tune.json
  python scripts/v3/decide_eval.py choose       the rule that v3/decide.py ships, from decide_tune.json alone, decide_choice.json
  python scripts/v3/decide_eval.py test         the same thresholds on the 100 invented test pages of V1, decide_test.json
  python scripts/v3/decide_eval.py witnesses    which readers fail together, decide_witnesses.json
  python scripts/v3/decide_eval.py power        what a comparison on locked pages can show, decide_power.json
  python scripts/v3/decide_eval.py challenge    the shipped rule and its rivals on the development challenge pages that Patram has read, by family, decide_challenge.json
  python scripts/v3/decide_eval.py short        short numbers that lose a character, decide_short.json

Invented pages only. Until the organisers have said whether masked real bills may be used, this script cannot load them (``SETS``), and no choice rests on them.
Development, not a confirmation: the 100 test pages had been seen before V3 was thought of, and the author had read the list of wrong readings on both sets, and on the
real bills, before writing the rules. Everything runs on recordings; no model is called.

The rules of V1 run beside the new ones through the frozen mock recall. A rule of V3 runs through v3/decide.py itself, so the table measures the function that ships.
"""
from __future__ import annotations

import json
import math
import pickle
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts/rigour")]

import numpy as np                                                                  # noqa: E402
from scipy import stats                                                             # noqa: E402

import baseline_load as base                                                        # noqa: E402
import baseline_simple                                                              # noqa: E402, F401  registers the simple rules in BY_NAME
from baseline_load import ev, mock                                                  # noqa: E402
from v2_complete import ledger                                                      # noqa: E402

from aushank import codes, complete, data                                                     # noqa: E402
from aushank.backends import Replay                                                 # noqa: E402
from aushank.match import Matcher                                                   # noqa: E402
from aushank.methods import ALWAYS, BY_NAME, LISTED, NEVER, PART, Method, _edits, second_look  # noqa: E402
from aushank.reader import Config, Reader                                           # noqa: E402
from v3 import decide as d3                                                         # noqa: E402

OUT = ROOT / "results/v3"
NOTE = "Development on recordings of invented pages. The test pages had been seen before. No confirmation. No real bill was used for any number or choice in this file."
BUDGET = 3.0                                                                        # eye checks per 100 innocent lines, the rule of the plan
SETS = {"tune": ("synthetic", "calibration"), "test": ("synthetic", "test")}
R = d3.Rule

OLD = ("plain", "near_expiry", "linkage", "ocr_part", "disagree", "fo_edits", "fo_part", "fo_linkage", "doubt_fo", "lean_edits", "lean_part", "lean_linkage", "lean_no_ocr", "lean_no_prob", "edits_all", "linkage_all", "aushank", "lean")

# name -> (switches of decide.py, which recorded look stands for the second one: p the spelled row, s the strip)
NEW: dict[str, tuple[d3.Rule, str]] = {
    "v3_linkage": (R(), ""),
    "v3_token": (R(sure="token"), ""),
    "v3_agree": (R(sure="agree"), ""),
    "v3_join": (R(join=True), ""),
    "v3_paper": (R(join=True, paper=True), ""),
    "v3_border_ocr": (R(join=True, paper=True, part="border", who="o"), ""),
    "v3_border": (R(join=True, paper=True, part="border"), ""),
    "v3_any_ocr": (R(join=True, paper=True, part="any", who="o"), ""),
    "v3_any": (R(join=True, paper=True, part="any"), ""),
    "v3_any_agree": (R(join=True, paper=True, part="any", sure="agree"), ""),
    "v3_border_agree": (R(join=True, paper=True, part="border", sure="agree"), ""),
    "v3_short3": (R(join=True, paper=True, part="border", short=3), ""),
    "v3_short4": (R(join=True, paper=True, part="border", short=4), ""),
    "v3_short5": (R(join=True, paper=True, part="border", short=5), ""),
    "v3_short5_any": (R(join=True, paper=True, part="any", short=5), ""),
    **{f"v3_{look}_{again}_{use}": (R(join=True, paper=True, part="border", again=again, use=use), look)
       for look in "ps" for again in ("differ", "near", "differ_or_near", "always") for use in ("union", "vote")},
}
D = dict(model="doubt", join=True, paper=True)
NEW |= {
    "d_first": (R(model="doubt"), ""),
    "d_join": (R(model="doubt", join=True), ""),
    "d_paper": (R(**D), ""),
    "d_score": (R(**D, alone="score"), ""),
    "d_glue": (R(**D, alone="score", glue=True), ""),
    "d_no_probabilities": (R(**D, alone="score", probabilities=False), ""),
    "d_short3": (R(**D, alone="score", short=3), ""),
    "d_short4": (R(**D, alone="score", short=4), ""),
    "d_short5": (R(**D, alone="score", short=5), ""),
    **{f"d_{look}_{again}": (R(**D, alone="score", again=again), look) for look in "ps" for again in ("differ", "near", "differ_or_near")},
    "d_s_always": (R(**D, alone="score", again="always"), "s"),
}
EDITS = ("e_part_both",)                                                            # the simple rule in edits with a part allowed in both readings: no weights, no list frequencies
NAMES = (*OLD, *NEW, *EDITS)


def pages(name: str, split: str) -> tuple[list, list, list, list]:
    """(docs, readings of all looks, readings of one look and OCR alone, seconds per look). The third is what a V3 without a second look would have: the same
    page look and the same OCR, put together without any help of the strips."""
    f = base.CACHE / f"v3-{name}-{split.replace('+', '-')}.pkl"
    docs = data.picked(name, split, data.load(name, split, to="nobody"))
    if f.exists():
        got, took = pickle.loads(f.read_bytes())
    else:
        rcfg = json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))
        tape, got, took = ROOT / "results/recordings" / f"{name}-{split.replace('+', '-')}.jsonl", [], []
        for c in (Config(**rcfg, ask_doubt=True, ask_raw=True), Config(**{**rcfg, "use_strips": False, "use_spell": False})):
            r = Reader(Replay(None, tape, "replay"), c)
            got.append(r.read(docs))
            took = took or [{k: x.seconds for k, x in one.items()} for one in r.last_replies]
        base.CACHE.mkdir(parents=True, exist_ok=True)
        f.write_bytes(pickle.dumps((got, took)))
    keep = [i for i, x in enumerate(docs) if x.truth["lines"]]
    docs, full, first, took = ([xs[i] for i in keep] for xs in (docs, *got, took))
    return docs, full, first, took


def anchors(readings: list, name: str, split: str) -> dict:
    """The stand-in for v3/ledger.py: (bill, line) -> does it stand on a printed row? OCR says yes, else a free row of ink; None where the ink was not measured."""
    ink = json.loads((ROOT / "results/rigour/safety_ink_rows.json").read_text(encoding="utf-8")).get(f"{name}:{split}", {})
    out = {}
    for b in readings:
        rows = [tuple(x) for x in ink.get(b.doc_id, {}).get("rows", [])]
        lost = set(ledger(rows, [x.views["o"].band if "o" in x.views else None for x in b.lines])[1]) if rows else set()
        for i, x in enumerate(b.lines):
            out[b.doc_id, i] = True if "o" in x.views else None if not rows else i not in lost
    return out


def see(ln, bill, on_paper: dict, look: str = "") -> d3.Evidence:
    e = d3.evidence(ln, on_paper.get((bill.doc_id, ln.index)), look or "p")
    return e if look else replace(e, second=None)


def method(name: str, on_paper: dict) -> Method:
    """A rule of decide.py as a method of the frozen mock recall."""
    rule, look = NEW[name]

    def judge(ln, m, bill):
        v = d3.decide_line(see(ln, bill, on_paper, look), m, math.inf, rule)
        need = LISTED if v.listed else ALWAYS if v.score == math.inf else NEVER if v.score == -math.inf else v.score
        return v.state == d3.STOP, need
    return Method(name, name, "fo" + look, judge)


def _both(part):
    """Fuzzy match and expiry, where a part of the number counts in the reading of Patram as well."""
    plain, alone = _edits("fo", True, part), _edits("o", True, part)

    def judge(ln, m, bill):
        stop, need = plain(ln, m, bill)
        if "f" in ln.views and codes.batch(ln.views["f"].get("batch")) and need not in (ALWAYS, NEVER):
            need = max(need, alone(replace(ln, views={"o": ln.views["f"]}), m, bill)[1])      # the frozen rule allows a part to OCR alone, so Patram's reading is handed in as one
        return stop, need
    return judge


def one_set(name: str, split: str) -> dict:
    """Mock recalls of every rule on one set, with what each rule costs."""
    docs, full, first, took = pages(name, split)
    reg, ch, pol = base.setting(name)
    trials, idle = ev.collect(full, docs, reg, ch, pol, [BY_NAME[k] for k in OLD])
    m = Matcher(reg, ch, pol)
    app = [second_look(m, b) for b in full]
    all_looks = [sum(k not in ("o", "geom", "fd", "raw") for k in t) for t in took]        # page, totals, where, strips, spelled rows
    calls = {}
    for k in OLD:
        me = BY_NAME[k]
        calls[k] = 0 if me.views == "o" else sum(n if again else 2 for n, again in zip(all_looks, app)) if me.lean else sum(all_looks) if set("sp") & set(me.views) else len(docs)
    unanchored, no_record = Counter(), Counter()
    for k in (*NEW, *EDITS):
        rule, look = NEW.get(k, (R(join=True), ""))
        got = [d3.join(b.only("fo" + look)) if rule.join else b.only("fo" + look) for b in (full if look else first)]
        on = anchors(got, name, split)
        BY_NAME[k] = me = method(k, on) if k in NEW else Method(k, k, "fo", _both(PART))
        t, i = ev.collect(got, docs, reg, ch, pol, [me])
        trials, idle, calls[k] = trials + t, idle + i, len(docs)
        for b in got:
            unanchored[k] += sum(on[b.doc_id, x.index] is False for x in b.lines) if rule.paper else 0
            ask = [x for x in b.lines if d3.decide_line(see(x, b, on, look), m, math.inf, rule).ask_again] if look else []
            have = [x for x in ask if any(v[0] == look for v in x.views)]
            no_record[k] += len(ask) - len(have)
            calls[k] += len(ask) if look == "p" else len({x.strip for x in have}) + bool(ask)      # a strip needs the question where the table is
    return {"docs": docs, "trials": trials, "idle": idle, "calls": calls, "unanchored": unanchored, "no_record": no_record,
            "marked": {k: len({x.doc_id for x in idle if x.method == k and x.unproven}) for k in OLD if BY_NAME[k].knows_missing}}


def thresholds(s: dict) -> dict[str, float]:
    return ev.thresholds(s["trials"], s["idle"], BUDGET, [BY_NAME[k] for k in NAMES])


def row(s: dict, k: str, tau: float) -> dict:
    t, i = [x for x in s["trials"] if x.method == k], [x for x in s["idle"] if x.method == k]
    ms, look, n = mock.missed(t, tau), mock.reviewed(i, tau), mock.innocent(i)
    inno, bills = [x for x in i if not x.on_list], sorted({x.doc_id for x in s["idle"]})
    num, den = ev._per_bill([x.doc_id for x in t], ms, bills)
    lo, hi = ev._boot(num, den, np.random.default_rng(0))
    return {"threshold": round(tau, 4), "lines": len(t), "missed": int(ms.sum()), "missed_per_100": round(100 * float(ms.mean()), 2), "low": round(100 * lo, 2), "high": round(100 * hi, 2), "bills_with_a_miss": int((num > 0).sum()),
            "eye_checks": int(look.sum()), "eye_checks_per_100": round(100 * mock.eye_rate(i, tau), 2), "eye_checks_on_rows_not_printed": int(sum(bool(w) and not x.printed for x, w in zip(inno, look))),
            "innocent_lines": n, "always_sent": int(mock.reviewed(i, ALWAYS).sum()), "wrong_stops": sum(x.stop for x in inno), "wrong_stops_on_look_alikes": sum(x.twin_stop for x in t),
            "calls_a_page": round(s["calls"][k] / len(s["docs"]), 2), "bills_to_count": s["marked"].get(k), "lines_reported_as_not_printed": s["unanchored"].get(k, 0), "asked_again_without_a_recording": s["no_record"].get(k, 0),
            "missed_per_100_at_checks": {str(c): ev.at_checks(s["trials"], s["idle"], k, c) for c in (0.5, 1, 2, 3, 5)}}


def dump(name: str, d: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("wrote", OUT / name)


def show(rows: dict) -> None:
    for k, v in rows.items():
        print(f"{k:28s} thr {v['threshold']:>12} miss {v['missed']:3d}/{v['lines']} eye {v['eye_checks']:3d} ({v['eye_checks_on_rows_not_printed']} not printed) {v['eye_checks_per_100']:5} always {v['always_sent']:2d} calls {v['calls_a_page']:5} "
              f"not on paper {v['lines_reported_as_not_printed']} no rec {v['asked_again_without_a_recording']} count {v['bills_to_count']} at {list(v['missed_per_100_at_checks'].values())}")


def tune() -> None:
    s = one_set(*SETS["tune"])
    taus = thresholds(s)
    rows = {k: row(s, k, taus[k]) for k in NAMES}
    show(rows)
    dump("decide_tune.json", {"note": NOTE, "budget_per_100": BUDGET, "pages": len(s["docs"]), "rules": {k: {**r.__dict__, "second_look": x or None} for k, (r, x) in NEW.items()}, "thresholds": taus, "methods": rows})


def chosen() -> tuple[str, float]:
    """Written down before the rules of decide.py were scored on the test pages; what the frozen rules do there was known. Of the rules of decide.py the one with the fewest misses within the budget; of several, the fewest calls of Patram, then the
    fewest eye checks, then the fewest switches. The frozen rules are not candidates: their rows were put together with the help of the strips."""
    d = json.loads((OUT / "decide_tune.json").read_text(encoding="utf-8"))
    r = {k: v for k, v in d["methods"].items() if k in NEW and v["eye_checks_per_100"] <= BUDGET}
    k = min(r, key=lambda k: (r[k]["missed"], r[k]["calls_a_page"], r[k]["eye_checks"], sum(a != b for a, b in zip(NEW[k][0].__dict__.values(), R().__dict__.values()))))
    return k, d["thresholds"][k]


def choose() -> None:
    k, tau = chosen()
    r = json.loads((OUT / "decide_tune.json").read_text(encoding="utf-8"))["methods"]
    tied = [x for x in NEW if r[x]["missed"] == r[k]["missed"] and r[x]["eye_checks_per_100"] <= BUDGET]
    ships = d3.V3 == NEW[k][0] and abs(d3.THRESHOLD - tau) < 1e-9
    dump("decide_choice.json", {"note": NOTE, "how": " ".join(chosen.__doc__.split()), "rule": k, "threshold": tau, "switches": NEW[k][0].__dict__, "as_few_misses": {x: {y: r[x][y] for y in ("missed", "eye_checks", "calls_a_page")} for x in tied}, "is_what_decide_py_ships": ships})
    print(k, tau, "ships:", ships)


def against(s: dict, taus: dict, a: str, b: str) -> dict:
    """``a`` minus ``b``, page by page, for misses and for eye checks: interval from resampled pages, exact sign test."""
    bills = sorted({x.doc_id for x in s["idle"]})
    pick = np.random.default_rng(1).integers(0, len(bills), (10000, len(bills)))
    out = {}
    for what in ("missed", "eye_checks"):
        v = []
        for k in (a, b):
            t, i = [x for x in s["trials"] if x.method == k], [x for x in s["idle"] if x.method == k and not x.on_list]
            size = ev._per_bill([x.doc_id for x in i], np.array([x.printed for x in i], float), bills)[0]
            v.append(ev._per_bill([x.doc_id for x in t], mock.missed(t, taus[k]), bills) if what == "missed" else (ev._per_bill([x.doc_id for x in i], mock.reviewed(i, taus[k]), bills)[0], size))
        (n1, d1), (n0, d0) = v
        diff = n1[pick].sum(1) / np.maximum(d1[pick].sum(1), 1e-9) - n0[pick].sum(1) / np.maximum(d0[pick].sum(1), 1e-9)
        out[what] = {"lines": [int(n1.sum()), int(n0.sum())], "difference_per_100": round(100 * float(n1.sum() / d1.sum() - n0.sum() / d0.sum()), 2),
                     "low": round(100 * float(np.quantile(diff, 0.025)), 2), "high": round(100 * float(np.quantile(diff, 0.975)), 2), **ev.sign_test(n1, d1, n0, d0)}
    for c in (1, 2, 3):                                                             # both send the same number of lines to a person
        v = [ev._per_bill([x.doc_id for x in t], ev.at_budget(t, [x for x in s["idle"] if x.method == k], c), bills) for k in (a, b) for t in [[x for x in s["trials"] if x.method == k]]]
        out[f"missed_at_{c}_checks_per_100"] = {"lines": [round(float(x[0].sum()), 2) for x in v], **{k: w for k, w in ev.paired(*v[0], *v[1], pick).items() if k != "verdict"}}
    return out


def test() -> None:
    """Thresholds from decide_tune.json, one pass over the seen test pages. Every rule is compared with record linkage on one look, with the rule in edits and with the app."""
    taus = json.loads((OUT / "decide_tune.json").read_text(encoding="utf-8"))["thresholds"]
    s = one_set(*SETS["test"])
    rows = {k: row(s, k, taus[k]) for k in NAMES}
    show(rows)
    layout = {d.doc_id: d.truth["group"] for d in s["docs"]}
    by = {}
    for k in NAMES:
        t = [x for x in s["trials"] if x.method == k]
        by[k] = dict(sorted(Counter(layout[x.doc_id] for x, w in zip(t, mock.missed(t, taus[k])) if w).items()))
    pairs = {f"{a} - {b}": against(s, taus, a, b) for b in ("fo_linkage", "fo_part", "lean") for a in (*NEW, *EDITS, "lean", "fo_linkage") if a != b}
    dump("decide_test.json", {"note": NOTE, "pages": len(s["docs"]), "chosen": chosen()[0], "methods": rows, "missed_by_layout": by, "paired": pairs})


# ---- a confirmation, and the challenge pages ------------------------------------------------------------------------------------------
RIVALS = ("fo_part", "fo_linkage", "e_part_both", "v3_border")                       # simple rules on the same one look and OCR


def few(name: str, docs: list, full: list | None, first: list, rules: tuple) -> dict:
    """Mock recalls of a few rules. The switch ``paper`` has no rows of ink to go by here, so it does nothing."""
    reg, ch, pol = base.setting(name)
    trials, idle = [], []
    for k in rules:
        joined = NEW[k][0].join if k in NEW else k in EDITS
        got = [d3.join(b.only("fo")) for b in first] if joined else full if full is not None and k in OLD else first
        BY_NAME[k] = me = method(k, {}) if k in NEW else Method(k, k, "fo", _both(PART)) if k in EDITS else BY_NAME[k]
        t, i = ev.collect(got, docs, reg, ch, pol, [me])
        trials, idle = trials + t, idle + i
    return {"docs": docs, "trials": trials, "idle": idle, "calls": dict.fromkeys(rules, len(docs)), "unanchored": Counter(), "no_record": Counter(), "marked": {}}


def _chance(better: int, worse: int, n: int, size: int) -> dict:
    """The chance that the exact sign test over ``size`` pages gives p < 0.05 in favour of the rule. "as seen": the shares of pages seen here are the truth. "with doubt": the shares
    are drawn from what the pages seen allow (Dirichlet, a half added to each count). The second is the fairer figure."""
    rng, out = np.random.default_rng(5), {}
    p = np.array([better, worse, n - better - worse], float)
    for label, share in (("as_seen", np.tile(p / n, (20000, 1))), ("with_doubt", rng.dirichlet(p + 0.5, 20000))):
        x = [tuple(map(int, rng.multinomial(size, q)[:2])) for q in share]
        wins = {(b, w): b > w and stats.binomtest(b, b + w).pvalue < 0.05 for b, w in set(x)}
        out[label] = round(float(np.mean([wins[z] for z in x])), 2)
    return out


def power() -> None:
    """From the 100 seen test pages. The challenge pages are another kind of page, so for them this is a guess about the same kind of difference."""
    taus, me = json.loads((OUT / "decide_tune.json").read_text(encoding="utf-8"))["thresholds"], chosen()[0]
    docs, full, first, _ = pages(*SETS["test"])
    s = few(SETS["test"][0], docs, full, first, (me, *RIVALS, "lean"))
    out = {"note": NOTE + " The rule was chosen by one who knew these pages, so the chances are too good rather than too bad.", "rule": me, "against": {}}
    for k in (*RIVALS, "lean"):
        v = against(s, taus, me, k)
        out["against"][k] = {what: {**v[what], "chance": {str(n): _chance(v[what]["bills_better"], v[what]["bills_worse"], len(docs), n) for n in (120, 220)}}
                             for what in ("missed", "missed_at_1_checks_per_100", "missed_at_2_checks_per_100")} | {"eye_checks": v["eye_checks"]}
    bills = sorted({x.doc_id for x in s["idle"]})
    num = {}
    for k in (me, "lean"):
        t = [x for x in s["trials"] if x.method == k]
        num[k], lines = ev._per_bill([x.doc_id for x in t], mock.missed(t, taus[k]), bills)
    rng, margins = np.random.default_rng(6), {}
    for margin in (0.25, 0.5, 1.0):
        margins[str(margin)] = {}
        for n in (120, 220):
            pick = rng.integers(0, len(bills), (20000, n))
            e, d = (num[me] - num["lean"])[pick], lines[pick]
            r = e.sum(1) / d.sum(1)
            se = np.sqrt(((e - r[:, None] * d) ** 2).sum(1)) / d.sum(1)
            margins[str(margin)][str(n)] = round(float(np.mean(100 * (r + 1.96 * se) < margin)), 2)
    out["not_worse_than_the_app"] = {"what": "misses at the frozen thresholds, difference per 100 lines. The chance that the upper end of the 95% interval stays below the margin, when the seen pages are drawn again", "margins": margins}
    dump("decide_power.json", out)
    for k, v in out["against"].items():
        for what, x in v.items():
            print(k, what, x["lines"], x["bills_better"], x["bills_worse"], x["p"], x.get("chance"))
    print(margins)


def challenge() -> None:
    """Pages made for V3, each around one way of failing. Development part only; the truth of the locked part is not on this disk. Patram ran with 8 bits here, not with bf16 as on the other pages.
    A number that no careful person can read is taken out of the mock recall; its row stays a printed row. The app cannot be scored: its second looks were not asked.
    The first 19 pages in the order of reading led to one repair of decide.join (amount or month must agree); the pages after them did not, and are counted by themselves."""
    from aushank.reader import Doc
    folder, tape = ROOT / "v3data/challenge-development", ROOT / "v3data/recordings/challenge-development.jsonl"
    there: dict[str, set] = {}
    for x in tape.read_text(encoding="utf-8").splitlines():
        if x.endswith("}"):                                                          # the reader may be writing the last line just now
            r = json.loads(x)
            there.setdefault(r["doc_id"], set()).add(r["view"])
    rows, docs = [json.loads(x) for x in (folder / "manifest.jsonl").read_text(encoding="utf-8").splitlines()], []
    for r in rows:
        if {"f", "totals", "o"} <= there.get(r["doc_id"], set()):
            t = {**r["truth"], "group": r["truth"]["family"], "lines": [{**x, "batch": x["batch"] if x["legible"] == "yes" else None} for x in r["truth"]["lines"]]}
            docs.append(Doc(r["doc_id"], folder / r["image"], "challenge-development", "bill", t))
    rcfg = json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))
    reader = Reader(Replay(None, tape, "replay"), Config(**{**rcfg, "use_strips": False, "use_spell": False}))
    first = reader.read(docs)
    if reader.failed:
        sys.exit(f"some replies are not in the recording: {reader.failed}")
    taus, me = json.loads((OUT / "decide_tune.json").read_text(encoding="utf-8"))["thresholds"], chosen()[0]
    rules = (me, *RIVALS, "near_expiry", "plain")
    s = few("synthetic", docs, None, first, rules)
    table, lost = {k: row(s, k, taus[k]) for k in rules}, []
    late = {r["doc_id"] for r in rows[19:]} & {d.doc_id for d in docs}
    after = {**s, "docs": [d for d in docs if d.doc_id in late], "trials": [x for x in s["trials"] if x.doc_id in late], "idle": [x for x in s["idle"] if x.doc_id in late]}
    family = {d.doc_id: d.truth["family"] for d in docs}
    read = {d.doc_id: {codes.batch(v.get("batch")) for ln in b.lines for v in ln.views.values()} for d, b in zip(docs, first)}
    true = {(d.doc_id, i): codes.batch(x.get("batch")) for d in docs for i, x in enumerate(d.truth["lines"])}
    by = {f: {"pages": n, "legible_lines": sum(x.method == me and family[x.doc_id] == f for x in s["trials"]), **{k: {"missed": 0, "of_these_no_line_shown": 0, "eye_checks": 0} for k in rules}} for f, n in sorted(Counter(family.values()).items())}
    for k in rules:
        t, i = [x for x in s["trials"] if x.method == k], [x for x in s["idle"] if x.method == k and not x.on_list]
        for x, w in zip(t, mock.missed(t, taus[k])):
            c = by[family[x.doc_id]][k]
            c["missed"] += int(w)
            c["of_these_no_line_shown"] += int(w and x.omitted)
            if w and k == me:
                number = true[x.doc_id, x.line]
                lost.append({"page": x.doc_id, "family": family[x.doc_id], "row": x.line + 1, "line_shown": not x.omitted, "printed": number, "read_somewhere_on_the_page": number in read[x.doc_id]})
        for x, w in zip(i, mock.reviewed(i, taus[k])):
            by[family[x.doc_id]][k]["eye_checks"] += int(w)
    dump("decide_challenge.json", {"note": NOTE + " " + " ".join(challenge.__doc__.split()), "pages_read": len(docs), "of": len(rows), "legible_lines": table[me]["lines"], "methods": table, "by_family": by, "missed_by_the_rule": lost,
                                   "pages_after_the_repair": {"pages": len(late), "methods": {k: row({**after, "calls": dict.fromkeys(rules, len(late))}, k, taus[k]) for k in rules} if late else None},
                                   "paired": {k: against(s, taus, me, k) for k in RIVALS}})
    show(table)
    if late:
        print("after the repair:", len(late), "pages")
        show({k: row({**after, "calls": dict.fromkeys(rules, len(late))}, k, taus[k]) for k in rules})
    for f, v in by.items():
        print(f"{f:18s} pages {v['pages']} lines {v['legible_lines']:3d} ", {k: (v[k]["missed"], v[k]["of_these_no_line_shown"], v[k]["eye_checks"]) for k in rules})
    print(*lost, sep="\n")


# ---- which readers fail together -----------------------------------------------------------------------------------------------------
WHO = {"f": "Patram, page", "raw": "Patram, page as it arrived", "fd": "Patram, page, prompt that allows doubt", "s": "Patram, strip of five rows", "p": "Patram, one row spelled out", "o": "plain OCR"}


def _table(name: str, split: str) -> list[dict]:
    """One row for every printed line with a number: what each witness gave, and the signs beside it."""
    docs, full, _, _ = pages(name, split)
    out = []
    for d, b in zip(docs, full):
        printed = mock.truth_lines(d.truth)
        at = mock.pairs(printed, mock.shown_lines(b.lines, "fspo"))
        c = complete.assess(d3.join(b.only("fo")))
        for i, x in enumerate(printed):
            true = codes.batch(x.get("batch"))
            if not true:
                continue
            views = b.lines[at[i]].views if i in at else {}
            v = {w: next((y for k, y in views.items() if (k == w if w in ("fd", "raw") else k not in ("fd", "raw") and k[0] == w)), None) for w in WHO}
            lp = v["f"].cells["batch"].logprob if v["f"] and "batch" in v["f"].cells else None
            months = [codes.expiry(v[w].get("expiry")) if v[w] else None for w in "fo"]
            out.append({"page": d.doc_id, "layout": d.truth["group"], "true": true, "read": {w: codes.batch(y.get("batch")) if y else None for w, y in v.items()}, "asked": {w: y is not None for w, y in v.items()},
                        "sure": math.exp(min(0.0, lp)) if lp is not None else None, "months_agree": None if None in months else months[0] == months[1], "sum_agrees": "sum" in c.by, "short": len(true) <= 5})
    return out


def _pair(rows: list[dict], a: str, b: str) -> dict:
    """Lines where both gave a number. ``times_expected``: both wrong, against what two independent readers with the same error rates would have."""
    rows = [r for r in rows if r["read"][a] and r["read"][b]]
    if not rows:
        return {"lines": 0}
    order = sorted({r["page"] for r in rows})
    at = {p: i for i, p in enumerate(order)}
    m = np.zeros((len(order), 5))                                                 # lines, a wrong, b wrong, both wrong, the same wrong number
    for r in rows:
        x, y = r["read"][a], r["read"][b]
        m[at[r["page"]]] += [1, x != r["true"], y != r["true"], x != r["true"] and y != r["true"], x == y != r["true"]]
    n, wa, wb, both, same = m.sum(0)
    many = m[np.random.default_rng(3).integers(0, len(order), (4000, len(order)))].sum(1)
    ratio = many[:, 3] * many[:, 0] / np.maximum(many[:, 1] * many[:, 2], 1e-9)
    agree = sum(r["read"][a] == r["read"][b] for r in rows)
    return {"lines": int(n), "wrong": [int(wa), int(wb)], "both_wrong": int(both), "expected_if_independent": round(wa * wb / n, 2), "times_expected": round(both * n / (wa * wb), 2) if wa * wb else None,
            "low": round(float(np.quantile(ratio, 0.025)), 2), "high": round(float(np.quantile(ratio, 0.975)), 2), "same_wrong_number": int(same), "agree": agree, "wrong_when_they_agree_per_100": round(100 * same / agree, 2) if agree else None}


def _sign(rows: list[dict], good) -> dict:
    """Patram's page look is wrong on ... of the lines where a sign is good, and where it is not."""
    out = {}
    for label, want in (("good", True), ("bad", False)):
        x = [r for r in rows if good(r) is want]
        out[label] = {"lines": len(x), "patram_wrong": sum(r["read"]["f"] != r["true"] for r in x)}
    return out


def _risk(rows: list[dict], key) -> dict:
    """Lines ordered from certain to doubtful by ``key``. Of the share that is kept without a person: how many page readings of Patram are wrong? Ties: expected value."""
    x = np.array([key(r) for r in rows], float)
    bad = np.array([r["read"]["f"] != r["true"] for r in rows], float)
    mean = {v: bad[x == v].mean() for v in np.unique(x)}
    v = np.array([mean[k] for k in np.sort(x)[::-1]])                             # certain first
    return {f"{int(100 * c)}": {"kept": int(c * len(v)), "wrong": round(float(v[:int(c * len(v))].sum()), 1)} for c in (0.5, 0.8, 0.9, 0.95, 1.0)} | {"area": round(float(np.mean(np.cumsum(v) / np.arange(1, len(v) + 1))), 5)}


def _third(rows: list[dict], w: str) -> dict:
    """Patram's page look and OCR differ. Does a third look side with the right one?"""
    x = [r for r in rows if r["read"]["f"] and r["read"]["o"] and r["read"]["f"] != r["read"]["o"]]
    got = [r for r in x if r["read"][w]]
    side = [r for r in got if r["read"][w] in (r["read"]["f"], r["read"]["o"])]
    return {"lines_that_differ": len(x), "right_one_among_the_two": sum(r["true"] in (r["read"]["f"], r["read"]["o"]) for r in x), "third_look_recorded": len(got), "third_look_right": sum(r["read"][w] == r["true"] for r in got),
            "sides_with_one": len(side), "sides_with_the_right_one": sum(r["read"][w] == r["true"] for r in side), "new_and_right": sum(r["read"][w] == r["true"] and r not in side for r in got)}


def witnesses() -> None:
    out = {"note": NOTE + " A look p was recorded only for lines that V1 found doubtful, so its rows are no fair sample of all lines.", "who": WHO, "sets": {}}
    for label, where in SETS.items():
        rows = _table(*where)
        parts = {"all": rows, "open layout": [r for r in rows if r["layout"] == "open"], "other layouts": [r for r in rows if r["layout"] != "open"], "short numbers": [r for r in rows if r["short"]]}
        read = [r for r in rows if r["read"]["f"]]
        agree = lambda r: r["read"]["f"] == r["read"]["o"]                           # noqa: E731
        sure = lambda r: r["sure"] if r["sure"] is not None else 0.98                # noqa: E731
        out["sets"][label] = {
            "lines": len(rows),
            "each": {part: {w: {"asked": sum(r["asked"][w] for r in x), "no_number": sum(r["asked"][w] and not r["read"][w] for r in x), "wrong": sum(bool(r["read"][w]) and r["read"][w] != r["true"] for r in x)} for w in WHO} for part, x in parts.items()},
            "pairs": {part: {f"{a}+{b}": _pair(x, a, b) for i, a in enumerate(WHO) for b in list(WHO)[i + 1:]} for part, x in parts.items()},
            "signs": {"expiry months of both readers agree": _sign([r for r in read if r["months_agree"] is not None], lambda r: r["months_agree"]), "sum of the bill agrees": _sign(read, lambda r: r["sum_agrees"]),
                      "OCR gives the same number": _sign([r for r in read if r["read"]["o"]], agree), "token probability at least 0.9": _sign(read, lambda r: sure(r) >= 0.9), "strip gives the same number": _sign([r for r in read if r["read"]["s"]], lambda r: r["read"]["s"] == r["read"]["f"])},
            "wrong_and_sure": {"token probability at least 0.9": sum(r["read"]["f"] != r["true"] and sure(r) >= 0.9 for r in read), "of_these_OCR_agrees": sum(r["read"]["f"] != r["true"] and sure(r) >= 0.9 and agree(r) for r in read)},
            "selective": {"token probability": _risk(read, sure), "OCR agrees": _risk(read, agree), "OCR agrees, then token probability": _risk(read, lambda r: agree(r) + 0.999 * sure(r)),
                          "strip agrees": _risk(read, lambda r: r["read"]["s"] == r["read"]["f"]), "OCR and strip agree": _risk(read, lambda r: agree(r) + (r["read"]["s"] == r["read"]["f"]))},
            "third_look_where_page_and_OCR_differ": {w: _third(rows, w) for w in ("s", "p", "raw", "fd")}}
        for part, x in out["sets"][label]["pairs"].items():
            for k, v in x.items():
                print(label, part, k, v)
        for k in ("each", "signs", "wrong_and_sure", "selective", "third_look_where_page_and_OCR_differ"):
            print(label, k, json.dumps(out["sets"][label][k]))
    dump("decide_witnesses.json", out)


# ---- short numbers ---------------------------------------------------------------------------------------------------------------------
def short() -> None:
    """Every printed number of 3 to 5 characters, its own batch on the list, and one character taken out of the reading: of Patram alone, or of both readers. Each place in turn.
    The slip is invented, the lines around it are recorded."""
    taus = json.loads((OUT / "decide_tune.json").read_text(encoding="utf-8"))["thresholds"]
    rules = ["fo_linkage", "fo_part", "doubt_fo", "v3_border", "v3_short3", "v3_short4", "v3_short5", "d_score", "d_no_probabilities", "d_short3", "d_short4", "d_short5", "e_part_both"]
    out = {"note": NOTE + " The lost character is invented.", "sets": {}}
    for label, where in SETS.items():
        docs, _, first, _ = pages(*where)
        reg, ch, pol = base.setting(where[0])
        got = [d3.join(b) for b in first]
        on = anchors(got, *where)
        judge = {k: method(k, on).judge if k in NEW else _both(PART) if k in EDITS else BY_NAME[k].judge for k in rules}
        n, miss = Counter(), {k: Counter() for k in rules}
        for d, b in zip(docs, got):
            printed = mock.truth_lines(d.truth)
            at = mock.pairs(printed, mock.shown_lines(b.lines, "fo"))
            for i, x in enumerate(printed):
                true = codes.batch(x.get("batch"))
                if not true or not 3 <= len(true) <= 5 or i not in at or "f" not in b.lines[at[i]].views:
                    continue
                ln = b.lines[at[i]]
                m = mock._matcher([mock.Failed("", true, "", codes.expiry(x.get("expiry")) or "", list="mock")], reg, ch, pol)
                for who in ("nobody", "Patram", "both"):
                    for k in range(1 if who == "nobody" else len(true)):
                        cut = true if who == "nobody" else true[:k] + true[k + 1:]
                        if codes.batch(cut) is None:
                            continue
                        views = {w: replace(v, cells={**v.cells, "batch": replace(v.cells["batch"], value=cut)}) if "batch" in v.cells and (who == "both" or who == "Patram" and w == "f") else v for w, v in ln.views.items()}
                        n[who] += 1
                        for r in rules:
                            stop, need = judge[r](replace(ln, views=views), m, b)
                            miss[r][who] += not (stop or need >= taus[r])
        out["sets"][label] = {"cases": dict(n), "missed": {k: dict(v) for k, v in miss.items()}}
        print(label, dict(n), {k: dict(v) for k, v in miss.items()})
    dump("decide_short.json", out)


if __name__ == "__main__":
    globals()[sys.argv[1]]()
