"""Questions added after the evaluation. product/simple.py is what was measured; this file is not.

It can do one thing: add a question, to a line or to the page. It cannot take a line away, change a reading, or turn a STOP SALE or a
CHECK BY EYE into anything milder. With every guard off the answer is that of product/simple.py.

  line guards   tax_code       Patram's "batch number" is a code of the tariff (HSN), such as 30049099
                wrong_kind     it is a price, a date or a GSTIN
                inside         a listed number stands letter for letter in the cell beside something else, "TST2301/CIPLA". simple.py looks for that only in the OCR number and only with the month
                near_no_month  one step from a listed number, and the expiry could not be compared. The rule of simple.py asks only when the month AGREES
                expiry_odd     something stands in the expiry column and no reader could make a month of it
                twice          the same batch number and the same medicine on two lines
                one_reader     Patram gave no number, only plain OCR did
                look_alike     not listed as read, but listed when look-alike signs count as equal, O for 0 or I for 1, whatever the number of them. simple.py allows one
                other_script   a digit or letter outside A to Z and 0 to 9 stands in the number and would be left out of the comparison
                everywhere     one number stands on three or more different medicines, as an invoice number does that was put into every batch cell
                differ         the two readers gave different numbers and neither is near the list
  page guards   ocr_failed     plain OCR gave an error: there was no second reader
                ocr_nothing    Patram gave rows and plain OCR saw none, although the sums agree: nobody but Patram says that these rows are on the paper
                odd_reply      the reply of Patram was cut off, held rows that could not be used, named a row that it could not read, or repeated itself
                left_out       plain OCR saw a row that is not among the lines, and its number is on the list or one step away
                no_number      plain OCR saw a row with a medicine and an amount or month that is not among the lines, and no number in it: nobody compared anything
                two_tables     plain OCR saw the headings of two tables, or medicine rows outside the table: two bills in one picture, and either reader may have stopped after the first
                no_column      plain OCR read the headings of the table and none of them says batch: the "batch numbers" may be tax codes
                gap            the printed serial numbers jump, 1, 2, 4: a line between them is on the paper and not on the screen, whatever both readers say
                no_sum         nothing on the page confirms the number of rows, although both readers gave the same number. This is the page rule of the V1 app:
                               with "gap" it is what can see a row that BOTH readers left out, and it costs the most

ON names the guards that ask. A line guard that is off still says its sentence beside the line, as information, and changes no answer. What each costs in looks: product/guard_cost.json (scripts/guard_cost.py).
None has a measured benefit: on the bills that we have, no slip was there for them to stop.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import numpy as np

from aushank import check, codes, complete
from aushank.methods import PART, with_parts
from aushank.schema import Line, ReadLine

VERSION = "guard-4"                                                              # 28 December: two_tables, no_column; look_alike, other_script, everywhere, no_number, and odd_reply sees rows that Patram named and could not read
LINE = ("tax_code", "wrong_kind", "inside", "near_no_month", "expiry_odd", "twice", "one_reader", "look_alike", "other_script", "everywhere", "differ")
PAGE = ("ocr_failed", "ocr_nothing", "odd_reply", "left_out", "no_number", "two_tables", "no_column", "gap", "no_sum")
ON = frozenset({"wrong_kind", "inside", "expiry_odd", "one_reader", "ocr_failed", "ocr_nothing", "odd_reply", "left_out", "gap", "look_alike", "other_script", "everywhere", "no_number", "two_tables", "no_column"})      # under 1 look for 100 rows on the real bills, but for two_tables and no_column, whose cost there is not known. The others cost more: product/guard_cost.json

# Headings of the tariff for what a chemist buys. Eight digits under one of them are a tax code; four or six only under 3003 and 3004, because short numbers are common as batches.
_GOODS = ("3001", "3002", "3003", "3004", "3005", "3006", "1901", "2106", "3303", "3304", "3305", "3306", "3307", "3401", "3402", "3808", "3822", "4014", "4015", "9018", "9019", "9021", "9025", "9619")
_TARIFF = re.compile(r"(?:3003|3004)(?:\d\d){0,2}|(?:" + "|".join(_GOODS) + r")\d{4}")
_GSTIN = re.compile(r"\d\d[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]")
_PRICE = re.compile(r"(?:rs\.?|\u20b9)?\s*\d[\d,]*\.\d\d", re.I)
_DATE = re.compile(r"(?:\d{1,2}\s*[-/.]\s*)?(?:0?[1-9]|1[0-2])\s*[-/.]\s*(?:20)?\d\d|(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s*[-/.' ]\s*(?:20)?\d\d", re.I)


_LOOKS = str.maketrans("OQDILSBZG", "000115826")                                  # signs that people and readers take for one another


@dataclass
class Ask:
    guard: str
    text: str


@dataclass
class Extra:
    asks: dict[int, list[Ask]] = field(default_factory=dict)        # position of the line in the answer -> questions
    tells: dict[int, list[Ask]] = field(default_factory=dict)       # the same, for information only
    page: list[Ask] = field(default_factory=list)                   # the page has to be counted for these reasons
    page_tells: list[Ask] = field(default_factory=list)             # the same, for information only
    rows: list[ReadLine] = field(default_factory=list)              # rows of plain OCR that are not among the lines: shown, never dropped in silence


def kind(raw) -> str:
    """What stands in the batch cell when it is no batch number, in words. "" when it may be one."""
    s = codes.plain(raw or "").strip()
    k = re.sub(r"[^0-9A-Za-z]", "", s).upper()
    if _GSTIN.fullmatch(k):
        return "a tax registration number (GSTIN)"
    if _PRICE.fullmatch(s):
        return "a price"
    if _DATE.fullmatch(s):
        return "a date"
    return "a tax code (HSN)" if re.fullmatch(r"[\d\s.]+", s) and _TARIFF.fullmatch(k) else ""


def foreign(raw) -> str:
    """Digits and letters of another script in a batch cell. aushank/codes.py leaves them out of the number, so it would compare a shorter one."""
    return "".join(ch for ch in codes.plain(raw or "") if ch.isalnum() and not ch.isascii())


def _alike(ln: Line, m) -> str:
    """The listed number that this one is when look-alike signs count as equal. Empty when a reader gave a listed number as it is: then the rule of simple.py has spoken."""
    if not hasattr(m, "_looks_of"):
        m._looks_of = {}
        for k in m.reg.index:
            m._looks_of.setdefault(k.translate(_LOOKS), k)
    got = [c for v in ("f", "o") if (c := codes.batch(_cell(ln, v, "batch")))]
    return "" if any(c in m.reg.index for c in got) else next((k for c in got if len(c) >= 5 and (k := m._looks_of.get(c.translate(_LOOKS)))), "")


def unread_rows(reply) -> int:
    """How many rows Patram spoke of and could not read. aushank/parse.py leaves such a row out without a word: all cells null, only a line number, "[illegible]", or a word behind the list."""
    from aushank import parse
    if reply is None or reply.error:
        return 0
    n = 0
    for _, _, row in parse._table(reply)[0]:
        cell = {k: parse.strip_marks(parse._plain(parse._pick(row, k))) for k in parse.FIELDS}
        has = {k for k, (text, _) in cell.items() if not codes.is_null(text)}
        kept = has & {"product", "batch"} or "expiry" in has or {"sno", "amount"} <= has
        n += not kept and not ("amount" in has and "sno" not in has and not any(mark != "clear" for _, mark in cell.values()))      # only an amount: the row of totals
    named = parse.json_object(reply.text).get("unclear")
    after = parse._after(reply.text)
    return n + (len(named) if isinstance(named, list) else 0) + bool(re.search(r'"(?:product|batch|expiry)"', after) or re.search(r"(?i)\b(?:row|line|entry|item)s?\b.{0,80}\b(?:not|un\w+|illegible|cannot|can't|covered|hidden|missing|blurr\w+)\b", after))


TWO = "p: two tables"                                                             # stands among the warnings of a stored reading, so that a later check asks again


def two_tables(words) -> bool:
    """Does the picture hold more than one bill? ``words``: what plain OCR saw on the whole picture. It looks for a second row of headings, for headings side by side, and for medicine rows
    above or below the one table that aushank/witness.py reads. A second bill without a readable heading and without a readable row is not seen."""
    from aushank import witness as w
    rows = w.rows(words)
    heads, at = [], {"batch": [], "expiry": []}
    for i, r in enumerate(rows):
        kinds = {k for x in r for k in w._kinds(x.text)}
        if len(kinds) >= 3 and kinds & {"batch", "expiry"}:
            heads.append(i)
            for k, seen in at.items():
                seen += [x for x in r if k in w._kinds(x.text)]
    if any(a.x1 < b.x0 for seen in at.values() for a in seen for b in seen):            # "Batch" at two places across the page: side by side, on one line of print or a little apart
        return True
    if any(b - a > 1 for a, b in zip(heads, heads[1:])):                                # one heading on two lines of print is one heading
        return True
    lines, _ = w.table(words)
    bands = [x.band for x in lines if x.band]
    if not bands:
        return False
    top, bottom = min(b[0] for b in bands), max(b[1] for b in bands)
    medicine = lambda r: w._EXP.search(" ".join(x.text for x in r)) and w._MONEY.search(" ".join(x.text for x in r)) and any(w._codelike(q.strip(".,")) for x in r for q in x.text.split())      # noqa: E731
    return sum(bool(medicine(r)) for r in rows if max(x.y1 for x in r) < top or min(x.y0 for x in r) > bottom) > 1


NO_COLUMN = "p: no batch column"


def no_batch_column(words) -> bool:
    """Are there headings, and none for a batch number? Then a tax code may stand in the batch cell of both readers. ``words`` as in two_tables."""
    from aushank import witness as w
    rows = [{k for x in r for k in w._kinds(x.text)} for r in w.rows(words)]
    return any(len(k) >= 3 for k in rows) and not any("batch" in k and len(k) >= 2 for k in rows)


def _cell(ln: Line, view: str, name: str):
    v = ln.views.get(view)
    return v.get(name) if v else None


def _near_no_month(ln: Line, m) -> bool:
    got = {v: codes.batch(_cell(ln, v, "batch")) for v in ("f", "o")}
    if not len(m.reg) or not any(got.values()):
        return False
    d = np.min([m.edits(c).astype(float) for c in got.values() if c] + ([with_parts(m, got["o"], PART)] if got["o"] else []), axis=0)
    months = {x for v in ("f", "o") if (x := codes.expiry(_cell(ln, v, "expiry")))}
    return any(not months or not m.reg.expiries[i] or len(months) > 1 and m.reg.expiries[i] in months for i in np.flatnonzero(d <= 1))


def _line(ln: Line, m) -> list[Ask]:
    out, ours, other = [], _cell(ln, "f", "batch"), _cell(ln, "o", "batch")
    a, b = codes.batch(ours), codes.batch(other)
    what = kind(ours)
    if what:
        out.append(Ask("tax_code" if "HSN" in what else "wrong_kind", f"Patram gave {ours} as the batch number, and that looks like {what}"))
    elif "f" in ln.views and not a and b:
        out.append(Ask("one_reader", "Patram gave no batch number for this line, only plain OCR did"))
    if part := check.listed_part(ln, m, "fo"):
        out.append(Ask("inside", f"the listed number {part} stands in the batch column beside something else"))
    if _near_no_month(ln, m):
        out.append(Ask("near_no_month", "the number is one step away from a listed one, and the expiry could not be compared"))
    texts = [t for v in ("f", "o") if not codes.is_null(t := _cell(ln, v, "expiry"))]
    if texts and not any(codes.expiry(t) for t in texts):
        out.append(Ask("expiry_odd", f"the expiry was read as {texts[0]}, and that is not a month and a year"))
    if odd := next((t for t in (ours, other) if foreign(t)), None):
        out.append(Ask("other_script", f"the number was read as {odd}, with signs of another script ({foreign(odd)}), and those cannot be compared"))
    if k := _alike(ln, m):
        out.append(Ask("look_alike", f"the number is {k} of the failed list when signs that look alike count as equal, such as O and 0"))
    if a and b and a != b:
        out.append(Ask("differ", f"the two readers gave different numbers: Patram {ours}, plain OCR {other}"))
    return out


def _doubles(lines: list[Line]) -> set[int]:
    seen: dict[tuple, list[int]] = {}
    for i, ln in enumerate(lines):
        c, name = codes.batch(ln.best("batch")), re.sub(r"[^a-z0-9]", "", str(ln.best("product") or "").lower())
        if c and name:
            seen.setdefault((c, name), []).append(i)
    return {i for v in seen.values() if len(v) > 1 for i in v[1:]}


def _everywhere(lines: list[Line]) -> set[int]:
    """Lines whose number stands on three or more different medicines of the page."""
    users: dict[str, dict[str, list[int]]] = {}
    for i, ln in enumerate(lines):
        c, name = codes.batch(ln.best("batch")), re.sub(r"[^a-z0-9]", "", str(ln.best("product") or "").lower())
        if c and name:
            users.setdefault(c, {}).setdefault(name, []).append(i)
    return {i for v in users.values() if len(v) > 2 for x in v.values() for i in x}


def gaps(lines: list[Line]) -> list[int]:
    """Serial numbers that are missing between two lines. A column that does not rise, or that jumps far, is no numbering."""
    got = [int(m[0]) for ln in lines if (m := re.search(r"\d{1,3}", str(ln.best("sno") or "")))]
    if any(b <= a for a, b in zip(got, got[1:])):
        return []
    lost = [k for a, b in zip(got, got[1:]) for k in range(a + 1, b)]
    return lost if len(lost) <= 5 else []


def left_out(bill, replies: dict | None) -> list[ReadLine]:
    """Rows of plain OCR that aushank/reader.py did not take for medicine lines. The evaluated system never showed them."""
    from aushank import parse
    c = (replies or {}).get("o")
    if c is None or c.error:
        return []
    have = {ln.views["o"].order for ln in bill.lines if "o" in ln.views}
    return [x for x in parse.witness_lines(c) if x.order not in have]


_ODD = (("cut off", "the reply of Patram was cut off"), ("could not be read", "a part of Patram's reply could not be used"), ("held no table", "the reply of Patram held no table that could be used"),
        ("repeated rows", "Patram repeated the same row again and again"))


def look(bill, answer, matcher, rows: list[ReadLine] = (), on=ON, says=None) -> Extra:
    """``answer``: of product/simple.py, for ``bill``. ``rows``: from left_out(). ``says``: the judge of simple.py, for rows that are not among the lines."""
    x = Extra(rows=list(rows))
    lines = [y.line for y in answer.lines]
    double, everywhere = _doubles(lines), _everywhere(lines)
    for i, ln in enumerate(lines):
        found = _line(ln, matcher) + ([Ask("twice", "the same batch number and medicine stand on another line of this page")] if i in double else [])
        found += [Ask("everywhere", "the same number stands on three or more different medicines, so it is hardly a batch number")] if i in everywhere else []
        if ask := [a for a in found if a.guard in on]:
            x.asks[i] = ask
        if tell := [a for a in found if a.guard not in on]:
            x.tells[i] = tell
    notes, page = " | ".join(w for w in bill.warnings if w.startswith("f: ")), []
    if any(w.startswith("o: ") for w in bill.warnings):
        page.append(Ask("ocr_failed", "Plain OCR failed on this page, so only one reader saw it"))
    elif lines and not answer.count_page and not any("o" in ln.views for ln in lines):
        page.append(Ask("ocr_nothing", "Plain OCR saw no line of the table, so nothing but Patram's reply says that these lines are on the paper"))
    page += [Ask("odd_reply", text[0].upper() + text[1:]) for part, text in _ODD if part in notes][:1]
    if says is not None:
        hit = [r for r in rows if codes.batch(r.get("batch")) and (says(Line(0, {"o": r}), bill, matcher)[0] != "NO MATCH" or _near_no_month(Line(0, {"o": r}), matcher))]
        page += [Ask("left_out", f"Plain OCR saw a row with the number {r.get('batch')} that is not among the lines, and a listed number is the same or one step away") for r in hit]
    page += [Ask("no_number", f"Plain OCR saw a row that is not among the lines, {str(r.get('product'))[:40]}, and could read no batch number in it") for r in rows
             if not codes.batch(r.get("batch")) and len(re.findall(r"[A-Za-z]", str(r.get("product") or ""))) >= 4 and (codes.expiry(r.get("expiry")) or re.search(r"\d", str(r.get("amount") or "")))][:1]
    if TWO in bill.warnings:
        page.append(Ask("two_tables", "This picture seems to hold two bills or two tables, and lines of one of them may not have been read. Take one photo of each bill. Or count the lines of all of them together"))
    if NO_COLUMN in bill.warnings and any(codes.batch(ln.best("batch")) for ln in lines):
        page.append(Ask("no_column", "No heading for batch numbers was read on this page. What is shown as a batch number may be a tax code. Look for the batch numbers on the paper"))
    if lost := gaps(lines):
        page.append(Ask("gap", f"The printed numbers of the lines jump: number {' and '.join(map(str, lost))} is not among the lines"))
    if lines and not answer.count_page and not (sure := complete.assess(bill)).proven:
        page.append(Ask("no_sum", f"Both readers gave {len(lines)} rows, but nothing on the page confirms that number ({'; '.join(sure.problems)}). A row that both left out would not show"))
    x.page, x.page_tells = [a for a in page if a.guard in on], [a for a in page if a.guard not in on]
    return x
