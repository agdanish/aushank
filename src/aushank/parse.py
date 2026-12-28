"""Turn Patram's replies into lines. Tolerates code fences, prose, blur tags, cut-off or broken JSON, plain tables and repeated rows.

A row must never disappear without a note: a line lost here looks exactly like a line that the model did not read, on our
side and on the side of every baseline."""
from __future__ import annotations

import json
import math
import re
from collections import Counter, defaultdict

from . import codes
from .channel import Reading
from .schema import FIELDS, Cell, Completion, ReadLine, Token, known

_TAG = re.compile(r"<(/?)\s*(\w*blur\w*|\w*illegib\w*|unclear|unreadable|uncertain)\s*/?>", re.I)
# A remark beside a value, "EE26A005 [unclear]". Brackets that belong to the number, as in "(N)25567", stay.
_REMARK = re.compile(r"[\[(][^\[\]()]*(?:blur|clear|legib|unread|doubt|smudg|faded|partial|guess|\?)[^\[\]()]*[\])]", re.I)
# What must never be read as a part of a batch number: a broken tag, or the next cell of a reply with a missing comma
_GLUED = re.compile(r'["<>{}\[\]]|blur|unclear|illegib|expir', re.I)
ALIASES = {"sno": ["sno", "s_no", "sr", "sr_no", "srno", "serial", "serial_no", "serial_number", "sl", "sl_no", "slno", "sn", "no"],
           "product": ["product", "product_name", "product_description", "description", "description_of_goods", "item", "item_name", "item_description",
                       "medicine", "medicine_name", "name_of_medicine", "name_of_product", "drug_name", "name", "particulars"],
           "batch": ["batch", "batch_no", "batch_number", "batchno", "b_no", "bno", "batch_code", "lot", "lot_no", "lot_number"],
           "expiry": ["expiry", "exp", "expiry_date", "exp_date", "exp_dt", "expdt", "expdate", "expiry_dt"],
           "qty": ["qty", "quantity", "billed_qty", "qnty"],
           "amount": ["amount", "amt", "net_amount", "net_amt", "line_total", "total_amount", "total", "value", "net_value"]}


def strip_marks(raw) -> tuple[str | None, str]:
    """Remove Patram's condition tags and remarks. Returns the text and clear | doubt | unreadable."""
    if raw is None:
        return None, "clear"
    s = str(raw)
    tags = {m.group(2).lower() for m in _TAG.finditer(s)}
    clean, remarks = _REMARK.subn("", _TAG.sub("", s))
    clean = clean.strip()
    if not tags and not remarks:
        return clean, "clear"
    if codes.is_null(clean) or any(t.startswith(("illegib", "unread")) for t in tags):
        return None, "unreadable"
    return clean, "doubt"


# Patram sometimes copies our description into the key, "batch (the batch number: copy every letter ...)", so a key may be long
_KEY = re.compile(r'"([^"\n]{1,240})"\s*:\s*')
_ROW = re.compile(r'\{\s*"?[^"\n{}]{1,240}"\s*:')              # also when the first quotation mark is missing
_BATCH_KEY = re.compile(r'"[^"\n(]{0,20}(?:batch|\blot)[^"\n]{0,240}"\s*:', re.I)
_TAX_CODE = re.compile(r"3[03]\d\d(?:\d\d)?")
_HALF = re.compile("[\ud800-\udfff]")                           # half of a two-part sign. No file can hold it, so it must not get past this module
NO_TABLE = "the reply held no table"


def _short(key) -> str:
    """The key without a description that was copied along: 'batch (the batch number ...)' -> 'batch'."""
    return re.split(r"[(\[:]", str(key), maxsplit=1)[0].strip() or str(key)


def _norm(key) -> str:
    return "sno" if str(key).strip() == "#" else re.sub(r"[^a-z]+", "_", _short(key).lower()).strip("_")


_OURS = {a: n for n, names in ALIASES.items() for a in names}


class _Pairs(dict):
    """A JSON object that forgets nothing: a key that comes twice gets a blank at its end, which every look-up ignores."""

    def __init__(self, pairs):
        super().__init__()
        self.pairs = [(str(k), v) for k, v in pairs]
        for k, v in self.pairs:
            while k in self and self[k] != v:
                k += " "
            self[k] = v


