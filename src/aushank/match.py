"""STOP, CHECK or NO MATCH: does the doubt in this line's batch number reach a failed batch?

An unclear character only matters if it could change the answer. For every line we keep all of
Patram's readings of the batch number and ask of each failed batch: how much better does "this
line IS that failed batch, misread" explain the readings than "this is some other batch"? The log
odds are compared with one threshold, chosen on calibration bills (see certify.py).

  stop      every look gives the same failed batch number AND a second printed key (expiry or product) agrees
  check     a failed batch lies inside the doubt, or only the batch number agrees, or it could not be read: a person looks
  no_match  nothing on the list explains the readings well enough. This does NOT say the medicine is safe.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from . import codes, rules
from .channel import SURE_DIGIT, Channel, Reading, align, edit_distances, log_background, next_in_series
from .registry import Failed, Registry

STOP, CHECK, NO_MATCH = "stop", "check", "no_match"
DIFFERS = "the batch number is on the failed list but the expiry differs"


@dataclass
class Candidate:
    entry: Failed
    score: float                          # log odds, minus log of the list size
    differs: list[tuple[int, str, str]]   # (position, character on the failed list, character read)
    expiry_agrees: bool | None
    product_support: float


@dataclass
class Decision:
    status: str
    score: float
    reasons: list[str] = field(default_factory=list)
    candidates: list[Candidate] = field(default_factory=list)
    always: bool = False                  # a person looks, whatever the threshold
    close: int = 0                        # how many failed batches stand above the threshold; ``candidates`` shows a few of them


SAME_MONTH = 0.77             # of listed neighbours in a series of one maker, the share with the same expiry month
BLOCK_CORE, BLOCK_ADDED, BLOCK_LOST = 3, 20, 6      # shortest number that a block model accepts; longest block in front or behind; most characters lost at one end
IN_PLAY = -12.0               # entries this far below even odds cannot come back with expiry and product, so they are left out early


@dataclass
class Policy:
    """Everything that is tuned on the calibration bills."""
    threshold: float = 0.0        # log odds above which a line goes to a person
    use_expiry: bool = True
    use_product: bool = True
    expiry_misread: float = 0.04  # chance that a printed expiry month is read wrongly
    months: float = 40.0          # how many expiry months are plausible for an unrelated batch
    series: float = 0.02          # chance that an innocent batch stands one digit from a listed one: 4 of 153 batches on the tuning bills
    max_shown: int = 3
    affix: float = 0.0            # OCR witness only: chance that its reading carries a block of a neighbouring cell at one end, or lost one. 0: not looked for
    affix_more: float = 0.7       # each further character of such a block is this much likelier than not
    ocr: dict | None = None       # OCR witness only: its own slip rates (fields of Channel), counted on tuning pages by internal/tried/fit_ocr.py. Patram's channel does not use them

    @classmethod
    def load(cls, root) -> "Policy":
        """What the app uses: configs/policy.json, with the threshold that evaluate.py chose on the calibration bills for the
        app's own route. So the app and the published table cannot drift apart."""
        root = Path(root)
        p, f = cls(**json.loads((root / "configs/policy.json").read_text(encoding="utf-8"))["policy"]), root / "results/summary.json"
        s = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        if s.get("app_threshold") is not None and not rules.not_the_report(s):
            p.threshold = s["app_threshold"]
        return p


def _differs(listed: str, read: str) -> list[tuple[int, str, str]]:
    """(position in the listed number, its character, the character read) wherever the two are not the same."""
    diff, pos = [], 0
    for o, x, y in align(listed, read):
        if o != "=":
            diff.append((pos, x, y))
        pos += o != "i"
    return diff


