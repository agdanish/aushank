"""What leaves the app on paper or as a file: the return slip for one confirmed line, and the record as a table. Text in, text out."""
from __future__ import annotations

import calendar
import csv
import io
import re
from html import escape

LAB = {"central": "central laboratories", "cdsco": "central laboratories", "state": "State laboratories", "fssai": "FSSAI"}
ANSWER = {"stop": "STOP SALE", "check": "CHECK BY EYE", "no_match": "No match in the lists held", "cannot_check": "CANNOT CHECK"}
DECIDED = {"confirmed": "The pack shows the failed batch", "different": "The pack shows a different batch", "looked": "A person looked at the pack", "unverified": "A person could not check this line. It stays open", "undo": "Decision taken back"}
EVENT = {"read": "Bill read", "again": "Stored bill checked again", "decided": "A person decided", "typed": "Batch number typed", "unread": "Page not read", "looked": "A person looked at a page that was not read",
         "corrected": "A person corrected a number", "added": "A person added a line", "counted": "A person counted the lines"}
COLUMNS = ["Time", "What happened", "Bill", "Line", "Medicine on the bill", "Batch as read", "Expiry as read", "Quantity as read", "Answer", "Batch on the failed list", "Medicine on the failed list",
           "Expiry on the failed list", "Failed list", "Source", "Decision of a person", "Lists held", "Batches on these lists", "Read by", "Note", "Patram read", "Plain OCR read", "Reason", "System", "Questions added", "List version"]

# The same name and icon in the browser tab on every page. The number is for browsers that keep an old icon
HEAD = ('<title>Aushank</title><link rel="icon" href="/favicon.ico?v=1" sizes="16x16 32x32 48x48"><link rel="icon" href="/favicon.svg?v=1" type="image/svg+xml" sizes="any"><link rel="icon" href="/favicon.png?v=1" type="image/png" sizes="192x192">'
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png?v=1">')


def list_name(name: str) -> str:
    """state-2025-06 -> June 2025, State laboratories"""
    m = re.fullmatch(r"(\w+)-(\d{4})-(\d\d)", name or "")
    return f"{calendar.month_name[int(m[3])]} {m[2]}, {LAB.get(m[1], m[1])}" if m and 1 <= int(m[3]) <= 12 else name or "not given"


def month(m: str | None) -> str:
    return "/".join(reversed(m.split("-"))) if m else ""


def day(at: str) -> str:
    """2026-12-26 14:02 -> 26 December 2026, 14:02"""
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d) (\d\d:\d\d)", str(at or ""))
    return f"{int(m[3])} {calendar.month_name[int(m[2])]} {m[1]}, {m[4]}" if m else str(at or "")


def cell(x) -> str:
    """A spreadsheet must show the characters that were read. It would run =..., drop the zeros of 0071 and turn 06E12 or 1-2026 into other things: such text gets an apostrophe in front."""
    t = re.sub(r"\s+", " ", str(x if x is not None else "")).strip()
    odd = re.match(r"[=+\-@]", t) or re.fullmatch(r"0\d+|\d{12,}|\d+[eE]\d+|\d+\.\d*0|\d{1,4}[-/]\d{1,4}([-/]\d{1,4})?|\d{0,2}[-/ ]?(jan(uary)?|feb(ruary)?|mar(ch)?|apr(il)?|may|june?|july?|aug(ust)?|sept?(ember)?|oct(ober)?|nov(ember)?|dec(ember)?)[-/ ]?\d{1,4}", t, re.I)
    return "'" + t if odd else t


def table(events: list[dict]) -> str:
    """The record as CSV, oldest first. One row for a bill, then one for each of its lines."""
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(COLUMNS)
    for e in events:
        if e.get("what") not in EVENT:
            continue
        head = {"Time": e.get("at"), "What happened": EVENT[e["what"]], "Bill": e.get("bill"), "Lists held": e.get("lists"), "Batches on these lists": e.get("size"), "Read by": e.get("by"), "Note": e.get("note"),
                "System": (e.get("versions") or {}).get("system") or e.get("system"), "Questions added": (e.get("versions") or {}).get("guard"), "List version": e.get("list")}
        rows = [] if e["what"] == "decided" or e["what"] in ("corrected", "added") and e.get("lines") else [{"Answer": ANSWER.get(e.get("status"), ""), **({"Batch as read": e.get("batch"), "Expiry as read": e.get("expiry"), "Line": e.get("line")} if e["what"] == "typed" else {})}]
        for x in e.get("lines", []):
            c = x.get("listed") or {}
            rows.append({"Line": x.get("no"), "Medicine on the bill": x.get("product"), "Batch as read": x.get("batch") or "not readable", "Expiry as read": x.get("expiry"), "Quantity as read": x.get("qty"),
                         "Answer": ANSWER.get(x.get("status"), "") if e.get("status") != "cannot_check" else "not checked", "Batch on the failed list": c.get("batch"), "Medicine on the failed list": c.get("product"), "Expiry on the failed list": month(c.get("expiry")),
                         "Failed list": list_name(c["list"]) if c.get("list") else "", "Source": c.get("source"), "Decision of a person": DECIDED.get(e.get("decision"), ""),
                         "Patram read": (x.get("readings") or {}).get("Patram"), "Plain OCR read": (x.get("readings") or {}).get("plain OCR"), "Reason": x.get("why")})
        for r in rows:
            w.writerow([cell({**head, **r}.get(k)) for k in COLUMNS])
    return "\ufeff" + out.getvalue()                                     # the mark tells a spreadsheet that this is UTF-8


