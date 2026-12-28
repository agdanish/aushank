"""The evidence record of one stored bill: where each answer came from, what is still open, what a person did and when. To print, or as JSON.

It only looks. Nothing is written, nothing is worked out anew except the comparison with the lists held now, which the app does for every stored bill it shows.
What the app never kept is called "not recorded" or "not kept"; it is never filled in.
"""
from __future__ import annotations

import re
from html import escape

import paper
from paper import HEAD

NONE, KEPT = "not recorded", "not kept"
LIMIT = ("This record says what was read, by which rules it was compared, and what a person answered. No match does not clear a medicine: it means only that the number is not in the lists named here. "
         "The government tests only some batches, lists come out weeks later, and not every State reports. Always compare with the pack before you act.")
ASK = {"type": "Type the batch number that is printed on the pack.", "again": "Type the same number once more, so that a typing mistake closes nothing.", "confirm": "Compare the pack with the listed batch. Confirm it, or type the number that the pack shows.",
       "differs": "The typed number is close to a listed one. Say that the pack shows a different batch, or type it again."}
SOURCE = {"Patram, recorded reply": "Recorded replies of Patram, played back. No model ran when this bill was opened.", "Patram": "Read by the Patram server to which this app was connected.",
          "placeholder reader, not Patram": "Placeholder replies, not from Patram. Do not use this record."}
PROOF = {"sum": "the amounts add up to a printed total", "count": "the printed number of items", "serial": "the printed line numbers"}
READERS = (("Patram", "patram"), ("plain OCR", "plain_ocr"))
CELLS = ("sno", "product", "batch", "expiry", "qty", "amount")


def bare(x) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(x or "").upper())


def line(x: dict, person: dict) -> dict:
    """One line of the page, as the app shows it now."""
    said, fixed, added = x.get("decided") or {}, x.get("fixed") or {}, {}
    if x.get("added"):
        rows = person.get("added") or []
        added = rows[x["index"] - 1000] if 0 <= x["index"] - 1000 < len(rows) else {}
    views = x.get("views") or {}
    answers = []
    if added:
        answers.append({"what": "A person added this line, because neither reader had it", "value": added.get("batch") or NONE, "expiry": added.get("expiry") or NONE, "at": added.get("at") or NONE})
    if fixed:
        answers.append({"what": f"A person typed the number of the pack, {fixed.get('times') or 1} time{'s' if (fixed.get('times') or 1) != 1 else ''}", "value": fixed.get("batch") or NONE, "expiry": fixed.get("expiry") or NONE, "at": fixed.get("at") or NONE})
    if said:
        answers.append({"what": paper.DECIDED.get(said.get("decision"), str(said.get("decision"))), "value": None, "expiry": None, "at": said.get("at") or NONE})
    both = [bare(views[n].get("batch")) for n, _ in READERS if n in views]
    listing = lambda cs: [{"batch": c.get("batch"), "medicine": c.get("product") or NONE, "expiry": paper.month(c.get("expiry")) or NONE, "maker": c.get("maker") or NONE, "failed_for": c.get("reason") or NONE,          # noqa: E731
                           "list": paper.list_name(c.get("list") or ""), "source": c.get("source") or NONE} for c in cs or []]
    was = x.get("was") or {}
    return {"line": x["index"], "position": (x.get("place") or {}).get("text") or NONE, "medicine": x.get("product") or NONE,
            "readings": {k: {c: views[n].get(c) or None for c in CELLS} if n in views else None for n, k in READERS},
            "readers_agree_on_the_batch": len(both) == 2 and both[0] == both[1] != "",
            "used": {"batch": x.get("batch") or NONE, "expiry": x.get("expiry") or NONE, "read_before_a_person_typed": (x.get("was") or {}).get("batch") if x.get("was") else None},
            "status": paper.ANSWER.get(x["status"], x["status"]), "rule": x.get("evaluated") or ("typed or set aside: only the strict comparison" if x.get("added") or x.get("aside") else NONE), "added_questions": list(x.get("guards") or []),
            "reasons": [*x.get("reasons", []), *x.get("notes", [])],
            "listed": listing(x.get("candidates")),
            "before_a_person_typed": {"batch": was.get("batch") or NONE, "status": paper.ANSWER.get(was.get("status"), NONE), "reasons": list(was.get("reasons") or []), "listed": listing(was.get("candidates"))} if was else None,
            "open": bool(x.get("needs")), "asked_of_a_person": ASK.get(x["needs"], str(x["needs"])) if x.get("needs") else None, "answers_of_a_person": answers}


