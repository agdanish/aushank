"""Everything that is not Patram but belongs in the recording: the OCR witness and the page geometry.

With both recorded, a replay needs neither a GPU nor the pictures, so real bills never have to be published.

Plain OCR takes 5 to 10 seconds of processor time a page and does not need Patram. ``prepare`` does it before a server is there and keeps
the answers on a shelf (state/auto/prepared, never published), under the fingerprint of the picture and of the OCR code. A run takes them from there.
"""
from __future__ import annotations

import hashlib
import json
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import Iterable, Iterator

from ..schema import Completion, Request
from .pool import Pool, arrivals

NAME = "witness:rapidocr"


def _one(r: Request) -> Completion:
    from .. import witness
    t = time.perf_counter()
    try:
        lines, head = witness.read(r.pixels())
    except Exception as e:                                       # noqa: BLE001  the witness must never stop a run
        return Completion("", error=f"{type(e).__name__}: {e}", final=True)
    text = json.dumps({"head": head, "lines": [{**{k: c.value for k, c in x.cells.items()}, "lp": round(x.cells["batch"].logprob or 0.0, 4), "band": x.band, "span": x.span} for x in lines]},
                      ensure_ascii=False)
    return Completion(text, None, 0, 0, time.perf_counter() - t)


def _geometry(r: Request) -> Completion:
    t = time.perf_counter()
    try:
        return Completion(json.dumps(r.meta["page"].measure(r.meta["found"], r.meta["per_strip"])), None, 0, 0, time.perf_counter() - t)
    except Exception as e:                                       # noqa: BLE001
        return Completion("", error=f"{type(e).__name__}: {e}", final=True)


@lru_cache(1)
def _maker() -> str:
    """Fingerprint of everything that turns a picture into the witness's answer."""
    from importlib import metadata

    from .. import codes, witness
    h = hashlib.sha256(Path(__file__).read_bytes().split(b"class WithWitness")[0])
    for m in (witness, codes):
        h.update(Path(m.__file__).read_bytes())
    for p in ("rapidocr", "onnxruntime"):
        try:
            h.update(f"{p} {metadata.version(p)}".encode())
        except metadata.PackageNotFoundError:
            h.update(b"?")
    return h.hexdigest()


class WithWitness:
    def __init__(self, inner, workers: int = 2, shelf: Path | None = None):
        self.inner, self.workers, self.shelf = inner, workers, shelf
        self.ocr, self.one_by_one = Pool(workers), threading.Lock()

    @property
    def identity(self) -> str:
        return self.inner.identity

    @property
    def bills_at_once(self) -> int:
        return max(getattr(self.inner, "bills_at_once", 1), self.workers + 1)

    def hungry(self) -> bool:
        return self.inner.hungry() if hasattr(self.inner, "hungry") else False

    def _witness(self, r: Request) -> Completion:
        from .cache import image_hash
        if self.shelf is None:
            return _one(r)
        try:
            f = Path(self.shelf) / f"{hashlib.sha256((image_hash(r.pixels()) + _maker()).encode()).hexdigest()[:32]}.json"
        except Exception as e:                                   # noqa: BLE001  a picture that cannot be opened
            return Completion("", error=f"{type(e).__name__}: {e}", final=True)
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            return Completion(d["text"], None, 0, 0, d["sec"])
        except (OSError, ValueError, KeyError):
            pass
        c = _one(r)
        if not c.error:
            f.parent.mkdir(parents=True, exist_ok=True)
            new = f.with_suffix(f".{threading.get_ident()}")
            new.write_text(json.dumps({"text": c.text, "sec": c.seconds}), encoding="utf-8")
            new.replace(f)                                       # never half a file
        return c

    def each(self, requests: Iterable[Request]) -> Iterator[tuple[int, Completion]]:
        """Patram and OCR side by side. Page geometry takes a tenth of a second and is done here and now."""
        read, done, at = {}, [], []

        def rest() -> Iterator[Request]:
            for i, r in enumerate(requests):
                view = r.meta.get("view")
                if view == "o":
                    read[self.ocr.submit(r.meta.get("rank", ()), lambda r=r: self._witness(r))] = i
                elif view == "geom":
                    done.append((i, _geometry(r)))
                else:
                    at.append(i)
                    yield r
        if hasattr(self.inner, "each"):
            for k, c in self.inner.each(rest()):
                yield at[k], c
        elif mine := list(rest()):
            with self.one_by_one:                                # it was not made for several threads
                got = self.inner.run(mine)
            yield from zip(at, got)
        yield from done
        yield from arrivals(read)

    def run(self, requests: list[Request]) -> list[Completion]:
        out: list = [None] * len(requests)
        for i, c in self.each(requests):
            out[i] = c
        return out


def prepare(docs: list, shelf: Path, workers: int = 2, tell=print) -> int:
    """OCR of these pages, now, so that nothing waits for it when the server is there. Returns how many could not be read."""
    from .. import page
    w, t, bad = WithWitness(None, workers, shelf), time.perf_counter(), 0
    jobs = [Request(lambda d=d: page.straighten(page.load(d.source))[0], "", meta={"view": "o", "rank": (i,)}) for i, d in enumerate(docs)]

    for k, (i, c) in enumerate(w.each(_once(r) for r in jobs), 1):        # one at a time: a hundred open pictures would fill the memory
        if c.error:
            bad += 1
            tell(f"{docs[i].doc_id}: {c.error}")
        if k % 10 == 0 or k == len(docs):
            tell(f"{k} of {len(docs)} pages, {time.perf_counter() - t:.0f} s")
    return bad


def _once(r: Request) -> Request:
    """Draws the picture once although fingerprint and OCR both ask for it, and forgets it with the request."""
    keep, draw = [], r.image

    def get():
        if not keep:
            keep.append(draw())
        return keep[0]
    return Request(get, r.prompt, r.params, r.meta)
