"""The systems under comparison. All of them see the same recorded replies, so differences are paired.

Each method turns a line into a (stop, need) pair against a set of listed batches: ``stop`` is a
confirmed hit, ``need`` says how much a person should look, and one threshold decides. Every method
gets its threshold from the same calibration bills by the same rule, so no baseline is left untuned.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Callable

import numpy as np

from . import check, codes, complete
from .channel import ALPHABET, IDX, LOOKALIKE, Channel
from .match import STOP, Matcher
from .schema import BillReading, Line, uses

ALWAYS, NEVER = 1e9, -1e9          # sent to a person whatever the threshold; never sent
LISTED = 2e9                       # sent always, and before the lines without a reading: the number itself is on the list, or one of two looks says so
EVEN = 0.0                         # log odds of a failed batch above which one of our lines comes before a line without a reading, when there is no time for both (queue)
NEAR_FIRST = 100.0                 # added to the lines that a simple rule always wants a person to see: they come before all others, and can still be cut
#                                    when the budget is smaller than their number. Sent with ALWAYS, the rule could not be compared at equal eye checks


@dataclass
class Method:
    name: str
    label: str
    views: str                     # the looks it may use: raw, fd, or letters (f page, s strips, p spelled, o OCR witness)
    judge: Callable                # (line, matcher, bill) -> (stop, need)
    knows_missing: bool = False    # can it warn that a line may be missing?
    lean: bool = False             # the app's route: strips and spelling only on bills where second_look() asks for them
    kind: str = "baseline"         # baseline | ablation | ours
    looks: str = ""                # what it costs, in words


def _cells(ln: Line, use: str) -> list:
    return [v.cells["batch"] for k, v in ln.views.items() if uses(k, use) and "batch" in v.cells]


def _codes(ln: Line, use: str) -> list[str]:
    return [x for x in (codes.batch(c.value) for c in _cells(ln, use)) if x]


def _exact(view: str):
    """The batch number as read is on the list, letter for letter."""
    def judge(ln, m, bill):
        got = _codes(ln, view)
        return any(c in m.reg.index for c in got), NEVER if got else ALWAYS
    return judge


_FOLD = str.maketrans("OILSB", "01158")


def _fold(code: str) -> str:
    """0/O, 1/I/L, 5/S and 8/B as one character each: the "did you mean" rule of an earlier tool for this list (github.com/pranshurastogi/Nazar)."""
    return code.translate(_FOLD)


def _lookalike(ln, m, bill):
    """The "did you mean" rule of an earlier tool, in which a person types the number: exact, or equal after folding four look-alike pairs. Blind to a
    missing or an added character, and to pairs it does not know, such as 2 and Z."""
    got = _codes(ln, "f")
    if not got:
        return False, ALWAYS
    if getattr(m, "folded", None) is None:
        m.folded = {_fold(c) for c in m.reg.codes}
    return any(c in m.reg.index for c in got) and len(set(got)) == 1, ALWAYS if any(_fold(c) in m.folded for c in got) else NEVER


def _abstains(ln, m, bill):
    """Patram's own abstention: blur tags, the 'unclear' list and null values go to a person."""
    cells = _cells(ln, "fd")
    got = _codes(ln, "fd")
    clear = bool(cells) and all(c.mark == "clear" for c in cells)
    return clear and any(c in m.reg.index for c in got), NEVER if got and clear else ALWAYS


UNKNOWN = Channel.sub              # where the server gave no probability, the simple rules assume the same chance of a wrong character as ours. Not 0: that would mean sure


def _confidence(ln, m, bill):
    """Token probability: the lowest one inside the batch number. The usual strong baseline."""
    got = _codes(ln, "f")
    if not got:
        return False, ALWAYS
    lp = [c.logprob for c in _cells(ln, "f") if c.logprob is not None]
    return any(c in m.reg.index for c in got), -min(lp, default=math.log(1 - UNKNOWN))


PART = (0.5, 4, 1)                 # a match of a part: what it costs in edits; how many characters the shorter of the two numbers must have; edits allowed inside it.
#                                    Chosen on the 260 invented tuning pages with plain OCR (scripts/compare.py --choose), not on the pages of any comparison


