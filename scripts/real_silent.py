#!/usr/bin/env python3
"""Where is the real Patram 1.5 silently wrong, and what catches it? No model call. Called by scripts/real_readings.py.

A reading is silently wrong when nothing in the reply warns of it. Three warnings are measured on codes that other teams published with their true values:
  certainty      the probability of the least certain token of the code (published for 2,468 first answers of five teams)
  asking twice   another question about the same picture gives another code
  a second view  an enlarged part of the page gives another code
Intervals: 95%. For a share they resample teams, then documents within them (all damaged pictures of one invoice are one document), so that a team with many errors does not
speak for all. Where nothing was seen in n codes, the upper end is the exact one-sided bound over documents; it holds for these teams' pages only.
"""
from __future__ import annotations

import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[1] / "src")]

import real_readings as rr                                                        # noqa: E402
from real_match import sheet                                                      # noqa: E402

BINS = (0.0, 0.2, 0.35, 0.5, 0.65, 0.8, 0.9, 0.95, 0.99, 1.0 + 1e-9)
KINDS = {"tax numbers": lambda r: r["k"] == "gstin", "other codes": lambda r: r["k"] != "gstin"}
CROP = {"Avi36005/Pramaan": ("top", "bottom"), "Vishy-MK/gst-bill-trust": ("header",)}      # the questions that saw an enlarged part of the page


# Every wrong short code whose picture is public was looked at beside its picture on 26 December 2026, by an AI agent, not by a person.
BY_EYE = {"wrong_other_codes": 47, "picture_seen": 42, "true_value_is_what_the_page_shows_or_cannot_be_told": 40, "number_cut_off_by_the_edge_of_the_picture": ["gst_055_skew", "gst_057_skew"], "picture_not_published": 5,
          "note": "the two cut-off numbers are errors of the page, not of the reader; they are counted as wrong here and left out in the second count of 'rivals'"}


def sure(r: dict) -> float:
    return math.exp(r["lp"])


class Draw:
    """Resamples of one set of codes: teams, then documents."""

    def __init__(self, rows: list[dict], n: int = 2000, seed: int = 5):
        who, doc = [rr.team(r) for r in rows], np.array([sheet(r) for r in rows])
        rng, ids = np.random.default_rng(seed), {d: i for i, d in enumerate(sorted(set(doc)))}
        teams = sorted(set(who))
        mine = {t: np.array(sorted({ids[d] for d, w in zip(doc, who) if w == t})) for t in teams}
        self.at = np.array([ids[d] for d in doc])
        self.times = np.zeros((n, len(ids)), np.int32)
        for k in range(n):
            for t in rng.choice(teams, len(teams)):
                self.times[k] += np.bincount(rng.choice(mine[t], len(mine[t])), minlength=len(ids))

    def difference(self, x, y, among) -> dict:
        """share of x minus share of y among the same codes, in points of 100"""
        a, b = (np.bincount(self.at, weights=np.asarray(v, float) * among, minlength=self.times.shape[1]) for v in (np.asarray(x, float) - np.asarray(y, float), np.ones(len(among))))
        with np.errstate(all="ignore"):
            r = (self.times @ a) / (self.times @ b)
        return {"points": round(100 * float(a.sum() / b.sum()), 1), "low": round(100 * float(np.nanquantile(r, 0.025)), 1), "high": round(100 * float(np.nanquantile(r, 0.975)), 1)}

    def share(self, hit, among) -> dict:
        """hit / among in percent, with an interval."""
        hit, among = np.asarray(hit, float), np.asarray(among, float)
        a, b = (np.bincount(self.at, weights=x, minlength=self.times.shape[1]) for x in (hit * among, among))
        n, k = int(among.sum()), int((hit * among).sum())
        out = {"of": n, "n": k, "percent": round(100 * k / n, 1) if n else None}
        if not n:
            return out
        if k in (0, n):
            docs = int((b > 0).sum())
            edge = round(100 * (1 - 0.05 ** (1 / docs)), 1)
            return {**out, "low": 0.0 if k == 0 else round(100 - edge, 1), "high": edge if k == 0 else 100.0, "bound": "exact, over documents"}
        with np.errstate(all="ignore"):
            r = (self.times @ a) / (self.times @ b)
        return {**out, "low": round(100 * float(np.nanquantile(r, 0.025)), 1), "high": round(100 * float(np.nanquantile(r, 0.975)), 1)}


