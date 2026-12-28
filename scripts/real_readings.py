#!/usr/bin/env python3
"""How the real Patram 1.5 misreads printed codes, and which matching rule survives it. No model call, about ten minutes.

  python scripts/real_readings.py            writes results/public_readings.json and prints the tables

WHAT THE DATA IS. 9,367 readings of 5,025 letter-and-digit codes by the real Patram 1.5, right and wrong alike, that other entrants recorded and
published under open licences by 25 December 2026 (data/public_readings/README.md names each of them). We did not choose by result.
WHAT IT IS NOT. Not our runs, not medicine bills, not batch numbers. The pages are invented invoices and hospital bills. So the tables
say how Patram slips and how the rules behave under such slips. They do not say how well Aushank works on a bill: evaluate.py does.

Tables: 1 mistakes by kind of code; 2 does the probability of a token show that it is wrong; 3 does asking again help; 4 a direct count: each
code that was read is put on the government list, which rule stops at a wrong reading and how often does it stop for nothing; 5 a calculation:
whole recorded readings are moved onto real batch numbers from that list; 6 (scripts/real_match.py) every strong rival at equal eye checks, learned
without the team it is used on; 7 (scripts/real_silent.py) where Patram is silently wrong and what warns of it. Curves and thresholds always come from other teams than the codes
they are used on.
"""
from __future__ import annotations

import argparse
import gzip
import json
import math
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from scipy.stats import rankdata

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aushank.channel import IDX, LOOKALIKE, Channel, Reading, edit_distance      # noqa: E402
from aushank.match import Matcher, Policy                                                        # noqa: E402
from aushank.methods import doubt_near                                                        # noqa: E402
from aushank.methods import _fold                                                                 # noqa: E402
from aushank.registry import Failed, Registry                                                            # noqa: E402

FILE = ROOT / "data/public_readings/codes.jsonl.gz"
FIXED = ROOT / "data/public_readings/satyapan_probabilities.jsonl.gz"            # scripts/real_repair.py
ALIKE = np.array([[a == b or b in LOOKALIKE.get(a, "") or a in LOOKALIKE.get(b, "") for b in IDX] for a in IDX])        # every pair in our own table of look-alikes
RULES = ("exact match", "four look-alike pairs as equal", "every look-alike pair as equal", "up to 1 edit", "up to 2 edits")


def team(r: dict) -> str:
    return r["s"].split(" (")[0]


def alike(a: str, b: str) -> bool:
    return len(a) == len(b) and all(x == y or (x in IDX and y in IDX and ALIKE[IDX[x], IDX[y]]) for x, y in zip(a, b))


def alike_list(code: str, reg: Registry) -> np.ndarray:
    hit = reg.lengths == len(code)
    for k, c in enumerate(code[: len(reg.columns)]):
        hit = hit & (ALIKE[IDX[c], reg.columns[k]] if c in IDX else False)
    return hit


def at_most(idle: np.ndarray, share: float) -> float:
    """The lowest threshold at which no more than this share of the codes is stopped for nothing."""
    v = np.sort(np.asarray(idle, float))[::-1]
    k = int(share * len(v))
    return float(v[k]) + 1e-9 if k < len(v) else -np.inf


def load() -> list[dict]:
    """First answers only: one per page, field and question. ``d``: number of edits; a slip has few, more means that another text was given."""
    with gzip.open(FILE, "rt", encoding="utf-8") as f:
        rows = [json.loads(x) for x in f]
    for r in rows:
        r["edits"] = None if r["ops"] is None else sum(o[0] != "=" for o in r["ops"])
        r["slip"] = bool(r["edits"]) and r["edits"] <= max(3, 0.34 * r["n"])
    return rows