class Matcher:
    def __init__(self, registry: Registry, channel: Channel | None = None, policy: Policy | None = None):
        self.reg, self.ch, self.policy = registry, channel or Channel(), policy or Policy()
        self.ocr = Channel(**self.policy.ocr, source="OCR witness, tuning pages") if self.policy.ocr else self.ch
        self.size = max(1, len(registry))      # a longer list needs stronger evidence for each entry
        self._odds: dict = {}                  # the same reading is asked about many times in an evaluation: once per method
        self._edits: dict = {}
        self._series: dict = {}
        self._grams: dict | None = None        # three characters -> the listed codes that hold them

    def channel(self, r: Reading) -> Channel:
        """The slips of the reader that gave this reading. The OCR witness and Patram go wrong in different ways."""
        return self.ocr if r.view[:1] == "o" else self.ch

    def _against_list(self, r: Reading) -> np.ndarray:
        """Log odds of every listed code for one reading, before expiry and product and without the size of the list."""
        key = (r.text, r.view[:1] == "o", tuple(r.doubt or ()), repr(r.alternatives) if r.alternatives else "")
        if key not in self._odds:
            if len(self._odds) > 400:
                self._odds.clear()
            ch = self.channel(r)
            s = ch.loglik(r, self.reg.columns, self.reg.lengths) - log_background(r.text, self.reg.background) + ch.slipped(r)[1]
            same = self.reg.index.get(r.text, [])                 # the listed number itself needs no slip
            s[same] -= ch.slipped(r)[1]
            if self.policy.affix > 0 and r.view[:1] == "o":
                s = np.logaddexp(s, self._blocks(r))
            self._odds[key] = s
        return self._odds[key]

    def _blocks(self, r: Reading) -> np.ndarray:
        """For the OCR witness. It cuts a row into cells by position, and Patram does not. So its reading may hold a piece of the next cell ("OMELT77213" for
        T77213, a serial number or a pack size in front), or only a part of the printed number ("900" for FJXCX900). One slip per character prices such a block as
        impossible. Returned: log odds of every listed code if that happened. At least
        BLOCK_CORE characters of the number and of the reading have to speak for the match."""
        text, n, p, ch = r.text, len(r.text), self.policy, self.channel(r)
        out = np.full(len(self.reg), -np.inf)
        if self._grams is None:
            self._grams = {}
            for i, c in enumerate(self.reg.codes):
                for k in range(len(c) - BLOCK_CORE + 1):
                    self._grams.setdefault(c[k:k + BLOCK_CORE], set()).add(i)
        near = sorted(set().union(*(self._grams.get(text[k:k + BLOCK_CORE], ()) for k in range(n - BLOCK_CORE + 1))))      # the rest cannot share a core
        if not near:
            return out
        near = np.array(near)
        cols, lengths = self.reg.columns[:, near], self.reg.lengths[near]
        best = np.full(len(near), -np.inf)

        def add(part: Reading, columns: np.ndarray, sizes: np.ndarray, k: int) -> None:
            ok = sizes >= BLOCK_CORE
            if ok.any():
                v = ch.loglik(part, columns, np.maximum(sizes, 0)) - log_background(part.text, self.reg.background) + ch.slipped(part)[1]
                v[~ok] = -np.inf
                np.logaddexp(best, v + math.log(p.affix * (1 - p.affix_more) * p.affix_more ** (k - 1)), out=best)

        cut = lambda a, b: Reading(text[a:b], r.doubt[a:b] if r.doubt else None, r.alternatives[a:b] if r.alternatives else None, r.view)      # noqa: E731
        for k in range(1, min(BLOCK_ADDED, n - BLOCK_CORE) + 1):                  # k characters too many, in front or behind
            add(cut(k, n), cols, lengths, k)
            add(cut(0, n - k), cols, lengths, k)
        for k in range(1, BLOCK_LOST + 1):                                         # k characters of the printed number lost, in front or behind
            shifted = np.concatenate([cols[k:], np.full((min(k, len(cols)), len(near)), -1, cols.dtype)])
            add(r, shifted, lengths - k, k)
            add(r, cols, lengths - k, k)
        out[near] = best
        return out

    def _series_odds(self, r: Reading) -> np.ndarray:
        """How much more likely is this text as an innocent neighbour of each listed batch than as a random number? Makers count upwards: C22017 fails and C22018 is
        sold. Without this, every neighbour that was read perfectly looks like a misread failed batch."""
        text = r.text
        sure = tuple(d < SURE_DIGIT for d in r.doubt) if r.doubt and r.view[:1] != "o" else None        # the score of the OCR witness is no probability
        if (text, sure) not in self._series:
            if len(self._series) > 400:
                self._series.clear()
            self._series[text, sure] = next_in_series(text, self.reg.columns, self.reg.lengths, sure) * math.exp(-log_background(text, self.reg.background)) * self.policy.series / self.size
        return self._series[text, sure]

    def _months(self, near: np.ndarray, expiry: str | None) -> np.ndarray:
        """The same for the expiry month, relative to an unrelated batch."""
        out, p = np.ones(len(near)), self.policy
        for i in np.flatnonzero(near) if p.use_expiry and expiry else ():
            e = self.reg.rows[i].expiry
            if e:
                out[i] = SAME_MONTH * p.months if e == expiry else 1 - SAME_MONTH
        return out

    def edits(self, code: str) -> np.ndarray:
        """Edit distance from one code to every listed code."""
        if code not in self._edits:
            if len(self._edits) > 400:
                self._edits.clear()
            self._edits[code] = edit_distances(code, self.reg.columns, self.reg.lengths)
        return self._edits[code]

    def scores(self, readings: list[Reading], expiry: str | None = None, product: str | None = None) -> np.ndarray:
        """Best log odds of each failed batch over all readings of this line."""
        n = len(self.reg)
        if n == 0 or not readings:
            return np.full(n, -np.inf)
        best, p = np.full(n, -np.inf), self.policy
        for r in readings:
            s = self._against_list(r)
            if p.series > 0:
                near = self._series_odds(r) / (1 + math.exp(self.channel(r).slipped(r)[0]))       # an innocent neighbour must have been read right
                if near.any():                                    # neighbours in a series mostly expire in the same month too, so an agreeing month proves little here
                    s = s - np.log1p(near * self._months(near, expiry))
            best = np.maximum(best, s)
        best = best - math.log(self.size)
        if (p.use_expiry and expiry) or (p.use_product and product):
            # Only candidates that are in play need the slower evidence.
            for i in np.flatnonzero(best > IN_PLAY):
                e = self.reg.rows[i]
                if p.use_expiry and expiry and e.expiry:
                    same = (1 - p.expiry_misread) * p.months
                    best[i] += math.log(same if e.expiry == expiry else p.expiry_misread)
                if p.use_product and product and codes.product_overlap(product, e.product) >= 0.99:
                    best[i] += 2.0
        return best

    def decide(self, readings: list[Reading], expiry: str | None = None, product: str | None = None) -> Decision:
        readings = [r for r in readings if r.text]
        if not readings:
            return Decision(CHECK, float("inf"), ["batch number not readable"], always=True)
        s = self.scores(readings, expiry, product)
        texts = {r.text for r in readings}
        order = np.argsort(-s)[: self.policy.max_shown] if len(s) else []
        cands = [self._candidate(int(i), float(s[i]), readings, expiry, product) for i in order]
        exact = [i for t in texts for i in self.reg.index.get(t, [])]
        if exact:
            i = max(exact, key=lambda k: s[k])
            c = self._candidate(i, float(s[i]), readings, expiry, product)
            if len(texts) > 1:                                  # the look that agrees shows no doubt: point at the place where the other look differs
                c.differs = _differs(c.entry.code, min((t for t in texts if t != c.entry.code), key=lambda t: sum(o != "=" for o, _, _ in align(c.entry.code, t))))
            rest = [x for x in cands if x.entry is not c.entry]
            if len(texts) == 1 and c.expiry_agrees is not False and (c.expiry_agrees or c.product_support >= 0.5):
                return Decision(STOP, c.score, ["batch number and " + ("expiry" if c.expiry_agrees else "product") + " match a failed batch"], [c])
            # A number that stands on the list is never cleared, short ones that many makers use included: the expiry may be the misread part.
            why = ["two looks at this batch number disagree and one of them is on the failed list"] if len(texts) > 1 else []
            why += [DIFFERS] if c.expiry_agrees is False else []
            return Decision(CHECK, c.score, why or ["the batch number is on the failed list; nothing else on the line confirms it"], [c, *rest], always=True)
        top = float(s.max()) if len(s) else -math.inf
        if top >= self.policy.threshold:
            close = [c for c in cands if c.score >= self.policy.threshold]
            return Decision(CHECK, top, ["one or two doubtful characters away from a failed batch" if close[0].differs else DIFFERS], close, close=int((s >= self.policy.threshold).sum()))
        return Decision(NO_MATCH, top, [], [])

    def _candidate(self, i: int, score: float, readings: list[Reading], expiry, product) -> Candidate:
        e = self.reg.rows[i]
        diff = _differs(e.code, min((r.text for r in readings), key=lambda t: sum(o != "=" for o, _, _ in align(e.code, t))))
        agrees = None if not (expiry and e.expiry) else e.expiry == expiry
        return Candidate(e, score, diff, agrees, codes.product_overlap(product, e.product))