def history(events: list[dict], key: str) -> list[dict]:
    """Everything the log holds about this bill, oldest first. A bill that was read anew starts over: what stood before no longer counts."""
    mine = [e for e in events if isinstance(e, dict) and e.get("key") == key and e.get("what") in paper.EVENT]
    last = max((i for i, e in enumerate(mine) if e["what"] == "read"), default=0)
    out = []
    for i, e in enumerate(mine):
        rows = [z for z in e.get("lines") or [] if isinstance(z, dict)] if isinstance(e.get("lines"), list) else []
        one = rows[0] if len(rows) == 1 and e["what"] not in ("read", "again") else {}
        out.append({"at": e.get("at") or NONE, "what": paper.EVENT[e["what"]], "status": paper.ANSWER.get(e.get("status"), NONE) if e["what"] in ("read", "again") else None, "line": one.get("no"), "answer": paper.DECIDED.get(e.get("decision")) if e["what"] == "decided" else None,
                    "note": e.get("note") or None, "list_version": e.get("list") or NONE, "lists": e.get("lists") or NONE, "list_size": e.get("size") if e.get("size") is not None else NONE, "belongs_to_an_earlier_reading": i < last})
    return out


def record(r: dict, more: dict, events: list[dict], held: dict, made: str) -> dict:
    """``r``: the page as App.look() gives it. ``more``: what the store keeps beside the reading. ``held``: what the app knows about its lists, the picture and the recorded model."""
    person, by = more.get("person") or {}, more.get("by") or ""
    lines = [line(x, person) for x in r["lines"]]
    lines.sort(key=lambda x: (not x["open"], x["status"] != paper.ANSWER["stop"], x["status"] != paper.ANSWER["check"]))          # what is open first; the order of the bill inside each group
    past = history(events, r["key"])
    read = [e for e in past if e["what"] == paper.EVENT["read"]]
    waiting = [f"{x['position']}: {x['asked_of_a_person']}" for x in lines if x["open"]]
    if r["to_count"]:
        waiting.append("Count the medicine lines that are printed on the bill. One may not be on the screen.")
    if r["missing"]:
        waiting.append(f"{r['missing']} printed line{'s are' if r['missing'] != 1 else ' is'} not on the screen. Type {'them' if r['missing'] != 1 else 'it'} from the bill.")
    if r["status"] == "cannot_check":
        waiting.append("Nothing on this page was compared with a list.")
    elif not r["finished"] and not waiting:                          # whatever the reason: an open page is never shown without a word
        waiting.append("This page is still open in the app.")
    if held["changed"]:                                              # the answers above are those of the lists before: never shown as if nothing were open
        waiting.insert(0, "The list files have changed since they were loaded. This bill was not compared with the new ones yet: press \"Check stored bills again\" in the app, then open this record again.")
    counted = r.get("counted") or {}
    return {
        "what": "Aushank evidence record of one bill", "made_at": made, "state": "OPEN" if waiting else "nothing open in the app", "open_items": waiting,
        "bill": {"key": r["key"], "label": r["label"], "read_at": read[-1]["at"] if read else NONE, "kind": "Invented sample bill" if held["sample"] else "Bill read in this app", "read_by": by or NONE, "source_of_the_readings": SOURCE.get(by, NONE), "live_or_recorded": {"Patram, recorded reply": "recorded", "Patram": "live"}.get(by, "placeholder" if "laceholder" in by else NONE),
                 "model": held["model"] or NONE, "picture_sha256": held["picture"] or KEPT, "picture_note": "The picture of this sample is part of the app." if held["picture"] else "The app keeps readings as text, not the picture."},
        "result": {"status": paper.ANSWER.get(r["status"], r["status"]), "headline": r["headline"], "lines_shown": r["shown"], "lines_open": len(r["to_look_at"]), "confirmed_failed_batches": r["confirmed"]},
        "page": {"count_asked": bool(r["count_page"]), "why": r["why_count"], "notes": r["count_notes"], "shown_complete_by": list(r["proof"] or []), "rows_of_each_reader": r["readers"], "counted_by_a_person": {"printed": counted.get("printed"), "at": counted.get("at") or NONE} if counted else None, "lines_missing": r["missing"],
                 "warnings": [*(["The photo was noted as blurred when it was read."] if more.get("blurred") else []), *r["warnings"]], "rows_set_aside": r["other_rows"]},
        "lines": lines,
        "versions": {"system": r["versions"]["system"], "questions": r["versions"]["guard"], "list_version": held["mark"] or NONE, "lists": r["coverage"], "newest_month": held["as_of"] or NONE, "batches_on_the_lists": r["list_size"],
                     "list_files": "changed since they were loaded: the app has not compared this bill with the new ones yet" if held["changed"] else "as loaded"},
        "history": past, "limits": LIMIT,
    }


