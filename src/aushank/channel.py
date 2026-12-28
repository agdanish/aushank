"""How a printed batch number turns into the string Patram returns: a small noisy-channel model.

For a reading ``r`` and a possible true code ``c`` it gives log P(r | c), adding up every way of
getting from c to r with wrong, missing and extra characters. Two sources feed it:

* ``confusions``: which characters Patram mixes up. Learned from labelled development pages with
  ``Channel.fit``; until then a look-alike table is used as the prior.
* per-character doubt: when the characters were read one by one, Patram's own probabilities for
  the alternatives at each position are used directly.

This is the standard model behind spelling correction and record linkage. What is specific here is
what it is used for: deciding whether the doubt in one reading could hide a FAILED batch.
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
IDX = {c: i for i, c in enumerate(ALPHABET)}
A = len(ALPHABET)

# Shapes that look alike in small print. A prior only: the fitted counts take over as evidence arrives.
LOOKALIKE = {"0": "ODQC", "1": "IL7J", "2": "Z7", "3": "85B", "4": "A9", "5": "S63", "6": "8G5B", "7": "1T2", "8": "B63", "9": "4G",
             "A": "4", "B": "83R", "C": "GO0", "D": "O0", "E": "FB", "F": "EP", "G": "6C", "H": "NM", "I": "1LJ", "J": "I1", "K": "XR",
             "L": "1I", "M": "NW", "N": "MH", "O": "0DQC", "P": "FR", "Q": "O0", "R": "KPB", "S": "5", "T": "7Y", "U": "V", "V": "UYW",
             "W": "VM", "X": "K", "Y": "VT", "Z": "2"}


@dataclass
class Reading:
    """One reading of one batch number, cleaned to letters and digits."""
    text: str
    doubt: list[float] | None = None                     # probability that each character is wrong, if known
    alternatives: list[dict[str, float]] | None = None   # per position: other characters and their probabilities
    view: str = ""


@dataclass
class Channel:
    sub: float = 0.045              # chance that a character is read as another one
    drop: float = 0.007             # chance that a character is missed
    extra: float = 0.005            # chance that a character is added
    confusions: dict[str, dict[str, float]] = field(default_factory=dict)
    prior_weight: float = 8.0       # how many observed mistakes the look-alike prior is worth, per character
    # Token doubt (1 - probability) -> chance that the character is wrong: logistic in log odds. Measured on 1,857 codes that the real Patram 1.5
    # read for other teams (scripts/real_readings.py). A token at 0.99 was wrong in 1 of 200 characters, one below 0.5 in 1 of 3.
    doubt_from: float = -1.41
    doubt_slope: float = 0.85
    doubt_floor: float = 0.001
    # A lost or an added character shows in the doubt of the tokens beside it, so its chance follows that doubt: these shares of the chance of a wrong
    # character there, never less than the floors. On the same recordings about 1 mistake in 8 is a lost character and 1 in 15 an added one.
    drop_share: float = 0.12
    extra_share: float = 0.06
    drop_floor: float = 0.0005
    extra_floor: float = 0.0002
    # Several doubtful characters mostly belong to one token and go wrong together, so the sum of their chances is no chance. This curve, from the log odds of
    # that sum to the log odds that the number holds a slip, puts it right. Same recordings, codes whose tokens are known.
    slip_from: float = -0.38
    slip_slope: float = 1.51
    # Doubt of the least certain token -> chance that the whole answer is another text: a neighbouring number, or an invented one. No comparison of
    # characters finds that. Measured on 2,468 codes of the same recordings: 4 in 100 at a probability of 0.35, 14 at 0.2, 39 at 0.1, almost none above 0.5.
    another_from: float = -4.24
    another_slope: float = 1.73
    source: str = "look-alike prior, not fitted"

    def __post_init__(self):
        m = np.zeros((A, A))
        for x in ALPHABET:
            near = LOOKALIKE.get(x, "")
            p = np.full(A, 0.35 / (A - 1))
            for y in near:
                p[IDX[y]] += 0.65 / len(near)
            p[IDX[x]] = 0
            p /= p.sum()
            seen = self.confusions.get(x, {})
            c = np.array([seen.get(y, 0.0) for y in ALPHABET])
            c[IDX[x]] = 0
            m[IDX[x]] = (self.prior_weight * p + c) / (self.prior_weight + c.sum())
        self.conf = m                                    # conf[true, read]: which wrong character, given one

    # ---- learning -----------------------------------------------------------------------------
    @classmethod
    def fit(cls, pairs: list[tuple[str, str]], source: str, max_edits: int = 4, prior_weight: float = 8.0) -> "Channel":
        """Learn rates and confusions from (true, read) pairs of a DEVELOPMENT split."""
        base = cls()
        n = subs = drops = extras = 0
        table: dict[str, Counter] = defaultdict(Counter)
        for true, read in pairs:
            ops = align(true, read)
            if sum(o != "=" for o, _, _ in ops) > max_edits:      # wrong field or invented value: not a character error
                continue
            for o, x, y in ops:
                n += o in "=sd"
                if o == "s" and x in IDX and y in IDX:
                    subs += 1
                    table[x][y] += 1
                drops += o == "d"
                extras += o == "i"
        k = 200                                                   # the default rates count as 200 characters of evidence
        return cls((subs + k * base.sub) / (n + k), (drops + k * base.drop) / (n + k), (extras + k * base.extra) / (n + k),
                   {x: dict(c) for x, c in table.items()}, prior_weight, source)

    def save(self, path) -> None:
        Path(path).write_text(json.dumps(asdict(self), indent=1), encoding="utf-8")

    @classmethod
    def load(cls, path) -> "Channel":
        return cls(**json.loads(Path(path).read_text(encoding="utf-8")))

    # ---- scoring ------------------------------------------------------------------------------
    @staticmethod
    def allow_for(score: float, another: float) -> float:
        """Log odds of a listed batch when the reading is worth nothing with this chance: (1 - another) * odds + another."""
        return score if another <= 0 else float(np.logaddexp(math.log1p(-another) + score, math.log(another)))

    def chance(self, r: Reading, i: int) -> float:
        """How likely is the character at position i to be wrong?"""
        if r.doubt is None or i >= len(r.doubt) or not math.isfinite(r.doubt[i]):        # not known, which is not the same as sure
            return self.sub
        d = min(1 - 1e-5, max(1e-5, r.doubt[i]))
        if r.view == "o":                                         # the OCR witness gives one score for a word, and it is no probability of Patram
            return float(np.clip(0.5 * self.sub + 0.5 * d, 0.002, 0.9))
        return min(0.9, max(self.doubt_floor, 1 / (1 + math.exp(-self.doubt_from - self.doubt_slope * math.log(d / (1 - d))))))

    def slipped(self, r: Reading) -> tuple[float, float]:
        """(log odds that this number holds a slip, how much that differs from what its characters say one by one)."""
        right = min(1 - 1e-6, max(1e-6, math.prod(1 - self.chance(r, i) for i in range(len(r.text)))))
        one_by_one = math.log((1 - right) / right)
        if r.doubt is None or r.view[:1] in ("o", "p"):          # no probabilities of Patram, or each character asked for on its own: not what the curve was measured on
            return one_by_one, 0.0
        odds = self.slip_from + self.slip_slope * one_by_one
        return odds, odds - one_by_one

    def another(self, logprob: float | None) -> float:
        """How likely is it that the whole answer is another text? From the least certain token inside it. Without probabilities: not known, so 0."""
        if logprob is None or math.isnan(logprob):
            return 0.0
        d = min(1 - 1e-5, max(1e-5, 1 - math.exp(logprob)))
        return 1 / (1 + math.exp(-self.another_from - self.another_slope * math.log(d / (1 - d))))

    def _gaps(self, r: Reading, wrong: list[float]) -> tuple[np.ndarray, np.ndarray]:
        """Chance that a character was lost before position i, for i = 0..n, and chance that position i was added. ``wrong``: chance of a wrong character."""
        n = len(wrong)
        if r.doubt is None or r.view == "o" or not n:             # nothing is known about single places
            return np.full(n + 1, self.drop), np.full(n, self.extra)
        beside = [max(wrong[max(0, i - 1):i + 1]) for i in range(n + 1)]
        return np.maximum(self.drop_floor, self.drop_share * np.array(beside)), np.maximum(self.extra_floor, self.extra_share * np.array(wrong))

    def _emit(self, r: Reading, wrong: list[float]) -> np.ndarray:
        """emit[i, x] = P(this printed character was x and position i shows what it shows)."""
        t = [IDX.get(ch, -1) for ch in r.text]
        out = np.full((len(t), A), 1e-9)
        for i, y in enumerate(t):
            if y < 0:
                continue
            e = wrong[i]
            out[i] = np.maximum(out[i], e * self.conf[:, y])
            out[i, y] = 1 - e
            if r.alternatives and i < len(r.alternatives):
                for ch, p in r.alternatives[i].items():
                    if ch in IDX and IDX[ch] != y:
                        out[i, IDX[ch]] = max(out[i, IDX[ch]], min(0.5, p))
        return out

    def loglik(self, r: Reading, columns: np.ndarray, lengths: np.ndarray) -> np.ndarray:
        """log P(r | c) for every listed code. Forward algorithm over the whole list at once. ``columns`` is Registry.columns: one row
        per character position, padded with -1, so every step runs along memory. A list of 7,000 takes about a millisecond."""
        L, n = columns.shape
        wrong = [self.chance(r, i) for i in range(len(r.text))]
        lost, added = self._gaps(r, wrong)
        table = np.concatenate([self._emit(r, wrong) * (1 - lost[1:, None]), np.zeros((len(r.text), 1))], 1)          # -1, the padding, picks the last column
        prev, cur = np.empty((L + 1, n)), np.empty((L + 1, n))
        prev[0] = 1.0
        for j in range(1, L + 1):
            prev[j] = prev[j - 1] * lost[0]
        for row, ins, drop in zip(table, added / A, lost[1:]):
            step = row[columns]
            step *= prev[:-1]
            step += prev[1:] * ins
            np.multiply(prev[0], ins, out=cur[0])
            for j in range(1, L + 1):
                np.multiply(cur[j - 1], drop, out=cur[j])
                cur[j] += step[j - 1]
            prev, cur = cur, prev
        return np.log(prev[lengths, np.arange(n)] + 1e-300)


def align(true: str, read: str) -> list[tuple[str, str, str]]:
    """Cheapest edit path: ('=', x, x), ('s', x, y), ('d', x, '') missed, ('i', '', y) added."""
    n, m = len(true), len(read)
    d = [[i + j if i * j == 0 else 0 for j in range(m + 1)] for i in range(n + 1)]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i - 1][j - 1] + (true[i - 1] != read[j - 1]), d[i - 1][j] + 1, d[i][j - 1] + 1)
    i, j, ops = n, m, []
    while i or j:
        if i and j and d[i][j] == d[i - 1][j - 1] + (true[i - 1] != read[j - 1]):
            ops.append(("=" if true[i - 1] == read[j - 1] else "s", true[i - 1], read[j - 1]))
            i, j = i - 1, j - 1
        elif i and d[i][j] == d[i - 1][j] + 1:
            ops.append(("d", true[i - 1], ""))
            i -= 1
        else:
            ops.append(("i", "", read[j - 1]))
            j -= 1
    return ops[::-1]


def edit_distance(a: str, b: str) -> int:
    return sum(o != "=" for o, _, _ in align(a, b))


def edit_distances(text: str, columns: np.ndarray, lengths: np.ndarray) -> np.ndarray:
    """Edit distance from ``text`` to every listed code at once (Registry.columns: one row per character position, padded with -1)."""
    L, n = columns.shape
    prev = np.repeat(np.arange(L + 1, dtype=np.int16)[:, None], n, 1)
    cur = np.empty_like(prev)
    for i, ch in enumerate(text, 1):
        best = prev[:-1] + (columns != IDX.get(ch, -9))
        np.minimum(best, prev[1:] + 1, out=best, casting="unsafe")
        cur[0] = i
        for j in range(1, L + 1):
            np.minimum(best[j - 1], cur[j - 1] + 1, out=cur[j], casting="unsafe")
        prev, cur = cur, prev
    return prev[lengths, np.arange(n)].astype(np.int64)


def background(codes: list[str]) -> np.ndarray:
    """Character frequencies of batch numbers, used as 'some other batch' in the odds."""
    c = Counter("".join(codes))
    p = np.array([c.get(x, 0) + 1.0 for x in ALPHABET])
    return np.log(p / p.sum())


SURE_DIGIT = 0.02                # a digit with less doubt than this is taken as read right, where a neighbour in two digits is concerned
TWO_DIGITS = 2.0                 # for every listed neighbour that differs in one digit, how many differ in two of the last three. Counted on the official list
SERIAL = (0.76, 0.13, 0.11)      # where two batches of one series differ: last digit, last but one, further left. Counted on the official list, as is the 0.77 in match.py


def next_in_series(text: str, columns: np.ndarray, lengths: np.ndarray, sure: tuple[bool, ...] | None = None) -> np.ndarray:
    """For every listed code: were an innocent batch its neighbour in the series of the maker, how likely would its number be exactly ``text``? A neighbour differs in one
    digit, as the next box does, or in two of the last three. The second kind counts only where ``sure`` says that both digits were read without doubt: else two misread
    digits of a failed batch would pass as its neighbour. The unit is the one-digit neighbour. 0 for every other difference."""
    n, out = len(text), np.zeros(columns.shape[1])
    if n == 0 or n > columns.shape[0]:
        return out
    t = np.array([IDX.get(ch, -9) for ch in text])
    where = np.flatnonzero(lengths == n)
    listed = columns[:n, where]
    other = listed != t[:, None]
    digits = ~(other & ~((t[:, None] < 10) & (t[:, None] >= 0) & (listed < 10))).any(0)                 # IDX puts the ten digits first
    count = other.sum(0)
    one, two = digits & (count == 1), digits & (count == 2) & (n >= 3) & ~other[:max(0, n - 3)].any(0)
    two &= ~(other & ~np.array(sure or (False,) * n)[:, None]).any(0)
    back = n - 1 - other[:, one].argmax(0)
    out[where[one]] = np.where(back == 0, SERIAL[0], np.where(back == 1, SERIAL[1], SERIAL[2] / max(1, n - 2))) / 9
    out[where[two]] = TWO_DIGITS / (3 * 81)
    return out


def log_background(text: str, bg: np.ndarray) -> float:
    return float(sum(bg[IDX[ch]] if ch in IDX else math.log(1e-3) for ch in text))