def part_edits(m, code: str) -> np.ndarray:
    """Edits between one number and a PART of the other, for every listed code: the listed number somewhere inside the reading ("OMELT77213" for T77213), or the reading
    somewhere inside the listed number ("900" for FJXCX900). What a developer adds who has seen that OCR takes a piece of the next cell with it."""
    if getattr(m, "parts", None) is None or len(m.parts) > 400:
        m.parts = {}
    if code not in m.parts:
        cols, lengths = m.reg.columns, m.reg.lengths
        L, n = cols.shape
        differs, at = [cols != IDX.get(ch, -9) for ch in code], np.arange(n)
        found = []
        for inside in ("the reading", "the listed number"):
            prev = np.repeat(np.arange(L + 1)[:, None], n, 1) if inside == "the reading" else np.zeros((L + 1, n), int)       # free ends: in the reading, or in the listed number
            best = prev[lengths, at]
            for i, x in enumerate(differs, 1):
                cur = np.empty_like(prev)
                cur[0] = 0 if inside == "the reading" else i
                step = np.minimum(prev[:-1] + x, prev[1:] + 1)
                for j in range(1, L + 1):
                    cur[j] = np.minimum(step[j - 1], cur[j - 1] + 1)
                prev = cur
                best = np.minimum(best, prev[lengths, at])
            found.append(best if inside == "the reading" else np.where(np.arange(L + 1)[:, None] <= lengths, prev, 99).min(0))
        m.parts[code] = np.minimum(*found)
    return m.parts[code]


def with_parts(m, code: str, part: tuple = PART) -> np.ndarray:
    """Edit distance to every listed code, where a match of a part may stand in for the whole."""
    cost, core, most = part
    d, s = m.edits(code).astype(float), part_edits(m, code)
    ok = (np.minimum(m.reg.lengths, len(code)) >= core) & (s <= most) & (d > 0)
    return np.where(ok, np.minimum(d, s + cost), d)


def _edits(view: str, with_expiry: bool, part: tuple | None = None):
    """What any competent developer writes first: allow one wrong character, or two when the expiry month agrees.
    The threshold moves this rule towards or away from caution: need = -(edits), one edit better when the expiry agrees. Lines at the same
    distance are ordered by the least certain token. Whole edits alone would be too coarse: one more edit costs about 5 eye checks per 100,
    so within a budget of 3 the rule could not move at all, and every other method would be compared with a crippled one.
    ``part``: a match of a part of the number counts as well, for the readings of plain OCR alone, as in our own rule. Patram reads cells and has no such slip."""
    def judge(ln, m, bill):
        got = _codes(ln, view)
        if not got:
            return False, ALWAYS
        if not len(m.reg):
            return False, NEVER
        d = np.min([m.edits(c) for c in got], axis=0).astype(float)
        if part:
            d = np.min([d, *(with_parts(m, c, part) for c in _codes(replace(ln, views={k: v for k, v in ln.views.items() if k[0] == "o"}), view))], axis=0)
        month = check.expiry(ln, view) if with_expiry else None
        if month:
            d = np.where((m.reg.expiries == month) & (d > 0), np.maximum(d - 1, 0.0), d)
        return any(c in m.reg.index for c in got) and len(set(got)) == 1, _unsure(ln, view) - float(d.min())
    return judge


def _unsure(ln: Line, view: str) -> float:
    """0 to just below 1: the chance that the least certain token of the batch number is wrong, as the reader itself sees it."""
    lp = check.least_certain(ln, view)
    given = [c.logprob for c in _cells(ln, view) if c.logprob is not None]
    if lp is None and view == "o":
        lp = min(given, default=None)
    if lp is None and given:                                      # two looks gave the same number
        return 0.0
    return UNKNOWN if lp is None else 0.999 * (1 - math.exp(min(0.0, lp)))


NEARER = {1: 2.5, 2: 0.9}          # what one or two edits to a listed batch add to the log odds of the least certain token


def doubt_near(p: float, edits: float) -> float:
    """The chance that the least certain token is wrong, in log odds, moved up when the number stands one or two edits from a listed one."""
    p = min(1 - 1e-5, max(1e-5, p))
    return math.log(p / (1 - p)) + NEARER.get(int(edits), 0.0)


def _near_or_unsure(view: str):
    """The strongest simple rule we know: a person looks when the number is within one edit of a listed batch of the same expiry month, OR when Patram was
    unsure of a token, and sooner so when a listed number is one or two edits away. An independent review of 25 December asked for the two together. The order by
    nearness was added the same day, because on other teams' recordings it stopped 43 of 47 wrong codes where the plain combination stopped 37.
    Over several looks: when no two of them agree, one is wrong, so the doubt is at least one half; the reading nearest to a listed number counts."""
    def judge(ln, m, bill):
        got = _codes(ln, view)
        if not got:
            return False, ALWAYS
        stop, near = _edits(view, True)(ln, m, bill)
        if math.floor(near) >= 0:
            return stop, NEAR_FIRST + near
        p = _unsure(ln, view)
        if len(got) > 1 and len(set(got)) == len(got):
            p = 0.5 + 0.5 * p
        return stop, doubt_near(p, min(m.edits(c).min() for c in got) if len(m.reg) else 99)
    return judge


