#!/usr/bin/env python3
"""What of the damage test was read before its time was over: every source bill against every kind and strength of damage, what counts by the protocol, and what the end of the time leaves out. No model.

  .venv/bin/python scripts/v3/robust_coverage.py          after robust.py score: results/v3/robust_coverage.json, and the paragraph for docs/EVALUATION.md
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIND = {"hand": "held by hand, askew", "screen": "photographed from a screen", "dark": "low light and shadow", "blur": "blur", "sent": "sent through a messenger", "clean": "undamaged"}
n = lambda v: f"{v:g}"                                                             # noqa: E731

r = json.loads((ROOT / "results/v3/robust.json").read_text(encoding="utf-8"))
seals = json.loads((ROOT / "v3data/robust/seals.json").read_text(encoding="utf-8"))["rows"]
one = {x["page"]: x for x in r["pictures_one_by_one"]}
blocks: dict = {}
for p in seals:
    blocks.setdefault((p["kind"], p["level"]), {})[p["sheet"]] = p["doc_id"] in one
sheets = sorted({p["sheet"] for p in seals})
systems = ("V3", "simple", "careful")
table = []
for (kind, level), got in blocks.items():
    rows = [one[p["doc_id"]] for p in seals if (p["kind"], p["level"]) == (kind, level) and p["doc_id"] in one]
    table.append({"kind": kind, "level": level or "as drawn", "pictures": len(got), "read": sum(got.values()), "whole": all(got.values()), "sheets_not_read": [k for k, v in sorted(got.items()) if not v], "recalls": sum(x["recalls"] for x in rows),
                  **{s: [sum(x[s]["slips"] for x in rows), sum(x[s]["work"] for x in rows)] for s in systems}})
whole, part = [t for t in table if t["whole"]], [t for t in table if t["read"] and not t["whole"]]
none = [t for t in table if not t["read"]]
damaged = [t for t in whole if t["kind"] != "clean"]
clean = next((t for t in whole if t["kind"] == "clean"), None)
label = lambda t: f"{KIND[t['kind']]} ({t['level']})" if t["kind"] != "clean" else "undamaged"                                               # noqa: E731
add = lambda s, k: sum(t[s][k] for t in damaged)                                    # noqa: E731
rec = sum(t["recalls"] for t in damaged)
s = (f"**Coverage.** {sum(t['read'] for t in table)} of {len(seals)} simulated pictures of {len(sheets)} invented bills were read before the end that had been fixed. By the protocol only kinds of damage count of which all {len(sheets)} bills were read: {len(damaged)} of {len(table) - 1}. ")
if part:
    s += "Read in part and not counted: " + ", ".join(f"{label(t)}, {t['read']} of {t['pictures']}" for t in part) + ". "
if none:
    s += "Not read at all: " + ", ".join(label(t) for t in none) + ". "
s += "The order was fixed before: undamaged, then the strong kinds, then the mild ones. So what is missing is the milder damage, and the total over the damaged pictures leans to the hard side. The bills themselves are hard cases on purpose.\n\n"
if damaged and clean:
    s += (f"On the {len(damaged) * len(sheets)} damaged pictures that count ({rec} batch numbers, each bill several times) Aushank let {n(add('simple', 0))} slip by and asked for {add('simple', 1)} lines; undamaged the same bills gave {n(clean['simple'][0])} of {clean['recalls']} and {clean['simple'][1]} lines. "
          f"V3 let {n(add('V3', 0))} slip by and asked for {add('V3', 1)}, undamaged {n(clean['V3'][0])} and {clean['V3'][1]}.\n\n")
t1, t2 = (r["simulated"]["tests_by_sheet"][k] for k in ("slips: V3 against simple", "slips: V3 against simple with at least as many rows to look at"))
word = {"fewer": "**fewer**", "more": "**more**", "no difference shown": "**no difference shown**"}
s += (f"**Registered, by bill.** V3 against Aushank, slips: {n(t1['first'])} and {n(t1['second'])}, 95% interval {t1['low']} to {t1['high']} per 100, p {'< 0.0001' if t1['p'] < 0.0001 else '= ' + str(t1['p'])}: {word[t1['verdict']]}. "
      f"With as many lines to check for both: {n(t2['first'])} and {n(t2['second'])}, p = {t2['p']}: {word[t2['verdict']]}. So V3 gains on bad pictures mostly by asking more often.\n\n")
s += "| Damage | Pictures read | Batch numbers | Aushank | V3 | Two readers, every sum checked |\n|---|---|---|---|---|---|\n" + "\n".join(
    f"| {label(t)}{'' if t['whole'] else ', **not whole, not counted**'} | {t['read']} of {t['pictures']} | {t['recalls']} | " + " | ".join(f"{n(t[k][0])} / {t[k][1]}" for k in ("simple", "V3", "careful")) + " |" for t in table if t["read"]) + "\n\nSlips / lines to check. The unit of the test is the bill, so there are 24 units, not hundreds."
out = {"what": __doc__.splitlines()[0], "by_damage": table, "by_sheet": {str(k): {f"{a} {b}".strip(): blocks[a, b][k] for a, b in blocks if k in blocks[a, b]} for k in sheets}, "sheets_read_in_every_kind": sum(all(b.get(k, False) for b in blocks.values()) for k in sheets), "sentence": s,
       "damaged": {"pictures": len(damaged) * len(sheets), "recalls": rec, "slips": add("simple", 0), "work": add("simple", 1), "slips_per_100": round(100 * add("simple", 0) / rec, 1)}, "undamaged": {"slips": clean["simple"][0], "recalls": clean["recalls"]},
       "worst": max(damaged, key=lambda t: t["simple"][0])}
(ROOT / "results/v3/robust_coverage.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
print(s)
