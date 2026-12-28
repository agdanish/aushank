"""An independent second reader: plain open-source OCR (PP-OCR through RapidOCR, Apache 2.0) on the CPU.

Patram reads the bill and understands its columns. This witness makes different mistakes, costs no GPU
time, and is used for three things only: to confirm or doubt a batch number, to catch a row that Patram
skipped, and to decide whether Patram should spend a second look. It is also a baseline in its own right,
so the report can show what each reader adds.
"""
from __future__ import annotations

import os
import re
import statistics
import threading
from dataclasses import dataclass

import numpy as np
from PIL import Image

from . import codes
from .schema import Cell, ReadLine

_HEAD = {"batch": r"batch|b\.?\s?no|lot", "expiry": r"exp", "product": r"product|descr|particular|item\s?name|medicine|goods", "amount": r"amount|amt|net|value",
         "sno": r"^s[rl]?\.?\s?(no)?\.?$|^sr|^s\.no", "qty": r"^qty|quantity|^qnty", "other": r"mrp|rate|hsn|pack|mfg|disc|dis%|gst|free|taxable|rack|loc|sch"}
_HSN_IN_FRONT = re.compile(r"^3[03]\d\d(?:\d\d){0,2}(?=\D|$)\s*")            # the tax code column often sticks to the name: "30045020TELMISARTAN 40"
_END = re.compile(r"total|no\.?\s*of\s*(product|item)|items?\s*:|gross|goods once|rupees|amount in words|sub\s*total", re.I)
_EXP = re.compile(r"\b20\d\d-(?:0[1-9]|1[0-2])\b|(?<!\d)(?:0?[1-9]|1[0-2])\s?[-/.]\s?(?:20)?\d\d(?!\d)|\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*[-/. ]*\d\d(?:\d\d)?\b", re.I)
_MONEY = re.compile(r"\d[\d,]*\.\d{2}(?!\d)")


@dataclass
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float
    score: float

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


_local = threading.local()


def engine():
    if not hasattr(_local, "ocr"):
        import logging
        from rapidocr import RapidOCR
        logging.getLogger("RapidOCR").setLevel(logging.ERROR)
        n = int(os.environ.get("AUSHANK_OCR_THREADS") or -1)                # one for each of several processes, else as many as the computer has
        _local.ocr = RapidOCR(params={"Global.use_cls": False, "Global.log_level": "error", "EngineConfig.onnxruntime.intra_op_num_threads": n})
    return _local.ocr


def words(img: Image.Image) -> list[Word]:
    r = engine()(np.asarray(img.convert("RGB"))[..., ::-1])
    if r is None or r.boxes is None:
        return []
    out = []
    for b, t, s in zip(r.boxes, r.txts, r.scores):
        b = np.asarray(b, float)
        out.append(Word(str(t), float(b[:, 0].min()), float(b[:, 1].min()), float(b[:, 0].max()), float(b[:, 1].max()), float(s)))
    return out


def rows(ws: list[Word]) -> list[list[Word]]:
    """Words grouped into printed rows, top to bottom, each row left to right. The page is already straight."""
    if not ws:
        return []
    h = statistics.median(w.y1 - w.y0 for w in ws)
    out: list[tuple[float, list[Word]]] = []
    for w in sorted(ws, key=lambda w: w.cy):
        k = min(range(max(0, len(out) - 5), len(out)), key=lambda i: abs(out[i][0] - w.cy), default=None)
        if k is not None and abs(out[k][0] - w.cy) < 0.36 * h:
            r = out[k][1] + [w]
            out[k] = (statistics.mean(v.cy for v in r), r)
        else:
            out.append((w.cy, [w]))
    return [sorted(r, key=lambda w: w.x0) for _, r in sorted(out, key=lambda t: t[0])]


_HSN = re.compile(r"^3[03]\d{2}(?:\d{2,4})?$")


def _codelike(t: str) -> bool:
    """Could this word be a batch number? Not money, a date, a pack size, a tax code or a plain word."""
    t = t.strip()
    k = re.sub(r"[^0-9A-Za-z]", "", t)
    return (3 <= len(k) <= 16 and sum(c.isdigit() for c in k) >= 2 and not _MONEY.search(t) and not _EXP.fullmatch(t) and not _HSN.match(k) and " " not in t
            and not re.fullmatch(r"\d{1,3}(?:\.\d)?|\d+\s*(?:ml|gm|g|mg|s|tab|cap)|1\D?\d{1,2}(?:ta|tab)?|[A-Z]-\d{1,2}", t, re.I))


def _guess_batch(body: list[list[Word]]) -> tuple[float, float] | None:
    """The headings are hidden by a stamp or a pen mark: find the column whose words look like batch numbers."""
    spots = [w for r in body for w in r if _codelike(w.text)]
    best = None
    for w in spots:
        n = len({id(r) for r in body for v in r if v in spots and v.x0 < w.x1 and v.x1 > w.x0})
        if best is None or n > best[0]:
            best = (n, w.x0, w.x1)
    return (best[1], best[2]) if best and best[0] >= max(1, 0.5 * len(body)) else None


