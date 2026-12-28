"""The doubt matcher against the strongest simple rules, on real reader errors at scale. NOT PATRAM: the reader is plain OCR (PP-OCR).

  python scripts/ocr_at_scale.py          reads the invented calibration and tuning pages with plain OCR, writes results/ocr_at_scale.json
                                          (minutes; faster where the autopilot has prepared the OCR in state/auto/prepared)

The pages are invented, so the labels are exact. Thresholds are chosen on one half of the pages and scored on the other, as in scripts/ocr_on_bills.py, and every
rule gets the same reading and the same number of eye checks. None of these pages is in a test split.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import ocr_on_bills as ob                                                                        # noqa: E402
from aushank import codes, data, evaluation as ev, mock, page, parse                             # noqa: E402
from aushank.backends.witness import WithWitness                                                 # noqa: E402
from aushank.channel import Channel, edit_distance                                              # noqa: E402
from aushank.match import Policy                                                                # noqa: E402
from aushank.methods import BY_NAME                                                              # noqa: E402
from aushank.registry import Registry                                                            # noqa: E402
from aushank.schema import BillReading, Line, Request                                            # noqa: E402


def read(d) -> BillReading:
    w = WithWitness(None, 1, ROOT / "state/auto/prepared")
    c = w._witness(Request(lambda: page.straighten(page.load(d.source))[0], "", meta={"view": "o", "rank": (0,)}))
    if c.error:
        return BillReading(d.doc_id, [])
    return BillReading(d.doc_id, [Line(i, {"o": x}) for i, x in enumerate(parse.witness_lines(c))])


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, default=ROOT / "data", help="folder that holds synthetic/manifest.jsonl")
    ap.add_argument("--splits", nargs="+", default=["calibration", "tune"], choices=["calibration", "tune"])
    ap.add_argument("--affix", type=float, help="override configs/policy.json: chance that an OCR reading carries or lost a block at one end")
    ap.add_argument("--out", type=Path, default=ROOT / "results/ocr_at_scale.json")
    a = ap.parse_args()
    BY_NAME.update({m.name: m for m in ob.RULES})
    cfg = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
    reg, policy = Registry.held(ROOT), Policy(**(cfg["policy"] | ({} if a.affix is None else {"affix": a.affix})))
    docs = []
    for split in a.splits:
        docs += [d for d in data.load("synthetic", split, root=a.data, to="ocr") if d.truth["lines"]]
    with ThreadPoolExecutor(3) as ex:
        got = list(ex.map(read, docs))
    halves = {k: ([d for i, d in enumerate(docs) if i % 2 == k], [b for i, b in enumerate(got) if i % 2 == k]) for k in (0, 1)}
    runs = {k: (v[0], *ev.collect(v[1], v[0], reg, Channel(), policy, ob.RULES, workers=3)) for k, v in halves.items()}
    n = right = close = lost = 0
    by_recipe: dict = {}
    for d, b in zip(docs, got):
        want = mock.truth_lines(d.truth)
        at = mock.pairs(want, mock.shown_lines(b.lines, "o"))
        for i, t in enumerate(want):
            if c := codes.batch(t.get("batch")):
                r = codes.batch(b.lines[at[i]].best("batch", "o")) if i in at else None
                n, right, close, lost = n + 1, right + (r == c), close + (r is not None and r != c and edit_distance(c, r) == 1), lost + (r is None)
    trials, idle = [], []
    for k in (0, 1):
        tau = ev.thresholds(runs[1 - k][1], runs[1 - k][2], cfg["budget_eye_checks_per_100"], ob.RULES)
        for x in runs[k][1] + runs[k][2]:
            x.need -= tau[x.method]
        trials, idle = trials + runs[k][1], idle + runs[k][2]
    res = ev.table(trials, idle, {m.name: 0.0 for m in ob.RULES}, ob.RULES)
    ours = res["ocr_doubt"]
    import numpy as np
    for name in res:
        if name == "ocr_doubt":
            continue
        per = {who: {} for who in ("ocr_doubt", name)}
        for t in trials:
            if t.method in per:
                c = per[t.method].setdefault(t.doc_id, [0, 0])
                c[0] += bool(mock.missed([t], 0.0)[0])
                c[1] += 1
        ids = sorted(per["ocr_doubt"])
        x, y = np.array([per["ocr_doubt"][i] for i in ids], float), np.array([per[name][i] for i in ids], float)
        ours.setdefault("against", {})[name] = {**ev.sign_test(x[:, 0], x[:, 1], y[:, 0], y[:, 1]), "missed_at_our_eye_checks": ev.at_checks(trials, idle, name, ours["eye_checks_per_100"])}
    out = {"what": f"PP-OCR through RapidOCR on invented {' and '.join(a.splits)} pages. No Patram. Not a test result.", "affix": policy.affix, "bills": len(docs), "batch_numbers": n, "read_right": right,
           "one_character_off": close, "lines_without_a_reading": lost, "list": {"batches": len(reg), "coverage": reg.coverage}, "methods": res}
    a.out.write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(docs)} invented pages, {n} batch numbers: read right {right}, one character off {close}, not shown {lost}")
    for v in res.values():
        print(f"  {v['label']:34s} missed {v['missed_per_100']:5.2f} of 100 ({v['missed_low']} to {v['missed_high']}), eye checks {v['eye_checks_per_100']} per 100, wrong stops {v['false_stops_per_100']}")
    for k, v in ours["against"].items():
        print(f"  ours against {k:20s} better on {v['bills_better']} pages, worse on {v['bills_worse']}, p = {v['p']}; it misses {v['missed_at_our_eye_checks']} at our eye checks")


if __name__ == "__main__":
    main()
