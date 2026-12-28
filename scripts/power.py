"""How large a difference the pre-registered test can find (docs/TEST_PLAN.md, section 4.1). A simulation, not a measurement.

  python scripts/power.py          writes results/power.json, about a minute, no model and no picture

It uses only how many batch lines each bill has: the tuning bills, and the invented test pages. The error rates are assumptions, named in the output.
The rule is the plan's: ours misses on fewer bills (exact sign test) and the 95% interval of the difference, from resampling bills, lies below zero.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank import data                                                        # noqa: E402

BLIND_BILLS, BLIND_LINES, DRAWS, BUNCH = 68, 170, 1000, 2.0

# missed per 100: the reference, ours, and lines that ours alone misses
SCENARIOS = {
    "8 against 1": (8, 1, 0),
    "6 against 1": (6, 1, 0),
    "5 against 1": (5, 1, 0),
    "3 against 1": (3, 1, 0),
    "plain OCR on the 64 tuning bills, against fuzzy match + expiry": (8.8, 3.8, 0),
    "the same, ours alone misses 1 per 100": (8.8, 3.8, 1),
    "plain OCR on invented tuning pages, against fuzzy match + expiry": (7.0, 4.3, 0.05),
    "plain OCR on tuning bills, against fuzzy or confidence": (5.7, 3.8, 0),
    "slips of the recordings moved onto batch numbers": (1.6, 0.9, 0),
    "1.5 against 1": (1.5, 1, 0),
}


def batch_lines(path: str, splits: tuple) -> np.ndarray:
    rows = [json.loads(x) for x in (ROOT / path).read_text(encoding="utf-8").splitlines() if x.strip()]
    n = np.array([sum(1 for t in r["truth"]["lines"] if t.get("batch")) for r in rows if r["split"] in splits])
    return n[n > 0]


def power(rng, sizes: np.ndarray, ref: float, ours: float, alone: float, bunch: float, bills: int, total: int, sims: int) -> float:
    """The share of simulated test sets in which the plan would let us write 'ours missed fewer'. `bunch` > 0 puts the errors on some bills (gamma frailty)."""
    p10, p01 = (ref - ours + alone) / 100, alone / 100
    if total:
        d = np.ones((sims, bills), int)
        for s in range(sims):
            w = rng.choice(sizes, bills).astype(float)
            d[s] += rng.multinomial(total - bills, w / w.sum())
    else:
        d, bills = np.tile(sizes, (sims, 1)), len(sizes)
    g = rng.gamma(1 / bunch, bunch, (sims, bills)) if bunch else np.ones((sims, bills))
    q10, q01 = np.minimum(p10 * g, 0.9), np.minimum(p01 * g, 0.05 + p01)
    a = rng.binomial(d, q10)
    b = rng.binomial(d - a, np.clip(q01 / (1 - q10), 0, 1))
    diff = b - a                                                         # lines that both miss do not move the difference
    better, worse = (diff < 0).sum(1), (diff > 0).sum(1)
    p = np.ones(sims)
    for s in np.flatnonzero(better + worse):
        p[s] = stats.binomtest(int(better[s]), int(better[s] + worse[s])).pvalue
    weights = rng.multinomial(bills, np.full(bills, 1 / bills), DRAWS).astype(float)
    high = np.empty(sims)
    for k in range(0, sims, 500):
        high[k:k + 500] = np.quantile((weights @ diff[k:k + 500].T) / (weights @ d[k:k + 500].T), 0.975, axis=0)
    return float(((high < 0) & (p < 0.05) & (better > worse)).mean())


def main() -> None:
    rng = np.random.default_rng(1)
    bills = batch_lines("data/bills/manifest.jsonl", ("dev", "holdout"))
    docs = data.picked("synthetic", "test", data.load("synthetic", "test", to="nobody"))         # the pages of configs/pages.json, sizes from the labels only
    pages = np.array([n for d in docs if (n := sum(1 for t in d.truth["lines"] if t.get("batch")))])
    out = {"what": "A simulation of the power of the test of docs/TEST_PLAN.md, section 4. The error rates are assumptions, not Patram's.",
           "tuning_bills": len(bills), "tuning_lines": int(bills.sum()), "invented_test_pages": len(pages), "invented_test_lines": int(pages.sum()), "scenarios": {}}
    for name, (ref, ours, alone) in SCENARIOS.items():
        row = {"missed_per_100_reference": ref, "missed_per_100_ours": ours, "missed_per_100_only_ours": alone,
               "blind_size_spread": power(rng, bills, ref, ours, alone, 0.0, BLIND_BILLS, BLIND_LINES, 4000),
               "blind_size_bunched": power(rng, bills, ref, ours, alone, BUNCH, BLIND_BILLS, BLIND_LINES, 4000),
               "invented_test": power(rng, pages, ref, ours, alone, 0.0, 0, 0, 2000)}
        out["scenarios"][name] = row
        print(f"  {name:66s} blind size {row['blind_size_spread']:.0%}, bunched {row['blind_size_bunched']:.0%} | invented test {row['invented_test']:.0%}", flush=True)
    (ROOT / "results/power.json").write_text(json.dumps(out, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
