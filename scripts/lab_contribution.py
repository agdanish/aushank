#!/usr/bin/env python3
"""What each reader adds on the 340 invented bills of the main test, and what a new list does to stored readings. EXPLORATORY: every question here was asked after the main test was scored.

  python scripts/lab_contribution.py             writes results/lab/contribution.json
  python scripts/lab_contribution.py --check     computes it again and compares every value with that file (also: python reproduce.py lab_contribution)

Recorded replies only. No model runs, and nothing under results/v3 is written. The pages, the pairing and the counting are those of the registered program (scripts/v3/eligible.py), which is imported as
it is; its own result file stays the only registered one. The unit of every interval and test is the bill, because lines of one bill share a layout and a picture.

  slip        a batch that would go through without anybody being asked, were it on the list. Each printed batch is put on the list alone
  work        lines that a person is sent to although their batch is not listed, lines of bills to be counted included
  best single reader   of the four rivals the one with the smallest sum of slips and work: Patram, tolerant
  same work   thresholds moved after the fact, as low as 2 lines of 100 allow
  control     the official list without every number printed on these bills (none was on it, so it is the official list itself). Whatever is flagged then is a false alarm
  new list    the control list and one entry more: the batch and expiry of one line of the bill, chosen by the fingerprint of the bill's name. The stored reading is screened again by the rule of the product
              (product/simple.py) and by its extra questions (product/guard.py)
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

for _k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts"), str(ROOT / "scripts/v3"), str(ROOT / "scripts/rigour")]
OUT = ROOT / "results/lab/contribution.json"
RIVALS = ("Patram exact", "Patram tolerant", "OCR exact", "OCR tolerant")
US, BEST, BUDGET = "Aushank", "Patram tolerant", 2
NEEDS = ["v3data/recordings/v3-locked.jsonl", "v3data/recordings/v3-reserved.jsonl"]


# ---- one bill --------------------------------------------------------------------------------------------------------------------
def slips_line_by_line(b, reading, me, truth, tau, counted, t, res) -> list[int]:
    """Which lines the registered count calls slips: its own steps, kept line by line."""
    from aushank import mock
    lines = [i for i, x in enumerate(mock.truth_lines(truth)) if b.codes.batch(x.get("batch"))]
    out = [i for i, (need, stop, found) in zip(lines, res["needs"]["listed"]) if not (stop or need >= tau or found) and not b.pointed_beside(reading, me, truth, i, tau, t)]
    if len(out) != res["slips"]:
        sys.exit(f"STOPPED: {truth['doc_id']}: {len(out)} slips line by line, {res['slips']} in the registered count")
    return out


def screen(both, m, code=None) -> dict:
    """One stored reading against one list, by the product's rule and its extra questions."""
    from product import guard, simple
    a = simple.from_reading(both, m)
    x = guard.look(both, a, m, [], guard.ON, simple.judge)
    return {"lines": len(a.lines), "stop": [i for i, y in enumerate(a.lines) if y.says == simple.STOP], "look": [i for i, y in enumerate(a.lines) if y.says == simple.LOOK],
            "unread": [i for i, y in enumerate(a.lines) if y.says == simple.LOOK and "no batch number" in y.why], "asks": sorted(i for i in x.asks if a.lines[i].says == simple.NONE),
            "count": bool(a.count_page), "asks_count": bool(x.page) and not a.count_page,
            "hit": [i for i, y in enumerate(a.lines) if code and y.says != simple.NONE and any(z.code == code for z in y.listed)]}


