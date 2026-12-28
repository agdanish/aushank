"""The list of batches that failed a government quality test, with where and when each entry was published."""
from __future__ import annotations

import calendar
import csv
import datetime as dt
import json
import re
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

from . import codes
from .channel import IDX, background

COLUMNS = ["product", "batch", "manufactured", "expiry", "maker", "reason", "list", "source"]


@dataclass(frozen=True)
class Failed:
    product: str
    batch: str               # as printed in the official list
    manufactured: str = ""
    expiry: str = ""
    maker: str = ""
    reason: str = ""
    list: str = ""           # for example state-2025-06 or central-2026-11
    source: str = ""         # link to the official page or PDF

    @property
    def code(self) -> str | None:
        return codes.batch(self.batch)


class Registry:
    def __init__(self, rows: list[Failed]):
        seen, keep = set(), []
        for r in rows:
            k = (r.code, r.expiry, r.product.lower())
            if r.code and k not in seen:
                seen.add(k)
                keep.append(r)
        self.rows = keep
        self.months = {m for m in (r.list[-7:] for r in keep) if re.fullmatch(r"20\d\d-\d\d", m)}      # monthly lists held
        self.codes = [r.code for r in keep]
        self.index: dict[str, list[int]] = {}
        for i, c in enumerate(self.codes):
            self.index.setdefault(c, []).append(i)
        self.columns = np.full((max((len(c) for c in self.codes), default=1), len(keep)), -1, dtype=np.int64)      # one row per character position
        for i, c in enumerate(self.codes):
            self.columns[:len(c), i] = [IDX[ch] for ch in c]
        self.lengths = np.array([len(c) for c in self.codes], dtype=np.int64)
        self.expiries = np.array([r.expiry for r in keep], dtype=object)
        self.background = background(self.codes) if keep else None

    def __len__(self) -> int:
        return len(self.rows)

    @property
    def lists(self) -> list[str]:
        return sorted({r.list for r in self.rows if r.list})

    @property
    def as_of(self) -> str:
        """Newest month covered. Every 'no match' answer must be shown with this date."""
        months = [m for m in (x[-7:] for x in self.lists) if m[:2] == "20"]
        return max(months, default="unknown")

    @property
    def coverage(self) -> str:
        """Which monthly lists are held. A 'no match' without this says more than we know."""
        m = sorted(self.months)
        if not m:
            return "one list without a date"
        name = lambda x: f"{calendar.month_name[int(x[5:])]} {x[:4]}"                                       # noqa: E731
        span = (int(m[-1][:4]) - int(m[0][:4])) * 12 + int(m[-1][5:]) - int(m[0][5:]) + 1
        if len(m) == 1:
            return name(m[0])
        if len(m) == span:
            return f"{name(m[0])} to {name(m[-1])}"
        if len(m) <= 5:
            return "only " + ", ".join(map(name, m[:-1])) + f" and {name(m[-1])}"
        return f"{name(m[0])} to {name(m[-1])}, {span - len(m)} month{'s' if span - len(m) > 1 else ''} missing"

    def stale(self, today: dt.date | None = None, days: int = 62) -> bool:
        today = today or dt.date.today()
        try:
            y, m = map(int, self.as_of.split("-"))
        except ValueError:
            return True
        return (today - dt.date(y + m // 12, m % 12 + 1, 1)).days > days

    def with_extra(self, rows: list[Failed]) -> "Registry":
        return Registry(self.rows + rows)

    @classmethod
    def load(cls, *paths) -> "Registry":
        rows = []
        for p in paths:
            with open(p, newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    rows.append(Failed(**{k: (r.get(k) or "").strip() for k in COLUMNS}))
        return cls([replace(r, batch=x) for r in rows for x in codes.listed(r.batch)])

    @classmethod
    def held(cls, root, old_bills: bool = False) -> "Registry":
        """Every list on disk together, as configs/policy.json names them. The small sample stands in only until the compiled
        list has been fetched. ``old_bills`` keeps batches that have expired since: a bill of 2022 must meet the batches of 2022."""
        root = Path(root)
        cfg = json.loads((root / "configs/policy.json").read_text(encoding="utf-8"))
        names = cfg["registry_for_old_bills"] if old_bills and (root / cfg["registry_for_old_bills"][0]).exists() else cfg["registry"]
        paths = [root / n for n in names if (root / n).exists()]
        if not (root / names[0]).exists():
            paths.insert(0, root / cfg["registry_sample"])
        reg = cls.load(*paths)
        meta = root / "data/registry/failed.meta.json"
        if (root / names[0]).exists() and meta.exists():                  # a month whose batches have all expired was still held
            reg.months |= set(json.loads(meta.read_text(encoding="utf-8")).get("months", []))
        return reg

    @classmethod
    def from_blacklisted(cls, path, since: str = "") -> "Registry":
        """The compiled list at blacklisted.co.in/data (CC BY 4.0). Credit line, required:
        "Source: CDSCO / FSSAI, compiled by blacklisted.co.in", with a link.

        Columns: month, product, batch, mfg, exp, manufacturer, manufacturer_address, state, reason, reason_cat, source, lab.
        ``since`` drops batches that had expired before that month (YYYY-MM); unknown expiry is kept.
        """
        rows = []
        with open(path, newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                exp = codes.expiry(r.get("exp")) or ""
                if since and exp and exp < since:
                    continue
                rows.append(Failed((r.get("product") or "").strip(), (r.get("batch") or "").strip(), codes.expiry(r.get("mfg")) or "", exp,
                                   (r.get("manufacturer") or "").strip(), (r.get("reason") or "").strip(), f"{(r.get('source') or 'list').strip().lower()}-{r.get('month', '')}",
                                   "https://blacklisted.co.in/data"))
        return cls(rows)

    def save(self, path) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, COLUMNS)
            w.writeheader()
            w.writerows(asdict(r) for r in self.rows)