STYLE = """*{box-sizing:border-box}body{margin:0 auto;max-width:980px;padding:20px;color:#15223e;background:#fff;font:14px/1.45 "Segoe UI",system-ui,-apple-system,Roboto,"Noto Sans","Noto Sans Devanagari",sans-serif}
h1{font-size:23px;margin:0 0 2px}h2{font-size:16px;margin:22px 0 6px}p{margin:6px 0}table{width:100%;border-collapse:collapse;margin:6px 0}th,td{border:1px solid #b9c3d6;padding:5px 8px;text-align:left;vertical-align:top;overflow-wrap:anywhere}th{background:#f5f7fb;font-weight:600}
.pairs th{width:27%}.code{font-family:ui-monospace,Consolas,"DejaVu Sans Mono",monospace}.sub{color:#51607a;font-size:12.5px}.open{border:2px solid #8a4300;background:#fff1d2;color:#5f2e00;padding:9px 13px;margin:12px 0}.open ul{margin:4px 0;padding-left:20px}.done{border:1px solid #b9c3d6;padding:9px 13px;margin:12px 0}
.stop{color:#a3182d;font-weight:700}.check{color:#8a4300;font-weight:700}.wide{overflow-x:auto}tr.more td{border-top:0;background:#fbfcfe;font-size:13px}tr.more p{margin:2px 0}tbody{break-inside:avoid}
button,.btn{font:inherit;font-weight:600;border:0;border-radius:7px;padding:10px 16px;min-height:44px;background:#2f4fd8;color:#fff;cursor:pointer;text-decoration:none;display:inline-block}.btn{background:#fff;color:#1c3cb4;border:1px solid #c6d0e2}:focus-visible{outline:3px solid #0798ad;outline-offset:2px}a{color:#1c3cb4}
.lines{min-width:680px}@page{size:A4;margin:12mm}@media print{.screen{display:none}body{padding:0;max-width:none;font-size:11.5px}h1{font-size:19px}h2{font-size:14px;margin:14px 0 4px;break-after:avoid}th,td{padding:3px 6px}.sub,tr.more td{font-size:10.5px}.wide{overflow:visible}.lines{min-width:0}.open,.done{break-inside:avoid}}"""


def text(x, none=NONE) -> str:
    return escape(str(x)) if x not in (None, "") else none