def bills() -> list[dict]:
    """Every bill of the main test by the steps of eligible.py, and the two list questions."""
    import eligible as e
    from aushank import codes
    from aushank.match import Matcher
    from aushank.registry import Failed, Registry
    e.c.b.codes = codes
    t, taus = e.c.setting("invented")
    seen, first, read = {}, e.c.system, e.reading

    def system(reading, me, truth, tau, counted, t_):
        res = first(reading, me, truth, tau, counted, t_)
        return {**res, "lines_that_slip": slips_line_by_line(e.c.b, reading, me, truth, tau, counted, t_, res)}

    def reading(d, *a):
        seen[d.doc_id] = got = read(d, *a)
        return got

    e.c.system, e.reading = system, reading
    try:
        todo = [(part, *x) for part in ("locked", "reserved") for x in e.s.pages(part)]
        printed = {codes.batch(x.get("batch")) for _, _, truth, *_ in todo for x in e.s.lines_of(truth)} - {None}
        reg = t[0]
        kept = [r for r in reg.rows if r.code not in printed]
        control, out = Matcher(Registry(kept), *t[1:]), []
        for part, d, truth, tape, name in todo:
            r = e.page(d, truth, tape, name, part, t, taus)
            if r is None:
                sys.exit(f"STOPPED: no recorded reply for {d.doc_id}")
            both, _ = seen.pop(d.doc_id)
            r.update(layout=str(truth.get("layout")), quality=str(truth.get("recipe") or "challenge page") if part == "reserved" else "challenge page",
                     truth=[{k: x.get(k) for k in ("product", "batch", "expiry")} for x in e.s.lines_of(truth)], control=screen(both, control), list_rows=[len(reg), len(kept)])
            own = [x for x in e.s.lines_of(truth) if codes.batch(x.get("batch"))]
            if own:
                x = own[int(hashlib.sha256(d.doc_id.encode()).hexdigest(), 16) % len(own)]
                r["new_list"] = {"batch": x["batch"], **screen(both, Matcher(Registry([*kept, Failed("", x["batch"], "", codes.expiry(x.get("expiry")) or "", list="new-list")]), *t[1:]), codes.batch(x["batch"]))}
            out.append(json.loads(json.dumps(r, default=str)))
    finally:
        e.c.system, e.reading = first, read
    return out


# ---- all bills -------------------------------------------------------------------------------------------------------------------
def at_same_work(rows: list[dict], z: str) -> list[int]:
    """Slips of each bill with the threshold as low as BUDGET lines of 100 allow: v3_on_bills.at_budget, bill by bill."""
    most = BUDGET * sum(r["printed"] for r in rows) / 100
    fixed = sum(r[z]["work"] if r[z]["page_to_count"] else r[z]["work"] - r[z]["eye_checks"] for r in rows)
    idle = [n for r in rows if not r[z]["page_to_count"] for n, stop in r[z]["needs"]["innocent"] if not stop]
    best = None
    for tau in sorted({*idle, 3e9}, reverse=True):
        if fixed + sum(n >= tau for n in idle) > most:
            break
        best = tau
    below = max((n for n in idle if n < best), default=-2e9)
    return [sum(not (stop or n > below or found) for n, stop, found in r[z]["needs"]["listed"]) for r in rows]


def group(rows: list[dict], key: str) -> dict:
    out = {}
    for g in sorted({r[key] for r in rows}):
        x = [r for r in rows if r[key] == g]
        n = sum(r["recalls"] for r in x)
        right = {w: sum(y[w]["right"]["batch"] for r in x for y in r["lines"] if "batch" in y["fields"]) for w in ("patram", "ocr")}
        out[g] = {"bills": len(x), "batches": n, "batch_numbers_right": right, "slips": {z: int(sum(r[z]["slips"] for r in x)) for z in (*RIVALS, US)}, "work": {z: sum(r[z]["work"] for r in x) for z in (*RIVALS, US)},
                  "slips_of_Aushank_per_100": round(100 * sum(r[US]["slips"] for r in x) / n, 2) if n else None}
    return out


def recovered(rows: list[dict], z: str) -> dict:
    read = {(r["page"], i): (r["family"], x) for r in rows for i, x in enumerate(r["lines"])}
    a, b = ({(r["page"], i) for r in rows for i in r[y]["lines_that_slip"]} for y in (z, US))
    return {"slips_of_the_rival": len(a), "recovered_by_Aushank": len(a - b), "missed_by_both": len(a & b), "newly_missed_by_Aushank": len(b - a),
            "bills_where_it_recovers": len({p for p, _ in a - b}), "bills_where_it_newly_misses": len({p for p, _ in b - a}), "newly_missed_where_the_rival_read_no_number_and_so_asked": sum(not read[p, i][1]["ocr" if z.startswith("OCR") else "patram"]["read"] for p, i in b - a), "newly_missed": [{"bill": p, "line": i + 1, "family": read[p, i][0], "printed": read[p, i][1]["printed"], "Patram_read": read[p, i][1]["patram"]["read"], "OCR_read": read[p, i][1]["ocr"]["read"]} for p, i in sorted(b - a)]}


