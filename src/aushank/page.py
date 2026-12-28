"""Straighten a page, find the table, cut it into strips. Plain image processing: nothing here reads text.

Patram does all the reading. These steps only decide which pixels it is shown, and how large.
"""
from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps

from . import tiles

VERSION = 3          # part of the recording key: raise it when any drawing step changes


class NotAPage(ValueError):
    """The file is no picture and no PDF. The message is meant for the person who sent it."""


def load(src) -> Image.Image:
    """Path, bytes or picture -> upright RGB picture, at most 4,500 px on the long side. Of a PDF, the first page."""
    if not isinstance(src, Image.Image):
        raw = src if isinstance(src, bytes) else Path(src).read_bytes()
        if raw[:1024].lstrip()[:5] == b"%PDF-":
            return pages(raw, 1)[0][0]
        try:
            src = Image.open(io.BytesIO(raw))
            src.load()
        except Exception as e:                                       # noqa: BLE001  Pillow raises many kinds for a damaged file
            raise NotAPage("This file cannot be opened as a picture. Please send a photo as JPG or PNG, or a PDF.") from e
    img = ImageOps.exif_transpose(src)
    if max(img.size) > 4500:
        img.thumbnail((4500, 4500), Image.LANCZOS)
    if img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info:                # a see-through background is paper, not black
        img = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img.convert("RGBA"))
    return img.convert("RGB")


def pages(raw: bytes, most: int = 6) -> tuple[list[Image.Image], int]:
    """The pages of an upload as pictures, at most ``most``, and how many it has. A photo has one."""
    if raw[:1024].lstrip()[:5] != b"%PDF-":
        return [load(raw)], 1
    import pypdfium2 as pdfium
    try:
        doc = pdfium.PdfDocument(raw)
        n, out = len(doc), []
        for i in range(min(n, most)):
            p = doc[i]
            out.append(p.render(scale=min(220 / 72, 4500 / max(p.get_size()))).to_pil().convert("RGB"))
        doc.close()
    except pdfium.PdfiumError as e:
        raise NotAPage("This PDF cannot be opened. If it has a password, save it without one or send a photo.") from e
    if not out:
        raise NotAPage("This PDF has no pages.")
    return out, n


