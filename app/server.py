#!/usr/bin/env python3
"""Aushank, the product: photograph a purchase bill, see which lines need attention.

  python app/server.py                         uses the Patram server at PATRAM_BASE_URL (default http://localhost:8000/v1)
  python app/server.py --recorded              no GPU: the sample bills answer from recorded replies
  python app/server.py --system v1             the app of the first evaluation. Without this: "simple" (product/simple.py) and the added questions of product/guard.py

Standard library only. It listens on this computer unless --host is given. Bills stay in app/store as
readings (text and doubt, not pictures) so that a list published next month can be checked against
every bill already read, without reading any page again. The app does this by itself when the list files
change. app/store/record.jsonl notes what was checked, when, against which lists, and what a person decided.
"""
from __future__ import annotations

import argparse
import os
import base64
import hashlib
import html
import io
import json
import math
import re
import socket
import sys
import threading
import time
import unicodedata
import urllib.error
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(Path(__file__).resolve().parent)]

import evidence                                                                 # noqa: E402
import lab                                                                      # noqa: E402
import paper                                                                    # noqa: E402

from aushank import check, codes, page, witness                                 # noqa: E402
from aushank.backends import OpenAIBackend, Replay, WithWitness, make           # noqa: E402
from aushank.backends.cache import MissingReplies                               # noqa: E402
from aushank.channel import Channel, Reading                                    # noqa: E402
from aushank.match import Matcher, Policy                                       # noqa: E402
from aushank.methods import second_look                                         # noqa: E402
from aushank.reader import Config, Doc, Reader                                  # noqa: E402
from aushank.registry import Registry                                           # noqa: E402
from aushank.schema import BillReading                                          # noqa: E402

HERE, STORE, LIMIT = Path(__file__).parent, Path(__file__).parent / "store", 25_000_000
SETUP = (401, 403, 404)                                         # wrong key, address or model name: waiting does not help
TYPED = "Nothing was checked. The sample bills and typed batch numbers still work."


class NoModel(RuntimeError):
    """Patram gave no answer. The page has to say so, and never show it as a bill without matches."""


class Told:
    """The model with one difference: the page can ask what it is doing just now."""

    def __init__(self, inner, tell):
        self.inner, self.tell = inner, tell

    def __getattr__(self, name):
        return getattr(self.inner, name)

    def run(self, requests):
        kinds = {r.meta["view"][0] for r in requests if r.meta["view"] not in ("o", "geom", "where")}
        if kinds:
            self.tell("Patram reads the whole page" if kinds & set("ft") else "Patram looks again at enlarged strips of the table" if "s" in kinds else "Patram spells the doubtful batch numbers")
        return self.inner.run(requests)


