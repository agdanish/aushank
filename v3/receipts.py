"""V3, receipts: CORD v2 (Park et al. 2019, CC BY 4.0), photographed shop and restaurant receipts whose rows people have labelled. Exploratory.

This file holds what every receipt script shares: the three parts, the questions that Patram is asked, and the lock on the part for confirmation.
  test         100 receipts, read by V1 on a GPU. Seen, so development only
  validation   100 receipts, development
  locked       300 of the 800 train receipts, for confirmation. Nobody opens them before docs/v3/V3_LOCKS.json is committed
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from aushank import complete, page, parse, prompts, witness                                  # noqa: E402  frozen, read only
from aushank.reader import Config, Doc, Reader, _Page              # noqa: E402
from aushank.schema import BillReading, Cell, Completion, Line, Params, ReadLine, Request                         # noqa: E402

RAW, OUT = ROOT / "v3data/receipts/raw", ROOT / "results/v3"
LOCKED, LOCKS = OUT / "receipts_locked.json", ROOT / "docs/v3/V3_LOCKS.json"
WORD, SAMPLE = "aushank-v3-receipts", 300                          # the fixed word and the size of the locked sample
DEV = ("test", "validation")
FROZEN = ("v3/receipts.py", "scripts/v3/receipts_read.py", "scripts/v3/receipts_ocr.py", "scripts/v3/receipts_eval.py", "results/v3/receipts_locked.json")      # what the lock file has to name before the locked part opens


def mark(text: str) -> str:
    return hashlib.sha256(f"{WORD}|{text}".encode()).hexdigest()


def file_mark(f: str) -> str:
    return hashlib.sha256((ROOT / f).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


# ---- the lock ------------------------------------------------------------------------------------
def closed() -> list[str]:
    """Why the locked part must stay closed. An empty list opens it."""
    if not LOCKS.exists():
        return ["docs/v3/V3_LOCKS.json does not exist: V3 is not frozen"]
    git = lambda *a: subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True).returncode                                  # noqa: E731
    if git("cat-file", "-e", f"HEAD:{LOCKS.relative_to(ROOT).as_posix()}") or git("diff", "--quiet", "HEAD", "--", str(LOCKS)):
        return ["docs/v3/V3_LOCKS.json is not committed: V3 is not frozen"]
    want = json.loads(LOCKS.read_text(encoding="utf-8")).get("files", {})
    return [f"{f} is not in the freeze" if f not in want else f"{f} differs from the freeze" for f in FROZEN if f not in want or not (ROOT / f).exists() or file_mark(f) != want[f]]


# ---- the pictures and labels ---------------------------------------------------------------------
def parquet(part: str):
    """Rows of the published files of one part, one at a time, in their published order, as (doc_id, picture bytes, label text)."""
    import pyarrow.parquet as pq
    n = 0
    for f in sorted(RAW.glob(f"{part}-*.parquet")):
        for batch in pq.ParquetFile(f).iter_batches(batch_size=16):
            for r in batch.to_pylist():
                yield f"cord-{part}-{n:03d}", r["image"]["bytes"], r["ground_truth"]
                n += 1
    if not n:
        raise SystemExit(f"the {part} files are not here. Run: .venv/bin/python scripts/v3/receipts_fetch.py {part}")


@lru_cache(maxsize=2)
def load(part: str) -> dict[str, tuple[bytes, dict]]:
    """doc_id -> (picture bytes, label), in the order in which the receipts are read. The one door to every receipt."""
    if part in DEV:
        got = {i: (b, json.loads(g)) for i, b, g in parquet(part)}
        return {i: got[i] for i in sorted(got, key=mark)}
    if part != "locked":
        raise ValueError("a part is test, validation or locked")
    if why := closed():
        raise SystemExit("REFUSED, the locked receipts stay closed\n" + "\n".join(why))
    want = {x["doc_id"]: x for x in json.loads(LOCKED.read_text(encoding="utf-8"))["sample"]}
    got = {i: (b, g) for i, b, g in parquet("train") if i in want}
    if odd := [i for i in want if i not in got or hashlib.sha256(got[i][0]).hexdigest() != want[i]["picture"] or hashlib.sha256(got[i][1].encode()).hexdigest() != want[i]["label"]]:
        raise SystemExit(f"REFUSED: {len(odd)} receipts are not those of the lock, first {odd[0]}")
    return {i: (got[i][0], json.loads(got[i][1])) for i in want}


# ---- the questions -------------------------------------------------------------------------------
def questions(doc_id: str, picture) -> tuple[_Page, list[Request]]:
    """Two questions about one and the same picture, both word for word those of V1, drawn by V1's own code: the list of items, and the amounts below it.
    The second one is what the arithmetic needs. The server keeps the picture in its memory, so it costs about a third of the first."""
    pg = _Page(Doc(doc_id, picture, "receipts", "receipt", None))
    r = Reader(None, Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8"))))
    whole = lambda: pg.whole                                                                                                       # noqa: E731
    return pg, [r._req(pg, "f", prompts.table("receipt"), whole), r._req(pg, "totals", prompts.totals("receipt"), whole, Params(900))]


# ---- what counts as a printed item row -------------------------------------------------------------
RULE = """A printed item row is one thing that the shop charged for: a name with its price, however many lines of print it takes up.
  1. Every entry of the item list with a name and any price of its own (row price, unit price or subtotal of the row, also 0) is a row.
  2. An addition printed under an item ("add chicken box 909") is a row of its own when its price is above zero, because the sum is wrong without it.
  3. No row, and so neither missing when left out nor extra when read: an addition without a price or at price 0 ("less ice"), a remark or size on its own line, and an entry without any price.
  4. A quantity line ("2 x 4.000"), a heading over an item, a second line of a long name and a discount on one item belong to that item.
  5. Subtotals, tax, service, rounding, discounts on the whole receipt (also where CORD lists one as an item, with a price below zero), payment and change are never rows.
