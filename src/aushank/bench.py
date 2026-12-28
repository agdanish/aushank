"""Public benchmark of real Indian pharmacy invoices, scored by its own rule.

rajdeepsingh67/indian-pharmacy-invoices (CC BY 4.0) labels every tablet and capsule line of 134 real bills: brand, strips
bought, and the amounts printed on the line. Its card has a leaderboard, and the recorded answers behind it are public
(rajdeepsingh67/dawasaathi-reader-4b, Apache 2.0). The functions ``fold``, ``same_medicine``, ``line_ok`` and
``right_lines`` follow that repository's scorer (code/dawasaathi/bills_eval.py, real_eval.py, pipeline.py), so our numbers
can stand next to the published ones. scripts/fetch_leaderboard.py proves it: this code has to give every published total
again before it is used.

What differs is the input. The leaderboard models received plain OCR text. Patram receives the picture.
"""
from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from math import comb

from .parse import money
from .schema import ReadLine

TOLERANCE, NAME_MATCH, MAX_ITEMS = 0.5, 0.75, 12
_FOLD = str.maketrans({"0": "o", "1": "l", "i": "l", "5": "s", "8": "b", "|": "l"})
_FORMS = re.compile(r"\b(cream|crm|injection|inj|syrup|syp|solution|lotion|gel|tube|powder|pow|sachet|liquid|"
                    r"spray|drops?|suppository|shampoo|soap|ointment|oint|water|gripe|nasal)\b", re.I)


def fold(name: str) -> str:
    name = re.sub(r"\b(tab(let)?s?|cap(sule)?s?)\b\.?", " ", name.lower())
    return re.sub(r"[^a-z0-9]", "", name).replace("rn", "m").translate(_FOLD)


def same_medicine(label: str, read: str) -> bool:
    a, b = fold(label), fold(read)
    if not a or not b:
        return False
    if len(min(a, b, key=len)) >= 4 and (a in b or b in a):
        return True
    return SequenceMatcher(None, a, b).ratio() >= NAME_MATCH


def is_optional(name: str, read: str) -> bool:
    """Creams, syrups and injections are on the bill but not asked for: reading one is no invention."""
    brand = _FORMS.sub(" ", name).split()
    head = fold(" ".join(brand[:2])) if brand else ""
    return same_medicine(name, read) or (len(head) >= 4 and fold(read).startswith(head))


def strips_ok(label: dict, item: dict) -> bool:
    qty, pack = label["qty"], label.get("pack")
    return item.get("strips") == qty or (pack is not None and item.get("units") == qty * pack)


def amount_ok(label: dict, item: dict) -> bool:
    amounts = label.get("amounts")
    return amounts is None or (item.get("amount") is not None and any(abs(item["amount"] - a) <= TOLERANCE for a in amounts))


def line_ok(label: dict, item: dict) -> bool:
    return strips_ok(label, item) and amount_ok(label, item)


def match(required: list[dict], items: list[dict]) -> list[int | None]:
    """For each labelled line the first unused item with the same name, in the scorer's order."""
    used, out = set(), []
    for g in required:
        hit = next((k for k, x in enumerate(items) if k not in used and same_medicine(g["brand"], x["brand"] or "")), None)
        used |= {hit} - {None}
        out.append(hit)
    return out


def right_lines(required: list[dict], items: list[dict]) -> list[bool]:
    return [k is not None and line_ok(g, items[k]) for g, k in zip(required, match(required, items))]


def parse_answer(raw: str) -> list[dict]:
    """Items of a recorded leaderboard answer. As in the original, one bad value makes the whole answer unusable."""
    m = re.search(r"\{.*\}", raw or "", re.S)
    try:
        items = json.loads(m[0]).get("items") if m else None
    except (json.JSONDecodeError, AttributeError):
        return []
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        return []
    out = []
    for x in items:
        if not isinstance(x, dict) or not isinstance(x.get("brand"), str) or not x["brand"].strip():
            return []
        row = {"brand": x["brand"].strip()}
        for k in ("strips", "units", "amount", "pack_size", "doses_per_day"):
            v = x.get(k)
            if v is not None and (isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0):
                return []
            row[k] = v if v is None else float(v) if k == "amount" else int(v)
        out.append(row)
    return out


def items_of(lines: list[ReadLine]) -> list[dict]:
    """Our own reading as the scorer wants it: name, strips bought, amount."""
    out = []
    for ln in lines:
        qty = re.match(r"\s*(\d+)", str(ln.get("qty") or ""))
        if ln.get("product"):
            out.append({"brand": ln.get("product"), "strips": int(qty[1]) if qty else None, "units": None, "amount": money(ln.get("amount"))})
    return out if len(out) <= MAX_ITEMS else []                    # the rule that empties an answer of more than twelve items holds for ours as well


def names_for(labels: dict, lines: list[dict]) -> list[str]:
    """The public label's product name for each of our lines, or "" where the set names none that fits."""
    out = [""] * len(lines)
    for name, same in [(g["brand"], same_medicine) for g in labels.get("published") or []] + [(o, is_optional) for o in labels.get("optional") or []]:
        k = next((k for k, x in enumerate(lines) if not out[k] and x.get("product") and same(name, x["product"])), None)
        if k is not None:
            out[k] = name
    return out


def not_read(labels: dict, products: list[str | None]) -> list[dict]:
    """Labelled products of a bill that no given line names: rows a first draft has missed."""
    names = [p or "" for p in products]
    out = []
    for g in labels.get("published") or []:
        k = next((k for k, n in enumerate(names) if n and same_medicine(g["brand"], n)), None)
        if k is None:
            out.append(g)
        else:
            names[k] = ""
    for o in labels.get("optional") or []:
        k = next((k for k, n in enumerate(names) if n and is_optional(o, n)), None)
        if k is None:
            out.append({"brand": o, "qty": None, "pack": None, "amounts": []})
        else:
            names[k] = ""
    return out


def mcnemar(a: list[bool], b: list[bool]) -> tuple[int, int, float]:
    """Lines only the first reader got right, lines only the second got right, exact two-sided p."""
    x, y = sum(p and not q for p, q in zip(a, b)), sum(q and not p for p, q in zip(a, b))
    n, k = x + y, min(x, y)
    return x, y, 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)
