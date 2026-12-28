"""Plain data types shared by every module."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, replace
from typing import Any


@dataclass(frozen=True)
class Params:
    """Everything that changes a model reply. Part of the recording key."""
    max_tokens: int = 1800
    temperature: float = 0.0
    seed: int = 0
    logprobs: bool = True
    top: int = 1                              # alternatives kept per token; 8 when characters are spelled out
    max_crops: int = 0                        # 0: the server's own tile budget. Else asked of the image processor (reader.Config.max_crops, off)


@dataclass
class Request:
    image: Any                                # PIL.Image, or a function that returns one
    prompt: str
    params: Params = Params()
    meta: dict = field(default_factory=dict)  # dataset, doc_id, view: for the recording and for tests, never sent

    def pixels(self):
        """Draw the view now. A replay never calls this, so it needs no GPU and little CPU."""
        return self.image() if callable(self.image) else self.image


def known(x) -> float | None:
    """A log-probability, or None for anything that cannot be one: nothing, words, NaN, infinity, more than certain.
    Minus infinity is one: the server calls this token impossible. It becomes -9999, as vLLM writes it, and so stays the strongest doubt there is."""
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    if x == -math.inf:
        return -9999.0
    return x if math.isfinite(x) and x <= 0.01 else None


@dataclass
class Token:
    text: str
    logprob: float | None                     # None: the server gave none, or one that is no number. That is not known, never sure
    top: list[tuple[str, float]] = field(default_factory=list)

    def __post_init__(self):
        """The one place where probabilities come in: from every server, from the recordings and from tests."""
        self.logprob = known(self.logprob)
        self.top = [(a, k) for a, b in self.top if (k := known(b)) is not None]


@dataclass
class Completion:
    text: str
    tokens: list[Token] | None = None
    prompt_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0
    cached: bool = False
    truncated: bool = False
    error: str | None = None
    final: bool = False                       # the error will come back every time: this request itself was refused


BASELINE_VIEWS = ("fd", "raw")            # recorded for comparison, never used by the product


def uses(view: str, group: str) -> bool:
    """Does ``view`` belong to ``group``? A group is a baseline name (raw, fd) or letters: f page, s strips, p spelled, o witness."""
    return view == group if group in BASELINE_VIEWS else view not in BASELINE_VIEWS and view[0] in group


_ORDER = {"f": 0, "s": 1, "p": 2, "o": 3}                # who is believed when two looks disagree. On 132 lines of the tuning bills the page look read the quantity right more often than a strip


FIELDS = ["sno", "product", "batch", "expiry", "qty", "amount"]     # asked for on every line


@dataclass
class Cell:
    """One value as one view read it."""
    value: str | None                         # as printed, tags removed; None = blank, absent or declined
    mark: str = "clear"                       # clear | doubt | unreadable, from Patram's own blur tags and lists
    logprob: float | None = None              # lowest token log-probability inside the value
    char_doubt: list[float] | None = None     # per character of the cleaned code, when it can be told apart
    alternatives: list[dict[str, float]] | None = None


@dataclass
class ReadLine:
    """One table line as one view read it."""
    cells: dict[str, Cell]
    view: str = "f"
    order: int = 0
    band: tuple[int, int] | None = None       # rows of pixels, when the reader reports a position
    span: tuple[int, int] | None = None       # columns of pixels that hold the batch number

    def get(self, name: str) -> str | None:
        c = self.cells.get(name)
        return c.value if c else None


@dataclass
class Line:
    """One line of the bill after all views are put together."""
    index: int
    views: dict[str, ReadLine]                # view name -> what that view read
    band: tuple[int, int] | None = None       # rows of pixels on the straightened page, when known
    strip: int | None = None

    def best(self, name: str, use: str = "fspo", order: str = "") -> str | None:
        """Value to show: the one most looks agree on. A tie goes to the page, then the strip, the spelled number, the witness.
        This is for people to read. Matching uses every look, not this value."""
        got = [(order.find(v[0]) if order else _ORDER.get(v[0], 9), x.get(name)) for v, x in self.views.items() if v not in BASELINE_VIEWS and uses(v, use) and x.get(name)]
        if not got:
            return None
        votes: dict[str, list] = {}
        for rank, val in sorted(got, key=lambda t: t[0]):
            votes.setdefault("".join(c for c in str(val).lower() if c.isalnum() or c == "."), []).append((rank, val))
        return min(votes.values(), key=lambda v: (-len(v), v[0][0]))[0][1]


@dataclass
class BillReading:
    """Everything kept from one page. Small enough to store for years and re-check against every new list."""
    doc_id: str
    lines: list[Line]
    printed_count: int | None = None          # "No. of Products : 12" printed on the bill
    printed_amounts: list[float] = field(default_factory=list)   # amounts below the table that stand for the whole bill
    counted_rows: int | None = None           # rows of print found by plain image processing
    kind: str = "bill"
    document: str | None = None               # what Patram says the page is
    has_batch_column: bool | None = None
    warnings: list[str] = field(default_factory=list)
    calls: int = 0
    seconds: float = 0.0
    prompt_tokens: int = 0
    output_tokens: int = 0
    class_amounts: list[float] = field(default_factory=list)     # one subtotal per tax rate, from the small GST table
    loose_amounts: list[float] = field(default_factory=list)     # large amounts below the table without words beside them
    rows_in_reply: int = 0                    # rows that the page look held, those we could not use included

    def only(self, group: str) -> "BillReading":
        """The same bill as if only these looks had been taken."""
        keep = []
        for ln in self.lines:
            v = {k: x for k, x in ln.views.items() if uses(k, group)}
            if v:
                keep.append(replace(ln, index=len(keep), views=v))
        # The rows of print are counted while the page is cut into strips. A page look alone does not know that number, and the app has none either when it decides on a second look.
        return replace(self, lines=keep, counted_rows=self.counted_rows if "s" in group else None)

    def to_json(self) -> dict:
        """Everything a later check needs: text, marks and doubt. No picture."""
        return asdict(self)

    @staticmethod
    def from_json(d: dict) -> "BillReading":
        lines = []
        for ln in d["lines"]:
            views = {k: ReadLine({n: Cell(**c) for n, c in v["cells"].items()}, v["view"], v["order"], tuple(v["band"]) if v.get("band") else None,
                                 tuple(v["span"]) if v.get("span") else None)
                     for k, v in ln["views"].items()}
            lines.append(Line(ln["index"], views, tuple(ln["band"]) if ln.get("band") else None, ln.get("strip")))
        return BillReading(**{**d, "lines": lines})