Name and price as the people of CORD typed them. Where they left a price out (a masked digit), the unit price or the quantity stands for it."""


def _many(v) -> list:
    return v if isinstance(v, list) else [] if v is None else [v]


def _text(v) -> str:
    return " ".join(str(x) for x in _many(v) if isinstance(x, (str, int, float))).strip()


def norm(s) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


@dataclass
class Item:
    name: str
    also: list[str]                                                # other print of the same item: heading, remark, additions, article number
    prices: set[float]
    qty: str | None
    row: bool                                                      # a printed item row in the sense of RULE. Else print that may be read or left out
    zero: bool = False                                             # an addition printed with price 0: the receipt's kind of free line


def items(label: dict) -> list[Item]:
    out = []
    for m in _many(label["gt_parse"].get("menu")):
        if not isinstance(m, dict):
            continue
        subs = [s for s in _many(m.get("sub")) if isinstance(s, dict)]
        price = lambda x, keys: {p for k in keys for v in _many(x.get(k)) if (p := parse.whole(v)) is not None}                       # noqa: E731
        own = price(m, ("price", "itemsubtotal", "unitprice"))
        n = "".join(c for c in _text(m.get("cnt")).split(".")[0] if c.isdigit())
        out.append(Item(_text(m.get("nm")), [x for x in (_text(m.get("etc")), _text(m.get("num")), *(_text(s.get("nm")) for s in subs)) if x], own, n or None, bool(own) and min(own) >= 0 and bool(_text(m.get("nm")))))
        for s in subs:
            if _text(s.get("nm")):
                p = price(s, ("price", "unitprice"))
                out.append(Item(_text(s["nm"]), [], p, _text(s.get("cnt")) or None, any(v > 0 for v in p), p == {0.0}))
    return out


def below(label: dict) -> list[tuple[str, float]]:
    """Amounts printed below the items, with the name of their field: what is read as an item although it is a total."""
    g = label["gt_parse"]
    return [(k, p) for part in ("sub_total", "total", "void_menu") for d in _many(g.get(part)) if isinstance(d, dict) for k, v in d.items() for x in _many(v) if (p := parse.whole(x)) is not None]


# ---- a reading against the label -------------------------------------------------------------------
def alike(a, b) -> float:
    """0 to 1. A name that holds the other one whole counts as nearly the same: names are cut, and sizes or numbers stand in front."""
    x, y = norm(a), norm(b)
    if not x or not y:
        return 0.0
    r = SequenceMatcher(None, x, y, autojunk=False).ratio()
    return max(r, 0.9) if min(len(x), len(y)) >= 4 and (x in y or y in x) else r


def same(product, amount, name, also, prices) -> float:
    """How surely a line that was read is this item: above 0 is a match. The name decides. The price alone does only when a line has no name or a name that is partly right."""
    n = max([alike(product, name), alike(product, f"{name} {' '.join(also)}"), *(0.85 * alike(product, a) for a in also if len(norm(a)) >= 4)])
    p = amount is not None and amount in prices
    if n >= 0.6 or p and (n >= 0.35 or not norm(product)):
        return n + 0.7 * p + 0.01
    return 0.0


@dataclass
class Found:
    missing: list[str] = field(default_factory=list)               # printed item rows that stand in no line that was read
    merged: list[str] = field(default_factory=list)                # those of them whose name stands inside another line
    repeated: list[str] = field(default_factory=list)              # one printed row given twice
    totals: list[str] = field(default_factory=list)                # a total, tax or payment given as an item
    other: list[str] = field(default_factory=list)                 # other print of the receipt given as an item: a heading, a discount, a remark
    nowhere: list[str] = field(default_factory=list)               # neither the label nor OCR has it anywhere on the receipt
    wrong_price: list[str] = field(default_factory=list)           # row found, price read differently. No error of completeness
    rows: int = 0
    zero: tuple[int, int] = (0, 0)                                 # additions at price 0: read, printed

    @property
    def wrong(self) -> bool:
        """A printed item row is missing, or a line is shown that is no printed item row."""
        return bool(self.missing or self.merged or self.repeated or self.totals or self.other or self.nowhere)


_BELOW = re.compile(r"total|tax|pajak|ppn|pb1|cash|tunai|change|kembali|service|\bdisc|diskon|round|pembulatan|payment|bayar|card|debit|qty|items?\b", re.I)


def compare(label: dict, read: list[tuple[str | None, float | None]], ocr: str = "") -> Found:
    """``read``: (name, price) of every line; ``ocr``: all words that OCR saw, for telling other print of the receipt from what stands nowhere on it."""
    its, out = items(label), Found()
    out.rows = sum(i.row for i in its)
    score = np.array([[same(n, a, i.name, i.also, i.prices) for i in its] for n, a in read], float).reshape(len(read), len(its))
    # printed rows go first where a line fits a row and a remark equally well
    r, c = linear_sum_assignment(-(score + 0.02 * np.array([i.row for i in its], float) * (score > 0))) if score.size else ([], [])
    at = {int(j): int(k) for k, j in zip(r, c) if score[k, j] > 0}
    used = set(at.values())
    say = lambda k: f"{read[k][0]} | {'' if read[k][1] is None else format(read[k][1], '.0f')}"                                      # noqa: E731
    for j, i in enumerate(its):
        if j in at:
            if i.row and i.prices and read[at[j]][1] not in i.prices:
                out.wrong_price.append(f"{say(at[j])} for {i.name} {sorted(i.prices)}")
        elif i.row:
            inside = len(norm(i.name)) >= 4 and any(norm(i.name) in norm(n) and k in used for k, (n, _) in enumerate(read))
            (out.merged if inside else out.missing).append(f"{i.name} {sorted(i.prices)}")
    low, words = below(label), norm(ocr)
    for k, (n, a) in enumerate(read):
        if k in used:
            continue
        twin = max((j for j, i in enumerate(its) if score[k, j] > 0 and (alike(n, i.name) >= 0.6 or a is not None and a in i.prices)), key=lambda j: score[k, j], default=None)
        if _BELOW.search(n or "") or a and a in {p for _, p in low} and (twin is None or not norm(n)):
            out.totals.append(say(k))
        elif twin is not None:
            (out.repeated if its[twin].row else out.other).append(say(k))        # a piece of a remark that ran over two lines is other print, no second row
        elif len(norm(n)) >= 3 and (norm(n) in words or norm(n) in norm(json.dumps(label.get("valid_line"))) or _somewhere(n, ocr)):
            out.other.append(say(k))
        else:
            out.nowhere.append(say(k))
    z = [j for j, i in enumerate(its) if i.zero]
    out.zero = (sum(j in at for j in z), len(z))
    return out


def _somewhere(name, ocr: str) -> bool:
    return any(alike(name, line) >= 0.6 for line in ocr.split("\n"))


# ---- the receipt's own rows, from plain OCR and ink --------------------------------------------------
_PRICE = re.compile(r"(?:rp\.?|idr|@)?\s*[-(]?\s*(?:\d{1,3}(?:\s?[.,]\s?\d{3})+(?:[.,]\d{2})?|\d{3,7}(?:[.,]\d{2})?|0)\s*[)-]?(?:\s?[a-z*])?", re.I)
_TOTAL = re.compile(r"sub\s*-?t|\btotal|\bt[o0]tal|\bttl\b|\btl\b|amount\s*due|net\s*sales|\btax\b|pajak|\bppn\b|\bpb[1il]\b|\bcash\b|\btunai\b|\bchange\b|kembali|\bservice\b|\bsvc\b|\bbayar\b|\bpayment\b|\bcard\b|\bdebit\b|\bitems?\s*[:x]?\s*\d*$|jumlah|rounding|pembulatan|grand", re.I)
_OFF = re.compile(r"\bdisc|diskon|potongan|^-|\(-", re.I)


@dataclass
class Row:
    """One price at the right edge of the receipt, and the words that belong to it."""
    text: str
    price: float
    band: tuple[float, float]
    off: bool = False                                              # a discount line: it belongs to the item above it


@dataclass
class Inventory:
    rows: list[Row] = field(default_factory=list)
    ended: bool = False                                            # the first line of the totals was seen below the items
    names: list[str] = field(default_factory=list)                 # every line of OCR down to the totals: a name can stand there although its price was misread
    edge: float = 0.0                                              # where the prices end, the width of the print, and the height of a line, in pixels
    wide: float = 0.0
    tall: float = 0.0
    faint: list[tuple[float, float]] = field(default_factory=list) # print at the right edge between the first item and the totals that OCR gave no word for


def inventory(ocr: dict) -> Inventory:
    """Rows with a price at the right edge, from the first one down to the first line of the totals. Needs no headings. ``ocr``: one line of receipts_ocr_<part>.jsonl."""
    words = [witness.Word(t, *v) for t, *v in ocr["words"]]
    out = Inventory()
    if not words:
        return out
    lines = witness.rows(words)
    ends = []                                                      # the right edge of the prices: where most of them end
    for ln in lines:
        if m := _tail(ln):
            ends.append(m[1])
    if not ends:
        return out
    wide = max(w.x1 for w in words) - min(w.x0 for w in words)
    edge = max(ends, key=lambda e: (sum(abs(e - x) <= 0.05 * wide for x in ends), e))
    lines = [x for ln in lines if (x := [w for w in ln if w.x0 < edge + 0.02 * wide])]        # print beside the receipt, such as the next sheet
    wait, last = [], None
    for ln in lines:
        text, tail = " ".join(w.text for w in ln), _tail(ln)
        band = (min(w.y0 for w in ln), max(w.y1 for w in ln))
        right = tail is not None and abs(tail[1] - edge) <= 0.09 * wide
        if _TOTAL.search(tail[2] if tail else text) and (right or out.rows):
            if out.rows:
                out.ended, last = True, band
                break
            wait = []
            continue
        out.names.append(text)
        if right:
            name = " ".join([*wait[-3:], tail[2]]).strip()
            if sum(c.isalnum() for c in name) >= 1:
                out.rows.append(Row(name, tail[0], band, bool(_OFF.search(tail[2])) or "-" in tail[3] and sum(c.isalpha() for c in tail[2]) < 3))
            wait = []
        elif out.rows and sum(c.isalpha() for c in out.rows[-1].text) < 3 and sum(c.isalpha() for c in text) >= 3:
            out.rows[-1].text += " " + text                        # a tilted photo: the name on the left stands lower than its price
        else:
            wait.append(text)
        last = band
    if out.rows:
        out.edge, out.wide, out.tall = edge, wide, float(np.median([w.y1 - w.y0 for w in words]))
        top, bottom = out.rows[0].band[0] - 1.6 * out.tall, last[0] if out.ended else out.rows[-1].band[1] + 1.6 * out.tall
        left = edge - COLUMN * wide
        for a, b in ocr.get("column", []):                         # print in the column of prices, from pixels alone
            covered = sum(max(0.0, min(b, w.y1) - max(a, w.y0)) for w in words if w.x1 > left and w.x0 < edge + 0.03 * wide)
            if top < (a + b) / 2 < bottom and covered < 0.35 * (b - a):
                out.faint.append((a, b))
    return out


COLUMN = 0.16                                                      # the column of prices is this part of the width of the print


def column(img, ocr: dict) -> list[list[int]]:
    """Rows of ink in the column of prices alone. A row of print across the whole page can hide that one of its cells was never read; this column holds one price a row."""
    inv = inventory({**ocr, "column": []})
    if not inv.rows:
        return []
    x0, x1 = max(0, int(inv.edge - COLUMN * inv.wide)), min(img.width, int(inv.edge + 0.01 * inv.wide))
    on = page._no_rules(page.ink(img))[:, x0:x1].sum(1) >= max(2, 0.1 * inv.tall)
    out, start = [], None
    for y, o in enumerate([*on, False]):
        if o and start is None:
            start = y
        elif not o and start is not None:
            if out and start - out[-1][1] <= 0.12 * inv.tall:
                out[-1][1] = y
            else:
                out.append([start, y])
            start = None
    return [[a, b] for a, b in out if 0.35 * inv.tall <= b - a <= 1.7 * inv.tall]


def _tail(ln) -> tuple[float, float, str, str] | None:
    """(price, right edge, words in front of it, the price as printed) when a printed line ends in a price."""
    w = ln[-1]
    parts = w.text.strip()
    m = re.search(r"(?:^|(?<=[\s:.*xX@a-z)]))" + _PRICE.pattern + r"$", parts, re.I)
    if not m or (v := parse.whole(re.sub(r"(?<=\d)[.,]00$", "", re.sub(r"[^\d.,-]", "", m[0]).strip(".,")) or None)) is None:
        return None
    return abs(v), w.x1, " ".join([*(x.text for x in ln[:-1]), parts[: m.start()]]).strip(), m[0]


# ---- is every row there? -----------------------------------------------------------------------------
@dataclass
class Read:
    """One line of Patram's list."""
    name: str | None
    price: float | None


