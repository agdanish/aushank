#!/usr/bin/env python3
"""The figures behind the affordability calculator of the Evidence Lab and the table in docs/DEPLOYMENT.md. No model runs.

  python scripts/cost_facts.py             writes product/costs.json
  python scripts/cost_facts.py --check     compares, writes nothing
  python scripts/cost_facts.py --table     prints the table for docs/DEPLOYMENT.md

"measured" comes from result files of this repository. "assumptions" are round numbers that we chose so that the calculator can start. They are no findings: put in your own.
"scenarios" are five examples worked out with ``month`` below. app: internal/ui_src/calc.js does the same sums; tests/test_costs.py compares the two.
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "product/costs.json"
CHOSEN = "a round number that we chose. No source: put in your own"


def read(name: str) -> dict:
    return json.loads((ROOT / name).read_text(encoding="utf-8"))


def measured() -> list[dict]:
    card, slow, main, bad = (read(f"results/v3/{x}.json") for x in ("cost_invented", "cost_processor", "eligible", "robust"))
    a = main["systems"]["Aushank"]
    worse = [x for k, x in bad["by_block"].items() if k != "clean" and x["pictures"] == 24]
    rows = [("card_price", "Rental price of the graphics card, before tax", card["inr_per_hour"], "rupees an hour", "cost_invented"),
            ("card_pages", "Pages the card reads, never idle, four requests at a time", card["pages_per_minute"], "pages a minute", "cost_invented"),
            ("card_median", "Time for one bill on the card, median", card["response_median_s"], "seconds", "cost_invented"),
            ("cpu_median", "Time for one bill on 4 processor cores, median", slow["both_questions"]["median_s"], "seconds", "cost_processor"),
            ("cpu_mean", "Time for one bill on 4 processor cores, mean", slow["both_questions"]["mean_s"], "seconds", "cost_processor"),
            ("cpu_day", "Bills in 24 hours on 4 processor cores, never idle", slow["bills_per_day_never_idle"], "bills", "cost_processor"),
            ("lines_per_bill", "Printed lines on a bill of the main test, mean", round(main["printed_rows"] / main["pages"], 1), "lines", "eligible"),
            ("flagged", "Lines a person must check, invented bills of the main test", a["work"]["per_100"], "of 100 lines", "eligible"),
            ("flagged_bad", "Lines a person must check, simulated bad pictures", round(100 * sum(x["simple"]["rows_to_look_at"] for x in worse) / sum(x["recalls"] for x in worse), 1), "of 100 lines", "robust"),
            ("count_pages", "Bills of the main test whose lines had to be counted. Their lines are in the figure above", a["pages_to_count"], f"of {main['pages']} bills", "eligible"),
            ("false_stops", "STOP SALE on a line that did not hold the listed batch, main test", a["false_stops"], f"in {main['printed_rows']} lines", "eligible")]
    return [{"id": i, "label": t, "value": v, "unit": u, "source": f"results/v3/{s}.json"} for i, t, v, u, s in rows]


ASSUMED = [("minutes", "Minutes of a person for one flagged line", 3, "minutes", CHOSEN + ". We have not timed it"),
           ("wage", "What an hour of that person costs", 150, "rupees", CHOSEN),
           ("start", "Minutes from switching the card on until it reads", 15, "minutes", CHOSEN + ". 15.5 GB of weights are loaded, and we have not timed it"),
           ("hosting", "Machine, storage, updates and support for a month", 0, "rupees", "left at 0 because we have no figure. On your own processor machine this field has to hold its cost")]
# name, bills a day, lines a bill, days a month, reader, hours a day that the reader runs
PLANS = [("pharmacy", "Independent pharmacy", 10, 10, 26, "cpu", 2), ("distributor", "Distributor", 200, 15, 26, "gpu", 1), ("branches", "Multi-branch business", 800, 10, 30, "gpu", 2),
         ("processor", "A processor you already have", 60, 10, 26, "cpu", 8), ("ondemand", "A card on demand, one pile a day", 100, 10, 26, "gpu", 1)]


def month(x: dict, m: dict) -> dict:
    """The sums. x: bills, lines, days, reader, hours, price, start, flagged, minutes, wage, hosting. m: the measured values by their id."""
    pages, card = x["bills"] * x["days"], x["reader"] == "gpu"
    need = x["bills"] / (60 * m["card_pages"]) if card else x["bills"] * m["cpu_mean"] / 3600            # hours of reading a day
    price = x["price"] if card else 0
    working = x["bills"] > 0 and x["days"] > 0
    billed = max(need, x["hours"]) + x["start"] / 60 if card and working else 0                            # a card that is too slow is rented longer
    reading = need * x["days"] * price
    idle = billed * x["days"] * price - reading if card and working else 0
    lines = pages * x["lines"] * x["flagged"] / 100
    review = lines * x["minutes"] / 60
    people = review * x["wage"]
    total = reading + idle + people + x["hosting"]
    return {"pages": pages, "need": need, "fits": need <= min(24, x["hours"]), "most": math.floor(x["hours"] * (60 * m["card_pages"] if card else 3600 / m["cpu_mean"]) + 1e-9), "reading": reading, "idle": idle, "flagged_lines": lines,
            "review_hours": review, "people": people, "hosting": x["hosting"], "total": total, "per_bill": total / pages if pages else None}


def facts() -> dict:
    m, a = measured(), [{"id": i, "label": t, "value": v, "unit": u, "why": w} for i, t, v, u, w in ASSUMED]
    by, own = {x["id"]: x["value"] for x in m}, {x["id"]: x["value"] for x in a}
    out = []
    for i, name, bills, lines, days, reader, hours in PLANS:
        x = {"bills": bills, "lines": lines, "days": days, "reader": reader, "hours": hours, "price": by["card_price"], "flagged": by["flagged"], **own}
        out.append({"id": i, "label": name, "input": x, "output": {k: round(v, 2) if isinstance(v, float) else v for k, v in month(x, by).items()}})
    return {"what": "Figures for the affordability calculator. Made by scripts/cost_facts.py. Measured values come from result files; assumptions and scenarios are examples and no findings.", "measured": m, "assumptions": a, "scenarios": out}


def table(d: dict) -> str:
    n = lambda v: f"{v:,.0f}"                                                                               # noqa: E731
    rows = ["| Example, for one month | Bills a day, lines each | Reader, hours a day | Reads a day | Reading | Idle and start | People: hours, rupees | Total | For one bill |", "|---|---|---|---|---|---|---|---|---|"]
    for s in d["scenarios"]:
        x, o = s["input"], s["output"]
        card = x["reader"] == "gpu"
        rows.append(f"| {s['label']} | {x['bills']}, {x['lines']} | {'card' if card else 'processor'}, {x['hours']} | {round(60 * o['need'])} min | {n(o['reading']) if card else 'no price'} | {n(o['idle']) if card else 'no price'} | {o['review_hours']:.1f} h, {n(o['people'])} | "
                    f"{n(o['total'])}{'' if card else ' and the machine'} | {o['per_bill']:.2f}{'' if card else ' and the machine'} |")
    return "\n".join(rows)


if __name__ == "__main__":
    d = facts()
    text = json.dumps(d, indent=1, ensure_ascii=False) + "\n"
    if "--table" in sys.argv:
        print(table(d))
    elif "--check" in sys.argv:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != text:
            sys.exit("product/costs.json is not what the result files give now: python scripts/cost_facts.py")
        print("product/costs.json: the same")
    else:
        OUT.write_text(text, encoding="utf-8", newline="\n")
        print(f"{OUT.relative_to(ROOT)}: {len(d['measured'])} measured, {len(d['assumptions'])} assumed, {len(d['scenarios'])} examples")
