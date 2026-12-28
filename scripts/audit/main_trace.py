#!/usr/bin/env python3
"""Where the two scorers of the main test differ on the rivals (results/audit/recompute_main.json), line by line. Changes no result.

  python scripts/audit/main_trace.py [FILE.json]          results/audit/main_trace.json. About 2 minutes

For every bill on which the two counts differ: each printed line whose verdict differs, the shown line that each scorer set beside it, and what that line says.
Then two things are tried, one at a time, inside the second scorer: the lines of plain OCR read alone, as the first scorer has them, and the pairing of printed and shown lines of the first scorer.
What makes a difference go away is its cause.
Last, plain OCR is scored on all 340 bills with every row that it gave, by the first scorer: our filter for stray rows took some away from it when it stood alone. Described, made after both counts were known, by the same AI as both scorers.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts/audit"), str(ROOT / "scripts/v3"), str(ROOT / "tools"), str(ROOT), str(ROOT / "src")]
import main_check as m                                                            # noqa: E402

r, NAMES = m.r, {v: k for k, v in m.WHICH.items()}
CELLS = ("product", "batch", "expiry", "amount")


def main() -> int:
    if not (ROOT / "v3data/challenge-locked/images").exists():                    # the measurements of the pictures stand in, as in reproduce.py
        import page_facts
        import reproduce
        facts = page_facts.read("v3")
        reproduce.ready(facts)
        with page_facts.standing_in(facts):
            return trace()
    return trace()


def trace() -> int:
    import eligible as e
    from aushank import mock
    from aushank.match import Matcher
    from aushank.registry import Failed

    old = json.loads((ROOT / "results/audit/recompute_main.json").read_text(encoding="utf-8"))
    asked = {(s, p) for s, x in old["differences"].items() for p in x}
    reg, ch, pol = r.tools_for("main")
    real, plain = r.Listed([(x.code, x.expiry) for x in reg.rows]), Matcher(reg, ch, pol)
    t, taus = e.c.setting("invented")
    first_pages = {f"{part}:{d.doc_id}": (d, truth, tape, name, part) for part in ("locked", "reserved") for d, truth, tape, name in e.s.pages(part)}
    second_pages = {p["id"]: p for p in m.pages("main")}
    out = []

    def slips(a, printed, pairing) -> list[int]:
        return [i for i, x in enumerate(printed) if r.batch(x.get("batch")) and r.slipped(i, printed, a(i), pairing)]

    def of_first(printed, shown):
        return mock.pairs([mock.ReadLine({k: mock.Cell(None if x.get(k) is None else str(x[k])) for k in mock.FIELDS}) for x in printed],
                          [mock.ReadLine({k: mock.Cell(None if x.get(k) is None else str(x[k])) for k in mock.FIELDS}) for x in shown])

    for s, page in sorted(asked):
        d, truth, tape, name, part = first_pages[page]
        both, ocr = e.reading(d, tape, name, part)
        reading, view = (ocr, "o") if s.startswith("OCR") else (both.only("f"), "f")
        g, printed = m.Page(second_pages[page], (reg, ch, pol), r.TAU["invented"], list(m.WHICH)), second_pages[page]["rows"]
        joined = g.one

        def says(i, lines=None):
            x = printed[i]
            new = Failed("", str(x["batch"]), "", r.expiry(x.get("expiry")) or "", list="mock")
            g.one = lines or joined
            return g.says(NAMES[s], Matcher(reg.with_extra([new]), ch, pol), real, r.Listed([(r.batch(x["batch"]), new.expiry)]))

        g.one = joined
        usual = g.says(NAMES[s], plain, real, None).lines
        mine = [{k: ln.views[view].get(k) for k in CELLS} for ln in reading.lines if view in ln.views]
        at1, at2 = of_first(printed, mine), r.pair(printed, usual)
        me = {"Patram exact": e.BY_NAME["plain"], "Patram tolerant": e.BY_NAME["near_expiry"], "OCR exact": e.c.OCR_EXACT, "OCR tolerant": e.BY_NAME["ocr_part"]}[s]
        tau = {"Patram tolerant": taus["near_expiry"], "OCR tolerant": taus["ocr_part"]}.get(s, 0.0)
        q = {"doc_id": d.doc_id, "lines": e.s.lines_of(truth)}
        trials, _ = mock.run(reading, q, [me], *t)
        miss = [x.line for w, x in zip(mock.missed(trials, tau), trials) if w and not e.c.b.pointed_beside(reading, me, q, x.line, tau, t)]
        base = slips(says, printed, r.pair)
        tries = {"second scorer as it is": base, "with the pairing of the first": slips(says, printed, of_first)}
        if view == "o":
            tries["with plain OCR read alone"] = slips(lambda i: says(i, ocr), printed, r.pair)
            tries["with both"] = slips(lambda i: says(i, ocr), printed, of_first)
        g.one = joined
        apart = sorted(set(base) ^ set(miss))
        out.append({"system": s, "page": page, "slips_first": sorted(miss), "slips_second": base, "tries": tries, "lines_shown": {"first": len(mine), "second": len(usual)},
                    "rows": [{"printed": {k: printed[i].get(k) for k in CELLS}, "first": mine[at1[i]] if i in at1 else None, "second": {k: usual[at2[i]].get(k) for k in CELLS} if i in at2 else None} for i in apart]})
        print(s, page, "| first", sorted(miss), "| second", tries, "| shown", len(mine), len(usual), flush=True)
        for x in out[-1]["rows"]:
            print("   printed", x["printed"], "\n     first ", x["first"], "\n     second", x["second"], flush=True)
    print("plain OCR with every row that it gave, all bills", flush=True)
    rows = []
    for d, truth, tape, name, part in first_pages.values():
        got = e.reading(d, tape, name, part)
        q = {"doc_id": d.doc_id, "lines": e.s.lines_of(truth)}
        kept = got[0].only("o")                                                   # the rows of OCR as they stand beside Patram's: none is taken away
        x = {"page": f"{part}:{d.doc_id}", "printed": len(q["lines"]), "OCR exact": e.c.system(kept, e.c.OCR_EXACT, q, 0.0, False, t), "OCR tolerant": e.c.system(kept, e.BY_NAME["ocr_part"], q, taus["ocr_part"], False, t)}
        rows.append({**x, "recalls": len(x["OCR exact"]["needs"]["listed"]), "more": len(kept.lines) - len(got[1].lines)})
    stored = json.loads((ROOT / "results/v3/eligible.json").read_text(encoding="utf-8"))
    aushank = {p: x["Aushank"] for p, x in stored["pages_one_by_one"].items()}
    every = {"what": "plain OCR alone, scored by the first scorer with every row that it gave", "bills": len(rows), "bills_with_other_rows": sum(x["more"] != 0 for x in rows), "rows_more": sum(x["more"] for x in rows)}
    for z in ("OCR exact", "OCR tolerant"):
        every[z] = {"slips": int(sum(x[z]["slips"] for x in rows)), "work": int(sum(x[z]["work"] for x in rows)), "registered_slips": int(stored["systems"][z]["slips"]["count"]), "registered_work": int(stored["systems"][z]["work"]["count"])}
        every[z]["Aushank against it"] = e.s.compare(rows, lambda x: aushank[x["page"]][0], lambda x, z=z: x[z]["slips"])
    every["same_budget"] = {f"at most {n} rows of 100": e.c.b.at_budget(rows, "OCR tolerant", n) for n in (1, 2, 3, 5, 10)}
    print(json.dumps(every, indent=1, default=str))
    to = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results/audit/main_trace.json"
    to.write_text(json.dumps({"what": __doc__.splitlines()[0], "kind": "described afterwards", "pages": out, "ocr_with_every_row": every}, indent=1, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
