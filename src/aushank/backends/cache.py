"""Record every model reply, and replay a finished run without a GPU.

A judge can recompute every number from the recorded replies in minutes, or delete the recordings
and run the model again. The key is logical (dataset, document, view, prompt, settings, model), not
a hash of pixels, so a replay does not depend on image-library versions. The pixel hash is stored
beside each reply, so a changed picture can be reported.
"""
from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import os
import tempfile
import threading
from dataclasses import replace
from pathlib import Path

from .. import prompts
from ..schema import Completion, Request, Token


def _open(p: Path, mode: str):
    """A run can be killed in the middle of a rupee sign: such a line is read with a sign for "unknown" in it, is no JSON, and is asked again."""
    e = "replace" if mode == "r" else "strict"
    return gzip.open(p, mode + "t", encoding="utf-8", errors=e) if p.suffix == ".gz" else open(p, mode, encoding="utf-8", errors=e)


def _line(d: dict) -> str:
    text = json.dumps(d, ensure_ascii=False)
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:                                   # half of a two-part sign, which a model can write: only the escaped form can hold it
        text = json.dumps(d)
    return text + "\n"


def image_hash(img) -> str:
    if (known := getattr(img, "_fingerprint", None)) is None:    # several questions go out about the same page
        rgb = img.convert("RGB")
        known = img._fingerprint = hashlib.sha256(repr(rgb.size).encode() + rgb.tobytes()).hexdigest()[:16]
    return known


_mine: dict[str, object] = {}                                    # recordings that this process writes


def _claim(path: Path) -> None:
    """Two runs that write into one recording would ask everything twice, and score replies that the file does not end up with. The system
    takes the mark away when the process ends, however it ends."""
    name = str(path.resolve())
    if name in _mine:
        return
    f = open(Path(tempfile.gettempdir()) / f"aushank-{hashlib.sha256(name.encode()).hexdigest()[:16]}.lock", "a+")
    try:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        raise InUse(f"another run is writing into {path}. Let it finish, or stop it: python tools/autopilot.py --stop") from None
    _mine[name] = f


class InUse(RuntimeError):
    """Another process writes into this recording."""


class MissingReplies(RuntimeError):
    """The recording does not hold every reply this run needs. Counting the gaps as model errors would be wrong."""