def _kinds(text: str) -> list[str]:
    return [k for k, rx in _HEAD.items() if re.search(rx, text.strip(), re.I)]


def table(ws: list[Word]) -> tuple[list[ReadLine], tuple[float, float] | None]:
    """Lines of the medicine table as the witness reads them, and the pixel rows of the headings."""
    rs = rows(ws)
    head = max(range(len(rs)), key=lambda i: (len({k for w in rs[i] for k in _kinds(w.text)}) + 3 * any("batch" in _kinds(w.text) for w in rs[i])), default=None)
    if head is None or len({k for w in rs[head] for k in _kinds(w.text)}) < 3:
        return [], None
    cols = [(next((k for k in _kinds(w.text) if k != "other"), "other"), w.x0, w.x1) for w in rs[head]]
    if not any(c[0] == "batch" for c in cols):
        body = [r for r in rs[head + 1: head + 40] if len(r) >= 5 and _MONEY.search(" ".join(w.text for w in r))] or [r for r in rs[head + 1: head + 40] if len(r) >= 4]
        spot = _guess_batch(body)
        if spot is None:
            return [], None
        cols = [c for c in cols if not (c[1] < spot[1] and c[2] > spot[0] and c[0] == "other")] + [("batch", *spot)]
    amounts = [i for i, c in enumerate(cols) if c[0] == "amount"]
    for i in amounts[:-1]:
        cols[i] = ("other", *cols[i][1:])                       # the last amount column is the one Patram is asked for
    h = statistics.median(w.y1 - w.y0 for w in ws)
    out, last = [], statistics.mean(w.cy for w in rs[head])
    for r in rs[head + 1:]:
        y = statistics.mean(w.cy for w in r)
        joined = " ".join(w.text for w in r)
        if out and _END.search(joined) or (out and y - last > 6 * h):
            break
        got: dict[str, list[str]] = {}
        for w in r:
            k = min(cols, key=lambda c: 0 if c[1] <= w.cx <= c[2] else min(abs(w.cx - c[1]), abs(w.cx - c[2])))[0]
            got.setdefault(k, []).append(w.text)
        batch, exp = " ".join(got.get("batch", [])), " ".join(got.get("expiry", []))
        m = _EXP.search(batch)
        if m and not _EXP.search(exp):                          # batch and expiry read as one word
            exp, batch = m[0], batch.replace(m[0], " ")
        if not _EXP.search(exp):                                # the latest date on the row: an expiry comes after a manufacturing date
            dates = sorted((codes.expiry(m[0]) or "", m[0]) for m in _EXP.finditer(joined))
            exp = dates[-1][1] if dates else exp
        parts = [q for q in batch.split() if any(c.isdigit() for c in q) and not _MONEY.search(q)]
        code = max(parts, key=len) if parts else None
        if code is None or len(codes.batch(code) or "") < 2:         # the OCR joined several cells: look inside the words near the column
            col = next(c for c in cols if c[0] == "batch")
            near = []
            for w in r:
                at = 0
                for q in w.text.split():
                    at = w.text.find(q, at)
                    if _codelike(q.strip(".,")):
                        x = w.x0 + (at + len(q) / 2) / max(1, len(w.text)) * (w.x1 - w.x0)
                        near.append((abs(x - (col[1] + col[2]) / 2), q.strip(".,")))
            code = min(near)[1] if near and min(near)[0] < 1.5 * (col[2] - col[1]) + 2 * h else None
        if code is None and not (len(r) >= 5 and (_EXP.search(exp) or _MONEY.search(joined))):
            continue
        money = _MONEY.findall(" ".join(got.get("amount", [])) or joined)
        score = min((w.score for w in r if code and code in w.text), default=0.5)
        band = (int(min(w.y0 for w in r)), int(max(w.y1 for w in r)))
        line = ReadLine({"sno": Cell((got.get("sno") or [None])[0]), "product": Cell(_HSN_IN_FRONT.sub("", " ".join(got.get("product", []))) or None),
                         "batch": Cell(code, "clear", float(np.log(max(score, 1e-3)))), "expiry": Cell(exp or None), "qty": Cell((got.get("qty") or [None])[0]),
                         "amount": Cell(money[-1] if money else None)}, "o", len(out))
        line.band = band
        col = next(c for c in cols if c[0] == "batch")
        line.span = (int(col[1]), int(max(col[2], max((w.x1 for w in r if code and code in w.text and len(w.text) < len(code) + 4), default=0))))
        out.append(line)
        last = y
    return out, (min(w.y0 for w in rs[head]), max(w.y1 for w in rs[head]))


def read(img: Image.Image) -> tuple[list[ReadLine], tuple[float, float] | None]:
    return table(words(img))
