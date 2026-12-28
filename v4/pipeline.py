"""V4 from a reading to an answer. The reading is that of V3, call for call (v3/pipeline.py, ``read``): the same two questions to Patram, the same plain OCR. Only what is asked of a person changes.

    account   v4/ledger.py: a place without a row of ink needs a second witness
    decide    the verdicts of V3, for every line that a reader gave: no line disappears. V3 leaves lines without a row of ink out of its answer, without a word when the sums agree.
              A page on which no line has a place is never "accounted for"
    A switch weighs a number that only OCR gave like any other. It cost one more slip on the calibration pages and is off

``answer(got, matcher)`` has the interface of V3 and gives the same kind of answer. Nothing here says that a medicine is safe.
"""
from __future__ import annotations

from dataclasses import replace

from aushank.methods import ALWAYS, LISTED, NEVER
from v3 import decide, pipeline as v3
from v3.pipeline import Answer, Read, read

from . import ledger

__all__ = ["answer", "read", "Answer", "Read"]
CHOSEN = ledger.Rule(room="witness", unplaced="shown")          # results/v4/dev.json, "chosen", by the rule that scripts/v4/v4_dev.py wrote down before it scored a variant
OCR_ALONE = replace(decide.V3, alone="score")


def verdict(ln, matcher, bill, rule: ledger.Rule) -> decide.Verdict:
    e = decide.evidence(ln)
    if not (rule.ocr_batch and e.patram and not e.patram.code and e.ocr and e.ocr.code and "f" in ln.views):
        return v3.verdict(ln, matcher, bill)
    v = decide.decide_line(e, v3._plain(matcher), decide.THRESHOLD, OCR_ALONE)
    if v.state != decide.CLEAR:
        return v
    stop, need = v3.PART_RULE(ln, matcher, bill)
    if stop or need in (ALWAYS, LISTED) or need != NEVER and need >= v3.PART_THRESHOLD:
        return replace(v, state=decide.LOOK, reasons=[*v.reasons, "a listed number is one step away from what was read"])
    return replace(v, reasons=[*v.reasons, "only plain OCR gave the number"])


def nothing_under(b, a, rule: ledger.Rule) -> frozenset[int]:
    """Lines (by the id of Patram's own look, which every copy of a line shares) that no ink, no OCR and no figure of the bill supports."""
    if rule.unplaced != "asked":
        return frozenset()
    return frozenset(id(ln.views["f"]) for i, (ln, s) in enumerate(zip(b.lines, a.lines)) if s.anchored is None and "f" in ln.views and "o" not in ln.views and not ledger.supported(b, a, i))


def final(ln, matcher, bill, rule: ledger.Rule, bare: frozenset[int]) -> decide.Verdict:
    v = verdict(ln, matcher, bill, rule)
    if v.state == decide.CLEAR and set(ln.views) == {"f"} and id(ln.views["f"]) in bare:
        return replace(v, state=decide.CANNOT, score=ALWAYS, on_paper=False, reasons=["Patram gave this line, but nothing was found on the paper for it"])
    return v


def settle(b, ink: ledger.Ink, matcher, rule: ledger.Rule, thin: bool = False, turned: bool = False) -> Answer:
    """As V3's ``answer``, from the reading and the ink of the page."""
    a = ledger.account(b, ink, rule)
    if rule.unplaced != "drop":                          # every line is shown with a verdict. ``not_on_paper`` only names again those that the ledger set aside, with the reason in account.lines
        kept, bare = decide.join(b), nothing_under(b, a, rule)
        aside = {id(v) for ln, s in zip(b.lines, a.lines) if s.set_aside for v in ln.views.values()}
        return Answer(a, [(x, final(x, matcher, kept, rule, bare)) for x in kept.lines], [ln for ln in kept.lines if all(id(v) in aside for v in ln.views.values())], thin, turned)
    ghost = {id(ln) for ln, s in zip(b.lines, a.lines) if s.anchored is None and "o" not in ln.views}
    kept = replace(b, lines=[ln for ln in b.lines if id(ln) not in ghost])
    kept = decide.join(kept) if decide.V3.join else kept
    return Answer(a, [(x, verdict(x, matcher, kept, rule)) for x in kept.lines], [ln for ln in b.lines if id(ln) in ghost], thin, turned)


def ink_of(got: Read) -> ledger.Ink:
    b = got.reading.only("fo")
    span = next((v.span for ln in b.lines for k, v in ln.views.items() if k == "o" and v.span), None)
    return ledger.look(got.page.img, v3.head(got.replies), span)


def answer(got: Read, matcher) -> Answer:
    return settle(got.reading.only("fo"), ink_of(got), matcher, CHOSEN, got.thin, got.turned)
