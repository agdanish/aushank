"""Patram behind an OpenAI-compatible server. Standard library only.

Two kinds of server: our own vLLM (serve/start_vm.sh, model name "patram"), and the API that BharatGen gives to hackathon teams.
Address, key and model name come from the environment, or from ~/.patram.env, which start.py writes. They never reach a recording,
a log or an error text: the address of the hosted API is private to the team.
"""
from __future__ import annotations

import base64
import datetime as dt
import http.client
import io
import json
import os
import random
import re
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Iterable, Iterator
from urllib.parse import urlsplit

from ..schema import Completion, Request, Token
from .pool import Pool, arrivals

# vLLM fills every sampling value that a request leaves out from the model's own generation_config.json. A repetition penalty
# there would push the model away from repeated digits, which bills are full of. So the neutral values are sent openly.
NEUTRAL = {"top_k": -1, "repetition_penalty": 1.0}
NAMES = ("PATRAM_BASE_URL", "PATRAM_API_KEY", "PATRAM_MODEL_NAME")
LOCAL = ("localhost", "127.0.0.1", "::1")
CREDITS = (30.0, 90.0)                       # per million tokens in and out, as another team read it on its dashboard on 24 December 2026
USAGE = Path(__file__).resolve().parents[3] / "state/api_usage.jsonl"


def settings() -> dict[str, str]:
    """Address, key and model name. They belong together: when the address comes from the environment, the file is not read."""
    env = {n: os.environ[n] for n in NAMES if os.environ.get(n)}
    f = Path(os.environ.get("PATRAM_ENV_FILE") or Path.home() / ".patram.env")
    if "PATRAM_BASE_URL" in env or not f.is_file():
        return env
    for line in f.read_text(encoding="utf-8-sig").splitlines():                 # an editor on Windows may put a mark at the start
        k, _, v = line.strip().removeprefix("export ").partition("=")
        if k.strip() in NAMES and v.strip(" '\""):
            env.setdefault(k.strip(), v.strip(" '\""))
    return env


