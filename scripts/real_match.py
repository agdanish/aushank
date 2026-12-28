#!/usr/bin/env python3
"""Every strong rival of our matching, on codes that the real Patram 1.5 read for other teams. No model call. Called by scripts/real_readings.py.

THE QUESTION. The 1,260 invoice, order, bill and patient numbers whose text and lowest token probability five teams published. Each true number is put on the
failed list in turn (a mock recall). Is a wrong reading of it stopped, or sent to a person?

WRITTEN DOWN BEFORE THE FIRST RUN (26 December 2026)
  * Rules are those of src/aushank/methods.py, called as evaluate.py calls them, and the logistic classifier of scripts/compare.py.
  * Everything that was learned on these recordings is learned again without the team it is used on (leave one team out): the five curves and the two shares of our
    channel, the m table of the record linkage, the two bonuses for nearness of the simple combined rules, the classifier.
    Not learned again, because it does not come from these recordings: look-alike table, series rates (official list), rates for unknown doubt.
  * Equal eye checks: evaluation.at_budget, every rule sends exactly 1, 2, 3, 5 or 10 of 100 codes to a person when the list is the untouched one. Main table: one
    threshold for all codes of a rule. Second table: the same share of every team's codes.
  * A document is one invented invoice: several damaged pictures of one invoice count as one. Tests: sign test over documents; interval from resampling teams, then
    documents inside them, with the threshold found again in every sample; and the count of teams for and against. With five teams a sign test over teams
    cannot fall below p = 0.0625, so it can never show anything on its own.
  * "Ours is better than a rule" is said only if, at 3 eye checks, the interval excludes 0 and the sign test over documents has p < 0.05. Otherwise: no difference shown.
"""
from __future__ import annotations

import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

import compare as cp                                                              # noqa: E402
import real_readings as rr                                                        # noqa: E402
from aushank import evaluation as ev, methods as mt, mock                         # noqa: E402
from aushank.channel import IDX, Channel                                          # noqa: E402
from aushank.match import Matcher, Policy                                         # noqa: E402
from aushank.registry import Failed, Registry                                     # noqa: E402
from aushank.schema import BillReading, Cell, Line, ReadLine                      # noqa: E402

CHECKS = ev.CHECKS
OURS = "ours"
LABEL = {"exact": "Exact match", "lookalike": "Four look-alike pairs as equal", "confidence": "Lowest token probability", "near": "Edit distance", "weighted": "Edit distance weighted by look-alikes",
         "near_or_unsure": "Edit distance, or lowest token probability", "weighted_or_unsure": "Weighted edit distance, or lowest token probability", "linkage": "Fellegi-Sunter record linkage",
         "classifier": "Logistic classifier", OURS: "Our doubt matching", "near_or_unsure_shipped": "Edit distance, or lowest token probability, as shipped", "linkage_shipped": "Record linkage, as shipped",
         "ours_shipped": "Our doubt matching, as shipped", "linkage_plus": "Record linkage with our allowance for another text"}
LATER = ("linkage_plus",)                                                         # added after the first run, to see where our advantage comes from. Not part of the rule above
CUT_OFF = {("Adda2003/patram-shield", "gst_055_skew"), ("Adda2003/patram-shield", "gst_057_skew")}      # the edge of the picture runs through the number (looked at on 26 December)
SEEN = ("near_or_unsure_shipped", "linkage_shipped", "ours_shipped")               # learned on all teams, the one under test included


def sheet(r: dict) -> str:
    """The invented document behind a picture. One team rendered each of its invoices several times: inv014_clean, inv014_blur."""
    m = re.match(r"inv\d+(?=_)", r["d"])
    return rr.team(r) + "/" + (m.group() if m else r["d"])


def usable(rows: list[dict]) -> list[dict]:
    return [r for r in rows if r.get("g") and "lp" in r and set(r["t"] + r["g"]) <= set(IDX)]


def line(r: dict, view: str = "f") -> Line:
    cells = {"batch": Cell(r["g"], logprob=r["lp"], char_doubt=r.get("p"))}
    return Line(0, {view: ReadLine(cells, view)})


# ---- learning, always without the team under test --------------------------------------------------------------------------
def refit_channel(rows: list[dict]) -> Channel:
    """All that scripts/real_readings.py measured for Channel, on these rows only: five curves' constants and the two shares for lost and added characters."""
    ops = Counter(o[0] for r in rows if r["slip"] for o in r["ops"] if o[0] != "=")
    ch = rr.fitted(rows)
    return Channel(doubt_from=ch.doubt_from, doubt_slope=ch.doubt_slope, another_from=ch.another_from, another_slope=ch.another_slope, slip_from=ch.slip_from, slip_slope=ch.slip_slope,
                   drop_share=ops["d"] / ops.total(), extra_share=ops["i"] / ops.total())


