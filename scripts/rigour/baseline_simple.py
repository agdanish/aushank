"""Are the simple rules of the mock recall as strong as they could be, and does each extra part of the app pay for itself?

  python scripts/rigour/baseline_simple.py              the public blind bills, both passes
  python scripts/rigour/baseline_simple.py --once       the blind bills with each printed line once: without the 13 label rows of label_duplicates.rows.json
  python scripts/rigour/baseline_simple.py --synthetic  the 100 invented test pages

New simple rules are built from the frozen parts, get their thresholds from the calibration bills alone by the frozen rule of the
plan (evaluation.thresholds, at most 3 of 100 innocent lines), and are scored once on the test bills. All that were built are
listed. The frozen methods run beside them and have to give the numbers of results/summary.json again.

What the plan left out: every "All looks" rival reads every bill twice, and the app does not. So those rivals carry the needless
checks that the strips bring, and the app is spared them. Here the same rules run on the app's own route ("lean"), and on the two
readings that every bill gets anyway, one look by Patram and plain OCR ("fo").
"""
from __future__ import annotations

import argparse
import json
import math
from dataclasses import replace
from pathlib import Path

import numpy as np

from baseline_load import NOTE, dump, ev, frozen, labelled, mock, readings, setting

from aushank import complete
from aushank.methods import ALWAYS, BY_NAME, LISTED, NEVER, PART, Method, _codes, _disagree, _doubt, _edits, _linkage, _near_or_unsure, _unsure, _weighted


def _fixed(view: str, with_expiry: bool = True):
    """No threshold at all: a person looks if any reading is within one edit of a listed number, or within two when the expiry month agrees."""
    grade = _edits(view, with_expiry)

    def judge(ln, m, bill):
        stop, need = grade(ln, m, bill)
        return stop, need if need in (ALWAYS, NEVER) else ALWAYS if math.floor(need) >= -1 else NEVER
    return judge


def _either(view: str):
    """Exact match on either of the readings. No threshold."""
    def judge(ln, m, bill):
        got = _codes(ln, view)
        if not got:
            return False, ALWAYS
        hit = any(c in m.reg.index for c in got)
        return hit and len(set(got)) == 1, LISTED if hit else NEVER
    return judge


def _uncertain(ln, m, bill):
    """Send every line that is not certain: two readings that agree are certain, one alone or two that differ are not. The least certain token orders the rest. It knows the list only letter for letter."""
    p, o = _codes(ln, "f"), _codes(ln, "o")
    got = p + o
    if not got:
        return False, ALWAYS
    hit, same = any(c in m.reg.index for c in got), bool(p and o) and set(p) == set(o)
    return hit and same, LISTED if hit else (0.0 if same else 1.0) + (_unsure(ln, "f") if p else 0.5)


def _ocr_rows_always(view: str, part=None):
    """Fuzzy match and expiry on both readings, and a row that only OCR has goes to a person, as in the app."""
    grade = _edits(view, True, part)

    def judge(ln, m, bill):
        stop, need = grade(ln, m, bill)
        return (stop, need) if _codes(ln, "fsp") or need == ALWAYS else (False, ALWAYS)
    return judge


NEW = [
    Method("raw_expiry", "Patram, page as it arrived, fuzzy match + expiry", "raw", _edits("raw", True), looks="1 look"),
    Method("fo_edits", "One look + OCR, fuzzy match + expiry", "fo", _edits("fo", True), looks="1 look + OCR"),
    Method("fo_part", "One look + OCR, fuzzy match + expiry, a part of the OCR number counts", "fo", _edits("fo", True, PART), looks="1 look + OCR"),
    Method("fo_part_rows", "the same, and every row that only OCR has goes to a person", "fo", _ocr_rows_always("fo", PART), looks="1 look + OCR"),
    Method("fo_fixed", "One look + OCR, one edit, or two with the same expiry, no threshold", "fo", _fixed("fo"), looks="1 look + OCR"),
    Method("fo_either", "One look + OCR, exact match on either", "fo", _either("fo"), looks="1 look + OCR"),
    Method("fo_uncertain", "One look + OCR, send what is not certain", "fo", _uncertain, looks="1 look + OCR"),
    Method("fo_or_unsure", "One look + OCR, fuzzy match + expiry, or token confidence", "fo", _near_or_unsure("fo"), looks="1 look + OCR"),
    Method("fo_weighted", "One look + OCR, confusion-weighted distance + expiry", "fo", _weighted("fo", False), looks="1 look + OCR"),
    Method("fo_linkage", "One look + OCR, record linkage", "fo", _linkage("fo"), looks="1 look + OCR"),
    Method("lean_edits", "The app's looks, fuzzy match + expiry", "fspo", _edits("fspo", True), True, lean=True, looks="as the app"),
    Method("lean_part", "The app's looks, fuzzy match + expiry, a part of the OCR number counts", "fspo", _edits("fspo", True, PART), True, lean=True, looks="as the app"),
    Method("lean_or_unsure", "The app's looks, fuzzy match + expiry, or doubt", "fspo", _near_or_unsure("fspo"), True, lean=True, looks="as the app"),
    Method("lean_linkage", "The app's looks, record linkage", "fspo", _linkage("fspo"), True, lean=True, looks="as the app"),
    # parts taken out of the app
    Method("doubt_fo", "The app without strips and spelling", "fo", _doubt("fo"), True, looks="1 look + OCR"),
    Method("lean_no_ocr", "The app without the OCR reading (its second looks as they were)", "fsp", _doubt("fsp"), True, lean=True, looks="page, strips if needed"),
    Method("lean_no_prob", "The app without token probabilities", "fspo", _doubt("fspo", False), True, lean=True, looks="as the app"),
]
OLD = [BY_NAME[k] for k in ("plain", "near", "near_expiry", "near_or_unsure", "disagree", "ocr", "ocr_part", "doubt_page", "edits_all", "part_all", "near_or_unsure_all", "aushank", "lean")]
for x in NEW:
    BY_NAME[x.name] = x                                                          # collect() finds methods by name