def corrected() -> list[dict]:
    """load(), with the probabilities of 81 pages put right: there the lowest one of the whole reply stood beside every code. Every table is made from these.
    The constants in Channel were fitted before the mistake was found, on load()."""
    with gzip.open(FIXED, "rt", encoding="utf-8") as f:
        right = {(x["d"], x["f"]): x for x in map(json.loads, f)}
    rows = load()
    for r in rows:
        x = right.get((r["d"], r["f"])) if r["s"] == "priyansh-narang2308/satyapan" and r["q"] == "kv_schema" and "p" not in r else None
        if x:
            r.update(p=x["p"], lp=x["lp"])
        elif r["s"] == "priyansh-narang2308/satyapan" and r["q"] == "kv_schema" and "p" not in r:
            r.pop("lp", None)
    return rows


def first(rows: list[dict]) -> list[dict]:
    seen: dict = {}
    for r in rows:
        if r["ops"] is not None:
            seen.setdefault((r["s"], r["d"], r["f"]), r)
    return list(seen.values())


def auc(low: list[float], high: list[float]) -> float | None:
    """Chance that a wrong one carries more doubt than a right one."""
    if len(low) < 5 or len(high) < 5:
        return None
    r = rankdata(np.concatenate([high, low]))
    return round(float((r[: len(high)].sum() - len(high) * (len(high) + 1) / 2) / (len(low) * len(high))), 3)


def slips(rows: list[dict]) -> dict:
    out = {}
    for name, some in (("GSTIN", [r for r in rows if r["k"] == "gstin"]), ("all other codes", [r for r in rows if r["k"] != "gstin"])):
        s = [r for r in some if r["slip"]]
        pure = sum(all(o[0] in "=s" for o in r["ops"]) for r in s)
        folded, wide = (sum(all(o[0] == "=" or (o[0] == "s" and same(o[1], o[2])) for o in r["ops"]) for r in s) for same in (lambda a, b: _fold(a) == _fold(b), alike))
        out[name] = {"readings": len(some), "wrong": sum(r["edits"] > 0 for r in some), "slips": len(s), "another_text": sum(r["edits"] > 0 and not r["slip"] for r in some),
                     "slips_with_a_missing_or_added_character": len(s) - pure, "slips_within_four_look_alike_pairs": folded, "slips_within_every_look_alike_pair": wide,
                     "slips_per_100_characters": round(100 * sum(r["edits"] for r in s) / max(1, sum(r["n"] for r in some)), 2),
                     "swaps": Counter(f"{o[1]} read as {o[2]}" for r in s for o in r["ops"] if o[0] == "s").most_common(12)}
    return out


def flat(rows: list[dict]) -> list[tuple[float, bool]]:
    """(doubt of the token, is the character wrong or beside a lost one) for every character that was read."""
    out = []
    for r in rows:
        if "p" not in r or (r["edits"] and not r["slip"]):
            continue
        bad, i = [False] * len(r["p"]), 0
        for o in r["ops"]:
            if o[0] == "=":
                i += o[1]
            elif o[0] in "si":
                bad[i] = True
                i += 1
            else:
                for j in (i - 1, i):
                    if 0 <= j < len(bad):
                        bad[j] = True
        out += zip(r["p"], bad)
    return out


def curve(pts: list[tuple[float, bool]]) -> tuple[float, float]:
    """Token doubt -> chance that the character is wrong, logistic in log odds. These are Channel.doubt_from and doubt_slope.
    With the least certain token of every code and "this is another text": Channel.another_from and another_slope."""
    d = np.clip([p for p, _ in pts], 1e-5, 1 - 1e-5)
    A, y, w = np.stack([np.ones(len(d)), np.log(d / (1 - d))], 1), np.array([float(b) for _, b in pts]), np.zeros(2)
    for _ in range(40):
        p = 1 / (1 + np.exp(-A @ w))
        w += np.linalg.solve((A * (p * (1 - p))[:, None]).T @ A + 1e-6 * np.eye(2), A.T @ (y - p))
    return float(w[0]), float(w[1])


def whole(rows: list[dict]) -> list[tuple[float, bool]]:
    """(doubt of the least certain token, is the answer another text altogether) for every code."""
    return [(1 - math.exp(r["lp"]), r["edits"] > 0 and not r["slip"]) for r in rows if "lp" in r]


