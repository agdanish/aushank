#!/usr/bin/env python3
"""Write results into README.md and docs/WRITEUP.md between markers, straight from the result files. Numbers are never typed by hand.

  python tools/fill_results.py            blocks: <!-- fill:NAME --> ... <!-- /fill -->
  python tools/fill_results.py --final    the same on the last day: what was never measured says so in words. The main results never do: they stay PENDING
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

from aushank import rules                                                       # noqa: E402
import eligible_blocks                                                          # noqa: E402
import final_blocks                                                             # noqa: E402

MAIN, APP = ["plain", "abstains", "confidence", "lookalike", "near_expiry", "near_or_unsure", "ocr", "ocr_part", "disagree", "edits_all", "near_or_unsure_all", "part_all", "aushank", "lean"], "lean"        # lean is the route the app runs
NAMES = {"bills": "Real distributor bills", "phone": "Phone photos of printed test bills", "lists": "Official list pages", "synthetic": "Invented bills, unseen"}
PENDING = "_PENDING: not measured yet._"
NOT_DONE = {"speed": "Speed and cost on a stated GPU were not measured.", "quant": "What 4-bit weights cost in accuracy was not measured.", "agreement": "No second live pass was made, so we cannot say how repeatable the numbers are.",
            "second": "The second analysis, on invented bills, was not made.", "figure": "", "benchmark": "The public benchmark was not run.", "benchmark-line": "The public benchmark was not run."}
PARTS = (("enlarged strips and spelling", "doubt_page", "patram_only"), ("the OCR witness", "patram_only", "aushank"), ("the doubt model, against one allowed edit on the same looks", "edits_all", "aushank"),
         ("the doubt model, against a simple rule that also looks for a part of the number", "part_all", "aushank"),
         ("the doubt model, against the strongest simple rule on the same looks", "near_or_unsure_all", "aushank"),
         ("Patram's token probabilities", "no_probabilities", "aushank"))


def parts(x: dict) -> str:
    """What every part added, from the ablation rows. A part that did not help is named."""
    m, said, idle = x["methods"], [], []
    for name, without, with_ in PARTS:
        if without in m and with_ in m:
            a, b = m[without], m[with_]
            said.append(f"{name} {a['missed_per_100']} ({a['eye_checks_per_100']}), then {b['missed_per_100']} ({b['eye_checks_per_100']})")
            if b["missed_per_100"] >= a["missed_per_100"]:
                idle.append(name.split(",")[0])
    if not said:
        return ""
    return (f"Failed batches missed per 100, with eye checks per 100 innocent lines in brackets, without and then with each part: {'; '.join(said)}. "
            + (f"On these bills {' and '.join(idle)} did not lower the misses. " if idle else "Every part lowered the misses here. ") + "Differences of one or two lines can be chance.")


def shown(bill: str) -> bool:
    """May a number of this bill stand in a public text? Only if it passed the privacy check (tools/public_filter.py)."""
    f = ROOT / "results/rigour/v1_gate.json"
    return not f.exists() or not bill.startswith(("blind-", "bill-", "hold-")) or json.loads(f.read_text(encoding="utf-8"))["pages"].get(bill, {}).get("pass") is True


def wrong(x: dict) -> str:
    """The causes of the missed batches, most frequent first, with one example from a bill that may be shown."""
    f, by = x["failures"], {}
    if not f:
        return "On these bills no mock recall was missed. The upper limits in the results say how much that proves."
    for k in f:
        by.setdefault(k["why"], []).append(k)
    said = []
    for why, k in sorted(by.items(), key=lambda t: -len(t[1])):
        e = next((e for e in k if any(e["read"].values()) and shown(str(e.get("doc_id")))), None) if why == "misread" else None
        read = "` or `".join(list(dict.fromkeys(v for v in e["read"].values() if v and v != e["batch"]))[:2]) if e else ""
        said.append(f"{len(k)} " + ("misread" + (f", for example `{e['batch']}` read as `{read}`" if read else "") if why == "misread" else "on a skipped line without a warning" if why == "line skipped" else "on a skipped line of a page that carried the mark"))
    return f"Of {x['methods'][APP]['lines']} batches put on the list one by one, {len(f)} slipped through: {'; '.join(said)}. All of them are in `results/summary.json` under `failures`."


def verdicts(p: dict) -> tuple[str, str]:
    """The comparison that decides, and the five beside it, in the words of docs/TEST_PLAN.md, section 4.4."""
    from aushank import evaluation as ev                              # only where it is needed: the rest of this script runs on plain Python
    u = p["methods"][APP]
    main = f"{ev.sentence(u, 'near_expiry')} {ev.regrouped_sentence(p.get('by_supplier'), 'supplier')}".strip()
    rest = [ev.sentence(u, k) for k in ev.AGAINST[1:] if k in u["against"]]
    gone = len(ev.AGAINST) - 1 - len(rest)
    return main, " ".join(["Five more comparisons were fixed before the run. \"Fewer\" is written only if it holds after Holm's adjustment for all five.", *rest, *([f"{gone} of the five could not be made; in the adjustment they count as failed."] if gone else []),
                           ev.every_rule_sentence(u), ev.described_sentence(u)]).strip()


def silent(x: dict, name: str, table: bool) -> str:
    """Where Patram is silently wrong, and what catches it (section 4.3). ``table``: with the signals on the batch numbers."""
    from aushank import riskcover
    f = x["fields"].get("batch")
    on = f"On {f['bills'] if f else 0} {NAMES[name][:1].lower() + NAMES[name][1:]}" + ("" if x["split"] in rules.TEST else f" (split `{x['split']}`, not a test)")
    if not f:
        return ""
    said = riskcover.silent_sentence(f)
    L = [f"{on} {said[:1].lower() + said[1:]}"]
    if table and f["signals"]:
        few = f["all_wrong"] < riskcover.FEW
        L += ["", "| What flags a batch number for a person | Flagged per 100 | Wrong ones caught |", "|---|---|---|"] if not few else ["", f"Only {f['all_wrong']} batch numbers were wrong or empty, so these are counts.", "", "| What flags a batch number for a person | Flagged | Wrong ones caught |", "|---|---|---|"]
        L += [f"| {v['label']}{'' if v.get('more_than_chance', True) else ' (not shown to beat flagging at random)'} | {v['flagged'] + v['rows_added'] if few else v['flagged_per_100']} | {v['caught']} of {v['wrong']} |" for v in f["signals"].values()]
        L.append("")
    if x.get("matcher"):
        L.append(riskcover.matcher_sentence(x["matcher"]))
    if name == "bills" and x.get("test"):
        L.append(riskcover.test_sentence(x["test"]))
    return "\n".join(L) if table else " ".join(L)


def second(x: dict) -> str:
    """The same comparison on invented bills (section 4.2)."""
    from aushank import evaluation as ev
    u, r = x["methods"][APP], x["methods"]["near_expiry"]
    return (f"The same comparison on {x['pages']} invented bills ({x['lines']} lines" + ("" if x["split"] in rules.TEST else f", split `{x['split']}`, not a test") + f"): Aushank, as the app runs it, missed {u['missed_per_100']} of 100 failed batches at {u['eye_checks_per_100']} eye checks per 100 innocent lines, "
            f"one look by Patram with fuzzy matching and expiry {r['missed_per_100']} at {r['eye_checks_per_100']}. {ev.sentence(u, 'near_expiry', ' on invented bills')} {ev.SECOND_LIMIT} {ev.regrouped_sentence(x.get('by_layout'), 'layout')}")


def load(p: str):
    f = ROOT / p
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def placed(text: str, name: str) -> str:
    """Links are written from the top of the repository; a page in docs/ needs them from there."""
    return re.sub(r"\]\((?!https?://|\.\./|#)(docs/)?", lambda m: "](" if m[1] else "](../", text).replace('src="docs/', 'src="') if name.startswith("docs/") else text


def blocks() -> dict[str, str]:
    s, out = load("results/summary.json"), {}
    if s and (why := rules.not_the_report(s)):
        sys.exit(f"results/summary.json is not the report: {why}. It must never reach public text.")
    sets = s["sets"] if s else {}
    if (ROOT / "docs/figures/app.jpg").exists():
        pretend = (load("app/samples/recorded_with.json") or {}).get("simulated", True)
        out["picture"] = ('<img src="docs/figures/app.jpg" width="900" alt="The app: an invented bill with one marked line, both readings of every line in the table, and beside them the enlarged print, the signs of both readers under the entry of the failed list, and the question to the person'
                          + (' (placeholder reply, not from Patram)">\n\n*The screenshot shows a placeholder reply, not one of Patram.*' if pretend else '">'))
    held = any((ROOT / "results/recordings").glob("*.jsonl*")) if (ROOT / "results/recordings").exists() else False
    out["recorded"] = "No GPU needed. The replies of the model are recorded in this repository." if s and held else \
        "**Not yet: no reply of Patram is recorded here, so `evaluate.py` has nothing to score, and the sample bills of the app show simulated replies.** `python scripts/real_readings.py` does run today."
    first = next((n for n in NAMES if n in sets), None)
    if first:
        x = sets[first]
        r, u = x["methods"]["near_expiry"], x["methods"][APP]
        decides = first in ((s.get("primary") or {}).get("sets") or []) or first == "synthetic" and s.get("second")      # official list pages are described and decide nothing
        v = (u.get("against") or {}).get("near_expiry") or {}
        said = v.get("verdict") if decides else None
        word = "not fewer missed batches" if u["missed_per_100"] >= r["missed_per_100"] else "fewer missed batches" if said == "fewer" and not v.get("as_few_at_our_eye_checks") else "fewer missed batches, but at no more eye checks than ours the other rule, with its threshold picked after the fact, misses as few or fewer" if said == "fewer" else "fewer missed batches on these pages, but the tests do not rule out that there is no difference"
        out["headline"] = (f"On {x['bills']} {NAMES[first].lower()} ({x['lines']} lines), one look by Patram with fuzzy matching and expiry missed **{r['missed_per_100']}** of 100 failed batches. "
                           f"Aushank, as the app runs it, missed **{u['missed_per_100']}** (95% interval {u['missed_low']} to {u['missed_high']}), at {u['eye_checks_per_100']} eye checks per 100 innocent lines "
                           f"against {r['eye_checks_per_100']}: {word}, difference {u.get('vs_reference')} (interval {u.get('vs_low')} to {u.get('vs_high')}). "
                           f"A skipped line counts as missed even when the page was marked \"a line may be missing\": {u['missed_on_marked_pages_per_100']} of the {u['missed_per_100']} are of that kind, "
                           f"and {u['count_bills_per_100']} of 100 pages carried the mark.")
        if p := s.get("primary"):
            r, u = p["methods"]["near_expiry"], p["methods"][APP]
            verdict, out["others"] = verdicts(p)
            carried = f" Eye checks per 100 innocent lines: {u['eye_checks_per_100']} against {r['eye_checks_per_100']}; {u['count_bills_per_100']} of 100 pages also carried the mark \"a line may be missing\"."
            if p["sets"] == [first]:                                          # the headline has just given the eye checks
                out["primary"] = "That is the one comparison we had fixed before the run. " + verdict
            else:
                out["primary"] = (f"The one comparison that we had fixed before the run is made on {' and '.join(NAMES[n][:1].lower() + NAMES[n][1:] for n in p['sets'])} ({p['pages']} pages, {p['lines']} lines): Aushank, as the app runs it, missed "
                                  f"{u['missed_per_100']} of 100 failed batches, one look by Patram with fuzzy matching and expiry {r['missed_per_100']}. {verdict}{carried}")
        if x := s.get("second"):
            out["second"] = second(x)
        for block, table in (("silent", True), ("silent-line", False)):
            if t := [y for n in NAMES if n in ("bills", "synthetic") and (x := (s.get("silent") or {}).get(n)) and (y := silent(x, n, table))]:
                out[block] = "\n\n".join(t)
        for n, x in sets.items():
            L = ["| Method | Missed per 100 mock recalls | of these on a page marked \"a line may be missing\" | Pages marked so, per 100 | Eye checks per 100 innocent lines | Bills with a miss |", "|---|---|---|---|---|---|"]
            for m in MAIN:
                v = x["methods"].get(m)
                if v:
                    b = "**" if v["kind"] == "ours" else ""
                    L.append(f"| {b}{v['label']}{b} | {b}{v['missed_per_100']}{b} ({v['missed_low']} to {v['missed_high']}) | {v['missed_on_marked_pages_per_100']} | "
                             f"{'never warns' if v['count_bills_per_100'] is None else v['count_bills_per_100']} | {v['eye_checks_per_100']} | {v['bills_escaped']} of {v['bills']} |")
            out[f"table-{n}"] = f"**{NAMES[n]}**, {x['bills']} pages, {x['lines']} lines, split `{x['split']}`\n\n" + "\n".join(L)
            f = x["fields"]
            cols = [c for c in ("product", "batch", "expiry", "qty", "amount", "lines_found") if any(c in v for v in f.values())]      # on real bills only batch and expiry are checked
            out[f"fields-{n}"] = "| Read correctly, % | " + " | ".join(c.replace("_", " ") for c in cols) + " |\n|---|" + "---|" * len(cols) + "\n" + "\n".join(
                f"| {k} | " + " | ".join(str(v.get(c, "")) for c in cols) + " |" for k, v in f.items())
        if first == "bills" and sets[first].get("labels"):
            out["labels"] = "Batch and expiry labels of the test bills: " + "; ".join(f"{k} ({n} bills)" for k, n in sorted(sets[first]["labels"].items(), key=lambda t: -t[1])) + "."
        if a := parts(sets[first]):
            out["parts"] = a
        if "failures" in sets[first]:
            out["wrong"] = wrong(sets[first])
        if (ROOT / f"docs/figures/tradeoff-{first}.svg").exists():
            out["figure"] = f"![Failed batches missed against lines that a person must check](docs/figures/tradeoff-{first}.svg)"
        v = sets[first]["methods"][APP]
        out["limit"] = (f"Upper limit on bills like these, 95% confidence: at most {v['mean_loss_upper']}% of a bill's lines missed on average; at most {v['bills_escaped_upper']}% of bills with any miss."
                        + (f" Of 100 lines that are not on the list, {v['false_stops_per_100']} got STOP SALE by mistake." if "false_stops_per_100" in v else ""))
    b = ((s or {}).get("benchmarks") or {}).get("pharmacy_invoices", {}).get("blind")
    if b:
        rows = [(v["right"], f"| {'**' if v['kind'] == 'ours' else ''}{k}{'**' if v['kind'] == 'ours' else ''} | {'OCR text' if k.startswith('Plain OCR') else 'the picture'} | {v['right']} | {v['low']:.0f} to {v['high']:.0f} |")
                for k, v in b["readers"].items()] + [(n, f"| {m} | OCR text | {n} | |") for m, n in b["leaderboard"].items()]
        out["benchmark"] = (f"**Public benchmark: [real Indian pharmacy invoices](https://huggingface.co/datasets/rajdeepsingh67/indian-pharmacy-invoices)**, blind split, {b['lines']} labelled medicine lines, "
                            f"scored by the benchmark's own rule: name, strips and amount all right\n\n| Reader | Input | Lines right of {b['lines']} | 95% interval |\n|---|---|---|---|\n"
                            + "\n".join(x for _, x in sorted(rows, key=lambda t: -t[0])))
        one, ours, (best, top) = b["readers"].get("Patram, one look"), next(v for v in b["readers"].values() if v["kind"] == "ours"), max(b["leaderboard"].items(), key=lambda t: t[1], default=("no published result", 0))
        vs = b["paired"].get("Patram, one look", {}).get(best)
        out["benchmark-line"] = (f"On the public benchmark of real Indian pharmacy invoices (blind split, {b['lines']} medicine lines) one look by Patram read {one['right']} lines right and Aushank {ours['right']}. "
                                 f"The best result on its leaderboard is {top}, by {best}, which was given OCR text."
                                 + (f" Line by line, Patram alone was right on {vs['only_this_reader']} lines that {best} missed and wrong on {vs['only_the_other']} that it got right (exact McNemar p = {vs['p']})." if vs else ""))
    if ((s or {}).get("benchmarks") or {}).get("receipts"):
        x = s["benchmarks"]["receipts"]
        L = ["| Rows of the receipt | Found, % | Pages with a skipped row | noticed | unnoticed | Complete pages confirmed |", "|---|---|---|---|---|---|"]
        L += [f"| {k} | {v['rows_found_percent']} | {v['pages_with_a_skipped_row']} | {v['noticed']} | {v['unnoticed']} | {v['confirmed']} of {v['complete_pages']} |" for k, v in x["rows_check"].items()]
        one, ours = x["rows_check"]["Patram, one look"], x["rows_check"]["Aushank, all looks"]
        out["receipts-line"] = (f"On the public benchmark CORD v2 ({x['pages']} receipt photos, nothing tuned on them) one look by Patram found {one['rows_found_percent']}% of the rows, all looks "
                                f"{ours['rows_found_percent']}%. {ours['pages_with_a_skipped_row']} receipts still had a skipped row, and the arithmetic noticed {ours['noticed']} of them.")
        out["receipts"] = f"**{x['name']}**, {x['pages']} pages, nothing tuned on them\n\n" + "\n".join(L)
    sp = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(ROOT.glob("results/speed_*.json"))]
    sp = [x for x in sp if not x.get("simulated")]
    if sp:
        L = ["| GPU, precision, route | Pages a minute | Response, median / 95th | Rs per 1,000 pages, full queue | Rs per 1,000, one at a time |", "|---|---|---|---|---|"]
        for x in sp:
            for k, v in x["routes"].items():
                L.append(f"| {x['gpu']}, {x['precision']}, {k} | {v['pages_per_minute']} | {v['response_median_s']} / {v['response_p95_s']} s | {v['inr_per_1000_pages_full_queue']} | {v['inr_per_1000_pages_one_at_a_time']} |")
        out["speed"] = "\n".join(L) + f"\n\nList price before tax: Rs {sp[0]['inr_per_hour']} an hour."
    q = {f.parent.name: json.loads(f.read_text(encoding="utf-8")) for f in sorted(ROOT.glob("results/quant/*/summary.json"))}
    q = {k: v for k, v in q.items() if not v.get("simulated") and "bills" in v["sets"]}
    if q:
        L = ["| Precision, same runtime | Batch numbers right, one page look, % | Missed per 100, as the app runs it |", "|---|---|---|"]
        for k, v in q.items():
            b = v["sets"]["bills"]
            L.append(f"| {k} | {b['fields'].get('Patram, page straightened', {}).get('batch', '')} | {b['methods'][APP]['missed_per_100']} |")
        out["quant"] = "\n".join(L)
    a = load("results/rerun/agreement.json")
    if a:
        out["agreement"] = f"The test bills and list pages were read {a.get('how', 'a second time on the same server')}: {a['identical_replies_percent']}% of {a['replies_compared']} replies were identical. " + " ".join(
            f"{NAMES[n]}: {v[APP]['missed_first']} then {v[APP]['missed_second']} missed per 100." for n, v in a["sets"].items() if APP in v)
    r = load("results/public_readings.json")
    if r:                                                             # other teams' recordings of the real model: never mixed with our own results
        sl = list(r["slips"].values())
        tax, other = r["slips"]["GSTIN"], r["slips"]["all other codes"]
        n, share = sum(x["slips"] for x in sl), lambda x, k: round(100 * x[k] / x["slips"])                                                              # noqa: E731
        d, (few, many) = r["direct_count"], r["moved_onto_batch_numbers"]                   # readings as on short codes, and as on tax numbers
        rule = d["rules"]
        who, big = max(d["wrong_by_team"].items(), key=lambda x: x[1])
        left = lambda k: sum(v for x, v in rule[f"{k}, tuned for 3 stops in 100"]["by_team"].items() if x != who)                                        # noqa: E731
        others = sum(x["another_text"] for x in sl)
        tight = {k: [sorted(v[f"{k}, within 3 checks"]["missed_per_100"] for v in t["innocent_line"].values()) for t in (few, many)] for k in ("ours", "token confidence", "token confidence, near numbers first", "edits, least certain first")}
        best = [min(v[t][-1] for k, v in tight.items() if k != "ours") for t in (0, 1)]                # the best simple rule, at the kind of innocent line that is worst for it
        holds = tight["ours"][1][-1] < best[1] and best[0] <= tight["ours"][0][-1]
        out["slips"] = (f"Before our own first run we looked at codes that the real Patram 1.5 read for {r['sources']} other teams, who published the replies ([data](data/public_readings/README.md), `python scripts/real_readings.py`): {r['first_answers']:,} first answers. "
                        f"{n} held a slip, {tax['slips']} of them in tax numbers (GSTIN), which are long. There {share(tax, 'slips_with_a_missing_or_added_character')}% of the slips lost or added a character, in all other codes {share(other, 'slips_with_a_missing_or_added_character')}%. "
                        f"Look-alikes only were {share(tax, 'slips_within_every_look_alike_pair')}% and {share(other, 'slips_within_every_look_alike_pair')}%. Rules that forgive O and 0, I and 1, S and 5, B and 8 cover {share(tax, 'slips_within_four_look_alike_pairs')}% and {share(other, 'slips_within_four_look_alike_pairs')}%. "
                        f"In {others} more answers the model gave another text altogether.\n\n"
                        f"**A direct count.** For {d['codes']:,} of these codes, mostly invoice and patient numbers, text and probabilities were published. Patram read {d['wrong']} of them wrong. We put each printed code on the failed list: does a rule stop at the wrong reading?\n\n"
                        f"| Rule for a code that was read | Wrong readings stopped, of {d['wrong']} | Stopped for nothing, per 100 codes |\n|---|---|---|\n"
                        + "\n".join(f"| {name} | {rule[k]['wrong_codes_stopped']} | {rule[k]['stopped_for_nothing_per_100']} |" for name, k in
                                    (("Exact match", "exact match"), ("O and 0, I and 1, S and 5, B and 8 count as equal", "four look-alike pairs as equal"), ("Every look-alike pair counts as equal", "every look-alike pair as equal"), ("One edit allowed", "up to 1 edit"),
                                     ("Two edits allowed", "up to 2 edits"), ("Patram's lowest token probability", "token confidence, tuned for 3 stops in 100"), ("One edit allowed, or a low token probability", "up to 1 edit or token confidence, tuned for 3 stops in 100"), ("Low token probability, sooner when a listed number is near", "token confidence, near numbers first, tuned for 3 stops in 100"), ("Ours, cautious", "ours, tuned for 1 stop in 100"), ("Ours", "ours, tuned for 3 stops in 100")))
                        + f"\n\nThe settings used on a team's codes come from the other teams, but the idea behind our rule took shape on these same recordings. {big} of the {d['wrong']} wrong readings come from one team. On the {d['wrong'] - big} others ours stops {left('ours')} and the best simple rule {left('token confidence, near numbers first')}, so nothing shows that ours is better. None of these codes is a batch number: this shows how the rules behave, not how good Aushank is on a bill.\n\n"
                        + ("**What this does not show.** " + f"By calculation on {few['batch_numbers']:,} real batch numbers our rule misses fewer failed batches than every simple rule only where Patram errs often. Where it errs seldom, the best simple rule does as well or better "
                        "(`moved_onto_batch_numbers` in `results/public_readings.json`). Which of the two holds on bills, only a test on bills can show." if holds else "**What this does not show.** How the rules do on bills. Only a test on bills can show that."))
        out["slips-line"] = (f"Other teams published {d['codes']:,} codes, mostly invoice and patient numbers, that the real Patram 1.5 had read, {d['wrong']} of them wrong. With each printed code on the failed list, one allowed edit stops at {rule['up to 1 edit']['wrong_codes_stopped']} of the wrong readings, "
                             f"Patram's lowest token probability at {rule['token confidence, tuned for 3 stops in 100']['wrong_codes_stopped']}, the best simple rule that joins the two at {rule['token confidence, near numbers first, tuned for 3 stops in 100']['wrong_codes_stopped']}, our rule at {rule['ours, tuned for 3 stops in 100']['wrong_codes_stopped']}; stopped for nothing: {rule['up to 1 edit']['stopped_for_nothing_per_100']}, "
                             f"{rule['token confidence, tuned for 3 stops in 100']['stopped_for_nothing_per_100']}, {rule['token confidence, near numbers first, tuned for 3 stops in 100']['stopped_for_nothing_per_100']} and {rule['ours, tuned for 3 stops in 100']['stopped_for_nothing_per_100']} per 100 codes. These are not batch numbers and not our runs.")
    if (c := load("results/compare.json")) and (s := c["sets"].get("real")):          # real bills, but tuning pages and plain OCR: said so in the same breath
        m, o = s["methods"], load("results/ocr_on_bills.json") or {}
        others = {k: v for k, v in m.items() if v["kind"] == "baseline"}
        lines = lambda v: round(v["missed_per_100"] * s["batch_numbers"] / 100)                                     # noqa: E731
        easy = others[min(others, key=lambda k: (others[k]["missed_per_100"], others[k]["eye_checks_per_100"]))]    # the best other rule at its own threshold, whichever it is
        best = others[min(others, key=lambda k: others[k]["missed_at"]["3"])]
        pair, own = best["ours_minus_this"]["at_3"], easy["ours_minus_this"]["own_threshold"]
        shown = lambda x, less: "shown to be better" if x["p"] < 0.05 and less else f"not shown to be better, p = {x['p']}"      # noqa: E731
        out["ocr-line"] = (f"On {s['pages']} real bills, plain OCR without Patram read {s['read_right']} of {s['batch_numbers']} batch numbers right. Put on the failed list one by one, exact match missed {lines(m['exact'])} of them, "
                           f"the best of the {len(others)} other rules {lines(easy)}, our matching {lines(m['ours'])} ({shown(own, own['difference'] < 0)}), at {m['exact']['eye_checks_per_100']}, {easy['eye_checks_per_100']} and {m['ours']['eye_checks_per_100']} eye checks per 100 innocent lines. "
                           "These are tuning pages, not a test" + ("." if o and "NOT" not in " ".join(o["labels"]) else ", and no person has checked their labels yet.")
                           + f" With every rule made to send exactly 3 of 100 innocent lines, ours missed {m['ours']['missed_at']['3']} per 100 and the best other rule {best['missed_at']['3']}: {shown(pair, pair['ours'] < pair['other'])}.")
    if o := load("results/ocr_at_scale.json"):
        m = o["methods"]
        rows = [(m["ocr_exact"], "exact match"), (m["ocr"], "fuzzy match with expiry"), (m["ocr_near_or_unsure"], "the strongest simple rule"), (m["ocr_doubt"], "our matching")]
        a = m["ocr_doubt"]["against"]["ocr_near_or_unsure"]
        out["ocr-scale-line"] = (f"The same on {o['batch_numbers']:,} batch numbers of {o['bills']} invented pages, where the labels are exact: missed per 100 were "
                                 + ", ".join(f"{name} {v['missed_per_100']}" for v, name in rows) + ", at "
                                 + ", ".join(str(v["eye_checks_per_100"]) for v, _ in rows) + " eye checks per 100 innocent lines. "
                                 + f"Page by page ours did better than the strongest simple rule on {a['bills_better']} and worse on {a['bills_worse']}: "
                                 + ("shown to be better." if a["p"] < 0.05 and a["bills_better"] > a["bills_worse"] else "not shown to be better."))
    if c := load("results/compare_fresh.json"):
        s = c["sets"]["invented"]
        m = s["methods"]
        others = {k: v for k, v in m.items() if v["kind"] == "baseline"}
        best = min(others, key=lambda k: others[k]["missed_at"]["3"])
        pair = others[best]["ours_minus_this"]["at_3"]
        won = pair["p"] < 0.05 and pair["ours"] < pair["other"]
        low = m["ours"]["missed_at"]["1"], min(v["missed_at"]["1"] for v in others.values())
        out["ocr-scale-line"] = (f"On {s['pages']} invented pages with exact labels ({s['batch_numbers']:,} batch numbers), read by plain OCR without Patram, "
                                 f"every rule was made to send exactly 3 of 100 innocent lines to a person. Failed batches missed per 100 were: our matching {m['ours']['missed_at']['3']}; "
                                 f"the best of the {len(others)} other rules ({others[best]['label'][0].lower() + others[best]['label'][1:]}) {others[best]['missed_at']['3']}; fuzzy match with expiry {m['near_expiry']['missed_at']['3']}; "
                                 f"exact match {m['exact']['missed_at']['3']}. "
                                 + (f"Page by page ours missed fewer than that best rule (p = {pair['p']}), but on pages that we had seen before: before two late changes to our rule the same pages had shown no difference (2.26 against 2.49, p = 0.18). On 300 fresh pages it was 1.85 against 2.40 (p = 0.004). " if won else "Against that best rule no difference is shown. ")
                                 + f"At 1 of 100 ours missed {low[0]} and the best other rule {low[1]}" + (": ours is not better there. " if low[0] >= low[1] else ". ")
                                 + "One part of our rule, for text that OCR takes from the next cell, was switched on after a first run on these pages.")
    return out | final_blocks.blocks() | eligible_blocks.blocks()


if __name__ == "__main__":
    b = blocks()
    if "--final" in sys.argv:
        b = {**{k: f"_{v}_" if v else "" for k, v in NOT_DONE.items()}, **b}
    for name in ("README.md", "docs/WRITEUP.md", "docs/EVALUATION.md", "docs/V1_RESULTS.md", "docs/V2_RESULTS.md"):
        p = ROOT / name
        if p.exists():
            t = re.sub(r"(<!-- fill:([\w-]+) -->\n).*?(<!-- /fill -->)", lambda m: m[1] + placed(b.get(m[2], PENDING), name) + "\n" + m[3], p.read_text(encoding="utf-8"), flags=re.S)
            p.write_text(t, encoding="utf-8")
            print(name, "filled:", ", ".join(x for x in re.findall(r"<!-- fill:([\w-]+) -->", t) if x in b) or "nothing", "| pending:", ", ".join(x for x in re.findall(r"<!-- fill:([\w-]+) -->", t) if x not in b) or "nothing")