def summary(rows: list[dict]) -> dict:
    import eligible as e
    from aushank import codes
    compare, main = e.s.compare, json.loads((ROOT / "results/v3/eligible.json").read_text(encoding="utf-8"))
    n, k = sum(r["printed"] for r in rows), sum(r["recalls"] for r in rows)
    mine = {z: [int(sum(r[z]["slips"] for r in rows)), sum(r[z]["work"] for r in rows)] for z in (*RIVALS, US)}
    lines = [(r, x) for r in rows for x in r["lines"] if "batch" in x["fields"]]
    four = {"both right": 0, "only Patram right": 0, "only OCR right": 0, "both wrong": 0}
    for _, x in lines:
        p, o = x["patram"]["right"]["batch"], x["ocr"]["right"]["batch"]
        four["both right" if p and o else "only Patram right" if p else "only OCR right" if o else "both wrong"] += 1
    out = {"what": "What each reader adds on the 340 invented bills of the main test, and what a new list does to stored readings (scripts/lab_contribution.py). Recorded replies, no model",
           "kind": "EXPLORATORY: asked after the main test was scored. The registered result is results/v3/eligible.json and stays as it is", "bills": len(rows), "lines": n, "batches": k,
           "slips_and_work": mine, "same_as_the_registered_result": all(mine[z] == [int(main["systems"][z]["slips"]["count"]), int(main["systems"][z]["work"]["count"])] for z in mine)}

    both = [(r, x) for r, x in lines if not x["patram"]["right"]["batch"] and not x["ocr"]["right"]["batch"]]
    same = [(r, x) for r, x in both if codes.batch(x["patram"]["read"]) and codes.batch(x["patram"]["read"]) == codes.batch(x["ocr"]["read"])]
    slip = {(r["page"], i) for r in rows for i in r[US]["lines_that_slip"]}
    number = {id(x): (r["page"], i) for r in rows for i, x in enumerate(r["lines"])}
    out["reading_of_the_batch_number"] = {"lines": len(lines), **four, "bills_with_a_line_that_both_misread": len({r["page"] for r, _ in both})}
    g = main["together"]
    out["errors_that_go_together"] = {"both_readers_give_the_same_wrong_number": len(same), "of_lines_that_both_misread": len(both), "of_these_same_wrong_numbers_Aushank_lets_through": sum(number[id(x)] in slip for _, x in same),
                                      "both_wrong_if_the_readers_were_independent": g["both_wrong_if_independent"], "independent_inside_each_bill": g["both_wrong_if_independent_inside_each_page"], "phi": g["phi"], "source": "results/v3/eligible.json, together"}
    what = {f: len(v) for f in ("both readers misread it", "only Patram misread it", "only OCR misread it", "both read it rightly") if (v := [1 for r in rows for i in r[US]["lines_that_slip"] for x in [r["lines"][i]]
            if ("both read it rightly", "only OCR misread it", "only Patram misread it", "both readers misread it")[2 * (not x["patram"]["right"].get("batch")) + (not x["ocr"]["right"].get("batch"))] == f])}
    out["slips_of_Aushank_by_reading"] = what

    if set(what) - {"both readers misread it"}:
        sys.exit("STOPPED: the sentence for the page about slips is not true any more")
    out["recovered_and_newly_missed"] = {z: recovered(rows, z) for z in RIVALS}
    test = lambda q, z: compare(rows, lambda r: r[US][q], lambda r: r[z][q])                                                    # noqa: E731
    out["bill_by_bill"] = {z: {"slips": test("slips", z), "work": test("work", z)} for z in RIVALS}
    budget = {z: at_same_work(rows, z) for z in (*RIVALS, US)}
    held = main["same_budget"][f"at most {BUDGET} rows of 100"]
    for z, v in budget.items():
        if sum(v) != held[z]["slips"]:
            sys.exit(f"STOPPED: {z}: {sum(v)} slips at the same work, {held[z]['slips']} in the registered file")
    at = {r["page"]: i for i, r in enumerate(rows)}
    out["at_the_same_work"] = {"lines_to_look_at_for_100_printed": BUDGET, "slips": {z: sum(v) for z, v in budget.items()}, "lines_to_look_at": {z: held[z]["rows_to_look_at"] for z in budget},
                               "Aushank_against": {z: compare(rows, lambda r: budget[US][at[r["page"]]], lambda r, z=z: budget[z][at[r["page"]]]) for z in ("Patram tolerant", "OCR tolerant")},
                               "limits": "The threshold of every system was moved after the fact on these same bills. The exact systems have no threshold and cannot use the work they are allowed. "
                                         "Our filter had dropped 13 rows of plain OCR; with them OCR tolerant has 82 slips here, not 91 (results/audit/main_trace.json)"}

    for key in ("family", "layout", "quality"):
        out[f"by_{key}"] = group(rows, key)
    big = {f: v for f, v in out["by_family"].items() if v["batches"]}
    worst = max(big, key=lambda f: (big[f]["slips"][US] / big[f]["batches"], f))
    much = max(big, key=lambda f: (big[f]["work"][US] / big[f]["batches"], f))
    cases = []
    for r in sorted((r for r in rows if r[US]["slips"]), key=lambda r: hashlib.sha256(r["page"].encode()).hexdigest()):
        x = r["lines"][r[US]["lines_that_slip"][0]]
        if r["family"] in {c["family"] for c in cases}:
            continue
        cases.append({"bill": r["page"], "family": r["family"], "line": r[US]["lines_that_slip"][0] + 1, "printed": x["printed"], "Patram_read": x["patram"]["read"], "OCR_read": x["ocr"]["read"],
                      "what_happened": {"Patram": x["patram"]["kind"], "OCR": x["ocr"]["kind"]}})
    first = [next(c for c in cases if c["family"] == worst)] if any(c["family"] == worst for c in cases) else []
    out["worst"] = {"family_with_most_slips_per_batch": {"family": worst, **big[worst]}, "family_with_most_work_per_line": {"family": much, **big[much]},
                    "three_failures": {"rule": "one bill of the worst family, then the first bills with a slip in the order of the SHA-256 of their names, one of each family", "bills": [*first, *(c for c in cases if c not in first)][:3]},
                    "families_where_Aushank_has_more_slips_than_a_rival": {z: sorted(f for f, v in big.items() if v["slips"][US] > v["slips"][z]) for z in RIVALS}}

    stops = {z: sum(r[z]["false_stops"] for r in rows) for z in (*RIVALS, US)}
    out["review"] = {z: {"lines_to_look_at": mine[z][1], "for_100_bills": round(100 * mine[z][1] / len(rows), 1), "for_100_lines": round(100 * mine[z][1] / n, 2), "bills_with_any_work": sum(r[z]["work"] > 0 for r in rows),
                         "bills_to_count_whole": sum(r[z]["page_to_count"] for r in rows), "false_STOP": stops[z]} for z in (*RIVALS, US)}
    count = [r for r in rows if r[US]["page_to_count"]]
    out["review"]["of the work of Aushank, lines of bills to be counted"] = sum(r[US]["work"] for r in count)

    left = {}
    for z in RIVALS:
        now, runs = out["bill_by_bill"][z], {}
        for f in sorted({r["family"] for r in rows}):
            x = [r for r in rows if r["family"] != f]
            runs[f] = {q: compare(x, lambda r: r[US][q], lambda r: r[z][q]) for q in ("slips", "work")}
        left[z] = {q: {"all_bills": now[q]["difference_per_100"], "lowest": min(v[q]["difference_per_100"] for v in runs.values()), "highest": max(v[q]["difference_per_100"] for v in runs.values()),
                       "verdict_on_all_bills": now[q]["verdict"], "verdict_changes_without": {f: v[q]["verdict"] for f, v in runs.items() if v[q]["verdict"] != now[q]["verdict"]}} for q in ("slips", "work")}
    out["without_one_family_at_a_time"] = left

    c = [r["control"] for r in rows]
    flagged = [len(x["stop"]) + len(x["look"]) for x in c]
    out["control_list"] = {"entries_on_the_official_list": rows[0]["list_rows"][0], "entries_on_the_control_list": rows[0]["list_rows"][1], "bills": len(c), "lines_shown": sum(x["lines"] for x in c),
                           "STOP_SALE": sum(len(x["stop"]) for x in c), "CHECK_BY_EYE": sum(len(x["look"]) for x in c), "of_these_no_number_could_be_read": sum(len(x["unread"]) for x in c),
                           "bills_with_a_flagged_line": sum(f > 0 for f in flagged), "bills_to_count_whole": sum(x["count"] for x in c),
                           "extra_questions_of_the_product_on_other_lines": sum(len(x["asks"]) for x in c), "bills_that_only_the_extra_questions_send_to_a_count": sum(x["asks_count"] for x in c),
                           "bills_with_nothing_to_do": sum(not (f or x["count"] or x["asks"] or x["asks_count"]) for f, x in zip(flagged, c)),
                           "wrong_STOP": [r["page"] for r in rows if r["control"]["stop"]],
                           "note": "Rows of plain OCR that the reader had set aside are not part of this count, so the page can ask a little more"}
    u = [(r, r["new_list"]) for r in rows if "new_list" in r]
    hit = [(r, x) for r, x in u if x["hit"]]
    counted = [(r, x) for r, x in u if not x["hit"] and (x["count"] or x["asks_count"])]
    asked = [(r, x) for r, x in u if not x["hit"] and not (x["count"] or x["asks_count"]) and set(x["asks"]) - set(r["control"]["asks"])]
    lost = [(r, x) for r, x in u if not x["hit"] and not (x["count"] or x["asks_count"]) and not set(x["asks"]) - set(r["control"]["asks"])]
    new = lambda r, x: (set(x["stop"]) | set(x["look"])) - set(r["control"]["stop"]) - set(r["control"]["look"]) - set(x["hit"])      # noqa: E731
    gone = [r for r, x in u if (set(r["control"]["stop"]) | set(r["control"]["look"]) | set(r["control"]["asks"])) - set(x["stop"]) - set(x["look"]) - set(x["asks"])]
    out["new_list_on_stored_readings"] = {"bills": len(u), "model_calls": 0, "batch_found": len(hit), "with_STOP_SALE": sum(bool(set(x["hit"]) & set(x["stop"])) for _, x in hit), "with_CHECK_BY_EYE": sum(not set(x["hit"]) & set(x["stop"]) for _, x in hit),
                                          "not_found_but_an_extra_question_is_asked": len(asked), "not_found_but_the_bill_was_to_be_counted_anyway": len(counted), "not_found_and_nobody_is_asked": len(lost),
                                          "other_lines_newly_flagged": sum(len(new(r, x)) for r, x in u), "open_questions_that_disappeared": len(gone),
                                          "bills_not_found": [{"bill": r["page"], "family": r["family"], "batch": x["batch"]} for r, x in lost],
                                          "note": "One batch for each bill, chosen by the fingerprint of the bill's name. Threshold and questions as in the product"}
    out["for_the_page"] = page_facts_for_the_app(out)
    out["each_bill"] = {r["page"]: {"family": r["family"], "quality": r["quality"], "slips": {z: [i + 1 for i in r[z]["lines_that_slip"]] for z in (*RIVALS, US) if r[z]["lines_that_slip"]}, "work": {z: r[z]["work"] for z in (*RIVALS, US) if r[z]["work"]}} for r in rows}
    return json.loads(json.dumps(out))


