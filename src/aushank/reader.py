"""Page in, stored reading out. Patram does every bit of reading; code decides what it is shown.

Round 1, whole page:  read the table (this is also the baseline), say where the table is, read the totals.
Round 2, strips:      the table cut between rows of print, headings on top, enlarged to fill the tile budget.
Round 3, spell:       only lines whose two looks disagree or that Patram marked: the batch number, one character at a time.

The failed-batch list plays no part here, so the reading cannot be steered by it, and one stored
reading can be checked again against every list published later.
"""
from __future__ import annotations

import json
import os
import threading
import time
from concurrent.futures import FIRST_COMPLETED, wait
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher
from functools import lru_cache

from . import codes, complete, page, parse, prompts
from .backends.pool import Pool
from .channel import edit_distance
from .schema import BASELINE_VIEWS, BillReading, Line, Params, ReadLine, Request


@dataclass
class Config:
    """Reading settings. Tune on the development split, then freeze."""
    rows_per_strip: int = 5
    max_zoom: float = 3.0
    use_strips: bool = True
    use_spell: bool = True
    use_witness: bool = True           # plain OCR on the CPU as an independent second reader
    spell_logprob: float = -0.35       # a batch number whose least certain token is below this (probability 0.7) gets a second look. On codes that Patram read for
                                       # other teams this caught 90 to 98 of 100 wrong ones and asked again for 10 to 38 of 100 right ones (scripts/real_readings.py)
    max_spell: int = 12                # per bill, so that a hopeless page cannot run up cost
    ask_doubt: bool = False            # also run Patram's own abstention prompt (needed for that baseline only)
    ask_raw: bool = False              # also read the page exactly as it arrived (needed for the plain baseline only)
    ask_where: bool = False            # ask for the position of the table with the first look although no strips are read yet: a server that remembers one picture
                                       # answers all questions about it for the price of one (evaluate.py --plan)
    max_tokens: int = 2600
    # Two experiments, both off. Neither has met the real model. scripts/look_ab.py compares them with the plain look on tuning pages.
    layout: str = field(default_factory=lambda: os.environ.get("AUSHANK_LAYOUT") or "json")        # "markdown": tables as markdown, not JSON
    max_crops: int = field(default_factory=lambda: int(os.environ.get("AUSHANK_MAX_CROPS") or 0))  # above 24: ask the server for more tiles for the whole page


@dataclass
class Doc:
    doc_id: str
    source: object                     # path, bytes or picture
    dataset: str = ""
    kind: str = "bill"                 # bill | list | receipt (public benchmark)
    truth: dict | None = None          # used by the simulated reader and by scoring, never by the reader


class _Page:
    """Everything about one page, computed when first needed. A replay needs only the geometry."""

    def __init__(self, doc: Doc):
        self.doc, self._img, self._raw, self._whole, self.matrix, self.table, self.strips = doc, None, None, None, None, None, []
        self.lock = threading.RLock()                                # Patram's requests and the OCR ask for the same picture at the same time
        self.tiles = page.tiles.MAX_TILES                            # tile budget of the whole-page looks

    def measure(self, found: dict, per_strip: int) -> dict:
        """Where the table and its strips are, as plain numbers that can be recorded."""
        t = page.table_from_boxes(self.img, found)
        st = page.strips(self.img, t, per_strip)
        return {"size": list(self.img.size), "matrix": [[float(f"{v:.9g}") for v in r] for r in self.matrix], "raw": list(self.raw.size),
                "head": list(t.head) if t and t.head else None, "body": list(t.body) if t else None,
                "strips": [[s.top, s.bottom, [list(b) for b in s.rows]] for s in st]}

    def place(self, g: dict) -> None:
        self.size = tuple(g["size"])
        self.table = page.Table(tuple(g["head"]) if g["head"] else None, tuple(g["body"])) if g["body"] else None
        self.strips = [page.Strip(i, a, b, tuple(tuple(r) for r in rows)) for i, (a, b, rows) in enumerate(g["strips"])]

    @property
    def raw(self):
        with self.lock:
            if self._raw is None:
                self._raw = page.load(self.doc.source)
            return self._raw

    @property
    def img(self):
        with self.lock:
            if self._img is None:
                self._img, self.matrix = page.straighten(self.raw)
            return self._img

    @property
    def whole(self):
        """The page look, the totals and the position of the table are asked about one and the same picture."""
        with self.lock:
            if self._whole is None:
                self._whole = Reader._fit(self.img, self.tiles)
            return self._whole

    def close(self) -> None:
        """Forget the pictures. They are made again if anybody still asks."""
        with self.lock:
            self._raw = self._img = self._whole = None


