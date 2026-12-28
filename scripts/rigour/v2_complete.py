#!/usr/bin/env python3
"""V2 prototype: has every printed row of the table been read? Development only. V1 does not use it and is not changed by it.

One mechanism, a row ledger. Every row of ink inside the medicine table must be claimed by exactly one line that was read, and every
line that was read must stand on one row of ink. The rows of ink come from the picture and never from Patram, so a row that Patram skips
stays visible. The arithmetic of the bill is a second, independent witness.

  verified     every row of ink is claimed, every line has its row, and the sum or the item count of the bill agrees
  uncertain    anything else, with the rows of ink that nobody claims, as pixel bands that can be shown to a person
  unreadable   no line was read, or no row of ink could be found, so there is nothing to compare

Pure functions; no model, no network.
  python scripts/rigour/v2_complete.py IMAGE READING.json
READING.json: {"head": [top, bottom] | null, "batch_span": [left, right] | null, "arithmetic": true | false, "contradictions": [...],
"lines": [{"band": [top, bottom] | null}, ...]} with pixels of the straightened page (aushank.page.straighten).
"""
from __future__ import annotations

import json
import statistics
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

VERIFIED, UNCERTAIN, UNREADABLE = "verified", "uncertain", "unreadable"
Band = tuple[int, int]


@dataclass
class PageState:
    state: str
    rows: int                                              # rows of ink in the table
    lines: int                                             # lines read
    uncovered: list[Band] = field(default_factory=list)    # rows of ink that no line claims
    unlocated: list[int] = field(default_factory=list)     # lines without a row of ink: repeated or invented
    reasons: list[str] = field(default_factory=list)


def _mid(b) -> float:
    return (b[0] + b[1]) / 2


def ink_rows(img, head: Band | None, batch_span: Band | None = None) -> list[Band]:
    """Rows of print between the headings and the end of the table, from pixels alone. ``img``: the straightened page.
    The table ends at the first gap of more than 2.2 line steps, or at a row without ink in the batch column."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    from aushank import page                                # read only: the frozen detector of print rows
    if head is None:
        return []
    top = max(0, int(head[1]) - 2)
    rows = page.text_rows(img, top, img.height)
    if not rows:
        return []
    h = statistics.median(b - a for a, b in rows)
    rows = [r for r in rows if _mid(r) > head[1] + 0.15 * h]
    steps = [_mid(b) - _mid(a) for a, b in zip(rows, rows[1:])]
    step = max(1.3 * h, statistics.median(sorted(steps)[: max(1, (len(steps) + 1) // 2)]) if steps else 2 * h)
    m, out, last = page.ink(img), [], None
    for r in rows:
        if last is not None and _mid(r) - last > 2.2 * step:
            break
        if batch_span is not None:
            x0, x1 = max(0, int(batch_span[0])), min(img.width, int(batch_span[1]))
            if m[r[0]:r[1], x0:x1].sum() < 0.02 * max(1, (r[1] - r[0]) * (x1 - x0)):
                if out:
                    break
                continue
        out.append((int(r[0]), int(r[1])))
        last = _mid(r)
    return out


def ledger(rows: list[Band], lines: list[Band | None]) -> tuple[list[Band], list[int]]:
    """Rows of ink nobody claims, and lines without a row. ``lines``: where each line stands, top to bottom, or None when its place is not known.
    A line with a place claims the nearest free row within half a step. Lines without a place fill the free rows between their neighbours,
    and only when the numbers agree; otherwise all free rows there are listed, because one of them is the skipped one."""
    if not rows:
        return [], list(range(len(lines)))
    step = statistics.median([_mid(b) - _mid(a) for a, b in zip(rows, rows[1:])] or [2.0 * (rows[0][1] - rows[0][0])])
    owner: dict[int, int] = {}
    place: dict[int, int] = {}
    unlocated, open_lines = [], []
    for i, b in enumerate(lines):
        if b is None:
            open_lines.append(i)
            continue
        near = [k for k in range(len(rows)) if k not in owner and abs(_mid(rows[k]) - _mid(b)) <= 0.55 * step]
        if near:
            k = min(near, key=lambda k: abs(_mid(rows[k]) - _mid(b)))
            owner[k], place[i] = i, k
        else:
            unlocated.append(i)
    uncovered: list[int] = []
    edges = [(-1, -1), *sorted(place.items()), (len(lines), len(rows))]
    done: set[int] = set()
    for (i0, k0), (i1, k1) in zip(edges, edges[1:]):
        some = [i for i in open_lines if i0 < i < i1]
        free = [k for k in range(k0 + 1, k1) if k not in owner]
        done |= set(some)
        if len(some) == len(free):
            for i, k in zip(some, free):
                owner[k] = i
        elif len(some) < len(free):
            uncovered += free
        else:
            unlocated += some
    unlocated += [i for i in open_lines if i not in done]
    uncovered += [k for k in range(len(rows)) if k not in owner and k not in uncovered]
    return [rows[k] for k in sorted(set(uncovered))], sorted(unlocated)


def judge(rows: list[Band], lines: list[Band | None], arithmetic: bool, contradictions: list[str] | None = None, need_arithmetic: bool = True) -> PageState:
    """The state of one page. ``arithmetic``: the line amounts add up to a total of the whole bill, or the printed item count agrees.
    ``contradictions``: anything on the page that speaks against completeness, such as a gap in the serial numbers."""
    n, why = len(lines), list(contradictions or [])
    if not lines or not rows:
        return PageState(UNREADABLE, len(rows), n, list(rows), [], ["no line was read" if not lines else "no row of print could be told apart in the picture"])
    uncovered, unlocated = ledger(rows, lines)
    if uncovered:
        why.append(f"{len(rows)} rows of print and {n} lines read: look at the marked rows")
    if unlocated:
        why.append(f"{len(unlocated)} of the lines read stand on no row of print")
    if need_arithmetic and not arithmetic:
        why.append("neither the sum nor the item count confirms the lines")
    return PageState(UNCERTAIN if why else VERIFIED, len(rows), n, uncovered, unlocated, why)


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
    from aushank import page
    img, _ = page.straighten(page.load(sys.argv[1]))
    r = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
    rows = ink_rows(img, r.get("head"), r.get("batch_span"))
    print(json.dumps(asdict(judge(rows, [tuple(x["band"]) if x.get("band") else None for x in r["lines"]], bool(r.get("arithmetic")), r.get("contradictions"))), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