def _pick(row: dict, name: str):
    """The value for one of our columns. A plain "qty" wins over "qty (free)". Two different batch numbers in one row are both kept."""
    low: dict = {}
    for k, v in sorted(row.items(), key=lambda kv: _short(kv[0]) != str(kv[0]).strip()):
        n = _norm(k)
        if low.get(n) in (None, ""):
            low[n] = v
        elif name == "batch" and v not in (None, "", low[n]):
            low[n] = f"{_plain(low[n])} / {_plain(v)}"
    return next((low[a] for a in ALIASES[name] if low.get(a) not in (None, "")), None)


def _has_batch(row: dict) -> bool:
    return any(_norm(k) in ALIASES["batch"] for k in row)


def _is_row(d) -> bool:
    if not isinstance(d, dict) or any(isinstance(x, list) and x and isinstance(x[0], dict) for x in d.values()):
        return False                                               # the object around the rows, not a row
    if any(_norm(k) == "lines" or _norm(k) in ("rows", "items", "table") and isinstance(v, (dict, list)) for k, v in d.items()):
        return False                                               # the same, when it also names the supplier
    keys = {_norm(k) for k in d}
    return any(a in keys for n in ("product", "batch") for a in ALIASES[n])


def _columns(row: dict) -> list[dict] | None:
    """A table that came back column by column, {"batch": ["A1", "B2"], "expiry": [...]}, as rows, and two rows that ran together in one object.
    Anything else stays one row. None: columns of different length, so nobody can say which values belong together."""
    twice = {n for n, k in Counter(_OURS.get(_norm(k)) for k, _ in getattr(row, "pairs", [])).items() if n and k > 1}
    if "batch" in twice and twice & {"product", "sno"}:
        out, seen = [[]], set()
        for k, v in row.pairs:
            n = _OURS.get(_norm(k))
            if n and n in seen:
                out.append([])
                seen = set()
            out[-1].append((k, v))
            seen.add(n)
        return [_Pairs(x) for x in out]
    lists = {k: v for k, v in row.items() if isinstance(v, list) and len(v) > 1 and _norm(k) in _OURS}
    if len(lists) < 3:
        return [row]
    if len({len(v) for v in lists.values()}) != 1:
        return None
    return [{**row, **dict(zip(lists, cells))} for cells in zip(*lists.values())]


def _plain(v, depth: int = 0):
    """A value as text, also when the model wrapped it: ["A1", "B2"] or {"value": "A1", "confidence": 0.9}."""
    if depth > 5:
        return None
    if isinstance(v, list):
        return ", ".join(str(y) for y in (_plain(x, depth + 1) for x in v) if y is not None) or None
    if isinstance(v, dict):
        return _plain(next((v[k] for k in ("value", "text", "content") if k in v), next(iter(v.values()), None)), depth + 1)
    return _HALF.sub("\ufffd", v) if isinstance(v, str) else v


def _mend(chunk: str) -> tuple[dict, int] | None:
    """One row whose JSON is broken: an inch mark inside a name, 00123 and 1,240.50 without quotes, or a missing comma. Values are cut at the next key.
    None when the row is not closed: the end of a reply that was cut off must not pass as a short batch number."""
    keys = []
    for m in _KEY.finditer(chunk):
        j = m.start() - 1
        while j >= 0 and chunk[j].isspace():
            j -= 1
        if j >= 0 and (chunk[j] in ",{" or chunk[j] in '"0123456789l' and _norm(m[1]) in _OURS):      # the l of null; without a comma only a name we know
            keys.append(m)
    if not keys:
        return None
    tail = keys[-1].end()
    if chunk[tail:tail + 1] == '"':                                # plain steps instead of one clever pattern, which took minutes on a long run of blanks
        end = re.compile(r'"\s*(?:,\s*)?\}').search(chunk, tail + 1)
        last, stop = (chunk[tail:end.start() + 1], end.end()) if end else (None, 0)
    else:
        stop = chunk.find("}", tail) + 1
        last = chunk[tail:stop - 1].strip().rstrip(",") if stop and '"' not in chunk[tail:stop] else None
    if last is None:
        return None
    pairs = []
    for m, nxt in zip(keys, [*keys[1:], None]):
        v = (chunk[m.end():nxt.start()].strip().rstrip(",") if nxt else last).strip()
        if v[:1] == '"':
            v = v[1:-1] if len(v) > 1 and v[-1] == '"' else v[1:]
        pairs.append((m[1], None if v.lower() in ("null", "") else v.replace('\\"', '"')))
    return _Pairs(pairs), stop


