"""Did we read every line of the bill? Three signs, strongest first.

A skipped line is the one mistake that no confidence score can show, because nothing was read. A
medicine bill gives a way to notice: it is also a tax invoice, so its line amounts usually add up to a
total printed on the page.

  sum     the line amounts add up to an amount printed below the table that stands for the whole bill
  count   the number of lines equals the item count printed on the bill ("No. of Products : 12")
  serial  the serial numbers run 1, 2, 3 ... without a gap, and the rows of print were counted too

``proven`` is True when the sum or the count agrees. It is short for "nothing speaks against it", not a
proof in the strict sense. Without it the bill goes to a person with the sentence "a line may be missing",
however good every single line looks.

One hole in the sum: goods given free are billed at 0.00 and add nothing to it. So a jump in the serial
numbers, a table that starts with line 2, 3 or 4, or a printed count slightly above ours, overrules a sum that agrees. A free line that every look
skips, on a bill without serial numbers and without a count, stays invisible.

Another trap is closed: many bills print one subtotal per tax rate. If every line of one rate is skipped, the
rest adds up to such a subtotal. So the words beside an amount decide whether it stands for the whole bill
(parse.totals), and a sum that equals only some of the rate subtotals is refused.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

from .parse import money
from .schema import BASELINE_VIEWS, BillReading


@dataclass
class Completeness:
    proven: bool
    by: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _amounts(b: BillReading, view_kind: str) -> list[float] | None:
    """Line amounts as one kind of look read them ("" takes any look), or None when any line lacks one.
    On receipts a row without a price is a remark under an item, not a line that could not be read."""
    out = []
    for ln in b.lines:
        v = next((money(r.get("amount")) for k, r in sorted(ln.views.items(), key=lambda kv: {"s": 0, "f": 1}.get(kv[0][0], 2)) if k.startswith(view_kind) and r.get("amount")), None)
        if v is None and b.kind == "receipt":
            continue
        if v is None:
            return None
        out.append(v)
    return out


def sums_agree(lines: list[float], printed: list[float]) -> bool:
    """A sum is accepted within one paisa a line, or when the total was rounded to a whole rupee."""
    if not lines or not printed:
        return False
    s = round(sum(lines), 2)
    if len(lines) == 1:                                    # a single line proves nothing unless the total repeats it exactly
        return any(abs(s - p) < 0.005 for p in printed)
    tol = 0.01 * len(lines) + 0.005
    return any(abs(s - p) <= tol or (p == round(p) and abs(s - p) <= 0.505) for p in printed)


def some_rates_only(lines: list[float], rates: list[float]) -> bool:
    """True when the lines add up to the subtotals of some tax rates while other rates are printed as well."""
    r, s, tol = [x for x in rates if x > 0][:8], sum(lines), 0.02 + 0.01 * len(lines)
    if abs(sum(r) - s) <= tol:
        return False
    return any(abs(sum(c) - s) <= tol for k in range(1, len(r)) for c in combinations(r, k))


def assess(b: BillReading) -> Completeness:
    n, by, problems = len(b.lines), [], []
    if n and not any(k[0] in "fs" for ln in b.lines for k in ln.views if k not in BASELINE_VIEWS):
        return Completeness(False, [], ["Patram gave no table for this page, so these lines come from plain OCR alone"])
    if b.rows_in_reply > n:                                         # a sum that agrees cannot excuse a row that Patram gave and we could not use
        return Completeness(False, [], [f"the model's answer held {b.rows_in_reply} rows, and {n} could be used"])
    sets = [a for a in (_amounts(b, "s"), _amounts(b, "f"), _amounts(b, "o"), _amounts(b, "")) if a]
    fits = [a for a in sets if sums_agree(a, b.printed_amounts)]
    if not fits and n == 1 and b.counted_rows == 1:                 # one line, one printed row, and the total is that line rounded to a whole rupee
        fits = [a for a in sets if any(p == round(p) and abs(sum(a) - p) <= 0.505 for p in b.printed_amounts)]
    if not fits and (loose := [a for a in sets if sums_agree(a, b.loose_amounts)]):
        if b.counted_rows is not None and b.counted_rows <= n:       # an amount nobody named counts only when no further row of print was seen
            fits = loose
        else:
            problems.append("the lines add up only to a figure without words beside it, so it may be a part of the bill")
    if any(not some_rates_only(a, b.class_amounts) for a in fits):
        by.append("sum")
    elif fits or any(some_rates_only(a, b.class_amounts) for a in sets):
        problems.append("the lines read add up to the subtotal of some tax rates only, so lines of another rate are missing")
    elif sets and b.printed_amounts and not problems:
        problems.append("the line amounts do not add up to any total printed on the bill")
    if b.printed_count is not None:
        if b.printed_count == n:
            by.append("count")
        else:
            problems.append(f"the bill says {b.printed_count} items and {n} lines were read")
    nums = []
    for ln in b.lines:
        t = "".join(ch for ch in str(ln.best("sno") or "") if ch.isdigit())
        nums.append(int(t) if t else None)
    if n and all(x is not None for x in nums):
        if nums == list(range(nums[0], nums[0] + n)):
            if b.counted_rows == n and nums[0] == 1:
                by.append("serial")
        else:
            problems.append("the serial numbers have a gap or a repeat")
    if b.kind == "list":                                   # no totals on a list: only a gap in the serial numbers can show a skipped row
        gap = not nums or any(x is None for x in nums) or nums != list(range(nums[0], nums[0] + n))
        return Completeness(not gap, [] if gap else ["serial"], ["the serial numbers have a gap or a repeat"] if gap else [])
    if b.counted_rows and b.counted_rows > n and not by:
        problems.append(f"about {b.counted_rows} rows of print were seen and {n} were read")
    seen = [(i, x) for i, x in enumerate(nums) if x is not None]                                                              # one that was not read must not hide the gap beside it
    jump = all(q > p for (_, p), (_, q) in zip(seen, seen[1:])) and any(q - p > j - i for (i, p), (j, q) in zip(seen, seen[1:]))         # 1, 2, 4
    twice = len({x for _, x in seen}) < len(seen)                                                                              # 1, 2, 2, 4: the count may agree because one line came twice
    more = b.printed_count is not None and n < b.printed_count <= n + 3                                                       # far more is a count of packs
    late = n > 0 and nums[0] is not None and 1 < nums[0] <= 4                                                                 # 2, 3, 4: a free first line. Page two starts higher
    unread = b.counted_rows is not None and b.counted_rows > max(n + 3, 1.6 * n)                       # a second bill or table on the same photo adds up by itself, and its own item count says nothing about the other
    if "sum" in by and unread:
        return Completeness(False, by, [*problems, f"the amounts add up, but about {b.counted_rows} rows of print were seen and {n} were read: is there a second table?"])
    # The first column is not always a serial number: quantities and rack numbers come as 3, 3, 3 or 1, 9, 10. Such a column is no evidence where the amounts add up and exactly the rows
    # that were read were counted in the picture. What can be a series stays evidence: it rises, and lacks three numbers at most or begins with 1, 2. The count alone cannot outweigh it, because
    # the table is looked for where Patram said it was, and one wrong box can hide a free first line from the strips and from the count (red team round 4).
    order = [x for _, x in seen]
    series = all(q > p for p, q in zip(order, order[1:])) and bool(order) and (max(order) <= n + 3 or order[:2] == [1, 2])
    if b.counted_rows == n and not series:
        late = jump = False
    if "sum" in by and (jump or more or late):
        return Completeness(False, by, [*problems, "the amounts add up, but a line that costs nothing may have been skipped"])
    # A sum that agrees outweighs a miscounted item number; a count that agrees does not outweigh a wrong sum.
    proven = "sum" in by or ("count" in by and not twice and not any("add up" in p for p in problems)) or ("count" in by and "serial" in by)
    return Completeness(proven, by, [] if proven else problems or ["nothing on the page confirms the number of lines"])