def page_facts_for_the_app(o: dict) -> list[dict]:
    f, g, m, v = o["reading_of_the_batch_number"], o["recovered_and_newly_missed"], "results/v3/eligible.json", "results/lab/contribution.json"
    b, c, u = o["at_the_same_work"]["slips"], o["control_list"], o["new_list_on_stored_readings"]
    say = lambda text, value, of, kind, source: {"text": text, "value": value, "of": of, "kind": kind, "source": source}                    # noqa: E731
    return [say("batches would slip past Aushank, each put on the list once. Patram alone with the same tolerance lets 100 through, plain OCR 93", o["slips_and_work"][US][0], o["batches"], "registered", m),
            say("batch numbers were read rightly by Patram and wrongly by plain OCR", f["only Patram right"], f["lines"], "described", m),
            say("batch numbers were read rightly by plain OCR and wrongly by Patram", f["only OCR right"], f["lines"], "described", m),
            say("of the batches that Patram alone lets through are found when both readers are compared", g[BEST]["recovered_by_Aushank"], g[BEST]["slips_of_the_rival"], "exploratory", v),
            say("lines have to be looked at although nothing is wrong with them. Patram alone with the same tolerance asks for 25", o["slips_and_work"][US][1], o["lines"], "registered", m),
            say("batch numbers were misread by both readers. Every batch that slips past Aushank is one of these", f["both wrong"], f["lines"], "described", m),
            say("stored bills showed their batch when a list with it arrived later, without a new photo and without a model", u["batch_found"], u["bills"], "exploratory", v)]


