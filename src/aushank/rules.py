"""Two rules that every program asks here, so that none can forget them: which pages may go to a model (LIMITS.md, rule 2 and 5), and which
result file is the report. The second needs nothing but Python, so that every tool can ask."""
from __future__ import annotations

import subprocess
from pathlib import Path

TAG = "freeze-v1"
TEST = {"blind", "test"}                                       # the names of the test splits, in every set
TEST_RUN = "the test run after the freeze"
INVENTED = {"synthetic"}                                       # the only set that a report may leave out, as a whole (gate G5)


def frozen(root: Path) -> str:
    """What says that the freeze has happened, or "". A copy for strangers has no tag: there it is LOCKS.json, which tools/freeze.sh makes and commits."""
    def git(*a: str) -> int:
        try:
            return subprocess.run(["git", "-C", str(root), *a], capture_output=True).returncode
        except OSError:                                        # no git on this computer
            return 128
    if git("rev-parse", "-q", "--verify", f"refs/tags/{TAG}") == 0:
        return TAG
    here = (Path(root) / "LOCKS.json").exists() and not ((Path(root) / ".git").exists() and git("ls-files", "--error-unmatch", "LOCKS.json") == 1)
    return "LOCKS.json" if here else ""                        # in a repository it counts only when it is committed: a freeze that stopped half way is none


def may_go(name: str, splits: set[str], to: str, root: Path, pictures: Path) -> None:
    """Stops the program when pages of these splits may not go where they are sent. ``to`` is 'nobody' (labels and recorded replies only), 'ocr' (plain
    OCR on this computer), 'simulated' (the pretend reader) or the name of a way to a real model, a fake server on this computer included."""
    if to == "nobody":
        return
    seen = sorted(set(splits) & TEST)
    if seen and not (to == "simulated" and name in INVENTED) and not frozen(root):
        raise SystemExit(f"REFUSED: {name}:{'+'.join(seen)} is a test split. No model and no OCR may see it before the freeze (tag {TAG}, or LOCKS.json in a published copy). "
                         "Use a tuning split (evaluate.py --live --tune-only), or freeze first: bash tools/freeze.sh")
    from . import privacy
    if name == "bills" and to not in ("ocr", "simulated") and any(pictures.glob("*.png")) and not privacy.looked_at(root):
        raise SystemExit("REFUSED: no real bill leaves this computer before ten masked ones, made by the present masking rules, have been looked at: "
                         "python tools/autopilot.py --masks-ok <their names>. Without bills: --sets synthetic,lists")


def not_the_report(summary: dict | None) -> str:
    """Why this results/summary.json must not give the app its threshold or a text its numbers, or "" when it may. evaluate.py writes the mark."""
    if not summary or not (summary.get("sets") or summary.get("benchmarks")):
        return "it holds no test run"
    if summary.get("simulated"):
        return "it comes from the simulated reader"
    run = summary.get("run") or {}
    if run.get("what") != TEST_RUN:
        return run.get("why_not") or f"it does not say that it is {TEST_RUN}"
    tuning = sorted(n for n, x in (summary.get("sets") or {}).items() if x.get("split") not in TEST)
    return f"{', '.join(tuning)}: thresholds and score come from the same pages" if tuning else ""