ALL = OLD + NEW

STEPS = [("near_expiry", "fo_edits", "OCR as a second reading and a second source of rows, same simple rule"), ("fo_edits", "lean_edits", "strips and spelling where the app asks for them, same simple rule"),
         ("lean_edits", "lean", "the doubt model in place of the simple rule, same looks"), ("near_expiry", "lean", "all of it"),
         ("doubt_fo", "lean", "strips and spelling, inside the app"), ("lean_no_ocr", "lean", "OCR, inside the app"), ("lean_no_prob", "lean", "token probabilities, inside the app"),
         ("fo_edits", "lean", "the app against the best plain rule on one look and OCR"), ("fo_part", "lean", "the same, a part of the OCR number counts"), ("ocr_part", "lean", "the app against plain OCR without Patram"),
         ("raw_expiry", "near_expiry", "straightening the page, same simple rule"), ("fo_linkage", "lean", "the app against record linkage on one look and OCR"), ("lean_linkage", "lean", "the doubt model against record linkage, same looks"),
         ("ocr", "near_expiry", "Patram in place of plain OCR, same simple rule"), ("ocr_part", "near_expiry", "Patram in place of plain OCR with the part rule"), ("ocr_part", "fo_part", "Patram added to plain OCR, same simple rule")]


def score(name: str, cal: str, test: str, folder: str = "results/recordings", taus=None, out_rows: dict | None = None) -> tuple[dict, dict]:
    reg, ch, pol = setting(name)
    if taus is None:
        d, g = labelled(*readings(name, cal))
        ct, ci = ev.collect(g, d, reg, ch, pol, ALL, workers=1)
        taus = ev.thresholds(ct, ci, 3.0, ALL)
        cal_rows = {m.name: {"missed": int(mock.missed([t for t in ct if t.method == m.name], taus[m.name]).sum()), "eye_checks_per_100": round(100 * mock.eye_rate([i for i in ci if i.method == m.name], taus[m.name]), 2)} for m in ALL}
    else:
        cal_rows = {}
    docs, got = labelled(*readings(name, test, folder))
    if out_rows:                                                                 # rows are counted from 1, as in label_duplicates.rows.json. Thresholds stay
        docs = [replace(d, truth={**d.truth, "lines": [x for i, x in enumerate(d.truth["lines"], 1) if i not in out_rows.get(d.doc_id, ())]}) for d in docs]
    trials, idle = ev.collect(got, docs, reg, ch, pol, ALL, workers=1)
    bills = sorted({t.doc_id for t in trials} | {i.doc_id for i in idle})
    pick = np.random.default_rng(1).integers(0, len(bills), (10000, len(bills)))
    miss, sent, rate, rows = {}, {}, {}, {}
    lines_of_bill = {d.doc_id: sum(bool(x.get("batch")) for x in d.truth["lines"]) for d in docs}
    for m in ALL:
        t, i = ([x for x in xs if x.method == m.name] for xs in (trials, idle))
        ms = mock.missed(t, taus[m.name])
        miss[m.name] = ev._per_bill([x.doc_id for x in t], ms, bills)
        inno = [x for x in i if not x.on_list]
        look = mock.reviewed(i, taus[m.name])
        sent[m.name] = ev._per_bill([x.doc_id for x in inno], look, bills)[0], ev._per_bill([x.doc_id for x in inno], np.array([x.printed for x in inno], float), bills)[0]
        rate[m.name] = 100 * mock.eye_rate(i, taus[m.name])
        lo, hi = ev._boot(*miss[m.name], np.random.default_rng(0))
        marked = {x.doc_id for x in i if x.unproven} if m.knows_missing else set()
        gone = [x for x, w in zip(t, ms) if w]
        rows[m.name] = {"label": m.label, "looks": m.looks, "new_here": m in NEW, "threshold": round(taus[m.name], 4), "calibration": cal_rows.get(m.name), "lines": len(t), "missed": int(ms.sum()), "missed_per_100": round(100 * ms.mean(), 2), "low": round(100 * lo, 2), "high": round(100 * hi, 2),
                        "missed_not_shown": sum(x.omitted for x in gone), "missed_shown": sum(not x.omitted for x in gone), "eye_checks": int(look.sum()), "eye_checks_per_100": round(rate[m.name], 2), "always_sent_per_100": round(100 * mock.eye_rate(i, ALWAYS), 2),
                        "wrong_stops": sum(x.stop for x in inno), "wrong_stops_on_look_alikes": sum(x.twin_stop for x in t),
                        "bills_to_count": len(marked), "lines_on_bills_to_count": sum(lines_of_bill.get(b, 0) for b in marked),
                        "missed_at": {str(c): ev.at_checks(trials, idle, m.name, c) for c in (0.56, 1, 2, 3, 5, 10)}}
    app = rate["lean"]
    for m in ALL:
        rows[m.name]["missed_per_100_at_the_eye_checks_of_the_app"] = ev.at_checks(trials, idle, m.name, app)
    steps = {}
    for a, b, what in STEPS:
        v = ev.paired(*miss[b], *miss[a], pick)
        ra, rb = (sent[k][0][pick].sum(1) / np.maximum(sent[k][1][pick].sum(1), 1e-9) for k in (a, b))
        e = rb - ra
        steps[f"{a} -> {b}"] = {"adds": what, "missed_lines": [int(miss[a][0].sum()), int(miss[b][0].sum())], **{k: v[k] for k in ("difference", "low", "high", "bills_better", "bills_worse", "p")},
                                "eye_checks_per_100": [round(rate[a], 2), round(rate[b], 2)], "eye_difference_low": round(100 * float(np.quantile(e, 0.025)), 2), "eye_difference_high": round(100 * float(np.quantile(e, 0.975)), 2)}
    # which lines only one of the two misses, for the reader who wants to look
    apart = {}

    def lost(k: str) -> set:
        t = [x for x in trials if x.method == k]
        return {(x.doc_id, x.line + 1) for x, w in zip(t, mock.missed(t, taus[k])) if w}
    for a in ("near_expiry", "fo_edits", "fo_part", "lean_edits", "ocr_part"):
        ma, mb = lost(a), lost("lean")
        apart[a] = {"only_this_rule_misses": sorted(map(list, ma - mb)), "only_the_app_misses": sorted(map(list, mb - ma))} if name == "bills" else {"only_this_rule_misses": len(ma - mb), "only_the_app_misses": len(mb - ma)}
    return {"set": name, "split": test, "calibration": cal, "recordings": folder, "bills": len({t.doc_id for t in trials}), "methods": rows, "steps": steps, "apart_from_the_app": apart}, taus