def total(rows: list[dict], ch: Channel) -> list[tuple[float, bool]]:
    """(chance of a slip as the characters give it one by one, was there a slip) for every code whose tokens are known. For Channel.slip_from and slip_slope."""
    some = [r for r in rows if "p" in r and not (r["edits"] and not r["slip"])]
    return [(1 / (1 + math.exp(-ch.slipped(Reading("0" * len(r["p"]), r["p"]))[0])), r["slip"]) for r in some]


def fitted(rows: list[dict]) -> Channel:
    (a, b), (c, d) = curve(flat(rows)), curve(whole(rows))
    e, f = curve(total(rows, Channel(doubt_from=a, doubt_slope=b, slip_from=0.0, slip_slope=1.0)))
    return Channel(doubt_from=a, doubt_slope=b, another_from=c, another_slope=d, slip_from=e, slip_slope=f)


def doubt(rows: list[dict]) -> dict:
    pts, seen = flat(rows), {}
    for name, some in (("GSTIN", [r for r in rows if r["k"] == "gstin"]), ("all other codes", [r for r in rows if r["k"] != "gstin"])):
        x = [r for r in some if "lp" in r]
        seen[name] = {"right": sum(not r["edits"] for r in x), "wrong": sum(r["edits"] > 0 for r in x), "auc": auc([1 - math.exp(r["lp"]) for r in x if not r["edits"]], [1 - math.exp(r["lp"]) for r in x if r["edits"]])}
    (a, b), (c, d) = curve(pts), curve(whole(rows))
    some, inside = whole(rows), []
    for r in rows:                                                    # does the doubt also point at the right place inside a wrong code?
        q = flat([r]) if r["slip"] and "p" in r else []
        sure, not_sure = [p for p, w in q if not w], [p for p, w in q if w]
        if sure and not_sure:
            inside.append(np.mean([(x > y) + 0.5 * (x == y) for x in not_sure for y in sure]))
    cut = [0, 0.001, 0.01, 0.1, 0.35, 0.5, 1.01]
    bins = [{"from": lo, "to": min(hi, 1), "characters": len(x), "wrong_percent": round(100 * sum(x) / len(x), 1)} for lo, hi in zip(cut, cut[1:]) if (x := [w for p, w in pts if lo <= p < hi])]
    return {"least certain token, whole code": seen, "characters": len(pts), "auc_per_character": auc([p for p, w in pts if not w], [p for p, w in pts if w]), "auc_inside_a_wrong_code": round(float(np.mean(inside)), 2), "wrong_codes_looked_into": len(inside), "by_doubt": bins, "curve": [round(a, 2), round(b, 2)],
            "another_text": {"codes": len(some), "another_text": sum(w for _, w in some), "with_a_token_below_0.35": sum(w and p > 0.65 for p, w in some), "right_with_a_token_below_0.35_percent": round(100 * float(np.mean([math.exp(r["lp"]) < 0.35 for r in rows if "lp" in r and not r["edits"]])), 1),
                             "curve": [round(c, 2), round(d, 2)]}}


def again(rows: list[dict]) -> list[dict]:
    """Two questions about the same field of the same page: when the first answer is wrong, what about the other?"""
    by = defaultdict(dict)
    for r in rows:
        if r["ops"] is not None:
            by[r["s"], r["d"], r["f"]].setdefault(r["q"], r)
    n = defaultdict(lambda: [0, 0, 0])
    for (s, _, _), qs in by.items():
        x = list(qs.values())
        for i, a in enumerate(x):
            for j, b in enumerate(x):
                if i != j and a["edits"]:
                    n[s][0] += 1
                    n[s][1] += b["edits"] > 0
                    n[s][2] += a["ops"] == b["ops"]
    return [{"source": s, "wrong_answers_asked_again": k, "still_wrong_percent": round(100 * w / k), "same_slip_percent": round(100 * same / k)} for s, (k, w, same) in sorted(n.items()) if k >= 10]