class App:
    system, view = "v1", None

    def __init__(self, backend: str, recorded: bool, system: str = "simple", guards=None):
        if system not in ("simple", "v1"):
            raise ValueError("system: simple or v1")
        self.system = system
        if system == "simple":                                       # product/ is needed for this system only
            import simple_page
            self.view = simple_page
            self.guards = simple_page.guard.ON if guards is None else frozenset(guards)
            if odd := self.guards - {*simple_page.guard.LINE, *simple_page.guard.PAGE}:
                raise ValueError(f"no such guard: {', '.join(sorted(odd))}")
        cfg = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
        self.lists = None                                    # a list of paths for tests; None loads every list on disk
        self.writing, self.checking, self.tried, self.trouble, self.now = threading.Lock(), threading.Lock(), None, "", ""
        ch = Channel.load(ROOT / cfg["channel"]) if cfg["channel"] else Channel()
        self.policy, self.channel, self.recorded = Policy.load(ROOT), ch, recorded      # with the threshold evaluate.py chose
        try:
            self.load_list()
        except Exception as e:                                       # noqa: BLE001  no list, or one that cannot be read: the app starts and says that it can check nothing
            print(f"list: {type(e).__name__}: {e}", file=sys.stderr)
            self._hold(Registry([]), None)
            self.trouble = NO_LISTS
        w = HERE / "samples/recorded_with.json"
        self.pretend = (w.exists() and json.loads(w.read_text(encoding="utf-8"))["simulated"]) or backend == "simulated"
        self.samples = json.loads((HERE / "samples/samples.json").read_text(encoding="utf-8")) if (HERE / "samples/samples.json").exists() else []
        rec = HERE / "samples/recordings.jsonl"
        inner = None if recorded else WithWitness(OpenAIBackend(retries=2, timeout=None if os.environ.get("PATRAM_TIMEOUT") else 120) if backend == "openai" else make(backend))        # a person is waiting
        for b in (inner, getattr(inner, "inner", None)):
            if "patience" in getattr(b, "__dict__", {}):
                b.patience = min(b.patience, 90.0)                   # a run waits a quarter of an hour for a server that is gone. A person at a counter does not
        self.live = None if recorded else Reader(Told(inner, self._tell), self._config())
        self.probe = None if recorded or backend != "openai" else OpenAIBackend(retries=1, timeout=8)
        self.model, self.asked, self.at = {"state": "recorded" if recorded else "asking" if self.probe else "ok", "why": ""}, 0.0, {}                # at: what is being done now, for each upload under its own name
        self.replay = Reader(Replay(None, rec, "replay"), self._config()) if rec.exists() else None
        self.lock, self.answering = threading.Lock(), threading.RLock()      # one bill at a time; one answer of a person at a time
        self.caught, self.caught_for = None, -1
        STORE.mkdir(exist_ok=True)
        self.decided, self.last = {}, {}                         # from the record: what a person decided on a line, and the last check of each bill
        for e in self.events():
            self._take_in(e)
        try:
            self.again = json.loads((STORE / AGAIN).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.again = None

    def _tell(self, text: str) -> None:
        self.at.setdefault(self.now, {})["text"] = text

    # ---- the record: one line of JSON for each event, only ever added to
    def events(self) -> list[dict]:
        out = []
        try:
            text = (STORE / RECORD).read_text(encoding="utf-8", errors="replace")
        except OSError:
            return out
        for x in text.splitlines():
            try:
                e = json.loads(x)
                out.append(e if isinstance(e, dict) else {})
            except ValueError:                                       # half a line, after a stop in the middle
                continue
        return [e for e in out if e.get("what")]

    def note(self, what: str, **more) -> dict:
        e = finite({"at": time.strftime("%Y-%m-%d %H:%M"), "what": what, **more})
        with self.writing:
            STORE.mkdir(exist_ok=True)
            with open(STORE / RECORD, "a+b") as f:
                if f.seek(0, 2):
                    f.seek(-1, 2)
                    if f.read(1) != b"\n":                               # the last stop came in the middle of a line
                        f.write(b"\n")
                f.write((json.dumps(e, ensure_ascii=False) + "\n").encode("utf-8", "replace"))
            self._take_in(e)
        return e

    def _take_in(self, e: dict) -> None:
        key, self.turn = e.get("key"), getattr(self, "turn", 0) + 1
        if e["what"] in ("read", "again"):
            self.last[key] = (e.get("list"), answers(e.get("lines", [])))
        if e["what"] == "read":                                          # the page was read anew: what a person said about the old reading is over
            self.decided = {k: v for k, v in self.decided.items() if k[0] != key}
        if e["what"] == "decided":
            at = (key, e.get("index"), e.get("code"))
            if e.get("decision") == "undo":
                self.decided.pop(at, None)
            else:
                self.decided[at] = {"decision": e.get("decision"), "at": e.get("at"), "list": e.get("list"), "system": e.get("system") or "v1"}

    def _decision(self, key: str, x: dict) -> dict | None:
        """What a person decided about this line and this failed batch. Another batch on a later list is a new question. A line without any batch was looked at for one list only."""
        d = self.decided.get((key, x["index"], code_of(x)))
        return d if d and d.get("system", "v1") == self.system and (code_of(x) or d["list"] == self.reg.mark) else None      # the two systems number the lines of a bill differently

    def decide(self, key: str, index: int, decision: str) -> dict:
        """A person has compared the pack with the line. One answer at a time: an answer belongs to the number that stood there when it was given."""
        with self.answering:
            return self._decide(key, index, decision)

    def _decide(self, key: str, index: int, decision: str) -> dict:
        if decision not in paper.DECIDED:
            raise ValueError("This is not one of the answers.")
        label, more, r = self._one(key)
        x = next((x for x in r["lines"] if x["index"] == index and x["status"] != "no_match"), None)
        if self.view and r["status"] == "cannot_check" or x is None or not self.view and (decision == "unverified" or (decision == "looked") == bool(x["candidates"]) and decision != "undo"):
            raise ValueError("This line is not marked any more. Check the stored bills again.")
        if self.view and decision not in ("undo", "unverified"):                    # a flagged line is closed by a number from the pack, not by a press. The timing test showed why: docs/v3/WORKFLOW_DEFECT.md
            want = self.view.needs({**x, "decided": None})
            if decision != {"confirm": "confirmed", "differs": "different"}.get(want):
                raise ValueError({"confirm": "This number is on the failed list. If the pack shows another one, type it.", "differs": "The number that you typed is not the listed one. Say so, or type it again.",
                                  "again": "Type the same number once more first."}.get(want, "First type the batch number that is printed on the pack. The app compares it with the list."))
        e = self.note("decided", key=key, index=index, code=code_of(x), decision=decision, list=self.reg.mark, lists=r["coverage"], size=r["list_size"], bill=label, by=more["by"], system=self.system, versions=r.get("versions"), lines=[brief(x)])
        return {**({"page": self.look(key)} if self.view else {}), "decision": None if decision == "undo" else decision, "at": e["at"], "slip": slip_url(key, index) if decision == "confirmed" else ""}

    def slip(self, key: str, index: int) -> str:
        """The page to print. Only for a line on which a person has said that the pack shows the failed batch."""
        label, more, r = self._one(key)
        x = next((x for x in r["lines"] if x["index"] == index and x["candidates"]), None)
        d = x and self._decision(key, x)
        if not d or d["decision"] != "confirmed":
            raise ValueError("There is no slip for this line. First compare the pack, and press \"The pack shows the failed batch\".")
        fake = "Invented bill, for trying the app. Do not use this slip." if any(key == s["id"] for s in self.samples) else "The bill was read by the placeholder reader. Do not use this slip." if "laceholder" in more["by"] else ""
        read = {"batch": x["was"]["batch"]} if x.get("was") else {"batch": None} if x.get("added") else {}      # the slip says what the app read, not what a person typed later
        return paper.slip(label, {**x, **read, "no": number(x)}, x["candidates"][0], d["at"], fake)

    def evidence(self, key: str) -> dict:
        """Everything the app holds about one stored bill, for paper or as a file. Only looks, writes nothing."""
        if self.view is None:
            raise ValueError("The evidence record belongs to the simple system. Start the app without --system v1.")
        try:
            r = self.look(key)
            more = stored(STORE / f"{key}.json")[1]
        except ValueError as e:
            raise ValueError("There is no record for this bill. " + (str(e) if "not stored" in str(e) else "Its stored reading is damaged.")) from e
        except Exception as e:                                       # noqa: BLE001  a damaged file: said, never shown as an answer
            raise ValueError("There is no record for this bill. Its stored reading is damaged.") from e
        own, w = next((s for s in self.samples if s["id"] == key), None), HERE / "samples/recorded_with.json"
        pic = HERE / "samples" / own["image"] if own else None
        held = {"sample": bool(own), "picture": hashlib.sha256(pic.read_bytes()).hexdigest() if pic and pic.exists() else "", "model": json.loads(w.read_text(encoding="utf-8")).get("model", "") if own and more["by"] == "Patram, recorded reply" and w.exists() else "",
                "mark": self.reg.mark, "as_of": self.reg.as_of if len(self.reg) else "", "changed": self._stamp() != self.stamp}
        return finite(evidence.record(r, more, self.events(), held, time.strftime("%Y-%m-%d %H:%M")))

    # ---- the simple system: what a person answers about a page. It is kept in the store beside the reading, and in the record
    def look(self, key: str) -> dict:
        """The page as it stands now, with every answer so far. No pictures: the screen has them."""
        label, more, r = self._one(key)
        return self._answered(key, {**r, "key": key, "label": label}, more["by"])

    def bills(self) -> list[dict]:
        """For the list of stored bills on the screen: what each one says now, the last one read first. Only looks, writes nothing."""
        out, own = [], {s["id"] for s in self.samples}
        for f in reversed(in_order("*.json")) if self.view else []:
            try:
                r = self.look(f.stem)
            except Exception as e:                                       # noqa: BLE001  one damaged file must not hide the others
                out.append({"key": f.stem, "label": f"A bill of {when(f)}", "damaged": f"Its stored reading is damaged ({type(e).__name__})."})
                continue
            out.append({"key": f.stem, "label": r["label"], "sample": f.stem in own, "status": r["status"], "headline": r["headline"], "finished": r["finished"], "shown": r["shown"], "stop": sum(x["status"] == "stop" for x in r["lines"]), "to_look_at": len(r["to_look_at"]),
                        "to_count": r["to_count"], "missing": r["missing"], "answered": bool(r["counted"]) + sum(bool(x["decided"] or x.get("fixed") or x.get("added")) for x in r["lines"])})
        return out

    def _answered(self, key: str, r: dict, by: str = "") -> dict:
        if "laceholder" in by:                                           # no screen says that Patram read something that it never saw
            r["simulated"] = True
            for k in ("why_count", "count_notes", "warnings"):
                r[k] = [honest(w) for w in r[k]]
            for x in r["lines"]:
                x["reasons"], x["notes"] = [honest(w) for w in x["reasons"]], [honest(w) for w in x["notes"]]

        def said(x):
            d = self._decision(key, x)
            return d and {**d, "slip": slip_url(key, x["index"]) if d["decision"] == "confirmed" else ""}
        return self.view.settle(r, said)

    def _person(self, key: str, change, what: str, **more) -> dict:
        if self.view is None:
            raise ValueError("This answer belongs to the simple system. Start the app without --system v1.")
        with self.answering:
            self._one(key)                                               # is it stored, and can it be read?
            f = STORE / f"{key}.json"
            d = json.loads(f.read_text(encoding="utf-8"))
            change(d.setdefault("person", {}))
            save(f, d)
            r = self.look(key)
            save(f, {**d, "flagged": [x["index"] for x in r["lines"] if x["status"] != "no_match"]})      # what a person has just typed is no news of the next list
            x = next((x for x in r["lines"] if x["index"] == more.get("index")), None)
            self.note(what, key=key, bill=r["label"], by="typed by a person", list=self.reg.mark, lists=r["coverage"], size=r["list_size"], system=self.system, versions=r["versions"], lines=[brief(x)] if x else [], **more)
        return {"page": r}

    def correct(self, key: str, index: int, batch: str, expiry: str) -> dict:
        """The number on the pack is another one than the app shows. Empty: the person takes the correction back. One answer at a time, from the first look at the line on: two people may answer at once."""
        with self.answering:
            return self._correct(key, index, batch, expiry)

    def _correct(self, key: str, index: int, batch: str, expiry: str) -> dict:
        batch, expiry = pack_number(batch), pack_number(expiry)
        if type(index) is not int or index not in {x["index"] for x in self._one(key)[2]["lines"]}:
            raise ValueError("This line is not on the page any more.")
        number_or_not(batch, expiry)

        now = next(x for x in self._one(key)[2]["lines"] if x["index"] == index)
        hot = now["status"] != "no_match"

        def change(p):
            own = p["added"][index - 1000] if index >= 1000 else None              # a line that the person added: its first number was the first of the two times
            fixed = {} if own is not None else p.setdefault("fixed", {})
            old = (own.pop("fixed", None) or {**own, "times": 1}) if own is not None else fixed.pop(str(index), None)
            if batch:
                alike = old and codes.batch(old["batch"]) == codes.batch(batch) and (not expiry or not old.get("expiry") or codes.expiry(old["expiry"]) == codes.expiry(expiry))
                if alike and time.time() - float(old.get("t") or 0) < AGAIN_AFTER:
                    raise ValueError("This number was kept a moment ago. Look at the pack again, then type it once more.")
                fixed[str(index)] = {"batch": batch, "expiry": expiry or (old["expiry"] if alike else ""), "at": time.strftime("%Y-%m-%d %H:%M"), "times": int(old.get("times") or 1) + 1 if alike else 1, "t": time.time(), "hot": bool(hot or old and old.get("hot"))}
                if own is not None:
                    own["fixed"] = fixed.pop(str(index))
        if not batch and hot and (now.get("was") or now)["status"] == "no_match":          # taking a number back must not be the easy way out of a STOP that it brought
            raise ValueError("The number that you typed is on the failed list or close to it, so it cannot just be taken back. If you mistyped it, type the right one.")
        return self._person(key, change, "corrected", index=index, note=f"The person typed {batch}{f', expiry {expiry}' if expiry else ''} from the pack" if batch else "The person took the correction back")

    def add(self, key: str, batch: str, expiry: str, product: str, gone=None) -> dict:
        """A printed line that neither reader gave."""
        batch, expiry, product = pack_number(batch), pack_number(expiry), clean(product, 80)
        if gone is None and not batch and not product:
            raise ValueError("Type the batch number of the line, or at least its medicine.")
        number_or_not(batch, expiry)
        with self.answering:
            have = len(self._one(key)[1]["person"].get("added", []))
            if gone is not None and (type(gone) is not int or not 1000 <= gone < 1000 + have):
                raise ValueError("This line is not on the page any more.")
            if gone is not None and next((x["status"] for x in self._one(key)[2]["lines"] if x["index"] == gone), "no_match") != "no_match":
                raise ValueError("This line is on the failed list or close to it, so it cannot just be taken away. If you mistyped the number, type the right one.")
            if gone is None and have >= 200:
                raise ValueError("These are too many lines for one page.")

            def change(p):
                rows = p.setdefault("added", [])
                if gone is None:
                    rows.append({"batch": batch, "expiry": expiry, "product": product, "at": time.strftime("%Y-%m-%d %H:%M"), "t": time.time()})
                else:
                    rows[gone - 1000]["gone"] = True                     # it keeps its number, so that no other line takes over its answer
            return self._person(key, change, "added", index=1000 + have if gone is None else gone, note="A line that neither reader gave" if gone is None else "The person took the typed line away again")

    def count(self, key: str, printed) -> dict:
        """How many medicine lines are printed on the bill, counted by a person. None: the answer is taken back."""
        if printed is not None and (type(printed) is not int or not 1 <= printed <= 500):
            raise ValueError("Type how many medicine lines are printed on the bill, as a number.")

        def change(p):
            p.pop("counted", None)
            if printed is not None:
                p["counted"] = {"printed": printed, "at": time.strftime("%Y-%m-%d %H:%M")}
        return self._person(key, change, "counted", note=f"The person counted {printed} printed lines" if printed is not None else "The person took the count back")

    def typed(self, batch: str, expiry: str, key: str = "", index: int | None = None) -> dict:
        r = self.lookup(batch, expiry)
        if batch.strip():
            c, bill, no = (r["candidates"] or [None])[0], "", ""
            if key:
                try:
                    bill, _, b = self._one(key)
                    no = next((number(x) for x in b["lines"] if x["index"] == index), "")
                except ValueError:
                    pass
            self.note("typed", system=self.system, batch=r["batch"], expiry=expiry.strip(), status=r["status"], bill=bill, line=no, lists=self.reg.coverage, size=len(self.reg), by="typed by a person", lines=[{"no": no, "batch": r["batch"], "expiry": expiry.strip(), "status": r["status"], "listed": c}] if c else [])
        return r

    def _one(self, key: str) -> tuple[str, dict, dict]:
        """One stored bill, checked against the lists held now."""
        f = STORE / f"{key}.json"
        if not re.fullmatch(r"[\w-]{1,60}", key) or not f.exists():
            raise ValueError("This bill is not stored any more.")
        b, more = stored(f)
        return more["label"], more, self._verdict(b, more)

    def _verdict(self, b: BillReading, more: dict) -> dict:
        """One reading against the lists held now, by the system that this app runs."""
        if self.view:
            return self.view.page(b, self.matcher, self.view.rows_back(more.get("rows")), more.get("person"), self.guards, {"mark": self.reg.mark, "notes": self._about_list()})
        r = check.check(b, self.matcher).to_dict()
        if not len(self.reg):                                            # with nothing to compare every line comes back as "no match"
            r.update(status="cannot_check", headline="CANNOT CHECK: no list of failed batches is held on this computer, so nothing can be compared.", no_list=True)
        return r

    def _about_list(self) -> list[str]:
        """What a person has to know about the lists before they rely on an answer."""
        if not len(self.reg):
            return []
        return [SAMPLE_LIST] * self.sample + [f"The newest list held is of {paper.month(self.reg.as_of) if '-' in self.reg.as_of else 'an unknown month'}. Batches that failed later are not on it: update the list."] * self.reg.stale()

    def reach(self) -> dict:
        """Does Patram answer? ok, slow (no answer in 8 s, which can still be a busy server), or down with the reason in plain words."""
        if self.probe is None:
            return self.model
        try:
            self.probe.health()
            state, why = "ok", ""
        except urllib.error.HTTPError as e:
            state, why = ("down", f"The Patram server refuses us (HTTP {e.code}). Check PATRAM_BASE_URL, PATRAM_API_KEY and PATRAM_MODEL_NAME.") if e.code in SETUP else ("slow", f"The Patram server answers with HTTP {e.code}.")
        except Exception as e:                                       # noqa: BLE001  whatever it is, there is no answer
            late = isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), (TimeoutError, socket.timeout))
            where = "" if self.probe.hosted else f" at {self.probe.base}"
            state, why = ("slow", "The Patram server is slow to answer.") if late else ("down", f"No Patram server answers{where}.")
        self.model, self.asked = {"state": state, "why": why}, time.monotonic()
        return self.model

    def _ask_again(self) -> None:
        """For the page: never waits, and asks at most every 20 seconds."""
        if self.probe is not None and time.monotonic() - self.asked > 20:
            self.asked = time.monotonic()
            threading.Thread(target=self.reach, daemon=True).start()

    def _config(self) -> Config:
        return self.view.simple.config() if self.view else Config(**json.loads((ROOT / "configs/reader.json").read_text(encoding="utf-8")))

    def load_list(self) -> None:
        stamp = self._stamp()
        reg = Registry.load(*self.lists) if self.lists else Registry.held(ROOT)
        if not self.lists:
            whole_list(json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))["registry"][0])
        self._hold(reg, stamp)

    def _hold(self, reg: Registry, stamp) -> None:
        cfg = json.loads((ROOT / "configs/policy.json").read_text(encoding="utf-8"))
        self.sample = not self.lists and not (ROOT / cfg["registry"][0]).exists()       # Registry.held() takes the small sample then, and says nothing about it
        reg.mark = hashlib.sha256("\n".join([reg.coverage, *sorted(f"{x.code} {x.expiry} {x.list}" for x in reg.rows)]).encode()).hexdigest()[:12]
        if self.view:                                                    # another system or other questions: the stored bills are looked at again
            reg.mark += "-simple-" + hashlib.sha256(" ".join([self.view.SHA, self.view.guard.VERSION, *sorted(self.guards)]).encode()).hexdigest()[:6]
        self.reg, self.matcher, self.stamp, self.trouble = reg, Matcher(reg, self.channel, self.policy), stamp, ""

    def _stamp(self) -> tuple:
        """Changes when a list file changes."""
        return tuple((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in (self.lists or sorted((ROOT / "data/registry").glob("*.*"))) if Path(f).exists())

    def _new_list(self) -> bool:
        """For the page: when the list files have changed, every stored bill is checked again, beside the answer. Each state of the files is tried once."""
        stamp = self._stamp()
        behind = stamp != self.stamp or any(self.last.get(f.stem, ("",))[0] != self.reg.mark for f in STORE.glob("*.json"))
        if not behind or self.tried == stamp or self.checking.locked():
            return self.checking.locked()
        self.tried = stamp

        def go():
            try:
                self.recheck(by_itself=True)
            except Exception as e:                                       # noqa: BLE001  a file that is half written: the lists of before stay in use
                print(f"new list: {type(e).__name__}: {e}", file=sys.stderr)
                self.trouble = "The list files have changed and could not be read. The lists named here are still in use." if len(self.reg) else NO_LISTS
        threading.Thread(target=go, daemon=True).start()
        return True

    def example(self) -> dict | None:
        """A sample bill on which one look gave a number that a plain search does not find, while a failed batch stands close to it.
        Looked up in the recorded replies, never typed by hand: None when no sample shows it."""
        for s in self.samples if self.replay else []:
            b = Reader(Replay(None, HERE / "samples/recordings.jsonl", "replay"), self._config()).read([Doc(s["id"], HERE / "samples" / s["image"], "sample")])[0]
            for x in self._plain(self._verdict(b, {})["lines"]):
                c = x["candidates"][:1]
                if x["status"] == "check" and x.get("once") and c and c[0]["expiry_agrees"]:
                    return {"id": s["id"], "title": s["title"], "read": x["once"], "listed": c[0]["batch"]}
        return None

    def _example(self) -> None:
        n = len(self.reg)
        try:
            self.caught = self.example()
        except Exception as e:                                           # noqa: BLE001  the page works without it
            print(f"example: {type(e).__name__}: {e}", file=sys.stderr)
            self.caught = None
        self.caught_for = n

    def _plain(self, lines: list[dict]) -> list[dict]:
        """What a tool would have found that reads the page once and searches the list for exactly that number."""
        for x in lines:
            seen = codes.batch(x["readings"].get("f"))
            if seen and x["status"] != "no_match" and x["candidates"] and seen not in self.reg.index:
                x["once"] = x["readings"]["f"]
        return lines

    def status(self) -> dict:
        self._ask_again()
        busy = self._new_list()
        if self.caught_for not in (len(self.reg), -2):
            self.caught_for = -2                                         # one search at a time, beside the answer
            threading.Thread(target=self._example, daemon=True).start()
        return {"system": self.system, "sample_list": self.sample and len(self.reg) > 0, "batches": len(self.reg), "as_of": self.reg.as_of, "coverage": self.reg.coverage if len(self.reg) else "no list is held", "stale": self.reg.stale(), "mode": "recorded" if self.recorded else "live", "simulated": self.pretend, "model": self.model, "example": self.caught, "searching": self.caught_for == -2,
                "samples": [{"id": s["id"], "title": s["title"], "image": f"/samples/{s['image']}"} for s in self.samples], "stored": len(list(STORE.glob("*.json"))),
                "again": self._again(), "trouble": self.trouble, "checking": busy, "noted": (STORE / RECORD).exists()}

    def _again(self) -> dict | None:
        """The last check of the stored bills, with what is still open now."""
        if not self.again:
            return None
        if self.view:                                                    # counted now, from the bills as they stand with every answer: not from what the last check found
            now = (self.turn, self.reg.mark)
            if getattr(self, "_open", (None,))[0] != now:
                lines = bills = 0
                for f in in_order("*.json"):
                    try:
                        r = self.look(f.stem)
                    except Exception:                                    # noqa: BLE001  a damaged file is named by the check itself
                        continue
                    lines, bills = lines + len(r["to_look_at"]), bills + bool(r["to_count"] or r["missing"])
                self._open = now, lines, bills
            return {**{k: self.again[k] for k in ("at", "coverage", "bills", "lines", "by_itself")}, "unread": len(list(STORE.glob("*" + UNREAD))), "maybe_missing": self._open[2], "open": self._open[1], "new": sum(bool(h[3]) for h in self.again["hits"]) if self._open[1] else 0}
        left = [h for h in self.again["hits"] if (self.decided.get(tuple(h[:3])) or {"decision": "unverified"})["decision"] == "unverified"]
        return {**{k: self.again[k] for k in ("at", "coverage", "bills", "lines", "by_itself")}, "unread": len(list(STORE.glob("*" + UNREAD))), "maybe_missing": len(self.again.get("maybe_missing", [])), "open": len(left), "new": sum(bool(h[3]) for h in left)}

    def read(self, raw: bytes, sample: str | None = None, label: str = "", ask: str = "") -> dict:
        """One result per page. A photo is one page, a PDF can have several. ask: the name under which the page asks how far it is."""
        if sample and self.replay:
            s = next((x for x in self.samples if x["id"] == sample), None)
            if s is None:
                raise ValueError("There is no such sample.")
            try:
                return {"pages": [self._page(Doc(s["id"], HERE / "samples" / s["image"], "sample"), self.replay, f"Sample: {s['title']}")], "of": 1}
            except MissingReplies as e:                                  # never a made-up answer in the place of one that was not recorded
                raise RuntimeError(f"No reply of Patram is recorded for this sample bill and the system {self.system}. Nothing was checked.") from e
        if self.live is None:
            raise RuntimeError("This is the recorded demo. Pick a sample bill, or start the app with a Patram server to read your own.")
        raw = one_picture(raw)
        try:
            imgs, n = page.pages(raw)
        except page.NotAPage as e:
            if raw[:1024].lstrip()[:5] == b"%PDF-" and "password" in str(e):
                raise page.NotAPage("This PDF cannot be opened. It has a password, or one of its pages is damaged. Please send photos of the pages.") from e
            if too_many_points(raw):
                raise page.NotAPage("This picture has too many points to open. Please send a normal photo of one page.") from e
            raise
        if self.reach()["state"] == "down":                          # known at once, instead of after every try has failed
            raise NoModel(f"{self.model['why']} {TYPED}")
        name, stamp, out, gone, broke = uuid.uuid4().hex[:12], f"{label or 'Photo'} of {time.strftime('%d %b, %H:%M')}", [], "", None
        ids = [name + (f"-p{k}" if n > 1 else "") for k in range(1, len(imgs) + 1)]
        titles = [stamp + (f", page {k}" if n > 1 else "") for k in range(1, len(imgs) + 1)]
        for i, title in zip(ids, titles):                            # every page counts as not read until it is, even if the app stops in between
            unread(i, title, "This page was not read.")
        if n > len(imgs):
            rest = (f"{stamp}, page{'s' if n > len(imgs) + 1 else ''} {len(imgs) + 1}{f' to {n}' if n > len(imgs) + 1 else ''}", f"Only the first {len(imgs)} pages were read.")
            unread(f"{name}-rest", *rest)
        for k, img in enumerate(imgs, 1):
            self.at[ask] = {"page": k, "of": len(imgs), **({"text": "Another bill is being read. This one is next"} if self.lock.locked() else {})}
            try:
                if not gone:
                    out.append(self._page(Doc(ids[k - 1], img, "app"), self.live, titles[k - 1], ask))
                    continue
            except NoModel as e:                                     # the pages before this one were read: keep them, and say that this one was not
                why = str(e)
                gone = why if self.reach()["state"] == "down" or (out and "error" in out[-1]) else ""      # two pages in a row: do not let a person wait for six
            except Exception as e:                                       # noqa: BLE001  one page that breaks the app must not lose the others
                print(f"page {k}: {type(e).__name__}: {e}", file=sys.stderr)
                broke, why = broke or e, f"Something went wrong inside the app ({type(e).__name__}). Nothing was checked on this page."
            finally:
                self.at.pop(ask, None)
            out.append({"status": "cannot_check", "error": gone or why, "lines": []})
        if all("error" in x for x in out):                           # the person is told that nothing was checked, and tries again: no note is left behind
            for f in STORE.glob(f"{name}*{UNREAD}"):
                f.unlink()
            if broke:
                raise broke
            raise NoModel(out[0]["error"])
        for i, title, x in zip(ids, titles, out):
            if "error" in x:
                self.note("unread", key=i, bill=title, note=x["error"])
        if n > len(imgs):
            self.note("unread", key=f"{name}-rest", bill=rest[0], note=rest[1])
        return {"pages": out, "of": n}

    def _page(self, doc: Doc, reader: Reader, label: str, ask: str = "") -> dict:
        t, live, key = time.perf_counter(), reader is self.live, doc.doc_id

        def go(d: Doc) -> BillReading:
            b = reader.read([d], (lambda x: second_look(self.matcher, x)) if live and not self.view else None)[0]      # a second look only where it can change the answer
            lost = [x for x in reader.failed + reader.refused if x[1] not in ("o", "geom")]
            if lost:                                                     # half an answer must not look like an answer
                todo = "Check its address, key and model name." if re.match(r"HTTP 40[134]", lost[0][2]) else "Try again in a moment."
                raise NoModel(f"The Patram server did not answer, so nothing was checked. {todo} ({lost[0][2][:120]})")
            return b
        with self.lock:
            self.now = ask
            be = reader.backend                                          # after an outage or a refusal a run stays stopped for good. An app asks again with the next bill
            while be is not None:
                if getattr(be, "stop", ""):
                    be.stop = ""
                be = getattr(be, "inner", None)
            b, pg = go(doc), reader.last_pages[0]
            first = reader.last_replies[0]
            if live and not (b.lines if self.view else whole(b)):        # nothing in the look at the whole page: it may lie upside down. Turn it once
                turned = Doc(doc.doc_id + "r", page.load(doc.source).rotate(180), "app")
                c = go(turned)
                if whole(c) or not b.lines:                              # else the strips of the first look are all there is
                    doc, b, pg, first = turned, c, reader.last_pages[0], reader.last_replies[0]
            rows = self.view.guard.left_out(b.only("fo"), first) if self.view else []
            if self.view and (n := self.view.guard.unread_rows(first.get("f"))):         # Patram said that a row is there. The guard "odd_reply" knows this sentence, and it is stored with the reading
                b.warnings.append(f"f: {n} rows of the reply could not be read")
            if self.view and live:
                g, words = self.view.guard, SEEN.pop("words", [])
                b.warnings += [say for say, ask in ((g.TWO, g.two_tables), (g.NO_COLUMN, g.no_batch_column)) if ask(words)]
            if pg.table is None and not live and reader.last_replies[0].get("geom"):
                pg.place(json.loads(reader.last_replies[0]["geom"].text))
        aside = {"rows": self.view.rows_json(rows), "person": {}} if self.view else {}
        out = self._verdict(b, aside)
        if out["status"] == "cannot_check":                              # no batch number was read, so its doubt is no news
            out["warnings"] = [w for w in out["warnings"] if w != check.NO_DOUBT]
        s = sharpness(page.load(doc.source)) if live and out["lines"] else 1.0
        if s is None or s < SHARP:                                       # None: lines were read where hardly any print is to be seen, as in a very blurred photo
            out["warnings"].insert(0, BLURRED)
        for x in self._plain(out["lines"]):
            if x["status"] != "no_match" and x["band"]:
                x["picture"] = self._row(pg, x["band"], x["span"])
        out["unread_numbers"] = gaps([x["sno"] for x in out["lines"]])
        if self.view or any(x["band"] for x in out["lines"]):
            out["sheet"] = self._sheet(pg, out, bool(self.view))
        out["paper"] = self._paper(pg)
        out["seconds"], out["calls"], out["replayed"], out["simulated"] = round(time.perf_counter() - t, 1), b.calls, not live, self.pretend if not live else "SIMULATED" in str(getattr(reader.backend, "identity", ""))
        if out["simulated"]:                                             # no screen says that Patram read something that it never saw
            out["warnings"] = [honest(w) for w in out["warnings"]]
            for x in out["lines"]:
                x["reasons"] = [honest(r) for r in x["reasons"]]
        out["key"], by = key, "placeholder reader, not Patram" if out["simulated"] else "Patram, recorded reply" if not live else "Patram"
        out["stored"] = out["status"] != "cannot_check" or bool(out.get("no_list") and out["lines"])      # without a list the reading waits for one. a page that was not read must not wait in the store and look checked later
        if out["stored"]:                                                # keep the reading, not the picture
            save(STORE / f"{key}.json", {**b.only(check.ALL).to_json(), "label": label, "flagged": [x["index"] for x in out["lines"] if x["status"] != "no_match"], "blurred": BLURRED in out["warnings"], "by": by, "system": self.system, **aside})
            (STORE / f"{key}{UNREAD}").unlink(missing_ok=True)
        else:                                                            # but a note that nobody checked it
            unread(key, label, "No batch number could be read on it." if out["lines"] else "No medicine lines could be read on it.")
            (STORE / f"{key}.json").unlink(missing_ok=True)
        self.note("read", key=key, bill=label, by=by, status=out["status"], system=self.system, versions=out.get("versions"), list=self.reg.mark, lists=out["coverage"], size=out["list_size"], lines=[brief(x) for x in out["lines"]],
                  note="; ".join([f"{len(out['lines'])} lines read" + ("" if out["rows_proven"] or not out["stored"] else ". A line may be missing: count the lines on the bill"), *out["warnings"]]))
        if self.again:                                                   # this reading is newer than the last check of the stored bills
            self.again["hits"] = [h for h in self.again["hits"] if h[0] != key]
            save(STORE / AGAIN, self.again)
        return self._answered(key, {**out, "label": label}, by) if self.view else {**out, "label": label}

    @staticmethod
    def _sheet(pg, out: dict, numbers: bool = False) -> str:
        """The page with a mark on every row that was read, so that a row without a mark shows itself."""
        rows = [(x["band"], x["status"], number(x)) for x in out["lines"] if x["band"]]
        img, k = pg.img.convert("RGB"), min(1.0, 1100 / pg.img.width)
        img = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
        over = Image.new("RGBA", img.size)
        d = ImageDraw.Draw(over)
        for (a, b), status, no in rows:
            colour = {"stop": (163, 22, 28), "check": (201, 138, 0)}.get(status if out["status"] != "cannot_check" else "", (70, 95, 110))
            d.rectangle((0, a * k, img.width - 1, b * k), fill=(*colour, 38 if colour[0] == 70 else 70))
            d.rectangle((0, a * k, 9 if not numbers else 34, b * k), fill=(*colour, 255))
            if numbers:
                d.text((17, (a + b) * k / 2), no[:3], fill=(255, 255, 255, 255), font=ImageFont.load_default(17), anchor="mm")
        return picture(Image.alpha_composite(img.convert("RGBA"), over).convert("RGB"), 78)

    @staticmethod
    def _paper(pg) -> dict:
        """The page as the readers got it, without a mark. ``w`` and ``h`` are the points in which "band" and "span" of the lines are given, so the screen can lay its marks over it at any size. For the eye only."""
        img = pg.img.convert("RGB")
        k = min(1.0, PAPER_WIDE / img.width)
        return {"src": picture(img if k == 1.0 else img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS), 86), "w": img.width, "h": img.height, "of": round(k, 4)}

    @staticmethod
    def _row(pg, band, span) -> str:
        img = page.draw_focus(pg.img, pg.table, tuple(band), tuple(span) if span else None, 0.24)
        img.thumbnail((1500, 700))
        return picture(img, 85)

    def recheck(self, by_itself: bool = False) -> dict:
        """The point of keeping readings: a new list is checked against every old bill in moments."""
        with self.checking:
            return self._recheck(by_itself)

    def _recheck(self, by_itself: bool) -> dict:
        self.load_list()
        t, hits, n, open_bills, files, notes = time.perf_counter(), [], 0, [], in_order("*.json"), {}
        missed, bills = [], 0
        for f in in_order("*" + UNREAD):
            try:
                d = json.loads(f.read_text(encoding="utf-8"))
                missed.append({"bill": str(d["bill"]), "why": str(d["why"]), "key": f.name.removesuffix(UNREAD)})
            except FileNotFoundError:                                    # read in this moment, by another request
                continue
            except Exception:                                            # noqa: BLE001
                missed.append({"bill": f"A page of {when(f)}", "why": f"It was not read, and the note about it is damaged ({f.name}).", "key": f.name.removesuffix(UNREAD)})
        for f in files:
            try:
                b, more = stored(f)
                label, before, blurred = more["label"], more["flagged"], more["blurred"]
                r = self._verdict(b, more)
            except Exception as e:                                       # noqa: BLE001  one damaged file must not stop the check of the others
                print(f"{f.name}: {type(e).__name__}: {e}", file=sys.stderr)
                missed.append({"bill": f"A bill of {when(f)}", "why": f"Its stored reading is damaged (app/store/{f.name})."})
                continue
            if r["status"] == "cannot_check":
                missed.append({"bill": label, "why": "There is no list to compare it with." if r.get("no_list") else "No batch number could be read on it."})
                continue
            n, bills = n + len(r["lines"]), bills + 1
            for w in [BLURRED] * bool(blurred) + r["warnings"]:             # what made the reading doubtful still does
                notes.setdefault(w, []).append(label)
            if not r["rows_proven"]:                                      # no list can clear a line that was never read
                open_bills.append(label)
            found = [{k: v for k, v in x.items() if k != "decided"} for x in r["lines"] if x["status"] != "no_match"]
            for x in found:
                d, fake = self._decision(f.stem, x), "laceholder" in more["by"]
                hits.append({"bill": label, "key": f.stem, "new": x["index"] not in before, "simulated": fake, "decided": d and {**d, "slip": slip_url(f.stem, x["index"]) if d["decision"] == "confirmed" else ""}, **x, **({"needs": self.view.needs({**x, "decided": d})} if self.view else {}),
                             "reasons": [honest(y) for y in x["reasons"]] if fake else x["reasons"]})
            brief_lines = [brief(x) for x in found]
            if self.last.get(f.stem) != (self.reg.mark, answers(brief_lines)):      # the same lists and the same answers are no news for the record
                self.note("again", key=f.stem, bill=label, by=more["by"], status=r["status"], system=self.system, versions=r.get("versions"), list=self.reg.mark, lists=r["coverage"], size=r["list_size"], lines=brief_lines, note=f"{len(r['lines'])} stored lines checked, {len(found)} need attention")
        self.again = {"at": time.strftime("%Y-%m-%d %H:%M"), "coverage": self.reg.coverage, "bills": bills, "lines": n, "by_itself": by_itself, "maybe_missing": open_bills, "hits": [[h["key"], h["index"], code_of(h), h["new"]] for h in hits if not h["decided"] or h["decided"]["decision"] == "unverified"]}
        save(STORE / AGAIN, self.again)
        return {"bills": bills, "lines": n, "hits": hits, "maybe_missing": open_bills, "unread": missed, "warnings": [{"text": w, "bills": x} for w, x in notes.items()], "seconds": round(time.perf_counter() - t, 2), "coverage": self.reg.coverage}

    def looked(self, key: str) -> dict:
        """A person has looked at a page that the app could not read, or has photographed it again: the note goes."""
        if re.fullmatch(r"[\w-]{1,60}", key):
            f = STORE / f"{key}{UNREAD}"
            if f.exists():
                try:
                    label = str(json.loads(f.read_text(encoding="utf-8"))["bill"])
                except Exception:                                        # noqa: BLE001  a damaged note
                    label = f"A page of {when(f)}"
                self.note("looked", key=key, bill=label)
                f.unlink(missing_ok=True)
        return self.recheck()

    def lookup(self, batch: str, expiry: str) -> dict:
        if not len(self.reg):
            return {"status": "cannot_check", "no_list": True, "candidates": [], "batch": batch.strip(), "expiry": codes.expiry(expiry), "expiry_unclear": ""}
        if self.view:
            batch, expiry = pack_number(batch), pack_number(expiry)
        typed, exp = codes.batches(batch), codes.expiry(expiry) or codes.expiry(batch)
        asked = {"batch": batch.strip(), "expiry": exp, "expiry_unclear": expiry.strip() if expiry.strip() and not codes.expiry(expiry) else ""}      # the answer names what it is about
        if not typed:
            return {"status": "cannot_check", "candidates": [], **asked}
        if self.view:
            t = self.view.strict(batch, exp or "", self.matcher)
            return {"status": t["status"], "why": t["why"], "coverage": self.reg.coverage, **asked, "candidates": t["candidates"]}
        d = max((self.matcher.decide([Reading(x)], exp) for x in typed), key=lambda d: (d.status != "no_match", d.status == "stop", d.score))
        return {"status": d.status, "coverage": self.reg.coverage, **asked, "candidates": [{"batch": c.entry.batch, "product": c.entry.product, "expiry": c.entry.expiry, "maker": c.entry.maker,
                "reason": c.entry.reason, "list": c.entry.list, "source": c.entry.source} for c in d.candidates]}


