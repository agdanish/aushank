"""What of the real bills may stand in the public copy. The order of the person is strict: only bills that passed the privacy check.

  released    a V1 bill that results/rigour/v1_gate.json has as passed; a V2 bill that results/rigour/v2_gate.json has as passed and results/rigour/v2_withdrawn.json does not name
  Since 28 December NO real bill is released, passed or not (RELEASE_REAL_BILLS): the contest's rule on data does not settle whether masked trade bills are allowed, so the entry does not rest on them (docs/ELIGIBILITY.md).

  held back   every other name of the form blind-000, bill-00, hold-00 or v2-000, also one that no gate knows

Of a bill that is held back, neither name nor item lines, labels, OCR text or replies go out. Files that hold many bills are published without its entries. Totals over all bills stay as they were published.
results/public_filter.json of the copy says how many bills were held back and why, which files were filtered, and the fingerprints before and after. It never names a bill.
``export`` writes the copy, ``leaks`` reads the finished copy again and looks for what must not be there. tools/publish.py uses both; tests/test_public_filter.py tries them on invented bills.
"""
from __future__ import annotations

import csv
import gzip
import hashlib
import io
import json
import re
from collections import Counter
from pathlib import Path

RELEASE_REAL_BILLS = False                                                        # True: those that passed the privacy check go out, as planned until 27 December. A decision of the project lead
UNSETTLED = "passed our privacy check, but the contest's rule on data does not settle that it may be used"
ID = re.compile(r"(?<![A-Za-z0-9])(?:blind-\d{3}|bill-\d{2}|hold-\d{2}|v2-\d{3})(?!\d)")
OUT = "results/public_filter.json"
SAID, GONE = "a bill that is held back", "(held back)"
# names that stand for a form of name or for an invented page, not for a bill. The first two files are frozen and cannot be changed
EXAMPLES = {"docs/rigour/V2_CONFIRMATION_PROTOCOL.md": {"v2-001", "v2-180"}, "scripts/rigour/v2_pages.py": {"v2-001", "v2-180"}, "scripts/rigour/v2_gate_apply.py": {"v2-017"},
            "tests/test_v2_gate.py": {"v2-001", "v2-002", "v2-003", "v2-999"}, "tests/test_tools.py": {"blind-001", "bill-02"}, "tests/test_public_filter.py": None, "tools/public_filter.py": None}
