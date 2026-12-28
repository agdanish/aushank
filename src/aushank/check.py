"""A stored reading plus a failed-batch list -> what the shop should do. Pure code: no model call here."""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from . import codes, complete, parse
from .match import CHECK, NO_MATCH, STOP, Decision, Matcher
from .schema import BillReading, Line, uses

NO_DOUBT = "The server gave no probabilities, so this check cannot tell how sure Patram was."
SOME_DOUBT = "For some lines the server gave no probabilities, so this check cannot tell how sure Patram was of them."
NOT_A_GUARANTEE = "No match does not mean a medicine is safe. It means the batch is not in the lists held."


@dataclass
class LineResult:
    index: int
    sno: str | None
    product: str | None
    batch: str | None
    expiry: str | None
    qty: str | None
    status: str
    reasons: list[str]
    candidates: list[dict] = field(default_factory=list)
    readings: dict[str, str | None] = field(default_factory=dict)
    band: tuple[int, int] | None = None
    strip: int | None = None
    span: tuple[int, int] | None = None


@dataclass
class BillResult:
    doc_id: str
    status: str                      # stop | check | no_match | cannot_check
    headline: str
    lines: list[LineResult]
    rows_proven: bool
    proof: list[str]
    problems: list[str]
    coverage: str                    # which monthly lists were searched
    list_size: int
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


ALL = "fspo"          # page, strips, spelled batch numbers, OCR witness

_PLAIN = {"cut off": "One answer of the model was cut off, so lines may be missing.", parse.NO_TABLE: "The model gave no table for a part of this page.",
          "could not be read": "Some rows of the model's answer could not be used.", "repeated rows": "The model repeated some rows. The repeats were left out."}


def plain(warnings: list[str]) -> list[str]:
    """Notes about the reading in everyday words, each once."""
    return list(dict.fromkeys(next((t for k, t in _PLAIN.items() if k in w), w[:1].upper() + w[1:].rstrip(".") + ".") for w in warnings))


def readings(ln: Line, use: str = ALL) -> list:
    """Every reading of this line's batch number, from the views named in ``use``."""
    return [r for k, v in ln.views.items() if uses(k, use) for r in parse.readings(v.cells.get("batch"), k)]


def expiry(ln: Line, use: str = ALL) -> str | None:
    """The expiry most views agree on. A tie between two different months counts as unknown."""
    got = Counter(x for x in (codes.expiry(v.get("expiry")) for k, v in ln.views.items() if uses(k, use)) if x)
    if not got:
        return None
    top = got.most_common(2)
    return top[0][0] if len(top) == 1 or top[0][1] > top[1][1] else None


HARDLY = math.log(0.35)         # below this probability of the least certain token a second look is due. Of 55 answers of the real Patram that were another text altogether,
#                                 50 lay below it, and 1 to 2 of 100 right ones (other teams' recordings, scripts/real_readings.py)


def least_certain(ln: Line, use: str = ALL) -> float | None:
    """How sure was Patram of this batch number in its best look? Log probability of the least certain token. None: no probabilities, or two looks gave the same number."""
    got = [(k, codes.batch(v.cells["batch"].value), v.cells["batch"].logprob) for k, v in ln.views.items() if uses(k, use) and "batch" in v.cells]
    ours = [lp for k, text, lp in got if text and lp is not None and k[0] != "o"]
    return max(ours) if ours and max(Counter(text for _, text, _ in got if text).values()) < 2 else None


def hardly_read(ln: Line, use: str = ALL) -> bool:
    lp = least_certain(ln, use)
    return lp is not None and lp < HARDLY


def borrowed(b: BillReading) -> set[str]:
    """Batch numbers that stand on two different medicines of one bill. One of the two was probably read from the neighbouring line."""
    users: dict[str, set[str]] = {}
    strengths: dict[str, set[str]] = {}
    for ln in b.lines:
        if c := codes.batch(ln.best("batch")):
            users.setdefault(c, set()).add(" ".join(sorted(codes.product_words(ln.best("product")))))
            if s := codes.strength(ln.best("product")):
                strengths.setdefault(c, set()).add(s)
    return {c for c, names in users.items() if len(strengths.get(c, ())) > 1 or len(names - {""}) > 1 and min(codes.product_overlap(x, y) for x in names for y in names) < 0.5}


_SIGNS = re.compile(r"[\s,;|/\-():.]+")


def listed_part(ln: Line, m: Matcher, use: str = ALL) -> str:
    """A listed number that stands letter for letter in a batch cell beside something of another column: "TST2301/CIPLA", "TST2301(04/27)", "687 SUN". Joined, such a cell looks like
    nothing on the list. Only an exact number counts here, so this costs hardly any eye checks. Three characters are enough where a blank stands beside them."""
    for k, v in ln.views.items():
        raw = codes.plain(v.get("batch") or "") if uses(k, use) else ""
        for signs, least in ((_SIGNS, 4), (re.compile(r"\s+"), 3)):
            for x in signs.split(raw):
                c = codes.batch(x)
                if c and len(c) >= least and not (least == 4 and len(c) == 4 and c.isdigit()) and c != codes.batch(raw) and c in m.reg.index:      # MRCL-7645 is one number; 7645 by itself another
                    return c
    return ""


