#!/usr/bin/env python3
"""The V3 confirmation, scored on what V3 really shows (docs/v3/V3_ERRATA.md). The frozen scorer means to leave out the lines that V3 hides, but compares copies and leaves out none.
Everything else is the frozen scorer, called as it is.

  .venv/bin/python scripts/v3/v3_as_shown.py seen | development
  .venv/bin/python scripts/v3/v3_as_shown.py confirm        once, after v3_score.py confirm: results/v3/confirm_as_shown.json
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "scripts/v3")]

import v3_score as s                                                              # noqa: E402

from aushank.schema import BillReading                                            # noqa: E402

_only = BillReading.only


def only(self, use):
    """The same copy each time it is asked for, so that a line that V3 hides is recognised by the scorer."""
    kept = self.__dict__.setdefault("_copies", {})
    if use not in kept:
        kept[use] = _only(self, use)
    return kept[use]


def pointed(a, got, t, trials) -> set[int]:
    """As in the frozen scorer, but V3's question about a hidden line ("line" places) counts too: it does send a person there."""
    gone = {x.line for x in trials if x.method == "decide" and x.omitted}
    return gone if len(a.account.places) >= len(gone) else set()


if __name__ == "__main__":
    what = (sys.argv[1:2] or [""])[0]
    if what == "confirm" and not (ROOT / "results/v3/confirm.json").exists():
        sys.exit("REFUSED: the frozen scorer runs first")
    out = ROOT / "results/v3" / ("confirm_as_shown.json" if what == "confirm" else f"as_shown_{what}.json")
    if what == "confirm" and out.exists():
        sys.exit("REFUSED: scored already. The result stands")
    BillReading.only, s._pointed = only, pointed

    class Elsewhere(type(s.OUT)):
        """The frozen scorer writes into its folder under its own names. Here the name is another one, so nothing is overwritten."""

        def __truediv__(self, name):
            return out if name in ("confirm.json", "system_seen.json", "system_development.json") else super().__truediv__(name)
    s.OUT = Elsewhere(s.OUT)
    sys.exit(s.main())