RECORD, AGAIN = "record.jsonl", "again.meta"                     # what happened, in order; and the last check of the stored bills
UNREAD = ".unread"                                               # a note beside the readings: this page of an upload was not checked. Text only


def save(f: Path, data: dict) -> None:
    """In one piece: a stop in the middle must not leave half a file."""
    part = f.with_name(f.name + ".part")
    part.write_text(json.dumps(data), encoding="utf-8")
    part.replace(f)


def stored(f: Path) -> tuple[BillReading, dict]:
    """A reading from the store, and what the app wrote beside it."""
    d = json.loads(f.read_text(encoding="utf-8"))
    more = {"label": str(d.pop("label", "") or f.stem), "flagged": d.pop("flagged", []), "blurred": bool(d.pop("blurred", False)), "by": str(d.pop("by", "") or "not noted"), "system": str(d.pop("system", "") or "v1"),
            "rows": d.pop("rows", []), "person": d.pop("person", {})}
    return BillReading.from_json(d), more


def number(x: dict) -> str:
    """The number of the line as printed, or its place."""
    return x["no"] if x.get("no") else re.sub(r"\.$", "", str(x["sno"] or x["index"] + 1))


def code_of(x: dict) -> str:
    """The failed batch this line is asked about, or nothing."""
    listed = [codes.batch(c["batch"]) or "" for c in x["candidates"]]
    if listed and (x.get("fixed") or x.get("added")):                    # the answer is about the number that the person typed and about every listed one that was shown beside it
        return "+".join(sorted({*listed, *(x.get("about") or [])})) + "~" + (codes.batch(x["batch"]) or "")
    return listed[0] if listed else ""