def enlarged(rows: list[dict]) -> dict:
    """The whole page against an enlarged crop of it, both read by the same model. One team recorded this pair (Pramaan, full and top)."""
    by = defaultdict(dict)
    for r in rows:
        if r["s"] == "Avi36005/Pramaan" and r["ops"] is not None:
            by[r["d"], r["f"]].setdefault(r["q"], r)
    x = [(v["full"], v["top"]) for v in by.values() if "full" in v and "top" in v]
    return {"codes": len(x), "page_wrong": sum(p["edits"] > 0 for p, _ in x), "crop_wrong": sum(q["edits"] > 0 for _, q in x), "both_wrong": sum(p["edits"] > 0 and q["edits"] > 0 for p, q in x),
            "same_slip_in_both": sum(p["edits"] > 0 and p["ops"] == q["ops"] for p, q in x)}


def second_look(rows: list[dict], p: float = 0.7) -> dict:
    """Reader.spell_logprob: a batch number whose least certain token is below ``p`` is looked at again. What would that catch, and what does it cost?"""
    x = [r for r in rows if "lp" in r]
    return {"below": p, **{name: {"wrong_codes_caught_percent": round(100 * float(np.mean([math.exp(r["lp"]) < p for r in some if r["edits"]]))), "right_codes_asked_again_percent": round(100 * float(np.mean([math.exp(r["lp"]) < p for r in some if not r["edits"]])))}
                           for name, some in (("GSTIN", [r for r in x if r["k"] == "gstin"]), ("all other codes", [r for r in x if r["k"] != "gstin"]))}}


def alone(code: str, m: Matcher) -> Matcher:
    """The rule of the app with this one number on the list, scored as if it stood on the real one (as aushank.mock does)."""
    small = Registry([Failed("", code)])
    small.background = m.reg.background
    out = Matcher(small, m.ch, m.policy)
    out.size = m.size
    return out


def direct(rows: list[dict], reg: Registry) -> dict:
    """No calculation of slips: every code that has a text and a probability, as Patram read it. It is put on the real list. Does a rule stop at the reading? And how
    many of these readings does the rule stop when the code is not on the list? The doubt curve and the threshold for a team's codes come from the other teams."""
    some = [r for r in rows if r.get("g") and "lp" in r and set(r["t"] + r["g"]) <= set(IDX)]
    teams, wrong = sorted({team(r) for r in some}), np.array([r["edits"] > 0 for r in some])
    who, conf, plain = np.array([team(r) for r in some]), np.array([-r["lp"] for r in some]), Matcher(reg, Channel(), Policy())
    folded, far, near = {_fold(c) for c in reg.codes}, np.array([plain.edits(r["g"]).min() for r in some]), np.array([edit_distance(r["t"], r["g"]) for r in some])
    score, own, maybe = np.zeros(len(some)), np.zeros(len(some)), np.zeros(len(some))
    for x in teams:
        m = Matcher(reg, fitted([r for r in rows if team(r) != x]), Policy())
        for k in np.flatnonzero(who == x):
            r = some[k]
            got = Reading(r["g"], r.get("p"))
            score[k] = m.scores([got]).max()
            own[k] = alone(r["t"], m).scores([got])[0]
            maybe[k] = m.ch.another(r["lp"])
    listed = far == 0
    out = {"exact match": (listed, near == 0), "four look-alike pairs as equal": (np.array([_fold(r["g"]) in folded for r in some]), np.array([_fold(r["g"]) == _fold(r["t"]) for r in some])),
           "every look-alike pair as equal": (np.array([alike_list(r["g"], reg).any() for r in some]), np.array([alike(r["g"], r["t"]) for r in some])),
           "up to 1 edit": (far <= 1, near <= 1), "up to 2 edits": (far <= 2, near <= 2)}

    allowed = np.vectorize(Channel.allow_for)
    simple = np.array([[doubt_near(1 - math.exp(r["lp"]), e) for e in (a, b)] for r, a, b in zip(some, far, near)])
    for name, idle, hit, budget in (("token confidence, tuned for 3 stops in 100", conf, conf, 0.03),
                                    ("up to 1 edit or token confidence, tuned for 3 stops in 100", np.where(far <= 1, np.inf, conf), np.where(near <= 1, np.inf, conf), 0.03),
                                    ("token confidence, near numbers first, tuned for 1 stop in 100", simple[:, 0], simple.max(1), 0.01), ("token confidence, near numbers first, tuned for 3 stops in 100", simple[:, 0], simple.max(1), 0.03), ("ours, without allowing for another text, tuned for 3 stops in 100", score, own, 0.03),
                                    ("ours, tuned for 1 stop in 100", allowed(score, maybe), allowed(own, maybe), 0.01), ("ours, tuned for 3 stops in 100", allowed(score, maybe), allowed(own, maybe), 0.03)):
        t = np.zeros(len(some))
        for x in teams:                                                  # each team's threshold from the other teams
            t[who == x] = at_most(np.where(listed, np.inf, idle)[who != x], budget)
        out[name] = (listed | (idle >= t), (near == 0) | (hit >= t))
    teams_of = {k: {x: int(((off | on) & wrong & (who == x)).sum()) for x in teams} for k, (off, on) in out.items()}
    return {"codes": len(some), "wrong": int(wrong.sum()), "another_text": int(sum(r["edits"] > 0 and not r["slip"] for r in some)), "teams": len(teams), "wrong_by_team": {x: int((wrong & (who == x)).sum()) for x in teams},
            "most_wrong_codes_from_one_team": max(Counter(who[wrong]).values()), "median_length": float(np.median([len(r["t"]) for r in some])),
            "rules": {k: {"wrong_codes_stopped": int(((off | on) & wrong).sum()), "stopped_for_nothing_per_100": round(100 * float(off.mean()), 1), "by_team": teams_of[k]} for k, (off, on) in out.items()}}