def page(d: dict) -> str:
    """The record as one page to print. Every text of the bill and of the list is escaped."""
    code = lambda x, none="nothing read": f"<span class=\"code\">{escape(str(x))}</span>" if x and x != NONE else none                                                                                    # noqa: E731
    pairs = lambda rows: "<table class=\"pairs\">" + "".join(f"<tr><th>{escape(a)}</th><td>{b}</td></tr>" for a, b in rows) + "</table>"                                                              # noqa: E731
    listing = lambda xs: "<br>".join(escape(str(x)) for x in xs) if xs else "none"                                                                                                              # noqa: E731
    b, res, pg, v = d["bill"], d["result"], d["page"], d["versions"]

    def read(x):
        return "<span class=\"sub\">did not give this line</span>" if x is None else code(x["batch"]) + f"<br><span class=\"sub\">expiry {text(x['expiry'], 'not read')}</span>"

    def link(u):
        return f"<a href=\"{escape(u)}\" rel=\"noopener\">{escape(u)}</a>" if re.match(r"https?://", str(u)) else text(u)

    def row(x):
        kind = {paper.ANSWER["stop"]: "stop", paper.ANSWER["check"]: "check"}.get(x["status"], "")
        tell = []
        if x["used"]["read_before_a_person_typed"]:
            tell.append(f"Read before a person typed: {code(x['used']['read_before_a_person_typed'])}")
        if before := x["before_a_person_typed"]:                       # why the line was flagged stays on the paper, also when a typed number has answered it
            tell.append(f"Answer before a person typed: {text(before['status'])}." + "".join(f" Listed batch then: {code(c['batch'])}, {text(c['medicine'])}, expiry {text(c['expiry'])}, list {text(c['list'])}." for c in before["listed"]))
        tell += [f"Listed batch: {code(c['batch'])}, {text(c['medicine'])}, expiry {text(c['expiry'])}, maker {text(c['maker'])}. Failed for: {text(str(c['failed_for']).rstrip('. '))}. List: {text(c['list'])}, {link(c['source'])}" for c in x["listed"]]
        if x["reasons"]:
            tell.append(f"Why: {text('; '.join(x['reasons']))}.")
        if x["added_questions"]:
            tell.append(f"Added questions that spoke: {text(', '.join(x['added_questions']))}")
        if x["open"]:
            tell.append(f"<b class=\"check\">OPEN.</b> {text(x['asked_of_a_person'])}")
        tell += [f"{text(a['what'])}{': ' + code(a['value']) if a['value'] else ''}, {text(paper.day(a['at']))}." for a in x["answers_of_a_person"]]
        more = f"<tr class=\"more\"><td colspan=\"6\">{''.join(f'<p>{t}</p>' for t in tell)}</td></tr>" if tell else ""
        differ = x["readings"]["patram"] and x["readings"]["plain_ocr"] and not x["readers_agree_on_the_batch"]
        return (f"<tbody><tr><td>{text(x['position'])}</td><td>{text(x['medicine'], 'not read')}</td><td>{read(x['readings']['patram'])}</td><td>{read(x['readings']['plain_ocr'])}</td><td>{code(x['used']['batch'])}<br><span class=\"sub\">expiry {text(x['used']['expiry'])}"
                f"{'. The readers differ' if differ else ''}</span></td><td><span class=\"{kind}\">{text(x['status'])}</span><br><span class=\"sub\">rule: {text(x['rule'])}</span></td></tr>{more}</tbody>")

    top = (f"<div class=\"open\"><b>OPEN: {len(d['open_items'])} item{'s' if len(d['open_items']) != 1 else ''} not answered</b><ul>{''.join(f'<li>{escape(x)}</li>' for x in d['open_items'])}</ul></div>" if d["open_items"]
           else "<div class=\"done\"><b>The app has no open question about this page.</b> That does not clear a medicine.</div>")
    counted = pg["counted_by_a_person"]
    past = "".join(f"<tr><td>{text(paper.day(e['at']))}</td><td>{text(e['what'])}{', line ' + escape(str(e['line'])) if e['line'] else ''}{'<br><span class=sub>of an earlier reading, no longer counts</span>' if e['belongs_to_an_earlier_reading'] else ''}</td>"
                   f"<td>{text(e['answer'] or e['status'], '')}{'<br>' if (e['answer'] or e['status']) and e['note'] else ''}<span class=\"sub\">{text(e['note'], '')}</span></td><td>{code(e['list_version'], NONE)}<br><span class=\"sub\">{text(e['lists'])}, {text(e['list_size'])} batches</span></td></tr>" for e in d["history"])
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{HEAD}<style>
{STYLE}
</style></head><body><main>
<h1>Evidence record</h1><p>{escape(b['label'])}. Made {escape(paper.day(d['made_at']))} from the reading that is stored in the app.</p>
<p class="screen"><button type="button" onclick="print()">Print</button> <a class="btn" href="/evidence/{escape(b['key'])}.json" download>Save as JSON</a></p>
{top}
<h2>Result now</h2>
{pairs([("Answer", f"<b>{text(res['status'])}</b><br>{text(res['headline'])}"), ("Lines", f"{res['lines_shown']} shown, {res['lines_open']} open, {res['confirmed_failed_batches']} confirmed as a failed batch by a person")])}
<h2>Where the readings come from</h2>
{pairs([("Bill", f"{text(b['kind'])}, stored as {code(b['key'])}"), ("Read", text(paper.day(b['read_at']))), ("Readers", f"{text(b['read_by'])}, and plain OCR beside it. {text(b['source_of_the_readings'])}"), ("Live or recorded", text(b["live_or_recorded"])), ("Model", code(b["model"], NONE)), ("SHA-256 of the picture", f"{code(b['picture_sha256'])}<br><span class=sub>{text(b['picture_note'])}</span>")])}
<h2>Lines{', open ones first' if any(x['open'] for x in d['lines']) else ''}</h2>
<div class="wide"><table class="lines"><thead><tr><th>Place</th><th>Medicine</th><th>Patram read</th><th>Plain OCR read</th><th>Number used</th><th>Answer</th></tr></thead>{''.join(row(x) for x in d['lines']) or '<tbody><tr><td colspan="6">No line was read.</td></tr></tbody>'}</table></div>
<h2>The page as a whole</h2>
{pairs([("May a line be missing?", listing(pg["why"]) if pg["count_asked"] else "The app did not ask for a count." + (f" The lines are shown complete by: {text(', '.join(PROOF.get(z, str(z)) for z in pg['shown_complete_by']))}." if pg["shown_complete_by"] else "")), ("Rows of each reader", ", ".join(f"{escape(k)} {n}" for k, n in pg["rows_of_each_reader"].items())),
        ("Counted by a person", f"{counted['printed']} printed lines, {text(paper.day(counted['at']))}. {pg['lines_missing']} not on the screen" if counted else "no"), ("Notes and warnings", listing([*pg["notes"], *pg["warnings"]])),
        ("Rows of plain OCR that were not taken for a line", listing([", ".join(f"{k} {z}" for k, z in x.items() if z) or "an empty row" for x in pg["rows_set_aside"]]))])}
<h2>Rules and lists used for this record</h2>
{pairs([("Rules", text(v["system"])), ("Added questions", text(v["questions"])), ("Lists held", f"{text(v['lists'])}, {text(v['batches_on_the_lists'])} batches, newest month {text(v['newest_month'])}"), ("Version of the lists", f"{code(v['list_version'], NONE)}, files {text(v['list_files'])}")])}
<h2>Every check of this bill</h2>
<table><thead><tr><th>Time</th><th>What happened</th><th>Answer</th><th>Version of the lists</th></tr></thead><tbody>{past or f'<tr><td colspan="4">{NONE}</td></tr>'}</tbody></table>
<h2>What this record cannot tell you</h2><p>{escape(d['limits'])}</p>
</main></body></html>"""
