"""What Patram 1.5 makes of a picture of w x h pixels, and how to hand it a small piece of a page so that nothing is lost. Pure functions, no model.

The released image processor (image_processing_patram15.py, select_tiling and build_overlapping_crops) does this:
  1. It takes 112 pixels of overlap from both sides and looks for (rows, cols), at most 24 tiles, that hold (h - 112) x (w - 112) in steps of 266 pixels. If some tilings
     need no shrinking it takes the one that enlarges least, else the one that shrinks least. Ties go to fewer tiles.
  2. It draws the picture at EXACTLY (rows * 266 + 112) x (cols * 266 + 112). Proportions are not kept, and it does not smooth when it shrinks (bilinear, antialias off).
  3. It adds one view of the whole picture, squeezed to 378 x 378.
So a side under 112 pixels has nothing left after step 1: every tiling "shrinks" and the least bad one is 1 x 1. The whole width then has 378 pixels.

``prepare`` avoids all of it with one rule: the picture that is sent already has the size of a tiling. Then step 2 changes nothing: letters keep their shape,
and the only enlargement is ours.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from PIL import Image

TILE, STEP, EDGE, MAX_TILES, TOKEN = 378, 266, 112, 24, 28
VERSION = "crop1"                    # raise it when a drawing step changes: it is part of the recording key
LETTER = 20.0                        # wanted height of a capital letter in pixels, as Patram gets it
MAX_ZOOM = 3.0                       # more than this adds no detail that the camera recorded


# ---- what the processor does ----------------------------------------------------------------------
def _tilings(max_tiles: int) -> np.ndarray:
    n = range(1, max_tiles + 1)
    return np.array(sorted(((r, c) for r in n for c in n if r * c <= max_tiles), key=lambda t: (t[0] * t[1], t[0])), dtype=np.int32)


@lru_cache(maxsize=4096)
def tiling(w: int, h: int, max_tiles: int = MAX_TILES) -> tuple[int, int]:
    """(rows, cols) as the released select_tiling picks them for a picture of w x h."""
    t = _tilings(max_tiles)
    with np.errstate(divide="ignore"):
        scale = (t * STEP / np.array([h - EDGE, w - EDGE], dtype=np.float32)).min(axis=-1)
    k = np.argmax(scale) if np.all(scale < 1) else np.argmin(np.where(scale < 1.0, 10e9, scale))
    return int(t[k][0]), int(t[k][1])


@dataclass(frozen=True)
class Seen:
    rows: int
    cols: int
    x: float                         # width in Patram's input / width sent
    y: float                         # the same for the height

    @property
    def size(self) -> tuple[int, int]:
        return self.cols * STEP + EDGE, self.rows * STEP + EDGE

    @property
    def stretch(self) -> float:
        """How much taller than wide letters become. 1: they keep their shape."""
        return self.y / self.x

    @property
    def tokens(self) -> int:
        """Visual tokens: the tiles, and 14 x 14 for the view of the whole picture."""
        return tokens(self.rows, self.cols)


def tokens(rows: int, cols: int) -> int:
    return 196 + math.ceil((rows * STEP + EDGE) / TOKEN) * math.ceil((cols * STEP + EDGE) / TOKEN)


def seen(w: int, h: int, max_tiles: int = MAX_TILES) -> Seen:
    r, c = tiling(w, h, max_tiles)
    return Seen(r, c, (c * STEP + EDGE) / w, (r * STEP + EDGE) / h)


def collapses(w: int, h: int) -> bool:
    """A side without room for one step beyond the overlap: the long side is squeezed into one tile."""
    return min(w, h) < EDGE and max(w, h) > TILE


# ---- how to hand over a piece of a page -----------------------------------------------------------
@dataclass(frozen=True)
class Fit:
    rows: int
    cols: int
    zoom: float
    left: int                        # where the enlarged piece stands on the sheet
    top: int

    @property
    def size(self) -> tuple[int, int]:
        return self.cols * STEP + EDGE, self.rows * STEP + EDGE

    def back(self, x: float, y: float) -> tuple[float, float]:
        """A point of the sheet, taken back to the piece."""
        return (x - self.left) / self.zoom, (y - self.top) / self.zoom


def fit(w: int, h: int, letter: float | None = None, want: float = LETTER, max_zoom: float = MAX_ZOOM, max_tiles: int = MAX_TILES, margin: int = 8) -> Fit:
    """The smallest sheet on which letters of ``letter`` pixels become ``want`` pixels high. Where 24 tiles are not enough, the sheet that shrinks least.

    Letters are never made smaller than they are while there is room, and never enlarged more than ``max_zoom`` times. What is left of the sheet
    enlarges them a little more, because those pixels are paid for anyway."""
    zoom = min(max_zoom, max(1.0, want / letter)) if letter else 1.0
    room = [(min((c * STEP + EDGE - 2 * margin) / w, (r * STEP + EDGE - 2 * margin) / h), int(r), int(c)) for r, c in _tilings(max_tiles)]
    enough = [x for x in room if x[0] >= zoom]
    if enough:
        z, r, c = min(enough, key=lambda x: (x[1] * x[2], -x[0]))
        z = min(z, max(zoom, max_zoom if letter else 1.0))
    else:
        z, r, c = max(room, key=lambda x: (round(x[0], 9), -x[1] * x[2]))
    return Fit(r, c, z, margin, (r * STEP + EDGE - max(1, int(h * z))) // 2)


def paper(img: Image.Image) -> tuple[int, int, int]:
    """The colour of the paper: the median of the lighter half of the picture."""
    a = np.asarray(img.convert("RGB")).reshape(-1, 3)
    g = a.sum(1)
    return tuple(int(v) for v in np.median(a[g >= np.median(g)], axis=0))


def prepare(img: Image.Image, letter: float | None = None, want: float = LETTER, max_zoom: float = MAX_ZOOM, max_tiles: int = MAX_TILES, fill: str = "paper") -> Image.Image:
    """The piece on a sheet that has the size of a tiling, so that the processor changes no pixel. ``letter``: height of a capital in the piece; without it nothing is enlarged."""
    f = fit(*img.size, letter, want, max_zoom, max_tiles)
    img = img.convert("RGB")
    size = max(1, int(img.width * f.zoom)), max(1, int(img.height * f.zoom))
    out = Image.new("RGB", f.size, paper(img) if fill == "paper" else fill)
    out.paste(img if size == img.size else img.resize(size, Image.LANCZOS), (f.left, f.top))
    return out


def sheet(img: Image.Image, side: int = TILE) -> Image.Image:
    """The plain cure, to compare with: white paper round the piece until both sides have ``side`` pixels. Nothing is enlarged."""
    w, h = max(side, img.width), max(side, img.height)
    out = Image.new("RGB", (w, h), "white")
    out.paste(img.convert("RGB"), ((w - img.width) // 2, (h - img.height) // 2))
    return out


# ---- cutting --------------------------------------------------------------------------------------
def span(band: tuple[int, int], height: int, above: tuple[int, int] | None = None, below: tuple[int, int] | None = None, pad: float = 0.45) -> tuple[int, int]:
    """Pixel rows to cut for one printed row: some paper round it, but never past the middle of the gap to its neighbours, so that they do not show."""
    p = pad * (band[1] - band[0])
    top = max(band[0] - p, (above[1] + band[0]) / 2 if above else 0, 0)
    bottom = min(band[1] + p, (band[1] + below[0]) / 2 if below else height, height)
    return min(band[0], math.ceil(top)), max(band[1], math.floor(bottom))


def under_heading(img: Image.Image, head: tuple[int, int] | None, rows: tuple[int, int], gap: int = 6, columns: tuple[int, int] | None = None) -> Image.Image:
    """The pixel rows ``rows`` of a page with the column headings above them, over the full width or the ``columns`` given."""
    x0, x1 = columns or (0, img.width)
    body = img.crop((x0, rows[0], x1, rows[1]))
    if not head:
        return body
    top = img.crop((x0, head[0], x1, head[1]))
    out = Image.new("RGB", (x1 - x0, top.height + gap + body.height), paper(body))
    out.paste(top, (0, 0))
    out.paste(body, (0, top.height + gap))
    return out


def groups(n: int, per: int = 5, overlap: int = 1) -> list[range]:
    """n printed rows in groups of at most ``per``. Neighbouring groups share ``overlap`` WHOLE rows: a row is seen in full or not at all."""
    if not 0 <= overlap < per:
        raise ValueError("overlap must be smaller than the group")
    out, at = [], 0
    while at < n:
        out.append(range(at, min(n, at + per)))
        if at + per >= n:
            break
        at += per - overlap
    return out