def brief(x: dict) -> dict:
    """A line for the record."""
    c = x["candidates"][0] if x["candidates"] and x["status"] != "no_match" else None
    return {"no": number(x), "index": x["index"], "product": x["product"], "batch": x["batch"], "expiry": x["expiry"], "qty": x["qty"], "status": x["status"],
            **({"readings": {k: v["batch"] for k, v in x["views"].items()}, "why": "; ".join([*x["reasons"], *x["notes"]]), "rule": x["evaluated"], "guards": x["guards"], **({"was": x["was"]} if x.get("was") else {})} if "evaluated" in x else {}),
            "listed": c and {k: c[k] for k in ("batch", "product", "expiry", "list", "source")}}


def answers(lines: list[dict]) -> list:
    """What was found, to see whether a later check says anything else."""
    return [[x.get("index"), x.get("status"), (x.get("listed") or {}).get("batch")] for x in lines if x.get("status") != "no_match"]


def slip_url(key: str, index: int) -> str:
    return f"/slip/{key}/{index}"


AGAIN_AFTER = 0.7                                                        # seconds between the two times: one press that arrives twice is one time


def pack_number(text: str) -> str:
    """A number as a person typed it. Digits of other scripts become 0 to 9. What cannot be compared is refused, never dropped or cut: a listed number must not get lost on the way."""
    t = unicodedata.normalize("NFKC", str(text or ""))
    t = re.sub(r"\s+", " ", "".join(str(unicodedata.decimal(c)) if c.isdecimal() else c for c in t if unicodedata.category(c) != "Cf")).strip()
    if len(t) > 40:
        raise ValueError("This is too long for a batch number. Type only the number.")
    if re.search(r"[^A-Za-z0-9 ./,:;()\[\]#&+'_\\-]", t):
        raise ValueError("Type the number with the letters A to Z and the digits 0 to 9, as it is printed on the pack. If a sign cannot be read, press \"I cannot check this line now\".")
    return t