def _same_row(a: ReadLine, b: ReadLine) -> float:
    """How likely two readings are the same printed line. Around 0 for unrelated lines, 4 or more for the same one."""
    return _alike(*(x.get(n) for x in (a, b) for n in ("batch", "product", "amount", "sno")))


@lru_cache(maxsize=200_000)                     # an evaluation compares the same rows for a dozen methods
def _alike(batch_a, product_a, amount_a, u, batch_b, product_b, amount_b, v) -> float:
    s = 0.0
    x, y = codes.batch(batch_a), codes.batch(batch_b)
    if x and y:
        s += 2.0 * max(-0.5, 1 - 2 * edit_distance(x, y) / max(len(x), len(y)))
    p, q = (product_a or "").lower(), (product_b or "").lower()
    if p and q:
        s += 2.0 * SequenceMatcher(None, p, q).ratio() - 1.0
    m, n = parse.money(amount_a), parse.money(amount_b)
    if m is not None and n is not None:
        s += 1.2 if abs(m - n) < 0.01 else -0.3
    if u and v:
        s += 0.8 if str(u).strip(". ") == str(v).strip(". ") else -0.8
    return s


def _align(a: list[ReadLine], b: list[ReadLine], need: float = 1.6) -> list[tuple[int | None, int | None]]:
    """Order-preserving best pairing of two lists of lines."""
    n, m = len(a), len(b)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    score = [[_same_row(x, y) for y in b] for x in a]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            take = best[i + 1][j + 1] + score[i][j] if score[i][j] >= need else -1
            best[i][j] = max(take, best[i + 1][j], best[i][j + 1])
    out, i, j = [], 0, 0
    while i < n or j < m:
        if i < n and j < m and score[i][j] >= need and best[i][j] == best[i + 1][j + 1] + score[i][j]:
            out.append((i, j))
            i, j = i + 1, j + 1
        elif j >= m or (i < n and best[i][j] == best[i + 1][j]):
            out.append((i, None))
            i += 1
        else:
            out.append((None, j))
            j += 1
    return out


def _join_strips(parts: list[tuple[int, list[ReadLine]]]) -> list[tuple[int, int, ReadLine]]:
    """Put strips in order and drop lines that two neighbouring strips both show at the cut."""
    out: list[tuple[int, int, ReadLine]] = []
    for s, rows in parts:
        for k, r in enumerate(rows):
            if k < 2 and any(prev_s != s and _same_row(p, r) >= 3.0 for prev_s, _, p in out[-2:]):
                continue
            out.append((s, k, r))
    return out