# ---- stronger rivals that need no doubt model: spelling correction over the failed list, and record linkage --------------------
def _cost_table() -> np.ndarray:
    """Cost of reading one character for another: half an edit for a pair of look-alikes (our own table, the only knowledge of shapes used), else one.
    Row: the character read. Column: the listed one; the last column is for the padding."""
    t = np.ones((len(ALPHABET) + 1, len(ALPHABET) + 1), np.float32)
    for a in ALPHABET:
        t[IDX[a], IDX[a]] = 0.0
        for b in LOOKALIKE.get(a, ""):
            t[IDX[a], IDX[b]] = t[IDX[b], IDX[a]] = 0.5
    return t


_COST = _cost_table()


def weighted_edits(m, code: str) -> np.ndarray:
    """Confusion-weighted Levenshtein distance from one code to every listed code at once: what a spelling corrector over the list computes."""
    if getattr(m, "weighted", None) is None or len(m.weighted) > 400:
        m.weighted = {}
    if code not in m.weighted:
        cols, lengths = m.reg.columns, m.reg.lengths
        L, n = cols.shape
        prev = np.repeat(np.arange(L + 1, dtype=np.float32)[:, None], n, 1)
        cur = np.empty_like(prev)
        for i, ch in enumerate(code, 1):
            best = np.minimum(prev[:-1] + _COST[IDX.get(ch, len(ALPHABET))][cols], prev[1:] + 1)
            cur[0] = i
            for j in range(1, L + 1):
                cur[j] = np.minimum(best[j - 1], cur[j - 1] + 1)
            prev, cur = cur, prev
        m.weighted[code] = prev[lengths, np.arange(n)].astype(float)
    return m.weighted[code]


NEARER_W = ((0.0, 0.5, 1.0, 1.5, 2.0, 3.0), (3.5, 3.2, 2.5, 1.5, 0.9, 0.0))       # the same as NEARER, with half edits between


def _weighted(view: str, or_unsure: bool):
    """Lexicon correction with confusion weights: the weighted distance to the nearest listed batch, one edit nearer when the expiry month agrees.
    ``or_unsure``: as _near_or_unsure, the lines within one edit and the same month first, then by the doubt of the reader, moved up for nearness."""
    def judge(ln, m, bill):
        got = _codes(ln, view)
        if not got:
            return False, ALWAYS
        if not len(m.reg):
            return False, NEVER
        d = np.min([weighted_edits(m, c) for c in got], axis=0)
        near = float(d.min())
        month = check.expiry(ln, view)
        if month:
            d = np.where((m.reg.expiries == month) & (d > 0), np.maximum(d - 1, 0.0), d)
        stop = any(c in m.reg.index for c in got) and len(set(got)) == 1
        d = float(d.min())
        p = _unsure(ln, view)
        if not or_unsure:
            return stop, p - d
        if d <= 0:
            return stop, NEAR_FIRST + p - near
        if len(got) > 1 and len(set(got)) == len(got):
            p = 0.5 + 0.5 * p
        p = min(1 - 1e-5, max(1e-5, p))
        return stop, math.log(p / (1 - p)) + float(np.interp(near, *NEARER_W))
    return judge


# Fellegi and Sunter (1969): each line is compared with each listed entry, field by field, and the weight is log(m/u): how often this kind of agreement is seen
# between a true batch and its own reading, against how often between the reading and a listed batch taken at random.
LEVELS = 6      # batch number: same; one look-alike character; one other edit; two look-alikes; two edits; further
# (the least probability of the least certain token, how often each level was seen). m from 2,468 codes that the real Patram 1.5 read for other teams,
# the recordings that the curves of our own channel were fitted on (data/public_readings). No medicine bill is among them.
PUBLIC_M = ((0.9, (1297, 3, 1, 2, 0, 1)), (0.35, (743, 70, 45, 33, 27, 22)), (0.0, (35, 15, 25, 4, 29, 116)))


def levels(m, code: str) -> np.ndarray:
    """The level of agreement of one reading with every listed code."""
    e, w = m.edits(code), weighted_edits(m, code)
    return np.select([e == 0, (e == 1) & (w <= 0.5), e == 1, (e == 2) & (w <= 1.0), e == 2], [0, 1, 2, 3, 4], 5)