class OpenAIBackend:
    def __init__(self, base_url: str | None = None, model: str | None = None, api_key: str | None = None,
                 concurrency: int | None = None, timeout: float | None = None, retries: int = 4, hosted: bool | None = None):
        s = {n: os.environ[n] for n in NAMES if os.environ.get(n)} if base_url else settings()
        self.base = (base_url or s.get("PATRAM_BASE_URL") or "http://localhost:8000/v1").rstrip("/")
        # Only a server on this machine is ours. A PATRAM_REVISION left over in the environment must not make a foreign address look like it: the address would be shown, the credits not counted.
        self.hosted = urlsplit(self.base).hostname not in LOCAL if hosted is None else hosted
        self.model = model or s.get("PATRAM_MODEL_NAME") or ("patram1.5-7B" if self.hosted else "patram")
        self.key = api_key or s.get("PATRAM_API_KEY") or "none"
        fixed = concurrency or int(os.environ.get("PATRAM_CONCURRENCY") or 0)
        cpu = not self.hosted and "cpu" in os.environ.get("PATRAM_PRECISION", "")                                 # serve/cpu_server.py: one request at a time, minutes for each
        self.concurrency = fixed or (8 if self.hosted else 1 if cpu else 12)
        self.most = fixed or (24 if self.hosted else self.concurrency)         # a foreign API: carefully upwards from 8 as long as it does not ask us to slow down
        self.pool = Pool(self.concurrency)
        rpm = float(os.environ.get("PATRAM_RPM") or (90 if self.hosted else 0))       # the API reports a limit of 100 requests per team member
        self.gap, self.next_at, self.lock = 60 / rpm if rpm else 0.0, 0.0, threading.Lock()
        self.least_gap, self.resume_at, self.shrunk_at, self.calm = self.gap, 0.0, -1e9, 0
        given = timeout or float(os.environ.get("PATRAM_TIMEOUT") or (3600 if cpu else 0))
        self.timeout, self.timeout_given, self.slowest = given or 300.0, bool(given), 0.0
        self.retries, self.patience = retries, float(os.environ.get("PATRAM_PATIENCE") or 900)
        self.extra = dict(NEUTRAL)                               # emptied if the server is not vLLM and refuses them
        self.seed = True                                         # false once a server has refused it
        self.proved: set[str] = set()                            # what an answered request held: from then on it cannot be the reason for a refusal
        self.most_top = 20                                       # alternatives per token: some servers allow 5 only
        self.probabilities = True                                # false once a server has refused to give them
        self.stop = ""                                           # a reason to send nothing more: the credits are used up
        self.used = [0, 0, 0]                                    # calls, tokens in, tokens out of this object
        self.limit = float(os.environ.get("PATRAM_CREDITS_MAX") or 9500) if self.hosted else 0.0
        self.spent = self._spent_before() if self.hosted else 0.0

    @property
    def identity(self) -> str:
        """What produced a recording. serve/start_vm.sh writes revision and precision; a hosted API cannot be checked, and says so."""
        if self.hosted:
            return f"api:{self.model}@weights-not-checkable"
        return f"vllm:{self.model}@{os.environ.get('PATRAM_REVISION', 'unpinned')}:{os.environ.get('PATRAM_PRECISION', 'bf16')}"

    # ---- manners: private address, pace, credits ----------------------------------------------
    def safe(self, text) -> str:
        """Error texts end up in reports and logs. The address and the key must not."""
        text, u = str(text), urlsplit(self.base)
        for s in sorted({self.base, u.netloc, u.hostname or ""} if self.hosted else set(), key=len, reverse=True):
            text = text.replace(s, "$PATRAM_BASE_URL") if s else text
        return text.replace(self.key, "***") if len(self.key) > 8 else text

    def _turn(self) -> None:
        """One queue for all threads: never more than the allowed requests a minute, and nobody before a pause is over."""
        with self.lock:
            at = max(time.monotonic(), self.next_at)
            self.next_at = at + self.gap
        while True:
            time.sleep(max(0.0, at - time.monotonic()))
            with self.lock:
                if self.resume_at <= at:
                    return
                at = max(self.resume_at, self.next_at)           # a pause was called while this thread waited for its turn
                self.next_at = at + self.gap

    def _pause(self, headers, n: int, longest: float = 60.0) -> float:
        """The server asked us to slow down. Its own number counts, else 5, 10, 20, 40, 60 seconds. Every thread waits."""
        try:
            wait = min(300.0, float((headers or {}).get("Retry-After") or ""))
        except ValueError:
            wait = min(longest, 5 * 2 ** n) * random.uniform(0.9, 1.2)
        with self.lock:
            self.resume_at = max(self.resume_at, time.monotonic() + wait)
            self.next_at = max(self.next_at, self.resume_at)
        return wait

    def _slower(self, sent: float) -> None:
        """Too many requests: half as many at once, and a little more time between them. One burst counts once."""
        with self.lock:
            if sent < self.shrunk_at:
                return
            self.shrunk_at, self.calm = time.monotonic(), 0
            self.gap = min(3.0, self.gap * 1.2) if self.gap else 0.0
        self.pool.limit = max(1, self.pool.limit // 2)

    def _fine(self, seconds: float) -> None:
        """An answer came. After as many as are in work at once, one more at a time, up to the most that is allowed."""
        with self.lock:
            self.slowest, self.calm = max(self.slowest, seconds), self.calm + 1
            up = self.calm >= self.pool.limit and self.pool.limit < self.most and self.pool.waiting()
            if up:
                self.calm, self.gap = 0, max(self.least_gap, self.gap * 0.97)
        if up:
            self.pool.limit += 1

    def _alive(self) -> bool:
        """Is anybody there at all? Tells a server that is down from one that cannot answer this one request."""
        try:
            self._call("/models", timeout=10)
        except urllib.error.HTTPError as e:
            return e.code < 500
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError):
            return False
        return True

    @staticmethod
    def _credits(tokens_in: int, tokens_out: int) -> float:
        return (tokens_in * CREDITS[0] + tokens_out * CREDITS[1]) / 1e6

    def _spent_before(self) -> float:
        if not USAGE.exists():
            return 0.0
        total = 0.0
        for x in USAGE.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(x)
                total += self._credits(r["in"], r["out"])
            except (ValueError, KeyError, TypeError):            # half a line of a run that was killed
                continue
        return total

    def _book(self, a: int, b: int) -> None:
        """One line for each answer, at once, so that the credits used are known across runs, also after a run that was killed."""
        with self.lock:
            self.used = [self.used[0] + 1, self.used[1] + a, self.used[2] + b]
            if self.hosted:
                self.spent += self._credits(a, b)
            if self.hosted and USAGE.parent.is_dir() and "SIMULATED" not in self.model:
                with open(USAGE, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "calls": 1, "in": a, "out": b}) + "\n")

    # ---- requests -----------------------------------------------------------------------------
    def _call(self, path: str, body: dict | None = None, timeout: float | None = None) -> dict:
        req = urllib.request.Request(self.base + path, None if body is None else json.dumps(body).encode(),
                                     {"Content-Type": "application/json", "Authorization": f"Bearer {self.key}", "User-Agent": "aushank"})
        with urllib.request.urlopen(req, timeout=timeout or self.timeout) as r:
            self.headers = {k.lower(): v for k, v in r.headers.items() if k.lower().startswith("x-ratelimit")}       # for the probe
            return json.loads(r.read())

    def health(self) -> list[str]:
        """The names the server gives its models. Not every hosted API has that list: then one short question to our model must do."""
        try:
            return [m["id"] for m in self._call("/models")["data"]]
        except urllib.error.HTTPError as e:
            if e.code not in (403, 404, 405, 501):
                raise
        self._call("/chat/completions", {"model": self.model, "max_tokens": 4, "temperature": 0, "messages": [{"role": "user", "content": "Answer with one word: yes"}]})
        return [self.model]

    @staticmethod
    def picture(img) -> str:
        """The same encoding for every server, so that two servers see the same picture. JPEG at quality 95 with full colour detail is about a fifth
        of a PNG, and a bill costs a dozen uploads."""
        if (known := getattr(img, "_as_jpeg", None)) is None:    # four questions go out about the same page
            buf = io.BytesIO()
            img.convert("RGB").save(buf, "JPEG", quality=95, subsampling=0)
            known = img._as_jpeg = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
        return known

    def _patience_for(self, tries: int) -> float:
        """A line that died without a word is given up after a few times the slowest answer so far. Only at the first try: a reply can really be that long."""
        if self.timeout_given or tries or self.used[0] < 20:
            return self.timeout
        return min(self.timeout, max(60.0, 6 * self.slowest))

    def _one(self, r: Request) -> Completion:
        p = r.params
        try:
            picture = self.picture(r.pixels())
        except Exception as e:                                   # noqa: BLE001  one file that is no picture must not cost the others their answers
            return Completion("", error=f"the picture cannot be made: {type(e).__name__}: {e}", final=True)
        body = {"model": self.model, "temperature": p.temperature, "top_p": 1.0, "max_tokens": p.max_tokens,
                "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": picture}}, {"type": "text", "text": r.prompt}]}]}
        if p.max_crops:                                          # switched off unless asked for. A server may ignore it: compare the prompt tokens
            body["mm_processor_kwargs"] = {"max_crops": p.max_crops}
        err, tries, pauses, waited = "", 0, 0, 0.0
        while tries < self.retries:
            if self.hosted and self.spent >= self.limit:
                self.stop = f"stopped at {self.limit:.0f} credits by our own count (PATRAM_CREDITS_MAX)"
            if self.stop:
                return Completion("", error=self.stop)
            self._turn()
            probs = {"logprobs": True, "top_logprobs": min(max(5, p.top), self.most_top)} if p.logprobs and self.probabilities else {}
            t, sent, extra, seed = time.perf_counter(), time.monotonic(), self.extra, {"seed": p.seed} if self.seed else {}
            away = False
            try:
                d = self._call("/chat/completions", {**body, **seed, **extra, **probs}, self._patience_for(tries))
                ch, u = d["choices"][0], d.get("usage") or {}
                if ch.get("finish_reason") in ("abort", "error"):
                    raise ValueError(f"the server broke off ({ch['finish_reason']})")
                text = ch["message"]["content"] or ""
                lp = ((ch.get("logprobs") or {}).get("content")) or []
                # Alternatives are kept only where Patram was in some doubt, so recordings stay small.
                toks = [Token(x["token"], x.get("logprob"), [(y["token"], y.get("logprob")) for y in x.get("top_logprobs") or []]) for x in lp if not x["token"].startswith("<|")]
                for x in toks:
                    if p.top <= 1 and x.logprob is not None and x.logprob >= -0.02:
                        x.top = []
                a, b, took = int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0), time.perf_counter() - t
                self._book(a, b)
                self._fine(took)
                self.proved.update([*(["extra"] if extra else []), *(["seed"] if seed else []), *([f"top {probs['top_logprobs']}"] if probs else [])])
                return Completion(text, toks or None, a, b, took, truncated=ch.get("finish_reason") == "length")
            except urllib.error.HTTPError as e:
                text = self.safe(e.read()[:400].decode("utf-8", "replace"))
                err = f"HTTP {e.code}: {text}"
                if e.code in (400, 422):                         # what this server cannot do. Many of them quote the whole request, so a word alone proves nothing
                    if extra and "extra" not in self.proved and any(k in text for k in NEUTRAL):
                        self.extra = {}                          # not vLLM: ask again without its extra fields
                        continue
                    if probs and "logprobs" in text and f"top {probs['top_logprobs']}" not in self.proved:
                        if probs["top_logprobs"] > 5:
                            self.most_top = 5
                        else:
                            self.probabilities = False           # this server gives none: the reader then goes by agreement between looks
                        continue
                    if seed and "seed" not in self.proved and re.search(r"\bseed\b", text):
                        self.seed = False
                        continue
                if re.search(r"budget|credit|quota|billing", text, re.I):
                    self.stop = f"the server says that the credits are used up. {err}"
                    return Completion("", error=self.stop)
                if e.code in (400, 413, 422):                        # this request itself: too long, for example
                    return Completion("", error=err, final=True)
                if e.code in (401, 403, 404):                        # the address, the key or the model name
                    if not self.used[0]:
                        self.stop = err                              # nobody else will have more luck
                    break
                if e.code in (429, 503):
                    if e.code == 429:
                        self._slower(sent)
                    if waited < self.patience:                       # being asked to wait is not a failed try
                        waited += self._pause(e.headers, pauses)
                        pauses += 1
                        continue
                away = e.code >= 500
            except (urllib.error.URLError, http.client.HTTPException, OSError, LookupError, TypeError, ValueError) as e:       # also a server that dies in the middle of an answer
                err = self.safe(f"{type(e).__name__}: {e}")
                away = isinstance(e, (urllib.error.URLError, http.client.HTTPException, OSError))
            if away and not self._alive():                           # it is down, and that is not the fault of this request: everybody waits until it is back
                if waited < self.patience:
                    waited += self._pause(None, pauses, 15.0)
                    pauses += 1
                    continue
                self.stop = f"no server for {self.patience / 60:.0f} minutes. {err}"
                return Completion("", error=self.stop)
            tries += 1
            if tries < self.retries:
                time.sleep(min(20, 1.5 * 2 ** (tries - 1)))
        return Completion("", error=err)

    # ---- many at once ---------------------------------------------------------------------------
    @property
    def bills_at_once(self) -> int:
        return self.pool.limit + 2

    def hungry(self) -> bool:
        return self.pool.hungry()

    def each(self, requests: Iterable[Request]) -> Iterator[tuple[int, Completion]]:
        """Answers in the order in which they come. Several threads may ask at the same time: together they never have more in work than the limit."""
        fs = {self.pool.submit(r.meta.get("rank", ()), lambda r=r: self._one(r), r.meta.get("picture")): i for i, r in enumerate(requests)}
        return arrivals(fs)

    def run(self, requests: list[Request]) -> list[Completion]:
        out: list = [None] * len(requests)
        for i, c in self.each(requests):
            out[i] = c
        return out