class Replay:
    """mode 'live' fills gaps with ``inner`` and appends them. mode 'replay' never calls a model and stops on a gap.

    A failed call is not recorded, so the next run asks again. A request that the server refuses for good is recorded as such
    only with ``keep_refusals``: a person has looked and says that the page is the reason, not a setting.
    """

    def __init__(self, inner, path, mode: str = "live", identity: str | None = None, batch: int = 16, strict: bool = True, keep_refusals: bool = False):
        if mode not in ("live", "replay"):
            raise ValueError("mode must be live or replay")
        self.inner, self.path, self.mode, self.batch, self.strict = inner, Path(path), mode, batch, strict
        self.lock, self.store, self.missing, self.keep_refusals, self.file = threading.Lock(), {}, 0, keep_refusals, None
        for f in (self.path, self.path.with_suffix(self.path.suffix + ".gz")):
            if f.exists():
                with _open(f, "r") as fh:
                    for line in fh:
                        if line.strip():
                            try:
                                d = json.loads(line)
                            except json.JSONDecodeError:
                                continue                        # a run that was killed can leave half a line
                            self.store[d["key"]] = d
        ids = sorted({d["model"] for d in self.store.values() if d.get("model") and not d["model"].startswith("witness")})
        self.identity = identity or (inner.identity if inner is not None else ids[0] if ids else "none")
        self.identities = ids
        if mode == "replay" and not self.store:
            raise FileNotFoundError(f"no recorded replies at {self.path}; run with --live first")

    def key(self, r: Request) -> str:
        p = r.params
        raw = "|".join(map(str, [r.meta.get("dataset", ""), r.meta.get("doc_id", ""), r.meta.get("view", ""), r.meta.get("draw", ""), r.prompt,
                                 prompts.VERSION, p.max_tokens, p.temperature, p.seed, p.top, self.identity]))
        return hashlib.sha256(raw.encode()).hexdigest()[:32]

    @property
    def records(self) -> bool:
        """What is answered now will be replayed later."""
        return self.mode == "live"

    @property
    def bills_at_once(self) -> int:
        return getattr(self.inner, "bills_at_once", 1) if self.mode == "live" else 1

    def hungry(self) -> bool:
        return self.mode == "live" and hasattr(self.inner, "hungry") and self.inner.hungry()

    def has(self, r: Request) -> bool:
        return self.key(r) in self.store

    def _write(self, key: str, r: Request, c: Completion, pixels: str) -> None:
        """One reply, on the disk before anything else happens to it: a run that is killed loses only what the server was still working on."""
        m = r.meta
        d = {"key": key, "model": {"o": "witness:rapidocr", "geom": "witness:geometry"}.get(m.get("view"), self.identity), "dataset": m.get("dataset"), "doc_id": m.get("doc_id"), "view": m.get("view"),
             "draw": m.get("draw", ""), "pixels": pixels, "text": c.text, "cut": c.truncated,
             "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "gpu": "not stated by the API" if self.identity.startswith("api:") else os.environ.get("PATRAM_GPU", "unknown"),
             "server": "BharatGen's API for teams" if self.identity.startswith("api:") else os.environ.get("PATRAM_SERVER_ID", "unknown"),
             "tokens": None if c.tokens is None else [[t.text, None if t.logprob is None else round(t.logprob, 4)] + ([[[a, round(b, 4)] for a, b in t.top]] if t.top else [])
                                                     for t in c.tokens],
             "in": c.prompt_tokens, "out": c.output_tokens, "sec": round(c.seconds, 3), **({"error": c.error} if c.error else {})}
        with self.lock:
            if key in self.store:                                # never two answers to one question
                return
            self._begin()
            self.file.write(_line(d))
            self.file.flush()
            self.store[key] = d

    def _begin(self) -> None:
        if self.file is not None:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        _claim(self.path)
        if self.path.exists() and self.path.suffix != ".gz":
            self._mend()
        self.file = _open(self.path, "a")

    def _mend(self) -> None:
        """A killed run can leave half a line. The next one must not be glued to it, and no other tool should stumble over it: it goes. It is asked again."""
        with open(self.path, "rb+") as f:
            raw = f.read()
            if not raw or raw.endswith(b"\n"):
                return
            start = raw.rfind(b"\n") + 1
            try:
                json.loads(raw[start:])
                f.write(b"\n")                                   # only the end of the line is missing
            except ValueError:
                f.truncate(start)

    def close(self) -> None:
        with self.lock:
            if self.file is not None:
                self.file.close()
                self.file = None

    def _ask(self, requests: list[Request], keys: list[str], todo: list[int]) -> dict[int, Completion]:
        """Ask for what is missing and record every answer the moment it comes. Returns the calls that failed."""
        errors, sent, prints = {}, [], {}
        with self.lock:
            self._begin()                                        # before anything is asked: a second run must not spend a call

        def drawn():
            """Pictures are made here, in the thread of the bill, so that the server gets the next one without waiting."""
            for i in todo:
                r = requests[i]
                if r.meta.get("view") == "geom":
                    prints[i] = ""
                else:
                    try:
                        img = r.pixels()
                        prints[i], r = image_hash(img), replace(r, image=img)
                    except Exception as e:                       # noqa: BLE001  one file that is no picture must not end the run
                        prints[i] = ""
                        keep(i, r, Completion("", error=f"the picture cannot be made: {type(e).__name__}: {e}", final=True))
                        continue
                sent.append(i)
                yield r

        def keep(i: int, r: Request, c: Completion) -> None:
            if c.error and not (c.final and (self.keep_refusals or r.meta.get("view") in ("o", "geom"))):
                errors[i] = c
            else:
                self._write(keys[i], r, c, prints[i])
        if hasattr(self.inner, "each"):
            for k, c in self.inner.each(drawn()):
                keep(sent[k], requests[sent[k]], c)
        else:
            part: list[Request] = []

            def go():
                at = sent[-len(part):]
                for i, c in zip(at, self.inner.run(part)):
                    keep(i, requests[i], c)
                part.clear()
            for r in drawn():
                part.append(r)
                if len(part) == self.batch:
                    go()
            if part:
                go()
        return errors

    def run(self, requests: list[Request]) -> list[Completion]:
        keys = [self.key(r) for r in requests]
        todo = [i for i, k in enumerate(keys) if k not in self.store]
        errors: dict[int, Completion] = {}
        if todo and self.mode == "replay":
            self.missing += len(todo)
            if self.strict:
                m = requests[todo[0]].meta
                raise MissingReplies(f"{len(todo)} replies are not in {self.path}, first: {m.get('dataset')}/{m.get('doc_id')}/{m.get('view')}")
        elif todo:
            errors = self._ask(requests, keys, todo)
        fresh, out = set(todo), []
        for i, k in enumerate(keys):
            d = self.store.get(k)
            if d is None:
                out.append(errors.get(i) or Completion("", error="not in the recording"))
                continue
            toks = None if d["tokens"] is None else [Token(t[0], t[1], [tuple(a) for a in t[2]] if len(t) > 2 else []) for t in d["tokens"]]
            out.append(Completion(d["text"], toks, d["in"], d["out"], d["sec"], cached=i not in fresh, truncated=d.get("cut", False),
                                  error=d.get("error"), final="error" in d))
        return out