def ink(img: Image.Image) -> np.ndarray:
    """1 where there is print. Uneven lighting is divided out first, so a shadow is not print."""
    g = np.asarray(img.convert("L"))
    k = min(max(15, (min(g.shape) // 20) | 1), 255)
    paper = cv2.medianBlur(cv2.dilate(g, np.ones((7, 7), np.uint8)), k)
    flat = cv2.divide(g, paper, scale=255)
    t, _ = cv2.threshold(flat, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    return (flat < min(t, 215)).astype(np.uint8)


def _small(img: Image.Image, side: int = 1000) -> tuple[Image.Image, float]:
    s = min(1.0, side / max(img.size))
    return (img if s == 1.0 else img.resize((round(img.width * s), round(img.height * s)), Image.BOX)), s


def trim(img: Image.Image, margin: float = 0.015) -> tuple[Image.Image, tuple[int, int]]:
    """Cut empty borders. Many scans hold half a page of paper on a full page of white, which wastes tiles."""
    small, s = _small(img)
    m = cv2.morphologyEx(ink(small), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    ys, xs = np.flatnonzero(m.sum(1) > 0.004 * m.shape[1]), np.flatnonzero(m.sum(0) > 0.004 * m.shape[0])
    if len(ys) < 10 or len(xs) < 10:
        return img, (0, 0)
    px, py = margin * img.width, margin * img.height
    box = (max(0, int(xs[0] / s - px)), max(0, int(ys[0] / s - py)),
           min(img.width, int(xs[-1] / s + px) + 1), min(img.height, int(ys[-1] / s + py) + 1))
    if (box[2] - box[0]) * (box[3] - box[1]) > 0.93 * img.width * img.height:
        return img, (0, 0)
    return img.crop(box), (box[0], box[1])


def skew(img: Image.Image, limit: float = 7.0) -> float:
    """Angle in degrees that makes the text rows sharpest."""
    small, _ = _small(img, 800)
    m = ink(small)
    h, w = m.shape

    def score(a: float) -> float:
        r = cv2.warpAffine(m, cv2.getRotationMatrix2D((w / 2, h / 2), a, 1.0), (w, h), flags=cv2.INTER_NEAREST).sum(1).astype(float)
        return float(((r[1:] - r[:-1]) ** 2).sum())
    best = max(np.arange(-limit, limit + 0.01, 0.5), key=score)
    a = float(max(np.arange(best - 0.5, best + 0.51, 0.1), key=score))
    return a if score(a) > 1.05 * score(0.0) else 0.0


def _rotation(w: int, h: int, angle: float) -> tuple[np.ndarray, int, int]:
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    c, s = abs(m[0, 0]), abs(m[0, 1])
    nw, nh = int(h * s + w * c), int(h * c + w * s)
    m[0, 2] += nw / 2 - w / 2
    m[1, 2] += nh / 2 - h / 2
    return m, nw, nh


def sideways(img: Image.Image) -> bool:
    """True when words run up the page: once letters are joined, upright words are wider than tall.

    Upside-down pages are not detected here. They show up as an empty reading and the caller turns the page.
    """
    small, _ = _small(img, 1400)
    m = cv2.morphologyEx(ink(small), cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    n, _, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    w, h = st[1:, cv2.CC_STAT_WIDTH].astype(float), st[1:, cv2.CC_STAT_HEIGHT].astype(float)
    side = max(small.size)
    ok = (np.maximum(w, h) >= 8) & (np.maximum(w, h) < 0.2 * side) & (np.minimum(w, h) >= 4)      # words, not specks or ruled lines
    if ok.sum() < 12:
        return False
    w, h = w[ok], h[ok]
    return bool((w * h * np.log(w / h)).sum() / (w * h).sum() < -0.35)


def _fan(w: int, h: int, top: float, bottom: float) -> np.ndarray:
    """The map that levels print whose slope runs from ``top`` at the upper edge of the page to ``bottom`` at the lower edge.

    A photo taken at an angle spreads the rows like a fan: they all point at one far point. Two of them fix that point.
    """
    c = w / 2
    src = np.float32([[0, -top * c], [w, top * c], [w, h + bottom * c], [0, h - bottom * c]])
    return cv2.getPerspectiveTransform(src, np.float32([[0, 0], [w, 0], [w, h], [0, h]]))


def fan(m: np.ndarray, reach: float = 0.08) -> tuple[float, float]:
    """Slope of the print at the upper and at the lower edge of a page mask. (0, 0) when the rows are already level."""
    h, w = m.shape

    def score(top: float, bottom: float) -> float:
        r = cv2.warpPerspective(m, _fan(w, h, top, bottom), (w, h), flags=cv2.INTER_NEAREST).sum(1).astype(float)
        return float(((r[1:] - r[:-1]) ** 2).sum())
    best, flat = (0.0, 0.0), score(0.0, 0.0)
    top_score = flat
    for step, k in ((0.0125, round(reach / 0.0125)), (0.004, 3), (0.0013, 3)):
        a, b = best
        for i in range(-k, k + 1):
            for j in range(-k, k + 1):
                v = score(a + i * step, b + j * step)
                if v > top_score:
                    best, top_score = (a + i * step, b + j * step), v
    return best if top_score > 1.08 * flat and max(map(abs, best)) >= 0.003 else (0.0, 0.0)


def move(m: np.ndarray, x: float, y: float) -> tuple[float, float]:
    """A point of the picture as it arrived, taken to the straightened page. Use the inverse matrix for the way back."""
    p = m @ (x, y, 1.0)
    return float(p[0] / p[2]), float(p[1] / p[2])


def straighten(img: Image.Image) -> tuple[Image.Image, np.ndarray]:
    """Clean-up before reading: side-turned page, empty borders, tilt, the fan of a photo taken at an angle, borders again.

    Also returns the 3 x 3 matrix that takes a point of the picture as it arrived to the straightened page (see ``move``).
    """
    m = np.eye(3)
    if sideways(img):
        m = np.array([[0, 1, 0], [-1, 0, img.width], [0, 0, 1.0]]) @ m
        img = img.rotate(90, expand=True)
    img, (x, y) = trim(img)
    m = np.array([[1, 0, -x], [0, 1, -y], [0, 0, 1.0]]) @ m
    a = skew(img)
    a = a if abs(a) >= 0.15 else 0.0
    r, w, h = _rotation(img.width, img.height, a) if a else (np.eye(3)[:2], img.width, img.height)
    t = np.vstack([r, [0, 0, 1.0]])
    small, s = _small(img, 800)
    k = np.diag([s, s, 1.0])
    level = cv2.warpAffine(ink(small), (k @ t @ np.linalg.inv(k))[:2], (max(1, round(w * s)), max(1, round(h * s))), flags=cv2.INTER_NEAREST)
    top, bottom = fan(level)
    if top or bottom:
        t = _fan(w, h, top, bottom) @ t
        ys = [move(t, *p)[1] for p in ((0, 0), (img.width, 0), (img.width, img.height), (0, img.height))]
        t = np.array([[1, 0, 0], [0, 1, -min(ys)], [0, 0, 1.0]]) @ t
        h = int(max(ys) - min(ys))
    if a or top or bottom:                                            # one drawing step for both, so the print is resampled once
        px = np.asarray(img)
        edge = [int(v) for v in np.median(px[:, [0, -1]].reshape(-1, 3), axis=0)]
        img, (x, y) = trim(Image.fromarray(cv2.warpPerspective(px, t, (w, h), flags=cv2.INTER_CUBIC, borderValue=edge)))
        m = np.array([[1, 0, -x], [0, 1, -y], [0, 0, 1.0]]) @ t @ m
    return img, m


# ---- rows of print ----------------------------------------------------------------------------
def _no_rules(m: np.ndarray) -> np.ndarray:
    """Remove ruled lines, which join neighbouring rows of print."""
    h, w = m.shape
    v = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((max(12, h // 12), 1), np.uint8))
    z = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((1, max(40, w // 12)), np.uint8))
    return np.clip(m.astype(int) - cv2.dilate(v, np.ones((1, 3), np.uint8)) - cv2.dilate(z, np.ones((3, 1), np.uint8)), 0, 1).astype(np.uint8)


def text_rows(img: Image.Image, top: int = 0, bottom: int | None = None) -> list[tuple[int, int]]:
    """Bands of pixels that hold one row of print each, top to bottom."""
    bottom = bottom or img.height
    crop = img.crop((0, top, img.width, bottom))
    s = min(1.0, 1600 / crop.width)
    small = crop if s == 1 else crop.resize((round(crop.width * s), max(1, round(crop.height * s))), Image.BOX)
    m = _no_rules(ink(small))
    # A row of print has ink in several places across the page; pen marks and stamps do not.
    # A cell needs a few inked pixels, so what is left of a ruled line does not count.
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((1, 5), np.uint8))
    cells = np.stack([c.sum(1) for c in np.array_split(m, 24, axis=1)], 1) >= max(4, small.width // 300)
    cover = cells.sum(1).astype(float)
    ks = 3 if small.height > 150 else 1
    cover = np.convolve(cover, np.ones(ks) / ks, mode="same")
    peak = np.percentile(cover[cover > 0], 90) if (cover > 0).any() else 0
    on = cover >= max(4.0, 0.42 * peak)
    bands, start = [], None
    for y, o in enumerate(np.append(on, False)):
        if o and start is None:
            start = y
        elif not o and start is not None:
            bands.append([start, y])
            start = None
    if not bands:
        return []
    med = float(np.median([b - a for a, b in bands if b - a >= 5] or [8]))
    merged = [bands[0]]
    for a, b in bands[1:]:
        if a - merged[-1][1] <= 0.18 * med:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    out = []
    for a, b in merged:
        n = max(1, round((b - a) / (1.55 * med))) if b - a > 2.1 * med else 1      # two rows that touch
        for k in range(n):
            out.append((a + (b - a) * k // n, a + (b - a) * (k + 1) // n))
    out = [(a, b) for a, b in out if b - a >= max(4, 0.45 * med)]
    return [(top + int(a / s), top + int(np.ceil(b / s))) for a, b in out]


# ---- strips -----------------------------------------------------------------------------------
@dataclass(frozen=True)
class Table:
    """Pixel rows of the headings and of the medicine lines on the straightened page."""
    head: tuple[int, int] | None
    body: tuple[int, int]


@dataclass(frozen=True)
class Strip:
    index: int
    top: int
    bottom: int
    rows: tuple[tuple[int, int], ...]          # rows of print inside, if they could be told apart


def _heading(img: Image.Image, y0: float, y1: float, first: float, bottom: float) -> tuple[tuple[int, int], bool]:
    """The rows of print that a heading box means, up to the middle of the gap before the first medicine line (which starts near ``first``).
    Also says whether that gap was found, so that the medicine lines can start there.

    A margin of fixed size would show half of the first medicine line under the headings of every strip, and Patram might read it again."""
    H = img.height
    found = text_rows(img, max(0, int(y0) - H // 50), min(H, int(max(bottom, y1 + H // 20))))
    limit = (y1 + first) / 2 if first > y0 else y1
    mine = [r for r in found if (r[0] + r[1]) / 2 <= limit and min(r[1], y1) - max(r[0], y0) >= 0.3 * (r[1] - r[0])]
    if not mine or mine[-1][1] > y1 + H // 60:
        return (max(0, int(y0) - H // 200), min(H, int(y1) + H // 400)), False
    i, k = found.index(mine[0]), found.index(mine[-1])
    up = (found[i - 1][1] + mine[0][0]) // 2 if i else mine[0][0] - H // 200
    down = (mine[-1][1] + found[k + 1][0]) // 2 if k + 1 < len(found) else mine[-1][1] + H // 400
    return (max(0, up, mine[0][0] - H // 100), min(H, down, mine[-1][1] + H // 100)), k + 1 < len(found)


def table_from_boxes(img: Image.Image, found: dict) -> Table | None:
    """Turn Patram's boxes into pixel rows. In public recordings its boxes sit on the right line, but are loose sideways,
    so only the vertical position is used, and the edges are moved into the gaps between rows of print."""
    r, h = found.get("rows"), found.get("headings")
    H = img.height
    if not r and found.get("witness"):                         # Patram gave no usable box: take the position from the OCR witness
        a, b, c = found["witness"]
        if c - b <= 0.01 * H:
            return None
        head, sure = _heading(img, a, b, b, c)
        return Table(head, (head[1] if sure else int(b), min(H, int(c) + H // 60)))
    if not r:
        return None
    top, bottom = int(r[1] * H), int(r[3] * H)
    if h and h[1] < r[3]:
        head, sure = _heading(img, h[1] * H, h[3] * H, r[1] * H, r[3] * H)
        # a row in the heading band that the rows box claims as well belongs to the lines, unless OCR saw the headings there:
        # better a heading read twice than a medicine left out
        ocr = found.get("witness") or (0, 0, 0)
        claimed = [a for a, b in text_rows(img, *head) if (a + b) / 2 > r[1] * H and not ocr[0] <= (a + b) / 2 <= ocr[1]]
        top = min([head[1], *claimed]) if sure else min(max(top, int(h[3] * H)), max(top, 0) + H // 50) if h[3] <= r[3] else top
    else:
        head, sure = None, False
        found_rows = text_rows(img, top, bottom)                   # no headings to hold on to: start one row higher
        top -= int(np.median([b[0] - a[0] for a, b in zip(found_rows, found_rows[1:])] or [H // 20]))
    if found.get("witness"):                                       # OCR saw the headings further up: lines between them and our start would be in no strip
        b = found["witness"][1]
        if b < top <= b + 0.12 * H:
            top = int(b)
    bottom = min(H, bottom + H // 40)
    top = max(0, top - (0 if sure else H // 150))
    if bottom - top < 0.01 * H:
        return None
    return Table(head, (top, bottom))


def strips(img: Image.Image, table: Table | None, per_strip: int = 5, overlap: float = 0.35, max_strips: int = 8) -> list[Strip]:
    """Cut the table between rows of print. Without a table, cut the whole page into overlapping thirds."""
    if table is None:
        H, n = img.height, 3
        step = H / n
        return [Strip(i, max(0, int(i * step - 0.12 * step)), min(H, int((i + 1) * step + 0.12 * step)), ()) for i in range(n)]
    top, bottom = table.body
    rows = text_rows(img, top, bottom)
    if len(rows) < 2:
        return [Strip(0, top, bottom, tuple(rows))]
    n = min(max_strips, max(1, int(np.ceil(len(rows) / per_strip))))
    out = []
    for i in range(n):
        a, b = i * len(rows) // n, (i + 1) * len(rows) // n
        part = rows[a:b]
        pad = int(overlap * np.median([y - x for x, y in rows]))
        y0 = top if a == 0 else max(top, (rows[a - 1][1] + part[0][0]) // 2 - pad)
        y1 = bottom if b == len(rows) else min(bottom, (part[-1][1] + rows[b][0]) // 2 + pad)
        out.append(Strip(i, min(y0, part[0][0]), max(y1, part[-1][1]), tuple(part)))
    return out


def match_bands(s: Strip, n_read: int, first: bool, last: bool, head_bottom: int = 0) -> tuple[tuple[int, int], ...] | None:
    """Pair the rows of print in a strip with the ``n_read`` lines Patram returned, or None when that is not safe.

    The strip may also show the bottom of the headings or the total row, so one spare band is dropped at the page end. When one strip is
    first and last, a spare band can be either, and a guess would show a person the wrong line.
    """
    bands = list(s.rows)
    if first and bands and bands[0][0] < head_bottom and len(bands) > n_read:
        bands = bands[1:]
    if last and not first and len(bands) == n_read + 1:
        bands = bands[:-1]
    return tuple(bands) if len(bands) == n_read else None


def draw_strip(img: Image.Image, table: Table | None, s: Strip, zoom: bool = True, max_zoom: float = 3.0) -> Image.Image:
    """The strip with the column headings pasted on top, enlarged to fill Patram's tile budget."""
    body = img.crop((0, s.top, img.width, s.bottom))
    if table and table.head and table.head[1] <= s.top + 5:
        head = img.crop((0, table.head[0], img.width, table.head[1]))
        both = Image.new("RGB", (img.width, head.height + body.height + 6), "white")
        both.paste(head, (0, 0))
        both.paste(body, (0, head.height + 6))
        body = both
    return tiles.to_budget(body, max_zoom) if zoom else body


def draw_row(img: Image.Image, table: Table | None, band: tuple[int, int], pad: float = 0.45) -> Image.Image:
    """One line with the headings above it, as large as the tile budget allows. Shown to Patram and to the person checking."""
    p = int(pad * (band[1] - band[0]))
    return draw_strip(img, table, Strip(0, max(0, band[0] - p), min(img.height, band[1] + p), (band,)), max_zoom=4.0)


def draw_focus(img: Image.Image, table: Table | None, band: tuple[int, int], span: tuple[int, int] | None, share: float = 0.34) -> Image.Image:
    """The part of one line that a person has to compare with the pack: the batch number under its heading, large enough for a phone."""
    if span is None:
        return draw_row(img, table, band, 0.25)
    mid, half = (span[0] + span[1]) / 2, max(share * img.width / 2, 0.75 * (span[1] - span[0]))
    x0, x1 = int(max(0, mid - half)), int(min(img.width, mid + half))
    p = int(0.22 * (band[1] - band[0]))
    parts = [img.crop((x0, max(0, band[0] - p), x1, min(img.height, band[1] + p)))]
    if table and table.head and table.head[1] <= band[0] + 5:
        parts.insert(0, img.crop((x0, table.head[0], x1, table.head[1])))
    out = Image.new("RGB", (x1 - x0, sum(q.height for q in parts) + 6 * (len(parts) - 1)), "white")
    y = 0
    for q in parts:
        out.paste(q, (0, y))
        y += q.height + 6
    z = min(4.0, max(1.0, 1000 / out.width))
    return out.resize((int(out.width * z), int(out.height * z)), Image.LANCZOS)