def refit_linkage(rows: list[dict], bands=(0.9, 0.35, 0.0)) -> tuple:
    """mt.PUBLIC_M again, from the steps between the true code and the reading (tax numbers are published as steps only)."""
    n = {b: [0] * mt.LEVELS for b in bands}
    for r in rows:
        if "lp" not in r:
            continue
        e = r["edits"]
        same = all(o[0] == "=" or (o[0] == "s" and mt._COST[IDX.get(o[1], 36), IDX.get(o[2], 36)] < 1) for o in r["ops"])
        n[next(b for b in bands if math.exp(r["lp"]) >= b)][0 if e == 0 else 1 if e == 1 and same else 2 if e == 1 else 3 if e == 2 and same else 4 if e == 2 else 5] += 1
    return tuple((b, tuple(n[b])) for b in bands)


def refit_nearer(near_idle: np.ndarray, near_own: np.ndarray, p: np.ndarray, wrong: np.ndarray) -> tuple[float, float]:
    """The two bonuses of mt.NEARER: of a grid, the pair that misses fewest wrong readings of the other teams, summed over the five budgets. Ties: the middle one."""
    logit = np.log(np.clip(p, 1e-5, 1 - 1e-5) / (1 - np.clip(p, 1e-5, 1 - 1e-5)))
    best = []
    for one in np.arange(0, 6.1, 0.5):
        for two in np.arange(0, one + 0.1, 0.5):
            add = lambda d: np.where(d == 1, one, np.where(d == 2, two, 0.0))         # noqa: E731
            idle, own = logit + add(near_idle), logit + add(near_own)
            idle, own = np.where(near_idle <= 0, 1e6, idle), np.where(near_own <= 0, 1e6, np.maximum(own, idle))
            best.append((sum(missed(idle, own, c)[wrong].sum() for c in CHECKS), one, two))
    least = min(b[0] for b in best)
    tie = [b for b in best if b[0] <= least + 1e-9]
    return tie[len(tie) // 2][1:]


def train_classifier(rows: list[dict], reg: Registry, ch: Channel, policy: Policy) -> np.ndarray:
    """scripts/compare.py, unchanged: these codes are handed over as pages with one line. Product and amount only tell it that both lines are the same row."""
    class Doc:
        def __init__(self, r):
            self.truth, self.doc_id = {"doc_id": r["d"], "lines": [{"batch": r["t"], "product": "SAME ROW", "amount": "1.00"}]}, r["d"]
    got = []
    for r in rows:
        x = line(r, "o")
        x.views["o"].cells.update(product=Cell("SAME ROW"), amount=Cell("1.00"))
        got.append(BillReading(r["d"], [x]))
    return cp.fit_classifier([Doc(r) for r in rows], got, reg, ch, policy)


def linkage_plus(table: tuple):
    """Record linkage as a log odds over the whole list, and then the chance that the answer is another text altogether, as in our own rule."""
    plain = mt._linkage("f", table)

    def judge(ln, m, bill):
        stop, w = plain(ln, m, bill)
        return stop, m.ch.allow_for(w - math.log(m.size), m.ch.another(ln.views["f"].cells["batch"].logprob))
    return judge


# ---- scores ------------------------------------------------------------------------------------------------------------------
def missed(idle: np.ndarray, own: np.ndarray, checks: float) -> np.ndarray:
    """evaluation.at_budget on arrays: the chance that a code is missed when exactly ``checks`` per 100 innocent codes go to a person."""
    v = np.sort(idle[idle > mt.NEVER])[::-1]
    k = checks / 100 * len(idle)
    if k >= len(v):
        return np.where(own <= mt.NEVER, 1.0, 0.0)
    tau = v[int(k)]
    share = (k - (v > tau).sum()) / (v == tau).sum()
    return np.where((own < tau) | (own <= mt.NEVER), 1.0, np.where(own == tau, 1.0 - share, 0.0))


def score(rows: list[dict], one: list[dict], reg: Registry) -> tuple[list[dict], dict, dict]:
    """(codes, rule -> (need against the untouched list, need when the own number is on it), what was learned in each fold).
    A code that is on the list by chance is left out. A stop counts as the highest need: a confirmed hit is seen first."""
    some = [r for r in usable(rows) if r["t"] not in reg.index]
    who, policy = np.array([rr.team(r) for r in some]), Policy()
    plain = Matcher(reg, Channel(), policy)
    wrong = np.array([r["edits"] > 0 for r in some])
    lows = 1 - np.exp(np.array([r["lp"] for r in some]))
    far = np.array([plain.edits(r["g"]).min() for r in some])
    own_far = np.array([rr.edit_distance(r["t"], r["g"]) for r in some])
    need, folds = defaultdict(lambda: np.zeros((len(some), 2))), {}
    shipped = (dict(mt.NEARER), mt.NEARER_W)
    for x in sorted(set(who)):
        rest = [r for r in one if rr.team(r) != x]
        ch, table = refit_channel(rest), refit_linkage(rest)
        a, b = refit_nearer(far[who != x], np.minimum(own_far, far)[who != x], lows[who != x], wrong[who != x])
        beta = train_classifier([r for r, w in zip(some, who) if w != x], reg, ch, policy)
        folds[x] = {"channel": {k: round(getattr(ch, k), 3) for k in ("doubt_from", "doubt_slope", "another_from", "another_slope", "slip_from", "slip_slope", "drop_share", "extra_share")},
                    "linkage_m": table, "bonus_for_one_and_two_edits": [float(a), float(b)], "wrong_codes_to_learn_from": int((wrong & (who != x)).sum())}
        fitted = [("exact", mt._exact("f"), ch, "f"), ("lookalike", mt._lookalike, ch, "f"), ("confidence", mt._confidence, ch, "f"), ("near", mt._edits("f", False), ch, "f"), ("weighted", mt._weighted("f", False), ch, "f"),
                  ("near_or_unsure", mt._near_or_unsure("f"), ch, "f"), ("weighted_or_unsure", mt._weighted("f", True), ch, "f"), ("linkage", mt._linkage("f", table), ch, "f"), ("classifier", cp.classifier(beta), ch, "o"), (OURS, mt._doubt("f"), ch, "f"), ("linkage_plus", linkage_plus(table), ch, "f")]
        old = [("near_or_unsure_shipped", mt._near_or_unsure("f"), Channel(), "f"), ("linkage_shipped", mt._linkage("f"), Channel(), "f"), ("ours_shipped", mt._doubt("f"), Channel(), "f")]
        for methods, bonus in ((fitted, ({1: a, 2: b}, (mt.NEARER_W[0], (a + 1, a + 0.7, a, (a + b) / 2, b, 0.0)))), (old, shipped)):
            mt.NEARER, mt.NEARER_W = bonus
            real = {id(c): Matcher(reg, c, policy) for _, _, c, _ in methods}
            for k in np.flatnonzero(who == x):
                r = some[k]
                mine = {i: mock._matcher([Failed("", r["t"])], reg, m.ch, policy) for i, m in real.items()}
                for name, judge, c, view in methods:
                    ln, bill = line(r, view), None
                    v = [mt.ALWAYS if stop else n for stop, n in (judge(ln, m[id(c)], bill) for m in (real, mine))]
                    need[name][k] = v[0], max(v)                    # the real list is still there when one number is added to it
            mt.NEARER, mt.NEARER_W = shipped
    return some, dict(need), folds


# ---- tests -------------------------------------------------------------------------------------------------------------------
def tests(some: list[dict], need: dict, draws: int = 2000, seed: int = 26) -> dict:
    who, doc, wrong = np.array([rr.team(r) for r in some]), np.array([sheet(r) for r in some]), np.array([r["edits"] > 0 for r in some])
    teams = sorted(set(who))
    lost = {n: {c: missed(v[:, 0], v[:, 1], c) for c in CHECKS} for n, v in need.items()}
    inside = {n: {c: np.zeros(len(some)) for c in CHECKS} for n in need}
    for n, v in need.items():
        for c in CHECKS:
            for t in teams:
                inside[n][c][who == t] = missed(v[who == t, 0], v[who == t, 1], c)
    members = {t: [np.flatnonzero(doc == d) for d in sorted(set(doc[who == t]))] for t in teams}
    rng, boot = np.random.default_rng(seed), {n: {c: [] for c in CHECKS} for n in need}
    for _ in range(draws):
        pick = np.concatenate([members[t][i] for t in rng.choice(teams, len(teams)) for i in rng.integers(0, len(members[t]), len(members[t]))])
        w = wrong[pick]
        for n, v in need.items():
            for c in CHECKS:
                boot[n][c].append(float(missed(v[pick, 0], v[pick, 1], c)[w].mean()) if w.any() else np.nan)
    out, at = {}, {d: i for i, d in enumerate(sorted(set(doc)))}
    where = np.array([at[d] for d in doc])
    for n in need:
        r = {"label": LABEL[n], "learned_without_the_team": n not in SEEN, "added_after_the_first_run": n in LATER,
             "wrong_readings_caught": {str(c): round(float((1 - lost[n][c])[wrong].sum()), 1) for c in CHECKS},
             "wrong_readings_caught_same_share_of_every_team": {str(c): round(float((1 - inside[n][c])[wrong].sum()), 1) for c in CHECKS},
             "caught_at_3_by_team": {t: round(float((1 - lost[n][3])[wrong & (who == t)].sum()), 1) for t in teams}}
        if n != OURS:
            r["ours_minus_this"] = {}
            for c in CHECKS:
                a, b = (np.bincount(where[wrong], weights=lost[x][c][wrong], minlength=len(at)) for x in (OURS, n))
                better, worse = int((a < b - 0.5 + 1e-9).sum()), int((a > b + 0.5 - 1e-9).sum())
                d = np.array(boot[OURS][c]) - np.array(boot[n][c])
                p = float(stats.binomtest(better, better + worse).pvalue) if better + worse else 1.0
                by = [float((lost[OURS][c] - lost[n][c])[wrong & (who == t)].sum()) for t in teams]
                low, high = (round(100 * float(np.nanquantile(d, q)), 1) for q in (0.025, 0.975))
                r["ours_minus_this"][str(c)] = {"missed_of_100_wrong_readings": round(100 * float((lost[OURS][c] - lost[n][c])[wrong].mean()), 1), "low": low, "high": high, "documents_better": better, "documents_worse": worse, "p": round(p, 4),
                                                "teams_better": sum(x <= -0.5 for x in by), "teams_worse": sum(x >= 0.5 for x in by),
                                                "verdict": "ours misses fewer" if high < 0 and p < 0.05 else "ours misses more" if low > 0 and p < 0.05 else "no difference shown"}
        out[n] = r
    return out


def without(some: list[dict], need: dict, keep: np.ndarray) -> dict:
    """The same count on fewer codes, thresholds found again: does the result hang on them?"""
    wrong = np.array([r["edits"] > 0 for r in some])[keep]
    return {"codes": int(keep.sum()), "wrong": int(wrong.sum()), "wrong_readings_caught": {n: {str(c): round(float((1 - missed(v[keep, 0], v[keep, 1], c))[wrong].sum()), 1) for c in CHECKS} for n, v in need.items()}}


def run(rows: list[dict], reg: Registry, draws: int = 2000) -> dict:
    one = rr.first(rows)
    some, need, folds = score(one, one, reg)
    wrong = Counter(rr.team(r) for r in some if r["edits"])
    big = wrong.most_common(1)[0][0]
    fewer = {f"without {big}, which gave most of the errors": without(some, need, np.array([rr.team(r) != big for r in some])),
             "without the two numbers that the edge of the picture cuts off": without(some, need, np.array([(rr.team(r), r["d"]) not in CUT_OFF for r in some]))}
    return {"what": "each true number put on the failed list in turn; rules learned without the team they are used on; equal eye checks per 100 codes", "codes": len(some), "wrong": sum(wrong.values()), "documents": len({sheet(r) for r in some}),
            "documents_with_a_wrong_reading": len({sheet(r) for r in some if r["edits"]}), "wrong_by_team": dict(wrong), "folds": folds, "rules": tests(some, need, draws), "fewer_codes": fewer}


if __name__ == "__main__":
    import json
    res = run(rr.corrected(), Registry.held(ROOT), int(sys.argv[1]) if len(sys.argv) > 1 else 2000)
    print(json.dumps(res["folds"], indent=0))
    print({k: v for k, v in res.items() if k not in ("folds", "rules")})
    for n, v in res["rules"].items():
        print(f"{v['label']:58s}", list(v["wrong_readings_caught"].values()), list(v["wrong_readings_caught_same_share_of_every_team"].values()), v["caught_at_3_by_team"].values(), v.get("ours_minus_this", {}).get("3"))
    for k, v in res["fewer_codes"].items():
        print(k, v["codes"], v["wrong"], {n: list(x.values()) for n, x in v["wrong_readings_caught"].items()})
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(res))