def _rows(text: str) -> tuple[list[tuple[int, int, dict]], int]:
    """Every table row in a reply with its position, and how many rows could not be read. Works on a reply that was cut off."""
    dec, out, lost = json.JSONDecoder(strict=False, object_pairs_hook=_Pairs, parse_float=str, parse_int=str), [], 0      # str: 24E012 is a batch number and no float
    head = re.search(r'"lines\b[^"\n]{0,240}"\s*:\s*\[', text)
    at = head.end() if head else 0                                 # objects before the list, such as the supplier, are not rows
    end = len(text)
    if head:
        try:
            whole, stop = dec.raw_decode(text, head.end() - 1)
            if whole:                                              # what follows a complete list is a row only if it names a batch
                end = stop
                lost += sum(not isinstance(x, dict) and x not in (None, "", []) for x in whole)
        except (ValueError, RecursionError):
            pass
    used = []
    starts = [m.start() for m in _ROW.finditer(text)]
    for n, s in enumerate(starts):
        if s < at:
            continue                                               # an object inside a row that was already taken
        try:
            v, at_end = dec.raw_decode(text, s)
        except (ValueError, RecursionError):                       # brackets opened thousands of times are a loop, not a table
            v, at_end = None, s
        if v is None:
            stop = starts[n + 1] if n + 1 < len(starts) else len(text)
            got = _mend(text[s:stop])
            if got is None:
                lost += bool(re.search(r'"(?:batch|product)', text[s:stop], re.I))
                continue
            v, at_end = got[0], min(stop, s + got[1])
        if not _is_row(v):
            continue
        name = re.search(r'"([^"\n]{1,240})"\s*:\s*$', text[max(0, s - 260):s])
        if not _has_batch(v) and (s >= end or name and not name[1].strip().isdigit()):
            continue                                               # "buyer": {"name": ...} or "total": {"description": ...}
        rows = _columns(v)
        if rows is None:
            lost += max(len(x) for x in v.values() if isinstance(x, list))
            rows = []
        out += [(s, at_end, r) for r in rows]
        used.append((s, at_end))
        at = at_end
    rest, last = 0, 0                                              # the net under all of this: a batch key outside every row we took is a row we lost
    for s, e in [*used, (len(text), len(text))]:
        rest += len(_BATCH_KEY.findall(text, last, s))
        last = e
    return out, max(lost, rest)