def moved(rows: list[dict], reg: Registry, gstin: bool, n: int, seed: int = 11, others: list[str] | None = None) -> dict:
    """Whole recorded readings, right or wrong, with their own probabilities, are moved onto real batch numbers: a reading with two slips stays one with two slips.
    Readings come from one half of the teams, our doubt curve from the other half, then the other way round.

    An innocent line is the same reading with the batch off the list. Either only this entry is off, as for a maker whose other batches have failed: numbers in
    sequence stand close to each other. Or every entry of its maker is off, as for a maker without a failed batch. Shops hold both kinds."""
    use, rng = [r for r in rows if "p" in r and (r["k"] == "gstin") == gstin], random.Random(seed)
    others = others or sorted({c for c in Registry.held(ROOT, True).codes if len(c) >= 4} - set(reg.codes))       # another text: a number of the older list that is not on this one
    teams, pool = sorted({team(r) for r in use}), sorted({c for c in reg.codes if len(c) >= 4})
    makers = np.array(["".join(ch for ch in (r.maker or r.product).lower() if ch.isalpha())[:9] for r in reg.rows])
    where, foldl = defaultdict(list), np.array([_fold(c) for c in reg.codes])
    for i, c in enumerate(reg.codes):
        where[c].append(i)
    import real_match as rm                                              # the strong rivals; imported here because it imports this file
    LEARNED = ("weighted edits, or token confidence", "record linkage", "classifier")
    short = [r for r in rm.usable(rows) if r["t"] not in reg.index]
    seen, wrong, another = defaultdict(list), 0, 0                      # rule -> (score with the batch listed, without this entry, without its maker)
    for half in (0, 1):
        mine, other = [r for r in use if team(r) in teams[half::2]], [r for r in rows if team(r) not in teams[half::2]]
        swaps = defaultdict(Counter)
        for r in mine:
            for o in r["ops"]:
                if o[0] == "s":
                    swaps[o[1]][o[2]] += 1
        pts = flat(mine)
        good, poor = [p for p, w in pts if not w], [p for p, w in pts if w]
        ms = {"ours, without probabilities": (Matcher(reg, Channel(), Policy()), False), "ours": (Matcher(reg, fitted(other), Policy()), True)}

        table, theirs = rm.refit_linkage(other), {team(r) for r in other}
        beta = rm.train_classifier([r for r in short if team(r) in theirs], reg, Channel(), Policy())
        m0 = ms["ours"][0]

        def swap(ch: str) -> str:
            c = swaps.get(ch)
            return rng.choices(list(c), list(c.values()))[0] if c else rng.choice(LOOKALIKE.get(ch, "8"))
        for _ in range(n // 2):
            t, r = rng.choice(pool), rng.choice(mine)
            if r["edits"] and not r["slip"]:                             # another text altogether: another number, not a failed one, with the doubt of that answer
                g = rng.choice(others)
                p, another = [rng.choice(r["p"]) for _ in g], another + 1
                p[rng.randrange(len(p))] = max(r["p"])
            else:
                x = [[ch, 0] for ch in t]
                for o in r["ops"]:
                    if o[0] == "=" or not x or rng.random() > len(t) / r["n"]:        # a longer code has more places for a slip
                        continue
                    if o[0] == "i":
                        x.insert(rng.randrange(len(x) + 1), [o[2] if o[2] in IDX else "1", 1])
                        continue
                    free = [i for i, y in enumerate(x) if not y[1]] or list(range(len(x)))
                    same, kind = [i for i in free if x[i][0] == o[1]], [i for i in free if x[i][0].isdigit() == o[1].isdigit()]
                    i = rng.choice(same or kind or free)
                    if o[0] == "s":
                        x[i] = [o[2] if same and o[2] in IDX else swap(x[i][0]), 1]
                    else:
                        x.pop(i)
                        for k in (i - 1, i):
                            if 0 <= k < len(x):
                                x[k][1] = 1
                q = flat([r])
                sure, not_sure = [p for p, w in q if not w] or good, [p for p, w in q if w] or poor
                g, p = "".join(y[0] for y in x) or "0", [rng.choice(not_sure if y[1] else sure) for y in x] or [0.5]
            wrong += g != t
            own = np.zeros(len(reg), bool)
            own[where[t]] = True
            family = np.isin(makers, makers[own])
            e = ms["ours"][0].edits(g)
            marks = {"exact match": e == 0, "four look-alike pairs as equal": foldl == _fold(g), "every look-alike pair as equal": alike_list(g, reg), "up to 1 edit": e <= 1, "up to 2 edits": e <= 2}
            for name, h in marks.items():
                seen[name].append((h.any(), h[~own].any(), h[~family].any()))
            for name, (m, has) in ms.items():
                v = np.where(e == 0, 1e9, m.scores([Reading(g, p if has else None)]))
                lost = m.ch.another(math.log(max(1e-9, 1 - max(p)))) if has else 0.0
                seen[name].append(tuple(m.ch.allow_for(float(z), lost) for z in (v.max(), v[~own].max(), v[~family].max())))
            w, lv = rm.mt.weighted_edits(m0, g), rm.mt.levels(m0, g)
            row, u = np.array(next(c for b, c in table if 1 - max(p) >= b), float), (np.bincount(lv, minlength=rm.mt.LEVELS) + 0.5) / (len(reg) + rm.mt.LEVELS / 2)
            link, logistic = (np.log((row + 0.5) / (row.sum() + rm.mt.LEVELS / 2)) - np.log(u))[lv], rm.cp.features(m0, g, max(p), None) @ beta[1:]
            for name, v in (("record linkage", link), ("classifier", logistic)):
                seen[name].append(tuple(1e9 if (e[k] == 0).any() else float(v[k].max()) for k in (slice(None), ~own, ~family)))
            unsure = min(1 - 1e-5, max(1e-5, max(p)))
            seen["weighted edits, or token confidence"].append(tuple(1e9 if (e[k] == 0).any() else math.log(unsure / (1 - unsure)) + float(np.interp(w[k].min(), *rm.mt.NEARER_W)) for k in (slice(None), ~own, ~family)))
            seen["token confidence"].append(tuple(1e9 if (e[k] == 0).any() else max(p) for k in (slice(None), ~own, ~family)))      # the simple rules get the probabilities too, and a fine scale
            seen["token confidence, near numbers first"].append(tuple(1e9 if (e[k] == 0).any() else doubt_near(max(p), e[k].min()) for k in (slice(None), ~own, ~family)))
            seen["edits, least certain first"].append(tuple(1e9 if (e[k] == 0).any() else 0.999 * max(p) - float(e[k].min()) for k in (slice(None), ~own, ~family)))
    out = {}
    for k, label in ((1, "its maker has other failed batches"), (2, "its maker has none")):
        one, rules = 100 * float(np.mean([x[k] for x in seen["up to 1 edit"]])), {}
        for name in RULES:
            x = np.array(seen[name], float)
            rules[name] = {"missed_per_100": round(100 * float(1 - x[:, 0].mean()), 1), "eye_checks_per_100": round(100 * float(x[:, k].mean()), 1)}
        for name in ("token confidence", "token confidence, near numbers first", "edits, least certain first", *LEARNED, "ours", "ours, without probabilities"):
            x = np.array(seen[name])
            cal, test = x[::2], x[1::2]                                   # the threshold is chosen on every second number and reported on the others
            for how, budget in (("as many checks as one edit", one), ("within 3 checks", 3.0)):
                tau = at_most(cal[:, k], budget / 100)
                rules[f"{name}, {how}"] = {"missed_per_100": round(100 * float(np.mean(test[:, 0] < tau)), 1), "eye_checks_per_100": round(100 * float(np.mean(test[:, k] >= tau)), 1)}
        out[label] = rules
    return {"as_on": "tax numbers, 15 characters" if gstin else "invoice, bill and patient numbers", "batch_numbers": n, "misread_percent": round(100 * wrong / n, 1), "another_text_percent": round(100 * another / n, 1), "innocent_line": out}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-n", type=int, default=8000, help="batch numbers in table 5")
    ap.add_argument("--draws", type=int, default=4000, help="resamples behind the intervals of table 6")
    ap.add_argument("--series", type=float, default=Policy.series, help="Policy.series, to try other values")
    ap.add_argument("--out", default=str(ROOT / "results/public_readings.json"))
    a = ap.parse_args()
    Policy.__init__.__defaults__ = tuple(a.series if f == "series" else d for f, d in zip(Policy.__dataclass_fields__, Policy.__init__.__defaults__))
    rows, reg = corrected(), Registry.held(ROOT)
    one = first(rows)
    with ProcessPoolExecutor(2) as ex:
        both = list(ex.map(moved, [one, one], [reg, reg], (False, True), [a.n, a.n]))
    import real_match
    import real_silent
    with ProcessPoolExecutor(1) as ex:                                    # rivals: each strong rule, learned without the team it is used on, at equal eye checks. silent: what warns of a wrong reading
        rivals = ex.submit(real_match.run, rows, reg, a.draws)
        silent, rivals = real_silent.run(rows), rivals.result()
    res = {"what": "replies of the real Patram 1.5 recorded and published by other entrants; codes on invented pages, no batch numbers, not our runs", "readings": len(rows), "sources": len({team(r) for r in rows}),
           "first_answers": len(one), "list": {"batches": len(reg), "coverage": reg.coverage}, "slips": slips(one), "doubt": doubt(one), "asked_again": again(rows), "enlarged_crop": enlarged(rows), "second_look": second_look(one), "direct_count": direct(one, reg),
           "moved_onto_batch_numbers": both, "silent": silent, "rivals": rivals}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(rows)} readings from {res['sources']} repositories, {len(one)} first answers\n")
    for k, v in res["slips"].items():
        print(f"1. {k}: {v['readings']} read, {v['wrong']} wrong, {v['slips']} of them slips, {v['another_text']} another text altogether. {v['slips_with_a_missing_or_added_character']} slips lose or add a character, {v['slips_within_every_look_alike_pair']} are look-alikes only, "
              f"{v['slips_within_four_look_alike_pairs']} within the four pairs 0/O, 1/I/L, 5/S, 8/B.\n   {', '.join(f'{x} {n}' for x, n in v['swaps'][:8])}")
    d = res["doubt"]
    whole = ", ".join(f"{k} {v['auc']}" for k, v in d["least certain token, whole code"].items())
    print(f"\n2. Least certain token against right or wrong, AUC: {whole}; character by character {d['auc_per_character']}, inside one wrong code {d['auc_inside_a_wrong_code']}. Curve {d['curve']}")
    print("   " + "; ".join(f"doubt {b['from']}-{b['to']}: {b['wrong_percent']}% wrong of {b['characters']}" for b in d["by_doubt"]))
    x = d["another_text"]
    print(f"   Another text altogether: {x['another_text']} of {x['codes']} codes. {x['with_a_token_below_0.35']} of them hold a token below 0.35, and {x['right_with_a_token_below_0.35_percent']}% of the right codes. Curve {x['curve']}")
    print("\n3. Asked again after a wrong answer: " + "; ".join(f"{x['source'].split('/')[1]} still wrong {x['still_wrong_percent']}%, same slip {x['same_slip_percent']}% of {x['wrong_answers_asked_again']}" for x in res["asked_again"]))
    e, z = res["enlarged_crop"], res["second_look"]
    print(f"   {e['codes']} codes read on the whole page and on an enlarged crop: page wrong {e['page_wrong']}, crop wrong {e['crop_wrong']}, the same slip in both {e['same_slip_in_both']}")
    print("   A second look below a probability of 0.7: " + "; ".join(f"{k}: catches {z[k]['wrong_codes_caught_percent']}% of the wrong ones, asks again for {z[k]['right_codes_asked_again_percent']}% of the right ones" for k in ("GSTIN", "all other codes")))
    d = res["direct_count"]
    print(f"\n4. Direct count: {d['codes']} codes from {d['teams']} teams, {d['wrong']} read wrong ({d['another_text']} of them another text; {d['most_wrong_codes_from_one_team']} from one team). Each is put on the list of {len(reg)} batches")
    for k, v in d["rules"].items():
        print(f"   {k:66s} stops {v['wrong_codes_stopped']:3d} of {d['wrong']}   for nothing {v['stopped_for_nothing_per_100']:5.1f} of 100")
    for t in res["moved_onto_batch_numbers"]:
        for label, rules in t["innocent_line"].items():
            print(f"\n5. Whole readings as on {t['as_on']}, moved onto {t['batch_numbers']} real batch numbers, {t['misread_percent']}% misread, {t['another_text_percent']}% another text. Innocent line: {label}")
            for k, v in rules.items():
                print(f"   {k:56s} misses {v['missed_per_100']:5.1f} of 100   eye checks {v['eye_checks_per_100']:5.1f} of 100")
    print(f"\n6. {rivals['codes']} codes, {rivals['wrong']} read wrong, each on the list in turn, every rule learned without the team it is used on. Wrong readings caught at exactly {', '.join(map(str, real_match.CHECKS))} eye checks per 100")
    for v in rivals["rules"].values():
        x = v.get("ours_minus_this", {}).get("3")
        print(f"   {v['label']:58s} {' / '.join(f'{n:4.1f}' for n in v['wrong_readings_caught'].values())}" + (f"   ours at 3: {x['documents_better']} documents better, {x['documents_worse']} worse, p {x['p']}, interval {x['low']} to {x['high']}: {x['verdict']}" if x else ""))
    print("\n7. Certain and still wrong: " + "; ".join(f"{k}: {v['certain_and_still_wrong']['0.8']['wrong_among_them']['n']} of {v['certain_and_still_wrong']['0.8']['wrong_among_them']['of']} at 0.8 or more" for k, v in silent["certainty"].items()))
    for see, x in silent["asked_twice"].items():
        print(f"   {see}: " + "; ".join(f"{k}: {v['caught_because_the_second_differs']['n']} of {v['wrong_first']} wrong answers differ the second time" for k, v in x.items()))
    print(f"\nwritten to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