TEXT = {".md", ".txt", ".json", ".jsonl", ".csv", ".py", ".sh", ".html", ".yml", ".toml", ".ipynb", ".svg", ".js", ""}
PRIVATE = re.compile(r"\[[^\]]*\]\([^)]*internal/[^)]*\)|`internal/[^`]*`|(?<![\w/`])internal/[\w./-]*\w")
NOTES = re.compile(r"\[[^\]]*\]\([^)]*(?:state|reviewer-package)/[^)]*\)|`(?:state/[A-Z_]+\.md|reviewer-package/[^`]*|LIMITS\.md|CLAUDE\.md)`")      # not in a frozen text: it keeps its fingerprint unless PRIVATE is in it
_DROP = object()


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def edits(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


def _json(f: Path, other=None):
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else other


class Words:
    """Finds whole words out of a long list. One expression of a thousand words is slow on a large recording, so first the words that occur at all are picked out; what is found is the same."""

    def __init__(self, words):
        self.words = sorted(words, key=len, reverse=True)

    def _of(self, text: str) -> re.Pattern:
        here = [re.escape(w) for w in self.words if w in text]
        return re.compile(r"(?<![A-Za-z0-9.])(?:" + "|".join(here) + r")(?![A-Za-z0-9])" if here else r"(?!)")

    def search(self, text: str):
        return self._of(text).search(text)

    def findall(self, text: str) -> list[str]:
        return self._of(text).findall(text)

    def sub(self, by: str, text: str) -> str:
        return self._of(text).sub(by, text)


class Policy:
    def __init__(self, root: Path):
        self.root = Path(root)
        g1, g2 = (_json(self.root / f"results/rigour/{x}_gate.json", {"pages": {}})["pages"] for x in ("v1", "v2"))
        gone = set(_json(self.root / "results/rigour/v2_withdrawn.json", {"bills": []})["bills"])
        self.why = {k: v.get("reasons") or ["no reason noted"] for g in (g1, g2) for k, v in g.items() if v.get("pass") is not True}
        self.why |= {k: ["taken out after a person who typed it reported private data"] for k in gone}
        self.passed = {k for g in (g1, g2) for k, v in g.items() if v.get("pass") is True} - gone
        if not RELEASE_REAL_BILLS:
            self.why |= {k: [UNSETTLED] for k in self.passed}
            self.passed = set()
        self.of = {"V1": g1, "V2": g2}
        for f in ("data/bills/dropped.json", "v2/dropped.json"):
            for x in _json(self.root / f, []):
                n = x.get("bill_id") or x.get("doc_id") if isinstance(x, dict) else x
                if n and n not in self.passed:
                    self.why.setdefault(str(n), ["could not be masked"])
        self._tokens = None

    def free(self, name: str) -> bool:
        return name in self.passed

    def names(self, text: str) -> set[str]:
        """Bills in a text that may not stand there."""
        return {m for m in ID.findall(text) if not self.free(m)}

    # ---- lines of bills that are held back ---------------------------------------------------------------------------------------
    def _lines(self):
        """(bill, batch, product) from every label file and list of bills."""
        for f in ("data/bills/manifest.jsonl", "v2/bills/manifest.jsonl"):
            for r in map(json.loads, filter(str.strip, (self.root / f).read_text(encoding="utf-8").splitlines() if (self.root / f).exists() else [])):
                yield from ((r["doc_id"], x.get("batch"), x.get("product") or x.get("brand")) for x in [*r["truth"].get("lines", []), *(r["truth"].get("published") or [])])
        for f in sorted((self.root / "data/labels").glob("*/*.csv")):
            with open(f, newline="", encoding="utf-8") as h:
                yield from ((r.get("bill_id"), r.get("batch"), r.get("product")) for r in csv.DictReader(h))
        for f in sorted((self.root / "v2/labels").glob("**/*.json")):
            bills = json.loads(f.read_text(encoding="utf-8")).get("bills") or {}
            for name, b in bills.items() if isinstance(bills, dict) else ((b.get("id"), b) for b in bills):
                yield from ((name, x[0] if isinstance(x, list) else x.get("batch"), None) for x in b.get("lines") or [])

    def _replies(self) -> str:
        """What was read on released bills. V2's replies are not opened before the last bills have been taken out."""
        tapes = [*(self.root / "results/recordings").glob("bills-*.jsonl"), *((self.root / "v2/recordings").glob("*.jsonl") if (self.root / "results/rigour/v2_withdrawn.json").exists() else ())]
        return "\n".join(line for f in tapes for line in f.read_text(encoding="utf-8", errors="replace").splitlines() if (m := re.search(r'"doc_id": "([^"]+)"', line)) and self.free(m[1]))

    @property
    def tokens(self) -> Words:
        """Batch numbers and long product names that stand on held-back bills only: not on a released bill or in what was read there, not on an official list, not on an invented page."""
        if self._tokens is None:
            bad, ok = set(), set()
            for name, batch, product in self._lines():
                for x, fit in ((batch, len(batch or "") >= 5 and any(c.isdigit() for c in batch)), (product, len(product or "") >= 12)):
                    if x and fit and not re.fullmatch(r"\d{1,2}[/. -]\d{1,2}[/. -]\d{2,4}", x.strip()):               # a date in the column of the batch number says nothing
                        (ok if self.free(name) else bad).add(x.strip())
            self._batches = {re.sub(r"[^A-Z0-9]", "", x.upper()) for x in bad if len(x) < 12 and re.search(r"[A-Za-z]", x)}
            others = "\n".join(f.read_text(encoding="utf-8", errors="ignore") for g in ("data/registry/*.csv", "data/synthetic/manifest.jsonl", "v3data/challenge-development/manifest.jsonl") for f in self.root.glob(g)) + self._replies()
            bad = {x for x in bad - ok if x not in others}
            self._others = others + "\n".join(ok)
            self._tokens = Words(bad)
        return self._tokens

    def misread(self, text: str) -> str:
        """Texts written by hand also quote how such a number was misread. A word of letters and digits that is up to two characters away from it goes too, unless it is a number of a released bill or of a list."""
        self.tokens                                                               # noqa: B018  fills the two sets
        near = lambda w: len(w) >= 5 and re.search(r"\d", w) and re.search(r"[A-Za-z]", w) and w not in self._others and any(abs(len(w) - len(b)) <= 2 and edits(w.upper(), b) <= (2 if len(b) > 5 else 1) for b in self._batches)      # noqa: E731
        return re.sub(r"(?<![A-Za-z0-9])[A-Za-z0-9]{5,14}(?![A-Za-z0-9])", lambda m: GONE if near(m[0]) else m[0], text)

    # ---- one file ------------------------------------------------------------------------------------------------------------------
    def _clean(self, x, n: Counter):
        """Entries about a held-back bill go: a key with its name, an item of a list that names it, a value that is its name. In longer sentences the name is replaced."""
        about = lambda v: isinstance(v, str) and any(re.fullmatch(re.escape(m) + r"(?:[/|+:-].*)?", v) for m in self.names(v))      # noqa: E731    also blind-000/p1 and blind-000-turned180
        if isinstance(x, dict):
            if any(about(v) for v in x.values()):
                n["entries"] += 1
                return _DROP
            out = {}
            for k, v in x.items():
                if self.names(str(k)):
                    n["entries"] += 1
                elif (y := self._clean(v, n)) is not _DROP:
                    out[k] = y
            return out
        if isinstance(x, list):
            if any(about(v) for v in x) and any(not isinstance(v, str) or not ID.match(v) for v in x):      # a row such as ["blind-000", 3, 0.4]
                n["entries"] += 1
                return _DROP
            return [y for v in x if (y := self._clean(v, n)) is not _DROP]
        if isinstance(x, str):
            if about(x):
                n["entries"] += 1
                return _DROP
            y = self.tokens.sub(GONE, ID.sub(lambda m: m[0] if self.free(m[0]) else SAID, x))
            n["words"] += y != x
            return y
        return x

    def filtered(self, name: str, raw: bytes, locked: bool = False) -> tuple[bytes, Counter]:
        """The file as it may go out, and what was taken away. Without a reason the bytes stay as they are."""
        n, suffix = Counter(), Path(name.removesuffix(".gz")).suffix
        if suffix not in TEXT:
            return raw, n
        packed = name.endswith(".gz")
        text = (gzip.decompress(raw) if packed else raw).decode("utf-8", "surrogateescape")
        private = suffix == ".md" and (PRIVATE.search(text) or not locked and NOTES.search(text))
        allowed = EXAMPLES.get(name, set())
        if allowed is None or not (self.names(text) - allowed or private or not name.startswith("data/registry/") and self.tokens.search(text) or suffix == ".md" and self.misread(text) != text):
            return raw, n
        if suffix == ".jsonl":
            keep = []
            for line in filter(str.strip, text.splitlines()):
                d, c = json.loads(line), Counter()
                y = d if isinstance(d, dict) and self.free(str(d.get("doc_id"))) else self._clean(d, c)      # a released bill keeps every word: another word would be another reply
                n["entries"] += y is _DROP
                if y is not _DROP:
                    n["words"] += bool(c)
                    keep.append(line if not c else json.dumps(y, ensure_ascii=False))
            out = "".join(x + "\n" for x in keep)
        elif suffix == ".json":
            out = json.dumps(self._clean(json.loads(text), n), indent=1, ensure_ascii=False) + "\n"
        elif suffix == ".csv":
            rows = list(csv.reader(io.StringIO(text, newline="")))
            keep = [r for r in rows if not any(self.names(c) for c in r)]
            n["entries"] += len(rows) - len(keep)
            b = io.StringIO(newline="")
            csv.writer(b, lineterminator="\r\n" if "\r\n" in text else "\n").writerows(keep)
            out = b.getvalue()
        elif suffix == ".md":
            out = PRIVATE.sub("a private note", text)
            out = out if locked else NOTES.sub("a private note", out)
            n["private notes"] += out != text
            words = self.tokens.sub(GONE, ID.sub(lambda m: m[0] if self.free(m[0]) or m[0] in allowed else SAID, out))
            words = self.misread(words)
            n["words"] += words != out
            out = words
        else:
            raise SystemExit(f"NOT PUBLISHED: {name} names bills that are held back, and only data and texts can be filtered: leave it out")
        out = out.encode("utf-8", "surrogateescape")
        return gzip.compress(out, mtime=0) if packed else out, n

    # ---- counts ---------------------------------------------------------------------------------------------------------------------
    def counts(self) -> dict:
        out = {}
        for v, g in self.of.items():
            mine = [k for k in self.why if (k.startswith("v2-")) == (v == "V2")]
            out[v] = {"bills_with_a_masked_picture": len(g), "released": sum(self.free(k) for k in g), "held_back": sum(not self.free(k) for k in g), "could_not_be_masked": sum(k not in g for k in mine),
                      "held_back_by_reason": dict(Counter(r for k in mine for r in self.why[k]).most_common())}
        test = [k for k in self.of["V1"] if k.startswith("blind-")]
        out["V1"]["test_bills"] = {"all": len(test), "released": sum(map(self.free, test)), "held_back": sum(not self.free(k) for k in test)}
        out["note"] = "A bill can have more than one reason."
        return out


# files of which a part must never be taken for the whole: evaluate.py is frozen and would score what is left as if it were everything
APART = re.compile(r"(results/(?:rerun/)?recordings)/(bills-[\w-]+\.jsonl(?:\.gz)?)$")


def export(root: Path, names: list[str], dest: Path, rewrite: dict | None = None, results: dict | None = None) -> dict:
    """Copies ``names`` from root to dest, filtered. ``rewrite``: {name: text} for files whose text the publisher makes itself. ``results``: {result: names of the bills in it}. Returns what stands in results/public_filter.json."""
    root, dest, policy, files = Path(root), Path(dest), Policy(root), {}
    locked = {f for lock in [root / "LOCKS.json", *(root / "docs").glob("*/*LOCKS.json")] if lock.exists() and lock.relative_to(root).as_posix() in set(names)
              for f in (lambda d: d.get("files", d))(_json(lock)) if not f.startswith("_")}
    for name in sorted(names):
        raw = first = (root / name).read_bytes()
        if rewrite and name in rewrite:
            raw = rewrite[name].encode("utf-8")
        new, n = policy.filtered(name, raw, name in locked)
        to = name
        if new != first:
            n["rewritten for the copy"] += raw != first
            files[name] = {"original_sha256": sha(first), "original_sha256_plain_line_ends": sha(first.replace(b"\r\n", b"\n")), "copy_sha256": sha(new), "changed": dict(sorted((k, v) for k, v in n.items() if v))}
            if n["entries"] and (m := APART.match(name)):
                to = files[name]["now_at"] = f"{m[1]}/released/{m[2]}"
        if to.endswith(".jsonl") and "recordings" in Path(to).parts and not name.startswith("app/"):                                    # recordings compress about eight times
            to, new = to + ".gz", gzip.compress(new, mtime=0)
        q = dest / to
        q.parent.mkdir(parents=True, exist_ok=True)
        q.write_bytes(new)
    out = {"what": ("No real bill is in this copy: no name, no line, no label, no reply. The entry does not rest on them. The rule: tools/public_filter.py, docs/ELIGIBILITY.md." if not RELEASE_REAL_BILLS else "Real bills that did not pass our privacy check are not in this copy: no name, no line, no label, no reply. The rule: tools/public_filter.py, docs/rigour/V2_PRIVACY_GATE.md."),
           "totals": "Totals over all bills stand in the result files as they were published. Where bills are held back they cannot be recomputed here.",
           **policy.counts(), "bills_held_back_of_result": {k: n for k, v in (results or {}).items() if (n := sum(not policy.free(x) for x in v if ID.fullmatch(x)))},
           "not_in_this_copy": sorted(f for f in locked if not (dest / f).exists()), "files": files}
    (dest / OUT).parent.mkdir(parents=True, exist_ok=True)
    (dest / OUT).write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def leaks(root: Path, dest: Path) -> list[str]:
    """Reads the finished copy as a stranger would and names every file with a held-back bill, or with a line that stands on held-back bills only. Shows no text of it."""
    policy, bad = Policy(root), []
    for f in sorted(p for p in Path(dest).rglob("*") if p.is_file() and ".git" not in p.relative_to(dest).parts):
        name = f.relative_to(dest).as_posix()
        for part in [name] + ([] if Path(name.removesuffix(".gz")).suffix not in TEXT else [(gzip.decompress(f.read_bytes()) if name.endswith(".gz") else f.read_bytes()).decode("utf-8", "ignore")]):
            allowed = EXAMPLES.get(name, set())
            if allowed is not None and (n := len(policy.names(part) - allowed)):
                bad.append(f"{name}: names {n} bills that are held back")
            if allowed is not None and not name.startswith("data/registry/") and (n := len(set(policy.tokens.findall(part)))):
                bad.append(f"{name}: {n} batch numbers or product names of held-back bills")
            if name.endswith(".md") and allowed is not None and policy.misread(part) != part:
                bad.append(f"{name}: a misread batch number of a held-back bill")
    return bad