def _grid(text: str, cut: bool = False) -> tuple[list[tuple[int, int, dict]], int]:
    """Rows of a markdown or HTML table, for a reply that ignored the request for JSON, and how many rows do not fit under its headings."""
    rows = []
    if "<tr" in text.lower():
        for m in re.finditer(r"<tr.*?</tr>", text, re.S | re.I):
            rows.append((m.start(), m.end(), [" ".join(re.sub(r"<[^>]+>", " ", c).split()) for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", m[0], re.S | re.I)]))
    else:
        for m in re.finditer(r"^.*\|.*\|.*$", text, re.M):
            cells = [c.strip() for c in m[0].strip().strip("|").split("|")]
            if set("".join(cells)) - set("-: "):
                rows.append((m.start(), m.end(), cells))
    head = next((i for i, (_, _, c) in enumerate(rows) if _is_row(dict.fromkeys(c)) and sum(_pick(dict.fromkeys(c, 1), n) is not None for n in FIELDS) >= 3), None)
    if head is None:
        return [], 0
    n, body = len(rows[head][2]), rows[head + 1:-1] if cut else rows[head + 1:]        # the last row of a reply that was cut off may hold half a number
    return ([(s, e, dict(zip(rows[head][2], c))) for s, e, c in body if len(c) == n],
            sum(0 < abs(len(c) - n) <= 2 and sum(map(bool, c)) >= 4 for _, _, c in body))


_ASKED = {"lines", "unclear", "document", "headings", "rows", "has_batch_column", "bbox", "item_count", "amounts", "tax_rows", "label", "amount", "name"}


def _tidy(v, depth: int = 0):
    """Descriptions out of the keys we asked for, as deep as our answers go. A plain key wins over one that carried a description.
    Other keys stay whole: in "Sub Total (GST 5%)" the brackets say that this is not the total of the bill."""
    if depth > 6:
        return v
    if isinstance(v, list):
        return [_tidy(x, depth + 1) for x in v]
    if not isinstance(v, dict):
        return v
    return {_short(k) if _norm(k) in _ASKED else k: _tidy(x, depth + 1) for k, x in sorted(v.items(), key=lambda kv: _short(kv[0]) == kv[0])}


def json_object(text: str) -> dict:
    t = re.sub(r"```(?:json)?", "", text or "")
    a, b = t.find("{"), t.rfind("}")
    if 0 <= a < b:
        for cand in (t[a:b + 1], re.sub(r",\s*([}\]])", r"\1", t[a:b + 1])):
            try:
                v = json.loads(cand, strict=False)
                return _tidy(v) if isinstance(v, dict) else {}
            except (ValueError, RecursionError):
                continue
        try:                                                       # the object was closed and something else follows, such as a second list
            return _tidy(json.JSONDecoder(strict=False).raw_decode(t, a)[0])
        except (ValueError, RecursionError):
            pass
    return {}


def _token_at(tokens: list[Token], text: str) -> list[tuple[int, int, Token]]:
    """Where each token stands in the reply. A server sends half a character, such as one part of a rupee sign, as an unknown sign: those
    tokens are left out and the next one is looked for close by, so that one of them does not cost the probabilities of the whole reply."""
    out, pos = [], 0
    for t in tokens:
        if not t.text or "\ufffd" in t.text:
            continue
        at = text.find(t.text, pos, pos + len(t.text) + 12)
        if at < 0:
            return []                                               # tokens of another text
        out.append((at, at + len(t.text), t))
        pos = at + len(t.text)
    return out


def _value_doubt(c: Completion, spans, start: int, end: int, raw: str) -> tuple[float | None, list[float] | None]:
    """Lowest log-probability inside one value, and doubt spread over the characters of its cleaned code. Nothing, when a letter or digit of the value has
    no probability: the list of the server ended before the text did, or held something that is no number. What is not known must not look sure."""
    if not c.tokens or not raw:
        return None, None
    at, size = c.text.find(raw, start, end), len(raw)
    escaped = at < 0
    if escaped:                                                    # written with escapes in the JSON: the doubt of the value then counts for each of its characters
        for x in (raw.replace("/", "\\/"), json.dumps(raw)[1:-1], json.dumps(raw, ensure_ascii=False)[1:-1]):
            at, size = c.text.find(x, start, end), len(x)
            if at >= 0:
                break
        else:
            return None, None
    here = [(s, e, t.logprob) for s, e, t in spans if s < at + size and e > at and t.text.strip()]
    if not here or any(lp is None for _, _, lp in here):
        return None, None
    low, per_char = min(lp for _, _, lp in here), [None] * size
    for s, e, lp in here:
        for k in range(max(s, at), min(e, at + size)):
            per_char[k - at] = 1 - math.exp(lp)
    if any(d is None for ch, d in zip(c.text[at:at + size], per_char) if ch.isascii() and ch.isalnum()):
        return None, None
    return low, [1 - math.exp(low)] * sum(ch.isalnum() for ch in raw) if escaped else [1 - math.exp(low) if d is None else d for ch, d in zip(raw, per_char) if ch.isalnum()]


def _table(c: Completion) -> tuple[list[tuple[int, int, dict]], int]:
    """The rows of a reply, and the number of rows that it held and that we cannot use."""
    found, lost = _rows(c.text or "")
    if not found:
        grid, odd = _grid(c.text or "", c.truncated)
        found, lost = grid, max(lost, odd)
    return found, lost if lost > c.truncated else 0                 # the one row that was being written when the reply was cut off is no news


def _after(text: str) -> str:
    """What follows the first closed object of a reply."""
    t = re.sub(r"```(?:json)?", "", text or "")
    a = t.find("{")
    try:
        return t[json.JSONDecoder(strict=False).raw_decode(t, a)[1]:] if a >= 0 else t
    except (ValueError, RecursionError):
        return ""


def trouble(c: Completion) -> str | None:
    """What is wrong with a reply that should hold a table: rows lost, or no table at all. An empty list of lines is an answer."""
    found, lost = _table(c)
    if lost:
        return f"{lost} rows of the reply could not be read"
    if found:
        return None
    said = json_object(c.text).get("lines")                        # a list that holds something we cannot read as rows, or is followed by something, is no empty table
    return None if isinstance(said, list) and not said and not re.search(r"\d", _after(c.text)) else NO_TABLE


def lost_rows(c: Completion) -> int:
    return 0 if c.error else _table(c)[1]


def lines(c: Completion, view: str) -> tuple[list[ReadLine], list[str]]:
    """Rows of one reply, and notes about anything odd in it."""
    notes = []
    if c.error:
        return [], [f"{view}: {c.error}"]
    if c.truncated:
        notes.append(f"{view}: the reply was cut off")
    spans = _token_at(c.tokens, c.text) if c.tokens else []
    if bad := trouble(c):
        notes.append(f"{view}: {bad}")
    out, last, repeats = [], None, 0
    for s, e, row in _table(c)[0]:
        has = {k for k in FIELDS if not codes.is_null(_plain(_pick(row, k)))}
        if not has & {"product", "batch"} and not ("expiry" in has or {"sno", "amount"} <= has):
            continue                                                # a blank row or the row of totals. A numbered line with an amount stays: a person has to look at it
        cells = {}
        for name in FIELDS:
            text, mark = strip_marks(_plain(_pick(row, name)))
            if name == "batch" and text and _GLUED.search(re.sub(r"<br\s*/?>", " ", text).strip('" ')):
                text, mark = None, "unreadable"
            if codes.is_null(text):
                cells[name] = Cell(None, "unreadable" if mark == "unreadable" else "clear")
                continue
            at = s
            if name == "batch" and spans:                           # the product may hold the same letters: start behind the key, or at the cell of a grid
                k = re.search(r'"[^"]*batch[^"]*"\s*:', c.text[s:e], re.I) or re.search(r"\|\s*(?=" + re.escape(text) + r"\s*(?:\||$))", c.text[s:e], re.M)
                at = s + k.end() if k else s
            lp, doubt = _value_doubt(c, spans, at, e, text) if spans else (None, None)
            cells[name] = Cell(text, mark, lp, doubt if name == "batch" else None)
        key = tuple(cells[k].value for k in FIELDS)
        repeats = repeats + 1 if key == last else 0
        last = key
        if repeats >= 2:                           # the same row three times running: the model is looping
            notes.append(f"{view}: repeated rows were dropped")
            continue
        out.append(ReadLine(cells, view, len(out)))
    users = defaultdict(set)                       # the same 3004 on several medicines is the tax code from the next column, not a batch number
    for r in out:
        users[codes.batch(r.get("batch")) or ""].add(r.get("product"))
    for r in out:
        k = codes.batch(r.get("batch")) or ""
        if _TAX_CODE.fullmatch(k) and (len(users[k]) > 1 or len(out) == 1):
            r.cells["batch"] = Cell(None, "unreadable")
    unclear = json_object(c.text).get("unclear")
    for x in unclear if isinstance(unclear, list) else []:
        for r in out:
            if r.get("sno") and str(x).strip().strip(".") == str(r.get("sno")).strip().strip("."):
                if r.cells["batch"].mark == "clear":
                    r.cells["batch"].mark = "doubt"
    return out, notes


def witness_lines(c: Completion) -> list[ReadLine]:
    out = []
    for i, x in enumerate((json_object(c.text) if c.text else {}).get("lines") or []):
        r = ReadLine({k: Cell(None if codes.is_null(x.get(k)) else str(x[k])) for k in FIELDS}, "o", i)
        r.cells["batch"].logprob = known(x.get("lp"))
        r.band = tuple(x["band"]) if x.get("band") else None
        r.span = tuple(x["span"]) if x.get("span") else None
        out.append(r)
    return out


def witness_place(c: Completion | None) -> list[float] | None:
    """Top and bottom of the headings and bottom of the last line, in pixels of the straightened page."""
    o = json_object(c.text) if c and c.text else {}
    bands = [x["band"] for x in o.get("lines") or [] if x.get("band")]
    return [*o["head"], max(b[1] for b in bands)] if o.get("head") and bands else None


def readings(cell: Cell | None, view: str) -> list[Reading]:
    """A batch cell as the matcher wants it. Usually one reading; more when the cell holds two batch numbers."""
    found = codes.batches(cell.value) if cell else []
    if not found:
        return []
    code = "".join(ch for ch in codes.plain(cell.value) if ch.isalnum()).upper()         # the whole cell, as char_doubt counts it. A code is found inside it
    doubt = cell.char_doubt if cell.char_doubt and len(cell.char_doubt) == len(code) else None
    if view == "o" and cell.logprob is not None:                    # the witness gives one score for the whole word
        doubt = [min(0.5, 1 - math.exp(cell.logprob))] * len(code)
    if cell.mark == "doubt":                                        # Patram itself called it unclear: about one chance in five for every character
        doubt = [max(0.5, d) for d in (doubt or [0.0] * len(code))]
    alts = cell.alternatives if cell.alternatives and len(cell.alternatives) == len(code) else None
    out = []
    for x in found:
        k = max(0, code.find(x))
        cut = lambda v: v[k:k + len(x)] if v and x in code else None                                      # noqa: E731
        out.append(Reading(x, cut(doubt), cut(alts), view))
    return out


def spelled(c: Completion) -> Cell:
    """'E E 2 6 A 0 0 5' -> one cell whose characters each carry their own probability and alternatives."""
    text = (c.text or "").strip()
    if c.error or codes.is_null(strip_marks(text)[0]):
        return Cell(None, "unreadable")
    clean, mark = strip_marks(text)
    if re.search(r"[A-Za-z]{4,}", clean):                           # a sentence around the answer: take the part that is spelled out, or the one code in it
        runs = re.findall(r"(?<![0-9A-Za-z])(?:[0-9A-Za-z][ .\-/]+){3,}[0-9A-Za-z](?![0-9A-Za-z])", clean)
        words = [w for w in re.findall(r"[0-9A-Za-z][0-9A-Za-z/\-]{2,}", clean) if any(ch.isdigit() for ch in w)]
        clean = max(runs, key=len) if runs else words[0] if len(set(words)) == 1 else ""
    chars = codes.batch(re.sub(r"[^0-9A-Za-z]", "", clean).upper()) or ""
    if not chars or len(chars) > 24:
        return Cell(None, "unreadable")
    doubt, alts = [], []
    for t in c.tokens or []:
        s = _TAG.sub("", t.text)
        s = re.sub(r"[^0-9A-Za-z]", "", s).upper()
        if not s:
            continue
        other: dict[str, float] = {}
        if len(s) == 1:
            for a, lp in t.top:
                a = re.sub(r"[^0-9A-Za-z]", "", a).upper()
                if len(a) == 1 and a != s:
                    other[a] = other.get(a, 0.0) + math.exp(lp)
        for _ in s:
            doubt.append(None if t.logprob is None else 1 - math.exp(t.logprob))
            alts.append(other)
    ok = len(doubt) == len(chars) and None not in doubt
    lps = [t.logprob for t in (c.tokens or []) if t.text.strip()]
    all_there = len(doubt) >= len(chars) and None not in lps             # the list of the server can end before the text does
    return Cell(chars, mark, min(lps) if lps and all_there else None, doubt if ok else None, alts if ok else None)


def boxes(c: Completion) -> dict:
    """Reply to prompts.where(): fractions of the page, or None where the reply was unusable."""
    o = json_object(c.text)

    def box(name):
        v = o.get(name)
        v = v.get("bbox") if isinstance(v, dict) else v
        try:
            x0, y0, x1, y1 = (float(a) / 1000 for a in v)
        except (TypeError, ValueError):
            return None
        return (x0, y0, x1, y1) if 0 <= x0 < x1 <= 1.001 and 0 <= y0 < y1 <= 1.001 else None
    return {"headings": box("headings"), "rows": box("rows"), "document": str(_plain(o.get("document")) or "").strip().lower() or None,
            "has_batch_column": o.get("has_batch_column") if isinstance(o.get("has_batch_column"), bool) else None}


def money(v) -> float | None:
    """'Rs 1,26,774.00' -> 126774.0"""
    m = re.search(r"-?\d[\d,]*(?:\.\d+)?", str(v).replace(" ", "")) if v is not None else None
    try:
        return round(float(m[0].replace(",", "")), 2) if m else None
    except ValueError:
        return None


def whole(v) -> float | None:
    """Amounts in a currency without small change, where 60.000 and 60,000 both mean sixty thousand (the public receipts)."""
    if v is None:
        return None
    s = str(v)
    neg, d = "-" in s, re.sub(r"\D", "", s)
    if not d or len(d) > 12:
        return None
    if re.fullmatch(r"\D*\d+\.\d{1,2}\D*", s):                     # 60.000 that came back as the number 60.0
        d = str(round(float(re.search(r"\d+\.\d+", s)[0]) * 1000))
    return -float(d) if neg else float(d)


_RATE = re.compile(r"\d+(?:\.\d+)?\s*%|gst\s*[@:]?\s*\d|\bclass\b|\bslab\b", re.I)
_PART = re.compile(r"\b(?:[csiu]t?gst|cess|tcs)\b|disc|round|\bsch|cr\W*/?\s*dr|\bnote\b|freight|previous|outstanding|balance|q(?:ty|uantity)|change|cash|card|paid|\bmrp\b", re.I)
_TAX = re.compile(r"\b(?:gst|tax|vat|pb1|service|charge)\b", re.I)
_ALL = re.compile(r"incl|taxable|before|after|value|net|grand|payable|sub\W*total|gross", re.I)


def amount_kind(label) -> str:
    """What an amount below the table stands for: whole (the bill), rate (one tax rate only), part (tax, discount ...) or unknown."""
    s = str(label or "").strip()
    if not s:
        return "unknown"
    if _RATE.search(s):
        return "rate"
    if _PART.search(s) or (_TAX.search(s) and not _ALL.search(s)):
        return "part"
    return "whole"


def _labelled(v) -> list[tuple[str | None, object]]:
    """(label, amount) pairs from a list of objects, a list of numbers, or one object with label: amount."""
    out = []
    for x in ([v] if isinstance(v, dict) else v if isinstance(v, list) else [] if v is None else [v]):
        if isinstance(x, dict) and "amount" in {str(k).lower() for k in x}:
            low = {str(k).lower(): y for k, y in x.items()}
            out.append((low.get("label") or low.get("name"), low["amount"]))
        elif isinstance(x, dict):
            out += [(str(k), y) for k, y in x.items() if not isinstance(y, (dict, list))]
        elif not isinstance(x, list):
            out.append((None, x))
    return out


def totals(c: Completion, kind: str = "bill") -> tuple[int | None, list[float], list[float], list[float]]:
    """Reply to prompts.totals(): (printed item count, amounts whose words say they stand for the whole bill, one amount per tax rate,
    amounts without words that may stand for the whole bill)."""
    o, num = json_object(c.text), whole if kind == "receipt" else money
    m = re.search(r"\d+", str(o.get("item_count"))) if o.get("item_count") is not None else None
    bill, rates, biggest, most = [], [], 0.0, 0.0
    for label, raw in _labelled(o.get("amounts")):
        x, what = num(raw), amount_kind(label)
        if x is None:
            continue
        biggest, most = max(biggest, x), max(most, x if what in ("whole", "unknown") else 0.0)          # cash handed over or an old balance may be larger than the bill
        (rates if what == "rate" else bill if what in ("whole", "unknown") else []).append((x, what))
    # "GST % 12.0" and "Round Off 0.01" stand in the same table, and are no subtotal of any rate.
    rates += [(x, "rate") for label, x in ((str(w or ""), num(raw)) for w, raw in _labelled(o.get("tax_rows"))) if x is not None and not ("%" in label and x in (2.5, 5, 6, 9, 12, 14, 18, 28)) and not re.search(r"round", label, re.I)]
    # Without words beside it, an amount well below the largest one is more likely a subtotal of one tax rate than the sum of the bill.
    loose = [x for x, what in bill if what == "unknown" and x >= biggest / 1.3]
    # Words can name a part of the bill too: "Cipla Total", "Page Total", "Amount B/F". Such a figure stays below the total of the bill.
    named = [x for x, what in bill if what == "whole" and x >= most / 1.3]
    return (int(m[0]) if m and 0 < int(m[0]) < 200 else None), named, [x for x, _ in rates], loose


def number(c: Completion) -> int | None:
    m = re.search(r"\d+", c.text or "")
    return int(m[0]) if m and not c.error else None
