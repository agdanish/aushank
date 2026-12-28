"""What does the app say about completeness, and is it right? Exploratory, after the results were seen.

For every page, on the app's own route (one look; all looks where the frozen rule asks for them; receipts have no second-look rule and are shown for both routes):
  confirmed_right   the app calls the page complete (check.BillResult.rows_proven) and every printed row is shown
  confirmed_wrong   it calls the page complete and a printed row is not shown: the false assurance
  warned_right      it says "a line may be missing" and a row is missing
  warned_needless   it says so and nothing is missing: the price
Truth: the labels as they stand, and for the blind bills also the labels without the 13 phantom rows (safety_labels.py).
A printed row is shown when the frozen evaluation.rows_check says so. Intervals: exact (Clopper-Pearson) over pages. Rows shown but not printed are counted apart.
"""
from __future__ import annotations

import copy
import pickle
import sys
from collections import Counter
from pathlib import Path

from scipy.stats import beta

from safety_common import SETS, app_matcher, replay, write
from safety_labels import phantoms
from aushank import check, evaluation as ev
from aushank.match import CHECK
from aushank.methods import FIRST, second_look


def exact(k, n):
    return [round(100 * float(beta.ppf(0.025, k, n - k + 1)) if k else 0.0, 1), round(100 * float(beta.ppf(0.975, k + 1, n - k)) if k < n else 100.0, 1)] if n else None


def one(d, b, route):
    """The frozen rows_check on one page, forced to one route. -> (rows missing on this page, proven)"""
    r = ev.rows_check([b.only(route)], [d])["Aushank, all looks"]
    return bool(r["pages_with_a_skipped_row"]), bool(r["unnoticed"] or r["confirmed"])


def states(docs, got, routes):
    c, wrong, needless = Counter(), [], []
    for d, b, route in zip(docs, got, routes):
        if not d.truth["lines"]:
            continue
        short, proven = one(d, b, route)
        k = ("confirmed_" if proven else "warned_") + ("wrong" if short and proven else "right" if short or proven else "needless")
        c[k] += 1
        if k == "confirmed_wrong":
            wrong.append(d.doc_id)
        if k == "warned_needless":
            needless.append(d.doc_id)
    n = sum(c.values())
    said, short = c["confirmed_right"] + c["confirmed_wrong"], c["confirmed_wrong"] + c["warned_right"]
    return {"pages": n, **{k: c[k] for k in ("confirmed_right", "confirmed_wrong", "warned_right", "warned_needless")},
            "wrong_of_all_pages_percent_95": exact(c["confirmed_wrong"], n), "said_complete": said, "wrong_when_said_complete_percent_95": exact(c["confirmed_wrong"], said),
            "pages_with_a_missing_row": short, "missing_and_noticed": c["warned_right"], "noticed_percent_95": exact(c["warned_right"], short), "wrong_pages": wrong, "needless_pages": needless}


def main():
    out = {"what": __doc__.split("\n")[0], "exploratory": True, "sets": {}, "headlines": {}}
    for key in SETS:
        docs, got, _ = replay(key)
        m = app_matcher(key)
        if key.startswith("receipts"):
            r = {"labels_as_they_stand, one look": states(docs, got, ["f"] * len(got)), "labels_as_they_stand, all looks": states(docs, got, ["fspo"] * len(got))}
        else:
            routes = ["fspo" if second_look(m, b) else FIRST for b in got]
            r = {"labels_as_they_stand": states(docs, got, routes)}
            if key == "bills:blind":
                ph, real = phantoms(), copy.deepcopy(docs)
                for d in real:
                    d.truth["lines"] = [x for i, x in enumerate(d.truth["lines"]) if i not in ph.get(d.doc_id, [])]
                r["without_phantom_rows"] = states(real, got, routes)
                r["without_phantom_rows, all looks"] = states(real, got, ["fspo"] * len(got))
            heads = {}
            for d, b, route in zip(docs, got, routes):
                x = check.check(b.only(route), m)
                heads[d.doc_id] = {"headline": x.headline.replace(m.reg.coverage, "<months>"), "status": x.status, "rows_proven": x.rows_proven, "proof": x.proof, "problems": x.problems, "lines_shown": len(x.lines), "route": route}
            if key.startswith("bills"):
                out["headlines"][key] = heads
            r["proof_used"] = dict(Counter("+".join(h["proof"]) or "none" for h in heads.values() if h["rows_proven"]))
        out["sets"][key] = r
        for k, v in r.items():
            print(key, "|", k, "|", {a: b for a, b in v.items() if a != "needless_pages"})
    write("safety_states.json", out)


if __name__ == "__main__":
    main()