def fit_linkage(pairs: list[tuple[str, str, float]], bands: tuple = (0.9, 0.35, 0.0)) -> tuple:
    """m from (true code, read code, probability that the reader was right) of TUNING pages, as a table like PUBLIC_M."""
    from .channel import edit_distance, align
    counts = {b: [0] * LEVELS for b in bands}
    for true, read, p in pairs:
        e = edit_distance(true, read)
        alike = all(o == "=" or (o == "s" and _COST[IDX.get(x, 36), IDX.get(y, 36)] < 1) for o, x, y in align(true, read))
        counts[next(b for b in bands if p >= b)][0 if e == 0 else 1 if e == 1 and alike else 2 if e == 1 else 3 if e == 2 and alike else 4 if e == 2 else 5] += 1
    return tuple((b, tuple(counts[b])) for b in bands)


def _whole(m):
    """A matcher over the whole list: in a mock recall ``m`` holds the one mock entry, and how common an agreement is cannot be counted on one."""
    full = getattr(m, "full", None)
    if full is None:
        return m
    if getattr(full, "matcher", None) is None:
        full.matcher = Matcher(full, m.ch, m.policy)
    return full.matcher


def _linkage(view: str, table: tuple = PUBLIC_M):
    """Record linkage over batch number and expiry, with the certainty of the reader as the condition of m. u is counted for each reading on the list itself.
    The expiry weights are the ones our own matcher uses (Policy)."""
    def judge(ln, m, bill):
        got = _codes(ln, view)
        if not got:
            return False, ALWAYS
        if not len(m.reg):
            return False, NEVER
        p = 1 - _unsure(ln, view)
        if len(got) > 1 and len(set(got)) == len(got):
            p *= 0.5
        row = np.array(next(c for b, c in table if p >= b), float)
        logm = np.log((row + 0.5) / (row.sum() + LEVELS / 2))
        month, pol = check.expiry(ln, view), m.policy
        best, whole = -math.inf, _whole(m)
        for c in set(got):
            lv = levels(m, c)
            u = (np.bincount(levels(whole, c), minlength=LEVELS) + 0.5) / (len(whole.reg) + LEVELS / 2)
            w = (logm - np.log(u))[lv]
            if month:
                same = (m.reg.expiries == month)
                known = m.reg.expiries != ""
                w = w + np.where(known, np.where(same, math.log((1 - pol.expiry_misread) * pol.months), math.log(pol.expiry_misread)), 0.0)
            best = max(best, float(w.max()))
        return any(c in m.reg.index for c in got) and len(set(got)) == 1, best
    return judge


def _disagree(ln, m, bill):
    """Nothing but this: a person looks where Patram and plain OCR read different numbers, the least certain token first. Where they agree, or OCR has no
    number for the line, the token alone decides. It knows the list only when a reading is on it letter for letter."""
    patram, ocr = _codes(ln, "f"), _codes(ln, "o")
    if not patram:
        return False, ALWAYS
    same, hit = not ocr or set(ocr) == set(patram), any(c in m.reg.index for c in patram + ocr)
    return hit and same, ALWAYS if hit and not same else (0.0 if same else 1.0) + _unsure(ln, "f")


def _doubt(use: str, probabilities: bool = True):
    """Ours: does the doubt in this line reach a listed batch? ``use`` picks the looks, for the ablations. Without ``probabilities``: as if the server gave none."""
    def judge(ln, m, bill):
        if not probabilities:
            ln = replace(ln, views={k: replace(v, cells={n: replace(c, logprob=None, char_doubt=None, alternatives=None) for n, c in v.cells.items()}) if k[0] != "o" else v for k, v in ln.views.items()})
        d = check.line_decision(ln, m, use)
        if d.status == STOP or d.always:
            return d.status == STOP, LISTED if d.candidates else ALWAYS
        return False, max(NEVER, d.score)
    return judge


def queue(xs: list, first: float) -> list:
    """The order in which a person takes the lines when the time does not reach for all that must be seen: numbers on the list, then lines whose score is at least
    ``first``, then lines without a reading, then the rest. A budget of 1 look in 100 lines is smaller than the share of lines without a reading; without an order
    those lines would push out the ones that look most like a failed batch. ``xs``: trials or innocent lines. For equal eye checks only; no threshold uses it."""
    return [replace(x, need=ALWAYS + NEAR_FIRST + x.need) if first <= x.need < ALWAYS else x for x in xs]


FIRST = "fo"                       # what every bill gets: one look by Patram at the whole page, and the OCR witness
LOOK_AGAIN = -3.0                  # log odds of a listed batch at which a second look is spent. Fixed, not tuned: the app and the score table must agree