def reliability(some: list[dict]) -> dict:
    p, bad, d = np.array([sure(r) for r in some]), np.array([r["edits"] > 0 for r in some]), Draw(some)
    who = np.array([rr.team(r) for r in some])
    order = np.argsort(p)
    ece = sum(len(x) * abs(p[x].mean() - (1 - bad[x]).mean()) for x in np.array_split(order, 10)) / len(p)
    base = bad.mean()
    out = {"codes": len(some), "wrong": int(bad.sum()), "mean_certainty": round(float(p.mean()), 3), "share_right": round(1 - float(base), 3),
           "brier": round(float(((p - (1 - bad)) ** 2).mean()), 4), "brier_of_the_constant_guess": round(float(base * (1 - base)), 4), "ece_ten_equal_groups": round(float(ece), 3), "auc": rr.auc(list(1 - p[~bad]), list(1 - p[bad])),
           "auc_by_team": {t: rr.auc(list(1 - p[~bad & (who == t)]), list(1 - p[bad & (who == t)])) for t in sorted(set(who))},
           "table": [{"certainty_from": lo, "to": min(hi, 1.0), "mean_certainty": round(float(p[m].mean()), 2), "wrong": d.share(bad, m)} for lo, hi in zip(BINS, BINS[1:]) if (m := (p >= lo) & (p < hi)).any()],
           "certain_and_still_wrong": {f"{c:g}": {"codes_this_certain_percent": round(100 * float((p >= c).mean()), 1), "wrong_among_them": d.share(bad, p >= c), "share_of_all_wrong_codes": d.share(p >= c, bad),
                                                  "by_team": {t: [int((bad & (p >= c) & (who == t)).sum()), int(((p >= c) & (who == t)).sum())] for t in sorted(set(who))}} for c in (0.5, 0.8, 0.9, 0.95, 0.99)}}
    down = order[::-1]
    risk = np.cumsum(bad[down]) / np.arange(1, len(p) + 1)
    out["risk_at_coverage"] = {str(c): round(100 * float(risk[max(0, math.ceil(c / 100 * len(p)) - 1)]), 2) for c in (50, 60, 70, 80, 90, 95, 100)}
    out["area_under_risk_coverage"] = {"certainty": round(float(risk.mean()), 4), "random_order": round(float(base), 4), "perfect_order": round(float((np.maximum(0, np.arange(1, len(p) + 1) - (~bad).sum()) / np.arange(1, len(p) + 1)).mean()), 4)}
    return out


def cut_from_others(some: list[dict]) -> dict:
    """The cut is not chosen on the codes it is used on: for each team, the highest certainty of any wrong code of the OTHER teams. How many wrong codes lie above it?"""
    out, teams = {}, sorted({rr.team(r) for r in some})
    for t in teams:
        cut = max(sure(r) for r in some if r["edits"] and rr.team(r) != t)
        mine = [r for r in some if rr.team(r) == t]
        over = [r for r in mine if sure(r) > cut]
        out[t] = {"cut": round(cut, 3), "codes": len(mine), "above": len(over), "wrong_above": sum(r["edits"] > 0 for r in over), "wrong": sum(r["edits"] > 0 for r in mine)}
    return {"by_team": out, **{k: sum(v[k] for v in out.values()) for k in ("codes", "above", "wrong_above", "wrong")}}


def pairs(rows: list[dict]) -> list[tuple[dict, dict, str]]:
    """(first answer, second answer, what the second one saw) for one field of one page. An empty second answer has ops None. The enlarged part is taken where there is one."""
    by = defaultdict(dict)
    for r in rows:
        by[r["s"], r["d"], r["f"]].setdefault(r["q"], r)
    out = []
    for qs in by.values():
        x = list(qs.values())
        if len(x) < 2 or x[0]["ops"] is None:
            continue
        crop = next((r for r in x[1:] if r["q"] in CROP.get(rr.team(r), ())), None)
        out.append((x[0], crop or x[1], "an enlarged part of the page" if crop else "the same picture, another question"))
    return out


def twice(both: list[tuple]) -> dict:
    a = [x for x, _, _ in both]
    bad, other, d = np.array([x["edits"] > 0 for x in a]), np.array([x["ops"] != y["ops"] for x, y, _ in both]), Draw(a)
    who = [rr.team(x) for x in a]
    return {"codes": len(a), "wrong_first": int(bad.sum()), "caught_because_the_second_differs": d.share(other, bad), "right_ones_flagged": d.share(other, ~bad), "wrong_among_the_agreeing": d.share(bad, ~other),
            "by_team": {t: {"wrong_first": int(sum(b for b, w in zip(bad, who) if w == t)), "caught": int(sum(b and o for b, o, w in zip(bad, other, who) if w == t))} for t in sorted(set(who))}}


