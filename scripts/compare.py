#!/usr/bin/env python3
"""Our matching against the strongest rivals we know, on real reader errors. NOT PATRAM: the reader is plain OCR (PP-OCR). Tuning pages only.

  python scripts/compare.py                       one OCR look. Writes results/compare.json and results/compare.md
  python scripts/compare.py --second              a second OCR look as well (the page at 0.8 of its size), for voting and "all looks"
  python scripts/compare.py --root DIR            data and prepared OCR of another checkout, read only
  python scripts/compare.py --choose              the settings of the part match (methods.PART) on the invented tuning pages. Writes nothing but results/compare_part.json

Every rival gets the same readings, the same list and the same mock recalls. Whatever is learned (thresholds, the weights of the record linkage, the classifier)
is learned on one half of the pages and used on the other. The place of lines without a reading in a rival's queue is the best one in hindsight (first_place). Two views are given:

  at its own threshold   chosen on the other half within the budget, as evaluate.py does. Each rule then spends a different number of eye checks
  at equal eye checks    every rule sends exactly the same number of innocent lines to a person (evaluation.at_budget). The paired tests are made here
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import minimize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank import check, codes, data, evaluation as ev, methods as mt, mock, page, parse       # noqa: E402
from aushank.backends.cache import image_hash                                                    # noqa: E402
from aushank.backends.witness import _maker, _one                                                # noqa: E402
from aushank.channel import Channel, edit_distance                                               # noqa: E402
from aushank.match import Matcher, Policy                                                        # noqa: E402
from aushank.registry import Registry                                                            # noqa: E402
from aushank.schema import BillReading, Completion, Line, Request                                # noqa: E402

SETS = {"invented": ("synthetic", ("calibration", "tune")), "real": ("bills", ("dev", "holdout"))}        # no test split is named here
OURS = "ours"
BUDGETS = (2.0, 3.0, 5.0)


# ---- readings ---------------------------------------------------------------------------------
def smaller(img):
    from PIL import Image, ImageOps
    w, h = img.size
    return ImageOps.autocontrast(img.convert("L"), 1).resize((int(w * 0.8), int(h * 0.8)), Image.LANCZOS).convert("RGB")


def ocr(docs, root: Path, cache: Path, second: bool) -> dict:
    """doc_id -> {text, sec}. The first look comes from the shelf of the autopilot when it is there; nothing is written into it."""
    f = cache / ("second.json" if second else "first.json")
    kept = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    f.parent.mkdir(parents=True, exist_ok=True)
    for n, d in enumerate(x for x in docs if x.doc_id not in kept):
        img = page.straighten(page.load(d.source))[0]
        img = smaller(img) if second else img
        held = root / "state/auto/prepared" / f"{hashlib.sha256((image_hash(img) + _maker()).encode()).hexdigest()[:32]}.json"
        if held.exists():
            got = json.loads(held.read_text(encoding="utf-8"))
        else:
            c = _one(Request(img, "", meta={"view": "o"}))
            got = {"text": c.text, "sec": c.seconds}
        kept[d.doc_id] = {"text": got["text"], "sec": got["sec"]}
        if n % 8 == 7:
            f.write_text(json.dumps(kept), encoding="utf-8")
    f.write_text(json.dumps(kept), encoding="utf-8")
    return kept


def cache_of(root: Path) -> Path:
    """Page names repeat from one data folder to the next, so each folder has its own."""
    return ROOT / "state/compare" / hashlib.sha256(str(root.resolve()).encode()).hexdigest()[:8]


def lines(text: str) -> list:
    return parse.witness_lines(Completion(text)) if text else []


def reading(doc_id: str, one: str, two: str | None = None) -> BillReading:
    """The lines of one look, with the second look joined to them by content. A row that only the second look found stands on its own."""
    a = lines(one)
    out = [Line(i, {"o": x}) for i, x in enumerate(a)]
    if two is not None:
        b = lines(two)
        at = mock.pairs(a, b)
        for i, j in at.items():
            out[i].views["o2"] = replace(b[j], view="o2")
        out += [Line(len(a) + k, {"o2": replace(x, view="o2")}) for k, x in enumerate(b[j] for j in range(len(b)) if j not in set(at.values()))]
    return BillReading(doc_id, out)


def labelled_pairs(docs, got) -> list[tuple]:
    """(true code, code read, true expiry == expiry read or None, chance that the reader was right) for the pages that may teach."""
    out = []
    for d, b in zip(docs, got):
        want = mock.truth_lines(d.truth)
        at = mock.pairs(want, mock.shown_lines(b.lines, "o"))
        for i, j in at.items():
            true, ln = codes.batch(want[i].get("batch")), b.lines[j]
            for r in mt._codes(ln, "o") if true else []:
                e, month = codes.expiry(want[i].get("expiry")), check.expiry(ln, "o")
                out.append((true, r, None if not (e and month) else e == month, 1 - mt._unsure(ln, "o")))
    return out


# ---- the classifier: what a machine-learning colleague would write ------------------------------
def features(m: Matcher, code: str, unsure: float, month: str | None, rows: np.ndarray | None = None, parts: bool = False) -> np.ndarray:
    """One row per pair of a reading and a listed entry. ``parts``: also whether a part of one number matches the other, where the whole does not."""
    lv, w = mt.levels(m, code), mt.weighted_edits(m, code)
    rows = np.arange(len(m.reg)) if rows is None else rows
    lv, w = lv[rows], w[rows]
    u = math.log(min(1 - 1e-4, max(1e-4, unsure)) / (1 - min(1 - 1e-4, max(1e-4, unsure))))
    one = np.eye(mt.LEVELS)[lv]
    exp = m.reg.expiries[rows]
    same = (exp == month).astype(float) if month else np.zeros(len(rows))
    differ = ((exp != month) & (exp != "")).astype(float) if month else np.zeros(len(rows))
    near = (lv > 0) & (lv < mt.LEVELS - 1)
    X = [one, one * (u / 5), w, same, differ, near * same, near * min(len(code), 12) / 10]
    if parts:
        ok = (np.minimum(m.reg.lengths[rows], len(code)) >= mt.PART[1]) & (m.edits(code)[rows] > 1)
        a, b = (ok & (mt.part_edits(m, code)[rows] == k) for k in (0, 1))
        X += [a, b, a * same, b * same]
    return np.column_stack(X)


def fit_classifier(docs, got, reg: Registry, ch: Channel, policy: Policy, parts: bool = False) -> np.ndarray:
    """Logistic regression: is this listed entry the batch that was printed? Positives: the true batch of a read line, put on the list as the mock recall
    does. Negatives: every listed entry within two edits, or with a matching part if the classifier looks for parts, and 40 drawn from the rest with the weight of all of them."""
    rng = np.random.default_rng(0)
    X, y, weight = [], [], []
    for d, b in zip(docs, got):
        want = mock.truth_lines(d.truth)
        at = mock.pairs(want, mock.shown_lines(b.lines, "o"))
        m_real = Matcher(reg, ch, policy)
        for i, j in at.items():
            true, ln = codes.batch(want[i].get("batch")), b.lines[j]
            if not true:
                continue
            own = mock._matcher([mock.Failed("", want[i].get("batch"), "", codes.expiry(want[i].get("expiry")) or "", list="mock")], reg, ch, policy)
            for c in set(mt._codes(ln, "o")):
                u, month = mt._unsure(ln, "o"), check.expiry(ln, "o")
                X.append(features(own, c, u, month, None, parts))
                y.append([1.0])
                weight.append([1.0])
                e = m_real.edits(c)
                by = e <= 2
                if parts:
                    by |= (np.minimum(reg.lengths, len(c)) >= mt.PART[1]) & (mt.part_edits(m_real, c) <= 1)
                close, rest = np.flatnonzero(by), np.flatnonzero(~by)
                pick = rng.choice(rest, min(40, len(rest)), replace=False)
                rows = np.concatenate([close, pick])
                X.append(features(m_real, c, u, month, rows, parts))
                y.append(np.zeros(len(rows)))
                weight.append(np.concatenate([np.ones(len(close)), np.full(len(pick), len(rest) / max(1, len(pick)))]))
    X, y, weight = np.vstack(X), np.concatenate(y), np.concatenate(weight)
    weight = np.where(y == 1, weight * (weight[y == 0].sum() / weight[y == 1].sum()) / 100, weight)

    def loss(beta):
        z = X @ beta[1:] + beta[0]
        p = 1 / (1 + np.exp(-np.clip(z, -40, 40)))
        g = weight * (p - y)
        value = float(np.sum(weight * (np.logaddexp(0, z) - y * z))) / weight.sum()
        return value + 1e-5 * float(beta[1:] @ beta[1:]), np.concatenate([[g.sum()], X.T @ g]) / weight.sum() + 2e-5 * np.concatenate([[0], beta[1:]])

    return minimize(loss, np.zeros(X.shape[1] + 1), jac=True, method="L-BFGS-B", options={"maxiter": 400}).x


def classifier(beta: np.ndarray, parts: bool = False):
    def judge(ln, m, bill):
        got = mt._codes(ln, "o")
        if not got:
            return False, mt.ALWAYS
        u, month = mt._unsure(ln, "o"), check.expiry(ln, "o")
        if len(got) > 1 and len(set(got)) == len(got):
            u = 0.5 + 0.5 * u
        best = max(float((features(m, c, u, month, None, parts) @ beta[1:]).max()) for c in set(got)) + beta[0]
        return any(c in m.reg.index for c in got) and len(set(got)) == 1, best
    return judge


# ---- the rivals -------------------------------------------------------------------------------
def lookalike(ln, m, bill):
    got = mt._codes(ln, "o")
    if not got:
        return False, mt.ALWAYS
    folded = {mt._fold(c) for c in m.reg.codes}
    return any(c in m.reg.index for c in got) and len(set(got)) == 1, mt.ALWAYS if any(mt._fold(c) in folded for c in got) else mt.NEVER


def confidence(ln, m, bill):
    got = mt._codes(ln, "o")
    return any(c in m.reg.index for c in got), mt._unsure(ln, "o") if got else mt.ALWAYS


def voting(ln, m, bill):
    """Two readers: a person looks where they read different numbers, then by the confidence of the first."""
    a, b = (mt._codes(replace(ln, views={k: v for k, v in ln.views.items() if k == view}), "o") for view in ("o", "o2"))
    got = a + b
    if not got:
        return False, mt.ALWAYS
    same, hit = not (a and b) or set(a) == set(b), any(c in m.reg.index for c in got)
    return hit and same, mt.NEAR_FIRST if hit and not same else (0.0 if same else 1.0) + mt._unsure(ln, "o")


def rivals(fitted: dict | None, two: bool) -> list[mt.Method]:
    M = lambda name, label, judge, kind="baseline": mt.Method(name, label, "o", judge, kind=kind, looks="2 OCR looks" if two else "1 OCR look")      # noqa: E731
    out = [M("exact", "Exact match", mt._exact("o")), M("lookalike", "Look-alike pairs as equal", lookalike), M("confidence", "OCR confidence", confidence),
           M("near", "Fuzzy match", mt._edits("o", False)), M("near_expiry", "Fuzzy match + expiry", mt._edits("o", True)),
           M("near_or_unsure", "Fuzzy match + expiry, or confidence", mt._near_or_unsure("o")),
           M("weighted", "Weighted edit distance + expiry", mt._weighted("o", False)), M("weighted_or_unsure", "Weighted edit distance + expiry, or confidence", mt._weighted("o", True)),
           M("part", "Fuzzy match + expiry, a part of the number counts", mt._edits("o", True, mt.PART)),
           M("linkage", "Record linkage, weights from real Patram recordings", mt._linkage("o"))]
    if two:
        out.append(M("voting", "Two readers differ, then confidence", voting))
    if fitted:
        out += [M("linkage_fit", "Record linkage, fitted on the other half", mt._linkage("o", fitted["m"])),
                M("classifier", "Logistic classifier, fitted on the other half", classifier(fitted["beta"])),
                M("classifier_part", "Logistic classifier that sees a matching part, fitted on the other half", classifier(fitted["beta_part"], True))]
    out.append(M(OURS, "Our doubt matching", mt._doubt("o"), "ours"))
    out += [M(k, label, mt._doubt("o"), "ablation") for k, label, _ in STEPS]
    return out


# Our rule without its newest part, so that the part can be judged on the same pages
STEPS = (("ours_before", "Our doubt matching, OCR slips priced as Patram's", {"ocr": None}),)


def run_half(docs, got, reg, ch, policy, methods):
    """Mock recalls. The rows of STEPS are our rule with other settings; everything else runs as shipped."""
    off = {k: s for k, _, s in STEPS}
    trials, idle = ev.collect(got, docs, reg, ch, policy, [x for x in methods if x.name not in off])
    for x in methods:
        if x.name not in off:
            continue
        t, i = ev.collect(got, docs, reg, ch, replace(policy, **off[x.name]), [x])
        trials, idle = trials + t, idle + i
    return trials, idle


def first_place(half: tuple[list, list], checks: float) -> float:
    """From which score on should a rival's lines come before its lines without a reading? The place that misses fewest on the very
    pages it is scored on, which is too kind to the rivals on purpose: learned on the other half it cost some of them a little. "Nowhere" (infinite) is among the
    places, so no rival does worse than without this step. Our own place is fixed at even odds (methods.EVEN)."""
    t, i = half
    v = sorted({x.need for x in i if not x.stop and not x.on_list and -mt.NEAR_FIRST < x.need < mt.ALWAYS}, reverse=True)
    tries = [math.inf] + [v[k] for k in sorted({min(len(v) - 1, int(q / 100 * len(i))) for q in (0, 0.1, 0.25, 0.5, 0.75, 1, 1.5, 2, 3, 5)})] if v else [math.inf]
    return min(tries, key=lambda u: float(ev.at_budget(mt.queue(t, u), mt.queue(i, u), checks).mean()))


def sent(halves: list[tuple[list, list]], name: str, checks: float) -> np.ndarray:
    """The chance of a miss for every trial of one rule, half by half, when exactly ``checks`` of 100 innocent lines go to a person."""
    out = []
    for t, i in halves:
        u = mt.EVEN if name.startswith(OURS) else first_place((t, i), checks)
        out.append(ev.at_budget(mt.queue(t, u), mt.queue(i, u), checks))
    return np.concatenate(out)


# ---- one table --------------------------------------------------------------------------------
def compare(docs, got, reg, policy, budget: float, two: bool) -> dict:
    ch = Channel()
    halves = [[i for i in range(len(docs)) if i % 2 == k] for k in (0, 1)]
    pick = lambda k: ([docs[i] for i in halves[k]], [got[i] for i in halves[k]])                      # noqa: E731
    fitted, runs = {}, {}
    for k in (0, 1):
        d, b = pick(k)
        pairs = labelled_pairs(d, b)
        fitted[k] = {"m": mt.fit_linkage([(t, r, p) for t, r, _, p in pairs], (0.98, 0.9, 0.0)), "beta": fit_classifier(d, b, reg, ch, policy), "beta_part": fit_classifier(d, b, reg, ch, policy, True)}
    for k in (0, 1):                                                                                  # pages of half k, everything learned on the other
        for on in (0, 1):
            methods = rivals(fitted[1 - k], two)
            runs[on, k] = run_half(*pick(on), reg, ch, policy, methods)
    methods = rivals(fitted[0], two)
    trials, idle, raw = [], [], {m.name: [] for m in methods}
    for k in (0, 1):
        tau = ev.thresholds(*runs[1 - k, k], budget, methods)                                        # chosen on the other half, with what was learned there
        t, i = runs[k, k]
        for m in methods:
            raw[m.name].append(([x for x in t if x.method == m.name], [x for x in i if x.method == m.name]))
        trials += [replace(x, need=x.need - tau[x.method]) for x in t]
        idle += [replace(x, need=x.need - tau[x.method]) for x in i]
    res = ev.table(trials, idle, {m.name: 0.0 for m in methods}, methods)
    ids = sorted({x.doc_id for x in trials})
    draws = np.random.default_rng(1).integers(0, len(ids), (4000, len(ids)))

    def per_bill(t, values):
        return ev._per_bill([x.doc_id for x in t], values, ids)

    equal = {}
    for c in ev.CHECKS:
        for m in methods:
            t = [x for half in raw[m.name] for x in half[0]]
            equal.setdefault(m.name, {})[c] = (t, sent(raw[m.name], m.name, c))
    for m in methods:
        v = res[m.name]
        v["missed_at"] = {str(c): round(100 * float(equal[m.name][c][1].mean()), 2) for c in ev.CHECKS}
        v["floor_eye_checks_per_100"] = round(100 * mock.eye_rate([x for half in raw[m.name] for x in half[1]], mt.ALWAYS), 2)
        if m.name == OURS:
            continue
        v["ours_minus_this"] = {"own_threshold": ev.paired(*per_bill([x for x in trials if x.method == OURS], mock.missed([x for x in trials if x.method == OURS], 0.0)),
                                                           *per_bill([x for x in trials if x.method == m.name], mock.missed([x for x in trials if x.method == m.name], 0.0)), draws)}
        for b in BUDGETS:
            a = [sent(raw[n], n, b) for n in (OURS, m.name)]
            ta, tb = ([x for half in raw[n] for x in half[0]] for n in (OURS, m.name))
            v["ours_minus_this"][f"at_{b:g}"] = {"ours": round(100 * float(a[0].mean()), 2), "other": round(100 * float(a[1].mean()), 2), **ev.paired(*per_bill(ta, a[0]), *per_bill(tb, a[1]), draws)}
    # what was read
    n = right = close = none = 0
    for d, b in zip(docs, got):
        want = mock.truth_lines(d.truth)
        at = mock.pairs(want, mock.shown_lines(b.lines, "o"))
        for i, t in enumerate(want):
            if c := codes.batch(t.get("batch")):
                r = codes.batch(b.lines[at[i]].best("batch", "o")) if i in at else None
                n, right, close, none = n + 1, right + (r == c), close + (r is not None and edit_distance(c, r) == 1), none + (r is None)
    return {"pages": len(docs), "batch_numbers": n, "read_right": right, "one_character_off": close, "no_reading": none, "methods": res}


def markdown(name: str, r: dict, budget: float) -> str:
    L = [f"## {name}: {r['pages']} pages, {r['batch_numbers']} batch numbers, {r['read_right']} read right, {r['one_character_off']} one character off, {r['no_reading']} with no reading", "",
         "| Rule | Missed per 100 at equal eye checks: " + " / ".join(str(c) for c in ev.CHECKS) + f" | At its own threshold: missed, eye checks, wrong stops per 100 | Always sent per 100 | Ours minus rule at {budget:g} eye checks (95% interval), pages better / worse, p |",
         "|---|---|---|---|---|"]
    for v in r["methods"].values():
        x = v.get("ours_minus_this", {}).get(f"at_{budget:g}")
        L.append(f"| {v['label']} | " + " / ".join(str(v["missed_at"][str(c)]) for c in ev.CHECKS) + f" | {v['missed_per_100']}, {v['eye_checks_per_100']}, {v['false_stops_per_100']} | {v['floor_eye_checks_per_100']} | "
                 + (f"{x['difference']} ({x['low']} to {x['high']}), {x['bills_better']} / {x['bills_worse']}, p = {x['p']}: {x['verdict']}" if x else "ours") + " |")
    return "\n".join(L)


def choose(docs, got, reg, policy, checks: float = 3.0) -> list[dict]:
    """The part match over a small grid: missed per 100 at equal eye checks, each half of the pages with a threshold of its own, as in the table. For tuning pages only."""
    grid = [(cost, core, most) for cost in (0.25, 0.5, 1.0) for core in (4, 5, 6) for most in (0, 1)]
    methods = [mt.Method(f"part{k}", str(g), "o", mt._edits("o", True, g)) for k, g in enumerate(grid)]
    miss = {m.name: [] for m in methods}
    for h in (0, 1):
        trials, idle = ev.collect(got[h::2], docs[h::2], reg, Channel(), policy, methods)
        for m in methods:
            miss[m.name].append(ev.at_budget([x for x in trials if x.method == m.name], [x for x in idle if x.method == m.name], checks))
    rows = [{"cost": g[0], "shortest": g[1], "edits_inside": g[2], "missed_per_100": round(100 * float(np.concatenate(miss[m.name]).mean()), 3)} for m, g in zip(methods, grid)]
    return sorted(rows, key=lambda r: r["missed_per_100"])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(ROOT), help="checkout that holds data/ and state/auto/prepared; read only")
    ap.add_argument("--second", action="store_true")
    ap.add_argument("--sets", default="invented,real")
    ap.add_argument("--name", help="name of the result files, without ending")
    ap.add_argument("--choose", action="store_true")
    ap.add_argument("--pages", default="tuning pages", help="what the pages are, for the head of the result files")
    a = ap.parse_args()
    root = Path(a.root)
    cache = cache_of(root)
    cfg = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
    policy, budget = Policy(**cfg["policy"]), cfg["budget_eye_checks_per_100"]
    name = a.name or ("compare_two_looks" if a.second else "compare")
    out = {"what": f"PP-OCR through RapidOCR on {a.pages}. No Patram. Not a test result.", "budget_eye_checks_per_100": budget, "sets": {}}
    text = [f"# Our matching against strong rivals, plain OCR, {a.pages}. No Patram. Not a test result.", ""]
    for key in a.sets.split(","):
        dataset, splits = SETS[key]
        docs = [d for s in splits for d in data.load(dataset, s, root=root / "data", to="ocr") if d.truth["lines"]]
        first = ocr(docs, root, cache, False)
        second = ocr(docs, root, cache, True) if a.second else {}
        got = [reading(d.doc_id, first[d.doc_id]["text"], second[d.doc_id]["text"] if a.second else None) for d in docs]
        reg = Registry.held(ROOT, old_bills=key == "real")
        t = time.time()
        if a.choose:
            rows = choose(docs, got, reg, policy, budget)
            (ROOT / "results/compare_part.json").write_text(json.dumps({"what": f"Settings of the part match, plain OCR on {len(docs)} {key} tuning pages. No Patram.", "checks_per_100": budget, "grid": rows}, indent=1), encoding="utf-8")
            print(*rows, sep="\n")
            return
        r = compare(docs, got, reg, policy, budget, a.second)
        r["list"] = {"batches": len(reg), "coverage": reg.coverage}
        r["ocr_seconds_per_page_median"] = [round(statistics.median(x[d.doc_id]["sec"] for d in docs), 2) for x in (first, second) if x]
        out["sets"][key] = r
        text += [markdown(key, r, budget), "", f"OCR seconds per page, median, one thread, on a shared machine: {r['ocr_seconds_per_page_median']}.", ""]
        print(f"{key}: done in {time.time() - t:.0f} s", flush=True)
    (ROOT / f"results/{name}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    (ROOT / f"results/{name}.md").write_text("\n".join(text), encoding="utf-8")
    print("\n".join(text))


if __name__ == "__main__":
    main()