def clean(text: str, most: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:most]


def number_or_not(batch: str, expiry: str) -> None:
    """What a person typed has to be something that can be compared, or they are told so now."""
    if batch and not codes.batch(batch):
        raise ValueError("This is not a batch number that can be compared. Type it as it is printed on the pack: it has at least one digit.")
    if expiry and not codes.expiry(expiry):
        raise ValueError(f'"{expiry}" is not an expiry that can be used. Write MM/YY.')


def unread(key: str, label: str, why: str) -> None:
    save(STORE / f"{key}{UNREAD}", {"bill": label, "why": why})


def in_order(pattern: str) -> list[Path]:
    return sorted(STORE.glob(pattern), key=lambda f: (changed(f), f.name))


def changed(f: Path) -> float:
    try:
        return f.stat().st_mtime
    except OSError:                                                      # gone since it was listed
        return 0.0


def when(f: Path) -> str:
    return time.strftime("%d %b, %H:%M", time.localtime(changed(f)))


def finite(x):
    """Numbers that JSON cannot write become null. Text stays as it is, also a medicine called Infinity."""
    if isinstance(x, float):
        return x if math.isfinite(x) else None
    if isinstance(x, dict):
        return {k: finite(v) for k, v in x.items()}
    return [finite(v) for v in x] if isinstance(x, (list, tuple)) else x