def line_decision(ln: Line, m: Matcher, use: str = ALL) -> Decision:
    rs = readings(ln, use)
    d = m.decide(rs, expiry(ln, use), ln.best("product", use))
    if d.status == NO_MATCH and set(use) & set("fsp") and not any(r.view[0] != "o" for r in rs):
        return Decision(CHECK, d.score, ["Patram gave no batch number for this line; only plain OCR did"], d.candidates, always=True)
    looked = [k for k in ln.views if uses(k, use) and "batch" in ln.views[k].cells]
    marked = any(ln.views[k].cells["batch"].mark == "unreadable" for k in looked)
    if d.status == NO_MATCH and marked and len({r.view for r in rs}) < 2:          # pieces of one cell are one look
        return Decision(CHECK, d.score, ["Patram marked this batch number as unreadable in one look"], d.candidates, always=True)
    if d.status == NO_MATCH and listed_part(ln, m, use):
        return Decision(CHECK, d.score, ["a part of what stands in the batch column is a number on the failed list"], d.candidates, always=True)
    if d.status != STOP and not d.always:                        # the answer may be another text altogether, and then nothing on the list looks like it
        d.score = m.ch.allow_for(d.score, m.ch.another(least_certain(ln, use)))
        if d.status == NO_MATCH and d.score >= m.policy.threshold:
            return Decision(CHECK, d.score, ["Patram was very unsure of this batch number, and no other look confirms it"], d.candidates)
    return d


def check(b: BillReading, m: Matcher) -> BillResult:
    b = b.only(ALL)
    comp = complete.assess(b)
    out, twice = [], borrowed(b)
    for ln in b.lines:
        d = line_decision(ln, m)
        if d.status == NO_MATCH and codes.batch(ln.best("batch")) in twice:
            d = Decision(CHECK, d.score, ["the same batch number stands on another medicine of this bill, so it may have been read from the wrong line"], d.candidates, always=True)
        shown = codes.batch(ln.best("batch")) and ln.best("batch")
        spelled = next((v.get("batch") for k, v in ln.views.items() if k[0] == "p" and v.get("batch")), None)
        out.append(LineResult(ln.index, ln.best("sno"), ln.best("product"), shown or spelled, ln.best("expiry"), ln.best("qty"), d.status, d.reasons,
                              [{"batch": c.entry.batch, "product": c.entry.product, "expiry": c.entry.expiry, "maker": c.entry.maker,
                                "reason": c.entry.reason, "list": c.entry.list, "source": c.entry.source, "score": round(c.score, 2),
                                "differs": c.differs, "expiry_agrees": c.expiry_agrees} for c in d.candidates],
                              {k: v.get("batch") for k, v in ln.views.items() if "batch" in v.cells}, ln.band, ln.strip,
                              next((v.span for v in ln.views.values() if v.span), None)))
    stop, look, n = sum(x.status == STOP for x in out), sum(x.status == CHECK for x in out), len(out)
    unread = n > 0 and all(x.batch is None for x in out)
    cannot = n == 0 or unread or (b.has_batch_column is False and not any(readings(ln, "o") for ln in b.lines))      # OCR may overrule Patram on this
    read = [[c.logprob for k, v in ln.views.items() if k[0] != "o" and (c := v.cells.get("batch")) and c.value] for ln in b.lines]
    dark = [all(lp is None for lp in x) for x in read if x]                  # per line that Patram read: was no probability given at all?
    blind = n > 0 and all(dark)
    if n == 0:
        head = "CANNOT CHECK: no medicine lines could be read on this page. Take a sharper photo of the whole table."
    elif cannot:
        head = "CANNOT CHECK: no batch numbers could be read on this page. Look at the packs, or type the batch numbers in."
    elif stop:
        head = f"STOP SALE: {stop} line{'s' if stop > 1 else ''} on the failed list. Check the pack and tell your supplier."
    elif look:
        head = f"CHECK BY EYE: {look} of {n} lines."
    else:
        head = f"No match in the lists held ({m.reg.coverage}) for the {n} lines read."
    if n and not cannot and not comp.proven:                       # nothing found among the lines read must not be the first thing said about a bill with a hidden line
        head = f"A LINE MAY BE MISSING: count the lines on the bill. {head}" if not (stop or look) else head + " A line may be missing: count the lines on the bill."
    if cannot:
        for x in out:
            x.status = CHECK
    return BillResult(b.doc_id, "cannot_check" if cannot else "stop" if stop else "check" if look or not comp.proven else "no_match", head, out, comp.proven, comp.by, comp.problems, m.reg.coverage, len(m.reg), plain(b.warnings) + ([NO_DOUBT] if blind else [SOME_DOUBT] if any(dark) else []))
