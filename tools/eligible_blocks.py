"""Text blocks from evidence that needs no real trade bill (docs/ELIGIBILITY.md): the registered test on 340 invented pages, the 100 invented pages of the first evaluation, the public benchmark CORD v2, damage, cost and precision on invented bills.
The wording follows the verdicts in the files. A run that is not finished gives no block, and the text says PENDING there."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAMES = (("Patram exact", "Patram 1.5, exact search in the list"), ("Patram tolerant", "Patram 1.5, tolerant rule: one character may differ if the expiry agrees"), ("OCR exact", "Plain OCR, exact search"), ("OCR tolerant", "Plain OCR, tolerant rule"),
         ("Aushank", "**Aushank:** Patram, plain OCR and rules"))
SHORT = {"Patram exact": "Patram with an exact search", "Patram tolerant": "Patram with the tolerant rule", "OCR tolerant": "plain OCR with the tolerant rule", "OCR exact": "plain OCR with an exact search", "Aushank": "Aushank"}
n = lambda v: f"{v:g}"                                                             # noqa: E731
p_ = lambda p: "p < 0.0001" if p < 0.0001 else f"p = {p}"                          # noqa: E731


def load(p: str):
    f = ROOT / p
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def main_test(out: dict, r: dict | None = None) -> None:
    r = r or load("results/v3/eligible.json")
    if not r:
        return
    s, t = r["systems"], r["tests_in_order"]
    a = s["Aushank"]
    left = f" {len(r['not_read'])} of the 340 pages were not read before the time that we had fixed, and are left out." if r["not_read"] else ""
    out["main-table"] = (f"| System | Failed batches that slip by, of {r['recalls']} | 95% interval, per 100 | Lines a person must check, of {r['printed_rows']} |\n|---|---|---|---|\n"
                         + "\n".join(f"| {name} | {n(s[k]['slips']['count'])} | {s[k]['slips']['low']} to {s[k]['slips']['high']} | {n(s[k]['work']['count'])} |" for k, name in NAMES))
    won = [x for x in t if x["verdict"] == "fewer"]
    o, two = s["OCR tolerant"], s["Patram tolerant"]
    same = r["same_budget"]["at most 2 rows of 100"]
    fair = {same[k]["rows_to_look_at"] for k in ("OCR tolerant", "Patram tolerant", "Aushank")}
    out["main"] = (f"We put every batch number of {r['pages']} new invented bills on the failed list, one at a time, and counted how often it goes through without anybody being asked. Nobody had seen these pages, and the rules were fixed before one was scored. "
                   f"**With the same tolerant search, plain OCR alone let {n(o['slips']['count'])} of {r['recalls']:,} slip by, Patram alone {n(two['slips']['count'])}, and both together in Aushank {n(a['slips']['count'])}.** "
                   f"For that a person had to check {n(a['work']['count'])} lines ({a['work']['per_100']} of 100), against {n(o['work']['count'])} and {n(two['work']['count'])}. "
                   + (f"Exploratory, with limits set afterwards so that each asks for {n(fair.pop())} lines: {n(same['OCR tolerant']['slips'])}, {n(same['Patram tolerant']['slips'])} and {n(same['Aushank']['slips'])}. " if len(fair) == 1 else "")
                   + f"Patram with a plain exact search let {n(s['Patram exact']['slips']['count'])} slip by." + left)
    said = []
    for i, x in enumerate(t, 1):
        one, two = x["slips"].split(" against ")
        verdict = {"fewer": "**fewer**", "more": "**more**", "no difference shown": "**no difference shown**"}.get(x["verdict"], x["verdict"])
        said.append(f"({i}) {SHORT[one][0].upper() + SHORT[one][1:]} against {SHORT[two]}: {n(x['first'])} and {n(x['second'])}, difference {x['difference_per_100']} per 100, 95% interval {x['low']} to {x['high']}, {p_(x['p'])}: {verdict}{' (the interval holds zero, and both are needed)' if x['verdict'] == 'no difference shown' and x['p'] < 0.05 else ''}.")
    out["main-tests"] = "**Registered tests, in this order.** " + " ".join(said)
    out["main-short"] = f"{len(won)} of the {len(t)} registered comparisons say fewer: " + "; ".join(f"{SHORT[x['slips'].split(' against ')[0]]} against {SHORT[x['slips'].split(' against ')[1]]} ({p_(x['p'])})" for x in won) + "." if won else "None of the registered comparisons says fewer."
    g, z = r["together"], r["reading"]
    out["main-fields"] = ("| Read right, of 100 | Patram 1.5 | Plain OCR |\n|---|---|---|\n" + "\n".join(f"| {name} | {z[k]['patram']['per_100']} | {z[k]['ocr']['per_100']} |" for k, name in (("batch", "Batch number, every character"), ("expiry", "Expiry month"), ("amount", "Amount"), ("line", "All three on the line"))))
    out["main-errors"] = (f"**Mistakes that both make.** Patram had {g['only_ocr_right'] + g['both_wrong']} batch numbers wrong and plain OCR {g['only_patram_right'] + g['both_wrong']}; {g['both_wrong']} of them on the same lines, where {g['both_wrong_if_independent']} would be expected if the mistakes were unrelated. "
                          f"On {r['both_readers_the_same_wrong_number']} lines both gave the same wrong number. Two readers that agree can both be wrong, and then the tool can be silent.")
    e = (load("results/lab/contribution.json") or {}).get("errors_that_go_together")
    out["main-readers"] = (f"On the new invented bills Patram read {z['batch']['patram']['per_100']} of 100 batch numbers right in every character, plain OCR {z['batch']['ocr']['per_100']}. On {g['only_patram_right'] + g['only_ocr_right']} lines exactly one of the two was wrong. That is what the tool lives on: there it has something to compare. "
                           f"On {g['both_wrong']} lines both were wrong, where {g['both_wrong_if_independent']} would be expected by chance, and on {r['both_readers_the_same_wrong_number']} of these with the same number. Comparing the two shows nothing there."
                           + (f" {e['both_readers_give_the_same_wrong_number'] - e['of_these_same_wrong_numbers_Aushank_lets_through']} of the {e['both_readers_give_the_same_wrong_number']} were still caught, by the tolerant comparison with the list or because the bill had to be counted ([analysis](docs/CONTRIBUTION.md), exploratory)." if e else ""))
    if v := load("results/v3/confirm_as_shown.json"):
        x = v["all"]
        out["structure"] = (f"A stricter design, V3, checks every row of ink. On these bills it let {n(x['V3']['slip_by_unseen'])} batches slip by where Aushank let {n(x['simple']['slip_by_unseen'])} (as that test counts; {n(r['systems']['Aushank']['slips']['count'])} in the main test), and asked for {x['V3']['rows_to_look_at']} lines instead of {x['simple']['rows_to_look_at']}")
    b = r["by_part"]
    out["main-parts"] = ("| Pages | Batch numbers | " + " | ".join(k for k, _ in NAMES) + " |\n|---|---|" + "---|" * len(NAMES) + "\n"
                         + "\n".join(f"| {name}: {x['pages']} pages | {x['recalls']} | " + " | ".join(f"{n(x['systems'][k]['slips']['count'])} / {n(x['systems'][k]['work']['count'])}" for k, _ in NAMES) + " |" for q, name in (("locked", "Twelve ways to fail"), ("reserved", "Everyday layouts, clean and damaged"), ("development", "development")) if (x := b.get(q)))
                         + "\n\nSlips / lines to check.")
    out["main-family"] = ("| Kind of page | Pages | Batch numbers | " + " | ".join(k for k, _ in NAMES) + " |\n|---|---|---|" + "---|" * len(NAMES) + "\n"
                          + "\n".join(f"| {f.replace('_', ' ')} | {x['pages']} | {x['recalls']} | " + " | ".join(f"{n(x[k][0])} / {n(x[k][1])}" for k, _ in NAMES) + " |" for f, x in r["by_family"].items()) + "\n\nSlips / lines to check. Small groups: no comparison inside one row is a test.")
    q = r["same_budget"]
    three = ("OCR tolerant", "Patram tolerant", "Aushank")
    keep = [(k, v) for k, v in q.items() if all(v[m] for m in three)]
    out["main-budget-short"] = ("| A person checks at most | Plain OCR alone | Patram 1.5 alone | **Aushank** |\n|---|---|---|---|\n"
                                + "\n".join(f"| {k.removeprefix('at most ').replace('rows of 100', 'of 100 lines')} | " + " | ".join(f"{n(v[m]['slips'])} slip by ({n(v[m]['rows_to_look_at'])} lines)" for m in three) + " |" for k, v in keep if not k.startswith("at most 10"))
                                + "\n\n**Exploratory, not a registered test.** Tolerant search for all three. Each limit was moved afterwards on these same pages as low as the work allows, so every column is flattered in the same way, and no interval or p value belongs to this table. "
                                  "The registered comparisons above use limits fixed on other pages.")
    out["main-budget"] = ("| Lines to check, at most | " + " | ".join(k for k, _ in NAMES) + " |\n|---|" + "---|" * len(NAMES) + "\n"
                          + "\n".join(f"| {k.removeprefix('at most ').replace('rows of 100', 'of 100')} | " + " | ".join("costs more" if v[m] is None else n(v[m]["slips"]) for m, _ in NAMES) + " |" for k, v in q.items()) + "\n\nSlips when each system's limit is moved afterwards as low as the work allows. Exploratory.")


def seen(out: dict) -> None:
    if not (c := load("results/v3/contribution_invented.json")):
        return
    k = lambda x: (n(c["ladder"][x]["slips"]["count"]), n(c["ladder"][x]["work"]["count"]))                                                    # noqa: E731
    r = [("Patram, exact", *k("3 Patram exact")), ("Patram, tolerant", *k("4 Patram fuzzy")), ("Plain OCR, exact", *k("1 OCR exact")), ("Plain OCR, tolerant", *k("2 OCR fuzzy")), ("Aushank", *k("6 simple")), ("Our first app", *k("7 V1 app"))]
    out["seen-table"] = f"| System | Slips, of {c['recalls']} | Lines to check, of {c['printed_rows']} |\n|---|---|---|\n" + "\n".join(f"| {a} | {b} | {d} |" for a, b, d in r)


def cord(out: dict) -> None:
    c, s = load("results/v3/cord_baseline.json"), load("results/summary.json")
    if not c or not s:
        return
    p, o, u, k = c["patram"], c["ocr rows"], c["ocr words"], s["benchmarks"]["receipts"]["rows_check"]["Patram, one look"]
    out["cord"] = (f"On the public benchmark [CORD v2](https://huggingface.co/datasets/naver-clova-ix/cord-v2) (official test part, {c['receipts']} photographed receipts, {c['rows']} item rows, CC BY 4.0) Patram read {p['price']['right']} of {c['rows']} prices right in the right row, "
                   f"rows made from plain OCR {o['price']['right']}. Even counting every price that stands anywhere in the OCR text, OCR reaches {u['price']['right']}. Name and price together: {p['whole row']['right']} and {o['whole row']['right']}.")
    out["cord-more"] = (f"| CORD v2, of {c['rows']} rows | Patram 1.5, one look | Rows made from plain OCR | Upper limit for OCR |\n|---|---|---|---|\n"
                        f"| Price right | {p['price']['percent']}% ({p['price']['low']} to {p['price']['high']}) | {o['price']['percent']}% ({o['price']['low']} to {o['price']['high']}) | {u['price']['percent']}% |\n"
                        f"| Name right | {p['name']['percent']}% | {o['name']['percent']}% | |\n| Name and price right | {p['whole row']['percent']}% | {o['whole row']['percent']}% | |\n| Rows shown that are no item | {p['rows_that_are_no_item']} | {o['rows_that_are_no_item']} | |\n\n"
                        f"By receipt Patram has more whole rows right on {c['whole row, patram minus ocr rows']['receipts_better']} and fewer on {c['whole row, patram minus ocr rows']['receipts_worse']} ({p_(c['whole row, patram minus ocr rows']['p'])}). "
                        f"Described afterwards, not registered. The OCR program was made while looking at these receipts, which favours OCR. Patram's {p['rows_that_are_no_item']} extra rows are mostly totals and payments, set aside by code in our experiments. "
                        f"On {k['pages_with_a_skipped_row']} receipts Patram left out a printed row; the sums gave it away on {k['noticed']} of them. CORD holds no batch numbers, so it tests reading and the check of sums, not the search in the list.")


def cost(out: dict) -> None:
    s, c = load("results/speed_NVIDIA-A30_bf16.json"), load("results/v3/cost_invented.json")
    if s and c:
        o = s["routes"]["page look only"]
        if m := load("results/v3/eligible.json"):
            d, ask = load("results/v3/robust_coverage.json"), m["systems"]["Aushank"]["work"]["count"]
            out["cost-total"] = (f"**That is the price of reading, not of a service.** The same card rented for a whole day costs {24 * c['inr_per_hour']:.0f} rupees however little is read on it, so shops would have to share one. "
                                 f"People come on top, and we have no price for them: {n(ask)} lines on {m['pages']} invented bills are {1000 * ask / m['pages']:.0f} lines to check for 1,000 bills"
                                 + (f", and on simulated bad pictures {d['damaged']['work']} lines on {d['damaged']['pictures']} pictures are {1000 * d['damaged']['work'] / d['damaged']['pictures']:,.0f}" if d else "") + ".")
        out["cost-invented"] = (f"On a rented {c['gpu']} with {c['precision']} weights ({c['inr_per_hour']} rupees an hour before tax), four requests at a time, the two questions that Aushank asks took a median of {c['response_median_s']} seconds for an invented bill of about eleven lines (95th percentile {c['response_p95_s']}). "
                                f"That is {c['pages_per_minute']} pages a minute and **{c['inr_per_1000_pages']} rupees for 1,000 pages**, worked out from the recorded times of {c['pages']} pages. Start-up, idle time, plain OCR and people are not in it. Short bills of two or three lines ran faster: {o['pages_per_minute']} pages a minute, "
                                f"{o['inr_per_1000_pages_full_queue']} rupees, measured on {s['different_pages']} pages.")


def precision(out: dict) -> None:
    if not (q := load("results/v3/quant_invented.json")):
        return
    a, b = ("bf16, NVIDIA A30", "8 bit, processor")
    f, s = q["fields"], q["slips"]
    out["precision-invented"] = (f"**What fewer bits cost.** The same {q['pages']} invented bills ({q['pages'] + len(q['not_read'])} planned, {len(q['not_read'])} not read by the end fixed beforehand), read with bf16 weights on the A30 and with 8-bit weights on a processor: batch numbers right {f['batch']['right'][a]} and {f['batch']['right'][b]} of {f['batch']['values']}, expiry months {f['expiry']['right'][a]} and {f['expiry']['right'][b]} of {f['expiry']['values']}, "
                                 f"amounts {f['amount']['right'][a]} and {f['amount']['right'][b]} of {f['amount']['values']}. Slips with Aushank {n(s['Aushank'][a])} and {n(s['Aushank'][b])} of {q['recalls']}. Weights with 4 bits, and 8 bits on a graphics card, were not measured.")
    gone, d, w = len(q["not_read"]), f["batch"]['8 bit minus bf16'], s["Aushank"]["8 bit minus bf16"]
    out["precision-coverage"] = (f"**Coverage.** Planned were {q['pages'] + gone} pages, read were {q['pages']}. The other {gone} were not read before the end that had been fixed beforehand, 28 December, 12:30 IST, and are left out. The order was fixed before the first page, so no reply decided what is missing. "
                                 f"On {q['pages_with_the_same_two_replies_letter_for_letter']} of the {q['pages']} pages both replies are the same letter for letter. "
                                 f"8 bits minus bf16, by page: batch numbers right {d['difference_per_100']} per 100 (95% interval {d['low']} to {d['high']}), slips with Aushank {w['difference_per_100']} per 100 ({w['low']} to {w['high']}). "
                                 "A description of a few pages, not a test: no difference shown does not mean that there is none. The bf16 replies had been seen before.") if gone else ""


def damage(out: dict) -> None:
    r = load("results/v3/robust_coverage.json")
    if r:
        out["damage"] = r["sentence"]
        d, u, w = r["damaged"], r["undamaged"], r["worst"]
        out["damage-short"] = (f"On {d['pictures']} simulated bad pictures of 24 invented bills Aushank let {n(d['slips'])} of {d['recalls']:,} batches slip by ({d['slips_per_100']} of 100), although it asked for {d['work']} lines. On the undamaged pictures of the same bills it let {n(u['slips'])} of {u['recalls']} slip by. "
                               f"Worst was strong {w['kind']}: {n(w['simple'][0])} of {w['recalls']}")
        if b := load("results/v3/blur_warning.json"):
            x, m, blur = b["damaged"], b["main_test"], b["by_kind"]["blur strong"]
            left = x["slips"] - x["slips_on_warned_pictures"]
            out["blur-short"] = (f"The app's warning \"This photo is blurred\" came on the pictures of {x['slips_on_warned_pictures']} of these {x['slips']}. "
                                 f"On the pictures of the other {left} it said nothing, so take a sharp, straight photograph of the paper itself")
            out["blur-warning"] = (f"**Does the app notice?** It has one warning about the picture itself, \"This photo is blurred\", with a limit from 25 December that was not changed. It came on {blur['warned']} of {blur['pictures']} strongly blurred pictures, "
                                   f"where {blur['slips_on_warned_pictures']} of the {x['slips']} slips are, on none of the {b['by_kind']['clean']['pictures']} undamaged ones and on {m['warned'] or 'none'} of the {m['pages']} bills of the main test. "
                                   f"On the pictures of the other {left} slips (askew, screen, messenger, low light) it said nothing. The warning asks for a better photograph; it does not make the slips fewer by itself. Looked at after the scoring.")


def timing(out: dict) -> None:
    r = load("results/v3/workflow_ready.json")
    if r:
        a, b = r["persons"].values()
        out["people-short"] = (f"Two members of our team looked for failed batches on invented bills. **With the tool they named {a['tool']['listed_and_named']} and {b['tool']['listed_and_named']} of {a['tool']['listed']} rightly, by hand {a['hand']['listed_and_named']} and {b['hand']['listed_and_named']}**, "
                               f"although they were faster ({a['tool']['seconds_a_bill_median']} and {b['tool']['seconds_a_bill_median']} against {a['hand']['seconds_a_bill_median']} and {b['hand']['seconds_a_bill_median']} seconds a bill).")


def less_kind(out: dict) -> None:
    """The one sentence about masked real bills that stands beside the evidence, because it is less kind to us."""
    if q := load("results/rigour/v2_audited.json"):
        z = q["systems"]
        out["less-kind"] = (f"there Patram alone with the tolerant rule let {z['patram, fuzzy']['slips']} of {q['recalls']} batches slip by and Aushank {z['simple']['slips']}, no difference shown, and both readers often made the same mistake")


def blocks() -> dict[str, str]:
    out: dict[str, str] = {}
    for f in (main_test, seen, cord, cost, precision, damage, timing, less_kind):
        f(out)
    return out


if __name__ == "__main__":                                                        # to look at the wording before the result is there: --rehearsal takes the pages seen before
    import sys
    got = blocks()
    if "--rehearsal" in sys.argv:
        main_test(got, load("results/v3/eligible_rehearsal.json"))
    for k, v in got.items():
        print(f"## {k}\n{v}\n")