PAPER_WIDE = 1900                                                        # points across of the page on the screen: enough to enlarge a printed character, and not the ten megabytes of a phone photo
NO_LISTS = "The list files are missing or cannot be read, so nothing can be checked"
SAMPLE_LIST = "Only the small sample list is held, not the lists of the government: most failed batches are not on it."
BLURRED = "This photo is blurred. A misread character is more likely: take a sharper one, close to the table and with steady hands."


def sharpness(img) -> float | None:
    """How steep the edges of the print are, for its contrast, at 1,600 pixels page width: about 0.4 to 0.8 on usual pages. None where there is hardly any print."""
    g = img.convert("L")
    if g.width > 1600:
        g = g.resize((1600, round(g.height * 1600 / g.width)), Image.BOX)
    a = np.asarray(g, np.float32)
    step, out = np.abs(a[:, 1:] - a[:, :-1]), []
    for y in range(0, a.shape[0] - 39, 40):
        for x in range(0, a.shape[1] - 79, 80):
            low, high = np.percentile(a[y:y + 40, x:x + 80], (2, 98))
            if high - low > 40:
                out.append(np.percentile(step[y:y + 40, x:x + 79], 98) / (high - low))
    return float(np.median(out)) if len(out) >= 10 else None


# Measured on 25 December with plain OCR on 10 tuning pages, blurred in steps: at 0.17 and below it lost about a third of the batch numbers it had read, above that hardly any.
# None of 64 real tuning bills and 100 invented calibration pages lies below; the lowest has 0.23. This is advice to the person: it changes no answer.
SHARP = 0.17


