"""How sure can we be that failed batches do not slip through? A certificate with the BILL as the unit.

For one bill, the loss is the share of its lines that would be missed if their batch were on the
failed list: a number between 0 and 1. Lines on one bill share the same scan and the same printer,
so their mistakes come together; treating lines as independent makes the promise too strong. The
bound below is valid however strongly the lines of a bill are linked.

  "At most ALPHA of failed batches slip through on bills like these, with 95% confidence."

It uses the betting martingale of Waudby-Smith and Ramdas (2024) for the mean of a bounded variable,
and fixed-sequence testing (Learn then Test, Angelopoulos et al.) to pick the least demanding
threshold that still passes. Both assume that new bills resemble the calibration bills. When that
is not so the promise is void: ``shift_alarm`` looks for it, and the report must say so.
"""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
from scipy import stats


def pvalue(loss: np.ndarray, alpha: float, seed: int = 0) -> float:
    """p-value for "the mean loss of a new bill is alpha or more", from per-bill losses in [0, 1]."""
    y = np.asarray(loss, float)
    if y.size == 0:
        return 1.0
    if y.min() < 0 or y.max() > 1:
        raise ValueError("losses must lie between 0 and 1")
    y = y[np.random.default_rng(seed).permutation(y.size)]          # the order must not depend on the outcome
    t = np.arange(1, y.size + 1)
    csum = np.concatenate([[0.0], np.cumsum(y)[:-1]])
    mu = (0.1 * alpha + csum) / t                                   # bets use earlier bills only
    var = (0.05 * alpha + np.concatenate([[0.0], np.cumsum((y - mu) ** 2)[:-1]])) / t
    gap = np.clip(alpha - mu, 0.0, None)
    lam = np.clip(gap / (var + gap ** 2 + 1e-12), 0.0, 0.95 / (1 - alpha))
    return float(min(1.0, math.exp(-max(0.0, float(np.cumsum(np.log1p(lam * (alpha - y))).max())))))


def upper_bound(loss: np.ndarray, delta: float = 0.05) -> float:
    """Smallest alpha that these bills support with confidence 1 - delta."""
    lo, hi = float(np.mean(loss)) if len(loss) else 1.0, 1.0
    if len(loss) == 0 or pvalue(loss, 0.999) > delta:
        return 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if mid > 0 and pvalue(loss, min(mid, 0.999)) <= delta:
            hi = mid
        else:
            lo = mid
    return hi


def bills_needed(alpha: float, delta: float = 0.05) -> int:
    """Bills needed to certify ``alpha`` when not one line is missed."""
    n = 1
    while pvalue(np.zeros(n), alpha) > delta:
        n = int(n * 1.1) + 1
    while n > 1 and pvalue(np.zeros(n - 1), alpha) <= delta:
        n -= 1
    return n


@dataclass
class Certificate:
    alpha: float
    delta: float
    threshold: float | None          # None: nothing could be certified at this alpha
    bills: int
    lines: int
    missed_lines: int
    mean_loss: float
    upper_bound: float               # best alpha the calibration bills support at the chosen threshold
    review_rate: float | None = None

    @property
    def certified(self) -> bool:
        return self.threshold is not None

    def to_dict(self) -> dict:
        return {**asdict(self), "certified": self.certified}


def choose(bill_ids, missed_at, grid, alpha: float, delta: float = 0.05) -> Certificate:
    """Least demanding threshold whose certificate holds.

    ``missed_at(tau)`` returns a 0/1 array over lines. ``grid`` must come from other data (the tuning
    split) and is tested from the most careful threshold to the least; testing stops at the first
    failure, so the overall error stays at ``delta`` without a correction.
    """
    ids = np.asarray(bill_ids)
    uniq, inv = np.unique(ids, return_inverse=True)
    size = np.bincount(inv, minlength=uniq.size)
    best = None
    for tau in np.sort(np.asarray(grid, float)):                    # low threshold = more lines sent to a person = more careful
        miss = np.asarray(missed_at(tau), float)
        loss = np.bincount(inv, weights=miss, minlength=uniq.size) / size
        if pvalue(loss, alpha) > delta:
            break
        best = (float(tau), int(miss.sum()), float(loss.mean()), loss)
    if best is None:
        miss = np.asarray(missed_at(np.min(grid)), float) if len(grid) else np.ones(ids.size)
        loss = np.bincount(inv, weights=miss, minlength=uniq.size) / size if ids.size else np.ones(1)
        return Certificate(alpha, delta, None, uniq.size, ids.size, int(miss.sum()), float(loss.mean()), upper_bound(loss, delta))
    return Certificate(alpha, delta, best[0], uniq.size, ids.size, best[1], best[2], upper_bound(best[3], delta))


def shift_alarm(calibration, new, level: float = 0.01) -> dict:
    """Do new bills look like the calibration bills? Small p-value: do not rely on the certificate.
    A large p-value does not prove that they do."""
    r = stats.ks_2samp(np.asarray(calibration, float), np.asarray(new, float))
    return {"ks": float(r.statistic), "pvalue": float(r.pvalue), "alarm": bool(r.pvalue < level), "n_new": int(len(new))}