def patram(f_text: str, cut: bool = False) -> list[Read]:
    return [Read(x.get("product"), parse.whole(x.get("amount"))) for x in parse.lines(Completion(f_text, truncated=cut), "f")[0]]


def only_items(lines: list[Read]) -> tuple[list[Read], list[Read]]:
    """(items, lines set aside). A line named total, tax, payment or discount is no item, and nothing after the first total is one."""
    keep, aside, over = [], [], False
    for x in lines:
        total = bool(_TOTAL.search(x.name or ""))
        over |= total and x.price is not None
        (aside if over or total or _OFF.search(x.name or "") else keep).append(x)
    return keep, aside


def arithmetic(lines: list[Read], totals_text: str) -> bool:
    """V1's rule for receipts, the frozen code: the prices of the lines add up to an amount below them that stands for the whole receipt."""
    b = BillReading("", [Line(k, {"f": ReadLine({"product": Cell(x.name), "amount": Cell(None if x.price is None else f"{x.price:.0f}")}, "f", k)}) for k, x in enumerate(lines)], kind="receipt", rows_in_reply=len(lines))
    b.printed_count, b.printed_amounts, b.class_amounts, b.loose_amounts = parse.totals(Completion(totals_text), "receipt")
    return complete.assess(b).proven


def ledger(lines: list[Read], inv: Inventory) -> list[str]:
    """What speaks against 'every row was read'. Empty: each price at the right edge is claimed by one line, each line stands on one price, and no ink there is left over."""
    rows, why = [r for r in inv.rows if not r.off], []
    if not lines:
        return ["nothing was read"]
    if not rows:
        return ["OCR found no price at the right edge"]
    score = np.array([[same(x.name, x.price, r.text, [], {r.price}) or (0.5 if x.price is not None and x.price == r.price else 0.0) for r in rows] for x in lines], float)
    a, c = linear_sum_assignment(-score)
    got = {int(k): int(j) for k, j in zip(a, c) if score[k, j] > 0}
    why += [f"nobody claims the price {rows[j].price:.0f} ({rows[j].text[:40]})" for j in range(len(rows)) if j not in got.values()]
    free = [t for t in inv.names if not any(alike(lines[k].name, t) >= 0.6 for k in got)]                       # one line of OCR holds up one line of Patram
    for k, x in enumerate(lines):
        if k in got:
            continue
        if t := max((t for t in free if alike(x.name, t) >= 0.6), key=lambda t: alike(x.name, t), default=None):
            free.remove(t)
        elif x.price or norm(x.name) not in norm("".join(inv.names)):
            why.append(f"no row stands under the line {x.name} | {x.price}")
    why += [f"print at the right edge, height {p} to {q}, that OCR gave no word for" for p, q in inv.faint]
    if not inv.ended:
        why.append("the end of the list was not found")
    return why


def judge(lines: list[Read], totals_text: str, inv: Inventory, adds_up: bool | None = None) -> dict[str, bool]:
    """Rule -> does it call the list complete? What it does not, a person counts. ``adds_up`` overrules the arithmetic (a row that costs nothing changes no sum)."""
    s = bool(lines) and (arithmetic(lines, totals_text) if adds_up is None else adds_up)
    same_count = bool(lines) and sum(x.price is not None for x in lines) == sum(not r.off for r in inv.rows)
    why = ledger(lines, inv)
    whole, over = not why, any(w.startswith(("nobody claims", "print at")) for w in why)                         # over: a price or ink that stands for a row nobody read
    return {"arithmetic": s, "same_count": same_count, "arithmetic_or_same_count": s or same_count, "ledger": whole, "ledger_or_arithmetic": whole or s, "ledger_or_undisputed_arithmetic": whole or s and not over, "ledger_and_arithmetic": whole and s,
            "arithmetic_and_same_count": s and same_count}