def honest(text: str) -> str:
    return text.replace("Patram", "the placeholder reader")


SEEN: dict[str, list] = {}                                                       # what plain OCR saw on the page that is being read. One page at a time holds the lock


def _words(img, read=witness.words):
    """The reader keeps only the rows of one table. Whether there is a second bill can be seen in all the words, so they are kept until the page is done."""
    SEEN["words"] = []
    SEEN["words"] = read(img)
    return SEEN["words"]


witness.words = _words


def whole_list(name: str) -> None:
    """The note beside the compiled list says how many rows were kept. A file with fewer is broken or half written: then the months of the note would be claimed without their batches."""
    f, note = ROOT / name, (ROOT / name).with_suffix(".meta.json")
    if not f.exists() or not note.exists() or not (kept := json.loads(note.read_text(encoding="utf-8")).get("rows_kept")):
        return
    have = len(Registry.load(f).rows)
    if have < kept:
        raise ValueError(f"{f.name} holds {have} batches that can be used, and its note says {kept}. The file is broken or not complete")


def one_picture(raw: bytes) -> bytes:
    """A file with several pictures is refused: only the first would be read, and the answer would say nothing about the others. A picture of 16 bits is brought to 8, or it turns into white paper."""
    try:
        with Image.open(io.BytesIO(raw)) as src:
            if src.format in ("TIFF", "GIF", "PNG", "WEBP") and getattr(src, "n_frames", 1) > 1:
                raise page.NotAPage(f"This file holds {src.n_frames} pictures, and only one can be read at a time. Send them one by one, or as one PDF.")
            if not src.mode.startswith("I"):
                return raw
            g, out = np.asarray(src).astype(np.float64), io.BytesIO()
            Image.fromarray((g * 255 / max(65535.0 if g.max() > 255 else 255.0, g.max())).clip(0, 255).astype(np.uint8)).save(out, "PNG")
            return out.getvalue()
    except page.NotAPage:
        raise
    except Exception:                                                    # noqa: BLE001  no picture, or a damaged one: page.pages finds the words
        return raw


def too_many_points(raw: bytes) -> bool:
    try:
        Image.open(io.BytesIO(raw)).close()
    except Image.DecompressionBombError:
        return True
    except Exception:                                                    # noqa: BLE001  no picture at all
        pass
    return False


def whole(b: BillReading) -> bool:
    """Did Patram see rows in its look at the whole page? Strips or plain OCR alone can still show some on a page that lies upside down."""
    return any("f" in x.views for x in b.lines)


def picture(img, quality: int) -> str:
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def gaps(snos: list) -> list[int]:
    """Serial numbers that are missing between two lines that were read: 1, 2, 4 gives 3."""
    nums = [int(m[0]) for s in snos if (m := re.search(r"\d{1,3}", str(s or "")))]
    if any(b <= a for a, b in zip(nums, nums[1:])):
        return []
    lost = [k for a, b in zip(nums, nums[1:]) for k in range(a + 1, b)]
    return lost if len(lost) <= 5 else []