def compute() -> dict:
    keep = os.environ.get("LAB_CONTRIBUTION_CACHE")                               # finished bills, while the summary is worked on. Never used by reproduce.py
    if keep and Path(keep).exists():
        return summary(json.loads(Path(keep).read_text(encoding="utf-8")))
    rows = bills()
    if keep:
        Path(keep).write_text(json.dumps(rows), encoding="utf-8")
    return summary(rows)


def main() -> int:
    import reproduce
    if sys.argv[1:] not in ([], ["--check"]):
        sys.exit(__doc__)
    if "--check" in sys.argv:
        os.environ.pop("LAB_CONTRIBUTION_CACHE", None)
    with tempfile.TemporaryDirectory() as d:
        out = Path(d) / "x.json"
        reproduce.job("lab_contribution", out, False, False)
        new = json.loads(out.read_text(encoding="utf-8"))
    if "--check" in sys.argv:
        n, bad = reproduce.differ(json.loads(OUT.read_text(encoding="utf-8")), new)
        print(f"{n} values, " + ("all the same" if not bad else f"{len(bad)} DIFFER\n" + "\n".join(bad[:10])))
        return bool(bad)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(new, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in new.items() if k != "each_bill"}, indent=1)[:200], "\nwritten")
    return 0


if __name__ == "__main__":
    sys.exit(main())