BLANKS = [("Shop", "दुकान"), ("Supplier", "सप्लायर"), ("Bill number and date", "बिल नंबर और तारीख़"), ("Quantity returned", "लौटाई गई मात्रा"), ("Name of the person who compared the pack", "पैक मिलाने वाले का नाम"), ("Received by", "लेने वाले का नाम")]


def slip(bill: str, line: dict, listed: dict, at: str, note: str = "") -> str:
    """One page to print and to go with the packs. Called only for a line that a person has confirmed."""
    def row(name, hindi, value):
        return f"<tr><th>{escape(name)}<span lang=\"hi\">{hindi}</span></th><td>{value}</td></tr>"
    code = lambda x: f"<b class=\"code\">{escape(str(x))}</b>" if x else "not read"                                                                  # noqa: E731
    text = lambda x, none="not given": escape(str(x)) if x else none                                                                                 # noqa: E731
    url = listed.get("source") or ""
    source = f"<br><a href=\"{escape(url)}\" rel=\"noopener\">{escape(url)}</a>" if re.match(r"https?://", url) else ""
    rows = [row("Batch on the failed list", "फेल सूची में बैच", code(listed.get("batch"))), row("Batch as the app read it on the bill", "बिल पर पढ़ा गया बैच", code(line.get("batch"))),
            row("Medicine on the bill", "बिल पर दवा", text(line.get("product"), "not read")), row("Expiry on the bill", "बिल पर एक्सपायरी", text(line.get("expiry"), "not read")), row("Quantity on the bill", "बिल पर मात्रा", text(line.get("qty"), "not read")),
            row("Bill in the app", "ऐप में बिल", f"{text(bill)}, line {text(line.get('no'))}"),
            row("Entry on the list", "सूची में", f"{text(listed.get('product'))}<br>Expiry {text(month(listed.get('expiry')))}<br>Maker: {text(listed.get('maker'))}<br>Reason: {text(listed.get('reason'))}"),
            row("List", "सूची", text(list_name(listed.get("list", ""))) + source), row("Pack compared by eye", "पैक से मिलाया गया", text(day(at)))]
    blanks = "".join(f"<label>{escape(a)}<span lang=\"hi\">{b}</span><input type=\"text\" autocomplete=\"off\"></label>" for a, b in BLANKS)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">{HEAD}
<style>
*{{box-sizing:border-box}}body{{margin:0 auto;max-width:760px;padding:18px;color:#14231d;background:#fff;font:16px/1.45 "Segoe UI",system-ui,-apple-system,Roboto,"Noto Sans","Noto Sans Devanagari",sans-serif}}
h1{{font-size:24px;margin:0 0 4px}}p{{margin:8px 0}}table{{width:100%;border-collapse:collapse;margin:12px 0}}th,td{{border:1px solid #89948e;padding:7px 9px;text-align:left;vertical-align:top;overflow-wrap:anywhere}}th{{width:36%;font-weight:600}}
th span,label span,p span{{display:block;font-weight:400;font-size:14.5px;color:#46534c}}.code{{font:700 20px ui-monospace,Consolas,"DejaVu Sans Mono",monospace}}.mark{{border:3px solid #7a4b00;color:#7a4b00;font-weight:700;padding:8px 12px}}
.blanks{{display:grid;grid-template-columns:1fr 1fr;gap:12px 18px}}input{{display:block;width:100%;min-height:44px;font:inherit;border:0;border-bottom:1.5px solid #14231d;background:#f6f4ec;padding:6px;border-radius:0}}
button{{font:inherit;font-weight:600;border:0;border-radius:8px;padding:12px 18px;min-height:48px;background:#0c5a43;color:#fff;cursor:pointer}}button:focus-visible,input:focus-visible,a:focus-visible{{outline:3px solid #0c5a43;outline-offset:2px}}a{{color:#0c5a43}}
.sign{{display:grid;grid-template-columns:1fr 1fr;gap:18px;margin-top:44px}}.sign div{{border-top:1.5px solid #14231d;padding-top:4px}}
@media(max-width:560px){{.blanks{{grid-template-columns:1fr}}}}@page{{size:A4;margin:14mm}}@media print{{.screen{{display:none}}body{{padding:0;max-width:none;font-size:13px}}th,td{{padding:4px 8px}}th span,label span{{display:inline;margin-left:6px;font-size:12px}}p span{{font-size:12px}}h1{{font-size:21px}}.code{{font-size:17px}}input{{background:none;min-height:30px}}.blanks{{grid-template-columns:1fr 1fr}}}}
</style></head><body><main>
{f'<p class="mark">{escape(note)}</p>' if note else ''}
<h1>Return slip: batch on a failed list</h1>
<p>A person compared the pack with this entry and confirmed the batch number. Keep the packs apart, do not sell them, and send this slip with them.<span lang="hi">पैक पर यही फेल बैच है। इसे अलग रखें, बेचें नहीं, और यह पर्ची साथ भेजें।</span></p>
<table>{''.join(rows)}</table>
<div class="blanks">{blanks}</div>
<div class="sign"><div>Signature, shop</div><div>Signature, received</div></div>
<p>This slip says that a batch number is on a government list of samples that failed a quality test. It is not a laboratory result for these packs, and it says nothing about any other medicine.<span lang="hi">यह पर्ची केवल इस बैच के बारे में है। दूसरी दवाओं के बारे में यह कुछ नहीं कहती।</span></p>
<p class="screen"><button type="button" onclick="print()">Print</button> What you type here is printed and is not kept by the app. This page is open in its own tab.</p>
</main></body></html>"""