def handler(app: App):
    class H(BaseHTTPRequestHandler):
        def _send(self, code: int, body: bytes, kind: str = "application/json", name: str = "", keep: str = "no-store"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", keep)
            if name:
                self.send_header("Content-Disposition", f'attachment; filename="{name}"')
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code: int = 200):
            self._send(code, json.dumps(finite(obj), ensure_ascii=False, default=str, allow_nan=False).encode(errors="replace"))

        def _name(self) -> str:
            """The page gives every upload a name of its own, so that two phones do not see each other's progress."""
            m = re.search(r"[?&]ask=([\w-]{1,40})(?:&|$)", self.path)
            return m[1] if m else ""

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                return self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
            if self.path == "/api/status":
                return self._json(app.status())
            if self.path == "/api/bills":
                return self._json({"bills": app.bills()})
            if self.path.split("?")[0] == "/api/progress":
                return self._json(app.at.get(self._name(), {}))
            if self.path == "/api/record.csv":
                return self._send(200, paper.table(app.events()).encode("utf-8", "replace"), "text/csv; charset=utf-8", f"aushank-record-{time.strftime('%Y-%m-%d')}.csv")
            if m := re.fullmatch(r"/slip/([\w-]{1,60})/(\d{1,4})", self.path):
                try:
                    return self._send(200, app.slip(m[1], int(m[2])).encode("utf-8", "replace"), "text/html; charset=utf-8")
                except ValueError as e:
                    return self._send(404, f"<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width\">{paper.HEAD}<p>{html.escape(str(e))}</p></html>".encode(), "text/html; charset=utf-8")
            if m := re.fullmatch(r"/evidence/([\w-]{1,60}?)(\.json)?", self.path):
                try:
                    d = app.evidence(m[1])
                except ValueError as e:
                    return self._json({"error": str(e)}, 404) if m[2] else self._send(404, f"<!doctype html><html lang=\"en\"><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width\">{paper.HEAD}<p>{html.escape(str(e))}</p></html>".encode(), "text/html; charset=utf-8")
                if m[2]:
                    return self._send(200, json.dumps(d, ensure_ascii=False, indent=1, allow_nan=False).encode("utf-8", "replace"), "application/json; charset=utf-8", f"aushank-evidence-{m[1]}.json")
                return self._send(200, evidence.page(d).encode("utf-8", "replace"), "text/html; charset=utf-8")
            if m := re.fullmatch(r"/assets/([\w-]+\.(woff2|txt))", self.path):
                f = HERE / "assets" / m[1]
                if f.exists():
                    return self._send(200, f.read_bytes(), "font/woff2" if m[2] == "woff2" else "text/plain; charset=utf-8")
            if m := re.fullmatch(r"/(favicon\.(?:ico|svg|png)|apple-touch-icon\.png)(?:\?.*)?", self.path):
                kind = {"ico": "image/x-icon", "svg": "image/svg+xml", "png": "image/png"}[m[1][-3:]]
                return self._send(200, (HERE / ("samples/brand" if kind == "image/png" else "assets") / m[1]).read_bytes(), kind, keep="public, max-age=86400")
            if self.path == "/api/lab":
                return self._json(lab.about(app))
            if (m := re.fullmatch(r"/lab/([\w-]+\.jpg)", self.path)) and (f := lab.picture(m[1])):
                return self._send(200, f.read_bytes(), "image/jpeg")
            if self.path.startswith("/samples/"):
                f = (HERE / "samples" / Path(self.path).name)
                if f.suffix in (".jpg", ".png") and f.exists():
                    return self._send(200, f.read_bytes(), "image/jpeg" if f.suffix == ".jpg" else "image/png")
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            try:
                n = max(0, int(self.headers.get("Content-Length", 0)))
            except ValueError:
                return self._json({"error": "The length of the request is not a number."}, 400)
            if n > LIMIT:
                left = min(n, 8 * LIMIT)                                 # take it in first, or the browser never sees the answer
                while left > 0 and (x := self.rfile.read(min(65536, left))):
                    left -= len(x)
                return self._json({"error": f"The file is larger than {LIMIT // 10**6} MB. Take a normal photo of one page."}, 413)
            body = self.rfile.read(n)
            try:
                if self.path.split("?")[0] == "/api/check":
                    return self._json(app.read(body, label="PDF" if body[:5] == b"%PDF-" else "", ask=self._name()))
                if self.path.startswith("/api/sample/"):
                    return self._json(app.read(b"", self.path.rsplit("/", 1)[1]))
                if self.path == "/api/lab/newlist":                       # both work on invented lists, and on no stored bill
                    return self._json(lab.new_list())
                if m := re.fullmatch(r"/api/lab/run/([\w-]{1,40})(\?fresh=1)?", self.path):
                    return self._json(lab.run(app, m[1], bool(m[2])))
                if self.path == "/api/recheck":
                    return self._json(app.recheck())
                if self.path == "/api/looked":
                    return self._json(app.looked(str(json.loads(body or b"{}").get("key", ""))))
                if self.path == "/api/lookup":
                    q = json.loads(body or b"{}")
                    return self._json(app.typed(str(q.get("batch", ""))[:200], str(q.get("expiry", ""))[:40], str(q.get("key", ""))[:60], q.get("line")))
                if self.path in ("/api/correct", "/api/add", "/api/count"):
                    q = json.loads(body or b"{}")
                    key, batch, expiry = (str(q.get(k) or "") for k in ("key", "batch", "expiry"))
                    if self.path == "/api/count":
                        return self._json(app.count(key, q.get("printed")))
                    return self._json(app.correct(key, q.get("line"), batch, expiry) if self.path == "/api/correct" else app.add(key, batch, expiry, str(q.get("product") or ""), q.get("remove")))
                if self.path == "/api/look" and app.view:
                    return self._json({"page": app.look(str(json.loads(body or b"{}").get("key", "")))})
                if self.path == "/api/decide":
                    q = json.loads(body or b"{}")
                    return self._json(app.decide(str(q.get("key", "")), q.get("line"), str(q.get("decision", ""))))
            except NoModel as e:
                return self._json({"error": str(e)[:400], "no_model": True}, 503)
            except (RuntimeError, ValueError) as e:                       # written for the person at the page
                return self._json({"error": str(e)[:300]}, 400)
            except Exception as e:                                        # noqa: BLE001  the page shows the reason, the server stays up
                print(f"{type(e).__name__}: {e}", file=sys.stderr)
                return self._json({"error": f"Something went wrong inside the app ({type(e).__name__}). Nothing was checked."}, 500)
            self._json({"error": "not found"}, 404)

        def log_message(self, *_):
            pass
    return H


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--backend", default="openai", choices=["openai", "transformers", "simulated"])
    ap.add_argument("--recorded", action="store_true")
    ap.add_argument("--system", default="simple", choices=["simple", "v1"])
    ap.add_argument("--guards", default="default", help="for the simple system: default, none, all, or names separated by commas (product/guard.py)")
    a = ap.parse_args()
    wanted = None
    if a.system == "simple" and a.guards != "default":
        sys.path.insert(0, str(ROOT))
        from product import guard
        known = [*guard.LINE, *guard.PAGE]
        wanted = {"none": [], "all": known}.get(a.guards, [x.strip() for x in a.guards.split(",")])
        if set(wanted) - set(known):
            ap.error(f"--guards knows: {', '.join(known)}")
    app = App(a.backend, a.recorded, a.system, wanted)
    print(f"""Aushank on http://{a.host}:{a.port}   lists: {len(app.reg)} batches, {app.reg.coverage}   mode: {'recorded samples' if a.recorded else a.backend}   system: {a.system}""" + (f", questions added: {', '.join(sorted(app.guards)) or 'none'}" if app.view else ""))
    if a.host == "0.0.0.0":
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:      # asks the routing table only, nothing is sent
            s.connect(("192.0.2.1", 9))
            print(f"On a phone in the same network: http://{s.getsockname()[0]}:{a.port}")
    if app.live is not None:
        threading.Thread(target=witness.engine, daemon=True).start()     # the OCR witness takes seconds to load: not while the first person waits
    ThreadingHTTPServer((a.host, a.port), handler(app)).serve_forever()