def unsure(bill: BillReading, first: str = FIRST) -> bool:
    """A second look is due whatever the list says: the bill does not prove that every line was read, a line has no batch number, or Patram was very unsure of one."""
    b = bill.only(first)
    return not b.lines or not complete.assess(b).proven or any(not check.readings(x, "f") or check.hardly_read(x, first) for x in b.lines)


def near(m: Matcher, bill: BillReading, first: str = FIRST) -> np.ndarray:
    """For every listed batch: does it come close to any line of this bill?"""
    best = np.full(len(m.reg), -np.inf)
    for x in bill.only(first).lines if len(m.reg) else []:
        best = np.maximum(best, m.scores(check.readings(x, first), check.expiry(x, first), x.best("product", first)))
    return best >= LOOK_AGAIN


def second_look(m: Matcher, bill: BillReading) -> bool:
    """Would the app spend strips and spelling on this bill? Only where they could change the answer. Two looks that disagree
    far from any listed batch cost nothing: both readings are kept as doubt."""
    return unsure(bill) or bool(near(m, bill).any())


METHODS = [
    Method("raw", "Patram, page as it arrived, exact match", "raw", _exact("raw"), looks="1 look"),
    Method("plain", "Patram, page straightened, exact match", "f", _exact("f"), looks="1 look"),
    Method("abstains", "Patram with its own abstention", "fd", _abstains, looks="1 look"),
    Method("confidence", "Patram + token confidence", "f", _confidence, looks="1 look"),
    Method("lookalike", "Patram + look-alike guard", "f", _lookalike, looks="1 look"),
    Method("near", "Patram + fuzzy match", "f", _edits("f", False), looks="1 look"),
    Method("near_expiry", "Patram + fuzzy match + expiry", "f", _edits("f", True), looks="1 look"),
    Method("near_or_unsure", "Patram + fuzzy match + expiry, or token confidence", "f", _near_or_unsure("f"), looks="1 look"),
    Method("weighted", "Patram + confusion-weighted edit distance + expiry", "f", _weighted("f", False), looks="1 look"),
    Method("weighted_or_unsure", "Patram + weighted edit distance + expiry, or token confidence", "f", _weighted("f", True), looks="1 look"),
    Method("linkage", "Patram + Fellegi-Sunter record linkage", "f", _linkage("f"), looks="1 look"),
    Method("disagree", "Patram and plain OCR differ, or token confidence", "fo", _disagree, looks="1 look + OCR"),
    Method("ocr", "Plain OCR + fuzzy match + expiry", "o", _edits("o", True), looks="no Patram"),
    Method("ocr_part", "Plain OCR + fuzzy match + expiry, a part of the number counts", "o", _edits("o", True, PART), looks="no Patram"),
    Method("doubt_page", "Doubt matching, page look only", "f", _doubt("f"), kind="ablation", looks="1 look"),
    Method("patram_only", "Aushank without the OCR witness", "fsp", _doubt("fsp"), True, kind="ablation", looks="page + strips"),
    Method("no_probabilities", "Aushank without token probabilities", "fspo", _doubt("fspo", False), True, kind="ablation", looks="all looks"),
    Method("edits_all", "All looks + fuzzy match + expiry", "fspo", _edits("fspo", True), True, kind="ablation", looks="all looks"),
    Method("part_all", "All looks + fuzzy match + expiry, a part of the OCR number counts", "fspo", _edits("fspo", True, PART), True, kind="ablation", looks="all looks"),
    Method("near_or_unsure_all", "All looks + fuzzy match + expiry, or doubt", "fspo", _near_or_unsure("fspo"), True, kind="ablation", looks="all looks"),
    Method("weighted_all", "All looks + weighted edit distance + expiry, or doubt", "fspo", _weighted("fspo", True), True, kind="ablation", looks="all looks"),
    Method("linkage_all", "All looks + Fellegi-Sunter record linkage", "fspo", _linkage("fspo"), True, kind="ablation", looks="all looks"),
    Method("aushank", "Aushank, every bill read twice", "fspo", _doubt("fspo"), True, kind="ours", looks="page + strips + OCR"),
    Method("lean", "Aushank, as the app runs it", "fspo", _doubt("fspo"), True, lean=True, kind="ours", looks="page + OCR, strips if needed"),
]
BY_NAME = {m.name: m for m in METHODS}


def lines_of(b: BillReading, method: Method) -> list[Line]:
    return [x for x in b.lines if any(uses(k, method.views) for k in x.views)]