def same_as_report(r: dict, summary: dict) -> dict:
    s = summary["sets"][r["set"]]["methods"]
    bad = [m.name for m in OLD if (r["methods"][m.name]["missed"], r["methods"][m.name]["eye_checks"], r["methods"][m.name]["threshold"]) != (s[m.name]["missed_lines"], s[m.name]["eye_checks"], s[m.name]["threshold"])]
    return {"frozen_methods": len(OLD), "differ_from_results_summary": bad}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    if a.once:
        gone = json.loads(Path(__file__).with_name("label_duplicates.rows.json").read_text(encoding="utf-8"))
        r, taus = score("bills", "dev+holdout", "blind", out_rows=gone)
        again, _ = score("bills", "dev+holdout", "blind", "results/rerun/recordings", taus, gone)
        out = {"note": NOTE + " Each printed line once; a person has not confirmed the 13 doubled rows.", "rows_taken_out": gone, "check": "see baseline_simple.json", "thresholds": taus, "first_pass": r, "second_pass": {k: {x: v[x] for x in ("missed", "eye_checks")} for k, v in again["methods"].items()}}
        name = "baseline_simple_once.json"
    elif a.synthetic:
        r, _ = score("synthetic", "calibration", "test")
        out = {"note": NOTE, "check": same_as_report(r, frozen()), "first_pass": r}
        name = "baseline_simple_synthetic.json"
    else:
        r, taus = score("bills", "dev+holdout", "blind")
        again, _ = score("bills", "dev+holdout", "blind", "results/rerun/recordings", taus)
        out = {"note": NOTE, "check": same_as_report(r, frozen()), "first_pass": r, "second_pass": {k: {x: v[x] for x in ("missed", "eye_checks")} for k, v in again["methods"].items()}}
        name = "baseline_simple.json"
    dump(name, out)
    print(json.dumps(out["check"]))
    for k, v in r["methods"].items():
        print(f"{k:20s} thr {v['threshold']:>14} cal {v['calibration']} miss {v['missed']:3d} ({v['missed_not_shown']} not shown) {v['missed_per_100']:6} eye {v['eye_checks']:3d} {v['eye_checks_per_100']:6} floor {v['always_sent_per_100']} at app's {v['missed_per_100_at_the_eye_checks_of_the_app']} at {v['missed_at']}")
    for k, v in r["steps"].items():
        print(k, {x: y for x, y in v.items() if x != "adds"})
    print(json.dumps(r["apart_from_the_app"]))


_ = complete
if __name__ == "__main__":
    main()
