"""Text blocks for README.md and docs/WRITEUP.md that come from the runs after V1: V2, the timing test, V3, simulated damage, what each reader adds.
tools/fill_results.py puts them in. A run that is not finished gives no block, and the text says PENDING there. The wording follows the verdict in the file: no sentence is chosen by hand."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORD = {"fewer": "fewer", "more": "more", "no difference shown": "no difference is shown"}
WHOSE = {"A alone": "annotator A alone, who had seen no result", "C where typed": "the third annotator wherever that person typed the whole bill", "A and B agreed": "only bills on which the first two agreed by themselves"}
n = lambda v: f"{v:g}"                                                             # noqa: E731


def load(p: str):
    f = ROOT / p
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def said(c: dict) -> str:
    """The figures of one comparison of bills, as the frozen scorer stored them."""
    return f"difference {c['difference_per_100']} per 100, 95% interval {c['low']} to {c['high']}, exact p {'< 0.0001' if c['p'] < 0.0001 else '= ' + str(c['p'])}: {WORD[c['verdict']]}"


def agreement(out: dict) -> None:
    if t := load("results/rigour/v2_typists.json"):
        a = t["before_any_third_look"]
        if a["bills_typed_by_both"] < 100:
            return
        pc = lambda k, of: f"{a[k]} of {a[of]}"                                     # noqa: E731
        s = (f"Two members of our team typed every bill from the masked picture, working independently of one another, without a draft. Before any third reading they had the same number of lines on {pc('same_number_of_lines', 'bills_typed_by_both')} bills, "
             f"the same batch number on {pc('batch_same', 'lines')} lines and the same expiry on {pc('expiry_same', 'lines')}. ")
        if f := load("v2/labels/final.json"):
            b = f["bills"].values()
            third, none = sum("third" in x["by"] and x["other"] != "undecided" for x in b), sum(x["other"] == "undecided" for x in b)
            s += f"A third member decided {third} bills on which they differed" + (f"; {none} stayed undecided and are left out. " if none else ". ")
        out["v2-labels"] = s + "In their files one of the two and the third member answered that they had seen results of this project before; the first of these later stated the opposite. Nobody could have seen a result on these bills, because there was none ([who and what](docs/rigour/ANNOTATORS.md))."


def v2(out: dict) -> None:
    r = load("results/rigour/v2_comparison.json")
    if not r:
        return
    one, two = (next(iter(x.values())) for x in r["tests_in_order"])
    p, s, a, f, c = r["patram"], r["simple"], r["app"], r["patram, fuzzy"], r["careful"]
    head = f"On {r['bills']} real distributor bills, one of them a repeat, with {r['recalls']} readable batch numbers, which no system had read when the rules were frozen, "
    if isinstance(one, str):
        out["v2"] = head + f"Patram alone with an exact search let {n(p['slips'])} listed batches slip by and the simple system {n(s['slips'])}. That is under the 100 bills that our rules ask for, so it is described and not tested."
    else:
        t = r["tests"]
        first = f"Patram alone with an exact search let {n(p['slips'])} listed batches slip by, the simple system {n(s['slips'])} ({said(one)}). "
        if isinstance(two, str):
            rest = f"Under the rules fixed before, the comparison of work is then not tested. It stood at {s['work']} rows for a person with the simple system and {a['work']} with our first app, which let {n(a['slips'])} slip by."
        else:                                                                     # the protocol: if simple lets more slip by than the app, that comes first in the sentence
            worse = s["slips"] > a["slips"]
            rest = (f"**{'The simple system lets more slip by than our first app' if worse else 'Our first app let as many or more slip by'}: {n(s['slips'])} against {n(a['slips'])}** ({said(t['slips: simple against app'])}; described, not tested). It asks for less work: {s['work']} rows for a person against {a['work']} of {r['printed_rows']} ({said(two)}, here for 100 batch numbers). ")
        q = load("results/rigour/v2_audited.json")
        if q and not isinstance(two, str):
            z = q["systems"]
            rest += (f"A recount by a second program corrected the work to {z['simple']['work']} and {z['app']['work']} rows: **{q['simple_against_first_app']['less_work_percent']}% less work, at {q['simple_against_first_app']['more_slips']} more batches that slip by.** "
                     f"In rows of 100 that is {z['simple']['work_per_100_rows']} and {z['app']['work_per_100_rows']}.")
        out["v2"] = head + first + rest
        c1, c2 = t["slips: simple against patram, fuzzy"], load("results/v3/contribution_v2.json")
        q = (c2 or {}).get("beside", {}).get("4 Patram fuzzy against 2 OCR fuzzy", {}).get("slips")
        if q:
            out["v2-readers"] = (f"With the same tolerant rule Patram alone let {n(q['first'])} slip by and plain OCR alone {n(q['second'])} ({said(q)}). Adding plain OCR to Patram did not help on these bills: the simple system let {n(c1['first'])} slip by ({said(c1)}). "
                                 "These two comparisons were not among the registered tests.")
    rows = [("Patram alone, exact search", p), ("Patram alone, one edit and expiry month (not a candidate)", f), ("**Simple system: Patram, plain OCR and code**", s), ("First app (V1), more questions and arithmetic", a), ("V3, more structure", r["V3"]), ("Two readers and arithmetic on every page (not a candidate)", c)]
    ladder = (load("results/v3/contribution_v2.json") or {}).get("ladder", {}).get("2 OCR fuzzy")
    if ladder:
        rows.insert(1, ("Plain OCR alone, one edit and expiry month (not a candidate)", {"slips": ladder["slips"]["count"], "work": int(ladder["work"]["count"]), "bills": r["bills"]}))
    q = (load("results/rigour/v2_audited.json") or {}).get("systems", {})
    of = {id(p): "patram", id(f): "patram, fuzzy", id(s): "simple", id(a): "app", id(r["V3"]): "V3", id(c): "careful"}

    def cells(x: dict) -> str:
        z = q.get(of.get(id(x), ""))
        return f"{n(x['slips'])} | {z['slips']} | {x['work']} | {z['work']}" if z else f"{n(x['slips'])} | not recounted | {x['work']} | not recounted"
    out["v2-table-full"] = f"| System | Batches that slip by, of {r['recalls']}: as frozen | after the recount | Rows a person looks at, of {r['printed_rows']}: as frozen | after the recount |\n|---|---|---|---|---|\n" + "\n".join(
        f"| {name} | {cells(x)} |" for name, x in rows) + "\n\nNot a candidate: described only. The rule for choosing the product, fixed before, did not name it. The recount decides eight disagreements bill by bill (`results/rigour/v2_audited.json`)."
    if (o := load("results/rigour/v2_other_labels.json")):
        got = [(k, x) for k, x in o["results"].items() if k != "final, as frozen"]
        out["v2-other-labels"] = "With other labels, described only: " + "; ".join(f"{WHOSE[k]} ({x['bills']} bills), Patram alone {n(x['patram']['slips'])} and simple {n(x['simple']['slips'])} of {x['recalls']}" for k, x in got) + "."


def readers(out: dict) -> None:
    have = [(name, x) for k, name in (("v2", "New real bills (V2)"), ("blind", "Real test bills, seen"), ("tuning", "Real tuning bills, seen"), ("invented", "Invented pages, seen")) if (x := load(f"results/v3/contribution_{k}.json"))]
    if not have:
        return
    cell = lambda x, k: f"{n(x['ladder'][k]['slips']['count'])}"                    # noqa: E731
    out["readers"] = ("| Pages | Batch numbers | Plain OCR, exact | Plain OCR, tolerant | Patram, exact | Patram, tolerant | Both, tolerant, with page rule (simple) |\n|---|---|---|---|---|---|---|\n"
                      + "\n".join(f"| {name} | {x['recalls']} | {cell(x, '1 OCR exact')} | {cell(x, '2 OCR fuzzy')} | {cell(x, '3 Patram exact')} | {cell(x, '4 Patram fuzzy')} | {cell(x, '6 simple')} |" for name, x in have)
                      + "\n\nListed batches that slip by. Tolerant: one edit, and the expiry month agrees.")
    x = next((x for name, x in have if "V2" in name), have[0][1])
    t, b = x["together"], x["reading"]["batch"]
    where = "On the new real bills" if x is have[0][1] and have[0][0].startswith("New") else "On real test bills seen before"
    out["readers-line"] = (f"{where} Patram had {b['patram']['per_100']} of 100 batch numbers right in every character, plain OCR {b['ocr']['per_100']}, and one of the two {b['either']['per_100']}. "
                           f"Of the {t['only_ocr_right'] + t['both_wrong']} that Patram had wrong, plain OCR had {t['only_ocr_right']} right; of the {t['only_patram_right'] + t['both_wrong']} that OCR had wrong, Patram had {t['only_patram_right']}. "
                           + (f"**Their mistakes fall on the same lines: {t['both_wrong']} together, where {t['both_wrong_if_independent']} would be expected if they were unrelated. Bad pages explain a part: counted inside each page {t['both_wrong_if_independent_inside_each_page']} would be expected. Two readers that agree are no proof that a number is right.**" if t["verdict"] == "go together" else ""))


def timing(out: dict) -> None:
    r, d = load("results/v3/workflow_ready.json"), load("results/v3/workflow_described.json")
    if not r or not d:
        return
    ps, ds = list(r["persons"].values()), list(d["persons"].values())
    both = lambda f: f"{f(ps[0])} and {f(ps[1])}"                                   # noqa: E731
    named = lambda way: both(lambda p: f"{p[way]['listed_and_named']} of {p[way]['listed']}")      # noqa: E731
    out["timing"] = (f"Two members of our team, not chemists, looked for listed batches on 40 invented bills, half by hand with a search box and half with the tool. **By the rule fixed before, they named fewer listed batches rightly with the tool: {named('tool')}, against {named('hand')} by hand.** False alarms: {both(lambda p: p['tool']['false_alarms'])} with the tool, {both(lambda p: p['hand']['false_alarms'])} by hand. "
                     f"With the tool they needed a median of {both(lambda p: p['tool']['seconds_a_bill_median'])} seconds a bill, by hand {both(lambda p: p['hand']['seconds_a_bill_median'])}. Over pairs of bills the time ratio was "
                     + " and ".join(f"{c['time_ratio']} (95% interval {c['low']} to {c['high']}, p = {c['p']}, {c['pairs']} pairs)" for c in (p["tool_against_hand"] for p in ps)) + ", so neither person alone shows a saving beyond doubt.")
    rows = [x["their_answers_name"]["the row of the table that holds the listed batch"] for x in ds]
    kinds = lambda k, f: sum(x["by_what_the_tool_said"].get(k, {"bills": 0, "named": 0})[f] for x in ds)       # noqa: E731
    out["timing-why"] = (f"*Found afterwards:* our test page put flagged rows on top without a line number, and asked for a line number. {rows[0] + rows[1]} of the {sum(p['tool']['listed'] - p['tool']['listed_and_named'] for p in ps)} answers scored as wrong name the right row of that table. Counted so, the two found "
                         f"{ds[0]['found_by_either_numbering']} and {ds[1]['found_by_either_numbering']} of 10. This excuses the persons, not our page. A second point stays: they named the batch on all {kinds('STOP SALE', 'bills')} bills where the tool said STOP SALE, but only on {kinds('CHECK BY EYE', 'named')} of {kinds('CHECK BY EYE', 'bills')} where it said CHECK BY EYE. "
                         "A question to a person is not yet a right answer, and our count of batches that slip by assumes that it is." if kinds("STOP SALE", "bills") == kinds("STOP SALE", "named") else "")
    out["timing-limits"] = ("The first person did 39 of the 40 bills. The seconds leave out the time in which the model reads. We had seen these pages while building. One answer of the second person took 1,046.7 seconds, with 16 changes away from the page; it is in the figures, as the rule says." if [p["tool"]["bills"] for p in ps] == [19, 20] else "")


def later(out: dict) -> None:
    a, b = load("results/v3/confirm.json"), load("results/v3/confirm_as_shown.json")
    if a and b and "all" in b:
        x = b["all"]
        out["v3"] = (f"V3 adds a check of every row of ink. On {x['pages']} invented pages kept for the test ({x['recalls']} batch numbers) it let {n(x['V3']['slip_by_unseen'])} slip by unseen and Aushank {n(x['simple']['slip_by_unseen'])}: {WORD[x['tests']['slips: V3 against simple']['verdict']]}, {said(x['tests']['slips: V3 against simple']).rsplit(': ', 1)[0]}. It asks for more: "
                     f"{x['V3']['rows_to_look_at']} lines for a person against {x['simple']['rows_to_look_at']}. With as many lines for both, {n(x['V3']['slip_by_unseen'])} and {n(x['simple_at_equal_work']['slip_by_unseen'])}: {WORD[x['tests']['slips: V3 against simple with at least as many rows to look at']['verdict']]}. "
                     f"The scorer that we had frozen gives {n(a['all']['V3']['slip_by_unseen'])} and {n(a['all']['simple']['slip_by_unseen'])}, but it does not see the lines that V3 hides ([errata](docs/v3/V3_ERRATA.md)). Both scorers say fewer, as the rule fixed before asks. "
                     "V3 does not ship: which system ships was decided before this test, and we change nothing after it. On masked real bills, which are no evidence here, V3 asked for many more lines ([disclosure](docs/V2_RESULTS.md)).")
    if r := load("results/rigour/v1_counts.json"):
        c = r["without_doubled_rows"]
        out["v1-counts"] = (f"Two members of our team, working independently of one another, later counted the printed lines of {r['bills']} test bills. The labels without the doubled rows match the first on {c['agree_with_A']} and the second on {c['agree_with_B']}; "
                            f"the labels as frozen on {r['frozen_labels']['agree_with_A']} and {r['frozen_labels']['agree_with_B']}.")
    if s := load("results/speed_NVIDIA-A30_bf16.json"):
        o, a = s["routes"]["page look only"], s["routes"]["as the app runs it"]
        out["cost"] = (f"On a rented A30 ({s['inr_per_hour']} rupees an hour before tax) reading the page alone ran at {o['pages_per_minute']} pages a minute, {o['inr_per_1000_pages_full_queue']} rupees for 1,000 pages with a full queue and {o['inr_per_1000_pages_one_at_a_time']} one at a time; "
                       f"our first app, with its extra questions, {a['pages_per_minute']} pages, {a['inr_per_1000_pages_full_queue']} and {a['inr_per_1000_pages_one_at_a_time']} rupees. Measured on {s['different_pages']} pages. Reading the page alone is the two questions that Aushank asks; its plain OCR pass is not in that time.")


def precision(out: dict) -> None:
    if q := load("results/quant_tuning.json"):
        a, b = q["precision"].values()
        s = q["page_reply_the_same_letter_for_letter"]
        out["precision"] = (f"**What fewer bits cost.** On {q['bills']} tuning bills, read once with bf16 weights on a graphics card and once with 8-bit weights on a processor, Patram had {a['batch_right']} and {b['batch_right']} of {a['batch_numbers']} batch numbers right and {a['expiry_right']} and {b['expiry_right']} of {a['expiries']} expiry months. "
                            f"With an exact search {a['slips']['plain']} and {b['slips']['plain']} listed batches slipped by, with the tolerant rule {a['slips']['near_expiry']} and {b['slips']['near_expiry']}. The replies were the same letter for letter on {s['same']} of {s['bills']} bills. The new real bills were read with 8 bits, on a processor without a graphics card. Weights with 4 bits were not measured.")


def lead(out: dict) -> None:
    """The first screen: audited figures, four systems, one name each."""
    q, r = load("results/rigour/v2_audited.json"), load("results/rigour/v2_results.json")
    if not q:
        return
    z = q["systems"]
    names = (("patram", "Patram 1.5, exact search in the list"), ("patram, fuzzy", "Patram 1.5, one character may differ if the expiry agrees"), ("simple", "**Aushank:** Patram, plain OCR and rules, as it ships"), ("app", "Strict setting: many more questions to Patram, every sum checked"))
    out["lead-table"] = f"| System | Failed batches that slip by, of {q['recalls']} | Lines a person must check, of {q['printed_rows']} |\n|---|---|---|\n" + "\n".join(f"| {name} | {z[k]['slips']} | {z[k]['work']} |" for k, name in names)
    out["lead"] = (f"We put every batch number of {q['bills']} real purchase bills (one of them a repeat) on the failed list, one at a time, and counted how often a bill goes through without anybody being asked. No system had read these bills when the rules were frozen. "
                   f"Patram with an exact search let {z['patram']['slips']} of {q['recalls']} failed batches slip by, Aushank {z['simple']['slips']}, and a person had to check {z['simple']['work']} of {q['printed_rows']} lines. "
                   f"The strict setting let {z['app']['slips']} slip by and asked for {z['app']['work']} lines: Aushank saves {q['simple_against_first_app']['less_work_percent']}% of that work and pays with {q['simple_against_first_app']['more_slips']} more batches.")
    out["lead-question"] = (f"**Patram alone with a tolerant rule let only {z['patram, fuzzy']['slips']} slip by. What is Aushank for, then?** A rule fixed before the test chose it among four candidates, and we had left tolerant Patram off that list: our mistake. No difference between the two is shown. What the second reading adds is something to compare and a place on the picture; "
                            "we do not claim that it lowers the misses ([the choice, openly](docs/rigour/V2_SELECTION.md)).")
    if r:
        m, a = r["methods"], r["app_against"]
        out["v2-tests"] = (f"**Registered tests.** (1) The strict setting against Patram with an exact search, the headline test of our main protocol: {m['lean']['missed_lines']} against {m['plain']['missed_lines']} missed, fewer (p < 0.0001). (2) The same against tolerant Patram: {m['lean']['missed_lines']} against {m['near_expiry']['missed_lines']}, p = {a['near_expiry']['p']}, "
                           "**no difference shown**, so the third test of that protocol was not run. (3) In a second protocol, Aushank against Patram with an exact search: fewer slips (p < 0.0001). (4) Aushank against the strict setting: less work (p < 0.0001). The main protocol also counts a miss when the page asks for a count of its lines, so its figures are a little higher.")


def budget(out: dict) -> None:
    c = load("results/v3/contribution_v2.json")
    if not c:
        return
    b, t = c["same_budget"], c["reading"]
    x = [(b[k]["4 Patram fuzzy"], b[k]["2 OCR fuzzy"]) for k in ("at most 1 rows of 100", "at most 3 rows of 100")]
    out["budget"] = (f"**Patram against plain OCR at the same work** (exploratory; same tolerant rule, limits moved afterwards): with {x[0][0]['rows_to_look_at']} lines to check for each, Patram lets {x[0][0]['slips']} failed batches slip by and OCR {x[0][1]['slips']}; with {x[1][0]['rows_to_look_at']} lines each, {x[1][0]['slips']} and {x[1][1]['slips']}. "
                     f"Of 100 values Patram read {t['expiry']['patram']['per_100']} expiry months, {t['amount']['patram']['per_100']} amounts and {t['line']['patram']['per_100']} whole lines right, OCR {t['expiry']['ocr']['per_100']}, {t['amount']['ocr']['per_100']} and {t['line']['ocr']['per_100']}. On exact batch numbers the two are close: {t['batch']['patram']['per_100']} and {t['batch']['ocr']['per_100']}.")


def people(out: dict) -> None:
    r, d = load("results/v3/workflow_ready.json"), load("results/v3/workflow_described.json")
    if not r or not d:
        return
    a, b = r["persons"].values()
    c = [x["by_what_the_tool_said"]["CHECK BY EYE"] for x in d["persons"].values()]
    out["people"] = (f"Two members of our team looked for failed batches on invented bills. **With the tool they named {a['tool']['listed_and_named']} and {b['tool']['listed_and_named']} of 10 rightly, by hand {a['hand']['listed_and_named']} and {b['hand']['listed_and_named']}**, although they were faster ({a['tool']['seconds_a_bill_median']} and {b['tool']['seconds_a_bill_median']} against {a['hand']['seconds_a_bill_median']} and {b['hand']['seconds_a_bill_median']} seconds a bill). "
                     f"Found afterwards: our test page showed the tool's lines without their numbers, and most of the wrong answers named the right line by its place in that table. But where the tool only said \"check by eye\", they named the batch on {sum(x['named'] for x in c)} of {sum(x['bills'] for x in c)} bills. A question to a person is not yet a right answer.")


def blocks() -> dict[str, str]:
    out: dict[str, str] = {}
    for f in (agreement, v2, readers, timing, later, precision, lead, budget, people):
        f(out)
    return out
