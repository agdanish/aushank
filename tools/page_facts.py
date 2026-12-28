"""Plain measurements of pictures, so that recorded replies can be scored again where the pictures are not: in the public copy.

The scoring programs open a picture for two things only: the size of the straightened page, and where the rows of ink of the table lie (v3/ledger.py, look). Both are numbers.
``recording`` writes them down while a scorer runs beside the pictures; ``standing_in`` hands them out where a picture is missing. A picture that is there is always opened.
No pixel, no text and no name is in such a file: page name, width, height, and top and bottom of rows.

results/page_facts/<set>.json.gz is written by  python reproduce.py --facts NAME  in the working repository, after the scoring of that set.
"""
from __future__ import annotations

import gzip
import json
import sys
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "results/page_facts"
for _p in (ROOT, ROOT / "src"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


class NoFacts(RuntimeError):
    """Neither the picture nor its measurements are here."""


class Stub:
    """Stands where a picture would. It knows its name and its size, and refuses everything that would need a pixel."""

    def __init__(self, key: str, size=(0, 0)):
        self.key, self.size = key, tuple(size)
        self.width, self.height = self.size

    def rotate(self, degrees, **_):
        return Stub(f"{self.key}+{degrees}", self.size[::-1] if degrees % 180 else self.size)

    def __getattr__(self, name):
        raise NoFacts(f"{self.key}: the picture is not in this copy, and its {name} was asked for")


def name_of(src) -> str:
    p = Path(src)
    return (p.resolve().relative_to(ROOT) if p.resolve().is_relative_to(ROOT) else p).as_posix()


def _ink_key(key: str, head, span) -> str:
    return json.dumps([key, [int(v) for v in head] if head else None, [int(v) for v in span] if span else None])


@contextmanager
def recording(facts: dict):
    """The scorer runs as it is, with the pictures. What it asks of them is noted in ``facts``."""
    from aushank import page
    from v3 import ledger
    load, straighten, look = page.load, page.straighten, ledger.look
    sizes, inks = facts.setdefault("size", {}), facts.setdefault("ink", {})

    def tag(img, key):
        img._key = key
        turn = type(img).rotate.__get__(img)
        img.rotate = lambda degrees, *a, **k: tag(turn(degrees, *a, **k), f"{key}+{degrees}")
        return img

    def load_(src):
        key = getattr(src, "_key", None) or (name_of(src) if isinstance(src, (str, Path)) else None)
        img = load(src)
        return tag(img, key) if key else img

    def straighten_(img):
        key = getattr(img, "_key", None)
        out, m = straighten(img)
        if key:
            sizes[key] = list(out.size)
            out._key = key
        return out, m

    def look_(img, head, span=None):
        out = look(img, head, span)
        if key := getattr(img, "_key", None):
            inks[_ink_key(key, head, span)] = json.loads(json.dumps(asdict(out), default=lambda v: v.item()))
        return out
    page.load, page.straighten, ledger.look = load_, straighten_, look_
    try:
        yield facts
    finally:
        page.load, page.straighten, ledger.look = load, straighten, look


@contextmanager
def standing_in(facts: dict):
    """Where a picture is missing, its measurements answer. Where it is there, it is opened as always."""
    from aushank import page
    from v3 import ledger
    load, straighten, look = page.load, page.straighten, ledger.look
    sizes, inks = facts.get("size", {}), facts.get("ink", {})

    def load_(src):
        if isinstance(src, Stub):
            return src
        if isinstance(src, (str, Path)) and not Path(src).exists():
            return Stub(name_of(src))
        return load(src)

    def straighten_(img):
        if not isinstance(img, Stub):
            return straighten(img)
        if img.key not in sizes:
            raise NoFacts(f"{img.key}: neither the picture nor its measurements are in this copy")
        return Stub(img.key, sizes[img.key]), None

    def look_(img, head, span=None):
        if not isinstance(img, Stub):
            return look(img, head, span)
        x = inks.get(_ink_key(img.key, head, span))
        if x is None:
            raise NoFacts(f"{img.key}: the rows of ink for this heading are not in this copy")
        pair = lambda v: tuple(v) if v is not None else None                       # noqa: E731
        return ledger.Ink(tuple(x["size"]), pair(x["head"]), pair(x["span"]), [tuple(r) for r in x["rows"]], x["step"], [tuple(r) for r in x["beside"]])
    page.load, page.straighten, ledger.look = load_, straighten_, look_
    try:
        yield
    finally:
        page.load, page.straighten, ledger.look = load, straighten, look


def file_of(name: str) -> Path:
    return FOLDER / f"{name}.json.gz"


def read(name: str) -> dict:
    f = file_of(name)
    return json.loads(gzip.decompress(f.read_bytes())) if f.exists() else {}


def write(name: str, facts: dict) -> Path:
    f = file_of(name)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(gzip.compress(json.dumps(facts, ensure_ascii=False, sort_keys=True).encode(), mtime=0))
    return f