class Reader:
    def __init__(self, backend, config: Config | None = None):
        self.backend, self.cfg = backend, config or Config()

    # ---- requests -----------------------------------------------------------------------------
    def _req(self, pg: _Page, view: str, prompt: str, draw, params: Params | None = None) -> Request:
        draw_key = "" if view == "raw" else f"page{page.VERSION}" + ("" if view in ("f", "fd", "totals", "where", "o") else f";rows{self.cfg.rows_per_strip};zoom{self.cfg.max_zoom}")
        meta = {"dataset": pg.doc.dataset, "doc_id": pg.doc.doc_id, "view": view, "draw": draw_key, "truth": pg.doc.truth, "page": pg}
        params = params or Params(max_tokens=self.cfg.max_tokens)
        if self.cfg.max_crops and view in ("f", "fd", "totals", "where"):       # the looks at the whole page. Its own recordings
            pg.tiles = self.cfg.max_crops
            meta["draw"] += f";crops{self.cfg.max_crops}"
            params = replace(params, max_crops=self.cfg.max_crops)
        return Request(draw, prompt, params, meta)

    @staticmethod
    def _fit(img, max_tiles: int = page.tiles.MAX_TILES):
        """Shrink very large photos to what the model will look at anyway, so uploads stay small. Never enlarges."""
        return page.tiles.to_budget(img, 1.0, max_tiles) if max(img.size) > 2600 else img

    def read(self, docs: list[Doc], worth_it=None) -> list[BillReading]:
        """Read many bills. Every bill goes through its rounds on its own, and many are under way at once, so the server always has something to
        do and no bill waits for the slowest page of a round. What is asked, and so what is read, does not depend on how many run side by side.

        ``worth_it(bill)`` switches on the lean route: after the page look and the witness it says whether this bill
        deserves a second look. Without it every bill gets one.
        """
        pages, t0, n = [_Page(d) for d in docs], time.perf_counter(), len(docs)
        out: list = [None] * n
        replies: list[dict] = [{} for _ in docs]

        def bill(i: int) -> None:
            out[i] = self._read_one(i, pages[i], replies[i], worth_it)
            if n > 1:                                                # a hundred open pictures would fill the memory
                pages[i].close()

        at_once = min(n, getattr(self.backend, "bills_at_once", 1))
        if at_once <= 1:
            for i in range(n):
                bill(i)
        else:
            hungry, most = getattr(self.backend, "hungry", lambda: False), min(n, 4 * at_once)
            crew = Pool(at_once, linger=1.0)
            left = {crew.submit((i,), lambda i=i: bill(i)) for i in range(n)}
            while left:
                done, left = wait(left, timeout=0.1, return_when=FIRST_COMPLETED)
                for f in done:
                    if e := f.exception():
                        crew.drop()
                        raise e
                if crew.limit < most and hungry():                   # the bills under way are busy with themselves: begin another one
                    crew.limit += 1

        calls = [(d.doc_id, v, c) for d, r in zip(docs, replies) for v, c in r.items()]
        self.failed = [(d, v, c.error) for d, v, c in calls if c.error and not c.final]            # ask again before trusting anything
        self.refused = [(d, v, c.error) for d, v, c in calls if c.error and c.final]
        self.useless = [(d, v, w) for d, v, c in calls if not c.error and (v in ("f", *BASELINE_VIEWS) or v[0] == "s") and (w := parse.trouble(c))]
        self.last_pages, self.last_replies, self.wall_seconds = pages, replies, time.perf_counter() - t0
        return out

    def _read_one(self, n: int, pg: _Page, replies: dict, worth_it) -> BillReading:
        cfg, kind = self.cfg, pg.doc.kind

        def ask(batch: list[tuple[str, Request]]) -> None:
            for k, (view, r) in enumerate(batch):
                r.meta.update(rank=(n, len(replies) + k), picture=(n, "page") if view in ("f", "totals", "where", "fd") else None)
            for (view, _), c in zip(batch, self.backend.run([r for _, r in batch]) if batch else []):
                replies[view] = c

        whole = lambda: pg.whole                                                                       # noqa: E731
        first = [("f", self._req(pg, "f", prompts.table(kind, cfg.layout), whole))]
        if kind != "list":
            first.append(("totals", self._req(pg, "totals", prompts.totals(kind), whole, Params(900))))
        if cfg.ask_where or (cfg.use_strips and worth_it is None):
            first.append(("where", self._req(pg, "where", prompts.where(kind), whole, Params(160))))
        if cfg.use_witness:
            first.append(("o", self._req(pg, "o", "(plain OCR, no prompt)", lambda: pg.img, Params(0, logprobs=False))))
        if cfg.ask_doubt:
            first.append(("fd", self._req(pg, "fd", prompts.table_with_doubt(kind), whole)))
        if cfg.ask_raw:
            first.append(("raw", self._req(pg, "raw", prompts.table(kind), lambda: self._fit(pg.raw))))
        # What is recorded must be what a run without trouble would have recorded. Strips cut without the position that Patram gave, because that one
        # call failed, would stay in the recording and be replayed for ever. So a bill with a failed call stops there and goes on in the next run.
        whole_way = lambda: not (getattr(self.backend, "records", False) and any(c.error and not c.final for v, c in replies.items() if v not in BASELINE_VIEWS))      # noqa: E731
        ask(first)

        again = whole_way()
        if worth_it is not None and again:
            again = bool(worth_it(self._merge(pg, replies)))
            if again and cfg.use_strips and "where" not in replies:
                ask([("where", self._req(pg, "where", prompts.where(kind), whole, Params(160)))])
        if again and cfg.use_strips and whole_way():
            r = self._req(pg, "geom", "(page geometry, no prompt)", None, Params(0, logprobs=False))
            r.meta.update(found={**parse.boxes(replies["where"]), "witness": parse.witness_place(replies.get("o"))}, per_strip=cfg.rows_per_strip)
            ask([("geom", r)])
            if not replies["geom"].error:
                pg.place(json.loads(replies["geom"].text))
                ask([(f"s{s.index}", self._req(pg, f"s{s.index}", prompts.strip(kind, cfg.layout), lambda s=s: page.draw_strip(pg.img, pg.table, s, max_zoom=cfg.max_zoom))) for s in pg.strips])

        b = self._merge(pg, replies)

        if again and cfg.use_spell and kind != "receipt" and whole_way():
            third, target = [], {}
            for ln in [x for x in b.lines if self._needs_spelling(x)][: cfg.max_spell]:
                view = f"p{ln.index}"
                name, sno = ln.best("product", order="spof"), ln.best("sno", order="spof")      # the words of the question as they were recorded: another order would ask, and pay, again
                hint = (name or "this medicine").strip()[:60]
                if sno:
                    hint = f"serial number {sno}, {hint}"
                target[view] = ln
                third.append((view, self._req(pg, view, prompts.spell(hint), lambda ln=ln: self._look(pg, ln), Params(max_tokens=60, top=8))))
            ask(third)
            for view, ln in target.items():
                ln.views[view] = ReadLine({"batch": parse.spelled(replies[view])}, view)
        self._drop_ghosts(b)

        b.calls = sum(v not in ("o", "geom", "fd", "raw") for v in replies)      # what the product itself asks Patram
        b.prompt_tokens = sum(c.prompt_tokens for c in replies.values())
        b.output_tokens = sum(c.output_tokens for c in replies.values())
        b.seconds = round(sum(c.seconds for c in replies.values()), 3)
        b.warnings += [f"{v}: {c.error}" for v, c in replies.items() if c.error and v not in BASELINE_VIEWS]
        return b

    # ---- putting the looks together -----------------------------------------------------------
    def _merge(self, pg: _Page, r: dict) -> BillReading:
        def rows_of(view: str):
            rows, n = parse.lines(r[view], view)
            if pg.doc.kind == "receipt":                              # no small change: 60.000 and 60,000 are the same price
                for x in rows:
                    v = parse.whole(x.get("amount"))
                    x.cells["amount"].value = None if v is None else f"{v:.0f}"
            return rows, n
        full, notes = rows_of("f")
        b = BillReading(pg.doc.doc_id, [], warnings=list(notes), kind=pg.doc.kind, rows_in_reply=len(full) + parse.lost_rows(r["f"]))
        if "totals" in r:
            b.printed_count, b.printed_amounts, b.class_amounts, b.loose_amounts = parse.totals(r["totals"], pg.doc.kind)
        if "where" in r:
            w = parse.boxes(r["where"])
            b.document, b.has_batch_column = w["document"], w["has_batch_column"]
        parts = []
        for s in pg.strips:
            rows, n = rows_of(f"s{s.index}")
            parts.append((s.index, rows))
            b.warnings += n
        joined = _join_strips(parts)
        if not joined:
            b.lines = [Line(k, {"f": x}) for k, x in enumerate(full)]
        else:
            rows_only = [x for _, _, x in joined]
            for i, j in _align(rows_only, full):
                views = {}
                if i is not None:
                    views[rows_only[i].view] = rows_only[i]
                if j is not None:
                    views["f"] = full[j]
                ln = Line(len(b.lines), views)
                if i is not None:
                    s, k, _ = joined[i]
                    ln.strip = s
                    bands = page.match_bands(pg.strips[s], len(parts[s][1]), s == 0, s == len(pg.strips) - 1,
                                             pg.table.head[1] if pg.table and pg.table.head else 0)
                    if bands:
                        ln.band = bands[k]
                b.lines.append(ln)
            seen_twice = sum(len(x.views) > 1 for x in b.lines)
            if full and rows_only and seen_twice < 0.5 * max(len(full), len(rows_only)):
                b.warnings.append("two looks at this page disagree on most lines: take a sharper photo")
        if "o" in r and not r["o"].error:
            b.lines = self._add_witness(b.lines, parse.witness_lines(r["o"]))
        for view in ("fd", "raw"):                                  # kept for the baselines only; never used by the product
            rows = parse.lines(r[view], view)[0] if view in r else []
            for i, j in _align([self._as_read(x) for x in b.lines], rows):
                if i is not None and j is not None:
                    b.lines[i].views[view] = rows[j]
                elif j is not None:
                    b.lines.append(Line(len(b.lines), {view: rows[j]}))
        if pg.table is not None:
            n = sum(len(s.rows) for s in pg.strips)
            b.counted_rows = n or None
        return b

    @staticmethod
    def _as_read(ln: Line) -> ReadLine:
        """One line as the looks so far show it, for pairing with another look."""
        looks = [v for k, v in sorted(ln.views.items(), key=lambda kv: {"s": 0, "f": 1}.get(kv[0][0], 2))]
        return ReadLine({n: next((v.cells[n] for v in looks if n in v.cells and v.cells[n].value), looks[0].cells.get(n)) for n in looks[0].cells})

    def _add_witness(self, have: list[Line], seen: list[ReadLine]) -> list[Line]:
        """Attach the witness to the lines Patram read, and keep a row that only the witness saw."""
        out, rows = [], _align([self._as_read(x) for x in have], seen)
        paired = {i for i, j in rows if i is not None and j is not None}              # these lines have their row of OCR: another row with the same number is another line
        for i, j in rows:
            if i is not None:
                ln = have[i]
                if j is not None:
                    ln.views["o"] = seen[j]
                    ln.band = ln.band or seen[j].band
            else:
                x = seen[j]
                month = codes.expiry(x.get("expiry"))
                if twin := next((y for k, y in enumerate(have) if k not in paired and "o" not in y.views and self._twin(y, x)), None):
                    twin.views["o"] = x                             # the same printed row, read too differently to be paired by its words
                    continue
                if not (x.get("batch") and (month or x.get("amount"))) and not (month and x.get("amount")):
                    continue                                        # a stray word, not a medicine line
                if not x.get("product") and not codes.batch(x.get("batch")):
                    continue                                        # neither a medicine nor a number to compare: a row of a ledger below the table. The count of printed rows still holds it
                ln = Line(0, {"o": x}, x.band)
            ln.index = len(out)
            out.append(ln)
        return out

    @staticmethod
    def _drop_ghosts(b: BillReading) -> None:
        """A row that only OCR gave, although Patram has read that printed row: OCR cut it differently, so the two were not paired. It would send a person to a line that is not there.
        It goes only on evidence: the lines of Patram alone add up to the total and their number is the number of printed rows, while the row in question has a price, so it cannot be one more line;
        or Patram, asked to spell the number in that very row, gave the number of the line beside it, which has no row of OCR. A row at no price always stays: a free line changes no sum."""
        def alone(ln: Line) -> bool:
            return not any(k[0] in "fs" and k not in BASELINE_VIEWS for k in ln.views) and "o" in ln.views
        ghosts = [ln for ln in b.lines if alone(ln)]
        if not ghosts or b.kind != "bill":
            return
        mine = [ln for ln in b.lines if not alone(ln)]
        c = complete.assess(replace(b, lines=mine))
        whole = c.proven and "sum" in c.by and b.counted_rows == len(mine)
        for ln in ghosts:
            at, price = b.lines.index(ln), parse.money(ln.views["o"].get("amount")) or 0.0
            said = {codes.batch(v.get("batch")) for k, v in ln.views.items() if k[0] == "p"} - {None}
            beside = [x for x in b.lines[max(0, at - 1):at + 2] if x is not ln and not alone(x) and "o" not in x.views]
            if price > 0 and (whole or any(said & {codes.batch(v.get("batch")) for k, v in x.views.items() if k[0] in "fs"} for x in beside)):
                b.lines.remove(ln)
        for i, ln in enumerate(b.lines):
            ln.index = i

    @staticmethod
    def _twin(ln: Line, x: ReadLine) -> bool:
        """The same batch number and the same amount: one printed row. Either alone may stand on two lines of a bill."""
        got = {codes.batch(v.get("batch")) for v in ln.views.values()} - {None}
        paid = {parse.money(v.get("amount")) for v in ln.views.values()} - {None}
        return codes.batch(x.get("batch")) in got and parse.money(x.get("amount")) in paid

    def _needs_spelling(self, ln: Line) -> bool:
        cells = [v.cells.get("batch") for k, v in ln.views.items() if k not in BASELINE_VIEWS]
        if not any(k[0] in "fs" and k not in BASELINE_VIEWS for k in ln.views):
            return bool(cells) and ln.band is not None              # only the witness saw it: let Patram look at that row
        got = {codes.batch(c.value) for c in cells if c}
        if len(cells) < 2 or None in got or len(got) != 1:
            return True
        patram = [v.cells["batch"] for k, v in ln.views.items() if k[0] in "fs" and k not in BASELINE_VIEWS and "batch" in v.cells]
        return any(c.mark != "clear" or (c.logprob is not None and c.logprob < self.cfg.spell_logprob) for c in patram)

    def _look(self, pg: _Page, ln: Line):
        if ln.band:
            return page.draw_row(pg.img, pg.table, ln.band)
        s = next((x for x in pg.strips if x.index == ln.strip), None)
        return page.draw_strip(pg.img, pg.table, s) if s else page.tiles.to_budget(pg.img, 1.0)