def against(both: list[tuple]) -> dict:
    """Asking twice against the certainty of the first answer, where a team published both. The certainty may flag as many right codes as asking twice did."""
    use = [(x, y) for x, y, _ in both if "lp" in x]
    a = [x for x, _ in use]
    if not a:
        return {}
    bad, other, p, d = np.array([x["edits"] > 0 for x in a]), np.array([x["ops"] != y["ops"] for x, y in use]), np.array([sure(x) for x in a]), Draw(a)
    k = int((other & ~bad).sum())
    cut = np.sort(p[~bad])[k] if k < (~bad).sum() else 2.0
    low = p < cut
    return {"codes": len(a), "wrong_first": int(bad.sum()), "right_ones_flagged_by_each": k, "certainty_below": round(float(cut), 3), "caught_by_asking_twice": d.share(other, bad), "caught_by_certainty": d.share(low, bad), "caught_by_either": d.share(low | other, bad),
            "certainty_minus_asking_twice": d.difference(low, other, bad),
            "by_team": {t: {"wrong_first": int((bad & w).sum()), "asking_twice": int((bad & other & w).sum()), "certainty": int((bad & low & w).sum())} for t in sorted({rr.team(x) for x in a}) if (w := np.array([rr.team(x) == t for x in a])).any()},
            "caught_by_neither": int((bad & ~low & ~other).sum()), "only_by_asking_twice": int((bad & other & ~low).sum()), "only_by_certainty": int((bad & low & ~other).sum())}


def same_pages(rows: list[dict]) -> dict:
    """The only team that asked about the same picture AND about an enlarged part of the page, on the same fields: which second answer differs from a wrong first one?"""
    by = defaultdict(dict)
    for r in rows:
        if r["s"] == "Vishy-MK/gst-bill-trust":
            by[r["d"], r["f"]].setdefault(r["q"], r)
    x = [q for q in by.values() if {"full", "header", "text"} <= set(q) and q["full"]["edits"]]
    a, b = ([q["full"]["ops"] != q[k]["ops"] for q in x] for k in ("text", "header"))
    return {"team": "Vishy-MK/gst-bill-trust", "wrong_first": len(x), "caught_by_another_question": sum(a), "caught_by_the_enlarged_part": sum(b), "only_by_another_question": sum(i and not j for i, j in zip(a, b)), "only_by_the_enlarged_part": sum(j and not i for i, j in zip(a, b))}


def run(rows: list[dict]) -> dict:
    one = rr.first(rows)
    some, both = [r for r in one if "lp" in r], pairs(rows)
    loud = [r for r in some if r["edits"] and sure(r) >= 0.8]
    alike = [r for r in loud if all(o[0] == "=" or (o[0] == "s" and rr.alike(o[1], o[2])) for o in r["ops"])]
    made_up = [r for r in rows if r.get("g") == "INV2024001" and r["edits"]]
    lr = [r for r in one if r["f"] == "lr_no" and r["edits"]]
    short, plate = [r for r in some if r["k"] != "gstin"], re.compile(r"[A-Z]{2}\d{1,2}[A-Z0-9]{1,3}\d{4}|\d{2}BH\d{4}[A-Z]{1,2}")
    return {"what": "codes of invented pages that the real Patram 1.5 read for other teams; not batch numbers, not our runs",
            "certainty": {k: reliability([r for r in some if f(r)]) for k, f in KINDS.items()},
            "cut_chosen_on_the_other_teams": {k: cut_from_others([r for r in some if f(r)]) for k, f in KINDS.items()},
            "damaged_pages_only": {k: {"codes": len(x), "wrong": sum(r["edits"] > 0 for r in x), "at_0.8_or_more": sum(sure(r) >= 0.8 for r in x), "wrong_at_0.8_or_more": sum(r["edits"] > 0 and sure(r) >= 0.8 for r in x)} for k, f in KINDS.items() if (x := [r for r in some if f(r) and not r["clean"]])},
            "highest_certainty_of_a_wrong_other_code": round(max(sure(r) for r in short if r["edits"]), 3),
            "asked_twice": {see: {k: twice(x) for k, f in KINDS.items() if (x := [b for b in both if b[2] == see and f(b[0])])} for see in ("the same picture, another question", "an enlarged part of the page")},
            "asking_twice_against_certainty": {k: against([b for b in both if f(b[0])]) for k, f in KINDS.items()},
            "second_look_on_the_same_pages": same_pages(rows),
            "wrong_with_certainty_of_0.8_or_more": {"codes": len(loud), "tax_numbers": sum(r["k"] == "gstin" for r in loud), "look_alikes_only": len(alike), "documents": len({sheet(r) for r in loud}), "steps": Counter(f"{o[1]} read as {o[2]}" if o[0] == "s" else f"{o[1]} lost" if o[0] == "d" else f"{o[2]} added" for r in loud for o in r["ops"] if o[0] != "=").most_common()},
            "same_invented_number": {"number": "INV2024001", "pages": len({(rr.team(r), r["d"]) for r in made_up}), "teams": len({rr.team(r) for r in made_up}), "highest_certainty": round(max(sure(r) for r in made_up if "lp" in r), 2)},
            "another_field_of_the_page": {"team": "Prasannaverse13/uraikal", "wrong_receipt_numbers": len(lr), "of_them_a_vehicle_number": sum(bool(plate.fullmatch(r["g"])) for r in lr),
                                          "note": "a wrong field of the same receipt, not a misread code"},
            "read_by_eye": BY_EYE}


if __name__ == "__main__":
    import json
    print(json.dumps(run(rr.corrected()), indent=None, ensure_ascii=False))
